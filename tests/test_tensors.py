import pytest
import torch
from mattecheck import tensors as T


def image(b=1):
    return torch.zeros(b, 11, 21, 3)


def test_broadcast():
    source, edits, mask = T.prepare(image(), image(3), image()[0, :, :, 0])
    assert source.shape == edits.shape == (3, 11, 21, 3)
    assert mask.shape == (3, 11, 21) and mask.stride(0) == 0
    with pytest.raises(ValueError):
        T.prepare(image(2), image(3), mask)
    with pytest.raises(ValueError):
        T.prepare(image(), image(3), mask[:, 1:, :])
    with pytest.raises(ValueError):
        T.prepare(image(), image(), image())
