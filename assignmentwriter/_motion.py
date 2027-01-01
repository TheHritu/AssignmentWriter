"""Pen and pace control for the stroke renderer."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PIL import Image

PENS = {
    "ballpoint": (1.0, 1.0),
    "gel": (1.14, 1.1),
    "fountain": (1.07, 1.05),
    "pencil": (0.94, 0.83),
}
SPEEDS = {"careful": -0.95, "normal": 0.0, "rushed": 1.0}


@dataclass(frozen=True)
class Rhythm:
    """Relative movement, pen lifts and proportions of a writing hand."""

    swing: float = 1.0
    spacing: float = 0.035
    lift_rate: float = 1.0
    body: float = 1.0
    extension: float = 1.0
    weight: float = 1.0


RHYTHMS = {
    "ruled": Rhythm(),
    "cursive": Rhythm(swing=1.08, spacing=0.032, lift_rate=0.70, extension=0.91, weight=0.95),
    "neat": Rhythm(swing=0.76, spacing=0.025, lift_rate=1.12, body=1.03, extension=0.95),
    "letter": Rhythm(
        swing=1.12, spacing=0.041, lift_rate=1.25, body=1.13, extension=0.88, weight=0.90
    ),
    "css": Rhythm(swing=0.91, spacing=0.054, extension=0.94),
    "essay": Rhythm(swing=1.16, spacing=0.046, lift_rate=1.08, body=1.04, extension=0.90),
}


def bend_stem(points, rng):
    """Return points bowed slightly by rng between fixed endpoints."""
    result = [points[0]]
    for (x, y), (u, v) in zip(points, points[1:]):
        dx, dy = u - x, v - y
        if math.hypot(dx, dy) > 0.65:
            t = rng.uniform(0.38, 0.62)
            bend = rng.normal(0.0, 0.027)
            result.append((x + t * dx - bend * dy, y + t * dy + bend * dx))
        result.append((u, v))
    return result


def validate_hand(
    pen,
    speed,
    fatigue,
    *,
    starting_fatigue=0.0,
    fatigue_rate=1.0,
    min_spacing=None,
    max_spacing=None,
    randomize_space=False,
):
    """Check pen settings before a document is measured or a photograph is opened."""
    if pen not in PENS or speed not in SPEEDS:
        raise ValueError(f"Choose a pen from {list(PENS)} and a speed from {list(SPEEDS)}.")
    for name, value in (("fatigue", fatigue), ("starting_fatigue", starting_fatigue)):
        if type(value) not in (int, float) or not 0 <= value <= 1:
            raise ValueError(f"{name} must be in the range 0 to 1.")
    if (
        type(fatigue_rate) not in (int, float)
        or not math.isfinite(fatigue_rate)
        or fatigue_rate < 0
    ):
        raise ValueError("fatigue_rate must be finite and non-negative.")
    if not isinstance(randomize_space, bool):
        raise ValueError("randomize_space must be a boolean.")
    for name, value in (("min_spacing", min_spacing), ("max_spacing", max_spacing)):
        if value is None:
            continue
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError(f"{name} must be finite and non-negative.")
    if min_spacing is not None and max_spacing is not None and min_spacing > max_spacing:
        raise ValueError("min_spacing cannot exceed max_spacing.")


def fatigue_at(options, row, capacity):
    """Return fatigue at this row, counting from the first usable row on each sheet."""
    change = options.fatigue * row / capacity
    return min(1.0, options.starting_fatigue + change * options.fatigue_rate)


def texture(image, pen, rng):
    """Add grain to inked pixels of image in place, using the selected pen and rng."""
    if pen == "gel":
        return
    alpha = image.getchannel("A")
    bounds = alpha.getbbox()
    if not bounds:
        return
    pixels = np.array(alpha.crop(bounds))
    active = pixels > 0
    amount = {"pencil": 0.26, "ballpoint": 0.075, "fountain": 0.04}[pen]
    pressure = rng.normal(PENS[pen][1], amount, active.sum())
    pixels[active] = np.clip(pixels[active] * pressure, 0, 255)
    alpha.paste(Image.fromarray(pixels), bounds)
    image.putalpha(alpha)


def contextual_shape(points, ch, word, index, speed, rng):
    """Return points for ch at index in word, varying joins with speed and rng."""
    after = word[index + 1 : index + 2]
    before = word[index - 1 : index] if index else ""
    if not ch.islower() or len(points) < 3:
        return list(points)
    widen = float(rng.normal(0, 0.035))
    if after and after in "iult":
        widen -= 0.025
    if before == ch:
        widen += 0.046
    lean = float(rng.uniform(-0.065, 0.055))
    reach = (0.07 if after and after in "eoh" else -0.024) + 0.018 * speed
    tall = float(rng.normal(-0.025 * speed, 0.052))
    result = []
    for i, (x, y) in enumerate(points):
        u = i / (len(points) - 1)
        result.append(
            (
                x * (1 + widen) + lean * max(-1.35, y * (1 - y)) + reach * u**5,
                y + (max(y - 1.0, 0.0) + min(y, 0.0)) * tall,
            )
        )
    return result


class Movement:
    """Correlated changes at the scales of a page, a line and a pen run."""

    def __init__(self):
        """Start with neutral page pressure, lean and movement."""
        self.forms = {}
        self.size = 0.0
        self.lean = self.pressure = self.pace = self.lift = self.indent = 0.0
        self.page_pressure = self.page_lean = self.baseline = 0.0

    def page(self, rng):
        """Use rng to carry the previous page's pressure and lean into the next page."""
        self.page_pressure = 0.76 * self.page_pressure + rng.normal(0, 0.035)
        self.page_lean = 0.7 * self.page_lean + rng.normal(0, 0.019)
        self.baseline *= 0.35
        self.indent *= 0.4

    def line(self, rng, free):
        """Update the indent and baseline with rng, allowing more drift on free paper."""
        self.indent = float(np.clip(0.67 * self.indent + rng.normal(0, 0.19), -0.4, 0.6))
        self.baseline = float(
            np.clip(
                0.63 * self.baseline + rng.normal(0, 0.16 if free else 0.04),
                -0.34 if free else -0.1,
                0.34 if free else 0.1,
            )
        )
        self.lift *= 0.25
        self.size *= 0.55

    def advance(self, rng, speed, fatigue, progress):
        # Ease off near the gutter. A slower pen leaves a wider, darker stroke.
        """Return the next lean, pressure multiplier and pen lift after updating the hand.

        Use rng for small changes around the writing speed. Account for fatigue
        and for progress along the line as the pen nears the margin.
        """
        slow = max(0.0, (progress - 0.81) * 4)
        self.pace = float(
            np.clip(0.68 * self.pace + rng.normal(0.055 * speed - 0.16 * slow, 0.105), -0.58, 0.48)
        )
        self.size = float(
            np.clip(0.69 * self.size + rng.normal(-0.025 * self.pace, 0.033), -0.09, 0.09)
        )
        self.pressure = float(
            np.clip(0.72 * self.pressure + rng.normal(-0.08 * self.pace, 0.053), -0.24, 0.23)
        )
        self.lean = float(
            np.clip(0.79 * self.lean + rng.normal(0.012 * self.pace, 0.025), -0.12, 0.12)
        )
        self.lift = float(
            np.clip(0.79 * self.lift + rng.normal(0, 0.044 + 0.015 * fatigue), -0.16, 0.16)
        )
        return self.lean + self.page_lean, 1 + self.pressure + self.page_pressure, self.lift


