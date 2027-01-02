"""Model nib flex, pencil wear and the ink delivered during a stroke."""

import math
from dataclasses import dataclass

import numpy as np

from .motion import phase


def projected_width(a, b, theta, direction, shape="ellipse", radius=0.0):
    """Return the width swept perpendicular to the direction of travel."""
    u = np.abs(np.sin(direction - theta))
    v = np.abs(np.cos(direction - theta))
    if shape == "chisel":
        r = radius * np.minimum(a, b)
        return 2 * ((a - r) * u + (b - r) * v + r)
    return 2 * np.hypot(a * u, b * v)


@dataclass
class Reservoir:
    """Ink supply with a limited capacity and a refill rate per second."""

    supply: float = 1.0
    capacity: float = 1.0
    refill: float = 0.0
    discarded: float = 0.0

    def advance(self, ds, dt, contact=1.0, flow=1.0, distance_rate=0.005, dwell_rate=0.1):
        """Refill over dt seconds, then return the amount delivered to the paper."""
        available = self.supply + self.refill * dt
        self.discarded += max(0.0, available - self.capacity)
        available = min(self.capacity, available)
        amount = min(available, contact * flow * (distance_rate * ds + dwell_rate * dt))
        self.supply = available - amount
        return amount


@dataclass
class Track:
    """Nib geometry and ink at each movement interval.

    The tip has half-widths a and b in pixels. Load is the pressure after
    the nib flexes. Amount is the deposit left after accounting for supply.
    """

    motion: object
    xy: np.ndarray
    a: np.ndarray
    b: np.ndarray
    angle: np.ndarray
    load: np.ndarray
    amount: np.ndarray
    supply: np.ndarray
    width: np.ndarray
    defect: np.ndarray


def relax(q, target, dt, ms):
    """Return the response after dt seconds for a time constant in milliseconds."""
    return target if not ms else q + (target - q) * (-math.expm1(-1000 * dt / ms))


def _contact_length(motion, profile, base_width, x_height, length):
    """Convert motion and time at rest to the stroke length used for ink demand."""
    if length < 1e-8:
        duration = motion.dt.sum()
        return base_width * (1 - np.exp(-duration / 0.035)) * motion.dt / max(duration, 1e-12)

    # A stationary nib leaves a blot that gradually stops growing.
    hold = np.where(motion.ds < 1e-10, motion.dt, 0.0)
    held_before = np.cumsum(hold) - hold
    contact_time = np.where(
        hold > 0, 0.09 * np.exp(-held_before / 0.09) * (-np.expm1(-hold / 0.09)), motion.dt
    )
    path = motion.ds * (1 - profile.dwell_gain) + contact_time * (x_height * 8 * profile.dwell_gain)
    if profile.model == "pencil":
        path = motion.ds.copy()
    # Each end cap leaves a little ink, even on a single-interval stroke.
    cap = min(0.35 * base_width, length * 0.24)
    path[0] += cap
    path[-1] += cap
    return path


