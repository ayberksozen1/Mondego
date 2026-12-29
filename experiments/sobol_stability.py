"""Stability of the Sobol indices of the scheduling experiment over the number of base samples.

Reads the results.csv that sobol_indices.py writes (one row per run, in the order of the Saltelli design: each base
sample's block of k + 2 runs, k = 6 inputs) and computes the first-order (S1) and total (ST) indices of one output
again from the first 64, 128, ... base samples, beside the full design, with SALib's 95 % bootstrap half-widths and
the sums of the indices. No runs are made.

  python experiments/sobol_stability.py results/sobol/results.csv OUT.json --sizes 64 128 256
"""

import argparse
import csv
import json
from pathlib import Path

INPUTS = ('workers', 'productivity', 'variation', 'lead_time', 'wind_days', 'rain_days')


def main(argv=None):
    import numpy as np
    from SALib.analyze import sobol

    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('results', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--output', default='mean_late_days', choices=('mean_late_days', 'project_margin_eur'))
    parser.add_argument('--sizes', type=int, nargs='+', default=[64, 128, 256])
    args = parser.parse_args(argv)
    with open(args.results, encoding='utf-8-sig') as fh:
        rows = list(csv.DictReader(fh))
    per_base = len(INPUTS) + 2
    problem = dict(num_vars=len(INPUTS), names=list(INPUTS), bounds=[[0.0, 1.0]] * len(INPUTS))
    report = {'results': str(args.results), 'output': args.output, 'runs': len(rows), 'sizes': {}}
    for n in args.sizes:
        if n * per_base > len(rows):
            raise SystemExit(f'{n} base samples need {n * per_base} runs; the file has {len(rows)}')
        y = np.array([float(r[args.output]) for r in rows[: n * per_base]])
        result = sobol.analyze(problem, y, calc_second_order=False, seed=2026)
        indices = {
            name: dict(
                S1=round(float(result['S1'][i]), 4),
                S1_conf=round(float(result['S1_conf'][i]), 4),
                ST=round(float(result['ST'][i]), 4),
                ST_conf=round(float(result['ST_conf'][i]), 4),
            )
            for i, name in enumerate(INPUTS)
        }
        report['sizes'][str(n)] = dict(
            runs=n * per_base,
            seeds=sorted({int(r['seed']) for r in rows[: n * per_base]}),
            indices=indices,
            sum_S1=round(float(sum(result['S1'])), 3),
            sum_ST=round(float(sum(result['ST'])), 3),
        )
    args.out.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    for n, entry in report['sizes'].items():
        top = {k: (v['S1'], v['ST']) for k, v in entry['indices'].items() if k in ('workers', 'productivity')}
        print(n, entry['runs'], 'sum S1', entry['sum_S1'], 'sum ST', entry['sum_ST'], top)


if __name__ == '__main__':
    main()
