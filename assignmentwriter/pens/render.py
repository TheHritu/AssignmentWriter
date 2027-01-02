"""Chronological, deterministic page replay. Tip state resets on each sheet."""

from copy import deepcopy
from itertools import chain

import numpy as np
from PIL import Image, ImageDraw

from .highlighter import tint
from .models import Instrument
from .motion import plan
from .surface import Sheet
from .sweep import sweep
from .types import number


class Replay:
    """Simulate consecutive contacts on a single sheet in drawing order."""

    def __init__(
        self,
        size,
        settings,
        page_id=0,
        *,
        tile_size=96,
        wet=True,
        background=None,
        diagnostics=False,
        memory_mb=32,
    ):
        """Create a sheet of the given pixel size, optionally over a matching photograph."""
        if len(size) != 2 or any(not isinstance(v, int) or v < 1 for v in size):
            raise ValueError("Use positive integer page dimensions")
        if background is not None and background.size != tuple(size):
            raise ValueError("The sheet and background dimensions must match")
        if not isinstance(tile_size, int) or tile_size < 1 or memory_mb < 1:
            raise ValueError("Use positive tile_size and memory_mb")
        self.page_id = page_id
        self.settings = settings
        self.tip = Instrument(settings)
        self.tips = {settings: self.tip}
        self.last_used = {}
        self.sheet = Sheet(size, settings, page_id, tile_size, wet, background)
        self.clock = self.delivered = 0.0
        self.history = [] if diagnostics else None
        self.memory_mb = memory_mb
        self.count = 0
        self.last_sample_time = None
        self.underlays = []

    def checkpoint(self, *, diagnostics=True):
        """Copy the current pen and sheet so playback can resume at this point."""
        memo = {} if diagnostics or self.history is None else {id(self.history): None}
        return deepcopy(self, memo)

    def apply(self, event):
        """Advance the clock and transfer ink for one contact or pen lift."""
        if event.page_id != self.page_id:
            raise ValueError("Start a new Replay at each page boundary")
        s = event.pen or self.settings
        if s not in self.tips:
            self.tips[s] = Instrument(s)
        tip = self.tips[s]
        if self.last_used.get(s, self.clock) < self.clock:
            tip.lift(self.clock - self.last_used[s])
        m = plan(event, s.motion_speed, s.seed, s.profile.downstroke)
        pause = event.pause_before_s
        t0 = event.samples[0].time_s
        if t0 is not None and self.last_sample_time is not None and t0 > self.last_sample_time:
            pause = max(pause, t0 - self.last_sample_time)
        self.last_sample_time = event.samples[-1].time_s
        self.clock += pause
        tip.lift(pause)
        duration = float(m.dt.sum())
        self.count += 1
        self.last_used[s] = self.clock + duration
        if event.role in ("highlighter", "diagram"):
            # A separate tool owns semantic highlighting and precise rulings.
            self.underlays.append(event)
            tip.lift(duration)
            self.clock += duration
            return
        if event.role == "lift":
            tip.lift(duration)
            self.clock += duration
            return
        track = tip.trace(event, m)
        if self.history is not None:
            self.history.append((self.clock, event, track))
        self.delivered += float(track.amount.sum())
        self.clock += duration
        for patch in sweep(track, s, self.memory_mb):
            self.sheet.deposit(patch, event, track, s, self.clock)

    def image(self, paper=None):
        """Return a new RGB image of the marks on paper, defaulting to white."""
        if self.underlays:
            paper = paper.convert("RGB") if paper else Image.new("RGB", self.sheet.size, "white")
            # Preserve explicit paths. Dye goes below diagrams regardless of event order.
            for event in self.underlays:
                if event.role == "highlighter" and event.opacity:
                    self._highlight(paper, event)
            draw = ImageDraw.Draw(paper, "RGBA")
            for event in self.underlays:
                if event.role == "diagram":
                    points = [(p.x, p.y) for p in event.samples]
                    color = event.ink_rgb or (33, 38, 41)
                    width = max(1, round(event.base_width_px))
                    draw.line(points, (*color, round(255 * event.opacity)), width, joint="curve")
        return self.sheet.compose(paper)

    @staticmethod
    def _highlight(paper, event):
        """Tint only the area touched by a user-supplied highlighter path."""
        width = max(1, round(event.base_width_px))
        xs, ys = zip(*((p.x, p.y) for p in event.samples))
        x = max(0, int(min(xs)) - width)
        y = max(0, int(min(ys)) - width)
        right = min(paper.width, int(max(xs)) + width + 1)
        bottom = min(paper.height, int(max(ys)) + width + 1)
        if x >= right or y >= bottom:
            return
        patch = paper.crop((x, y, right, bottom))
        marker = Image.new("RGBA", patch.size)
        points = [(p.x - x, p.y - y) for p in event.samples]
        color = event.ink_rgb or (250, 225, 80)
        ImageDraw.Draw(marker).line(
            points, (*color, round(115 * event.opacity)), width, joint="curve"
        )
        tint(patch, marker)
        paper.paste(patch, (x, y))

    def mask(self):
        """Return an 8-bit grayscale image of the nib coverage before paper spread."""
        return Image.fromarray(np.rint(self.sheet.plane() * 255).astype("uint8"))


def replay(events, size, settings, *, observation_delay=3.0, **kwargs):
    """Apply ordered events, allow the sheet to dry for observation_delay seconds and return it."""
    number("observation_delay", observation_delay, 0)
    events = iter(events)
    first = next(events, None)
    page = Replay(size, settings, first.page_id if first else 0, **kwargs)
    for e in chain((first,) if first else (), events):
        page.apply(e)
    page.sheet.observe(page.clock + observation_delay)
    return page
