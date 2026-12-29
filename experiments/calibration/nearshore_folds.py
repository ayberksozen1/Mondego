"""Nearshore records fitted to two of the three years, and their capacity scenarios.

For each year of 2023-2025 left out, the seasonal mapping of nearshore_waves.py is fitted to EWAM against ERA5-Ocean
over the other two years and applied to the 1991-2020 ERA5-Ocean hourly record, giving
`data/figueira_waves_hourly_nearshore_fitYYYY_YYYY.csv.gz`. For each record and the limits of 0.6 and 0.75 m it writes
layout B's scenario (a copy of the `_nearshore` graded-limit scenario) and layout C's (a copy of the
`_slipways3_nearshore` scenario), each with only the wave record changed and EDD alone.

  python experiments/calibration/nearshore_folds.py [--from-files experiments/data/nearshore_api]
"""

import argparse
import hashlib
import json
from pathlib import Path

from nearshore_waves import (
    DATA,
    MODEL_CELL,
    NEARSHORE_POINT,
    OFFSHORE_RECORD,
    REPOSITORY,
    SCENARIOS,
    answer,
    hourly,
    mapped,
    read_record,
    season,
    seasonal_percentiles,
    whole_years,
    window_shares,
    write_record,
)

LIMITS = {'06': 0.6, '075': 0.75}


def record_path(years):
    return DATA / f'figueira_waves_hourly_nearshore_fit{years[0]}_{years[1]}.csv.gz'


def scenario(base, name, record, years):
    c = json.loads((SCENARIOS / f'{base}.json').read_text(encoding='utf-8'))
    c['name'] = f'{c["name"].removesuffix(" (decision 41)")}, mapping fitted to {years[0]} and {years[1]} (decision 43)'
    c['source'] = f'As {base}.json, with the nearshore record fitted to {years[0]} and {years[1]} and EDD alone'
    c['wave_record_hourly'] = str(record.relative_to(REPOSITORY))
    c['rules'] = ['edd']
    (SCENARIOS / f'{name}.json').write_text(json.dumps(c, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return name


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--from-files', type=Path, default=DATA / 'nearshore_api')
    args = parser.parse_args(argv)
    ewam = hourly(answer('ewam', NEARSHORE_POINT, args.from_files))
    era5 = hourly(answer('era5_ocean', MODEL_CELL, args.from_files))
    years = [y for y in whole_years(ewam) if y in whole_years(era5)]
    rows = read_record(OFFSHORE_RECORD)
    made = []
    for left_out in years:
        fit = [y for y in years if y != left_out]
        nearshore = seasonal_percentiles(ewam, fit)
        offshore = seasonal_percentiles(era5, fit)
        record = record_path(fit)
        new_rows = [(t, f'{mapped(hs, offshore[season(t)], nearshore[season(t)]):.2f}', p) for t, hs, p in rows]
        write_record(record, new_rows)
        names = []
        for code in LIMITS:
            names.append(
                scenario(
                    f'seasonal_metocean_waves_hourly_limit{code}_nearshore',
                    f'seasonal_metocean_waves_hourly_limit{code}_nearshore_fit{fit[0]}_{fit[1]}',
                    record,
                    fit,
                )
            )
            names.append(
                scenario(
                    f'seasonal_metocean_waves_hourly_limit{code}_slipways3_nearshore',
                    f'seasonal_metocean_waves_hourly_limit{code}_slipways3_nearshore_fit{fit[0]}_{fit[1]}',
                    record,
                    fit,
                )
            )
        made.append(
            dict(
                fitted_on=fit,
                left_out=left_out,
                record=str(record.relative_to(REPOSITORY)),
                record_sha256=hashlib.sha256(record.read_bytes()).hexdigest(),
                days_with_a_4h_window_pct=window_shares([(t, float(hs), p) for t, hs, p in new_rows]),
                scenarios=names,
            )
        )
    meta = DATA / 'figueira_waves_hourly_nearshore_folds.json'
    meta.write_text(json.dumps(dict(decision=43, folds=made), indent=2) + '\n', encoding='utf-8')
    print(json.dumps(made, indent=1))


if __name__ == '__main__':
    main()
