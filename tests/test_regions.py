import pytest
from mattecheck import Box


def test_bounds():
    assert Box(0, 1, 10, 7).area == 60
    with pytest.raises(ValueError):
        Box(0, 0, 0, 2)
