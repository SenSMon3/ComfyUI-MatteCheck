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
