"""Alternative pen paths in units of the original glyph's advance and height.

The first point of a connected form is a lead-in. It can be dropped when the
previous stroke supplies the entry. Printed forms start directly on the letter.
"""

from __future__ import annotations

# A thin loop, a retraced stem and a hooked foot are distinct pen movements.
# Retain the source hand's own ascender height, width and slant.
_LOOP = (
    (0.04, 0.12),
    (0.52, 0.94),
    (0.91, 1.86),
    (0.76, 2.1),
    (0.39, 1.86),
    (0.24, 1.04),
    (0.32, 0.19),
    (0.55, 0.02),
    (0.93, 0.16),
)
_STEM = (
    (0.03, 0.12),
    (0.45, 0.92),
    (0.5, 1.93),
    (0.45, 2.08),
    (0.38, 1.06),
    (0.38, 0.22),
    (0.49, 0.04),
    (0.8, 0.07),
)
_HOOK = ((0.43, 2.08), (0.38, 1.31), (0.25, 0.38), (0.31, 0.11), (0.57, 0.02), (0.95, 0.21))
_TURN = (
    (0.06, 0.12),
    (0.44, 0.78),
    (0.53, 1.67),
    (0.42, 1.48),
    (0.32, 0.43),
    (0.39, 0.09),
    (0.69, 0.03),
    (0.94, 0.25),
)
_TICK = ((0.48, 1.72), (0.37, 0.73), (0.33, 0.13), (0.52, 0.02), (0.88, 0.12))
_EYE = (
    (0.03, 0.14),
    (0.31, 0.44),
    (0.82, 0.64),
    (0.81, 0.92),
    (0.54, 1),
    (0.24, 0.73),
    (0.2, 0.36),
    (0.41, 0.05),
    (0.73, 0.04),
    (0.98, 0.26),
)
_E_OPEN = (
    (0.02, 0.14),
    (0.4, 0.56),
    (0.74, 0.9),
    (0.54, 1.03),
    (0.18, 0.74),
    (0.12, 0.28),
    (0.43, 0.01),
    (0.93, 0.14),
)
_A = (
    (0.02, 0.12),
    (0.27, 0.74),
    (0.74, 0.89),
    (0.42, 1),
    (0.14, 0.72),
    (0.12, 0.25),
    (0.36, 0.02),
    (0.66, 0.21),
    (0.78, 0.92),
    (0.74, 0.19),
    (0.87, 0.05),
    (0.99, 0.14),
)
_A_OPEN = (
    (0.03, 0.11),
    (0.24, 0.63),
    (0.54, 0.93),
    (0.24, 0.85),
    (0.1, 0.39),
    (0.25, 0.03),
    (0.57, 0.13),
    (0.76, 0.83),
    (0.77, 0.29),
    (0.87, 0.06),
    (0.98, 0.12),
)
_C = (
    (0.89, 0.79),
    (0.67, 0.99),
    (0.29, 0.86),
    (0.14, 0.38),
    (0.29, 0.06),
    (0.65, 0.02),
    (0.87, 0.23),
)
_O = (
    (0.55, 0.98),
    (0.24, 0.84),
    (0.12, 0.43),
    (0.24, 0.1),
    (0.55, 0.01),
    (0.81, 0.31),
    (0.78, 0.79),
    (0.54, 0.98),
    (0.56, 0.76),
    (0.94, 0.62),
)
_D = (
    (0.72, 0.8),
    (0.5, 0.99),
    (0.16, 0.73),
    (0.11, 0.33),
    (0.26, 0.04),
    (0.57, 0.1),
    (0.76, 0.68),
    (0.82, 1.94),
    (0.77, 2.05),
    (0.7, 0.97),
    (0.73, 0.18),
    (0.91, 0.08),
)
_B = (
    (0.05, 0.1),
    (0.31, 0.98),
    (0.52, 1.89),
    (0.38, 2.09),
    (0.19, 1.63),
    (0.16, 0.79),
    (0.21, 0.07),
    (0.28, 0.51),
    (0.55, 0.96),
    (0.83, 0.85),
    (0.86, 0.36),
    (0.59, 0.05),
    (0.27, 0.09),
)
_R = (
    (0.03, 0.12),
    (0.26, 0.92),
    (0.26, 0.34),
    (0.27, 0.06),
    (0.42, 0.67),
    (0.71, 0.96),
    (0.92, 0.78),
)
_N = (
    (0.03, 0.13),
    (0.22, 0.92),
    (0.21, 0.42),
    (0.18, 0.04),
    (0.34, 0.62),
    (0.58, 0.99),
    (0.79, 0.82),
    (0.79, 0.29),
    (0.85, 0.07),
    (0.99, 0.16),
)
_M = (
    (0.02, 0.13),
    (0.15, 0.93),
    (0.15, 0.4),
    (0.13, 0.04),
    (0.25, 0.69),
    (0.41, 0.98),
    (0.51, 0.74),
    (0.48, 0.13),
    (0.6, 0.66),
    (0.76, 0.95),
    (0.88, 0.74),
    (0.87, 0.22),
    (0.98, 0.09),
)
_H = (
    (0.04, 0.12),
    (0.26, 1),
    (0.3, 2.08),
    (0.23, 1.92),
    (0.15, 0.16),
    (0.32, 0.59),
    (0.59, 0.99),
    (0.77, 0.8),
    (0.77, 0.22),
    (0.92, 0.1),
)
_ROUND_S = (
    (0.89, 0.83),
    (0.65, 0.98),
    (0.31, 0.91),
    (0.20, 0.70),
    (0.36, 0.55),
    (0.74, 0.41),
    (0.82, 0.21),
    (0.62, 0.05),
    (0.29, 0.05),
    (0.11, 0.19),
)
_SWEEP_I = ((0.03, 0.14), (0.38, 0.66), (0.53, 0.97), (0.38, 0.31), (0.46, 0.05), (0.91, 0.17))
_PRINT_L = ((0.48, 2.02), (0.4, 1.04), (0.35, 0.27), (0.43, 0.06), (0.8, 0.08))
_PRINT_E = (
    (0.17, 0.41),
    (0.72, 0.52),
    (0.83, 0.71),
    (0.62, 0.95),
    (0.31, 0.87),
    (0.14, 0.49),
    (0.26, 0.14),
    (0.58, 0.05),
    (0.85, 0.22),
)
_PRINT_O = (
    (0.67, 0.9),
    (0.37, 0.94),
    (0.14, 0.52),
    (0.25, 0.14),
    (0.61, 0.07),
    (0.83, 0.47),
    (0.73, 0.85),
    (0.53, 0.94),
)

