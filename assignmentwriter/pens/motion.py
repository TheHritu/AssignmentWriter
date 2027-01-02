"""Reconstruct movement once, in logical units, independently of raster quality."""

import math
from dataclasses import dataclass
from functools import lru_cache
from hashlib import blake2s

import numpy as np


def phase(seed, page, key):
    """Return a repeatable phase in radians for a page and a source of variation."""
    b = blake2s(f"{seed}/{page}/{key}".encode(), digest_size=4).digest()
    return int.from_bytes(b, "little") * (2 * math.pi / 2**32)


@dataclass(frozen=True)
class Motion:
    """Travel, pressure and orientation at the midpoint of each time interval."""

    xy: np.ndarray
    s: np.ndarray
    ds: np.ndarray
    dt: np.ndarray
    tangent: np.ndarray
    curvature: np.ndarray
    pressure: np.ndarray
    angle: np.ndarray
    tilt: np.ndarray
    timing_source: str
    pressure_source: str

    def __post_init__(self):
        """Freeze the arrays so a replay cannot change a cached motion plan."""
        for value in vars(self).values():
            if isinstance(value, np.ndarray):
                value.setflags(write=False)

    @property
    def speed(self):
        """Return tip speed in pixels per second for each interval."""
        return self.ds / np.maximum(self.dt, 1e-10)


def _source(values):
    """Report whether the pen supplied every sample, some samples or none."""
    valid = np.isfinite(values)
    if valid.all():
        return "supplied"
    return "partial" if valid.any() else "estimated"


def _interpolate(values, axis, target, fallback, angular=False):
    """Interpolate known samples at target positions, unwrapping angles before blending."""
    good = np.isfinite(values)
    if not good.any():
        return np.broadcast_to(fallback, target.shape)
    known = values[good]
    if angular:
        known = np.unwrap(known)
    return np.interp(target, axis[good], known)


def _pace(ds, turn, speed, h):
    """Return travel times in seconds, slowing the tip on either side of a turn."""
    goal = np.clip(speed / (1 + 1.5 * np.abs(turn)), speed * 0.18, speed)
    # The forward pass limits acceleration. The reverse pass leaves room to brake.
    limit = np.r_[goal[0], np.minimum(goal[:-1], goal[1:]), goal[-1]] ** 2
    limit[[0, -1]] = (speed * 0.34) ** 2
    acceleration_budget = np.r_[0.0, np.cumsum(ds)] * (speed**2 * 4.0 / h)
    forward = np.minimum.accumulate(limit - acceleration_budget) + acceleration_budget
    backward = np.minimum.accumulate((forward + acceleration_budget)[::-1])[::-1]
    velocity = np.sqrt(np.maximum(backward - acceleration_budget, 1e-8))
    return 2 * ds / (velocity[1:] + velocity[:-1])


