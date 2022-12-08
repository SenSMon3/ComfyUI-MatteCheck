"""Connected regions from scanline runs. No OpenCV dependency."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Box:
    left: int
    top: int
    right: int
    bottom: int

    def __post_init__(self):
        if not (0 <= self.left < self.right and 0 <= self.top < self.bottom):
            raise ValueError("invalid half-open rectangle")

    @property
    def area(self):
        return (self.right - self.left) * (self.bottom - self.top)

    def union(self, other: Box) -> Box:
        return Box(
            min(self.left, other.left),
            min(self.top, other.top),
            max(self.right, other.right),
            max(self.bottom, other.bottom),
        )


@dataclass(frozen=True)
class Region:
    pixels: int
    box: Box

    def merge(self, other: Region):
        return Region(self.pixels + other.pixels, self.box.union(other.box))


class Regions:
    def __init__(
        self,
    ):
        self._last_y = -1
        self._tail = -1
        self._areas = []

    def append(self, y: int, left: int, right: int):
        if y < self._last_y or (y == self._last_y and left < self._tail):
            raise ValueError("spans must be ordered and disjoint")
        box = Box(left, y, right, y + 1)
        self._last_y, self._tail = y, right
        i = len(self._areas)
        self._areas.append(Region(right - left, box))

    def groups(self):
        return self._areas.copy()
