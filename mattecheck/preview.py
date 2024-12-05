from __future__ import annotations

import torch


@torch.no_grad()
def overlay(edits, spill, *, opacity=0.82):
    if not 0 <= opacity <= 1:
        raise ValueError("opacity must be in [0,1]")
    if edits.shape[:-1] != spill.shape or edits.shape[-1] != 3 or spill.dtype != torch.bool:
        raise ValueError("expected images and a matching binary spill map")
    color = edits.new_tensor([1.0, 0.04, 0.25])
    return torch.where(spill[..., None], torch.lerp(edits, color, opacity), edits)


@torch.no_grad()
def lock(
    reference,
    edits,
    mask,
    *,
    cutoff=0.5,
    feather=False,
):
    from .tensors import prepare

    reference, edits, mask = prepare(reference, edits, mask)
    if not 0 < cutoff <= 1:
        raise ValueError("mask cutoff must be in (0,1]")
    keep = mask >= cutoff
    base = reference
    value = edits.to(base.dtype)
    if feather:
        alpha = mask[..., None].to(base.dtype)
        value = torch.lerp(base, value, alpha)
    return torch.where(keep[..., None], value, base)
