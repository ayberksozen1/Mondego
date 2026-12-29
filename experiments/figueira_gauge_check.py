"""The port's own tide gauge against the model's tide.

Reads the Instituto Hidrografico gauge Figueira da Foz - C (896-296), five-minute L2 sea level relative to the
Portuguese chart datum, 3-15 December 2026 (experiments/data/figueira_gauge_896-296, CC BY-NC 4.0), and reports:

(a) the water at 14:00 and 16:00 UTC, the end of a lift that fills a 6- or 8-hour shift from 08:00, against the
    1.35 m that Table 6 needs at zero margin (assuming the gauge's datum is the tide tables' chart datum);
(b) without that assumption, the gauge's hourly anomalies (means of the twelve five-minute values centred on each
    hour, less the series mean over the common hours) against the nine-constituent fit that sets the model's phase
    (tide_phase_check.py, fitted to the 2025 modelled sea level and extended to these dates): root-mean-square
    difference, correlation, mean time difference of the high waters and the ratio of daily ranges.

Twelve days are too few to measure how well the model finds closed days; the results are descriptive.

  python experiments/figueira_gauge_check.py OUT.json
"""

import argparse
import datetime as dt
import gzip
import json
import math
import statistics
from pathlib import Path

import tide_phase_check as phase

DATA = Path(__file__).resolve().parent / 'data' / 'figueira_gauge_896-296'
GAUGE = DATA / 'figueira_896-296_L2_20261203_20261215.json.gz'
THRESHOLD = 1.35  # m above chart datum: design draught 1.10 m plus 0.25 m under-keel clearance, zero margin
FIRST_DAY = dt.datetime(2026, 12, 3)
DAYS = 13


def read_gauge(path=GAUGE):
    data = json.loads(gzip.decompress(path.read_bytes()))
    coverage = data['coverages'][0]
    times = coverage['domain']['axes']['t']['values']
    levels = coverage['ranges']['sea_surface_height']['values']
    flags = coverage['ranges']['sea_surface_height_qc']['values']
    return {
        dt.datetime.fromisoformat(t).replace(tzinfo=None): z
        for t, z, q in zip(times, levels, flags, strict=True)
        if q == 1 and z is not None
    }


def endpoint_screen(obs):
    out = {}
    for hour in (14, 16):
        values = [
            obs[FIRST_DAY + dt.timedelta(days=d, hours=hour)]
            for d in range(DAYS)
            if FIRST_DAY + dt.timedelta(days=d, hours=hour) in obs
        ]
        out[f'{hour:02d}:00'] = dict(
            days_observed=len(values),
            below_threshold=sum(v < THRESHOLD for v in values),
            lowest_m=min(values),
        )
    return out


def hourly_means(obs):
    """Means of the twelve five-minute values from 30 min before to 25 min after each hour, where all are present."""
    out = {}
    start = FIRST_DAY
    for k in range(DAYS * 24):
        hour = start + dt.timedelta(hours=k)
        stamps = [hour + dt.timedelta(minutes=m) for m in range(-30, 30, 5)]
        if all(s in obs for s in stamps):
            out[hour] = statistics.fmean(obs[s] for s in stamps)
    return out


def predicted(t0, coef, when):
    hours = (when - t0).total_seconds() / 3600
    return sum(c * b for c, b in zip(coef, phase._basis(hours), strict=True))


def local_extremes(series, step_minutes, kind):
    """Times of high (or low) waters: points that are the extreme within 3 hours on either side."""
    times = sorted(series)
    window = dt.timedelta(hours=3)
    out = []
    for t in times:
        neighbours = [series[s] for s in times if abs(s - t) <= window]
        expected = 2 * 3 * 60 // step_minutes + 1
        if len(neighbours) < expected:
            continue
        if (kind == 'high' and series[t] == max(neighbours)) or (kind == 'low' and series[t] == min(neighbours)):
            if not out or t - out[-1] > window:
                out.append(t)
    return out


def comparison(obs):
    t0, coef, rms = phase.fit(phase.read_record(phase.DEFAULT_RECORD))
    hourly = hourly_means(obs)
    common = sorted(hourly)
    gauge_mean = statistics.fmean(hourly[t] for t in common)
    fit_values = {t: predicted(t0, coef, t) for t in common}
    fit_mean = statistics.fmean(fit_values.values())
    a = [hourly[t] - gauge_mean for t in common]
    b = [fit_values[t] - fit_mean for t in common]
    rmsd = math.sqrt(statistics.fmean((x - y) ** 2 for x, y in zip(a, b, strict=True)))
    correlation = statistics.correlation(a, b)
    # High waters at five-minute resolution, in the gauge and in the fit, paired within 2 hours.
    fine = {t: predicted(t0, coef, t) for t in obs}
    gauge_highs = local_extremes(obs, 5, 'high')
    fit_highs = local_extremes(fine, 5, 'high')
    lags = []
    for g in gauge_highs:
        nearest = min(fit_highs, key=lambda f: abs(f - g), default=None)
        if nearest is not None and abs(nearest - g) <= dt.timedelta(hours=2):
            lags.append((g - nearest).total_seconds() / 60)
    # Descriptive, not stated in advance: the same difference with the fit moved by the mean lag.
    lag = dt.timedelta(minutes=statistics.fmean(lags))
    shifted = [predicted(t0, coef, t - lag) for t in common]
    shifted_mean = statistics.fmean(shifted)
    rmsd_lagged = math.sqrt(statistics.fmean((x - (y - shifted_mean)) ** 2 for x, y in zip(a, shifted, strict=True)))
    ranges = []
    for d in range(DAYS):
        day = FIRST_DAY + dt.timedelta(days=d)
        stamps = [day + dt.timedelta(minutes=5 * i) for i in range(288)]
        if all(s in obs for s in stamps):
            gauge_range = max(obs[s] for s in stamps) - min(obs[s] for s in stamps)
            fit_range = max(fine[s] for s in stamps) - min(fine[s] for s in stamps)
            ranges.append(gauge_range / fit_range)
    return dict(
        fit_residual_2025_m=round(rms, 3),
        hours_compared=len(common),
        gauge_mean_level_m=round(gauge_mean, 3),
        rms_difference_m=round(rmsd, 3),
        correlation=round(correlation, 4),
        high_waters_paired=len(lags),
        high_water_lag_minutes_mean_sd=[round(statistics.fmean(lags), 1), round(statistics.stdev(lags), 1)],
        rms_difference_fit_moved_by_mean_lag_m=round(rmsd_lagged, 3),
        daily_range_ratio_median_min_max=[
            round(statistics.median(ranges), 3),
            round(min(ranges), 3),
            round(max(ranges), 3),
        ],
        complete_days=len(ranges),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('output', type=Path)
    args = parser.parse_args(argv)
    obs = read_gauge()
    daily = []
    for d in range(DAYS):
        day = FIRST_DAY + dt.timedelta(days=d)
        values = [obs[t] for t in obs if day <= t < day + dt.timedelta(days=1)]
        daily.append(
            dict(
                date=day.date().isoformat(),
                observations=len(values),
                lowest_m=min(values) if values else None,
                highest_m=max(values) if values else None,
            )
        )
    result = dict(
        observations=len(obs),
        expected=DAYS * 288,
        range_m=[min(obs.values()), max(obs.values())],
        daily=daily,
        endpoint_screen=endpoint_screen(obs),
        against_phase_fit=comparison(obs),
    )
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: v for k, v in result.items() if k != 'daily'}, indent=1))


if __name__ == '__main__':
    main()
