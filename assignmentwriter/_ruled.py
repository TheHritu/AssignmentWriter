"""Shared rendering for the built-in handwriting styles.

Styles supply their own letter paths, alternate shapes and pen defaults.
No render modifies the theme catalogue.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Dict, Iterator, List, NamedTuple, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from ._letterforms import (
    PAIR_SPACE,
    finish_tail,
    form,
    join_at,
    round_stem,
    start_stroke,
)
from ._markup import (
    RGB,
    UNICODE_SUB_MAP,
    UNICODE_SUP_MAP,
    Block,
    TextStyle,
)
from ._motion import (
    RHYTHMS,
    SPEEDS,
    Movement,
    Rhythm,
    bend_stem,
    contextual_shape,
    pen_line,
    validate_hand,
)
from ._validation import check_characters, validate_dimensions
from .pens.highlighter import swipe, tint
from .pens.profiles import AdditionalPenConfig

Point = Tuple[float, float]
Stroke = List[Point]

# These letters finish on a downstroke with a short rising exit.
_STEM_EXITS = frozenset("adhilmntu")
_FAST_WORDS = frozenset("the and to of in is a an on at for we us or by as be it".split())

THEMES: Dict[str, dict] = {
    "stationery": {
        "paper_rgb": (252, 251, 248),
        "rule_rgb": None,
        "margin_rgb": None,
        "top_accent_rgb": None,
        "double_margin": False,
        "register_frame": False,
        "spiral_binding": False,
        "date_marks": False,
        "header_double_red": False,
        "margin_x": None,
        "show_rules": False,
        "ink_rgb": (24, 24, 26),
        "heading_rgb": (20, 20, 24),
        "highlight_rgb": (253, 244, 152),
        "accent_rgb": (24, 24, 26),
        "grain_std": 0.90,
        "fiber_strength": 0.55,
        "vignette": 0.015,
    },
    "exam": {
        "paper_rgb": (251, 251, 250),
        "rule_rgb": (172, 172, 178),
        "margin_rgb": (118, 118, 124),
        "top_accent_rgb": None,
        "double_margin": False,
        "register_frame": False,
        "spiral_binding": False,
        "date_marks": False,
        "header_double_red": False,
        "ink_rgb": (26, 26, 30),
        "heading_rgb": (20, 20, 24),
        "highlight_rgb": (253, 244, 152),
        "accent_rgb": (26, 26, 30),
        "grain_std": 1.15,
        "fiber_strength": 0.70,
        "vignette": 0.018,
    },
    "register": {
        "paper_rgb": (250, 249, 248),
        "rule_rgb": (162, 162, 168),
        "margin_rgb": (198, 88, 142),
        "top_accent_rgb": (36, 126, 94),
        "double_margin": True,
        "register_frame": True,
        "spiral_binding": False,
        "date_marks": False,
        "ink_rgb": (20, 44, 146),
        "heading_rgb": (18, 18, 22),
        "highlight_rgb": (253, 244, 152),
        "accent_rgb": (18, 18, 22),
        "grain_std": 1.35,
        "fiber_strength": 0.9,
        "vignette": 0.02,
    },
    "spiral": {
        "paper_rgb": (239, 238, 242),
        "rule_rgb": (152, 150, 156),
        "margin_rgb": (132, 130, 136),
        "double_margin": False,
        "header_double_red": False,
        "spiral_binding": True,
        "ink_rgb": (18, 36, 84),
        "heading_rgb": (146, 26, 26),
        "highlight_rgb": (250, 236, 118),
        "accent_rgb": (136, 40, 44),
        "grain_std": 2.5,
    },
    "cream": {
        "paper_rgb": (242, 237, 226),
        "rule_rgb": (176, 169, 155),
        "margin_rgb": (174, 86, 86),
        "double_margin": True,
        "header_double_red": True,
        "spiral_binding": False,
        "ink_rgb": (17, 34, 78),
        "heading_rgb": (146, 26, 26),
        "highlight_rgb": (248, 228, 112),
        "accent_rgb": (146, 26, 26),
        "grain_std": 2.7,
    },
    "white": {
        "paper_rgb": (246, 248, 252),
        "rule_rgb": (152, 184, 224),
        "margin_rgb": (212, 114, 114),
        "double_margin": False,
        "header_double_red": True,
        "spiral_binding": False,
        "ink_rgb": (20, 46, 108),
        "heading_rgb": (20, 46, 108),
        "highlight_rgb": (248, 236, 128),
        "accent_rgb": (20, 68, 148),
        "grain_std": 2.1,
    },
}


@dataclass
class RenderOptions:
    """Page geometry, ink and pen movement for the ruled handwriting styles.

    Use pen_config for AdditionalPenConfig overrides. The paper_surface choices
    are "notebook" (default), "smooth", "absorbent", "toothy" and "photo".
    """

    page_width: int = 1650
    page_height: int = 2338
    x_height: float = 20.0
    line_spacing: float = 80.0
    top_margin: float = 225.0
    left_margin: float = 205.0
    right_margin: float = 215.0
    slant_deg: float = 8.0
    stroke_width: float = 2.05
    letter_spacing: float = 0.02
    word_spacing: float = 1.22
    supersample: int = 2
    tremor_amplitude: float = 0.016
    seed: int = 42
    pdf_dpi: float = 200.0
    speed: str = "normal"
    pen: Optional[str] = None
    fatigue: float = 0.35
    bottom_margin: float = 0.0

    # Unset colours come from the paper theme.
    ink_color: Optional[RGB] = None
    heading_color: Optional[RGB] = None
    highlight_color: Optional[RGB] = None
    accent_color: Optional[RGB] = None

    enable_spiral: bool = True
    enable_bleed: bool = True
    enable_ghosting: bool = True
    enable_tilt: bool = True
    enable_tremor: bool = True
    enable_drift: bool = True
    enable_allographs: bool = True
    enable_pen_lifts: bool = True
    enable_tt_merge: bool = True
    enable_speed_variation: bool = True
    enable_underline_mask: bool = True
    enable_paper_lighting: bool = True
    enable_date_marks: bool = True
    enable_page_numbers: bool = False
    enable_auto_symbols: bool = False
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


@dataclass(frozen=True)
class Glyph:
    """Pen paths and spacing for a letter, including any marks added after a join."""

    strokes: List[Stroke]
    advance: float
    entry: Optional[Point] = None
    exit: Optional[Point] = None
    delayed: List[Stroke] = field(default_factory=list)
    connect_prev: bool = True
    connect_next: bool = True
    high_exit: bool = False
    high_entry_idx: int = 1
    has_dot_strokes: bool = False
    final_tail: Optional[Point] = None

    @classmethod
    def full_stops(cls, count: int = 1) -> Glyph:
        """Build a period or ellipsis from separate pen touches on the baseline."""
        spacing = 0.38
        dots = [[(0.24 + i * spacing, 0.07), (0.27 + i * spacing, 0.10)] for i in range(count)]
        return cls(
            strokes=dots,
            advance=0.52 + (count - 1) * spacing,
            connect_prev=False,
            connect_next=False,
            has_dot_strokes=True,
        )


def catmull_rom_spline(
    points: Sequence[Point],
    samples_per_segment: int = 12,
    alpha: float = 0.5,
) -> np.ndarray:
    """Return an interpolated path through points.

    Use samples_per_segment to set the resolution and alpha to control knot
    spacing. The default gives a centripetal Catmull-Rom curve.
    """
    pts = np.asarray(points, dtype=np.float64)
    n = len(pts)
    if n <= 1:
        return pts.copy()
    if n == 2:
        t = np.linspace(0.0, 1.0, max(2, samples_per_segment))[:, None]
        return pts[0] * (1.0 - t) + pts[1] * t

    p_start = 2.0 * pts[0] - pts[1]
    p_end = 2.0 * pts[-1] - pts[-2]
    ext = np.vstack([p_start, pts, p_end])
    # Evaluate all segments together. Weight the tangent at each knot by
    # the two adjacent chord intervals (centripetal Catmull-Rom).
    chord = np.diff(ext, axis=0)
    dt = np.maximum(np.linalg.norm(chord, axis=1, keepdims=True), 1e-6) ** alpha
    velocity = chord / dt
    tangent = (dt[1:] * velocity[:-1] + dt[:-1] * velocity[1:]) / (dt[:-1] + dt[1:])

    # Only the last segment includes its right endpoint.
    t = np.broadcast_to(
        np.linspace(0, 1, samples_per_segment, endpoint=False), (n - 1, samples_per_segment)
    ).copy()
    t[-1] = np.linspace(0, 1, samples_per_segment)
    t = t[:, :, None]
    blend = t * t * (3 - 2 * t)
    curve = (1 - blend) * pts[:-1, None] + blend * pts[1:, None]
    curve += (dt[1:-1, None] * t * (1 - t)) * ((1 - t) * tangent[:-1, None] - t * tangent[1:, None])
    return curve.reshape(-1, 2)


def _resample_by_arclength(pts: np.ndarray, step: float) -> np.ndarray:
    """Return points along pts at roughly equal distances of step pixels."""
    if len(pts) < 2:
        return pts
    diffs = np.diff(pts, axis=0)
    distances = np.concatenate([[0.0], np.cumsum(np.hypot(diffs[:, 0], diffs[:, 1]))])
    total = float(distances[-1])
    if total < step:
        return pts
    targets = np.linspace(0.0, total, max(2, int(math.ceil(total / step)) + 1))
    return np.column_stack(
        [np.interp(targets, distances, pts[:, 0]), np.interp(targets, distances, pts[:, 1])]
    )


def _apply_hand_tremor(
    pts: np.ndarray, rng: np.random.Generator, amplitude: float, height: float
) -> np.ndarray:
    """Offset pts by the tremor amplitude, sampling rng about once per letter height."""
    n = len(pts)
    if n < 8 or amplitude <= 0.0:
        return pts
    # Anchor small hand movements to distance travelled. Interpolating by
    # knot index would concentrate several shakes in a single tight bend.
    delta = np.diff(pts, axis=0)
    distance = np.cumsum(np.hypot(delta[:, 0], delta[:, 1]))
    if distance[-1] < 1e-6:
        return pts
    t = np.r_[0.0, distance / distance[-1]]
    knots = max(4, min(18, int(distance[-1] / height)))
    phase = t * (knots - 1)
    lo = np.minimum(phase.astype(int), knots - 2)
    f = phase - lo
    mix = (f * f * (3 - 2 * f))[:, None]
    offsets = rng.normal(0.0, amplitude, size=(knots, 2))
    noise = offsets[lo] + mix * (offsets[lo + 1] - offsets[lo])
    return pts + noise * np.sin(np.pi * t)[:, None]


def _draw_spiral_binding(img: Image.Image, height: int, rng, hole_spacing: int = 58) -> Image.Image:
    """Return img bound along its height, varying the hole_spacing slightly with rng."""
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    y = 38
    while y < height - 28:
        hx = 56 + round(1.4 * math.sin(y / 410) + rng.normal(0, 0.52))
        hw, hh = int(rng.integers(10, 13)), int(rng.integers(12, 15))
        for pad in range(11, 0, -1):
            draw.ellipse(
                (hx - hw - pad, y - hh - pad + 4, hx + hw + pad + 2, y + hh + pad + 4),
                fill=(38, 31, 30, (12 - pad) * 4),
            )
        draw.rounded_rectangle(
            (hx - hw, y - hh, hx + hw, y + hh),
            radius=4,
            fill=(74, 72, 68, 255),
            outline=(118, 114, 110, 200),
            width=1,
        )
        draw.line(
            [(hx - hw + 2, y + hh - 1), (hx + hw - 2, y + hh - 1)],
            fill=(155, 152, 148, 180),
            width=1,
        )
        draw.arc((-16, y - 5, hx + 20, y + 17), start=190, end=355, fill=(0, 0, 0, 58), width=11)
        draw.arc(
            (-16, y - 10, hx + 20, y + 12), start=185, end=358, fill=(62, 60, 56, 245), width=9
        )
        draw.arc(
            (-16, y - 11, hx + 20, y + 11), start=190, end=352, fill=(136, 132, 122, 235), width=5
        )
        draw.arc(
            (-13, y - 12, hx + 17, y + 8), start=205, end=335, fill=(228, 224, 214, 220), width=2
        )
        y += hole_spacing + int(rng.integers(-1, 2))
    out = img.convert("RGBA")
    out.alpha_composite(overlay)
    return out.convert("RGB")


def generate_ruled_paper(
    opts: RenderOptions, theme_name: str, rng: np.random.Generator
) -> Image.Image:
    """Return a blank sheet for theme_name using opts for dimensions and rng for grain."""
    validate_dimensions(line_spacing=opts.line_spacing)
    theme = THEMES[theme_name]
    w, h = opts.page_width, opts.page_height
    base = np.empty((h, w, 3), dtype=np.float32)
    base[:, :, 0] = theme["paper_rgb"][0]
    base[:, :, 1] = theme["paper_rgb"][1]
    base[:, :, 2] = theme["paper_rgb"][2]

    if opts.enable_paper_lighting:
        yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
        xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
        light = 1.02 - 0.042 * (1.0 - xx) * 0.55 - 0.028 * yy * 0.5
        spine = 1.0 - (
            0.095 if (theme["spiral_binding"] and opts.enable_spiral) else 0.072
        ) * np.exp(-xx * 13.0)
        cx, cy = (xx - 0.5) * 2.0, (yy - 0.5) * 2.0
        vignette = 1.0 - 0.026 * (cx * cx + 0.55 * cy * cy)
        base *= (light * spine * vignette)[:, :, None]
        noise = rng.normal(0.0, theme["grain_std"], size=(h, w, 1)).astype(np.float32)
        base += noise
        np.clip(base, 0, 255, out=base)

    img = Image.fromarray(base.astype(np.uint8))
    del base
    draw = ImageDraw.Draw(img)
    if theme.get("rule_rgb") is None:
        return img
    if theme.get("register_frame"):
        ml = int(opts.left_margin - 20)
        mr = int(opts.page_width - opts.right_margin + 36)
        hdr_y = int(opts.top_margin - opts.line_spacing * 0.92)
        rule_col = (*theme["rule_rgb"], 195)
        pink_col = (*theme["margin_rgb"], 210)
        teal_col = (*theme["top_accent_rgb"], 215)
        # ruled lines
        y = float(opts.top_margin)
        while y < h - 75:
            draw.line([(40, y), (w - 40, y)], fill=rule_col, width=1)
            y += opts.line_spacing
        # header lines
        draw.line([(40, hdr_y - 7), (w - 40, hdr_y - 7)], fill=pink_col, width=2)
        draw.line([(40, hdr_y + 1), (w - 40, hdr_y + 1)], fill=teal_col, width=2)
        # margin lines
        draw.line([(ml - 9, 40), (ml - 9, h - 40)], fill=pink_col, width=2)
        draw.line([(ml, 40), (ml, h - 40)], fill=pink_col, width=2)
        draw.line([(mr, 40), (mr, h - 40)], fill=pink_col, width=2)
        draw.line([(mr + 9, 40), (mr + 9, h - 40)], fill=pink_col, width=2)
        if opts.enable_paper_lighting:
            arr = np.asarray(img, dtype=np.float32)
            noise = rng.normal(0.0, theme["grain_std"], size=(h, w))
            for c in range(3):
                arr[:, :, c] = np.clip(arr[:, :, c] + noise, 0, 255)
            img = Image.fromarray(arr.astype(np.uint8))
        return img
    rule_c, margin_c = theme["rule_rgb"], theme["margin_rgb"]

    if theme["header_double_red"]:
        hy = int(round(opts.top_margin - opts.line_spacing * 1.45))
        if hy > 16:
            draw.line([(0, hy), (w, hy)], fill=margin_c, width=2)
            draw.line([(0, hy + 7), (w, hy + 7)], fill=margin_c, width=1)
    else:
        hy = int(round(opts.top_margin - opts.line_spacing * 1.05))
        draw.line([(0, hy), (w, hy)], fill=rule_c, width=2)
        if opts.enable_date_marks:
            dx, dy, sc = w - 190, hy - 34, (128, 126, 132)
            draw.line([(dx, dy + 18), (dx + 32, dy + 18)], fill=sc, width=1)
            draw.line([(dx + 40, dy + 18), (dx + 52, dy + 2)], fill=sc, width=1)
            draw.line([(dx + 58, dy + 18), (dx + 88, dy + 18)], fill=sc, width=1)
            draw.line([(dx + 96, dy + 18), (dx + 108, dy + 2)], fill=sc, width=1)
            draw.line([(dx + 114, dy + 18), (dx + 150, dy + 18)], fill=sc, width=1)

    y = opts.top_margin
    while y < h - opts.line_spacing * 0.4:
        segs = 10
        xs = np.linspace(0, w, segs)
        dy_r = rng.normal(0.0, 0.30, size=segs) if opts.enable_paper_lighting else np.zeros(segs)
        # Distribute the rule over adjacent rows at subpixel positions. Rounding
        # the control points makes the printed line jump at every small bend.
        offsets = np.interp(np.arange(w), xs, dy_r) + y
        top = math.floor(offsets.min())
        bottom = math.ceil(offsets.max()) + 2
        bins = np.arange(top, bottom)[:, None]
        coverage = np.clip(1.5 - np.abs(bins - (offsets + 0.5)), 0, 1)
        mask = Image.fromarray(np.rint(coverage * 255).astype(np.uint8))
        img.paste(rule_c, (0, top, w, bottom), mask)
        y += opts.line_spacing

    mx = int(round(opts.left_margin - 26))
    draw.line([(mx, 0), (mx, h)], fill=margin_c, width=2)
    if theme["double_margin"]:
        draw.line([(mx - 9, 0), (mx - 9, h)], fill=margin_c, width=1)

    if theme["spiral_binding"] and opts.enable_spiral:
        img = _draw_spiral_binding(img, h, rng, hole_spacing=58)

    return img


# Triangular weights over roughly three nib widths of evenly spaced ink.
_NIB_WINDOW = np.asarray([1, 2, 3, 4, 5, 6, 7, 8, 7, 6, 5, 4, 3, 2, 1]) / 64.0


def _ease_turns(points):
    """Smooth the pen's path through tight bends while keeping both endpoints fixed."""
    # Apply this after resampling. A control-point average would pull the
    # corners of small loops much harder than the long lines beside them.
    if len(points) < len(_NIB_WINDOW):
        return points
    reach = len(_NIB_WINDOW) // 2
    left = 2 * points[0] - points[reach:0:-1]
    right = 2 * points[-1] - points[-2 : -reach - 2 : -1]
    padded = np.concatenate((left, points, right))
    return np.column_stack([np.convolve(axis, _NIB_WINDOW, mode="valid") for axis in padded.T])


