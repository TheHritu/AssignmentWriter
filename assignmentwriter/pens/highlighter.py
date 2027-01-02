"""Chisel-tip highlighter strokes and translucent ink on paper."""

import math

import numpy as np
from PIL import Image


def swipe(layer, start, end, baseline, unit, color, rng):
    """Paint a continuous pass across a phrase on an RGBA layer, in layer pixels.

    The x-height sets the nib width. Use a separate stream for the felt texture
    so changing the size of the patch never changes the following handwriting.
    """
    lead, trail, angle = rng.random(3)
    drift = float(np.clip(rng.normal(), -2, 2))
    texture = np.random.default_rng(int(angle * 2**32))
    left = start - (0.32 + 0.17 * lead) * unit
    right = end + (0.36 + 0.24 * trail) * unit
    x0 = max(0, math.floor(left - unit))
    x1 = min(layer.width, math.ceil(right + unit))
    y0 = max(0, math.floor(baseline - 2.2 * unit))
    y1 = min(layer.height, math.ceil(baseline + unit))
    if x1 <= x0 or y1 <= y0:
        return

    x = np.arange(x0, x1, dtype=np.float32) + 0.5
    y = np.arange(y0, y1, dtype=np.float32)[:, None] + 0.5

    def variation(pitch):
        """Interpolate small changes in hand position along the stroke."""
        count = 2 + int((x1 - x0) / max(1, pitch * unit))
        values = texture.uniform(-1, 1, count)
        return np.interp(x, np.linspace(x0, x1, count), values).astype(np.float32)

    # The two edges move together. Pressure also changes how much of the
    # broad face touches the page, independently of the path of the hand.
    progress = (x - left) / max(1, right - left)
    center = -0.58 + 0.14 * drift * (progress - 0.5) + 0.11 * variation(3.5)
    pressure = variation(2.5)
    half = 0.98 + 0.065 * pressure + 0.028 * variation(0.36)
    across = ((y - baseline) / unit - center) / half
    edge = 1 - np.abs(across)

    # A sloping cut across the tip leaves a bevel at both ends. A few
    # fibres trail off as the writer lifts the highlighter.
    along = x + (0.15 + 0.18 * angle) * unit * across
    fibres = texture.normal(0, 1, 49).astype(np.float32)
    grain = np.interp(across, np.linspace(-1, 1, len(fibres)), fibres).astype(np.float32)
    cap = np.minimum(along - left, right - along) / unit
    cap -= 0.14 * across**6 + 0.032 * grain
    feather = max(0.095, 1 / unit)
    contact = np.clip(0.5 + np.minimum(edge, cap) / feather, 0, 1)

    # Dye gathers along the outer edge and at the start of a pass.
    density = 0.76 + 0.06 * pressure + 0.065 * grain
    density += 0.16 * np.exp(-(((edge - 0.09) / 0.07) ** 2))
    density += 0.12 * np.exp(-(((along - left) / (0.34 * unit)) ** 2))
    alpha = np.rint(255 * contact * np.clip(density, 0, 1)).astype(np.uint8)
    patch = Image.new("RGBA", (x1 - x0, y1 - y0), color)
    patch.putalpha(Image.fromarray(alpha))
    layer.alpha_composite(patch, (x0, y0))


def tint(paper, marks):
    """Filter the paper in place through the dye without whitening dark rules or shadows."""
    box = marks.getbbox()
    if not box:
        return
    left, top, right, bottom = box
    for y in range(top, bottom, 128):
        band = (left, y, right, min(y + 128, bottom))
        patch = marks.crop(band)
        if not patch.getbbox():
            continue
        rgba = np.asarray(patch, dtype=np.float32) / 255
        dye, coverage = rgba[:, :, :3], rgba[:, :, 3:]
        base = np.asarray(paper.crop(band).convert("RGB"), dtype=np.float32)

        # Transparent dye filters reflected light. On lit paper a fluorescent
        # ink also returns some of that light in its strongest colour channels.
        light = np.clip((base - 72) / 104, 0, 1)
        fluorescence = np.ptp(dye, axis=2, keepdims=True) * np.maximum(2 * dye - 1, 0)
        stained = base * dye + (255 - base) * light * fluorescence
        result = base + coverage * (stained - base)
        paper.paste(Image.fromarray(np.rint(result).astype(np.uint8)), band)
