"""Logical pixels, clockwise radians, seconds and normalized load."""

from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Integral, Real
from typing import TYPE_CHECKING, Optional, Tuple

if TYPE_CHECKING:
    from .profiles import Settings

ROLES = (
    "run",
    "stroke",
    "dot",
    "crossbar",
    "tap",
    "underline",
    "strike",
    "freehand",
    "diagram",
    "highlighter",
    "lift",
)


def number(key, x, low=-1e7, high=1e7):
    """Return a finite real value within the inclusive bounds or raise ValueError."""
    if (
        isinstance(x, bool)
        or not isinstance(x, Real)
        or not math.isfinite(x)
        or not low <= x <= high
    ):
        raise ValueError(f"{key} = {x!r}: use a finite number in [{low}, {high}]")
    return x


def calibrated_px(mm, dpi=None):
    """Convert a length in millimetres to pixels using the measured resolution."""
    return number("length_mm", mm, 0) * number("measured dpi", dpi, 0.01) / 25.4


@dataclass(frozen=True)
class PenSample:
    """One tip position in pixels, optionally carrying time, pressure and angles."""

    x: float
    y: float
    time_s: Optional[float] = None
    pressure: Optional[float] = None
    azimuth_rad: Optional[float] = None
    tilt_rad: Optional[float] = None

    def __post_init__(self):
        """Check the sample coordinates and any readings supplied by the pen."""
        number("x", self.x)
        number("y", self.y)
        for key, lo, hi in (
            ("time_s", 0, 1e7),
            ("pressure", 0, 1),
            ("azimuth_rad", -1e6, 1e6),
            ("tilt_rad", 0, math.pi / 2),
        ):
            if getattr(self, key) is not None:
                number(key, getattr(self, key), lo, hi)


@dataclass(frozen=True)
class StrokeEvent:
    """A contact or lift with ordered samples and the letter groups it belongs to."""

    page_id: int
    event_id: str
    owner_ids: Tuple[str, ...]
    role: str
    samples: Tuple[PenSample, ...]
    base_width_px: float = 2.0
    ink_rgb: Optional[Tuple[int, int, int]] = None
    opacity: float = 1.0
    pause_before_s: float = 0.045
    tap_duration_s: Optional[float] = None
    x_height: float = 20.0
    source_range: Optional[Tuple[int, int]] = None
    pen: Optional[Settings] = None

    def __post_init__(self):
        """Freeze the stroke samples and validate their ordering and physical limits."""
        for k in ("owner_ids", "samples", "ink_rgb", "source_range"):
            if getattr(self, k) is not None:
                object.__setattr__(self, k, tuple(getattr(self, k)))
        if not self.samples or self.role not in ROLES or not self.event_id:
            raise ValueError(f"Event needs samples, an ID and a role in {ROLES}")
        if not isinstance(self.page_id, int) or self.page_id < 0:
            raise ValueError("page_id must be a nonnegative integer")
        number("base_width_px", self.base_width_px, 0.01, 128)
        number("x_height", self.x_height, 0.01, 10000)
        number("opacity", self.opacity, 0, 1)
        number("pause_before_s", self.pause_before_s, 0)
        if self.tap_duration_s is not None:
            number("tap_duration_s", self.tap_duration_s, 0)
        if self.ink_rgb is not None and (
            len(self.ink_rgb) != 3
            or any(
                isinstance(c, bool) or not isinstance(c, Integral) or not 0 <= c <= 255
                for c in self.ink_rgb
            )
        ):
            raise ValueError("ink_rgb must contain three integer channels in [0, 255]")
        if not isinstance(self.event_id, str) or not all(
            isinstance(k, str) for k in self.owner_ids
        ):
            raise ValueError("Use string identifiers for events and owners")
        if self.source_range is not None and (
            len(self.source_range) != 2
            or any(type(i) is not int for i in self.source_range)
            or not 0 <= self.source_range[0] <= self.source_range[1]
        ):
            raise ValueError("source_range must be a pair of ordered nonnegative integers")
        previous = None
        for p in self.samples:
            if not isinstance(p, PenSample):
                raise ValueError("samples must contain PenSample records")
            if p.time_s is not None:
                if previous and (
                    p.time_s < previous.time_s or (p.time_s == previous.time_s and p != previous)
                ):
                    raise ValueError(f"{self.event_id}: conflicting or backward time_s")
                previous = p
