"""Measured handwriting and geometry on a transparent, supersampled sheet."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from ._figures import formula
from ._markup import TextStyle
from ._motion import freehand, pen_line
from .pens.adapters import Capture, transparent

BLUE = (28, 57, 124)
RED = (170, 48, 64)
TEAL = (15, 105, 99)
DARK = (37, 49, 65)
WIDTH = 1120


class Pen:
    """A handwriting engine and its measurements, shared across a drawing."""

    def __init__(
        self,
        style="neat",
        seed=42,
        *,
        pen=None,
        stroke_width=None,
        pen_config=None,
        paper_surface=None,
    ):
        """Select a hand, pen and stroke width for the drawing.

        The seed controls variation. pen_config supplies extra nib settings and
        paper_surface accepts "notebook" (default), "smooth", "absorbent",
        "toothy" or "photo".
        """
        from . import STYLES

        if style not in STYLES:
            raise ValueError(f"Unknown style {style!r}")
        self.style, self.seed = style, seed
        engine = STYLES[style].HandwritingEngine(
            x_height=16,
            stroke_width=2.12 if stroke_width is None else stroke_width,
            width_is_explicit=stroke_width is not None,
            seed=seed,
            supersample=2,
            pen=pen,
            pen_config=pen_config,
            paper_surface=paper_surface,
        )
        self.engine = engine._page_engine() if style == "essay" else engine
        self.rng = np.random.default_rng(seed)

    def measure(self, text, size):
        """Return the width of text in pixels for a lowercase height of size."""
        words = str(text).split()
        return (
            sum(self.engine._measure_word(w, size / 16) for w in words)
            + max(0, len(words) - 1) * size * 0.83
        )

    def wrap(self, text, width, size):
        """Return lines of text that fit width pixels at the given letter size."""
        lines = []
        for paragraph in str(text).split("\n"):
            line = ""
            for word in paragraph.split():
                trial = (line + " " + word).strip()
                if self.measure(word, size) > width:
                    raise ValueError(f"Word {word!r} is too wide for {width:.0f} pixels.")
                if line and self.measure(trial, size) > width:
                    lines.append(line)
                    line = word
                else:
                    line = trial
            lines.append(line)
        return lines

    def math(self, expr):
        """Return the formula box for expr, measured in this pen's hand."""
        if not expr.strip() or len(expr) > 500:
            raise ValueError("Supply a nonempty equation of at most 500 characters.")
        return formula(self.engine, expr.strip())

    def canvas(self, w, h):
        """Return a transparent canvas w pixels wide and h pixels high for this pen."""
        return Canvas(self, w, h)


