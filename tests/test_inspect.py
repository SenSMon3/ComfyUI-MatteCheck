import json

import pytest
import torch
from mattecheck import Policy
from mattecheck import inspect as mc


def example():
    base = torch.zeros(1, 6, 8, 3)
    mask = torch.zeros(1, 6, 8)
    mask[:, 2:4, 3:5] = 1.0
    edited = base.clone()
    edited[:, 2:4, 3:5, 1] = 0.9
    edited[:, 0, :2, 2] = 0.6
    return base, edited, mask


def test_hit():
    a, b, m = example()
    d, inside, out = mc.changes(a, b, m.bool(), ~m.bool(), Policy())
    assert d.shape == m.shape
    assert inside.sum() == 4 and out.sum() == 2


def tally():
    a, b, m = example()
    totals = mc._Totals()
    d, inside, out = mc.changes(a, b, m.bool(), ~m.bool(), Policy())
    totals.update(m[0].bool(), ~m[0].bool(), inside[0], out[0], d[0], 0)
    return totals


def test_counts():
    c = tally().counts
    assert c.inside == 4 and c.outside == 44 and c.leaked == 2 and c.changed == 4


def test_peak():
    t = tally()
    assert t.peak == pytest.approx(153)
    assert t.total == pytest.approx(306)


def test_region():
    g = tally().parts.groups()
    assert g[0].pixels == 2 and g[0].box.right == 2


def test_report():
    r = tally().report(3, Policy(), 48)
    assert r["index"] == 3 and r["component_count"] == 1 and not r["pass"]
    assert r["regions"][0]["box"] == {"left": 0, "right": 2, "top": 0, "bottom": 1}
    t = tally()
    t.parts.truncated = True
    r = t.report(3, Policy(max_blob=2, allowed_percent=100), 48)
    assert not r["pass"] and r["component_count"] is None and not r["regions"]


def test_one():
    r, bits = mc.inspect_one(*example(), Policy(), 4, 2)
    assert r == tally().report(4, Policy(), 48)
    assert bits.sum() == 2 and bits.dtype == torch.bool


def test_json():
    r, bits = mc.inspect_one(*example(), Policy(), 0, 1)
    job = mc.Batch(Policy(), [r], bits)
    assert not job.passed and json.loads(job.json())["height"] == 6


def test_pair():
    a, b, m = example()
    c = b.clone()
    c[:, 0] = 0
    job = mc.inspect_batch(a, torch.cat([b, c, a]), m)
    assert [r["pass"] for r in job.items] == [False, True, False]
    assert job.spill.shape == (3, 6, 8)


@pytest.mark.parametrize("metric", ["rgb", "oklab"])
def test_equivalent(metric):
    g = torch.Generator().manual_seed(128)
    base = torch.rand(2, 33, 41, 3, generator=g)
    batch = torch.rand(2, 33, 41, 3, generator=g)
    mask = torch.rand(2, 33, 41, generator=g)
    p = Policy(guard=2, cutoff=0.97, metric=metric, threshold=20)
    full = mc.inspect_batch(base, batch, mask, p)
    for rows in [1, 3, 9, 32]:
        check = mc.inspect_batch(base, batch, mask, p, rows=rows)
        assert torch.equal(full.spill, check.spill)
        for x, y in zip(full.items, check.items):
            for k in x:
                if k in ("mean_outside", "peak_outside"):
                    assert x[k] == pytest.approx(y[k], abs=1e-4)
                else:
                    assert x[k] == y[k]


def test_guarded():
    a, b, m = example()
    m = m * 0.75
    b[0, 1, 3] = 1
    r = mc.inspect_batch(a, b, m, Policy(guard=1)).items[0]
    assert r["guarded"] == 12 and r["leaked"] == 2
    for color, problem in [(0, "empty edit mask"), (1, "no protected pixels")]:
        job = mc.inspect_batch(a, b, torch.full_like(m, color))
        assert problem in job.items[0]["reasons"] and not job.passed
        assert "NaN" not in job.json()


def test_strides():
    a, b, m = example()
    orig = b.clone()
    result = mc.inspect_batch(
        a.transpose(1, 2), b.requires_grad_().transpose(1, 2), m.transpose(1, 2)
    )
    assert not result.spill.requires_grad
    assert torch.equal(orig, b)


def test_many():
    a, b, m = example()
    imgs = b.expand(16, -1, -1, -1)
    masks = m.expand(16, -1, -1).clone()
    masks[6] = 0
    r = mc.inspect_batch(a, imgs, masks, Policy(allowed_percent=5))
    assert [i["index"] for i in r.items if not i["pass"]] == [6]
