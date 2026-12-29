"""Count the crane operations that wind or storms held, by the season of the day they were held.

The scheduling experiment (`mondego.py --experiment`) reports one total of wind-held crane
job-days per case. A case runs for 200 days or more, so that total mixes the seasons. This script
replays the same cases and records, for every shift, which crane operations were ready and
which of them the weather held:

  launch       a hull ready to leave the slipway; held by strong winds or a storm
  engine lift  an engine ready to be lifted aboard at a berth; held by a storm

An operation counts as ready when nothing but the weather stopped it that day. A held operation
is one wind-held job-day, as in the experiment's own total, and the script checks that its daily
counts add up to that total in every case. Each day is assigned to the season of its calendar
day: a seasonal experiment's day 1 is the first day of its starting season.

It reads internal state of the yard: the crane queue that the shift's planning step receives
(`_count_planning_day`). Nothing else changes, so the cases give the same results as
`--experiment` with the same scenario and seeds.

The seasonal scheduling study, as in the paper's figure of wind-held crane operations:
  python experiments/crane_wind_holds.py results/wind_holds --runs 30 --seed 1 \\
      --scenario experiments/scenarios/seasonal_scheduling.json
"""

import argparse
import csv
import json
import multiprocessing
import sys
from importlib import import_module
from pathlib import Path

from common import DEFAULT_GAME, game_version, load_game, write_json

SEASONS = ('spring', 'summer', 'autumn', 'winter')
RULES = ('fifo', 'edd', 'slack')
BERTHS = (2, 3, 4)
FIELDS = ('yard_days', 'launch_ready', 'launch_held', 'lift_ready', 'lift_held')

_STATE = {}


def _setup(game_path):
    """Load the game once per process and install the recording yard."""
    if _STATE:
        return _STATE
    module = load_game(game_path)
    package = module.Game.__module__.split('.')[0]
    experiments = import_module(package + '.analysis.experiments')
    season_of = import_module(package + '.weather').season_date
    log = []

    class RecordingYard(experiments.ExperimentalYard):
        """The experiment's yard, recording the crane queue of every shift."""

        def _count_planning_day(self, candidates, crane_hours, *, crane_operating):
            day = self.day + self.calendar_offset
            row = dict(season=season_of(day)[0], weather=self.weather, day=self.day, **dict.fromkeys(FIELDS[1:], 0))
            for item in candidates:
                kind = 'launch' if item['action'] == 'launch' else 'lift'
                held = crane_operating and item['wind_blocked']
                row[kind + '_ready'] += bool(item['ready'] or held)
                row[kind + '_held'] += bool(held)
            log.append(row)
            return super()._count_planning_day(candidates, crane_hours, crane_operating=crane_operating)

    # _simulate_experiment_case builds its yard from this module-level name.
    experiments.ExperimentalYard = RecordingYard
    _STATE.update(module=module, experiments=experiments, log=log)
    return _STATE


def _replication(task):
    game_path, scenario, start_season, seed = task
    state = _setup(game_path)
    experiments, log = state['experiments'], state['log']
    c = experiments._read_scenario(dict(scenario, start_season=start_season))
    portfolio, productivity, calendar = experiments._experiment_inputs(c, seed)
    rows = []
    for berths in BERTHS:
        for rule in RULES:
            log.clear()
            result, _ = experiments._simulate_experiment_case(c, seed, portfolio, productivity, calendar, rule, berths)
            held = sum(day['launch_held'] + day['lift_held'] for day in log)
            assert held == result['crane_wind_wait_job_days'], (start_season, seed, rule, berths)
            if c['weather_model'] == 'seasonal':
                assert all(day['weather'] == calendar[day['day']]['weather'] for day in log)
            for season in SEASONS:
                days = [day for day in log if day['season'] == season]
                rows.append(
                    dict(
                        start_season=start_season,
                        seed=seed,
                        rule=rule,
                        berths=berths,
                        outcome=result['outcome'],
                        season=season,
                        yard_days=len(days),
                        **{k: sum(day[k] for day in days) for k in FIELDS[1:]},
                    )
                )
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('out', type=Path, help='directory for holds.csv and summary.json')
    parser.add_argument('--runs', type=int, default=30, help='replications per starting season (default 30)')
    parser.add_argument('--seed', type=int, default=1, help='first seed (default 1)')
    parser.add_argument('--scenario', type=Path, required=True, help='scenario JSON, as for --experiment')
    parser.add_argument('--start-seasons', default=','.join(SEASONS), help='comma-separated (default: all four)')
    parser.add_argument('--jobs', type=int, default=multiprocessing.cpu_count(), help='worker processes')
    parser.add_argument('--game', default=str(DEFAULT_GAME), help='game launcher or single-file release')
    args = parser.parse_args(argv)
    scenario = json.loads(args.scenario.read_text(encoding='utf-8-sig'))
    starts = args.start_seasons.split(',')
    if set(starts) - set(SEASONS):
        parser.error('unknown season in --start-seasons')
    tasks = [(args.game, scenario, start, seed) for start in starts for seed in range(args.seed, args.seed + args.runs)]
    with multiprocessing.Pool(args.jobs) as pool:
        rows = [row for chunk in pool.imap(_replication, tasks) for row in chunk]
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / 'holds.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    totals = {season: {k: sum(r[k] for r in rows if r['season'] == season) for k in FIELDS} for season in SEASONS}
    for t in totals.values():
        t['launch_held_pct'] = round(100 * t['launch_held'] / t['launch_ready'], 2) if t['launch_ready'] else None
        t['lift_held_pct'] = round(100 * t['lift_held'] / t['lift_ready'], 2) if t['lift_ready'] else None
        t['held_per_100_days'] = (
            round(100 * (t['launch_held'] + t['lift_held']) / t['yard_days'], 2) if t['yard_days'] else None
        )
    _setup(args.game)
    write_json(
        args.out / 'summary.json',
        dict(
            version=game_version(_STATE['module']),
            scenario=scenario,
            start_seasons=starts,
            first_seed=args.seed,
            runs=args.runs,
            cases=len(rows) // len(SEASONS),
            totals_by_season=totals,
        ),
    )
    for season, t in totals.items():
        print(
            f'{season:7s} days {t["yard_days"]:6d}  launches held {t["launch_held"]:4d}/{t["launch_ready"]:5d} '
            f'({t["launch_held_pct"]} %)  lifts held {t["lift_held"]:3d}/{t["lift_ready"]:5d} ({t["lift_held_pct"]} %)  '
            f'per 100 days {t["held_per_100_days"]}'
        )
    return 0


if __name__ == '__main__':
    sys.exit(main())
