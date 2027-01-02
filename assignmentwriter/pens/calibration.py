"""Printable swatch and a small, inspectable static fit. No images are retained."""

import math
from dataclasses import replace

import numpy as np
from PIL import Image, ImageDraw

from .._perspective import rectify
from .bench import GREEN, MUTED, TEXT, control, label
from .profiles import Settings
from .render import replay
from .surface import DEFAULT_INK
from .types import number

SIZE = (1400, 1800)
CORNERS = ((50, 50), (1350, 50), (1350, 1750), (50, 1750))
SAMPLES = [
    (230 + 470 * (i % 3), 420 + 410 * (i // 3), deg)
    for i, deg in enumerate((0, 30, 60, 90, 120, 150))
]


def endpoints(x, y, angle, reach=143):
    """Return the ends of a line centred at (x, y) with its angle in degrees."""
    a = math.radians(angle)
    return [(x + s * math.cos(a), y + s * math.sin(a)) for s in (-reach, reach)]


def template():
    """Create a blank 200 dpi calibration sheet with four registration crosses."""
    im = Image.new("RGB", SIZE, "white")
    d = ImageDraw.Draw(im)
    for x, y in CORNERS:
        d.line((x - 18, y, x + 18, y), TEXT, 3)
        d.line((x, y - 18, x, y + 18), TEXT, 3)
    label(im, 90, 70, "AssignmentWriter   /   Calibration sheet", 42, "title")
    label(im, 90, 142, "Print at 100%. Measure the bar. Keep the upper right box blank.", 25)
    label(
        im,
        90,
        184,
        "Join each pair of dots once at normal pressure. Use the same grip throughout.",
        23,
    )
    d.rectangle((1080, 60, 1290, 162), outline=MUTED, width=2)
    d.line((802, 118, 1002, 118), TEXT, 3)
    for x in (802, 1002):
        d.line((x, 105, x, 131), TEXT, 3)
    label(im, 844, 68, "25.4 mm", 22, "bold")
    for i, (x, y, deg) in enumerate(SAMPLES):
        for a, b in endpoints(x, y, deg):
            d.ellipse((a - 4, b - 4, a + 4, b + 4), TEXT)
        label(im, x - 90, y + 165, f"{i+1}    /    {deg} degrees", 22, "bold", GREEN)
    d.line((85, 1060, 1315, 1060), GREEN, 2)
    for j, title in enumerate(("Light", "Heavy", "Twice")):
        y = 1130 + 95 * j
        label(im, 90, y - 13, title, 23, "bold")
        for x in (260, 775):
            d.ellipse((x - 4, y - 4, x + 4, y + 4), TEXT)
    label(im, 875, 1100, "Parallel strokes", 22, "bold", GREEN)
    for y in (1160, 1220, 1280, 1340):
        for x in (870, 1290):
            d.ellipse((x - 4, y - 4, x + 4, y + 4), TEXT)
    for j, title in enumerate(("Cross immediately", "Cross after drying", "Validation curve")):
        x = 95 + 440 * j
        label(im, x, 1440, title, 24, "bold", GREEN)
        if j < 2:
            for dx, dy in ((0, 0), (260, 140), (0, 140), (260, 0)):
                d.ellipse((x + dx - 4, 1510 + dy - 4, x + dx + 4, 1510 + dy + 4), TEXT)
        else:
            label(im, x, 1520, "Draw an S and a loop.", 22)
            label(im, x, 1570, "Keep for visual review.", 22)
    return im


def measure(a, x, y, theta, band):
    """Estimate width and contrast across a stroke, or return None if it is unclear."""
    radians = math.radians(theta)
    u, v = math.cos(radians), math.sin(radians)
    t = np.arange(-90, 91, 2)[:, None]
    n = np.arange(-band, band + 1)[None, :]
    profiles = a[np.rint(y + t * v + n * u).astype(int), np.rint(x + t * u - n * v).astype(int)]
    bg = np.percentile(profiles, 90, axis=1, keepdims=True)
    dark = np.clip(1 - profiles / np.maximum(1, bg), 0, 1)
    peak = dark.max(axis=1)
    valid = (peak > 0.16) & (dark[:, 0] < 0.12) & (dark[:, -1] < 0.12)
    if valid.sum() < 45:
        return None
    fraction = dark[valid] / peak[valid, None]
    width = (fraction > 0.5).sum(axis=1)
    return dict(
        angle=theta,
        width=float(np.median(width)),
        darkness=float(np.median(peak[valid])),
        softness=float(np.median(((fraction > 0.15) & (fraction < 0.85)).sum(axis=1)) * 0.5),
        valid=int(valid.sum()),
        mad=float(np.median(abs(width - np.median(width)))),
    )


def fit(image, corners, scale_mm, profile, band=24):
    """Fit the nib to the measured strokes and return a profile, report and preview."""
    number("measured scale bar in mm", scale_mm, 5, 100)
    number("band", band, 8, 60)
    corrected = rectify(image.convert("RGB"), np.asarray(corners).reshape(4, 2), SIZE, CORNERS)
    a = np.asarray(corrected.convert("L"), dtype=float)
    measures = [measure(a, *row, band) for row in SAMPLES]
    usable = [r for r in measures if r]
    if len(usable) < 5:
        raise ValueError(
            "Need five readable directions. Check corners, line contrast or sample band."
        )
    train = usable[:-1]
    theta = np.deg2rad([r["angle"] for r in train])
    w = np.array([r["width"] for r in train])
    # Robust grid search in the projected ellipse family. The last track is held out.
    best = None
    for aspect in (np.linspace(1, 12, 111) if profile.shape != "disc" else [1.0]):
        angles = np.deg2rad(np.arange(180))[:, None]
        basis = np.sqrt(aspect * np.sin(theta - angles) ** 2 + np.cos(theta - angles) ** 2 / aspect)
        typical = np.median(w / basis, axis=1)
        error = np.abs(w - basis * typical[:, None])
        score = np.mean(np.minimum(error, 2.0), axis=1)
        i = int(np.argmin(score))
        if best is None or score[i] < best[0]:
            best = (float(score[i]), float(typical[i]), float(aspect), i)
    err, width, aspect, angle = best
    last = usable[-1]
    r = math.radians(last["angle"] - angle)
    pred = width * math.sqrt(aspect * math.sin(r) ** 2 + math.cos(r) ** 2 / aspect)
    darkness = float(np.median([m["darkness"] for m in train]))
    baseline = max(0.1, 1 - np.mean(DEFAULT_INK) / 255)
    flow = float(
        np.clip(
            profile.flow * math.log(max(0.01, 1 - darkness)) / math.log(max(0.01, 1 - baseline)),
            0.05,
            3.0,
        )
    )
    p = replace(
        profile,
        id="fitted-" + profile.model,
        name="Fitted " + profile.name,
        flow=flow,
        aspect_ratio=aspect,
        angle_deg=angle,
        width_scale=float(np.clip(width / 2, 0.1, 5.0)),
    )
    twice = measure(a, 515, 1320, 0, band)
    report = dict(
        measured_mm=scale_mm,
        rectified_dpi=200 * 25.4 / scale_mm,
        width_px=width,
        width_mm=width * scale_mm / 200,
        aspect=aspect,
        angle_deg=angle,
        relative_flow=flow,
        fit_capped_mae_px=err,
        held_out_error_px=abs(pred - last["width"]),
        blank_gray=float(np.median(a[72:145, 1090:1280])),
        second_pass_darkness_delta=twice["darkness"] - darkness if twice else None,
        observations=measures,
        unresolved=["speed", "pressure", "absorption", "wear", "feed"],
    )
    preview = Image.new("RGB", (660, 330), "white")
    for i, (x, y, deg) in enumerate(SAMPLES):
        col, row = i % 3, i // 3
        crop = corrected.crop((x - 110, y - 75, x + 110, y + 75))
        line = control(endpoints(110, 75, deg, 106), min(48, width), duration=1.33)
        sim = replay([line], crop.size, Settings(p, "smooth", "fine")).image()
        preview.paste(crop.resize((110, 75)), (220 * col, 165 * row + 43))
        preview.paste(sim.resize((110, 75)), (220 * col + 110, 165 * row + 43))
        label(
            preview, 220 * col + 9, 165 * row + 11, f"{deg}°    Scan     /     Render", 14, "bold"
        )
    return p, report, preview
