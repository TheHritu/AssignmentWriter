"""Display blocks shared by generated and photographed pages."""

from __future__ import annotations

import math
import re
from io import BytesIO

import numpy as np
from PIL import Image

from ._diagrams import chemistry, flowchart, forces, mindmap
from ._ink import BLUE, RED, TEAL, WIDTH, Pen

# Commands and whole Markdown tables are atomic display blocks.
DISPLAY = re.compile(
    r"(?m)^[ \t]*::[a-zA-Z]+\b[^\n]*"
    r"|^[^\n|]*\|[^\n]*\n(?=[ \t|:-]*\|)(?=[ \t|:-]*---)[ \t|:-]+(?=\n|$)(?:\n(?![ \t]*::)[^\n|]*\|[^\n]*)*"
)


def notebook_blocks(text):
    """Yield lines from text in order, keeping each table intact and preserving blank rows."""
    text = text.strip().replace("\r\n", "\n")
    start = 0
    for match in DISPLAY.finditer(text):
        yield from text[start : match.start()].splitlines()
        yield match.group().strip()
        start = match.end() + 1
    yield from text[start:].splitlines()


class Illustration:
    """Keep a compressed transparent layer, measured in the layout engine's x-heights."""

    left = False
    source = None

    def __init__(self, layer):
        """Store the transparent layer as PNG bytes and measure its bounds in x-heights."""
        self.width = layer.width / 16
        self.bottom = 0.5
        self.top = self.bottom - layer.height / 16
        buffer = BytesIO()
        layer.save(buffer, format="PNG", compress_level=1)
        self._data = buffer.getvalue()

    def paint(self, image, x, y, unit):
        """Place the layer on image at baseline (x, y) with unit pixels per x-height."""
        with Image.open(BytesIO(self._data)) as source:
            size = tuple(max(1, round(v * unit / 16)) for v in source.size)
            if size[0] * size[1] > 24_000_000:
                raise ValueError("Reduce the illustration scale.")
            layer = source.resize(size, Image.Resampling.LANCZOS)
        image.alpha_composite(layer, (round(x), round(y + self.top * unit)))


def _cells(line):
    """Return trimmed cells from a table line, keeping escaped vertical bars inside cells."""
    row = line.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|") and not row.endswith(r"\|"):
        row = row[:-1]
    return [s.strip().replace(r"\|", "|") for s in re.split(r"(?<!\\)\|", row)]


def _table(pen, source, *, table_width=None):
    """Yield each table image and the half-open range of body rows it contains.

    Measure source with pen, using table_width as the available pixel width.
    Each chunk repeats the header so it can stand alone on a new page.
    """
    header, separator, *body = map(_cells, source.splitlines())
    n = len(header)
    if not 2 <= n <= 8 or any(len(row) != n for row in [separator, *body]):
        raise ValueError("Tables need 2 to 8 matching columns.")
    if not all(re.fullmatch(r":?-{3,}:?", s) for s in separator):
        raise ValueError("Use --- or :---: for each table separator.")
    alignment = [
        (
            "center"
            if s.startswith(":") and s.endswith(":")
            else "right" if s.endswith(":") else "left"
        )
        for s in separator
    ]
    if len(body) > 200:
        raise ValueError("Split tables longer than 200 rows.")
    rows = [[s.replace("**", "").strip() for s in row] for row in [header, *body]]
    size = 16
    pad = 18
    # On photos, size the columns in the same units as the surrounding writing.
    width = WIDTH if table_width is None else min(WIDTH, max(260, table_width))
    available = width - 36

    def measure(s):
        """Return the width of cell text s in pixels, including any complete formula."""
        if s.startswith("$") and s.endswith("$"):
            return pen.math(s[1:-1]).width * size
        return pen.measure(s, size)

    while True:
        minima = np.array(
            [
                max(
                    [42]
                    + [
                        measure(word)
                        for s in col
                        for word in ([s] if s.startswith("$") else s.split())
                    ]
                )
                + 2 * pad
                for col in zip(*rows)
            ],
            float,
        )
        if minima.sum() <= WIDTH - 36:
            # A narrow photo can still fit a wide word by scaling the table as a unit.
            available = max(available, math.ceil(minima.sum()))
            width = available + 36
            break
        size -= 1
        if size < 10:
            raise ValueError("Use fewer columns or shorten unbroken table entries.")
    desired = np.array([max(measure(s) for s in col) + 2 * pad for col in zip(*rows)])
    extra = np.sqrt(np.maximum(24, desired - minima))
    edges = np.r_[18, 18 + np.cumsum(minima + extra * (available - minima.sum()) / extra.sum())]

    def layout(row):
        """Return the wrapped cells and required pixel height for one row."""
        cells = []
        height = 0
        for s, w in zip(row, np.diff(edges)):
            if s.startswith("$") and s.endswith("$"):
                box = pen.math(s[1:-1])
                lines = [(box, -box.top * size, box.bottom * size)]
            else:
                lines = [
                    (line, 1.95 * size, 0.65 * size)
                    for line in pen.wrap(s, w - 2 * pad + 0.01, size)
                ]
            cells.append(lines)
            height = max(height, sum(a + b + 4 for _, a, b in lines))
        if table_width is not None:
            # 16 units of letter height correspond to about 59 units of ruling.
            return cells, math.ceil((height + 12) / 59) * 59
        return cells, height + 20

    def draw(chunk):
        """Return the image for a chunk of laid-out table rows."""
        h = sum(row[1] for row in chunk) + 36
        c = pen.canvas(width, h)
        y = 18
        for index, (row, height) in enumerate(chunk):
            c.line((18, y), (width - 18, y), color=TEAL, weight=2.6 if index == 1 else 1.6)
            for col, lines in enumerate(row):
                a, b = edges[col : col + 2]
                align = alignment[col]
                pos = {"left": a + pad, "center": (a + b) / 2, "right": b - pad}[align]
                top = y + (height - sum(u + d + 4 for _, u, d in lines)) / 2
                for part, up, down in lines:
                    color = RED if not index else BLUE
                    if isinstance(part, str):
                        c.text(part, pos, top + up, size, color, align)
                    else:
                        c.math(part, pos, top + up, size, color, align)
                    top += up + down + 4
            y += height
        c.line((18, y), (width - 18, y), color=TEAL, weight=1.6)
        for x in edges:
            c.line((x, 18), (x, y), color=TEAL, weight=1.6)
        return c.finish()

    first = layout(rows[0])
    chunk = [first]
    start = 0
    for index, row in enumerate(rows[1:]):
        entry = layout(row)
        if entry[1] + first[1] > 920:
            raise ValueError("Shorten the table row.")
        if sum(r[1] for r in chunk) + entry[1] > 920:
            yield draw(chunk), start, index
            start = index
            chunk = [first]
        chunk.append(entry)
    yield draw(chunk), start, len(body)


