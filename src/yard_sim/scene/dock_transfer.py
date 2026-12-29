"""Sample vessel poses and basin states on the dry-dock animation clock."""

from typing import NamedTuple

from yard_sim.scene.motion_math import ease_motion


class _GateCycle(NamedTuple):
    """Seconds on the animation clock for equalization, passage and drainage."""

    filled_at: float
    open_start: float
    open_end: float
    close_start: float
    close_end: float
    duration: float

    def at(self, elapsed):
        filled = ease_motion(elapsed, 0.0, self.filled_at)
        drained = ease_motion(elapsed, self.close_end, self.duration)
        opened = ease_motion(elapsed, self.open_start, self.open_end)
        closed = ease_motion(elapsed, self.close_start, self.close_end)
        return filled * (1.0 - drained), opened * (1.0 - closed)


FLOAT_OUT_CYCLE = _GateCycle(
    filled_at=4.0, open_start=4.8, open_end=6.5, close_start=16.2, close_end=17.9, duration=21.0
)
FLOAT_OUT_TOW_START = 7.0
# In a berth exchange, the build waits here until the refit vessel clears its berth.
FLOAT_OUT_HOLD_TIME = 17.3

REFIT_CYCLE = _GateCycle(filled_at=3.6, open_start=3.6, open_end=5.3, close_start=13.7, close_end=15.0, duration=19.0)


class DockTransferFrame(NamedTuple):
    flooding: float
    opening: float
    pose: tuple[float, float, float, float]


def basin_water_level(floor_z, sea_level, flooding):
    return floor_z + 0.035 + (sea_level - floor_z - 0.035) * flooding


def sample_float_out(elapsed, dry_position, berth_position, floor_z, sea_level):
    """Sample a new build from its blocks to the outfitting berth, in scene coordinates."""
    flooding, opening = FLOAT_OUT_CYCLE.at(elapsed)
    x, y, dry_z = dry_position
    berth_x, berth_y, afloat_z = berth_position
    channel_y = -69.0
    z = afloat_z
    if elapsed < FLOAT_OUT_TOW_START:
        level = basin_water_level(floor_z, sea_level, flooding)
        z = max(dry_z, afloat_z + level - sea_level)
    elif elapsed < 14.0:
        y += (channel_y - y) * ease_motion(elapsed, FLOAT_OUT_TOW_START, 14.0)
    elif elapsed < FLOAT_OUT_HOLD_TIME:
        x += (berth_x - x) * ease_motion(elapsed, 14.0, FLOAT_OUT_HOLD_TIME)
        y = channel_y
    else:
        x = berth_x
        y = channel_y + (berth_y - channel_y) * ease_motion(elapsed, FLOAT_OUT_HOLD_TIME, FLOAT_OUT_CYCLE.duration)
    return DockTransferFrame(flooding, opening, (x, y, z, 0.0))


def sample_refit_gate(phase, station, age, floor_z, sea_level):
    """Sample a haul to the blocks or its reverse, from the same outside-gate station."""
    wet, dock_y, dry_z = station
    x, outside_y, afloat_z, heading = wet
    elapsed = age if phase == 'dry_haul' else REFIT_CYCLE.duration - age
    flooding, opening = REFIT_CYCLE.at(elapsed)
    passage = ease_motion(elapsed, REFIT_CYCLE.open_end, REFIT_CYCLE.close_start)
    y = outside_y + (dock_y - outside_y) * passage
    z = afloat_z
    if elapsed >= REFIT_CYCLE.close_start:
        level = basin_water_level(floor_z, sea_level, flooding)
        z = max(dry_z, afloat_z + level - sea_level)
    return DockTransferFrame(flooding, opening, (x, y, z, heading))
