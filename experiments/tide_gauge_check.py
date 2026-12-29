"""Tide gauge check: the model's tide against the measured sea level at Cascais.

No gauge at Figueira da Foz publishes open hourly records; the nearest long open record is Cascais, about 170 km south
(University of Hawaii Sea Level Center, station 209, research quality). The script

1. fits `tide_phase_check.py`'s nine constituents to each year of the record with at least 90 % of its hours, and
   gives the mean spring and neap ranges and the hour (GMT) of spring high water (the circular mean over years);
2. applies the launch rule of Table 5 (a day is closed when no clock hour of the shift from 08:00, with Portuguese
   summer time, both has 1.35 m minus the margin above chart datum and lies late enough for the lift to end by then)
   to three tides over the same years: the model's tide moved to Cascais's phase, run through the model's own
   `launch_tide_slot`; the nine-constituent prediction of each year (no surge); and the measured heights. The
   prediction and the measurement are put on the model's datum by setting each year's mean to the model's mean
   water;
3. gives the lowest water of each tide and the share of hours below the model's lowest tide.

  python experiments/tide_gauge_check.py results/tide_gauge_check [--record data/cascais_sea_level_1991_2005.csv.gz]

Outputs: `closures.csv` (share of closed days by shift, lift, margin and tide), `summary.json`.
"""

import argparse
import csv
import datetime as dt
import gzip
import math
from pathlib import Path

import tide_operability as operability
import tide_phase_check as phase_check
from common import DEFAULT_GAME, game_version, write_json

DEFAULT_RECORD = Path(__file__).resolve().parent / 'data' / 'cascais_sea_level_1991_2005.csv.gz'
MARGINS = (0.0, 0.1, 0.2, 0.3, 0.4, 0.5)
SHIFTS = ('economy', 'normal')  # 6 and 8 hours, the shifts of Table 5
MIN_COVERAGE = 0.9
NEEDED_WATER_AT_ZERO_MARGIN = 1.35  # m above chart datum: the 2.0 m class's bed, 0.9 m, less the 0.25 m clearance
AGREEMENT_POINTS, MAX_CLOSED_AT_03 = 5.0, 2.0


def read_years(path):
    """Hourly (time, level) pairs by year, keeping the years with at least 90 % of their hours."""
    by_year = {}
    with gzip.open(path, 'rt') as handle:
        for row in csv.DictReader(handle):
            if row['sea_level_m'] != '':
                stamp = dt.datetime.fromisoformat(row['time_gmt'])
                by_year.setdefault(stamp.year, []).append((stamp, float(row['sea_level_m'])))
    kept = {}
    for year, record in by_year.items():
        hours = (dt.datetime(year + 1, 1, 1) - dt.datetime(year, 1, 1)).total_seconds() / 3600
        if len(record) >= MIN_COVERAGE * hours:
            kept[year] = record
    return kept


def predict(t0, coef, stamp):
    return sum(c * b for c, b in zip(coef, phase_check._basis((stamp - t0).total_seconds() / 3600)))


def summer_dates(year):
    """Dates of Portuguese summer time, as the model's clock keeps it: last Sunday of March to the day before the
    last Sunday of October."""
    first, last = phase_check.last_sunday(year, 3), phase_check.last_sunday(year, 10) - dt.timedelta(days=1)
    return first, last


def series_closures(heights, dates, shift_hours, lift_hours, margin, start=8):
    """Open flags of the dates under the Table 5 rule, on an hourly series of heights keyed by GMT time."""
    need = NEEDED_WATER_AT_ZERO_MARGIN - margin
    flags = []
    for day in dates:
        first, last = summer_dates(day.year)
        offset = 1 if first <= day <= last else 0
        hours = range(start + lift_hours, start + shift_hours + 1)
        values = [
            heights.get(dt.datetime(day.year, day.month, day.day) + dt.timedelta(hours=h - offset)) for h in hours
        ]
        if any(v is None for v in values):
            continue
        flags.append(any(v >= need for v in values))
    return flags


def write_record(path, years, measured, fills, model_mean):
    """Every hour of the kept years on the model datum: the measured height, or the year's prediction where the
    gauge has none (column `filled`)."""
    with gzip.open(path, 'wt', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['time_gmt', 'level_m', 'filled'])
        for year in sorted(years):
            t0, coef, mean_prediction = fills[year]
            stamp = dt.datetime(year, 1, 1)
            while stamp.year == year:
                if stamp in measured:
                    writer.writerow([stamp.strftime('%Y-%m-%dT%H:%M'), round(measured[stamp], 4), 0])
                else:
                    level = predict(t0, coef, stamp) - mean_prediction + model_mean
                    writer.writerow([stamp.strftime('%Y-%m-%dT%H:%M'), round(level, 4), 1])
                stamp += dt.timedelta(hours=1)


