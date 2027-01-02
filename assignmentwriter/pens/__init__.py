"""Pen presets and stroke simulation for AssignmentWriter."""

from .profiles import (
    AdditionalPenConfig,
    Profile,
    Settings,
    load_profile,
    preset,
    resolve,
)
from .render import Replay, replay
from .types import PenSample, StrokeEvent, calibrated_px

__all__ = [
    "AdditionalPenConfig",
    "PenSample",
    "StrokeEvent",
    "calibrated_px",
    "Profile",
    "Settings",
    "load_profile",
    "preset",
    "resolve",
    "Replay",
    "replay",
]