def pen_line(draw, points, color, width, rng, pen="ballpoint", alpha=223):
    """Draw through points on draw with the given color, width and alpha.

    The pen and rng control small deviations between fixed vertices.
    """
    from ._ruled import _draw_variable_width_stroke

    path = [points[0]]
    for a, b in zip(points, points[1:]):
        start = np.asarray(a, float)
        delta = np.asarray(b, float) - start
        length = np.hypot(*delta)
        if length > width * 2:
            normal = np.array([-delta[1], delta[0]]) / length
            bend = rng.normal(0, min(0.65 * width, length * 0.013))
            for t in np.linspace(0.1, 0.9, 9):
                path.append(start + delta * t + normal * bend * 4 * t * (1 - t))
        path.append(b)
    _draw_variable_width_stroke(draw, np.asarray(path), color, alpha, width, rng, pen=pen)


def freehand(draw, points, color, width, rng, pen="ballpoint", *, anchors=None, overrun=False):
    """Draw a continuous stroke through points on draw, using color and width.

    Let rng and pen vary the stroke between fixed anchors. With overrun,
    allow the stroke to extend slightly beyond its ends.
    """
    from ._ruled import _draw_variable_width_stroke

    points = np.asarray(points, float)
    distance = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    length = distance[-1]
    if length < width:
        _draw_variable_width_stroke(draw, points[:1], color, 236, width, rng, pen=pen)
        return

    stops = distance if anchors is None else np.unique(np.r_[0.0, distance[anchors], length])
    # Keep the vertices, even on strokes with sharp turns.
    at = np.unique(np.r_[distance, np.linspace(0, length, max(5, math.ceil(length / width) + 1))])
    path = np.column_stack([np.interp(at, distance, c) for c in points.T])
    tangent = np.gradient(path, axis=0)
    tangent /= np.maximum(1e-9, np.linalg.norm(tangent, axis=1, keepdims=True))
    normal = np.column_stack((-tangent[:, 1], tangent[:, 0]))
    k = np.clip(np.searchsorted(stops, at), 1, len(stops) - 1)
    near = np.minimum(at - stops[k - 1], stops[k] - at)
    reach = np.minimum(1.0, near / (width * 4.5))

    def drift(spacing):
        """Return smooth offsets interpolated between knots at the given spacing."""
        n = max(3, math.ceil(length / (spacing * width)))
        knots = rng.uniform(-1, 1, n + 1)
        phase = at * n / length
        i = np.minimum(n - 1, phase.astype(int))
        t = phase - i
        return knots[i] + (knots[i + 1] - knots[i]) * t * t * (3 - 2 * t)

    # Slow wrist arcs, small course corrections and a little nib movement.
    # Short bonds usually take one wrist movement.
    if length < 33 * width:
        bow = rng.uniform(-0.64, 0.64) * np.sin(np.pi * at / length)
        bend = bow + 0.15 * drift(9) + 0.055 * drift(2.8)
    else:
        bend = 0.86 * drift(38) + 0.34 * drift(11) + 0.095 * drift(2.8)
    path += normal * (width * reach * bend)[:, None]
    if overrun:
        # A pen lifted just beyond a corner still passes through the joint.
        extra = np.minimum(length * 0.11, width * rng.uniform(0.05, 1.8, 2))
        path = np.vstack([path[0] - extra[0] * tangent[0], path, path[-1] + extra[1] * tangent[-1]])
    _draw_variable_width_stroke(draw, path, color, 230, width, rng, pen=pen, freehand=True)