def closed_pct(flags):
    return round(100 * (len(flags) - sum(flags)) / len(flags), 2)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('output', type=Path)
    parser.add_argument('--record', type=Path, default=DEFAULT_RECORD)
    parser.add_argument('--game', type=Path, default=DEFAULT_GAME)
    parser.add_argument(
        '--write-record',
        type=Path,
        help='also write the hourly record on the model datum, gaps filled with the prediction',
    )
    args = parser.parse_args(argv)
    args.output.mkdir(parents=True, exist_ok=True)
    years = read_years(args.record)
    module, Yard, scheduling, _facilities, vessels, tides = operability._model(args.game)
    model_phase = tides._FIRST_HIGH

    # 1. Constants, year by year.
    model_mean = sum(tides.tide_height(d, h) for d in range(1, 365 * 4 + 1) for h in range(24)) / (365 * 4 * 24)
    fits, springs_gmt, spring_ranges, neap_ranges = {}, [], [], []
    measured, predicted, fills = {}, {}, {}
    for year, record in sorted(years.items()):
        t0, coef, rms = phase_check.fit(record)
        fits[year] = (t0, coef, rms)
        amplitude = {
            name: math.hypot(coef[1 + 2 * k], coef[2 + 2 * k]) for k, name in enumerate(phase_check.CONSTITUENTS)
        }
        spring_ranges.append(2 * (amplitude['M2'] + amplitude['S2']))
        neap_ranges.append(2 * (amplitude['M2'] - amplitude['S2']))
        span = (record[-1][0] - t0).total_seconds() / 3600
        highs, lows = phase_check.extremes(t0, coef, span, step=0.1)
        ranges, following = [], iter(lows)
        low = next(following, None)
        for when, level in highs:
            while low is not None and low[0] < when:
                low = next(following, None)
            if low is not None:
                ranges.append((when, level - low[1]))
        ranges.sort(key=lambda r: r[1])
        springs_gmt += [t for t, _ in ranges[-int(len(ranges) * phase_check.SPRING_SHARE) :]]
        mean_level = sum(v for _, v in record) / len(record)
        stamps = [t for t, _ in record]
        prediction = [predict(t0, coef, t) for t in stamps]
        mean_prediction = sum(prediction) / len(prediction)
        fills[year] = (t0, coef, mean_prediction)
        for (stamp, value), guess in zip(record, prediction):
            measured[stamp] = value - mean_level + model_mean
            predicted[stamp] = guess - mean_prediction + model_mean
    spring_gmt = phase_check.circular_clock(springs_gmt)
    if args.write_record:
        write_record(args.write_record, years, measured, fills, model_mean)

    # 2. Closures by the Table 5 rule.
    dates = [d for year in sorted(years) for d in (dt.date(year, 1, 1) + dt.timedelta(days=i) for i in range(366))]
    dates = [d for d in dates if d.year in years]
    start = scheduling.CRANE_SHIFT_START
    reference = next(k for k in vessels.EXPERIMENT_REFERENCE_BOATS if not vessels.BOAT_TYPES[k]['yard_tier'])
    draught = vessels.BOAT_TYPES[reference]['draft']
    job = dict(type=reference)
    model_days = range(1, len(dates) + 1)
    rows, agreement_rows = [], []
    with operability._tide_phase(tides, spring_gmt):
        model_heights_check = True
        for shift in SHIFTS:
            shift_hours = scheduling.CRANE_SHIFT_HOURS[shift]
            yard = Yard(shift)
            for lift in range(3, shift_hours + 1):
                for margin in MARGINS:
                    model_flags = [
                        yard.launch_tide_slot(job, day, start, lift, channel_depth=draught + margin) is not None
                        for day in model_days
                    ]
                    # The same rule written out on the model's own heights must give the model's answer.
                    rule_flags = []
                    for day in model_days:
                        hours = range(start + lift, start + shift_hours + 1)
                        rule_flags.append(
                            any(tides.tide_height(day, h) >= NEEDED_WATER_AT_ZERO_MARGIN - margin for h in hours)
                        )
                    model_heights_check &= rule_flags == model_flags
                    row = dict(
                        shift_hours=shift_hours,
                        lift_hours=lift,
                        margin_m=margin,
                        model_at_cascais_phase_pct=closed_pct(model_flags),
                        prediction_pct=closed_pct(series_closures(predicted, dates, shift_hours, lift, margin)),
                        measured_pct=closed_pct(series_closures(measured, dates, shift_hours, lift, margin)),
                    )
                    rows.append(row)
                    if margin <= 0.3:
                        agreement_rows.append(row)
    assert model_heights_check, 'the written-out rule must repeat launch_tide_slot on the model tide'

    lowest_model = tides.lowest_tide()
    below = lambda series: round(100 * sum(v < lowest_model for v in series.values()) / len(series), 3)  # noqa: E731
    worst = max(abs(r['measured_pct'] - r['model_at_cascais_phase_pct']) for r in agreement_rows)
    at_03 = max(r['measured_pct'] for r in rows if r['margin_m'] == 0.3)
    with open(args.output / 'closures.csv', 'w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = dict(
        game_version=game_version(module),
        record=args.record.name,
        years=sorted(years),
        hours=len(measured),
        fit_residual_rms_m=round(sum(f[2] for f in fits.values()) / len(fits), 3),
        spring_range_m=round(sum(spring_ranges) / len(spring_ranges), 2),
        neap_range_m=round(sum(neap_ranges) / len(neap_ranges), 2),
        spring_high_water_gmt=[phase_check.clock(spring_gmt), phase_check.clock(spring_gmt + phase_check.SEMIDIURNAL)],
        model_spring_high_water_gmt=[
            phase_check.clock(model_phase),
            phase_check.clock(model_phase + phase_check.SEMIDIURNAL),
        ],
        model_mean_water_m=round(model_mean, 3),
        lowest_water_m=dict(
            model=round(lowest_model, 3),
            prediction=round(min(predicted.values()), 3),
            measured=round(min(measured.values()), 3),
        ),
        hours_below_model_lowest_pct=dict(prediction=below(predicted), measured=below(measured)),
        largest_measured_minus_model_points=round(worst, 2),
        largest_measured_closed_at_0_3_m_pct=at_03,
        agreement=dict(
            within_5_points=worst <= AGREEMENT_POINTS,
            at_most_2_pct_at_0_3_m=at_03 <= MAX_CLOSED_AT_03,
        ),
    )
    write_json(args.output / 'summary.json', summary)
    for key, value in summary.items():
        print(f'{key}: {value}')


if __name__ == '__main__':
    main()
