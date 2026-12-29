"""Test whether the scheduling study's conclusions survive the uncertainty of its calibration.

Most of the model's parameters are assumptions, and the calibrated time scale ran about a quarter
fast on the held-out build records (paper, Section 6.3). This script asks whether the study's
comparative conclusions depend on where those values really lie. It draws N parameter sets by
Latin hypercube sampling over ranges that cover the calibration's own evidence and the screening
ranges of Section 7.3, and runs the study's nine cases (FIFO, EDD and least slack with two, three
and four berths) for every set twice: in the reduced model of Section 7.2 and with the marine
rules of Section 7.4 switched on, with a sea-trial wave limit drawn from its own range. Each set
has its own seed, so the nine cases and both models of a set share the orders, the productivity
draws and the weather; sets differ in every draw.

Inputs and ranges (uniform):
  time_scale     calendar days per day of the catalogue's pace, 4.7 to 8.25: from the calibrated
                 value to the value that the held-out records' lower bootstrap bound implies
                 (4.7 / 0.57); every duration, lead time and arrival gap scales with it
  weather_loss   multiplier of every weather state's loss of production, 0.5 to 2
  wind_limit     daily maximum gust from which a day counts as strong wind, 40 to 60 km/h
  productivity   every stage's productivity factor, 0.85 to 1.15
  variation      spread of productivity between orders, 0.06 to 0.18
  lead_time      supplier lead times scaled by 0.5 to 2 (study: 2 to 5 days at the game's pace)
  trial_limit    offshore significant wave height from which a sea trial waits, 0.6 to 2.4 m
                 (marine model only; 2.4 m is the game's limit, 0.55 to 0.9 m speed-trial practice)
  season         starting season, spring, summer, autumn or winter
The workforce (18) and the portfolio (the study's 22 orders) stay as in the study: they are
decisions and a scenario, not uncertain inputs, and Sections 7.3 and 7.4 vary them separately.

For each set the script measures, at three berths unless stated: the gap between FIFO and EDD
and between least slack and EDD; whether EDD was the least late rule; the value of a third and of
a fourth berth under EDD; and the cost of the marine rules under EDD (marine minus reduced). It
reports the share of sets in which each conclusion of the study holds, the median and the 5th
and 95th percentiles of each measure, and the Spearman rank correlation of each measure with each
input, which shows what a conclusion depends on.

  python experiments/robustness_ensemble.py results/robustness --sets 200 \\
      --scenario experiments/scenarios/seasonal_scheduling.json
"""

import argparse
import csv
import json
import multiprocessing
import random
import statistics
import sys
from importlib import import_module
from pathlib import Path

from common import DEFAULT_GAME, game_version, load_game, write_json

FACTORS = (
    'time_scale',
    'weather_loss',
    'wind_limit',
    'productivity',
    'variation',
    'lead_time',
    'trial_limit',
    'season',
)
SEASONS = ('spring', 'summer', 'autumn', 'winter')
RULES = ('fifo', 'edd', 'slack')
BERTHS = (2, 3, 4)
MODELS = ('reduced', 'marine')
HORIZON = 3000

_STATE = {}


def values_at(u):
    """The inputs at the unit-scale point u."""
    x = dict(zip(FACTORS, u))
    return dict(
        time_scale=round(4.7 + 3.55 * x['time_scale'], 4),
        weather_loss=round(0.5 + 1.5 * x['weather_loss'], 4),
        wind_limit=round(40 + 20 * x['wind_limit'], 2),
        productivity=round(0.85 + 0.3 * x['productivity'], 4),
        variation=round(0.06 + 0.12 * x['variation'], 4),
        lead_time=round(0.5 + 1.5 * x['lead_time'], 4),
        trial_limit=round(0.6 + 1.8 * x['trial_limit'], 3),
        season=SEASONS[min(3, int(4 * x['season']))],
    )


def scenario_for(base, v, model):
    """The study's scenario with the inputs v, in the reduced or the marine model."""
    lead = v['lead_time']
    scenario = dict(
        base,
        horizon_days=HORIZON,
        time_scale=v['time_scale'],
        weather_loss_scale=v['weather_loss'],
        wind_limits_kmh=[v['wind_limit'], max(75, v['wind_limit'] + 1)],
        stage_productivity=[v['productivity']] * 4,
        productivity_variation=v['variation'],
        supplier_lead_days=[max(1, round(2 * lead)), round(5 * lead)],
        start_season=v['season'],
    )
    if model == 'marine':
        scenario.update(metocean_rules=True, trial_wave_limit_m=v['trial_limit'])
    return scenario


