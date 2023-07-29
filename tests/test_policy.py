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
