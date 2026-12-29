"""Summarise the capacity sensitivity of the replay of Y1 (exploratory, not a validation).

Each folder is the output of one run of replay_yard.py (score.json and hulls.csv) with --yard-workers W and --slipways
S. For each it reports replay_yard.py's measures on the scored hulls (median ratio of simulated to reported
contract-to-delivery period with its bootstrap interval, share within a factor 1.5, Spearman correlation), the mean
absolute and root-mean-square error in days, the hulls left undelivered in some run, and the slipway use.

  for W in 12 18 24 30; do for S in 2 3; do
    python experiments/calibration/replay_yard.py experiments/data/yard_replay_Y.csv Y1 results/replay/w${W}_s${S} \\
      --ruleset simulation --slipways $S --yard-workers $W
  done; done
  python experiments/calibration/replay_capacity.py results/replay_capacity.json results/replay/w*_s*
"""

import argparse
import csv
import json
import math
import statistics as st
from pathlib import Path


def summarise(folder):
    score = json.loads((folder / 'score.json').read_text(encoding='utf-8'))
    with open(folder / 'hulls.csv', encoding='utf-8') as fh:
        rows = [r for r in csv.DictReader(fh) if r['scored'] == 'True']
    observed = [float(r['observed_contract_to_delivery']) for r in rows]
    simulated = [float(r['simulated_contract_to_delivery']) for r in rows]
    errors = [s - o for s, o in zip(simulated, observed)]
    replay = score['scores']['all']['replay']
    return dict(
        folder=folder.name,
        yard_workers=score.get('yard_workers', 18),
        slipways=score['slipways'],
        scored_hulls=len(rows),
        median_ratio=round(replay['median_ratio'], 2),
        median_ratio_ci95=[round(x, 2) for x in replay['median_ratio_ci95']],
        share_within_factor_1_5=round(replay['share_within_factor_1_5'], 2),
        spearman=round(replay['spearman'], 2),
        mae_days=round(st.fmean(abs(e) for e in errors), 1),
        rmse_days=round(math.sqrt(st.fmean(e * e for e in errors)), 1),
        mean_error_days=round(st.fmean(errors), 1),
        hulls_undelivered_in_some_run=sum(int(r['undelivered_runs']) > 0 for r in rows),
        slipway_utilization_pct=round(score['runs']['slipway_utilization_pct'], 1),
        delivered_median=score['runs']['delivered'],
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('output', type=Path)
    parser.add_argument('folders', type=Path, nargs='+')
    args = parser.parse_args(argv)
    rows = sorted((summarise(f) for f in args.folders), key=lambda r: (r['yard_workers'], r['slipways']))
    args.output.write_text(json.dumps(rows, indent=1) + '\n', encoding='utf-8')
    for r in rows:
        print(
            f'{r["yard_workers"]:>3} workers, {r["slipways"]} slipways: ratio {r["median_ratio"]} '
            f'{r["median_ratio_ci95"]}, within 1.5 {r["share_within_factor_1_5"]}, rho {r["spearman"]}, '
            f'MAE {r["mae_days"]} d, RMSE {r["rmse_days"]} d, bias {r["mean_error_days"]} d, '
            f'undelivered hulls {r["hulls_undelivered_in_some_run"]}, slipway {r["slipway_utilization_pct"]} %'
        )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