def latin_hypercube(rng, n, k):
    """n points in [0, 1)^k, one in each of the n strata of every coordinate."""
    columns = []
    for _ in range(k):
        strata = list(range(n))
        rng.shuffle(strata)
        columns.append([(s + rng.random()) / n for s in strata])
    return [[columns[j][i] for j in range(k)] for i in range(n)]


def _run(task):
    game_path, base, values, seed, model, rule, berths = task
    if not _STATE:
        module = load_game(game_path)
        _STATE['experiments'] = import_module(module.Game.__module__.split('.')[0] + '.analysis.experiments')
    experiments = _STATE['experiments']
    c = experiments._read_scenario(scenario_for(base, values, model))
    portfolio, productivity, calendar = experiments._experiment_inputs(c, seed)
    row, _ = experiments._simulate_experiment_case(c, seed, portfolio, productivity, calendar, rule, berths)
    return dict(
        outcome=row['outcome'],
        mean_late_days=row['mean_late_days'],
        total_duration_days=row['total_duration_days'],
        slipway_utilization_pct=row['slipway_utilization_pct'],
        trial_weather_wait_days=row.get('trial_weather_wait_days'),
    )


def spearman(x, y):
    """Spearman rank correlation, with average ranks for ties."""

    def ranks(v):
        order = sorted(range(len(v)), key=v.__getitem__)
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for m in range(i, j + 1):
                r[order[m]] = (i + j) / 2
            i = j + 1
        return r

    if len(x) < 3:
        return None
    rx, ry = ranks(x), ranks(y)
    try:
        return round(statistics.correlation(rx, ry), 3)
    except statistics.StatisticsError:
        return None


