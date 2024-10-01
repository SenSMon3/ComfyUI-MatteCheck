import pytest
import torch
from mattecheck import Policy
from mattecheck.inspect import inspect_batch
from mattecheck.select import NoMatch, best


def candidates():
    base = torch.zeros(1, 16, 12, 3)
    arr = base.expand(4, -1, -1, -1).clone()
    mask = torch.zeros(16, 12)
    mask[4:12, 4:8] = 1
    arr[:3, 4:12, 4:8] = 0.75
    arr[0, 1, :4] = 0.5
    arr[1, 1, :2] = 1
    return base, arr, mask


def test_best():
    assert best(inspect_batch(*candidates())) == 2


def test_pick():
    from mattecheck import choose

    a, b, m = candidates()
    img, index, result = choose(a, b, m)
    assert img.shape == a.shape and torch.equal(img[0], b[2])
    assert index == 2 and result.items[2]["leaked"] == 0
    with pytest.raises(ValueError, match="shared"):
        choose(a, b, m.expand(4, -1, -1))


def test_fail_closed():
    a, b, m = candidates()
    with pytest.raises(NoMatch) as exc:
        best(inspect_batch(a, b[:2], m))
    assert not exc.value.report["all_pass"]
    assert exc.value.report["items"][0]["leaked"] == 4


def test_tie_breaks():
    a, b, m = candidates()
    p = Policy(allowed_percent=5)
    assert best(inspect_batch(a, b[:2], m, p)) == 1
    b[0, 1, 2:4] = 0
    assert best(inspect_batch(a, b[:2], m, p)) == 0
    b[0, 1, :2] = 1
    b[0, 1, 1] = 0.8
    assert best(inspect_batch(a, b[:2], m, p)) == 0
    b[0] = b[1]
    assert best(inspect_batch(a, b[:2], m, p)) == 0


def test_require_edit():
    a, b, m = candidates()
    assert best(inspect_batch(a, b[[3, 2]], m)) == 1
    assert best(inspect_batch(a, b[[3, 2]], m, Policy(required_percent=0))) == 0
