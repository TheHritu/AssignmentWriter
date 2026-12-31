"""Letter handwriting shapes and pen settings."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

# Callers can parse markup and generate paper directly through a style module.
from ._markup import (  # noqa: F401
    AUTO_SYMBOL_REPLACEMENTS,
    NAMED_COLORS,
    UNICODE_SUB_MAP,
    UNICODE_SUP_MAP,
    Block,
    StyledSpan,
    TextStyle,
    parse_color,
    parse_html,
    parse_input,
    parse_markdown,
)
from ._ruled import (  # noqa: F401
    RGB,
    THEMES,
    Glyph,
    Point,
    RuledEngine,
    Stroke,
    _draw_variable_width_stroke,
    catmull_rom_spline,
    generate_ruled_paper,
)
from ._ruled import RenderOptions as RuledOptions


@dataclass
class RenderOptions(RuledOptions):
    """Default page geometry and pen settings for the Letter hand."""

    x_height: float = 16.5
    line_spacing: float = 58.0
    top_margin: float = 210.0
    left_margin: float = 165.0
    right_margin: float = 175.0
    slant_deg: float = 5.5
    stroke_width: float = 2.45
    letter_spacing: float = -0.02
    word_spacing: float = 1.14
    tremor_amplitude: float = 0.018


# fmt: off
def _build_glyphs() -> Dict[str, Glyph]:
    """Return the Letter hand's stroke paths and spacing by character."""
    g: Dict[str, Glyph] = {}

    # Lowercase
    g["a"] = Glyph(strokes=[[(0.02, 0.10), (0.26, 0.48), (0.56, 0.72), (0.72, 0.62), (0.42, 0.70), (0.14, 0.40), (0.20, 0.06), (0.50, 0.06), (0.74, 0.44), (0.78, 0.68), (0.76, 0.18), (0.86, 0.06), (1.06, 0.14)]], advance=1.02, connect_prev=True, connect_next=True)
    g["b"] = Glyph(strokes=[[(0.02, 0.10), (0.22, 0.92), (0.36, 2.08), (0.24, 1.00), (0.18, 0.06), (0.34, 0.56), (0.62, 0.74), (0.76, 0.46), (0.62, 0.08), (0.36, 0.02), (0.22, 0.14)]], advance=0.88, connect_prev=True, connect_next=False)
    g["c"] = Glyph(strokes=[[(0.02, 0.12), (0.28, 0.48), (0.58, 0.74), (0.72, 0.64), (0.42, 0.72), (0.16, 0.42), (0.20, 0.10), (0.50, 0.02), (0.82, 0.08), (1.00, 0.16)]], advance=0.92, connect_prev=True, connect_next=True)
    g["d"] = Glyph(strokes=[[(0.02, 0.10), (0.26, 0.48), (0.54, 0.72), (0.68, 0.64), (0.38, 0.70), (0.14, 0.40), (0.20, 0.06), (0.52, 0.10), (0.70, 0.62), (0.82, 2.10), (0.74, 1.02), (0.76, 0.10), (0.90, 0.06), (1.10, 0.16)]], advance=1.04, connect_prev=True, connect_next=True)
    g["e"] = Glyph(strokes=[[(0.02, 0.14), (0.34, 0.31), (0.66, 0.53), (0.64, 0.75), (0.38, 0.78), (0.14, 0.46), (0.21, 0.12), (0.48, 0.02), (0.76, 0.08), (0.89, 0.18)]], advance=0.92, connect_prev=True, connect_next=True)
    g["f"] = Glyph(strokes=[[(0.68, 1.72), (0.52, 1.91), (0.34, 1.81), (0.23, 1.28), (0.22, 0.37), (0.18, -0.34), (0.11, -0.68), (0.02, -0.73)]], delayed=[[(0.04, 0.90), (0.38, 0.96), (0.74, 0.94)]], advance=0.74, connect_prev=False, connect_next=False)
    g["g"] = Glyph(strokes=[[(0.02, 0.10), (0.24, 0.48), (0.50, 0.72), (0.66, 0.62), (0.36, 0.70), (0.14, 0.40), (0.22, 0.06), (0.52, 0.10), (0.68, 0.56), (0.66, 0.70), (0.56, -0.22), (0.42, -1.04), (0.22, -1.14), (0.10, -0.90), (0.26, -0.44), (0.58, -0.02)]], advance=0.88, connect_prev=True, connect_next=False)
    g["h"] = Glyph(strokes=[[(0.02, 0.10), (0.22, 0.94), (0.36, 2.08), (0.26, 0.98), (0.18, 0.06), (0.30, 0.50), (0.56, 0.72), (0.72, 0.56), (0.72, 0.12), (0.82, 0.04), (1.04, 0.16)]], advance=0.98, connect_prev=True, connect_next=True)
    g["i"] = Glyph(strokes=[[(0.02, 0.10), (0.20, 0.46), (0.28, 0.72), (0.24, 0.18), (0.34, 0.04), (0.56, 0.14)]], delayed=[[(0.34, 1.24), (0.40, 1.30)]], advance=0.52, connect_prev=True, connect_next=True, has_dot_strokes=True)
    g["j"] = Glyph(strokes=[[(0.02, 0.10), (0.22, 0.46), (0.34, 0.72), (0.30, -0.18), (0.18, -1.06), (0.04, -1.14), (-0.06, -0.88)]], delayed=[[(0.40, 1.24), (0.46, 1.30)]], advance=0.52, connect_prev=True, connect_next=False, has_dot_strokes=True)
    g["k"] = Glyph(strokes=[[(0.02, 0.10), (0.20, 0.92), (0.34, 2.08), (0.24, 0.98), (0.18, 0.06)], [(0.70, 0.78), (0.40, 0.48), (0.20, 0.36), (0.50, 0.18), (0.78, 0.04), (1.00, 0.16)]], advance=0.92, connect_prev=True, connect_next=True)
    g["l"] = Glyph(strokes=[[(0.02, 0.10), (0.31, 0.95), (0.38, 1.94), (0.23, 1.16), (0.21, 0.24), (0.34, 0.04), (0.55, 0.15)]], advance=0.56, connect_prev=True, connect_next=True)
    g["m"] = Glyph(strokes=[[(0.02, 0.10), (0.16, 0.50), (0.22, 0.70), (0.18, 0.08), (0.30, 0.50), (0.52, 0.72), (0.64, 0.54), (0.62, 0.08), (0.74, 0.50), (0.98, 0.72), (1.12, 0.54), (1.12, 0.10), (1.24, 0.04), (1.46, 0.16)]], advance=1.38, connect_prev=True, connect_next=True)
    g["n"] = Glyph(strokes=[[(0.02, 0.10), (0.16, 0.50), (0.24, 0.70), (0.20, 0.08), (0.32, 0.50), (0.56, 0.72), (0.72, 0.54), (0.72, 0.10), (0.86, 0.04), (1.08, 0.16)]], advance=1.00, connect_prev=True, connect_next=True)
    g["o"] = Glyph(strokes=[[(0.02, 0.10), (0.22, 0.52), (0.48, 0.72), (0.22, 0.62), (0.14, 0.30), (0.28, 0.04), (0.56, 0.04), (0.74, 0.34), (0.68, 0.64), (0.48, 0.72), (0.72, 0.54), (0.94, 0.48)]], advance=0.92, connect_prev=True, connect_next=True, high_exit=True)
    g["p"] = Glyph(strokes=[[(0.15, 0.77), (0.13, 0.19), (0.16, -0.53), (0.10, -0.89)], [(0.14, 0.45), (0.40, 0.78), (0.70, 0.70), (0.74, 0.37), (0.56, 0.09), (0.28, 0.04), (0.14, 0.14)]], advance=0.88, connect_prev=False, connect_next=False)
    g["q"] = Glyph(strokes=[[(0.64, 0.64), (0.42, 0.76), (0.18, 0.58), (0.14, 0.24), (0.30, 0.04), (0.56, 0.10), (0.68, 0.54), (0.62, -0.24), (0.54, -1.14), (0.80, -0.86)]], advance=0.88, connect_prev=False, connect_next=False)
    # short r
    g["r"] = Glyph(strokes=[[(0.02, 0.10), (0.16, 0.50), (0.24, 0.74), (0.20, 0.24), (0.22, 0.06), (0.28, 0.48), (0.44, 0.72), (0.66, 0.66), (0.86, 0.58)]], advance=0.82, connect_prev=True, connect_next=True, high_exit=True)
    # trailing s
    g["s"] = Glyph(strokes=[[(0.02, 0.10), (0.28, 0.44), (0.50, 0.74), (0.62, 0.66), (0.36, 0.72), (0.22, 0.52), (0.48, 0.30), (0.62, 0.10), (0.38, 0.02), (0.18, 0.08), (0.54, 0.08), (1.06, 0.16)]], advance=0.92, connect_prev=True, connect_next=True)
    # long t crossbar
    g["t"] = Glyph(strokes=[[(0.02, 0.10), (0.20, 0.72), (0.34, 1.56), (0.28, 0.72), (0.24, 0.14), (0.38, 0.02), (0.66, 0.12), (0.86, 0.16)]], delayed=[[(0.02, 1.06), (0.44, 1.12), (0.98, 1.18)]], advance=0.76, connect_prev=True, connect_next=True)
    g["u"] = Glyph(strokes=[[(0.02, 0.10), (0.16, 0.50), (0.22, 0.70), (0.18, 0.24), (0.32, 0.04), (0.56, 0.10), (0.72, 0.50), (0.76, 0.70), (0.72, 0.22), (0.80, 0.04), (1.02, 0.16)]], advance=0.98, connect_prev=True, connect_next=True)
    g["v"] = Glyph(strokes=[[(0.02, 0.10), (0.18, 0.50), (0.22, 0.70), (0.32, 0.28), (0.46, 0.04), (0.66, 0.40), (0.80, 0.70), (0.96, 0.56)]], advance=0.90, connect_prev=True, connect_next=True, high_exit=True)
    g["w"] = Glyph(strokes=[[(0.02, 0.10), (0.16, 0.50), (0.20, 0.70), (0.28, 0.26), (0.40, 0.04), (0.58, 0.38), (0.66, 0.62), (0.78, 0.28), (0.90, 0.04), (1.08, 0.38), (1.22, 0.70), (1.36, 0.56)]], advance=1.30, connect_prev=True, connect_next=True, high_exit=True)
    g["x"] = Glyph(strokes=[[(0.12, 0.72), (0.44, 0.36), (0.74, 0.04)], [(0.74, 0.72), (0.42, 0.36), (0.12, 0.04)]], advance=0.84, connect_prev=False, connect_next=False)
    g["y"] = Glyph(strokes=[[(0.02, 0.10), (0.16, 0.50), (0.22, 0.70), (0.28, 0.28), (0.46, 0.06), (0.66, 0.38), (0.76, 0.70), (0.64, -0.02), (0.46, -0.96), (0.28, -1.16), (0.12, -0.96)]], advance=0.90, connect_prev=True, connect_next=False)
    g["z"] = Glyph(strokes=[[(0.12, 0.72), (0.46, 0.74), (0.72, 0.70), (0.40, 0.36), (0.12, 0.06), (0.48, 0.02), (0.82, 0.06)]], advance=0.84, connect_prev=False, connect_next=False)

    g["A"] = Glyph(strokes=[[(0.07, 0.06), (0.24, 0.43), (0.69, 1.89), (0.80, 2.00), (0.96, 1.05), (1.10, 0.10), (1.25, 0.05)], [(0.23, 0.74), (0.62, 0.84), (1.10, 0.86)]], advance=1.34, connect_prev=False, connect_next=False)
    g["B"] = Glyph(strokes=[[(0.22, 2.08), (0.18, 1.10), (0.16, 0.04), (0.30, 0.04)], [(0.06, 1.92), (0.42, 2.20), (0.88, 2.12), (0.96, 1.66), (0.74, 1.24), (0.36, 1.16), (0.82, 1.08), (1.02, 0.64), (0.84, 0.10), (0.40, 0.00), (0.06, 0.22)]], advance=1.18, connect_prev=False, connect_next=False)
    g["C"] = Glyph(strokes=[[(0.96, 1.92), (0.74, 2.20), (0.36, 2.06), (0.12, 1.38), (0.14, 0.56), (0.38, 0.06), (0.76, 0.02), (1.04, 0.26)]], advance=1.16, connect_prev=False, connect_next=False)
    g["D"] = Glyph(strokes=[[(0.32, 2.14), (0.24, 1.08), (0.20, 0.06), (0.06, 0.12), (0.24, 0.00), (0.68, 0.08), (1.02, 0.58), (1.08, 1.36), (0.90, 2.04), (0.50, 2.20), (0.14, 1.96)]], advance=1.22, connect_prev=False, connect_next=False)
    g["E"] = Glyph(strokes=[[(0.92, 1.94), (0.66, 2.20), (0.30, 2.06), (0.18, 1.62), (0.38, 1.24), (0.70, 1.22), (0.36, 1.18), (0.10, 0.72), (0.20, 0.14), (0.62, 0.00), (0.98, 0.22)]], advance=1.12, connect_prev=False, connect_next=False)
    g["F"] = Glyph(strokes=[[(0.06, 1.96), (0.42, 2.16), (0.76, 2.06), (1.14, 2.24)], [(0.52, 2.12), (0.42, 1.14), (0.32, 0.16), (0.18, 0.00), (0.06, 0.16)], [(0.16, 1.14), (0.58, 1.20), (0.86, 1.16)]], advance=1.14, connect_prev=False, connect_next=False)
    g["G"] = Glyph(strokes=[[(0.94, 1.92), (0.70, 2.20), (0.32, 2.06), (0.12, 1.38), (0.16, 0.56), (0.40, 0.06), (0.78, 0.04), (1.02, 0.42), (1.00, 0.96), (0.68, 0.98)]], advance=1.18, connect_prev=False, connect_next=False)
    g["H"] = Glyph(strokes=[[(0.06, 1.92), (0.28, 2.16), (0.22, 1.08), (0.18, 0.04)], [(0.96, 2.16), (0.90, 1.08), (0.86, 0.04), (1.06, 0.16)], [(0.18, 1.06), (0.60, 1.16), (0.98, 1.12)]], advance=1.22, connect_prev=False, connect_next=False)
    g["I"] = Glyph(strokes=[[(0.08, 1.88), (0.38, 2.18), (0.84, 2.14), (0.62, 2.14), (0.50, 1.26), (0.38, 0.24), (0.18, 0.00), (0.04, 0.18), (0.32, 0.02), (0.74, 0.08)]], advance=0.96, connect_prev=False, connect_next=False)
    g["J"] = Glyph(strokes=[[(0.24, 2.06), (0.62, 2.18), (0.96, 2.12), (0.74, 2.12), (0.68, 1.04), (0.62, -0.44), (0.48, -1.04), (0.22, -1.08), (0.08, -0.70), (0.28, -0.18), (0.68, 0.12)]], advance=1.08, connect_prev=False, connect_next=False)
    g["K"] = Glyph(strokes=[[(0.10, 1.94), (0.28, 2.18), (0.24, 1.10), (0.20, 0.04)], [(0.98, 2.14), (0.62, 1.56), (0.26, 1.12), (0.58, 0.64), (0.90, 0.06), (1.12, 0.14)]], advance=1.22, connect_prev=False, connect_next=False)
    g["L"] = Glyph(strokes=[[(0.68, 2.04), (0.50, 2.20), (0.32, 1.96), (0.24, 1.12), (0.18, 0.22), (0.06, 0.06), (0.28, 0.00), (0.68, 0.06), (1.02, 0.18)]], advance=1.14, connect_prev=False, connect_next=False)
    g["M"] = Glyph(strokes=[[(0.04, 0.12), (0.18, 0.06), (0.32, 1.10), (0.42, 2.16), (0.56, 1.38), (0.74, 0.44), (0.94, 1.38), (1.18, 2.16), (1.22, 1.10), (1.26, 0.08), (1.44, 0.14)]], advance=1.56, connect_prev=False, connect_next=False)
    g["N"] = Glyph(strokes=[[(0.04, 0.16), (0.18, 0.06), (0.28, 1.14), (0.34, 2.16), (0.60, 1.14), (0.88, 0.06), (0.98, 1.12), (1.06, 2.16)]], advance=1.24, connect_prev=False, connect_next=False)
    g["O"] = Glyph(strokes=[[(0.84, 1.98), (0.56, 2.20), (0.24, 1.90), (0.10, 1.10), (0.20, 0.28), (0.52, 0.00), (0.88, 0.28), (1.02, 1.12), (0.88, 1.92), (0.60, 2.16), (0.44, 1.96)]], advance=1.18, connect_prev=False, connect_next=False)
    g["P"] = Glyph(strokes=[[(0.24, 2.10), (0.20, 1.06), (0.16, 0.04), (0.34, 0.04)], [(0.06, 1.92), (0.46, 2.20), (0.92, 2.08), (1.02, 1.62), (0.80, 1.18), (0.40, 1.08), (0.24, 1.14)]], advance=1.14, connect_prev=False, connect_next=False)
    g["Q"] = Glyph(strokes=[[(0.84, 1.98), (0.56, 2.20), (0.24, 1.90), (0.10, 1.10), (0.20, 0.28), (0.52, 0.00), (0.88, 0.28), (1.02, 1.12), (0.88, 1.92), (0.60, 2.16)], [(0.58, 0.42), (0.82, 0.14), (1.08, -0.02), (1.22, 0.14)]], advance=1.28, connect_prev=False, connect_next=False)
    g["R"] = Glyph(strokes=[[(0.24, 2.10), (0.20, 1.06), (0.16, 0.04)], [(0.06, 1.92), (0.46, 2.20), (0.92, 2.08), (1.00, 1.64), (0.76, 1.20), (0.34, 1.12), (0.64, 0.68), (0.94, 0.06), (1.14, 0.14)]], advance=1.22, connect_prev=False, connect_next=False)
    g["S"] = Glyph(strokes=[[(0.94, 1.96), (0.72, 2.20), (0.36, 2.06), (0.22, 1.64), (0.42, 1.24), (0.80, 0.94), (0.94, 0.46), (0.70, 0.04), (0.32, 0.02), (0.08, 0.28), (0.22, 0.20)]], advance=1.10, connect_prev=False, connect_next=False)
    g["T"] = Glyph(strokes=[[(0.04, 1.91), (0.38, 2.02), (0.74, 2.00), (1.17, 2.04)], [(0.59, 2.01), (0.54, 1.12), (0.52, 0.22), (0.58, 0.04), (0.76, 0.10)]], advance=1.18, connect_prev=False, connect_next=False)
    g["U"] = Glyph(strokes=[[(0.08, 2.02), (0.22, 2.16), (0.18, 1.12), (0.20, 0.36), (0.42, 0.02), (0.76, 0.12), (0.92, 0.68), (0.96, 1.88), (0.96, 2.16), (0.92, 1.10), (0.90, 0.12), (1.06, 0.12)]], advance=1.22, connect_prev=False, connect_next=False)
    g["V"] = Glyph(strokes=[[(0.06, 2.02), (0.18, 2.16), (0.38, 1.06), (0.58, 0.02), (0.84, 1.08), (1.06, 2.16)]], advance=1.20, connect_prev=False, connect_next=False)
    g["W"] = Glyph(strokes=[[(0.06, 2.02), (0.16, 2.16), (0.30, 1.04), (0.42, 0.04), (0.64, 0.96), (0.78, 1.80), (0.92, 0.92), (1.04, 0.04), (1.24, 1.08), (1.42, 2.16)]], advance=1.54, connect_prev=False, connect_next=False)
    g["X"] = Glyph(strokes=[[(0.10, 2.14), (0.56, 1.08), (0.96, 0.04)], [(0.96, 2.14), (0.54, 1.10), (0.10, 0.04)]], advance=1.14, connect_prev=False, connect_next=False)
    g["Y"] = Glyph(strokes=[[(0.08, 2.02), (0.20, 2.14), (0.32, 1.38), (0.52, 0.94), (0.76, 1.14), (0.94, 2.14), (0.88, 1.14), (0.72, -0.34), (0.54, -1.04), (0.26, -1.08), (0.18, -0.66), (0.42, -0.14), (0.86, 0.14)]], advance=1.10, connect_prev=False, connect_next=False)
    g["Z"] = Glyph(strokes=[[(0.10, 1.98), (0.46, 2.18), (0.96, 2.14), (0.56, 1.12), (0.14, 0.10), (0.56, 0.02), (1.04, 0.10)]], advance=1.16, connect_prev=False, connect_next=False)

    # Digits
    g["0"] = Glyph(strokes=[[(0.58, 1.92), (0.30, 1.96), (0.12, 1.24), (0.18, 0.34), (0.46, 0.00), (0.78, 0.32), (0.88, 1.14), (0.74, 1.84), (0.48, 1.96)]], advance=1.02, connect_prev=False, connect_next=False)
    g["1"] = Glyph(strokes=[[(0.18, 1.62), (0.48, 1.96), (0.44, 0.94), (0.40, 0.02)], [(0.14, 0.02), (0.44, 0.02), (0.72, 0.04)]], advance=0.84, connect_prev=False, connect_next=False)
    g["2"] = Glyph(strokes=[[(0.14, 1.64), (0.38, 1.96), (0.72, 1.86), (0.78, 1.38), (0.50, 0.72), (0.10, 0.04), (0.52, 0.02), (0.88, 0.08)]], advance=1.00, connect_prev=False, connect_next=False)
    g["3"] = Glyph(strokes=[[(0.16, 1.72), (0.44, 1.98), (0.76, 1.82), (0.76, 1.34), (0.42, 1.06), (0.76, 0.88), (0.82, 0.34), (0.52, 0.00), (0.18, 0.12), (0.10, 0.32)]], advance=0.98, connect_prev=False, connect_next=False)
    g["4"] = Glyph(strokes=[[(0.68, 1.94), (0.36, 1.18), (0.08, 0.60), (0.54, 0.62), (0.88, 0.64)], [(0.68, 1.94), (0.62, 0.98), (0.58, 0.02)]], advance=1.00, connect_prev=False, connect_next=False)
    g["5"] = Glyph(strokes=[[(0.80, 1.94), (0.44, 1.94), (0.20, 1.92), (0.16, 1.16), (0.48, 1.24), (0.78, 0.98), (0.80, 0.40), (0.50, 0.00), (0.16, 0.12), (0.10, 0.28)]], advance=0.98, connect_prev=False, connect_next=False)
    g["6"] = Glyph(strokes=[[(0.74, 1.84), (0.48, 1.98), (0.20, 1.56), (0.14, 0.72), (0.28, 0.08), (0.60, 0.02), (0.80, 0.42), (0.68, 0.96), (0.36, 1.04), (0.16, 0.70)]], advance=0.98, connect_prev=False, connect_next=False)
    g["7"] = Glyph(strokes=[[(0.12, 1.92), (0.50, 1.96), (0.84, 1.94), (0.58, 1.06), (0.28, 0.02)]], advance=0.96, connect_prev=False, connect_next=False)
    g["8"] = Glyph(strokes=[[(0.66, 1.88), (0.44, 1.98), (0.20, 1.72), (0.30, 1.24), (0.68, 0.88), (0.76, 0.34), (0.46, 0.00), (0.16, 0.28), (0.24, 0.82), (0.60, 1.22), (0.76, 1.64), (0.58, 1.94)]], advance=0.96, connect_prev=False, connect_next=False)
    g["9"] = Glyph(strokes=[[(0.76, 1.56), (0.58, 1.96), (0.26, 1.86), (0.16, 1.38), (0.36, 1.00), (0.68, 1.12), (0.78, 1.62), (0.66, 0.78), (0.50, 0.00)]], advance=0.96, connect_prev=False, connect_next=False)

    # Punctuation
    g["."] = Glyph.full_stops()
    g["…"] = Glyph.full_stops(3)
    g[","] = Glyph(strokes=[[(0.24, 0.18), (0.22, -0.06), (0.08, -0.36)]], advance=0.46, connect_prev=False, connect_next=False)
    g[";"] = Glyph(strokes=[[(0.24, 0.18), (0.22, -0.06), (0.08, -0.36)]], delayed=[[(0.28, 0.84), (0.30, 0.88)]], advance=0.48, connect_prev=False, connect_next=False, has_dot_strokes=True)
    g[":"] = Glyph(strokes=[[(0.22, 0.14), (0.24, 0.18)], [(0.26, 0.82), (0.28, 0.86)]], advance=0.46, connect_prev=False, connect_next=False, has_dot_strokes=True)
    g["!"] = Glyph(strokes=[[(0.30, 1.96), (0.26, 1.18), (0.24, 0.44)]], delayed=[[(0.22, 0.06), (0.24, 0.10)]], advance=0.52, connect_prev=False, connect_next=False, has_dot_strokes=True)
    g["?"] = Glyph(strokes=[[(0.12, 1.66), (0.34, 1.98), (0.68, 1.92), (0.74, 1.50), (0.46, 1.06), (0.34, 0.72), (0.34, 0.46)]], delayed=[[(0.32, 0.06), (0.34, 0.10)]], advance=0.86, connect_prev=False, connect_next=False, has_dot_strokes=True)
    g["'"] = Glyph(strokes=[[(0.22, 1.92), (0.16, 1.54), (0.10, 1.34)]], advance=0.38, connect_prev=False, connect_next=False)
    g['"'] = Glyph(strokes=[[(0.18, 1.92), (0.12, 1.54)], [(0.42, 1.92), (0.36, 1.54)]], advance=0.60, connect_prev=False, connect_next=False)
    g["-"] = Glyph(strokes=[[(0.10, 0.56), (0.36, 0.58), (0.62, 0.56)]], advance=0.72, connect_prev=False, connect_next=False)
    g["("] = Glyph(strokes=[[(0.40, 2.02), (0.18, 1.30), (0.16, 0.42), (0.34, -0.22)]], advance=0.68, connect_prev=False, connect_next=False)
    g[")"] = Glyph(strokes=[[(0.14, 2.02), (0.36, 1.30), (0.34, 0.42), (0.12, -0.22)]], advance=0.56, connect_prev=False, connect_next=False)
    g["/"] = Glyph(strokes=[[(0.10, -0.18), (0.42, 0.90), (0.72, 1.98)]], advance=0.82, connect_prev=False, connect_next=False)
    g["&"] = Glyph(strokes=[[(0.88, 0.14), (0.50, 0.86), (0.30, 1.60), (0.46, 1.98), (0.68, 1.76), (0.50, 1.24), (0.16, 0.62), (0.14, 0.14), (0.46, 0.00), (0.86, 0.34), (0.98, 0.80)]], advance=1.10, connect_prev=False, connect_next=False)
    g["+"] = Glyph(strokes=[[(0.12, 0.82), (0.46, 0.82), (0.80, 0.82)], [(0.46, 1.22), (0.46, 0.82), (0.46, 0.42)]], advance=0.92, connect_prev=False, connect_next=False)
    g["="] = Glyph(strokes=[[(0.12, 0.98), (0.46, 0.98), (0.80, 0.98)], [(0.12, 0.62), (0.46, 0.62), (0.80, 0.62)]], advance=0.92, connect_prev=False, connect_next=False)
    g["%"] = Glyph(strokes=[[(0.16, 0.06), (0.46, 0.96), (0.76, 1.88)], [(0.26, 1.74), (0.14, 1.56), (0.28, 1.38), (0.40, 1.56), (0.26, 1.74)], [(0.68, 0.56), (0.56, 0.38), (0.70, 0.20), (0.82, 0.38), (0.68, 0.56)]], advance=0.98, connect_prev=False, connect_next=False)
    g["<"] = Glyph(strokes=[[(0.72, 1.26), (0.16, 0.82), (0.72, 0.38)]], advance=0.86, connect_prev=False, connect_next=False)
    g[">"] = Glyph(strokes=[[(0.16, 1.26), (0.72, 0.82), (0.16, 0.38)]], advance=0.86, connect_prev=False, connect_next=False)
    g["*"] = Glyph(strokes=[[(0.44, 1.62), (0.44, 0.98)], [(0.18, 1.46), (0.70, 1.14)], [(0.70, 1.46), (0.18, 1.14)]], advance=0.86, connect_prev=False, connect_next=False)
    g["_"] = Glyph(strokes=[[(0.06, -0.10), (0.46, -0.10), (0.86, -0.10)]], advance=0.92, connect_prev=False, connect_next=False)

    # arrows, maths, greek, currency
    g["→"] = Glyph(strokes=[[(0.06, 0.72), (0.58, 0.72), (1.02, 0.72)], [(0.74, 1.00), (1.04, 0.72), (0.74, 0.44)]], advance=1.16, connect_prev=False, connect_next=False)
    g["←"] = Glyph(strokes=[[(1.02, 0.72), (0.52, 0.72), (0.06, 0.72)], [(0.34, 1.00), (0.04, 0.72), (0.34, 0.44)]], advance=1.16, connect_prev=False, connect_next=False)
    g["↔"] = Glyph(strokes=[[(0.08, 0.72), (0.58, 0.72), (1.06, 0.72)], [(0.32, 0.98), (0.06, 0.72), (0.32, 0.46)], [(0.82, 0.98), (1.08, 0.72), (0.82, 0.46)]], advance=1.20, connect_prev=False, connect_next=False)
    g["⇒"] = Glyph(strokes=[[(0.06, 0.84), (0.88, 0.84)], [(0.06, 0.60), (0.88, 0.60)], [(0.70, 1.04), (1.04, 0.72), (0.70, 0.40)]], advance=1.16, connect_prev=False, connect_next=False)
    g["↑"] = Glyph(strokes=[[(0.42, 0.14), (0.42, 1.48)], [(0.18, 1.18), (0.42, 1.52), (0.66, 1.18)]], advance=0.84, connect_prev=False, connect_next=False)
    g["↓"] = Glyph(strokes=[[(0.42, 1.50), (0.42, 0.16)], [(0.18, 0.46), (0.42, 0.12), (0.66, 0.46)]], advance=0.84, connect_prev=False, connect_next=False)
    g["°"] = Glyph(strokes=[[(0.28, 1.98), (0.14, 1.80), (0.28, 1.62), (0.42, 1.80), (0.28, 1.98)]], advance=0.52, connect_prev=False, connect_next=False)
    g["±"] = Glyph(strokes=[[(0.12, 1.02), (0.46, 1.02), (0.80, 1.02)], [(0.46, 1.38), (0.46, 0.66)], [(0.14, 0.34), (0.46, 0.34), (0.78, 0.34)]], advance=0.92, connect_prev=False, connect_next=False)
    g["×"] = Glyph(strokes=[[(0.16, 1.14), (0.46, 0.78), (0.76, 0.42)], [(0.76, 1.14), (0.46, 0.78), (0.16, 0.42)]], advance=0.90, connect_prev=False, connect_next=False)
    g["÷"] = Glyph(strokes=[[(0.12, 0.78), (0.46, 0.78), (0.80, 0.78)]], delayed=[[(0.44, 1.16), (0.46, 1.20)], [(0.44, 0.36), (0.46, 0.40)]], advance=0.92, connect_prev=False, connect_next=False, has_dot_strokes=True)
    g["≈"] = Glyph(strokes=[[(0.10, 0.96), (0.28, 1.10), (0.60, 0.88), (0.82, 1.02)], [(0.10, 0.62), (0.28, 0.76), (0.60, 0.54), (0.82, 0.68)]], advance=0.94, connect_prev=False, connect_next=False)
    g["≠"] = Glyph(strokes=[[(0.12, 0.98), (0.80, 0.98)], [(0.12, 0.62), (0.80, 0.62)], [(0.64, 1.36), (0.28, 0.24)]], advance=0.92, connect_prev=False, connect_next=False)
    g["≤"] = Glyph(strokes=[[(0.72, 1.34), (0.16, 0.92), (0.72, 0.50)], [(0.16, 0.26), (0.74, 0.26)]], advance=0.88, connect_prev=False, connect_next=False)
    g["≥"] = Glyph(strokes=[[(0.16, 1.34), (0.72, 0.92), (0.16, 0.50)], [(0.16, 0.26), (0.74, 0.26)]], advance=0.88, connect_prev=False, connect_next=False)
    g["∞"] = Glyph(strokes=[[(0.52, 0.66), (0.30, 0.96), (0.12, 0.66), (0.30, 0.36), (0.52, 0.66), (0.76, 0.96), (0.94, 0.66), (0.76, 0.36), (0.52, 0.66)]], advance=1.08, connect_prev=False, connect_next=False)
    g["√"] = Glyph(strokes=[[(0.06, 0.78), (0.24, 0.14), (0.48, 1.48), (0.86, 1.48)]], advance=0.94, connect_prev=False, connect_next=False)
    g["Δ"] = Glyph(strokes=[[(0.10, 0.08), (0.52, 1.78), (0.94, 0.08), (0.10, 0.08)]], advance=1.06, connect_prev=False, connect_next=False)
    g["π"] = Glyph(strokes=[[(0.08, 1.06), (0.50, 1.08), (0.92, 1.06)], [(0.32, 1.06), (0.26, 0.44), (0.18, 0.06)], [(0.68, 1.06), (0.64, 0.44), (0.72, 0.06), (0.86, 0.16)]], advance=1.00, connect_prev=False, connect_next=False)
    g["α"] = Glyph(strokes=[[(0.86, 1.00), (0.60, 0.36), (0.32, 0.02), (0.12, 0.38), (0.24, 0.96), (0.54, 0.88), (0.76, 0.24), (0.92, 0.04)]], advance=1.02, connect_prev=False, connect_next=False)
    g["β"] = Glyph(strokes=[[(0.18, -0.58), (0.26, 0.92), (0.48, 1.88), (0.76, 1.66), (0.64, 1.08), (0.36, 0.96), (0.74, 0.76), (0.74, 0.20), (0.44, 0.02), (0.22, 0.22)]], advance=0.92, connect_prev=False, connect_next=False)
    g["θ"] = Glyph(strokes=[[(0.52, 1.82), (0.22, 1.48), (0.14, 0.68), (0.32, 0.04), (0.64, 0.18), (0.78, 0.96), (0.64, 1.72), (0.42, 1.84)], [(0.16, 0.94), (0.46, 0.96), (0.76, 0.96)]], advance=0.92, connect_prev=False, connect_next=False)
    g["μ"] = Glyph(strokes=[[(0.16, -0.68), (0.22, 0.42), (0.26, 1.04), (0.24, 0.24), (0.46, 0.02), (0.72, 0.36), (0.76, 1.04), (0.72, 0.24), (0.86, 0.04)]], advance=0.98, connect_prev=False, connect_next=False)
    g["Ω"] = Glyph(strokes=[[(0.10, 0.10), (0.38, 0.10), (0.20, 0.72), (0.22, 1.46), (0.52, 1.82), (0.82, 1.46), (0.84, 0.72), (0.66, 0.10), (0.94, 0.10)]], advance=1.06, connect_prev=False, connect_next=False)
    g["Σ"] = Glyph(strokes=[[(0.84, 1.80), (0.14, 1.80), (0.56, 0.94), (0.12, 0.08), (0.86, 0.08)]], advance=0.98, connect_prev=False, connect_next=False)
    g["₹"] = Glyph(strokes=[[(0.14, 1.92), (0.88, 1.92)], [(0.14, 1.46), (0.88, 1.46)], [(0.26, 1.92), (0.62, 1.72), (0.56, 1.18), (0.18, 1.00), (0.76, 0.06)]], advance=0.98, connect_prev=False, connect_next=False)
    g["$"] = Glyph(strokes=[[(0.74, 1.66), (0.42, 1.84), (0.16, 1.54), (0.24, 1.14), (0.72, 0.80), (0.74, 0.32), (0.40, 0.12), (0.12, 0.38)], [(0.44, 2.08), (0.44, -0.14)]], advance=0.92, connect_prev=False, connect_next=False)
    g["€"] = Glyph(strokes=[[(0.82, 1.76), (0.46, 1.92), (0.18, 1.38), (0.18, 0.54), (0.48, 0.04), (0.84, 0.24)], [(0.08, 1.16), (0.68, 1.16)], [(0.08, 0.78), (0.64, 0.78)]], advance=0.96, connect_prev=False, connect_next=False)
    g["•"] = Glyph(strokes=[[(0.28, 0.68), (0.31, 0.71)]], advance=0.58, connect_prev=False, connect_next=False, has_dot_strokes=True)
    g["✓"] = Glyph(strokes=[[(0.12, 0.68), (0.34, 0.16), (0.86, 1.56)]], advance=0.96, connect_prev=False, connect_next=False)
    g["✗"] = Glyph(strokes=[[(0.14, 1.24), (0.74, 0.26)], [(0.74, 1.24), (0.14, 0.26)]], advance=0.88, connect_prev=False, connect_next=False)
    g["|"] = Glyph(strokes=[[(0.34, -0.22), (0.34, 0.90), (0.34, 2.02)]], advance=0.68, connect_prev=False, connect_next=False)
    g["–"] = g["-"]
    g["—"] = Glyph(strokes=[[(0.06, 0.56), (0.52, 0.58), (0.98, 0.56)]], advance=1.08, connect_prev=False, connect_next=False)
    g["’"] = g["'"]
    g["‘"] = g["'"]
    g["“"] = g['"']
    g["”"] = g['"']

    return g

