"""The model's build time and labour for every design of the catalogue, one order at a time.

Each design is ordered alone into the yard of the seasonal scheduling study (18 workers, normal shift,
seasonal weather from spring, earliest-due-date rule, two berths), so that no other project competes for the
crew, crane or berths. For each seed the script records the days from acceptance to delivery and the
person-days of production staff assigned to the project, counted on each shift as the payroll charges them.

  build_times.csv   one row per design: role, hull material, length, quoted delivery period, effort,
                    median, minimum and maximum build days, mean person-days and person-hours
  manifest.json     game version, seeds and scenario

  python experiments/calibration/model_build_times.py results/model_build_times --seeds 1-10 \
      [--ruleset simulation [--crew-per-metre 0.54]]

With --ruleset simulation each build takes at most its hull's crew limit.
"""

import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import DEFAULT_GAME, game_version, load_game, seed_list, write_json  # noqa: E402

SCENARIO = HERE.parent / 'scenarios' / 'seasonal_scheduling.json'


def measure(experiments, catalogue, design, seeds, base, shift_hours, horizon_days=730):
    spec = catalogue.BOAT_TYPES[design]
    scenario = dict(base)
    limit = None
    scenario['order_portfolio'] = [
        dict(id=1, vessel_type=design, arrival_day=1, due_day=1 + spec['duration'], price_eur=spec['price'])
    ]
    scenario['horizon_days'] = horizon_days
    scenario['opening_cash_eur'] = 60_000_000
    c = experiments._read_scenario(scenario)
    days, person_days = [], []
    for seed in seeds:
        portfolio, productivity, calendar = experiments._experiment_inputs(c, seed)
        g, _, _ = experiments._set_up_experiment_yard(c, seed, portfolio, productivity, calendar, 'edd', 2)
        if c['ruleset'] == 'simulation':
            limit = g.hull_crew_limit(design)
        counted = {'n': 0}
        wages = g.job_wages

        def counting(job, *, day=None, _wages=wages, _counted=counted, _g=g):
            _, _, assigned = _g._crew_profile(job)
            _counted['n'] += sum(len(tiers) for tiers in assigned.values())
            return _wages(job, day=day)

        g.job_wages = counting
        experiments._run_experiment_days(g, c, portfolio, calendar)
        job = next(j for j in g.completed + g.jobs if j['id'] == 1)
        if not job.get('delivered_day'):
            raise RuntimeError(f'{design} was not delivered within the horizon (seed {seed})')
        days.append(job['delivered_day'] - job['accepted_day'])
        person_days.append(counted['n'])
    mean_pd = statistics.fmean(person_days)
    return dict(
        design=design,
        role=catalogue.vessel_role(design),
        hull_material=spec['hull_material'],
        length_m=spec['length'],
        launch_mass_t=spec['launch_mass_t'],
        price_eur=spec['price'],
        quoted_days=spec['duration'],
        effort_total=round(sum(s['effort'] for s in spec['stages']), 2),
        build_days_median=statistics.median(days),
        build_days_min=min(days),
        build_days_max=max(days),
        person_days_mean=round(mean_pd, 1),
        person_hours_mean=round(mean_pd * shift_hours, 0),
        crew_mean=round(mean_pd / statistics.fmean(days), 1),
        crew_limit=limit if limit is not None else '',
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('output', type=Path)
    parser.add_argument('--seeds', default='1-10')
    parser.add_argument('--game', type=Path, default=DEFAULT_GAME)
    parser.add_argument('--ruleset', choices=('game', 'simulation'), default='game')
    parser.add_argument('--crew-per-metre', type=float, default=None)
    args = parser.parse_args(argv)
    module = load_game(args.game)
    package = module.Game.__module__.split('.')[0]
    experiments = __import__(package + '.analysis.experiments', fromlist=['x'])
    catalogue = __import__(package + '.catalogs.vessels', fromlist=['x'])
    scheduling = __import__(package + '.catalogs.scheduling', fromlist=['x'])
    seeds = seed_list(args.seeds)
    base = json.loads(SCENARIO.read_text())
    base['ruleset'] = args.ruleset
    base['hull_crew_per_metre'] = args.crew_per_metre
    shift_hours = scheduling.CRANE_SHIFT_HOURS['normal']
    rows, skipped = [], {}
    for design in sorted(catalogue.BOAT_TYPES, key=lambda k: catalogue.BOAT_TYPES[k]['length']):
        try:
            rows.append(measure(experiments, catalogue, design, seeds, base, shift_hours))
        except (RuntimeError, ValueError) as error:
            # A design the study yard cannot take: one that needs research first or a larger plant.
            skipped[design] = str(error)
            print(design, 'skipped:', error, flush=True)
            continue
        print(design, rows[-1]['build_days_median'], rows[-1]['person_hours_mean'], flush=True)
    args.output.mkdir(parents=True, exist_ok=True)
    with open(args.output / 'build_times.csv', 'w', newline='') as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    write_json(
        args.output / 'manifest.json',
        dict(
            game_version=game_version(module),
            seeds=seeds,
            scenario=SCENARIO.name,
            rule='edd',
            berths=2,
            ruleset=args.ruleset,
            hull_crew_per_metre=args.crew_per_metre,
            skipped=skipped,
        ),
    )


if __name__ == '__main__':
    main()
