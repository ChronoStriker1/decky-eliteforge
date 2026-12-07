"""GIP (Gaming Input Protocol) framing and fixed packets for Xbox Elite Series 2."""

from __future__ import annotations

from dataclasses import dataclass
import threading
from typing import Optional


class GIPCommand:
    ACK = 0x01
    HELLO = 0x02
    STATUS = 0x03
    POWER = 0x05
    AUTH_DONE = 0x06
    GUIDE = 0x07
    RUMBLE = 0x09
    LED = 0x0A
    ELITE_INPUT = 0x0C
    LED_PREVIEW = 0x0E
    SYSTEM = 0x1E
    INPUT = 0x20
    VENDOR = 0x4D


class GIPOptions:
    NEEDS_ACK = 0x10
    SYSTEM = 0x20
    CHUNK_START = 0x40
    CHUNKED = 0x80


class VendorCommand:
    WRITE_PAGE = 0x01
    READ_PAGE = 0x02
    UNLOCK = 0x03
    WRITE_NAME = 0x04
    READ_NAME = 0x05
    INIT_EXTENDED = 0x07


def bytes_from_hex(hex_str: str) -> bytes:
    digits = "".join(c for c in hex_str if c in "0123456789abcdefABCDEF")
    if len(digits) % 2 != 0:
        raise ValueError("Odd number of hex digits")
    return bytes.fromhex(digits)


def hex_string(data: bytes | bytearray | list[int]) -> str:
    return " ".join(f"{b:02x}" for b in data)


@dataclass
class GIPFrame:
    command: int
    options: int
    sequence: int
    payload: bytes
    length_override: Optional[int] = None
    chunk_offset: Optional[int] = None

    @classmethod
    def parse(cls, raw: bytes | bytearray | list[int]) -> Optional["GIPFrame"]:
        data = bytes(raw)
        if len(data) < 4:
            return None

        length = 0
        shift = 0
        index = 3
        while index < len(data):
            byte = data[index]
            length |= (byte & 0x7F) << shift
            index += 1
            if (byte & 0x80) == 0:
                break
            shift += 7
            if shift > 14:
                return None
        else:
            # Ran off end before terminator byte
            if (data[-1] & 0x80) != 0:
                return None

        chunk_offset: Optional[int] = None
        if (data[1] & GIPOptions.CHUNKED) != 0:
            offset = 0
            offset_shift = 0
            terminated = False
            while index < len(data):
                byte = data[index]
                offset |= (byte & 0x7F) << offset_shift
                index += 1
                if (byte & 0x80) == 0:
                    terminated = True
                    break
                offset_shift += 7
                if offset_shift > 14:
                    return None
            if not terminated or offset > 0xFFFF:
                return None
            chunk_offset = offset

        if index + length > len(data):
            return None

        return cls(
            command=data[0],
            options=data[1],
            sequence=data[2],
            payload=data[index : index + length],
            length_override=None,
            chunk_offset=chunk_offset,
        )

    def to_bytes(self) -> bytes:
        out = bytearray([self.command & 0xFF, self.options & 0xFF, self.sequence & 0xFF])
        if self.length_override is not None:
            out.append(self.length_override & 0xFF)
            out.extend(self.payload)
            return bytes(out)

        length = len(self.payload)
        while True:
            byte = length & 0x7F
            length >>= 7
            if length > 0:
                byte |= 0x80
            out.append(byte)
            if length == 0:
                break
        out.extend(self.payload)
        return bytes(out)

    @property
    def needs_ack(self) -> bool:
        return (self.options & GIPOptions.NEEDS_ACK) != 0 and self.command != GIPCommand.ACK

    @property
    def client_id(self) -> int:
        return self.options & 0x0F

    @property
    def is_streaming(self) -> bool:
        return self.command in (GIPCommand.INPUT, GIPCommand.ELITE_INPUT, GIPCommand.STATUS)

    def acknowledgement(self, total_length: Optional[int] = None) -> "GIPFrame":
        received = len(self.payload)
        remaining = 0
        if self.chunk_offset is not None and (self.options & GIPOptions.CHUNKED) != 0:
            total = total_length if total_length is not None else self.chunk_offset
            if (self.options & GIPOptions.CHUNK_START) != 0:
                received = len(self.payload)
            else:
                received = self.chunk_offset + len(self.payload)
            remaining = max(0, total - received)

        received = min(received, 0xFFFF)
        remaining = min(remaining, 0xFFFF)
        payload = bytes(
            [
                0x00,
                self.command & 0xFF,
                self.options & (GIPOptions.SYSTEM | 0x0F),
                received & 0xFF,
                (received >> 8) & 0xFF,
                0x00,
                0x00,
                remaining & 0xFF,
                (remaining >> 8) & 0xFF,
            ]
        )
        return GIPFrame(
            command=GIPCommand.ACK,
            options=GIPOptions.SYSTEM | self.client_id,
            sequence=self.sequence,
            payload=payload,
        )

    def __str__(self) -> str:
        return hex_string(self.to_bytes())


