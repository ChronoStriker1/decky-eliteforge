"""Linux USB transport for Xbox Elite Series 2 using ctypes + libusb-1.0.so.0.

Zero external Python dependencies so it works out-of-the-box inside Decky Loader's
PyInstaller Python runtime on CachyOS / BC-250 / SteamOS.
"""

from __future__ import annotations

import ctypes
import ctypes.util
from dataclasses import dataclass
import glob
import os
import threading
import time
from typing import Callable, Optional

from .gip import GIPCommand, GIPFrame, GIPOptions, GIPPackets, GIPSequence, hex_string
from .input_state import DeviceInfo
from .session import ControllerError, ControllerSession, FrameInbox

VENDOR_ID = 0x045E
PRODUCT_ID_WIRED = 0x0B00
BLUETOOTH_PIDS = ("0b05", "0b22")  # Elite Series 2 Bluetooth HID / BLE PIDs
DEFAULT_OUT_ENDPOINT = 0x02
DEFAULT_IN_ENDPOINT = 0x82
GIP_INTERFACE = 0

# libusb error codes
LIBUSB_SUCCESS = 0
LIBUSB_ERROR_IO = -1
LIBUSB_ERROR_INVALID_PARAM = -2
LIBUSB_ERROR_ACCESS = -3
LIBUSB_ERROR_NO_DEVICE = -4
LIBUSB_ERROR_NOT_FOUND = -5
LIBUSB_ERROR_BUSY = -6
LIBUSB_ERROR_TIMEOUT = -7
LIBUSB_ERROR_OVERFLOW = -8
LIBUSB_ERROR_PIPE = -9
LIBUSB_ERROR_INTERRUPTED = -10
LIBUSB_ERROR_NO_MEM = -11
LIBUSB_ERROR_NOT_SUPPORTED = -12


class _LibUSBDeviceDescriptor(ctypes.Structure):
    _fields_ = [
        ("bLength", ctypes.c_uint8),
        ("bDescriptorType", ctypes.c_uint8),
        ("bcdUSB", ctypes.c_uint16),
        ("bDeviceClass", ctypes.c_uint8),
        ("bDeviceSubClass", ctypes.c_uint8),
        ("bDeviceProtocol", ctypes.c_uint8),
        ("bMaxPacketSize0", ctypes.c_uint8),
        ("idVendor", ctypes.c_uint16),
        ("idProduct", ctypes.c_uint16),
        ("bcdDevice", ctypes.c_uint16),
        ("iManufacturer", ctypes.c_uint8),
        ("iProduct", ctypes.c_uint8),
        ("iSerialNumber", ctypes.c_uint8),
        ("bNumConfigurations", ctypes.c_uint8),
    ]


@dataclass(frozen=True)
class USBDevicePresence:
    usb_connected: bool
    bluetooth_connected: bool
    serial: Optional[str] = None
    product: Optional[str] = None
    kernel_driver: Optional[str] = None
    sysfs_path: Optional[str] = None
    in_endpoint: int = DEFAULT_IN_ENDPOINT
    out_endpoint: int = DEFAULT_OUT_ENDPOINT

    def to_dict(self) -> dict:
        return {
            "usbConnected": self.usb_connected,
            "bluetoothConnected": self.bluetooth_connected,
            "serial": self.serial,
            "product": self.product,
            "kernelDriver": self.kernel_driver,
        }