# Never let the approach to a tall l close the preceding c. Keep the shoulder
# of r clear of the n. This allowance is shared by measurement and rendering.
PAIR_SPACE = {"rn": 0.16, "cl": 0.14, "ll": 0.046, "tt": 0.025}


def join_at(word, index, run, pace, enabled, rng, lift_rate=1.0):
    """Return whether the pen stays down at index in word.

    Use the current run length, pace and lift_rate to weight the choice made
    with rng. The enabled flag controls optional lifts.
    """
    if not enabled:
        return True
    pair = word[index - 1 : index + 1]
    if pair in ("rn", "cl"):
        return False
    left, right = pair
    chance = 0.038 + 0.06 * max(0, run - 3) - 0.06 * pace
    if right in "acdoqg":
        chance += 0.21
    if left in "ftxk" and left != right:
        chance += 0.18
    if right in "lhb" and left != right:
        chance += 0.10
    if left == right:
        chance += 0.07 if left in "lt" else 0.14
    if run == 1:
        chance *= 0.55
    return rng.random() >= min(0.78, max(0.015, chance * lift_rate))


def finish_tail(points, ch, word, index, rng):
    """Return points with a varied tail for ch at index in word, using rng for the curve."""
    depth = -min(y for x, y in points)
    if depth < 0.35:
        return points
    final = index + 1 == len(word) or not word[index + 1].isalpha()
    if final and ch in "gy" and (rng.random() < 0.41 or points[-1][1] < -0.3):
        # Continue the downstroke through the baseline, then pull back in one
        # curve. Reusing a point halfway down the old loop puts a kink in it.
        turn = next(i for i, (_, y) in enumerate(points) if y < 0)
        px, py = points[turn - 1]
        x, y = points[turn]
        stem = px + (x - px) * py / (py - y)
        width = rng.uniform(0.43, 0.69)
        tip = rng.uniform(0.70, 0.91)
        points = points[:turn] + [
            (stem - width * 0.07, -0.40 * depth),
            (stem - width * 0.21, -0.77 * depth),
            (stem - width * 0.54, -0.975 * depth),
            (stem - width * 0.84, -0.96 * depth),
            (stem - width, -tip * depth),
        ]
    length = rng.uniform(0.81, 1.08)
    pull = rng.normal(0, 0.069)
    return [(x + pull * (min(0, y) / depth) ** 2, y * length if y < 0 else y) for x, y in points]


def start_stroke(points, letter):
    """Return the entry points for letter after a lift, preserving genuine loops."""
    if letter in "tinlrmuvwbhk" and points[0][1] < 0.35:
        crest = next((i for i in range(1, len(points) - 1) if points[i + 1][1] < points[i][1]), 0)
        if letter in "lbhk":
            # Cutting a loop at the top would leave a backwards hook.
            high = [x for x, y in points if y > 1.3]
            if high and max(high) - min(high) > 0.17:
                return points if letter == "l" else points[1:]
        return points[crest:]
    return points


