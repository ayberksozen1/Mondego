"""Scheduling definitions used by the shipyard simulation."""

CRANE_SHIFT_START = 8


CRANE_SHIFT_HOURS = {'economy': 6, 'normal': 8, 'intensive': 10}


# Days, from today, that the launch and sea-trial window planner shows.
MARINE_PLAN_DAYS = 7


# Cranes on the yard's quay.
YARD_CRANES = 1


CRANE_REPAIR_HOURS = 2


def _planning_counters():
    return dict(
        days=0,
        crane_busy_days=0,
        crane_wait_job_days=0,
        crane_hours_available=0,
        crane_hours_used=0,
        crane_wind_wait_job_days=0,
        dock_occupied_days=0,
        dock_capacity_days=0,
        slipway_occupied_days=0,
        slipway_capacity_days=0,
    )