def _read_text(path: str) -> Optional[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return None


def _discover_endpoints_from_sysfs(dev_path: str) -> tuple[int, int]:
    in_ep = DEFAULT_IN_ENDPOINT
    out_ep = DEFAULT_OUT_ENDPOINT
    dev_name = os.path.basename(dev_path)
    iface_path = os.path.join(dev_path, f"{dev_name}:1.{GIP_INTERFACE}")
    if not os.path.isdir(iface_path):
        return in_ep, out_ep
    for ep_dir in sorted(glob.glob(os.path.join(iface_path, "ep_*"))):
        ep_type = (_read_text(os.path.join(ep_dir, "type")) or "").lower()
        addr_str = _read_text(os.path.join(ep_dir, "bEndpointAddress"))
        if ep_type != "interrupt" or not addr_str:
            continue
        try:
            addr = int(addr_str, 16)
        except ValueError:
            continue
        if addr & 0x80:
            in_ep = addr
        else:
            out_ep = addr
    return in_ep, out_ep


def scan_devices() -> USBDevicePresence:
    """Non-intrusively checks sysfs for wired (045e:0b00) or Bluetooth Elite Series 2."""
    usb_found = False
    serial: Optional[str] = None
    product: Optional[str] = None
    driver: Optional[str] = None
    sysfs_path: Optional[str] = None
    in_ep = DEFAULT_IN_ENDPOINT
    out_ep = DEFAULT_OUT_ENDPOINT

    for dev_dir in sorted(glob.glob("/sys/bus/usb/devices/*")):
        vid = (_read_text(os.path.join(dev_dir, "idVendor")) or "").lower()
        pid = (_read_text(os.path.join(dev_dir, "idProduct")) or "").lower()
        if vid == f"{VENDOR_ID:04x}" and pid == f"{PRODUCT_ID_WIRED:04x}":
            usb_found = True
            sysfs_path = dev_dir
            serial = _read_text(os.path.join(dev_dir, "serial"))
            product = _read_text(os.path.join(dev_dir, "product"))
            dev_name = os.path.basename(dev_dir)
            drv_link = os.path.join(dev_dir, f"{dev_name}:1.{GIP_INTERFACE}", "driver")
            if os.path.islink(drv_link):
                driver = os.path.basename(os.readlink(drv_link))
            in_ep, out_ep = _discover_endpoints_from_sysfs(dev_dir)
            break

    bt_found = False
    for hid_dir in glob.glob("/sys/bus/hid/devices/*"):
        name = os.path.basename(hid_dir).lower()
        # HID bus IDs look like 0005:045E:0B05.0001
        parts = name.split(":")
        if len(parts) >= 3 and parts[0] == "0005" and parts[1] == "045e":
            pid_part = parts[2].split(".")[0]
            if pid_part in BLUETOOTH_PIDS:
                bt_found = True
                break

    return USBDevicePresence(
        usb_connected=usb_found,
        bluetooth_connected=bt_found,
        serial=serial,
        product=product,
        kernel_driver=driver,
        sysfs_path=sysfs_path,
        in_endpoint=in_ep,
        out_endpoint=out_ep,
    )


class _LibUSB:
    """Minimal ctypes binding to libusb-1.0.so.0."""

    _instance: Optional["_LibUSB"] = None
    _init_lock = threading.Lock()

    def __init__(self) -> None:
        self.lib = self._load_library()
        self._bind_functions()

    @classmethod
    def get(cls) -> "_LibUSB":
        with cls._init_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    @staticmethod
    def _load_library() -> ctypes.CDLL:
        candidates = [
            "/usr/lib/libusb-1.0.so.0",
            "/usr/lib64/libusb-1.0.so.0",
            "/lib/x86_64-linux-gnu/libusb-1.0.so.0",
            "/usr/lib/x86_64-linux-gnu/libusb-1.0.so.0",
            "/usr/lib/aarch64-linux-gnu/libusb-1.0.so.0",
        ]
        found = ctypes.util.find_library("usb-1.0")
        if found:
            candidates.append(found)
        candidates.append("libusb-1.0.so.0")

        last_err: Optional[Exception] = None
        for path in candidates:
            try:
                return ctypes.CDLL(path)
            except OSError as err:
                last_err = err
        raise ControllerError.usb(f"Could not load libusb-1.0.so.0: {last_err}")

    def _bind_functions(self) -> None:
        lib = self.lib
        c_void_p = ctypes.c_void_p
        c_int = ctypes.c_int
        c_uint8 = ctypes.c_uint8
        c_uint16 = ctypes.c_uint16
        c_uint = ctypes.c_uint

        lib.libusb_init.argtypes = [ctypes.POINTER(c_void_p)]
        lib.libusb_init.restype = c_int

        lib.libusb_exit.argtypes = [c_void_p]
        lib.libusb_exit.restype = None

        lib.libusb_get_device_list.argtypes = [c_void_p, ctypes.POINTER(ctypes.POINTER(c_void_p))]
        lib.libusb_get_device_list.restype = ctypes.c_ssize_t

        lib.libusb_free_device_list.argtypes = [ctypes.POINTER(c_void_p), c_int]
        lib.libusb_free_device_list.restype = None

        lib.libusb_get_device_descriptor.argtypes = [c_void_p, ctypes.POINTER(_LibUSBDeviceDescriptor)]
        lib.libusb_get_device_descriptor.restype = c_int

        lib.libusb_open.argtypes = [c_void_p, ctypes.POINTER(c_void_p)]
        lib.libusb_open.restype = c_int

        lib.libusb_close.argtypes = [c_void_p]
        lib.libusb_close.restype = None

        lib.libusb_get_string_descriptor_ascii.argtypes = [c_void_p, c_uint8, ctypes.c_char_p, c_int]
        lib.libusb_get_string_descriptor_ascii.restype = c_int

        lib.libusb_kernel_driver_active.argtypes = [c_void_p, c_int]
        lib.libusb_kernel_driver_active.restype = c_int

        lib.libusb_detach_kernel_driver.argtypes = [c_void_p, c_int]
        lib.libusb_detach_kernel_driver.restype = c_int

        lib.libusb_attach_kernel_driver.argtypes = [c_void_p, c_int]
        lib.libusb_attach_kernel_driver.restype = c_int

        lib.libusb_claim_interface.argtypes = [c_void_p, c_int]
        lib.libusb_claim_interface.restype = c_int

        lib.libusb_release_interface.argtypes = [c_void_p, c_int]
        lib.libusb_release_interface.restype = c_int

        lib.libusb_interrupt_transfer.argtypes = [
            c_void_p,
            c_uint8,
            ctypes.POINTER(c_uint8),
            c_int,
            ctypes.POINTER(c_int),
            c_uint,
        ]
        lib.libusb_interrupt_transfer.restype = c_int

        lib.libusb_error_name.argtypes = [c_int]
        lib.libusb_error_name.restype = ctypes.c_char_p

        # Optional: libusb_open_device_with_vid_pid
        lib.libusb_open_device_with_vid_pid.argtypes = [c_void_p, c_uint16, c_uint16]
        lib.libusb_open_device_with_vid_pid.restype = c_void_p

    def err_name(self, code: int) -> str:
        raw = self.lib.libusb_error_name(code)
        return raw.decode("utf-8", errors="replace") if raw else f"err {code}"


class LinuxEliteUSBController:
    """Raw USB access to a wired Xbox Elite Series 2 over Linux libusb-1.0.

    Detaches `xpad` / `xone` from interface 0 on `open()` and cleanly reattaches
    the kernel driver on `close()` so Steam Game Mode immediately regains control.
    """

    def __init__(
        self,
        expected_serial: Optional[str] = None,
        on_event: Optional[Callable[[GIPFrame], None]] = None,
        on_disconnect: Optional[Callable[[], None]] = None,
        trace: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.inbox = FrameInbox()
        self.sequence = GIPSequence()
        self.session = ControllerSession(link=self, inbox=self.inbox, sequence=self.sequence)
        self.expected_serial = expected_serial
        self.on_event = on_event
        self.on_disconnect = on_disconnect
        self.trace = trace

        self.serial_number: Optional[str] = None
        self.device_info: Optional[DeviceInfo] = None

        self._usb: Optional[_LibUSB] = None
        self._ctx = ctypes.c_void_p(None)
        self._handle = ctypes.c_void_p(None)
        self._in_endpoint = DEFAULT_IN_ENDPOINT
        self._out_endpoint = DEFAULT_OUT_ENDPOINT
        self._reattach_driver = False

        self._state_lock = threading.Lock()
        self._send_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._reader_thread: Optional[threading.Thread] = None
        self._keepalive_thread: Optional[threading.Thread] = None

        self._open = False
        self._closed = False
        self._hello_seen = False
        self._init_sent = False
        self._frames_received = 0
        self._chunk_totals: dict[int, int] = {}
        self._last_live_frame = time.monotonic()
        self._restart_expected_until: Optional[float] = None
        self._last_rumble = 0.0
        self._started = time.monotonic()

    @property
    def is_open(self) -> bool:
        with self._state_lock:
            return self._open and not self._closed

    def _ts(self) -> str:
        return f"{time.monotonic() - self._started:8.3f}"

    def open(self) -> None:
        if os.geteuid() != 0:
            raise ControllerError.usb(
                "Capturing the Elite Series 2 over USB needs root privileges. "
                "Ensure EliteForge has the 'root' flag in plugin.json and Decky Loader runs as root."
            )

        presence = scan_devices()
        if not presence.usb_connected:
            raise ControllerError.not_connected()
        if self.expected_serial and presence.serial and presence.serial != self.expected_serial:
            raise ControllerError.different_controller()

        self._in_endpoint = presence.in_endpoint
        self._out_endpoint = presence.out_endpoint
        self.serial_number = presence.serial

        usb = _LibUSB.get()
        self._usb = usb
        rc = usb.lib.libusb_init(ctypes.byref(self._ctx))
        if rc != LIBUSB_SUCCESS:
            raise ControllerError.usb(f"libusb_init failed: {usb.err_name(rc)}")

        try:
            self._open_matching_handle(usb)
            # Detach kernel driver (xpad / xone) from GIP interface 0
            active = usb.lib.libusb_kernel_driver_active(self._handle, GIP_INTERFACE)
            if active == 1:
                rc = usb.lib.libusb_detach_kernel_driver(self._handle, GIP_INTERFACE)
                if rc != LIBUSB_SUCCESS:
                    raise ControllerError.usb(f"Could not detach kernel driver from interface 0: {usb.err_name(rc)}")
                self._reattach_driver = True

            rc = usb.lib.libusb_claim_interface(self._handle, GIP_INTERFACE)
            if rc != LIBUSB_SUCCESS:
                raise ControllerError.usb(f"Could not claim GIP interface 0: {usb.err_name(rc)}")

            with self._state_lock:
                self._open = True
                self._closed = False
                self._frames_received = 0
                self._hello_seen = False
                self._init_sent = False

            self._stop_event.clear()
            self._reader_thread = threading.Thread(target=self._read_loop, name="eliteforge-usb-read", daemon=True)
            self._reader_thread.start()

            # Wait briefly for a HELLO or existing traffic, then send init sequence once.
            hello_deadline = time.monotonic() + 0.35
            while time.monotonic() < hello_deadline:
                with self._state_lock:
                    if self._hello_seen:
                        break
                time.sleep(0.02)

            self._send_init_once()

            # Confirm the controller is alive (responds to init or streams status/input).
            alive_deadline = time.monotonic() + 1.5
            while time.monotonic() < alive_deadline:
                with self._state_lock:
                    if self._frames_received > 0:
                        break
                time.sleep(0.02)

            if self._frames_received == 0:
                # Re-try init once in case the first packet woke the controller from idle.
                with self._state_lock:
                    self._init_sent = False
                self._send_init_once()
                alive_deadline = time.monotonic() + 1.2
                while time.monotonic() < alive_deadline:
                    with self._state_lock:
                        if self._frames_received > 0:
                            break
                    time.sleep(0.02)

            self._keepalive_thread = threading.Thread(
                target=self._keepalive_loop, name="eliteforge-usb-keepalive", daemon=True
            )
            self._keepalive_thread.start()
        except Exception:
            self.close()
            raise

    def _open_matching_handle(self, usb: _LibUSB) -> None:
        dev_list = ctypes.POINTER(ctypes.c_void_p)()
        count = usb.lib.libusb_get_device_list(self._ctx, ctypes.byref(dev_list))
        if count < 0:
            raise ControllerError.usb(f"libusb_get_device_list failed: {usb.err_name(count)}")
        try:
            for idx in range(count):
                dev = dev_list[idx]
                desc = _LibUSBDeviceDescriptor()
                if usb.lib.libusb_get_device_descriptor(dev, ctypes.byref(desc)) != LIBUSB_SUCCESS:
                    continue
                if desc.idVendor != VENDOR_ID or desc.idProduct != PRODUCT_ID_WIRED:
                    continue
                handle = ctypes.c_void_p(None)
                rc = usb.lib.libusb_open(dev, ctypes.byref(handle))
                if rc != LIBUSB_SUCCESS:
                    raise ControllerError.usb(f"libusb_open failed: {usb.err_name(rc)}")

                # Read USB serial string if not already known
                serial_val = self.serial_number
                if desc.iSerialNumber:
                    buf = ctypes.create_string_buffer(256)
                    slen = usb.lib.libusb_get_string_descriptor_ascii(handle, desc.iSerialNumber, buf, 256)
                    if slen > 0:
                        serial_val = buf.value.decode("ascii", errors="ignore").strip()

                if self.expected_serial and serial_val and serial_val != self.expected_serial:
                    usb.lib.libusb_close(handle)
                    continue

                self._handle = handle
                self.serial_number = serial_val
                return
            raise ControllerError.not_connected()
        finally:
            usb.lib.libusb_free_device_list(dev_list, 1)

    def close(self) -> None:
        with self._state_lock:
            if self._closed and not self._open and not self._ctx.value:
                return
            self._closed = True
            self._open = False

        self._stop_event.set()

        reader = self._reader_thread
        if reader is not None and reader.is_alive() and reader is not threading.current_thread():
            reader.join(timeout=0.5)
        self._reader_thread = None

        keepalive = self._keepalive_thread
        if keepalive is not None and keepalive.is_alive() and keepalive is not threading.current_thread():
            keepalive.join(timeout=0.5)
        self._keepalive_thread = None

        usb = self._usb
        if usb is not None:
            with self._send_lock:
                if self._handle.value:
                    try:
                        usb.lib.libusb_release_interface(self._handle, GIP_INTERFACE)
                    except Exception:
                        pass
                    if self._reattach_driver:
                        try:
                            usb.lib.libusb_attach_kernel_driver(self._handle, GIP_INTERFACE)
                        except Exception:
                            pass
                        self._reattach_driver = False
                    try:
                        usb.lib.libusb_close(self._handle)
                    except Exception:
                        pass
                    self._handle = ctypes.c_void_p(None)
            if self._ctx.value:
                try:
                    usb.lib.libusb_exit(self._ctx)
                except Exception:
                    pass
                self._ctx = ctypes.c_void_p(None)

    def expect_restart(self) -> None:
        with self._state_lock:
            self._restart_expected_until = time.monotonic() + 15.0

    def send(self, frame: GIPFrame) -> None:
        raw = frame.to_bytes()
        if (
            frame.command == GIPCommand.RUMBLE
            and len(frame.payload) >= 6
            and any(b > 0 for b in frame.payload[2:6])
        ):
            with self._state_lock:
                self._last_rumble = time.monotonic()

        self._write_raw(raw)

    def _write_raw(self, raw: bytes) -> None:
        with self._send_lock:
            if not self.is_open or not self._handle.value or self._usb is None:
                raise ControllerError.not_connected()
            if self.trace:
                self.trace(f"{self._ts()} > {hex_string(raw)}")
            buf = (ctypes.c_uint8 * len(raw))(*raw)
            transferred = ctypes.c_int(0)
            rc = self._usb.lib.libusb_interrupt_transfer(
                self._handle,
                self._out_endpoint,
                buf,
                len(raw),
                ctypes.byref(transferred),
                1000,
            )
            if rc != LIBUSB_SUCCESS:
                if rc == LIBUSB_ERROR_NO_DEVICE:
                    raise ControllerError.not_connected()
                raise ControllerError.usb(f"USB write failed: {self._usb.err_name(rc)}")

    def _send_init_once(self) -> None:
        with self._state_lock:
            if self._init_sent:
                return
            self._init_sent = True
        for frame in GIPPackets.init_sequence(self.sequence):
            try:
                self.send(frame)
            except Exception:
                break

    def _keepalive_loop(self) -> None:
        while not self._stop_event.wait(2.0):
            if not self.is_open:
                break
            with self._state_lock:
                since_rumble = time.monotonic() - self._last_rumble
            if since_rumble < 3.0:
                continue
            try:
                self.send(GIPPackets.keepalive(self.sequence))
            except Exception:
                pass

    def _read_loop(self) -> None:
        assert self._usb is not None
        buf = (ctypes.c_uint8 * 64)()
        transferred = ctypes.c_int(0)
        consecutive_errors = 0

        while not self._stop_event.is_set():
            if not self.is_open or not self._handle.value:
                break
            rc = self._usb.lib.libusb_interrupt_transfer(
                self._handle,
                self._in_endpoint,
                buf,
                64,
                ctypes.byref(transferred),
                50,
            )
            if rc == LIBUSB_SUCCESS:
                consecutive_errors = 0
                count = transferred.value
                if count > 0:
                    data = bytes(buf[:count])
                    with self._state_lock:
                        self._frames_received += 1
                    self._handle_incoming(data)
                continue

            if rc == LIBUSB_ERROR_TIMEOUT or rc == LIBUSB_ERROR_INTERRUPTED:
                continue

            if rc == LIBUSB_ERROR_NO_DEVICE:
                self._handle_disconnect()
                return

            consecutive_errors += 1
            if self.trace:
                self.trace(f"{self._ts()} read error {self._usb.err_name(rc)}")
            if consecutive_errors >= 20:
                self._handle_disconnect()
                return
            time.sleep(0.02)

    def _handle_incoming(self, raw: bytes) -> None:
        if self.trace:
            self.trace(f"{self._ts()} < {hex_string(raw)}")
        frame = GIPFrame.parse(raw)
        if frame is None:
            return

        if (frame.options & GIPOptions.CHUNK_START) != 0 and frame.chunk_offset is not None:
            with self._state_lock:
                self._chunk_totals[frame.command] = frame.chunk_offset

        if frame.needs_ack:
            with self._state_lock:
                total = self._chunk_totals.get(frame.command)
            ack = frame.acknowledgement(total_length=total)
            try:
                self._write_raw(ack.to_bytes())
            except Exception:
                pass

        if frame.command == GIPCommand.ACK:
            return

        if frame.command in (GIPCommand.VENDOR, GIPCommand.SYSTEM):
            self.inbox.push(frame)
            with self._state_lock:
                self._last_live_frame = time.monotonic()
            return

        if frame.command == GIPCommand.HELLO:
            info = DeviceInfo.from_hello(frame.payload)
            restarted = False
            with self._state_lock:
                if info is not None:
                    self.device_info = info
                self._hello_seen = True
                if self._init_sent and self._restart_expected_until is not None:
                    now = time.monotonic()
                    if now >= self._restart_expected_until:
                        self._restart_expected_until = None
                    elif now - self._last_live_frame > 2.2:
                        self._init_sent = False
                        self._restart_expected_until = None
                        restarted = True
            if restarted:
                if self.trace:
                    self.trace(f"{self._ts()} controller restarted, re-sending init")
                threading.Thread(target=self._send_init_once, daemon=True).start()
            if self.on_event:
                self.on_event(frame)
            return

        if frame.is_streaming:
            with self._state_lock:
                self._last_live_frame = time.monotonic()
        if self.on_event:
            self.on_event(frame)

    def _handle_disconnect(self) -> None:
        self._stop_event.set()
        cb = self.on_disconnect
        threading.Thread(target=self._finish_disconnect, args=(cb,), daemon=True).start()

    def _finish_disconnect(self, cb: Optional[Callable[[], None]]) -> None:
        self.close()
        if cb:
            cb()
