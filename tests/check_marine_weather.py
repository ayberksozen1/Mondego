"""Replay a storm-bound launch and a missed sea-trial forecast through public game actions."""

from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from signing import module_without_design, sign_and_place


def _succeed(action):
    ok, message = action
    assert ok, message


def _reopen(module, game, path):
    game.save(path)
    restored = module.Game.load(path)
    assert restored.to_dict() == game.to_dict(), f'Marine state changed on reload, day {game.day}'
    return restored


def _sea(game, *, forecast=False):
    day = game.day + int(forecast)
    sea = game.marine_conditions(day, forecast=forecast)
    assert sea['trial_reason'] == game.sea_trial_weather_block(day, forecast=forecast)
    if forecast:
        assert sea['weather'] == game.weather_forecast()
    return {key: sea[key] for key in ('day', 'weather', 'offshore_hs', 'harbor_hs', 'wave_wear', 'trial_reason')}


def _canoe_launch(module, path):
    # Seed 1980 naturally brings a forecast storm and a waterspout on the launch day.
    game = module.Game.new_free_game('easy', seed=1980)
    job_id = game.first_delivery_step()['identity']
    _succeed(sign_and_place(game, job_id))
    _succeed(game.assign_engineer(job_id))
    _succeed(game.assign_workers(job_id, 2))
    _succeed(game.advance_day())
    _succeed(game.advance_day())
    _succeed(game.inspect_hull(job_id))
    _succeed(game.advance_day())
    before = game.to_dict()
    forecast = _sea(game, forecast=True)
    (planned,) = game.crane_shift_plan()['queue']
    assert game.to_dict() == before and game.waterspout_count == 0
    assert planned['action'] == 'launch' and planned['wind_blocked'] and planned['start_hour'] is None

    _succeed(game.advance_day())
    actual = _sea(game)
    (held,) = game.crane_queue(current_shift=True)
    assert actual == forecast and held == planned and game.jobs[0]['location'] == 'slipway'
    damage = game.waterspout_damage
    (event,) = [row for row in game.yard_events if row['kind'] == 'waterspout']
    assert event['day'] == game.day and event['quantity'] == round(sum(damage.values()), 2)
    game = _reopen(module, game, path)
    cash = game.cash
    _succeed(game.service_maintenance_group('site'))
    assert game.waterspout_damage == {'workshop': damage['workshop']}
    _succeed(game.service_maintenance_group('workshop'))
    assert game.waterspout_damage == {} and game.waterspout_count == 1
    repair_charge = round(cash - game.cash, 2)
    game = _reopen(module, game, path)
    (cleared,) = game.crane_queue()
    _succeed(game.advance_day())
    (launch,) = [row for row in game.yard_events if row['kind'] == 'launch' and row['job_id'] == job_id]
    assert cleared['ready'] and game.jobs[0]['location'] == launch['location'] == 'dock'
    assert all(launch[key] == cleared[key] for key in ('start_hour', 'end_hour', 'crane'))
    return dict(
        seed=game.seed,
        storm=actual,
        crane_hold=held['reason'],
        damage=damage,
        repair_charge=repair_charge,
        launch_day=launch['day'],
        launch_weather=game.weather,
        launch_hours=[launch['start_hour'], launch['end_hour']],
    )


def _flagship_trial(module, save_path, path):
    game = module.Game.load(save_path)
    (job,) = game.jobs
    expected_move = game.mega_float_out_plan(job)
    assert expected_move['slot']
    # Only this float-out shift uses forced weather. The later trial forecast miss is seeded.
    _succeed(game.advance_day({'weather_factor': module.WEATHER_FACTORS['storm']}))
    hold = game.mega_float_out_plan(job, day=game.day)
    assert hold['slot'] is None and hold['reason'] and job['location'] == 'drydock'
    _succeed(game.advance_day())
    assert job['location'] == 'dock' and job['float_out_day'] == game.day
    _succeed(game.advance_day())
    for role in game.trial_crew_status(job)['missing']:
        _succeed(game.hire_trial_crew(role))
    previous_cost = job['costs']['survey']
    _succeed(game.paid_survey(job['id']))
    charged = job['costs']['survey']
    booked = job['engineering']['survey_due']

    game = _reopen(module, game, path)
    (job,) = game.jobs
    before = game.to_dict()
    forecast = _sea(game, forecast=True)
    tomorrow = game.yard_calendar(game.day)[1]
    assert game.to_dict() == before, 'The marine or booking forecast changed the live yard'
    assert booked == tomorrow['day'] == forecast['day'] and not forecast['trial_reason']
    assert [row['id'] for row in tomorrow['sea_trials']] == [job['id']]
    _succeed(game.advance_day())
    actual = _sea(game)
    (delay,) = [row for row in game.history[-1]['shift_notes'] if row['kind'] == 'test_delay']
    assert actual['trial_reason'] == delay['reason'] == 'storm' and delay['previous_day'] == booked
    assert job['engineering']['survey_due'] == delay['next_day'] == game.day + 1
    assert not job['engineering']['reports'] and job['inspection'] == 'pending'

    game = _reopen(module, game, path)
    (job,) = game.jobs
    _succeed(game.advance_day())
    (report,) = job['engineering']['reports']
    assert report['day'] == delay['next_day'] and job['engineering']['survey_due'] == 0
    assert job['costs']['survey'] == charged and job['engineering']['attempts'] == 1
    return dict(
        seed=game.seed,
        forced_float_out_hold=hold,
        float_out_day=job['float_out_day'],
        trial_fee=charged - previous_cost,
        forecast=forecast,
        actual=actual,
        delay=delay,
        report={key: report[key] for key in ('day', 'source', 'attempt', 'passed')},
    )


def check(module, save_path):
    # The scenario is timed from the signing day, so its hulls start on their berths at once.
    module = module_without_design(module)
    # Keep the flagship's seed-bound legal and financial history intact.
    # Replay the port's coastal series 240 against this yard: day 332 has a
    # severe gust, while the campaign's normal forecast misses the storm.
    package = module.Game.__module__.split('.')[0]
    marine = import_module(f'{package}.simulation.yard.sea_conditions')
    weather = import_module(f'{package}.weather')
    climate_seed = 240
    with TemporaryDirectory(prefix='mondego-marine-') as directory:
        path = Path(directory) / 'campaign.json'
        canoe = _canoe_launch(module, path)
        with patch.multiple(
            marine,
            daily_weather=lambda _, day, **flags: weather.daily_weather(climate_seed, day, **flags),
            daily_climate=lambda _, day, **flags: weather.daily_climate(climate_seed, day, **flags),
        ):
            flagship = _flagship_trial(module, save_path, path)
        return dict(canoe=canoe, flagship=dict(flagship, climate_seed=climate_seed))
