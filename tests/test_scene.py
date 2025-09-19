import json
from pathlib import Path

import pytest
import torch
from mattecheck import choose, inspect_batch
from mattecheck.io import load
from mattecheck.preview import lock

BASE = Path(__file__).resolve().parents[1] / "examples"


def plates():
    original = load(BASE / "original.png")
    return (
        original,
        torch.cat([load(BASE / "spill.png"), original, load(BASE / "clean.png")]),
        load(BASE / "mask.png", mask=True),
    )


def test_sample():
    selected, index, batch = choose(*plates())
    assert index == 2
    assert torch.equal(selected, load(BASE / "clean.png"))
    assert [r["leaked"] for r in batch.items] == [4610, 0, 0]
    assert [r["pixels"] for r in batch.items[0]["regions"]] == [3047, 925, 638]
    assert [r["changed"] for r in batch.items] == [22012, 0, 22012]


def test_repair():
    before, batch, mask = plates()
    fixed = lock(before, batch[:1], mask)
    assert torch.equal(fixed, batch[2:])
    assert inspect_batch(before, fixed, mask).passed


def test_report():
    current = inspect_batch(*plates()).document()
    expected = json.loads((BASE / "report.json").read_bytes())
    for a, b in zip(current["items"], expected["items"]):
        for key in ("mean_outside", "peak_outside"):
            assert a.pop(key) == pytest.approx(b.pop(key), abs=1e-4)
    assert current == expected
