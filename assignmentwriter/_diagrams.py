"""Small, deterministic layouts for handwritten science and concept diagrams."""

from __future__ import annotations

import math
import re

import numpy as np

from ._ink import BLUE, DARK, RED, TEAL

_BOND = {"-": 1, "=": 2, "#": 3}
_GROUP = re.compile(r"(?:[A-Z][a-z]?\d*)+")


def _molecule(text):
    """Return the groups, bonds and branches parsed from condensed molecular text."""
    text = re.sub(r"\s*([-#=()])\s*", r"\1", text.strip())
    groups = []
    i = 0
    bond = None
    while i < len(text):
        if groups:
            if text[i] not in _BOND:
                raise ValueError("Separate chemical groups with -, = or #.")
            bond = _BOND[text[i]]
            i += 1
        m = _GROUP.match(text, i)
        if not m:
            raise ValueError(f"Missing chemical group at {text[i:]!r}.")
        label = m[0]
        i = m.end()
        branches = []
        while i < len(text) and text[i] == "(":
            i += 1
            if i >= len(text):
                raise ValueError("Unclosed branch.")
            kind = _BOND.get(text[i], 1)
            if text[i] in _BOND:
                i += 1
            branch = _GROUP.match(text, i)
            if not branch or text[branch.end() : branch.end() + 1] != ")" or len(branches) == 2:
                raise ValueError("Use at most two single-group branches, e.g. C(=O).")
            branches.append((branch[0], kind))
            i = branch.end() + 1
        groups.append((label, bond, branches))
    if not groups:
        raise ValueError("Supply a structure, for example CH3-C(=O)-OH.")
    return groups


def _bond(c, a, b, count):
    """Draw count parallel bond strokes on canvas c between endpoints a and b."""
    a, b = np.array(a, float), np.array(b, float)
    v = b - a
    normal = np.array([-v[1], v[0]]) / np.linalg.norm(v)
    for offset in (np.arange(count) - (count - 1) / 2) * 7:
        # Lift the second stroke independently of the first.
        short = c.pen.rng.uniform(0, 0.075, 2) if offset else (0, 0)
        c.sketch(
            a + offset * normal + short[0] * v,
            b + offset * normal - short[1] * v,
            weight=2.45 if count > 1 else 2.8,
        )


def chemistry(pen, source, *, reaction=False):
    """Return a drawing of source made with pen, including an arrow in reaction mode."""
    sides = source.split("->")
    if len(sides) != (2 if reaction else 1):
        raise ValueError("Use a single -> between reactants and products.")
    parts = []

    def molecule(spec):
        """Add the measured groups and bonds from spec to the reaction layout."""
        spec = spec.strip()
        multiplier = re.match(r"([1-9][0-9]{0,2})\s*(?=[A-Z])", spec)
        if reaction and multiplier:
            box = pen.math(multiplier[1])
            parts.append(("group", (box, []), box.width * 19 + 10))
            spec = spec[multiplier.end() :]
        for token, count, branches in _molecule(spec):
            if count:
                parts.append(("bond", count, 52))
            box = pen.math(r"\ce{" + token + "}")
            if box.width > 10:
                raise ValueError("Separate long groups with explicit bonds.")
            branch_boxes = [(pen.math(r"\ce{" + name + "}"), n) for name, n in branches]
            if any(b.width > 5 for b, _ in branch_boxes):
                raise ValueError("Shorten the branch label.")
            parts.append(("group", (box, branch_boxes), max(box.width * 19 + 14, 36)))

    for i, side in enumerate(sides):
        if i:
            condition, sep, side = side.strip().partition("|")
            condition = condition.strip()
            if not sep:
                side, condition = condition, ""
            elif not condition or "|" in side:
                raise ValueError("Put a single condition before the products.")
            parts.append(("arrow", condition, max(118, pen.measure(condition, 14) + 25)))
        for j, component in enumerate(side.split("+")):
            if j:
                parts.append(("plus", None, 66))
            molecule(component)
    width = sum(w for _, _, w in parts) + 84
    if width > 1620:
        raise ValueError("Split long reaction steps across multiple lines.")
    branches = max([len(item[1]) for kind, item, _ in parts if kind == "group"] or [0])
    y = 144 if branches else 76
    c = pen.canvas(width, y + (144 if branches == 2 else 85))
    start = 42
    for kind, item, w in parts:
        x = start + w / 2
        if kind == "bond":
            _bond(c, (start, y), (start + w, y), item)
        elif kind == "plus":
            c.line((x - 12, y), (x + 12, y), color=TEAL)
            c.line((x, y - 12), (x, y + 12), color=TEAL)
        elif kind == "arrow":
            c.arrow((start + 9, y), (start + w - 9, y), RED)
            if item:
                c.label(item, x, y - 32, 14, TEAL, w - 8)
        else:
            box, sub = item
            c.math(box, x, y + 12, 19, BLUE, "center")
            for j, (b, count) in enumerate(sub):
                sign = 1 if j else -1
                _bond(c, (x, y + sign * 27), (x, y + sign * 78), count)
                c.math(b, x, y + sign * 105 + 10, 16, BLUE, "center")
        start += w
    return c.finish()


