"""Validation shared by generated paper and notebook photos."""

from __future__ import annotations

import math
import warnings
from typing import Collection, Iterable, Optional


class UnsupportedCharacterWarning(UserWarning):
    """Some input characters have no strokes in the selected hand."""


def check_characters(parts: Iterable[str], supported: Collection[str]) -> None:
    """Warn once about non-space characters in parts that are missing from supported."""
    missing = {c for text in parts for c in text if not c.isspace() and c not in supported}
    if missing:
        preview = ", ".join(f"{c!r} (U+{ord(c):04X})" for c in sorted(missing)[:12])
        if len(missing) > 12:
            preview += f" and {len(missing) - 12} more"
        warnings.warn(
            f"The selected style will leave gaps for unsupported characters: {preview}.",
            UnsupportedCharacterWarning,
            stacklevel=3,
        )


def validate_dimensions(
    *,
    x_height: Optional[float] = None,
    stroke_width: Optional[float] = None,
    line_spacing: Optional[float] = None,
    x_height_ratio: Optional[float] = None,
) -> None:
    """Check x_height, stroke_width, line_spacing and x_height_ratio when supplied.

    Raise ValueError for non-positive or non-finite values, or spacing below one pixel.
    """
    for key, value in (
        ("x_height", x_height),
        ("stroke_width", stroke_width),
        ("line_spacing", line_spacing),
        ("x_height_ratio", x_height_ratio),
    ):
        if value is None:
            continue
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{key} must be positive and finite.")
    if line_spacing is not None and line_spacing < 1:
        raise ValueError("line_spacing must be at least one pixel.")


def validate_seed(seed: int) -> None:
    """Raise ValueError unless seed is a non-negative integer."""
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a non-negative integer.")