class Instrument:
    """Retain nib flex, ink supply and pencil wear between contacts on one page."""

    def __init__(self, settings):
        """Start with a full reservoir, a sharp point and a relaxed nib."""
        self.settings = settings
        p = settings.profile
        self.tank = Reservoir(p.capacity, p.capacity, p.refill_per_s)
        self.distance = self.wear = self.bx = self.by = 0.0
        self.q = 0.55
        self.idle = 0.0

    def sharpen(self):
        """Restore the pencil's initial point without changing its pressure settings."""
        self.wear = 0.0

    def lift(self, duration):
        """Refill the nib and relax its bend during a pause of duration seconds."""
        self.tank.advance(0, duration, 0)
        self.idle += duration
        decay = math.exp(-duration / 0.035)
        self.bx *= decay
        self.by *= decay
        self.q *= decay

    def _nib_response(self, motion, pressure, base_width):
        """Return the load and tip position after allowing flexible nibs to bend."""
        profile = self.settings.profile
        load = pressure.copy()
        centre = motion.xy.copy()
        if profile.model in ("brush", "fountain"):
            if self.idle >= 0.03 or self.distance == 0:
                self.q = float(load[0])
            for i, (target, dt, dx, dy) in enumerate(
                zip(load.tolist(), motion.dt.tolist(), *motion.tangent.T.tolist())
            ):
                delay = profile.attack_ms if target > self.q else profile.release_ms
                self.q = relax(self.q, target, dt, delay)
                load[i] = self.q
                if profile.model == "brush":
                    self.bx = relax(self.bx, dx, dt, 32)
                    self.by = relax(self.by, dy, dt, 32)
                    shift = base_width * profile.bend * self.q * 0.36
                    centre[i, 0] -= self.bx * shift
                    centre[i, 1] -= self.by * shift
        return load, centre

    def _tip_marks(self, event, motion, base_width, load, travel, seed, tap):
        """Return stroke width, ink density and gaps caused by tip wear."""
        profile = self.settings.profile
        model = profile.model
        width = np.full(len(load), base_width)
        density = np.ones(len(load))
        defect = np.zeros(len(load))
        if model == "ballpoint":
            width *= 0.89 + 0.2 * load
            density *= (0.17 + 0.72 * load) * (0.96 + 0.04 * np.cos(travel / 4 + seed))
            density *= 1 - 0.28 * min(1.0, self.idle / 4) * np.exp(-motion.s / (base_width * 2))
            if not tap and event.role not in ("dot", "crossbar"):
                defect = profile.worn * np.maximum(0, np.cos(travel / 17 + seed) - 0.78) / 0.22
        elif model == "gel":
            width *= 0.95 + 0.091 * load
            density *= 1.05 + 0.19 * load
        elif model == "fountain":
            width *= 1 + 1.35 * profile.flex * (load - 0.55)
            density *= (
                0.65 + 0.35 * load + 0.085 * np.minimum(1, abs(motion.curvature) * base_width)
            )
        elif model == "pencil":
            tilt = np.where(np.isnan(motion.tilt), math.radians(profile.tilt_deg), motion.tilt)
            width *= (
                1
                + 0.38 * (np.sin(tilt) - 0.423)
                + 0.26 * (0.8 - profile.sharpness)
                + 0.22 * (load - 0.55)
                + self.wear
            )
            density *= {"HB": 0.82, "2B": 1.16, "2H": 0.53}[profile.hardness] * (0.15 + 1.4 * load)
            self.wear = min(0.21, self.wear + float(np.dot(load, motion.ds)) * 1.6e-5)
        elif model == "marker":
            width *= 0.96 + 0.073 * load
            density *= 0.47 + 0.12 * load
        else:
            # Only the tips of the bristles touch on a light upstroke.
            width *= np.clip(1 + 2.6 * (load - 0.55), 0.30, 2.25)
            density *= 0.61 + 0.67 * load
        return width, density, defect

    def _deliver(self, demand, motion, base_width, defect):
        """Limit the deposit to available ink and account for dry brush strands."""
        profile = self.settings.profile
        model = profile.model
        supply = np.ones(len(demand))
        if model != "pencil":
            unit = 0.006 / max(1.0, base_width)
            for i, (need, dt) in enumerate(zip(demand.tolist(), motion.dt.tolist())):
                demand[i] = self.tank.advance(need, dt, 1.0, 1.0, unit, 0.0) / unit
                supply[i] = self.tank.supply / profile.capacity
            if model == "brush":
                defect = profile.dry_strands * np.maximum(0.0, 1 - supply * 4)
            if model == "fountain" and profile.flex > 0.8:
                defect = np.maximum(0.0, 1 - supply * 5)
        return demand, supply, defect

    def trace(self, event, m):
        """Advance the pen along a planned motion and return its contact track."""
        profile = self.settings.profile
        base_width = event.base_width_px * self.settings.scale
        pressure = (m.pressure * profile.pressure_gain).clip(0, 1)
        length = m.ds.sum()
        load, centre = self._nib_response(m, pressure, base_width)
        travel = self.distance + m.s
        seed = phase(self.settings.pen_seed, event.page_id, profile.model)
        width, density, defect = self._tip_marks(
            event, m, base_width, load, travel, seed, length < 1e-8
        )

        angle = np.where(np.isnan(m.angle), math.radians(profile.angle_deg), m.angle)
        aspect = 1 if profile.shape == "disc" else profile.aspect_ratio
        a = 0.5 * width * math.sqrt(aspect)
        b = 0.5 * width / math.sqrt(aspect)
        direction = np.arctan2(*m.tangent.T[::-1])
        projected = projected_width(a, b, angle, direction, profile.shape, profile.radius)

        path = _contact_length(m, profile, base_width, event.x_height, length)
        density *= np.minimum(1, pressure / 0.09)
        if profile.model != "ballpoint":
            density *= 1 + 0.014 * np.cos(travel / 12 + seed)
        demand = path * density * projected * event.opacity * profile.flow
        amount, supply, defect = self._deliver(demand, m, base_width, defect)
        self.idle = 0.0
        self.distance += length
        return Track(m, centre, a, b, angle, load, amount, supply, projected, defect)
