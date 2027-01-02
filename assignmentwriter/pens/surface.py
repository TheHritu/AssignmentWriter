"""Sheet-space paper fields, optical depth, conservative spread and lazy drying."""

import math

import numpy as np
from PIL import Image

from .motion import phase

# Only raw replay events can omit ink. Document strokes carry their resolved colour.
DEFAULT_INK = (35, 40, 51)

# roughness, spread fraction, drying time in seconds
PAPERS = {
    "smooth": (0.12, 0.0, 1.55),
    "notebook": (0.55, 0.064, 0.87),
    "toothy": (1.0, 0.085, 0.64),
    "absorbent": (0.8, 0.26, 0.29),
    "photo": (0.3, 0.036, 0.95),
}


def linear(c):
    """Convert byte-valued sRGB colours to linear light."""
    v = np.asarray(c, dtype="f") / 255
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def encode(c):
    """Encode linear light as 8-bit sRGB channels."""
    v = np.clip(c, 0, 1)
    return np.rint(
        255 * np.where(v <= 0.0031308, 12.92 * v, 1.055 * v ** (1 / 2.4) - 0.055)
    ).astype("uint8")


def dry(dt, tau):
    """Return the fraction of mobile ink remaining after dt seconds."""
    return math.exp(-dt / tau) if tau else 0.0


def field(x, y, w, h, seed):
    # Absolute coordinates make phase independent of tile and sampling order.
    """Sample paper grain at absolute sheet coordinates so neighbouring tiles agree."""
    xx = np.arange(x, x + w, dtype=float)[None, :]
    yy = np.arange(y, y + h, dtype=float)[:, None]
    grain = np.sin(xx * 2.471 + yy * 1.379 + seed + 1.6 * np.sin(0.41 * xx - 0.23 * yy))
    grain += 0.8 * np.cos(2.75 * yy - 0.773 * xx + np.sin(0.51 * xx + seed) * 2)
    grain += 0.45 * np.sin(0.213 * xx + 1.59 * yy + seed * 3)
    # Break interference patterns with irregular sheet-anchored fine fibres.
    noise = np.sin(xx * 12.9898 + yy * 78.233 + seed) * 43758.5453
    grain = grain * 0.71 + 1.62 * ((noise % 1) - 0.5)
    return (grain * 0.44).astype("f")


def diffuse(a, f):
    """Spread a fraction of each deposit into its four neighbours, retaining a rim."""
    v = a * f
    result = np.pad(a - v, 1)
    result[1:-1, 2:] += v * 0.32
    result[1:-1, :-2] += v * 0.32
    result[2:, 1:-1] += v * 0.18
    result[:-2, 1:-1] += v * 0.18
    return result


class Tile:
    """A patch of paper that tracks wet and dry pigment separately."""

    def __init__(self, h, w):
        """Allocate wet and dry pigment buffers for a tile h pixels tall and w pixels wide."""
        self.fixed = np.zeros((h, w, 4), "f")  # optical depth RGB, material amount
        self.mobile = np.zeros_like(self.fixed)
        self.mask = np.zeros((h, w), "f")
        self.cover = np.zeros_like(self.mask)
        self.time = 0.0

    def advance(self, time, tau):
        """Fix the dried share of this tile's mobile ink up to the given time."""
        if self.time < time:
            remainder = dry(time - self.time, tau)
            self.fixed += self.mobile * (1 - remainder)
            self.mobile *= remainder
            self.time = time


