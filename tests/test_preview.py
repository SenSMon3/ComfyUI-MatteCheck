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


@pytest.mark.parametrize("dtype", [torch.float16, torch.float32])
@pytest.mark.parametrize("feather", [True, False])
def test_protected(dtype, feather):
    from mattecheck.preview import lock

    gen = torch.Generator().manual_seed(54)
    a = torch.rand((1, 23, 33, 3), generator=gen, dtype=dtype)
    b = torch.rand((3, 23, 33, 3), generator=gen)
    m = torch.rand((3, 23, 33), generator=gen)
    out = lock(a, b, m, feather=feather)
    assert torch.equal(out[m < 0.5], a.expand_as(out)[m < 0.5])


def test_split_spill():
    from mattecheck import inspect_batch

    a = torch.zeros(1, 24, 11, 3)
    b = a.clone()
    b[:, 3:22, 1:4] = 1.0
    mask = torch.zeros(24, 11)
    mask[2:4, 8:10] = 1.0
    row = inspect_batch(a, b, mask, rows=4).items[0]
    assert row["component_count"] == 1 and row["largest"] == 57
    assert row["regions"][0]["box"] == {"left": 1, "top": 3, "right": 4, "bottom": 22}