@lru_cache(maxsize=192)
def plan(event, pace=8.0, seed=42, bias=0.17):
    """Return the tip motion and pressure at the midpoint of each interval.

    Use the supplied times when available. Otherwise estimate speed from
    pace and curvature, keeping timed pauses even when the tip stays still.
    The seed and downstroke bias shape the estimated pressure.
    """
    raw = np.array(
        [(p.x, p.y, p.time_s, p.pressure, p.azimuth_rad, p.tilt_rad) for p in event.samples], float
    )
    clock, load = _source(raw[:, 2]), _source(raw[:, 3])
    delta = np.diff(raw[:, :2], axis=0)
    lengths = np.hypot(*delta.T)
    held = (lengths == 0) & (np.diff(raw[:, 2]) > 0)
    keep = np.r_[True, (lengths > 1e-9) | held]
    raw = raw[keep]
    if len(raw) == 1:
        dt = 0.065 if event.tap_duration_s is None else event.tap_duration_s
        p = raw[0]
        return Motion(
            raw[:, :2],
            np.zeros(1),
            np.zeros(1),
            np.array([dt]),
            np.array([[1.0, 0.0]]),
            np.zeros(1),
            np.array([0.55 if np.isnan(p[3]) else p[3]]),
            p[4:5],
            p[5:6],
            clock,
            load,
        )
    delta = np.diff(raw[:, :2], axis=0)
    lengths = np.hypot(*delta.T)
    total = lengths.sum()
    if total > 250000:
        raise ValueError("Contact exceeds 250000 px. Split the path at a lift.")
    axis = np.r_[0.0, np.cumsum(np.where(lengths > 0, lengths, 1.0))]
    # Preserve corners, reversals and clock anchors. Collinear input subdivisions
    # must never become paint stamps or change the load history.
    direction = delta / np.maximum(lengths[:, None], 1e-10)
    corners = (direction[1:] * direction[:-1]).sum(axis=1) < 0.99999
    timed = np.flatnonzero(np.isfinite(raw[:, 2]))
    if len(timed) > 1:
        # Preserve the endpoints of measured spans, even on straight paths.
        for j in (timed[0], timed[-1]):
            if 0 < j < len(raw) - 1:
                corners[j - 1] = True
    cuts = np.r_[0.0, axis[1:-1][corners], axis[-1]]
    count = np.maximum(1, np.ceil(np.diff(cuts) / 0.47 - 1e-8).astype(int))
    idx = np.repeat(np.arange(len(count)), count)
    offsets = np.arange(len(idx)) - (np.cumsum(count) - count)[idx]
    nodes = np.r_[cuts[idx] + offsets * np.diff(cuts)[idx] / count[idx], axis[-1]]
    # Collapse auxiliary subdivisions of stationary intervals.
    stationary = np.flatnonzero(lengths == 0)
    for k in stationary:
        nodes = nodes[(nodes <= axis[k]) | (nodes >= axis[k + 1])]
    mid = (nodes[1:] + nodes[:-1]) / 2
    vertices = np.column_stack([np.interp(nodes, axis, col) for col in raw[:, :2].T])
    xy = (vertices[1:] + vertices[:-1]) * 0.5
    dv = np.diff(vertices, axis=0)
    ds = np.hypot(*dv.T)
    s = np.cumsum(ds) - 0.5 * ds
    tangents = dv / np.maximum(ds[:, None], 1e-10)
    window = max(0.5, event.x_height * 0.085)

    def tangent_at(x):
        """Interpolate the stroke direction at each distance along the path."""
        return np.stack([np.interp(x, s, col) for col in tangents.T])

    before, after = tangent_at(s - window), tangent_at(s + window)
    turn = np.arctan2(before[0] * after[1] - before[1] * after[0], (before * after).sum(axis=0))
    dt = _pace(ds, turn, pace * event.x_height, event.x_height)
    supplied = np.isfinite(raw[:, 2])
    if supplied.sum() > 1:
        anchors = axis[supplied]
        ticks = np.interp(nodes, anchors, raw[supplied, 2])
        dt = np.where((mid >= anchors[0]) & (mid <= anchors[-1]), np.diff(ticks), dt)
    if not total and not dt.sum():
        dt[0] = 0.065 if event.tap_duration_s is None else event.tap_duration_s
    taper = np.minimum(s, total - s) / max(0.01, min(window * 1.6, total * 0.31))
    estimated = (
        0.55
        + bias * tangents[:, 1]
        + 0.04 * np.sin(s / (window * 4) + phase(seed, event.page_id, event.event_id))
    )
    # A quick dot lands with pressure already on the nib. Long entry and exit
    # tapers would thin out the entire mark on a flexible brush.
    release = {"dot": 0.12, "crossbar": 0.36}.get(event.role, 0.78)
    estimated *= 1 - release * np.exp(-taper) * min(1.0, total / (window * 2.0))
    pressure = _interpolate(raw[:, 3], axis, mid, estimated).clip(0, 1)
    tilt = _interpolate(raw[:, 5], axis, mid, np.nan)
    angles = np.where(raw[:, 5] < 0.02, np.nan, raw[:, 4])
    angle = _interpolate(angles, axis, mid, np.nan, True)
    return Motion(xy, s, ds, dt, tangents, turn / (2 * window), pressure, angle, tilt, clock, load)
