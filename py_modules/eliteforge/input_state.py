"""Live controller input state, HELLO device info, battery status, and trigger locks."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, IntEnum
import struct
from typing import Optional


class InputButton(str, Enum):
    A = "a"
    B = "b"
    X = "x"
    Y = "y"
    DPAD_UP = "dpadUp"
    DPAD_DOWN = "dpadDown"
    DPAD_LEFT = "dpadLeft"
    DPAD_RIGHT = "dpadRight"
    LEFT_BUMPER = "leftBumper"
    RIGHT_BUMPER = "rightBumper"
    LEFT_STICK = "leftStick"
    RIGHT_STICK = "rightStick"
    VIEW = "view"
    MENU = "menu"
    GUIDE = "guide"
    PADDLE_UPPER_RIGHT = "paddleUpperRight"
    PADDLE_LOWER_RIGHT = "paddleLowerRight"
    PADDLE_UPPER_LEFT = "paddleUpperLeft"
    PADDLE_LOWER_LEFT = "paddleLowerLeft"


class TriggerStop(IntEnum):
    FULL = 0
    MID = 1
    SHORT = 2

    @property
    def label(self) -> str:
        return {
            TriggerStop.FULL: "Full",
            TriggerStop.MID: "Half",
            TriggerStop.SHORT: "Short",
        }[self]


@dataclass
class InputState:
    buttons: set[InputButton] = field(default_factory=set)
    left_trigger: int = 0
    right_trigger: int = 0
    left_stick_x: int = 0
    left_stick_y: int = 0
    right_stick_x: int = 0
    right_stick_y: int = 0
    raw_left_trigger: int = 0
    raw_right_trigger: int = 0
    raw_left_stick_x: int = 0
    raw_left_stick_y: int = 0
    raw_right_stick_x: int = 0
    raw_right_stick_y: int = 0
    active_slot: Optional[int] = None
    left_trigger_stop: Optional[TriggerStop] = None
    right_trigger_stop: Optional[TriggerStop] = None

    def apply_input(self, payload: bytes) -> None:
        if len(payload) < 14:
            return
        guide_pressed = InputButton.GUIDE in self.buttons
        self.buttons = self.decode_buttons(payload[0], payload[1])
        if guide_pressed:
            self.buttons.add(InputButton.GUIDE)
        if len(payload) >= 15:
            self.buttons |= self.decode_paddles(payload[14])
        lt, rt, lsx, lsy, rsx, rsy = struct.unpack_from("<HHhhhh", payload, 2)
        self.left_trigger = lt
        self.right_trigger = rt
        self.left_stick_x = lsx
        self.left_stick_y = lsy
        self.right_stick_x = rsx
        self.right_stick_y = rsy

    def apply_elite(self, payload: bytes) -> None:
        if len(payload) < 16:
            return
        lt, rt, lsx, lsy, rsx, rsy = struct.unpack_from("<HHhhhh", payload, 2)
        self.raw_left_trigger = lt
        self.raw_right_trigger = rt
        self.raw_left_stick_x = lsx
        self.raw_left_stick_y = lsy
        self.raw_right_stick_x = rsx
        self.raw_right_stick_y = rsy
        self.active_slot = payload[15] & 0x03
        if len(payload) >= 17:
            left_raw = payload[16] & 0x03
            right_raw = (payload[16] >> 2) & 0x03
            self.left_trigger_stop = TriggerStop(left_raw) if left_raw in (0, 1, 2) else None
            self.right_trigger_stop = TriggerStop(right_raw) if right_raw in (0, 1, 2) else None

    def apply_guide(self, payload: bytes) -> None:
        if not payload:
            return
        if payload[0] & 0x01:
            self.buttons.add(InputButton.GUIDE)
        else:
            self.buttons.discard(InputButton.GUIDE)

    @staticmethod
    def decode_buttons(b0: int, b1: int) -> set[InputButton]:
        out: set[InputButton] = set()
        for mask, btn in (
            (0x04, InputButton.MENU),
            (0x08, InputButton.VIEW),
            (0x10, InputButton.A),
            (0x20, InputButton.B),
            (0x40, InputButton.X),
            (0x80, InputButton.Y),
        ):
            if b0 & mask:
                out.add(btn)
        for mask, btn in (
            (0x01, InputButton.DPAD_UP),
            (0x02, InputButton.DPAD_DOWN),
            (0x04, InputButton.DPAD_LEFT),
            (0x08, InputButton.DPAD_RIGHT),
            (0x10, InputButton.LEFT_BUMPER),
            (0x20, InputButton.RIGHT_BUMPER),
            (0x40, InputButton.LEFT_STICK),
            (0x80, InputButton.RIGHT_STICK),
        ):
            if b1 & mask:
                out.add(btn)
        return out

    @staticmethod
    def decode_paddles(mask: int) -> set[InputButton]:
        out: set[InputButton] = set()
        if mask & 0x01:
            out.add(InputButton.PADDLE_UPPER_RIGHT)
        if mask & 0x02:
            out.add(InputButton.PADDLE_LOWER_RIGHT)
        if mask & 0x04:
            out.add(InputButton.PADDLE_UPPER_LEFT)
        if mask & 0x08:
            out.add(InputButton.PADDLE_LOWER_LEFT)
        return out

    def to_dict(self) -> dict:
        return {
            "buttons": sorted(b.value for b in self.buttons),
            "leftTrigger": self.left_trigger,
            "rightTrigger": self.right_trigger,
            "leftStickX": self.left_stick_x,
            "leftStickY": self.left_stick_y,
            "rightStickX": self.right_stick_x,
            "rightStickY": self.right_stick_y,
            "rawLeftTrigger": self.raw_left_trigger,
            "rawRightTrigger": self.raw_right_trigger,
            "rawLeftStickX": self.raw_left_stick_x,
            "rawLeftStickY": self.raw_left_stick_y,
            "rawRightStickX": self.raw_right_stick_x,
            "rawRightStickY": self.raw_right_stick_y,
            "activeSlot": self.active_slot,
            "leftTriggerStop": self.left_trigger_stop.label if self.left_trigger_stop is not None else None,
            "rightTriggerStop": self.right_trigger_stop.label if self.right_trigger_stop is not None else None,
            "leftTriggerStopCode": int(self.left_trigger_stop) if self.left_trigger_stop is not None else None,
            "rightTriggerStopCode": int(self.right_trigger_stop) if self.right_trigger_stop is not None else None,
        }


@dataclass(frozen=True)
class DeviceInfo:
    device_id: str
    vendor_id: int
    product_id: int
    firmware: str
    hardware: str

    @classmethod
    def from_hello(cls, payload: bytes) -> Optional["DeviceInfo"]:
        if len(payload) < 28:
            return None
        dev_id = "".join(f"{b:02X}" for b in reversed(payload[0:8]))
        vid, pid, fw0, fw1, fw2, fw3, hw0, hw1, hw2, hw3 = struct.unpack_from("<HHHHHHHHHH", payload, 8)
        return cls(
            device_id=dev_id,
            vendor_id=vid,
            product_id=pid,
            firmware=f"{fw0}.{fw1}.{fw2}.{fw3}",
            hardware=f"{hw0}.{hw1}.{hw2}.{hw3}",
        )

    def to_dict(self) -> dict:
        return {
            "deviceId": self.device_id,
            "vendorId": self.vendor_id,
            "productId": self.product_id,
            "firmware": self.firmware,
            "hardware": self.hardware,
        }


@dataclass(frozen=True)
class BatteryStatus:
    level: int  # 0=critical, 1=low, 2=medium, 3=full

    @classmethod
    def from_status(cls, payload: bytes) -> Optional["BatteryStatus"]:
        if not payload:
            return None
        return cls(level=payload[0] & 0x03)

    @property
    def label(self) -> str:
        return {0: "Critical", 1: "Low", 2: "Medium", 3: "Full"}.get(self.level, "Full")

    def to_dict(self) -> dict:
        return {"level": self.level, "label": self.label}
