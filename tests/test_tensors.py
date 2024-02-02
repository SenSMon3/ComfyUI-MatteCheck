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


@pytest.mark.parametrize("bad", [float("inf"), float("nan"), 1.1, -0.1])
def test_input_range(bad):
    item = image()
    item[0, 3, 1, 2] = bad
    with pytest.raises(ValueError, match="finite"):
        T.prepare(item, image(), image()[..., 0])
    with pytest.raises(TypeError):
        T.prepare(image().byte(), image(), image()[..., 0])


def test_soft():
    inside, out = T.zones(torch.tensor([[[0.0, 0.49, 0.5, 0.7]]]), 0.5, 0)
    assert inside.tolist() == [[[False, False, True, True]]]
    assert torch.equal(inside, ~out)


def test_guard():
    base = torch.zeros(1, 8, 8)
    base[0, 0, 0] = 1
    inside, out = T.zones(base, 0.5, 2)
    assert inside.sum() == 1 and out.sum() == 55
    assert not out[0, 2, 2] and out[0, 3, 3]


def test_rgb():
    target = image().half()
    target[0, 0, 0] = torch.tensor([0.2, 0.5, 0.1])
    assert T.delta(image(), target, "rgb")[0, 0, 0] == 127.5


def test_oklab():
    colors = torch.tensor([[0.0, 0, 0], [1, 1, 1], [1, 0, 0]])
    values = T.oklab(colors)
    torch.testing.assert_close(
        values,
        torch.tensor([[0.0, 0, 0], [1.0, 0, 0], [0.627955, 0.224863, 0.125846]]),
        atol=1e-5,
        rtol=1e-5,
    )
    assert T.delta(colors[0], colors[1], "oklab").item() == pytest.approx(100)


@pytest.mark.parametrize("rows", [1, 3, 8, 128])
def test_seams(rows):
    base = image()[..., 0]
    base[0, 4, 6] = 1
    expected = T.zones(base, 0.5, 3)[1]
    got = torch.cat(
        [T.zones(base[:, ext], 0.5, 3)[1][:, part] for _, ext, part in T.stripes(11, rows, 3)],
        dim=1,
    )
    assert torch.equal(got, expected)


def test_threshold_inclusive():
    values = torch.arange(256, dtype=torch.float32) / 255
    a, b = values[:-4], values[4:]
    distance = T.delta(a[:, None], b[:, None], "rgb")
    assert not T.exceeds(distance, 4, "rgb").any()
    assert T.exceeds(distance, 3.99, "rgb").all()
