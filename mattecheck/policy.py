from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Policy:
    cutoff: float = 0.5
    guard: int = 0
    threshold: float = 4
    allowed_percent: float = 0
    required_percent: float = 1
    metric: str = "rgb"
    max_blob: int | None = None

    def __post_init__(self):
        bounds = {
            "cutoff": 1,
            "threshold": 255,
            "allowed_percent": 100,
            "required_percent": 100,
        }
        for key, upper in bounds.items():
            v = getattr(self, key)
            if type(v) not in (float, int) or not math.isfinite(v) or not 0 <= v <= upper:
                raise ValueError(f"{key} outside [0,{upper}]")
        if self.cutoff == 0 or type(self.guard) is not int or not 0 <= self.guard <= 128:
            raise ValueError("cutoff must be positive and guard must be 0..128 pixels")
        if self.metric not in {"rgb", "oklab"}:
            raise ValueError("unknown color metric")
        if self.max_blob is not None and (type(self.max_blob) is not int or self.max_blob < 0):
            raise ValueError("max_blob must be a nonnegative integer")


@dataclass(frozen=True)
class Counts:
    inside: int
    outside: int
    changed: int
    leaked: int

    def __post_init__(self):
        if not 0 <= self.changed <= self.inside or not 0 <= self.leaked <= self.outside:
            raise ValueError("pixel counts disagree")

    @property
    def leak_percent(self):
        return self.leaked * 100 / self.outside if self.outside else None

    @property
    def edit_percent(self):
        return self.changed * 100 / self.inside if self.inside else None

    def reasons(
        self,
        policy: Policy,
        largest: int | None = None,
    ):
        problems = []
        if not self.inside:
            problems.append("empty edit mask")
        elif self.edit_percent < policy.required_percent:
            problems.append("too little changed inside")
        if not self.outside:
            problems.append("no protected pixels")
        elif self.leak_percent > policy.allowed_percent:
            problems.append("outside budget exceeded")
        if policy.max_blob is not None:
            if largest is None:
                problems.append("component limit reached")
            elif largest > policy.max_blob:
                problems.append("connected spill too large")
        return problems
