"""Local astronomical tide for the game's 365-day year, beginning on 1 March.

Seasonal mean extrema (m above chart datum) are from Figueira da Foz's 2026 port
tables. The Instituto Hidrografico reference spring/neap ranges are 2.87/1.26 m.
The phase is the port's: spring high water falls at 02:31 and 14:56 GMT, as nine tidal
constituents fitted to the modelled sea level off the port for 2025 give
(experiments/tide_phase_check.py), and the yard's clock keeps Portuguese summer time.
The spring tides fall on game day 1, an epoch rather than a civil date.
"""

import math
from bisect import bisect_right
from functools import lru_cache

from yard_sim.catalogs.scheduling import CRANE_SHIFT_START

# Midpoints of spring, summer, autumn and winter, counted from the game's 1 March.
SEASONAL_TIDE = ((46.0, 0.89, 3.03), (138.0, 0.92, 3.00), (229.5, 0.89, 3.03), (320.0, 0.91, 3.01))
_SEASON_CENTRES = tuple(row[0] for row in SEASONAL_TIDE)
HALF_TIDE_HOURS = 12.4206 / 2.0
SPRING_NEAP_DAYS = 14.7653
# Reference peak vertical speed during a 2.87 m spring tidal range.
SPRING_PEAK_RATE = 2.87 * math.pi / (2.0 * HALF_TIDE_HOURS)
# Hour (GMT) of the first high water of day 1, a spring tide.
_FIRST_HIGH = 2.52
# Game days (1 March = day 1) on which the yard's clock keeps summer time, GMT + 1: from the last
# Sunday of March to the day before the last Sunday of October, as in 2025. None keeps GMT all year.
SUMMER_TIME_DAYS = (30, 239)
UNDER_KEEL_MARGIN = 0.25
# Game berth capacities are design drafts. Express the channel bed relative to
# chart datum before adding the predicted water height once.
DESIGN_TIDE_ALLOWANCE = 1.10


@lru_cache(maxsize=2048)
def _extreme_height(index):
    time = _FIRST_HIGH + index * HALF_TIDE_HOURS
    date = (time / 24.0) % 365.0
    following = bisect_right(_SEASON_CENTRES, date) % 4
    first, second = SEASONAL_TIDE[following - 1], SEASONAL_TIDE[following]
    fraction = ((date - first[0]) % 365.0) / ((second[0] - first[0]) % 365.0)
    low = first[1] + fraction * (second[1] - first[1])
    high = first[2] + fraction * (second[2] - first[2])
    lunar_phase = math.tau * time / (24.0 * SPRING_NEAP_DAYS)
    # First harmonic gives the spring/neap contrast. A small second harmonic
    # aligns the range at its endpoints while retaining the seasonal mean.
    span = high - low + 0.805 * math.cos(lunar_phase) - 0.055 * math.cos(2.0 * lunar_phase)
    middle = (high + low) * 0.5
    return middle + (0.5 if index % 2 == 0 else -0.5) * span


@lru_cache(maxsize=1)
def lowest_tide():
    """The lowest water of ten model years, in metres above chart datum: a spring low water."""
    return min(_extreme_height(index) for index in range(round(3650 * 24 / HALF_TIDE_HOURS)))


def clock_offset(day):
    """Hours by which the yard's clock runs ahead of GMT on a day: 1 in summer time, otherwise 0."""
    if SUMMER_TIME_DAYS is None:
        return 0.0
    first, last = SUMMER_TIME_DAYS
    return 1.0 if first <= (day - 1) % 365 + 1 <= last else 0.0


def _position(day, hour):
    position = ((day - 1) * 24.0 + hour - clock_offset(day) - _FIRST_HIGH) / HALF_TIDE_HOURS
    nearest = round(position)
    return nearest if abs(position - nearest) < 1e-10 else position


def _height_at_phase(start, span, phase):
    return start + 0.5 * (1.0 - math.cos(math.pi * phase)) * span


@lru_cache(maxsize=4096)
def tide_height(day, hour):
    """The height of the tide in metres on a day at an hour."""
    position = _position(day, hour)
    index = math.floor(position)
    start = _extreme_height(index)
    return _height_at_phase(start, _extreme_height(index + 1) - start, position - index)


def tide_status(day, hour=CRANE_SHIFT_START):
    """The tide at an hour of a day: height, rate, whether it rises, and the day and hour of the next turn."""
    position = _position(day, hour)
    previous = math.floor(position)
    phase = position - previous
    start = _extreme_height(previous)
    following = previous + 1
    span = _extreme_height(following) - start
    rate = span * math.pi / (2.0 * HALF_TIDE_HOURS) * math.sin(math.pi * phase)
    # The turn may fall on the next day, whose clock can differ from today's at the change of summer time.
    turn_day = int((_FIRST_HIGH + following * HALF_TIDE_HOURS) // 24.0) + 1
    next_date, next_hour = divmod(_FIRST_HIGH + following * HALF_TIDE_HOURS + clock_offset(turn_day), 24.0)
    rising = following % 2 == 0
    return dict(
        height=_height_at_phase(start, span, phase),
        rate_m_per_hour=rate,
        rising=rising,
        next_high=rising,
        next_hour=next_hour,
        next_day=int(next_date) + 1,
        hour=hour,
    )
