"""Replay competing service bookings before and after reordering a saved yard's facilities."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from signing import module_without_design, sign_and_place

GROUPS = ('crane', 'workshop', 'site')


def _succeed(action):
    ok, message = action
    assert ok, message


def _reopen(module, game, path):
    game.save(path)
    loaded = module.Game.load(path)
    assert loaded.to_dict() == game.to_dict(), f'Reload changed day {game.day}'
    return loaded


def _conditions(game):
    return {group: game.maintenance_group_view(group)['condition'] for group in GROUPS}


def _service_shift(module, game, path):
    game = _reopen(module, game, path)
    before = game.to_dict()
    _, forecast, *_ = game.yard_calendar(game.day)
    assert game.to_dict() == before, 'Maintenance preview changed the live yard'

    # Advance a second copy with bookings canceled to isolate actual service charges.
    control = module.Game.load(path)
    for group in GROUPS:
        if control.maintenance_group_view(group)['plan']:
            _succeed(control.cancel_maintenance_group(group))
    _succeed(control.advance_day())
    _succeed(game.advance_day())

    assert forecast['day'] == game.day
    assert forecast['workshops'] == game.shift_recap['workshops']
    assert forecast['maintenance'] == game.planned_maintenance_hours(game.day)
    assert control.shift_recap['crane_available'] - game.shift_recap['crane_available'] == forecast['maintenance']
    events = [row for row in game.yard_events if row['day'] == game.day and row['kind'] == 'maintenance']
    charge = round(control.cash - game.cash, 2)
    assert charge == round(game.stats['expenses'] - control.stats['expenses'], 2)
    assert charge == sum(
        game.maintenance_group_view('crane' if e['resource'] == 'planned' else e['resource'])['cost'] for e in events
    )
    (slot,) = forecast['workshops']
    return game, dict(
        day=game.day,
        forecast=forecast['facility_services'],
        conditions=_conditions(game),
        events=[e['resource'] for e in events],
        charge=charge,
        cash=game.cash,
        generated_waste=game.waste_station['generated'],
        crane_available=game.shift_recap['crane_available'],
        workshop_slot=[slot['start_hour'], slot['end_hour']],
    )


def _compare_save_orders(module, game, path):
    game.save(path)
    data = json.loads(path.read_text(encoding='utf-8'))
    facilities = data['facility_maintenance']
    data['facility_maintenance'] = dict(reversed(tuple(facilities.items())))
    path.write_text(json.dumps(data), encoding='utf-8')
    reordered = module.Game.load(path)

    canonical, shift = _service_shift(module, game, path)
    alternative, other_shift = _service_shift(module, reordered, path)
    assert shift == other_shift, 'Service forecast, charges or working hours depended on save key order'
    assert canonical.to_dict() == alternative.to_dict(), 'Service settlement depended on save key order'
    assert (
        canonical.yard_calendar(canonical.day)[0]['facility_services']
        == alternative.yard_calendar(alternative.day)[0]['facility_services']
    ), 'Completed service order changed'
    return canonical, shift


def check(module, save_path=None):
    # The scenario is timed from the signing day, so its hulls start on their berths at once.
    module = module_without_design(module)
    game = module.Game.new_free_game(difficulty='normal', seed=42)
    project = next(offer['id'] for offer in game.offers if offer['type'] == 'service')
    _succeed(sign_and_place(game, project))
    _succeed(game.hire_engineer(project))
    _succeed(game.assign_engineer(project))
    _succeed(game.assign_workers(project, 3))
    initial = _conditions(game)
    _succeed(game.advance_day())
    worn = _conditions(game)
    assert worn['workshop'] < initial['workshop'] and worn['site'] < initial['site']

    cash = game.cash
    for group in GROUPS:
        _succeed(game.plan_maintenance_group(group, game.day + 1))
    assert game.cash == cash
    with TemporaryDirectory(prefix='mondego-service-') as directory:
        path = Path(directory) / 'campaign.json'
        # Compare the fully funded calendar, then limit cash in the original yard with a purchase.
        _, funded = _compare_save_orders(module, game, path)
        assert funded['events'] == ['planned', 'workshop', 'site']
        _succeed(game.buy_material('fittings', 333))
        available = game.cash
        game, first = _compare_save_orders(module, game, path)
        assert first['events'] == ['planned', 'workshop']
        assert [row['status'] for row in first['forecast']] == ['expected', 'funds']
        deferred = game.maintenance_group_view('site')['plan']
        assert deferred == dict(day=game.day + 1, reason='funds')
        assert not game.service_maintenance_group('workshop')[0]
        _succeed(game.take_loan())
        game, following = _service_shift(module, game, path)
        assert following['events'] == ['site'] and following['forecast'][0]['status'] == 'expected'
        assert all(game.maintenance_group_view(group)['plan'] is None for group in GROUPS)
        _reopen(module, game, path)
    return dict(
        seed=game.seed,
        initial=initial,
        after_work=worn,
        cash_before_service=available,
        booked_shift=first,
        deferred=deferred,
        following_shift=following,
    )
