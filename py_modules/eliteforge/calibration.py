"""0x1E thumbstick and trigger hardware calibration commands and readings."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
import struct
from typing import Optional


class CalibrationTarget(IntEnum):
    LEFT_STICK = 0x01
    RIGHT_STICK = 0x02
    LEFT_TRIGGER = 0x04
    RIGHT_TRIGGER = 0x08

    @property
    def is_trigger(self) -> bool:
        return self in (CalibrationTarget.LEFT_TRIGGER, CalibrationTarget.RIGHT_TRIGGER)

    @property
    def key(self) -> str:
        return {
            CalibrationTarget.LEFT_STICK: "leftStick",
            CalibrationTarget.RIGHT_STICK: "rightStick",
            CalibrationTarget.LEFT_TRIGGER: "leftTrigger",
            CalibrationTarget.RIGHT_TRIGGER: "rightTrigger",
        }[self]

    @property
    def short_label(self) -> str:
        return {
            CalibrationTarget.LEFT_STICK: "LS",
            CalibrationTarget.RIGHT_STICK: "RS",
            CalibrationTarget.LEFT_TRIGGER: "LT",
            CalibrationTarget.RIGHT_TRIGGER: "RT",
        }[self]

    @property
    def label(self) -> str:
        return {
            CalibrationTarget.LEFT_STICK: "left stick",
            CalibrationTarget.RIGHT_STICK: "right stick",
            CalibrationTarget.LEFT_TRIGGER: "left trigger",
            CalibrationTarget.RIGHT_TRIGGER: "right trigger",
        }[self]

    @classmethod
    def from_key(cls, key: str) -> "CalibrationTarget":
        mapping = {
            "leftStick": cls.LEFT_STICK,
            "ls": cls.LEFT_STICK,
            "rightStick": cls.RIGHT_STICK,
            "rs": cls.RIGHT_STICK,
            "leftTrigger": cls.LEFT_TRIGGER,
            "lt": cls.LEFT_TRIGGER,
            "rightTrigger": cls.RIGHT_TRIGGER,
            "rt": cls.RIGHT_TRIGGER,
        }
        if key not in mapping:
            raise ValueError(f"Unknown calibration target: {key}")
        return mapping[key]


class CalibrationCommand:
    READ = 0x0F
    START = 0x10


@dataclass(frozen=True)
class CalibrationReading:
    target: CalibrationTarget
    state_kind: str  # "idle", "collecting", "finished"
    collecting_mask: int
    values: tuple[int, ...]

    @classmethod
    def from_reply(cls, reply: bytes) -> Optional["CalibrationReading"]:
        if len(reply) < 4 or reply[0] != CalibrationCommand.READ:
            return None
        try:
            target = CalibrationTarget(reply[3])
        except ValueError:
            return None

        rest = reply[4:]
        if target.is_trigger:
            if not rest:
                return None
            count = rest[0]
            rest = rest[1 : 1 + count * 2]

        if len(rest) < 2:
            return None

        state_byte = reply[2]
        if state_byte == 0x00:
            state_kind = "idle"
            mask = 0
        elif state_byte == 0x10:
            state_kind = "finished"
            mask = 0
        else:
            state_kind = "collecting"
            mask = state_byte

        count_vals = len(rest) // 2
        values = struct.unpack(f"<{count_vals}H", rest[: count_vals * 2])
        return cls(target=target, state_kind=state_kind, collecting_mask=mask, values=values)

    @property
    def is_collecting(self) -> bool:
        return self.state_kind == "collecting" and (self.collecting_mask & int(self.target)) != 0

    def to_dict(self) -> dict:
        return {
            "target": self.target.key,
            "shortLabel": self.target.short_label,
            "state": self.state_kind,
            "collectingMask": self.collecting_mask,
            "isCollecting": self.is_collecting,
            "values": list(self.values),
        }
