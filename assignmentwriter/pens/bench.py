"""Offline comparison cards made from the same engine capture as document pages."""

from __future__ import annotations

from dataclasses import replace
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .._markup import TextStyle
from .._output import OutputBatch
from .adapters import Capture
from .profiles import MODELS, Settings, preset
from .render import replay
from .types import PenSample, StrokeEvent

PHRASE = "A little rain fell on the library steps."
STRESS = ("Tt  Nn  IIl1  ff  tt  ee  oo  gypqj", "minimum movement")
DARK = (30, 30, 30)
IVORY = "#fcfbf7"
TEXT = "#1f302e"
GREEN = "#17695f"
RULE = "#d2d9d3"
MUTED = "#54625d"
W, H = 1190, 276
LEFT = 256
TITLE = 162
REGIONS = (
    (10, "A    DIRECTION"),
    (181, "B    LOAD"),
    (334, "C    SPEED"),
    (477, "D    TURNS"),
    (704, "E    REVISIT"),
    (881, "F    CONTACT"),
    (1036, "H    PAPER"),
)


@lru_cache(maxsize=32)
def face(size, style):
    """Return a local label font, falling back to Pillow's built-in face."""
    for file in {
        "text": ("segoeui.ttf", "DejaVuSans.ttf"),
        "bold": ("segoeuib.ttf", "DejaVuSans-Bold.ttf"),
        "title": ("georgia.ttf", "DejaVuSerif.ttf"),
    }[style]:
        try:
            return ImageFont.truetype(file, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def label(image, x, y, text, size=16, style="text", fill=TEXT):
    """Draw a caption with its top left at (x, y)."""
    ImageDraw.Draw(image).text((x, y), str(text), font=face(size, style), fill=fill, anchor="lt")


def heading(image, title, note, tag="01    /    INSTRUMENT STUDY"):
    """Draw the title, notes and section number above a comparison sheet."""
    d = ImageDraw.Draw(image)
    d.rectangle((0, 0, image.width, 6), GREEN)
    label(image, 38, 28, "ASSIGNMENTWRITER     /     PENS", 15, "bold", GREEN)
    label(image, image.width - 296, 28, tag, 14, "bold", GREEN)
    label(image, 36, 57, title, 44, "title")
    label(image, 38, 118, note, 18, "text", MUTED)
    d.line((38, TITLE - 1, image.width - 38, TITLE - 1), fill=GREEN, width=2)


@lru_cache(maxsize=32)
def writing(style, seed, text, x=18, y=66, height=26, width=2.65, limit=1140):
    """Plan a specimen with its native joins, alternates and punctuation."""
    from .. import STYLES

    if not isinstance(text, str) or not 0 < len(text) <= 145:
        raise ValueError("Use a short sample of 1 to 145 characters")
    opts = STYLES[style].RenderOptions(
        x_height=height,
        seed=seed,
        line_spacing=height * 4.3,
        supersample=2,
        page_width=1600,
        left_margin=0,
        right_margin=0,
    )
    engine = STYLES[style].HandwritingEngine(opts)
    if style == "essay":
        engine = engine._page_engine()
    layer = Image.new("RGBA", (1, 1))
    cap = Capture(engine.opts).attach(layer)
    rng = np.random.default_rng(seed)
    engine.motion.page(rng)
    tokens = [(word, TextStyle()) for word in text.split() for word in (word, " ")][:-1]
    if not tokens:
        raise ValueError("Enter a specimen with at least one letter.")
    engine._render_token_line(
        layer, Image.new("RGBA", (1, 1)), tokens, x, y, DARK, DARK, rng, max_width=limit
    )
    if not cap.events:
        raise ValueError("No supported strokes in this text")
    pts = np.array([(p.x, p.y) for e in cap.events for p in e.samples])
    scale = min(
        1.0, limit / max(1.0, pts[:, 0].max() - x), height * 3.8 / max(1.0, np.ptp(pts[:, 1]))
    )
    for_scale = width / engine.opts.stroke_width
    scale = min(
        scale,
        2.15 * height / max(1, y - pts[:, 1].min()),
        1.34 * height / max(1, pts[:, 1].max() - y),
    )
    return tuple(
        replace(
            e,
            base_width_px=e.base_width_px * for_scale,
            samples=tuple(
                PenSample(x + (p.x - x) * scale, y + (p.y - y) * scale) for p in e.samples
            ),
        )
        for e in cap.events
    )


def sequence(groups):
    """Combine groups of contacts in drawing order with unique sample IDs."""
    return tuple(
        replace(e, event_id=f"sample-{i}")
        for i, e in enumerate(e for group in groups for e in group)
    )


def control(points, width=3.4, pressure=0.55, duration=None, pause=0.05, role="stroke", ink=None):
    """Make a test contact with known geometry, pressure and optional timing."""
    n = len(points)
    samples = tuple(
        PenSample(
            float(x),
            float(y),
            None if duration is None else duration * j / max(1, n - 1),
            pressure[j] if isinstance(pressure, (tuple, list)) else pressure,
        )
        for j, (x, y) in enumerate(points)
    )
    return StrokeEvent(0, "control", (), role, samples, width, ink, pause_before_s=pause)


def tests():
    """Return the strokes used to compare directions, pressure and crossings."""
    ev = []
    for cx, sign in ((49, 1), (125, -1)):
        for a in np.arange(8) * np.pi / 4:
            ray = [(cx + t * np.cos(a), 201 + t * np.sin(a)) for t in (8, 31)]
            ev.append(control(ray[::sign], duration=0.16))
    ev.append(control([(184, 201), (247, 201), (310, 201)], 5.1, (0.05, 1, 0.05), 1.15))
    for i, t in enumerate((1.4, 0.54, 0.11)):
        ev.append(control([(338, 184 + i * 17), (453, 184 + i * 17)], duration=t))
    u = np.linspace(0, 1, 64)
    ev.append(control(list(zip(503 - 16 * np.sin(2 * np.pi * u), 175 + 52 * u)), pressure=None))
    ev.append(control([(540, 222), (548, 178), (551, 176), (554, 178), (558, 222)], pressure=None))
    a = u * 4.1 * np.pi
    ev.append(control(list(zip(607 + u * 28 * np.cos(a), 202 + u * 28 * np.sin(a))), pressure=None))
    ev.append(control([(646, 223), (646, 178), (676, 223), (676, 178)], pressure=None))
    for i in range(4):
        x = 710 + i * 41
        ev.append(control([(x, 218), (x + 24, 184)], 4.7))
        if i == 1:
            ev.append(control([(x, 218), (x + 24, 184)], 4.7))
        if i > 1:
            ev.append(control([(x, 184), (x + 24, 218)], 4.7, pause=0.02 if i == 2 else 5))
    ev.extend(
        [
            control([(892, 200)], 5, role="tap"),
            control([(910, 200), (925, 200)]),
            control([(941, 200)], role="dot"),
            control([(950, 200)], role="dot"),
        ]
    )
    for x in (969, 985, 1001):
        ev.extend(
            (control([(x, 186), (x + 6, 212)]), control([(x + 6, 212), (x + 16, 186)], role="lift"))
        )
    for x in (1055, 1105, 1155):
        ev.append(control([(x - 12, 217), (x + 10, 182)], 4.6))
    return tuple(replace(e, samples=tuple(replace(p, y=p.y + 30) for p in e.samples)) for e in ev)


def card(style="quill", seed=42, phrase=PHRASE):
    """Return one handwriting sample and its reference strokes for all six pens."""
    return sequence(
        [
            writing(style, seed, phrase),
            writing(style, seed + 1, STRESS[0], 16, 148, 16, 1.95, 697),
            writing(style, seed + 2, STRESS[1], 772, 148, 16, 1.95, 388),
            tests(),
        ]
    )


def paper(size=(W, H)):
    """Create a neutral comparison sheet with ruled, shaded and textured patches."""
    image = Image.new("RGB", size, IVORY)
    d = ImageDraw.Draw(image)
    d.line((1039, 230, 1076, 230), "#8aaaca", 2)
    d.rectangle((1084, 206, 1125, 255), "#dcddd5")
    patch = np.random.default_rng(11).normal(225, 10, (50, 42)).clip(0, 255).astype("uint8")
    image.paste(Image.fromarray(patch).convert("RGB"), (1134, 206))
    return image


def centre(events, size, color=GREEN):
    """Show the original paths without pen width, pressure or paper effects."""
    image = Image.new("RGB", (size[0] * 3, size[1] * 3), IVORY)
    d = ImageDraw.Draw(image)
    for event in events:
        if event.role == "lift":
            continue
        path = [(round(p.x * 3), round(p.y * 3)) for p in event.samples]
        if len(path) == 1:
            x, y = path[0]
            d.ellipse((x - 2, y - 2, x + 2, y + 2), color)
        else:
            d.line(path, color, 3, joint="curve")
    return image.resize(size, Image.Resampling.LANCZOS)


def settings(model, seed, mono, quality="balanced", paper="notebook"):
    """Set the pen, optionally matching pressure bias and width across models."""
    p = preset(model)
    if mono:
        p = replace(p, downstroke=0.20)
    return Settings(p, paper, quality, seed, seed, 8.0, 1.0 if mono else p.width_scale)


def annotate(sheet, i, model):
    """Label the row for a pen and the tests below its sample."""
    y = TITLE + i * H
    d = ImageDraw.Draw(sheet)
    label(sheet, 39, y + 23, f"0{i+1}", 17, "bold", GREEN)
    label(sheet, 38, y + 55, model.capitalize(), 31, "title")
    label(sheet, 39, y + 99, preset(model).name, 18, "text", MUTED)
    label(sheet, 39, y + 187, "G    HANDWRITING", 12, "bold", GREEN)
    for x, caption in REGIONS:
        label(sheet, LEFT + x, y + 187, caption, 12, "bold", MUTED)
    d.line((LEFT - 18, y + 18, LEFT - 18, y + H - 19), RULE, 1)
    d.line((38, y + H - 1, sheet.width - 38, y + H - 1), RULE, 1)


def gallery(
    style="quill", seed=42, mono=True, quality="balanced", phrase=PHRASE, surface="notebook"
):
    """Render a comparison and four diagnostic images from the same contacts."""
    events = card(style, seed, phrase)
    base = paper()
    size = (LEFT + W + 32, TITLE + 6 * H + 30)
    sheet = Image.new("RGB", size, IVORY)
    masks = sheet.copy()
    blind = Image.new("RGB", (W + 76, TITLE + 6 * 112 + 29), IVORY)
    zoom = Image.new("RGB", (1460, TITLE + 6 * 300 + 34), IVORY)
    title = "One hand, six instruments"
    note = f"{style.title()}   /   Seed {seed}   /   {surface.title()} paper   /   " + (
        "Same paths, timing, load, reference width and neutral ink"
        if mono
        else "Same paths, timing and ink, individual nib widths"
    )
    heading(sheet, title, note)
    heading(
        masks,
        "Contact footprints",
        "Dark marks show geometric coverage before transfer, paper spread or drying.",
        "02    /    CONTACT",
    )
    heading(blind, "Which pen made each line?", note, "03    /    BLIND READING")
    heading(
        zoom,
        "The same letters at 400%",
        "Nearest-neighbour enlargement of the first words. Each square is one output pixel.",
        "04    /    DETAIL",
    )
    clean = centre(events, (W, H))
    centers = Image.new("RGB", (W + 76, TITLE + H + 160), IVORY)
    heading(
        centers,
        "The hand beneath the ink",
        f"{style.title()}   /   Seed {seed}   /   One path for all six instruments. Lifts are hidden.",
        "05    /    PATHS",
    )
    centers.paste(clean, (38, TITLE))
    for x, caption in REGIONS:
        label(centers, 38 + x, TITLE + 187, caption, 12, "bold", MUTED)
    label(centers, 38, TITLE + H + 18, "G    HANDWRITING", 14, "bold", GREEN)
    label(centers, 38, TITLE + H + 49, phrase, 23, "title")
    label(
        centers,
        38,
        TITLE + H + 93,
        "Repeated letters, delayed marks and descenders appear beneath the sentence.",
        17,
        "text",
        MUTED,
    )
    for i, model in enumerate(MODELS):
        s = settings(model, seed, mono, quality, surface)
        r = replay(events, (W, H), s, background=base)
        img = r.image(base)
        for target, body in [(sheet, img), (masks, Image.new("RGB", (W, H), IVORY))]:
            if target is masks:
                body.paste(Image.new("RGB", (W, H), TEXT), mask=r.mask())
            target.paste(body, (LEFT, TITLE + H * i))
            annotate(target, i, model)
        y = TITLE + 112 * i
        blind.paste(img.crop((0, 0, W, 105)), (39, y))
        label(blind, 24, y + 48, str(i + 1), 15, "bold", GREEN)
        ImageDraw.Draw(blind).line((38, y + 111, W + 38, y + 111), RULE)
        y = TITLE + 300 * i
        label(zoom, 32, y + 126, model.title(), 24, "title")
        zoom.paste(
            img.crop((4, 6, 322, 78)).resize((1272, 288), Image.Resampling.NEAREST), (176, y + 5)
        )
        ImageDraw.Draw(zoom).line((32, y + 299, 1428, y + 299), RULE)
    return dict(
        comparison=sheet,
        centerlines=centers,
        **{"contact-masks": masks, "handwriting-crops": zoom, "blind": blind},
    )


def sampler(
    style="quill", seed=42, mono=False, quality="balanced", phrase=PHRASE, surface="notebook"
):
    """Draw a single line with each pen, keeping the handwriting identical."""
    width, height, margin, left = 1320, 114, 36, 248
    sheet = Image.new("RGB", (width, height * len(MODELS) + 2 * margin), IVORY)
    draw = ImageDraw.Draw(sheet)
    events = writing(
        style, seed, phrase, x=18, y=70, height=26, width=2.65, limit=width - left - margin - 42
    )
    for i, model in enumerate(MODELS):
        y = margin + i * height
        pen = settings(model, seed, mono, quality, surface)
        area = Image.new("RGB", (width - left - margin, height), IVORY)
        row = replay(events, area.size, pen, background=area)
        sheet.paste(row.image(area), (left, y))
        draw.line((margin, y + 31, margin, y + 82), GREEN, 5)
        label(sheet, margin + 22, y + 29, model.title(), 32, "title")
        label(sheet, margin + 22, y + 71, pen.profile.name, 17, "text", MUTED)
        if i:
            draw.line((margin, y, width - margin, y), RULE)
    return sheet


def save_gallery(path, overwrite=True, *, compact=False, **kwargs):
    """Publish the comparison and, unless compact, its four diagnostic views."""
    path = Path(path)
    if path.suffix.lower() != ".png":
        raise ValueError("Use a PNG filename for the comparison")
    with OutputBatch(overwrite=overwrite) as batch:
        if compact:
            sampler(**kwargs).save(batch.stage(path))
            return
        for name, img in gallery(**kwargs).items():
            target = path if name == "comparison" else path.with_name(f"{path.stem}-{name}.png")
            img.save(batch.stage(target))