def forces(pen, source):
    """Return a force diagram drawn with pen from the vectors in source.

    Angles increase anticlockwise from the positive x axis. The longest
    vector determines the scale for all the others.
    """
    vectors = []
    for token in source.split():
        try:
            label, angle, length = token.split(":")
            angle = math.radians(float(angle))
            length = float(length)
            if not label or not math.isfinite(angle) or not 0 < length <= 1e6:
                raise ValueError
        except ValueError as exc:
            raise ValueError("Use force labels like N:90:10 mg:-90:10.") from exc
        vectors.append((label, angle, length))
    if not 1 <= len(vectors) <= 12:
        raise ValueError("Supply 1 to 12 forces.")
    radius = max(v[-1] for v in vectors)
    c = pen.canvas(840, 644)
    origin = np.array((420, 322))
    # Keep the block clear of the arrowheads when one force is much smaller.
    half_width = min(57, max(22, 0.60 * 226 * min(v[-1] for v in vectors) / radius))
    half_height = half_width * 0.72
    c.rect(origin[0] - half_width, origin[1] - half_height, 2 * half_width, 2 * half_height, DARK)
    labels = []
    directions = []
    for i, (label, a, magnitude) in enumerate(vectors):
        d = np.array((math.cos(a), -math.sin(a)))
        if any(float(d @ prev) > 0.999 for prev in directions):
            raise ValueError("Combine forces in the same direction or give them distinct angles.")
        directions.append(d)
        length = 226 * magnitude / radius
        if length < 8:
            raise ValueError("The shortest vector would be unreadable at this scale.")
        tip = origin + d * length
        color = (BLUE, RED, TEAL)[i % 3]
        c.arrow(origin, tip, color, 16, 3)
        if label.startswith("$") and label.endswith("$"):
            width = min(140, pen.math(label[1:-1]).width * 16)
        else:
            label = label.replace("_", " ")
            width = min(140, pen.measure(label, 16))
        labels.append((d, length, label, width, color))
    # Reserve room for the block, other vectors and labels. Try to keep
    # each label just beyond its own arrowhead.
    occupied = [(0, 0, half_width + 7, half_height + 7)]
    shafts = [np.arange(0, r + 1, 4)[:, None] * vec for vec, r, *_ in labels]
    for d, length, label, width, color in labels:
        normal = np.array((-d[1], d[0]))
        half = width / 2 + 7
        distance = max(length, 65) + abs(d[0]) * half + abs(d[1]) * 21 + 12
        for shift in (0, 30, -30, 60, -60, 90, -90):
            x, y = distance * d + shift * normal
            if abs(x) + half > 415 or abs(y) > 291:
                continue
            if any(abs(x - u) < half + w and abs(y - v) < h + 22 for u, v, w, h in occupied):
                continue
            if any(
                np.any((abs(pts[:, 0] - x) < half) & (abs(pts[:, 1] - y) < 21)) for pts in shafts
            ):
                continue
            c.label(label, origin[0] + x, origin[1] + y, 16, color, 140)
            occupied.append((x, y, half, 22))
            break
        else:
            raise ValueError("Force labels overlap. Shorten them or separate the angles.")
    c.ellipse(*origin, 4, color=DARK, weight=5)
    return c.finish()


