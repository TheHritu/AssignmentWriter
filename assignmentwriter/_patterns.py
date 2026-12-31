"""Repeated printing on graph paper, dot journals and practice sheets."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageFilter


@dataclass
class Pattern:
    """Writing baselines and any column stops measured on a single leaf."""

    name: str
    curves: list
    columns: np.ndarray
    pitch: float


def _red_pixels(rgb):
    """Return a mask of red marks in rgb relative to the paper's colour."""
    red, green, blue = rgb.astype(np.int16).transpose(2, 0, 1)
    # Compare against the tint of the paper rather than assuming white stock.
    redness = np.minimum(red - green, red - blue)
    paper = np.median(redness[::8, ::8])
    return (redness > max(9, paper + 10)) & (green < 244)


def _margin(mask):
    """Return slope, intercept and coverage from mask, or None for a weak margin."""
    h, w = mask.shape
    y, x = np.nonzero(mask[:, : round(0.43 * w)])
    if len(np.unique(y)) < 0.38 * h:
        return None
    width = max(4, int(w * 0.025))
    hits = np.convolve(np.bincount(x, minlength=w), np.ones(width), mode="same")
    near = np.abs(x - hits.argmax()) <= width
    if near.sum() < h * 0.28:
        return None
    for _ in range(3):
        if np.ptp(y[near]) < h * 0.35:
            return None
        m, b = np.polyfit(y[near], x[near], 1)
        near = np.abs(x - (m * y + b)) < max(4, 0.012 * w)
        if near.sum() < h * 0.25:
            return None
    if (
        len(np.unique(y[near])) < 0.32 * h
        or abs(m) > 0.25
        or not 0.01 * w < b + 0.5 * h * m < 0.43 * w
    ):
        return None
    return float(m), float(b), len(np.unique(y[near])) / h


def pattern_edges(rgb, pattern):
    """Trace printed margins without confusing horizontal bands with the binding."""
    from .photo_compositor import _rule_peaks

    w = rgb.shape[1]
    red = _margin(_red_pixels(rgb))
    if pattern.name == "practice":
        # A coloured book cover can be stronger than the faded red
        # divider. Look for a second, less saturated stroke inside it.
        r, g, b = rgb.astype(np.int16).transpose(2, 0, 1)
        faint = (r - g >= 4) & (r > b) & (b >= g - 8)
        faint[:, : round(0.11 * w)] = False
        inner = _margin(faint)
        if inner and inner[2] >= 0.45:
            red = inner
    levels = np.array([np.polyval(c, w / 2) for c in pattern.curves])
    left = red[0] * levels + red[1] if red else np.full(len(levels), 0.045 * w)
    right = np.full(len(levels), 0.955 * w)
    if pattern.name == "seyes":
        # A sloping outer edge can lie inside the photo. Follow the last
        # measured column in each row instead of extending onto the desk.
        for i, y in enumerate(levels.round().astype(int)):
            strip = rgb[max(0, y - 8) : y + 8, :, 1]
            peaks = _rule_peaks(strip.mean(axis=0), 0.85, 7)
            gaps = np.diff(peaks)
            regular = (gaps > 0.7 * pattern.pitch) & (gaps < 1.55 * pattern.pitch)
            # Follow one uninterrupted run. Isolated peaks from rings
            # or the opposite page can otherwise extend the writing area.
            groups = np.split(peaks, np.flatnonzero(~regular) + 1)
            stops = max(groups, key=len)
            if len(stops) >= 5:
                right[i] = min(right[i], stops[-1])
                left[i] = max(left[i], stops[0])
        # A crease can hide several columns on just one row. Retain a
        # measured red margin and smooth isolated changes in the outer edge.
        if red:
            left = red[0] * levels + red[1]
        else:
            left[:] = np.median(left)
        right = np.median(
            np.lib.stride_tricks.sliding_window_view(np.pad(right, 2, mode="edge"), 5),
            axis=1,
        )
    return left, right


