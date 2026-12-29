"""Tide phase check: the model's tide against a year of modelled sea level off Figueira da Foz.

The model's tide has the port's mean spring and neap ranges but a phase of its own: high water at
spring tides falls at 05:00 and 17:25 on the game's clock. This script fits nine tidal
constituents to an hourly sea-level record (by default `data/figueira_sea_level_2025.csv`, from
the Open-Meteo marine service), finds the clock hour of spring high water and the mean spring and
neap ranges, and then repeats the launch table of `tide_operability.py` with the model's tide moved
to that hour. Portugal keeps summer time from the last Sunday of March to the last Sunday of
October, so the yard's 08:00 shift start meets the tide one hour later in summer; the script
applies that by date, from the game's 1 March.

  constituents.csv        amplitude and phase of each fitted constituent
  port_phase_closures.csv share of days with no launch slot, by shift, lift and margin, at the
                          model's phase and at the port's, with and without summer time
  summary.json            spring high water, ranges, fit residual and the closure extremes

  python experiments/tide_phase_check.py results/tide_phase_check
"""

import argparse
import csv
import datetime as dt
import math
from pathlib import Path

import tide_operability as operability
from common import DEFAULT_GAME, game_version, write_json

DEFAULT_RECORD = Path(__file__).resolve().parent / 'data' / 'figueira_sea_level_2025.csv'
# Angular speeds in degrees per hour.
CONSTITUENTS = {
    'M2': 28.9841042,
    'S2': 30.0,
    'N2': 28.4397295,
    'K2': 30.0821373,
    'K1': 15.0410686,
    'O1': 13.9430356,
    'P1': 14.9589314,
    'M4': 57.9682084,
    'MS4': 58.9841042,
}
SEMIDIURNAL = 12.4206  # hours, M2
SPRING_SHARE = 0.10  # the tides with the largest ranges that count as spring tides


def read_record(path):
    """Hourly (time, level) pairs of the record; missing hours are skipped."""
    with open(path, newline='') as fh:
        rows = [r for r in csv.DictReader(fh) if r['sea_level_m'] not in ('', 'NaN')]
    return [(dt.datetime.fromisoformat(r['time_gmt']), float(r['sea_level_m'])) for r in rows]


def _basis(hours):
    row = [1.0]
    for speed in CONSTITUENTS.values():
        w = math.radians(speed) * hours
        row += [math.cos(w), math.sin(w)]
    return row


