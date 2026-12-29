"""Verify the shipped snow climate and exercise relocation through its JSON profile."""

import json
from collections import Counter
from contextlib import contextmanager
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

SEASONS = ('winter', 'spring', 'summer', 'autumn')
INTENSITIES = ('moderate_snow', 'very_heavy_snow')


@contextmanager
def _alternate_profile(coastal, weather, directory, values):
    # Exercise the same JSON parser and odds used by the game without touching the distribution.
    path = directory / 'snow_profile.json'
    path.write_text(json.dumps(values), encoding='utf-8')
    read_catalog = coastal._read_catalog

    def read(name):
        return json.loads(path.read_text(encoding='utf-8')) if name == path.name else read_catalog(name)

    def clear():
        coastal._snow_profile.cache_clear()
        coastal.climate_counts.cache_clear()
        coastal.coastal_day.cache_clear()
        weather.daily_climate.cache_clear()

    with patch.object(coastal, '_read_catalog', read):
        clear()
        try:
            yield
        finally:
            clear()


def check(module):
    package = module.Game.__module__.split('.')[0]
    coastal = import_module(package + '.coastal_climate')
    weather = import_module(package + '.weather')
    for season in SEASONS:
        for kind in INTENSITIES:
            assert coastal.snow_probability(season, kind) == 0.0
    assert coastal.snow_probability('winter', 'snow') == 1 / 2707

    # These are recorded seeded days, including the trace of snow and fog on a summer day.
    for seed, day, sky, temp, gust, fog, snow, state in (
        (9, 45, 'light_rain', 13.5, 54.7, False, '', 'strong_winds'),
        (9, 136, 'partly_cloudy', 24.6, 28.4, True, '', 'partly_cloudy'),
        (9, 228, 'partly_cloudy', 29.9, 33.5, False, '', 'partly_cloudy'),
        (9, 321, 'clear', 17.7, 27.0, False, '', 'clear'),
        (365, 321, 'light_rain', 8.5, 38.5, False, 'snow', 'snow'),
    ):
        sample = weather.daily_climate(seed, day)
        assert (sample.sky, sample.temperature_c, sample.gust_kmh, sample.fog, sample.snow_kind, sample.weather) == (
            sky,
            temp,
            gust,
            fog,
            snow,
            state,
        )
        assert bool(sample.snow) == bool(snow)

    # A save stores the day's weather by name; plain "snow" is the trace, the lightest kind.
    saved = json.loads((Path(__file__).parent / 'saves' / 'drydock.json').read_text(encoding='utf-8'))
    saved.update(weather='snow', weather_factor=0.89)
    assert module.Game.from_dict(saved).climate_on().snow_kind == 'snow'

    profile = {season: dict.fromkeys(INTENSITIES, 0.0) for season in SEASONS}
    profile['winter']['very_heavy_snow'] = 0.25
    profile['spring'] = dict.fromkeys(INTENSITIES, 0.5)
    profile['summer']['moderate_snow'] = 1.0
    with TemporaryDirectory() as folder:
        folder = Path(folder)
        with _alternate_profile(coastal, weather, folder, profile):
            for season in SEASONS:
                for kind in INTENSITIES:
                    assert coastal.snow_probability(season, kind) == profile[season][kind]
            assert coastal.snow_probability('winter', 'snow') == 0.75 / 2707
            assert coastal.snow_probability('summer', 'snow') == 0.0
            drawn = Counter(weather.daily_climate(seed, 8).snow_kind for seed in range(512))
            assert set(drawn) == set(INTENSITIES) and 195 <= drawn['moderate_snow'] <= 317, drawn
            windy = False
            for seed in range(50):
                summer = weather.daily_climate(seed, 136)
                assert summer.snow_kind == 'moderate_snow' and summer.snow and not summer.hot
                assert summer.weather == (summer.wind or 'moderate_snow')
                windy |= bool(summer.wind)
                assert weather.daily_climate(seed, 228).snow_kind == ''
            assert windy, 'The fixture needs simultaneous snowfall and gusts'

            for kind, label in zip(INTENSITIES, ('Moderate snow', 'Very heavy snow')):
                seed = next(n for n in range(512) if weather.daily_climate(n, 8).weather == kind)
                game = module.Game.new_free_game(seed=seed)
                for _ in range(6):
                    assert game.advance_day()[0]
                forecast = game.marine_conditions(8, forecast=True)
                assert forecast['weather'] == kind and forecast['weather_label'] == label
                assert game.advance_day()[0] and game.weather == kind
                assert game.climate_on().snow_kind == kind and game.marine_conditions()['weather'] == kind
                assert (game.sea_trial_weather_block() == 'visibility') == (kind == 'very_heavy_snow')
                path = folder / 'campaign.json'
                game.save(path)
                loaded = module.Game.load(path)
                assert loaded.to_dict() == game.to_dict() and loaded.climate_on() == game.climate_on()
                assert loaded.marine_conditions(9, forecast=True) == game.marine_conditions(9, forecast=True)
        # A saved day's recorded snowfall also loads under the original port profile.
        imported = module.Game.load(path)
        assert imported.weather == imported.climate_on().snow_kind == 'very_heavy_snow'
        invalid = dict(profile, winter=dict.fromkeys(INTENSITIES, 0.6))
        with _alternate_profile(coastal, weather, folder, invalid):
            try:
                coastal.snow_probability('winter', 'moderate_snow')
            except ValueError:
                pass
            else:
                raise AssertionError('The profile accepted combined snow probabilities above 100%')
    assert all(coastal.snow_probability(s, k) == 0.0 for s in SEASONS for k in INTENSITIES)
