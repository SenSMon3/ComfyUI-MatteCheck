import pytest
from mattecheck.io import load
from PIL import Image


def test_mask(tmp_path):
    path = tmp_path / "plate.png"
    Image.new("RGB", (5, 8), (50, 60, 70)).save(path)
    assert load(path).shape == (1, 8, 5, 3)
    with pytest.raises(ValueError, match="grayscale"):
        load(path, mask=True)
    Image.new("RGBA", (6, 6), (2, 2, 2, 240)).save(path)
    with pytest.raises(ValueError, match="flatten"):
        load(path)
