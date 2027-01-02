"""Adapter between page engines and immutable logical drawing records."""

import math
from dataclasses import replace

import numpy as np
from PIL import Image

from .profiles import resolve
from .render import replay
from .types import PenSample, StrokeEvent


def configure(opts, reference, explicit):
    """Use the original width for layout, applying the nib scale only during replay."""
    if opts.width_is_explicit is not None:
        explicit = opts.width_is_explicit
    opts.width_is_explicit = explicit
    settings = resolve(
        opts.pen,
        pen_config=opts.pen_config,
        paper_surface=opts.paper_surface,
        seed=opts.seed,
        explicit_width=explicit,
    )
    if type(opts.stroke_width) not in (int, float) or not 0 < opts.stroke_width <= 48:
        raise ValueError("stroke_width must be in (0, 48] px")
    opts.pen = settings.profile.model
    opts.enable_bleed = opts.enable_underline_mask = False
    if opts.pen_config is None or opts.pen_config.motion_speed is None:
        settings = replace(
            settings,
            motion_speed={"careful": 5.5, "normal": 8.0, "rushed": 11.0}.get(opts.speed, 8.0),
        )
    return replace(settings, scale=settings.scale * opts.stroke_width / reference)


def bind_pens(engine, blocks):
    """Resolve each distinct inline pen once, before the first line is wrapped."""
    pens = {span.style.pen for block in blocks for span in block.spans if span.style.pen}
    engine.inline_pens = {pen: pen.settings(engine.pen_settings, engine.opts) for pen in pens}


def risk(engine, margin=None):
    """Check the largest nib footprint on the page, including inline pen changes."""
    opts = engine.opts

    def footprint(settings):
        """Return the largest tip reach and reference width in pixels for these settings."""
        profile = settings.profile
        width = opts.stroke_width * settings.scale
        reach = 1.65 if profile.model == "brush" else 0.95
        return width * math.sqrt(profile.aspect_ratio) * reach + 2, width

    radius, width = max(footprint(s) for s in (engine.pen_settings, *engine.inline_pens.values()))
    margin = min(opts.left_margin, opts.right_margin, opts.top_margin) if margin is None else margin
    if radius > min(margin, (opts.line_spacing - opts.x_height * 2.25) * 0.5):
        return [
            f"Allow {math.ceil(radius)} px around strokes at {width:.2f} px reference width. "
            "Check margins and descenders or explicitly increase line spacing."
        ]
    return []


class Capture:
    """Collect pen contacts in page coordinates before applying any ink."""

    def __init__(self, opts, page=0):
        """Start a page with an empty stroke list and no active inline pen."""
        self.opts = opts
        self.page = page
        self.events = []
        self.pen = None
        self.words = []
        self.start = 0
        self.owners = ()
        self.source = None
        self.y0 = 0
        self.dy = None

    def attach(self, image, y0=0, dy=None):
        """Bind a page or notebook band, including its offset and ruling curve."""
        image._aw_capture = self
        self.y0, self.dy = y0, dy
        self.columns = np.arange(len(dy)) if dy is not None else None
        return self

    def word(self, groups, x, y, advance):
        """Record a word's advance and assign one owner per letter group."""
        i = len(self.words)
        n = sum(map(len, groups))
        self.source = (self.start, self.start + n)
        self.start += n + 1
        self.owners = tuple(f"p{self.page}.w{i}.g{j}" for j in range(len(groups)))
        self.words.append((self.owners, float(x), float(y + self.y0), float(advance)))

    def emit(self, points, color, width, alpha, role, scale=1.0, owners=None):
        """Store a stroke in output pixels, following the current notebook rule."""
        xy = np.asarray(points, dtype=float) / scale
        if self.dy is not None:
            xy[:, 1] += np.interp(xy[:, 0], self.columns, self.dy)
        xy[:, 1] += self.y0
        if role == "tap":
            xy = xy[:1]
        if role in ("freehand", "diagram", "highlighter", "underline"):
            owners = ()
        event = StrokeEvent(
            self.page,
            f"p{self.page}.s{len(self.events)}",
            self.owners if owners is None else owners,
            role,
            tuple(PenSample(x, y) for x, y in xy.tolist()),
            float(width / scale),
            tuple(color) if color is not None else None,
            min(1.0, float(alpha)),
            x_height=self.opts.x_height,
            source_range=self.source if owners != () else None,
            pen=self.pen,
        )
        self.events.append(event)

    def render(self, settings, base):
        """Replay this page's contacts against the supplied paper or notebook photo."""
        return replay(self.events, base.size, settings, background=base)


def transparent(page):
    """Recover straight alpha from a white-reference transmission for legacy RGBA blocks."""
    rgb = np.asarray(page.image()).astype("f")
    a = 255 - rgb.min(axis=2)
    color = 255 + (rgb - 255) * 255 / np.maximum(1, a[..., None])
    return Image.fromarray(np.dstack((color, a)).clip(0, 255).astype("uint8"))
