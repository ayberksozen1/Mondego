"""Replay observed sea conditions across shift changes and breakwater upgrades."""

from pathlib import Path
from tempfile import TemporaryDirectory


def _succeed(action):
    ok, message = action
    assert ok, message


def _late_breakwater_history(module, path):
    yard = module.Game.new_free_game(difficulty='normal', seed=34)
    observations = {}
    for day in range(1, 25):
        if day > 1:
            _succeed(yard.advance_day())
        if day in (8, 16):
            _succeed(yard.order_breakwater())
        level = 0 if day < 13 else 1 if day < 24 else 2
        protection = (0.0, 0.32, 0.58)[level]
        assert yard.breakwater_level == level
        assert yard.breakwater_status()['protection'] == protection
        observations[day] = (protection, yard.marine_conditions())

    yard.save(path)
    restored = module.Game.load(path)
    assert restored.to_dict() == yard.to_dict()
    for campaign in (yard, restored):
        for day, (protection, observed) in observations.items():
            assert campaign._marine_protection(day) == protection, day
            assert campaign.marine_conditions(day) == observed, day


def check(module, save_path=None):
    yard = module.Game.new_free_game(difficulty='normal', seed=34)
    opening = yard.marine_conditions()
    hold = yard.sea_trial_weather_block()
    published = yard.marine_conditions(1, forecast=True)
    assert not hold and opening['trial_reason'] == hold
    assert published['weather'] == 'storm' and published['trial_reason'] == 'storm'

    def check_history(campaign):
        before = campaign.to_dict()
        historical = campaign.marine_conditions(1)
        assert historical == opening, {
            key: (value, historical[key]) for key, value in opening.items() if value != historical[key]
        }
        assert campaign.sea_trial_weather_block(1) == hold
        assert campaign.marine_conditions(1, forecast=True) == published
        assert campaign.to_dict() == before

    _succeed(yard.order_breakwater())
    _succeed(yard.advance_day())
    with TemporaryDirectory() as folder:
        path = Path(folder) / 'after-opening.json'
        yard.save(path)
        restored = module.Game.load(path)
        for campaign in (yard, restored):
            check_history(campaign)
        while restored.day < restored.harbour_breakwater['ready_day']:
            _succeed(restored.advance_day())
        assert restored.day == 6 and restored.breakwater_level == 1
        _succeed(restored.order_breakwater())
        check_history(restored)
        restored.save(path)
        check_history(module.Game.load(path))
        _late_breakwater_history(module, Path(folder) / 'late-breakwater.json')

    fields = ('day', 'weather', 'wind_speed', 'offshore_hs', 'harbor_hs', 'trial_reason')
    return {key: opening[key] for key in fields}
