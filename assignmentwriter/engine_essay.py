"""Draw essay handwriting on plain exam paper."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field, replace
from typing import Dict, Iterator, List, Optional, Tuple

import numpy as np
from PIL import Image

from ._validation import validate_dimensions
from .pens.profiles import AdditionalPenConfig

Point = Tuple[float, float]
RGB = Tuple[int, int, int]


@dataclass(frozen=True)
class Glyph:
    """An essay letter's main strokes, entry and exit, dots and crossbars."""

    strokes: List[List[Point]]
    advance: float
    connect_in: bool = False
    connect_out: bool = False
    dots: List[Point] = field(default_factory=list)
    bars: List[List[Point]] = field(default_factory=list)
    entry_y: float = 0.14
    exit_y: float = 0.14


# fmt: off
def _build_alphabet() -> Dict[str, Glyph]:
    """Return the essay glyphs by character. The baseline is y = 0 and x-height is y = 1."""
    g: Dict[str, Glyph] = {}

    # Lowercase
    g["a"] = Glyph(
        strokes=[[(0.84, 0.72), (0.64, 0.96), (0.30, 0.84), (0.14, 0.44), (0.28, 0.06), (0.62, 0.08), (0.86, 0.46), (0.88, 0.90), (0.88, 0.16), (1.04, 0.08)]],
        advance=1.10, connect_in=False, connect_out=True, entry_y=0.22, exit_y=0.14,
    )
    g["b"] = Glyph(
        strokes=[[(0.06, 0.22), (0.28, 1.30), (0.36, 2.38), (0.24, 2.48), (0.16, 1.88), (0.20, 0.66), (0.28, 0.08), (0.58, 0.04), (0.84, 0.34), (0.82, 0.78), (0.62, 0.94), (0.40, 0.76), (0.54, 0.66), (0.94, 0.68)]],
        advance=1.02, connect_in=True, connect_out=True, entry_y=0.20, exit_y=0.66,
    )
    g["c"] = Glyph(
        strokes=[[(0.86, 0.78), (0.64, 0.98), (0.30, 0.82), (0.16, 0.40), (0.34, 0.05), (0.68, 0.06), (0.96, 0.22)]],
        advance=0.98, connect_in=False, connect_out=True, entry_y=0.22, exit_y=0.22,
    )
    g["d"] = Glyph(
        strokes=[[(0.82, 0.76), (0.58, 0.96), (0.26, 0.80), (0.14, 0.40), (0.30, 0.06), (0.62, 0.10), (0.84, 0.56), (0.96, 1.56), (1.00, 2.44), (0.88, 2.48), (0.84, 1.66), (0.88, 0.24), (1.06, 0.10)]],
        advance=1.12, connect_in=False, connect_out=True, entry_y=0.22, exit_y=0.14,
    )
    g["e"] = Glyph(
        strokes=[[(0.06, 0.22), (0.46, 0.46), (0.76, 0.76), (0.66, 0.98), (0.36, 0.94), (0.16, 0.58), (0.26, 0.10), (0.62, 0.05), (0.94, 0.24)]],
        advance=0.98, connect_in=True, connect_out=True, entry_y=0.22, exit_y=0.22,
    )
    # f with a long loop
    g["f"] = Glyph(
        strokes=[[(0.08, 0.26), (0.40, 1.28), (0.58, 2.26), (0.46, 2.52), (0.28, 2.18), (0.30, 0.98), (0.34, -0.58), (0.40, -1.96), (0.22, -2.30), (0.04, -1.86), (0.14, -0.96), (0.38, -0.04), (0.78, 0.22)]],
        advance=0.88, connect_in=True, connect_out=True, entry_y=0.26, exit_y=0.22,
    )
    # g with a deep loop
    g["g"] = Glyph(
        strokes=[[(0.84, 0.74), (0.62, 0.96), (0.30, 0.80), (0.14, 0.40), (0.28, 0.06), (0.62, 0.10), (0.86, 0.58), (0.88, 0.88), (0.88, -0.44), (0.82, -1.86), (0.56, -2.34), (0.22, -1.94), (0.24, -1.04), (0.64, -0.20), (1.02, 0.20)]],
        advance=1.08, connect_in=False, connect_out=True, entry_y=0.22, exit_y=0.20,
    )
    g["h"] = Glyph(
        strokes=[[(0.06, 0.22), (0.28, 1.28), (0.38, 2.38), (0.26, 2.48), (0.16, 1.84), (0.18, 0.48), (0.18, 0.06), (0.34, 0.68), (0.66, 0.96), (0.88, 0.68), (0.88, 0.16), (1.06, 0.12)]],
        advance=1.12, connect_in=True, connect_out=True, entry_y=0.22, exit_y=0.14,
    )
    g["i"] = Glyph(
        strokes=[[(0.06, 0.22), (0.28, 0.68), (0.34, 0.92), (0.28, 0.22), (0.40, 0.06), (0.64, 0.20)]],
        dots=[(0.38, 1.56)],
        advance=0.68, connect_in=True, connect_out=True, entry_y=0.20, exit_y=0.20,
    )
    g["j"] = Glyph(
        strokes=[[(0.08, 0.24), (0.34, 0.72), (0.42, 0.92), (0.38, -0.44), (0.32, -1.86), (0.10, -2.30), (-0.12, -1.92), (0.04, -1.04), (0.42, -0.18), (0.72, 0.18)]],
        dots=[(0.44, 1.56)],
        advance=0.76, connect_in=True, connect_out=True, entry_y=0.22, exit_y=0.18,
    )
    g["k"] = Glyph(
        strokes=[
            [(0.06, 0.22), (0.28, 1.28), (0.36, 2.38), (0.24, 2.48), (0.16, 1.84), (0.18, 0.06)],
            [(0.78, 0.94), (0.50, 0.62), (0.26, 0.44), (0.56, 0.20), (0.84, 0.06), (1.02, 0.18)],
        ],
        advance=1.06, connect_in=True, connect_out=True, entry_y=0.20, exit_y=0.18,
    )
    g["l"] = Glyph(
        strokes=[[(0.06, 0.22), (0.28, 1.32), (0.38, 2.40), (0.26, 2.50), (0.16, 1.82), (0.22, 0.26), (0.38, 0.06), (0.64, 0.22)]],
        advance=0.68, connect_in=True, connect_out=True, entry_y=0.22, exit_y=0.22,
    )
    g["m"] = Glyph(
        strokes=[[(0.06, 0.22), (0.20, 0.86), (0.20, 0.10), (0.34, 0.68), (0.58, 0.94), (0.76, 0.66), (0.76, 0.10), (0.90, 0.68), (1.16, 0.94), (1.36, 0.66), (1.36, 0.16), (1.54, 0.14)]],
        advance=1.60, connect_in=True, connect_out=True, entry_y=0.22, exit_y=0.14,
    )
    g["n"] = Glyph(
        strokes=[[(0.06, 0.22), (0.20, 0.88), (0.20, 0.08), (0.36, 0.70), (0.66, 0.96), (0.88, 0.66), (0.88, 0.16), (1.06, 0.14)]],
        advance=1.12, connect_in=True, connect_out=True, entry_y=0.22, exit_y=0.14,
    )
    g["o"] = Glyph(
        strokes=[[(0.52, 0.96), (0.24, 0.76), (0.16, 0.36), (0.34, 0.05), (0.68, 0.06), (0.88, 0.42), (0.78, 0.82), (0.52, 0.96), (0.80, 0.76), (1.02, 0.72)]],
        advance=1.06, connect_in=False, connect_out=True, entry_y=0.24, exit_y=0.72,
    )
    g["p"] = Glyph(
        strokes=[[(0.06, 0.26), (0.24, 0.92), (0.20, -0.32), (0.14, -1.52), (0.24, -0.24), (0.28, 0.54), (0.55, 0.96), (0.85, 0.79), (0.85, 0.37), (0.58, 0.08), (0.31, 0.11), (0.69, 0.07), (0.98, 0.20)]],
        advance=1.06, connect_in=True, connect_out=True, entry_y=0.26, exit_y=0.20,
    )
    g["q"] = Glyph(
        strokes=[[(0.82, 0.76), (0.58, 0.96), (0.26, 0.80), (0.14, 0.40), (0.30, 0.06), (0.62, 0.10), (0.84, 0.60), (0.80, -0.46), (0.76, -1.96), (0.98, -1.42)]],
        advance=1.08, connect_in=False, connect_out=False, entry_y=0.22, exit_y=0.14,
    )
    # r stays high
    g["r"] = Glyph(
        strokes=[[(0.06, 0.24), (0.22, 0.66), (0.31, 0.99), (0.28, 0.35), (0.32, 0.06), (0.46, 0.68), (0.70, 0.96), (0.93, 0.80)]],
        advance=1.04, connect_in=True, connect_out=True, entry_y=0.24, exit_y=0.80,
    )
    g["s"] = Glyph(
        strokes=[[(0.06, 0.20), (0.36, 0.68), (0.52, 0.98), (0.74, 0.72), (0.82, 0.34), (0.62, 0.06), (0.26, 0.08), (0.48, 0.10), (0.94, 0.22)]],
        advance=0.98, connect_in=True, connect_out=True, entry_y=0.20, exit_y=0.22,
    )
    g["t"] = Glyph(
        strokes=[[(0.06, 0.22), (0.30, 1.24), (0.38, 2.26), (0.32, 0.98), (0.30, 0.20), (0.48, 0.05), (0.78, 0.22)]],
        bars=[[(0.08, 1.56), (0.44, 1.62), (0.80, 1.68)]],
        advance=0.84, connect_in=True, connect_out=True, entry_y=0.22, exit_y=0.22,
    )
    g["u"] = Glyph(
        strokes=[[(0.06, 0.26), (0.20, 0.88), (0.20, 0.28), (0.38, 0.05), (0.68, 0.14), (0.84, 0.66), (0.88, 0.88), (0.88, 0.16), (1.06, 0.16)]],
        advance=1.12, connect_in=True, connect_out=True, entry_y=0.26, exit_y=0.16,
    )
    g["v"] = Glyph(
        strokes=[[(0.06, 0.26), (0.26, 0.86), (0.46, 0.10), (0.60, 0.08), (0.84, 0.66), (0.94, 0.86), (1.06, 0.78)]],
        advance=1.10, connect_in=True, connect_out=True, entry_y=0.26, exit_y=0.78,
    )
    g["w"] = Glyph(
        strokes=[[(0.06, 0.26), (0.20, 0.86), (0.32, 0.12), (0.50, 0.08), (0.70, 0.64), (0.78, 0.84), (0.88, 0.12), (1.08, 0.08), (1.28, 0.64), (1.36, 0.84), (1.48, 0.78)]],
        advance=1.52, connect_in=True, connect_out=True, entry_y=0.26, exit_y=0.78,
    )
    g["x"] = Glyph(
        strokes=[[(0.10, 0.86), (0.48, 0.44), (0.82, 0.08)], [(0.84, 0.86), (0.44, 0.44), (0.12, 0.08)]],
        advance=0.98, connect_in=False, connect_out=False,
    )
    # y with a long loop
    g["y"] = Glyph(
        strokes=[[(0.06, 0.28), (0.23, 0.94), (0.23, 0.30), (0.41, 0.07), (0.73, 0.36), (0.86, 0.91), (0.86, -0.30), (0.72, -1.56), (0.38, -1.92), (0.13, -1.54), (0.30, -0.81), (0.65, -0.17), (1.02, 0.20)]],
        advance=1.10, connect_in=True, connect_out=True, entry_y=0.28, exit_y=0.20,
    )
    g["z"] = Glyph(
        strokes=[[(0.12, 0.84), (0.48, 0.96), (0.82, 0.86), (0.46, 0.44), (0.14, 0.08), (0.54, 0.04), (0.94, 0.16)]],
        advance=1.00, connect_in=False, connect_out=True, exit_y=0.16,
    )

    # Uppercase
    g["A"] = Glyph(strokes=[[(0.06, 0.04), (0.42, 1.32), (0.72, 2.44), (0.98, 1.24), (1.20, 0.04)], [(0.26, 0.86), (0.70, 0.92), (1.08, 0.86)]], advance=1.36)
    g["B"] = Glyph(strokes=[[(0.22, 2.42), (0.18, 1.20), (0.16, 0.04)], [(0.16, 2.34), (0.66, 2.42), (0.98, 2.02), (0.86, 1.44), (0.48, 1.22), (0.18, 1.22)], [(0.18, 1.22), (0.70, 1.18), (1.04, 0.78), (0.92, 0.22), (0.52, 0.02), (0.16, 0.08)]], advance=1.24)
    g["C"] = Glyph(strokes=[[(1.08, 2.12), (0.76, 2.46), (0.36, 2.22), (0.14, 1.42), (0.20, 0.56), (0.48, 0.06), (0.88, 0.06), (1.14, 0.28)]], advance=1.26)
    g["D"] = Glyph(strokes=[[(0.24, 2.42), (0.20, 1.20), (0.18, 0.04)], [(0.12, 2.32), (0.66, 2.46), (1.10, 1.94), (1.16, 1.00), (0.88, 0.24), (0.46, 0.02), (0.16, 0.10)]], advance=1.34)
    g["E"] = Glyph(strokes=[[(0.20, 2.42), (0.18, 1.20), (0.18, 0.04)], [(0.16, 2.38), (0.66, 2.42), (1.06, 2.34)], [(0.18, 1.24), (0.56, 1.26), (0.86, 1.24)], [(0.18, 0.04), (0.66, 0.04), (1.08, 0.08)]], advance=1.22)
    g["F"] = Glyph(strokes=[[(0.20, 2.42), (0.18, 1.20), (0.18, 0.04)], [(0.16, 2.38), (0.66, 2.42), (1.08, 2.34)], [(0.18, 1.24), (0.56, 1.26), (0.86, 1.24)]], advance=1.18)
    g["G"] = Glyph(strokes=[[(1.08, 2.12), (0.74, 2.46), (0.34, 2.22), (0.14, 1.42), (0.20, 0.56), (0.48, 0.04), (0.90, 0.08), (1.14, 0.58), (1.10, 1.12), (0.68, 1.12)]], advance=1.32)
    g["H"] = Glyph(strokes=[[(0.22, 2.42), (0.18, 1.20), (0.18, 0.04)], [(1.06, 2.42), (1.04, 1.20), (1.04, 0.04)], [(0.18, 1.26), (0.62, 1.28), (1.04, 1.26)]], advance=1.28)
    g["I"] = Glyph(strokes=[[(0.22, 2.42), (0.54, 2.44), (0.82, 2.40)], [(0.54, 2.42), (0.50, 1.20), (0.48, 0.04)], [(0.20, 0.04), (0.50, 0.04), (0.80, 0.06)]], advance=0.98)
    g["J"] = Glyph(strokes=[[(0.28, 2.42), (0.66, 2.44), (1.00, 2.40)], [(0.74, 2.42), (0.72, 1.12), (0.62, 0.22), (0.32, 0.02), (0.08, 0.30)]], advance=1.12)
    g["K"] = Glyph(strokes=[[(0.22, 2.42), (0.18, 1.20), (0.18, 0.04)], [(1.08, 2.38), (0.58, 1.62), (0.18, 1.12)], [(0.42, 1.40), (0.78, 0.68), (1.12, 0.04)]], advance=1.28)
    g["L"] = Glyph(strokes=[[(0.22, 2.42), (0.20, 1.20), (0.18, 0.04), (0.68, 0.06), (1.12, 0.12)]], advance=1.22)
    g["M"] = Glyph(strokes=[[(0.12, 0.04), (0.20, 1.24), (0.28, 2.42), (0.62, 1.32), (0.82, 0.64), (1.08, 1.38), (1.36, 2.42), (1.42, 1.22), (1.50, 0.04)]], advance=1.68)
    g["N"] = Glyph(strokes=[[(0.18, 0.04), (0.18, 1.20), (0.18, 2.42), (0.64, 1.20), (1.08, 0.04), (1.08, 1.20), (1.08, 2.42)]], advance=1.30)
    g["O"] = Glyph(strokes=[[(0.64, 2.46), (0.28, 2.08), (0.14, 1.20), (0.26, 0.30), (0.64, 0.02), (1.02, 0.30), (1.14, 1.20), (1.00, 2.08), (0.64, 2.46)]], advance=1.30)
    g["P"] = Glyph(strokes=[[(0.22, 2.42), (0.18, 1.20), (0.18, 0.04)], [(0.16, 2.34), (0.68, 2.44), (1.06, 2.02), (0.98, 1.42), (0.58, 1.12), (0.18, 1.16)]], advance=1.22)
    g["Q"] = Glyph(strokes=[[(0.64, 2.46), (0.28, 2.08), (0.14, 1.20), (0.26, 0.30), (0.64, 0.02), (1.02, 0.30), (1.14, 1.20), (1.00, 2.08), (0.64, 2.46)], [(0.68, 0.42), (0.98, 0.12), (1.24, -0.14)]], advance=1.36)
    g["R"] = Glyph(strokes=[[(0.22, 2.42), (0.18, 1.20), (0.18, 0.04)], [(0.16, 2.34), (0.68, 2.44), (1.06, 2.02), (0.98, 1.42), (0.58, 1.12), (0.18, 1.16)], [(0.56, 1.12), (0.86, 0.56), (1.12, 0.04)]], advance=1.26)
    g["S"] = Glyph(strokes=[[(0.12, 0.30), (0.48, 0.10), (0.82, 0.12), (0.96, 0.52), (0.68, 1.04), (0.34, 1.56), (0.36, 2.18), (0.68, 2.48), (0.98, 2.26), (0.94, 1.94)]], advance=1.18)
    g["T"] = Glyph(
        strokes=[
            [(0.02, 2.22), (0.44, 2.50), (0.96, 2.30), (1.42, 2.44)],
            [(0.74, 2.36), (0.66, 1.24), (0.56, 0.14), (0.36, 0.02), (0.56, 0.08), (0.86, 0.24)],
        ],
        advance=1.32, connect_out=False, exit_y=0.24,
    )
    g["U"] = Glyph(strokes=[[(0.18, 2.42), (0.18, 1.12), (0.26, 0.28), (0.62, 0.02), (0.98, 0.28), (1.06, 1.12), (1.06, 2.42)]], advance=1.28)
    g["V"] = Glyph(strokes=[[(0.10, 2.42), (0.36, 1.18), (0.64, 0.04), (0.94, 1.20), (1.20, 2.42)]], advance=1.34)
    g["W"] = Glyph(strokes=[[(0.08, 2.42), (0.26, 1.14), (0.44, 0.04), (0.68, 1.10), (0.86, 2.02), (1.06, 1.10), (1.26, 0.04), (1.46, 1.14), (1.66, 2.42)]], advance=1.78)
    g["X"] = Glyph(strokes=[[(0.12, 2.42), (0.62, 1.20), (1.10, 0.04)], [(1.10, 2.42), (0.62, 1.20), (0.12, 0.04)]], advance=1.26)
    g["Y"] = Glyph(strokes=[[(0.10, 2.42), (0.40, 1.62), (0.62, 1.08)], [(1.12, 2.42), (0.82, 1.62), (0.62, 1.08)], [(0.62, 1.08), (0.60, 0.54), (0.58, 0.04)]], advance=1.26)
    g["Z"] = Glyph(strokes=[[(0.14, 2.42), (0.62, 2.44), (1.10, 2.40), (0.62, 1.18), (0.12, 0.04), (0.62, 0.04), (1.14, 0.08)]], advance=1.26)

    # digits and punctuation
    g["0"] = Glyph(strokes=[[(0.60, 2.26), (0.28, 1.94), (0.14, 1.10), (0.26, 0.28), (0.60, 0.02), (0.94, 0.28), (1.06, 1.10), (0.92, 1.94), (0.60, 2.26)]], advance=1.18)
    g["1"] = Glyph(strokes=[[(0.28, 1.88), (0.56, 2.26), (0.54, 1.12), (0.52, 0.04)], [(0.24, 0.04), (0.54, 0.04), (0.84, 0.06)]], advance=0.96)
    g["2"] = Glyph(strokes=[[(0.18, 1.88), (0.46, 2.26), (0.86, 2.12), (0.90, 1.56), (0.56, 0.78), (0.12, 0.04), (0.58, 0.02), (1.02, 0.08)]], advance=1.14)
    g["3"] = Glyph(strokes=[[(0.20, 1.98), (0.52, 2.28), (0.88, 2.08), (0.84, 1.52), (0.46, 1.18), (0.88, 0.96), (0.92, 0.34), (0.58, 0.02), (0.20, 0.16)]], advance=1.12)
    g["4"] = Glyph(strokes=[[(0.80, 2.26), (0.42, 1.32), (0.10, 0.66), (0.64, 0.68), (1.04, 0.70)], [(0.80, 2.26), (0.76, 1.12), (0.74, 0.04)]], advance=1.16)
    g["5"] = Glyph(strokes=[[(0.92, 2.26), (0.52, 2.26), (0.22, 2.24), (0.20, 1.32), (0.56, 1.42), (0.90, 1.08), (0.90, 0.42), (0.56, 0.02), (0.18, 0.18)]], advance=1.12)
    g["6"] = Glyph(strokes=[[(0.86, 2.12), (0.54, 2.28), (0.22, 1.78), (0.16, 0.78), (0.32, 0.08), (0.70, 0.02), (0.92, 0.48), (0.76, 1.06), (0.40, 1.14), (0.18, 0.76)]], advance=1.12)
    g["7"] = Glyph(strokes=[[(0.16, 2.26), (0.58, 2.28), (1.00, 2.24), (0.68, 1.18), (0.34, 0.04)]], advance=1.12)
    g["8"] = Glyph(strokes=[[(0.72, 2.18), (0.48, 2.28), (0.22, 1.94), (0.34, 1.38), (0.78, 0.96), (0.86, 0.36), (0.54, 0.02), (0.18, 0.34), (0.28, 0.94), (0.68, 1.40), (0.88, 1.88), (0.66, 2.22)]], advance=1.10)
    g["9"] = Glyph(strokes=[[(0.90, 1.78), (0.66, 2.26), (0.30, 2.12), (0.18, 1.56), (0.42, 1.12), (0.80, 1.26), (0.92, 1.82), (0.78, 0.88), (0.58, 0.02)]], advance=1.12)

    g["."] = Glyph(strokes=[], dots=[(0.26, 0.08)], advance=0.52)
    g[","] = Glyph(strokes=[[(0.28, 0.18), (0.22, -0.14), (0.04, -0.54)]], advance=0.50)
    g[";"] = Glyph(strokes=[[(0.28, 0.18), (0.22, -0.14), (0.04, -0.54)]], dots=[(0.30, 0.92)], advance=0.52)
    g[":"] = Glyph(strokes=[], dots=[(0.26, 0.18), (0.28, 0.92)], advance=0.50)
    g["!"] = Glyph(strokes=[[(0.32, 2.26), (0.30, 1.32), (0.28, 0.48)]], dots=[(0.28, 0.08)], advance=0.56)
    g["?"] = Glyph(strokes=[[(0.16, 1.92), (0.42, 2.30), (0.80, 2.20), (0.84, 1.70), (0.52, 1.18), (0.40, 0.80), (0.40, 0.50)]], dots=[(0.40, 0.08)], advance=0.98)
    g["'"] = Glyph(strokes=[[(0.26, 2.24), (0.18, 1.82), (0.10, 1.56)]], advance=0.42)
    g['"'] = Glyph(strokes=[[(0.18, 2.24), (0.12, 1.82)], [(0.44, 2.24), (0.38, 1.82)]], advance=0.64)
    g["-"] = Glyph(strokes=[[(0.10, 0.58), (0.42, 0.62), (0.76, 0.58)]], advance=0.84)
    g["–"] = Glyph(strokes=[[(0.06, 0.58), (0.52, 0.62), (0.98, 0.58)]], advance=1.06)
    g["—"] = Glyph(strokes=[[(0.06, 0.58), (0.62, 0.62), (1.18, 0.58)]], advance=1.26)
    g["("] = Glyph(strokes=[[(0.44, 2.30), (0.20, 1.44), (0.18, 0.44), (0.40, -0.32)]], advance=0.68)
    g[")"] = Glyph(strokes=[[(0.16, 2.30), (0.40, 1.44), (0.38, 0.44), (0.14, -0.32)]], advance=0.64)
    g["/"] = Glyph(strokes=[[(0.10, -0.20), (0.46, 1.06), (0.82, 2.32)]], advance=0.92)
    g["&"] = Glyph(strokes=[[(0.98, 0.08), (0.58, 0.78), (0.30, 1.48), (0.36, 2.08), (0.64, 2.18), (0.78, 1.84), (0.58, 1.32), (0.20, 0.76), (0.14, 0.24), (0.46, 0.02), (0.84, 0.28), (1.02, 0.86)]], advance=1.18)
    g["+"] = Glyph(strokes=[[(0.14, 0.86), (0.52, 0.86), (0.90, 0.86)], [(0.52, 1.32), (0.52, 0.86), (0.52, 0.40)]], advance=1.02)
    g["="] = Glyph(strokes=[[(0.14, 1.08), (0.52, 1.10), (0.90, 1.08)], [(0.14, 0.62), (0.52, 0.64), (0.90, 0.62)]], advance=1.02)
    g["%"] = Glyph(strokes=[[(0.18, 0.08), (0.54, 1.04), (0.88, 2.04)], [(0.26, 1.98), (0.12, 1.76), (0.26, 1.54), (0.42, 1.76), (0.26, 1.98)], [(0.78, 0.56), (0.64, 0.34), (0.78, 0.12), (0.94, 0.34), (0.78, 0.56)]], advance=1.12)
    g["<"] = Glyph(strokes=[[(0.84, 1.34), (0.46, 0.88), (0.16, 0.68), (0.48, 0.44), (0.84, 0.14)]], advance=0.98)
    g[">"] = Glyph(strokes=[[(0.16, 1.34), (0.54, 0.88), (0.84, 0.68), (0.52, 0.44), (0.16, 0.14)]], advance=0.98)
    g["_"] = Glyph(strokes=[[(0.06, -0.14), (0.46, -0.14), (0.88, -0.14)]], advance=0.94)
    g["["] = Glyph(strokes=[[(0.52, 2.26), (0.24, 2.26), (0.24, 0.96), (0.24, -0.24), (0.52, -0.24)]], advance=0.68)
    g["]"] = Glyph(strokes=[[(0.18, 2.26), (0.46, 2.26), (0.46, 0.96), (0.46, -0.24), (0.18, -0.24)]], advance=0.68)
    g["|"] = Glyph(strokes=[[(0.34, 2.26), (0.34, 0.96), (0.34, -0.24)]], advance=0.66)
    g["#"] = Glyph(strokes=[[(0.32, 1.88), (0.22, 0.18)], [(0.74, 1.88), (0.64, 0.18)], [(0.08, 1.28), (0.94, 1.30)], [(0.06, 0.72), (0.92, 0.74)]], advance=1.06)
    g["*"] = Glyph(strokes=[[(0.22, 1.56), (0.72, 1.06)], [(0.72, 1.56), (0.22, 1.06)], [(0.47, 1.66), (0.47, 0.96)]], advance=0.90)
    return g


