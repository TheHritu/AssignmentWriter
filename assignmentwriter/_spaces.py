"""Find free ruled runs, worksheet blanks and printed boundaries without OCR."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from ._academic import DISPLAY, draw_blocks, equation_rows, notebook_blocks
from ._ink import BLUE, Pen
from ._patterns import (
    Pattern,
    _margin,
    _red_pixels,
    aligned_grid,
    dark_lattice,
    paper_pattern,
    pattern_edges,
    remove_print,
)
from ._perspective import _edge_support, page_frame, rectify
from ._worksheet import _cells, _field_layout, _join_dashes, _printed_fields, _runs
from .notebook import _edge_samples, _landscape, _printed_edge
from .pens.profiles import AdditionalPenConfig, profile_path
from .photo_compositor import (
    _detect_line_grid,
    _eval_poly,
    _refine_rules,
    _warp_strip_to_curve,
)


@dataclass(frozen=True)
class Space:
    """Writable span in rectified pixels. The baseline is measured at the centre."""

    row: int
    left: int
    right: int
    baseline: int


def _field_text(pen, value, color, w, h, index):
    """Return the answer image, fitted letter size and searchable line positions.

    Fit value in a w by h field with the given pen and color. Include the
    field index in the error if the answer is too long.
    """
    for size in range(min(23, int((h - 10) / 3.05)), 4, -1):
        try:
            lines = pen.wrap(value, w - 16 - size, size)
        except ValueError:
            continue
        step = 2.85 * size
        span = (len(lines) - 1) * step
        if span + size * 3.05 <= h - 10:
            break
    else:
        raise ValueError(f"Shorten answer {index}.")

    # Measure on a padded surface before cropping. A capital can be taller
    # than two x-heights and a loop can extend well below the last baseline.
    canvas = pen.canvas(w + 2 * size, span + 5 * size + 8)
    for j, line in enumerate(lines):
        canvas.text(line, size + 8, 3 * size + j * step, size, color)
    image = canvas.finish()
    bounds = image.getbbox()
    if not bounds:
        raise ValueError(f"No visible text in field {index}.")
    image = image.crop(bounds)
    scale = min(1, (w - 12) / image.width, (h - 12) / image.height)
    if scale < 1:
        dims = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
        image = image.resize(dims, Image.Resampling.LANCZOS)
    left = min(8, w - 6 - image.width)
    top = max(6, min(bounds[1] - size + 10, h - 6 - image.height))
    patch = Image.new("RGBA", (w, h))
    patch.alpha_composite(image, (left, top))
    entries = [
        (top + (3 * size + j * step - bounds[1]) * scale, line) for j, line in enumerate(lines)
    ]
    return patch, size * scale, entries


def _quality(analysis, edge, support, faint, inferred, printed, auto_crop, manual_fields):
    """Update analysis with confidence scores and warnings.

    Use edge contrast, ruling support and the faint ink fraction to judge
    the scan. Check inferred boxes against printed marks, allowing for the
    user's auto_crop and manual_fields choices.
    """
    scores = analysis.confidence
    warnings = []
    if edge is not None:
        scores["perspective"] = round(edge, 2)
        if edge < 0.55:
            warnings.append("A page edge is unclear. Check the crop or specify corners.")
    elif auto_crop:
        scores["perspective"] = 0.0
        warnings.append("No complete outline found. The full frame was kept. Check the edges.")
    if len(support):
        scores["ruling"] = round(float(np.mean(support)), 2)
        if np.mean(support) < 0.55 or np.min(support) < 0.2:
            warnings.append("Some rulings are weak or inferred. Check the writing guides.")
    elif not analysis.fields:
        warnings.append(
            "No regular ruling or answer fields found. Supply answer_boxes for an unruled page."
        )
    if faint is not None:
        scores["ink"] = round(1.0 - faint, 2)
        if faint > 0.2:
            warnings.append(
                "Faint marks detected. Check the protection preview and exclude missed areas."
            )
    if "margin" in scores and scores["margin"] < 0.6:
        warnings.append("The printed margin is incomplete. Check the orange guides.")
    regions = sum(len(v) for k, v in analysis.labels.items() if k != "header_area")
    if regions:
        scores["headers"] = round((regions - inferred) / regions, 2)
    if inferred:
        warnings.append(
            "Some header boxes were reserved by position. Check dates and page numbers."
        )
    field_scores = []
    h = printed.shape[0]
    for i, (a, t, b, u) in enumerate(analysis.fields, 1):
        blocked = (
            min(b - a, u - t) < 16
            or analysis._ink[t + 6 : u - 6, a + 6 : b - 6].any()
            or any(
                a < r and b > x and t < bottom and u > top
                for x, top, r, bottom in analysis._exclude
            )
        )
        if blocked:
            score = 0.0
            warnings.append(
                f"Field {i} contains marks, is excluded or is too small. Check it before filling."
            )
        elif manual_fields:
            score = 1.0
        else:
            score = float(printed[max(0, u - 3) : min(h, u + 4), a:b].any(axis=0).mean())
        field_scores.append(round(score, 2))
    if field_scores:
        scores["worksheet"] = round(float(np.mean(field_scores)), 2)
        if any(0 < v < 0.65 for v in field_scores):
            warnings.append(
                "Some answer lines are broken or faint. Check the amber fields in the preview."
            )
    analysis.field_confidence = tuple(field_scores)
    analysis.warnings = tuple(warnings)


def _open(source, auto_crop, corners):
    """Return the upright page, fractional corners, edge score and spread split.

    Explicit corners take precedence over auto_crop.
    """
    if isinstance(source, Image.Image):
        page = ImageOps.exif_transpose(source).convert("RGB")
    else:
        with Image.open(source) as original:
            page = ImageOps.exif_transpose(original).convert("RGB")
    if min(page.size) < 140:
        raise ValueError("Use a page at least 140 pixels wide and tall.")
    detected = edge = split = turn = None
    if corners is not None:
        corners_px = np.asarray(corners, float).reshape(4, 2)
        if not np.isfinite(corners_px).all() or corners_px.min() < 0 or corners_px.max() > 1:
            raise ValueError("Use fractional corners in TL, TR, BR, BL order.")
        detected = tuple(map(tuple, corners_px))
        corners_px = corners_px * page.size
        edge = _edge_support(page, corners_px)
        page = rectify(page, corners_px)
    elif auto_crop:
        page, detected, edge = page_frame(page)
        turn, split = _landscape(page)
    if turn is not None:
        page = page.transpose(turn)
    page.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
    return page, detected, edge, split


def _periodic(mask):
    """Return regular peaks and pitch in mask, or an empty array and zero."""
    v = mask.mean(axis=1)
    peaks = np.array(
        [a + np.argmax(v[a:b]) for a, b in _runs(v > 0.35) if b - a < max(9, len(v) // 55)]
    )
    if len(peaks) < 4:
        return np.array([], int), 0
    gaps = np.diff(peaks)
    candidates = gaps[(gaps >= 8) & (gaps <= len(v) * 0.26)]
    if not len(candidates):
        return np.array([], int), 0
    pitch = max(candidates, key=lambda d: np.sum(abs(gaps - d) <= max(2, d * 0.11)))
    agree = abs(gaps - pitch) <= max(2, pitch * 0.11)
    if agree.sum() < 3 or agree.sum() < len(gaps) * 0.48:
        return np.array([], int), 0
    keep = np.r_[agree, False] | np.r_[False, agree]
    return peaks[keep], float(np.median(gaps[agree]))


def _ruling(image, contrast):
    """Return curves, row pitch and grid columns from image and local contrast."""
    horizontal, pitch = _periodic(contrast > 5)
    vertical, column_pitch = _periodic((contrast > 5).T)
    if pitch and column_pitch and 0.8 <= pitch / column_pitch <= 1.23 and len(vertical) >= 5:
        return [np.array([0.0, 0.0, v]) for v in horizontal], pitch, vertical
    flat = [np.array([0.0, 0.0, v]) for v in horizontal], pitch, np.array([], int)
    if pitch and np.median((contrast[horizontal] > 5).mean(axis=1)) > 0.88:
        return flat
    try:
        curves = _detect_line_grid(image)
    except (ValueError, RuntimeError):
        return flat
    levels = [_eval_poly(c, image.width / 2) for c in curves]
    if len(curves) < 3:
        return flat
    pitch = float(np.median(np.diff(levels)))
    if not 8 <= pitch < 0.26 * image.height:
        return flat
    # The curve tracer sometimes drops a rule near a cropped edge. Restore
    # it only when a strong measured line agrees with the neighbouring pitch.
    curves = list(curves)
    for end, sign in ((0, -1), (-1, 1)):
        expected = levels[end] + sign * pitch
        matches = horizontal[abs(horizontal - expected) < 0.11 * pitch]
        # Only add a row if its centre has at least half a ruling gap on each side.
        if (
            len(matches) == 1
            and pitch / 2 <= matches[0] <= image.height - pitch / 2
            and np.mean(contrast[matches[0]] > 5) > 0.68
        ):
            curve = np.asarray(curves[end], dtype=float).copy()
            curve[-1] += matches[0] - levels[end]
            curves.insert(0 if sign < 0 else len(curves), curve)
    return curves, pitch, np.array([], int)


def _regions(mask, pitch):
    """Return bounds for marks in mask, grouping nearby strokes by pitch."""
    h, w = mask.shape
    size = max(4, round(pitch / 6))
    # Reconnect outlines interrupted by crossings with the printed ruling.
    # Only bridge on the component mask, never paint into the source photograph.
    if pitch <= 44:
        mask = (
            np.asarray(Image.fromarray(mask.astype("uint8") * 255).filter(ImageFilter.BoxBlur(3)))
            > 4
        )
    tiles = np.pad(mask, ((0, (-h) % size), (0, (-w) % size)))
    counts = tiles.reshape(tiles.shape[0] // size, size, -1, size).sum(axis=(1, 3))
    pending = set(zip(*np.nonzero(counts >= max(2, size // 3))))
    bounds = []
    while pending:
        todo = [pending.pop()]
        top = bottom = todo[0][0]
        left = right = todo[0][1]
        while todo:
            y, x = todo.pop()
            top = min(top, y)
            bottom = max(bottom, y)
            left = min(left, x)
            right = max(right, x)
            for yy in range(y - 1, y + 2):
                for xx in range(x - 1, x + 2):
                    if (yy, xx) in pending:
                        pending.remove((yy, xx))
                        todo.append((yy, xx))
        # A binding or page edge can connect otherwise unrelated drawings.
        if (bottom - top + 1) * size > 0.7 * h and (
            left * size < 0.08 * w or (right + 1) * size > 0.92 * w
        ):
            continue
        if (bottom - top + 1) * size >= pitch * 1.24 and pitch * 0.48 < (
            right - left + 1
        ) * size < 0.82 * w:
            a, b = int(left * size), int((right + 1) * size)
            t, u = int(top * size), int((bottom + 1) * size)
            # Adjacent lines of handwriting often touch in the coarse tile
            # map. A drawing should still span the gap at pixel resolution.
            rows = mask[t:u, a:b].any(axis=1)
            bridge = max(1, round(0.06 * pitch))
            joined = np.convolve(rows, np.ones(bridge), mode="same") > 0
            if _runs(joined, round(1.20 * pitch) + bridge):
                bounds.append((a, t, b, u))
    return bounds


def _local_ink(gray, lum, contrast):
    """Return an ink mask from the gray image, its luminance array lum and local contrast."""
    radius = max(5, min(gray.size) // 80)
    fine = np.asarray(gray.filter(ImageFilter.BoxBlur(1)), dtype=np.int16) - lum
    # Only count small fluctuations as texture. A dark pen stroke must not
    # raise the threshold enough to hide a neighbouring pencil stroke.
    grain = Image.fromarray(np.where(abs(fine) < 5, abs(fine), 0).astype("uint8")).filter(
        ImageFilter.BoxBlur(radius)
    )
    # Discount ruling and other dark strokes when estimating the local paper colour.
    shading = np.asarray(
        Image.fromarray(np.clip(contrast, 0, 65).astype("uint8")).filter(
            ImageFilter.BoxBlur(radius)
        )
    )
    light = np.minimum(255, lum + contrast + shading)
    threshold = 6 + 5 * np.asarray(grain, dtype=np.int16) + 3 * (light < 245)
    marks = (
        (light - lum >= threshold)
        & ((fine >= 1) | (contrast >= 2 * threshold))
        # A bright halo beside a dark rule can survive the shading correction.
        # Require the mark itself to be darker than the local background.
        & (contrast >= np.where(light >= 245, 5, 11))
    )
    # A nearby dark rule can pull the estimated paper tone below a light
    # pencil stroke. Compare across the row so the rule stays out of the sample.
    across = np.asarray(gray.filter(ImageFilter.BoxBlur((radius, 0))), dtype=np.int16)
    pencil = (lum >= 200) & (fine >= 1) & (across - lum >= 5) & (contrast >= 1)
    support = Image.fromarray(pencil.astype("uint8") * 255).filter(ImageFilter.BoxBlur((2, 4)))
    marks |= pencil & (np.asarray(support) >= 45)
    neighbours = np.asarray(
        Image.fromarray(marks.astype("uint8") * 255).filter(ImageFilter.BoxBlur(1))
    )
    strong = ((contrast > 40) & (lum < 170)) | (lum < 85)
    coherent = np.asarray(
        Image.fromarray(marks.astype("uint8") * 255).filter(ImageFilter.BoxBlur(2))
    )
    return strong | (marks & (neighbours >= 65) & (coherent >= 43))


def _remove_rules(ink, contrast, curves, pitch, grid):
    """Remove curves and grid lines from ink in place.

    Use local contrast and row pitch to preserve darker crossing strokes.
    """
    h, w = ink.shape
    xs = np.arange(w)
    radius = max(2, round(0.083 * pitch))
    offsets = np.arange(-radius, radius + 1)[:, None]

    def crossing(local):
        """Return a mask of strokes darker than the local samples of the printed rule."""
        peaks = local.max(axis=0)
        step = max(2, round(pitch * 0.09))
        nearby = np.pad(peaks, 5 * step, mode="edge")
        typical = np.median([nearby[i * step : i * step + len(peaks)] for i in range(11)], axis=0)
        # Isolated speckles on a rule are common after JPEG compression.
        # A real crossing usually continues on at least one side of the line.
        threshold = np.minimum(typical + np.maximum(17, typical * 0.55), np.median(peaks) + 55)
        support = (local[0] > 10) | (local[-1] > 10)
        return local > np.where(support, threshold, np.maximum(threshold, 1.9 * typical + 18))

    # A quadratic can miss the last few pixels of a bent rule. Track the
    # common ridge across neighbouring columns, ignoring isolated pen tips.
    search = max(radius, round(0.16 * pitch))
    probe = np.arange(-search, search + 1)[:, None]
    window = max(5, round(0.42 * pitch) | 1)
    for curve in curves:
        ys = np.rint(_eval_poly(curve, xs)).astype(int)
        ridge = contrast[np.clip(ys + probe, 0, h - 1), xs]
        peak = ridge.argmax(axis=0) - search
        nearby = np.pad(peak, window // 2, mode="edge")
        shift = np.median(np.lib.stride_tricks.sliding_window_view(nearby, window), axis=1)
        ys += shift.astype(int)
        band = np.clip(ys + offsets, 0, h - 1)
        local = contrast[band, xs]
        # Estimate the ruling from its typical darkest point across the page.
        # A stroke running along the rule can be darker than the rule itself.
        ink[band, xs] &= crossing(local)
    for x in grid:
        band = slice(max(0, x - 2), x + 3)
        local = contrast[:, band]
        ink[:, band] &= crossing(local.T).T


def _page_borders(rgb, curves, pitch):
    """Return traced left and right borders and the support for each detected line."""
    width = rgb.shape[1]
    xs = np.arange(round(width * 0.43))

    def trace(columns):
        """Measure the border from the outside, without treating text as binding holes."""
        samples, _ = _edge_samples(rgb, curves, columns)
        # Do not follow the edge of a dark desk through a spiral binding.
        # Require a strip of paper on the outside of a candidate stroke.
        tone = np.median(samples[..., 1], axis=(0, 1))
        dark = tone[: round(0.22 * width)] < 0.65 * np.median(tone)
        shadows = _runs(dark, max(3, round(0.20 * pitch)))
        start = max(round(width * 0.015), shadows[-1][1] if shadows else 0)
        # Rings alternate between paper and metal across the page. Count
        # them only near the edge, where lines of text are uncommon.
        edge = samples[:, :, : round(0.26 * width), 1]
        ordered = np.sort(edge, axis=1)
        holes = (ordered[:, -2] - ordered[:, 1] > 16).mean(axis=0) > 0.4
        bands = _runs(holes, max(3, round(0.12 * pitch)))
        if bands:
            start = max(start, bands[-1][1])
        return _printed_edge(samples, pitch, start)

    left = trace(xs)
    right = trace(width - 1 - xs)
    paths = (left[0] if left else None, width - 1 - right[0] if right else None)
    return paths, [edge[1] for edge in (left, right) if edge]


def _notebook_fields(boxes, lines, curves, pitch, borders):
    """Discard worksheet candidates formed by notebook ruling and page borders."""
    left, right = borders
    framed = left is not None and right is not None

    def is_row(rect):
        """Check whether a rectangle is one ruled row between the two margins."""
        a, t, b, u = rect
        x = (a + b) * 0.5
        if (left is not None and b <= np.median(left)) or (
            right is not None and a >= np.median(right)
        ):
            return True
        if not framed:
            return False
        for i, curve in enumerate(curves):
            if abs(a - left[i]) > 0.25 * pitch or abs(b - right[i]) > 0.25 * pitch:
                continue
            y = _eval_poly(curve, x)
            if abs(u - y) < 0.22 * pitch and i == 0:
                return True  # Header spanning the page above the first rule.
            if abs(t - y) < 0.22 * pitch and abs(u - t - pitch) < 0.25 * pitch:
                return True
        return False

    def is_blank(rect):
        """Compare a short segment with the ruling at its own horizontal position."""
        a, _, b, y = rect
        x = (a + b) * 0.5
        if (left is not None and x < np.median(left)) or (
            right is not None and x > np.median(right)
        ):
            return False
        if any(abs(_eval_poly(c, x) - y) < 0.23 * pitch for c in curves):
            return False
        if (
            y < _eval_poly(curves[0], x) - 0.45 * pitch
            or y > _eval_poly(curves[-1], x) + 0.45 * pitch
        ):
            return False
        return True

    return [box for box in boxes if not is_row(box)], [line for line in lines if is_blank(line)]


def _frame_rows(rgb, curves, pitch):
    """Find tinted and double rules above or below the regular writing rows."""
    h, w = rgb.shape[:2]
    xs = np.linspace(0.30 * w, 0.75 * w, 64).astype(int)
    ys = np.rint([_eval_poly(c, xs) for c in curves]).astype(int)
    radius = max(3, round(0.20 * pitch))
    band = np.clip(ys[:, :, None] + np.arange(-radius, radius + 1), 0, h - 1)
    pixels = rgb[band, xs[None, :, None]].astype(np.int16)
    tint = pixels[..., 0] - pixels[..., 1]
    colour = np.median(tint.max(axis=2) - tint[:, :, [0, -1]].mean(axis=2), axis=1)
    tone = pixels[..., 1]
    depth = np.maximum(0, tone[:, :, [0, -1]].mean(axis=2, keepdims=True) - tone)
    peak = depth.max(axis=2)
    widths = np.median(depth.sum(axis=2) / np.maximum(1, peak), axis=1)
    rows = set()
    for i in (0, len(curves) - 1):
        tinted = colour[i] >= max(4, np.median(colour[1:-1]) + 3)
        broad = widths[i] > 1.55 * np.median(widths[1:-1]) and np.median(peak[i]) > 8
        if tinted or broad:
            rows.add(i)
    return rows


def _clean_paper(ink, contrast, lum):
    """Discount isolated dust and very faint bleed-through after removing the ruling."""
    # Keep light strokes near other ink, including the fine parts of a
    # pencil line. A reverse-side margin can be only 1-3 levels darker.
    visible = ink & (contrast >= 8)
    nearby = Image.fromarray(visible.astype("uint8") * 255).filter(ImageFilter.BoxBlur(4))
    ink &= (contrast >= 6) | (np.asarray(nearby) > 3) | (lum < 170)
    density = Image.fromarray(ink.astype("uint8") * 255).filter(ImageFilter.BoxBlur(2))
    ink &= (np.asarray(density) >= 36) | (contrast >= 26)


def _solid_objects(gray, pitch):
    """Locate thick objects such as a pen without treating thin ink as solid."""
    radius = max(2, round(0.13 * pitch))
    dark = Image.fromarray((gray < np.median(gray) * 0.69).astype("uint8") * 255)
    solid = np.asarray(dark.filter(ImageFilter.BoxBlur(radius))) > 165
    pad = round(0.65 * pitch)
    h, w = gray.shape
    for a, t, b, u in _regions(solid, pitch):
        if b - a < 0.65 * w and u - t >= pitch:
            yield max(0, a - pad), max(0, t - pad), min(w, b + pad), min(h, u + pad)


def _notes_column(contrast, levels, pitch):
    """Find the end of a Cornell divider where it meets the summary line."""
    h, w = contrast.shape
    if len(levels) < 9:
        return None
    radius = max(3, round(0.18 * pitch))
    left, right = round(w * 0.2), round(w * 0.42)
    # The cue column may contain its own printed margin. Find the divider
    # itself by looking for a continuous stroke that ends at the summary.
    strip = contrast[:, left:right] > 30
    counts = np.cumsum(strip, axis=0)
    for i, level in enumerate(levels):
        if not 0.63 * h < level < 0.89 * h:
            continue
        y = round(level)
        top, bottom = round(0.20 * h), round(0.95 * h)
        if y + radius >= bottom or y - radius <= top:
            continue
        line = contrast[y - radius : y + radius + 1].max(axis=0)
        if (line > 42).mean() < 0.56:
            continue
        above = (counts[y - radius] - counts[top]) / (y - radius - top)
        below = (counts[bottom] - counts[y + radius]) / (bottom - y - radius)
        ends = np.flatnonzero((above > 0.60) & (below < 0.24))
        if len(ends):
            return int(left + ends[-1]), i
    return None


def _paper_edges(image, gray, ink, row_count, pitch, grid):
    """Return writable left and right limits, dark columns and persistent vertical marks."""
    h, w = ink.shape
    dark = np.median(gray, axis=0) < np.median(gray) * 0.64
    for x in grid:
        # A dark grid line is still usable paper. Crossing strokes remain
        # in the obstacle mask even when the column itself is clear.
        dark[max(0, x - 2) : x + 3] = False
    # Treat a vertical rule or binding as a boundary.
    persistent = dark | (ink.mean(axis=0) > 0.42)

    def binding_edge(mask):
        """Follow repeated marks from the edge, stopping at a strip of clear paper."""
        bands = np.array_split(mask, min(row_count, 16))
        step = max(4, round(pitch * 0.26))
        edge = round(0.045 * w)
        for x in range(0, round(0.23 * w), step):
            if x > edge + step:
                break
            hits = sum(part[:, x : x + step].mean() > 0.012 for part in bands)
            if hits > 0.64 * len(bands):
                edge = max(edge, x + step)
        return edge

    left_edge = binding_edge(ink)
    # A close-up can show more desk than margin. Find the transition
    # to paper before looking for the repeated holes of a spiral binding.
    tone = np.median(gray, axis=0)
    if np.median(tone[: w // 10]) < 0.70 * np.median(tone):
        paper = _runs(tone > 0.83 * np.median(tone), max(8, round(0.06 * w)))
        if paper and paper[0][0] < 0.45 * w:
            left_edge = max(left_edge, paper[0][0])
    right_edge = w - binding_edge(ink[:, ::-1])
    if not len(grid):
        # Metal loops leave a dense stripe even where the paper shows
        # through the holes. Do not split text on both sides of the wire.
        size = max(4, round(0.26 * pitch))
        columns = np.convolve(ink.mean(axis=0), np.ones(size) / size, mode="same")
        if (columns[: w // 5] > 0.12).mean() > 0.28 or (
            columns[w // 6 : w // 4] > 0.12
        ).mean() > 0.35:
            holes = np.flatnonzero(columns[: round(0.27 * w)] > 0.105)
            if len(holes):
                left_edge = max(left_edge, int(holes[-1]) + 1)
        if left_edge > 0.26 * w:
            # Look for a printed margin relative to the visible paper.
            edge = _margin(_red_pixels(np.asarray(image))[:, left_edge:])
            if edge:
                left_edge += round(edge[1] + 0.5 * h * edge[0])
    elif len(grid) > 4:
        left_edge = max(left_edge, int(grid[0]))
        right_edge = min(right_edge, int(grid[-1]))
    for a, b in _runs(persistent):
        if a < 0.25 * w:
            left_edge = max(left_edge, b)
        if a > 0.72 * w:
            right_edge = min(right_edge, a)
    return left_edge, right_edge, dark, persistent


def _spaces(image, curves, pitch, grid, ink, borders, boxes, manual, reserved=()):
    """Return writable spans, occupied rows, the protection mask and the next row.

    Follow curves at the measured pitch on image, respecting grid columns
    and borders. Protect ink, printed boxes and manual exclusions.
    """
    h, w = ink.shape
    spaces = []
    occupied = []
    next_row = 0
    left_border, right_border = borders
    obstacles = np.array(Image.fromarray(ink).filter(ImageFilter.MaxFilter(3)))
    # Keep printed frames separate from drawings. A thin leftover part of
    # a page border can otherwise connect every mark to a single large box.
    interior = ink.copy()
    xs = np.arange(w)
    levels = [_eval_poly(c, w / 2) for c in curves]
    ys = np.arange(h)[:, None]
    interior[ys < _eval_poly(curves[0], xs) - 0.82 * pitch] = False
    interior[ys > _eval_poly(curves[-1], xs) + 0.30 * pitch] = False
    for side, path in enumerate(borders):
        if path is not None:
            boundary = np.interp(np.arange(h), levels, path)[:, None]
            interior[abs(xs - boundary) < 0.24 * pitch] = False
        elif side == 0:
            interior[:, : round(0.045 * w)] = False
        else:
            interior[:, round(0.955 * w) :] = False
    # Protect a bound edge or a dark frame even if the sheet fills only part of the photo.
    gray = np.asarray(image.convert("L"))
    # A solid object can cross several rows. Reserve its area, but do not
    # move the reading position to the last row that the object touches.
    objects = list(_solid_objects(gray, pitch))
    # A pen with a light barrel can have two disconnected dark sections.
    for i, (a, t, b, u) in enumerate(objects.copy()):
        for x, y, r, v in objects[:i]:
            if min(b, r) > max(a, x) and 0 < max(t, y) - min(u, v) < 3 * pitch:
                objects.append((min(a, x), min(t, y), max(b, r), max(u, v)))
    for a, t, b, u in objects:
        interior[t:u, a:b] = False
    left_edge, right_edge, dark, persistent = _paper_edges(
        image, gray, ink, len(curves), pitch, grid
    )
    interior[:, :left_edge] = False
    interior[:, right_edge:] = False
    free_rows = []
    offsets = np.arange(-int(0.70 * pitch), round(0.30 * pitch) + 1)
    for i, curve in enumerate(curves):
        ys = np.rint(_eval_poly(curve, xs)).astype(int)
        y = int(ys[w // 2])
        if i in reserved or y < 0.93 * pitch or y > h - 0.32 * pitch:
            continue
        left = left_edge
        right = right_edge
        if left_border is not None and left_border[i] > left_edge - 0.55 * pitch:
            left = max(0, round(left_border[i]))
        if right_border is not None and right_border[i] < right_edge + 0.55 * pitch:
            right = min(w, round(right_border[i]))
        band = np.clip(ys[None, :] + offsets[:, None], 0, h - 1)
        # Letter clusters have several short runs above the baseline.
        # A diagram can instead occupy a single large region with space beside it.
        top = 0.20 if i - 1 in occupied else 0.10
        body = interior[band[round(top * pitch) : round(0.57 * pitch)], xs].sum(axis=0)
        inset = max(4, round(0.18 * pitch))
        span = slice(left + inset, right - inset)
        letters = _runs(
            ((body >= max(2, 0.065 * pitch)) & ~persistent)[span], max(1, round(0.035 * pitch))
        )
        # Two sides of a diagram may cross a row far apart. Look for a
        # cluster of strokes, including short words close to the margin.
        close = any(c - b < 0.45 * pitch for (_, b), (c, _) in zip(letters, letters[1:]))
        writing = sum(b - a for a, b in letters)
        # Residue at an outside edge is common on a bent grid or a
        # binding. It still blocks its own pixels below.
        if letters and len(grid) and letters[0][0] > right - left - 1.4 * pitch:
            close = False
        if close and writing >= max(4, 0.11 * pitch):
            occupied.append(i)
            next_row = i + 1
            # Joined words can look like one large diagram after dilation.
            # Exclude dense text from grouping, retaining every ink pixel
            # in the protection mask and keeping sparse diagrams intact.
            if len(letters) >= 6 and writing >= pitch:
                interior[band, xs] = False
        else:
            free_rows.append((i, left, right, ys))

    for a, t, b, u in [*boxes, *manual, *objects, *_regions(interior, pitch)]:
        obstacles[max(0, t) : min(h, u + 1), max(0, a) : min(w, b)] = True
    for i, left, right, ys in free_rows:
        # Descenders on the preceding line can extend a third of a row.
        # Keep the full pixel mask for the final collision check.
        clearance = round(0.10 * pitch) if i - 1 in occupied else 0
        # Descenders can reach the tops of printed letters in the next grid cell.
        scan = offsets[clearance:]
        if len(grid) and i + 1 in occupied:
            scan = np.arange(scan[0], round(0.45 * pitch) + 1)
        band = np.clip(ys[None, :] + scan[:, None], 0, h - 1)
        count = obstacles[band, xs].sum(axis=0)
        blocked = (
            (count >= max(1, round(pitch * 0.036)))
            | dark
            | (ys < pitch * 0.82)
            | (ys > h - pitch * 0.26)
        )
        blocked[:left] = True
        blocked[right:] = True
        padding = max(4, round(0.28 * pitch))
        for a, b in _runs(~blocked, max(round(2.1 * pitch), round(0.11 * w))):
            a += padding
            b -= padding
            if len(grid):
                valid = grid[(grid >= a) & (grid < b)]
                if len(valid) < 2:
                    continue
                a, b = map(int, (valid[0], valid[-1]))
            if b - a >= pitch * 1.35:
                spaces.append(Space(i, a, b, int(ys[(a + b) // 2])))
    next_row = next((slot.row for slot in spaces if slot.row >= next_row), next_row)
    # A date box can leave only a short span in the middle of the first
    # row. Start at the next margin instead of squeezing text into it.
    if not occupied and spaces and spaces[0].row == 0 and spaces[0].left > 0.30 * w:
        following = next((s for s in spaces if s.row == 1), None)
        if following and following.left + 0.16 * w < spaces[0].left:
            next_row = 1
    return spaces, occupied, obstacles, next_row


def _align_steps(spaces, count, before, after, grid):
    """Return an equals-sign column and the spaces for count steps.

    Reserve before and after pixels on either side. Prefer columns on the
    grid when the page has a measured grid.
    """
    # A feasible range must start at the left limit of at least one line.
    columns = grid if len(grid) else sorted({math.ceil(s.left + before) for s in spaces})
    best = None
    for column in columns:
        chosen = []
        for slot in spaces:
            if chosen and slot.row == chosen[-1].row:
                continue
            if slot.left + before <= column <= slot.right - after:
                chosen.append(slot)
                if len(chosen) == count:
                    score = (slot.row, chosen[0].row, column)
                    if best is None or score < best[0]:
                        best = score, chosen
                    break
    if best is None:
        raise ValueError("No shared space to align these steps. Shorten the equations.")
    return int(best[0][2]), best[1]


def _rectangles(values, size):
    """Return the rectangles in values after checking them against the page size."""
    result = []
    for coords in values:
        if len(coords) != 4:
            raise ValueError("Each field needs four pixel coordinates.")
        a, t, b, u = map(int, coords)
        if not 0 <= a < b <= size[0] or not 0 <= t < u <= size[1]:
            raise ValueError("Field lies outside the rectified page.")
        result.append((a, t, b, u))
    return result


def inspect_page(photo, *, auto_crop=True, corners=None, exclude=(), answer_boxes=None):
    """Locate writable rows, existing ink and answer fields on one sheet.

    Args:
        photo: Path to a photograph or a Pillow image.
        auto_crop: Check the orientation, page outline and fold between facing pages.
        corners: Four fractional (x, y) pairs clockwise from the top left.
            If supplied, these override automatic corner detection.
        exclude: Rectangles to protect from new writing.
        answer_boxes: Optional rectangles in answer order, replacing detected fields.

    Returns:
        A PageAnalysis with a corrected image, writable spans and confidence
        scores. Use preview() to check the layout before adding text.

    Both rectangle arguments use (left, top, right, bottom) in pixels on the
    corrected image, whose longest side is at most 2400 pixels. On a spread,
    rows on the right follow all rows on the left in the same image.
    """
    page, detected, edge, split = _open(photo, auto_crop, corners)
    source = () if isinstance(photo, Image.Image) else (Path(photo),)
    manual = _rectangles(exclude, page.size)
    if split is not None:
        spread = _inspect_spread(page, round(page.width * split), manual, source, answer_boxes)
        if spread is not None:
            spread.corners = detected
            return spread
        # An uncertain leaf must not turn into a continuous line across a
        # known fold. Keep the exclusion in corrected image coordinates.
        centre = round(page.width * split)
        pad = max(3, round(page.width * 0.018))
        manual.append((centre - pad, 0, centre + pad, page.height))
    return _inspect_sheet(page, detected, edge, auto_crop, manual, source, answer_boxes)


def _inspect_spread(page, split, manual, source, answer_boxes):
    """Analyse the leaves independently and translate their rows into photo coordinates."""
    w, h = page.size
    leaves = []
    for start, stop in ((0, split), (split, w)):
        crop = page.crop((start, 0, stop, h))
        excluded = [
            (max(a, start) - start, t, min(b, stop) - start, u)
            for a, t, b, u in manual
            if a < stop and b > start
        ]
        leaf = _inspect_sheet(crop, None, None, False, excluded, source, None)
        if leaf.kind == "unruled":
            return None
        leaves.append(leaf)
    left, right = leaves
    if left.kind != right.kind or not 0.8 < left.pitch / right.pitch < 1.25:
        return None

    def translate(rect):
        """Map a box on the right leaf back to the full photograph."""
        a, t, b, u = rect
        return a + split, t, b + split, u

    rows = len(left.curves)
    shift = np.poly1d([1, -split])
    curves = left.curves + [np.poly1d(c)(shift).coeffs for c in right.curves]
    spaces = left.spaces + [
        Space(s.row + rows, s.left + split, s.right + split, s.baseline) for s in right.spaces
    ]
    occupied = left.occupied_rows + [i + rows for i in right.occupied_rows]
    next_row = rows + right.next_row if right.occupied_rows else left.next_row
    next_row = next((s.row for s in spaces if s.row >= next_row), next_row)
    labels = {name: list(rects) for name, rects in left.labels.items()}
    for name, rects in right.labels.items():
        labels.setdefault(name, []).extend(map(translate, rects))
    borders = []
    for side, (a, b) in enumerate(zip(left._borders, right._borders)):
        a = a if a is not None else np.full(rows, split * (0.96 if side else 0.04))
        b = (
            b
            if b is not None
            else np.full(len(right.curves), (w - split) * (0.96 if side else 0.04))
        )
        borders.append(np.concatenate((a, b + split)))
    fields = left.fields + list(map(translate, right.fields))
    if answer_boxes is not None:
        fields = _rectangles(answer_boxes, page.size)
    return PageAnalysis(
        image=page,
        corners=None,
        curves=curves,
        pitch=(left.pitch + right.pitch) / 2,
        columns=np.concatenate((left.columns, right.columns + split)),
        margin=None,
        labels=labels,
        occupied_rows=occupied,
        spaces=spaces,
        fields=fields,
        next_row=next_row,
        _protected=np.hstack([left._protected, right._protected]),
        _ink=np.hstack([left._ink, right._ink]),
        _exclude=manual,
        _sources=source,
        confidence={
            k: min(left.confidence[k], right.confidence[k])
            for k in left.confidence.keys() & right.confidence.keys()
        },
        field_confidence=(
            left.field_confidence + right.field_confidence if answer_boxes is None else ()
        ),
        warnings=tuple(dict.fromkeys(left.warnings + right.warnings)),
        _borders=tuple(borders),
        _right_start=rows,
    )


def _labelled_lines(lines, contrast):
    """Find answer lines with printed text to the left, even on regularly spaced forms."""
    h, w = contrast.shape
    return [
        r
        for r in lines
        if r[0] > 0.10 * w
        and r[2] < 0.96 * w
        and r[2] - r[0] > 0.2 * w
        and np.median(contrast[r[3] - 1 : r[3] + 2, r[0] : r[2]].max(axis=0)) > 95
        and (contrast[r[1] : r[3], : r[0] - 4] > 75).sum() > 0.00006 * w * h
    ]


def _has_table(boxes, printed, contrast, row_count):
    """Distinguish closed answer cells from pale intersections of a margin and ruling."""
    w = printed.shape[1]
    wide = [rect for rect in boxes if rect[2] - rect[0] > 0.35 * w]
    table = any(_cells(printed, rect) is not None for rect in wide)
    if len(wide) >= max(3, 0.6 * row_count):
        darkness = [
            np.median(contrast[max(0, t - 2) : t + 3, a:b].max(axis=0)) for a, t, b, _ in wide
        ]
        table = table or np.median(darkness) > 150
    return table


def _footer_rows(ink, levels, pitch):
    """Protect isolated footers without treating the blank rows above them as filled."""
    if len(levels) < 10:
        return
    h, w = ink.shape
    middle = ink[:, w // 6 : 5 * w // 6]
    last = len(levels) - 1
    for index in range(last - 2, last + 1):
        y = round(levels[index])
        if y < 0.91 * h and index != last:
            continue
        band = middle[max(0, y - round(0.7 * pitch)) : y]
        prior = middle[max(0, y - round(4 * pitch)) : y - round(pitch)]
        if not band.any() or not prior.size:
            continue
        # A heavy bottom border can look like a final row of notes.
        border = index == last and band.mean() > 0.09
        if prior.mean() < (0.01 if border else 0.001):
            yield index


@dataclass
class _Ruling:
    """Measurements shared by field detection, margin fitting and ink protection."""

    curves: list
    pitch: float
    grid: np.ndarray
    levels: list
    support: list
    full_lines: bool
    pattern: Optional[Pattern]
    table: bool
    borders: tuple

    @property
    def ruled(self):
        """Whether the sheet has continuous notebook lines across the writing area."""
        return (
            self.full_lines
            and not len(self.grid)
            and len(self.curves) >= 4
            and not self.table
            and not self.pattern
        )


def _rule_support(contrast, curves, pitch):
    """Measure the fraction of each fitted curve backed by visible printing."""
    h, w = contrast.shape
    xs = np.arange(w)

    # Allow a little vertical error before the final trace near the binding.
    radius = max(1, round(0.07 * pitch))
    offsets = np.arange(-radius, radius + 1)[:, None]
    support = []
    for curve in curves:
        y = np.rint(_eval_poly(curve, xs)).astype(int)
        band = np.clip(y + offsets, 0, h - 1)
        support.append(float((contrast[band, xs].max(axis=0) > 5).mean()))
    return support


def _detect_ruling(page, rgb, lum, contrast):
    """Distinguish notebook rules from table borders and labelled answer lines."""
    w = page.width
    pattern = paper_pattern(lum)
    if pattern:
        curves, pitch, grid = pattern.curves, pattern.pitch, pattern.columns
    else:
        curves, pitch, grid = _ruling(page, contrast)
    if curves and not pattern:
        from .photo_compositor import _below_flap

        curves = _below_flap(lum, curves, pitch)
    levels = [float(_eval_poly(c, w / 2)) for c in curves]
    support = _rule_support(contrast, curves, pitch)
    full_lines = bool(levels) and np.median(support) > 0.56

    # On unruled worksheets keep light grey print. Ruled pages require a
    # stronger contrast so that their own guide lines do not become fields.
    printed = (contrast > 53) & (lum < 166) if curves else (contrast > 19) & (lum < 235)
    if pattern:
        boxes, lines = [], []
    else:
        boxes, lines = _printed_fields(printed if len(grid) else _join_dashes(printed))
    borders = (None, None)
    coverage = []
    labelled = _labelled_lines(lines, contrast)
    if curves and len(labelled) >= 3 and not len(grid) and len(labelled) >= 0.6 * len(curves):
        lines = labelled
        curves, pitch, levels, full_lines = [], 0, [], False
    table = _has_table(boxes, printed, contrast, len(curves))
    if full_lines and len(curves) >= 4 and not len(grid) and not table and not pattern:
        borders, support_scores = _page_borders(rgb, curves, pitch)
        if support_scores:
            coverage = support_scores
        left_path, right_path = borders
        start = (
            left_path + 0.28 * pitch if left_path is not None else np.full(len(curves), 0.04 * w)
        )
        end = (
            right_path - 0.28 * pitch if right_path is not None else np.full(len(curves), 0.96 * w)
        )
        curves = _refine_rules(lum, curves, pitch, zip(start, end))
        levels = [float(_eval_poly(c, w / 2)) for c in curves]
        support = _rule_support(contrast, curves, pitch)
        boxes, lines = _notebook_fields(boxes, lines, curves, pitch, borders)
    # Repeated table borders can fool the ruling interpolator into inventing
    # notebook rows across a worksheet. Count actual, connected frame edges.
    table_edges = [y for a, t, b, u in boxes if b - a > 0.35 * w for y in (t, u)]
    framed = sum(any(abs(v - y) < 0.18 * pitch for y in table_edges) for v in levels)
    if not len(grid) and framed >= 3 and framed >= 0.5 * len(levels):
        curves, pitch, levels, full_lines = [], 0, [], False
        borders = (None, None)
    ruling = _Ruling(curves, pitch, grid, levels, support, full_lines, pattern, table, borders)
    return ruling, coverage, printed, boxes, lines


def _answer_fields(ruling, printed, boxes, lines, lum):
    """Keep answer spaces clear of binding holes, shadows and existing writing."""
    h, w = lum.shape
    pitch, levels = ruling.pitch, ruling.levels
    if ruling.full_lines:
        boxes = [b for b in boxes if b[2] > 0.14 * w and b[0] < 0.86 * w]
        lines = [
            r
            for r in lines
            if r[2] > 0.14 * w
            and r[0] < 0.86 * w
            and r[3] < h - max(1, 0.1 * pitch)
            and all(abs(r[3] - v) > 0.2 * pitch for v in levels)
            and (
                r[3] < 0.90 * h
                or np.median(lum[r[3] + 1 : r[3] + 7, r[0] : r[2]]) > np.median(lum) * 0.65
            )
        ]
    labels, fields, inferred = _field_layout(printed, boxes, lines, bool(len(ruling.grid)))
    if ruling.curves and not ruling.table:
        # Binding loops and fragments of handwriting can form convincing
        # horizontal segments, but their interiors are not answer spaces.
        fields = [
            (a, t, b, u)
            for a, t, b, u in fields
            if b - a >= 0.18 * w and printed[t + 4 : u - 4, a + 4 : b - 4].mean() < 0.025
        ]
    return boxes, labels, fields, inferred


def _separate_ink(original_ink, ruling, contrast, lum):
    """Remove the paper pattern and keep a copy of faint marks before cleanup."""
    curves, pitch, grid, pattern = ruling.curves, ruling.pitch, ruling.grid, ruling.pattern
    protected_ink = None
    ink = original_ink.copy()
    if pattern:
        if pattern.name == "grid" and aligned_grid(contrast, pattern):
            # Short straight strokes in a drawing can look like grid lines.
            # Erase only the measured rules when the paper lies flat.
            _remove_rules(ink, contrast, curves, pitch, grid)
        else:
            remove_print(ink, contrast, pattern)
            if pattern.name == "grid" and dark_lattice(contrast, pattern):
                _remove_rules(ink, contrast, curves, pitch, grid)
        protected_ink = ink.copy()
        _clean_paper(ink, contrast, lum)
    elif curves:
        _remove_rules(ink, contrast, curves, pitch, grid)
    return ink, protected_ink


def _fit_margins(ruling, rgb, contrast, margin, right_margin):
    """Keep both the straight margin fits and the measured edge of every row."""
    levels, pitch = ruling.levels, ruling.pitch
    borders, grid, pattern = ruling.borders, ruling.grid, ruling.pattern
    notes = None
    if pattern and not len(grid):
        borders = pattern_edges(rgb, pattern)
    elif ruling.full_lines and not len(grid) and not ruling.table:
        notes = _notes_column(contrast, levels, pitch)
        if notes:
            borders = (np.full(len(levels), notes[0]), borders[1])
    paths = list(borders)
    fits = [margin, right_margin]
    for side, path in enumerate(paths):
        if path is not None:
            fits[side] = tuple(map(float, np.polyfit(levels, path, 1)))
        elif fits[side] is not None:
            slope, intercept = fits[side]
            paths[side] = slope * np.array(levels) + intercept
    return tuple(paths), fits, notes


def _reserved_rows(lines, rgb, notes, borders):
    """Exclude headers, summary boxes and the outer edges of a printed grid."""
    h, w = rgb.shape[:2]
    curves, pitch, levels = lines.curves, lines.pitch, lines.levels
    reserved = _frame_rows(rgb, curves, pitch) if lines.ruled else set()
    if lines.ruled:
        if notes:
            reserved.update(range(notes[1] + 1, len(curves)))
        # A labelled header spans both leaves in some spiral notebooks.
        if borders[0] is not None and np.median(borders[0]) > 0.26 * w and len(curves) > 15:
            reserved.update(i for i, y in enumerate(levels[:2]) if y < 0.09 * h)
    if lines.pattern and len(lines.grid):
        # The outermost row can be the physical edge of the book.
        reserved.update((0, len(curves) - 1))
    return reserved


def _header_box(lines, ink, borders, fits, reserved):
    """Return a header rectangle that clears the first writable row, if present."""
    h, w = ink.shape
    curves, pitch, levels = lines.curves, lines.pitch, lines.levels
    upper = round(max(0, min(h * 0.25, levels[0] - 0.86 * pitch)))
    header = ink[:upper, w // 5 : 4 * w // 5]
    if 0 not in reserved and (upper <= 10 or (header.mean(axis=1) > 0.01).sum() <= 0.25 * pitch):
        return None

    a, b, top = 0, w, 0
    has_borders = all(path is not None for path in borders)
    if 0 in reserved or has_borders:
        upper = round(levels[0])
    if has_borders:
        a, b = round(borders[0][0]), round(borders[1][0])
        frame = np.flatnonzero(header.mean(axis=1) > 0.12)
        frame = frame[frame > 0.1 * pitch]
        if len(frame):
            top = int(frame[0])
    if lines.ruled and (0 in reserved or None in fits):
        # A flat header box must not cut into a rising first row.
        body = np.arange(w)[max(a, w // 12) : min(b, 9 * w // 10)]
        first = curves[1 if 0 in reserved else 0]
        upper = min(upper, round(np.min(_eval_poly(first, body)) - 0.82 * pitch))
    if upper > top:
        return (a, top, b, upper)
    return None


def _mask_outside_sheet(ink, lines, borders, reserved):
    """Clear the surrounding desk, facing page and printed header from the ink mask."""
    h, w = ink.shape
    xs = np.arange(w)
    levels, curves, pitch = lines.levels, lines.curves, lines.pitch
    for side, path in enumerate(borders):
        if path is None:
            continue
        boundary = np.interp(np.arange(h), levels, path)[:, None]
        ink[xs < boundary if side == 0 else xs > boundary] = False
    # Keep the page number and date above the first writing band,
    # following the shape of the top rule on a curled page.
    top = _eval_poly(curves[0], xs)
    if 0 in reserved:
        ink[np.arange(h)[:, None] < top + 0.17 * pitch] = False
    if len(curves) - 1 in reserved:
        bottom = _eval_poly(curves[-1], xs)
        ink[np.arange(h)[:, None] > bottom - 0.17 * pitch] = False


def _inspect_sheet(page, detected, edge, auto_crop, manual, source, answer_boxes):
    """Find writing space on one upright, perspective-corrected leaf."""
    w, h = page.size
    rgb = np.asarray(page)
    gray = page.convert("L")
    lum = np.asarray(gray, dtype=np.int16)
    bg = np.asarray(
        gray.filter(ImageFilter.GaussianBlur(max(4, min(w, h) * 0.012))), dtype=np.int16
    )
    contrast = bg - lum
    lines, coverage, printed, boxes, blanks = _detect_ruling(page, rgb, lum, contrast)
    boxes, labels, fields, inferred = _answer_fields(lines, printed, boxes, blanks, lum)
    original_ink = _local_ink(gray, lum, contrast)
    ink, protected_ink = _separate_ink(original_ink, lines, contrast, lum)

    red = _red_pixels(rgb)
    left = _margin(red)
    opposite = _margin(red[:, ::-1])
    margin = left[:2] if left else None
    right_margin = (-opposite[0], w - 1 - opposite[1]) if opposite else None
    if not coverage:
        coverage = [line[2] for line in (left, opposite) if line]
    pitch = lines.pitch
    borders = lines.borders
    if pitch:
        borders, fits, notes = _fit_margins(lines, rgb, contrast, margin, right_margin)
        margin, right_margin = fits
        reserved = _reserved_rows(lines, rgb, notes, borders)
        header = _header_box(lines, ink, borders, fits, reserved)
        if header:
            labels["header_area"] = [header]
        if lines.ruled:
            _mask_outside_sheet(ink, lines, borders, reserved)
            protected_ink = ink.copy()
            _clean_paper(ink, contrast, lum)
        reserved.update(_footer_rows(ink, lines.levels, pitch))
        label_boxes = [box for regions in labels.values() for box in regions]
        spaces, occupied, protected, next_row = _spaces(
            page,
            lines.curves,
            pitch,
            lines.grid,
            ink,
            borders,
            boxes + label_boxes,
            manual,
            reserved,
        )
        if protected_ink is not None:
            # Faint marks can be too weak to split a row but still need to
            # survive the final compositing pass.
            protected |= protected_ink
    else:
        spaces = []
        occupied = []
        protected = ink.copy()
        next_row = 0
        for a, t, b, u in manual:
            protected[t:u, a:b] = True
    if answer_boxes is not None:
        fields = _rectangles(answer_boxes, page.size)
    analysis = PageAnalysis(
        image=page,
        corners=detected,
        curves=lines.curves,
        pitch=pitch,
        columns=lines.grid,
        margin=margin,
        labels=labels,
        occupied_rows=occupied,
        spaces=spaces,
        fields=fields,
        next_row=next_row,
        _protected=protected,
        _ink=original_ink,
        _exclude=manual,
        _sources=source,
        right_margin=right_margin,
        _borders=borders,
    )
    if coverage:
        analysis.confidence["margin"] = round(min(coverage), 2)
    # Measure stroke contrast away from bindings and page edges.
    center = (slice(h // 10, 9 * h // 10), slice(w // 5, 9 * w // 10))
    weak = ((contrast[center] < 32) | (lum[center] >= 170))[ink[center]]
    faint = float(weak.mean()) if weak.size > 12 else None
    _quality(
        analysis,
        edge,
        lines.support if lines.curves else [],
        faint,
        inferred,
        printed,
        auto_crop,
        answer_boxes is not None,
    )
    return analysis


@dataclass(eq=False)
class PageAnalysis:
    """Geometry and a working copy of the page. Rows are zero-based."""

    image: Image.Image
    corners: object
    curves: list
    pitch: float
    columns: np.ndarray
    margin: object
    labels: dict
    occupied_rows: list
    spaces: list
    fields: list
    next_row: int
    _protected: np.ndarray
    _ink: np.ndarray
    _exclude: list
    _sources: tuple
    right_margin: object = None
    confidence: dict = field(default_factory=dict)
    field_confidence: tuple = ()
    warnings: tuple = ()
    _borders: tuple = (None, None)
    _right_start: int = 0

    @property
    def kind(self):
        """Return the detected page type as 'grid', 'ruled' or 'unruled'."""
        if len(self.columns):
            return "grid"
        return "ruled" if self.pitch else "unruled"

    def preview(self, *, worksheet=False, protection=False):
        """Return a Pillow copy of the sheet with guides drawn over it.

        Set worksheet=True to number answer fields instead of showing writable
        rows. Set protection=True to highlight areas reserved for existing ink.
        """
        page = self.image.copy()
        weight = max(2, round(page.width / 460))
        if protection:
            mask = self._ink.copy() if worksheet else self._protected.copy()
            # Header and exclusion boxes have their own overlays below.
            reserved = [r for group in self.labels.values() for r in group]
            for a, t, b, u in [*self._exclude, *reserved]:
                mask[t : u + 1, a:b] = False
            # Keep reserved areas translucent so text underneath stays legible.
            alpha = np.where(mask & self._ink, 125, mask.astype("uint8") * 50).astype("uint8")
            page.paste((185, 30, 80), mask=Image.fromarray(alpha))
        draw = ImageDraw.Draw(page, "RGBA")
        for rects in self.labels.values():
            for rect in rects:
                draw.rectangle(rect, fill=(219, 102, 28, 55), outline="#bf5018", width=2)
        for rect in self._exclude:
            draw.rectangle(rect, fill=(195, 40, 100, 50), outline="#c32864", width=2)
        if worksheet:
            for i, rect in enumerate(self.fields, 1):
                uncertain = bool(self.field_confidence) and self.field_confidence[i - 1] < 0.65
                fill, outline = (
                    ((230, 144, 20, 50), "#b96800") if uncertain else ((0, 150, 107, 35), "#00855b")
                )
                draw.rectangle(rect, fill=fill, outline=outline, width=2)
                draw.text(
                    (rect[0] + 5, rect[1] + 2),
                    str(i),
                    fill="#005c40",
                    font_size=max(14, page.width // 52),
                )
        else:
            for path, border in zip(self._borders, (self.margin, self.right_margin)):
                if path is not None:
                    points = [(x, _eval_poly(c, x)) for x, c in zip(path, self.curves)]
                elif border:
                    m, b = border
                    points = [(b, 0), (m * page.height + b, page.height)]
                else:
                    continue
                if self._right_start:
                    draw.line(points[: self._right_start], fill="#e3750a", width=weight)
                draw.line(points[self._right_start :], fill="#e3750a", width=weight)
            for col in self.columns:
                draw.line([(col, 0), (col, page.height)], fill=(47, 107, 194, 65), width=1)
            for row in self.occupied_rows:
                x = 4 * weight if self._borders[0] is None else self._borders[0][row] - 4 * weight
                y = _eval_poly(self.curves[row], x)
                r = weight * 2
                draw.ellipse((x - r, y - r, x + r, y + r), fill="#ba235e")
            first = next((s for s in self.spaces if s.row >= self.next_row), None)
            for s in self.spaces:
                xs = np.linspace(s.left, s.right, 60)
                ys = _eval_poly(self.curves[s.row], xs)
                if s is first:
                    x, y, r = xs[0], ys[0], weight * 4
                    draw.ellipse((x - r, y - r, x + r, y + r), fill="#008661")
                draw.line(
                    list(zip(xs, ys)),
                    fill="#008661" if s.row >= self.next_row else "#657289",
                    width=weight * 2 if s is first else weight,
                )
        return page

    def _result(self, layer, records, pen):
        """Composite the finished strokes and attach the searchable line records."""
        from . import AssignmentResult

        output = Image.alpha_composite(self.image.convert("RGBA"), layer).convert("RGB")
        output.info["assignmentwriter_lines"] = records
        sources = list(self._sources)
        profile = profile_path(pen.engine.opts.pen_config)
        if profile is not None:
            sources.append(profile)
        return AssignmentResult([output], sources=sources)

    def _place_drawing(self, drawing, layer, spaces, offset, source):
        """Place drawing on layer in consecutive free spaces starting at offset.

        Return the next offset and a PDF line record for the original source.
        """
        image = drawing.crop(drawing.getbbox())
        preferred = self.pitch * 0.272 / 16
        # A table may use several rows. Track their shared horizontal interval,
        # including both possible sides when an existing obstacle splits a row.
        rows = {}
        for slot in spaces[offset:]:
            rows.setdefault(slot.row, []).append((slot.left, slot.right))
        # A few extra antialiased edge pixels mustn't consume another ruled
        # row when the display already fits at a legible size.
        comfortable = 0.80 * preferred
        best = None
        for start in rows:
            # A slightly later full row is preferable to tiny writing alongside a mark.
            # Keep an earlier compact fit when the obstruction spans several lines.
            if best and start > best[1] + 1:
                break
            spans = [(0, self.image.width)]
            end = start
            while end in rows and spans:
                spans = [
                    (max(a, row_left), min(b, row_right))
                    for row_left, row_right in rows[end]
                    for a, b in spans
                    if min(b, row_right) - max(a, row_left) >= image.width * preferred * 0.44
                ]
                for left, right in spans:
                    xs = np.arange(left, right)
                    top = math.ceil(np.max(_eval_poly(self.curves[start], xs)) - 0.70 * self.pitch)
                    bottom = math.floor(
                        np.min(_eval_poly(self.curves[end], xs)) + 0.10 * self.pitch
                    )
                    scale = min(
                        preferred, (right - left) / image.width, (bottom - top) / image.height
                    )
                    if scale < 0.44 * preferred or top < 0 or bottom > self.image.height:
                        continue
                    width, height = round(image.width * scale), round(image.height * scale)
                    x = (left + right - width) // 2
                    y = (top + bottom - height) // 2
                    if self._protected[y : y + height, x : x + width].any():
                        continue
                    if best is None or scale > best[0] * 1.06:
                        best = scale, start, end, x, y, width, height
                if best and best[0] >= comfortable:
                    break
                end += 1
            if best and best[0] >= comfortable:
                break
        if best:
            scale, _, end, x, y, width, height = best
            patch = image.resize((width, height), Image.Resampling.LANCZOS)
            layer.alpha_composite(patch, (x, y))
            while offset < len(spaces) and spaces[offset].row <= end:
                offset += 1
            return offset, (x, y + height, width, scale * 16, source)
        raise ValueError("No clear area for this display. Shorten it or use another sheet.")

    def write(
        self,
        text,
        *,
        style="neat",
        seed=42,
        start_row=None,
        ink=BLUE,
        pen=None,
        stroke_width=None,
        pen_config: Optional[AdditionalPenConfig] = None,
        paper_surface: Optional[str] = None,
    ):
        """Continue writing on the inspected sheet without covering existing marks.

        Args:
            text: Notes, a table or a drawing to place in the available space.
            style: Handwriting name for the new text.
            seed: Non-negative integer controlling pen variation.
            start_row: Zero-based row to try first. The default follows existing notes.
            ink: Text colour as a name, hex string or RGB tuple.
            pen: Pen name. Defaults to ballpoint or the model in the profile.
            stroke_width: Base stroke width in pixels.
            pen_config: Optional AdditionalPenConfig with overrides for the pen.
            paper_surface: "notebook" (default), "smooth", "absorbent", "toothy" or "photo".

        Returns:
            An AssignmentResult containing one annotated copy of the page.

        Raises:
            ValueError: The new content cannot fit in the unprotected space.
        """
        from . import _resolve_ink

        if not isinstance(text, str) or not text.strip():
            raise ValueError("Provide text to write.")
        if start_row is None:
            start_row = self.next_row
        if type(start_row) is not int or start_row < 0:
            raise ValueError("start_row must be non-negative.")
        pen = Pen(
            style,
            seed,
            pen=pen,
            stroke_width=stroke_width,
            pen_config=pen_config,
            paper_surface=paper_surface,
        )
        color = _resolve_ink(ink) or BLUE
        gap = self.pitch
        pen.engine.opts.line_spacing = gap
        spaces = [s for s in self.spaces if s.row >= start_row]
        if not spaces:
            raise ValueError("No free ruled lines. Check the preview or use worksheet fields.")
        layer = Image.new("RGBA", self.image.size)
        records = []
        offset = 0
        size = gap * 0.272

        def take():
            """Return the next free span or raise ValueError when the sheet is full."""
            nonlocal offset
            if offset >= len(spaces):
                raise ValueError(
                    "Not enough free space on this sheet. Shorten the text or use another page."
                )
            slot = spaces[offset]
            offset += 1
            return slot

        def next_row(i):
            """Advance the cursor past all remaining spans on row i."""
            nonlocal offset
            while offset < len(spaces) and spaces[offset].row == i:
                offset += 1

        def paint(slot, c, baseline, source):
            """Place canvas c at the given baseline in slot and record source for PDF search."""
            xs = np.arange(slot.left, slot.right)
            dy = _eval_poly(self.curves[slot.row], xs) - slot.baseline
            band = _warp_strip_to_curve(c.finish(), dy)
            y0 = slot.baseline - baseline
            layer.alpha_composite(band, (slot.left, y0))
            records.append((slot.left, slot.baseline, slot.right - slot.left, size, source))

        def canvas_for(slot):
            """Return a drawing surface and baseline for the available width of slot."""
            curve = self.curves[slot.row]
            base = math.ceil(
                gap
                + max(abs(_eval_poly(curve, x) - slot.baseline) for x in (slot.left, slot.right))
            )
            return pen.canvas(slot.right - slot.left, base * 2), base

        for line in notebook_blocks(text):
            if not line.strip():
                slot = take()
                next_row(slot.row)
                continue
            if line.split(maxsplit=1)[0] == "::derive":
                entries = equation_rows(line.strip()[8:].split(";"), pen)
                eq = pen.math("=")
                fsize = min(
                    size,
                    min(0.70 * gap / max(1, -v.top) for a, b, _ in entries for v in (a, b) if v),
                    min(
                        0.22 * gap / max(0.1, v.bottom) for a, b, _ in entries for v in (a, b) if v
                    ),
                )
                before = max(a.width for a, _, _ in entries if a) * fsize + 6
                after = (eq.width + max(b.width for _, b, _ in entries)) * fsize + 8
                column, slots = _align_steps(
                    spaces[offset:], len(entries), before, after, self.columns
                )
                while spaces[offset].row < slots[-1].row:
                    offset += 1
                next_row(slots[-1].row)
                for slot, (a, b, source) in zip(slots, entries):
                    c, base = canvas_for(slot)
                    x = column - slot.left
                    if a:
                        c.math(a, x - 3, base, fsize, color, "right")
                    c.math(eq, x, base, fsize, color)
                    c.math(b, x + eq.width * fsize + 3, base, fsize, color)
                    paint(slot, c, base, source)
                continue
            if line.startswith("::") or "\n" in line:
                available = max((s.right - s.left for s in spaces[offset:]), default=0)
                table_width = round(available * 16 / size)
                for drawing, source in draw_blocks(pen, line, table_width=table_width):
                    offset, record = self._place_drawing(drawing, layer, spaces, offset, source)
                    records.append(record)
                continue
            words = line.split()
            pos = 0
            while pos < len(words):
                slot = take()
                w = slot.right - slot.left
                end = pos
                available = w - size * 1.7
                while end < len(words):
                    need = pen.measure(words[end], size) + (size * 0.83 if end > pos else 0)
                    if need > available:
                        break
                    available -= need
                    end += 1
                if end == pos:
                    continue
                source = " ".join(words[pos:end])
                c, base = canvas_for(slot)
                c.text(
                    source,
                    round(size * 0.5),
                    base - 1,
                    size,
                    color,
                    precise=bool(len(self.columns)),
                )
                paint(slot, c, base, source)
                pos = end
            next_row(slot.row)
        # A final pixel-level guard protects small marks even at letter overhangs.
        alpha = np.asarray(layer.getchannel("A")).copy()
        blocked = self._protected
        # A light ink can be translucent even at the centre of a stroke.
        # Judge the overlap against its own visible marks, then mask every
        # protected pixel, including the faint edges.
        strokes = alpha > min(45, int(alpha.max()) * 0.25)
        total = np.count_nonzero(strokes)
        if not total or np.count_nonzero(strokes[blocked]) > 0.045 * total:
            raise ValueError("Writing would cross existing ink. Review the preview and exclusions.")
        alpha[blocked] = 0
        layer.putalpha(Image.fromarray(alpha))
        return self._result(layer, records, pen)

    def fill(
        self,
        answers,
        *,
        style="neat",
        ink=BLUE,
        seed=42,
        pen=None,
        stroke_width=None,
        pen_config: Optional[AdditionalPenConfig] = None,
        paper_surface: Optional[str] = None,
    ):
        """Write the supplied answers into the numbered worksheet fields.

        Args:
            answers: One entry per field or a mapping from one-based field numbers
                to answers. None and omitted mapping keys leave fields untouched.
            style: Handwriting name for the answers.
            seed: Non-negative integer for repeatable variations.
            ink: Text colour as a name, hex string or RGB tuple.
            pen: Pen name. Defaults to ballpoint or the model in the profile.
            stroke_width: Base stroke width in pixels.
            pen_config: Optional AdditionalPenConfig with overrides for the pen.
            paper_surface: "notebook" (default), "smooth", "absorbent", "toothy" or "photo".

        Returns:
            An AssignmentResult containing the completed copy of the sheet.

        Raises:
            ValueError: A field is occupied, excluded or too small for its answer.
        """
        from . import _resolve_ink

        if isinstance(answers, (str, bytes)):
            raise ValueError("Supply a sequence of answers.")
        if isinstance(answers, Mapping):
            if any(type(i) is not int or not 1 <= i <= len(self.fields) for i in answers):
                raise ValueError("Use field numbers from the worksheet preview.")
            values = [answers.get(i) for i in range(1, len(self.fields) + 1)]
        else:
            values = list(answers)
        if not self.fields or len(values) != len(self.fields):
            raise ValueError(
                f"Detected {len(self.fields)} fields. Check the numbered preview and supply one answer per field."
            )
        pen = Pen(
            style,
            seed,
            pen=pen,
            stroke_width=stroke_width,
            pen_config=pen_config,
            paper_surface=paper_surface,
        )
        color = _resolve_ink(ink) or BLUE
        layer = Image.new("RGBA", self.image.size)
        records = []
        for i, (rect, value) in enumerate(zip(self.fields, values), 1):
            if value is None:
                continue
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Supply nonempty answers or None to skip.")
            a, t, b, u = rect
            if any(
                a < right and b > left and t < bottom and u > top
                for left, top, right, bottom in self._exclude
            ):
                raise ValueError(f"Field {i} overlaps an exclusion.")
            w, h = b - a, u - t
            if min(w, h) < 16:
                raise ValueError(f"Field {i} is too small.")
            value = value.strip().replace("\r\n", "\n")
            if DISPLAY.fullmatch(value):
                blocks = draw_blocks(pen, value, table_width=w - 16)
                drawing, source = next(blocks)
                if next(blocks, None) is not None:
                    raise ValueError(f"Split the table in field {i} across more answer boxes.")
                drawing = drawing.crop(drawing.getbbox())
                scale = min(1.35, (w - 16) / drawing.width, (h - 16) / drawing.height)
                if scale < 0.44:
                    raise ValueError(f"Field {i} needs a larger box for this display.")
                size = 16 * scale
                width, height = round(drawing.width * scale), round(drawing.height * scale)
                patch = Image.new("RGBA", (w, h))
                patch.alpha_composite(
                    drawing.resize((width, height), Image.Resampling.LANCZOS),
                    ((w - width) // 2, (h - height) // 2),
                )
                entries = [((h + height) // 2, source)]
            elif value.startswith("$") and value.endswith("$"):
                c = pen.canvas(w, h)
                box = pen.math(value[1:-1])
                size = min(23, (w - 14) / box.width, (h - 10) / (box.bottom - box.top))
                if size < 5:
                    raise ValueError(f"Shorten answer {i}.")
                baseline = min(h - 5 - box.bottom * size, 12 - box.top * size)
                c.math(box, 8, baseline, size, color)
                entries = [(baseline, value)]
                patch = c.finish()
            else:
                patch, size, entries = _field_text(pen, value, color, w, h, i)
            area = np.asarray(patch.getchannel("A")) > 12
            existing = self._ink[t:u, a:b] | (np.asarray(layer.getchannel("A").crop(rect)) > 12)
            if np.any(existing & area) or np.any(existing[6:-6, 6:-6]):
                raise ValueError(f"Field {i} is occupied. Review the preview or skip with None.")
            # Never alter a detected stroke, even along antialiased glyph edges.
            alpha = np.array(patch.getchannel("A"))
            alpha[existing] = 0
            patch.putalpha(Image.fromarray(alpha))
            layer.alpha_composite(patch, (a, t))
            records.extend((a + 8, t + base, w - 16, size, s) for base, s in entries)
        return self._result(layer, records, pen)
