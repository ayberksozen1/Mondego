"""The simulation ruleset limits the crew of one hull and prices new builds by their factors; the game ruleset
keeps the game's rules and saves.

Covers the limit by length and crew target, the work and price factors of new builds, its refusal of a manual assignment, saving and loading the
ruleset, the refusal of an unknown ruleset, and the experiments' crew rule under both rulesets.
"""

import argparse
import copy
from pathlib import Path

from signing import module_without_design
from verify import TESTS, load_game


def _succeed(action):
    ok, message = action
    assert ok, message


def _package(module, name):
    return __import__(module.Game.__module__.split('.')[0] + name, fromlist=['x'])


def check_limits(module):
    """The limit is HULL_CREW_PER_METRE times the length, rounded, at least one, and no more than a crew target."""
    calibration = _package(module, '.catalogs.calibration')
    vessels = _package(module, '.catalogs.vessels')
    game = module.Game(7)
    simulation = module.Game(7, ruleset='simulation')
    per_metre = calibration.HULL_CREW_PER_METRE
    for kind, boat in vessels.BOAT_TYPES.items():
        assert game.hull_crew_limit(kind) == boat.get('crew_target'), kind
        expected = max(1, round(per_metre * boat['length']))
        if boat.get('crew_target'):
            expected = min(expected, boat['crew_target'])
        assert simulation.hull_crew_limit(kind) == expected, kind
    assert simulation.hull_crew_limit('pilot_boat_14') == round(per_metre * 14)


def check_saves(module):
    """A game-ruleset save carries no ruleset field; a simulation save keeps it; an unknown ruleset is refused."""
    game = module.Game(11)
    assert 'ruleset' not in game.to_dict()
    simulation = module.Game.new_free_game('normal', seed=11, ruleset='simulation')
    data = simulation.to_dict()
    assert data['ruleset'] == 'simulation'
    loaded = module.Game.from_dict(copy.deepcopy(data))
    assert loaded.ruleset == 'simulation'
    assert module.Game.from_dict(game.to_dict()).ruleset == 'game'
    data['ruleset'] = 'arcade'
    try:
        module.Game.from_dict(data)
    except ValueError:
        pass
    else:
        raise AssertionError('A save with an unknown ruleset was loaded')
    try:
        module.Game(11, ruleset='arcade')
    except ValueError:
        pass
    else:
        raise AssertionError('An unknown ruleset was accepted')


def _active_project(module, ruleset):
    view = module_without_design(module)
    yard = view.Game.new_free_game('normal', seed=5, ruleset=ruleset)
    yard.workers = 20
    yard.specialists = yard._split_staff(yard.workers)
    yard.offers.clear()
    assert yard._new_offer('pilot_boat_14')
    identity = yard.offers[-1]['id']
    _succeed(yard.accept_offer(identity))
    job = next(j for j in yard.jobs if j['id'] == identity)
    if job['workers']:
        _succeed(yard.assign_workers(identity, -job['workers']))
    return yard, job


def check_manual_assignment(module):
    """The simulation ruleset refuses a manual assignment beyond the limit; the game ruleset accepts it."""
    yard, job = _active_project(module, 'simulation')
    limit = yard.hull_crew_limit(job['type'])
    assert yard.free_workers() > limit
    ok, _ = yard.assign_workers(job['id'], limit + 1)
    assert not ok
    _succeed(yard.assign_workers(job['id'], limit))
    ok, _ = yard.assign_workers(job['id'], 1)
    assert not ok
    # The limit also holds when a worker is added by trade, hired onto the hull or moved from another hull.
    role = next(role for role, free in yard.free_specialists().items() if free)
    ok, _ = yard.assign_specialist(job['id'], role, 1)
    assert not ok and job['workers'] == limit, job['workers']
    assert yard.project_hire_reason(job['id'], 'trade', role)
    assert yard._new_offer('pilot_boat_14')
    other = yard.offers[-1]['id']
    _succeed(yard.accept_offer(other))
    second = next(j for j in yard.jobs if j['id'] == other)
    if second['workers']:
        _succeed(yard.assign_workers(other, -second['workers']))
    _succeed(yard.assign_specialist(other, role, 1))
    ok, _ = yard.transfer_specialist(other, job['id'], role)
    assert not ok and job['workers'] == limit and second['crew'][role] == 1
    yard, job = _active_project(module, 'game')
    _succeed(yard.assign_workers(job['id'], yard.hull_crew_limit('pilot_boat_14') or 9))
    _succeed(yard.assign_workers(job['id'], 1))