# fmt: on
GLYPHS = _build_alphabet()


THEMES: Dict[str, Dict[str, object]] = {
    "essay": {"bg": (219, 223, 227), "ruled": False, "line_color": None},
    "cream": {"bg": (244, 239, 226), "ruled": False, "line_color": None},
    "white": {"bg": (248, 249, 250), "ruled": False, "line_color": None},
}


NAMED_COLORS: Dict[str, RGB] = {
    "graphite": (48, 52, 58),
    "black": (24, 26, 30),
    "blue": (28, 62, 138),
    "navy": (24, 42, 92),
    "red": (156, 32, 36),
    "crimson": (150, 24, 42),
    "maroon": (122, 34, 48),
    "green": (27, 107, 58),
    "teal": (22, 102, 108),
    "purple": (94, 42, 132),
    "orange": (182, 86, 20),
    "brown": (108, 62, 34),
    "gray": (96, 100, 106),
}


def parse_color(value: Optional[str]) -> Optional[RGB]:
    """Return an RGB tuple for a recognised colour value, or None for an unknown colour."""
    if value is None:
        return None
    s = value.strip().lower()
    if s in NAMED_COLORS:
        return NAMED_COLORS[s]
    if s.startswith("#"):
        s = s[1:]
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) == 6:
        try:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        except ValueError:
            pass
    raise argparse.ArgumentTypeError(
        f"Unknown color '{value}'. Use a hex code (#30343a) or {', '.join(NAMED_COLORS)}."
    )


