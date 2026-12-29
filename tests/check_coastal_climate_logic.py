"""Verify sampled coastal weather, co-occurring conditions and reproducible forecasts."""

from collections import Counter
from importlib import import_module


def check(module):
    package = module.Game.__module__.split('.')[0]
    weather = import_module(package + '.weather')
    coastal = import_module(package + '.coastal_climate')
    periods = coastal._historical_days()
    # Keep the published table tied to the exact assets which the game samples.
    # Counts are days with heat, strong gusts, storm gusts, and trace snow respectively.
    extreme_counts = {
        'winter': (0, 455, 63, 1),
        'spring': (37, 398, 17, 0),
        'summer': (203, 206, 0, 0),
        'autumn': (66, 312, 19, 0),
    }
    for season, samples in periods.items():
        counts = Counter(sample.sky for sample in samples)
        assert tuple(counts[k] for k in coastal.SKY_TYPES) == weather.WEATHER_CLIMATE[season][0]
        assert (
            sum(s.hot for s in samples),
            sum(s.wind == 'strong_winds' for s in samples),
            sum(s.wind == 'storm' for s in samples),
            sum(s.snow for s in samples),
        ) == extreme_counts[season]
    assert sum(map(len, periods.values())) == 10957
    expected = {
        # Clear skies and appreciable (>=1 mm) precipitation on all days in the season.
        'spring': (0.239, 0.309, 0.074),
        'summer': (0.287, 0.108, 0.137),
        'autumn': (0.232, 0.324, 0.132),
        'winter': (0.258, 0.354, 0.107),
    }
    categories = {'clear', 'partly_cloudy', 'overcast', 'light_rain', 'heavy_rain'}
    winter_gales = summer_hot_days = fog_with_clear_skies = 0
    for day in (45, 136, 228, 321):
        season = weather.season_date(day)[0]
        counts = Counter()
        for seed in range(2500):
            climate = weather.daily_climate(seed, day)
            assert climate.sky in categories and climate.weather in weather.WEATHER_FACTORS
            assert climate.hot == (climate.temperature_c >= 30)
            expected_wind = 'storm' if climate.gust_kmh >= 75 else 'strong_winds' if climate.gust_kmh >= 50 else ''
            assert climate.wind == expected_wind
            if climate.wind:
                assert climate.weather == climate.wind
            if climate.snow:
                assert season == 'winter'
            assert not climate.fog_at(12)
            counts[climate.sky] += 1
            counts['fog'] += climate.fog
            assert climate.fog_at(9) == climate.fog
            if season == 'winter' and climate.wind == 'storm':
                winter_gales += 1
            if season == 'summer' and climate.hot:
                summer_hot_days += 1
            if climate.fog and climate.sky == 'clear':
                fog_with_clear_skies += 1
        assert sum(counts[sky] for sky in categories) == 2500
        observed = (counts['clear'], counts['light_rain'] + counts['heavy_rain'], counts['fog'])
        for n, proportion in zip(observed, expected[season]):
            assert abs(n / 2500 - proportion) < 0.04, (season, n, proportion)
    assert winter_gales and summer_hot_days and fog_with_clear_skies

    yard = module.Game.new_free_game(seed=11)
    # Forecast and chart views can be reopened in any order without drawing a new day.
    before = yard.to_dict()
    observations = {
        d: (yard.marine_conditions(d, forecast=True), weather.daily_climate(yard.seed, d))
        for d in (10, 11, 12, 360, 366)
    }
    for d, (forecast, climate) in reversed(observations.items()):
        assert yard.marine_conditions(d, forecast=True) == forecast
        assert weather.daily_climate(yard.seed, d) == climate
    assert yard.to_dict() == before

    for state, label in (('heavy_rain', 'Heavy rain'), ('partly_cloudy', 'Partly cloudy')):
        ok, message = yard.advance_day({'weather_factor': weather.WEATHER_FACTORS[state]})
        assert ok, message
        conditions = yard.marine_conditions()
        assert yard.weather == conditions['sky'] == state and conditions['weather_label'] == label
        restored = module.Game.from_dict(yard.to_dict())
        assert restored.to_dict() == yard.to_dict() and restored.marine_conditions() == conditions
