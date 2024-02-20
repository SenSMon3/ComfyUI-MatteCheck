"""Tiled image comparison. Only final masks are retained at full resolution."""

from __future__ import annotations

from . import tensors as T
from .policy import Counts


def changes(a, b, inside, outside, p):
    distance = T.delta(a, b, p.metric)
    hit = T.exceeds(distance, p.threshold, p.metric)
    return distance, hit & inside, hit & outside


class _Totals:
    def __init__(self):
        self.inside = self.outside = self.edited = self.leaked = 0

    def update(self, inside, outside, edited, leaked, distance, top):
        self.inside += int(inside.sum().item())
        self.outside += int(outside.sum().item())
        self.edited += int(edited.sum().item())
        self.leaked += int(leaked.sum().item())

    @property
    def counts(self):
        return Counts(self.inside, self.outside, self.edited, self.leaked)
