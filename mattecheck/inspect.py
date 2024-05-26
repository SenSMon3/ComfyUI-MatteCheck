"""Tiled image comparison. Only final masks are retained at full resolution."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass

import torch

from . import tensors as T
from .policy import Counts, Policy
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

    def report(self, index, p, pixels):
        areas = self.parts.groups()
        largest = None if areas is None else (areas[0].pixels if areas else 0)
        reasons = self.counts.reasons(p, largest)
        return {
            "index": index,
            "pass": not reasons,
            "reasons": reasons,
            **asdict(self.counts),
            "guarded": pixels - self.inside - self.outside,
            "edit_percent": self.counts.edit_percent,
            "leak_percent": self.counts.leak_percent,
            "peak_outside": self.peak if self.outside else None,
            "mean_outside": self.total / self.outside if self.outside else None,
            "component_count": None if areas is None else len(areas),
            "largest": largest,
            "regions": [] if areas is None else [asdict(r) for r in areas[:8]],
        }


def inspect_one(reference, edit, mask, p, index, rows):
    h, w = mask.shape[1:]
    totals = _Totals()
    spill = torch.empty_like(mask, dtype=torch.bool)
    for part, ext, local in T.stripes(h, rows, p.guard):
        core, protected = T.zones(mask[:, ext], p.cutoff, p.guard)
        core = core[:, local]
        protected = protected[:, local]
        dist, inside, outside = changes(reference[:, part], edit[:, part], core, protected, p)
        spill[:, part] = outside
        totals.update(core[0], protected[0], inside[0], outside[0], dist[0], part.start)
    return totals.report(index, p, h * w), spill


@dataclass(frozen=True)
class Batch:
    policy: Policy
    items: list[dict]
    spill: torch.Tensor

    @property
    def passed(self):
        return bool(self.items) and all(item["pass"] for item in self.items)

    def document(self):
        return {
            "format": "mattecheck/1",
            "height": self.spill.shape[1],
            "width": self.spill.shape[2],
            "policy": asdict(self.policy),
            "all_pass": self.passed,
            "items": self.items,
        }

    def json(self):
        return json.dumps(self.document(), allow_nan=False, sort_keys=True, indent=2)


@torch.no_grad()
def inspect_batch(reference, edits, mask, policy=Policy(), *, rows=256):
    before, edits, mask = T.prepare(reference, edits, mask)
    spills = torch.empty(mask.shape, dtype=torch.bool, device=mask.device)
    reports = []
    for i in range(len(edits)):
        one = slice(i, i + 1)
        item, bits = inspect_one(before[one], edits[one], mask[one], policy, i, rows)
        reports.append(item)
        spills[one] = bits
    return Batch(policy, reports, spills)
