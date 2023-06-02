import pytest
from mattecheck import Policy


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