@dataclass(frozen=True)
class TextStyle:
    """Emphasis and colour for a run of essay text."""

    bold: bool = False
    italic: bool = False
    underline: bool = False
    strike: bool = False
    highlight: bool = False
    sub: bool = False
    sup: bool = False
    color: Optional[RGB] = None


@dataclass(frozen=True)
class StyledWord:
    """One word and its associated essay style."""

    text: str
    style: TextStyle
    glue_prev: bool = False


def _make_exam_paper(
    width: int, height: int, rng: np.random.Generator, theme: str = "essay"
) -> Image.Image:
    """Return a sheet of width by height pixels with a theme tint and grain from rng."""
    cfg = THEMES.get(theme, THEMES["essay"])
    bg = cfg["bg"]  # type: ignore[assignment]
    base = np.zeros((height, width, 3), dtype=np.float32)
    base[:, :, 0] = float(bg[0])
    base[:, :, 1] = float(bg[1])
    base[:, :, 2] = float(bg[2])

    yy = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]
    light = 1.035 - 0.055 * (yy**1.2) - 0.045 * ((xx - 0.35) ** 2) - 0.025 * (xx * yy)
    base *= light[:, :, None]

    grain = rng.normal(0.0, 1.9, size=(height, width)).astype(np.float32)
    base += grain[:, :, None]

    n_specks = int(width * height * 0.00007)
    sy = rng.integers(0, height, size=n_specks)
    sx = rng.integers(0, width, size=n_specks)
    base[sy, sx] -= rng.uniform(16.0, 44.0, size=(n_specks, 1))

    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))


