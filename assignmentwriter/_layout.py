"""Line layout shared by academic pages and photographed notebooks."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw

from ._academic import DISPLAY, Illustration, illustrations
from ._figures import diagram, formula
from ._flow import take_page
from ._markup import Block, StyledSpan, TextStyle, _apply_auto_symbols, parse_input
from ._motion import Movement, fatigue_at, pen_line
from ._ruled import THEMES, Glyph, RuledEngine, generate_ruled_paper
from .pens.adapters import Capture, bind_pens

# Keep command text out of the Markdown parser. A currency amount alone is text.
_SPECIAL = re.compile(
    DISPLAY.pattern + r"|\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]|\\\([^\n]*?\\\)"
    r"|(?<![\\$])\$(?![\s$])[^$\n]+?(?<!\s)\$(?!\d)"
)


def essay_engine(opts):
    """Return a row renderer with essay strokes and the page geometry in opts."""
    from . import engine_essay, engine_neat

    engine = RuledEngine(opts)
    engine.hand = "essay"
    engine.glyphs = engine_neat.CURSIVE_GLYPHS.copy()
    engine.glyphs.update(
        {
            ch: Glyph(
                strokes=g.strokes,
                advance=g.advance,
                connect_prev=g.connect_in,
                connect_next=g.connect_out,
                high_exit=g.exit_y > 0.55,
                delayed=g.bars + [[pt, (pt[0] + 0.01, pt[1])] for pt in g.dots],
                has_dot_strokes=bool(g.dots),
            )
            for ch, g in engine_essay.GLYPHS.items()
        }
    )
    engine.variants = {}
    return engine


@dataclass
class Line:
    """One wrapped line, including any neighbouring rows reserved for tall marks."""

    kind: str
    tokens: list
    prefix: str = ""
    size: float = 1.0
    above: int = 0
    below: int = 0
    block: int = 0
    index: int = 0
    total: int = 1
    indent: float = 0.0

    @property
    def text_scale(self):
        """Return the largest letter scale, including any heading multiplier."""
        return self.size * max((style.size for _, style in self.tokens), default=1.0)

    @property
    def count(self):
        """Return the rows occupied by this line, including space above and below."""
        return 1 + self.above + self.below


def _parse_blocks(engine, text, fmt, title):
    """Return the parsed blocks and the set of standalone figure markers.

    Protect equations in text before parsing fmt, prepend title when present
    and keep the original formula sources on engine for PDF search.
    """
    display = set()
    engine.figures = {}
    engine.source = {}
    engine.motion = Movement()
    engine.fatigue = engine.opts.starting_fatigue
    engine.spacing_rng = np.random.default_rng(engine.opts.seed)

    def register(raw, figure, is_display):
        """Store raw text and its figure. Return a marker flagged by is_display."""
        symbol = chr(0xF0000 + len(engine.figures))
        if symbol in text or len(engine.figures) > 10000:
            raise ValueError("Split this document into smaller sections.")
        engine.figures[symbol] = figure
        engine.source[symbol] = raw
        if is_display:
            display.add(symbol)
        return symbol

    def protect(match):
        """Return the figure markers for one equation or diagram match."""
        raw = match[0].strip()
        if raw.startswith(("::triangle", "::circle")):
            return register(raw, diagram(engine, raw[2:]), True)
        if raw.startswith(("$", r"\(", r"\[")) and not (
            "\n" in raw and not raw.startswith(("$$", r"\["))
        ):
            border = 1 if raw.startswith("$") and not raw.startswith("$$") else 2
            expr = raw[border:-border]
            if not expr.strip().startswith(r"\begin{aligned}"):
                return register(raw, formula(engine, expr), raw.startswith(("$$", r"\[")))
        return "\n".join(
            register(figure.source or raw, figure, True)
            for figure in illustrations(engine, raw, len(engine.figures))
        )

    if fmt in ("auto", "markdown"):
        text = _SPECIAL.sub(protect, text.replace("\r\n", "\n"))
        if "$$" in text or "\\[" in text:
            raise ValueError("Close display equations with $$ or \\].")
    if engine.opts.enable_auto_symbols and fmt != "plain":
        text = _apply_auto_symbols(text)
    blocks = parse_input(text, fmt)
    if title:
        blocks.insert(0, Block("h1", [StyledSpan(title)]))
    engine.check_blocks(blocks)
    bind_pens(engine, blocks)
    return blocks, display


def _reserve_line_space(line, figures, spacing, following):
    """Reserve rows for tall text and illustrations without counting a gap twice."""
    scale = line.text_scale
    if scale > line.size:
        # Leave space above for the preceding line's tails, and below for
        # the next line's stems. Two large lines can share the extra rule.
        line.above = max(0, math.ceil((2.3 * scale + 0.9) / spacing) - 1)
        tail = 0.9 * scale
        line.below = max(0, math.ceil((tail + 2.3) / spacing) - 1)
        if line.below and following and following.above:
            top = 2.3 * following.text_scale
            if (
                following.text_scale > following.size
                and tail + top <= (line.below + following.above) * spacing
            ):
                line.below -= 1
    for word, style in line.tokens:
        scale = line.size * style.size
        for symbol in word:
            if symbol not in figures:
                continue
            figure = figures[symbol]
            above = math.ceil((-figure.top * scale - 2.30) / spacing)
            below = math.ceil((figure.bottom * scale - 0.90) / spacing)
            line.above = max(line.above, above)
            line.below = max(line.below, below)


def plan(engine, text, fmt, title, width, spacing):
    """Return measured lines for text and the optional title, using fmt to parse the input.

    The engine measures width and spacing in x-heights so the same layout
    can be used on photos with different resolutions.
    """
    blocks, display = _parse_blocks(engine, text, fmt, title)
    result = []
    for block_id, block in enumerate(blocks):
        kind = block.kind
        if kind in ("blank", "hr"):
            result.append(Line(kind, [], block=block_id))
            continue
        size = {"h1": 1.22, "h2": 1.1, "h3": 1.04}.get(kind, 1.0)
        body = "".join(sp.text for sp in block.spans).strip()
        if body in display:
            kind = "figure"
            size = min(1.12, 0.92 * width / engine.figures[body].width)
            if size < (0.24 if isinstance(engine.figures[body], Illustration) else 0.48):
                raise ValueError("This display is too wide. Split it across two lines.")
        elif any(ch in display for ch in body):
            raise ValueError("Put display equations and diagrams on their own lines.")
        indent = {"todo": 3, "done": 3, "bullet": 3, "quote": 1.7}.get(kind, 0)
        if kind == "bullet" and block.prefix:
            indent = max(
                indent, engine._measure_word(block.prefix, 0.86) / engine.opts.x_height + 1.0
            )
        if kind == "text" and engine.free_paper and (not result or result[-1].kind == "blank"):
            indent = min(2.3, width * 0.055)
        available = (width - indent) * 0.95 * engine.opts.x_height
        lines = engine._wrap_styled_spans(block.spans, available, size)
        for index, tokens in enumerate(lines):
            line = Line(
                kind,
                tokens,
                (block.prefix or "•") if index == 0 else "",
                size,
                block=block_id,
                index=index,
                total=len(lines),
                indent=indent if not index or kind != "text" else 0.0,
            )
            if index and kind in ("todo", "done"):
                line.kind = "continued"
            result.append(line)
    following = None
    for line in reversed(result):
        _reserve_line_space(line, engine.figures, spacing, following)
        following = line
    # A tall display already reserves rows above/below its baseline. Do not
    # count a Markdown separator on those same sides a second time.
    result = [
        row
        for i, row in enumerate(result)
        if row.kind != "blank"
        or not (
            (i and result[i - 1].kind == "figure" and result[i - 1].below)
            or (i + 1 < len(result) and result[i + 1].kind == "figure" and result[i + 1].above)
        )
    ]
    while result and result[-1].kind == "blank":
        result.pop()
    if not result:
        raise ValueError("Provide some text to write.")
    return result


def line_text(engine, row):
    """Return searchable text for row, restoring formula sources recorded on engine."""
    prefix = row.prefix + " " if row.kind == "bullet" and row.prefix else ""
    return prefix + "".join(engine.source.get(c, c) for token, _ in row.tokens for c in token)


def draw_line(engine, row, ink, hl, x, end, y, colors, rng):
    """Draw row on the ink and highlight (hl) layers with the current engine.

    Place the baseline at y between x and end. Use colors for the document
    palette and rng for the pen movement.
    """
    body, heading, accent, marker = colors
    opts = engine.opts
    supersample, unit = opts.supersample, opts.x_height
    kind = row.kind
    size = row.size
    draw = ImageDraw.Draw(ink)
    if opts.enable_drift:
        engine.motion.line(rng, engine.free_paper)
        x += unit * engine.motion.indent
        y += unit * engine.motion.baseline

    def line(points, ink_color, weight=1.0):
        """Draw the marker through points using ink_color and the given stroke weight."""
        pen_line(
            draw,
            [(a * supersample, b * supersample) for a, b in points],
            ink_color,
            max(1.0, opts.stroke_width * supersample * weight),
            rng,
            opts.pen,
        )

    if kind == "hr":
        line([(x, y - 0.5 * unit), (end, y - 0.48 * unit)], accent, 0.8)
        return
    if kind == "figure":
        symbol = row.tokens[0][0]
        figure = engine.figures[symbol]
        figure_x = x + 0.25 * unit if figure.left else (x + end - figure.width * unit * size) / 2
        if isinstance(figure, Illustration):
            figure.paint(ink, figure_x * supersample, y * supersample, unit * size * supersample)
        else:
            figure.draw(engine, draw, figure_x, y, unit * size, body, rng)
        engine.text_lines.append(
            (figure_x, y, figure.width * unit * size, unit * size, line_text(engine, row))
        )
        return
    if kind in ("todo", "done"):
        left, top, side = x + 0.24 * unit, y - 1.15 * unit, unit * 1.21
        corners = [
            (
                left + a * side + rng.normal(0, 0.046 * unit),
                top + b * side + rng.normal(0, 0.05 * unit),
            )
            for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))
        ]
        line(corners + [(corners[0][0], corners[0][1] + 0.08 * unit)], accent, 0.84)
        if kind == "done":
            line(
                [
                    (left + 0.14 * side, top + 0.45 * side),
                    (left + 0.44 * side, top + 0.8 * side),
                    (left + 1.16 * side, top - 0.12 * side),
                ],
                body,
            )
    if kind == "bullet" and row.prefix:
        if row.prefix == "•":
            draw.ellipse(
                (
                    (x + 0.25 * unit) * supersample,
                    (y - 0.71 * unit) * supersample,
                    (x + 0.64 * unit) * supersample,
                    (y - 0.32 * unit) * supersample,
                ),
                fill=(*accent, 230),
            )
        else:
            engine._render_word(
                draw, None, row.prefix, x, y, accent, marker, TextStyle(), rng, scale_mult=0.86
            )
    if kind == "quote":
        line([(x, y - unit * 1.95), (x + 0.04 * unit, y + 0.28 * unit)], accent, 1.23)
    x += row.indent * unit
    if kind == "h1":
        estimate = sum(
            (
                unit * (opts.word_spacing if s.word_gap is None else s.word_gap) * size * s.size
                if w == " "
                else engine._measure_word(w, size * s.size, s)
            )
            for w, s in row.tokens
        )
        x += max(0, (end - x - estimate) * 0.5)
    head = kind in ("h1", "h2", "h3")
    last = engine._render_token_line(
        ink,
        hl,
        row.tokens,
        x,
        y,
        heading if head else body,
        marker,
        rng,
        scale_mult=size,
        stroke_mult=1.12 if head else 1.0,
        force_underline=head and engine.underlined,
        max_width=(end - x) * 0.95,
    )
    height = unit * row.text_scale
    engine.text_lines.append((x, y, last - x, height, line_text(engine, row)))


def paper_plan(engine, text, title, theme, fmt, *, essay=False, date=None):
    """Return laid-out rows, row capacity and the starting baseline in pixels.

    Configure engine for theme and parse text and title according to fmt.
    In essay mode, leave room for the optional date.
    """
    opts = engine.opts
    opts.supersample = max(1, min(3, opts.supersample))
    unit = opts.x_height
    width, height = opts.page_width, opts.page_height
    engine.free_paper = essay or theme == "stationery"
    engine.show_through = {
        "cream": 0.023,
        "spiral": 0.035,
        "stationery": 0.006,
        "exam": 0.019,
        "register": 0.03,
    }.get(theme, 0.014)
    engine.underlined = not essay and not THEMES[theme].get("register_frame")
    engine.check_blocks([Block("text", [StyledSpan(date or "")])])
    step = opts.line_spacing
    start = opts.top_margin
    if date:
        start = max(start, 112 + 3 * unit)
    capacity = int((height - start - max(step * 0.9, opts.bottom_margin)) // step)
    if capacity < 1 or opts.left_margin + opts.right_margin >= width:
        raise ValueError("No room to write on this page.")
    rows = plan(
        engine, text, fmt, title, (width - opts.left_margin - opts.right_margin) / unit, step / unit
    )
    return rows, capacity, start


def generated_pages(engine, text, title, theme, fmt, *, essay=False, date=None):
    """Yield Pillow images for text, laying out title and body with engine.

    Use theme for the paper, fmt for input parsing and essay for exam-sheet
    geometry. An optional date reserves space above the writing.
    """
    from .engine_essay import _make_exam_paper

    rows, capacity, start = paper_plan(engine, text, title, theme, fmt, essay=essay, date=date)
    options = engine.opts
    supersample, unit, line_spacing = options.supersample, options.x_height, options.line_spacing
    width, height = options.page_width, options.page_height
    theme_data = {} if essay else THEMES[theme]
    body = options.ink_color or theme_data.get("ink_rgb", (35, 40, 51))
    colors = (
        body,
        options.heading_color or theme_data.get("heading_rgb", body),
        options.accent_color or theme_data.get("accent_rgb", body),
        options.highlight_color or theme_data.get("highlight_rgb", (253, 244, 152)),
    )
    rng = np.random.default_rng(options.seed)
    offset = number = 0
    previous = None
    while offset < len(rows):
        chunk, offset = take_page(rows, offset, capacity)
        paper = (
            _make_exam_paper(width, height, rng, theme)
            if essay
            else generate_ruled_paper(options, theme, rng)
        )
        engine.text_lines = []
        engine.motion.page(rng)
        ink = Image.new("RGBA", (width * supersample, height * supersample))
        Capture(options, number).attach(ink)
        highlights = Image.new("RGBA", ink.size)
        if not number and date:
            date_width = engine._measure_word(date)
            date_x = width - options.right_margin - date_width
            engine.text_lines.append((date_x, 108, date_width, unit, date))
            engine._render_word(
                ImageDraw.Draw(ink), None, date, date_x, 108, body, colors[-1], TextStyle(), rng
            )
        row_index = 0
        previous_fatigue = engine.fatigue
        for row in chunk:
            engine.fatigue = fatigue_at(
                options, row_index, capacity, previous_fatigue=previous_fatigue
            )
            if row.kind != "blank":
                draw_line(
                    engine,
                    row,
                    ink,
                    highlights,
                    options.left_margin,
                    width - options.right_margin,
                    start + (row_index + row.above) * line_spacing,
                    colors,
                    rng,
                )
            row_index += row.count
        number += 1
        if options.enable_page_numbers:
            engine._render_word(
                ImageDraw.Draw(ink),
                None,
                str(number),
                width - options.right_margin - 40,
                height - 58,
                body,
                colors[-1],
                TextStyle(),
                rng,
                scale_mult=0.88,
            )
        tilt = float(rng.uniform(-0.22, 0.22)) if options.enable_tilt else 0.0
        image, previous = engine._composite_page(
            paper, ink, highlights, previous, tilt, paper.getpixel((0, 0))
        )
        del paper, ink, highlights
        image.info["assignmentwriter_lines"] = engine.text_lines
        yield image
        del image