def describe(values):
    """Median and the 5th and 95th percentiles (the median alone for fewer than two values)."""
    v = sorted(values)
    if len(v) < 2:
        return dict(median=round(v[0], 2) if v else None, p5=None, p95=None)
    q = statistics.quantiles(v, n=20, method='inclusive')
    return dict(median=round(statistics.median(v), 2), p5=round(q[0], 2), p95=round(q[-1], 2))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('out', type=Path, help='directory for runs.csv, sets.csv and summary.json')
    parser.add_argument('--sets', type=int, default=200, help='parameter sets (default 200)')
    parser.add_argument('--seed', type=int, default=1, help='seed of the first set (default 1)')
    parser.add_argument('--scenario', type=Path, required=True, help='scenario JSON, as for --experiment')
    parser.add_argument('--jobs', type=int, default=multiprocessing.cpu_count(), help='worker processes')
    parser.add_argument('--game', default=str(DEFAULT_GAME), help='game launcher or single-file release')
    args = parser.parse_args(argv)
    module = load_game(args.game)
    experiments = import_module(module.Game.__module__.split('.')[0] + '.analysis.experiments')
    base = experiments._read_scenario(json.loads(args.scenario.read_text(encoding='utf-8-sig')))
    rng = random.Random(f'robustness/{args.seed}/{args.sets}')
    points = latin_hypercube(rng, args.sets, len(FACTORS))
    sets = [dict(set=i + 1, seed=args.seed + i, **values_at(u)) for i, u in enumerate(points)]
    keys = [(s['set'], model, rule, berths) for s in sets for model in MODELS for rule in RULES for berths in BERTHS]
    by_set = {s['set']: s for s in sets}
    tasks = [
        (args.game, base, {k: by_set[i][k] for k in FACTORS}, by_set[i]['seed'], model, rule, berths)
        for i, model, rule, berths in keys
    ]
    with multiprocessing.Pool(args.jobs) as pool:
        results = pool.map(_run, tasks, chunksize=1)
    runs = [
        dict(set=i, model=model, rule=rule, berths=berths, **r) for (i, model, rule, berths), r in zip(keys, results)
    ]
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / 'runs.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(runs[0]))
        writer.writeheader()
        writer.writerows(runs)
    late = {(r['set'], r['model'], r['rule'], r['berths']): r for r in runs}
    measures = []
    for s in sets:
        i = s['set']
        row = dict(s)
        for model in MODELS:
            complete = all(late[(i, model, rule, b)]['outcome'] == 'complete' for rule in RULES for b in BERTHS)
            row[f'{model}_complete'] = complete
            if not complete:
                continue
            L = {(rule, b): late[(i, model, rule, b)]['mean_late_days'] for rule in RULES for b in BERTHS}
            row[f'{model}_fifo_minus_edd'] = round(L[('fifo', 3)] - L[('edd', 3)], 3)
            row[f'{model}_slack_minus_edd'] = round(L[('slack', 3)] - L[('edd', 3)], 3)
            row[f'{model}_edd_least_late'] = L[('edd', 3)] <= min(L[('fifo', 3)], L[('slack', 3)])
            row[f'{model}_edd_least_late_all_berths'] = all(
                L[('edd', b)] <= min(L[('fifo', b)], L[('slack', b)]) for b in BERTHS
            )
            row[f'{model}_third_berth'] = round(L[('edd', 3)] - L[('edd', 2)], 3)
            row[f'{model}_fourth_berth'] = round(L[('edd', 4)] - L[('edd', 3)], 3)
            row[f'{model}_edd3_late'] = L[('edd', 3)]
        if row['reduced_complete'] and row['marine_complete']:
            row['marine_cost_edd3'] = round(row['marine_edd3_late'] - row['reduced_edd3_late'], 3)
        measures.append(row)
    with (args.out / 'sets.csv').open('w', newline='', encoding='utf-8') as f:
        fields = sorted({k for r in measures for k in r}, key=lambda k: (k not in sets[0], k))
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(measures)
    summary = {}
    numeric = [f for f in FACTORS if f != 'season']
    for model in MODELS:
        ok = [r for r in measures if r[f'{model}_complete']]
        if not ok:
            continue
        rule_gap = [r[f'{model}_fifo_minus_edd'] for r in ok]
        third = [r[f'{model}_third_berth'] for r in ok]
        summary[model] = dict(
            complete_sets=len(ok),
            fifo_minus_edd=dict(describe(rule_gap), share_positive=round(sum(g > 0 for g in rule_gap) / len(ok), 3)),
            slack_minus_edd=dict(
                describe([r[f'{model}_slack_minus_edd'] for r in ok]),
                share_positive=round(sum(r[f'{model}_slack_minus_edd'] > 0 for r in ok) / len(ok), 3),
            ),
            edd_least_late=round(sum(r[f'{model}_edd_least_late'] for r in ok) / len(ok), 3),
            edd_least_late_all_berths=round(sum(r[f'{model}_edd_least_late_all_berths'] for r in ok) / len(ok), 3),
            third_berth=dict(
                describe(third),
                share_within_1_day=round(sum(abs(t) < 1 for t in third) / len(ok), 3),
                share_below_tenth_of_rule_gap=round(
                    sum(abs(t) < 0.1 * abs(g) for t, g in zip(third, rule_gap)) / len(ok), 3
                ),
            ),
            fourth_berth=describe([r[f'{model}_fourth_berth'] for r in ok]),
            rank_correlations={
                measure: {f: spearman([r[f] for r in ok], [r[f'{model}_{measure}'] for r in ok]) for f in numeric}
                for measure in ('fifo_minus_edd', 'third_berth', 'edd3_late')
            },
        )
    both = [r for r in measures if 'marine_cost_edd3' in r]
    if both:
        cost = [r['marine_cost_edd3'] for r in both]
        bins = ((0.6, 1.2), (1.2, 1.8), (1.8, 2.41))
        summary['marine_cost'] = dict(
            sets=len(both),
            edd3=describe(cost),
            share_below_rule_gap=round(sum(c < r['reduced_fifo_minus_edd'] for c, r in zip(cost, both)) / len(both), 3),
            by_trial_limit={
                f'{lo}-{min(hi, 2.4)} m': dict(
                    sets=len(mine),
                    **describe([r['marine_cost_edd3'] for r in mine]),
                    share_below_rule_gap=round(
                        sum(r['marine_cost_edd3'] < r['reduced_fifo_minus_edd'] for r in mine) / len(mine), 3
                    ),
                )
                for lo, hi in bins
                if len(mine := [r for r in both if lo <= r['trial_limit'] < hi]) >= 3
            },
            rank_correlations={f: spearman([r[f] for r in both], cost) for f in numeric},
        )
    outcomes = {}
    for r in runs:
        outcomes[f'{r["model"]}/{r["outcome"]}'] = outcomes.get(f'{r["model"]}/{r["outcome"]}', 0) + 1
    write_json(
        args.out / 'summary.json',
        dict(
            version=game_version(module),
            scenario=args.scenario.name,
            sets=args.sets,
            first_seed=args.seed,
            horizon_days=HORIZON,
            outcomes=outcomes,
            results=summary,
        ),
    )
    print(json.dumps(dict(outcomes=outcomes, results=summary), indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
