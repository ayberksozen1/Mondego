"""Solar lighting cues for one local day on the harbor clock."""

import math
from functools import lru_cache
from typing import NamedTuple


def day_phase(hour):
    """The name of the part of the day at an hour: Night, Dawn, Morning, Noon, Afternoon or Evening."""
    hour %= 24
    for boundary, phase in (
        (5, 'Night'),
        (7, 'Dawn'),
        (11, 'Morning'),
        (14, 'Noon'),
        (17, 'Afternoon'),
        (21, 'Evening'),
    ):
        if hour < boundary:
            return phase
    return 'Night'


def _smooth(value):
    value = max(0.0, min(1.0, value))
    return value * value * (3.0 - 2.0 * value)


class Sunlight(NamedTuple):
    """Daylight, twilight and the sun position at one moment of the harbor clock."""

    daylight: float
    twilight: float
    elevation: float
    heading: float

    def tint(self, color, night, twilight):
        """Shade a colour for this moment: dimmed at night and warmed at twilight."""
        return tuple(
            channel * (dim + (1.0 - dim) * self.daylight + warm * self.twilight)
            for channel, dim, warm in zip(color, night, twilight)
        )


@lru_cache(maxsize=1440)
def solar_light(minute):
    """Interpolate the sun, warm horizon and night fill on a repeating 24-hour dial."""
    hour = (minute % 1440) / 60.0
    arc = math.cos((hour - 12.0) * math.pi / 12.0)
    daylight = _smooth((arc + 0.24) / 1.04)
    twilight = 1.0 - _smooth(abs(arc - 0.10) / 0.55)
    return Sunlight(daylight, twilight, max(0.0, arc), -32.0 + 15.0 * (hour - 12.0))
