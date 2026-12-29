"""Operational-validity tests that need no field data (after Sargent, 2013), on the scheduling experiment.

  degenerate       one order alone in the yard: every rule and berth count must give the same
                   delivery day, and a generous due date must not be missed;
  rule_order       three orders whose designs are ready on the same day, for two slipway
                   positions: the two admitted first must be those that FIFO, EDD and least slack
                   each put first by their definitions (arrival and id; due day; due day less the
                   remaining work at the planning rate, scaled to the time scale);
  extreme_wind     every day of strong wind: no hull can be launched, so no order is delivered;
  extreme_calm     every day clear: no launch is held by the weather, and mean lateness is not
                   significantly higher than under the scenario's mixed weather on the same
                   draws. A single replication can be later: a faster yard admits waiting
                   orders on other days, and a priority rule can then serve them in a worse
                   order (a scheduling anomaly); the count is reported;
  workforce        14, 18 and 22 workers on the same draws: mean lateness must not rise with
                   the workforce, replication by replication;
  productivity     every stage's productivity at 0.85, 1 and 1.15: as for the workforce.

Each test prints PASS or FAIL with its numbers; results.json keeps them. Exit status 1 if any fails.

  python experiments/model_checks.py results/model_checks --seeds 1-30 \\
      --scenario experiments/scenarios/seasonal_scheduling.json
"""

import argparse
import json
import multiprocessing
import sys
from importlib import import_module
from pathlib import Path

from common import DEFAULT_GAME, game_version, load_game, seed_list, write_json
from intervals import t95

RULES = ('fifo', 'edd', 'slack')
_STATE = {}


def _experiments(game_path):
    if 'experiments' not in _STATE:
        module = load_game(game_path)
        _STATE['experiments'] = import_module(module.Game.__module__.split('.')[0] + '.analysis.experiments')
    return _STATE['experiments']


