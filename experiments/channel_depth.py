"""A channel shallower than the berths, the return of a sea trial and the shift (PROTOCOL.md, entry 57).

Until entry 57 a hull moved in water as deep as its berth. The scenario option channel_shoaling_m makes the water it
moves through, from the launch basin to the port entrance, that much shallower than the berths, and trial_return_tide
asks for water when a sea trial comes back as well. These are parametric cases, not a port's bathymetry.

  python experiments/channel_depth.py --scenarios                 write the scenario files and list them
  python experiments/channel_depth.py --query OUT.json            days without a launch slot or a trial departure,
                                                                  from the model's tide alone, by design and shift
  python experiments/channel_depth.py --compare OUT.json RESULTS  the runs against no shoaling on the same shift

RESULTS holds one folder per scenario (SCENARIO/SEASON/experiment_*).
"""

import argparse
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'calibration'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from nearshore_waves import SCENARIOS

from capacity_ratio import seed_means
from censored_tardiness import ci, load

TEMPLATE = 'seasonal_metocean_waves_hourly_limit075'
SHOALING = (0.0, 0.25, 0.5, 0.75, 1.0)
SHIFTS = {'economy': 6, 'normal': 8, 'intensive': 10}
DEEP_HULLS = ('sailing_yacht_12', 'dock_tug_17')
QUERY_YEARS = 4
# Runs: (shift, shoaling, positions).
RUNS = [('normal', s, 2) for s in SHOALING]
RUNS += [(shift, s, 2) for shift in ('economy', 'intensive') for s in (0.0, 0.75)]
RUNS += [('normal', s, 3) for s in (0.75, 1.0)]
COUNTS = ('trial_weather_wait_days', 'trial_tide_hold_days', 'launch_tide_closed_job_days', 'berth_utilization_pct')


def name(shift, shoaling, positions):
    return f'channel_{round(100 * shoaling):03d}_shift{SHIFTS[shift]}' + ('_slipways3' if positions == 3 else '')


def scenario(shift, shoaling, positions, *, returns=True):
    """The study's yard at 2.4 m under EDD with this shift and shoaling, and the return check."""
    c = json.loads((SCENARIOS / f'{TEMPLATE}.json').read_text(encoding='utf-8'))
    c.update(trial_wave_limit_m=2.4, rules=['edd'], shift=shift, channel_shoaling_m=shoaling, trial_return_tide=returns)
    c['name'] = (
        f'Channel {shoaling} m shallower than the berths, {SHIFTS[shift]}-hour shift, {positions} positions, '
        'sea trials need water at their return (entry 57)'
    )
    c['source'] = f'As {TEMPLATE}.json at 2.4 m under EDD, with the changes named (PROTOCOL.md, entry 57)'
    if positions == 3:
        c.update(slipways=3, workshops={'fabrication': 3})
    return c


def write_scenarios():
    names = []
    for run in RUNS:
        path = SCENARIOS / f'{name(*run)}.json'
        path.write_text(json.dumps(scenario(*run), indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        names.append(name(*run))
    return names


def query():
    """For each design, shift, shoaling and return check: the share of days (%) with no launch slot and with no
    sea-trial departure whose window fits the shift. Weather, fog and crane bookings are left out."""
    from yard_sim.analysis import experiments
    from yard_sim.catalogs.vessels import BOAT_TYPES, EXPERIMENT_REFERENCE_BOATS

    designs = [k for k in EXPERIMENT_REFERENCE_BOATS if BOAT_TYPES[k]['yard_tier'] == 0] + list(DEEP_HULLS)
    days = range(1, 365 * QUERY_YEARS + 1)
    start = experiments.CRANE_SHIFT_START
    table = []
    for shift, hours in SHIFTS.items():
        for shoaling in SHOALING:
            for returns in (False, True):
                c = experiments._read_scenario(scenario(shift, shoaling, 2, returns=returns))
                portfolio, productivity, calendar = experiments._experiment_inputs(dict(c, horizon_days=30), 1)
                yard, _, _ = experiments._set_up_experiment_yard(c, 1, portfolio, productivity, calendar, 'edd', 2)
                window = c['trial_window_hours']
                for kind in designs:
                    job = {'id': 0, 'type': kind}
                    lift = yard.crane_operation_hours(job, 'launch')
                    launch = [lift <= hours and yard.launch_tide_slot(job, d, start, lift) is not None for d in days]
                    trial = [
                        any(yard._trial_tide_open(job, d, h) for h in range(start, start + hours - window + 1))
                        for d in days
                    ]
                    table.append(
                        dict(
                            design=kind,
                            length_m=BOAT_TYPES[kind]['length'],
                            draught_m=BOAT_TYPES[kind]['draft'],
                            lift_hours=lift,
                            shift_hours=hours,
                            shoaling_m=shoaling,
                            return_check=returns,
                            no_launch_slot_pct=round(100 * (1 - st.fmean(launch)), 1),
                            no_trial_departure_pct=round(100 * (1 - st.fmean(trial)), 1),
                        )
                    )
    return table


def compare(results):
    """Each run against no shoaling on the same shift and positions where that run exists, paired by seed, EDD."""
    rows = []
    for shift, shoaling, positions in RUNS:
        folder = results / name(shift, shoaling, positions)
        if not folder.is_dir():
            continue
        runs, _, _ = load(folder)
        base = results / name(shift, 0.0, positions)
        for berths in ('2', '3', '4'):
            mine = seed_means(folder, berths)
            row = dict(shift_hours=SHIFTS[shift], shoaling_m=shoaling, positions=positions, berths=int(berths))
            row['tardiness'] = ci(list(mine.values()))
            if shoaling and base.is_dir():
                zero = seed_means(base, berths)
                row['above_no_shoaling'] = ci([mine[seed] - zero[seed] for seed in sorted(mine, key=int)])
            cases = [r for k, r in runs.items() if k[2] == 'edd' and k[3] == berths]
            for key in COUNTS:
                row[key] = round(st.fmean(float(r[key]) for r in cases), 2)
            row['undelivered'] = round(st.fmean(float(r['orders']) - float(r['delivered']) for r in cases), 2)
            rows.append(row)
        if positions == 3:
            two = results / name(shift, shoaling, 2)
            for berths in (2, 3):
                more, berth = seed_means(folder, str(berths)), seed_means(two, str(berths + 1))
                diff = ci([more[seed] - berth[seed] for seed in sorted(more, key=int)])
                rows.append(
                    dict(shift_hours=SHIFTS[shift], shoaling_m=shoaling, berths=berths, position_minus_berth=diff)
                )
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--scenarios', action='store_true', help='write the scenario files and list them')
    parser.add_argument('--query', type=Path, metavar='OUT.json')
    parser.add_argument('--compare', type=Path, nargs=2, metavar=('OUT.json', 'RESULTS'))
    args = parser.parse_args(argv)
    if args.scenarios:
        print('\n'.join(write_scenarios()))
    elif args.query:
        rows = query()
        args.query.write_text(json.dumps(rows, indent=1) + '\n', encoding='utf-8')
        print(len(rows), 'rows')
    elif args.compare:
        rows = compare(args.compare[1])
        for row in rows:
            print(*row.values())
        args.compare[0].write_text(json.dumps(rows, indent=1) + '\n', encoding='utf-8')
    else:
        parser.error('choose --scenarios, --query or --compare')


if __name__ == '__main__':
    main()
