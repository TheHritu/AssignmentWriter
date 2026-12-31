"""Read printed answer lines, table cells and header labels from a page mask."""

from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont


def _runs(mask, minimum=1):
    """Return half-open intervals of at least minimum consecutive true entries in mask."""
    transitions = np.flatnonzero(np.diff(np.r_[False, np.asarray(mask, bool), False]))
    return [(int(a), int(b)) for a, b in transitions.reshape(-1, 2) if b - a >= minimum]


def _join_dashes(mask):
    """Return a copy of mask with repeated dots and dashes joined into answer lines."""
    h, w = mask.shape
    out = mask.copy()
    for y in np.flatnonzero(mask.sum(axis=1) > 0.012 * w):
        spans = np.asarray(_runs(mask[y]))
        if len(spans) < 7:
            continue
        widths = spans[:, 1] - spans[:, 0]
        gaps = spans[1:, 0] - spans[:-1, 1]
        pitch = np.diff(spans[:, 0])
        # Uniform mark widths and spacing distinguish blanks from sentences.
        equal = (abs(np.diff(pitch)) <= np.maximum(1, 0.14 * pitch[1:])) & (
            abs(np.diff(widths[:-1])) <= 2
        )
        equal &= (gaps[1:] >= 2) & (gaps[1:] < w * 0.03) & (widths[1:-1] < 0.035 * w)
        for first, last in _runs(equal, 5):
            left, right = spans[first, 0], spans[last + 1, 1]
            if right - left < 0.09 * w:
                continue
            # Reject rows of repeated letters, which have ink above or below.
            offset = max(4, round(w * 0.007))
            if any(
                0 <= yy < h and mask[yy, left:right].mean() > 0.07
                for yy in (y - offset, y + offset)
            ):
                continue
            out[y, left:right] = True
    return out


