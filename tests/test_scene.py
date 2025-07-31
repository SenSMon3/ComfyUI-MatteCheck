from pathlib import Path

import torch
from mattecheck import choose
from mattecheck.io import load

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
