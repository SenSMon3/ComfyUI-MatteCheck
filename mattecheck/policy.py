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
        if self.metric != "rgb":
            raise ValueError("unknown color metric")
