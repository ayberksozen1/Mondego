"""Fit the simulation ruleset's work-content factor of every new-build design.

A design's factor multiplies the work of every stage of a new build offered under the simulation ruleset. The
target is the build part of the design's quoted period, `duration` x time scale x (1 - DESIGN_SHARE): a build
alone in the yard of the seasonal scheduling study (EDD, two berths, seeds 1 to 5, the crew limit) should take
that long, as its median from admission to delivery (`model_build_times.measure`). Starting from 1, each round
sets f <- f x target / median, rounded to 0.01, for the designs still more than 3 % from their target, for at most
8 rounds. A design the study yard cannot build takes the factor of the measured design of the same role and hull
material nearest in log length, or of the measured design nearest in log length if there is none.

  fit.json      per design: target, factor, last median, rounds, converged or not, source of a borrowed factor
  factors.py    the SIMULATION_WORK_FACTORS literal for catalogs/calibration.py

  python experiments/calibration/fit_work_content.py results/work_content_fit [--workers 4]
"""

import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from model_build_times import SCENARIO, measure  # noqa: E402

from common import DEFAULT_GAME, game_version, load_game, seed_list, write_json  # noqa: E402

TOLERANCE = 0.03
# Long enough for the largest buildable design's design days and fitted build (about 700 days in all).
HORIZON_DAYS = 2000
ROUNDS = 8
SEEDS = seed_list('1-5')
_STATE = {}


def _packages(game):
    module = load_game(game)
    package = module.Game.__module__.split('.')[0]
    return {
        name: __import__(f'{package}.{path}', fromlist=['x'])
        for name, path in (
            ('experiments', 'analysis.experiments'),
            ('vessels', 'catalogs.vessels'),
            ('scheduling', 'catalogs.scheduling'),
            ('calibration', 'catalogs.calibration'),
        )
    } | {'module': module}


def _initialise(game):
    _STATE.update(_packages(game))


def _measure(task):
    """The median build days of one design alone in the study yard with the given factor, or None."""
    design, factor = task
    p = _STATE
    p['calibration'].SIMULATION_WORK_FACTORS.clear()
    p['calibration'].SIMULATION_WORK_FACTORS[design] = factor
    base = json.loads(SCENARIO.read_text())
    base['ruleset'] = 'simulation'
    try:
        hours = p['scheduling'].CRANE_SHIFT_HOURS['normal']
        row = measure(p['experiments'], p['vessels'], design, SEEDS, base, hours, HORIZON_DAYS)
    except (RuntimeError, ValueError) as error:
        return design, None, str(error)
    return design, row, None


def _borrow(design, measured, vessels):
    """The measured design whose factor a design the study yard cannot build takes."""
    boat = vessels.BOAT_TYPES[design]

    def distance(other):
        return abs(math.log(vessels.BOAT_TYPES[other]['length'] / boat['length']))

    same = [
        d
        for d in measured
        if vessels.vessel_role(d) == vessels.vessel_role(design)
        and vessels.BOAT_TYPES[d]['hull_material'] == boat['hull_material']
    ]
    return min(same or measured, key=lambda d: (distance(d), d))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('output', type=Path)
    parser.add_argument('--game', type=Path, default=DEFAULT_GAME)
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args(argv)
    game = args.game.resolve()
    p = _packages(game)
    vessels, calibration = p['vessels'], p['calibration']
    scenario = json.loads(SCENARIO.read_text())
    time_scale = scenario.get('time_scale', calibration.RESEARCH_TIME_SCALE)
    targets = {d: b['duration'] * time_scale * (1 - calibration.DESIGN_SHARE) for d, b in vessels.BOAT_TYPES.items()}
    factors = dict.fromkeys(vessels.BOAT_TYPES, 1.0)
    fit, unbuildable = {}, {}
    pending = sorted(vessels.BOAT_TYPES, key=lambda d: vessels.BOAT_TYPES[d]['length'])
    with ProcessPoolExecutor(max_workers=args.workers, initializer=_initialise, initargs=(game,)) as pool:
        for round_number in range(1, ROUNDS + 1):
            results = list(pool.map(_measure, [(d, factors[d]) for d in pending]))
            still = []
            for design, row, error in results:
                if row is None:
                    unbuildable[design] = error
                    continue
                median = row['build_days_median']
                gap = median / targets[design] - 1
                fit[design] = dict(
                    target_days=round(targets[design], 1),
                    factor=factors[design],
                    median_days=median,
                    gap=round(gap, 4),
                    rounds=round_number,
                    converged=abs(gap) <= TOLERANCE,
                    person_hours=row['person_hours_mean'],
                    crew=row['crew_mean'],
                    length_m=row['length_m'],
                )
                if abs(gap) > TOLERANCE:
                    factors[design] = round(factors[design] * targets[design] / median, 2)
                    still.append(design)
            print(f'round {round_number}: {len(still)} of {len(fit)} designs outside {TOLERANCE:.0%}', flush=True)
            pending = still
            if not pending:
                break
    measured = sorted(fit)
    for design in sorted(unbuildable):
        source = _borrow(design, measured, vessels)
        fit[design] = dict(
            target_days=round(targets[design], 1),
            factor=fit[source]['factor'],
            borrowed_from=source,
            reason=unbuildable[design],
            length_m=vessels.BOAT_TYPES[design]['length'],
        )
    args.output.mkdir(parents=True, exist_ok=True)
    write_json(
        args.output / 'fit.json',
        dict(
            game_version=game_version(p['module']),
            seeds=SEEDS,
            scenario=SCENARIO.name,
            tolerance=TOLERANCE,
            rounds=ROUNDS,
            hull_crew_per_metre=calibration.HULL_CREW_PER_METRE,
            designs=dict(sorted(fit.items(), key=lambda item: item[1]['length_m'])),
            not_converged=sorted(d for d, r in fit.items() if 'converged' in r and not r['converged']),
        ),
    )
    lines = ['SIMULATION_WORK_FACTORS = {']
    lines += [f"    '{d}': {fit[d]['factor']:.2f}," for d in sorted(fit)]
    lines.append('}')
    (args.output / 'factors.py').write_text('\n'.join(lines) + '\n')
    print(json.dumps({d: r['factor'] for d, r in fit.items()}))


if __name__ == '__main__':
    main()
