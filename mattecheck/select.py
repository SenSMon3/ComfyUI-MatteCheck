"""Select candidates that share one original and one permission mask."""

from __future__ import annotations

from .inspect import Batch, inspect_batch
from .policy import Policy


class NoMatch(ValueError):
    def __init__(self, batch):
        self.report = batch.document()
        summary = " / ".join(
            f"#{row['index']} {', '.join(row['reasons'])}" for row in batch.items[:6]
        )
        super().__init__("No edit passed. " + summary)


def best(batch: Batch):
    accepted = [row for row in batch.items if row["pass"]]
    if not accepted:
        raise NoMatch(batch)
    return min(
        accepted, key=lambda r: (r["leaked"], r["peak_outside"], r["mean_outside"], r["index"])
    )["index"]


def choose(reference, edits, mask, policy=Policy(), *, rows=256):
    if len(reference) != 1 or (mask.ndim == 3 and len(mask) != 1):
        raise ValueError("selection needs a shared reference and one mask")
    batch = inspect_batch(reference, edits, mask, policy, rows=rows)
    index = best(batch)
    return edits[index : index + 1], index, batch
