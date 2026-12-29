"""A nearshore wave series for the sea-trial tests.

The model's hourly wave record is the ERA5-Ocean cell at 40.0 N, 9.0 W, about 20 km offshore. This script takes the
Open-Meteo marine API's hourly significant wave height at the cell nearest to 40.15 N, 8.93 W from the first of DWD
EWAM, Meteo-France MFWAM and ECMWF WAM that gives at least three whole calendar years, and ERA5-Ocean at the model's
cell over the same years. For each season the 1st to 99th percentiles of the nearshore heights against those of
ERA5-Ocean define a monotone mapping (linear between percentiles, the end ratios held beyond them), which applied to
the 1991-2020 ERA5-Ocean hourly record gives `experiments/data/figueira_waves_hourly_nearshore.csv.gz` (periods
unchanged), with its provenance and descriptive shares in `figueira_waves_hourly_nearshore.json`. --scenarios writes
the `_nearshore` variants of the scenarios listed in this file.

  python experiments/calibration/nearshore_waves.py [--from-files DIR] [--scenarios]

--from-files reads the API's JSON answers saved as DIR/<model>.json or .json.gz (ewam, meteofrance_wave, ecmwf_wam025,
era5_ocean) in place of downloading them, for when the API's daily request limit is reached; the answers the author
saved on 17 December 2026 are kept in `experiments/data/nearshore_api/`.
"""

import argparse
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import subprocess
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import REPOSITORY

sys.path.insert(0, str(REPOSITORY / 'src'))
from yard_sim.catalogs.scheduling import CRANE_SHIFT_HOURS, CRANE_SHIFT_START
from yard_sim.coastal_climate import MONTH_SEASON
from yard_sim.tides import clock_offset

DATA = REPOSITORY / 'experiments' / 'data'
SCENARIOS = REPOSITORY / 'experiments' / 'scenarios'
OFFSHORE_RECORD = DATA / 'figueira_waves_hourly.csv.gz'
NEARSHORE_RECORD = DATA / 'figueira_waves_hourly_nearshore.csv.gz'
NEARSHORE_META = DATA / 'figueira_waves_hourly_nearshore.json'
API = 'https://marine-api.open-meteo.com/v1/marine'
USER_AGENT = 'Mozilla/5.0 (research-client)'
MODELS = ('ewam', 'meteofrance_wave', 'ecmwf_wam025')  # in order of preference
INPUTS = {}  # SHA-256 of each saved answer read with --from-files
NEARSHORE_POINT = (40.15, -8.93)
MODEL_CELL = (40.0, -9.0)
REQUEST_RANGE = ('2021-01-01', '2025-12-31')
WHOLE_YEARS_NEEDED = 3
PERCENTILES = range(1, 100)
TRIAL_WINDOW_HOURS = 4
DESCRIPTIVE_LIMITS = (0.6, 0.75, 0.9, 1.0, 1.2, 2.4)

# The scenarios that get a variant with the nearshore record, and the names of their variants.
GRADED = {
    '24': ('seasonal_metocean_waves_hourly', '2.4'),
    '12': ('seasonal_metocean_waves_hourly_limit12', '1.2'),
    '10': ('seasonal_metocean_waves_hourly_limit10', '1.0'),
    '09': ('seasonal_metocean_waves_hourly_limit09', '0.9'),
    '075': ('seasonal_metocean_waves_hourly_limit075', '0.75'),
    '06': ('seasonal_metocean_waves_hourly_limit06_long', '0.6'),
}
LENGTH_SCALED = 'seasonal_metocean_waves_trial_ittc_hourly_long'


def fetch(model, point):
    query = urllib.parse.urlencode(
        dict(
            latitude=point[0],
            longitude=point[1],
            hourly='wave_height,wave_period',
            models=model,
            start_date=REQUEST_RANGE[0],
            end_date=REQUEST_RANGE[1],
            timezone='GMT',
        )
    )
    result = subprocess.run(
        ['curl', '-s', '-m', '300', '-A', USER_AGENT, f'{API}?{query}'], capture_output=True, text=True, check=False
    )
    return json.loads(result.stdout) if result.stdout.strip().startswith('{') else dict(error=True, reason='no answer')