def _strips(gray):
    """Measure thin strokes across several strips, allowing for faint dots."""
    from .photo_compositor import _rule_peaks

    radius = max(8, min(24, gray.shape[1] // 18))
    for fraction in (0.55, 0.36, 0.72):
        x = round(fraction * gray.shape[1])
        signal = gray[:, x - radius : x + radius].mean(axis=1)
        yield x, _rule_peaks(signal, 0.85, 4)


def _regular(strips):
    """Return a regularly spaced sequence supported by at least two strips."""
    from .photo_compositor import _longest_regular_chain

    gaps = np.concatenate([np.diff(peaks) for _, peaks in strips])
    gaps = gaps[(gaps >= 6) & (gaps <= 120)]
    if len(gaps) < 12:
        return np.array([]), 0
    modes = np.unique(np.rint(gaps))
    votes = (abs(gaps[:, None] - modes) < np.maximum(1.4, 0.09 * modes)).sum(axis=0)
    if votes.max() < max(10, 0.48 * len(gaps)):
        return np.array([]), 0
    pitch = modes[votes.argmax()]
    chains = [_longest_regular_chain(peaks, pitch) for _, peaks in strips]
    if sum(len(c) >= 6 for c in chains) < 2:
        return np.array([]), 0
    chain = max(chains, key=len)
    return chain, float(np.median(np.diff(chain)))


def _practice_rows(peaks, count=4):
    """Return a single baseline per group of three or four practice rules."""
    if len(peaks) < 12:
        return np.array([])
    gaps = np.diff(peaks)
    groups = np.lib.stride_tricks.sliding_window_view(gaps, count)
    short = groups[:, :-1]
    step = np.median(short, axis=1)
    even = (np.ptp(short, axis=1) < 0.24 * step) & (step >= 5)
    separated = (groups[:, -1] > 1.32 * step) & (groups[:, -1] < 2.8 * step)
    starts = np.flatnonzero(even & separated)
    if len(starts) < 3 or count * len(starts) < 0.5 * len(peaks):
        return np.array([])
    if starts[-1] + 2 * count <= len(peaks):
        starts = np.append(starts, starts[-1] + count)
    return peaks[starts + count - 2]


def _trace_bands(gray, rows, pitch):
    """Follow selected baselines across a curved leaf without jumping to the next band."""
    from .photo_compositor import _rule_peaks

    w = gray.shape[1]
    xs = np.linspace(round(0.12 * w), round(0.90 * w), 17).astype(int)
    points = np.full((len(xs), len(rows)), np.nan)
    centre = np.argmin(abs(xs - 0.55 * w))
    for direction in (-1, 1):
        expected = rows.copy()
        for j in range(centre, len(xs) if direction > 0 else -1, direction):
            x = xs[j]
            peaks = _rule_peaks(gray[:, x - 8 : x + 8].mean(axis=1), 0.85, 4)
            if not len(peaks):
                continue
            measured = peaks[np.argmin(abs(peaks[:, None] - expected), axis=0)]
            good = abs(measured - expected) < 0.13 * pitch
            points[j, good] = measured[good]
            expected[good] = measured[good]
    # Adjacent bands share the page bend even where a word covers one line.
    shape = np.zeros(len(xs))
    for i, values in enumerate(points - rows):
        if np.isfinite(values).sum() >= 3:
            shape[i] = np.nanmedian(values)
    bend = np.polyfit(xs, shape, 2)
    return [bend + [0, 0, y] for y in rows]


def paper_pattern(gray):
    """Return a measured repeating pattern, or None for conventional ruling."""
    horizontal = list(_strips(gray))
    bands = [_practice_rows(peaks) for _, peaks in horizontal]
    if sum(len(b) >= 3 for b in bands) < 2:
        bands = [_practice_rows(peaks, 3) for _, peaks in horizontal]
    columns = np.array([], dtype=int)
    if sum(len(b) >= 3 for b in bands) >= 2:
        rows = max(bands, key=len)
        pitch = float(np.median(np.diff(rows)))
        name = "practice"
    else:
        cols, across = _regular(list(_strips(gray.T)))
        if not across or np.ptp(cols) < 0.28 * gray.shape[1]:
            return None
        rows, pitch = _regular(horizontal)
        if not pitch and across > 18:
            # A foreshortened French page can have subdivisions only four
            # pixels apart. The usual separation filter misses those peaks.
            from .photo_compositor import _find_1d_peaks

            x = gray.shape[1] // 2
            profile = gray[:, x - 9 : x + 9].mean(axis=1)
            peaks = _find_1d_peaks(profile, min_dist=4, smooth_k=7, sigma_thr=1.85, min_abs_thr=1)
            gaps = np.diff(peaks)
            if len(gaps) >= 28 and (abs(gaps * 4 - across) < 0.35 * across).mean() > 0.62:
                rows, pitch = peaks, float(np.median(gaps))
        if not pitch or np.ptp(rows) < 0.38 * gray.shape[0]:
            return None
        if 3.2 < across / pitch < 5.2 and len(rows) >= 16:
            # French ruling has three light guidelines between main rules.
            y = np.rint(rows).astype(int)
            strip = gray[:, gray.shape[1] // 2 : 3 * gray.shape[1] // 5]
            strength = (strip[np.maximum(y - 3, 0)] - strip[y]).mean(axis=1)
            offset = np.argmax([np.median(strength[i::4]) for i in range(4)])
            rows = rows[offset::4]
            spacing = np.diff(rows)
            rows = rows[np.r_[False, abs(spacing - across) < 0.40 * across]]
            if len(rows) < 4:
                return None
            pitch = float(np.median(np.diff(rows)))
            return Pattern("seyes", _trace_bands(gray, rows, pitch), columns, pitch)
        if np.ptp(cols) < 0.42 * gray.shape[1] or not 0.78 < pitch / across < 1.28:
            return None
        columns = np.rint(cols).astype(int)
        # A dot row has very little continuous support between column stops.
        y = np.rint(rows).astype(int)
        d = max(2, round(0.25 * pitch))
        # Compare the strongest ridge within a narrow band to tolerate
        # slight rotation. Isolated dots leave most columns untouched.
        band = np.clip(y[:, None] + np.arange(-d, d + 1), 0, len(gray) - 1)
        ridge = np.ptp(gray[band], axis=1)
        name = "dots" if np.median((ridge > 12).mean(axis=1)) < 0.38 else "grid"

    if len(rows) < 3 or pitch > 0.22 * len(gray):
        return None
    curves = [np.array([0.0, 0.0, y]) for y in rows]
    if name == "practice":
        curves = _trace_bands(gray, rows, pitch)
    return Pattern(name, curves, columns, pitch)


def _intersections(shape, pattern):
    """Return narrow row and column bands around the measured print."""
    h, w = shape
    rows = np.rint([curve[-1] for curve in pattern.curves]).astype(int)
    offsets = np.arange(-2, 3)
    ys = np.clip(rows[:, None] + offsets, 0, h - 1)
    xs = np.clip(pattern.columns[:, None] + offsets, 0, w - 1)
    return ys, xs


def aligned_grid(contrast, pattern):
    """Check that straight row and column bands follow the printed grid."""
    rows, cols = _intersections(contrast.shape, pattern)
    # Measure only inside the grid. A wide header or blank border says
    # nothing about straightness. Allow one pixel of drift on either side.
    left, right = cols[0, 2], cols[-1, 2]
    top, bottom = rows[0, 2], rows[-1, 2]
    horizontal = contrast[rows[:, 1:-1], left:right].max(axis=1) > 5
    vertical = contrast[top:bottom, cols[:, 1:-1]].max(axis=2) > 5
    return horizontal.mean() >= 0.90 and vertical.mean() >= 0.90


def dark_lattice(contrast, pattern):
    """Check whether most printed intersections are as dark as pen strokes."""
    ys, xs = _intersections(contrast.shape, pattern)
    samples = contrast[ys[:, None, :, None], xs[None, :, None, :]]
    return np.median(samples.max(axis=(2, 3))) >= (160 if pattern.name == "dots" else 115)


def remove_print(ink, contrast, pattern):
    """Remove repeating print from the ink mask, retaining darker or irregular strokes."""
    pitch = pattern.pitch
    if pattern.name == "dots":
        # Match dots one pitch away in each direction. A nearby handwritten
        # stroke should survive even if it touches a dot.
        hits = (
            np.asarray(
                Image.fromarray((contrast > 6).astype("uint8") * 255).filter(
                    ImageFilter.MaxFilter(5)
                )
            )
            > 0
        )
        dy = round(pitch)
        dx = round(np.median(np.diff(pattern.columns)))
        neighbours = np.zeros_like(contrast, dtype=np.uint8)
        neighbours[dy:] += hits[:-dy]
        neighbours[:-dy] += hits[dy:]
        neighbours[:, dx:] += hits[:, :-dx]
        neighbours[:, :-dx] += hits[:, dx:]
        # Curvature can move a whole row of dots relative to the centre.
        # Require repetition in two directions for points far from a row.
        nearest = np.zeros_like(hits)
        for curve in pattern.curves:
            y = round(curve[-1])
            radius = max(3, round(pitch * 0.28))
            nearest[max(0, y - radius) : y + radius + 1] = True
        printed = contrast < 160
        if dark_lattice(contrast, pattern):
            # Only relax the contrast check at measured dot positions.
            # Keep nearby pen strokes even on a black-and-white scan.
            rows, cols = _intersections(ink.shape, pattern)
            printed[rows.ravel()[:, None], cols.ravel()] = True
        ink[(nearest | (neighbours >= 3)) & (neighbours >= 2) & printed] = False
        return

    # A square grid can bend at the spine. Look for continuous short runs
    # locally, including secondary rules which are not writing baselines.
    mask = Image.fromarray((contrast > 4).astype("uint8") * 255)
    thick = mask.filter(ImageFilter.MaxFilter(3))
    radius = max(6, min(13, round(pitch * 0.55)))
    along = np.asarray(thick.filter(ImageFilter.BoxBlur((radius, 0)))) > 184
    if pattern.name != "practice":
        along |= np.asarray(thick.filter(ImageFilter.BoxBlur((0, radius)))) > 184
    # Leave high-contrast pen strokes intact at crossings.
    limit = 160 if pattern.name == "practice" else 115
    ink[along & (contrast < limit)] = False
