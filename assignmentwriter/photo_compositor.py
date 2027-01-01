"""Find the ruling in notebook photos and blend ink along each line."""

from __future__ import annotations

import math
import warnings
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
from PIL import Image, ImageFilter

from . import engine_essay as he_essay
from ._layout import draw_line, essay_engine, plan, take_page
from ._motion import fatigue_at, texture
from ._ruled import RenderOptions
from .notebook import layout_for, prepare, sources

RGB = Tuple[int, int, int]


def _enhance_photo(rgb: np.ndarray) -> np.ndarray:
    # Lift the midtones without washing out the printed ruling.
    """Return the rgb photo with adjusted contrast and lighting."""
    pixels = rgb.astype(np.float32) / 255.0
    contrasted = np.clip(0.5 + (pixels - 0.5) * 1.07, 0.0, 1.0)
    return np.clip(np.power(contrasted, 0.96) * 255.0, 0, 255).astype(np.uint8)


def _find_1d_peaks(
    signal: np.ndarray,
    *,
    is_dark: bool = True,
    min_dist: int = 16,
    smooth_k: int = 11,
    sigma_thr: float = 4.0,
    min_abs_thr: float = 3.5,
) -> np.ndarray:
    """Return subpixel positions of peaks in signal at least min_dist apart.

    Set is_dark for valleys and smooth_k for the smoothing window. The
    threshold uses both sigma_thr and the absolute floor min_abs_thr.
    """
    k = max(3, smooth_k | 1)
    pad = np.pad(signal, k // 2, mode="edge")
    smooth = np.convolve(pad, np.ones(k) / k, mode="valid")
    hp = (smooth - signal) if is_dark else (signal - smooth)

    med = float(np.median(hp))
    mad = float(np.median(np.abs(hp - med))) + 1e-6
    thr = max(min_abs_thr, med + sigma_thr * mad)

    peaks: List[float] = []
    i = 2
    n = len(hp)
    while i < n - 2:
        if hp[i] > thr and hp[i] >= hp[i - 1] and hp[i] >= hp[i + 1]:
            sub = np.clip(hp[i - 2 : i + 3], 0.0, None)
            denom = float(np.sum(sub))
            cy = i + (float(np.sum(np.arange(-2, 3) * sub) / denom) if denom > 1e-6 else 0.0)
            if not peaks or (cy - peaks[-1]) >= min_dist:
                peaks.append(cy)
            elif hp[i] > hp[min(n - 1, max(0, int(round(peaks[-1]))))]:
                peaks[-1] = cy
            i += 3
        else:
            i += 1
    return np.array(peaks, dtype=np.float64)


def _longest_regular_chain(peaks: np.ndarray, med_hint: Optional[float] = None) -> np.ndarray:
    """Return the longest regular run of peaks near the spacing given by med_hint."""
    if len(peaks) < 3:
        return peaks
    diffs = np.diff(peaks)
    if med_hint is not None:
        med = med_hint
    else:
        valid = diffs[(diffs >= 12.0) & (diffs <= 80.0)]
        med = float(np.median(valid)) if len(valid) else float(np.median(diffs))

    # Find a continuous sequence of observations, allowing one or two missing
    # rules and ignoring isolated shadow edges between lines. Reward directly
    # observed neighbours more than jumps across a gap.
    scores = np.ones(len(peaks))
    parent = np.full(len(peaks), -1)
    for i, y in enumerate(peaks):
        for j in range(i - 1, -1, -1):
            distance = (y - peaks[j]) / med
            if distance > 3.2:
                break
            steps = round(distance)
            if steps < 1 or abs(distance - steps) > 0.2:
                continue
            score = scores[j] + 1.0 - 0.24 * (steps - 1) - abs(distance - steps)
            if score > scores[i]:
                scores[i], parent[i] = score, j
    i = int(scores.argmax())
    best = []
    while i >= 0:
        best.append(peaks[i])
        i = parent[i]
    return np.asarray(best[::-1])


def _fill_gaps(curves, width, pitch):
    """Return curves with gaps filled where spacing across width agrees with pitch."""
    if len(curves) < 5:
        return curves
    check = np.array([0.23, 0.5, 0.83]) * width
    out = [curves[0]]
    for upper, lower in zip(curves, curves[1:]):
        multiples = _eval_poly(lower - upper, check) / pitch
        count = round(float(multiples[1]))
        if count in (2, 3) and np.max(np.abs(multiples - count)) < 0.22:
            for i in range(1, count):
                out.append(upper + (lower - upper) * (i / count))
        out.append(lower)
    return out


def _eval_poly(coeffs: np.ndarray, x: np.ndarray | float) -> np.ndarray | float:
    """Evaluate a detected or refined baseline at one or more columns."""
    if len(coeffs) != 3:
        return np.polyval(coeffs, x)
    return coeffs[0] * (x * x) + coeffs[1] * x + coeffs[2]


def _rule_peaks(profile, threshold, min_dist=14):
    """Return dark peaks in profile whose local contrast meets threshold."""
    peaks = _find_1d_peaks(
        profile,
        min_dist=min_dist,
        smooth_k=11,
        sigma_thr=3.8 if threshold == 3.0 else 5.0,
        min_abs_thr=threshold,
    )
    if not len(peaks):
        return peaks

    index = np.rint(peaks).astype(int)
    above = profile[np.maximum(0, index - 5)]
    below = profile[np.minimum(len(profile) - 1, index + 5)]
    core = np.minimum(profile[index], np.minimum(profile[index - 1], profile[index + 1]))
    return peaks[np.minimum(above, below) - core >= 0.72 * threshold]


def _scan_ruling(gray, xs, *, faint=False):
    """Sample gray at xs and return rule candidates, pitch, anchor and anchor peaks."""
    height, width = gray.shape
    top, bottom = int(height * 0.05), int(height * 0.96)
    profiles = []
    for x in xs:
        centre = int(round(x))
        strip = gray[top:bottom, max(0, centre - 16) : min(width, centre + 16)]
        profiles.append(strip.mean(axis=1))

    # Try faint rules only when normal contrast fails. Five of nine strips must agree.
    separation = min(14, max(6, height // 60))
    for threshold in ((0.85,) if faint else (3.0, 0.85)):
        candidates = []
        spacings = []
        for profile in profiles:
            if faint:
                peaks = _find_1d_peaks(
                    profile, min_dist=separation, smooth_k=7, sigma_thr=1.85, min_abs_thr=0.85
                )
            else:
                peaks = _rule_peaks(profile, threshold, separation)
            candidates.append(peaks + top)
            if len(peaks) >= 4:
                gaps = np.diff(peaks)
                spacings.extend(gaps[(gaps >= separation - 1) & (gaps <= max(80.0, height * 0.10))])
        if not spacings:
            continue

        # Pen strokes add short gaps between the true rules. On a partly
        # filled sheet those can outnumber the rules and skew the median.
        gaps = np.asarray(spacings)
        centres = np.unique(np.rint(gaps))
        votes = [np.count_nonzero(abs(gaps - d) <= max(2, 0.08 * d)) for d in centres]
        mode = centres[np.argmax(votes)]
        cluster = gaps[abs(gaps - mode) <= max(2, 0.08 * mode)]
        pitch = float(np.median(cluster if len(cluster) >= 5 else gaps))
        chains = [_longest_regular_chain(peaks, med_hint=pitch) for peaks in candidates]
        if sum(len(chain) >= 4 for chain in chains) < 5:
            continue

        # Prefer the centre of the page when several strips have the same coverage.
        middle = len(xs) // 2
        anchor = max(range(len(xs)), key=lambda i: (len(chains[i]), -abs(i - middle)))
        return candidates, pitch, anchor, chains[anchor]

    raise RuntimeError("Could not detect consistent ruling. Supply --first-line and --row-gap.")


def _trace_rule(xs, candidates, anchor, start_y, tolerance):
    """Return sorted points along one rule, starting at start_y in the anchor strip.

    Follow candidates across xs within tolerance of the predicted position.
    """
    points = [(float(xs[anchor]), float(start_y))]
    for step in (1, -1):
        y = float(start_y)
        slope = 0.0
        stop = len(xs) if step == 1 else -1
        for index in range(anchor + step, stop, step):
            dx = float(xs[index] - xs[index - step])
            predicted = y + slope * dx
            peaks = candidates[index]
            if len(peaks):
                closest = float(peaks[np.argmin(np.abs(peaks - predicted))])
                if abs(closest - predicted) <= tolerance:
                    slope = (closest - y) / dx
                    y = closest
                    points.append((float(xs[index]), y))
                    continue
            y = predicted
    return sorted(points)


def _fit_rule(points):
    """Return a quadratic fit to points, using a line when samples are sparse."""
    xs, ys = np.asarray(points, dtype=np.float64).T.copy()
    curve = np.polyfit(xs, ys, 2)
    residuals = np.abs(ys - _eval_poly(curve, xs))
    inliers = residuals <= max(2.2, float(np.median(residuals)) * 2.5)
    count = np.count_nonzero(inliers)
    if count >= 5:
        return np.polyfit(xs[inliers], ys[inliers], 2)
    if count >= 3:
        slope, intercept = np.polyfit(xs[inliers], ys[inliers], 1)
        return np.array([0.0, slope, intercept], dtype=np.float64)
    return curve


def _smooth_rules(curves, centre):
    """Return curves with unusual bends corrected around the column centre."""
    if len(curves) < 5:
        return curves

    def typical(values, minimum):
        """Return the median of values and an outlier tolerance no smaller than minimum."""
        median = float(np.median(values))
        deviation = float(np.median(np.abs(values - median))) + 1e-9
        return median, max(4.5 * deviation, minimum)

    coefficients = np.asarray(curves, dtype=np.float64)
    bend, bend_limit = typical(coefficients[:, 0], 3e-5)
    slope, slope_limit = typical(coefficients[:, 1], 0.025)
    smoothed = []
    for i, curve in enumerate(curves):
        if abs(curve[0] - bend) > bend_limit or abs(curve[1] - slope) > slope_limit:
            midpoint = float(_eval_poly(curve, centre))
            if 0 < i < len(curves) - 1:
                curve = 0.5 * (curves[i - 1] + curves[i + 1])
                curve[2] += midpoint - float(_eval_poly(curve, centre))
            else:
                # Near the bottom of a curled page the local slope can be
                # the opposite of the page median. Follow the adjacent row.
                curve = curves[1 if i == 0 else -2].copy()
                curve[2] += midpoint - float(_eval_poly(curve, centre))
        smoothed.append(curve)
    return smoothed


def _leading_rule(gray, curves, pitch):
    """Recover a missed first rule only if the paper confirms it across the page."""
    h, w = gray.shape
    # Estimate the gap from several rows. An ascender near the anchor
    # can pull the end of a single fit towards the line above it.
    samples = np.linspace(0.25 * w, 0.8 * w, 9)
    rows = np.array([_eval_poly(c, samples) for c in curves[:6]])
    spacing = np.median(np.diff(rows, axis=0), axis=0)
    estimates = rows - np.arange(1, len(rows) + 1)[:, None] * spacing
    expected = np.polyfit(samples, np.median(estimates, axis=0), 2)
    if _eval_poly(expected, w / 2) < 1.25 * pitch:
        return None
    xs = np.linspace(0.22 * w, 0.82 * w, 65).astype(int)
    radius = max(3, round(0.35 * pitch))
    offsets = np.arange(-radius, radius + 1)
    y = np.rint(_eval_poly(expected, xs)).astype(int)
    profile = gray[(y + offsets[:, None]).clip(0, h - 1), xs]
    paper = np.minimum(np.median(profile[:2], axis=0), np.median(profile[-2:], axis=0))
    depth = np.maximum(0, paper - profile)
    good = depth.max(axis=0) >= 6
    if good.mean() < 0.72:
        return None
    centre = y + (offsets @ depth) / np.maximum(1, depth.sum(axis=0))
    return _fit_rule(list(zip(xs[good], centre[good])))


def _below_flap(gray, curves, pitch):
    """Skip a folded pad cover that casts a wide shadow over the top rows."""
    h, w = gray.shape
    if len(curves) < 8 or pitch < 6:
        return curves
    tone = np.median(gray[: h // 2, w // 4 : 3 * w // 4], axis=1)
    radius = max(2, round(pitch * 0.2))
    smoothed = np.convolve(tone, np.ones(radius) / radius, mode="valid")
    if len(smoothed) < 6 * radius:
        return curves
    paper = np.median(smoothed[-len(smoothed) // 4 :])
    dip = np.flatnonzero(smoothed < 0.73 * paper)
    if len(dip) < radius or dip[0] < 0.05 * h or dip[-1] > 0.30 * h:
        return curves
    if smoothed[: dip[0]].max() < 0.92 * paper:
        return curves
    rows = [c for c in curves if _eval_poly(c, w / 2) > dip[-1] + pitch]
    return rows if len(rows) >= 5 else curves


def _detect_line_grid(img_rgb: Image.Image) -> List[np.ndarray]:
    """Trace the horizontal rules in the centre before looking for either margin."""
    width = img_rgb.width
    gray = np.asarray(img_rgb.convert("L"), dtype=np.float32)
    xs = np.linspace(int(width * 0.22), int(width * 0.86), 9)
    candidates, pitch, anchor, rows = _scan_ruling(gray, xs)
    # A dark shadow can hide the first half of a lightly printed sheet.
    # Only accept a longer, fainter trace if the original spacing survives
    # and at least five strips carry it over most of the page.
    if len(rows) >= 6 and (
        rows[0] > 0.25 * len(gray)
        or np.ptp(rows) < 0.63 * len(gray)
        or np.max(np.diff(rows)) > 1.7 * pitch
    ):
        try:
            extra = _scan_ruling(gray, xs, faint=True)
        except RuntimeError:
            extra = None
        if extra is not None:
            peaks, step, _, chain = extra
            supported = sum(
                np.count_nonzero(abs(np.diff(p) - step) < 0.18 * step) >= 0.5 * len(gray) / step
                for p in peaks
            )
            if supported >= 5 and abs(step - pitch) < 0.13 * pitch and len(chain) > len(rows):
                candidates, pitch, anchor, rows = extra
    curves = []
    for y in rows:
        points = _trace_rule(xs, candidates, anchor, y, tolerance=0.42 * pitch)
        if len(points) >= 5:
            curves.append(_fit_rule(points))

    centre = float(width * 0.5)
    curves.sort(key=lambda curve: float(_eval_poly(curve, centre)))
    curves = _fill_gaps(_smooth_rules(curves, centre), width, pitch)
    if len(curves) >= 6:
        # Two traces can converge on the same rule under handwriting.
        # Retain the one whose spacing agrees with the surrounding rows.
        for i in range(len(curves) - 2, -1, -1):
            if _eval_poly(curves[i + 1] - curves[i], centre) >= 0.55 * pitch:
                continue
            above = _eval_poly(curves[i] - curves[i - 1], centre) if i else 0
            below = _eval_poly(curves[i + 2] - curves[i + 1], centre) if i + 2 < len(curves) else 0
            curves.pop(i if above < below else i + 1)
    if len(curves) >= 6:
        # Reject a disconnected page edge or a trace that jumped from
        # the first rule to the handwriting halfway to the next rule.
        gap = _eval_poly(curves[1] - curves[0], centre)
        if not 0.68 * pitch <= gap <= 1.6 * pitch:
            curves.pop(0)
        for _ in range(2):
            first = _leading_rule(gray, curves, pitch)
            if first is None:
                break
            curves.insert(0, first)
    return curves


def _refine_rules(gray, curves, pitch, limits):
    """Trace each printed line from its centre towards the two page edges.

    A page can turn sharply near the spine. Predict the next short step
    from the last two measurements so the search stays on the same rule
    even when the bend exceeds half a row. Skip strips obscured by ink.
    """
    height, width = gray.shape
    left, right = np.asarray(list(limits)).T
    columns = np.linspace(left, right, 49).round().astype(int).T
    expected = np.array([_eval_poly(c, x) for c, x in zip(curves, columns)])
    measured = np.full_like(expected, np.nan, dtype=float)
    flank = max(2, round(pitch * 0.12))
    radius = max(3, round(pitch * 0.25))
    offsets = np.arange(-radius - flank, radius + flank + 1)
    delta = offsets[flank:-flank]
    strip_offsets = np.arange(-flank, flank + 1)
    middle = columns.shape[1] // 2
    for direction in (-1, 1):
        shift = slope = np.zeros(len(curves))
        stop = -1 if direction == -1 else columns.shape[1]
        for j in range(middle, stop, direction):
            xs = columns[:, j, None] + strip_offsets
            xs = xs.clip(0, width - 1)
            predicted = expected[:, j] + shift + slope
            ys = np.rint(predicted[:, None]).astype(int) + offsets
            strip = gray[ys.clip(0, height - 1)[:, :, None], xs[:, None, :]]
            profile = np.median(strip, axis=2)
            paper = np.minimum(profile[:, : -2 * flank], profile[:, 2 * flank :])
            depth = paper - profile[:, flank:-flank]
            # Prefer a nearby narrow ridge over a darker crossing stroke.
            peak = (np.minimum(depth, 32) - 16 * abs(delta) / radius).argmax(axis=1)
            near = abs(delta - delta[peak, None]) <= max(1, round(0.05 * pitch))
            weights = np.maximum(0, depth) * near
            y = np.rint(predicted) + (weights @ delta) / np.maximum(1, weights.sum(axis=1))
            good = (depth[np.arange(len(curves)), peak] >= 5) & (abs(y - predicted) < radius)
            # An extrapolated quadratic can miss by more than one pitch
            # at a curled end. Each measured step is still limited above.
            good &= abs(y - expected[:, j]) < 1.8 * pitch
            measured[good, j] = y[good]
            correction = y - expected[:, j]
            slope = np.where(good, 0.6 * (correction - shift) + 0.4 * slope, 0.5 * slope)
            shift = np.where(good, correction, shift + slope)

    refined = list(curves)
    for i, (xs, ys, base) in enumerate(zip(columns, measured, expected)):
        good = np.isfinite(ys)
        if good.sum() < 23 or right[i] - left[i] < 48:
            continue
        fit = np.polyfit(xs[good], ys[good], 5)
        error = abs(ys - np.polyval(fit, xs))
        good &= error < max(1.6, 3.5 * np.median(error[good]))
        if good.sum() < 23:
            continue
        fit = np.polyfit(xs[good], ys[good], 5)
        if max(abs(np.polyval(fit, xs) - base)) < 1.8 * pitch:
            refined[i] = fit
    return _regularize_traces(refined, columns, pitch)


def _regularize_traces(curves, columns, pitch):
    """Correct local excursions into handwriting using nearby row spacings."""
    if len(curves) < 7:
        return curves
    xs = np.median(columns, axis=0)
    if np.ptp(xs) < 48:
        return curves
    rows = np.array([_eval_poly(c, xs) for c in curves])
    result = list(curves)
    for i, ys in enumerate(rows):
        first = max(0, min(i - 4, len(rows) - 9))
        nearby = rows[first : first + 9]
        # Estimate the slope with several baselines between observations.
        # Nearby pairs alone are sensitive to an off-centre pen stroke.
        spacing = np.median((nearby[4:] - nearby[:-4]) / 4, axis=0)
        offsets = (np.arange(len(nearby)) + first - i)[:, None]
        predicted = np.median(nearby - spacing * offsets, axis=0)
        off = (abs(predicted - ys) > 0.15 * pitch) & (abs(spacing - pitch) < 0.27 * pitch)
        if off.any():
            result[i] = np.polyfit(xs, np.where(off, predicted, ys), 5)
    return result


def _warp_strip_to_curve(strip: Image.Image, dy_per_col: np.ndarray) -> Image.Image:
    """Shift columns of strip by dy_per_col in place and return the warped image."""
    bounds = strip.getbbox()
    if bounds is None:
        return strip

    W, H = strip.size
    pad = int(np.ceil(np.max(np.abs(dy_per_col)))) + 3
    y0 = max(0, bounds[1] - pad)
    y1 = min(H, bounds[3] + pad)
    band = np.asarray(strip.crop((0, y0, W, y1)), dtype=np.float32)
    Bh = band.shape[0]

    dst_r = np.arange(Bh, dtype=np.float32)[:, None]
    src_r = dst_r - dy_per_col[None, :].astype(np.float32)

    r0 = np.floor(src_r).astype(np.int32)
    frac = (src_r - r0)[:, :, None]
    r1 = r0 + 1

    valid0 = (r0 >= 0) & (r0 < Bh)
    valid1 = (r1 >= 0) & (r1 < Bh)
    r0c = np.clip(r0, 0, Bh - 1)
    r1c = np.clip(r1, 0, Bh - 1)

    col_idx = np.arange(W, dtype=np.int32)[None, :]
    v0 = band[r0c, col_idx] * valid0[:, :, None]
    v1 = band[r1c, col_idx] * valid1[:, :, None]
    warped_band = v0 * (1.0 - frac) + v1 * frac

    strip.paste(Image.fromarray(np.clip(warped_band, 0, 255).astype(np.uint8)), (0, y0))
    return strip


def _composite_ink_on_photo(
    photo_rgb: np.ndarray,
    ink_rgba: np.ndarray,
    hl_rgba: Optional[np.ndarray],
    rng: np.random.Generator,
    sheet=None,
) -> np.ndarray:
    """Return photo_rgb with the ink_rgba and hl_rgba layers blended into the paper.

    Use sheet for local focus and ink density when available, and rng for grain.
    """
    H, W, _ = photo_rgb.shape
    paper = photo_rgb.astype(np.float32)

    if hl_rgba is not None and np.any(hl_rgba[:, :, 3] > 0):
        ha = (hl_rgba[:, :, 3:4].astype(np.float32) / 255.0) * 0.62
        hc = hl_rgba[:, :, :3].astype(np.float32) / 255.0
        paper = paper * (1.0 - ha) + (paper * hc) * ha

    gray = 0.299 * paper[:, :, 0] + 0.587 * paper[:, :, 1] + 0.114 * paper[:, :, 2]
    blur_bg = np.array(
        Image.fromarray(gray.astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=3.0)),
        dtype=np.float32,
    )
    paper_hf = np.clip((gray - blur_bg) / 24.0, -1.0, 1.0)

    del gray, blur_bg
    # Premultiply before filtering so translucent edges retain the pen colour.
    ink_pil = Image.fromarray(ink_rgba).convert("RGBa")
    # Blur the full layers once so neighbouring strips share the same edges.
    bleed_layer = ink_pil.filter(ImageFilter.GaussianBlur(radius=1.15))
    sharp_layer = ink_pil.filter(ImageFilter.GaussianBlur(radius=0.25))
    result = np.empty_like(photo_rgb)
    for y in range(0, H, 128):
        rows = slice(y, min(H, y + 128))
        box = (0, rows.start, W, rows.stop)
        bleed = np.asarray(bleed_layer.crop(box), dtype=np.float32)
        sharp = np.asarray(sharp_layer.crop(box), dtype=np.float32)
        blur = sheet.blend_map(0, y, rows.stop) if sheet else 0.4
        density = sheet.blend_map(1, y, rows.stop) if sheet else 0.94
        sharp = sharp * (1 - 0.44 * blur) + bleed * (0.44 * blur)
        bleed_absorption = (bleed[:, :, 3:4] - bleed[:, :, :3]) / 255.0
        out = paper[rows] * (1.0 - (0.045 + 0.13 * blur) * bleed_absorption)
        fiber_mod = np.clip(1.0 - 0.08 * paper_hf[rows, :, None], 0.84, 1.08)
        coverage = np.minimum(1.0, fiber_mod * density)
        out *= 1.0 - coverage * (sharp[:, :, 3:4] - sharp[:, :, :3]) / 255.0
        ia = sharp[:, :, 3:4] / 255.0 * coverage
        ink_mask = np.clip(ia[:, :, 0] * 1.4, 0.0, 1.0)
        iso = rng.normal(0.0, 1.8, size=ink_mask.shape).astype(np.float32) * ink_mask
        result[rows] = np.clip(out + iso[:, :, None], 0, 255).astype(np.uint8)
    return result


def _row_capacity(curves: List[np.ndarray], start_row: int) -> int:
    # Leave the last line clear for descenders near the bottom edge.
    """Return the usable row count from start_row, reserving the last of the curves."""
    if not 0 <= start_row < len(curves) - 1:
        raise ValueError(f"start_row must be between 0 and {len(curves) - 2} for this photo.")
    return len(curves) - 1 - start_row


def _save_first_page(pages, out_path, *, overwrite=True):
    """Save the first of pages to out_path and return the path, respecting overwrite."""
    from ._output import OutputBatch

    destination = Path(out_path)
    with OutputBatch(overwrite=overwrite) as batch:
        target = batch.stage(destination)
        next(pages).save(target, quality=96)
    return destination


def _draw_sheet(sheet, rows, engine, colors, rng):
    """Return sheet with rows drawn using engine, the supplied colors and rng."""
    height, width = sheet.pixels.shape[:2]
    ink = Image.new("RGBA", (width, height))
    marker = Image.new("RGBA", ink.size)
    x_cols = np.arange(width, dtype=np.float64)
    opts = engine.opts
    supersample = opts.supersample
    index = sheet.start
    engine.motion.page(rng)
    engine.text_lines = []
    for row in rows:
        baseline_index = index + row.above
        opts.top_margin = float(_eval_poly(sheet.curves[sheet.start], width * 0.5))
        engine.fatigue = fatigue_at(opts, index - sheet.start, sheet.capacity)
        index += row.count
        if row.kind == "blank":
            continue
        curve = sheet.curves[baseline_index]
        left = sheet.left(baseline_index)
        baseline = float(_eval_poly(curve, left))
        end = sheet.end(baseline_index)
        # Do not size the drawing buffer from polynomial extrapolations
        # outside the writable span, especially on narrow, curved leaves.
        dy = _eval_poly(curve, x_cols.clip(left, end)) - baseline
        # Render just a band at twice the working resolution. Leave enough
        # headroom for tall formulae, then map every column onto the same curve.
        pad = math.ceil(np.max(np.abs(dy)) + sheet.gap * 1.65)
        y0 = math.floor(baseline - row.above * sheet.gap) - pad
        y1 = math.ceil(baseline + row.below * sheet.gap) + pad
        size = (width * supersample, (y1 - y0) * supersample)
        ink_layer = Image.new("RGBA", size)
        highlight_layer = Image.new("RGBA", size)
        opts.left_margin = left
        opts.right_margin = width - end
        before = len(engine.text_lines)
        draw_line(engine, row, ink_layer, highlight_layer, left, end, baseline - y0, colors, rng)
        if len(engine.text_lines) > before:
            tx, ty, text_width, text_size, line_text = engine.text_lines[-1]
            engine.text_lines[-1] = (
                tx,
                ty + y0 + dy[min(width - 1, max(0, round(tx + text_width / 2)))],
                text_width,
                text_size,
                line_text,
            )
        for band, dest in ((ink_layer, ink), (highlight_layer, marker)):
            if band.getbbox() is None:
                continue
            band = band.resize((width, y1 - y0), Image.Resampling.LANCZOS)
            warped = _warp_strip_to_curve(band, dy)
            dest.alpha_composite(warped, (0, y0))
    texture(ink, opts.pen, rng)
    page = Image.fromarray(
        _composite_ink_on_photo(sheet.pixels, np.asarray(ink), np.asarray(marker), rng, sheet)
    )
    page.info["assignmentwriter_lines"] = engine.text_lines
    return page


def iter_engine_pages(
    eng_mod,
    photo_path,
    text,
    *,
    single_page=False,
    scale_2x=True,
    x_height_ratio=0.285,
    stroke_width=2.6,
    slant_deg=None,
    ink_rgb=(20, 36, 98),
    heading_rgb=(20, 20, 24),
    accent_rgb=(20, 20, 24),
    word_spacing=None,
    letter_spacing=None,
    seed=42,
    start_row=None,
    enhance=True,
    layout=None,
    pen="ballpoint",
    speed="normal",
    fatigue=0.35,
    min_spacing=None,
    max_spacing=None,
    randomize_space=False,
    starting_fatigue=0.0,
    fatigue_rate=1.0,
    margin_pad_1x=None,
    preflight=None,
):
    """Yield notebook images with text wrapped to the narrowest supplied sheet.

    Args:
        eng_mod: Module providing the hand's engine and default options.
        photo_path: One image path or a sequence to use in rotation.
        text: Notes to lay out on the detected rows.
        single_page: Save only the first page and warn if more text remains.
        scale_2x: Allow upscaling before measuring small photographs.
        x_height_ratio: Lowercase height as a fraction of the local row gap.
        stroke_width: Base pen width in pixels.
        slant_deg: Optional override for the hand's slant in degrees.
        ink_rgb: Body ink colour.
        heading_rgb: Heading ink, defaulting to the body colour when None.
        accent_rgb: List and quotation accents, using body ink when None.
        word_spacing: Optional gap between words in x-heights.
        letter_spacing: Optional extra space between letters in x-heights.
        seed: Non-negative integer for repeatable variations.
        start_row: First writable row, counted from zero.
        enhance: Adjust the photo contrast before writing.
        layout: NotebookLayout or the path to its JSON representation.
        pen: Pen texture and pressure profile.
        speed: Writing pace, which affects spacing and movement.
        fatigue: How much the hand varies down the page, from 0 to 1.
        min_spacing: Minimum word spacing in x-heights. Omit both bounds for the usual hand.
        max_spacing: Maximum spacing. A single bound sets a fixed gap.
        randomize_space: Vary the gap between words within the specified range.
        starting_fatigue: Fatigue on the first row of each page, from 0 to 1.
        fatigue_rate: Multiplier for the change down a page. Zero holds fatigue constant.
        margin_pad_1x: Left padding in original pixels. By default it follows row spacing.
        preflight: If given, populate this report and yield no images.
    """
    layout = layout_for(layout, start_row)
    paths = sources(photo_path, layout)
    if single_page and len(paths) != 1:
        raise ValueError("Use notebook for multiple pages or a two-page spread.")

    def read(pair):
        """Return the prepared sheet for a (path, side) pair, accounting for margin padding."""
        return prepare(
            *pair, layout, enhance=enhance, scale_2x=scale_2x, margin_pad_1x=margin_pad_1x
        )

    # Keep only one full photograph in memory, even for a long list of files.
    sheet = read(paths[0])
    if preflight is not None:
        preflight.add_sheet(sheet)
    capacities = [sheet.capacity]
    width = sheet.width / (sheet.gap * x_height_ratio)
    for path in paths[1:]:
        other = read(path)
        width = min(width, other.width / (other.gap * x_height_ratio))
        if preflight is not None:
            preflight.add_sheet(other)
        capacities.append(other.capacity)
        del other

    essay = eng_mod is he_essay
    options = dict(
        x_height=sheet.gap * x_height_ratio,
        supersample=2,
        seed=seed,
        enable_auto_symbols=not essay,
        enable_page_numbers=False,
        enable_tilt=False,
        enable_drift=True,
        speed=speed,
        pen=pen,
        fatigue=fatigue,
        min_spacing=min_spacing,
        max_spacing=max_spacing,
        randomize_space=randomize_space,
        starting_fatigue=starting_fatigue,
        fatigue_rate=fatigue_rate,
    )
    for key, value in (
        ("slant_deg", slant_deg),
        ("word_spacing", word_spacing),
        ("letter_spacing", letter_spacing),
    ):
        if value is not None:
            options[key] = value
    if essay:
        engine = essay_engine(RenderOptions(**options))
    else:
        engine = eng_mod.HandwritingEngine(eng_mod.RenderOptions(**options))
    opts = engine.opts
    if preflight is not None and not text:
        return
    colors = (ink_rgb, heading_rgb or ink_rgb, accent_rgb or ink_rgb, (253, 244, 152))
    rows = plan(engine, text, "markdown", None, width, 1 / x_height_ratio)
    if preflight is not None:
        from ._flow import report

        pages, issues = report(rows, capacities)
        preflight.pages.extend(pages)
        preflight.issues.extend(issues)
        return
    rng = np.random.default_rng(seed)
    offset = number = 0
    while offset < len(rows):
        if number and len(paths) > 1:
            del sheet
            sheet = read(paths[number % len(paths)])
        opts.page_height, opts.page_width = sheet.pixels.shape[:2]
        opts.line_spacing = sheet.gap
        opts.x_height = sheet.gap * x_height_ratio
        opts.stroke_width = stroke_width
        chunk, offset = take_page(
            rows, offset, sheet.capacity, capacities[(number + 1) % len(paths)]
        )
        if single_page and offset < len(rows):
            warnings.warn(
                "Text exceeds one photo. Only the first page will be saved. "
                "Use the notebook command or render_notebook() for all pages.",
                UserWarning,
                stacklevel=3,
            )
        yield _draw_sheet(sheet, chunk, engine, colors, rng)
        if single_page:
            return
        number += 1


def iter_essay_pages(photo_path, text, **options):
    """Return an iterator over essay images for photo_path and text with options."""
    defaults = dict(
        slant_deg=5.5,
        word_spacing=1.22,
        letter_spacing=-0.02,
        x_height_ratio=0.28,
        stroke_width=1.85,
        ink_rgb=(48, 52, 58),
        heading_rgb=None,
    )
    return iter_engine_pages(he_essay, photo_path, text, **{**defaults, **options})


def render_engine_onto_photo(eng_mod, photo_path, text, out_path, **options):
    """Return the saved out_path after writing text on photo_path with eng_mod.

    Pass options through to iter_engine_pages(). Only the first page is saved.
    """
    return _save_first_page(
        iter_engine_pages(eng_mod, photo_path, text, single_page=True, **options), out_path
    )


def render_essay_onto_photo(photo_path, text, out_path, **options):
    """Return the saved out_path after writing essay text on photo_path.

    Pass options through to iter_essay_pages(). Only the first page is saved.
    """
    return _save_first_page(
        iter_essay_pages(photo_path, text, single_page=True, **options), out_path
    )
