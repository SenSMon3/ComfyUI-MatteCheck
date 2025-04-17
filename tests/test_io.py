import pytest
import torch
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


def test_round_trip(tmp_path):
    from mattecheck.io import save

    path = tmp_path / "sample.png"
    values = torch.tensor([[True, False], [False, True]])
    save(path, values)
    assert torch.equal(load(path, mask=True)[0].bool(), values)
    with pytest.raises(FileExistsError):
        save(path, ~values)


@pytest.fixture
def files(tmp_path):
    from mattecheck.io import save

    ref = torch.zeros(16, 16, 3)
    mask = torch.zeros(16, 16)
    mask[:4, :4] = 1
    good = ref.clone()
    good[:4, :4] = 0.9
    bad = good.clone()
    bad[9, 10] = 0.75
    names = []
    for name, data in zip(("ref", "mask", "bad", "good"), (ref, mask, bad, good)):
        path = tmp_path / (name + ".png")
        save(path, data)
        names.append(str(path))
    return names


def test_exit_status(files):
    from mattecheck.__main__ import main

    assert main(files) == 1
    assert main([*files[:2], files[-1]]) == 0
    assert main(files + ["absent.png"]) == 2


def test_tolerance(files):
    from mattecheck.__main__ import main

    assert main(files + ["--allow", "0.5"]) == 0
    assert main(files + ["--allow", "0.5", "--max-blob", "0"]) == 1


def test_no_clobber(files, tmp_path):
    from mattecheck.__main__ import main

    out = tmp_path / "out"
    assert main(files + ["--output", str(out)]) == 1
    assert load(out / "spill-0.png", mask=True).sum() == 1
    assert main(files + ["--output", str(out)]) == 2


def test_pick(files, tmp_path):
    from mattecheck.__main__ import main

    out = tmp_path / "out"
    assert main(files + ["--pick", "--output", str(out)]) == 0
    assert (out / "index.txt").read_text() == "1\n"
    assert main(files[:3] + ["--pick"]) == 1
