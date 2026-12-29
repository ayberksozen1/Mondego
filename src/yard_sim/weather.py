"""Seeded weather, forecasts, and sea conditions used by the shipyard simulation."""

import math
import random
from functools import lru_cache

from yard_sim.coastal_climate import SKY_TYPES, climate_counts, coastal_day, reported_climate

OPENING_WEATHER = 'clear'
BASE_WEATHER_FACTORS = {'clear': 1.0, 'light_rain': 0.95, 'strong_winds': 0.85}
STORM_DAILY_PROBABILITY = 0.04
STORM_FORECAST_MISS_PROBABILITY = 0.25
WEATHER_FACTORS = dict(
    BASE_WEATHER_FACTORS,
    partly_cloudy=0.995,
    heavy_rain=0.90,
    storm=0.72,
    overcast=0.98,
    fog=0.91,
    snow=0.89,
    moderate_snow=0.80,
    very_heavy_snow=0.60,
)
SEVERE_WEATHER = frozenset(('strong_winds', 'storm'))
WIND_GENERATION_INDEX = dict(
    clear=0,
    partly_cloudy=0,
    overcast=0,
    fog=0,
    light_rain=1,
    heavy_rain=1,
    snow=1,
    moderate_snow=1,
    very_heavy_snow=1,
    strong_winds=2,
)
WEATHER_AIR_DISPERSION = dict(
    clear=0.09,
    partly_cloudy=0.085,
    overcast=0.075,
    fog=0.05,
    light_rain=0.18,
    heavy_rain=0.25,
    snow=0.15,
    moderate_snow=0.15,
    very_heavy_snow=0.15,
    strong_winds=0.38,
    storm=0.46,
)
WEATHER_INCIDENT_FACTORS = dict(
    clear=1.0,
    partly_cloudy=1.01,
    overcast=1.02,
    light_rain=1.20,
    heavy_rain=1.35,
    fog=1.22,
    snow=1.38,
    moderate_snow=1.50,
    very_heavy_snow=1.80,
    strong_winds=1.55,
    storm=1.85,
)
SEASON_ENDS = (('spring', 92), ('summer', 184), ('autumn', 275), ('winter', 365))
WEATHER_YEAR_DAYS = SEASON_ENDS[-1][1]
WEATHER_STARTER_DAYS = 7
WEATHER_SEASON_CHOICES = SKY_TYPES
# CERRA sky-day counts and severe-gust incidence, followed by game swell floor/range in metres.
# Daily sampling uses the complete rows so flags retain their observed associations.
_SWELL_RANGES = {'spring': (0.28, 1.92), 'summer': (0.16, 1.70), 'autumn': (0.38, 2.60), 'winter': (0.46, 2.77)}
WEATHER_CLIMATE = {
    season: (tuple(count[key] for key in SKY_TYPES), count['storm'] / count['days'], *_SWELL_RANGES[season])
    for season, count in climate_counts().items()
}
WINTER_SNOW_DAILY_PROBABILITY = climate_counts()['winter']['snow'] / climate_counts()['winter']['days']
MARINE_WIND_WAVES = {
    'clear': (3.0, 7.0, 0.26, 2.8),
    'partly_cloudy': (3.3, 7.4, 0.30, 3.0),
    'overcast': (3.5, 7.8, 0.35, 3.4),
    'light_rain': (5.0, 9.8, 0.55, 4.1),
    'heavy_rain': (5.7, 11.0, 0.75, 4.5),
    'fog': (2.3, 4.6, 0.17, 2.6),
    'strong_winds': (11.8, 17.0, 1.36, 5.0),
    'storm': (19.2, 27.5, 2.78, 6.4),
    'snow': (3.8, 8.0, 0.43, 3.7),
    'moderate_snow': (3.8, 8.0, 0.43, 3.7),
    'very_heavy_snow': (3.8, 8.0, 0.43, 3.7),
}
HARBOUR_WAVE_WEAR = {'strong_winds': 0.8, 'storm': 2.8}
SEA_TRIAL_MAX_WAVE_HEIGHT = 2.40


@lru_cache(maxsize=512)
def season_date(day):
    """Return season, year, day of year, and the final simulation day of the season."""
    year, day_index = divmod(day - 1, WEATHER_YEAR_DAYS)
    key, last = next(row for row in SEASON_ENDS if day_index < row[1])
    return key, year + 1, day_index + 1, year * WEATHER_YEAR_DAYS + last


def _starter_weather(seed, day, storms):
    """Keep tutorial and nonseasonal experiment weather on their original seeded streams."""
    if storms:
        storm_draw = random.Random(seed + day * 12683753 + 320023).random()
        if storm_draw < STORM_DAILY_PROBABILITY:
            return 'storm'
    weather_rng = random.Random(seed + day * 75001921 + 173)
    return weather_rng.choices(tuple(BASE_WEATHER_FACTORS), weights=(75, 18, 7))[0]


