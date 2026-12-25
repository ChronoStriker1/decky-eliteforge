"""Elite Series 2 profile model and binary page codec (100% compatible with EliteForge)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import math
from typing import Optional
import uuid

from .controls import (
    BUTTON_CONTROLS,
    PADDLE_CONTROLS,
    TRIGGER_CONTROLS,
    Assignment,
    CurvesLayout,
    GamepadButton,
    KeyboardKey,
    MappingLayout,
    RemappableControl,
)


def _round_half_up(value: float) -> int:
    return int(math.floor(value + 0.5))


@dataclass(frozen=True)
class RGBColor:
    red: int
    green: int
    blue: int

    def __post_init__(self) -> None:
        object.__setattr__(self, "red", max(0, min(int(self.red), 255)))
        object.__setattr__(self, "green", max(0, min(int(self.green), 255)))
        object.__setattr__(self, "blue", max(0, min(int(self.blue), 255)))

    def scaled(self, brightness: int) -> "RGBColor":
        factor = max(0, min(int(brightness), 100)) / 100.0
        return RGBColor(
            int(self.red * factor),
            int(self.green * factor),
            int(self.blue * factor),
        )

    def to_dict(self) -> dict:
        return {"red": self.red, "green": self.green, "blue": self.blue}

    @classmethod
    def from_dict(cls, data: dict) -> "RGBColor":
        return cls(int(data["red"]), int(data["green"]), int(data["blue"]))


@dataclass(frozen=True)
class CurvePoint:
    x: int
    y: int

    def __post_init__(self) -> None:
        object.__setattr__(self, "x", max(0, min(int(self.x), 255)))
        object.__setattr__(self, "y", max(0, min(int(self.y), 255)))

    def to_dict(self) -> dict:
        return {"x": self.x, "y": self.y}

    @classmethod
    def from_dict(cls, data: dict) -> "CurvePoint":
        return cls(int(data["x"]), int(data["y"]))


@dataclass(frozen=True)
class StickCurve:
    points: tuple[CurvePoint, CurvePoint, CurvePoint]

    def __post_init__(self) -> None:
        pts = tuple(self.points)
        if len(pts) != 3:
            raise ValueError(f"A stick curve needs exactly 3 points, found {len(pts)}.")
        object.__setattr__(self, "points", pts)

    @classmethod
    def from_bytes(cls, data: bytes | bytearray | list[int]) -> "StickCurve":
        b = bytes(data)
        if len(b) != 6:
            raise ValueError(f"Expected 6 bytes for stick curve, got {len(b)}")
        return cls(
            (
                CurvePoint(b[0], b[1]),
                CurvePoint(b[2], b[3]),
                CurvePoint(b[4], b[5]),
            )
        )

    def to_bytes(self) -> bytes:
        out = bytearray()
        for pt in self.points:
            out.append(pt.x)
            out.append(pt.y)
        return bytes(out)

    def to_dict(self) -> dict:
        return {"points": [p.to_dict() for p in self.points]}

    @classmethod
    def from_dict(cls, data: dict) -> "StickCurve":
        return cls(tuple(CurvePoint.from_dict(p) for p in data["points"]))  # type: ignore[arg-type]


class CurvePreset(str, Enum):
    STANDARD = "standard"
    AGGRESSIVE = "aggressive"
    INSTANT = "instant"
    DELAY = "delay"
    SMOOTH = "smooth"

    @property
    def curve(self) -> StickCurve:
        raw = {
            CurvePreset.STANDARD: bytes([0x2B, 0x2B, 0x7F, 0x7F, 0xBF, 0xBF]),
            CurvePreset.AGGRESSIVE: bytes([0x2B, 0x50, 0x7F, 0xA8, 0xBF, 0xDC]),
            CurvePreset.INSTANT: bytes([0x10, 0x60, 0x40, 0xC0, 0x80, 0xF0]),
            CurvePreset.DELAY: bytes([0x2B, 0x10, 0x7F, 0x50, 0xBF, 0xA0]),
            CurvePreset.SMOOTH: bytes([0x40, 0x20, 0x7F, 0x7F, 0xBF, 0xDF]),
        }[self]
        return StickCurve.from_bytes(raw)


@dataclass
class StickSettings:
    MAX_DEAD_ZONE = 102
    RECOMMENDED_DEAD_ZONE = 28

    curve: StickCurve = field(default_factory=lambda: CurvePreset.STANDARD.curve)
    invert_y: bool = False

    @classmethod
    def recommended(cls) -> "StickSettings":
        s = cls()
        s.dead_zone = cls.RECOMMENDED_DEAD_ZONE
        return s

    @property
    def dead_zone(self) -> int:
        return self.curve.points[0].x if self.curve.points[0].y == 0 else 0

    @dead_zone.setter
    def dead_zone(self, new_value: int) -> None:
        base_curve = self.preset.curve if self.preset is not None else self.curve
        self.curve = self.curve_with_dead_zone(base_curve, int(new_value))

    @property
    def preset(self) -> Optional[CurvePreset]:
        zone = self.dead_zone
        for preset in CurvePreset:
            if self.curve_with_dead_zone(preset.curve, zone) == self.curve:
                return preset
        return None

    @classmethod
    def curve_with_dead_zone(cls, curve: StickCurve, zone: int) -> StickCurve:
        points = list(curve.points)
        zone = max(0, min(int(zone), cls.MAX_DEAD_ZONE))
        if zone == 0:
            if points[0].y != 0:
                return curve
            points[0] = CurvePoint(max(1, points[1].x // 2), max(1, points[1].y // 2))
        else:
            x0 = zone
            x1 = points[1].x
            x2 = points[2].x
            if x1 <= x0:
                x1 = max((x0 + x2) // 2, x0 + 1)
            x1 = min(x1, 253)
            x2 = min(max(x2, x1 + 1), 254)
            points[0] = CurvePoint(zone, 0)
            points[1] = CurvePoint(x1, max(points[1].y, 1))
            points[2] = CurvePoint(x2, points[2].y)
        return StickCurve((points[0], points[1], points[2]))

    @property
    def dead_zone_percent(self) -> int:
        return _round_half_up(self.dead_zone / 255.0 * 100.0)

    def to_dict(self) -> dict:
        return {
            "curve": self.curve.to_dict(),
            "invertY": self.invert_y,
            "deadZone": self.dead_zone,
            "deadZonePercent": self.dead_zone_percent,
            "preset": self.preset.value if self.preset else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "StickSettings":
        return cls(
            curve=StickCurve.from_dict(data["curve"]),
            invert_y=bool(data.get("invertY", False)),
        )


@dataclass
class TriggerSettings:
    range: int = 0xFF

    def __post_init__(self) -> None:
        self.range = max(0, min(int(self.range), 255))

    @property
    def range_percent(self) -> int:
        return _round_half_up(self.range / 255.0 * 100.0)

    def to_dict(self) -> dict:
        return {"range": self.range, "rangePercent": self.range_percent}

    @classmethod
    def from_dict(cls, data: dict) -> "TriggerSettings":
        return cls(range=int(data.get("range", 0xFF)))


@dataclass
class VibrationSettings:
    left_grip: int = 100
    right_grip: int = 100
    left_trigger: int = 100
    right_trigger: int = 100

    def __post_init__(self) -> None:
        self.left_grip = max(0, min(int(self.left_grip), 100))
        self.right_grip = max(0, min(int(self.right_grip), 100))
        self.left_trigger = max(0, min(int(self.left_trigger), 100))
        self.right_trigger = max(0, min(int(self.right_trigger), 100))

    def to_dict(self) -> dict:
        return {
            "leftGrip": self.left_grip,
            "rightGrip": self.right_grip,
            "leftTrigger": self.left_trigger,
            "rightTrigger": self.right_trigger,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "VibrationSettings":
        return cls(
            left_grip=int(data.get("leftGrip", 100)),
            right_grip=int(data.get("rightGrip", 100)),
            left_trigger=int(data.get("leftTrigger", 100)),
            right_trigger=int(data.get("rightTrigger", 100)),
        )


@dataclass
class LightSettings:
    brightness: int = 100
    color: Optional[RGBColor] = None

    def __post_init__(self) -> None:
        self.brightness = max(0, min(int(self.brightness), 100))

    def to_dict(self) -> dict:
        return {
            "brightness": self.brightness,
            "color": self.color.to_dict() if self.color is not None else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "LightSettings":
        color_data = data.get("color")
        return cls(
            brightness=int(data.get("brightness", 100)),
            color=RGBColor.from_dict(color_data) if isinstance(color_data, dict) else None,
        )


@dataclass
class SlotPages:
    normal_mapping: bytes
    normal_curves: bytes
    shift_mapping: bytes
    shift_curves: bytes

    def __post_init__(self) -> None:
        self.normal_mapping = bytes(self.normal_mapping)
        self.normal_curves = bytes(self.normal_curves)
        self.shift_mapping = bytes(self.shift_mapping)
        self.shift_curves = bytes(self.shift_curves)

    @classmethod
    def factory_default(cls) -> "SlotPages":
        return cls(
            normal_mapping=MappingLayout.DEFAULT_PAGE,
            normal_curves=CurvesLayout.DEFAULT_PAGE,
            shift_mapping=MappingLayout.DEFAULT_PAGE,
            shift_curves=CurvesLayout.DEFAULT_PAGE,
        )

    @property
    def is_valid(self) -> bool:
        return (
            len(self.normal_mapping) == MappingLayout.SIZE
            and len(self.shift_mapping) == MappingLayout.SIZE
            and len(self.normal_curves) == CurvesLayout.SIZE
            and len(self.shift_curves) == CurvesLayout.SIZE
        )

    @property
    def is_blank(self) -> bool:
        return (
            len(self.normal_mapping) > 0
            and (self.normal_mapping[0] & ProfileCodec.SAVED_FLAG) == 0
        )

    def to_dict(self) -> dict:
        return {
            "normalMapping": list(self.normal_mapping),
            "normalCurves": list(self.normal_curves),
            "shiftMapping": list(self.shift_mapping),
            "shiftCurves": list(self.shift_curves),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SlotPages":
        return cls(
            normal_mapping=bytes(data["normalMapping"]),
            normal_curves=bytes(data["normalCurves"]),
            shift_mapping=bytes(data["shiftMapping"]),
            shift_curves=bytes(data["shiftCurves"]),
        )


@dataclass
class EliteProfile:
    name: str
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    modified: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    buttons: dict[RemappableControl, Assignment] = field(default_factory=dict)
    shift_buttons: dict[RemappableControl, Assignment] = field(default_factory=dict)
    left_stick: StickSettings = field(default_factory=StickSettings)
    right_stick: StickSettings = field(default_factory=StickSettings)
    left_trigger: TriggerSettings = field(default_factory=TriggerSettings)
    right_trigger: TriggerSettings = field(default_factory=TriggerSettings)
    vibration: VibrationSettings = field(default_factory=VibrationSettings)
    light: LightSettings = field(default_factory=LightSettings)
    base_pages: SlotPages = field(default_factory=SlotPages.factory_default)

    @property
    def has_default_settings(self) -> bool:
        return (
            not self.buttons
            and not self.shift_buttons
            and self.left_stick == StickSettings.recommended()
            and self.right_stick == StickSettings.recommended()
            and self.left_trigger == TriggerSettings()
            and self.right_trigger == TriggerSettings()
            and self.vibration == VibrationSettings()
            and self.light == LightSettings()
        )

    @property
    def shift_control(self) -> Optional[RemappableControl]:
        for control in RemappableControl:
            if self.buttons.get(control) == Assignment.shift():
                return control
        return None

    @classmethod
    def factory_default(cls, name: str = "New profile") -> "EliteProfile":
        return cls(
            name=name,
            left_stick=StickSettings.recommended(),
            right_stick=StickSettings.recommended(),
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "modified": self.modified,
            "buttons": {k.value: v.to_dict() for k, v in self.buttons.items()},
            "shiftButtons": {k.value: v.to_dict() for k, v in self.shift_buttons.items()},
            "leftStick": self.left_stick.to_dict(),
            "rightStick": self.right_stick.to_dict(),
            "leftTrigger": self.left_trigger.to_dict(),
            "rightTrigger": self.right_trigger.to_dict(),
            "vibration": self.vibration.to_dict(),
            "light": self.light.to_dict(),
            "basePages": self.base_pages.to_dict(),
            "hasDefaultSettings": self.has_default_settings,
            "shiftControl": self.shift_control.value if self.shift_control else None,
        }

    @classmethod
    def from_dict(cls, data: dict, *, allow_legacy_disabled_triggers: bool = True) -> "EliteProfile":
        def parse_layer(key: str) -> dict[RemappableControl, Assignment]:
            layer: dict[RemappableControl, Assignment] = {}
            for k, v in (data.get(key) or {}).items():
                ctrl = RemappableControl(k)
                asgn = Assignment.from_dict(v)
                if ctrl.is_trigger and asgn.kind == "disabled":
                    if not allow_legacy_disabled_triggers:
                        raise CodecError("Triggers cannot be set to Unmapped (Off) on the Elite Series 2; use Default instead.")
                    continue
                if asgn.kind != "standard":
                    layer[ctrl] = asgn
            return layer

        buttons = parse_layer("buttons")
        shift_buttons = parse_layer("shiftButtons")

        base_pages_raw = data.get("basePages")
        base_pages = SlotPages.from_dict(base_pages_raw) if isinstance(base_pages_raw, dict) else SlotPages.factory_default()

        modified = data.get("modified")
        if not isinstance(modified, str):
            modified = datetime.now(timezone.utc).isoformat()

        return cls(
            id=str(data.get("id") or uuid.uuid4()),
            name=str(data.get("name") or "Profile"),
            modified=modified,
            buttons=buttons,
            shift_buttons=shift_buttons,
            left_stick=StickSettings.from_dict(data["leftStick"]) if "leftStick" in data else StickSettings(),
            right_stick=StickSettings.from_dict(data["rightStick"]) if "rightStick" in data else StickSettings(),
            left_trigger=TriggerSettings.from_dict(data["leftTrigger"]) if "leftTrigger" in data else TriggerSettings(),
            right_trigger=TriggerSettings.from_dict(data["rightTrigger"]) if "rightTrigger" in data else TriggerSettings(),
            vibration=VibrationSettings.from_dict(data["vibration"]) if "vibration" in data else VibrationSettings(),
            light=LightSettings.from_dict(data["light"]) if "light" in data else LightSettings(),
            base_pages=base_pages,
        )


class CodecError(ValueError):
    pass


class ProfileCodec:
    SAVED_FLAG = 0x01

    @classmethod
    def decode(cls, pages: SlotPages, name: str) -> EliteProfile:
        if not pages.is_valid:
            raise CodecError("The controller returned profile pages of an unexpected size.")
        normal = pages.normal_mapping
        curves = pages.normal_curves
        rumble = MappingLayout.RUMBLE_INTENSITY

        light = LightSettings(brightness=normal[MappingLayout.BRIGHTNESS])
        if normal[MappingLayout.COLOR_FLAG] != 0xFF:
            c = MappingLayout.COLOR
            light.color = RGBColor(normal[c], normal[c + 1], normal[c + 2])

        inversion = curves[CurvesLayout.INVERSION]
        return EliteProfile(
            name=name,
            buttons=cls.decode_assignments(normal),
            shift_buttons=cls.decode_assignments(pages.shift_mapping),
            left_stick=StickSettings(
                curve=StickCurve.from_bytes(curves[1:7]),
                invert_y=(inversion & 0x01) != 0,
            ),
            right_stick=StickSettings(
                curve=StickCurve.from_bytes(curves[13:19]),
                invert_y=(inversion & 0x02) != 0,
            ),
            left_trigger=TriggerSettings(range=normal[MappingLayout.LEFT_TRIGGER_RANGE]),
            right_trigger=TriggerSettings(range=normal[MappingLayout.RIGHT_TRIGGER_RANGE]),
            vibration=VibrationSettings(
                left_grip=normal[rumble + 1],
                right_grip=normal[rumble],
                left_trigger=normal[rumble + 3],
                right_trigger=normal[rumble + 2],
            ),
            light=light,
            base_pages=pages,
        )

    @classmethod
    def encode(cls, profile: EliteProfile) -> SlotPages:
        base = profile.base_pages if profile.base_pages.is_valid else SlotPages.factory_default()

        def mark_saved(page: bytearray) -> bytes:
            page[0] |= cls.SAVED_FLAG
            return bytes(page)

        return SlotPages(
            normal_mapping=mark_saved(cls.encode_mapping(base.normal_mapping, profile, profile.buttons)),
            normal_curves=mark_saved(cls.encode_curves(base.normal_curves, profile)),
            shift_mapping=mark_saved(cls.encode_mapping(base.shift_mapping, profile, profile.shift_buttons)),
            shift_curves=mark_saved(cls.encode_curves(base.shift_curves, profile)),
        )

    @classmethod
    def decode_assignments(cls, page: bytes) -> dict[RemappableControl, Assignment]:
        result: dict[RemappableControl, Assignment] = {}
        keyboard_flags = page[MappingLayout.KEYBOARD_FLAGS]

        for idx, control in enumerate(PADDLE_CONTROLS):
            code = page[control.mapping_offset]
            if code == MappingLayout.DEFAULT_PADDLE_OUTPUTS[idx]:
                continue
            result[control] = cls.assignment_for_code(code)

        for control in BUTTON_CONTROLS:
            code = page[control.mapping_offset]
            assert control.native_button is not None
            if code == int(control.native_button):
                continue
            result[control] = cls.assignment_for_code(code)

        for control in TRIGGER_CONTROLS:
            code = page[control.mapping_offset]
            if code == 0:
                continue
            if code == MappingLayout.CODE_SHIFT:
                result[control] = Assignment.shift()
            elif (keyboard_flags & MappingLayout.TRIGGER_KEYBOARD_FLAGS[control]) != 0:
                result[control] = Assignment.from_key(KeyboardKey(code))
            else:
                result[control] = cls.assignment_for_code(code)
        return result

    @staticmethod
    def assignment_for_code(code: int) -> Assignment:
        if code == MappingLayout.CODE_DISABLED:
            return Assignment.disabled()
        if code == MappingLayout.CODE_SHIFT:
            return Assignment.shift()
        try:
            return Assignment.from_button(GamepadButton(code))
        except ValueError:
            return Assignment.from_key(KeyboardKey(code))

    @staticmethod
    def code_for_assignment(assignment: Assignment, control: RemappableControl) -> int:
        if assignment.kind == "standard":
            if control in PADDLE_CONTROLS:
                return MappingLayout.DEFAULT_PADDLE_OUTPUTS[PADDLE_CONTROLS.index(control)]
            return int(control.native_button) if control.native_button is not None else 0x00
        if assignment.kind == "disabled":
            if control.is_trigger:
                raise CodecError("Triggers cannot be set to Unmapped (Off) on the Elite Series 2; use Default instead.")
            return MappingLayout.CODE_DISABLED
        if assignment.kind == "shift":
            return MappingLayout.CODE_SHIFT
        if assignment.kind == "button" and assignment.button is not None:
            return int(assignment.button)
        if assignment.kind == "key" and assignment.key is not None:
            return assignment.key.usage & 0xFF
        return 0x00

    @classmethod
    def encode_mapping(
        cls,
        base: bytes,
        profile: EliteProfile,
        assignments: dict[RemappableControl, Assignment],
    ) -> bytearray:
        page = bytearray(base)
        for control in RemappableControl:
            asgn = assignments.get(control, Assignment.standard())
            page[control.mapping_offset] = cls.code_for_assignment(asgn, control)
            flag = MappingLayout.TRIGGER_KEYBOARD_FLAGS.get(control)
            if flag is not None:
                if asgn.kind == "key":
                    page[MappingLayout.KEYBOARD_FLAGS] |= flag
                else:
                    page[MappingLayout.KEYBOARD_FLAGS] &= ~flag & 0xFF

        rumble = MappingLayout.RUMBLE_INTENSITY
        page[rumble] = min(profile.vibration.right_grip, 100)
        page[rumble + 1] = min(profile.vibration.left_grip, 100)
        page[rumble + 2] = min(profile.vibration.right_trigger, 100)
        page[rumble + 3] = min(profile.vibration.left_trigger, 100)

        page[MappingLayout.LEFT_TRIGGER_RANGE] = profile.left_trigger.range
        page[MappingLayout.LEFT_TRIGGER_RANGE + 1] = 0
        page[MappingLayout.RIGHT_TRIGGER_RANGE] = profile.right_trigger.range
        page[MappingLayout.RIGHT_TRIGGER_RANGE + 1] = 0

        page[MappingLayout.BRIGHTNESS] = min(profile.light.brightness, 100)
        c = MappingLayout.COLOR
        if profile.light.color is not None:
            page[MappingLayout.COLOR_FLAG] = 0x00
            page[c] = profile.light.color.red
            page[c + 1] = profile.light.color.green
            page[c + 2] = profile.light.color.blue
        else:
            page[MappingLayout.COLOR_FLAG] = 0xFF
            page[c] = 0
            page[c + 1] = 0
            page[c + 2] = 0
        return page

    @classmethod
    def encode_curves(cls, base: bytes, profile: EliteProfile) -> bytearray:
        page = bytearray(base)
        original = profile.base_pages.normal_curves if profile.base_pages.is_valid else CurvesLayout.DEFAULT_PAGE
        original_inversion = original[CurvesLayout.INVERSION]
        for stick, first_axis, bit in ((profile.left_stick, 0, 0x01), (profile.right_stick, 2, 0x02)):
            x_offset = CurvesLayout.CURVE_OFFSETS[first_axis]
            if StickCurve.from_bytes(original[x_offset : x_offset + 6]) != stick.curve:
                encoded = stick.curve.to_bytes()
                for axis in range(first_axis, first_axis + 2):
                    offset = CurvesLayout.CURVE_OFFSETS[axis]
                    page[offset : offset + 6] = encoded
            if ((original_inversion & bit) != 0) != stick.invert_y:
                if stick.invert_y:
                    page[CurvesLayout.INVERSION] |= bit
                else:
                    page[CurvesLayout.INVERSION] &= (~bit) & 0xFF
        return page
