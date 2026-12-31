"""Small handwritten maths layout. Input is parsed as data, never executed.

A box uses the pen's x-height as its unit. Its y origin is the text baseline.
Each item is a glyph run or a polyline, plus an offset and a relative size.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np


@dataclass
class Box:
    """A formula's drawing instructions and bounds, measured relative to its baseline."""

    width: float = 0.0
    top: float = 0.0
    bottom: float = 0.0
    items: list = field(default_factory=list)
    limits: bool = False
    left: bool = False

    def place(self, child, x, y=0.0, scale=1.0):
        """Place child at (x, y) with the given scale and expand the bounds to fit."""
        self.width = max(self.width, x + scale * child.width)
        self.top = min(self.top, y + scale * child.top)
        self.bottom = max(self.bottom, y + scale * child.bottom)
        self.items.extend(
            (part, x + scale * u, y + scale * v, scale * z) for part, u, v, z in child.items
        )

    def line(self, *pts):
        """Add a polyline through pts and include its vertices in the bounds."""
        self.items.append((pts, 0.0, 0.0, 1.0))
        self.width = max(self.width, max(p[0] for p in pts))
        self.top = min(self.top, min(p[1] for p in pts))
        self.bottom = max(self.bottom, max(p[1] for p in pts))

    def draw(self, engine, draw, x, y, size, ink, rng):
        """Paint this box onto draw at baseline (x, y) with the supplied engine.

        The size is the x-height in pixels. Use ink for both letters and rules, with
        rng controlling small variations in the pen strokes.
        """
        from ._markup import TextStyle
        from ._motion import pen_line

        opts = engine.opts
        ss = opts.supersample
        for part, u, v, scale in self.items:
            ox, oy, z = x + u * size, y + v * size, size * scale
            if isinstance(part, str):
                engine._render_word(
                    draw,
                    None,
                    part,
                    ox,
                    oy,
                    ink,
                    ink,
                    TextStyle(),
                    rng,
                    scale_mult=z / opts.x_height,
                    stroke_mult=(z / opts.x_height) ** 0.6,
                    precise=True,
                )
                continue
            points = np.asarray(part, float) * z + [ox, oy]
            pen_line(
                draw,
                points * ss,
                ink,
                max(1.0, opts.stroke_width * ss * 0.91 * (z / opts.x_height) ** 0.4),
                rng,
                opts.pen,
                alpha=237,
            )


SYMBOLS = {
    "pi": "π",
    "alpha": "α",
    "beta": "β",
    "theta": "θ",
    "mu": "μ",
    "Omega": "Ω",
    "Delta": "Δ",
    "times": "×",
    "div": "÷",
    "pm": "±",
    "infty": "∞",
    "approx": "≈",
    "ne": "≠",
    "neq": "≠",
    "le": "≤",
    "leq": "≤",
    "ge": "≥",
    "geq": "≥",
    "to": "→",
    "rightarrow": "→",
    "leftarrow": "←",
    "leftrightarrow": "↔",
    "Rightarrow": "⇒",
    "circ": "°",
    "cdot": "·",
    "int": "∫",
    "sum": "∑",
    "sin": "sin",
    "cos": "cos",
    "tan": "tan",
    "log": "log",
    "ln": "ln",
    "lim": "lim",
}
MATRIX = re.compile(r"\\begin\{(bmatrix|pmatrix|matrix)\}(.*?)\\end\{\1\}", re.S)


