"""Local files for the standalone inspector. ComfyUI passes tensors directly."""

from __future__ import annotations

import numpy as np
import torch
from PIL import Image, ImageOps


def load(path, *, mask=False):
    with Image.open(path) as raw:
        if getattr(raw, "n_frames", 1) != 1:
            raise ValueError("expected a single frame")
        image = ImageOps.exif_transpose(raw)
        if image.mode not in {"RGB", "RGBA", "L"}:
            raise ValueError("expected an 8-bit grayscale or RGB image")
        if image.mode == "RGBA" and image.getchannel("A").getextrema() != (255, 255):
            raise ValueError("flatten transparent images first")
        if mask and image.mode != "L":
            rgb = np.asarray(image.convert("RGB"))
            if not np.array_equal(rgb.min(axis=2), rgb.max(axis=2)):
                raise ValueError("expected a grayscale edit mask")
        data = np.array(image.convert("L" if mask else "RGB"))
    return torch.from_numpy(data).float().div_(255).unsqueeze(0)


def save(path, tensor):
    if tensor.ndim not in (2, 3) or (tensor.ndim == 3 and tensor.shape[-1] != 3):
        raise ValueError("expected one mask or RGB frame")
    pixels = tensor.detach().float().clamp(0, 1).mul(255).round().byte().cpu().numpy()
    with open(path, "xb") as file:
        Image.fromarray(pixels).save(file, format="PNG")