def answer(model, point, folder):
    """The API's answer for one model, from the saved file if a folder is given, otherwise downloaded."""
    if folder is not None:
        for path in (folder / f'{model}.json', folder / f'{model}.json.gz'):
            if path.exists():
                raw = gzip.decompress(path.read_bytes()) if path.suffix == '.gz' else path.read_bytes()
                INPUTS[model] = hashlib.sha256(raw).hexdigest()
                return json.loads(raw.decode('utf-8-sig'))
        return dict(error=True, reason='no file')
    return fetch(model, point)


def hourly(data):
    """{time_gmt: (hs, period)} of the hours with a height."""
    h = data.get('hourly') or {}
    times, heights = h.get('time') or [], h.get('wave_height') or []
    periods = h.get('wave_period') or [None] * len(times)
    return {t: (hs, p) for t, hs, p in zip(times, heights, periods, strict=False) if hs is not None}


def whole_years(hours):
    """The calendar years with a height in every hour."""
    counts = {}
    for t in hours:
        counts[int(t[:4])] = counts.get(int(t[:4]), 0) + 1
    return sorted(y for y, n in counts.items() if n == (8784 if y % 4 == 0 else 8760))


def season(stamp):
    return MONTH_SEASON[int(stamp[5:7]) - 1]


def percentile(sorted_values, q):
    position = (len(sorted_values) - 1) * q / 100
    lo = int(position)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (position - lo)


def seasonal_percentiles(hours, years):
    by_season = {}
    for t, (hs, _) in hours.items():
        if int(t[:4]) in years:
            by_season.setdefault(season(t), []).append(hs)
    return {s: [percentile(sorted(v), q) for q in PERCENTILES] for s, v in by_season.items()}


def mapped(x, offshore, nearshore):
    """The mapping of one offshore height: linear between percentiles, the end ratios held beyond them."""
    if x <= offshore[0]:
        return x * nearshore[0] / offshore[0] if offshore[0] > 0 else nearshore[0]
    if x >= offshore[-1]:
        return x * nearshore[-1] / offshore[-1]
    for i in range(len(offshore) - 1):
        lo, hi = offshore[i], offshore[i + 1]
        if lo <= x <= hi:
            if hi == lo:
                return (nearshore[i] + nearshore[i + 1]) / 2
            return nearshore[i] + (nearshore[i + 1] - nearshore[i]) * (x - lo) / (hi - lo)
    raise ValueError(x)


def read_record(path):
    with gzip.open(path, 'rt', encoding='utf-8-sig') as fh:
        return [(r['time_gmt'], float(r['hs_m']), r['period_s']) for r in csv.DictReader(fh)]


def write_record(path, rows):
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow(('time_gmt', 'hs_m', 'period_s'))
    writer.writerows(rows)
    # A fixed modification time keeps the compressed file the same from run to run.
    with open(path, 'wb') as raw, gzip.GzipFile(fileobj=raw, mode='wb', mtime=0) as fh:
        fh.write(buffer.getvalue().encode('utf-8'))


def clock_ahead(date):
    """Hours by which the yard's clock runs ahead of GMT on a calendar date. The model's year starts on 1 March."""
    day = dt.date.fromisoformat(date)
    return int(clock_offset((day - dt.date(day.year, 3, 1)).days % 365 + 1))


def open_days(rows, limit, window=TRIAL_WINDOW_HOURS):
    """(date, whether a run of `window` hours stays under the limit inside the normal shift), whole days."""
    days = {}
    for t, hs, _ in rows:
        days.setdefault(t[:10], {})[int(t[11:13])] = hs
    shift_end = CRANE_SHIFT_START + CRANE_SHIFT_HOURS['normal']
    result = []
    for date, by_hour in days.items():
        if len(by_hour) != 24:
            continue
        offset = clock_ahead(date)
        is_open = any(
            all(by_hour[(h - offset) % 24] < limit for h in range(start, start + window))
            for start in range(CRANE_SHIFT_START, shift_end - window + 1)
        )
        result.append((date, is_open))
    return result


def window_shares(rows):
    """For each limit, the share of days with an open trial window."""
    shares = {}
    for limit in DESCRIPTIVE_LIMITS:
        days = open_days(rows, limit)
        shares[str(limit)] = round(100 * sum(is_open for _, is_open in days) / len(days), 1)
    return shares


