"""The measures of several replays of builder Y1, side by side.

For each run folder written by replay_yard.py it reads score.json and hulls.csv and reports, for the scored hulls and
for those whose start and end are both stated events (no announcement or report date): their number, the median ratio
with its bootstrap interval, the share within a factor 1.5, the Spearman correlation, the mean absolute error and the
root mean square error in days, and the hulls left undelivered at the horizon in at least one replication.

  python experiments/calibration/y1_event_summary.py OUT.json NAME=RUN_DIR [NAME=RUN_DIR ...] [--hulls ID,ID,...]

With --hulls the measures are also computed for those scored hulls alone (for a run that scores more), with the same
bootstrap interval.
"""

import csv
import json
import math
import statistics
import sys
from pathlib import Path

from compare_open_data import agreement


def mean_absolute_error(rows, digits=1):
    """The mean absolute error in days, rounded to digits (None: unrounded, for a table that rounds once)."""
    errors = [abs(float(r['simulated_contract_to_delivery']) - float(r['observed_contract_to_delivery'])) for r in rows]
    if not errors:
        return None
    value = statistics.fmean(errors)
    return value if digits is None else round(value, digits)


def root_mean_square_error(rows, digits=1):
    """The root mean square error in days, from the same per-hull values as the mean absolute error."""
    errors = [float(r['simulated_contract_to_delivery']) - float(r['observed_contract_to_delivery']) for r in rows]
    if not errors:
        return None
    value = math.sqrt(statistics.fmean(e * e for e in errors))
    return value if digits is None else round(value, digits)


def subset_measures(rows, ids, error_digits=1):
    """The measures for the scored hulls named in ids, every one of which must be present and scored."""
    missing = set(ids) - {r['record_id'] for r in rows}
    if missing:
        raise ValueError(f'hulls not scored in this run: {", ".join(sorted(missing))}')
    rows = [r for r in rows if r['record_id'] in ids]
    model = [float(r['simulated_contract_to_delivery']) for r in rows]
    observed = [float(r['observed_contract_to_delivery']) for r in rows]
    m = agreement(model, observed)
    return dict(
        n=m['n'],
        median_ratio=round(m['median_ratio'], 2),
        median_ratio_ci95=[round(x, 2) for x in m['median_ratio_ci95']],
        within_1_5=round(m['share_within_factor_1_5'], 2),
        spearman=round(m['spearman'], 2),
        mean_absolute_error_days=mean_absolute_error(rows, error_digits),
        root_mean_square_error_days=root_mean_square_error(rows, error_digits),
        undelivered=sum(int(r['undelivered_runs']) > 0 for r in rows),
        agreement=0.8 <= m['median_ratio'] <= 1.25 and m['spearman'] >= 0.5,
    )


def summarise(run_dir, ids=None):
    run_dir = Path(run_dir)
    score = json.loads((run_dir / 'score.json').read_text())
    with open(run_dir / 'hulls.csv', newline='', encoding='utf-8') as handle:
        hulls = [h for h in csv.DictReader(handle) if h['scored'] == 'True']
    out = dict(start=score['start'], scored_hulls=score['scored_hulls'])
    for label, key, rows in (
        ('all', 'all', hulls),
        ('stated_dates_only', 'stated_dates_only', [h for h in hulls if h['announced'] == 'False']),
    ):
        entry = score['scores'][key]
        if 'replay' not in entry:
            out[label] = dict(n=entry['n'])
            continue
        replay = entry['replay']
        out[label] = dict(
            n=replay['n'],
            median_ratio=round(replay['median_ratio'], 2),
            median_ratio_ci95=[round(x, 2) for x in replay['median_ratio_ci95']],
            within_1_5=round(replay['share_within_factor_1_5'], 2),
            spearman=round(replay['spearman'], 2),
            mean_absolute_error_days=mean_absolute_error(rows),
            root_mean_square_error_days=root_mean_square_error(rows),
            undelivered=entry['not_delivered_in_horizon'],
            agreement=replay['agreement'],
        )
    if ids:
        out['named_hulls'] = subset_measures(hulls, ids)
    return out


def main(out_path, *runs):
    ids = None
    if '--hulls' in runs:
        i = runs.index('--hulls')
        ids = set(runs[i + 1].split(','))
        runs = runs[:i] + runs[i + 2 :]
    result = {}
    for item in runs:
        name, run_dir = item.split('=', 1)
        result[name] = summarise(run_dir, ids)
    Path(out_path).write_text(json.dumps(result, indent=1) + '\n')
    for name, entry in result.items():
        a = entry['all']
        print(
            f'{name:20s} n={a.get("n")} ratio={a.get("median_ratio")} {a.get("median_ratio_ci95")} '
            f'within1.5={a.get("within_1_5")} rho={a.get("spearman")} MAE={a.get("mean_absolute_error_days")} '
            f'RMSE={a.get("root_mean_square_error_days")} '
            f'undelivered={a.get("undelivered")} | stated-only n={entry["stated_dates_only"].get("n")}'
        )
        if 'named_hulls' in entry:
            b = entry['named_hulls']
            print(
                f'{"":20s} named n={b["n"]} ratio={b["median_ratio"]} {b["median_ratio_ci95"]} '
                f'within1.5={b["within_1_5"]} rho={b["spearman"]} MAE={b["mean_absolute_error_days"]} '
                f'RMSE={b["root_mean_square_error_days"]} '
                f'undelivered={b["undelivered"]} agreement={b["agreement"]}'
            )


if __name__ == '__main__':
    main(*sys.argv[1:])