class Canvas:
    """A drawing surface that works at higher resolution until the last stroke is down."""

    def __init__(self, pen, width, height):
        """Prepare a surface for pen at the requested final width and height in pixels."""
        self.pen = pen
        self.w, self.h = math.ceil(width), math.ceil(height)
        if min(self.w, self.h) < 1 or self.w * self.h > 6_000_000:
            raise ValueError("Invalid or oversized block. Split the content.")
        self.img = Image.new("RGBA", (self.w * 2, self.h * 2))
        Capture(pen.engine.opts).attach(self.img)
        self.draw = ImageDraw.Draw(self.img)

    def finish(self):
        """Return the finished RGBA image at the requested output resolution."""
        bg = self.img.resize((self.w, self.h), Image.Resampling.LANCZOS)
        marks = self.img._aw_capture.render(self.pen.engine.pen_settings, bg)
        bg.alpha_composite(transparent(marks))
        return bg

    def line(self, *points, color=BLUE, weight=2.15):
        """Draw a stroke through points using the specified color and line weight."""
        xy = np.asarray(points, float) * 2
        if len(xy) > 1:
            pen_line(self.draw, xy, color, weight * 2, self.pen.rng, alpha=242)

    def sketch(self, *points, color=BLUE, weight=2.8, anchors=None, overrun=False):
        """Sketch through points in the chosen color and weight.

        Keep anchors fixed. Set overrun to let the pen run past the ends.
        """
        freehand(
            self.draw,
            np.asarray(points, float) * 2,
            color,
            weight * 2,
            self.pen.rng,
            self.pen.engine.opts.pen,
            anchors=anchors,
            overrun=overrun,
        )

    def arrow(self, a, b, color=BLUE, head=13, weight=2.2):
        """Draw from a to b in color, using head for tip length and weight for width."""
        a, b = np.array(a, float), np.array(b, float)
        delta = b - a
        length = np.linalg.norm(delta)
        if length < 2:
            raise ValueError("An arrow needs distinct endpoints.")
        d = delta / length
        n = np.array([-d[1], d[0]])
        head = min(head, length * 0.42)
        self.sketch(a, b, color=color, weight=weight)
        self.sketch(
            b - d * head + n * head * 0.45,
            b,
            b - d * head * self.pen.rng.uniform(0.90, 1.1) - n * head * 0.45,
            color=color,
            weight=weight,
        )

    def ellipse(self, x, y, rx, ry=None, color=BLUE, weight=2.1):
        """Draw at (x, y) with radii rx and ry in the given color and stroke weight."""
        ry = rx if ry is None else ry
        if rx <= 5:
            self.draw.ellipse((2 * (x - rx), 2 * (y - ry), 2 * (x + rx), 2 * (y + ry)), fill=color)
            return
        t = np.linspace(0, math.tau, 65)
        bend = self.pen.rng.uniform(-0.04, 0.04) * np.sin(2 * t)
        u = x + rx * (np.cos(t) + bend)
        v = y + ry * np.sin(t) * (1 + 0.06 * np.cos(t))
        self.sketch(*zip(u, v), color=color, weight=weight, anchors=[0, 16, 32, 48, 64])

    def rect(self, x, y, w, h, color=BLUE):
        """Outline a rectangle of width w and height h in color, starting at (x, y)."""
        corners = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
        for a, b in zip(corners, corners[1:] + corners[:1]):
            self.sketch(a, b, color=color, weight=2.35, overrun=True)

    def branch(self, a, b):
        """Draw a smooth branch between a and b, flattening the stroke at both ends."""
        t = np.linspace(0, 1, 40)
        x = a[0] + (b[0] - a[0]) * t
        y = a[1] + (b[1] - a[1]) * t * t * (3 - 2 * t)
        self.sketch(*zip(x, y), color=TEAL, weight=2.35, anchors=[])

    def text(self, text, x, y, size=16, color=BLUE, align="left", limit=None, precise=False):
        """Draw text at baseline (x, y) in the requested size and color.

        Use align to position the text relative to x. A pixel limit can shrink it
        to fit. Set precise for tightly positioned diagram labels.
        """
        words = str(text).split()
        if not words:
            return
        width = self.pen.measure(text, size)
        if limit is not None and width > limit:
            size *= limit / width
            width = limit
        if size < 2:
            raise ValueError(f"Shorten label {text!r} to keep it readable.")
        x -= width * {"left": 0, "center": 0.5, "right": 1}[align]
        for word in words:
            if any(c not in self.pen.engine.glyphs for c in word):
                raise ValueError(f"Unsupported letter in {word!r}. Use a math block for symbols.")
            self.pen.engine._render_word(
                self.draw,
                None,
                word,
                x,
                y,
                color,
                color,
                TextStyle(),
                self.pen.rng,
                scale_mult=size / 16,
                stroke_mult=(size / 16) ** 0.66,
                precise=precise,
            )
            x += self.pen.measure(word, size) + 0.83 * size

    def math(self, box, x, y, size=16, color=BLUE, align="left"):
        """Draw box at (x, y) in color. Use size for x-height and align for the anchor."""
        if isinstance(box, str):
            box = self.pen.math(box)
        x -= box.width * size * {"left": 0, "center": 0.5, "right": 1}[align]
        box.draw(self.pen.engine, self.draw, x, y, size, color, self.pen.rng)

    def label(self, text, x, y, size=15, color=BLUE, limit=180):
        """Centre text at (x, y) in color, reducing size to fit the pixel limit."""
        if text.startswith("$") and text.endswith("$"):
            box = self.pen.math(text[1:-1])
            s = min(size, limit / max(0.01, box.width))
            if s < 6:
                raise ValueError("Shorten the formula label.")
            self.math(box, x, y - (box.top + box.bottom) * s / 2, s, color, "center")
        else:
            self.text(text, x, y + size * 0.48, size, color, "center", limit, True)
