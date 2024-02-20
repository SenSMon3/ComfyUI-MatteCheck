"""Tiled image comparison. Only final masks are retained at full resolution."""

from __future__ import annotations

from . import tensors as T


def changes(a, b, inside, outside, p):
    distance = T.delta(a, b, p.metric)
    hit = T.exceeds(distance, p.threshold, p.metric)
    return distance, hit & inside, hit & outside
