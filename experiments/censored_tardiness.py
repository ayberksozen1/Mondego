"""Delivery, completion and censored tardiness of scheduling variants whose runs may not deliver every order.

A run that reaches the horizon, or runs out of cash, with orders undelivered has a mean lateness that counts only the
orders it delivered, which favours the runs that delivered least. This script reads the variant's folders
(SEASON/experiment_*/runs.csv and orders.csv, as `src/mondego.py --experiment` writes them) and reports, by rule and
berth count:

  complete_runs      runs that delivered every order (of 30 seeds x the seasons present);
  undelivered        mean number of orders undelivered at the end of a run;
  censored_tardiness mean over a run's orders of max(0, D - due day), where D is the delivery day or, for an order
                     not delivered, the horizon (scenario horizon_days): a lower bound on the mean tardiness,
                     with a 95 % t interval over the seeds (seasons pooled per seed);
  trial_weather_wait_days, berth_utilization_pct, slipway_utilization_pct: means over the runs;

and, on the censored tardiness, the effect of a third and a fourth berth under EDD (paired by seed), the cases
(replication, season and berth count) in which no rule was less late than EDD, and how many cases had every rule
deliver every order, with EDD's count among those.

  python experiments/censored_tardiness.py OUT.json results/seasonal_metocean_waves_trial_ittc_hourly [more ...]
"""

import argparse
import csv
import glob
import json
import statistics as st
from pathlib import Path

from intervals import t95

SEASONS = ('spring', 'summer', 'autumn', 'winter')


def ci(values):
    """Mean and half-width of the 95 % t interval."""
    mean = st.fmean(values)
    if len(values) < 2:
        return [round(mean, 2), None]
    return [round(mean, 2), round(t95(len(values)) * st.stdev(values) / len(values) ** 0.5, 2)]


def _one(folder, season, name):
    found = sorted(glob.glob(str(Path(folder) / season / 'experiment_*' / name)))
    if len(found) > 1:
        # Two runs of one season can differ in their options, so none is picked silently.
        raise SystemExit(f'{Path(folder) / season} holds {len(found)} runs; keep one experiment_* folder')
    return found[0] if found else None


def load(folder):
    """Runs and orders of every season present, keyed by (season, seed, rule, berths)."""
    runs, orders, horizon = {}, {}, None
    for season in SEASONS:
        path = _one(folder, season, 'runs.csv')
        if path is None:
            continue
        scenario = json.loads(Path(path).with_name('scenario.json').read_text(encoding='utf-8-sig'))
        horizon = scenario['horizon_days']
        with open(path, encoding='utf-8-sig') as fh:
            for r in csv.DictReader(fh):
                runs[(season, r['seed'], r['rule'], r['berths'])] = r
        with open(_one(folder, season, 'orders.csv'), encoding='utf-8-sig') as fh:
            for o in csv.DictReader(fh):
                orders.setdefault((season, o['seed'], o['rule'], o['berths']), []).append(o)
    return runs, orders, horizon


def censored(order_rows, horizon):
    """Mean tardiness of a run's orders, an undelivered order counted as late until the horizon."""
    late = []
    for o in order_rows:
        end = int(o['delivery_day']) if o['delivery_day'] else horizon
        late.append(max(0, end - int(o['due_day'])))
    return st.fmean(late)


def summarize(folder):
    runs, orders, horizon = load(folder)
    seasons = sorted({k[0] for k in runs}, key=SEASONS.index)
    seeds = sorted({k[1] for k in runs}, key=int)
    rules = sorted({k[2] for k in runs}, key=('fifo', 'edd', 'slack', 'spt').index)
    berths = sorted({k[3] for k in runs}, key=int)
    tard = {k: censored(orders[k], horizon) for k in runs}

    def per_seed(rule, b, values):
        return [st.fmean(values[(s, sd, rule, b)] for s in seasons) for sd in seeds]

    out = dict(folder=str(folder), seasons=seasons, seeds=len(seeds), horizon_days=horizon, cases={})
    for rule in rules:
        for b in berths:
            keys = [(s, sd, rule, b) for s in seasons for sd in seeds]
            rows = [runs[k] for k in keys]
            out['cases'][f'{rule}_{b}'] = dict(
                runs=len(rows),
                complete_runs=sum(r['outcome'] == 'complete' for r in rows),
                outcomes={o: sum(r['outcome'] == o for r in rows) for o in sorted({r['outcome'] for r in rows})},
                undelivered=round(st.fmean(int(r['orders']) - int(r['delivered']) for r in rows), 2),
                censored_tardiness=ci(per_seed(rule, b, tard)),
                trial_weather_wait_days=round(st.fmean(float(r['trial_weather_wait_days']) for r in rows), 1),
                berth_utilization_pct=round(st.fmean(float(r['berth_utilization_pct']) for r in rows), 1),
                slipway_utilization_pct=round(st.fmean(float(r['slipway_utilization_pct']) for r in rows), 1),
            )
    if 'edd' in rules:
        for a, b in (('2', '3'), ('3', '4')):
            if a in berths and b in berths:
                x, y = per_seed('edd', a, tard), per_seed('edd', b, tard)
                out[f'edd_berth_{a}_to_{b}'] = ci([q - p for p, q in zip(x, y)])
        for r in rules:
            if r != 'edd' and '3' in berths:
                x, y = per_seed('edd', '3', tard), per_seed(r, '3', tard)
                out[f'{r}_minus_edd_3'] = ci([q - p for p, q in zip(x, y)])
        least = all_complete = least_complete = 0
        for s in seasons:
            for sd in seeds:
                for b in berths:
                    t = {r: tard[(s, sd, r, b)] for r in rules}
                    least += t['edd'] <= min(t.values())
                    if all(runs[(s, sd, r, b)]['outcome'] == 'complete' for r in rules):
                        all_complete += 1
                        least_complete += t['edd'] <= min(t.values())
        out.update(
            edd_least_late_censored=least,
            cases_total=len(seasons) * len(seeds) * len(berths),
            cases_all_rules_complete=all_complete,
            edd_least_late_where_all_complete=least_complete,
        )
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('output', type=Path)
    parser.add_argument('folders', type=Path, nargs='+')
    args = parser.parse_args(argv)
    result = [summarize(f) for f in args.folders]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=1) + '\n', encoding='utf-8')
    for r in result:
        print(r['folder'])
        for k, v in r['cases'].items():
            print(
                f'  {k}: complete {v["complete_runs"]}/{v["runs"]}, undelivered {v["undelivered"]}, '
                f'censored tardiness {v["censored_tardiness"]}, trial waits {v["trial_weather_wait_days"]}'
            )
        print({k: v for k, v in r.items() if k not in ('cases', 'folder')})
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