class Formula:
    """A cursor over one expression, with the engine used to measure its symbols."""

    def __init__(self, engine, source):
        """Start at the first character of source and keep engine for glyph measurements."""
        self.engine = engine
        self.source = source
        self.pos = 0

    def literal(self, token):
        """Return a measured box for a single token in the current handwriting."""
        b = Box()
        if token == "∫":
            b.line(
                *[
                    (
                        0.72 - 0.44 * math.sin(t) + 0.14 * math.sin(2 * t),
                        -0.55 + 1.65 * math.sin(t * 0.9),
                    )
                    for t in np.linspace(-1.6, 1.6, 35)
                ]
            )
            b.line((1.13, -2.17), (1.39, -2.18), (1.52, -1.98))
            b.line((0.32, 1.07), (0.12, 1.05), (0, 0.89))
            b.width = 1.72
        elif token == "∑":
            b.line((2.18, -1.87), (0.15, -1.87), (1.27, -0.57), (0.1, 0.66), (2.2, 0.66))
            b.width = 2.42
            b.limits = True
        elif token == "·":
            b.line((0.25, -0.56), (0.30, -0.56))
            b.width = 0.6
        elif token in ("[", "]"):
            a, c = (0.5, 0.08) if token == "[" else (0.08, 0.5)
            b.line((a, -1.8), (c, -1.8), (c, 0.4), (a, 0.4))
            b.width = 0.65
        elif token.isspace():
            b.width = 0.28
        else:
            if any(ch not in self.engine.glyphs for ch in token):
                raise ValueError(f"Unsupported maths symbol {token!r}.")
            width = self.engine._measure_word(token) / self.engine.opts.x_height
            pad = 0.33 if token in ("=", "+", "-", "→", "↔", "±", "×", "÷", "≤", "≥") else 0.045
            b = Box(width + 2 * pad, -2.04, 0.50, [(token, pad, 0.0, 1.0)])
        return b

    def current(self):
        """Return the next character without consuming it, or an empty string at the end."""
        return self.source[self.pos : self.pos + 1]

    def skip(self):
        """Advance the cursor past whitespace."""
        while self.current().isspace():
            self.pos += 1

    def atom(self, depth):
        """Consume one symbol, command or group and return its box at the given nesting depth."""
        self.skip()
        if depth > 18:
            raise ValueError("Equation is nested too deeply.")
        char = self.current()
        if char in ("", "}", "^", "_"):
            raise ValueError("Expected a symbol or braced group in equation.")
        self.pos += 1
        if char == "{":
            child = self.sequence(depth + 1)
            if self.current() != "}" or not child.items:
                raise ValueError("Empty or unclosed group in equation.")
            self.pos += 1
            return child
        if char != "\\":
            return self.literal(char)
        match = re.match(r"[A-Za-z]+|.", self.source[self.pos :])
        if not match:
            raise ValueError("Incomplete equation command.")
        cmd = match[0]
        self.pos += len(cmd)
        if cmd in SYMBOLS:
            return self.literal(SYMBOLS[cmd])
        if cmd in (",", ";", " ", "quad"):
            return Box(1.45 if cmd == "quad" else 0.4)
        if cmd in ("left", "right", "mathrm", "text", "mathbf"):
            return self.atom(depth + 1)
        b = Box()
        if cmd in ("frac", "dfrac", "tfrac"):
            a, c = self.atom(depth + 1), self.atom(depth + 1)
            scale = 0.86 if cmd != "tfrac" else 0.72
            w = max(a.width, c.width) * scale + 0.68
            b.line((0, -0.58), (w / 2, -0.6), (w, -0.58))
            b.place(a, (w - a.width * scale) / 2, -0.90 - a.bottom * scale, scale)
            b.place(c, (w - c.width * scale) / 2, -0.22 - c.top * scale, scale)
        elif cmd == "sqrt":
            body = self.atom(depth + 1)
            b.place(body, 1.28)
            top = b.top - 0.19
            b.line(
                (0.03, -0.49),
                (0.31, -0.66),
                (0.68, b.bottom + 0.03),
                (1.12, top),
                (b.width + 0.12, top),
            )
        elif cmd == "begin":
            m = MATRIX.match(self.source, self.pos - 6)
            if not m:
                raise ValueError("Use matching matrix, bmatrix or pmatrix delimiters.")
            self.pos = m.end()
            rows = [
                [Formula(self.engine, value).parse(depth + 1) for value in line.split("&")]
                for line in m[2].split("\\\\")
            ]
            if any(len(r) != len(rows[0]) for r in rows):
                raise ValueError("Matrix rows must have the same number of entries.")
            widths = [max(part.width for part in col) for col in zip(*rows)]
            heights = [(min(v.top for v in r), max(v.bottom for v in r)) for r in rows]
            total = sum(d - a + 0.45 for a, d in heights)
            top = -0.55 - total / 2
            bottom = top + total
            y = top
            for row, (a, d) in zip(rows, heights):
                x = 0.88
                for value, width in zip(row, widths):
                    b.place(value, x + (width - value.width) / 2, y - a + 0.2)
                    x += width + 1
                y += d - a + 0.45
            w = x - 0.12
            if m[1] == "bmatrix":
                b.line((0.62, top), (0.08, top), (0.08, bottom), (0.62, bottom))
                b.line((w - 0.62, top), (w - 0.08, top), (w - 0.08, bottom), (w - 0.62, bottom))
            if m[1] == "pmatrix":
                for side in (0, w):
                    b.line(
                        *[
                            (
                                side + (0.11 + 0.5 * u * u) * (1 if not side else -1),
                                -0.55 + u * total * 0.5,
                            )
                            for u in np.linspace(-1, 1, 17)
                        ]
                    )
            b.width = w
        else:
            raise ValueError(f"Unsupported equation command \\{cmd}.")
        return b

    def sequence(self, depth):
        """Return the box for a run of atoms and their scripts at the current nesting depth."""
        result = Box()
        self.skip()
        while self.current() not in ("", "}"):
            part = self.atom(depth)
            self.skip()
            supers = {}
            while self.current() in ("_", "^"):
                op = self.current()
                if op in supers:
                    raise ValueError("Duplicate superscript or subscript.")
                self.pos += 1
                supers[op] = self.atom(depth + 1)
                self.skip()
            x = result.width
            if part.limits and supers:
                span = max(part.width, *(s.width * 0.62 for s in supers.values()))
                result.place(part, x + (span - part.width) / 2)
                for op, sub in supers.items():
                    y = (
                        part.top - 0.18 - sub.bottom * 0.62
                        if op == "^"
                        else part.bottom + 0.13 - sub.top * 0.62
                    )
                    result.place(sub, x + (span - sub.width * 0.62) / 2, y, 0.62)
                result.width += 0.42
                continue
            result.place(part, x)
            for op, sub in supers.items():
                offset = (
                    min(-1.13, part.top + 0.88) - sub.bottom * 0.62
                    if op == "^"
                    else max(0.55, part.bottom) - 0.62 * (sub.top + 1.7)
                )
                result.place(sub, x + part.width + 0.01, offset, 0.62)
            result.width += 0.045
        return result

    def parse(self, depth=0):
        """Return a complete expression box, starting at the given nesting depth."""
        if len(self.source) > 2000:
            raise ValueError("Split long equations into shorter lines.")
        result = self.sequence(depth)
        if self.current() or not result.items:
            raise ValueError("Empty equation or unmatched closing brace.")
        return result


