"""Control enums, keyboard HID usages, assignments, and raw page layout constants."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, IntEnum
from typing import Optional

from .gip import bytes_from_hex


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

    @property
    def label(self) -> str:
        return _BUTTON_LABELS[self]

    @property
    def short_label(self) -> str:
        return _BUTTON_SHORT_LABELS[self]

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

_BUTTON_LABELS = {
    GamepadButton.A: "A",
    GamepadButton.B: "B",
    GamepadButton.X: "X",
    GamepadButton.Y: "Y",
    GamepadButton.DPAD_UP: "D-pad Up",
    GamepadButton.DPAD_DOWN: "D-pad Down",
    GamepadButton.DPAD_LEFT: "D-pad Left",
    GamepadButton.DPAD_RIGHT: "D-pad Right",
    GamepadButton.LEFT_BUMPER: "Left Bumper",
    GamepadButton.RIGHT_BUMPER: "Right Bumper",
    GamepadButton.LEFT_STICK: "Left Stick Click",
    GamepadButton.RIGHT_STICK: "Right Stick Click",
}

_BUTTON_SHORT_LABELS = {
    GamepadButton.A: "A",
    GamepadButton.B: "B",
    GamepadButton.X: "X",
    GamepadButton.Y: "Y",
    GamepadButton.DPAD_UP: "↑",
    GamepadButton.DPAD_DOWN: "↓",
    GamepadButton.DPAD_LEFT: "←",
    GamepadButton.DPAD_RIGHT: "→",
    GamepadButton.LEFT_BUMPER: "LB",
    GamepadButton.RIGHT_BUMPER: "RB",
    GamepadButton.LEFT_STICK: "LS",
    GamepadButton.RIGHT_STICK: "RS",
}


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
    def is_paddle(self) -> bool:
        return self in PADDLE_CONTROLS

    @property
    def is_trigger(self) -> bool:
        return self in TRIGGER_CONTROLS

    @property
    def mapping_offset(self) -> int:
        return _CONTROL_OFFSETS[self]

    @property
    def label(self) -> str:
        return _CONTROL_LABELS[self]

    @property
    def short_label(self) -> str:
        return _CONTROL_SHORT_LABELS[self]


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

_CONTROL_NATIVE = {
    RemappableControl.A: GamepadButton.A,
    RemappableControl.B: GamepadButton.B,
    RemappableControl.X: GamepadButton.X,
    RemappableControl.Y: GamepadButton.Y,
    RemappableControl.DPAD_UP: GamepadButton.DPAD_UP,
    RemappableControl.DPAD_DOWN: GamepadButton.DPAD_DOWN,
    RemappableControl.DPAD_LEFT: GamepadButton.DPAD_LEFT,
    RemappableControl.DPAD_RIGHT: GamepadButton.DPAD_RIGHT,
    RemappableControl.LEFT_BUMPER: GamepadButton.LEFT_BUMPER,
    RemappableControl.RIGHT_BUMPER: GamepadButton.RIGHT_BUMPER,
    RemappableControl.LEFT_STICK: GamepadButton.LEFT_STICK,
    RemappableControl.RIGHT_STICK: GamepadButton.RIGHT_STICK,
}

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

_CONTROL_LABELS = {
    RemappableControl.LEFT_TRIGGER: "Left Trigger",
    RemappableControl.RIGHT_TRIGGER: "Right Trigger",
    RemappableControl.PADDLE_UPPER_RIGHT: "P1 (Upper Right Paddle)",
    RemappableControl.PADDLE_LOWER_RIGHT: "P2 (Lower Right Paddle)",
    RemappableControl.PADDLE_UPPER_LEFT: "P3 (Upper Left Paddle)",
    RemappableControl.PADDLE_LOWER_LEFT: "P4 (Lower Left Paddle)",
    **{c: b.label for c, b in _CONTROL_NATIVE.items()},
}

_CONTROL_SHORT_LABELS = {
    RemappableControl.LEFT_TRIGGER: "LT",
    RemappableControl.RIGHT_TRIGGER: "RT",
    RemappableControl.PADDLE_UPPER_RIGHT: "P1",
    RemappableControl.PADDLE_LOWER_RIGHT: "P2",
    RemappableControl.PADDLE_UPPER_LEFT: "P3",
    RemappableControl.PADDLE_LOWER_LEFT: "P4",
    **{c: b.short_label for c, b in _CONTROL_NATIVE.items()},
}


def _build_keyboard_names() -> dict[int, str]:
    table: dict[int, str] = {}
    for idx, ch in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ"):
        table[0x04 + idx] = ch
    for idx, ch in enumerate("1234567890"):
        table[0x1E + idx] = ch
    table.update(
        {
            0x28: "Return",
            0x29: "Escape",
            0x2A: "Backspace",
            0x2B: "Tab",
            0x2C: "Space",
            0x2D: "-",
            0x2E: "=",
            0x2F: "[",
            0x30: "]",
            0x31: "\\",
            0x33: ";",
            0x34: "'",
            0x35: "`",
            0x36: ",",
            0x37: ".",
            0x38: "/",
            0x39: "Caps Lock",
            0x46: "Print Screen",
            0x47: "Scroll Lock",
            0x48: "Pause",
            0x49: "Insert",
            0x4A: "Home",
            0x4B: "Page Up",
            0x4C: "Delete",
            0x4D: "End",
            0x4E: "Page Down",
            0x4F: "Right Arrow",
            0x50: "Left Arrow",
            0x51: "Down Arrow",
            0x52: "Up Arrow",
            0x53: "Num Lock",
            0x54: "Keypad /",
            0x55: "Keypad *",
            0x56: "Keypad -",
            0x57: "Keypad +",
            0x58: "Keypad Enter",
            0x59: "Keypad 1",
            0x5A: "Keypad 2",
            0x5B: "Keypad 3",
            0x5C: "Keypad 4",
            0x5D: "Keypad 5",
            0x5E: "Keypad 6",
            0x5F: "Keypad 7",
            0x60: "Keypad 8",
            0x61: "Keypad 9",
            0x62: "Keypad 0",
            0x63: "Keypad .",
            0x65: "Menu",
            0xE0: "Left Control",
            0xE1: "Left Shift",
            0xE2: "Left Alt",
            0xE3: "Left Windows",
            0xE4: "Right Control",
            0xE5: "Right Shift",
            0xE6: "Right Alt",
            0xE7: "Right Windows",
        }
    )
    for idx in range(12):
        table[0x3A + idx] = f"F{idx + 1}"
    return table


KEYBOARD_NAMES: dict[int, str] = _build_keyboard_names()


@dataclass(frozen=True)
class KeyboardKey:
    usage: int

    @property
    def label(self) -> str:
        return KEYBOARD_NAMES.get(self.usage, f"Key 0x{self.usage:02X}")

    @classmethod
    def all_keys(cls) -> list["KeyboardKey"]:
        return [cls(u) for u in sorted(KEYBOARD_NAMES.keys())]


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

    @property
    def label(self) -> str:
        if self.kind == "standard":
            return "Default"
        if self.kind == "disabled":
            return "Unmapped"
        if self.kind == "shift":
            return "Shift"
        if self.kind == "button" and self.button is not None:
            return self.button.label
        if self.kind == "key" and self.key is not None:
            return f"Key: {self.key.label}"
        return "Default"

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

    DEFAULT_PAGE = bytes_from_hex(
        "11 05 07 04 06 04 05 06 07 08 09 0a 0b 0c 0d 0e 0f 00 00 00 00 00 00 00 00 00 00 00 64 64 64 64 "
        "ff 00 ff 00 00 00 ff 00 ff 00 00 00 64 ff 00 00 00 30 30 00 00 00 00 00"
    )


class CurvesLayout:
    SIZE = 43
    CURVE_OFFSETS = (1, 7, 13, 19)  # LX, LY, RX, RY
    INVERSION = 27  # bit 0: left Y, bit 1: right Y

    DEFAULT_PAGE = bytes_from_hex(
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
