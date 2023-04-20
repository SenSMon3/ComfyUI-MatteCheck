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
        *,
        diagonal=True,
        max_runs=50000,
    ):
        self._last_y = -1
        self._tail = -1
        self._areas = []
        self._parent = []
        self._prev, self._row, self._cursor = [], [], 0
        self._diagonal = int(diagonal)
        self.max_runs = max_runs
        self.truncated = False

    def append(self, y: int, left: int, right: int):
        if y < self._last_y or (y == self._last_y and left < self._tail):
            raise ValueError("spans must be ordered and disjoint")
        box = Box(left, y, right, y + 1)
        if len(self._areas) >= self.max_runs:
            self.truncated = True
            return
        if self._last_y != y:
            self._prev = self._row if self._last_y == y - 1 else []
            self._row = []
            self._cursor = 0
        self._last_y, self._tail = y, right
        i = len(self._areas)
        self._areas.append(Region(right - left, box))
        self._parent.append(i)
        self._row.append((left, right, i))
        if len(self._row) > 1 and self._row[-2][1] == left:
            self._join(i, self._row[-2][2])
        pad = self._diagonal
        while self._cursor < len(self._prev) and self._prev[self._cursor][1] + pad <= left:
            self._cursor += 1
        j = self._cursor
        while j < len(self._prev) and self._prev[j][0] < right + pad:
            self._join(i, self._prev[j][2])
            j += 1

    def _find(self, x):
        while x != self._parent[x]:
            self._parent[x] = self._parent[self._parent[x]]
            x = self._parent[x]
        return x

    def _join(self, a, b):
        a, b = self._find(a), self._find(b)
        if a == b:
            return
        if self._areas[a].pixels < self._areas[b].pixels:
            a, b = b, a
        self._parent[b] = a
        self._areas[a] = self._areas[a].merge(self._areas[b])

    def groups(self):
        if self.truncated:
            return None
        roots = [v for i, v in enumerate(self._areas) if i == self._parent[i]]
        return sorted(
            roots, key=lambda r: (-r.pixels, r.box.top, r.box.left, r.box.bottom, r.box.right)
        )

    def consume(self, mask, y0=0):
        import numpy as np

        if self.truncated:
            return
        data = np.asarray(mask, dtype=np.int8)
        if data.ndim != 2:
            raise ValueError("expected a 2D binary mask")
        for y, line in enumerate(data, y0):
            edges = np.flatnonzero(np.diff(line, prepend=0, append=0))
            for start, end in edges.reshape(-1, 2).tolist():
                self.append(y, start, end)
                if self.truncated:
                    return
