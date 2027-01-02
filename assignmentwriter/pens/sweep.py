"""Turn a nib track into patches of paper coverage and deposited ink."""

import math
from dataclasses import replace
from functools import lru_cache

import numpy as np


@lru_cache(maxsize=48)
def offsets(r):
    """Return the integer sampling grid for a square of radius r, centred at zero."""
    coords = np.arange(-r, r + 1, dtype=np.int32)
    return np.tile(coords, len(coords)), np.repeat(coords, len(coords))


def _subdivide(track, factor):
    """Split long intervals into shorter samples, sharing their ink equally."""
    motion = track.motion
    step = np.clip(
        np.sqrt(track.b**3 / np.maximum(track.a, 0.01)) * 0.56,
        0.075,
        0.16 if factor > 1 else 0.47,
    )
    counts = np.maximum(1, np.ceil(motion.ds / step).astype(int))
    parent = np.repeat(np.arange(len(counts)), counts)
    starts = np.cumsum(counts) - counts
    # Place each subsample at the centre of its part of the interval.
    fraction = (np.arange(len(parent)) - starts[parent] + 0.5) / counts[parent] - 0.5
    distances = motion.ds[parent]
    tangents = motion.tangent[parent]
    return replace(
        track,
        xy=track.xy[parent] + (distances * fraction)[:, None] * tangents,
        amount=track.amount[parent] / counts[parent],
        motion=replace(motion, ds=distances / counts[parent], tangent=tangents),
        **{key: getattr(track, key)[parent] for key in ("a", "b", "angle", "defect")},
    )


def _contacts(track, start, batch_size, factor):
    """Return sample positions and ink amounts, splitting the end caps' share."""
    xy = track.xy[start : start + batch_size] * factor
    count = len(xy)
    local = np.arange(count)
    motion = track.motion
    first = start == 0 and motion.ds[0] > 0
    last = start + count == len(track.a) and motion.ds[-1] > 0
    if first:
        local = np.r_[0, local]
    if last:
        local = np.r_[local, count - 1]
    if first or last:
        xy = xy[local]
        if first:
            xy[0] -= motion.tangent[0] * motion.ds[0] * factor / 2
        if last:
            xy[-1] += motion.tangent[-1] * motion.ds[-1] * factor / 2

    indices = start + local
    amounts = track.amount[indices] / np.bincount(local)[local]
    return indices, xy, amounts


def _nib_distance(profile, dx, dy, a, b, angle):
    """Return signed distance to the nib edge and position across its minor axis."""
    if profile.shape == "disc":
        x, y = dx, dy
    else:
        c, s = np.cos(angle), np.sin(angle)
        x, y = dx * c + dy * s, dy * c - dx * s
    if profile.shape == "chisel":
        radius = b * profile.radius
        qx, qy = abs(x) - a + radius, abs(y) - b + radius
        distance = np.hypot(qx.clip(0), qy.clip(0)) + np.maximum(qx, qy).clip(max=0) - radius
    elif profile.shape == "disc":
        distance = np.sqrt(x * x + y * y) - a
    else:
        # First-order distance to a rotated ellipse near its edge.
        rho = np.hypot(x / a, y / b)
        distance = (rho - 1) * np.where(
            rho < 1e-6, b, rho / np.maximum(1e-6, np.hypot(x / a**2, y / b**2))
        )
    return distance, y


