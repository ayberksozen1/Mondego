"""Screen which uncertain inputs of the scheduling experiment move its results (Morris method).

The elementary-effects method of Morris (1991) varies one input at a time along random
trajectories through a grid of p = 4 levels per input. Each trajectory starts at a random grid
point and moves every input once, in random order, by two-thirds of its range (Delta = 2/3 on
the unit scale). The change in a result over one such step is that input's elementary effect.
Over r trajectories, mu* (the mean absolute effect) ranks the inputs by influence and sigma (the
standard deviation of the effects) shows how much an effect depends on the other inputs: an
interaction or a non-linearity. A trajectory uses one seed for all its runs, so the orders, the
productivity draws and the daily weather draws are shared within it and an effect is not
blurred by a new random stream; different trajectories use different seeds. A step counts only
when both of its runs deliver every order, which every run does when the scenario switches the
environmental inspections off, as the paper's scenarios do. With the inspections on, a step's
effect on closure is +1 when it makes the inspectors close the yard, -1 when it avoids a
closure and 0 otherwise. The yard's mean air pollution is screened in both cases.

Inputs and ranges (screening ranges around the scenario's values, not calibrated):
  workers            core workforce, 14 to 22 people (scenario: 18)
  wages              wage policy: normal, improved or premium (scenario: normal); each step
                     raises it one level. Reduced wages are left out: in the experiment they start a
                     strike that no player settles, and the yard delivers nothing.
  productivity       every stage's productivity factor, 0.85 to 1.15 (scenario: 1)
  variation          spread of productivity between orders, 0.06 to 0.18 (scenario: 0.12)
  lead_time          supplier lead times scaled by 0.5 to 2 (scenario: 2 to 5 days)
  wind_days          share of strong-wind days, 0.05 to 0.20 (CERRA: 7.5 % in summer, 19.1 % in winter)
  rain_days          share of light-rain days, 0.10 to 0.26 (scenario: 0.18)
  material_prices    every material price scaled by 0.8 to 1.2
The weather is the experiment's synthetic three-state model, whose shares are parameters; the
seasonal CERRA model has none. Each run simulates one case: one rule and one berth count.

The paper's screening figure (100 trajectories, as in experiments/README.md):
  python experiments/sensitivity_screening.py results/morris --trajectories 100 \\
      --scenario experiments/scenarios/seasonal_scheduling.json --rule edd --berths 3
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

LEVELS = 4
DELTA = LEVELS / (2 * (LEVELS - 1))
WAGES = ('normal', 'improved', 'improved', 'premium')  # one wage level per step
FACTORS = ('workers', 'wages', 'productivity', 'variation', 'lead_time', 'wind_days', 'rain_days', 'material_prices')
OUTPUTS = ('mean_late_days', 'project_margin_eur', 'crane_wind_wait_job_days', 'mean_air_pollution')

_STATE = {}


def scenario_at(base, u):
    """The scenario at the unit-scale point u (one value in [0, 1] per factor)."""
    x = dict(zip(FACTORS, u))
    lead = 0.5 + 1.5 * x['lead_time']
    wind, rain = 0.05 + 0.15 * x['wind_days'], 0.10 + 0.16 * x['rain_days']
    prices = 0.8 + 0.4 * x['material_prices']
    return dict(
        base,
        workers=round(14 + 8 * x['workers']),
        wage_policy=WAGES[round(3 * x['wages'])],
        stage_productivity=[round(0.85 + 0.3 * x['productivity'], 6)] * 4,
        productivity_variation=round(0.06 + 0.12 * x['variation'], 6),
        supplier_lead_days=[max(1, round(2 * lead)), round(5 * lead)],
        weather_model='synthetic',
        weather_probabilities=[1 - wind - rain, rain, wind],
        material_prices={key: value * prices for key, value in base['material_prices'].items()},
    )


def trajectory(rng):
    """One Morris trajectory: k + 1 points, and the factor and direction of each step."""
    point = [rng.randrange(LEVELS) / (LEVELS - 1) for _ in FACTORS]
    points, steps = [list(point)], []
    for i in rng.sample(range(len(FACTORS)), len(FACTORS)):
        sign = 1 if point[i] + DELTA <= 1 + 1e-9 else -1
        point[i] = round(point[i] + sign * DELTA, 9)
        points.append(list(point))
        steps.append((i, sign))
    return points, steps


def _run(task):
    game_path, scenario, u, seed, rule, berths = task
    if not _STATE:
        module = load_game(game_path)
        _STATE['experiments'] = import_module(module.Game.__module__.split('.')[0] + '.analysis.experiments')
    experiments = _STATE['experiments']
    c = experiments._read_scenario(scenario_at(scenario, u))
    portfolio, productivity, calendar = experiments._experiment_inputs(c, seed)
    result, _ = experiments._simulate_experiment_case(c, seed, portfolio, productivity, calendar, rule, berths)
    return {key: result[key] for key in ('outcome', *OUTPUTS)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('out', type=Path, help='directory for runs.csv, effects.csv and summary.json')
    parser.add_argument('--trajectories', type=int, default=50, help='Morris trajectories (default 50)')
    parser.add_argument('--seed', type=int, default=1, help='seed of the first trajectory (default 1)')
    parser.add_argument('--scenario', type=Path, required=True, help='scenario JSON, as for --experiment')
    parser.add_argument('--rule', default='edd', choices=('fifo', 'edd', 'slack'), help='dispatching rule')
    parser.add_argument('--berths', type=int, default=3, choices=(2, 3, 4), help='berths')
    parser.add_argument('--jobs', type=int, default=multiprocessing.cpu_count(), help='worker processes')
    parser.add_argument('--game', default=str(DEFAULT_GAME), help='game launcher or single-file release')
    args = parser.parse_args(argv)
    module = load_game(args.game)
    experiments = import_module(module.Game.__module__.split('.')[0] + '.analysis.experiments')
    base = experiments._read_scenario(json.loads(args.scenario.read_text(encoding='utf-8-sig')))
    rng = random.Random(f'morris/{args.seed}/{args.trajectories}')
    plans = [(args.seed + t, *trajectory(rng)) for t in range(args.trajectories)]
    tasks = [(args.game, base, u, seed, args.rule, args.berths) for seed, points, _ in plans for u in points]
    with multiprocessing.Pool(args.jobs) as pool:
        results = pool.map(_run, tasks)
    args.out.mkdir(parents=True, exist_ok=True)
    runs, effects, at = [], [], 0
    for t, (seed, points, steps) in enumerate(plans):
        rows = results[at : at + len(points)]
        at += len(points)
        for n, (u, row) in enumerate(zip(points, rows)):
            runs.append(dict(trajectory=t + 1, seed=seed, point=n, **dict(zip(FACTORS, u)), **row))
        for n, (i, sign) in enumerate(steps):
            before, after = rows[n], rows[n + 1]
            complete = before['outcome'] == after['outcome'] == 'complete'
            closed = [row['outcome'] == 'environmental_closure' for row in (before, after)]
            effects.append(
                dict(
                    trajectory=t + 1,
                    seed=seed,
                    factor=FACTORS[i],
                    direction=sign,
                    complete=complete,
                    closure=sign * (closed[1] - closed[0]),
                    **{key: sign * (after[key] - before[key]) if complete else None for key in OUTPUTS},
                )
            )
    for name, rows in (('runs.csv', runs), ('effects.csv', effects)):
        with (args.out / name).open('w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    summary = {}
    for factor in FACTORS:
        mine = [e for e in effects if e['factor'] == factor and e['complete']]
        summary[factor] = {
            key: dict(
                mu=round(statistics.fmean(e[key] for e in mine), 4),
                mu_star=round(statistics.fmean(abs(e[key]) for e in mine), 4),
                sigma=round(statistics.stdev(e[key] for e in mine), 4),
            )
            for key in OUTPUTS
        }
        every = [e['closure'] for e in effects if e['factor'] == factor]
        summary[factor]['closure'] = dict(
            mu=round(statistics.fmean(every), 4),
            mu_star=round(statistics.fmean(abs(v) for v in every), 4),
            sigma=round(statistics.stdev(every), 4),
        )
        summary[factor]['steps'] = dict(all=len(every), complete=len(mine))
    outcomes = {}
    for row in runs:
        outcomes[row['outcome']] = outcomes.get(row['outcome'], 0) + 1
    write_json(
        args.out / 'summary.json',
        dict(
            version=game_version(module),
            scenario=args.scenario.name,
            rule=args.rule,
            berths=args.berths,
            trajectories=args.trajectories,
            first_seed=args.seed,
            levels=LEVELS,
            delta=DELTA,
            runs=len(runs),
            outcomes=outcomes,
            effects=summary,
        ),
    )
    for factor, row in sorted(summary.items(), key=lambda item: -item[1]['mean_late_days']['mu_star']):
        print(
            f'{factor:16s} '
            + '  '.join(
                f'{key} mu* {v["mu_star"]:.3g} mu {v["mu"]:.3g} sigma {v["sigma"]:.3g}'
                for key, v in row.items()
                if key != 'steps'
            ),
            row['steps'],
        )
    print('outcomes', outcomes)
    return 0


if __name__ == '__main__':
    sys.exit(main())
