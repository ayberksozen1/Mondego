"""The scheduling study under the measured tide of Cascais, paired with the model's tide.

Reads two variants' folders (SEASON/experiment_*/runs.csv and orders.csv, as `src/mondego.py --experiment` writes
them): the scenario under the model's tide and the same scenario with `tide_record`. Runs are paired by season, seed,
rule and berth count. For each rule and berth count it reports, under each tide, the complete runs, the tide's launch
deferrals per run (job-days closed by the tide and job-days the tide's window was taken by another hull), the
sea-trial days held by the tide, the hours aground alongside (drying berths only) and the mean tardiness (an order
not delivered counted as late until the horizon), with a 95 % t interval over the seeds (seasons pooled per seed);
then the paired difference in mean tardiness, measured tide minus model tide, and, under each tide, the effect of a
third and fourth berth under EDD and the cases (replication, season and berth count) in which no rule was less late
than EDD.

  python experiments/tide_record_pairs.py OUT.json MODEL_TIDE_FOLDER MEASURED_TIDE_FOLDER [MODEL MEASURED ...]
"""

import argparse
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from censored_tardiness import censored, ci, load

RULES = ('fifo', 'edd', 'slack', 'spt')
TIDE_MEASURES = ('launch_tide_closed_job_days', 'launch_tide_busy_job_days', 'trial_tide_hold_days')
AGROUND = 'hours_aground_alongside'


def _variant(folder):
    runs, orders, horizon = load(folder)
    tardiness = {k: censored(orders[k], horizon) for k in runs}
    return runs, tardiness


def compare(model_folder, measured_folder):
    model_runs, model_tard = _variant(model_folder)
    measured_runs, measured_tard = _variant(measured_folder)
    keys = sorted(set(model_runs) & set(measured_runs))
    if len(keys) != len(model_runs) or len(keys) != len(measured_runs):
        raise SystemExit(f'the two variants do not hold the same runs: {model_folder}, {measured_folder}')
    seasons = sorted({k[0] for k in keys}, key=('spring', 'summer', 'autumn', 'winter').index)
    seeds = sorted({k[1] for k in keys}, key=int)
    rules = sorted({k[2] for k in keys}, key=RULES.index)
    berths = sorted({k[3] for k in keys}, key=int)

    def per_seed(tard, rule, b):
        return [st.fmean(tard[(s, sd, rule, b)] for s in seasons) for sd in seeds]

    out = dict(model_tide=str(model_folder), measured_tide=str(measured_folder), seasons=seasons, seeds=len(seeds))
    out['cases'] = {}
    for rule in rules:
        for b in berths:
            sel = [(s, sd, rule, b) for s in seasons for sd in seeds]
            entry = {}
            for label, runs, tard in (('model', model_runs, model_tard), ('measured', measured_runs, measured_tard)):
                rows = [runs[k] for k in sel]
                entry[label] = dict(
                    complete_runs=sum(r['outcome'] == 'complete' for r in rows),
                    tardiness=ci(per_seed(tard, rule, b)),
                    **{m: round(st.fmean(float(r[m]) for r in rows), 2) for m in TIDE_MEASURES},
                )
                if AGROUND in rows[0]:
                    entry[label][AGROUND] = round(st.fmean(float(r[AGROUND]) for r in rows), 1)
            entry['measured_minus_model_tardiness'] = ci(
                [q - p for p, q in zip(per_seed(model_tard, rule, b), per_seed(measured_tard, rule, b))]
            )
            out['cases'][f'{rule}_{b}'] = entry
    for label, tard in (('model', model_tard), ('measured', measured_tard)):
        summary = {}
        if 'edd' in rules:
            for a, b in (('2', '3'), ('3', '4')):
                if a in berths and b in berths:
                    x, y = per_seed(tard, 'edd', a), per_seed(tard, 'edd', b)
                    summary[f'edd_berth_{a}_to_{b}'] = ci([q - p for p, q in zip(x, y)])
            least = sum(
                tard[(s, sd, 'edd', b)] <= min(tard[(s, sd, r, b)] for r in rules)
                for s in seasons
                for sd in seeds
                for b in berths
            )
            summary.update(edd_least_late=least, cases_total=len(seasons) * len(seeds) * len(berths))
        out[f'{label}_summary'] = summary
    out['identical_runs'] = sum(
        all(model_runs[k][m] == measured_runs[k][m] for m in ('delivered', 'total_duration_days', *TIDE_MEASURES))
        for k in keys
    )
    out['runs'] = len(keys)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('output', type=Path)
    parser.add_argument('folders', type=Path, nargs='+')
    args = parser.parse_args(argv)
    if len(args.folders) % 2:
        parser.error('give the folders in pairs: model tide, then measured tide')
    result = [compare(a, b) for a, b in zip(args.folders[::2], args.folders[1::2])]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=1) + '\n', encoding='utf-8')
    for r in result:
        print(r['measured_tide'])
        for k, v in r['cases'].items():
            print(f'  {k}: model {v["model"]}')
            print(f'  {" " * len(k)}  measured {v["measured"]}  diff {v["measured_minus_model_tardiness"]}')
        print('  model:', r['model_summary'])
        print('  measured:', r['measured_summary'])
        print(f'  identical runs: {r["identical_runs"]} of {r["runs"]}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
