"""Four-point alignment for notebook photographs."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter


def rectify(image, points, size=None, targets=None):
    """Return image with the page mapped to a flat sheet.

    Supply four source points in pixels, clockwise from the top left. The
    optional size sets the output width and height. By default the targets
    are the four corners of the output image.
    """
    points = np.asarray(points, dtype=float)
    if points.shape != (4, 2) or not np.isfinite(points).all():
        raise ValueError("Provide four page corners clockwise from the top left.")
    edge = np.roll(points, -1, axis=0) - points
    dx, dy = edge.T
    if np.min(dx * np.roll(dy, -1) - dy * np.roll(dx, -1)) <= 0:
        raise ValueError("Page corners must form a convex clockwise quadrilateral.")
    if size is None:
        top, right, bottom, left = np.hypot(dx, dy)
        size = round(max(top, bottom)), round(max(left, right))
    w, h = size
    if min(w, h) < 100:
        raise ValueError("The selected area is too small.")
    if targets is None:
        targets = [(0, 0), (w, 0), (w, h), (0, h)]
    matrix = []
    for (x, y), (u, v) in zip(targets, points):
        matrix.append([x, y, 1, 0, 0, 0, -x * u, -y * u])
        matrix.append([0, 0, 0, x, y, 1, -x * v, -y * v])
    try:
        coeffs = np.linalg.solve(matrix, points.ravel())
    except np.linalg.LinAlgError as exc:
        raise ValueError("Could not align these page corners.") from exc
    return image.transform(
        size, Image.Transform.PERSPECTIVE, coeffs, Image.Resampling.BICUBIC, fillcolor="white"
    )


def _bright_page(image):
    """Return the bright page's corners in image pixels, or None for a weak outline."""
    small = image.convert("L")
    small.thumbnail((640, 760))
    a = np.asarray(small, dtype=float)
    h, w = a.shape
    edge = np.concatenate((a[0], a[-1], a[:, 0], a[:, -1]))
    mid = np.median(a[h // 3 : 2 * h // 3, w // 3 : 2 * w // 3])
    desk = np.median(edge)
    if mid - desk < 40:
        return None
    bright = a > (mid + desk) * 0.5

    def lines(mask):
        """Return fits for both sides of mask, or None if either fit fails."""
        length, across = mask.shape
        rows = np.arange(int(length * 0.25), int(length * 0.75))
        cuts = mask[rows]
        start = cuts.argmax(axis=1)
        end = across - cuts[:, ::-1].argmax(axis=1)
        fits = []
        for values in (start, end):
            ok = end - start > across * 0.38
            for _ in range(3):
                if ok.sum() < 0.65 * len(rows):
                    return None
                fit = np.polyfit(rows[ok], values[ok], 1)
                ok &= np.abs(values - np.polyval(fit, rows)) < 0.025 * across
            if abs(fit[0]) > 0.5 or np.median(abs(values[ok] - np.polyval(fit, rows[ok]))) > 3:
                return None
            fits.append(fit)
        return fits

    vertical, horizontal = lines(bright), lines(bright.T)
    if vertical is None or horizontal is None:
        return None
    corners = []
    for i, j in ((0, 0), (1, 0), (1, 1), (0, 1)):
        m, b = vertical[i]
        n, c = horizontal[j]
        x = (m * c + b) / (1 - m * n)
        corners.append((x / w, (n * x + c) / h))
    pts = np.asarray(corners)
    if pts.min() < -0.02 or pts.max() > 1.02:
        return None
    return np.clip(pts, 0, 1) * image.size


def _fit_transition(a, reverse=False):
    """Return the edge slope and intercept in array a, or None for a weak fit.

    Set reverse to scan for a transition from the opposite side.
    """
    h, w = a.shape
    if reverse:
        a = a[:, ::-1]
    y = np.unique(np.linspace(0.22 * h, 0.78 * h, 140).astype(int))
    # Require a sustained change on both sides of a narrow edge. A notebook
    # rule has a second transition almost immediately, a page boundary does not.
    r = max(4, w // 55)
    x = np.arange(r, int(0.38 * w))
    samples = a[y]
    delta = samples[:, x + 2] - samples[:, x - 2]
    plateau = samples[:, x + r] - samples[:, x - r]
    strength = np.where(delta * plateau > 0, np.minimum(abs(delta), abs(plateau)), 0)
    # The outer boundary can be much fainter than a spiral binding or a ruled
    # line. Refine the first sustained transition at its local gradient peak.
    candidates = strength > 7
    found = candidates.any(axis=1)
    first = candidates.argmax(axis=1)
    nearby = np.minimum(first[:, None] + np.arange(6), len(x) - 1)
    rows = np.arange(len(y))
    peaks = nearby[rows, strength[rows[:, None], nearby].argmax(axis=1)]
    if found.sum() < 0.6 * len(y):
        return None
    yy = y[found]
    xx = x[peaks[found]].astype(float) + 0.5
    # A median slope from well-separated rows tolerates shadows and fingers.
    i, j = np.triu_indices(len(yy), 1)
    keep = yy[j] - yy[i] > 0.16 * h
    if not np.any(keep):
        return None
    m = np.median((xx[j[keep]] - xx[i[keep]]) / (yy[j[keep]] - yy[i[keep]]))
    b = np.median(xx - m * yy)
    for _ in range(2):
        inliers = abs(xx - (m * yy + b)) < max(2.5, w * 0.008)
        if inliers.sum() < 0.57 * len(y) or np.ptp(yy[inliers]) < 0.36 * h:
            return None
        m, b = np.polyfit(yy[inliers], xx[inliers], 1)
    if abs(m) > 0.65 or np.median(abs(xx[inliers] - m * yy[inliers] - b)) > 1.8:
        return None
    return (-m, w - b) if reverse else (m, b)


def _edge_outline(image):
    """Return four corners from local contrast in image, or None if an edge is missing."""
    small = image.convert("L")
    small.thumbnail((650, 760))
    w, h = small.size
    if min(w, h) < 100:
        return None
    a = np.asarray(small.filter(ImageFilter.GaussianBlur(1.4)), dtype=float)
    left, right = _fit_transition(a), _fit_transition(a, True)
    if left is None or right is None:
        return None
    top, bottom = _fit_transition(a.T), _fit_transition(a.T, True)
    if top is None or bottom is None:
        return None
    corners = []
    for (m, b), (n, c) in ((left, top), (right, top), (right, bottom), (left, bottom)):
        x = (b + m * c) / (1 - m * n)
        corners.append((x / w, (n * x + c) / h))
    pts = np.asarray(corners)
    if pts.min() < 0 or pts.max() > 1:
        return None
    if np.min(pts[1:3, 0] - pts[[0, 3], 0]) < 0.36 or np.min(pts[[3, 2], 1] - pts[:2, 1]) < 0.36:
        return None
    return pts * image.size


def _surface_outline(image):
    """Return corners from the desk shading in image, or None if uncertain."""
    small = image.convert("RGB")
    small.thumbnail((720, 720))
    colors = np.asarray(small, dtype=np.float32)
    h, w = colors.shape[:2]
    if min(h, w) < 100:
        return None
    # A paper texture can still be visible against an equally bright desk.
    # Fit a colour plane only when the outer rim agrees with that model.
    y, x = np.indices((h, w), dtype=np.float32)
    rim = (x < 4) | (x >= w - 4) | (y < 4) | (y >= h - 4)
    sample = np.column_stack((x[rim], y[rim], np.ones(rim.sum())))
    weights = np.linalg.lstsq(sample, colors[rim], rcond=None)[0].astype(np.float32)
    plane = x[:, :, None] * weights[0] + y[:, :, None] * weights[1] + weights[2]
    error = np.max(abs(colors - plane), axis=2)
    noise = np.percentile(error[rim], 95)
    if noise > 12:
        return None
    mask = error > max(4, noise * 1.5)
    if not 0.18 < mask.mean() < 0.94 or mask[rim].mean() > 0.06:
        return None
    # Small isolated texture variations should not determine a corner.
    texture = Image.fromarray(mask.astype("uint8") * 255).filter(ImageFilter.BoxBlur(2))
    surface = np.asarray(texture) > 127
    points = _bright_page(Image.fromarray(surface.astype("uint8") * 255))
    return points * np.array(image.size) / small.size if points is not None else None


def _colour_outline(image):
    """Find pale paper against a more saturated desk, even in a deep shadow."""
    small = image.convert("RGB")
    small.thumbnail((850, 850))
    rgb = np.asarray(small, dtype=np.int16)
    h, w = rgb.shape[:2]
    tint = np.ptp(rgb, axis=2)
    border = np.concatenate((tint[0], tint[-1], tint[:, 0], tint[:, -1]))
    paper = np.median(tint[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4])
    desk = np.median(border)
    if desk - paper < 18:
        return None
    light = rgb.mean(axis=2)
    mask = (tint < 0.5 * (desk + paper)) & (light > 0.64 * np.median(light))
    if not 0.24 < mask.mean() < 0.93:
        return None
    surface = Image.fromarray(mask.astype("uint8") * 255).filter(ImageFilter.BoxBlur(3))
    points = _bright_page(surface)
    if points is not None and _edge_support(small, points) >= 0.45:
        return points * np.array(image.size) / small.size
    return None


def _tilted_outline(image):
    """Measure a rotated sheet on a white background and map its edges back."""
    small = image.convert("L")
    small.thumbnail((1024, 1024))
    w, h = small.size
    gray = np.asarray(small.filter(ImageFilter.GaussianBlur(0.75)), dtype=np.float32)
    rim = np.concatenate((gray[0], gray[-1], gray[:, 0], gray[:, -1]))
    if np.percentile(rim, 10) < 246:
        return None
    # Capping gradient magnitude gives the repeated rules more influence
    # than a single strong cover edge. Doubling angles ignores polarity.
    dy, dx = np.gradient(gray[h // 6 : -h // 6, w // 5 : -w // 5])
    gradient = dy - 1j * dx
    gradient /= np.maximum(1, abs(gradient) / 5)
    direction = np.mean(gradient**2)
    angle = float(np.angle(direction) / 2)
    if not 0.16 < abs(angle) < 0.82 or abs(direction) < 0.3 * np.mean(abs(gradient) ** 2):
        return None
    flat = small.rotate(np.degrees(angle), Image.Resampling.BICUBIC, expand=True, fillcolor=255)
    points = _edge_outline(flat)
    if points is None:
        return None
    c, s = np.cos(angle), np.sin(angle)
    centred = points - np.array(flat.size) / 2
    original = centred @ np.array([[c, s], [-s, c]]) + np.array(small.size) / 2
    unit = original / small.size
    if unit.min() < 0 or unit.max() > 1 or _edge_support(image, unit * image.size) < 0.45:
        return None
    return unit * image.size


def find_page(image):
    """Return clockwise corners in image pixels, or None without a reliable outline."""
    # A shadow can pass the global fit while moving an entire edge inwards.
    outline = _edge_outline(image)
    if outline is not None:
        # A dark binding can pull the fitted line into the page. Check for
        # contrast close to the fit before trusting the broader edge test.
        if _edge_support(image, outline, distance=0.003) < 0.95:
            surface = _surface_outline(image)
            # Only refine a nearby outline on a smooth background. A distant
            # rectangle may be a different sheet underneath the notebook.
            if surface is not None and np.max(abs(surface - outline) / image.size) < 0.035:
                if _edge_support(image, surface) >= 0.8:
                    return surface
        return outline
    outline = _bright_page(image)
    if outline is None:
        outline = _surface_outline(image)
    if outline is None:
        outline = _colour_outline(image)
    return outline if outline is not None else _tilted_outline(image)


def _page_corners(image):
    """Return page corners in image pixels, or None if the outline is unclear."""
    points = find_page(image)
    if points is not None:
        return points
    # A page and desk can have similar luminosity but different hues.
    small = image.copy()
    small.thumbnail((720, 720))
    colors = np.asarray(small, dtype=np.float32)
    h, w = colors.shape[:2]
    edge = np.concatenate([colors[0], colors[-1], colors[:, 0], colors[:, -1]])
    desk = np.median(edge, axis=0)
    page = np.median(colors[h // 3 : 2 * h // 3, w // 3 : 2 * w // 3], axis=(0, 1))
    delta = page - desk
    if np.linalg.norm(delta) < 26:
        return None
    mask = ((colors - desk) @ delta) > 0.50 * (delta @ delta)
    if mask.mean() < 0.22 or mask.mean() > 0.94:
        return None
    # Reject shadows covering only a strip of the frame.
    if np.mean(np.concatenate((mask[0], mask[-1], mask[:, 0], mask[:, -1]))) > 0.22:
        return None
    points = find_page(Image.fromarray(mask.astype("uint8") * 255))
    if points is None:
        return None
    return points * np.array(image.size) / small.size


def _edge_support(page, points, distance=0.009):
    """Measure the weakest edge using samples offset by a fraction of the short side."""
    rgb = np.asarray(page)
    h, w = rgb.shape[:2]
    scores = []
    for a, b in zip(points, np.roll(points, -1, axis=0)):
        v = b - a
        normal = np.array([-v[1], v[0]]) / max(1, np.linalg.norm(v))
        edge = a + np.linspace(0.07, 0.93, 80)[:, None] * v
        offset = max(3, min(h, w) * distance) * normal
        inside, outside = (np.rint(edge + k * offset).astype(int) for k in (1, -1))
        valid = ((outside >= 0) & (outside < [w, h]) & (inside >= 0) & (inside < [w, h])).all(
            axis=1
        )
        x, y = inside[valid].T
        u, v = outside[valid].T
        delta = rgb[y, x].astype(int) - rgb[v, u]
        scores.append(
            np.count_nonzero(np.max(abs(delta), axis=1) >= 10) / len(edge) if valid.any() else 0.0
        )
    return float(min(scores))


def page_frame(image):
    """Return the cropped paper, its fractional corners and the weakest edge score.

    Keep the full frame when a weak outline could clip a leaf or existing notes.
    """
    points = _page_corners(image)
    if points is not None:
        score = _edge_support(image, points)
        if score >= 0.35:
            return rectify(image, points), tuple(map(tuple, points / image.size)), score
    return image, None, None