def equation_rows(lines, pen):
    """Parse lines with pen and return each step's left box, right box and original text."""
    if isinstance(lines, str):
        lines = lines.replace(r"\\", "\n").splitlines()
    rows = []
    for source in lines:
        source = source.strip().replace("&=", "=")
        if not source:
            continue
        left, eq, right = source.partition("=")
        if not eq or not right.strip() or (not left.strip() and not rows):
            raise ValueError(
                "Expected a left side on the first line and '= expression' on every line."
            )
        rows.append((pen.math(left) if left.strip() else None, pen.math(right), source))
    if not 1 <= len(rows) <= 40:
        raise ValueError("Use 1 to 40 steps per derivation.")
    return rows


def derivation(lines, pen):
    """Return a drawing of lines with the equals signs aligned, using pen for the maths."""
    pitch = 24
    rows = [(a, b) for a, b, _ in equation_rows(lines, pen)]
    left = max(a.width for a, _ in rows if a)
    right = max(b.width for _, b in rows)
    eq = pen.math("=")
    size = min(18, (WIDTH - 5 * pitch) / (left + eq.width + right + 1.5))
    if size < 9:
        raise ValueError("Split the derivation into shorter steps.")
    column = math.ceil((left * size + pitch + size * 0.5) / pitch) * pitch
    y = 0
    placed = []
    for a, b in rows:
        parts = [v for v in (a, b, eq) if v]
        top = max(-v.top for v in parts) * size
        bottom = max(v.bottom for v in parts) * size
        baseline = math.ceil((y + top + 6) / pitch) * pitch
        placed.append((a, b, baseline))
        y = baseline + bottom + 7
    width = math.ceil((column + (eq.width + 0.5 + right) * size + pitch) / pitch) * pitch
    page = pen.canvas(width, math.ceil(y / pitch) * pitch)
    for a, b, y in placed:
        if a:
            page.math(a, column - size * 0.45, y, size, BLUE, "right")
        page.math(eq, column, y, size, RED)
        page.math(b, column + (eq.width + 0.45) * size, y, size, BLUE)
    return page.finish()


def illustrations(engine, raw, index):
    """Yield figures for raw markup in the engine's hand, offsetting its seed by index."""
    pen = Pen(
        "essay" if engine.hand == "ruled" else engine.hand,
        engine.opts.seed + index,
        pen=engine.opts.pen,
        stroke_width=engine.opts.stroke_width * engine.pen_settings.scale,
        pen_config=engine.opts.pen_config,
        paper_surface=engine.opts.paper_surface,
    )
    for layer, source in draw_blocks(pen, raw):
        figure = Illustration(layer)
        figure.source = source
        yield figure


def draw_blocks(pen, raw, *, table_width=None):
    """Yield each drawing and its searchable source text.

    Use pen to draw the raw block. For tables, table_width limits the available
    width in pixels. Each part carries only the rows it shows.
    """
    if len(raw) > 18000:
        raise ValueError("Split the display block into smaller pieces.")
    if raw.startswith("::"):
        cmd, *parts = raw[2:].split(maxsplit=1)
        args = parts[0] if parts else ""
        if cmd in ("circle", "triangle"):
            from ._figures import diagram

            box = diagram(pen.engine, raw[2:])
            c = pen.canvas(box.width * 16 + 32, (box.bottom - box.top) * 16 + 32)
            c.math(box, 16, 16 - box.top * 16)
            layer = c.finish()
        elif cmd == "derive":
            layer = derivation(args.split(";"), pen=pen)
        elif cmd in ("structure", "reaction"):
            layer = chemistry(pen, args, reaction=cmd == "reaction")
        else:
            draw = {
                "forces": forces,
                "flowchart": flowchart,
                "mindmap": mindmap,
            }.get(cmd)
            if draw is None:
                raise ValueError(
                    f"Unknown display command ::{cmd}. Check the command name and spacing."
                )
            layer = draw(pen, args)
    elif raw.startswith(("$$", r"\[")):
        expr = raw[2:-2].strip()
        if not expr.startswith(r"\begin{aligned}") or not expr.endswith(r"\end{aligned}"):
            raise ValueError("Close the aligned block.")
        layer = derivation(expr[len(r"\begin{aligned}") : -len(r"\end{aligned}")], pen=pen)
    else:
        lines = raw.splitlines()
        for layer, begin, end in _table(pen, raw, table_width=table_width):
            yield layer, " ".join(lines[:2] + lines[begin + 2 : end + 2])
        return
    yield layer, raw
