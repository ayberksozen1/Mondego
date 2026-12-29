"""Season, sea-state and sea-trial weather labels, and the calendar date of a game day."""

from functools import lru_cache

from yard_sim.resources import localized_text
from yard_sim.weather import SEASON_ENDS, season_date

SEASON_LABELS = {key: localized_text(f'weather.{key}') for key, _ in SEASON_ENDS}


WEATHER_SEASONS = tuple((key, last, SEASON_LABELS[key]) for key, last in SEASON_ENDS)


SEA_STATE_LABELS = {
    'calm': localized_text('sea.calm'),
    'slight': localized_text('sea.slight'),
    'moderate': localized_text('sea.moderate'),
    'rough': localized_text('sea.rough'),
}


SEA_TRIAL_WEATHER_TEXT = {
    'storm': localized_text('sea.trial.storm'),
    'wind': localized_text('sea.trial.wind'),
    'swell': localized_text('sea.trial.swell'),
    'visibility': localized_text('sea.trial.visibility'),
}


@lru_cache(maxsize=512)
def _season_and_date(day):
    key, year, date, until = season_date(day)
    return key, SEASON_LABELS[key], year, date, until
