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