def check_experiment_crews(module):
    """Under the simulation ruleset the experiments deal a lone hull no more than its limit; under the game's, all."""
    experiments = _package(module, '.analysis.experiments')
    for ruleset, per_metre in (('game', None), ('simulation', None), ('simulation', 0.35)):
        scenario = dict(
            order_portfolio=[dict(id=1, vessel_type='pilot_boat_14', arrival_day=1, due_day=400, price_eur=412000)],
            horizon_days=400,
            opening_cash_eur=60_000_000,
            ruleset=ruleset,
            hull_crew_per_metre=per_metre,
        )
        c = experiments._read_scenario(scenario)
        portfolio, productivity, calendar = experiments._experiment_inputs(c, 3)
        g, _, _ = experiments._set_up_experiment_yard(c, 3, portfolio, productivity, calendar, 'fifo', 2)
        crews = []
        outstanding = dict.fromkeys(experiments.RESOURCE_INFO, 0)
        while g.day < 300 and len(g.completed) < len(portfolio) and g._check_open():
            experiments._release_experiment_orders(
                g, c, [p for p in portfolio if p['arrival_day'] == g.day], outstanding
            )
            experiments._buy_outstanding_materials(g, calendar, outstanding)
            experiments._admit_experiment_orders(g)
            experiments._assign_experiment_crew(g)
            crews += [j['workers'] for j in g.jobs if j['status'] == 'active' and j['workers']]
            experiments._advance_experiment_shift(g, calendar)
        assert crews, ruleset
        if ruleset == 'game':
            assert max(crews) == g.workers, crews
        else:
            assert max(crews) == g.hull_crew_limit('pilot_boat_14') < g.workers, (ruleset, per_metre, crews)
    try:
        experiments._read_scenario(dict(hull_crew_per_metre=0.5))
    except ValueError:
        pass
    else:
        raise AssertionError('A crew limit was accepted under the game ruleset')


def check_work_content(module):
    """A new build offered under the simulation ruleset carries its design's work factor; the game's never does."""
    calibration = _package(module, '.catalogs.calibration')
    vessels = _package(module, '.catalogs.vessels')
    saved = dict(calibration.SIMULATION_WORK_FACTORS)
    calibration.SIMULATION_WORK_FACTORS.clear()
    calibration.SIMULATION_WORK_FACTORS['pilot_boat_14'] = 1.5
    try:
        for ruleset, factor in (('simulation', 1.5), ('game', None)):
            yard, job = _active_project(module, ruleset)
            assert job.get('work_factor') == factor, (ruleset, job.get('work_factor'))
            base = [stage['effort'] for stage in vessels.BOAT_TYPES['pilot_boat_14']['stages']]
            work = [stage['effort'] for stage in yard.project_stages(job)]
            assert work == [round(e * (factor or 1), 2) for e in base] if factor else work == base, (ruleset, work)
            assert yard.work_content_factor('pilot_boat_14', refit=True) == 1.0
            data = yard.to_dict()
            if factor:
                assert type(yard).from_dict(copy.deepcopy(data)).jobs[0]['work_factor'] == factor
                data['ruleset'] = 'game'
            else:
                data['jobs'][0]['work_factor'] = 1.5
            try:
                type(yard).from_dict(data)
            except ValueError:
                pass
            else:
                raise AssertionError('A work factor was loaded into a game-ruleset save')
    finally:
        calibration.SIMULATION_WORK_FACTORS.clear()
        calibration.SIMULATION_WORK_FACTORS.update(saved)


def check_prices(module):
    """A new build offered under the simulation ruleset costs its design's price factor more; refits do not."""
    calibration = _package(module, '.catalogs.calibration')
    experiments = _package(module, '.analysis.experiments')
    factors = calibration.SIMULATION_PRICE_FACTORS
    game, simulation = module.Game(7), module.Game(7, ruleset='simulation')
    assert [o['type'] for o in game.offers] == [o['type'] for o in simulation.offers]
    for plain, priced in zip(game.offers, simulation.offers):
        factor = 1.0 if plain.get('refit') else factors[plain['type']]
        assert simulation.price_factor(plain['type'], plain.get('refit', False)) == factor
        assert abs(priced['price'] - plain['price'] * factor) <= 100 * (factor + 1), (plain, priced)
    assert game.price_factor('pilot_boat_14') == 1.0 and simulation.price_factor('pilot_boat_14', True) == 1.0
    portfolios = {}
    for ruleset in ('game', 'simulation'):
        c = experiments._read_scenario(dict(ruleset=ruleset))
        portfolios[ruleset] = experiments._experiment_inputs(c, 5)[0]
    for plain, priced in zip(portfolios['game'], portfolios['simulation']):
        assert {k: v for k, v in plain.items() if k != 'price_eur'} == {
            k: v for k, v in priced.items() if k != 'price_eur'
        }
        factor = factors[plain['vessel_type']]
        assert abs(priced['price_eur'] - plain['price_eur'] * factor) <= 100 * (factor + 1), (plain, priced)


def check(module):
    check_limits(module)
    check_work_content(module)
    check_prices(module)
    check_saves(module)
    check_manual_assignment(module)
    check_experiment_crews(module)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    check(load_game(parser.parse_args().game.resolve()))
    print('PASS the simulation ruleset limits the crew of one hull; the game ruleset is unchanged')
