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
    raise ValueError("unknown color metric")