class Sheet:
    """Allocate paper and pigment buffers only for tiles touched by the pen."""

    def __init__(self, size, settings, page_id=0, tile_size=96, wet=True, background=None):
        """Use the selected paper texture and allocate individual tiles as ink reaches them."""
        self.size = size
        self.tile_size = tile_size
        self.tiles = {}
        self.pencil_tiles = {}
        self.seed = phase(settings.seed, page_id, "substrate")
        self.rough, self.spread, self.tau = PAPERS[settings.paper]
        if not wet:
            self.tau = 0.0
        self.photo = background if settings.paper == "photo" else None
        self.clipped = 0.0
        self.interactions = 0.0

    def regions(self, x, y, w, h):
        """Yield each overlapping tile and the matching patch and tile slices."""
        n = self.tile_size
        W, H = self.size
        for j in range(max(0, y) // n * n, min(y + h, H), n):
            for i in range(max(0, x) // n * n, min(x + w, W), n):
                x1, x2 = max(x, i), min(x + w, i + n, W)
                y1, y2 = max(y, j), min(y + h, j + n, H)
                if x2 > x1 and y2 > y1:
                    yield (i, j), np.s_[y1 - y : y2 - y, x1 - x : x2 - x], np.s_[
                        y1 - j : y2 - j, x1 - i : x2 - i
                    ]

    def deposit(self, patch, event, track, settings, time):
        """Distribute one swept patch over the sheet and account for ink outside it."""
        x, y, mask, mass = patch
        p = settings.profile
        graphite = p.model == "pencil"
        tiles = self.pencil_tiles if graphite else self.tiles
        h, w = mask.shape
        grain = field(x, y, w, h, self.seed) * self.rough
        if self.photo is not None:
            # Reject large gradients from rules and folds.
            grey = np.asarray(
                self.photo.crop((x - 1, y - 1, x + w + 1, y + h + 1)).convert("L"), dtype="f"
            )
            d = (
                grey[1:-1, 1:-1]
                - (grey[1:-1, 2:] + grey[1:-1, :-2] + grey[2:, 1:-1] + grey[:-2, 1:-1]) * 0.25
            )
            grain += np.where(abs(d) < 4, d * 0.025, 0.0)
        cover = mask
        if graphite or p.model == "ballpoint":
            before = mass.sum(dtype=float)
            strength = (2.5 - 1.3 * float(track.load.mean())) if graphite else 0.35
            mass *= (1 + strength * grain).clip(0.015, 2.8)
            mass *= before / max(1e-20, mass.sum(dtype=float))
            if graphite:
                cover = mask * np.clip(0.84 + grain * 1.3, 0.08, 1.0)
        if self.spread and not graphite:
            f = (
                self.spread
                * (1 + grain * 0.92)
                * (0.42 if p.model in ("gel", "ballpoint") else 1.0)
            )
            mass = diffuse(mass, f)
            mask = np.pad(mask, 1)
            cover = np.maximum(mask, np.minimum(1, mass * 1.1))
            x, y = x - 1, y - 1
            h, w = mass.shape
        color = linear(event.ink_rgb or DEFAULT_INK)
        channels = np.r_[color if graphite else -np.log(np.maximum(0.0002, color)), 1.0].astype("f")
        regions = list(self.regions(x, y, w, h))
        wet = None
        written = 0.0
        for key, src, dst in regions:
            if not mass[src].any():
                continue
            tile = tiles.get(key)
            if tile is None:
                tile = tiles[key] = Tile(
                    min(self.tile_size, self.size[1] - key[1]),
                    min(self.tile_size, self.size[0] - key[0]),
                )
            tile.advance(time, self.tau)
            if not graphite and self.tau and self.spread and tile.mobile[dst][..., 3].any():
                if wet is None:
                    wet = np.zeros((h, w, 4), "f")
                wet[src] = tile.mobile[dst] * mask[src][..., None] * 0.32
                tile.mobile[dst] -= wet[src]
            tile.mask[dst] = np.maximum(tile.mask[dst], mask[src])
            tile.cover[dst] = np.maximum(tile.cover[dst], cover[src])
            layer = tile.mobile if self.tau and not graphite else tile.fixed
            layer[dst] += mass[src][..., None] * channels
            written += mass[src].sum(dtype=float)
        self.clipped += max(0.0, mass.sum(dtype=float) - written)
        if wet is not None and wet.any():
            # Displace only unfixed pigment. Pad the new contact, so transported
            # colour cannot cross this buffer's edge. Reflect at physical edges.
            self.interactions += wet[..., 3].sum(dtype=float)
            moved = np.zeros_like(wet)
            moved[1:] += wet[:-1] * 0.5
            moved[:-1] += wet[1:] * 0.5
            for edge in (0, self.size[1] - 1):
                if y <= edge < y + h:
                    moved[edge - y] += wet[edge - y] * 0.5
            for key, src, dst in regions:
                if moved[src].any():
                    if key not in self.tiles:
                        self.tiles[key] = Tile(
                            min(self.tile_size, self.size[1] - key[1]),
                            min(self.tile_size, self.size[0] - key[0]),
                        )
                    tile = self.tiles[key]
                    tile.advance(time, self.tau)
                    tile.mobile[dst] += moved[src]
                    tile.cover[dst] = np.maximum(tile.cover[dst], np.minimum(1, moved[src][..., 3]))

    def observe(self, time):
        """Advance drying on every inked tile up to the requested time."""
        for tile in self.tiles.values():
            tile.advance(time, self.tau)

    def amounts(self):
        """Return the total amounts of mobile and fixed material on the sheet."""
        return tuple(
            sum(
                getattr(t, k)[..., 3].sum(dtype=float)
                for tiles in (self.tiles, self.pencil_tiles)
                for t in tiles.values()
            )
            for k in ("mobile", "fixed")
        )

    def plane(self, name="mask"):
        """Assemble a single channel from the tiles, leaving untouched areas at zero."""
        data = np.zeros(self.size[::-1], "f")
        for tiles in (self.tiles, self.pencil_tiles):
            for (x, y), tile in tiles.items():
                a = getattr(tile, name)
                dst = data[y : y + a.shape[0], x : x + a.shape[1]]
                if a.ndim == 3:
                    dst += a[..., 3]
                else:
                    np.maximum(dst, a, out=dst)
        return data

    def compose(self, paper=None):
        """Blend pigment into a copy of the supplied paper and return an RGB image."""
        out = Image.new("RGB", self.size, "white") if paper is None else paper.convert("RGB")
        # Graphite scatters light. Transparent ink filters the reflected colour.
        for tiles in (self.pencil_tiles, self.tiles):
            self._paint(out, tiles, tiles is self.pencil_tiles)
        return out

    @staticmethod
    def _paint(out, tiles, graphite):
        """Composite one material using its own coverage and transfer law."""
        for (x, y), tile in tiles.items():
            h, w = tile.mask.shape
            area = (x, y, x + w, y + h)
            rgb = np.array(out.crop(area))
            k = tile.cover > 0
            c = tile.cover[k, None]
            body = linear(rgb[k])
            layer = tile.fixed[k] + tile.mobile[k]
            if graphite:
                color = layer[:, :3] / np.maximum(1e-9, layer[:, 3:])
                alpha = c * (-np.expm1(-1.7 * layer[:, 3:] / c))
                result = body * (1 - alpha) + color * alpha
            else:
                result = body * (1 + c * np.expm1(-layer[:, :3] / c))
            rgb[k] = encode(result)
            out.paste(Image.fromarray(rgb), area)
