"""Compare the seasonal scheduling study under the simulation ruleset with the game ruleset.

Both folders hold the study's output, one folder per starting season (SEASON/runs.csv and SEASON/orders.csv, or
one experiment_* folder below each season). Runs are paired by seed, rule, berth count and season. For each
ruleset the script reports the mean lateness per order by rule and berth count with a 95 % interval over the
replications (the mean of the seasons present, a replication as the unit), the number of replication, season and
berth cases in which no rule was less late than EDD (ties included), slipway and berth use, the days an order
waits for a slipway position and spends in the yard, and the run length; then the paired difference
simulation minus game for each rule and berth count.

  python experiments/calibration/compare_rulesets.py GAME_DIR SIMULATION_DIR OUT.json [--seasons spring]
"""

import argparse
import csv
import glob
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from intervals import t95

SEASONS = ('spring', 'summer', 'autumn', 'winter')
RULES = ('fifo', 'edd', 'slack')
BERTHS = ('2', '3', '4')


def ci(values):
    # A run that ran out of cash has no run length; its other measures count.
    values = [v for v in values if v is not None]
    mean = st.fmean(values)
    return [round(mean, 2), round(t95(len(values)) * st.stdev(values) / len(values) ** 0.5, 2)]


def _read(folder, season, name):
    found = glob.glob(str(Path(folder) / season / name)) or sorted(glob.glob(str(Path(folder) / season / '*' / name)))
    if not found:
        return None
    if len(found) > 1:
        raise SystemExit(f'{Path(folder) / season} holds {len(found)} runs; keep one experiment_* folder')
    with open(found[0], encoding='utf-8-sig') as fh:
        return list(csv.DictReader(fh))


def load(folder, seasons):
    runs, orders = {}, {}
    for season in seasons:
        rows = _read(folder, season, 'runs.csv')
        if rows is None:
            raise SystemExit(f'{folder}: no runs.csv for {season}')
        runs[season] = {(r['seed'], r['rule'], r['berths']): r for r in rows}
        orders[season] = {}
        for o in _read(folder, season, 'orders.csv'):
            orders[season].setdefault((o['seed'], o['rule'], o['berths']), []).append(o)
    return runs, orders


def per_seed(runs, seasons, rule, berths, key):
    seeds = sorted({k[0] for k in runs[seasons[0]]}, key=int)
    values = [[runs[s][(sd, rule, berths)][key] for s in seasons] for sd in seeds]
    return [None if '' in v else st.fmean(float(x) for x in v) for v in values]


def order_days(orders, seasons, rule, berths):
    """Per seed: mean days an order waited for a slipway position and mean days from admission to delivery."""
    seeds = sorted({k[0] for k in orders[seasons[0]]}, key=int)
    wait, in_yard = [], []
    for sd in seeds:
        rows = [o for s in seasons for o in orders[s][(sd, rule, berths)] if o['accepted_day'] and o['delivery_day']]
        wait.append(st.fmean(int(o['accepted_day']) - int(o['arrival_day']) for o in rows))
        in_yard.append(st.fmean(int(o['delivery_day']) - int(o['accepted_day']) for o in rows))
    return wait, in_yard


def summarize(runs, orders, seasons):
    result = {'cases': {}, 'edd_least_late': 0, 'cases_counted': 0, 'outcomes': {}}
    for season in seasons:
        for (_, rule, berths), row in runs[season].items():
            key = f'{rule}_{berths}_{row["outcome"]}'
            result['outcomes'][key] = result['outcomes'].get(key, 0) + 1
    for rule in RULES:
        for berths in BERTHS:
            wait, in_yard = order_days(orders, seasons, rule, berths)
            result['cases'][f'{rule}_{berths}'] = dict(
                mean_late_days=ci(per_seed(runs, seasons, rule, berths, 'mean_late_days')),
                delivered=ci(per_seed(runs, seasons, rule, berths, 'delivered')),
                total_duration_days=ci(per_seed(runs, seasons, rule, berths, 'total_duration_days')),
                slipway_utilization_pct=ci(per_seed(runs, seasons, rule, berths, 'slipway_utilization_pct')),
                berth_utilization_pct=ci(per_seed(runs, seasons, rule, berths, 'berth_utilization_pct')),
                wait_for_slipway_days=ci(wait),
                admission_to_delivery_days=ci(in_yard),
            )
    for season in seasons:
        for seed, _, berths in {k for k in runs[season] if k[1] == 'edd'}:
            late = {rule: float(runs[season][(seed, rule, berths)]['mean_late_days']) for rule in RULES}
            result['edd_least_late'] += late['edd'] <= min(late.values())
            result['cases_counted'] += 1
    for berths in BERTHS:
        edd, fifo = (per_seed(runs, seasons, r, berths, 'mean_late_days') for r in ('edd', 'fifo'))
        result[f'edd_minus_fifo_{berths}'] = ci(e - f for e, f in zip(edd, fifo))
    for rule in RULES:
        two, three = (per_seed(runs, seasons, rule, b, 'mean_late_days') for b in ('2', '3'))
        result[f'{rule}_third_berth'] = ci(t - w for t, w in zip(three, two))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('game', type=Path)
    parser.add_argument('simulation', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--seasons', nargs='+', choices=SEASONS, default=list(SEASONS))
    args = parser.parse_args(argv)
    seasons = tuple(args.seasons)
    game_runs, game_orders = load(args.game, seasons)
    sim_runs, sim_orders = load(args.simulation, seasons)
    if set(game_runs[seasons[0]]) != set(sim_runs[seasons[0]]):
        raise SystemExit('the two folders do not hold the same seeds, rules and berth counts')
    result = dict(
        seasons=list(seasons),
        game=summarize(game_runs, game_orders, seasons),
        simulation=summarize(sim_runs, sim_orders, seasons),
        simulation_minus_game={},
    )
    for rule in RULES:
        for berths in BERTHS:
            pairs = zip(
                per_seed(sim_runs, seasons, rule, berths, 'mean_late_days'),
                per_seed(game_runs, seasons, rule, berths, 'mean_late_days'),
            )
            result['simulation_minus_game'][f'{rule}_{berths}'] = ci(s - g for s, g in pairs)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=1) + '\n')
    for name in ('game', 'simulation'):
        r = result[name]
        print(
            name,
            'EDD least late',
            r['edd_least_late'],
            'of',
            r['cases_counted'],
            '| late 3 berths fifo/edd/slack',
            *(r['cases'][f'{rule}_3']['mean_late_days'] for rule in RULES),
            '| slipway',
            r['cases']['edd_3']['slipway_utilization_pct'],
        )
    print('simulation - game', result['simulation_minus_game'])


if __name__ == '__main__':
    main()
