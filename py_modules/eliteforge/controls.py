"""Control enums, keyboard HID usages, assignments, and raw page layout constants."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, IntEnum
from typing import Optional


class GamepadButton(IntEnum):
    A = 0x04
    B = 0x05
    X = 0x06
    Y = 0x07
    DPAD_UP = 0x08
    DPAD_DOWN = 0x09
    DPAD_LEFT = 0x0A
    DPAD_RIGHT = 0x0B
    LEFT_BUMPER = 0x0C
    RIGHT_BUMPER = 0x0D
    LEFT_STICK = 0x0E
    RIGHT_STICK = 0x0F

    @property
    def key(self) -> str:
        return _BUTTON_KEYS[self]

    @classmethod
    def from_key(cls, key: str) -> "GamepadButton":
        return _KEY_TO_BUTTON[key]


_BUTTON_KEYS = {
    GamepadButton.A: "a",
    GamepadButton.B: "b",
    GamepadButton.X: "x",
    GamepadButton.Y: "y",
    GamepadButton.DPAD_UP: "dpadUp",
    GamepadButton.DPAD_DOWN: "dpadDown",
    GamepadButton.DPAD_LEFT: "dpadLeft",
    GamepadButton.DPAD_RIGHT: "dpadRight",
    GamepadButton.LEFT_BUMPER: "leftBumper",
    GamepadButton.RIGHT_BUMPER: "rightBumper",
    GamepadButton.LEFT_STICK: "leftStick",
    GamepadButton.RIGHT_STICK: "rightStick",
}
_KEY_TO_BUTTON = {v: k for k, v in _BUTTON_KEYS.items()}


class RemappableControl(str, Enum):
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
    LEFT_TRIGGER = "leftTrigger"
    RIGHT_TRIGGER = "rightTrigger"
    PADDLE_UPPER_RIGHT = "paddleUpperRight"
    PADDLE_LOWER_RIGHT = "paddleLowerRight"
    PADDLE_UPPER_LEFT = "paddleUpperLeft"
    PADDLE_LOWER_LEFT = "paddleLowerLeft"

    @property
    def native_button(self) -> Optional[GamepadButton]:
        return _CONTROL_NATIVE.get(self)

    @property
    def is_trigger(self) -> bool:
        return self in TRIGGER_CONTROLS

    @property
    def mapping_offset(self) -> int:
        return _CONTROL_OFFSETS[self]


BUTTON_CONTROLS: tuple[RemappableControl, ...] = (
    RemappableControl.A,
    RemappableControl.B,
    RemappableControl.X,
    RemappableControl.Y,
    RemappableControl.DPAD_UP,
    RemappableControl.DPAD_DOWN,
    RemappableControl.DPAD_LEFT,
    RemappableControl.DPAD_RIGHT,
    RemappableControl.LEFT_BUMPER,
    RemappableControl.RIGHT_BUMPER,
    RemappableControl.LEFT_STICK,
    RemappableControl.RIGHT_STICK,
)

PADDLE_CONTROLS: tuple[RemappableControl, ...] = (
    RemappableControl.PADDLE_UPPER_RIGHT,
    RemappableControl.PADDLE_LOWER_RIGHT,
    RemappableControl.PADDLE_UPPER_LEFT,
    RemappableControl.PADDLE_LOWER_LEFT,
)

TRIGGER_CONTROLS: tuple[RemappableControl, ...] = (
    RemappableControl.LEFT_TRIGGER,
    RemappableControl.RIGHT_TRIGGER,
)

_CONTROL_NATIVE = {c: GamepadButton[c.name] for c in BUTTON_CONTROLS}

_CONTROL_OFFSETS = {
    RemappableControl.PADDLE_UPPER_RIGHT: 1,
    RemappableControl.PADDLE_LOWER_RIGHT: 2,
    RemappableControl.PADDLE_UPPER_LEFT: 3,
    RemappableControl.PADDLE_LOWER_LEFT: 4,
    RemappableControl.A: 5,
    RemappableControl.B: 6,
    RemappableControl.X: 7,
    RemappableControl.Y: 8,
    RemappableControl.DPAD_UP: 9,
    RemappableControl.DPAD_DOWN: 10,
    RemappableControl.DPAD_LEFT: 11,
    RemappableControl.DPAD_RIGHT: 12,
    RemappableControl.LEFT_BUMPER: 13,
    RemappableControl.RIGHT_BUMPER: 14,
    RemappableControl.LEFT_STICK: 15,
    RemappableControl.RIGHT_STICK: 16,
    RemappableControl.LEFT_TRIGGER: 17,
    RemappableControl.RIGHT_TRIGGER: 18,
}


@dataclass(frozen=True)
class KeyboardKey:
    usage: int


@dataclass(frozen=True)
class Assignment:
    kind: str  # "standard", "disabled", "shift", "button", "key"
    button: Optional[GamepadButton] = None
    key: Optional[KeyboardKey] = None

    @classmethod
    def standard(cls) -> "Assignment":
        return cls("standard")

    @classmethod
    def disabled(cls) -> "Assignment":
        return cls("disabled")

    @classmethod
    def shift(cls) -> "Assignment":
        return cls("shift")

    @classmethod
    def from_button(cls, button: GamepadButton) -> "Assignment":
        return cls("button", button=button)

    @classmethod
    def from_key(cls, key: KeyboardKey) -> "Assignment":
        return cls("key", key=key)

    def to_dict(self) -> dict:
        if self.kind == "button" and self.button is not None:
            return {"kind": "button", "button": self.button.key, "code": int(self.button)}
        if self.kind == "key" and self.key is not None:
            return {"kind": "key", "usage": self.key.usage}
        return {"kind": self.kind}

    @classmethod
    def from_dict(cls, data: dict) -> "Assignment":
        # Supports both our clean Decky JSON and Swift Codable JSON from macOS EliteForge!
        if "kind" in data:
            kind = data["kind"]
            if kind == "standard":
                return cls.standard()
            if kind == "disabled":
                return cls.disabled()
            if kind == "shift":
                return cls.shift()
            if kind == "button":
                if "button" in data and isinstance(data["button"], str):
                    return cls.from_button(GamepadButton.from_key(data["button"]))
                return cls.from_button(GamepadButton(int(data["code"])))
            if kind == "key":
                return cls.from_key(KeyboardKey(int(data["usage"])))
        # Swift Codable format: {"standard":{}}, {"disabled":{}}, {"shift":{}}, {"button":{"_0":5}}, {"key":{"_0":{"usage":9}}}
        if "standard" in data:
            return cls.standard()
        if "disabled" in data:
            return cls.disabled()
        if "shift" in data:
            return cls.shift()
        if "button" in data:
            val = data["button"]
            code = val["_0"] if isinstance(val, dict) else val
            return cls.from_button(GamepadButton(int(code)))
        if "key" in data:
            val = data["key"]
            inner = val["_0"] if isinstance(val, dict) else val
            usage = inner["usage"] if isinstance(inner, dict) else inner
            return cls.from_key(KeyboardKey(int(usage)))
        raise ValueError(f"Unknown assignment format: {data!r}")


class MappingLayout:
    SIZE = 56
    PADDLE_OFFSETS = (1, 2, 3, 4)
    # Accessories app defaults: P1 B, P2 Y, P3 A, P4 X (05 07 04 06)
    DEFAULT_PADDLE_OUTPUTS = (0x05, 0x07, 0x04, 0x06)

    CODE_DISABLED = 0x00
    CODE_SHIFT = 0x01

    RUMBLE_INTENSITY = 28  # [weak, strong, right trigger, left trigger], 0-100
    LEFT_TRIGGER_RANGE = 32  # low byte of u16 LE
    RIGHT_TRIGGER_RANGE = 38  # low byte of u16 LE
    BRIGHTNESS = 44
    COLOR_FLAG = 45  # 0xFF default white, 0x00 custom color
    COLOR = 46  # R, G, B
    KEYBOARD_FLAGS = 55  # bit 6 (0x40) for LT, bit 7 (0x80) for RT
    LEFT_TRIGGER_KEYBOARD_FLAG = 0x40
    RIGHT_TRIGGER_KEYBOARD_FLAG = 0x80
    TRIGGER_KEYBOARD_FLAGS = {
        RemappableControl.LEFT_TRIGGER: LEFT_TRIGGER_KEYBOARD_FLAG,
        RemappableControl.RIGHT_TRIGGER: RIGHT_TRIGGER_KEYBOARD_FLAG,
    }

    DEFAULT_PAGE = bytes.fromhex(
        "11 05 07 04 06 04 05 06 07 08 09 0a 0b 0c 0d 0e 0f 00 00 00 00 00 00 00 00 00 00 00 64 64 64 64 "
        "ff 00 ff 00 00 00 ff 00 ff 00 00 00 64 ff 00 00 00 30 30 00 00 00 00 00"
    )


class CurvesLayout:
    SIZE = 43
    CURVE_OFFSETS = (1, 7, 13, 19)  # LX, LY, RX, RY
    INVERSION = 27  # bit 0: left Y, bit 1: right Y

    DEFAULT_PAGE = bytes.fromhex(
        "11 2b 2b 7f 7f bf bf 2b 2b 7f 7f bf bf 2b 2b 7f 7f bf bf 2b 2b 7f 7f bf bf "
        "00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"
    )


@dataclass(frozen=True)
class PageAddresses:
    normal_mapping: int
    normal_curves: int
    shift_mapping: int
    shift_curves: int


class ProfilePages:
    @staticmethod
    def addresses(slot: int) -> Optional[PageAddresses]:
        if slot not in (1, 2, 3):
            return None
        base = 0x20 + (slot - 1) * 2
        return PageAddresses(
            normal_mapping=base,
            normal_curves=base + 1,
            shift_mapping=base + 6,
            shift_curves=base + 7,
        )
