"""Compare saved campaign state with the recorded reference and exercise the boundary of the save format."""

import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

SAVES = Path(__file__).resolve().parent / 'saves'


def _succeed(action):
    ok, message = action
    assert ok, message


def _round_trip(yard, path):
    state = yard.to_dict()
    for _ in range(2):
        yard.save(path)
        assert json.loads(path.read_text(encoding='utf-8')) == state
        yard = type(yard).load(path)
        assert yard.to_dict() == state, f'Reload changed the save on day {yard.day}'
    canonical = json.dumps(state, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return dict(day=yard.day, fields=len(state), sha256=sha256(canonical.encode()).hexdigest())


def _orders_in_progress(module):
    yard = module.Game.load(SAVES / 'storm_engine.json')
    _succeed(yard.set_growth_goal('drydock'))
    _succeed(yard.set_yard_focus('naval'))
    _succeed(yard.order_naval_security('guardhouse'))
    _succeed(yard.order_breakwater())
    _succeed(yard.order_waste_tanker(200))
    _succeed(yard.buy_upgrade('bay'))
    quote = yard.supply_agreement_quote('steel', 250)
    _succeed(yard.sign_supply_agreement('steel', 250, quote['day'], quote['supplier'], quote['total']))

    # These three optional records can coexist in a manual save.
    state = yard.to_dict()
    state.update(
        scheduled_shift='economy',
        next_shift_crew=dict(day=yard.day + 1, projects=[yard.jobs[0]['id']]),
        crane_repairs={'1': dict(failed_day=yard.day, repaired_day=0)},
    )
    yard = module.Game.from_dict(state)
    assert yard.to_dict() == state
    return yard


def _reference_cases(module, path):
    game = module.Game
    normal = game.new_free_game()
    cases = dict(
        free=normal,
        timed=game.new_free_game('hard', mode='timed', objective='cash'),
        developer=game.new_free_game('easy', mode='developer'),
    )
    for name in ('handover', 'drydock', 'storm_engine', 'refit_relaunch'):
        cases[name] = game.load(SAVES / f'{name}.json')
    research = game.load(SAVES / 'drydock.json')
    _succeed(research.hire_research_engineer())
    cases.update(research=research, pending_orders=_orders_in_progress(module))

    class BasicYard(game):
        CHARGING_STATION_ENABLED = ECONOMY_ENABLED = False
        WASTE_STATION_ENABLED = PROJECT_SPECIALTIES_ENABLED = DESIGN_PHASE_ENABLED = False

    basic = BasicYard(campaign=False)
    optional = {'charging_station', 'economy_since', 'waste_station', 'project_specialists', 'design_queue'}
    assert optional.isdisjoint(basic.to_dict())
    cases['basic_yard'] = basic

    return {name: _round_trip(yard, path) for name, yard in cases.items()}


def _schema_boundary(module, path):
    yard = _orders_in_progress(module)
    state = yard.to_dict()
    # A running UI can own objects that cannot even be deep-copied.
    yard.window_cache = Lock()
    yard._forecast_timed_result = True
    yard.PROJECTING_DELIVERY = True
    assert yard.to_dict() == state
    checkpoints = ['a' * 32 + '.json']
    yard.save(path, manual_checkpoints=checkpoints)
    assert json.loads(path.read_text(encoding='utf-8')) == dict(state, manual_save_checkpoints=checkpoints)

    class ExistingYard(module.Game):
        def __init__(self, *args, **kwargs):
            raise AssertionError('Loading current-format data tried to start a new yard')

    restored, references = ExistingYard.load_with_manual_checkpoints(path)
    assert references == checkpoints and restored.to_dict() == state
    runtime = {'window_cache', '_forecast_timed_result', 'PROJECTING_DELIVERY', 'manual_save_checkpoints'}
    assert runtime.isdisjoint(vars(restored))
    restored.save(path)
    assert json.loads(path.read_text(encoding='utf-8')) == state

    # A caller can edit a nested snapshot without reaching the live game in either direction.
    restored = ExistingYard.from_dict(state)
    stock = restored.inventory['steel']
    state['inventory']['steel'] += 1
    restored.to_dict()['inventory']['steel'] += 1
    assert restored.inventory['steel'] == stock
    state['inventory']['steel'] = stock

    missing = state.copy()
    del missing['cash']
    current = module.Game.VERSION
    corrupt = dict(
        missing_cash=missing,
        unknown_field=dict(state, window_cache={}),
        invalid_shift=dict(state, scheduled_shift='night'),
        fractional_version=dict(state, version=float(current)),
        missing_version={key: value for key, value in state.items() if key != 'version'},
    )
    for reason, invalid in corrupt.items():
        try:
            ExistingYard.from_dict(invalid)
        except ValueError:
            continue
        raise AssertionError(f'Malformed campaign data passed validation: {reason}')

    # A save of any other format is refused with a message that names both format numbers.
    for other in (current - 1, current + 1):
        try:
            ExistingYard.from_dict(dict(state, version=other))
        except ValueError as refusal:
            assert str(other) in str(refusal) and str(current) in str(refusal), refusal
        else:
            raise AssertionError(f'A format-{other} save was loaded')


def check(module, save_path=None):
    with TemporaryDirectory(prefix='mondego-save-schema-') as directory:
        path = Path(directory) / 'yard.json'
        _schema_boundary(module, path)
        return _reference_cases(module, path)