def render_essay_pages(text: str, **options) -> List[Image.Image]:
    """Return images of text using the options accepted by iter_essay_pages()."""
    return list(iter_essay_pages(text, **options))


def iter_essay_pages(
    text: str,
    *,
    title: Optional[str] = None,
    date_str: Optional[str] = None,
    theme: str = "essay",
    page_width: int = 1650,
    page_height: int = 2300,
    x_height: float = 16.0,
    line_spacing: float = 76.0,
    left_margin: float = 115.0,
    right_margin: float = 95.0,
    top_margin: float = 195.0,
    bottom_margin: float = 120.0,
    slant_deg: float = 5.5,
    stroke_width: float = 2.05,
    letter_spacing: float = -0.02,
    word_spacing: float = 1.22,
    ink_rgb: RGB = (48, 52, 58),
    heading_rgb: Optional[RGB] = None,
    seed: int = 42,
    page_numbers: bool = False,
    plain: bool = False,
    fatigue: float = 0.35,
    min_spacing: Optional[float] = None,
    max_spacing: Optional[float] = None,
    randomize_space: bool = False,
    starting_fatigue: float = 0.0,
    fatigue_rate: float = 1.0,
    max_fatigue: float = 1.0,
    continuous_fatigue: bool = False,
    pen: Optional[str] = None,
    pen_config: Optional[AdditionalPenConfig] = None,
    paper_surface: Optional[str] = None,
    **pen_options,
) -> Iterator[Image.Image]:
    """Yield one Pillow image per page of essay text.

    Args:
        text: The essay to write.
        title: Optional heading on the first page.
        date_str: Date to write near the top of the page.
        theme: Paper colour and texture.
        page_width: Sheet width in pixels.
        page_height: Sheet height in pixels.
        x_height: Lowercase letter height in pixels.
        line_spacing: Baseline spacing in pixels.
        left_margin: Space before each line, in pixels.
        right_margin: Space after each line, in pixels.
        top_margin: Starting baseline offset in pixels.
        bottom_margin: Space reserved at the foot of the sheet in pixels.
        slant_deg: Letter slant in degrees.
        stroke_width: Base pen thickness in pixels.
        letter_spacing: Extra space between letters in x-heights.
        word_spacing: Nominal space between words in x-heights.
        ink_rgb: Body colour as a red, green, blue tuple.
        heading_rgb: Optional heading colour.
        seed: Non-negative integer for repeatable strokes.
        page_numbers: Add a number to each page.
        plain: Treat the input as literal text.
        fatigue: Change in fatigue over one page at the default rate.
        min_spacing: Minimum word spacing in x-heights. Omit both bounds for the usual hand.
        max_spacing: Maximum spacing. A single bound sets a fixed gap.
        randomize_space: Vary the gap between words within the specified range.
        starting_fatigue: Initial fatigue, between zero and max_fatigue.
        fatigue_rate: Multiplier for the change down a page. Zero holds fatigue constant.
        max_fatigue: Non-negative fatigue limit. Defaults to 1 and can be raised.
        continuous_fatigue: Carry the last row's fatigue into the next page.
        pen: Pen name. Defaults to ballpoint or the model in the profile.
        pen_config: Optional AdditionalPenConfig with overrides for the pen.
        paper_surface: "notebook" (default), "smooth", "absorbent", "toothy" or "photo".
        **pen_options: Other RenderOptions settings such as speed.
    """
    opts = RenderOptions(
        page_width=page_width,
        page_height=page_height,
        x_height=x_height,
        line_spacing=line_spacing,
        left_margin=left_margin,
        right_margin=right_margin,
        top_margin=top_margin,
        bottom_margin=bottom_margin,
        slant_deg=slant_deg,
        stroke_width=stroke_width,
        letter_spacing=letter_spacing,
        fatigue=fatigue,
        min_spacing=min_spacing,
        max_spacing=max_spacing,
        randomize_space=randomize_space,
        starting_fatigue=starting_fatigue,
        fatigue_rate=fatigue_rate,
        max_fatigue=max_fatigue,
        continuous_fatigue=continuous_fatigue,
        word_spacing=word_spacing,
        ink_color=ink_rgb,
        heading_color=heading_rgb,
        seed=seed,
        enable_page_numbers=page_numbers,
        date_str=date_str,
        pen=pen,
        pen_config=pen_config,
        paper_surface=paper_surface,
        **pen_options,
    )
    yield from HandwritingEngine(opts).iter_pages(
        text, title, theme, "plain" if plain else "markdown"
    )