CURSIVE_GLYPHS: Dict[str, Glyph] = _build_glyphs()

# Alternate forms share the base glyph's spacing.
GLYPH_VARIANTS: Dict[str, List[List[Point]]] = {
    "e": [
        [(0.02, 0.12), (0.30, 0.30), (0.60, 0.54), (0.64, 0.72), (0.38, 0.74), (0.16, 0.46), (0.20, 0.12), (0.48, 0.02), (0.80, 0.08), (1.00, 0.16)],
        [(0.02, 0.10), (0.26, 0.32), (0.54, 0.58), (0.60, 0.76), (0.34, 0.74), (0.16, 0.44), (0.22, 0.10), (0.50, 0.02), (0.82, 0.10), (0.98, 0.14)],
    ],
    "a": [
        [(0.02, 0.10), (0.26, 0.48), (0.56, 0.72), (0.72, 0.62), (0.42, 0.70), (0.14, 0.40), (0.20, 0.06), (0.50, 0.06), (0.74, 0.44), (0.78, 0.68), (0.76, 0.18), (0.86, 0.06), (1.06, 0.14)],
        [(0.02, 0.10), (0.24, 0.50), (0.52, 0.70), (0.68, 0.60), (0.40, 0.68), (0.14, 0.36), (0.24, 0.04), (0.54, 0.08), (0.72, 0.46), (0.76, 0.66), (0.74, 0.16), (0.88, 0.04), (1.04, 0.14)],
    ],
    "r": [
        [(0.02, 0.10), (0.16, 0.50), (0.24, 0.74), (0.20, 0.24), (0.22, 0.06), (0.28, 0.48), (0.44, 0.72), (0.66, 0.66), (0.86, 0.58)],
        [(0.02, 0.10), (0.16, 0.52), (0.24, 0.72), (0.20, 0.20), (0.30, 0.52), (0.48, 0.72), (0.68, 0.64), (0.88, 0.54)],
    ],
    "n": [
        [(0.02, 0.10), (0.16, 0.50), (0.24, 0.70), (0.20, 0.08), (0.32, 0.50), (0.56, 0.72), (0.72, 0.54), (0.72, 0.10), (0.86, 0.04), (1.08, 0.16)],
        [(0.02, 0.10), (0.18, 0.48), (0.26, 0.68), (0.22, 0.08), (0.34, 0.52), (0.58, 0.72), (0.74, 0.56), (0.74, 0.08), (0.88, 0.04), (1.06, 0.14)],
    ],
}


# fmt: on
class HandwritingEngine(RuledEngine):
    """Render closely joined letters with the Letter stroke set."""

    options_type = RenderOptions
    hand = "letter"
    default_theme = "stationery"
    glyphs = CURSIVE_GLYPHS
    variants = GLYPH_VARIANTS
