"""Seasonal weather for Figueira da Foz, drawn from complete historical days."""

import csv
import gzip
import random
from collections import Counter
from functools import lru_cache
from typing import NamedTuple

from yard_sim.resources import _read_catalog, _read_media

SKY_TYPES = ('clear', 'partly_cloudy', 'overcast', 'light_rain', 'heavy_rain')
MONTH_SEASON = (
    'winter',
    'winter',
    'spring',
    'spring',
    'spring',
    'summer',
    'summer',
    'summer',
    'autumn',
    'autumn',
    'autumn',
    'winter',
)
# Barra do Mondego 1954–1980, seasonal frequency of days with any fog.
FOG_PROBABILITY = {'winter': 0.107, 'spring': 0.074, 'summer': 0.137, 'autumn': 0.132}
PORT_SNOW_TYPES = ('moderate_snow', 'very_heavy_snow')
# Daily maximum gust (km/h) from which a day counts as strong wind, and as a storm.
WIND_GUST_LIMITS_KMH = (50.0, 75.0)
# How a run of days is drawn from the record. "independent" draws each day on its own from the days
# of its season. "historical_years" replays one complete year of the record in each model year, so
# that storms and calm spells last as long as they did in the reanalysis.
WEATHER_SEQUENCES = ('independent', 'historical_years')
# The model year: spring, summer, autumn and winter of 92, 92, 91 and 90 days, from 1 March.
_MODEL_YEAR_MONTHS = (
    (3, 31),
    (4, 30),
    (5, 31),
    (6, 30),
    (7, 31),
    (8, 31),
    (9, 30),
    (10, 31),
    (11, 30),
    (12, 31),
    (1, 31),
    (2, 28),
)
_MODEL_YEAR_DAYS = sum(days for _, days in _MODEL_YEAR_MONTHS)


@lru_cache(maxsize=1)
def _snow_profile():
    """Unconditional daily probabilities for the port's two optional snow classes."""
    profile = _read_catalog('snow_profile.json')
    if not isinstance(profile, dict) or set(profile) != set(MONTH_SEASON):
        raise ValueError('snow_profile.json must contain winter, spring, summer and autumn.')
    for season, rates in profile.items():
        if not isinstance(rates, dict) or set(rates) != set(PORT_SNOW_TYPES):
            raise ValueError(f'snow_profile.json: {season} requires moderate_snow and very_heavy_snow.')
        if any(type(p) not in (int, float) or not 0 <= p <= 1 for p in rates.values()) or sum(rates.values()) > 1:
            raise ValueError(f'snow_profile.json: {season} probabilities must be in [0, 1] and sum to at most 1.')
    return profile


class ClimateDay(NamedTuple):
    """The weather of one game day, drawn from a historical day of the same season."""

    sky: str
    temperature_c: float  # daily maximum
    gust_kmh: float  # daily maximum gust
    wind: str
    fog: bool
    snow_kind: str  # empty, historical trace ("snow"), or a configured port snow class
    weather: str  # operating conditions for the current shift
    date: str = ''  # the record's date (YYYY-MM-DD) this day was drawn from, if any

    @property
    def snow(self):
        """Whether snow falls on the day."""
        return bool(self.snow_kind)

    @property
    def hot(self):
        """Whether the day reaches 30 °C."""
        return self.temperature_c >= 30.0

    def fog_at(self, hour):
        """Historical frequency determines fog days; the morning interval is a game rule."""
        return self.fog and (self.weather == 'fog' or 8.0 <= hour < 10.0)


def _sky(rain_mm, cloud_percent):
    if rain_mm >= 20.0:
        return 'heavy_rain'
    if rain_mm >= 1.0:
        return 'light_rain'
    if cloud_percent <= 20.0:
        return 'clear'
    return 'overcast' if cloud_percent >= 80.0 else 'partly_cloudy'


