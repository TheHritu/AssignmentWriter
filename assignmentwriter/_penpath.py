"""Drawing primitives for hands whose pen paths can span several letters."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ._letterforms import PAIR_SPACE
from ._ruled import Glyph, RuledEngine
from .engine_neat import CURSIVE_GLYPHS as _symbols

UNIT = 30.0


def _steady_runs(points):
    """Remove stray bends from long strokes without flattening short loops.

    Work in the original pen coordinates, so the same decisions apply at every
    size. Only collapse a run that always travels forward inside a narrow band.
    """
    cleaned = []
    i = 0
    while i < len(points):
        origin = points[i]
        cleaned.append(origin)
        # A run can only start here if the next two segments point in roughly
        # the same direction. Never skip a reversal inside a bowl or a loop.
        end = i + 1
        for j in range(i + 2, len(points)):
            dx, dy = points[j][0] - origin[0], points[j][1] - origin[1]
            length = math.hypot(dx, dy)
            if length < 1e-9:
                break
            along = 0.0
            for x, y in points[i + 1 : j]:
                u, v = x - origin[0], y - origin[1]
                at = (u * dx + v * dy) / length
                if (
                    at <= along
                    or at >= length
                    or abs(u * dy - v * dx) > min(0.043, 0.084 * length) * length
                ):
                    break
                along = at
            else:
                if length >= 0.48:
                    end = j
                continue
            break
        i = end
    return cleaned


def _paths(spec):
    """Control points in 1/30 x-height, positive y up. A slash lifts the pen."""
    if not spec:
        return []
    return [
        _steady_runs([tuple(int(v) / UNIT for v in pt.split(",")) for pt in line.split()])
        for line in spec.split("/")
    ]


def letter(width, body, flags="", late=""):
    """Build one glyph from the body paths, joining flags and delayed pen marks."""
    return Glyph(
        strokes=_paths(body),
        advance=width / UNIT,
        connect_prev="<" in flags,
        connect_next=">" in flags,
        delayed=_paths(late),
        has_dot_strokes="." in flags,
    )


def glyphs(forms):
    """Add specialist symbols to the single-character forms used by formulae and scripts."""
    chars = _symbols.copy()
    chars.update({key: group[0] for key, group in forms.items() if len(key) == 1})
    return chars


@dataclass(frozen=True)
class Pressure:
    """Pressure variation, downstroke weight, taper and opacity of a hand."""

    base: float
    jitter: float
    down: float
    taper: float
    alpha: int
    gain: int


def _curve(p, step):
    """Cubic Hermite interpolation, with local tangents at sharp reversals."""
    delta = np.diff(p, axis=0)
    length = np.hypot(delta[:, 0], delta[:, 1])
    directions = delta / np.maximum(length[:, None], 1e-8)
    tangent = np.empty_like(p)
    tangent[0], tangent[-1] = delta[0], delta[-1]
    # A short terminal or a tight turn must not pull the entire preceding stem
    # sideways. Dampen the tangent at corners and bound it by both neighbours.
    cosine = np.sum(directions[:-1] * directions[1:], axis=1)
    bend = np.clip((cosine + 0.25) / 0.55, 0.0, 1.0)
    reach = np.minimum(length[:-1], length[1:]) * bend
    tangent[1:-1] = (directions[1:] + directions[:-1]) * (0.5 * reach[:, None])
    counts = np.maximum(2, np.ceil(length / step).astype(int))
    k = np.repeat(np.arange(len(length)), counts)
    t = ((np.arange(len(k)) - (np.cumsum(counts) - counts)[k]) / counts[k])[:, None]
    xy = (
        p[k]
        + delta[k] * t * t * (3 - 2 * t)
        + t * (1 - t) * ((1 - t) * tangent[k] - t * tangent[k + 1])
    )
    return np.concatenate((xy, p[-1:]))


def _paint(draw, points, color, width, ss, rng, tremor, opacity, pressure, *, contact=None):
    """Lay down round pen impressions. Downstrokes are heavier than returns."""
    p = np.asarray(points, dtype=float)
    if len(p) == 1:
        p = np.repeat(p, 2, axis=0)
    path = _curve(p, max(0.24, min(width * 0.15, 0.55)))
    dxy = np.diff(path, axis=0, prepend=path[:1])
    distance = np.hypot(dxy[:, 0], dxy[:, 1])
    s = np.cumsum(distance)
    # Slow pressure changes are independent of pen position. Use broad, smoothly
    # interpolated fluctuations instead of perturbing individual sample points.
    intervals = max(1, round(s[-1] / max(6.0, 6.0 * width)))
    phase = s * intervals / max(s[-1], 1e-9)
    index = np.minimum(phase.astype(int), intervals - 1)
    mix = phase - index
    mix *= mix * (3.0 - 2.0 * mix)

    def smooth_noise(sigma):
        """Interpolate between random samples along the length of this stroke."""
        a = rng.normal(0.0, sigma, intervals + 1)
        return a[index] + (a[index + 1] - a[index]) * mix

    load = pressure.base + smooth_noise(pressure.jitter)
    if tremor:
        path[:, 0] += smooth_noise(tremor)
        path[:, 1] += smooth_noise(tremor)
    if contact is not None:
        # These two hands work in page pixels. Capture the fitted curve before
        # supersampling so notebook warping and pen widths use the same units.
        capture, role, owners = contact
        capture.emit(path, color, width, opacity, role, owners=tuple(owners))
        return
    load += pressure.down * dxy[:, 1] / np.maximum(0.01, distance)
    load *= 1 - pressure.taper * np.exp(-np.minimum(s, s[-1] - s) / max(0.3, width))
    radius = np.maximum(0.36, (width * load * ss - 0.83) * 0.5)
    alpha = np.clip((pressure.alpha + pressure.gain * load) * opacity, 0, 255).astype(int)
    # Pillow includes both bounds of an ellipse. Centre coordinates are pixels.
    xy = path * ss
    bounds = np.concatenate((xy - radius[:, None], xy + radius[:, None]), axis=1)
    for box, a in zip(bounds.tolist(), alpha.tolist()):
        draw.ellipse(box, fill=(*color, a))


def _fit_between_lines(paths, baseline, height, pitch):
    """Keep tall strokes and loops clear of the rows above and below.

    Scale only the parts outside the letter body. Applying the same mapping
    to a whole word keeps dots, crossbars and connected strokes together.
    """
    low = min(y for path in paths for _, y in path)
    high = max(y for path in paths for _, y in path)
    top = baseline - 0.58 * pitch
    bottom = baseline + 0.30 * pitch
    if low >= top and high <= bottom:
        return paths
    shoulder = baseline - min(height, 0.40 * pitch)
    up = (shoulder - top) / (shoulder - low) if low < top else 1.0
    down = (bottom - baseline) / (high - baseline) if high > bottom else 1.0

    def fit(y):
        """Compress ascenders and descenders without moving the baseline."""
        if y < shoulder:
            return shoulder + (y - shoulder) * up
        if y > baseline:
            return baseline + (y - baseline) * down
        return y

    return [[(x, fit(y)) for x, y in path] for path in paths]


def _separate_stroke(xs, origin, height, advance, gaps, index):
    """Keep the nib clear of the next letter, even on a slanted exit."""
    if gaps[index]:
        limit = (advance - 0.055) * height
        extent = xs.max() - origin
        if extent > limit > 0:
            xs = origin + (xs - origin) * (limit / extent)
    if index and gaps[index - 1]:
        xs += max(0, origin + 0.045 * height - xs.min())
    return xs


class PenPathEngine(RuledEngine):
    """Keep complete pen gestures intact while sharing layout and markup with ruled hands."""

    default_theme = "stationery"
    label_forms = {}

    def __init__(self, options=None, **kwargs):
        """Set the default ink for this hand unless the caller chose a colour."""
        super().__init__(options, **kwargs)
        if self.opts.ink_color is None:
            self.opts.ink_color = self.default_ink

    def _special(self, word, style):
        """Use the standard layout for scripts, embedded figures and specialist symbols."""
        return bool(style and (style.sub or style.sup)) or any(c not in self.forms for c in word)

    def _units(self, groups, spread=1.0):
        """Measure gestures in x-heights, counting spaces between letters only."""
        spacing = self.opts.letter_spacing - 0.03 * self.pace
        widths = []
        for index, key in enumerate(groups):
            width = self.forms[key][0].advance
            if key.isalpha():
                width *= spread
            spaces = len(key) - 1 if index == len(groups) - 1 else len(key)
            widths.append(width + spacing * spaces)
        return widths

    def gap(self, left, right):
        """Bring punctuation closer to its word and tighten gaps at higher speeds."""
        narrow = right[:1] in (",", ".", "!", "?") or left.endswith(("'", '"'))
        return self.opts.word_spacing * (0.43 if narrow else 1.0) * (1 - 0.08 * self.pace)

    def _pen_lifts(self, groups):
        """Leave room between gestures that would otherwise read as m or d."""
        gaps = [0.0] * len(groups)
        if not self.opts.enable_pen_lifts:
            return gaps
        for i, (left, right) in enumerate(zip(groups, groups[1:])):
            pair = left[-1] + right[0]
            if pair in ("rn", "cl"):
                gaps[i] = PAIR_SPACE[pair]
        return gaps

    def _measure_word(self, word, scale_mult=1.0, style=None):
        """Return the width in pixels using the same letter groups as the drawing pass."""
        if self._special(word, style):
            return super()._measure_word(word, scale_mult, style)
        groups = self.groups(word)
        width = sum(self._units(groups)) + sum(self._pen_lifts(groups))
        return width * self.opts.x_height * scale_mult

    def _render_word(
        self,
        draw,
        hl_draw,
        word,
        start_x,
        baseline_y,
        ink_rgb,
        hl_rgb,
        style,
        rng,
        scale_mult=1.0,
        stroke_mult=1.0,
        line_phase=0.0,
        line_arc_amp=0.0,
        precise=False,
    ):
        """Draw a styled word on the current line and return its right edge in pixels.

        The parent handles line decorations, inline maths and script placement.
        Precise labels keep fixed letter forms and sit on the measured baseline.
        """
        if self._special(word, style):
            return super()._render_word(
                draw,
                hl_draw,
                word,
                start_x,
                baseline_y,
                ink_rgb,
                hl_rgb,
                style,
                rng,
                scale_mult,
                stroke_mult,
                line_phase,
                line_arc_amp,
                precise,
            )
        if not word:
            return start_x

        opts = self.opts
        supersample = max(1, min(3, opts.supersample))
        ink = style.color or ink_rgb
        x_height = opts.x_height * scale_mult
        capture = getattr(draw._image, "_aw_capture", None)
        if precise:
            stroke_mult = min(stroke_mult, scale_mult**0.5)
        pressure = opts.stroke_width * stroke_mult * (1.22 if style.bold else 1.0)
        tremor = (
            x_height * opts.tremor_amplitude * 0.63 if opts.enable_tremor and not precise else 0.0
        )
        variation = 0.0 if precise else 1 + self.pace * 0.24 + self._fatigue_effect * 0.22
        drift = variation if opts.enable_drift else 0.0
        groups = self.groups(word)
        gaps = self._pen_lifts(groups)
        advances = np.asarray(self._units(groups))
        body_width = float(advances.sum()) * x_height
        end = start_x + body_width + sum(gaps) * x_height
        if capture:
            capture.word(groups, start_x, baseline_y, end - start_x)
            contacts, delayed_contacts = [], []
        # Vary spacing inside a word without moving the next word or the right margin.
        if len(groups) > 1 and opts.enable_speed_variation and not precise:
            factors = rng.normal(1, self.spacing_jitter * variation, len(groups))
            advances *= np.clip(factors, 0.85, 1.15)
            advances *= (body_width / x_height) / advances.sum()

        angle = math.tan(math.radians(opts.slant_deg + (9 if style.italic else 0)))
        angle += rng.normal(0, self.slant_jitter * variation)
        slope = rng.normal(0, self.slope_jitter * drift)
        bounce = rng.normal(0, self.bounce * drift)
        height_factor = np.clip(rng.normal(1, self.height_jitter * variation), 0.84, 1.15)
        # The planner has already reserved extra rows for enlarged text.
        pitch = opts.line_spacing * max(1.0, style.size)
        tail_scale, top_scale = self._scales(pitch / x_height)
        baseline = baseline_y
        baseline_y += line_arc_amp * math.sin(line_phase + start_x / (x_height * 16))
        baseline_y += bounce * x_height

        x, offset = start_x, 0.0
        strokes, delayed_strokes = [], []
        previous = None
        for i, (key, advance) in enumerate(zip(groups, advances)):
            glyph = self.forms[key][0]
            if precise:
                glyph = self.label_forms.get(key, glyph)
            elif opts.enable_allographs:
                glyph = self._choose(groups, i, rng)
            lean, stretch = self._shape(key, angle, height_factor, variation, rng)
            width_factor = np.clip(
                (advance / glyph.advance) ** 0.67 * rng.normal(1, 0.027 * variation), 0.82, 1.18
            )
            offset = offset * self.persistence + rng.normal(0, self.drift * drift)
            for j, path in enumerate(glyph.strokes + glyph.delayed):
                delayed = j >= len(glyph.strokes)
                u, v = np.asarray(path, dtype=float).T
                v = np.where(
                    v < 0, v * tail_scale, np.minimum(v, 1) + np.maximum(0, v - 1) * top_scale
                )
                v, sloped = self._profile(key, v)
                xx = x + x_height * (u * width_factor + lean * sloped)
                if not delayed and (gaps[i] or (i and gaps[i - 1])):
                    xx = _separate_stroke(xx, x, x_height, advance, gaps, i)
                yy = baseline_y + x_height * (offset - v * stretch) + slope * (xx - start_x)
                if delayed:
                    xx += rng.normal(0, 0.037 * variation) * x_height
                    yy += rng.normal(0, 0.044 * variation) * x_height
                points = list(zip(xx.tolist(), yy.tolist()))
                if delayed:
                    delayed_strokes.append(points)
                    if capture:
                        role = "dot" if key in ("i", "j") else "crossbar"
                        delayed_contacts.append((capture, role, [capture.owners[i]]))
                elif (
                    j == 0
                    and previous
                    and not gaps[i - 1]
                    and previous.connect_next
                    and glyph.connect_prev
                    and math.dist(strokes[-1][-1], points[0]) < self.reach * x_height
                    and (precise or not opts.enable_pen_lifts or rng.random() < self.join_rate)
                ):
                    self._join(strokes[-1], points, x_height)
                    if capture:
                        contacts[-1][2].append(capture.owners[i])
                else:
                    strokes.append(points)
                    if capture:
                        role = "tap" if len(points) == 1 else "run"
                        contacts.append((capture, role, [capture.owners[i]]))
            previous = glyph
            x += (advance + gaps[i]) * x_height

        paths = strokes + delayed_strokes
        if not precise and paths:
            paths = _fit_between_lines(paths, baseline, x_height, pitch)
        width = pressure * rng.uniform(*self.weight_range)
        if capture:
            contacts.extend(delayed_contacts)
        for index, points in enumerate(paths):
            _paint(
                draw,
                points,
                ink,
                width * rng.uniform(0.90, 1.09),
                supersample,
                rng,
                tremor,
                1.0,
                self.pressure,
                contact=contacts[index] if capture else None,
            )
        if style.strike:
            self._strike_word(draw, word, start_x, end, baseline_y, x_height, ink, supersample, rng)
        return end
