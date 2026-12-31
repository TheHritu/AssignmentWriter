"""Reusable geometry for page photographs. Positions are fractions of the cropped sheet."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
from PIL import Image, ImageOps

from ._patterns import paper_pattern, pattern_edges
from ._perspective import find_page, page_frame, rectify


@dataclass(frozen=True)
class NotebookLayout:
    """Optional overrides for a photographed page's writing guides.

    Args:
        left: Left edge of the writing area as a fraction of page width.
        right: Right edge, measured from the same origin as left.
        first_line: Height fraction of the first rule. Supply with row_gap.
        row_gap: Distance between rules as a fraction of page height.
        bend: Curvature adjustment for manually specified lines.
        corners: Eight fractions in x, y order, clockwise from the top left.
        auto_crop: Look for page edges and a fold between two ruled leaves.
        spread: Force a split into left and right sheets at split_at.
        split_at: Horizontal fraction where the pages meet with spread=True.
        start_row: Zero-based index of the first rule to write on.
    """

    left: Optional[float] = None
    right: Optional[float] = None
    first_line: Optional[float] = None
    row_gap: Optional[float] = None
    bend: float = 0.0
    corners: Optional[Tuple[float, ...]] = None
    auto_crop: bool = True
    spread: bool = False
    split_at: float = 0.5
    start_row: int = 3

    def __post_init__(self):
        """Validate row positions and guide fractions, then freeze the corner values."""
        if type(self.start_row) is not int or self.start_row < 0:
            raise ValueError("start_row must be a non-negative integer.")
        if type(self.spread) is not bool or type(self.auto_crop) is not bool:
            raise ValueError("spread and auto_crop must be booleans.")
        for name in ("left", "right", "first_line", "row_gap", "split_at"):
            v = getattr(self, name)
            if v is not None and (type(v) not in (int, float) or not 0 <= v <= 1):
                raise ValueError(f"{name} must be a fraction from 0 to 1.")
        if (
            type(self.split_at) not in (int, float)
            or type(self.bend) not in (int, float)
            or not 0.25 <= self.split_at <= 0.75
            or not -0.1 <= self.bend <= 0.1
        ):
            raise ValueError("Use a split from .25 to .75 and a bend from -.1 to .1.")
        if (self.first_line is None) != (self.row_gap is None):
            raise ValueError("Set both first_line and row_gap to supply manual ruling.")
        if self.row_gap is not None and not 0.008 <= self.row_gap <= 0.3:
            raise ValueError("row_gap must be between .008 and .3 of the page height.")
        if self.corners is not None:
            if (
                not isinstance(self.corners, (tuple, list))
                or len(self.corners) != 8
                or not all(type(p) in (int, float) and 0 <= p <= 1 for p in self.corners)
            ):
                raise ValueError("Use eight corner fractions in TL, TR, BR, BL order.")
            object.__setattr__(self, "corners", tuple(self.corners))

    def save(self, path, *, overwrite=True):
        """Save the layout as JSON and return its path.

        Set overwrite=False to refuse an existing destination.
        """
        from ._output import OutputBatch

        target = Path(path)
        with OutputBatch(overwrite=overwrite) as batch:
            self._write(batch.stage(target))
        return target

    def _write(self, path):
        """Write the current guide settings as UTF-8 JSON at path."""
        path.write_text(json.dumps(asdict(self), indent=2) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path):
        """Return a validated NotebookLayout read from the JSON file at path."""
        try:
            return cls(**json.loads(Path(path).read_text("utf-8-sig")))
        except (TypeError, ValueError, RecursionError) as exc:
            raise ValueError(f"Invalid notebook layout: {exc}") from exc


def layout_for(layout, start_row):
    """Return a resolved layout, overriding start_row only when supplied."""
    from dataclasses import replace

    if layout is None:
        layout = NotebookLayout()
    elif not isinstance(layout, NotebookLayout):
        layout = NotebookLayout.load(layout)
    return layout if start_row is None else replace(layout, start_row=start_row)


def _ruling_strength(gray):
    """Count regularly spaced dark strokes across several strips of a page."""
    from .photo_compositor import _rule_peaks

    h, w = gray.shape
    counts = []
    for x in np.linspace(0.16 * w, 0.84 * w, 7).astype(int):
        strip = gray[h // 16 : -h // 16, x - 5 : x + 6].mean(axis=1)
        gaps = np.diff(_rule_peaks(strip, 3.0, min(14, max(6, h // 60))))
        if len(gaps) < 4:
            counts.append(0)
            continue
        # A mode survives an occasional extra stroke between two lines.
        votes = abs(gaps[:, None] - gaps) < np.maximum(1.8, 0.12 * gaps)
        counts.append(int(votes.sum(axis=0).max()))
    return float(np.median(counts))


def _landscape(image):
    """Return a quarter turn or a spine fraction for a landscape photograph."""
    if image.width < image.height or image.height < 120:
        return None, None
    small = image.convert("L")
    small.thumbnail((1400, 1400))
    gray = np.asarray(small, dtype=np.float32)
    h, w = gray.shape
    horizontal = _ruling_strength(gray)
    vertical = _ruling_strength(gray.T)
    # A vertical strip can pass between dots and miss an entire axis.
    if vertical >= 5 and horizontal < 5 and vertical > 1.6 * horizontal and not paper_pattern(gray):
        # A long margin runs across the top or bottom of the sideways photo.
        # Put it on the left. Without a margin keep the usual camera rotation.
        profile = np.median(gray[:, w // 6 : -w // 6], axis=1)
        r = max(3, round(h * 0.012))
        depth = np.minimum(profile[: -2 * r], profile[2 * r :]) - profile[r:-r]
        band = h // 3
        if depth[-band:].max() > max(10, 1.5 * depth[:band].max()):
            return Image.Transpose.ROTATE_270, None
        return Image.Transpose.ROTATE_90, None

    # Measure the shadow on both sides of the centre. A fold may be faint,
    # narrow or interrupted by rings. A single printed stroke is too thin
    # to shade a whole band, even if that stroke is much darker than paper.
    body = gray[h // 6 : -h // 6]
    tone = np.median(body, axis=0)
    xs = np.arange(round(0.36 * w), round(0.64 * w))
    reach = round(0.08 * w)
    depth = np.minimum(tone[xs - reach], tone[xs + reach]) - tone[xs]
    span = max(5, round(w * 0.009) | 1)
    score = np.convolve(np.clip(depth, 0, 64), np.ones(span) / span, mode="valid")
    midpoints = xs[span // 2 : -(span // 2)]
    # Reject a narrow printed divider. A binding shades adjacent paper
    # or interrupts the ruling on both sides of the seam.
    breadth = np.convolve((depth > 4).astype(float), np.ones(span), mode="valid")
    score[breadth < 0.68 * span] = 0
    if score.max() < 12:
        # A white gutter may be visible only as a break in a square grid.
        if vertical >= 6 and horizontal >= 6:
            from ._patterns import _strips

            gaps = []
            for _, peaks in _strips(gray.T):
                if len(peaks) < 12:
                    continue
                mid = (peaks[1:] + peaks[:-1]) / 2
                distances = np.diff(peaks)
                missing = (distances > 1.4 * np.median(distances)) & (abs(mid - w / 2) < 0.06 * w)
                if missing.sum() == 1:
                    gaps.append(mid[missing][0])
            if len(gaps) >= 2 and np.ptp(gaps) < w * 0.02:
                return None, float(np.median(gaps) / w)
        return None, None
    candidates = midpoints[score >= 0.80 * score.max()]
    ridge = candidates[abs(candidates - midpoints[score.argmax()]) < w * 0.12]
    split = round(float(np.median(ridge)))
    # Locate the actual crease inside a broad, uneven shadow.
    near = np.arange(max(xs[0], split - reach), min(xs[-1], split + reach))
    if tone[split] - tone[near].min() > 12:
        split = int(near[tone[near].argmin()])
    for leaf in (gray[:, :split], gray[:, split:]):
        if max(_ruling_strength(leaf), _ruling_strength(leaf.T)) < 4:
            if paper_pattern(leaf) is None:
                return None, None
    return None, split / w


def sources(photos, layout):
    """Return (path, side) pairs for photos in the reading order set by layout."""
    paths = [photos] if isinstance(photos, (str, Path)) else list(photos)
    if not paths:
        raise ValueError("Choose one or more notebook photos.")
    result = []
    automatic = (
        layout.auto_crop
        and not layout.bend
        and all(v is None for v in (layout.corners, layout.left, layout.right, layout.first_line))
    )
    for path in paths:
        if layout.spread:
            result.extend([(path, "left"), (path, "right")])
            continue
        split = None
        if automatic:
            with Image.open(path) as raw:
                upright = ImageOps.exif_transpose(raw)
                if upright.width >= 0.8 * upright.height:
                    frame, corners, _ = page_frame(upright.convert("RGB"))
                    _, split = _landscape(frame)
        if split is None:
            result.append((path, None))
        else:
            result.extend((path, (side, split, corners)) for side in ("left", "right"))
    return result


def _image(path, side, layout, scale_2x):
    """Return the corrected image, its scale and any repeating print.

    Use layout for cropping, side to select half a spread and scale_2x to
    increase resolution when needed.
    """
    with Image.open(path) as original:
        raw = ImageOps.exif_transpose(original).convert("RGB")
    if min(raw.size) < 120:
        raise ValueError("Use a larger photograph of the page.")
    split_at = layout.split_at
    if isinstance(side, tuple):
        # Reuse the same frame that was used to measure the fold.
        side, split_at, corners = side
        if corners is not None:
            raw = rectify(raw, np.asarray(corners) * raw.size)
    elif layout.corners is not None:
        raw = rectify(raw, np.array(layout.corners).reshape(4, 2) * raw.size)
    elif layout.auto_crop:
        points = find_page(raw)
        if points is not None:
            raw = rectify(raw, points)
    if side:
        split = round(raw.width * split_at)
        left, right = (0, split) if side == "left" else (split, raw.width)
        raw = raw.crop((left, 0, right, raw.height))
    elif raw.width > raw.height and layout.corners is None:
        turn, _ = _landscape(raw)
        if turn is not None or layout.first_line is not None:
            raw = raw.transpose(turn or Image.Transpose.ROTATE_90)
    if min(raw.size) < 120:
        raise ValueError("Page crop too small. Check the split and corners.")
    longest = max(raw.size)
    scale = 2048 / longest if longest > 2048 else (2.0 if scale_2x and longest <= 1024 else 1.0)
    pattern = None
    if layout.first_line is None and scale == 2:
        pattern = paper_pattern(np.asarray(raw.convert("L"), dtype=np.float32))
        if pattern:
            pattern.curves = [c * [0.5, 1, 2] for c in pattern.curves]
            pattern.columns *= 2
            pattern.pitch *= 2
    if scale != 1:
        raw = raw.resize(tuple(round(v * scale) for v in raw.size), Image.Resampling.LANCZOS)
    return raw, scale, pattern


def _analyse(gray, curves, gap, layout, limits):
    """Sample the ruling to estimate row confidence, ink blending and baseline levels."""
    from .photo_compositor import _eval_poly

    h, w = gray.shape
    left, right = np.asarray(limits).T
    start, end = max(0, left.max()), min(w - 1, right.min())
    inset = 0.04 * (end - start)
    xs = np.linspace(start + inset, end - inset, 13).clip(0, w - 1).astype(int)
    ys = np.rint([_eval_poly(c, xs) for c in curves]).astype(int)
    radius = max(3, min(9, round(0.19 * gap)))
    offsets = np.arange(-radius, radius + 1)
    probes = gray[np.clip(ys[:, :, None] + offsets, 0, h - 1), xs[None, :, None]]
    # Compare the core with both flanks. One-sided changes in brightness
    # (e.g. a desk shadow) should not be treated as thick printed ruling.
    above = np.median(probes[:, :, : max(2, radius // 2)], axis=2)
    below = np.median(probes[:, :, -max(2, radius // 2) :], axis=2)
    white = np.minimum(above, below)
    depth = white[..., None] - probes
    peak = depth.max(axis=2)
    near = np.abs(offsets[depth.argmax(axis=2)]) <= max(2, 0.09 * gap)
    good = (peak >= 6) & near & (np.abs(above - below) < 0.14 * white)
    confidence = good.mean(axis=1)
    if layout.first_line is not None:
        confidence[:] = 1.0
    area = np.maximum(depth, 0).sum(axis=2) / np.maximum(peak, 1)
    blur = np.clip((area - 1.2) * 0.32, 0.0, 1.0)
    # The compositor already multiplies ink by the local paper luminance.
    # Measure relative contrast to avoid compensating twice in shadows.
    density = np.clip(0.86 + 0.45 * peak / np.maximum(white, 1.0), 0.86, 1.0)
    maps = []
    for values, fallback in ((blur, 0.37), (density, 0.94)):
        # Interpolate at the actual probe positions. Assigning the central
        # strip's data to the whole page would displace a change in focus.
        field = np.empty((len(curves), w), dtype="float32")
        for i, row in enumerate(values):
            valid = good[i]
            if valid.sum() < 3:
                nearby = slice(max(0, i - 2), i + 3)
                local = values[nearby][good[nearby]]
                field[i] = np.median(local) if local.size else fallback
            else:
                field[i] = np.interp(np.arange(w), xs[valid], row[valid])
        maps.append(Image.fromarray(field))
    return confidence, maps, ys[:, len(xs) // 2]


# A sustained edge shadow is a safer boundary than the last bright pixel.
def _shadow_edge(profile, centre, side):
    """Return the first usable column after the dark border in a brightness profile."""
    w = len(profile)
    n = max(4, round(0.017 * w))
    # Compare the border to nearby paper as well as the centre.
    # A flat shadow spanning the whole edge isn't a binding.
    local = np.median(profile[round(0.17 * w) : round(0.24 * w)])
    dark = profile[: round(0.17 * w)] < min(
        centre * (0.93 if side else 0.86), max(0.66 * centre, 0.95 * local)
    )
    runs = np.flatnonzero(np.convolve(dark.astype(int), np.ones(n), mode="valid") >= 0.8 * n)
    border = int(runs[-1] + n) if len(runs) else 0
    if border:
        # A gradual lighting change can cover half the sheet.
        # Look for a local step before treating it as a hard edge.
        steps = profile[n : border + n] - profile[:border]
        edges = np.flatnonzero(steps > 0.075 * centre)
        border = int(edges[-1] + n) if len(edges) else 0
    # A fold may be much lighter than the outer edge. Look for the
    # shadow valley between two bright leaves, even in a one-page crop.
    smooth = np.convolve(profile[: round(0.20 * w)], np.ones(n) / n, mode="valid")
    reach = round(0.052 * w)
    if len(smooth) > 2 * reach:
        inner = smooth[reach:-reach]
        valley = (inner < 0.94 * centre) & (inner + 0.043 * centre < smooth[: -2 * reach])
        valley &= inner + 0.022 * centre < smooth[2 * reach :]
        if valley.any():
            border = max(border, int(np.flatnonzero(valley)[-1] + reach + n))
    return border


def _shadow_limits(gray, levels, gap, side):
    """Measure dark edges and folds near each row, allowing for the binding side."""
    h, w = gray.shape
    limits = []
    for y in levels:
        y = int(np.clip(y, 0, h - 1))
        r = max(2, round(gap * 0.38))
        band = gray[max(0, y - r) : min(h, y + r + 1)]
        tone = np.median(band, axis=0)
        centre = np.median(tone[round(0.35 * w) : round(0.72 * w)])

        left = max(
            0.038 * w if side == "right" else 0.0, _shadow_edge(tone, centre, side) + 0.016 * w
        )
        right = w - max(
            0.044 * w if side == "left" else 0.0, _shadow_edge(tone[::-1], centre, side) + 0.016 * w
        )
        limits.append((left, right))
    # Stabilise the fold using neighbouring rows. Retain local restrictions
    # but never let a weak strip alone extend a line across a persistent fold.
    raw = np.asarray(limits)
    for i, (left, right) in enumerate(limits):
        a, b = np.median(raw[max(0, i - 2) : i + 3], axis=0)
        limits[i] = max(left, a - 0.006 * w), min(right, b + 0.006 * w)
    return limits


def _edge_samples(pixels, curves, xs):
    """Sample nine points between each pair of rules at the columns in xs."""
    from .photo_compositor import _eval_poly

    rows = np.array([_eval_poly(c, xs) for c in curves])
    fractions = np.linspace(0.23, 0.77, 9)[:, None]
    ys = rows[:-1, None, :] + fractions * np.diff(rows, axis=0)[:, None, :]
    samples = pixels[np.rint(ys).astype(int).clip(0, len(pixels) - 1), xs]
    return samples.astype(np.float32), rows


def _printed_edge(samples, gap, binding, *, outer=None):
    """Return the margin's x at each rule and its support, or None if unclear.

    Each row of samples covers the paper between two rules, starting at the
    outside edge. Look for a stroke with lighter paper on both sides. A narrow
    shadow or a ring can give a strong response, but only for part of the page.
    """
    count, _, width, _ = samples.shape
    # Three short strips per gap preserve slant while suppressing speckles.
    strips = np.median(samples.reshape(count * 3, 3, width, 3), axis=1)
    red, green, blue = strips.transpose(2, 0, 1)
    tone = np.minimum(green, (red + green + blue) / 3)
    radius = max(4, round(0.13 * gap))
    if width <= 2 * radius:
        return None
    # A second distance keeps one stroke of a double rule from masking the other.
    centre = tone[:, radius:-radius]
    contrast = np.zeros_like(centre)
    for distance in (radius, radius // 2):
        start = radius - distance
        left = tone[:, start : start + centre.shape[1]]
        right = tone[:, radius + distance : radius + distance + centre.shape[1]]
        contrast = np.maximum(contrast, np.minimum(left, right) - centre)
    # Stacked sheets often form a wider band than a printed line. A small
    # penalty keeps a narrow margin preferable to a broad shallow shadow.
    distance = round(0.35 * gap)
    if distance > radius and width > 2 * distance:
        trim = distance - radius
        band = np.minimum(tone[:, : -2 * distance], tone[:, 2 * distance :])
        wide = band - tone[:, distance:-distance] - 2
        contrast[:, trim:-trim] = np.maximum(contrast[:, trim:-trim], wide)
    strength = np.clip(contrast - 1.5, 0, 9)
    # Prefer a red writing margin to a grey frame around the entire page.
    tint = (red - green)[:, radius:-radius]
    strength *= np.where(tint > np.median(tint) + 8, 1.25, 1.0)
    strength[:, : max(0, binding - radius)] = 0
    if outer is not None:
        # Search parallel to the first trace. A fixed cut at the deepest
        # point of a sloping edge would hide part of the inner margin.
        dx = np.arange(strength.shape[1]) - outer[:, None]
        strength[(dx < 0.35 * gap) | (dx > 1.75 * gap)] = 0
        strength *= np.clip(dx / gap, 0.65, 1.15)
    if (strength.max(axis=1) >= 1.5).mean() < 0.65:
        return None

    # Find one continuous stroke. Limit movement between strips, and cap
    # the score so a few black holes cannot outweigh a pale printed line.
    step = max(1, round(0.08 * gap))
    offsets = np.arange(-step, step + 1)
    penalty = 0.38 * np.abs(offsets)
    scores = strength[0]
    previous = []
    for row in strength[1:]:
        padded = np.pad(scores, step, constant_values=-np.inf)
        paths = np.lib.stride_tricks.sliding_window_view(padded, len(offsets)) - penalty
        previous.append(paths.argmax(axis=1) - step)
        scores = row + paths.max(axis=1)
    path = np.empty(len(strips), dtype=int)
    path[-1] = scores.argmax()
    for i in range(len(previous) - 1, -1, -1):
        path[i] = path[i + 1] + previous[i][path[i + 1]]

    good = strength[np.arange(len(path)), path] >= 1.5
    if good.mean() < 0.65:
        return None
    # The reverse side of a spiral page can show through next to the
    # punched edge. Require more than faint, colourless bleed-through there.
    peak = np.median(contrast[np.arange(len(path)), path])
    if (
        binding > gap
        and peak < 6
        and np.median(path) > binding + 1.5 * gap
        and np.median(tint[np.arange(len(path)), path]) < np.median(tint) + 4
    ):
        return None
    # Use the inner stroke of a double rule, even if the outer stroke is darker.
    nearby = path[:, None] + np.arange(round(0.25 * gap) + 1)
    nearby = np.minimum(nearby, contrast.shape[1] - 1)
    dark = np.take_along_axis(contrast, nearby, axis=1) >= 6
    inside = np.where(dark, nearby, path[:, None]).max(axis=1)
    centres = np.median(inside.reshape(count, 3), axis=1) + radius
    if count > 2:
        centres[1:-1] = np.median(np.lib.stride_tricks.sliding_window_view(centres, 3), axis=1)
    positions = np.interp(np.arange(count + 1), np.arange(count) + 0.5, centres)
    # A crease or a stack of page edges can be darker than the actual
    # margin. Look just inside it for a second continuous printed line.
    if outer is None:
        stop = int(path.max() + 1.8 * gap) + 2 * radius
        inner = _printed_edge(samples[:, :, :stop], gap, binding, outer=path)
        if inner is not None and inner[1] >= 0.8:
            return inner
    return positions, float(good.mean())


def _side_limits(pixels, curves, xs, gap, shadow, padding):
    """Return the inset per rule, allowing for a binding, fold or shortened ruling."""
    samples, rows = _edge_samples(pixels, curves, xs)
    height, width = pixels.shape[:2]
    # Rings interrupt the paper repeatedly, but seldom at the same height
    # as a rule. Ignore the brightest and darkest sample in each gap.
    ordered = np.sort(samples[..., 1], axis=1)
    irregular = (ordered[:, -2] - ordered[:, 1] > 16).mean(axis=0) > 0.32
    span = max(3, round(gap * 0.08))
    dense = np.flatnonzero(np.convolve(irregular, np.ones(span), mode="valid") >= 0.8 * span)
    binding = int(dense[-1] + span) if len(dense) else 0
    printed = _printed_edge(samples, gap, max(binding, round(0.015 * width)))
    # A dark cover at the outside can hide a faint Cornell divider.
    # Search inside that cover for a stronger continuous stroke.
    if binding < 0.08 * width and (printed is None or np.median(printed[0]) < 0.10 * width):
        inner = _printed_edge(samples, gap, round(0.11 * width))
        if inner is not None and inner[1] > 0.85 and np.median(inner[0]) > 0.2 * width:
            printed = inner
    if printed is not None:
        return np.maximum(printed[0], binding) + padding

    # An unframed sheet may still have lines that stop short of the paper edge.
    # Require several neighbouring columns to agree across most of the sheet.
    radius = max(2, round(0.34 * gap))
    ys = np.rint(rows[:-1]).astype(int)
    contrast = np.zeros_like(ordered[:, 4])
    flank = max(2, round(0.12 * gap))
    for offset in range(-radius, radius + 1):
        y = (ys + offset).clip(flank, height - 1 - flank)
        sides = np.minimum(pixels[y - flank, xs, 1], pixels[y + flank, xs, 1])
        contrast = np.maximum(contrast, sides.astype(float) - pixels[y, xs, 1])
    supported = (contrast >= 5).mean(axis=0) >= 0.55
    runs = np.flatnonzero(np.convolve(supported, np.ones(span), mode="valid") >= 0.8 * span)
    start = max(binding, int(runs[0])) if len(runs) else binding
    # On an unframed page leave a small, consistent inset even where a
    # shadow fades out halfway down the sheet.
    return np.maximum(shadow, max(0.035 * width, start) + padding)


def _writing_limits(pixels, curves, gap, limits, layout, padding):
    """Return per-row writing bounds in pixels, honouring explicit layout edges."""
    width = pixels.shape[1]
    xs = np.arange(round(width * 0.43))
    left, right = np.asarray(limits).T
    inset = max(3, 0.28 * gap)
    if layout.left is None:
        pad = inset if padding is None else padding
        left = _side_limits(pixels, curves, xs, gap, left, pad)
    else:
        left = np.full(len(curves), layout.left * width)
    if layout.right is None:
        right = (
            width - 1 - _side_limits(pixels, curves, width - 1 - xs, gap, width - 1 - right, inset)
        )
    else:
        right = np.full(len(curves), layout.right * width)
    return list(zip(left, right))


def _constrain_curves(curves, limits, height, gap):
    """Trim unsupported ends of strongly bowed rules to their shared safe span."""
    from .photo_compositor import _eval_poly

    adjusted = list(limits)
    for i, (a, b) in enumerate(limits):
        if b - a < 48:
            continue
        xs = np.linspace(a, b, 81)
        row = _eval_poly(curves[i], xs)
        safe = (row > 0.75 * gap) & (row < height - 0.22 * gap)
        if i:
            safe &= row - _eval_poly(curves[i - 1], xs) > 0.42 * gap
        if i + 1 < len(curves):
            safe &= _eval_poly(curves[i + 1], xs) - row > 0.42 * gap
        if safe.all() or not safe[40]:
            continue
        # Only narrow a row at the ends. An ambiguous centre should still
        # fail validation so the user can supply a better crop.
        first = np.flatnonzero(~safe[:40])
        last = np.flatnonzero(~safe[41:])
        safe_left = xs[first[-1] + 1] if len(first) else a
        safe_right = xs[40 + last[0]] if len(last) else b
        if safe_right - safe_left >= 0.5 * (b - a):
            adjusted[i] = safe_left, safe_right
    return adjusted


@dataclass
class Sheet:
    """A prepared photo with measured writing rows, safe edges and local image properties."""

    pixels: np.ndarray
    curves: list
    scale: float
    start: int
    gap: float
    confidence: np.ndarray
    limits: list
    maps: list
    levels: np.ndarray

    def end(self, index):
        """Return the rightmost writable x coordinate for the row at index."""
        return self.limits[index][1]

    def blend_map(self, channel, y, stop):
        """Return blur or density channel values for rows from y up to, excluding, stop."""
        a = np.asarray(self.maps[channel])
        indices = np.interp(np.arange(y, stop), self.levels, np.arange(len(a)))
        low = indices.astype(int)
        fraction = (indices - low).astype("float32")[:, None]
        return (a[low] * (1 - fraction) + a[np.minimum(low + 1, len(a) - 1)] * fraction)[:, :, None]

    @property
    def capacity(self):
        """Return the number of rows available after the starting offset and bottom guard."""
        return len(self.curves) - 1 - self.start

    def left(self, index):
        """Return the safe left edge at row index, accounting for margin slope."""
        return self.limits[index][0]

    @property
    def width(self):
        """Return the narrowest usable row width in pixels across the writing area."""
        return min(self.end(i) - self.left(i) for i in range(self.start, len(self.curves) - 1))


def prepare(path, side, layout, enhance=False, scale_2x=True, margin_pad_1x=None):
    """Return a Sheet ready for guides or writing.

    Load path and select the requested side of a spread. Use layout for the
    crop and rule positions, enhance for contrast correction and scale_2x
    for higher resolution on smaller inputs. Set margin_pad_1x to override
    the automatic left padding in original photo pixels.
    """
    from . import photo_compositor as pc

    img, scale, pattern = _image(path, side, layout, scale_2x)
    w, h = img.size
    gray = np.asarray(img.convert("L"), dtype=np.float32)
    if layout.first_line is None:
        if scale != 2:
            pattern = paper_pattern(gray)
        curves = pattern.curves if pattern else pc._detect_line_grid(img)
    else:
        curves = [
            np.array([0.0, 0.0, v * h]) for v in np.arange(layout.first_line, 0.985, layout.row_gap)
        ]
    if layout.bend:
        # A positive value bows the centre down while keeping the ends fixed.
        amount = 4 * h * layout.bend
        curves = [c + [-amount / (w * w), amount / w, 0.0] for c in curves]
    if len(curves) < 2:
        raise ValueError("Need at least two rows. Try first_line and row_gap.")
    pc._row_capacity(curves, layout.start_row)
    ys = np.array([pc._eval_poly(c, w * 0.5) for c in curves])
    gap = float(np.median(np.diff(ys)))
    if gap < 6:
        raise ValueError("The ruled rows are too close. Check the photo or row_gap.")
    if layout.first_line is None and not layout.bend and not pattern:
        curves = pc._below_flap(gray, curves, gap)
        ys = ys[-len(curves) :]
        pc._row_capacity(curves, layout.start_row)
    pixels = np.asarray(img)
    limits = _shadow_limits(gray, np.rint(ys), gap, side[0] if isinstance(side, tuple) else side)
    padding = None if margin_pad_1x is None else margin_pad_1x * scale
    if pattern:
        if len(pattern.columns):
            left = np.full(len(ys), pattern.columns[0])
            right = np.full(len(ys), pattern.columns[-1])
        else:
            left, right = pattern_edges(pixels, pattern)
        inset = 0.25 * gap
        pad = inset if padding is None else padding
        limits = [
            (
                layout.left * w if layout.left is not None else max(a, edge_left + pad),
                layout.right * w if layout.right is not None else min(b, edge_right - inset),
            )
            for (a, b), edge_left, edge_right in zip(limits, left, right)
        ]
    else:
        limits = _writing_limits(pixels, curves, gap, limits, layout, padding)
    if layout.first_line is None and not layout.bend and (not pattern or pattern.name == "grid"):
        curves = pc._refine_rules(gray, curves, gap, limits)
        if layout.left is None and layout.right is None:
            limits = _constrain_curves(curves, limits, h, gap)
    confidence, maps, levels = _analyse(gray, curves, gap, layout, limits)
    if enhance:
        pixels = pc._enhance_photo(pixels)
    page = Sheet(
        pixels,
        curves,
        scale,
        layout.start_row,
        gap,
        confidence,
        limits,
        maps,
        levels,
    )
    if page.width < max(48, 0.16 * w):
        raise ValueError("The margins leave too little width. Adjust left and right.")
    for i in range(page.start, len(curves) - 1):
        left, right = limits[i]
        y = pc._eval_poly(curves[i], np.linspace(left, right, 25))
        # The polynomial beyond a fold is an extrapolation. Compare only
        # the columns that are writable on both neighbouring lines.
        a, b = limits[i + 1]
        xs = np.linspace(max(left, a), min(right, b), 25)
        distance = pc._eval_poly(curves[i + 1], xs) - pc._eval_poly(curves[i], xs)
        if y.min() < 0 or y.max() >= h or (distance < gap * 0.24).any():
            raise ValueError(
                "Ruling crosses or leaves the page. Try a smaller bend or manual spacing."
            )
    return page
