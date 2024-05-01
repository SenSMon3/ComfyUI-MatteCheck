"""Tiled image comparison. Only final masks are retained at full resolution."""

from __future__ import annotations

import torch

from . import tensors as T
from .policy import Counts
from .regions import Regions


def changes(a, b, inside, outside, p):
    distance = T.delta(a, b, p.metric)
    hit = T.exceeds(distance, p.threshold, p.metric)
    return distance, hit & inside, hit & outside


class _Totals:
    def __init__(self):
        self.inside = self.outside = self.edited = self.leaked = 0
        self.peak = self.total = 0.0
        self.parts = Regions()

    def update(self, inside, outside, edited, leaked, distance, top):
        self.inside += int(inside.sum().item())
        self.outside += int(outside.sum().item())
        self.edited += int(edited.sum().item())
        self.leaked += int(leaked.sum().item())
        protected = distance.masked_fill(~outside, 0)
        self.total += float(protected.sum(dtype=torch.float32).item())
        self.peak = max(self.peak, float(protected.max().item()))
        if not self.parts.truncated and leaked.any().item():
            self.parts.consume(leaked.detach().cpu().numpy(), top)

    @property
    def counts(self):
        return Counts(self.inside, self.outside, self.edited, self.leaked)