def build(folder):
    tried = []
    chosen = None
    for model in MODELS:
        data = answer(model, NEARSHORE_POINT, folder)
        if data.get('error'):
            tried.append(dict(model=model, error=data.get('reason')))
            continue
        hours = hourly(data)
        years = whole_years(hours)
        tried.append(dict(model=model, whole_years=years))
        if len(years) >= WHOLE_YEARS_NEEDED:
            chosen = dict(model=model, data=data, hours=hours, years=years)
            break
    if chosen is None:
        return dict(made=False, reason='no model returned three whole calendar years', tried=tried)
    era5 = answer('era5_ocean', MODEL_CELL, folder)
    if era5.get('error'):
        return dict(made=False, reason=f'ERA5-Ocean not available: {era5.get("reason")}', tried=tried)
    era5_hours = hourly(era5)
    years = [y for y in chosen['years'] if y in whole_years(era5_hours)]
    if len(years) < WHOLE_YEARS_NEEDED:
        return dict(made=False, reason='ERA5-Ocean lacks the chosen model years', tried=tried)
    nearshore = seasonal_percentiles(chosen['hours'], years)
    offshore = seasonal_percentiles(era5_hours, years)
    rows = read_record(OFFSHORE_RECORD)
    new_rows = [(t, f'{mapped(hs, offshore[season(t)], nearshore[season(t)]):.2f}', p) for t, hs, p in rows]
    write_record(NEARSHORE_RECORD, new_rows)
    return dict(
        made=True,
        tried=tried,
        model=chosen['model'],
        requested_point=NEARSHORE_POINT,
        model_cell=(chosen['data'].get('latitude'), chosen['data'].get('longitude')),
        era5_requested_cell=MODEL_CELL,
        era5_cell=(era5.get('latitude'), era5.get('longitude')),
        common_years=years,
        percentiles_1_50_99={
            s: dict(
                offshore=[round(offshore[s][i], 2) for i in (0, 49, 98)],
                nearshore=[round(nearshore[s][i], 2) for i in (0, 49, 98)],
            )
            for s in sorted(nearshore)
        },
        days_with_a_4h_window_pct=dict(
            offshore=window_shares(rows),
            nearshore=window_shares([(t, float(hs), p) for t, hs, p in new_rows]),
        ),
        saved_answers_sha256=dict(INPUTS) or None,
        record=str(NEARSHORE_RECORD.relative_to(REPOSITORY)),
        record_sha256=hashlib.sha256(NEARSHORE_RECORD.read_bytes()).hexdigest(),
    )


def variant(base, name, title, **changes):
    c = json.loads((SCENARIOS / f'{base}.json').read_text(encoding='utf-8'))
    c.update(changes)
    c['name'] = title
    c['source'] = f'As {base}.json, with the nearshore-equivalent hourly wave record (PROTOCOL.md, decision 41)'
    c['wave_record_hourly'] = str(NEARSHORE_RECORD.relative_to(REPOSITORY))
    (SCENARIOS / f'{name}.json').write_text(json.dumps(c, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return name


def scenarios():
    names = []
    for code, (base, limit) in GRADED.items():
        names.append(
            variant(
                base,
                f'seasonal_metocean_waves_hourly_limit{code}_nearshore',
                f'Marine rules, nearshore hourly trial windows, sea-trial limit {limit} m (decision 41)',
                horizon_days=6000,
                opening_cash_eur=1_000_000_000,
            )
        )
        three = f'seasonal_metocean_waves_hourly_limit{code}_slipways3'
        names.append(
            variant(
                three,
                f'{three}_nearshore',
                f'Three slipway positions, nearshore hourly trial windows, sea-trial limit {limit} m (decision 41)',
            )
        )
    names.append(
        variant(
            LENGTH_SCALED,
            f'{LENGTH_SCALED}_nearshore',
            'ITTC-derived sea-trial limits, nearshore hourly trial windows (decision 41)',
        )
    )
    return names


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--from-files', type=Path, help='folder of saved API answers (<model>.json)')
    parser.add_argument('--scenarios', action='store_true', help='write the _nearshore scenario variants')
    args = parser.parse_args(argv)
    if args.scenarios:
        print('\n'.join(scenarios()))
        return
    result = build(args.from_files)
    NEARSHORE_META.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=1))


if __name__ == '__main__':
    main()
