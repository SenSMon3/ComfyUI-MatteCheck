from __future__ import annotations

import torch
from torch.nn import functional as F


def prepare(reference, edits, mask):
    if not all(torch.is_tensor(t) and t.is_floating_point() for t in (reference, edits, mask)):
        raise TypeError("expected floating-point tensors")
    if (
        reference.ndim != 4
        or edits.ndim != 4
        or reference.shape[-1] != 3
        or edits.shape[-1] != 3
    ):
        raise ValueError("expected BHWC RGB images")
    if mask.ndim == 2:
        mask = mask.unsqueeze(0)
    if (
        mask.ndim != 3
        or edits.shape[1:3] != mask.shape[1:3]
        or reference.shape[1:] != edits.shape[1:]
    ):
        raise ValueError("match the image and mask dimensions before inspection")
    b, h, w, _ = edits.shape
    if not b * h * w or len(reference) not in {1, b} or len(mask) not in {1, b}:
        raise ValueError("each input needs one item or one per edit")
    if len({t.device for t in (reference, edits, mask)}) != 1:
        raise ValueError("image and mask devices must match")
    for value in (reference, edits, mask):
        lo, hi = torch.aminmax(value.detach())
        if not (lo.item() >= 0 and hi.item() <= 1):
            raise ValueError("expected finite colors and mask values in [0,1]")
    return reference.expand(b, -1, -1, -1), edits, mask.expand(b, -1, -1)


def zones(mask, cutoff, guard):
    inside = mask >= cutoff
    if guard == 0:
        return inside, ~inside
    if type(guard) is not int or not 1 <= guard <= 128:
        raise ValueError("unsupported guard size")
    k = 2 * guard + 1
    data = inside.float().unsqueeze(1)
    horizontal = F.max_pool2d(data, (1, k), stride=1, padding=(0, guard))
    grown = F.max_pool2d(horizontal, (k, 1), stride=1, padding=(guard, 0))
    return inside, ~grown[:, 0].bool()


def delta(a, b, metric):
    a, b = a.float(), b.float()
    if metric == "rgb":
        return (a - b).abs().amax(dim=-1) * 255
    if metric == "oklab":
        return torch.linalg.vector_norm(oklab(a) - oklab(b), dim=-1) * 100
    raise ValueError("unknown color metric")


def oklab(x):
    """sRGB D65 to Oklab. Matrices from https://bottosson.github.io/posts/oklab/."""
    linear = torch.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)
    m1 = x.new_tensor(
        [
            [0.4122214708, 0.5363325363, 0.0514459929],
            [0.2119034982, 0.6806995451, 0.1073969566],
            [0.0883024619, 0.2817188376, 0.6299787005],
        ]
    )
    m2 = x.new_tensor(
        [
            [0.2104542553, 0.7936177850, -0.0040720468],
            [1.9779984951, -2.4285922050, 0.4505937099],
            [0.0259040371, 0.7827717662, -0.8086757660],
        ]
    )
    return ((linear @ m1.T).clamp_min(0) ** (1 / 3)) @ m2.T


def stripes(height, rows, guard):
    if type(rows) is not int or rows < 1:
        raise ValueError("tile height must be positive")
    for top in range(0, height, rows):
        stop = min(height, top + rows)
        left = max(0, top - guard)
        right = min(height, stop + guard)
        yield slice(top, stop), slice(left, right), slice(top - left, stop - left)


def exceeds(distance, threshold, metric):
    # Float32 subtraction of decoded byte codes can cross an exact integer by a few ulps.
    epsilon = 2e-5 if threshold > 0 and metric == "rgb" else 0
    return distance > threshold + epsilon
