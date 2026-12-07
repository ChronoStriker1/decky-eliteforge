"""Stick drift / circularity health check and trigger travel check."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
import math
from typing import Optional


class Direction(IntEnum):
    RIGHT = 0
    UP_RIGHT = 1
    UP = 2
    UP_LEFT = 3
    LEFT = 4
    DOWN_LEFT = 5
    DOWN = 6
    DOWN_RIGHT = 7

    @classmethod
    def from_sector(cls, sector: int) -> "Direction":
        degrees = (sector + 0.5) * 360.0 / StickCheck.SECTOR_COUNT
        return cls(int(math.floor((degrees + 22.5) / 45.0)) % 8)

    @property
    def label(self) -> str:
        return {
            Direction.RIGHT: "right",
            Direction.UP_RIGHT: "up-right",
            Direction.UP: "up",
            Direction.UP_LEFT: "up-left",
            Direction.LEFT: "left",
            Direction.DOWN_LEFT: "down-left",
            Direction.DOWN: "down",
            Direction.DOWN_RIGHT: "down-right",
        }[self]


@dataclass
class StickCheck:
    SECTOR_COUNT = 72
    VISITED_REACH = 0.5
    SHORT_REACH = 0.95

    reach: list[float] = field(default_factory=lambda: [0.0] * 72)
    rest_offset: float = 0.0
    rest_samples: int = 0
    _rest_sum_x: float = 0.0
    _rest_sum_y: float = 0.0

    @staticmethod
    def normalized(x: int, y: int) -> tuple[float, float]:
        return (max(x / 32767.0, -1.0), max(y / 32767.0, -1.0))

    @staticmethod
    def sector(dx: float, dy: float) -> int:
        angle = math.atan2(dy, dx)
        if angle < 0:
            angle += 2.0 * math.pi
        return min(int(angle / (2.0 * math.pi) * StickCheck.SECTOR_COUNT), StickCheck.SECTOR_COUNT - 1)

    def add_rest(self, x: int, y: int) -> None:
        dx, dy = self.normalized(x, y)
        self.rest_offset = max(self.rest_offset, math.hypot(dx, dy))
        self._rest_sum_x += dx
        self._rest_sum_y += dy
        self.rest_samples += 1

    def add_motion(self, x: int, y: int) -> None:
        dx, dy = self.normalized(x, y)
        distance = math.hypot(dx, dy)
        if distance <= 0:
            return
        sec = self.sector(dx, dy)
        if distance > self.reach[sec]:
            self.reach[sec] = distance

    @property
    def rest_centre(self) -> Optional[tuple[float, float]]:
        if self.rest_samples <= 0:
            return None
        return (self._rest_sum_x / self.rest_samples, self._rest_sum_y / self.rest_samples)

    @property
    def coverage(self) -> float:
        visited = sum(1 for v in self.reach if v >= self.VISITED_REACH)
        return visited / float(self.SECTOR_COUNT)

    @property
    def average_reach(self) -> Optional[float]:
        visited = [v for v in self.reach if v >= self.VISITED_REACH]
        return sum(visited) / len(visited) if visited else None

    @property
    def minimum_reach(self) -> Optional[float]:
        visited = [v for v in self.reach if v >= self.VISITED_REACH]
        return min(visited) if visited else None

    @property
    def short_directions(self) -> list[Direction]:
        seen: set[Direction] = set()
        for idx, value in enumerate(self.reach):
            if self.VISITED_REACH <= value < self.SHORT_REACH:
                seen.add(Direction.from_sector(idx))
        return sorted(seen, key=lambda d: int(d))

    @property
    def suggested_dead_zone(self) -> Optional[int]:
        if self.rest_samples <= 0 or self.rest_offset < 0.04:
            return None
        return min(int(math.ceil((self.rest_offset + 0.02) * 100.0)), 100)

    def to_dict(self) -> dict:
        centre = self.rest_centre
        return {
            "reach": [round(v, 4) for v in self.reach],
            "restOffset": round(self.rest_offset, 4),
            "restSamples": self.rest_samples,
            "restCentre": {"x": round(centre[0], 4), "y": round(centre[1], 4)} if centre else None,
            "coverage": round(self.coverage, 4),
            "averageReach": round(self.average_reach, 4) if self.average_reach is not None else None,
            "minimumReach": round(self.minimum_reach, 4) if self.minimum_reach is not None else None,
            "shortDirections": [d.label for d in self.short_directions],
            "suggestedDeadZone": self.suggested_dead_zone,
        }


@dataclass
class TriggerCheck:
    rest: int = 0
    peak: int = 0

    def add_rest(self, value: int) -> None:
        self.rest = max(self.rest, int(value))

    def add_motion(self, value: int) -> None:
        self.peak = max(self.peak, int(value))

    def to_dict(self) -> dict:
        return {"rest": self.rest, "peak": self.peak}