class GIPSequence:
    """Thread-safe GIP sequence counter wrapping 255 -> 1 (0 is reserved)."""

    def __init__(self, start: int = 1) -> None:
        self._value = 1 if (start & 0xFF) == 0 else (start & 0xFF)
        self._lock = threading.Lock()

    def next(self) -> int:
        with self._lock:
            current = self._value
            self._value = 1 if self._value == 255 else self._value + 1
            return current


class GIPPackets:
    """Fixed GIP packets matching Linux xpad and the Windows Xbox Accessories app."""

    @staticmethod
    def init_sequence(seq: GIPSequence) -> list[GIPFrame]:
        return [
            GIPFrame(GIPCommand.POWER, GIPOptions.SYSTEM, seq.next(), bytes([0x00])),
            # Bluetooth -> USB transition: exact magic length byte 0x0F, 1-byte payload 0x06.
            GIPFrame(GIPCommand.POWER, GIPOptions.SYSTEM, 0x00, bytes([0x06]), length_override=0x0F),
            GIPFrame(GIPCommand.VENDOR, GIPOptions.NEEDS_ACK, seq.next(), bytes([VendorCommand.INIT_EXTENDED, 0x00])),
            GIPFrame(GIPCommand.LED, GIPOptions.SYSTEM, seq.next(), bytes([0x00, 0x01, 0x14])),
            GIPFrame(GIPCommand.AUTH_DONE, GIPOptions.SYSTEM, seq.next(), bytes([0x01, 0x00])),
            GIPPackets.led_preview_end(seq),
        ]

    @staticmethod
    def usb_to_bluetooth(seq: GIPSequence) -> GIPFrame:
        _ = seq
        return GIPFrame(GIPCommand.POWER, GIPOptions.SYSTEM, 0x00, bytes([0x00]), length_override=0x0F)

    @staticmethod
    def reload_profile(seq: GIPSequence) -> GIPFrame:
        return GIPFrame(GIPCommand.POWER, GIPOptions.SYSTEM, seq.next(), bytes([0x05]))

    @staticmethod
    def rumble(
        seq: GIPSequence,
        left_trigger: int,
        right_trigger: int,
        strong: int,
        weak: int,
    ) -> GIPFrame:
        return GIPFrame(
            GIPCommand.RUMBLE,
            0x00,
            seq.next(),
            bytes(
                [
                    0x00,
                    0x0F,
                    min(max(int(left_trigger), 0), 100),
                    min(max(int(right_trigger), 0), 100),
                    min(max(int(strong), 0), 100),
                    min(max(int(weak), 0), 100),
                    0xFF,
                    0x00,
                    0xEB,
                ]
            ),
        )

    @staticmethod
    def keepalive(seq: GIPSequence) -> GIPFrame:
        return GIPPackets.rumble(seq, 0, 0, 0, 0)

    @staticmethod
    def led_preview(seq: GIPSequence, color: Optional[tuple[int, int, int]]) -> GIPFrame:
        if color is not None:
            r, g, b = color
            payload = bytes([0x00, 0x00, r & 0xFF, g & 0xFF, b & 0xFF])
        else:
            payload = bytes([0x00, 0xFF, 0x00, 0x00, 0x00])
        return GIPFrame(GIPCommand.LED_PREVIEW, 0x00, seq.next(), payload)

    @staticmethod
    def led_preview_end(seq: GIPSequence) -> GIPFrame:
        return GIPFrame(GIPCommand.LED_PREVIEW, 0x00, seq.next(), bytes([0x01, 0x00, 0x00, 0x00, 0x00]))

    @staticmethod
    def vendor(seq: GIPSequence, payload: bytes | list[int]) -> GIPFrame:
        return GIPFrame(GIPCommand.VENDOR, GIPOptions.NEEDS_ACK, seq.next(), bytes(payload))

    @staticmethod
    def system(seq: GIPSequence, payload: bytes | list[int]) -> GIPFrame:
        return GIPFrame(GIPCommand.SYSTEM, GIPOptions.NEEDS_ACK, seq.next(), bytes(payload))