def _solve(matrix, vector):
    """Gaussian elimination with partial pivoting for the normal equations."""
    n = len(vector)
    a = [list(matrix[i]) + [vector[i]] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(col + 1, n):
            f = a[r][col] / a[col][col]
            for c in range(col, n + 1):
                a[r][c] -= f * a[col][c]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (a[r][n] - sum(a[r][c] * x[c] for c in range(r + 1, n))) / a[r][r]
    return x


def fit(record):
    """Least-squares harmonic fit; hours count from the record's first time stamp (GMT)."""
    t0 = record[0][0]
    n = 1 + 2 * len(CONSTITUENTS)
    ata = [[0.0] * n for _ in range(n)]
    aty = [0.0] * n
    for t, y in record:
        row = _basis((t - t0).total_seconds() / 3600)
        for i in range(n):
            aty[i] += row[i] * y
            for j in range(i, n):
                ata[i][j] += row[i] * row[j]
    for i in range(n):
        for j in range(i):
            ata[i][j] = ata[j][i]
    coef = _solve(ata, aty)
    residuals = [y - sum(c * b for c, b in zip(coef, _basis((t - t0).total_seconds() / 3600))) for t, y in record]
    rms = math.sqrt(sum(r * r for r in residuals) / len(residuals))
    return t0, coef, rms


def extremes(t0, coef, hours, step=0.05):
    """High and low waters of the fitted tide, as (time, level) lists."""
    level = [sum(c * b for c, b in zip(coef, _basis(k * step))) for k in range(int(hours / step))]
    mean = sum(level) / len(level)
    highs, lows = [], []
    for k in range(1, len(level) - 1):
        when = t0 + dt.timedelta(hours=k * step)
        if level[k] > level[k - 1] and level[k] >= level[k + 1] and level[k] > mean:
            highs.append((when, level[k]))
        elif level[k] < level[k - 1] and level[k] <= level[k + 1] and level[k] < mean:
            lows.append((when, level[k]))
    return highs, lows


def circular_clock(times):
    """Mean clock hour of high water, folded on the semidiurnal period (0 to 12.42 h)."""
    angles = [((t.hour + t.minute / 60) % SEMIDIURNAL) / SEMIDIURNAL * math.tau for t in times]
    mean = math.atan2(sum(map(math.sin, angles)), sum(map(math.cos, angles))) % math.tau
    return mean / math.tau * SEMIDIURNAL


def last_sunday(year, month):
    day = dt.date(year, month + 1, 1) - dt.timedelta(days=1)
    return day - dt.timedelta(days=(day.weekday() + 1) % 7)


def summer_game_days(year):
    """Game days (1 March = day 1) on which Portugal keeps summer time."""
    first, last = last_sunday(year, 3), last_sunday(year, 10) - dt.timedelta(days=1)
    start = dt.date(year, 3, 1)
    return set(range((first - start).days + 1, (last - start).days + 2))


def clock(hour):
    minutes = round(hour % 24 * 60) % 1440
    return f'{minutes // 60:02d}:{minutes % 60:02d}'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('output', type=Path)
    parser.add_argument('--record', type=Path, default=DEFAULT_RECORD)
    parser.add_argument('--years', type=int, default=4)
    parser.add_argument('--game', type=Path, default=DEFAULT_GAME)
    args = parser.parse_args(argv)
    args.output.mkdir(parents=True, exist_ok=True)

    record = read_record(args.record)
    t0, coef, rms = fit(record)
    amplitude = {}
    for k, name in enumerate(CONSTITUENTS):
        a, b = coef[1 + 2 * k], coef[2 + 2 * k]
        amplitude[name] = (math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360)
    span = (record[-1][0] - t0).total_seconds() / 3600
    highs, lows = extremes(t0, coef, span)
    ranges = []
    following = iter(lows)
    low = next(following, None)
    for when, level in highs:
        while low is not None and low[0] < when:
            low = next(following, None)
        if low is not None:
            ranges.append((when, level - low[1]))
    ranges.sort(key=lambda r: r[1])
    springs = ranges[-int(len(ranges) * SPRING_SHARE) :]
    spring_gmt = circular_clock([t for t, _ in springs])

    module, Yard, scheduling, _facilities, vessels, tides = operability._model(args.game)
    days = range(1, 365 * args.years + 1)
    summer = summer_game_days(record[0][0].year)
    start = scheduling.CRANE_SHIFT_START
    reference = next(k for k in vessels.EXPERIMENT_REFERENCE_BOATS if not vessels.BOAT_TYPES[k]['yard_tier'])
    draught = vessels.BOAT_TYPES[reference]['draft']
    job = dict(type=reference)
    lift_hours = sorted({Yard('normal').crane_operation_hours(dict(type=k), 'launch') for k in vessels.BOAT_TYPES})
    model_phase = tides._FIRST_HIGH
    # The model keeps summer time on its own days; the port's phase is the fitted GMT hour with the
    # same clock, and the two all-year rows hold the winter or the summer hour without summer time.
    phases = {
        'model': (model_phase, True),
        'port': (spring_gmt, True),
        'winter': (spring_gmt, False),
        'summer': (spring_gmt + 1.0, False),
    }

    def open_days(first_high, summer_time, shift, hours, margin):
        saved = tides.SUMMER_TIME_DAYS
        tides.SUMMER_TIME_DAYS = saved if summer_time else None
        try:
            with operability._tide_phase(tides, first_high):
                yard = Yard(shift)
                return [
                    yard.launch_tide_slot(job, day, start, hours, channel_depth=draught + margin) is not None
                    for day in days
                ]
        finally:
            tides.SUMMER_TIME_DAYS = saved
            tides._extreme_height.cache_clear()
            tides.tide_height.cache_clear()

    def closed(flags):
        return round(100 * (len(flags) - sum(flags)) / len(flags), 1)

    rows = []
    for shift in sorted(scheduling.CRANE_SHIFT_HOURS, key=scheduling.CRANE_SHIFT_HOURS.get):
        for hours in lift_hours:
            if hours > scheduling.CRANE_SHIFT_HOURS[shift]:
                continue
            for margin in operability.MARGINS:
                flags = {name: open_days(*phase, shift, hours, margin) for name, phase in phases.items()}
                port = flags['port']
                rows.append(
                    dict(
                        shift=shift,
                        shift_hours=scheduling.CRANE_SHIFT_HOURS[shift],
                        lift_hours=hours,
                        margin_m=margin,
                        model_phase_pct=closed(flags['model']),
                        port_phase_pct=closed(port),
                        port_winter_phase_all_year_pct=closed(flags['winter']),
                        port_summer_phase_all_year_pct=closed(flags['summer']),
                        port_longest_closure_days=operability._closures(port)[2],
                    )
                )

    with open(args.output / 'constituents.csv', 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['constituent', 'speed_deg_per_h', 'amplitude_m', 'phase_deg_from_record_start_gmt'])
        for name, (amp, phase) in amplitude.items():
            w.writerow([name, CONSTITUENTS[name], round(amp, 4), round(phase, 1)])
    with open(args.output / 'port_phase_closures.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    m2, s2 = amplitude['M2'][0], amplitude['S2'][0]
    summary = dict(
        game_version=game_version(module),
        record=args.record.name,
        hours_used=len(record),
        fit_residual_rms_m=round(rms, 3),
        spring_range_m=round(2 * (m2 + s2), 2),
        neap_range_m=round(2 * (m2 - s2), 2),
        mean_range_m=round(sum(r for _, r in ranges) / len(ranges), 2),
        largest_tenth_range_m=round(sum(r for _, r in springs) / len(springs), 2),
        spring_high_water_gmt=[clock(spring_gmt), clock(spring_gmt + SEMIDIURNAL)],
        spring_high_water_summer_time=[clock(spring_gmt + 1), clock(spring_gmt + 1 + SEMIDIURNAL)],
        model_spring_high_water=[clock(model_phase), clock(model_phase + SEMIDIURNAL)],
        model_minus_port_hours_gmt=round(model_phase - spring_gmt, 2),
        summer_time_game_days=[min(summer), max(summer)],
        years=args.years,
        max_closed_model_pct=max(r['model_phase_pct'] for r in rows),
        max_closed_port_pct=max(r['port_phase_pct'] for r in rows),
    )
    write_json(args.output / 'summary.json', summary)
    for key, value in summary.items():
        print(f'{key}: {value}')


if __name__ == '__main__':
    main()