@dataclass
class RenderOptions:
    """Page dimensions, writing style and optional date for the essay engine.

    Use pen_config for AdditionalPenConfig overrides. The paper_surface choices
    are "notebook" (default), "smooth", "absorbent", "toothy" and "photo".
    """

    page_width: int = 1650
    page_height: int = 2300
    x_height: float = 16.0
    line_spacing: float = 76.0
    top_margin: float = 195.0
    left_margin: float = 115.0
    right_margin: float = 95.0
    slant_deg: float = 5.5
    stroke_width: float = 2.05
    letter_spacing: float = -0.02
    word_spacing: float = 1.22
    supersample: int = 1
    seed: int = 42
    pdf_dpi: float = 200.0
    ink_color: Optional[RGB] = None
    heading_color: Optional[RGB] = None
    highlight_color: Optional[RGB] = None
    accent_color: Optional[RGB] = None
    enable_auto_symbols: bool = False
    enable_page_numbers: bool = False
    enable_drift: bool = True
    bottom_margin: float = 120.0
    date_str: Optional[str] = None
    speed: str = "normal"
    pen: Optional[str] = None
    fatigue: float = 0.35
    min_spacing: Optional[float] = None
    max_spacing: Optional[float] = None
    randomize_space: bool = False
    starting_fatigue: float = 0.0
    fatigue_rate: float = 1.0
    max_fatigue: float = 1.0
    continuous_fatigue: bool = False
    pen_config: Optional[AdditionalPenConfig] = None
    paper_surface: Optional[str] = None
    width_is_explicit: Optional[bool] = None