def formula(engine, text):
    # A leading \flushleft keeps successive working steps on one margin.
    """Return the measured box for formula text in the selected engine."""
    text = text.strip()
    left = text.startswith(r"\flushleft ")
    if left:
        text = text[11:]

    # Compact chemistry notation, e.g. \ce{2H2 + O2 -> 2H2O}.
    def chemistry(m):
        """Convert the matched chemical formula m to text with explicit numeric subscripts."""
        value = m[1].replace("<->", "↔").replace("->", "→")
        return re.sub(r"(?<=[A-Za-z)])(\d+)", r"_{\1}", value)

    text = re.sub(r"\\ce\{([^{}]*)\}", chemistry, text.strip())
    result = Formula(engine, text).parse()
    result.left = left
    return result


def diagram(engine, text):
    """Return a labelled triangle or circle box measured by engine from the command text."""
    words = text.split()
    cmd, args = words[0], words[1:]
    b = Box()

    def label(s, x, y, scale=1.0):
        """Place the string s at (x, y) inside the diagram using the requested scale."""
        if s == "r":
            # Explicit shoulder and single stem so r cannot be mistaken for n.
            b.line((x, y), (x, y - 1.04))
            b.line((x, y - 0.62), (x + 0.26, y - 0.94), (x + 0.6, y - 1.04), (x + 0.82, y - 0.88))
            return
        piece = formula(engine, s)
        b.place(piece, x, y, scale)

    if cmd == "triangle" and len(args) in (0, 3):
        a, c, h = args or ["A", "B", "C"]
        b.line((2, 0), (2, -6), (10, 0), (2, 0))
        b.line((2, -0.8), (2.8, -0.8), (2.8, 0))
        label(a, 0.3, 0.42)
        label(c, 10.42, 0.42)
        label(h, 0.4, -5.7)
    elif cmd == "circle" and len(args) <= 1:
        b.line(
            *[(4.4 + 4 * math.cos(t), -4 + 4 * math.sin(t)) for t in np.linspace(0, math.tau, 80)]
        )
        b.line((4.4, -4), (8.4, -4))
        b.line((4.3, -4), (4.5, -4))
        label(args[0] if args else "r", 5.9, -4.45)
        label("O", 3, -2.35)
    else:
        raise ValueError("Choose ::triangle A B C or ::circle r.")
    return b
