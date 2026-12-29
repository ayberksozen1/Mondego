"""Paired differences between two variants of the scheduling study.

Reads two variants' folders (SEASON/experiment_*/runs.csv and orders.csv, as `src/mondego.py --experiment` writes
them), pairs their runs by season, seed, rule and berth count, and reports for each rule and berth count the mean
tardiness of each variant and the paired difference, second minus first, with a 95 % t interval over the seeds
(seasons pooled per seed), together with the slipway use and the fabrication wait job-days of each.

  python experiments/variant_pairs.py OUT.json FIRST_FOLDER SECOND_FOLDER [FIRST SECOND ...]
"""

import argparse
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from censored_tardiness import censored, ci, load

RULES = ('fifo', 'edd', 'slack', 'spt')


def compare(first_folder, second_folder):
    first_runs, first_orders, first_horizon = load(first_folder)
    second_runs, second_orders, second_horizon = load(second_folder)
    keys = sorted(set(first_runs) & set(second_runs))
    if len(keys) != len(first_runs) or len(keys) != len(second_runs):
        raise SystemExit(f'the two variants do not hold the same runs: {first_folder}, {second_folder}')
    first_tard = {k: censored(first_orders[k], first_horizon) for k in keys}
    second_tard = {k: censored(second_orders[k], second_horizon) for k in keys}
    seasons = sorted({k[0] for k in keys}, key=('spring', 'summer', 'autumn', 'winter').index)
    seeds = sorted({k[1] for k in keys}, key=int)
    rules = sorted({k[2] for k in keys}, key=RULES.index)
    berths = sorted({k[3] for k in keys}, key=int)

    def per_seed(tard, rule, b):
        return [st.fmean(tard[(s, sd, rule, b)] for s in seasons) for sd in seeds]

    def mean_of(runs, rule, b, field):
        return round(st.fmean(float(runs[(s, sd, rule, b)][field]) for s in seasons for sd in seeds), 1)

    out = dict(first=str(first_folder), second=str(second_folder), seasons=seasons, seeds=len(seeds), cases={})
    for rule in rules:
        for b in berths:
            x, y = per_seed(first_tard, rule, b), per_seed(second_tard, rule, b)
            out['cases'][f'{rule}_{b}'] = dict(
                first_tardiness=ci(x),
                second_tardiness=ci(y),
                second_minus_first=ci([q - p for p, q in zip(x, y)]),
                slipway_use_pct=[
                    mean_of(first_runs, rule, b, 'slipway_utilization_pct'),
                    mean_of(second_runs, rule, b, 'slipway_utilization_pct'),
                ],
                fabrication_wait_job_days=[
                    mean_of(first_runs, rule, b, 'fabrication_wait_job_days'),
                    mean_of(second_runs, rule, b, 'fabrication_wait_job_days'),
                ],
            )
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('output', type=Path)
    parser.add_argument('folders', type=Path, nargs='+')
    args = parser.parse_args(argv)
    if len(args.folders) % 2:
        parser.error('give the folders in pairs: first, then second')
    result = [compare(a, b) for a, b in zip(args.folders[::2], args.folders[1::2])]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=1) + '\n', encoding='utf-8')
    for r in result:
        print(r['second'], 'minus', r['first'])
        for k, v in r['cases'].items():
            print(
                f'  {k}: {v["first_tardiness"]} -> {v["second_tardiness"]}, difference {v["second_minus_first"]}, '
                f'slipway use {v["slipway_use_pct"]}, fabrication waits {v["fabrication_wait_job_days"]}'
            )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
