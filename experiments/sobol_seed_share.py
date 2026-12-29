"""The seeds' share of the variance in the Sobol design of the scheduling experiment (PROTOCOL.md, entry 63).

In sobol_indices.py each base sample and its recombinations share one seed, so the seeds add to the variance of the
output and to no input's index. This script measures that part directly: the first POINTS base samples of the
stored design are each run with all 30 seeds, and the variance over the seeds, pooled over the points, is set
against the variance of the design's outputs.

  python experiments/sobol_seed_share.py results/sobol/results.csv OUT.json \\
      --scenario experiments/scenarios/seasonal_scheduling.json --rule edd --berths 3
"""

import argparse
import csv
import json
import multiprocessing
import statistics as st
from importlib import import_module
from pathlib import Path

from common import DEFAULT_GAME, load_game
from sobol_indices import INPUTS, _run

OUTPUT, SEEDS = 'mean_late_days', range(1, 31)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('results', type=Path, help='results.csv of sobol_indices.py')
    parser.add_argument('out', type=Path)
    parser.add_argument('--scenario', type=Path, required=True)
    parser.add_argument('--rule', default='edd')
    parser.add_argument('--berths', type=int, default=3)
    parser.add_argument('--points', type=int, default=16, help='base samples run with every seed')
    parser.add_argument('--jobs', type=int, default=multiprocessing.cpu_count())
    parser.add_argument('--game', default=str(DEFAULT_GAME))
    args = parser.parse_args(argv)
    with open(args.results, newline='', encoding='utf-8') as f:
        stored = list(csv.DictReader(f))
    per_base = len(INPUTS) + 2
    points = [stored[i * per_base] for i in range(args.points)]
    module = load_game(args.game)
    experiments = import_module(module.Game.__module__.split('.')[0] + '.analysis.experiments')
    base = experiments._read_scenario(json.loads(args.scenario.read_text(encoding='utf-8-sig')))
    tasks = [
        (args.game, base, [float(p[k]) for k in INPUTS], seed, args.rule, args.berths) for p in points for seed in SEEDS
    ]
    with multiprocessing.Pool(args.jobs) as pool:
        rows = pool.map(_run, tasks)
    values = [[rows[i * len(SEEDS) + j][OUTPUT] for j in range(len(SEEDS))] for i in range(args.points)]
    # The run with a point's own seed must give the stored output again.
    repeated = all(abs(values[i][int(p['seed']) - 1] - float(p[OUTPUT])) < 1e-9 for i, p in enumerate(points))
    within = [st.variance(v) for v in values]
    total = st.variance(float(r[OUTPUT]) for r in stored)
    report = dict(
        output=OUTPUT,
        points=args.points,
        seeds=len(SEEDS),
        runs=len(rows),
        stored_runs_repeat=repeated,
        variance_of_design=round(total, 2),
        variance_over_seeds_pooled=round(st.fmean(within), 2),
        variance_over_seeds_range=[round(min(within), 2), round(max(within), 2)],
        seeds_share=round(st.fmean(within) / total, 3),
        point_means=[round(st.fmean(v), 1) for v in values],
    )
    args.out.write_text(json.dumps(report, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
