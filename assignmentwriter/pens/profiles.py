"""Strict data-only profiles. The profile never selects or changes a hand."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Optional, Union

from .types import number

MODELS = ("ballpoint", "gel", "fountain", "pencil", "marker", "brush")
SHAPES = dict(
    zip(
        MODELS,
        (("disc",), ("disc",), ("ellipse", "disc"), ("ellipse",), ("chisel", "disc"), ("bundle",)),
    )
)
SURFACES = ("smooth", "notebook", "absorbent", "toothy", "photo")
QUALITY = ("draft", "balanced", "fine")
GROUPS = {
    "tip": (
        "shape",
        "aspect_ratio",
        "angle_deg",
        "flex",
        "radius",
        "hardness",
        "sharpness",
        "tilt_deg",
        "bend",
        "worn",
        "dry_strands",
    ),
    "transfer": ("flow", "capacity", "refill_per_s", "dwell_gain", "edge_gain"),
    "response": ("pressure_gain", "attack_ms", "release_ms", "downstroke"),
}
SPECIAL = dict(
    flex="fountain",
    radius="marker",
    hardness="pencil",
    sharpness="pencil",
    tilt_deg="pencil",
    bend="brush",
    worn="ballpoint",
    dry_strands="brush",
    edge_gain="marker",
)
LIMITS = dict(
    width_scale=(0.1, 5),
    aspect_ratio=(1, 12),
    angle_deg=(-360, 360),
    flex=(0, 1),
    flow=(0, 3),
    pressure_gain=(0, 3),
    capacity=(0.001, 1000),
    refill_per_s=(0, 1000),
    dwell_gain=(0, 1),
    attack_ms=(0, 1000),
    release_ms=(0, 1000),
    downstroke=(-0.5, 0.5),
    radius=(0, 1),
    sharpness=(0, 1),
    tilt_deg=(0, 85),
    bend=(0, 1),
    edge_gain=(0, 1),
    worn=(0, 1),
    dry_strands=(0, 1),
)


@dataclass(frozen=True)
class Profile:
    """Validated nib, material and pressure settings for one pen model."""

    model: str
    id: str
    name: str
    width_scale: float
    shape: str
    aspect_ratio: float = 1.0
    angle_deg: float = 0.0
    flex: float = 0.0
    radius: float = 0.18
    hardness: str = "HB"
    sharpness: float = 0.8
    tilt_deg: float = 25.0
    bend: float = 0.55
    worn: float = 0.0
    dry_strands: float = 0.0
    flow: float = 1.0
    capacity: float = 1.0
    refill_per_s: float = 1.6
    dwell_gain: float = 0.1
    edge_gain: float = 0.0
    pressure_gain: float = 1.0
    attack_ms: float = 12.0
    release_ms: float = 24.0
    downstroke: float = 0.17

    def __post_init__(self):
        """Check that the nib fits this pen model and the physical settings are in range."""
        if self.model not in MODELS or self.shape not in SHAPES[self.model]:
            raise ValueError(
                f"model={self.model!r}, tip.shape={self.shape!r}: choose from {SHAPES}"
            )
        for key, pattern in (
            ("id", r"[a-z0-9-]{1,64}"),
            ("name", r"[^\x00-\x1f]{1,96}"),
            ("hardness", "HB|2B|2H"),
        ):
            val = getattr(self, key)
            if not isinstance(val, str) or not re.fullmatch(pattern, val):
                raise ValueError(f"{key}={val!r}: expected {pattern}")
        for key, limits in LIMITS.items():
            prefix = next((k + "." for k, fields in GROUPS.items() if key in fields), "")
            number(prefix + key, getattr(self, key), *limits)

    def data(self):
        """Return a JSON-ready profile with only the fields used by its pen model."""
        d = asdict(self)
        groups = {}
        for name, keys in GROUPS.items():
            group = {}
            for k in keys:
                val = d.pop(k)
                if SPECIAL.get(k, self.model) == self.model:
                    group[k] = val
            groups[name] = group
        return dict(schema_version=1, **d, **groups)

    def save(self, path):
        """Write this profile as a standalone UTF-8 JSON file."""

        Path(path).write_text(
            json.dumps(self.data(), indent=2, allow_nan=False) + "\n", encoding="utf8"
        )


ProfileSource = Union[str, Path, bytes, Profile]


@dataclass(frozen=True)
class AdditionalPenConfig:
    """Optional pen settings you can reuse across documents and notebook photos.

    Pass this as pen_config alongside pen and paper_surface. Leave a field unset
    to use the profile or the page defaults.

    Args:
        pen_profile: A .awpen path, JSON bytes or a Profile. Omit pen to use its model.
        pen_quality: Sampling quality, "draft", "balanced" (default) or "fine".
        nib_angle_deg: Clockwise angle of a directional nib, from -360 to 360 degrees.
        ink_flow: Ink transfer multiplier from 0 to 3. Zero leaves the page dry.
        pressure_gain: Pressure multiplier from 0 to 3.
        pen_seed: Non-negative seed for pen variation. Defaults to the handwriting seed.
        motion_speed: Tip speed in lowercase x-heights per second, from 0.05 to 200.
            By default, the writing pace sets it to 5.5, 8 or 11.
    """

    pen_profile: Optional[ProfileSource] = None
    pen_quality: Optional[str] = None
    nib_angle_deg: Optional[float] = None
    ink_flow: Optional[float] = None
    pressure_gain: Optional[float] = None
    pen_seed: Optional[int] = None
    motion_speed: Optional[float] = None

    def __post_init__(self):
        """Check the overrides without opening a profile until the pen is resolved."""
        if self.pen_profile is not None and not isinstance(
            self.pen_profile, (str, Path, bytes, Profile)
        ):
            raise ValueError("Use a .awpen path, JSON bytes or a Profile as pen_profile")
        if self.pen_quality is not None and self.pen_quality not in QUALITY:
            raise ValueError(f"Choose pen_quality from {QUALITY}")
        if self.pen_seed is not None and (type(self.pen_seed) is not int or self.pen_seed < 0):
            raise ValueError("pen_seed must be a nonnegative integer")
        if self.nib_angle_deg is not None:
            number("nib_angle_deg", self.nib_angle_deg, *LIMITS["angle_deg"])
        if self.ink_flow is not None:
            number("ink_flow", self.ink_flow, *LIMITS["flow"])
        if self.pressure_gain is not None:
            number("pressure_gain", self.pressure_gain, *LIMITS["pressure_gain"])
        if self.motion_speed is not None:
            number("motion_speed", self.motion_speed, 0.05, 200)


def _config_for(pen_config):
    """Use the default overrides when the caller supplied no pen configuration."""
    if pen_config is None:
        return AdditionalPenConfig()
    if not isinstance(pen_config, AdditionalPenConfig):
        raise ValueError("Pass an AdditionalPenConfig instance as pen_config.")
    return pen_config


def profile_path(pen_config) -> Optional[Path]:
    """Return the input file to protect during export, if the profile came from disk."""
    source = _config_for(pen_config).pen_profile
    return Path(source) if isinstance(source, (str, Path)) else None


@lru_cache(maxsize=6)
def preset(model):
    """Return the immutable built-in profile for a model name."""
    if model not in MODELS:
        raise ValueError(f"pen={model!r}: choose one of {MODELS}")
    return read_profile(Path(__file__).with_name("presets") / (model + ".awpen"), builtin=True)[0]


def read_profile(path, builtin=False):
    """Return the effective profile and the fields supplied by this file."""
    if isinstance(path, Profile):
        return path, set(asdict(path))

    def unique(pairs):
        """Reject duplicate JSON keys before a later value can hide a profile setting."""
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate key {key!r}: supply it once")
            result[key] = value
        return result

    if not isinstance(path, (str, Path, bytes)):
        raise ValueError("Use a .awpen path, JSON bytes or a Profile as pen_profile")
    if isinstance(path, bytes):
        raw = path
    else:
        with Path(path).open("rb") as f:
            raw = f.read(65537)
    if len(raw) > 65536:
        raise ValueError("Profile exceeds 64 KiB")
    try:
        obj = json.loads(raw.decode("utf8"), object_pairs_hook=unique)
    except RecursionError as exc:
        raise ValueError("Excessive profile nesting") from exc
    version = obj.pop("schema_version", None) if isinstance(obj, dict) else None
    if type(version) is not int or version != 1:
        raise ValueError(f"schema_version={version!r}: use integer 1 in a JSON object")
    model = obj.get("model")
    if model not in MODELS:
        raise ValueError(f"model={model!r}: choose from {MODELS}")
    base = None if builtin else preset(model)
    if "base_preset" in obj and (builtin or obj.pop("base_preset") != base.id):
        raise ValueError(f"base_preset must match {model}'s built-in id")
    values = {}
    for group, fields in GROUPS.items():
        section = obj.pop(group, {})
        if not isinstance(section, dict):
            raise ValueError(f"{group}: expected an object")
        for k, v in section.items():
            if k not in fields or SPECIAL.get(k, model) != model:
                raise ValueError(f"{group}.{k}={v!r}: remove unsupported field for {model}")
            values[k] = v
    # Early version-1 files included a colour. Accept those files, but always
    # let the document choose its ink and omit the old field when saving.
    if "ink" in obj:
        legacy = obj.pop("ink")
        if not isinstance(legacy, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", legacy):
            raise ValueError(
                "Invalid legacy ink field. Remove it or supply a six-digit hex colour."
            )
    for k, v in obj.items():
        if k not in ("id", "model", "name", "width_scale"):
            raise ValueError(f"{k}={v!r}: remove unknown field")
        values[k] = v
    return (Profile(**values) if builtin else replace(base, **values)), set(values)


def load_profile(path):
    """Load a .awpen path or JSON bytes, filling missing values from the model preset."""
    return read_profile(path)[0]


@dataclass(frozen=True)
class Settings:
    """Resolved pen, paper, motion and sampling options for a render."""

    profile: Profile
    paper: str = "notebook"
    quality: str = "balanced"
    pen_seed: int = 42
    seed: int = 42
    motion_speed: float = 8.0
    scale: float = 1.0
    origins: tuple = ()

    def __post_init__(self):
        """Validate the resolved quality, paper surface, seeds and motion settings."""
        if self.quality not in QUALITY or self.paper not in SURFACES:
            raise ValueError(f"Choose pen_quality from {QUALITY} and paper_surface from {SURFACES}")
        for s in (self.seed, self.pen_seed):
            if type(s) is not int or s < 0:
                raise ValueError("seed and pen_seed must be nonnegative integers")
        number("motion_speed", self.motion_speed, 0.05, 200)
        number("scale", self.scale, 0.001, 64)


def resolve(
    pen=None,
    *,
    pen_config: Optional[AdditionalPenConfig] = None,
    paper_surface=None,
    seed=42,
    explicit_width=False,
):
    """Apply pen_config to the named pen or its saved profile and return Settings.

    paper_surface accepts "notebook" (default), "smooth", "absorbent", "toothy"
    or "photo". The seed controls variation. Set explicit_width to ignore the
    profile's width multiplier.
    """
    if pen is not None and not isinstance(pen, str):
        raise ValueError("pen must be a pen name")
    config = _config_for(pen_config)
    p, keys = (
        read_profile(config.pen_profile)
        if config.pen_profile is not None
        else (preset(pen if pen is not None else "ballpoint"), set())
    )
    if pen is not None and pen != p.model:
        raise ValueError(f"pen={pen!r} conflicts with profile model {p.model!r}: omit pen")
    overrides = {
        k: v
        for k, v in dict(
            flow=config.ink_flow, angle_deg=config.nib_angle_deg, pressure_gain=config.pressure_gain
        ).items()
        if v is not None
    }
    p = replace(p, **overrides)
    origins = {
        k: "override" if k in overrides else "profile" if k in keys else "preset" for k in asdict(p)
    }
    return Settings(
        p,
        "notebook" if paper_surface is None else paper_surface,
        "balanced" if config.pen_quality is None else config.pen_quality,
        seed if config.pen_seed is None else config.pen_seed,
        seed,
        8.0 if config.motion_speed is None else config.motion_speed,
        1.0 if explicit_width else p.width_scale,
        tuple(origins.items()),
    )


@dataclass(frozen=True)
class PenStyle:
    """Pen changes scoped to one run of Markdown. Missing values inherit from the page."""

    model: Optional[str] = None
    stroke_width: Optional[float] = None
    ink_flow: Optional[float] = None
    pressure_gain: Optional[float] = None
    nib_angle_deg: Optional[float] = None
    motion_speed: Optional[float] = None

    def settings(self, base, opts):
        """Resolve this run against the page settings, preserving explicit overrides."""
        profile = base.profile
        scale = base.scale
        if self.model and self.model != profile.model:
            profile = preset(self.model)
            if not opts.width_is_explicit:
                scale *= profile.width_scale / base.profile.width_scale
        if self.stroke_width is not None:
            scale = self.stroke_width / opts.stroke_width
        overrides = {}
        for key, field in (
            ("ink_flow", "flow"),
            ("nib_angle_deg", "angle_deg"),
            ("pressure_gain", "pressure_gain"),
        ):
            value = getattr(self, key)
            if value is None and opts.pen_config is not None:
                value = getattr(opts.pen_config, key)
            if value is not None:
                overrides[field] = value
        return replace(
            base,
            profile=replace(profile, **overrides),
            scale=scale,
            motion_speed=base.motion_speed if self.motion_speed is None else self.motion_speed,
        )