@lru_cache(maxsize=1024)
def daily_climate(seed, day, *, seasonal_weather=True, storms=True, observed_weather=None):
    """Return one offline joint weather sample, including the underlying sky and hourly fog."""
    sample = coastal_day(seed, day, season_date(day)[0], storms)
    if not seasonal_weather or day <= WEATHER_STARTER_DAYS:
        return reported_climate(sample, observed_weather or _starter_weather(seed, day, storms))
    if observed_weather and observed_weather != sample.weather:
        return reported_climate(sample, observed_weather)
    return sample


def daily_weather(seed, day, *, seasonal_weather, storms):
    """Draw a reproducible day of weather and its production factor."""
    if seasonal_weather and day > WEATHER_STARTER_DAYS:
        weather = daily_climate(seed, day, storms=storms).weather
    else:
        weather = _starter_weather(seed, day, storms)
    return weather, WEATHER_FACTORS[weather]


def forecast_from_weather(seed, day, weather, factor):
    """Return the forecast a player would see for the specified day."""
    if weather == 'storm':
        prediction_draw = random.Random(seed + day * 19073851 + 797041).random()
        if prediction_draw < STORM_FORECAST_MISS_PROBABILITY:
            return 'light_rain', WEATHER_FACTORS['light_rain']
    return weather, factor


@lru_cache(maxsize=512)
def marine_wave_sample(seed, day, weather, season, seasonal, *, gust_kmh=None):
    """Return wind speed and bearing, local wave height and period, and swell bearing, height and period."""
    low, high, wave_height, wave_period = MARINE_WIND_WAVES[weather]
    wind_rng = random.Random(seed + day * 21188251 + 44021)
    wind_variation = wind_rng.random()
    wind_speed = low + (high - low) * wind_variation
    wind_wave_hs = wave_height * (0.78 + 0.49 * wind_variation)
    if gust_kmh is not None:
        # A local sustained wind cannot exceed the sampled day's maximum gust.
        bounded_wind = min(wind_speed, gust_kmh / 3.6)
        wind_wave_hs *= bounded_wind / wind_speed
        wind_speed = bounded_wind
    wind_wave_period = wave_period * (0.90 + 0.19 * wind_variation)
    wind_from = round(wind_rng.gauss(265 if season == 'summer' else 285, 33)) % 360

    # Offshore swell comes from a separate series of distant weather systems.
    # Interpolate adjacent four-day samples so it persists after local winds ease.
    block, offset = divmod(day - 1, 4)
    previous = random.Random(seed + block * 12428327 + 921723)
    following = random.Random(seed + (block + 1) * 12428327 + 921723)
    blend = offset / 4
    swell_index = previous.random() ** 1.9 * (1 - blend) + following.random() ** 1.9 * blend
    base, amplitude = WEATHER_CLIMATE[season][2:]
    if not seasonal or day <= WEATHER_STARTER_DAYS:
        base, amplitude = 0.18, 0.56
    swell_hs = base + amplitude * swell_index
    swell_period = 6.5 + 5.8 * swell_index
    swell_from = round(282 + 32 * (previous.random() * (1 - blend) + following.random() * blend)) % 360
    return (wind_speed, wind_from, wind_wave_hs, wind_wave_period, swell_from, swell_hs, swell_period)


def sea_state(height):
    """The sea state for a significant wave height in metres: calm, slight, moderate or rough."""
    if height < 0.45:
        return 'calm'
    if height < 1.10:
        return 'slight'
    return 'moderate' if height < 2.10 else 'rough'


def combined_sea(wind_height, wind_period, swell_height, swell_period):
    """Combine wind waves and swell into one significant height and an energy-weighted period."""
    wind_energy, swell_energy = wind_height**2, swell_height**2
    energy = wind_energy + swell_energy
    return math.sqrt(energy), (wind_energy * wind_period + swell_energy * swell_period) / energy


def sheltered_sea(wind_height, wind_period, swell_height, swell_period, protection):
    """Combine wind waves and swell after attenuation inside the harbor."""
    shelter = math.sqrt(1.0 - protection)
    return combined_sea(0.70 * shelter * wind_height, wind_period, 0.59 * shelter * swell_height, swell_period)


def wave_wear(weather, swell_height, protection, *, breakwaters, seasonal_weather):
    """Daily wear of the harbour structures by waves, after the protection of the breakwaters."""
    if not breakwaters:
        return 0.0
    background = max(0.0, swell_height - 0.90) * 0.48 if seasonal_weather else 0.0
    return round((HARBOUR_WAVE_WEAR.get(weather, 0.0) + background) * (1.0 - protection), 3)


def crane_weather_hold(weather, *, launch):
    """Return the weather that prevents a lift, or an empty string if it can proceed."""
    if weather == 'storm' or (launch and weather == 'strong_winds'):
        return weather
    return ''


def sea_trial_hold(weather, offshore_hs, *, seasonal_weather):
    """Why the weather holds a sea trial ('storm', 'wind', 'visibility' or 'swell'), or '' when it may sail."""
    if weather == 'storm':
        return 'storm'
    if weather == 'strong_winds':
        return 'wind'
    if weather == 'very_heavy_snow':
        return 'visibility'
    if seasonal_weather:
        if weather == 'fog':
            return 'visibility'
        if offshore_hs >= SEA_TRIAL_MAX_WAVE_HEIGHT:
            return 'swell'
    return ''