def _draw_variable_width_stroke(
    draw: ImageDraw.ImageDraw,
    pts: np.ndarray,
    color_rgb: RGB,
    base_alpha: int,
    base_width: float,
    rng: np.random.Generator,
    is_dot: bool = False,
    pen: str = "ballpoint",
    *,
    freehand: bool = False,
    writing: bool = False,
    role: str = "freehand",
    owners=None,
) -> None:
    """Paint pts onto draw in color_rgb, varying base_alpha and base_width with rng.

    The pen controls texture. is_dot marks a tap, freehand allows a looser
    stroke and writing enables the pressure profile for letters.
    """
    if len(pts) == 0:
        return
    capture = getattr(draw._image, "_aw_capture", None)
    if capture is not None:
        capture.emit(
            pts,
            color_rgb,
            base_width,
            base_alpha / 255,
            role,
            capture.opts.supersample,
            owners=owners,
        )
        return
    if is_dot and writing:
        # The pen moves a fraction of a nib as it touches and leaves the paper.
        x, y = pts[0]
        length = base_width * rng.uniform(0.15, 0.74)
        dx, dy = rng.uniform(-0.8, 0.2) * length, length
        for t in (-0.45, 0.0, 0.55):
            px, py = x + t * dx, y + t * dy
            r = max(0.65, base_width * (0.49 - t * 0.16))
            draw.ellipse((px - r, py - r, px + r, py + r), fill=(*color_rgb, base_alpha))
        return
    if is_dot:
        p = pts[0]
        rx = max(1.2, base_width * float(rng.uniform(0.68, 0.86)))
        ry = max(1.1, base_width * float(rng.uniform(0.58, 0.76)))
        a = int(np.clip(base_alpha + rng.normal(4, 6), 210, 255))
        draw.ellipse((p[0] - rx, p[1] - ry, p[0] + rx, p[1] + ry), fill=(*color_rgb, a))
        return

    dense = _resample_by_arclength(pts, step=max(0.45, base_width * 0.20))
    if writing:
        dense = _ease_turns(dense)
    n = len(dense)
    if n == 1:
        p, r = dense[0], max(1.0, base_width * 0.52)
        draw.ellipse((p[0] - r, p[1] - r, p[0] + r, p[1] + r), fill=(*color_rgb, base_alpha))
        return

    dx, dy = np.gradient(dense[:, 0]), np.gradient(dense[:, 1])
    speed = np.hypot(dx, dy) + 1e-6
    downward = np.clip(dy / speed, -1.0, 1.0)
    ddx, ddy = np.gradient(dx), np.gradient(dy)
    pool = np.clip((np.abs(dx * ddy - dy * ddx) / (speed**3 + 1e-6)) * base_width * 1.6, 0.0, 1.0)

    t = np.linspace(0.0, 1.0, n)
    if writing:
        # Arc-length samples have constant spacing. Use distance in nib widths
        # for loading and release, so a joined word doesn't get a longer taper.
        length = (n - 1) * max(0.45, base_width * 0.20) / max(0.45, base_width)
        knots = max(3, 1 + round(length / 7))
        pressure = np.interp(t, np.linspace(0, 1, knots), rng.normal(0, 0.080, knots))
        contact = np.minimum(1, t * length / min(0.24 * length, 2.1))
        release = np.minimum(1, (1 - t) * length / min(0.35 * length, rng.uniform(2.4, 5.0)))
        taper = 0.68 + 0.32 * contact - 0.54 * (1 - release)
        # The wrist loads the nib during a pull and relaxes on a rising join.
        # Ease the change of load through tight turns.
        pull = np.convolve(np.pad(downward, 2, mode="edge"), [0.12, 0.2, 0.3, 0.23, 0.15], "valid")
        light = np.maximum(0, -pull) * (1 - pool)
        load = 1 + 0.18 * pull - 0.11 * light + pressure + 0.055 * pool
        # Pillow includes both endpoints of a dab. Compensate for its extra
        # pixel, especially on the small counters of the compact alphabets.
        radii = np.maximum(0.16 * base_width, base_width * 0.5 * load * taper - 0.30)
        deposit = 12 * pull - 20 * light + 16 * pool + 106 * pressure - 49 * (1 - taper)
        if pen == "gel":
            deposit *= 0.45
        alpha_arr = np.clip(base_alpha - 9 + deposit, 112, 255).astype(int)
    else:
        ef_in = min(0.05, 10.0 / n)
        ef_out = min(0.10, 16.0 / n)
        taper = np.where(
            t < 0.5,
            0.71 + 0.29 * np.minimum(1.0, t / ef_in),
            0.48 + 0.52 * np.minimum(1.0, (1.0 - t) / ef_out),
        )
        touch_blob = np.exp(-((t / 0.045) ** 2)) * 0.20
        p_noise = rng.normal(0.0, 0.036, size=min(20, max(5, n // 20)))
        p_wobble = np.interp(t, np.linspace(0.0, 1.0, len(p_noise)), p_noise)
        up_dry = np.clip(-downward - 0.20, 0.0, 0.80)
        radii = np.clip(
            (base_width * 0.5)
            * (1.0 + 0.19 * downward + 0.15 * pool + touch_blob * 0.6 + p_wobble - 0.10 * up_dry)
            * taper,
            base_width * 0.225,
            base_width * 0.72,
        )
        alpha_arr = np.clip(
            base_alpha + 22.0 * pool + 8.0 * touch_blob + 6.0 * downward - 16.0 * up_dry,
            155,
            255,
        ).astype(np.int32)
    if pen == "fountain":
        # Projection on the angled nib axis makes one diagonal broader than the other.
        radii *= 0.72 + 0.79 * np.abs(0.76 * dx + 0.65 * dy) / speed
    elif pen == "gel":
        radii = 0.42 * radii + 0.58 * base_width * 0.5
    if freehand:
        # Pressure changes over the course of one pen sweep. Downstrokes
        # and turns already have extra ink from the nib model above.
        knots = max(4, n // 45)
        pressure = np.interp(t, np.linspace(0, 1, knots), rng.uniform(0.65, 1.35, knots))
        radii *= pressure
        alpha_arr = np.clip(alpha_arr + 135 * (pressure - 1), 140, 255).astype(int)

    for (px, py), r, a in zip(dense, radii, alpha_arr):
        draw.ellipse(
            (px - r, py - r, px + r, py + r),
            fill=(color_rgb[0], color_rgb[1], color_rgb[2], int(a)),
        )


class _LetterTransform(NamedTuple):
    """Shared mapping for a letter's main strokes, dots and crossbars."""

    scale_x: float
    scale_y: float
    slant: float
    baseline_shift: float
    proportions: Optional[Rhythm]
    size: float


class _WordMotion:
    """Keep the slant, baseline and spacing of neighbouring letters in step."""

    def __init__(self, engine, word, style, rng, start_x, scale_mult, stroke_mult, precise):
        """Sample one word before placing any of its individual letters."""
        opts = engine.opts
        self.opts = opts
        self.start_x = start_x
        self.supersample = max(1, min(3, opts.supersample))
        self.precise = precise
        self.free_paper = engine.free_paper
        self.drift = self.bounce = self.stride = 0.0
        self.base_height = opts.x_height * scale_mult
        self.rhythm = RHYTHMS.get(engine.hand, RHYTHMS["ruled"])
        self.pace = 0.0 if precise else engine.pace
        self.fatigue = 0.0 if precise else engine._fatigue_effect
        stroke_mult *= 1 - 0.08 * self.pace - 0.12 * self.fatigue
        if precise:
            stroke_mult = min(stroke_mult, scale_mult**0.5)
        self.usable_width = max(1.0, opts.page_width - opts.left_margin - opts.right_margin)
        lean = lift = 0.0
        if opts.enable_drift and not precise:
            progress = (start_x - opts.left_margin) / self.usable_width
            lean, pressure, lift = engine.motion.advance(rng, self.pace, self.fatigue, progress)
            stroke_mult *= pressure
            self.pace += engine.motion.pace
        self.jitter = self.rhythm.swing * (1 + 0.36 * self.pace + 0.30 * self.fatigue)
        if not precise:
            stroke_mult *= self.rhythm.weight
        # Sample even for precise labels so the rest of a seeded page stays in sync.
        self.scale_x = float(rng.uniform(0.93, 1.08)) if opts.enable_allographs else 1.0
        self.scale_y = float(rng.uniform(0.94, 1.06)) if opts.enable_allographs else 1.0
        self.baseline_shift = (
            float(np.clip(rng.normal(0.0, 1.0), -2.2, 2.2)) if opts.enable_drift else 0.0
        )
        word_slant_delta = (
            float(np.clip(rng.normal(0.0, 0.025), -0.055, 0.055)) if opts.enable_drift else 0.0
        )
        rotation = (
            math.radians(float(np.clip(rng.normal(0.0, 0.45), -0.9, 0.9)))
            if opts.enable_drift
            else 0.0
        )
        self.slope = math.sin(rotation)
        if precise:
            self.scale_x = self.scale_y = 1.0
            self.baseline_shift = word_slant_delta = self.slope = 0.0
        else:
            self.baseline_shift = (
                self.baseline_shift * 0.035 * self.jitter + lift
            ) * self.base_height
            if opts.enable_drift:
                self.scale_y *= 1 + engine.motion.size
                self.slope *= 1.55 * self.rhythm.swing
            word_slant_delta = (
                word_slant_delta * 1.15 * self.jitter
                + lean
                + 0.048 * self.pace
                + 0.042 * self.fatigue
            )
        self._apply_style(word, style, stroke_mult, word_slant_delta)

    def _apply_style(self, word, style, stroke_mult, slant_delta):
        """Apply script placement, emphasis and the quicker pace of short words."""
        opts = self.opts
        is_script_style = style.sub or style.sup
        self.height = self.base_height * (0.62 if is_script_style else 1.0)
        self.script_offset = 0.0
        if style.sub:
            self.script_offset = 0.28 * self.base_height
        elif style.sup:
            self.script_offset = -0.92 * self.base_height
        self.slant = (
            math.tan(math.radians(opts.slant_deg + (6.0 if style.italic else 0.0))) + slant_delta
        )
        stroke_mult = (
            stroke_mult * (1.28 if style.bold else 1.0) * (0.80 if is_script_style else 1.0)
        )

        # Familiar function words tend to get a lighter, quicker stroke.
        letter_count = sum(ch.isalpha() for ch in word)
        self.alpha_shift, self.space_shift = 0.0, 0.0
        if opts.enable_speed_variation and not self.precise:
            if word.lower().strip(".,;:!?") in _FAST_WORDS or letter_count <= 2:
                self.height *= 0.975
                stroke_mult *= 0.94
                self.alpha_shift = -9.0
                self.space_shift = 0.018
            elif letter_count >= 8:
                self.height *= 1.018
                stroke_mult *= 1.04
                self.alpha_shift = 7.0
                self.space_shift = -0.006

        self.stroke_mult = stroke_mult

    def place(self, cursor_x, ch, base_ch, style, line_phase, line_arc_amp, rng):
        """Return the letter's scale and transform, including a superscript or subscript."""
        opts = self.opts
        unicode_sub = ch in UNICODE_SUB_MAP
        unicode_sup = ch in UNICODE_SUP_MAP
        is_script = unicode_sub or unicode_sup
        line_progress = float(np.clip((cursor_x - opts.left_margin) / self.usable_width, 0.0, 1.0))
        self.drift = 0.69 * self.drift + float(rng.normal(0, 0.034)) * self.jitter

        letter_scale = 0.62 if is_script and not (style.sub or style.sup) else 1.0
        scale_x = (
            self.height
            * letter_scale
            * self.scale_x
            * (float(rng.uniform(0.94, 1.06)) if opts.enable_allographs else 1.0)
        )
        scale_y = (
            self.height
            * letter_scale
            * self.scale_y
            * (float(rng.uniform(0.94, 1.06)) if opts.enable_allographs else 1.0)
        )
        local_slant = self.slant + (
            0.032 * line_progress + self.drift if opts.enable_drift else 0.0
        )
        if self.precise:
            local_slant = self.slant * 0.58
            scale_x = scale_y = self.height * letter_scale
        elif opts.x_height <= 18 and base_ch in "oaemnu":
            scale_x *= 1.045

        if opts.enable_drift and not self.precise:
            arc = line_arc_amp * math.sin(math.pi * line_progress)
            # Neighbouring letters move together. Reset at each word
            # without imposing a repeating wave across the page.
            self.bounce = 0.55 * self.bounce + rng.normal(0, 0.031)
            phase = line_phase + line_progress * (10 + 3 * math.cos(line_phase))
            wave = 0.062 * math.sin(phase) + 0.031 * math.sin(phase * 2.36)
            y_jitter = self.jitter * (arc + self.height * (wave + self.bounce))
        else:
            y_jitter = 0.0
        limit = self.height * 0.115
        rotation_shift = max(-limit, min(limit, (cursor_x - self.start_x) * self.slope))
        y_jitter += self.baseline_shift + rotation_shift
        if not self.free_paper:
            # On ruled sheets the writer periodically corrects toward the rule.
            reach = 0.17 * self.height
            y_jitter = reach * math.tanh(y_jitter / reach)
        y_jitter += self.script_offset
        if unicode_sub and not style.sub:
            y_jitter += 0.28 * self.base_height
        elif unicode_sup and not style.sup:
            y_jitter -= 0.92 * self.base_height
        # Widen the bowl of a compact letter without lengthening its stems.
        proportions = self.rhythm if not self.precise and base_ch.islower() else None
        return letter_scale, _LetterTransform(
            scale_x, scale_y, local_slant, y_jitter, proportions, style.size
        )

    def advance(self, word, index, glyph, scale_x, letter_scale, rng):
        """Return the horizontal advance, including the gap before the next letter."""
        opts = self.opts
        next_ch = word[index + 1] if index + 1 < len(word) else ""
        extra_gap = -0.02 if glyph.high_exit else 0.0
        if next_ch and next_ch in ".,;:!?":
            extra_gap += 0.14
        spacing = opts.letter_spacing + self.space_shift + extra_gap
        if opts.enable_allographs and not self.precise:
            self.stride = 0.47 * self.stride + rng.normal(0, self.rhythm.spacing)
            # Let a broader bowl push the next stroke away a little.
            stretch = scale_x / (self.height * letter_scale) - 1
            spacing += self.stride + 0.43 * glyph.advance * stretch
        if self.precise:
            spacing = opts.letter_spacing
        else:
            spacing += -0.035 * self.pace - 0.022 * self.fatigue
            if opts.enable_pen_lifts:
                spacing += PAIR_SPACE.get(word[index : index + 2], 0.0)
        return (glyph.advance + spacing) * self.height * letter_scale


@dataclass
class _WordStrokes:
    """Joined strokes and late marks, with the letter indices owning each pen contact."""

    runs: List[Tuple[Stroke, bool]] = field(default_factory=list)
    marks: List[Tuple[Stroke, bool, str]] = field(default_factory=list)
    crossbars: List[Tuple[int, Stroke]] = field(default_factory=list)
    contacts: Dict[int, List[int]] = field(default_factory=dict)
    active: Optional[Stroke] = None
    right_edge: Optional[float] = None
    previous: Optional[Glyph] = None
    run_length: int = 0

    def lift(self):
        """Finish the connected run before starting a new contact."""
        if self.active is not None:
            self.runs.append((self.active, False))
            self.active = None

    def can_join(self, word, index, glyph, motion, rng):
        """Decide whether the first stroke can continue the previous letter."""
        ch = word[index]
        joined = (
            not motion.precise
            and ch not in UNICODE_SUB_MAP
            and ch not in UNICODE_SUP_MAP
            and self.active is not None
            and self.previous is not None
            and self.previous.connect_next
            and glyph.connect_prev
            and len(glyph.strokes) == 1
            and join_at(
                word,
                index,
                self.run_length,
                motion.pace,
                motion.opts.enable_pen_lifts,
                rng,
                motion.rhythm.lift_rate,
            )
        )
        self.run_length = self.run_length + 1 if joined else 1
        return joined

    def start(self, mapped, index, is_dot, connect_next):
        """Keep a connectable exit open until the next letter is known."""
        self.lift()
        self.contacts[id(mapped)] = [index]
        if connect_next and not is_dot:
            self.active = mapped
        else:
            self.runs.append((mapped, is_dot))


class RuledEngine:
    """Render using the concrete style's letter shapes and defaults."""

    options_type = RenderOptions
    hand = "ruled"
    default_theme: str
    glyphs: Dict[str, Glyph]
    variants: Dict[str, List[List[Point]]]
    full_width_title = False

    def __init__(self, options: Optional[RenderOptions] = None, **kwargs) -> None:
        """Set up the engine with the selected options, applying kwargs as per-job overrides."""
        if options is None:
            self.opts = self.options_type(**kwargs)
        else:
            self.opts = replace(options, **kwargs)

        from .pens.adapters import configure

        reference = self.options_type.stroke_width
        explicit = "stroke_width" in kwargs or self.opts.stroke_width != reference
        self.inline_pens = {}
        self.pen_settings = configure(self.opts, reference, explicit)
        self.opts.stroke_width = reference
        validate_hand(
            self.opts.pen,
            self.opts.speed,
            self.opts.fatigue,
            min_spacing=self.opts.min_spacing,
            max_spacing=self.opts.max_spacing,
            randomize_space=self.opts.randomize_space,
            starting_fatigue=self.opts.starting_fatigue,
            fatigue_rate=self.opts.fatigue_rate,
            max_fatigue=self.opts.max_fatigue,
            continuous_fatigue=self.opts.continuous_fatigue,
        )
        self.motion = Movement()
        self.show_through = 0.025
        self.underlined = False
        self.free_paper = False
        self.pace = SPEEDS[self.opts.speed]
        self.fatigue = self.opts.starting_fatigue
        self.spacing_rng = np.random.default_rng(self.opts.seed)
        self.figures = {}

    @property
    def _fatigue_effect(self) -> float:
        """Scale pen movement without changing the fatigue carried between rows."""
        if self.fatigue <= 1:
            return self.fatigue
        # Linear pressure loss would give strokes a negative width at high fatigue.
        # Ease the changes above 1 so even a very tired hand can still write.
        extra = self.fatigue - 1
        return 1 + extra / (1 + extra / 4)

    def _advance(self, ch):
        """Return the advance of ch in x-heights, with a fallback for missing glyphs."""
        g = self.glyphs.get(ch)
        return g.advance if g else 0.55

    def _measure_word(
        self, word: str, scale_mult: float = 1.0, style: Optional[TextStyle] = None
    ) -> float:
        """Return the width of word in pixels at scale_mult with the supplied style."""
        total = 0.0
        styled_script = bool(style and (style.sub or style.sup))
        for i, ch in enumerate(word):
            unicode_script = ch in UNICODE_SUB_MAP or ch in UNICODE_SUP_MAP
            base_ch = UNICODE_SUB_MAP.get(ch, UNICODE_SUP_MAP.get(ch, ch))
            letter_scale = 0.62 if (styled_script or unicode_script) else 1.0
            if ch in self.figures:
                total += self.figures[ch].width
            else:
                total += self._advance(base_ch) * letter_scale
            if i < len(word) - 1:
                pair_space = (
                    PAIR_SPACE.get(word[i : i + 2], 0.0) if self.opts.enable_pen_lifts else 0.0
                )
                total += (self.opts.letter_spacing - self.pace * 0.035 + pair_space) * letter_scale
        return total * self.opts.x_height * scale_mult

    def gap(self, left, right):
        """Return the word gap in x-heights for the letters where left ends and right begins."""
        letters = [self._advance(ch) for ch in left[-3:] + right[:3] if ch.isalpha()]
        scale = min(1.03, max(0.77, sum(letters) / len(letters))) if letters else 0.96
        return self.opts.word_spacing * scale * (0.87 - 0.042 * self.pace)

    def _wrap_styled_spans(self, spans, max_width, scale_mult=1.0):
        """Return token lines that fit max_width pixels after measuring spans at scale_mult."""
        from ._flow import wrap

        return wrap(self, spans, max_width, scale_mult)

    def _jitter_allograph(self, raw_pts: Sequence[Point], rng: np.random.Generator) -> List[Point]:
        """Return raw_pts varied by rng, moving endpoints less than interior points."""
        if not self.opts.enable_allographs:
            return list(raw_pts)
        n = len(raw_pts)
        return [
            (
                x + float(rng.normal(0.0, 0.008 if i in (0, n - 1) else 0.022)),
                y + float(rng.normal(0.0, 0.008 if i in (0, n - 1) else 0.022)),
            )
            for i, (x, y) in enumerate(raw_pts)
        ]

    def _map_points(
        self,
        raw_pts: Sequence[Point],
        ox: float,
        oy: float,
        sx: float,
        sy: float,
        slant_tan: float,
        dy_off: float,
        proportions=None,
        size=1.0,
    ) -> List[Point]:
        """Return raw_pts in supersampled pixel coordinates.

        Place the glyph at (ox, oy) with scales sx and sy. Apply slant_tan, a
        vertical offset dy_off and optional proportions before rasterizing.
        Enlarged words have extra space for the stems and loops at their size.
        """
        ss = self.opts.supersample
        if proportions:
            raw_pts = [
                (
                    x,
                    y * proportions.extension
                    + min(0.82, max(0, y)) * (proportions.body - proportions.extension),
                )
                for x, y in raw_pts
            ]
        if proportions and self.hand != "essay":
            # Keep neighbouring lines apart even on tightly ruled photos.
            # Shorten only the extensions, leaving the central letter intact.
            pitch = self.opts.line_spacing * max(1.0, size) / sy
            upper = max(0.48, min(1.0, (0.61 * pitch - 1) / 1.14))
            lower = max(0.42, min(1.0, 0.265 * pitch / 1.12))
            if upper < 1 or lower < 1:
                raw_pts = [
                    (x, 1 + (y - 1) * upper if y > 1 else y * lower if y < 0 else y)
                    for x, y in raw_pts
                ]
        elif self.hand == "essay":
            # This alphabet has ascenders of 2.52 and loops down to -2.34.
            # Reserve space for the next line without shrinking the small letters.
            pitch = self.opts.line_spacing * max(1.0, size) / sy
            upper = max(0.48, min(1.0, (0.58 * pitch - 1.12) / 1.52))
            lower = max(0.36, min(0.74, (0.29 * pitch - 0.12) / 2.34))
            raw_pts = [
                (x, 1.0 + (y - 1.0) * upper if y > 1.0 else y * lower if y < 0.0 else y)
                for x, y in raw_pts
            ]
        return [
            ((ox + (x + y * slant_tan) * sx) * ss, (oy + dy_off - y * sy) * ss) for x, y in raw_pts
        ]

    def _shape_stroke(self, glyph, stroke_index, word, index, joined, pace, rng, precise):
        """Return the points and dot flag for stroke_index of glyph.

        Use the letter at index in word, its joined state, pace and rng to choose
        a variant. The precise setting keeps the original path for small symbols.
        """
        stroke = glyph.strokes[stroke_index]
        is_dot = glyph.has_dot_strokes and len(stroke) <= 2
        letter = word[index]
        single_stroke = len(glyph.strokes) == 1
        if precise:
            return list(stroke), is_dot
        if not self.opts.enable_allographs:
            points = list(stroke)
            if single_stroke and letter in _STEM_EXITS and len(points) > 3:
                points = round_stem(points, rng, printed=self.hand == "css")
            return points, is_dot

        if single_stroke and letter in self.variants:
            variants = self.variants[letter]
            # Use the familiar shape more often at the start of a word.
            if rng.random() < (0.52 if index == 0 else 0.72):
                stroke = variants[int(rng.integers(len(variants)))]

        points = list(stroke)
        if is_dot:
            return points, is_dot
        if single_stroke:
            points = form(points, glyph, self.hand, word, index, joined, self.motion.forms, rng)
        if letter in "gpqjyf":
            points = finish_tail(points, letter, word, index, rng)
        if len(points) <= 3:
            return bend_stem(points, rng), is_dot

        if single_stroke:
            points = contextual_shape(points, letter, word, index, pace, rng)
        points = self._jitter_allograph(points, rng)
        end_of_word = index + 1 == len(word) or not word[index + 1].isalpha()
        if single_stroke and not joined and glyph.connect_prev:
            points = start_stroke(points, letter)
        if single_stroke and letter in _STEM_EXITS:
            terminal = letter in "til" and (end_of_word or not glyph.connect_next)
            points = round_stem(points, rng, terminal=terminal, printed=self.hand == "css")
            return points, is_dot
        if (
            end_of_word
            and glyph.final_tail is not None
            and points[-1][1] > -0.25
            and letter != "s"
            and stroke_index == len(glyph.strokes) - 1
            and rng.random() < 0.62
        ):
            x, y = glyph.final_tail
            # Skip a flourish that would double back over the existing exit.
            tail_x = x + float(rng.normal(0.0, 0.08))
            tail_y = y + float(rng.normal(0.0, 0.055))
            if tail_x > points[-1][0] + 0.07 and tail_y > points[-1][1]:
                points.append((tail_x, tail_y))
        return points, is_dot

    @staticmethod
    def _connect_stroke(run, points, glyph, high_exit, height, previous, letter):
        """Join the end of run to letter along the incoming pen direction.

        Coordinates are in drawing pixels, with y increasing downwards.
        Use height for the turn scale and the glyph entry for high exits.
        """
        from_stem = not high_exit and previous in _STEM_EXITS
        if from_stem:
            # A pen lift leaves a short tick. In a continuous stroke the
            # rising part of the next letter replaces it, from the low point.
            bottom = max(range(max(0, len(run) - 3), len(run)), key=lambda i: run[i][1])
            del run[bottom + 1 :]

        entry = glyph.high_entry_idx if high_exit else 1
        points = points[min(entry, len(points) - 1) :]
        if high_exit and letter in "rnmu":
            while len(points) > 1 and points[1][1] < points[0][1]:
                points = points[1:]
        if letter in "itj" and len(points) > 1:
            # A high approach must reach the tip, not splice into a stem
            # halfway up. For a tall t, let the pen retrace the upper shaft.
            peak = min(range(len(points)), key=lambda i: points[i][1])
            points = points[peak:]
            if letter == "t" and len(points) > 1:
                x, y = points[0]
                i = next((i for i, (_, v) in enumerate(points) if v > y + 0.35 * height), 1)
                u, v = points[i]
                depth = min(0.60 * height, 0.78 * (v - y))
                if depth > 0.0:
                    stem = x + (u - x) * depth / (v - y)
                    points = [(stem - 0.014 * height, y + depth), (x, y)] + points[i:]

        x0, y0 = run[-1]
        x1, y1 = points[0]
        dx, dy = x1 - x0, y1 - y0
        if len(run) > 1 and len(points) > 1 and dx > height * 0.14:
            # A cubic leaves the foot almost horizontally and follows the
            # next upstroke into the loop. Bound each handle by the gap.
            vx, vy = x0 - run[-2][0], y0 - run[-2][1]
            ux, uy = points[1][0] - x1, points[1][1] - y1
            slope = max(-0.85, min(0.82, vy / max(0.09 * height, vx)))
            if from_stem:
                slope = -0.045
            if uy >= 0:
                # The tip of i or j reverses direction. Approach it from
                # below, or follow the shoulder of a preceding r or o.
                ux, uy = (1.0, -0.20) if high_exit else (0.30, -1.0)
            ux = max(0.0, ux)
            enter = 1 / max(ux / (0.40 * dx), -uy / (0.40 * abs(dy) + 0.02 * height))
            leave = min(0.43 * dx, 0.36 * height)
            for t in (0.28, 0.57, 0.82):
                u = 1 - t
                blend = t * t * (3 - 2 * t)
                a, b = 3 * t * u * u * leave, 3 * t * t * u * enter
                run.append((x0 + blend * dx + a - b * ux, y0 + blend * dy + a * slope - b * uy))
        run.extend(points)

    @staticmethod
    def _vary_mark(mark, ch, dot, pace, rng):
        """Vary a dot or crossbar independently of the stroke it belongs to."""
        if dot and ch in ("i", "j"):
            offset = rng.normal(0.025 + pace * 0.038, 0.056)
            rise = rng.normal(0.0, 0.069)
            return [(x + offset, y + rise) for x, y in mark]
        if ch in ("t", "f"):
            mid = (mark[0][0] + mark[-1][0]) / 2
            reach = rng.uniform(0.77, 1.18)
            rise, angle = rng.normal(0, 0.059), rng.normal(0.04, 0.104)
            offset = rng.normal(0.02, 0.046)
            return [
                (mid + offset + (x - mid) * reach, y + rise + (x - mid) * angle) for x, y in mark
            ]
        return list(mark)

    @staticmethod
    def _trim_crossbar(bar, dot, gap):
        """Shorten a t bar near the following i or j without moving the stem crossing."""
        tip_x, tip_y = bar[-1]
        dot_x, dot_y = dot
        if abs(tip_y - dot_y) < gap and tip_x > dot_x - gap:
            centre = bar[len(bar) // 2][0]
            limit = max(centre + 0.25 * (tip_x - centre), dot_x - gap)
            bar[-1] = (min(tip_x, limit), tip_y)

    def _crossbars(self, word, bars, pace, supersample, precise, rng):
        """Yield strokes for the t bars in word, sometimes joining adjacent pairs.

        Use pace, supersample and rng to shape the bars. Keep separate marks
        when precise placement is required.
        """
        i = 0
        while i < len(bars):
            index, bar = bars[i]
            i += 1
            adjacent = i < len(bars) and bars[i][0] == index + 1
            if (
                self.opts.enable_tt_merge
                and adjacent
                and not precise
                and rng.random() < (0.22 if self.hand == "css" else 0.61) + 0.19 * pace
            ):
                _, next_bar = bars[i]
                i += 1
                middle = (
                    0.5 * (bar[1][0] + next_bar[1][0]),
                    0.5 * (bar[1][1] + next_bar[1][1]) - 1.5 * supersample,
                )
                yield [bar[0], middle, next_bar[-1]], False, "tt"
                continue

            if (
                not precise
                and self.opts.enable_allographs
                and word[max(0, index - 1) : index + 2].count("t") > 1
            ):
                centre = bar[len(bar) // 2][0]
                bar = [(centre + 0.72 * (x - centre), y) for x, y in bar]
            yield bar, False, "t"

    def _draw_word_strokes(self, draw, runs, marks, ink, width, alpha, height, rng, owners=None):
        # Finish the connected strokes before returning to dot i's and cross t's.
        """Paint the connected runs and delayed marks onto draw in the chosen ink.

        Use width and alpha as the base pressure, with height and rng controlling
        small variations along each stroke.
        """
        tremor = self.opts.tremor_amplitude * height if self.opts.enable_tremor else 0.0
        for points, is_dot in runs:
            opacity = int(np.clip(rng.normal(alpha, 6), 210, 255))
            weight = width * float(rng.uniform(0.96, 1.04))
            if is_dot:
                weight *= 1.21
                path = np.asarray(points, dtype=np.float64)
            else:
                path = _apply_hand_tremor(
                    catmull_rom_spline(points, samples_per_segment=12), rng, tremor, height
                )
            _draw_variable_width_stroke(
                draw,
                path,
                ink,
                opacity,
                weight,
                rng,
                is_dot=is_dot,
                pen=self.opts.pen,
                writing=True,
                role="tap" if is_dot else "run",
                owners=owners.get(id(points)) if owners else None,
            )

        for points, is_dot, letter in marks:
            base_alpha = 232 if letter in ("t", "tt", "f") else 242
            opacity = int(np.clip(rng.normal(base_alpha, 7), 212, 255))
            weight = width * (1.06 if is_dot else 0.86)
            if is_dot:
                path = np.asarray(points, dtype=np.float64)
            else:
                path = catmull_rom_spline(points, samples_per_segment=10)
            _draw_variable_width_stroke(
                draw,
                path,
                ink,
                opacity,
                weight,
                rng,
                is_dot=is_dot,
                pen=self.opts.pen,
                writing=True,
                role="dot" if is_dot else "crossbar",
                owners=owners.get(id(points)) if owners else None,
            )

    def _strike_word(self, draw, word, left, right, baseline, height, ink, supersample, rng):
        """Cross out word on draw between left and right at the given baseline.

        Scale the stroke by height and supersample. Use ink and rng to keep
        the strike consistent with the surrounding letters.
        """
        y = (baseline - height * 0.56) * supersample
        x0 = (left - 3.5) * supersample
        x1 = (right + 3.0) * supersample
        width = self.opts.stroke_width * supersample
        line = [
            (x0, y + 0.8 * supersample),
            (0.5 * (x0 + x1), y + rng.normal(0, 1.0) * supersample),
            (x1, y - 1.0 * supersample),
        ]
        _draw_variable_width_stroke(
            draw, catmull_rom_spline(line, 12), ink, 232, width * 0.84, rng, role="strike"
        )
        if len(word) >= 3:
            # For longer words, sweep back at a slightly different angle.
            sweep = [
                (x1, y - 0.12 * height * supersample),
                ((x0 + x1) * 0.5, y + 0.04 * height * supersample),
                (x0, y + 0.23 * height * supersample),
            ]
            _draw_variable_width_stroke(
                draw, catmull_rom_spline(sweep, 14), ink, 205, width * 0.74, rng, role="strike"
            )

    def _pair_shift(self, previous_edge, mapped, previous, motion, supersample, rng):
        """Keep the white gap in rn and cl readable after applying the letter transforms."""
        opts = self.opts
        # The projected edges include slant, stretch and the actual
        # exit path. A constant space can split a word or close the gap.
        clearance = opts.stroke_width * motion.stroke_mult + motion.height * rng.uniform(
            0.077, 0.114
        )
        if previous == "c":
            # Allow for the bowed l stem and round nib at the lip of c.
            clearance += 0.29 * opts.stroke_width * motion.stroke_mult
        error = clearance - (min(x for x, _ in mapped) - previous_edge) / supersample
        return max(-0.32 * motion.height, min(0.30 * motion.height, error))

    def _trace_letter(
        self, strokes, word, index, glyph, motion, cursor_x, baseline_y, transform, rng
    ):
        """Append this letter's contacts and return the adjusted left edge."""
        opts = self.opts
        supersample = motion.supersample
        ch = word[index]
        joined = strokes.can_join(word, index, glyph, motion, rng)
        previous_edge, strokes.right_edge = strokes.right_edge, None
        for stroke_index in range(len(glyph.strokes)):
            points, is_dot = self._shape_stroke(
                glyph, stroke_index, word, index, joined, motion.pace, rng, motion.precise
            )
            mapped = self._map_points(points, cursor_x, baseline_y, *transform)
            if (
                stroke_index == 0
                and previous_edge is not None
                and opts.enable_pen_lifts
                and not motion.precise
                and word[index - 1 : index + 1] in ("rn", "cl")
            ):
                shift = self._pair_shift(
                    previous_edge, mapped, word[index - 1], motion, supersample, rng
                )
                cursor_x += shift
                mapped = [(x + shift * supersample, y) for x, y in mapped]
            if word[index : index + 2] in ("rn", "cl"):
                edge = max(x for x, _ in mapped)
                if strokes.right_edge is None or edge > strokes.right_edge:
                    strokes.right_edge = edge

            if stroke_index == 0 and joined:
                strokes.contacts[id(strokes.active)].append(index)
                self._connect_stroke(
                    strokes.active,
                    mapped,
                    glyph,
                    strokes.previous.high_exit,
                    motion.height * supersample,
                    word[index - 1],
                    ch,
                )
                continue

            # Connecting across a round s that ends on the left would close it into an 8.
            round_s = ch == "s" and opts.enable_pen_lifts and points[-1][0] < points[0][0]
            connect_next = stroke_index == len(glyph.strokes) - 1 and glyph.connect_next
            strokes.start(mapped, index, is_dot, connect_next and not round_s)

        for mark in glyph.delayed:
            dot = glyph.has_dot_strokes and len(mark) <= 2
            if opts.enable_allographs and not motion.precise:
                mark_points = self._vary_mark(mark, ch, dot, motion.pace, rng)
            else:
                mark_points = list(mark)
            mapped = self._map_points(mark_points, cursor_x, baseline_y, *transform)
            if ch == "t":
                strokes.crossbars.append((index, mapped))
                continue
            if (
                dot
                and strokes.crossbars
                and strokes.crossbars[-1][0] == index - 1
                and not motion.precise
            ):
                gap = supersample * (opts.stroke_width * motion.stroke_mult + 0.105 * motion.height)
                self._trim_crossbar(strokes.crossbars[-1][1], mapped[0], gap)
            strokes.contacts[id(mapped)] = [index]
            strokes.marks.append((mapped, dot, ch))
        strokes.previous = glyph
        return cursor_x

    def _finish_word(self, draw, word, strokes, motion, style, ink, baseline_y, cursor_x, rng):
        """Paint the connected strokes first, then dots, crossbars and strike-through."""
        strokes.lift()
        supersample = motion.supersample
        start_x = motion.start_x
        contacts = strokes.contacts
        crossbars = strokes.crossbars
        bar_index = 0
        for bar in self._crossbars(word, crossbars, motion.pace, supersample, motion.precise, rng):
            count = len(bar[2])
            contacts[id(bar[0])] = [i for i, _ in crossbars[bar_index : bar_index + count]]
            bar_index += count
            strokes.marks.append(bar)
        alpha = 240 + motion.alpha_shift + (10 if style.bold else 0)
        width = self.opts.stroke_width * motion.stroke_mult * supersample
        capture = getattr(draw._image, "_aw_capture", None)
        if capture is not None:
            capture.word(word, start_x, baseline_y, cursor_x - start_x)
            contacts = {
                k: tuple(capture.owners[i] for i in indices) for k, indices in contacts.items()
            }
        self._draw_word_strokes(
            draw,
            strokes.runs,
            strokes.marks,
            ink,
            width,
            alpha,
            motion.height * supersample,
            rng,
            contacts,
        )
        if style.strike:
            self._strike_word(
                draw, word, start_x, cursor_x, baseline_y, motion.height, ink, supersample, rng
            )

    def _render_word(
        self,
        draw: ImageDraw.ImageDraw,
        hl_draw: Optional[ImageDraw.ImageDraw],
        word: str,
        start_x: float,
        baseline_y: float,
        ink_rgb: RGB,
        hl_rgb: RGB,
        style: TextStyle,
        rng: np.random.Generator,
        scale_mult: float = 1.0,
        stroke_mult: float = 1.0,
        line_phase: float = 0.0,
        line_arc_amp: float = 0.0,
        precise: bool = False,
    ) -> float:
        """Draw word from (start_x, baseline_y) and return the next horizontal position.

        The line renderer highlights complete phrases. Keep hl_draw and hl_rgb
        in the shared calling convention for the pen-path engines.
        The text style, scale_mult and stroke_mult modify the normal pen settings.
        Use rng for variation, line_phase and line_arc_amp for baseline movement,
        and precise for fixed glyphs in equations and diagrams.
        """
        motion = _WordMotion(self, word, style, rng, start_x, scale_mult, stroke_mult, precise)
        strokes = _WordStrokes()
        ink = style.color if style.color is not None else ink_rgb
        cursor_x = start_x
        for index, ch in enumerate(word):
            base_ch = UNICODE_SUB_MAP.get(ch, UNICODE_SUP_MAP.get(ch, ch))
            glyph = self.glyphs.get(base_ch)
            if ch in self.figures or glyph is None:
                strokes.lift()
                strokes.previous = None
                if ch in self.figures:
                    figure = self.figures[ch]
                    figure.draw(self, draw, cursor_x, baseline_y, motion.base_height, ink, rng)
                    cursor_x += figure.width * motion.base_height
                else:
                    cursor_x += 0.55 * motion.height
                continue

            letter_scale, transform = motion.place(
                cursor_x, ch, base_ch, style, line_phase, line_arc_amp, rng
            )
            cursor_x = self._trace_letter(
                strokes, word, index, glyph, motion, cursor_x, baseline_y, transform, rng
            )
            cursor_x += motion.advance(word, index, glyph, transform.scale_x, letter_scale, rng)

        self._finish_word(draw, word, strokes, motion, style, ink, baseline_y, cursor_x, rng)
        return cursor_x

    def _line_gaps(self, tokens, scale_mult, unit, max_width):
        """Fit natural gaps near the end of the line without changing explicit word spacing."""
        widths = sum(
            self._measure_word(w, scale_mult * st.size, st) for w, st in tokens if w != " "
        )
        gaps = {
            i: unit * style.size * self.gap(tokens[i - 1][0], tokens[i + 1][0])
            for i, (word, style) in enumerate(tokens)
            if word == " " and style.word_gap is None
        }
        shortage = max(0.0, widths + sum(gaps.values()) - max_width) if max_width else 0.0
        for i in reversed(list(gaps)[-4:]):
            reduction = min(0.16 * gaps[i], shortage)
            gaps[i] -= reduction
            shortage -= reduction
        return gaps

    def _space_width(self, tokens, i, gaps, unit, rng):
        """Return the width of the space at index i, accounting for punctuation and pace."""
        st = tokens[i][1]
        opts = self.opts
        spread = 0.17 + 0.035 * self.pace + 0.04 * self._fatigue_effect
        # Consume the usual draw so a spacing change keeps the same pen sequence.
        ratio = float(rng.uniform(1 - spread, 1 + spread))
        if st.word_gap is not None:
            return unit * st.size * st.word_gap
        if opts.enable_speed_variation:
            previous = tokens[i - 1][0]
            if previous.endswith((".", "!", "?", ":", ";")):
                ratio += 0.17
            elif previous.lower() in _FAST_WORDS:
                ratio -= 0.08
            if self.pace > 0:
                # Rushed strokes already reduce the advances. Keep the
                # spaces around narrow letters recognisable as word breaks.
                ratio = max(ratio, 0.76 + 0.19 * self.pace)
        return gaps[i] * ratio

    def _mask_underline(self, underline, writing, supersample):
        """Leave a gap in the underline wherever a descender crosses it."""
        # Dilate only the band around the underline, never an entire A4 page.
        alpha = underline.getchannel("A")
        bounds = alpha.getbbox()
        if bounds:
            x, y, right, bottom = bounds
            pad = max(1, round(self.opts.stroke_width * supersample * 0.85))
            box = (
                max(x - pad, 0),
                max(y - pad, 0),
                min(right + pad, alpha.width),
                min(bottom + pad, alpha.height),
            )
            letters = writing.crop(box).getchannel("A")
            halo = letters.filter(ImageFilter.MaxFilter(size=2 * pad + 1))
            alpha.paste(0, box, halo.point(lambda v: 185 if v > 68 else 0))
            underline.putalpha(alpha)

    def _underline_segments(self, tokens, positions, ink_rgb, scale_mult, cursor_x):
        """Group neighbouring underlined words that share a pen and colour."""
        segments = []
        start = last_end = None
        active_pen = active_color = None
        size = 1.0
        for index, left, right, pen in positions:
            style = tokens[index][1]
            color = style.color or ink_rgb
            if start is not None and (
                not style.underline or pen != active_pen or color != active_color
            ):
                end = last_end
                # Leave a little ink in an ordinary trailing space. Explicit
                # gaps and changes of size end exactly at the previous word.
                if (
                    not style.underline
                    and style.size == size == 1.0
                    and tokens[index - 1][0] == " "
                    and tokens[index - 1][1].word_gap is None
                ):
                    end = left - self.opts.word_spacing * self.opts.x_height * scale_mult * 0.6
                segments.append((start, end, active_color, size, active_pen))
                start = None
            if style.underline:
                if start is None:
                    start, active_color, size, active_pen = left, color, style.size, pen
                else:
                    size = max(size, style.size)
            last_end = right
        if start is not None:
            segments.append((start, cursor_x, active_color, size, active_pen))
        return segments

    def _draw_underlines(self, ink_layer, writing, segments, baseline_y, unit, stroke_mult, rng):
        """Draw each segment at the same depth relative to its text size."""
        capture = getattr(ink_layer, "_aw_capture", None)
        supersample = max(1, min(3, self.opts.supersample))
        masked = writing is not ink_layer
        layer = ink_layer if capture else Image.new("RGBA", ink_layer.size)
        draw = ImageDraw.Draw(layer)
        depth = rng.uniform(0.31, 0.47)
        for left, right, color, scale, pen in segments:
            if capture:
                capture.pen = pen
            y = (baseline_y + unit * scale * depth) * supersample
            pen_line(
                draw,
                [
                    (left * supersample, y),
                    (right * supersample, y + rng.normal(0, 0.09 * unit * supersample)),
                ],
                color,
                self.opts.stroke_width * stroke_mult * supersample * 0.88 * scale**0.66,
                rng,
                self.opts.pen,
                role="underline",
            )

        if capture:
            capture.pen = None
        if masked:
            self._mask_underline(layer, writing, supersample)
        if not capture:
            ink_layer.alpha_composite(layer)

    def _render_token_line(
        self,
        ink_layer: Image.Image,
        hl_layer: Image.Image,
        tokens: List[Tuple[str, TextStyle]],
        x_start: float,
        baseline_y: float,
        ink_rgb: RGB,
        hl_rgb: RGB,
        rng: np.random.Generator,
        scale_mult: float = 1.0,
        stroke_mult: float = 1.0,
        force_underline: bool = False,
        underline_color: Optional[RGB] = None,
        max_width: Optional[float] = None,
    ) -> float:
        """Draw styled tokens from (x_start, baseline_y) and return the final x coordinate.

        Paint ink_rgb on ink_layer and hl_rgb on hl_layer. Use scale_mult and
        stroke_mult to resize the writing, rng to vary it and max_width to limit
        the line. force_underline adds a rule in the optional underline_color.
        """
        opts = self.opts
        ss = max(1, min(3, opts.supersample))
        cursor_x = x_start
        line_phase = float(rng.uniform(0.0, math.tau))
        line_arc = float(rng.normal(0.0, 2.2)) if opts.enable_drift else 0.0

        inline_underline = not force_underline and any(
            style.underline for word, style in tokens if word != " "
        )
        use_mask = opts.enable_underline_mask and (force_underline or inline_underline)
        target_layer = Image.new("RGBA", ink_layer.size, (0, 0, 0, 0)) if use_mask else ink_layer
        draw = ImageDraw.Draw(target_layer)

        capture = getattr(ink_layer, "_aw_capture", None)
        positions = []
        unit = opts.x_height * scale_mult
        gaps = self._line_gaps(tokens, scale_mult, unit, max_width)
        active_marker = None
        last_word_end = x_start
        marker_size = 1.0

        def finish_highlight():
            """Include the spaces within the phrase, but leave the trailing space clear."""
            start, color = active_marker
            swipe(
                hl_layer,
                start * ss,
                last_word_end * ss,
                baseline_y * ss,
                unit * marker_size * ss,
                color,
                rng,
            )

        for i, (word, style) in enumerate(tokens):
            if word == " ":
                cursor_x += self._space_width(tokens, i, gaps, unit, rng)
                continue
            marker_color = (style.highlight_color or hl_rgb) if style.highlight else None
            if active_marker and (active_marker[1] != marker_color or marker_size != style.size):
                finish_highlight()
                active_marker = None
            if marker_color and not active_marker:
                active_marker = cursor_x, marker_color
                marker_size = style.size
            word_start = cursor_x
            pen = self.inline_pens.get(style.pen)
            if capture:
                capture.pen = pen
            cursor_x = self._render_word(
                draw,
                None,
                word,
                cursor_x,
                baseline_y,
                ink_rgb,
                hl_rgb,
                style,
                rng,
                scale_mult=scale_mult * style.size,
                stroke_mult=stroke_mult * style.size**0.66,
                line_phase=line_phase,
                line_arc_amp=line_arc,
            )
            if capture:
                capture.pen = None
            if inline_underline:
                positions.append((i, word_start, cursor_x, pen))
            last_word_end = cursor_x

        if active_marker:
            finish_highlight()
        if inline_underline:
            segments = self._underline_segments(tokens, positions, ink_rgb, scale_mult, cursor_x)
        elif force_underline and cursor_x > x_start:
            size = max(style.size for _, style in tokens)
            pen = self.inline_pens.get(tokens[0][1].pen)
            segments = [(x_start - 10.0, cursor_x + 12.0, underline_color or ink_rgb, size, pen)]
        else:
            segments = []

        if segments:
            self._draw_underlines(
                ink_layer, target_layer, segments, baseline_y, unit, stroke_mult, rng
            )
        if use_mask:
            ink_layer.alpha_composite(target_layer)

        return cursor_x

    def _composite_page(
        self,
        paper: Image.Image,
        ink_hi: Image.Image,
        hl_hi: Image.Image,
        prev_ink_alpha: Optional[Image.Image],
        tilt_deg: float,
        fill_rgb: RGB,
    ) -> Tuple[Image.Image, Image.Image]:
        """Return the finished RGB sheet and its ink alpha mask for the next page.

        Combine paper, ink_hi and hl_hi with any show-through from prev_ink_alpha.
        Rotate by tilt_deg and fill exposed corners with fill_rgb.
        """
        opts = self.opts
        ink = ink_hi.resize((opts.page_width, opts.page_height), resample=Image.Resampling.LANCZOS)
        highlight = hl_hi.resize(
            (opts.page_width, opts.page_height), resample=Image.Resampling.LANCZOS
        )
        ink_alpha = ink.getchannel("A")
        out = paper.convert("RGBA")

        if opts.enable_ghosting and prev_ink_alpha is not None:
            ghost_alpha = (
                prev_ink_alpha.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                .filter(ImageFilter.GaussianBlur(radius=1.1))
                .point(lambda v: int(v * self.show_through))
            )
            ghost = Image.new("RGBA", out.size, (82, 86, 108, 0))
            ghost.putalpha(ghost_alpha)
            out.alpha_composite(ghost)

        tint(out, highlight)

        if opts.enable_bleed:
            # Blur premultiplied colour so clear pixels don't give blue ink a black rim.
            bleed = ink.convert("RGBa").filter(ImageFilter.GaussianBlur(0.61)).convert("RGBA")
            bleed.putalpha(bleed.getchannel("A").point(lambda v: round(v * 0.11)))
            out.alpha_composite(bleed)

        # blend ink into the paper grain
        final_rgb = out.convert("RGB")
        for y in range(0, out.height, 128):
            box = (0, y, out.width, min(out.height, y + 128))
            paper_arr = np.asarray(final_rgb.crop(box), dtype=np.float32)
            ink_arr = np.asarray(ink.crop(box), dtype=np.float32)
            coverage = ink_arr[:, :, 3:4] / 255.0
            mult_rgb = (paper_arr * ink_arr[:, :, :3]) / 255.0
            blended = np.clip(paper_arr * (1.0 - coverage) + mult_rgb * coverage, 0, 255)
            final_rgb.paste(Image.fromarray(blended.astype(np.uint8)), box)
        rendered = ink_hi._aw_capture.render(self.pen_settings, final_rgb)
        final_rgb = rendered.image(final_rgb)
        if opts.enable_ghosting:
            ink_alpha = Image.fromarray(
                np.maximum(np.asarray(ink_alpha), np.asarray(rendered.mask()))
            )
        if abs(tilt_deg) > 1e-3:
            final_rgb = final_rgb.rotate(
                tilt_deg, resample=Image.Resampling.BICUBIC, expand=False, fillcolor=fill_rgb
            )
        return final_rgb, ink_alpha

    def check_blocks(self, blocks: List[Block]) -> None:
        """Warn about characters in blocks for which the current hand has no strokes."""
        allowed = (
            self.glyphs.keys()
            | UNICODE_SUB_MAP.keys()
            | UNICODE_SUP_MAP.keys()
            | self.figures.keys()
        )
        check_characters((s.text for b in blocks for s in b.spans), allowed)

    def render_pages(
        self,
        text: str,
        title: Optional[str] = None,
        theme: Optional[str] = None,
        fmt: str = "auto",
    ) -> List[Image.Image]:
        """Return images of text in fmt on the chosen theme, with an optional title."""
        return list(self.iter_pages(text, title, theme, fmt))

    def iter_pages(
        self,
        text: str,
        title: Optional[str] = None,
        theme: Optional[str] = None,
        fmt: str = "auto",
    ) -> Iterator[Image.Image]:
        """Yield images for text in fmt, using the requested theme and optional title."""
        if theme is None:
            theme = self.default_theme
        validate_dimensions(
            x_height=self.opts.x_height,
            stroke_width=self.opts.stroke_width,
            line_spacing=self.opts.line_spacing,
        )
        if theme not in THEMES:
            raise ValueError(f"Unknown theme '{theme}'. Choose from: {list(THEMES.keys())}")
        from ._layout import generated_pages

        yield from generated_pages(self, text, title, theme, fmt)

    def save(
        self,
        text: str,
        output_path: str,
        title: Optional[str] = None,
        theme: Optional[str] = None,
        fmt: str = "auto",
    ) -> List[str]:
        """Render text in fmt with the given title and theme to output_path.

        Return the saved filenames, preserving the engine's _pageN suffix for
        multi-page image exports.
        """
        from pathlib import Path

        from ._export import _save_images, save_pdf

        pages = self.iter_pages(text=text, title=title, theme=theme, fmt=fmt)
        target = Path(output_path)
        if not target.suffix:
            target = target.with_suffix(".pdf")
        if target.suffix.lower() == ".pdf":
            return [str(save_pdf(pages, target, dpi=self.opts.pdf_dpi))]
        return [str(p) for p in _save_images(pages, target, legacy_names=True)]