def _footprint(track, profile, indices, amounts, dx, dy, factor, softness):
    """Return the fraction of each pixel touched and the ink it receives."""
    a, b = (axis[indices, None].astype("f") * factor for axis in (track.a, track.b))
    angle = track.angle[indices, None].astype("f")
    distance, nib_y = _nib_distance(profile, dx, dy, a, b, angle)
    coverage = np.clip(0.5 - distance / softness, 0, 1)
    coverage[amounts <= 0] = 0
    # A very fine tip can fall between sample centres. Keep its nearest pixel.
    empty = (coverage.max(axis=1) == 0) & (amounts > 0)
    if empty.any():
        coverage[empty, np.argmin(distance[empty], axis=1)] = np.minimum(
            1, np.pi * a[empty, 0] * b[empty, 0]
        )
    kernel = coverage.copy()
    if profile.model == "ballpoint":
        kernel *= 0.63 + 0.37 * np.minimum(1.0, -distance / a + 0.55)
    elif profile.model == "marker" and profile.edge_gain:
        kernel *= 1 + profile.edge_gain * np.exp(-abs(distance))
    elif profile.model == "brush":
        kernel *= 1 + 0.11 * np.cos(7 * nib_y / b)
    if track.defect[indices].any():
        tangent = track.motion.tangent[indices].astype("f")
        side = (dx * tangent[:, 1:2] - dy * tangent[:, :1]) / a
        if profile.model == "brush":
            stripe = 0.5 + 0.5 * np.cos(side * 25)
        else:
            stripe = np.exp(-12 * side**2)
        kernel *= 1 - 0.94 * track.defect[indices, None].astype("f") * stripe
    # Distribute only the ink supplied by the reservoir, even at a page edge.
    kernel *= (amounts / np.maximum(1e-20, kernel.sum(axis=1, dtype=float)))[:, None]
    return coverage, kernel


def _combine(ix, iy, coverage, kernel, factor):
    """Merge overlapping contacts by peak coverage and total ink per pixel."""
    x0, y0 = ix.min() // factor, iy.min() // factor
    width = ix.max() // factor - x0 + 1
    height = iy.max() // factor - y0 + 1
    pixels = ((iy - y0 * factor) * (width * factor) + ix - x0 * factor).ravel()
    keep = coverage.ravel() > 0
    pixels = pixels[keep]
    mask = np.zeros(width * height * factor**2, np.float32)
    np.maximum.at(mask, pixels, coverage.ravel()[keep])
    ink = np.bincount(pixels, weights=kernel.ravel()[keep], minlength=len(mask))
    if factor != 1:
        mask = mask.reshape(height, factor, width, factor).mean(axis=(1, 3))
        ink = ink.reshape(height, factor, width, factor).sum(axis=(1, 3))
    return int(x0), int(y0), mask.reshape(height, width), ink.reshape(height, width).astype("f")


def sweep(track, settings, limit_mb=32):
    """Yield (left, top, coverage, ink) patches in output pixels, within the memory budget."""
    profile = settings.profile
    factor = {"draft": 1, "balanced": 1, "fine": 4}[settings.quality]
    softness = 1.23 if settings.quality == "draft" else 1.0
    if factor > 1 or np.min(track.b) < 0.6:
        track = _subdivide(track, factor)

    extent = np.hypot(track.a, track.b) if profile.shape == "chisel" else track.a
    radius = math.ceil(float(np.max(extent)) * factor + 0.55)
    # Budget about 100 bytes per sample pixel for the intermediate arrays.
    bytes_per_contact = 100 * (2 * radius + 1) ** 2
    batch_size = min(768, int((limit_mb * 1024**2) // bytes_per_contact))
    if batch_size < 1:
        raise ValueError("Footprint exceeds working memory. Reduce width or use balanced quality.")

    ox, oy = offsets(radius)
    for start in range(0, len(track.a), batch_size):
        indices, xy, amounts = _contacts(track, start, batch_size, factor)
        if not amounts.any():
            continue
        xs, ys = xy.astype(np.float32).T
        ix = np.floor(xs).astype(np.int32)[:, None] + ox
        iy = np.floor(ys).astype(np.int32)[:, None] + oy
        dx = ix.astype("f") + 0.5 - xs[:, None]
        dy = iy.astype("f") + 0.5 - ys[:, None]
        coverage, kernel = _footprint(track, profile, indices, amounts, dx, dy, factor, softness)
        yield _combine(ix, iy, coverage, kernel, factor)
