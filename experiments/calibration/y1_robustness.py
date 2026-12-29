"""Leave-one-out and a bootstrap interval for the Spearman correlation of the Y1 replays.

For each run folder written by replay_yard.py it reads hulls.csv and, for the scored hulls named with --hulls, reports
the replay's measures with each hull left out in turn (the range of the median ratio and of the Spearman correlation,
and how many of the leave-one-out sets meet the agreement) and a bootstrap interval for the Spearman correlation built
as the interval for the median ratio (2,000 resamples of the hulls with replacement, seed 1, the 50th and 1,950th
sorted values). It runs nothing; it only reads stored results.

  python experiments/calibration/y1_robustness.py OUT.json NAME=RUN_DIR [NAME=RUN_DIR ...] --hulls ID,ID,...
"""

import csv
import json
import random
import statistics
import sys
from pathlib import Path

from compare_open_data import spearman

RESAMPLES = 2000


def read_pairs(run_dir, ids):
    """The (record id, simulated, observed) contract-to-delivery days of the named scored hulls of a run."""
    with open(Path(run_dir) / 'hulls.csv', newline='', encoding='utf-8') as handle:
        rows = [r for r in csv.DictReader(handle) if r['scored'] == 'True' and r['record_id'] in ids]
    if {r['record_id'] for r in rows} != ids:
        raise SystemExit(f'{run_dir}: scored hulls {sorted(r["record_id"] for r in rows)} do not match --hulls')
    return [
        (r['record_id'], float(r['simulated_contract_to_delivery']), float(r['observed_contract_to_delivery']))
        for r in rows
    ]


def measures(pairs):
    model = [m for _, m, _ in pairs]
    observed = [o for _, _, o in pairs]
    ratio = statistics.median(m / o for m, o in zip(model, observed))
    rho = spearman(model, observed)
    return ratio, rho, 0.8 <= ratio <= 1.25 and rho >= 0.5


def spearman_interval(pairs, seed=1):
    rng = random.Random(seed)
    boots = sorted(
        spearman([p[1] for p in sample], [p[2] for p in sample])
        for sample in (rng.choices(pairs, k=len(pairs)) for _ in range(RESAMPLES))
    )
    return [boots[49], boots[1949]]


def robustness(run_dir, ids):
    pairs = read_pairs(run_dir, ids)
    ratio, rho, met = measures(pairs)
    left_out = []
    for i, (record_id, _, _) in enumerate(pairs):
        r, s, m = measures(pairs[:i] + pairs[i + 1 :])
        left_out.append(dict(left_out=record_id, median_ratio=round(r, 3), spearman=round(s, 3), agreement=m))
    return dict(
        n=len(pairs),
        median_ratio=round(ratio, 3),
        spearman=round(rho, 3),
        spearman_ci95=[round(x, 2) for x in spearman_interval(pairs)],
        agreement=met,
        leave_one_out=dict(
            median_ratio_range=[min(x['median_ratio'] for x in left_out), max(x['median_ratio'] for x in left_out)],
            spearman_range=[min(x['spearman'] for x in left_out), max(x['spearman'] for x in left_out)],
            sets_meeting_agreement=sum(x['agreement'] for x in left_out),
            sets=left_out,
        ),
    )


def main(out_path, *runs):
    if '--hulls' not in runs:
        raise SystemExit('--hulls ID,ID,... is required')
    i = runs.index('--hulls')
    ids = set(runs[i + 1].split(','))
    runs = runs[:i] + runs[i + 2 :]
    result = {}
    for item in runs:
        name, run_dir = item.split('=', 1)
        result[name] = robustness(run_dir, ids)
    Path(out_path).write_text(json.dumps(result, indent=1) + '\n')
    for name, e in result.items():
        loo = e['leave_one_out']
        print(
            f'{name:28s} ratio={e["median_ratio"]} rho={e["spearman"]} {e["spearman_ci95"]} '
            f'LOO ratio {loo["median_ratio_range"]} rho {loo["spearman_range"]} met {loo["sets_meeting_agreement"]}/{e["n"]}'
        )


if __name__ == '__main__':
    main(*sys.argv[1:])
