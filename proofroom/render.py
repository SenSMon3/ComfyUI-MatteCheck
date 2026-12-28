"""Offline product layouts and pixel checks for single-frame artwork."""

from __future__ import annotations

import io
import struct
import warnings

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps


MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 16_000_000
MAX_EDGE = 8192
STYLES = ("sand", "mint", "ink")


def _bounds(size: tuple[int, int]) -> None:
    width, height = size
    if not 0 < max(size) <= MAX_EDGE or min(size) < 1 or width * height > MAX_PIXELS:
        raise ValueError("Image exceeds 8192 pixels per side or 16 megapixels")


def decode(data: bytes) -> Image.Image:
    """Read one bounded, upright frame. Drop EXIF, comments and embedded thumbnails."""
    if not isinstance(data, bytes) or not data or len(data) > MAX_BYTES:
        raise ValueError("Expected a nonempty image file up to 20 MiB")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as raw:
                _bounds(raw.size)
                if getattr(raw, "n_frames", 1) != 1:
                    raise ValueError("Animated or multi-frame images are not supported")
                # In particular, PNGs can use a transparent palette index or color key.
                alpha = "A" in raw.getbands() or "transparency" in raw.info
                result = ImageOps.exif_transpose(raw).convert(
                    "RGBA" if alpha else "RGB"
                )
                result.info.clear()
                return result
    except (
        OSError,
        SyntaxError,
        struct.error,
        EOFError,
        OverflowError,
        IndexError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as error:
        raise ValueError("Expected a readable PNG, JPEG or WebP image") from error


def png(image: Image.Image) -> bytes:
    """Write a metadata-free proof, mask or deliverable."""
    _bounds(image.size)
    clean = image.copy()
    clean.info.clear()
    output = io.BytesIO()
    clean.save(output, format="PNG", compress_level=4)
    return output.getvalue()


def _flat(image: Image.Image) -> Image.Image:
    if image.mode not in ("RGB", "RGBA", "L", "1"):
        raise ValueError("Expected RGB or grayscale artwork")
    if image.mode == "RGBA" and image.getchannel("A").getextrema() != (255, 255):
        raise ValueError("Flatten transparent proofs before comparing them")
    return image if image.mode == "RGB" else image.convert("RGB")


def inspect(reference: Image.Image, mask: Image.Image, candidate: Image.Image) -> dict:
    """MatteCheck's default RGB policy, using integer pixels and bounded strips."""
    if reference.size != mask.size or reference.size != candidate.size:
        raise ValueError(
            "Reference, mask and candidate must have exactly the same size"
        )
    width, height = reference.size
    _bounds(reference.size)
    reference, candidate = _flat(reference), _flat(candidate)
    if mask.mode not in ("L", "1"):
        red, green, blue = _flat(mask).split()
        if (
            ImageChops.difference(red, green).getbbox()
            or ImageChops.difference(red, blue).getbbox()
        ):
            raise ValueError("Use a grayscale mask, white for editable pixels")
        mask = red
    changed = leaked = editable = 0
    for y in range(0, height, 128):
        box = (0, y, width, min(y + 128, height))
        a = np.asarray(reference.crop(box), dtype=np.int16)
        b = np.asarray(candidate.crop(box), dtype=np.int16)
        inside = np.asarray(mask.crop(box).convert("L")) >= 128
        hit = np.any(np.abs(a - b) > 4, axis=2)
        editable += int(np.count_nonzero(inside))
        changed += int(np.count_nonzero(hit & inside))
        leaked += int(np.count_nonzero(hit & ~inside))
    protected = width * height - editable
    if not protected or not editable:
        reason = "empty_mask"
    elif leaked:
        reason = "leak"
    elif changed * 100 < editable:
        reason = "unchanged"
    else:
        reason = "pass"
    return dict(
        passed=reason == "pass",
        leaked=leaked,
        changed=changed,
        protected=protected,
        width=width,
        height=height,
        reason=reason,
    )


def _ramp(value, low, high):
    """Soft edge. Reversing the endpoints reverses the ramp."""
    t = np.clip((value - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def _mix(pixels, color, amount):
    """Blend one solid swatch into a field of lit pixels."""
    for channel, target in enumerate(color):
        plane = pixels[:, :, channel]
        plane += (target - plane) * amount


def _pool(x, y, cx, cy, rx, ry):
    return np.exp(-(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2))


# Cylinder face, tabletop, highlight and reflected light.
_STONE = {
    "sand": ((164, 103, 69), (250, 209, 166), (255, 236, 202), (196, 127, 91)),
    "mint": ((76, 150, 142), (194, 230, 211), (246, 255, 236), (143, 204, 178)),
    "ink": ((14, 18, 38), (45, 56, 100), (132, 175, 234), (53, 87, 159)),
}


def _studio(side: int, style: str, base: float, radius: float) -> Image.Image:
    """Build lit walls, floor and plinth independently of the product pixels."""
    # Work at most at 1200 px. Upscale only the backdrop for larger exports.
    n = min(1200, side)
    axis = (np.arange(n, dtype=np.float32) + 0.5) / n
    x, y = axis[None, :], axis[:, None]
    layer = np.empty((n, n, 3), dtype=np.float32)
    edge = 1.1 / n
    face, lid, shine, rim = _STONE[style]
    if style == "sand":
        layer[:] = (171, 95, 70)
        _mix(layer, (252, 212, 160), _pool(x, y, 0.30, 0.28, 0.77, 1.05))
        # A plaster opening with a recessed curved wall.
        arch = np.hypot(x - 0.53, np.minimum(y - 0.505, 0))
        _mix(layer, (255, 226, 184), _ramp(arch, 0.447, 0.441))
        _mix(layer, (163, 88, 60), _ramp(arch, 0.441, 0.441 - edge))
        inset = _ramp(arch, 0.418, 0.418 - edge)
        _mix(layer, (252, 203, 158), inset * _pool(x, y, 0.37, 0.58, 0.52, 0.45))
        _mix(layer, (255, 235, 211), inset * _pool(x, y, 0.62, 0.20, 0.38, 0.28) * 0.86)
        # Shadows from a window, softened as they cross the studio wall.
        slope = x + y * 0.77
        _mix(layer, (100, 53, 41), 0.24 * _ramp(slope, 0.56, 0.44))
        _mix(layer, (112, 65, 44), 0.27 * _ramp(slope, 1.09, 1.20))
        _mix(layer, (244, 187, 141), _ramp(y, base - 0.067, base - 0.060))
        _mix(layer, (255, 230, 192), _pool(x, y, 0.14, base, 0.42, 0.16) * 0.9)
    elif style == "mint":
        layer[:] = (91, 164, 154)
        _mix(layer, (214, 243, 211), _pool(x, y, 0.36, 0.34, 0.69, 0.61))
        # Two overlapping frosted, backlit discs.
        for cx, cy, radius_d, color in (
            (0.15, 0.26, 0.32, (145, 210, 188)),
            (0.61, 0.47, 0.425, (228, 251, 220)),
        ):
            d = np.hypot(x - cx, y - cy)
            inside = _ramp(d, radius_d, radius_d - edge)
            _mix(layer, color, inside * 0.6)
            _mix(
                layer,
                (247, 255, 237),
                inside * 0.76 * _ramp(d, radius_d - 0.048, radius_d),
            )
            _mix(
                layer,
                (240, 255, 219),
                inside * _pool(x, y, cx - 0.16, cy - 0.11, 0.22, 0.26),
            )
        _mix(layer, (135, 192, 175), _ramp(y, base - 0.076, base - 0.060))
        _mix(layer, (236, 255, 229), _pool(x, y, 0.17, base + 0.056, 0.44, 0.20))
    else:
        layer[:] = (12, 13, 34)
        _mix(layer, (71, 90, 162), _pool(x, y, 0.54, 0.40, 0.5, 0.50))
        _mix(layer, (145, 188, 233), _pool(x, y, 0.24, 0.26, 0.27, 0.33) * 0.74)
        # Directional reflected strips across a dark cyclorama.
        d = np.hypot(x - 0.53, y - 0.49)
        _mix(layer, (183, 213, 249), _ramp(abs(d - 0.414), 0.019, 0) * 0.27)
        _mix(layer, (203, 228, 255), _ramp(abs(d - 0.414), 0.0024, 0.0005) * 0.67)
        _mix(layer, (13, 16, 35), _ramp(y, base - 0.08, base - 0.047))
        _mix(layer, (95, 120, 208), _pool(x, y, 0.82, base + 0.018, 0.25, 0.105) * 0.74)
        _mix(layer, (136, 177, 245), _pool(x, y, 0.08, base, 0.18, 0.07) * 0.6)
    # The side of a cylinder catches a broad light key and a narrow rim.
    dx = (x - 0.5) / radius
    dy = y - base
    tx = np.sqrt(np.maximum(0, 1 - dx * dx))
    depth = radius * 0.202
    h = 0.16
    footprint = np.hypot(dx, dy / depth)
    side_mask = _ramp(abs(dx), 1, 1 - edge) * _ramp(dy, 0, edge)
    side_mask *= _ramp(dy - h, tx * depth + edge, tx * depth - edge)
    _mix(layer, (13, 10, 28), _pool(x, y, 0.60, base + h, radius * 1.23, 0.112) * 0.54)
    _mix(layer, face, side_mask)
    _mix(layer, lid, side_mask * (0.72 * np.exp(-(((dx + 0.61) / 0.64) ** 2)) + 0.08))
    _mix(layer, rim, side_mask * np.exp(-(((dx - 0.942) / 0.074) ** 2)) * 0.88)
    _mix(layer, shine, side_mask * np.exp(-(((dx + 0.81) / 0.086) ** 2)) * 0.32)
    top = _ramp(footprint, 1, 1 - edge / depth)
    _mix(layer, lid, top)
    _mix(layer, shine, top * np.exp(-(((dx + 0.56) / 0.83) ** 2)) * 0.79)
    _mix(layer, shine, top * _ramp(footprint, 0.926, 1))
    # Fixed, monochrome grain prevents unwanted changes between review rounds.
    grain = np.random.default_rng(607).standard_normal((n, n), dtype=np.float32)
    layer += grain[:, :, None] * (1.15 if style == "ink" else 1.72)
    canvas = Image.fromarray(np.clip(layer + 0.5, 0, 255).astype(np.uint8))
    if n != side:
        canvas = canvas.resize((side, side), Image.Resampling.LANCZOS)
    return canvas


def compose(
    source: Image.Image, style: str, side: int = 1200
) -> tuple[Image.Image, Image.Image, Image.Image]:
    """Return the approved plate, binary edit mask and one composited product shot."""
    _bounds(source.size)
    if style not in STYLES or type(side) is not int or not 64 <= side <= 2400:
        raise ValueError("Use sand, mint or ink, with a side length of 64 to 2400")
    product = source.convert("RGBA")
    # Cutout tools often leave extremely faint alpha specks at the original
    # frame boundary. At <= 4/255 opacity even a black-to-white replacement
    # cannot exceed our RGB tolerance. Ignore these when locating the base.
    alpha = product.getchannel("A").point([0] * 5 + list(range(5, 256)))
    bounds = alpha.getbbox()
    if bounds is None:
        raise ValueError("The source has no visible product")
    product.putalpha(alpha)
    product = product.crop(bounds)
    # An ordinary photograph is a print. Keep all four edges and mount it on paper.
    photo = product.getchannel("A").getextrema() == (255, 255)
    w, h = product.size
    scale = min(
        (0.704 if photo else 0.772) * side / w, (0.576 if photo else 0.628) * side / h
    )
    size = max(1, round(w * scale)), max(1, round(h * scale))
    product = product.resize(size, Image.Resampling.LANCZOS)
    if photo:
        product = ImageOps.expand(
            product, border=max(1, round(0.016 * side)), fill=(255, 252, 242, 255)
        )
    alpha = product.getchannel("A")
    if alpha.getbbox() is None:
        raise ValueError("No visible pixels at the requested output size")
    w, h = product.size
    x, y = (side - w) // 2, round(side * 0.46 - h * 0.5)
    base = (y + h) / side
    stage = _studio(side, style, base, max(0.295, 0.5 * w / side + 0.072))
    # Two soft contact shadows, sized from the object's lower silhouette.
    low = alpha.crop((0, int(0.86 * h), w, h)).getbbox()
    left, right = (low[0], low[2]) if low else (0, w)
    cx = x + 0.5 * (left + right)
    extent = max(side * 0.11, (right - left) * 0.50)
    for offset, spread, strength in ((0.025, 0.024, 106), (0.002, 0.005, 140)):
        shadow = Image.new("L", stage.size)
        ImageDraw.Draw(shadow).ellipse(
            (
                cx - extent + offset * side,
                y + h - (spread + 0.005) * side,
                cx + extent + offset * side,
                y + h + (spread + 0.005) * side,
            ),
            fill=strength,
        )
        stage.paste(
            (13, 12, 24), mask=shadow.filter(ImageFilter.GaussianBlur(side * spread))
        )
    # Translucent pixels need their underlying light to be comparable. Freeze the
    # source composite, including its antialiased edge, before exporting a candidate.
    box = (x, y, x + w, y + h)
    approved = stage.crop(box)
    approved.paste(product, mask=alpha)
    silhouette = alpha.point([0] + [255] * 255)
    reference = Image.new("RGB", stage.size, (239, 239, 236))
    reference.paste(approved, (x, y), silhouette)
    mask = Image.new("L", stage.size, 255)
    mask.paste(0, box, silhouette)
    stage.paste(product, (x, y), alpha)
    return reference, mask, stage
