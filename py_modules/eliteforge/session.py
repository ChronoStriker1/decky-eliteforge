"""Blocking request/response ControllerSession matching EliteForge's ControllerSession.swift."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import threading
import time
from typing import Callable, Optional, Protocol

from .calibration import CalibrationCommand, CalibrationReading, CalibrationTarget
from .controls import CurvesLayout, MappingLayout, ProfilePages
from .gip import GIPCommand, GIPFrame, GIPPackets, GIPSequence, VendorCommand
from .profile import RGBColor, SlotPages


class GIPLink(Protocol):
    def send(self, frame: GIPFrame) -> None: ...
    def expect_restart(self) -> None: ...


class FrameInbox:
    """Thread-safe queue of incoming non-streaming reply frames."""

    def __init__(self, capacity: int = 256) -> None:
        self._cond = threading.Condition()
        self._frames: deque[GIPFrame] = deque()
        self._capacity = capacity

    def push(self, frame: GIPFrame) -> None:
        with self._cond:
            self._frames.append(frame)
            while len(self._frames) > self._capacity:
                self._frames.popleft()
            self._cond.notify_all()

    def take(self, timeout: float, match: Callable[[GIPFrame], bool]) -> Optional[GIPFrame]:
        deadline = time.monotonic() + max(0.0, timeout)
        with self._cond:
            while True:
                for idx, frame in enumerate(self._frames):
                    if match(frame):
                        del self._frames[idx]
                        return frame
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                self._cond.wait(timeout=remaining)

    def remove_all(self, match: Optional[Callable[[GIPFrame], bool]] = None) -> None:
        with self._cond:
            if match is None:
                self._frames.clear()
            else:
                self._frames = deque(f for f in self._frames if not match(f))


class ControllerError(Exception):
    def __init__(self, code: str, message: str, status: Optional[int] = None, page: Optional[int] = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.page = page

    @classmethod
    def not_connected(cls) -> "ControllerError":
        return cls("notConnected", "No Elite Series 2 controller is connected over USB.")

    @classmethod
    def timeout(cls, what: str) -> "ControllerError":
        return cls("timeout", f"The controller didn't answer ({what}).")

    @classmethod
    def rejected(cls, what: str, status: int) -> "ControllerError":
        return cls("rejected", f"The controller rejected {what} (status 0x{status:02X}).", status=status)

    @classmethod
    def verify_failed(cls, page: int) -> "ControllerError":
        return cls("verifyFailed", f"Read-back of page 0x{page:02X} didn't match what was written.", page=page)

    @classmethod
    def invalid_slot(cls, slot: int) -> "ControllerError":
        return cls("invalidSlot", f"Profile {slot} can't be changed. Use profiles 1, 2 or 3.")

    @classmethod
    def invalid_pages(cls) -> "ControllerError":
        return cls("invalidPages", "Profile pages have the wrong size.")

    @classmethod
    def custom_profile_active(cls) -> "ControllerError":
        return cls(
            "customProfileActive",
            "The controller only accepts changes while it's on Profile 0 (Default). "
            "Press the profile button until no profile light is on, then try again.",
        )

    @classmethod
    def different_controller(cls) -> "ControllerError":
        return cls("differentController", "A different controller is connected now, so the change wasn't saved.")

    @classmethod
    def usb(cls, message: str) -> "ControllerError":
        return cls("usb", message)


@dataclass
class _StrayRecord:
    is_reply: Callable[[GIPFrame], bool]
    count: int
    until: float


class ControllerSession:
    """Request/response operations on a connected Elite Series 2 controller."""

    STATUS_ACTIVE_SLOT = 0x80

    def __init__(
        self,
        link: GIPLink,
        inbox: FrameInbox,
        sequence: Optional[GIPSequence] = None,
        timeout: float = 0.6,
        retries: int = 3,
    ) -> None:
        self.link = link
        self.inbox = inbox
        self.sequence = sequence if sequence is not None else GIPSequence()
        self.timeout = timeout
        self.retries = retries
        self._lock = threading.RLock()
        self._strays: list[_StrayRecord] = []

    @property
    def _stray_window(self) -> float:
        return self.timeout * 2.0 + 0.25

    def exclusive(self, fn: Callable[[], object]):
        with self._lock:
            return fn()

    def _absorb_strays(self) -> None:
        for stray in self._strays:
            owed = stray.count
            while owed > 0:
                remaining = max(0.0, stray.until - time.monotonic())
                if self.inbox.take(remaining, stray.is_reply) is None:
                    break
                owed -= 1
        self._strays.clear()

    def request(
        self,
        command: int,
        payload: bytes | list[int],
        what: str,
        match: Callable[[bytes], bool],
        accepting: tuple[int, ...] = (0x00,),
        timeout: Optional[float] = None,
        retries: Optional[int] = None,
    ) -> bytes:
        with self._lock:
            def is_reply(frame: GIPFrame) -> bool:
                return frame.command == command and len(frame.payload) >= 2 and match(frame.payload)

            self._absorb_strays()
            self.inbox.remove_all(lambda f: f.command == command)

            attempts = 0
            answered = False
            try:
                num_retries = retries if retries is not None else self.retries
                req_timeout = timeout if timeout is not None else self.timeout
                for _ in range(num_retries):
                    attempts += 1
                    frame = (
                        GIPPackets.system(self.sequence, payload)
                        if command == GIPCommand.SYSTEM
                        else GIPPackets.vendor(self.sequence, payload)
                    )
                    self.link.send(frame)
                    reply = self.inbox.take(req_timeout, is_reply)
                    if reply is not None:
                        answered = True
                        if reply.payload[1] not in accepting:
                            raise ControllerError.rejected(what, reply.payload[1])
                        return reply.payload
                raise ControllerError.timeout(what)
            finally:
                owed = attempts - (1 if answered else 0)
                if owed > 0:
                    self._strays.append(_StrayRecord(is_reply, owed, time.monotonic() + self._stray_window))

    def vendor_request(
        self,
        payload: bytes | list[int],
        what: str,
        match: Callable[[bytes], bool],
        accepting: tuple[int, ...] = (0x00,),
    ) -> bytes:
        return self.request(GIPCommand.VENDOR, payload, what=what, match=match, accepting=accepting)

    def unlock(self) -> None:
        try:
            self.vendor_request(
                [VendorCommand.UNLOCK],
                what="unlock",
                match=lambda p: len(p) > 0 and p[0] == VendorCommand.UNLOCK,
            )
        except ControllerError as err:
            if err.code == "rejected" and err.status == self.STATUS_ACTIVE_SLOT:
                raise ControllerError.custom_profile_active() from err
            raise

    def probe_active_slot(self) -> Optional[int]:
        reply = self.vendor_request(
            [VendorCommand.UNLOCK],
            what="unlock",
            accepting=(0x00, self.STATUS_ACTIVE_SLOT),
            match=lambda p: len(p) > 0 and p[0] == VendorCommand.UNLOCK,
        )
        if reply[1] == 0x00:
            return 0
        if len(reply) < 3:
            return None
        page = reply[2]
        for slot in (1, 2, 3):
            addrs = ProfilePages.addresses(slot)
            if addrs and page in (
                addrs.normal_mapping,
                addrs.normal_curves,
                addrs.shift_mapping,
                addrs.shift_curves,
            ):
                return slot
        return None

    # Calibration (0x1E)

    def read_calibration(self, target: CalibrationTarget) -> CalibrationReading:
        what = f"read the {target.label} calibration"
        reply = self.request(
            GIPCommand.SYSTEM,
            [CalibrationCommand.READ, int(target)],
            what=what,
            match=lambda p: len(p) >= 4 and p[0] == CalibrationCommand.READ and p[3] == int(target),
        )
        reading = CalibrationReading.from_reply(reply)
        if reading is None:
            raise ControllerError.rejected(what, reply[1])
        return reading

    def start_calibration(self, target: CalibrationTarget) -> None:
        self.request(
            GIPCommand.SYSTEM,
            [CalibrationCommand.START, int(target)],
            what=f"start the {target.label} calibration",
            timeout=3.0,
            retries=1,
            match=lambda p: len(p) >= 3 and p[0] == CalibrationCommand.START and p[2] == int(target),
        )

    def init_extended_reports(self) -> None:
        self.vendor_request(
            [VendorCommand.INIT_EXTENDED, 0x00],
            what="extended reports",
            match=lambda p: len(p) > 0 and p[0] == VendorCommand.INIT_EXTENDED,
        )

    def read_page(self, page: int, size: int) -> bytes:
        what = f"read page 0x{page:02X}"
        reply = self.vendor_request(
            [VendorCommand.READ_PAGE, page & 0xFF, size & 0xFF],
            what=what,
            accepting=(0x00, self.STATUS_ACTIVE_SLOT),
            match=lambda p: len(p) >= 4 and p[0] == VendorCommand.READ_PAGE and p[2] == (page & 0xFF),
        )
        data = reply[4:]
        if len(data) < size:
            raise ControllerError.timeout(what)
        return bytes(data[:size])

    def write_page(self, page: int, data: bytes) -> None:
        what = f"write page 0x{page:02X}"
        self.vendor_request(
            bytes([VendorCommand.WRITE_PAGE, page & 0xFF, len(data) & 0xFF]) + bytes(data),
            what=what,
            match=lambda p: len(p) >= 3 and p[0] == VendorCommand.WRITE_PAGE and p[2] == (page & 0xFF),
        )

    def read_slot(self, slot: int) -> SlotPages:
        addrs = ProfilePages.addresses(slot)
        if addrs is None:
            raise ControllerError.invalid_slot(slot)
        with self._lock:
            return SlotPages(
                normal_mapping=self.read_page(addrs.normal_mapping, MappingLayout.SIZE),
                normal_curves=self.read_page(addrs.normal_curves, CurvesLayout.SIZE),
                shift_mapping=self.read_page(addrs.shift_mapping, MappingLayout.SIZE),
                shift_curves=self.read_page(addrs.shift_curves, CurvesLayout.SIZE),
            )

    def write_slot(self, slot: int, pages: SlotPages) -> None:
        addrs = ProfilePages.addresses(slot)
        if addrs is None:
            raise ControllerError.invalid_slot(slot)
        if not pages.is_valid:
            raise ControllerError.invalid_pages()
        with self._lock:
            self.init_extended_reports()
            self.unlock()
            self.unlock()
            writes = (
                (addrs.normal_mapping, pages.normal_mapping),
                (addrs.shift_mapping, pages.shift_mapping),
                (addrs.normal_curves, pages.normal_curves),
                (addrs.shift_curves, pages.shift_curves),
            )
            for page, data in writes:
                self.write_page(page, data)
            self.init_extended_reports()
            self.unlock()  # commit to flash
            read_back = self.read_slot(slot)
            pairs = (
                (addrs.normal_mapping, pages.normal_mapping, read_back.normal_mapping),
                (addrs.shift_mapping, pages.shift_mapping, read_back.shift_mapping),
                (addrs.normal_curves, pages.normal_curves, read_back.normal_curves),
                (addrs.shift_curves, pages.shift_curves, read_back.shift_curves),
            )
            self.link.expect_restart()
            self.link.send(GIPPackets.reload_profile(self.sequence))
            for page, written, read in pairs:
                if written != read:
                    raise ControllerError.verify_failed(page)

    # Device name

    def read_name(self) -> str:
        reply = self.vendor_request(
            [VendorCommand.READ_NAME],
            what="read name",
            match=lambda p: len(p) > 0 and p[0] == VendorCommand.READ_NAME,
        )
        return self.decode_name(reply[2:])

    def write_name(self, name: str) -> str:
        with self._lock:
            self.unlock()
            self.vendor_request(
                bytes([VendorCommand.WRITE_NAME]) + self.encode_name(name),
                what="write name",
                match=lambda p: len(p) > 0 and p[0] == VendorCommand.WRITE_NAME,
            )
            self.init_extended_reports()
            self.unlock()
            return self.read_name()

    @staticmethod
    def encode_name(name: str) -> bytes:
        # At most 15 UTF-16 code units, truncated at whole characters so surrogate pairs stay intact.
        units = bytearray()
        for ch in name:
            encoded = ch.encode("utf-16-le")
            if len(units) + len(encoded) > 30:  # 15 * 2 bytes
                break
            units.extend(encoded)
        if len(units) < 32:
            units.extend(b"\x00" * (32 - len(units)))
        return bytes(units[:32])

    @staticmethod
    def decode_name(data: bytes) -> str:
        out = bytearray()
        idx = 0
        while idx + 1 < len(data):
            lo, hi = data[idx], data[idx + 1]
            if lo == 0 and hi == 0:
                break
            out.append(lo)
            out.append(hi)
            idx += 2
        return bytes(out).decode("utf-16-le", errors="replace")

    # Live effects

    def preview_light(self, color: Optional[RGBColor]) -> None:
        with self._lock:
            try:
                self.unlock()
            except ControllerError as err:
                if err.code != "customProfileActive":
                    raise
            rgb = (color.red, color.green, color.blue) if color is not None else None
            self.link.send(GIPPackets.led_preview(self.sequence, rgb))

    def end_light_preview(self) -> None:
        self.link.send(GIPPackets.led_preview_end(self.sequence))

    def rumble(self, left_grip: int, right_grip: int, left_trigger: int, right_trigger: int) -> None:
        self.link.send(
            GIPPackets.rumble(
                self.sequence,
                left_trigger=left_trigger,
                right_trigger=right_trigger,
                strong=left_grip,
                weak=right_grip,
            )
        )
