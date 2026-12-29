"""The replay of Y1 within periods; exploratory and post hoc, not a validation.

Each folder is the output of one run of replay_yard.py (score.json and hulls.csv). The scored hulls are split by the
date their contract was announced (the replay's start plus the hull's arrival day), before 2021 and from 2021, and
replay_yard.py's measures are computed within each period: the median ratio of simulated to reported
contract-to-delivery period with its bootstrap interval, the share within a factor 1.5 and the Spearman correlation,
for the replay and for the one-order prediction, with the median reported and simulated periods.

  python experiments/calibration/replay_periods.py results/replay_periods.json results/replay/w18_s2 \\
    results/replay/w24_s2 results/replay/w30_s2
"""

import argparse
import csv
import datetime as dt
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_open_data import agreement

SPLIT = dt.date(2021, 1, 1)


def _measures(rows, key):
    if len(rows) < 3:
        return dict(n=len(rows))
    model = [float(r[key]) for r in rows]
    observed = [float(r['observed_contract_to_delivery']) for r in rows]
    m = agreement(model, observed)
    return dict(
        n=m['n'],
        median_ratio=round(m['median_ratio'], 2),
        median_ratio_ci95=[round(x, 2) for x in m['median_ratio_ci95']],
        share_within_factor_1_5=round(m['share_within_factor_1_5'], 2),
        spearman=round(m['spearman'], 2) if m['spearman'] is not None else None,
        median_reported_days=round(statistics.median(observed)),
        median_simulated_days=round(statistics.median(model)),
    )


def summarise(folder):
    score = json.loads((folder / 'score.json').read_text(encoding='utf-8'))
    start = dt.date.fromisoformat(score['start'])
    with open(folder / 'hulls.csv', encoding='utf-8') as fh:
        rows = [r for r in csv.DictReader(fh) if r['scored'] == 'True']
    for r in rows:
        r['contract'] = start + dt.timedelta(days=int(r['arrival_day']) - 1)
    periods = {
        'all': rows,
        'announced_before_2021': [r for r in rows if r['contract'] < SPLIT],
        'announced_from_2021': [r for r in rows if r['contract'] >= SPLIT],
    }
    return dict(
        folder=folder.name,
        yard_workers=score.get('yard_workers', 18),
        slipways=score['slipways'],
        rule=score['rule'],
        periods={
            name: dict(
                replay=_measures(subset, 'simulated_contract_to_delivery'),
                one_order=_measures(subset, 'one_order_contract_to_delivery'),
                hulls=[r['record_id'] for r in subset],
            )
            for name, subset in periods.items()
        },
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('output', type=Path)
    parser.add_argument('folders', type=Path, nargs='+')
    args = parser.parse_args(argv)
    out = dict(protocol='PROTOCOL.md, decision 33 (exploratory)', split=SPLIT.isoformat())
    out['replays'] = [summarise(folder) for folder in args.folders]
    args.output.write_text(json.dumps(out, indent=2), encoding='utf-8')
    for r in out['replays']:
        for name, p in r['periods'].items():
            print(r['folder'], name, p['replay'], '| one order:', p['one_order'].get('median_ratio'))


if __name__ == '__main__':
    main()
