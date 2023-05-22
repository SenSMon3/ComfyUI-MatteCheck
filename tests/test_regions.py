import pytest
from mattecheck import Box
from mattecheck.regions import Region, Regions


def test_bounds():
    assert Box(0, 1, 10, 7).area == 60
    with pytest.raises(ValueError):
        Box(0, 0, 0, 2)


def test_area():
    x = Region(2, Box(1, 2, 3, 3))
    y = Region(1, Box(5, 3, 6, 4))
    assert x.merge(y) == Region(3, Box(1, 2, 6, 4))


def test_order():
    r = Regions()
    r.append(1, 3, 8)
    assert r.groups() == [Region(5, Box(3, 1, 8, 2))]
    with pytest.raises(ValueError):
        r.append(1, 7, 10)


def test_union_is_idempotent():
    r = Regions()
    r.append(0, 0, 2)
    r.append(0, 3, 4)
    r._join(0, 1)
    r._join(1, 0)
    assert r.groups()[0].pixels == 3


def test_bridge():
    r = Regions()
    r.append(0, 0, 3)
    r.append(0, 6, 9)
    r.append(1, 1, 8)
    assert r.groups() == [Region(13, Box(0, 0, 9, 2))]


def test_hole():
    r = Regions()
    for item in [(0, 0, 7), (1, 0, 1), (1, 6, 7), (2, 0, 7), (4, 3, 5)]:
        r.append(*item)
    assert sorted(g.pixels for g in r.groups()) == [2, 16]


def test_corners():
    for diagonal, count in [(True, 1), (False, 2)]:
        r = Regions(diagonal=diagonal)
        r.append(0, 0, 2)
        r.append(1, 2, 3)
        assert len(r.groups()) == count


def test_ordering():
    r = Regions()
    for item in [(0, 0, 1), (0, 8, 9), (4, 3, 5)]:
        r.append(*item)
    assert [v.box.left for v in r.groups()] == [3, 0, 8]


def test_limit():
    r = Regions(max_runs=1)
    r.append(0, 0, 3)
    r.append(0, 7, 9)
    assert r.truncated and r.groups() is None


def test_touching():
    r = Regions()
    r.append(1, 0, 3)
    r.append(1, 3, 5)
    assert r.groups() == [Region(5, Box(0, 1, 5, 2))]


def test_tiles():
    r = Regions()
    r.consume([[1, 0, 1], [1, 0, 1]], 6)
    r.consume([[1, 1, 1]], 8)
    assert r.groups() == [Region(7, Box(0, 6, 3, 9))]


@pytest.mark.parametrize("diagonal", [False, True])
def test_flood(diagonal):
    import numpy as np

    rng = np.random.default_rng(81)
    for _ in range(100):
        data = rng.random((9, 13)) < rng.random()
        remaining = set(zip(*np.nonzero(data)))
        truth = []
        while remaining:
            stack = [remaining.pop()]
            count = 0
            while stack:
                row, col = stack.pop()
                count += 1
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        if not diagonal and dx and dy:
                            continue
                        other = (row + dy, col + dx)
                        if other in remaining:
                            remaining.remove(other)
                            stack.append(other)
            truth.append(count)
        r = Regions(diagonal=diagonal)
        r.consume(data)
        assert sorted(v.pixels for v in r.groups()) == sorted(truth)
