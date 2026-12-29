"""Tide operability: how often the tide leaves no launch or sea-trial window in a crane shift.

The game releases a hull from the slipway only at an hour when the water over the berth sill
leaves the under-keel clearance, and the crane lift must end by then within the working shift
(`launch_tide_slot`). A sea trial departs only at a safe hour of the shift
(`trial_tide_departure`). This script asks the model's own tide and these two rules, day by
day, without running a campaign:

  launch_operability.csv  share of days with no launch slot, by crane shift, lift duration and
                          margin (the berth's design draught minus the vessel's draught), with
                          the mean wait to the next day with a slot and the longest closure;
  vessel_operability.csv  every vessel of the catalogue in the smallest berth that takes it:
                          share of days with no launch slot and no trial departure, by shift
                          (blank where the lift takes longer than the shift);
  phase_sensitivity.csv   the first table again with the tide moved hour by hour through its
                          half-day cycle: share of days with no launch slot by the clock hour
                          of high water at spring tides;
  offset_*.csv            with --offset-minutes, the first two tables again with the model's tide
                          moved that many minutes later;
  manifest.json           game version, days and settings.

The tide is the game's stylised astronomical tide for Figueira da Foz, not a prediction for
any civil date; weather, fog and crane bookings are left out. Days run from the first day of
the game's year (1 March), for the number of years given.

The model's spring-neap cycle is the beat of its lunar tide with a 12-hour solar one, so high
water at spring tides falls at the same two hours GMT all year: the hour of the model's first
high water and 12.4 hours later, an hour later by the yard's clock in summer time. The model's
phase is the port's (tide_phase_check.py); another port has its own such hours, so the phase
table shows what the first two tables would be at a port whose spring high waters fall
elsewhere in the working day.

  python experiments/tide_operability.py results/tide_operability --years 4
"""

import argparse
import csv
from contextlib import contextmanager
from importlib import import_module
from pathlib import Path

from common import DEFAULT_GAME, game_version, load_game, write_json

MARGINS = (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 1.0)


def _model(game_path):
    """The model's tide rules, on a stand-in yard that has nothing but a berth and a shift."""
    module = load_game(game_path)
    package = module.Game.__module__.split('.')[0]
    schedule = import_module(package + '.simulation.yard.crane_schedule')
    scheduling = import_module(package + '.catalogs.scheduling')
    facilities = import_module(package + '.catalogs.facilities')
    vessels = import_module(package + '.catalogs.vessels')

    class TideOnlyYard(schedule.CraneScheduleOperations):
        """Answers the tide questions with the game's own methods; nothing else is simulated."""

        TIDE_SCHEDULING_ENABLED = True
        MEGA_YARD_ENABLED = True

        def __init__(self, shift, dock_level=0):
            self.day = 1
            self.shift = shift
            self.yard_capacity_levels = {'dock': dock_level}

        def _shift_on(self, day=None):
            return self.shift

        def yard_capacity(self, key):
            return facilities.YARD_CAPACITY_TIERS[key][self.yard_capacity_levels[key]]

        @classmethod
        def mega_required(cls, item_type):
            spec = vessels.BOAT_TYPES.get(item_type)
            return bool(spec and spec['length'] > facilities.MEGA_YARD['min_length'])

    return module, TideOnlyYard, scheduling, facilities, vessels, import_module(package + '.tides')


@contextmanager
def _tide_phase(tides, first_high):
    """Run with the tide's first high water at another hour, then put the model's phase back."""

    def move(hour):
        tides._FIRST_HIGH = hour
        tides._extreme_height.cache_clear()
        tides.tide_height.cache_clear()

    original = tides._FIRST_HIGH
    move(first_high)
    try:
        yield
    finally:
        move(original)


def _clock(hour):
    minutes = round(hour % 24 * 60) % 1440
    return f'{minutes // 60:02d}:{minutes % 60:02d}'


