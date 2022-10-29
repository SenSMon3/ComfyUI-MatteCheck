import pytest
from mattecheck import Box
from mattecheck.regions import Region


def test_bounds():
    assert Box(0, 1, 10, 7).area == 60
    with pytest.raises(ValueError):
        Box(0, 0, 0, 2)


def test_area():
    x = Region(2, Box(1, 2, 3, 3))
    y = Region(1, Box(5, 3, 6, 4))
    assert x.merge(y) == Region(3, Box(1, 2, 6, 4))
