"""Outbound harbor pilotage for large new builds and completed refits."""

from math import atan2, degrees
from typing import NamedTuple

from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.scene import harbor_escort
from yard_sim.scene.motion_math import ease_motion

MAKE_FAST = 2.15
UNDER_WAY = 2.8
CAST_OFF = 15.8
TOW_DURATION = 21.5
_RUN_UP = 3.2


def requires_departure_tug(kind):
    return BOAT_TYPES[kind]['length'] >= 24.0


class DepartureTowFrame(NamedTuple):
    ship: tuple[float, float, float, float]
    tug: tuple[float, float, float, bool]
    connected: bool
    tow_extension: float
    tug_wash: float
    ship_wash: float


def sample_departure_tow(origin, length, mouth_y, age):
    """Sample both vessels on one clock, with a continuous speed at release."""
    x, y, z = origin[:3]
    age = min(max(0.0, age), TOW_DURATION)
    # The stern clears its berth before the escort lets go at the harbor mouth.
    distance = max(y - mouth_y, length * 0.52 + 16.0)
    speed = distance / (CAST_OFF - UNDER_WAY - _RUN_UP * 0.5)
    elapsed = max(0.0, age - UNDER_WAY)
    accel = min(elapsed, _RUN_UP)
    travel = speed * (accel * accel / (2.0 * _RUN_UP) + elapsed - accel)
    free = max(0.0, age - CAST_OFF)
    # Once released the ship takes over smoothly with its own propellers.
    ship_y = y - travel - 0.075 * free**2
    # Back the tug's stern toward the bow, then take up the working length of line.
    close = ease_motion(age, 0.0, MAKE_FAST)
    strain = ease_motion(age, MAKE_FAST, UNDER_WAY + 1.0)
    hull_gap = 4.5 + 7.4 * (1.0 - close) + 3.6 * strain
    lead = length * 0.5 + harbor_escort.STERN_REACH + hull_gap
    side = -1.0 if x < 0.0 else 1.0
    # Sheer off into open water. The tug has an independent track on release;
    # taper its speed while the delivery continues straight down its assigned lane.
    peel_time = 4.0
    side_step = 2.8
    u = min(free / peel_time, 1.0)
    # Berth centerlines are only 13 m apart. Complete the turn inside this lane
    # even when an adjacent ferry releases its escort on a different clock.
    offset = side * side_step * u * u * (3.0 - 2.0 * u)
    lateral_speed = side * 6.0 * side_step * u * (1.0 - u) / peel_time
    coast_speed = speed - 0.12 * free
    coast = (speed - 0.06 * free) * free
    tug_y = (y - distance - coast if free else y - travel) - lead
    heading = degrees(atan2(lateral_speed, coast_speed))
    approach_wash = 0.28 * 4.0 * close * (1.0 - close)
    tow_wash = 0.75 * ease_motion(age, MAKE_FAST, UNDER_WAY + 2.0)
    tug_wash = max(approach_wash, tow_wash * (1.0 - 0.52 * ease_motion(free, 0.0, 4.4)))
    ship_wash = 0.92 * ease_motion(free, 0.0, 2.4)
    extension = ease_motion(age, MAKE_FAST - 0.60, MAKE_FAST) * (1.0 - ease_motion(age, CAST_OFF, CAST_OFF + 0.60))
    return DepartureTowFrame(
        (x, ship_y, z, 0.0),
        (x + offset, tug_y, heading, False),
        MAKE_FAST <= age < CAST_OFF,
        extension,
        tug_wash,
        ship_wash,
    )
