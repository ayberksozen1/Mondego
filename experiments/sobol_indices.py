"""Variance-based sensitivity of the scheduling experiment: Sobol first-order and total indices.

The Morris screening (sensitivity_screening.py) ranks eight inputs. This script measures how much of
the variance of mean lateness each of the six inputs that move lateness explains on its own (S1) and
with its interactions (ST), with Saltelli sampling and the Jansen estimators of SALib (Herman and
Usher, 2017). The inputs and their ranges are the screening's: workforce, stage productivity, its
spread between orders, supplier lead times, and the shares of strong-wind and light-rain days, on the
synthetic three-state weather. Wages and material prices change only the margin and are left out.

Each base sample and its recombinations share one seed, so an input's effect is measured on the same
draws; the 30 seeds rotate over the base samples, so the indices average over replications and the
part of the variance that the seeds add shows up as the gap between the sum of S1 and 1. Needs SALib
(pip install SALib).

  results.csv   every run: the inputs, the seed and the result
  indices.json  S1, ST and their 95 % bootstrap intervals, for mean lateness and project margin

  python experiments/sobol_indices.py results/sobol --samples 256 \\
      --scenario experiments/scenarios/seasonal_scheduling.json --rule edd --berths 3
"""

import argparse
import csv
import json
import multiprocessing
import sys
from importlib import import_module
from pathlib import Path

from common import DEFAULT_GAME, game_version, load_game, write_json
from sensitivity_screening import FACTORS as SCREENED
from sensitivity_screening import scenario_at

INPUTS = ('workers', 'productivity', 'variation', 'lead_time', 'wind_days', 'rain_days')
OUTPUTS = ('mean_late_days', 'project_margin_eur')
_STATE = {}


def _run(task):
    game_path, base, u, seed, rule, berths = task
    if not _STATE:
        module = load_game(game_path)
        _STATE['experiments'] = import_module(module.Game.__module__.split('.')[0] + '.analysis.experiments')
    experiments = _STATE['experiments']
    # The screening's mapping, with wages and material prices at their scenario values (unit 0 and 0.5).
    point = dict(zip(SCREENED, (0.0, 0.0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5)))
    point.update(zip(INPUTS, u))
    c = experiments._read_scenario(scenario_at(base, [point[f] for f in SCREENED]))
    row, _ = experiments._simulate_experiment_case(c, seed, *experiments._experiment_inputs(c, seed), rule, berths)
    return {key: row[key] for key in ('outcome', *OUTPUTS)}


def main(argv=None):
    from SALib.analyze import sobol
    from SALib.sample import sobol as sobol_sample

    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('out', type=Path)
    parser.add_argument('--samples', type=int, default=256, help='base samples N (a power of 2); runs = N (k + 2)')
    parser.add_argument('--scenario', type=Path, required=True)
    parser.add_argument('--rule', default='edd', choices=('fifo', 'edd', 'slack'))
    parser.add_argument('--berths', type=int, default=3, choices=(2, 3, 4))
    parser.add_argument('--jobs', type=int, default=multiprocessing.cpu_count())
    parser.add_argument('--game', default=str(DEFAULT_GAME))
    args = parser.parse_args(argv)
    module = load_game(args.game)
    experiments = import_module(module.Game.__module__.split('.')[0] + '.analysis.experiments')
    base = experiments._read_scenario(json.loads(args.scenario.read_text(encoding='utf-8-sig')))
    problem = dict(num_vars=len(INPUTS), names=list(INPUTS), bounds=[[0.0, 1.0]] * len(INPUTS))
    samples = sobol_sample.sample(problem, args.samples, calc_second_order=False, seed=2026)
    per_base = len(INPUTS) + 2
    tasks = [
        (args.game, base, [float(v) for v in u], 1 + (i // per_base) % 30, args.rule, args.berths)
        for i, u in enumerate(samples)
    ]
    with multiprocessing.Pool(args.jobs) as pool:
        rows = pool.map(_run, tasks)
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / 'results.csv', 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow([*INPUTS, 'seed', 'outcome', *OUTPUTS])
        for (_, _, u, seed, _, _), row in zip(tasks, rows):
            writer.writerow([*u, seed, row['outcome'], *(row[k] for k in OUTPUTS)])
    incomplete = sum(row['outcome'] != 'complete' for row in rows)
    import numpy as np

    indices = {}
    for key in OUTPUTS:
        y = np.array([row[key] for row in rows], dtype=float)
        result = sobol.analyze(problem, y, calc_second_order=False, seed=2026)
        indices[key] = {
            name: dict(
                S1=round(float(result['S1'][i]), 4),
                S1_conf=round(float(result['S1_conf'][i]), 4),
                ST=round(float(result['ST'][i]), 4),
                ST_conf=round(float(result['ST_conf'][i]), 4),
            )
            for i, name in enumerate(INPUTS)
        }
    write_json(
        args.out / 'indices.json',
        dict(
            version=game_version(module),
            scenario=args.scenario.name,
            rule=args.rule,
            berths=args.berths,
            base_samples=args.samples,
            runs=len(rows),
            incomplete=incomplete,
            indices=indices,
        ),
    )
    for key in OUTPUTS:
        print(key)
        for name, v in indices[key].items():
            print(f'  {name:13s} S1 {v["S1"]:+.3f} ± {v["S1_conf"]:.3f}   ST {v["ST"]:+.3f} ± {v["ST_conf"]:.3f}')
    print('runs', len(rows), 'incomplete', incomplete)
    return 0


if __name__ == '__main__':
    sys.exit(main())