def _closures(open_days):
    """Share of closed days, mean wait to the next open day and the longest closed run."""
    n = len(open_days)
    waits, wait = [], 0
    for is_open in reversed(open_days):
        wait = 0 if is_open else wait + 1
        waits.append(wait)
    longest = run = 0
    for is_open in open_days:
        run = 0 if is_open else run + 1
        longest = max(longest, run)
    return 100 * (n - sum(open_days)) / n, sum(waits) / n, longest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('output', type=Path)
    parser.add_argument('--years', type=int, default=4)
    parser.add_argument('--game', type=Path, default=DEFAULT_GAME)
    parser.add_argument('--offset-minutes', type=float, help='also write the tables with the tide moved this late')
    args = parser.parse_args(argv)
    module, Yard, scheduling, facilities, vessels, tides = _model(args.game)
    days = range(1, 365 * args.years + 1)
    start = scheduling.CRANE_SHIFT_START
    shifts = sorted(scheduling.CRANE_SHIFT_HOURS, key=scheduling.CRANE_SHIFT_HOURS.get)
    reference = next(k for k in vessels.EXPERIMENT_REFERENCE_BOATS if not vessels.BOAT_TYPES[k]['yard_tier'])
    draught = vessels.BOAT_TYPES[reference]['draft']
    job = dict(type=reference)

    def launch_open(yard, item, hours, depth=None):
        return [yard.launch_tide_slot(item, day, start, hours, channel_depth=depth) is not None for day in days]

    lift_hours = sorted({Yard('normal').crane_operation_hours(dict(type=k), 'launch') for k in vessels.BOAT_TYPES})

    def launch_rows(**phase):
        table = []
        for shift in shifts:
            yard = Yard(shift)
            for hours in lift_hours:
                if hours > scheduling.CRANE_SHIFT_HOURS[shift]:
                    continue
                for margin in MARGINS:
                    closed, wait, longest = _closures(launch_open(yard, job, hours, draught + margin))
                    table.append(
                        dict(
                            **phase,
                            shift=shift,
                            shift_hours=scheduling.CRANE_SHIFT_HOURS[shift],
                            lift_hours=hours,
                            margin_m=margin,
                            closed_days_pct=round(closed, 2),
                            mean_wait_days=round(wait, 3),
                            longest_closure_days=longest,
                        )
                    )
        return table

    rows = launch_rows()
    # The same table with the first high water at each hour of the half-day cycle. High water at
    # spring tides then falls at that hour and 12.4 hours later.
    # The hours are GMT; on the days of summer time the yard's clock, and so the tide by the clock, runs an
    # hour later. The model's own phase is one of the rows.
    model_first_high = tides._FIRST_HIGH
    phase_hours = sorted({float(hour) for hour in range(12)} | {model_first_high})
    phase_rows = []
    for first_high in phase_hours:
        with _tide_phase(tides, first_high):
            phase_rows += launch_rows(
                spring_high_water=f'{_clock(first_high)} and {_clock(first_high + 2 * tides.HALF_TIDE_HOURS)}',
                first_high_water_hour=first_high,
                model_phase=int(first_high == model_first_high),
            )
    assert [
        dict(r, spring_high_water='', first_high_water_hour=0, model_phase=0) for r in phase_rows if r['model_phase']
    ] == [dict(spring_high_water='', first_high_water_hour=0, model_phase=0, **r) for r in rows], (
        'the model phase must repeat the first table'
    )

    tiers = facilities.YARD_CAPACITY_TIERS['dock']

    def vessel_table():
        table = []
        for kind, spec in vessels.BOAT_TYPES.items():
            item = dict(type=kind)
            if Yard.mega_required(kind):
                level, berth, depth = 0, 'mega yard', facilities.MEGA_YARD['channel_depth']
            else:
                level = next(
                    (
                        i
                        for i, t in enumerate(tiers)
                        if spec['length'] <= t['length'] and spec['beam'] <= t['beam'] and spec['draft'] <= t['draft']
                    ),
                    None,
                )
                if level is None:
                    continue
                berth, depth = f'berth level {level + 1}', tiers[level]['draft']
            hours = Yard('normal').crane_operation_hours(item, 'launch')
            row = dict(
                vessel=kind,
                length_m=spec['length'],
                draught_m=spec['draft'],
                berth=berth,
                berth_depth_m=depth,
                margin_m=round(depth - spec['draft'], 2),
                lift_hours=hours,
            )
            for shift in shifts:
                yard = Yard(shift, level)
                # Left blank when the lift takes longer than the shift: no tide can make room for it.
                row[f'launch_closed_pct_{shift}'] = (
                    round(_closures(launch_open(yard, item, hours, depth))[0], 2)
                    if hours <= scheduling.CRANE_SHIFT_HOURS[shift]
                    else ''
                )
                trial = [yard.trial_tide_departure(item, day) is not None for day in days]
                row[f'trial_closed_pct_{shift}'] = round(_closures(trial)[0], 2)
            table.append(row)
        table.sort(key=lambda r: (r['margin_m'], r['vessel']))
        return table

    vessel_rows = vessel_table()
    tables = [
        ('launch_operability.csv', rows),
        ('vessel_operability.csv', vessel_rows),
        ('phase_sensitivity.csv', phase_rows),
    ]
    if args.offset_minutes is not None:
        with _tide_phase(tides, model_first_high + args.offset_minutes / 60):
            tables += [
                ('offset_launch_operability.csv', launch_rows(offset_minutes=args.offset_minutes)),
                ('offset_vessel_operability.csv', vessel_table()),
            ]

    args.output.mkdir(parents=True, exist_ok=True)
    for name, table in tables:
        with open(args.output / name, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=list(table[0]))
            writer.writeheader()
            writer.writerows(table)
    write_json(
        args.output / 'manifest.json',
        dict(
            game_version=game_version(module),
            years=args.years,
            days=len(days),
            shift_start_hour=start,
            shift_hours=scheduling.CRANE_SHIFT_HOURS,
            margins_m=list(MARGINS),
            lift_hours=lift_hours,
            reference_vessel=reference,
            model_first_high_water_hour=model_first_high,
            model_spring_high_water=f'{_clock(model_first_high)} and '
            f'{_clock(model_first_high + 2 * tides.HALF_TIDE_HOURS)}',
            phase_first_high_water_hours=phase_hours,
            **({'offset_minutes': args.offset_minutes} if args.offset_minutes is not None else {}),
            summer_time_days=list(tides.SUMMER_TIME_DAYS) if tides.SUMMER_TIME_DAYS else None,
        ),
    )
    print(
        f'Wrote {len(rows)} launch rows, {len(vessel_rows)} vessels and {len(phase_rows)} phase rows to {args.output}'
    )


if __name__ == '__main__':
    main()
