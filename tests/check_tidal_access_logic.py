"""Replay a flagship's reference save and check tide access against a shallow powered skiff."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

SAVE = Path(__file__).resolve().parent / 'saves' / 'drydock.json'


def _succeed(action):
    ok, message = action
    assert ok, message


def _access_year(yard, yacht):
    skiff = {'type': 'fishing_skiff'}
    assert yard.trial_required(skiff) and yard.trial_required(yacht)
    delayed = missed_trials = missed_launches = trial_days = launch_days = 0
    first_hold = None
    before = yard.to_dict()
    for day in range(1, 366):
        closing = 8 + yard.crane_shift_hours(day)
        assert yard.trial_tide_departure(skiff, day) == 8
        earliest = next((h for h in range(8, closing) if yard.tide_clearance(yacht, day, h) >= 0), None)
        departure = yard.trial_tide_departure(yacht, day)
        assert departure == earliest, (day, earliest, departure)
        if not yard.sea_trial_weather_block(day):
            trial_days += 1
            missed_trials += departure is None
            if departure is not None and departure > 8:
                delayed += 1
                if first_hold is None:
                    first_hold = (day, departure)
        # A movement prepared during low water may finish only at a navigable hour.
        weather = yard.marine_conditions(day)['weather']
        if weather not in ('strong_winds', 'storm'):
            launch_days += 1
            hours = 3
            slot = yard.launch_tide_slot(yacht, day, 8, hours, channel_depth=3.55)
            missed_launches += slot is None
            if slot is not None:
                assert 8 <= slot[0] < slot[0] + hours <= closing
                assert yard.tide_clearance(yacht, day, slot[0] + hours, channel_depth=3.55) >= 0
    assert yard.to_dict() == before, 'Inspecting tide windows mutated the campaign'
    assert delayed and first_hold and trial_days and launch_days
    assert missed_trials / trial_days <= 0.01, (missed_trials, trial_days)
    assert missed_launches / launch_days <= 0.03, (missed_launches, launch_days)
    day, hour = first_hold
    at_low, on_departure = yard.tide_status(day, 8), yard.tide_status(day, hour)
    assert at_low['height'] < on_departure['height']
    assert yard.tide_clearance(skiff, day, 8) >= 0 > yard.tide_clearance(yacht, day, 8)
    assert yard.trial_tide_departure(yacht, day, earliest=hour) == hour
    for day in (1, 25, 330, 365):
        assert abs(yard.tide_status(day, 24)['height'] - yard.tide_status(day + 1, 0)['height']) < 1e-8
        at_midnight = yard.tide_status(day, 0)
        turn = (at_midnight['next_day'] - day) * 24 + at_midnight['next_hour']
        assert 0 < turn < 6.22
        assert abs(yard.tide_status(day, turn)['rate_m_per_hour']) < 1e-8
        for hour in (turn - 0.01, turn + 0.01, 12.0, 23.99):
            rate = yard.tide_status(day, hour)['rate_m_per_hour']
            measured = (
                yard.tide_status(day, hour + 0.001)['height'] - yard.tide_status(day, hour - 0.001)['height']
            ) / 0.002
            assert abs(rate - measured) < 1.0e-6
        assert at_midnight['rising'] == (yard.tide_status(day, turn)['height'] > at_midnight['height'])
    foggy = next(d for d in range(8, 366) if yard.climate_on(d).fog and not yard.sea_trial_weather_block(d))
    assert yard._trial_sailing_window(skiff, foggy, hour=8) == (None, 'visibility')
    assert yard._trial_sailing_window(skiff, foggy) == (10, '')
    shift_end = 8 + yard.crane_shift_hours(foggy)
    assert yard._trial_sailing_window(skiff, foggy, hour=shift_end) == (None, 'shift')
    return first_hold, (delayed, missed_trials, trial_days), (missed_launches, launch_days)


def _play(yard, path):
    (yacht,) = yard.jobs
    job_id = yacht['id']
    first_day = yard.day
    while yacht['location'] == 'drydock' and yard.day < first_day + 15:
        _succeed(yard.advance_day())
    (move,) = (event for event in yard.yard_events if event['kind'] == 'float_out' and event['job_id'] == job_id)
    assert move['day'] == yacht['float_out_day'] and yacht['location'] == 'dock'
    # Find a navigable, fog-free date when only the deep flagship must wait after opening.
    trial_day = next(
        d
        for d in range(yard.day + 2, yard.day + 90)
        if (yard.trial_tide_departure(yacht, d) or 0) > 8
        and not yard.sea_trial_weather_block(d, forecast=True)
        and not yard.sea_trial_weather_block(d)
        and not yard.climate_on(d).fog
    )
    while yard.day < trial_day - 1:
        _succeed(yard.advance_day())
    for role in yard.trial_crew_status(yacht)['missing']:
        _succeed(yard.hire_trial_crew(role))
    _succeed(yard.paid_survey(job_id))
    assert yacht['engineering']['survey_due'] == trial_day
    paid = yacht['costs']['survey']
    yard.save(path)
    loaded = type(yard).load(path)
    assert loaded.to_dict() == yard.to_dict()
    for game in (yard, loaded):
        job = game._job(job_id)
        normal_trial = game._run_model_trial

        def verify_low_water(project, hour=None):
            before = game.to_dict()
            started, message = normal_trial(project, hour=8)
            assert not started and 'tide' in message.casefold(), message
            assert game.to_dict() == before, 'A refused departure altered the booking, fees or report'
            return normal_trial(project, hour=hour)

        with patch.object(game, '_run_model_trial', side_effect=verify_low_water) as trial:
            _succeed(game.advance_day())
            trial.assert_called_once()
        (report,) = job['engineering']['reports']
        assert report['source'] == 'sea_trial' and report['day'] == trial_day
        assert report['departure_hour'] == game.trial_tide_departure(job, trial_day) > 8
        assert job['costs']['survey'] == paid and job['engineering']['attempts'] == 1
    assert yard.to_dict() == loaded.to_dict()
    assert type(yard).from_dict(yard.to_dict()).to_dict() == yard.to_dict()
    return move['day'], report['day']


def check(module):
    yard = module.Game.load(SAVE)
    first, trials, launches = _access_year(yard, yard.jobs[0])
    with TemporaryDirectory(prefix='mondego-tide-') as directory:
        moved, tested = _play(yard, Path(directory) / 'booked.json')
    return dict(first_hold=first, trials=trials, launches=launches, float_out=moved, tested=tested)
