"""Formatting, inline symbols and colour parsing for ruled styles."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple

from .pens.profiles import MODELS, PenStyle

RGB = Tuple[int, int, int]

NAMED_COLORS: Dict[str, RGB] = {
    "black": (24, 24, 28),
    "navy": (17, 34, 78),
    "blue": (20, 56, 140),
    "royalblue": (24, 68, 168),
    "red": (166, 28, 28),
    "crimson": (146, 24, 34),
    "maroon": (122, 22, 30),
    "green": (22, 108, 56),
    "darkgreen": (18, 86, 44),
    "purple": (96, 36, 134),
    "violet": (110, 44, 152),
    "orange": (196, 86, 18),
    "brown": (112, 62, 28),
    "teal": (18, 108, 114),
    "pink": (176, 42, 98),
    "gray": (92, 94, 100),
    "grey": (92, 94, 100),
    "yellow": (245, 228, 108),
    "lightblue": (178, 214, 248),
    "lightgreen": (186, 238, 192),
    "lightpink": (248, 194, 212),
}


def parse_color(value: Optional[str]) -> Optional[RGB]:
    """Return an RGB tuple for a named or hex colour value, or None if it is unrecognised."""
    if not value:
        return None
    name = value.strip().lower()
    if name in NAMED_COLORS:
        return NAMED_COLORS[name]
    digits = name.lstrip("#")
    if len(digits) == 3 and all(c in "0123456789abcdef" for c in digits):
        return (int(digits[0] * 2, 16), int(digits[1] * 2, 16), int(digits[2] * 2, 16))
    if len(digits) == 6 and all(c in "0123456789abcdef" for c in digits):
        return (int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16))
    return None


UNICODE_SUB_MAP: Dict[str, str] = {
    "₀": "0",
    "₁": "1",
    "₂": "2",
    "₃": "3",
    "₄": "4",
    "₅": "5",
    "₆": "6",
    "₇": "7",
    "₈": "8",
    "₉": "9",
    "₊": "+",
    "₋": "-",
    "₌": "=",
    "₍": "(",
    "₎": ")",
    "ₐ": "a",
    "ₑ": "e",
    "ₒ": "o",
    "ₓ": "x",
    "ₕ": "h",
    "ₖ": "k",
    "ₗ": "l",
    "ₘ": "m",
    "ₙ": "n",
    "ₚ": "p",
    "ₛ": "s",
    "ₜ": "t",
}
UNICODE_SUP_MAP: Dict[str, str] = {
    "⁰": "0",
    "¹": "1",
    "²": "2",
    "³": "3",
    "⁴": "4",
    "⁵": "5",
    "⁶": "6",
    "⁷": "7",
    "⁸": "8",
    "⁹": "9",
    "⁺": "+",
    "⁻": "-",
    "⁼": "=",
    "⁽": "(",
    "⁾": ")",
    "ⁿ": "n",
    "ⁱ": "i",
}
AUTO_SYMBOL_REPLACEMENTS = [
    ("<->", "↔"),
    ("->", "→"),
    ("<-", "←"),
    ("=>", "⇒"),
    ("+/-", "±"),
    ("!=", "≠"),
    ("<=", "≤"),
    (">=", "≥"),
]


def _apply_auto_symbols(text: str) -> str:
    """Return text with common operator and arrow shortcuts replaced by their symbols."""
    for src_tok, dst_tok in AUTO_SYMBOL_REPLACEMENTS:
        text = text.replace(src_tok, dst_tok)
    return text


@dataclass
class TextStyle:
    """Ink and emphasis applied to a run of characters."""

    bold: bool = False
    italic: bool = False
    underline: bool = False
    strike: bool = False
    highlight: bool = False
    sub: bool = False
    sup: bool = False
    color: Optional[RGB] = None
    highlight_color: Optional[RGB] = None
    size: float = 1.0
    size_px: Optional[float] = None
    # A wrapped space can carry an exact width in x-heights.
    word_gap: Optional[float] = None
    pen: Optional[PenStyle] = None


def _sized(style: TextStyle, value: str) -> TextStyle:
    """Return a copy with a relative scale or an absolute lowercase height in pixels."""
    match = re.fullmatch(r"([0-9]*\.?[0-9]+)(%|em|px)?", value.strip().lower())
    if not match:
        raise ValueError("Use a positive text size such as 1.5, 150%, 1.5em or 24px.")
    amount = float(match[1])
    if match[2] == "%":
        amount /= 100
    if not math.isfinite(amount) or amount <= 0:
        raise ValueError("Text size must be positive and finite.")
    if match[2] == "px":
        return replace(style, size=1.0, size_px=amount)
    return replace(style, size=style.size * amount)


@dataclass
class StyledSpan:
    """A fragment of text that shares one style."""

    text: str
    style: TextStyle = field(default_factory=TextStyle)


@dataclass
class Block:
    """A paragraph, heading, list item or separator before line wrapping."""

    kind: str
    spans: List[StyledSpan] = field(default_factory=list)
    prefix: str = ""  # e.g. "1." for ordered lists


_PEN_TAG = re.compile(r"\[pen(?:=|\s+\w+=)[^\]\n]*\]|\[/pen\]", re.I)
_MD_INLINE_RE = re.compile(
    rf"({_PEN_TAG.pattern}|"
    r"\*\*.*?\*\*|__.*?__|~~.*?~~|==.*?==|<u>.*?</u>|<sub>.*?</sub>|<sup>.*?</sup>|~[^~\n]+?~|\^[^\^\n]+?\^|\*[^*\n]+?\*|`[^`\n]+?`|\[color=[^\]]+\].*?\[/color\]|\[size=[^\]]*\].*?\[/size\])",
    re.DOTALL | re.IGNORECASE,
)


def _pen_end(text, start):
    """Find the closing tag, allowing a nested pen to temporarily replace this one."""
    depth = 1
    for tag in _PEN_TAG.finditer(text, start):
        depth += -1 if tag[0][1] == "/" else 1
        if depth == 0:
            return tag
        if depth > 32:
            raise ValueError("Too many nested pen tags.")
    raise ValueError("Close each pen tag with [/pen] on the same line.")


def _parse_pen(spec, parent):
    """Read a built-in pen and numeric overrides without opening files from markup."""
    parts = spec.split()
    updates = {}
    if parts[0].startswith("="):
        model = parts.pop(0)[1:]
        if model not in MODELS:
            raise ValueError(f"Unknown pen {model!r}. Choose from {', '.join(MODELS)}.")
        updates["model"] = model
    for part in parts:
        key, sep, raw = part.partition("=")
        if not sep or key not in (
            "stroke_width",
            "ink_flow",
            "pressure_gain",
            "nib_angle_deg",
            "motion_speed",
        ):
            raise ValueError(f"Unknown inline pen setting {part!r}.")
        if key in updates:
            raise ValueError(f"Set {key} only once per pen tag.")
        try:
            value = float(raw)
        except ValueError as exc:
            raise ValueError(f"Use a number for {key}.") from exc
        if not math.isfinite(value):
            raise ValueError(f"{key} must be finite.")
        if key == "stroke_width" and not 0 < value <= 48:
            raise ValueError("stroke_width must be in (0, 48] px.")
        updates[key] = value
    return replace(parent or PenStyle(), **updates)


def _parse_markdown_inline(text: str, base_style: Optional[TextStyle] = None) -> List[StyledSpan]:
    """Return styled spans for text, inheriting base_style inside nested emphasis."""
    style = replace(base_style) if base_style else TextStyle()
    spans: List[StyledSpan] = []
    pos = 0

    while match := _MD_INLINE_RE.search(text, pos):
        if match.start() > pos:
            spans.append(StyledSpan(text[pos : match.start()], replace(style)))
        token = match.group(0)
        lower = token.lower()

        if lower == "[/pen]":
            raise ValueError("Unexpected [/pen]. Open a pen tag on the same line.")
        if lower.startswith("[pen"):
            close = _pen_end(text, match.end())
            inner_style = replace(style, pen=_parse_pen(lower[4:-1], style.pen))
            spans.extend(_parse_markdown_inline(text[match.end() : close.start()], inner_style))
            pos = close.end()
            continue
        if token.startswith("**") and token.endswith("**"):
            inner_style = replace(style, bold=True)
            spans.extend(_parse_markdown_inline(token[2:-2], inner_style))
        elif token.startswith("__") and token.endswith("__"):
            inner_style = replace(style, underline=True)
            spans.extend(_parse_markdown_inline(token[2:-2], inner_style))
        elif token.startswith("~~") and token.endswith("~~"):
            inner_style = replace(style, strike=True)
            spans.extend(_parse_markdown_inline(token[2:-2], inner_style))
        elif token.startswith("==") and token.endswith("=="):
            inner_style = replace(style, highlight=True)
            spans.extend(_parse_markdown_inline(token[2:-2], inner_style))
        elif lower.startswith("<u>") and lower.endswith("</u>"):
            inner_style = replace(style, underline=True)
            spans.extend(_parse_markdown_inline(token[3:-4], inner_style))
        elif lower.startswith("<sub>") and lower.endswith("</sub>"):
            inner_style = replace(style, sub=True, sup=False)
            spans.extend(_parse_markdown_inline(token[5:-6], inner_style))
        elif lower.startswith("<sup>") and lower.endswith("</sup>"):
            inner_style = replace(style, sup=True, sub=False)
            spans.extend(_parse_markdown_inline(token[5:-6], inner_style))
        elif token.startswith("~") and token.endswith("~") and not token.startswith("~~"):
            inner_style = replace(style, sub=True, sup=False)
            spans.extend(_parse_markdown_inline(token[1:-1], inner_style))
        elif token.startswith("^") and token.endswith("^"):
            inner_style = replace(style, sup=True, sub=False)
            spans.extend(_parse_markdown_inline(token[1:-1], inner_style))
        elif token.startswith("*") and token.endswith("*"):
            inner_style = replace(style, italic=True)
            spans.extend(_parse_markdown_inline(token[1:-1], inner_style))
        elif token.startswith("`") and token.endswith("`"):
            inner_style = replace(style, color=style.color or (122, 34, 48))
            spans.extend(_parse_markdown_inline(token[1:-1], inner_style))
        elif lower.startswith("[size="):
            end_bracket = token.index("]")
            inner_style = _sized(style, token[6:end_bracket])
            spans.extend(_parse_markdown_inline(token[end_bracket + 1 : -7], inner_style))
        elif lower.startswith("[color=") and lower.endswith("[/color]"):
            end_bracket = token.find("]")
            color_name = token[7:end_bracket]
            color = parse_color(color_name)
            inner_style = replace(style, color=color if color else style.color)
            spans.extend(_parse_markdown_inline(token[end_bracket + 1 : -8], inner_style))
        pos = match.end()

    if pos < len(text):
        spans.append(StyledSpan(text[pos:], replace(style)))

    return [span for span in spans if span.text]


def parse_markdown(text: str) -> List[Block]:
    """Return a block for each line of Markdown text, including blank lines."""
    blocks: List[Block] = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line:
            blocks.append(Block("blank"))
        elif line in ("---", "***", "___"):
            blocks.append(Block("hr"))
        elif line.startswith("### "):
            blocks.append(Block("h3", _parse_markdown_inline(line[4:].strip())))
        elif line.startswith("## "):
            blocks.append(Block("h2", _parse_markdown_inline(line[3:].strip())))
        elif line.startswith("# "):
            blocks.append(Block("h1", _parse_markdown_inline(line[2:].strip())))
        elif line.startswith("> "):
            blocks.append(Block("quote", _parse_markdown_inline(line[2:].strip())))
        elif re.match(r"^[-*]\s+\[( |x|X)\]\s+", line):
            match = re.match(r"^[-*]\s+\[( |x|X)\]\s+(.*)$", line)
            if match:
                checked = match.group(1).lower() == "x"
                blocks.append(
                    Block("done" if checked else "todo", _parse_markdown_inline(match.group(2)))
                )
        elif re.match(r"^[-*]\s+", line):
            body = re.sub(r"^[-*]\s+", "", line)
            blocks.append(Block("bullet", _parse_markdown_inline(body)))
        elif re.match(r"^\d+\.\s+", line):
            match = re.match(r"^(\d+\.)\s+(.*)$", line)
            if match:
                blocks.append(
                    Block("bullet", _parse_markdown_inline(match.group(2)), prefix=match.group(1))
                )
        else:
            blocks.append(Block("text", _parse_markdown_inline(line)))
    return blocks


def _parse_inline_css(
    style_str: str,
) -> Tuple[Optional[RGB], Optional[RGB], bool, bool, bool, bool]:
    """Return foreground, background and emphasis flags extracted from style_str."""
    foreground: Optional[RGB] = None
    background: Optional[RGB] = None
    bold = False
    italic = False
    underline = False
    strike = False
    for declaration in style_str.split(";"):
        if ":" not in declaration:
            continue
        property_name, value = declaration.split(":", 1)
        property_name, value = property_name.strip().lower(), value.strip().lower()
        if property_name == "color":
            foreground = parse_color(value)
        elif property_name in ("background", "background-color"):
            background = parse_color(value)
        elif property_name == "font-weight" and (
            "bold" in value or value in ("600", "700", "800", "900")
        ):
            bold = True
        elif property_name == "font-style" and "italic" in value:
            italic = True
        elif property_name == "text-decoration":
            if "underline" in value:
                underline = True
            if "line-through" in value:
                strike = True
    return foreground, background, bold, italic, underline, strike


class _HandwritingHTMLParser(HTMLParser):
    """Collect the subset of HTML that can be expressed as handwritten blocks."""

    def __init__(self) -> None:
        """Start a new document with an empty block list and the default text style."""
        super().__init__(convert_charrefs=True)
        self.blocks: List[Block] = []
        self.style_stack: List[TextStyle] = [TextStyle()]
        self.cur_kind: str = "text"
        self.cur_prefix: str = ""
        self.cur_spans: List[StyledSpan] = []
        self.ol_index: int = 0
        self.in_ol: bool = False

    def _flush(self, add_blank: bool = False) -> None:
        """Finish the current block and optionally append a blank line when add_blank is set."""
        combined = "".join(sp.text for sp in self.cur_spans).strip()
        if combined:
            self.blocks.append(Block(self.cur_kind, self.cur_spans, prefix=self.cur_prefix))
            if add_blank:
                self.blocks.append(Block("blank"))
        self.cur_spans = []
        self.cur_kind = "text"
        self.cur_prefix = ""

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        """Apply the opening tag and its attrs to the block or inline style."""
        name = tag.lower()
        attributes = {k.lower(): (v or "") for k, v in attrs}
        style = replace(self.style_stack[-1])
        if name == "font" and "size" in attributes:
            style = _sized(style, attributes["size"])
        for declaration in attributes.get("style", "").split(";"):
            key, _, value = declaration.partition(":")
            if key.strip().lower() == "font-size":
                style = _sized(style, value)

        if name in ("h1", "h2", "h3"):
            self._flush()
            self.cur_kind = name
            self.style_stack.append(style)
        elif name == "p":
            self._flush()
            self.cur_kind = "text"
            self.style_stack.append(style)
        elif name == "blockquote":
            self._flush()
            self.cur_kind = "quote"
            self.style_stack.append(style)
        elif name == "ol":
            self._flush()
            self.in_ol = True
            self.ol_index = 0
        elif name == "ul":
            self._flush()
            self.in_ol = False
        elif name == "li":
            self._flush()
            self.cur_kind = "bullet"
            if self.in_ol:
                self.ol_index += 1
                self.cur_prefix = f"{self.ol_index}."
            self.style_stack.append(style)
        elif name == "br":
            self._flush()
        elif name == "hr":
            self._flush()
            self.blocks.append(Block("hr"))
        elif name in ("b", "strong"):
            style.bold = True
            self.style_stack.append(style)
        elif name in ("i", "em"):
            style.italic = True
            self.style_stack.append(style)
        elif name == "u":
            style.underline = True
            self.style_stack.append(style)
        elif name in ("s", "del", "strike"):
            style.strike = True
            self.style_stack.append(style)
        elif name == "sub":
            style.sub = True
            style.sup = False
            self.style_stack.append(style)
        elif name == "sup":
            style.sup = True
            style.sub = False
            self.style_stack.append(style)
        elif name == "mark":
            style.highlight = True
            if "style" in attributes:
                _, background, *_ = _parse_inline_css(attributes["style"])
                if background:
                    style.highlight_color = background
            self.style_stack.append(style)
        elif name in ("span", "font"):
            if name == "font" and "color" in attributes:
                color = parse_color(attributes["color"])
                if color:
                    style.color = color
            if "style" in attributes:
                foreground, background, bold, italic, underline, strike = _parse_inline_css(
                    attributes["style"]
                )
                if foreground:
                    style.color = foreground
                if background:
                    style.highlight = True
                    style.highlight_color = background
                if bold:
                    style.bold = True
                if italic:
                    style.italic = True
                if underline:
                    style.underline = True
                if strike:
                    style.strike = True
            self.style_stack.append(style)

    def handle_endtag(self, tag: str) -> None:
        """Finish the block or restore the style that was active before tag opened."""
        name = tag.lower()
        if name in ("h1", "h2", "h3"):
            self._flush(add_blank=False)
            if len(self.style_stack) > 1:
                self.style_stack.pop()
        elif name == "p":
            self._flush(add_blank=True)
            if len(self.style_stack) > 1:
                self.style_stack.pop()
        elif name == "blockquote":
            self._flush(add_blank=True)
            if len(self.style_stack) > 1:
                self.style_stack.pop()
        elif name == "li":
            self._flush(add_blank=False)
            if len(self.style_stack) > 1:
                self.style_stack.pop()
        elif name in ("ul", "ol"):
            self._flush(add_blank=True)
            self.in_ol = False
        elif name in (
            "b",
            "strong",
            "i",
            "em",
            "u",
            "s",
            "del",
            "strike",
            "sub",
            "sup",
            "mark",
            "span",
            "font",
        ):
            if len(self.style_stack) > 1:
                self.style_stack.pop()

    def handle_data(self, data: str) -> None:
        """Append the character data to the current block in the active style."""
        cleaned = re.sub(r"\s+", " ", data)
        if not cleaned:
            return
        if not self.cur_spans:
            cleaned = cleaned.lstrip()
        if cleaned:
            self.cur_spans.append(StyledSpan(cleaned, replace(self.style_stack[-1])))

    def get_blocks(self) -> List[Block]:
        """Finish any pending text and return the collected blocks."""
        self._flush()
        while self.blocks and self.blocks[-1].kind == "blank":
            self.blocks.pop()
        return self.blocks


def parse_html(text: str) -> List[Block]:
    """Return handwritten blocks parsed from an HTML text fragment."""
    parser = _HandwritingHTMLParser()
    # HTMLParser decodes character references once, after identifying the tags.
    parser.feed(text)
    parser.close()
    return parser.get_blocks()


def parse_input(text: str, fmt: str = "auto") -> List[Block]:
    """Return blocks for text in fmt, detecting Markdown or HTML in auto mode."""
    mode = fmt.lower()
    if mode == "plain":
        return [
            Block("blank") if not line.strip() else Block("text", [StyledSpan(line.strip())])
            for line in text.replace("\r\n", "\n").split("\n")
        ]
    if mode == "html":
        return parse_html(text)
    if mode == "markdown":
        return parse_markdown(text)
    # Inline tags such as <u> can also occur inside Markdown.
    has_block_html = bool(
        re.search(r"<(html|body|div|p|h[1-6]|ul|ol|li|blockquote|br|hr)\b", text, re.I)
    )
    has_markdown = bool(
        re.search(
            r"(^#{1,3}\s|\*\*|==|\[(?:color=|size=|pen[= ])|~~|^\s*[-*]\s)", text, re.M | re.I
        )
    )
    if has_block_html:
        return parse_html(text)
    if re.search(r"<(b|strong|i|em|u|s|del|mark|span|font)\b", text, re.I) and not has_markdown:
        return parse_html(text)
    return parse_markdown(text)
