"""Break styled words and choose page boundaries before allocating page images."""

from __future__ import annotations

import re

HEADINGS = {"h1", "h2", "h3"}
LISTS = {"bullet", "todo", "done", "continued"}


def _word_groups(spans):
    """Return words grouped from spans, keeping styled fragments and subscripts together."""
    words = []
    new_word = True
    for span in spans:
        for fragment in re.findall(r"\s+|\S+", span.text):
            if fragment.isspace():
                new_word = True
                continue
            if new_word:
                words.append([])
                new_word = False
            words[-1].append((fragment, span.style))
    return words


def _fit_lines(words, widths, gaps, width):
    """Return ranges of words fitting width, counting both word widths and gaps."""
    lines = []
    start = 0
    while start < len(words):
        used = widths[start]
        if used > width:
            first_fragment, _ = words[start][0]
            raise ValueError(
                f"Word too wide for a line: {first_fragment[:30]!r}. "
                "Add a space or reduce letter height."
            )

        end = start + 1
        while end < len(words):
            trial = used + gaps[end - 1] + widths[end]
            if trial > width:
                # Squeeze up to four spaces if it saves a line for the last word.
                if end + 1 == len(words) and trial - width <= 0.16 * sum(
                    gaps[max(start, end - 4) : end]
                ):
                    end += 1
                break
            end += 1
            used = trial
        lines.append([start, end])
        start = end
    return lines


def _balance_lines(lines, widths, gaps, width):
    """Rebalance lines in place using word widths, gaps and the available width.

    Leave at least two words on the line above when filling a short last line.
    """
    for i in range(len(lines) - 1, 0, -1):
        start, split = lines[i - 1]
        end = lines[i][1]
        used = sum(widths[split:end]) + sum(gaps[split : end - 1])
        while split - start > 2 and (end - split == 1 or used < 0.32 * width):
            if used + widths[split - 1] + gaps[split - 1] > width:
                break
            used += widths[split - 1] + gaps[split - 1]
            split -= 1
        lines[i - 1][1] = lines[i][0] = split


def wrap(engine, spans, width, size):
    """Return lines of spans measured by engine at size within the given pixel width."""
    words = _word_groups(spans)
    if not words:
        return []

    widths = [
        sum(engine._measure_word(text, size, style) for text, style in word) for word in words
    ]
    unit = engine.opts.x_height * size
    gaps = [unit * engine.gap(left[-1][0], right[0][0]) for left, right in zip(words, words[1:])]
    lines = _fit_lines(words, widths, gaps, width)
    _balance_lines(lines, widths, gaps, width)

    result = []
    for start, end in lines:
        line = []
        for i in range(start, end):
            if i != start:
                # The space takes the style of the word that follows it.
                line.append((" ", words[i][0][1]))
            line.extend(words[i])
        result.append(line)
    return result


def _penalty(rows, i):
    """Return the cost of a page break just before index i in rows."""
    if i == len(rows):
        return 0
    left, right = i - 1, i
    while left >= 0 and rows[left].kind == "blank":
        left -= 1
    while right < len(rows) and rows[right].kind == "blank":
        right += 1
    if left < 0 or right == len(rows):
        return 0
    previous, following = rows[left], rows[right]
    if previous.kind in HEADINGS or previous.kind == "hr":
        return 150
    if following.kind == "figure" and previous.kind == "text" and left + 1 == right:
        return 72
    if following.kind == "hr":
        return 25
    if previous.block == following.block:
        if previous.kind == "quote" or previous.kind in LISTS:
            return 90
        if previous.index == 0 or following.index + 1 == following.total:
            return 60
        return 9
    if previous.kind == following.kind == "quote":
        return 72
    if previous.kind in LISTS and following.kind in LISTS:
        return 24 if right + 1 == len(rows) or rows[right + 1].kind not in LISTS else 5
    # One explicit body line after a heading is as fragile as a wrapped first line.
    if previous.kind == following.kind == "text" and previous.index == 0 and left + 1 == right:
        before = left - 1
        while before >= 0 and rows[before].kind == "blank":
            before -= 1
        if before >= 0 and rows[before].kind in HEADINGS:
            return 60
    return 0


def take_page(rows, offset, capacity, next_capacity=None):
    """Return the rows that fit this page and the offset for the next one.

    Start at offset and count tall rows against capacity. Use next_capacity
    to avoid leaving a heading alone or too little text for the next sheet.
    """
    while offset < len(rows) and rows[offset].kind == "blank":
        offset += 1
    start = offset
    used = 0
    choices = []
    while offset < len(rows) and used + rows[offset].count <= capacity:
        used += rows[offset].count
        offset += 1
        if rows[offset - 1].kind != "blank":
            choices.append((offset, used))
    if offset == len(rows):
        return rows[start:offset], offset
    if not choices:
        raise ValueError(
            "A block cannot fit on this page. Reduce letter height or skip fewer rows."
        )
    following = next_capacity or capacity
    # Look only one sheet ahead, including when left and right photos differ.
    limit = min(len(rows), offset + following + 1)
    tail = sum(row.count for row in rows[offset:limit])

    def score(choice):
        """Return the break cost of a candidate (end index, used height) choice."""
        end, height = choice
        room = capacity - height
        remaining = tail + used - height
        # Blank separators at a break are discarded by take_page. Do not
        # count them as writing when deciding how much to move forward.
        first = end
        while first < limit and rows[first].kind == "blank":
            remaining -= 1
            first += 1
        penalty = _penalty(rows, end)
        if limit == len(rows) and remaining <= following:
            penalty += 12 * max(0, min(10, following // 3) - remaining)
        elif tail <= following:
            penalty += 95
        return penalty + 0.46 * room + 0.16 * room * room

    stop, _ = min(choices, key=score)
    part = rows[start:stop]
    while stop < len(rows) and rows[stop].kind == "blank":
        stop += 1
    return part, stop


def report(rows, capacities):
    """Return row usage and warnings after fitting rows to the repeating capacities."""
    pages, issues = [], []
    offset = 0
    while offset < len(rows):
        capacity = capacities[len(pages) % len(capacities)]
        next_capacity = capacities[(len(pages) + 1) % len(capacities)]
        chunk, offset = take_page(rows, offset, capacity, next_capacity)
        used = sum(r.count for r in chunk)
        pages.append((used, capacity))
        for line in chunk:
            if line.index and not any(word == " " for word, _ in line.tokens):
                issues.append(f"Page {len(pages)} has a one-word continuation.")
        if offset < len(rows) and _penalty(rows, offset) >= 60:
            issues.append(f"Check the break after page {len(pages)}.")
    if len(pages) > 1 and pages[-1][0] < 0.25 * pages[-1][1]:
        issues.append("The final page is less than a quarter full.")
    return pages, issues
