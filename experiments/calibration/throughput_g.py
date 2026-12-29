"""The study yard's output of one lifeboat design in series (descriptive).

Twenty-four hulls of the catalogue design that `replay_yard.match_design` gives for a lifeboat of the stated length
(role "work"; a material only if a source gives it) all arrive on day 1 at the study's yard: two slipway positions,
three berths, 18 workers, the simulation rules, FIFO and EUR 1,000 million. The measure is deliveries per year over
days 366 to 1,825 (years 2 to 5), median and range over the seeds, to be set beside a published rate.

  python experiments/calibration/throughput_g.py OUT.json --length 13.6 [--material composite] [--seeds 1-30]
"""

import argparse
import json
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from replay_yard import OPENING_CASH_EUR, _run_seed, match_design, modules
from validate import catalogue, role_of

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import seed_list

HULLS = 24
WINDOW = (366, 1825)


def series(length, material):
    designs, time_scale, _ = catalogue(modules()['game'])
    hulls = []
    for i in range(1, HULLS + 1):
        record = dict(
            record_id=f'series-{length:g}m-{i:02d}',
            group='A',
            operator='government',
            type_class='sar',
            length_m=str(length),
            hull_material=material or '',
        )
        if role_of(record) != 'work':
            raise ValueError('decision 39 matches a lifeboat in the role "work"')
        m = match_design(record, designs, time_scale)
        hulls.append(
            dict(record=record, id=i, arrival_day=1, due_day=1 + round(m['predicted_contract_to_delivery']), **m)
        )
    return hulls


def busy_rates(runs):
    rates = []
    for run in runs:
        days = sorted(o['delivery_day'] for o in run['orders'] if o['delivery_day'])
        last = min(days[-1], WINDOW[1]) if len(days) == HULLS else WINDOW[1]
        rates.append(sum(1 for d in days if WINDOW[0] <= d <= last) / ((last - WINDOW[0] + 1) / 365))
    return rates


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('output', type=Path)
    parser.add_argument('--length', type=float, required=True)
    parser.add_argument('--material', default='')
    parser.add_argument('--seeds', type=seed_list, default=seed_list('1-30'))
    parser.add_argument('--workers', type=int, default=4, help='worker processes')
    args = parser.parse_args(argv)
    hulls = series(args.length, args.material)
    tasks = [(hulls, 2, 'fifo', s, OPENING_CASH_EUR, None, 'simulation', None, None) for s in args.seeds]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        runs = list(pool.map(_run_seed, tasks))
    years = (WINDOW[1] - WINDOW[0] + 1) / 365
    per_year = [
        sum(1 for o in run['orders'] if o['delivery_day'] and WINDOW[0] <= o['delivery_day'] <= WINDOW[1]) / years
        for run in runs
    ]
    result = dict(
        length_m=args.length,
        material=args.material or None,
        design=hulls[0]['design'],
        factor=round(hulls[0]['factor'], 4),
        one_order_contract_to_delivery=round(hulls[0]['predicted_contract_to_delivery'], 1),
        seeds=len(runs),
        deliveries_per_year_median=round(statistics.median(per_year), 2),
        deliveries_per_year_range=[round(min(per_year), 2), round(max(per_year), 2)],
        # The 24 hulls bound the count: a seed whose last hull is delivered before day 1,825 has nothing left to build.
        seeds_all_delivered_before_window_end=sum(
            1 for run in runs if all(o['delivery_day'] and o['delivery_day'] < WINDOW[1] for o in run['orders'])
        ),
        last_delivery_day_median=statistics.median(
            max((o['delivery_day'] or 10**9) for o in run['orders']) for run in runs
        ),
        # Descriptive: the rate from day 366 to each seed's last delivery, while work remained.
        busy_rate_per_year_median=round(statistics.median(busy_rates(runs)), 2),
        slipway_utilization_pct=round(statistics.median(r['run']['slipway_utilization_pct'] for r in runs), 1),
    )
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=1))


if __name__ == '__main__':
    main()
