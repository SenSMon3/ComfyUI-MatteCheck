import pytest
import torch
from mattecheck.preview import overlay


def test_tint():
    source = torch.zeros(2, 3, 4, 3)
    mask = torch.zeros(2, 3, 4, dtype=torch.bool)
    mask[1, 0, 1] = True
    result = overlay(source, mask, opacity=1.0)
    assert torch.equal(source[~mask], result[~mask]) and result[1, 0, 1, 0] == 1.0
    assert source.sum() == 0
    with pytest.raises(ValueError):
        overlay(source, mask, opacity=3)


def test_protection():
    from mattecheck import inspect_batch
    from mattecheck.preview import lock

    a = torch.zeros(1, 10, 12, 3)
    b = torch.ones(2, 10, 12, 3)
    m = torch.zeros(10, 12)
    m[2:4, 1:9] = 1
    result = lock(a, b, m)
    assert inspect_batch(a, result, m).passed
    assert b.min() == 1.0


def test_feather():
    from mattecheck.preview import lock

    a = torch.zeros(1, 1, 4, 3)
    b = torch.ones_like(a)
    mask = torch.tensor([[0.12, 0.49, 0.50, 1.0]])
    c = lock(a, b, mask, feather=True)
    assert c[0, 0, :, 0].tolist() == [0.0, 0.0, 0.5, 1.0]
