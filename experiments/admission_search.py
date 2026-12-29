"""How far the dispatching rules are from the best admission order: a simulated-annealing search.

For each replication, the search looks for the priority list of the 22 orders (served first to last
by the slipway, the crane and the workshops) that gives the least mean lateness, starting from the
EDD order. Each candidate is scored by running the case with the replication's own draws, so the best
list found is clairvoyant: it knows the weather, the productivity draws and the supplier lead times in
advance, which no real rule can. Its lateness is therefore an optimistic bound on what any fixed
priority list could achieve, and the gap to EDD says how much a better rule could gain at most within
this class of policies, on these draws.

Moves swap two orders or move one order to another place in the list; a worse list is accepted with
probability exp(-delta / T), T falling geometrically. The search for each replication has its own
random stream, so the result repeats exactly.

  results.csv     per replication: lateness under FIFO, EDD, least slack and the best list found,
                  the number of evaluations and the best list;
  summary.json    means and paired differences with 95 % intervals over the replications.

  python experiments/admission_search.py results/admission --seeds 1-30 --berths 3 \\
      --scenario experiments/scenarios/seasonal_scheduling.json --start-season spring
"""

import argparse
import csv
import json
import math
import multiprocessing
import random
import statistics
import sys
from importlib import import_module
from pathlib import Path

from common import DEFAULT_GAME, game_version, load_game, seed_list, write_json
from intervals import t95

_STATE = {}


def _experiments(game_path):
    if 'experiments' not in _STATE:
        module = load_game(game_path)
        _STATE['experiments'] = import_module(module.Game.__module__.split('.')[0] + '.analysis.experiments')
    return _STATE['experiments']


def _late(experiments, scenario, seed, rule, berths, order=None):
    c = experiments._read_scenario(dict(scenario, priority_order=order) if order else scenario)
    row, _ = experiments._simulate_experiment_case(c, seed, *experiments._experiment_inputs(c, seed), rule, berths)
    if row['outcome'] != 'complete':
        return math.inf
    return row['mean_late_days']


def search(task):
    game_path, scenario, seed, berths, evaluations = task
    experiments = _experiments(game_path)
    portfolio = experiments._experiment_inputs(experiments._read_scenario(scenario), seed)[0]
    rules = {rule: _late(experiments, scenario, seed, rule, berths) for rule in ('fifo', 'edd', 'slack')}
    current = [j['id'] for j in sorted(portfolio, key=lambda j: (j['due_day'], j['arrival_day'], j['id']))]
    cost = _late(experiments, scenario, seed, 'edd', berths, current)
    best, best_cost = list(current), cost
    rng = random.Random(f'admission-search/{seed}/{berths}')
    t0, t1 = 2.0, 0.05
    for step in range(evaluations):
        temperature = t0 * (t1 / t0) ** (step / max(1, evaluations - 1))
        candidate = list(current)
        i, j = rng.sample(range(len(candidate)), 2)
        if rng.random() < 0.5:
            candidate[i], candidate[j] = candidate[j], candidate[i]
        else:
            candidate.insert(j, candidate.pop(i))
        value = _late(experiments, scenario, seed, 'edd', berths, candidate)
        if value <= cost or rng.random() < math.exp(-(value - cost) / temperature):
            current, cost = candidate, value
            if cost < best_cost:
                best, best_cost = list(current), cost
    return dict(
        seed=seed,
        berths=berths,
        fifo=rules['fifo'],
        edd=rules['edd'],
        slack=rules['slack'],
        edd_list=_late(
            experiments,
            scenario,
            seed,
            'edd',
            berths,
            [j['id'] for j in sorted(portfolio, key=lambda j: (j['due_day'], j['arrival_day'], j['id']))],
        ),
        best=best_cost,
        evaluations=evaluations,
        best_order=' '.join(map(str, best)),
    )


def _ci(values):
    mean = statistics.fmean(values)
    half = t95(len(values)) * statistics.stdev(values) / len(values) ** 0.5 if len(values) > 1 else 0.0
    return [round(mean, 3), round(half, 3)]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('out', type=Path)
    parser.add_argument('--seeds', type=seed_list, default=seed_list('1-30'))
    parser.add_argument('--berths', type=int, default=3, choices=(2, 3, 4))
    parser.add_argument('--evaluations', type=int, default=400)
    parser.add_argument('--scenario', type=Path, required=True)
    parser.add_argument('--start-season', default=None)
    parser.add_argument('--jobs', type=int, default=multiprocessing.cpu_count())
    parser.add_argument('--game', default=str(DEFAULT_GAME))
    args = parser.parse_args(argv)
    module = load_game(args.game)
    scenario = json.loads(args.scenario.read_text(encoding='utf-8-sig'))
    if args.start_season:
        scenario['start_season'] = args.start_season
    tasks = [(args.game, scenario, seed, args.berths, args.evaluations) for seed in args.seeds]
    with multiprocessing.Pool(args.jobs) as pool:
        rows = pool.map(search, tasks)
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / 'results.csv', 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = dict(
        version=game_version(module),
        scenario=args.scenario.name,
        start_season=scenario.get('start_season'),
        berths=args.berths,
        evaluations=args.evaluations,
        replications=len(rows),
        edd_list_equals_edd=all(abs(r['edd_list'] - r['edd']) < 1e-9 for r in rows),
        mean={k: _ci([r[k] for r in rows]) for k in ('fifo', 'edd', 'slack', 'best')},
        best_minus_edd=_ci([r['best'] - r['edd'] for r in rows]),
        best_minus_edd_pct=round(
            100 * statistics.fmean(r['best'] - r['edd'] for r in rows) / statistics.fmean(r['edd'] for r in rows), 2
        ),
        slack_minus_edd=_ci([r['slack'] - r['edd'] for r in rows]),
    )
    write_json(args.out / 'summary.json', summary)
    print(json.dumps({k: v for k, v in summary.items() if k != 'version'}, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
