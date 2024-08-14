"""Select candidates that share one original and one permission mask."""

from __future__ import annotations

from .inspect import Batch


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