class HandwritingEngine:
    """Essay handwriting engine."""

    def __init__(self, options: Optional[RenderOptions] = None, **kwargs) -> None:
        """Use options or the essay defaults, applying kwargs as overrides."""
        if options is None:
            self.opts = RenderOptions(**kwargs)
        else:
            self.opts = replace(options, **kwargs) if kwargs else options

    def render_pages(
        self, text: str, title: Optional[str] = None, theme: str = "essay", fmt: str = "auto"
    ) -> List[Image.Image]:
        """Return images of text in fmt with the supplied title and paper theme."""
        return list(self.iter_pages(text, title, theme, fmt))

    def iter_pages(
        self,
        text: str,
        title: Optional[str] = None,
        theme: str = "essay",
        fmt: str = "auto",
    ):
        """Return an iterator over pages of text in fmt with the given title and theme."""
        if theme == "exam":
            theme = "essay"
        if theme not in THEMES:
            raise ValueError(f"Unknown theme '{theme}'. Choose from: {list(THEMES.keys())}")
        opts = self.opts
        if fmt not in ("auto", "plain", "markdown"):
            raise ValueError("Essay supports plain text and Markdown.")
        from ._layout import generated_pages

        return generated_pages(
            self._page_engine(), text, title, theme, fmt, essay=True, date=opts.date_str
        )

    def _page_engine(self):
        """Return a page renderer with the essay hand's strokes and dimensions."""
        from ._layout import essay_engine

        opts = self.opts
        from ._ruled import RenderOptions as PageOptions

        validate_dimensions(
            x_height=opts.x_height, stroke_width=opts.stroke_width, line_spacing=opts.line_spacing
        )
        settings = {k: v for k, v in vars(opts).items() if k in PageOptions.__dataclass_fields__}
        settings.update(
            supersample=2, enable_auto_symbols=False, enable_ghosting=False, enable_tilt=False
        )
        return essay_engine(PageOptions(**settings))