def _wind_class(gust_kmh, limits):
    strong, storm = limits
    return 'storm' if gust_kmh >= storm else 'strong_winds' if gust_kmh >= strong else ''


def with_wind_limits(sample, limits):
    """The same day with its wind classed by other gust limits than the game's, for sensitivity studies."""
    wind = _wind_class(sample.gust_kmh, limits)
    if wind == sample.wind:
        return sample
    return sample._replace(wind=wind, weather=wind or sample.snow_kind or sample.sky)


def _record_text(record):
    """The daily weather record: the game's own (None) or a CSV file in the same format."""
    if record is None:
        return _read_media('settings/figueira_weather.csv')
    with open(record, encoding='utf-8-sig') as f:
        return f.read()


@lru_cache(maxsize=4)
def _historical_records(record=None):
    """Keep rain, cloud, gusts, snow and temperature from the same CERRA grid day, in date order.

    `record` names another site's daily record in the format of settings/figueira_weather.csv, for
    experiments that move the yard; None is Figueira da Foz. Fog and port snow stay Figueira's.
    """
    records = []
    for row in csv.DictReader(_record_text(record).splitlines()):
        sky = _sky(float(row['rain_mm']), float(row['mean_cloud_pct']))
        gust = float(row['gust_kmh'])
        wind = _wind_class(gust, WIND_GUST_LIMITS_KMH)
        snow = 'snow' if float(row['snow_cm']) > 0.0 else ''
        weather = wind or snow or sky
        records.append(
            (row['date'], ClimateDay(sky, float(row['max_temp_c']), gust, wind, False, snow, weather, row['date']))
        )
    return tuple(records)


@lru_cache(maxsize=4)
def _historical_days(record=None):
    """The record's days by season, for a weather sequence of independent days."""
    by_season = {season: [] for season in FOG_PROBABILITY}
    for date, sample in _historical_records(record):
        by_season[MONTH_SEASON[int(date[5:7]) - 1]].append(sample)
    return by_season


@lru_cache(maxsize=4)
def _historical_years(record=None):
    """The record's complete years from 1 March to 28 February, each as 365 consecutive days.

    The model year starts with spring, so a historical year read from 1 March falls into the model's
    four seasons day for day. A 29 February is left out, and so is a year with a missing day.
    """
    records = dict(_historical_records(record))
    years = []
    for year in sorted({int(date[:4]) for date in records}):
        dates = [
            f'{year + (month < 3)}-{month:02d}-{day:02d}'
            for month, days in _MODEL_YEAR_MONTHS
            for day in range(1, days + 1)
        ]
        if all(date in records for date in dates):
            years.append(tuple(records[date] for date in dates))
    return tuple(years)


@lru_cache(maxsize=1)
def wave_record_heights(path):
    """Daily offshore wave heights by date from a CSV with the columns date, hs_max_m and period_max_s.

    An experiment can take each day's offshore sea state from such a wave hindcast, on the same date
    as the weather day drawn from the record (experiments' wave_record option)."""
    return _wave_record(path)


@lru_cache(maxsize=2)
def _wave_record(path):
    with open(path, encoding='utf-8-sig') as f:
        return {row['date']: (float(row['hs_max_m']), float(row['period_max_s'])) for row in csv.DictReader(f)}


def wave_record_hours(path):
    """Hourly offshore significant wave heights by date: for each date, the 24 heights (m) of its GMT hours.

    Read from a CSV, plain or gzip-compressed, with the columns time_gmt (YYYY-MM-DDTHH:MM) and hs_m, such as
    the ERA5-Ocean hours behind the daily record (experiments' wave_record_hourly option). A date missing any
    of its 24 hours is left out."""
    return _wave_record_hours(path)


