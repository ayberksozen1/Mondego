"""A third berth against a third slipway position with its fabrication station, by sea-trial limit.

For each limit the script reads the two-slipway runs (layouts A and B: EDD at two and three berths) and the
three-slipway runs (C and D: EDD at two and three berths), as `src/mondego.py --experiment` writes them
(SEASON/experiment_*/runs.csv and orders.csv). Each seed's mean tardiness (an order undelivered at the horizon counted
as late until it) is averaged over the four starting seasons, and the layouts are compared seed by seed with a 95 % t
interval over the seeds. Primary: C - B. Descriptive: B - A, C - A, D - A, D - B, D - C, and each layout's mean berth
and slipway occupancy and the trials' weather waits; and the interaction (D - C) - (B - A), how much more a third
berth saves with three slipway positions than with two.

  python experiments/capacity_layouts.py OUT.json LIMIT:TWO_SLIPWAY_FOLDER:THREE_SLIPWAY_FOLDER [...]
"""

import argparse
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from censored_tardiness import censored, ci, load

LAYOUTS = {'A': ('two', '2'), 'B': ('two', '3'), 'C': ('three', '2'), 'D': ('three', '3')}
COMPARISONS = (('C', 'B'), ('B', 'A'), ('C', 'A'), ('D', 'A'), ('D', 'B'), ('D', 'C'))
DESCRIPTIVE = ('berth_utilization_pct', 'slipway_utilization_pct', 'trial_weather_wait_days')


def per_seed(runs, orders, horizon, berths):
    seasons = sorted({k[0] for k in runs})
    seeds = sorted({k[1] for k in runs}, key=int)
    return {sd: st.fmean(censored(orders[(s, sd, 'edd', berths)], horizon) for s in seasons) for sd in seeds}


def means(runs, berths):
    rows = [r for k, r in runs.items() if k[2] == 'edd' and k[3] == berths]
    out = {m: round(st.fmean(float(r[m]) for r in rows), 2) for m in DESCRIPTIVE}
    out['complete_runs'] = [sum(r['outcome'] == 'complete' for r in rows), len(rows)]
    return out


def limit_summary(two, three):
    data = {'two': load(two), 'three': load(three)}
    tardiness, descriptive = {}, {}
    for layout, (folder, berths) in LAYOUTS.items():
        runs, orders, horizon = data[folder]
        tardiness[layout] = per_seed(runs, orders, horizon, berths)
        descriptive[layout] = means(runs, berths)
    seeds = sorted(set.intersection(*(set(t) for t in tardiness.values())), key=int)
    return dict(
        seeds=len(seeds),
        mean_tardiness={k: round(st.fmean(v[sd] for sd in seeds), 2) for k, v in tardiness.items()},
        differences={f'{a}-{b}': ci([tardiness[a][sd] - tardiness[b][sd] for sd in seeds]) for a, b in COMPARISONS},
        interaction_DC_minus_BA=ci(
            [(tardiness['D'][sd] - tardiness['C'][sd]) - (tardiness['B'][sd] - tardiness['A'][sd]) for sd in seeds]
        ),
        descriptive=descriptive,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('out', type=Path)
    parser.add_argument('limits', nargs='+', help='LIMIT:TWO_SLIPWAY_FOLDER:THREE_SLIPWAY_FOLDER')
    args = parser.parse_args(argv)
    report = {}
    for item in args.limits:
        limit, two, three = item.split(':')
        report[limit] = limit_summary(Path(two), Path(three))
        r = report[limit]
        print(limit, 'C-B', r['differences']['C-B'], 'B-A', r['differences']['B-A'], 'C-A', r['differences']['C-A'])
    args.out.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