def _case(task):
    game_path, scenario, seed, rule, berths = task
    experiments = _experiments(game_path)
    c = experiments._read_scenario(scenario)
    inputs = experiments._experiment_inputs(c, seed)
    row, orders = experiments._simulate_experiment_case(c, seed, *inputs, rule, berths)
    return row, orders


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('out', type=Path)
    parser.add_argument('--seeds', type=seed_list, default=seed_list('1-30'))
    parser.add_argument('--scenario', type=Path, required=True)
    parser.add_argument('--jobs', type=int, default=multiprocessing.cpu_count())
    parser.add_argument('--game', default=str(DEFAULT_GAME))
    args = parser.parse_args(argv)
    module = load_game(args.game)
    experiments = _experiments(args.game)
    base = json.loads(args.scenario.read_text(encoding='utf-8-sig'))
    results, failed = {}, []

    def report(name, ok, **numbers):
        results[name] = dict(passed=ok, **numbers)
        print(f'{"PASS" if ok else "FAIL"} {name}: ' + ', '.join(f'{k} {v}' for k, v in numbers.items()))
        if not ok:
            failed.append(name)

    pool = multiprocessing.Pool(args.jobs)

    # Degenerate case: one order alone.
    one = dict(base, order_portfolio=[dict(id=1, vessel_type='patrol', arrival_day=1, due_day=200, price_eur=335000)])
    rows = pool.map(_case, [(args.game, one, args.seeds[0], rule, berths) for rule in RULES for berths in (2, 3, 4)])
    days = {orders[0]['delivery_day'] for _, orders in rows}
    report('degenerate', len(days) == 1 and max(days) <= 200, delivery_days=sorted(days))

    # Rule order: three orders whose designs are ready on the same day, for two slipway positions.
    # They arrive so that their design and procurement ends together; the due days, in days of
    # the game's pace after that day, are scaled to the scenario's time scale.
    scale = experiments._read_scenario(base)['time_scale']
    terms = (('yacht', 57, 590000), ('harbor_rib', 44, 87500), ('service', 29, 118000))
    design = {kind: experiments.design_days(experiments.BOAT_TYPES[kind], scale) for kind, _, _ in terms}
    ready = 1 + max(design.values())
    queue = [
        dict(
            id=i,
            vessel_type=kind,
            arrival_day=ready - design[kind],
            due_day=ready + round(days * scale),
            price_eur=price,
        )
        for i, (kind, days, price) in enumerate(terms, 1)
    ]
    three = dict(base, order_portfolio=queue)
    expected = {'fifo': {1, 2}, 'edd': {2, 3}}
    # Least slack at the planning rate: due day less remaining work / rate.
    game = experiments.ExperimentalYard(experiments._read_scenario(three), args.seeds[0], {1: 1, 2: 1, 3: 1})
    slack = {
        o['id']: o['due_day']
        - sum(s['effort'] for s in game.project_stages(dict(type=o['vessel_type']))) / game.PLANNING_RATE
        for o in queue
    }
    expected['slack'] = set(sorted(slack, key=lambda i: (slack[i], i))[:2])
    admitted = {}
    for rule in RULES:
        _, orders = _case((args.game, three, args.seeds[0], rule, 2))
        first_day = min(o['accepted_day'] for o in orders)
        admitted[rule] = {o['id'] for o in orders if o['accepted_day'] == first_day}
    report(
        'rule_order',
        all(admitted[r] == expected[r] for r in RULES),
        admitted={r: sorted(v) for r, v in admitted.items()},
        expected={r: sorted(v) for r, v in expected.items()},
        slack={i: round(v, 1) for i, v in slack.items()},
    )

    # Extreme conditions on the synthetic weather, whose shares are parameters. The horizon, 200 days
    # at the game's pace, is scaled to the time scale, so that the mixed and calm runs finish.
    synthetic = dict(base, weather_model='synthetic', horizon_days=round(200 * scale))
    tasks = [(args.game, dict(synthetic, weather_probabilities=[0, 0, 1]), seed, 'edd', 3) for seed in args.seeds[:5]]
    windy = pool.map(_case, tasks)
    report(
        'extreme_wind', all(row['delivered'] == 0 for row, _ in windy), delivered=[row['delivered'] for row, _ in windy]
    )
    mixed = pool.map(_case, [(args.game, synthetic, seed, 'edd', 3) for seed in args.seeds])
    calm = pool.map(
        _case, [(args.game, dict(synthetic, weather_probabilities=[1, 0, 0]), seed, 'edd', 3) for seed in args.seeds]
    )
    held = sum(row['crane_wind_wait_job_days'] for row, _ in calm)
    diff = [c['mean_late_days'] - m['mean_late_days'] for (c, _), (m, _) in zip(calm, mixed)]
    worse = sum(d > 1e-9 for d in diff)
    mean_diff = sum(diff) / len(diff)
    half = t95(len(diff)) * (sum((d - mean_diff) ** 2 for d in diff) / (len(diff) - 1)) ** 0.5 / len(diff) ** 0.5
    report(
        'extreme_calm',
        held == 0 and mean_diff - half <= 0,
        wind_held_job_days=held,
        calm_minus_mixed=f'{mean_diff:+.2f} ± {half:.2f}',
        replications_later_when_calm=worse,
        mean_late_mixed=round(sum(m['mean_late_days'] for m, _ in mixed) / len(mixed), 2),
        mean_late_calm=round(sum(c['mean_late_days'] for c, _ in calm) / len(calm), 2),
    )

    # Monotone responses, replication by replication.
    for name, key, values in (
        ('workforce', 'workers', (14, 18, 22)),
        ('productivity', 'stage_productivity', ([0.85] * 4, [1] * 4, [1.15] * 4)),
    ):
        late = []
        for value in values:
            rows = pool.map(_case, [(args.game, dict(base, **{key: value}), seed, 'edd', 3) for seed in args.seeds])
            late.append([row['mean_late_days'] for row, _ in rows])
        rises = sum(late[i + 1][s] > late[i][s] + 1e-9 for i in range(len(values) - 1) for s in range(len(args.seeds)))
        report(
            name,
            rises == 0,
            steps_where_lateness_rose=f'{rises} of {2 * len(args.seeds)}',
            mean_late=[round(sum(x) / len(x), 2) for x in late],
        )
    pool.close()

    write_json(
        args.out / 'results.json',
        dict(version=game_version(module), scenario=args.scenario.name, seeds=args.seeds, tests=results),
    )
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