@lru_cache(maxsize=1)
def _wave_record_hours(path):
    opener = gzip.open if str(path).endswith('.gz') else open
    hours = {}
    with opener(path, 'rt', encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            stamp = row['time_gmt']
            hours.setdefault(stamp[:10], {})[int(stamp[11:13])] = float(row['hs_m'])
    return {date: tuple(by_hour[h] for h in range(24)) for date, by_hour in hours.items() if len(by_hour) == 24}


@lru_cache(maxsize=1)
def climate_counts():
    """Seasonal counts, adjusted for configured snow when preparing the guide."""
    counts = {}
    for season, samples in _historical_days().items():
        hits = Counter(sample.sky for sample in samples)
        hits.update(sample.wind for sample in samples if sample.wind)
        hits['hot'] = sum(sample.hot for sample in samples)
        hits['snow'] = sum(sample.snow for sample in samples)
        hits['days'] = len(samples)
        port_snow = sum(_snow_profile()[season].values())
        if port_snow:
            hits['overcast'] += (hits['clear'] + hits['partly_cloudy']) * port_snow
            for key in ('clear', 'partly_cloudy', 'hot', 'snow'):
                hits[key] *= 1.0 - port_snow
        counts[season] = hits
    return counts


def snow_probability(season, key):
    """The share of a season's days with snow, or with the given kind of snowfall."""
    if key == 'snow':
        hits = climate_counts()[season]
        return hits['snow'] / hits['days']
    return _snow_profile()[season][key]


def _port_snow_day(sample, kind):
    # Optional snow occurs under cloud. Keep the sampled day's rain band, if any.
    sky = 'overcast' if sample.sky in ('clear', 'partly_cloudy') else sample.sky
    return sample._replace(
        sky=sky, temperature_c=min(sample.temperature_c, 2.0), snow_kind=kind, weather=sample.wind or kind
    )


@lru_cache(maxsize=1024)
def coastal_day(seed, day, season, storms=True, sequence='independent', record=None):
    """Draw the weather of a campaign day for its season from the reanalysis record, seeded by the day."""
    if sequence == 'historical_years':
        year, index = divmod(day - 1, _MODEL_YEAR_DAYS)
        years = _historical_years(record)
        sample = years[random.Random(seed + year * 49979687 + 1299709).randrange(len(years))][index]
        if not storms and sample.wind == 'storm':
            sample = sample._replace(gust_kmh=74.9, wind='strong_winds', weather='strong_winds')
    else:
        rng = random.Random(seed + day * 75001921 + 173)
        pool = _historical_days(record)[season]
        sample = rng.choice(pool)
        while not storms and sample.wind == 'storm':
            sample = rng.choice(pool)
    # Fog comes from the port station, whose observations are a separate period.
    fog = random.Random(seed + day * 9900997 + 52127).random() < FOG_PROBABILITY[season]
    rates = _snow_profile()[season]
    total = sum(rates.values())
    if total:
        draw = random.Random(seed + day * 15485863 + 179424673).random()
        if draw < total:
            kind = 'moderate_snow' if draw < rates['moderate_snow'] else 'very_heavy_snow'
            sample = _port_snow_day(sample, kind)
    return sample._replace(fog=fog)


def reported_climate(sample, reported):
    """Represent a scripted, saved or forecast condition without disclosing a missed storm."""
    wind = reported if reported in ('strong_winds', 'storm') else ''
    low, high = {'storm': (75.0, 180.0), 'strong_winds': (50.0, 74.9)}.get(wind, (0.0, 49.9))
    sky = reported if reported in SKY_TYPES else sample.sky
    if reported == 'fog':
        sky = 'overcast'
    if reported == 'snow':
        sky = 'light_rain'
    temperature = min(sample.temperature_c, 8.5) if reported == 'snow' else sample.temperature_c
    record = ClimateDay(
        sky,
        temperature,
        min(high, max(low, sample.gust_kmh)),
        wind,
        reported == 'fog',
        'snow' if reported == 'snow' else '',
        reported,
        sample.date,
    )
    return _port_snow_day(record, reported) if reported in PORT_SNOW_TYPES else record
