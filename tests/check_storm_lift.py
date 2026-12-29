"""Replay a storm that holds a berthed service boat's engine installation."""

import sys
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import Mock, patch


def _project_card(game, job, lift):
    package = type(game).__module__.split('.')[0]
    # This panel imports TextNode for other controls. The action card only formats text.
    with patch.dict(sys.modules, {'panda3d.core': SimpleNamespace(TextNode=None)}):
        menu = import_module(f'{package}.ui.panels.production').ProductionMenu
        view = SimpleNamespace(g=game, h=SimpleNamespace(next_day=None), project_action=Mock())
        menu.crane_action(view, job, lift, None)
    return view.project_action.call_args.args[:2]


def _position(game, job):
    return dict(
        day=game.day,
        weather=game.weather,
        bay=job['bay'],
        location=job['location'],
        engine_installed=job['engine_installed'],
    )


def _advance(game):
    ok, message = game.advance_day()
    assert ok, message


def storm_engine_yard(game_class, save_path):
    game = game_class.load(save_path)
    # This coastal series matches the saved strong wind, followed by a forecast
    # storm for the booked lift and a clear installation shift one day later.
    game.seed = 25618
    return game


def check(module, save_path):
    game = storm_engine_yard(module.Game, save_path)
    (job,) = game.jobs
    plan = game.crane_shift_plan()
    (lift,) = plan['queue']
    assert plan['weather'] == 'storm' and lift['job_id'] == job['id']
    assert lift['action'] == 'engine' and lift['wind_blocked'] and lift['start_hour'] is None
    before = _position(game, job)
    assert before['location'] == 'dock' and not before['engine_installed']

    title, detail = _project_card(game, job, lift)
    assert 'propulsion' in title.casefold() and 'install' in title.casefold(), title
    assert f'Day {plan["day"]}' in detail and lift['reason'] in detail and 'storm' in detail.casefold(), detail

    _advance(game)
    held = _position(game, job)
    assert held == dict(before, day=plan['day'], weather='storm')
    logs = [row['text'] for row in game.log if row['day'] == game.day]
    assert any(
        'storm' in text.casefold() and 'engine installation' in text.casefold() and job['name'] in text for text in logs
    ), logs
    assert not any(
        event['kind'] in ('launch', 'engine') and event['day'] == game.day and event['job_id'] == job['id']
        for event in game.yard_events
    )

    _advance(game)
    installed = _position(game, job)
    assert installed == dict(held, day=held['day'] + 1, weather='clear', engine_installed=True)
    (event,) = [row for row in game.yard_events if row['kind'] == 'engine' and row['job_id'] == job['id']]
    assert event['day'] == game.day and event['location'] == 'dock'
    return dict(
        before=before,
        forecast_day=plan['day'],
        held=held,
        installed=installed,
        crane=event['crane'],
        start_hour=event['start_hour'],
        end_hour=event['end_hour'],
    )
