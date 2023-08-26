import pytest
from mattecheck import Policy
from mattecheck.policy import Counts


@pytest.mark.parametrize(
    "kw",
    [
        {"threshold": float("nan")},
        {"guard": -1},
        {"guard": True},
        {"cutoff": 0},
        {"allowed_percent": 101},
        {"required_percent": -0.1},
        {"metric": "xyz"},
    ],
)
def test_invalid(kw):
    with pytest.raises(ValueError):
        Policy(**kw)


def test_denominators():
    c = Counts(10, 80, 5, 2)
    assert c.edit_percent == 50 and c.leak_percent == 2.5
    with pytest.raises(ValueError):
        Counts(10, 0, 1, 1)


def test_no_evidence():
    assert "empty edit mask" in Counts(0, 8, 0, 0).reasons(Policy())
    assert "no protected pixels" in Counts(4, 0, 4, 0).reasons(Policy())


def test_noop():
    assert Counts(2, 80, 0, 0).reasons(Policy()) == ["too little changed inside"]
    assert not Counts(2, 80, 0, 0).reasons(Policy(required_percent=0))
    assert not Counts(10, 80, 1, 2).reasons(Policy(allowed_percent=2.5, required_percent=10))


def test_blob_limit():
    c = Counts(10, 10000, 1, 40)
    p = Policy(max_blob=16, allowed_percent=1)
    assert not c.reasons(p, largest=16)
    assert c.reasons(p, largest=40) == ["connected spill too large"]
    assert c.reasons(p, largest=None) == ["component limit reached"]


def test_dots():
    from mattecheck.regions import Regions

    p = Policy(max_blob=2, allowed_percent=60)
    for mask, decision in [([[1, 0, 1, 0, 1, 0]], True), ([[1, 1, 1, 0, 0, 0]], False)]:
        r = Regions()
        r.consume(mask)
        assert (not Counts(5, 6, 4, 3).reasons(p, r.groups()[0].pixels)) == decision
