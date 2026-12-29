"""The nearshore wave mapping checked year by year.

For each of the three whole EWAM years in turn, the seasonal quantile mapping of nearshore_waves.py is fitted to the
other two years and applied to that year's ERA5-Ocean hours; the result, and the unmapped ERA5-Ocean hours, are set
against that year's EWAM hours. Descriptive: it tests the stability of the mapping between years, not the wave model.

  python experiments/calibration/nearshore_crossval.py OUT.json [--from-files experiments/data/nearshore_api]
"""

import argparse
import datetime as dt
import json
import statistics
from pathlib import Path

from nearshore_waves import (
    CRANE_SHIFT_HOURS,
    CRANE_SHIFT_START,
    DESCRIPTIVE_LIMITS,
    MODEL_CELL,
    NEARSHORE_POINT,
    TRIAL_WINDOW_HOURS,
    answer,
    clock_ahead,
    hourly,
    mapped,
    season,
    seasonal_percentiles,
    whole_years,
)

DATA = Path(__file__).resolve().parents[1] / 'data' / 'nearshore_api'


def open_days(hours, limit):
    """{date: True if a 4-hour window under the limit fits inside the normal shift} for dates with all 24 hours."""
    by_day = {}
    for t, hs in hours.items():
        by_day.setdefault(t[:10], {})[int(t[11:13])] = hs
    shift_end = CRANE_SHIFT_START + CRANE_SHIFT_HOURS['normal']
    result = {}
    for date, by_hour in by_day.items():
        if len(by_hour) != 24:
            continue
        offset = clock_ahead(date)
        result[date] = any(
            all(by_hour[(h - offset) % 24] < limit for h in range(start, start + TRIAL_WINDOW_HOURS))
            for start in range(CRANE_SHIFT_START, shift_end - TRIAL_WINDOW_HOURS + 1)
        )
    return result


def waits(flags):
    """Days from each day to the next day with a window (0 if the same day); None where none follows."""
    dates = sorted(flags)
    out, next_open = [], None
    for date in reversed(dates):
        if flags[date]:
            next_open = date
        out.append(None if next_open is None else (dt.date.fromisoformat(next_open) - dt.date.fromisoformat(date)).days)
    return out


def percentile(values, q):
    values = sorted(values)
    position = (len(values) - 1) * q / 100
    lo = int(position)
    hi = min(lo + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (position - lo)


def compare(candidate, truth):
    """Window and wait measures of a candidate hourly series against the reference (EWAM) for one year."""
    common = sorted(set(candidate) & set(truth))
    out = dict(
        mean_absolute_error_m=round(statistics.fmean(abs(candidate[t] - truth[t]) for t in common), 3),
        percentiles_10_50_90={
            s: dict(
                candidate=[
                    round(percentile([candidate[t] for t in common if season(t) == s], q), 2) for q in (10, 50, 90)
                ],
                ewam=[round(percentile([truth[t] for t in common if season(t) == s], q), 2) for q in (10, 50, 90)],
            )
            for s in ('winter', 'spring', 'summer', 'autumn')
        },
        limits={},
    )
    for limit in DESCRIPTIVE_LIMITS:
        a, b = open_days(candidate, limit), open_days(truth, limit)
        days = sorted(set(a) & set(b))
        wa, wb = waits({d: a[d] for d in days}), waits({d: b[d] for d in days})
        out['limits'][str(limit)] = dict(
            days=len(days),
            open_pct=round(100 * sum(a[d] for d in days) / len(days), 1),
            ewam_open_pct=round(100 * sum(b[d] for d in days) / len(days), 1),
            false_open=sum(a[d] and not b[d] for d in days),
            false_closed=sum(b[d] and not a[d] for d in days),
            wait_median_p90_days=[round(percentile([w for w in wa if w is not None], q), 1) for q in (50, 90)]
            if any(w is not None for w in wa)
            else None,
            ewam_wait_median_p90_days=[round(percentile([w for w in wb if w is not None], q), 1) for q in (50, 90)]
            if any(w is not None for w in wb)
            else None,
            censored_waits=sum(w is None for w in wa),
            ewam_censored_waits=sum(w is None for w in wb),
        )
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('output', type=Path)
    parser.add_argument('--from-files', type=Path, default=DATA)
    args = parser.parse_args(argv)
    ewam = {t: hs for t, (hs, _) in hourly(answer('ewam', NEARSHORE_POINT, args.from_files)).items()}
    era5 = {t: hs for t, (hs, _) in hourly(answer('era5_ocean', MODEL_CELL, args.from_files)).items()}
    years = [y for y in whole_years(dict.fromkeys(ewam)) if y in whole_years(dict.fromkeys(era5))]
    pairs = {t: (hs, None) for t, hs in ewam.items()}
    era5_pairs = {t: (hs, None) for t, hs in era5.items()}
    result = dict(years=years, folds={})
    for held in years:
        fit_years = [y for y in years if y != held]
        nearshore = seasonal_percentiles(pairs, fit_years)
        offshore = seasonal_percentiles(era5_pairs, fit_years)
        truth = {t: hs for t, hs in ewam.items() if int(t[:4]) == held}
        raw = {t: hs for t, hs in era5.items() if int(t[:4]) == held}
        mapped_year = {t: mapped(hs, offshore[season(t)], nearshore[season(t)]) for t, hs in raw.items()}
        result['folds'][str(held)] = dict(
            fitted_on=fit_years, mapped=compare(mapped_year, truth), unmapped_era5=compare(raw, truth)
        )
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=1))


if __name__ == '__main__':
    main()