def _printed_fields(mask):
    """Return closed rectangles and separate answer lines detected in the printed mask."""
    h, w = mask.shape
    edges = []
    prev = {}
    # Bridge small breaks left by scanning, without joining adjacent labels.
    bridge = np.asarray(Image.fromarray(mask).filter(ImageFilter.MaxFilter(3)))
    for y in np.flatnonzero(bridge.sum(axis=1) > 0.09 * w):
        for a, b in _runs(bridge[y], max(30, round(0.09 * w))):
            if b - a >= w * 0.985:
                continue
            key = (round(a / 5), round(b / 5))
            last = prev.get(key)
            if last is not None and y - edges[last][3] <= 2:
                edges[last][3] = int(y)
            else:
                prev[key] = len(edges)
                edges.append([a, b, int(y), int(y)])
    segments = [(a, b, (y + end) // 2) for a, b, y, end in edges if end - y < max(12, 0.02 * h)]
    if len(segments) > 400:
        return [], []
    boxes = []
    used = set()
    for i, (a, b, y) in enumerate(segments):
        for j in range(i + 1, len(segments)):
            left, right, stop = segments[j]
            if stop - y > 0.42 * h:
                break
            if stop - y < 16 or abs(left - a) > 6 or abs(right - b) > 6:
                continue
            if all(
                bridge[y:stop, max(0, x - 3) : x + 4].any(axis=1).mean() > 0.72 for x in (a, b - 1)
            ):
                boxes.append((a, y, b, stop))
                used.update((i, j))
                break
    lines = []
    for i, (a, b, y) in enumerate(segments):
        if i in used or y < 0.045 * h or b - a > 0.91 * w:
            continue
        top = max(0, y - min(round(0.070 * h), round(0.10 * w)))
        # Keep closely spaced answer lines from overlapping one another.
        for x0, x1, prior in reversed(segments[:i]):
            if prior < top:
                break
            if min(x1, b) > max(x0, a):
                top = max(top, prior + 4)
        if y - top >= 15:
            lines.append((a, top, b, y))
    return boxes, lines


def _word_shape(pixels):
    """Return the aspect ratio and normalized shape of the label pixels, or None if blank."""
    image = Image.fromarray(pixels.astype("uint8") * 255)
    bbox = image.getbbox()
    if not bbox:
        return None
    image = image.crop(bbox)
    values = np.asarray(image.resize((56, 20), Image.Resampling.BILINEAR), dtype=float).ravel()
    return image.width / image.height, values / max(1, np.linalg.norm(values))


@lru_cache(maxsize=1)
def _header_words():
    # Use the same local Pillow font at several sizes. No external fonts or OCR
    # service are needed. Never interpret a match as the value of the field.
    """Return cached shape templates for common printed worksheet labels."""
    tags = {
        "date": ["Date"],
        "page_number": ["Page", "Page No", "Page No.", "Pg", "Pg."],
        "header": ["Name", "Class", "Roll", "Section", "Subject", "School"],
    }
    templates = []
    for size in (15, 24):
        font = ImageFont.load_default(size=size)
        for tag, words in tags.items():
            for word in words:
                for variant in (word, word.upper(), word.lower(), word + ":"):
                    im = Image.new("L", (200, 40))
                    ImageDraw.Draw(im).text((1, 1), variant, font=font, fill=255)
                    ratio, shape = _word_shape(np.asarray(im) > 110)
                    templates.append((tag, ratio, shape))
    return templates


def _match_header(patch, *, last=False):
    """Return the label in patch or None, testing the final word when last is set."""
    if not patch.size:
        return None
    rows = _runs(patch.any(axis=1), 5)
    if not rows:
        return None
    top, bottom = rows[-1 if last else 0]
    row = patch[top:bottom]
    xs = np.flatnonzero(row.any(axis=0))
    groups = np.split(xs, np.flatnonzero(np.diff(xs) > max(4, (bottom - top) * 0.55)) + 1)
    group = groups[-1 if last else 0]
    ratio, shape = _word_shape(row[:, group[0] : group[-1] + 1])
    candidates = [
        (float(shape @ template), tag)
        for tag, aspect, template in _header_words()
        if 0.78 < ratio / aspect < 1.28
    ]
    if candidates:
        score, tag = max(candidates)
        if score >= 0.83:
            return tag
    return None


def _cells(printed, rect):
    """Return empty cells in rect from printed dividers, or None if undivided."""
    a, t, b, u = rect
    inner = printed[t + 4 : u - 4, a + 6 : b - 6]
    dividers = _runs(inner.mean(axis=0) > 0.83)
    if not dividers:
        return None
    edges = [a] + [a + 6 + (left + right) // 2 for left, right in dividers] + [b]
    return [
        (left, t, right, u)
        for left, right in zip(edges, edges[1:])
        if right - left >= 26 and not printed[t + 5 : u - 5, left + 5 : right - 5].any()
    ]


def _field_layout(printed, boxes, lines, grid):
    """Return header labels, ordered fields and the number of inferred regions.

    Check boxes and lines against the printed mask and grid columns.
    """
    h, w = printed.shape
    fields = []
    labels = {}
    inferred = 0
    for rect in boxes:
        a, t, b, u = rect
        cells = _cells(printed, rect)
        if cells is not None:
            if not grid:
                fields.extend(cells)
            continue
        if (t < 0.24 * h or t > 0.85 * h) and u - t < 0.15 * h:
            label = _match_header(printed[t + 4 : u - 4, a + 4 : b - 4])
            if not label:
                label = _match_header(printed[t:u, max(0, a - w // 5) : max(0, a - 4)], last=True)
            if not label and (u < 0.18 * h or t > 0.88 * h) and b - a < 0.48 * w:
                # A page number is usually smaller and farther right than the date.
                label = (
                    "header" if a < 0.4 * w else ("page_number" if b - a <= 0.18 * w else "date")
                )
                inferred += 1
            if label:
                labels.setdefault(label, []).append(rect)
                continue
        fields.append(rect)
    for a, t, b, u in lines:
        if any(a >= x - 5 and b <= r + 5 and top <= u <= bottom + 4 for x, top, r, bottom in boxes):
            continue
        if u < 0.20 * h:
            nearby = printed[t:u, max(0, a - w // 5) : max(0, a - 5)]
            label = _match_header(nearby, last=True)
            if not label and u < 0.10 * h and b - a < 0.4 * w and nearby.sum() > 0.00006 * w * h:
                label = "header"
                inferred += 1
            if label:
                labels.setdefault(label, []).append((a, t, b, u))
                continue
        # The printed question above an underline can intrude into a guessed
        # answer box. Only trim it when a clear writing band remains below.
        rows = np.flatnonzero(printed[t : u - 5, a + 4 : b - 4].any(axis=1))
        if len(rows) and u - t - rows[-1] >= max(27, (u - t) * 0.44):
            t += int(rows[-1]) + 3
        fields.append((a, t, b, u))
    ordered = []
    for rect in sorted(fields, key=lambda r: r[3]):
        if not ordered or rect[3] - ordered[-1][0][3] > max(5, h * 0.009):
            ordered.append([])
        ordered[-1].append(rect)
    fields = [rect for row in ordered for rect in sorted(row, key=lambda r: r[0])]
    return labels, fields, inferred