def flowchart(pen, source):
    """Return a flowchart drawn with pen from the stages and outcomes in source."""
    nodes = [s.strip() for s in source.split("->")]
    branches = [s.strip() for s in nodes.pop().split("|")]
    if not 1 <= len(branches) <= 2 or not nodes or len(nodes) > 6 or not all(nodes + branches):
        raise ValueError("Use A -> B -> C or A -> Test? -> Yes:Pass | No:Retry.")
    decision = len(branches) == 2
    mid = 480
    c = pen.canvas(960, 158 * (len(nodes) + 1) + 24)

    def box(x, y, label, terminal=False):
        """Draw label at (x, y), rounding the node when terminal is set."""
        if terminal:
            c.ellipse(x, y, 191, 48, color=TEAL)
        else:
            c.rect(x - 192, y - 44, 384, 88, BLUE)
        c.label(label, x, y, 17, DARK, 320)

    for i, node in enumerate(nodes):
        y = 73 + 158 * i
        if i == len(nodes) - 1 and decision:
            c.sketch(
                (mid - 238, y),
                (mid, y - 62),
                (mid + 238, y),
                (mid, y + 62),
                (mid - 238, y),
                color=RED,
            )
            c.label(node, mid, y, 16, DARK, 290)
        else:
            box(mid, y, node, i == 0)
            stop = 62 if decision and i == len(nodes) - 2 else 44
            c.arrow((mid, y + 49), (mid, y + 158 - stop - 3), BLUE)
    if decision:
        for sign, branch in zip((-1, 1), branches):
            caption, sep, name = branch.partition(":")
            if not sep:
                caption, name = ("Yes" if sign < 0 else "No"), branch
            if not caption or not name:
                raise ValueError("A branch needs a caption and destination.")
            x = mid + sign * 238
            c.arrow((x, y), (x, y + 106), TEAL)
            c.label(caption, x + sign * 76, y + 66, 13, RED, 120)
            box(x, y + 158, name, True)
    else:
        box(mid, y + 158, branches[0], True)
    return c.finish()


def mindmap(pen, source):
    """Return a two-sided mind map drawn with pen from the branches in source."""
    fields = [s.strip() for s in source.split("|")]
    if not 2 <= len(fields) <= 9 or not all(fields):
        raise ValueError("Use Topic | Branch:leaf,leaf | Branch.")
    branches = []
    for value in fields[1:]:
        label, sep, rest = value.partition(":")
        label = label.strip()
        if sep and not rest.strip():
            raise ValueError("Supply the leaves after the colon.")
        leaves = [s.strip() for s in rest.split(",")] if rest else []
        if len(leaves) > 4 or not label or not all(leaves):
            raise ValueError("Use one to four named leaves.")
        branches.append((label, leaves))
    sides = (branches[::2], branches[1::2])
    band = max(126, 62 * max(len(v) for _, v in branches) + 16)
    h = max(len(side) for side in sides) * band + 90
    c = pen.canvas(1190, h)
    cx, cy = c.w / 2, h / 2
    c.ellipse(cx, cy, 133, 53, color=RED)
    c.label(fields[0], cx, cy, 19, RED, 215)
    for sign, side in zip([-1, 1], sides):
        for j, (label, leaves) in enumerate(side):
            ty = cy + (j - (len(side) - 1) / 2) * band
            x = cx + sign * 289
            c.branch((cx + sign * 133, cy), (x - sign * 104, ty))
            c.label(label, x, ty, 16, BLUE, 186)
            c.line((x - 96, ty + 23), (x + 96, ty + 23), color=TEAL)
            for k, leaf in enumerate(leaves):
                y = ty + (k - (len(leaves) - 1) / 2) * 61
                c.branch((x + sign * 99, ty), (x + sign * 131, y))
                c.label(leaf, cx + sign * 504, y, 14, DARK, 150)
    return c.finish()