def round_stem(points, rng, *, terminal=False, printed=False):
    """Turn a descending stroke into its exit in glyph coordinates.

    Use the last straight part of the stem to place the turn. A terminal
    gets a short release varied by rng, shorter still for printed letters.
    """
    # The last few knots can describe either a sharp corner or a long tick.
    # Preserve the stem above the foot, including any loop at the top.
    last = len(points) - 1
    while last > 0 and points[last][1] < 0.38:
        last -= 1
    if last == len(points) - 1:
        return points
    top_x, top_y = points[last]
    foot_x, foot_y = points[last + 1]
    floor = min(y for _, y in points[last + 1 :])
    if top_y - floor < 0.30 or floor < -0.15:
        return points

    lean = (foot_x - top_x) / max(0.1, top_y - foot_y)
    lean = max(-0.18, min(0.16, lean))
    depth = min(0.34, 0.72 * (top_y - floor))
    x = top_x + lean * (top_y - floor - depth)
    width = max(0.15, min(0.22, (points[-1][0] - x) * 0.53))
    if terminal:
        reach = rng.uniform(0.12, 0.26)
        rise = rng.uniform(0.035, 0.135)
    else:
        reach = max(0.09, min(0.19, points[-1][0] - x - width))
        rise = max(0.04, min(0.13, points[-1][1] - floor))
    if printed:
        width *= 0.78
        reach *= 0.50
        rise *= 0.56
    # Round the corner before applying the hand's slant, so the bottom
    # tangent follows the writing line even for a steeply italic hand.
    return points[: last + 1] + [
        (x, floor + depth),
        (x + 0.09 * width + lean * depth * 0.3, floor + 0.42 * depth),
        (x + 0.41 * width, floor + 0.12 * depth),
        (x + width, floor),
        (x + width + 0.52 * reach, floor + 0.27 * rise),
        (x + width + reach, floor + rise),
    ]


def form(standard, glyph, hand, word, index, joined, memory, rng):
    """Return a stroke compatible with the standard path and glyph metrics.

    Use hand, word, index and joined to choose an entry and exit. Keep the
    choices made with rng in memory for nearby repeated letters.
    """
    ch = word[index]
    if ch not in "ltceabrdonmhsi":
        return standard
    pair = word[index : index + 2]
    new = not joined
    final = index + 1 == len(word) or not word[index + 1].isalpha()
    printed = hand == "css"
    choices = []
    if printed:
        options = {"l": _PRINT_L, "t": _TICK, "e": _PRINT_E, "c": _C, "o": _PRINT_O, "a": _A[2:]}
        if ch in options:
            choices = [options[ch]]
    elif ch == "i":
        choices = [_SWEEP_I]
    elif ch == "s" and new:
        if hand in ("letter", "neat"):
            height = max(y for _, y in glyph.strokes[0])
            return [(x * glyph.advance, y * height) for x, y in _ROUND_S]
        if final:
            choices = [_ROUND_S]
    elif ch == "l":
        choices = [_STEM if hand == "cursive" else _LOOP]
        if new:
            choices.append(_HOOK)
    elif ch == "t":
        choices = [_TURN] + ([_TICK] if new else [])
    elif ch == "e":
        choices = [_EYE, _E_OPEN]
    elif ch == "a":
        choices = [_A, _A_OPEN]
    elif ch == "r" and (pair == "rn" or glyph.high_exit or final):
        choices = [_R]
    elif ch == "b":
        # A loop closing on the left must not trail across the whole bowl.
        if not glyph.connect_next:
            choices = [_B]
    elif ch in "nmh":
        choices = [{"m": _M, "n": _N, "h": _H}[ch]]
    elif new and ch in "cdo":
        choices = [{"c": _C, "d": _D, "o": _O}[ch]]
    if not choices:
        return standard

    # Keep the original alphabet dominant. Favour a different path on
    # repeated stems without making every double letter alternate identically.
    last = memory.get(ch)
    repeat = index > 0 and word[index - 1] == ch
    if pair == "rn":
        selected = _R
    elif repeat and ch in "lt" and rng.random() < 0.74:
        selected = choices[0] if last is None else None
    elif rng.random() < (0.64 if last is None else 0.25):
        selected = choices[int(rng.integers(len(choices)))]
    else:
        selected = None
    memory[ch] = selected
    if selected is None:
        return standard
    height = max(y for _, y in glyph.strokes[0])
    target = max(y for _, y in selected)
    path = [(x * glyph.advance, y * height / target) for x, y in selected]
    if pair == "cl":
        # Leave room for a tall, slanted l without pushing it away from c.
        x, y = path[0]
        path[0] = (x - 0.065 * glyph.advance, y)
    if final and ch in "aenhm" and not printed:
        # Pull the pen away from the line, or leave a short blunt return.
        x, y = path[-1]
        path[-1] = (x + rng.uniform(-0.07, 0.065), y * rng.uniform(0.5, 1.55))
    return path
