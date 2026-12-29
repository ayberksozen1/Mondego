"""Score the validation records against the uncalibrated and the calibrated catalogue.

Predicted durations for a record come from the two nearest designs of its role and hull material,
interpolated in log length:

- calibrated: contract to delivery = quoted period x RESEARCH_TIME_SCALE; construction start to delivery =
  (1 - DESIGN_SHARE) x quoted period x RESEARCH_TIME_SCALE;
- uncalibrated: the quoted period before calibration, and the one-order build time measured before the
  calibration (`build_times.csv` of `model_build_times.py` run on the uncalibrated catalogue).

Records that state the time of a stock boat, a series programme, a prototype or an unmanned craft are left out,
as in the calibration.

  python experiments/calibration/validate.py UNCALIBRATED_build_times.csv OUT
"""

import argparse
import csv
import json
import math
import sys
from pathlib import Path

from compare_open_data import RECORDS, ROLE_OF_TYPE, agreement, durations, material_of, split_of

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import DEFAULT_GAME, load_game

EXCLUDED = ('stock', 'series contract', 'programme', '40-boat', 'prototype', 'unmanned')


def interpolate(pool, length, key):
    pool = sorted(pool, key=lambda d: d['length_m'])
    below = [d for d in pool if d['length_m'] <= length]
    above = [d for d in pool if d['length_m'] >= length]
    lo, hi = (below[-1], above[0]) if below and above else ((pool[0], pool[1]) if not below else (pool[-2], pool[-1]))
    if lo['length_m'] == hi['length_m']:
        return (lo[key] + hi[key]) / 2
    w = (math.log(length) - math.log(lo['length_m'])) / (math.log(hi['length_m']) - math.log(lo['length_m']))
    return math.exp(math.log(lo[key]) + w * (math.log(hi[key]) - math.log(lo[key])))


def candidates(designs, role, material):
    for pool in (
        [d for d in designs if d['role'] == role and d['hull_material'] == material],
        [d for d in designs if d['hull_material'] == material],
        [d for d in designs if d['role'] == role],
        designs,
    ):
        if len(pool) >= 2:
            return pool
    return designs


def catalogue(module):
    """The catalogue's designs with their quoted periods, the research time scale and the design share."""
    package = module.Game.__module__.split('.')[0]
    vessels = __import__(package + '.catalogs.vessels', fromlist=['x'])
    calibration = __import__(package + '.catalogs.calibration', fromlist=['x'])
    designs = [
        dict(
            design=key,
            role=vessels.vessel_role(key),
            hull_material=boat['hull_material'],
            length_m=float(boat['length']),
            quoted_calibrated=float(boat['duration']),
            quoted_uncalibrated=float(vessels.UNCALIBRATED_NEW_BUILDS[key]['duration']),
        )
        for key, boat in vessels.BOAT_TYPES.items()
    ]
    return designs, calibration.RESEARCH_TIME_SCALE, calibration.DESIGN_SHARE


def read_build_times(path):
    """The one-order build times measured on the uncalibrated catalogue (`model_build_times.py`)."""
    with open(path, newline='') as fh:
        return [
            dict(d, length_m=float(d['length_m']), build_days=float(d['build_days_median'])) for d in csv.DictReader(fh)
        ]


def role_of(record):
    """The catalogue role of a record: by group, or for group E by its operator (government as group A)."""
    group = record['group']
    if group == 'E':
        group = 'A' if record.get('operator') == 'government' else 'B'
    return ROLE_OF_TYPE.get((group, record['type_class']), 'work')


def observed_spans(record):
    """Observed contract-to-delivery and start-to-delivery days, or None for a record the test leaves out."""
    if not record['length_m']:
        return None
    note = (record['notes'] + ' ' + record.get('duration_event_pair', '')).lower()
    if any(t in note for t in EXCLUDED):
        return None
    span = durations(record)
    c2d = span['contract_to_delivery']
    if (
        c2d is None
        and record.get('stated_duration_days')
        and record.get('duration_event_pair') in ('order_to_delivery', 'contract_to_delivery')
    ):
        c2d = float(record['stated_duration_days'])
    s2d = span['start_to_delivery']
    if not ((c2d or 0) > 0 or (s2d or 0) > 0):
        return None
    return (c2d if (c2d or 0) > 0 else None), (s2d if (s2d or 0) > 0 else None)


def predict(record, designs, built, time_scale, design_share):
    """One scored row: the record's observed spans and the model's, or None if the record is left out."""
    spans = observed_spans(record)
    if spans is None:
        return None
    c2d, s2d = spans
    role, material, length = role_of(record), material_of(record['hull_material']), float(record['length_m'])
    pool = candidates(designs, role, material)
    q_cal = interpolate(pool, length, 'quoted_calibrated')
    row = dict(
        record_id=record['record_id'],
        group=record['group'],
        role=role,
        length_m=length,
        observed_contract_to_delivery=c2d or '',
        observed_start_to_delivery=s2d or '',
        calibrated_contract_to_delivery=round(q_cal * time_scale, 1),
        calibrated_start_to_delivery=round(q_cal * time_scale * (1 - design_share), 1),
        quoted_calibrated=round(q_cal, 1),
    )
    if built is not None:
        row.update(
            uncalibrated_contract_to_delivery=round(interpolate(pool, length, 'quoted_uncalibrated'), 1),
            uncalibrated_start_to_delivery=round(
                interpolate(candidates(built, role, material), length, 'build_days'), 1
            ),
        )
    return row


def score(rows, versions=('uncalibrated', 'calibrated')):
    """The measures and agreement verdict for each span and catalogue version (three records at least)."""
    result = {}
    for span in ('contract_to_delivery', 'start_to_delivery'):
        pairs = [r for r in rows if r['observed_' + span] != '']
        observed = [float(r['observed_' + span]) for r in pairs]
        for version in versions:
            if len(pairs) >= 3:
                measures = agreement([r[f'{version}_{span}'] for r in pairs], observed)
                measures['agreement'] = 0.8 <= measures['median_ratio'] <= 1.25 and measures['spearman'] >= 0.5
                result[f'{span}_{version}'] = measures
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('uncalibrated_build_times', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args(argv)
    designs, time_scale, design_share = catalogue(load_game(DEFAULT_GAME))
    built = read_build_times(args.uncalibrated_build_times)
    with open(RECORDS, newline='', encoding='utf-8') as fh:
        records = [r for r in csv.DictReader(fh) if split_of(r['record_id']) == 'validation']
    rows = [row for row in (predict(r, designs, built, time_scale, design_share) for r in records) if row]
    for row in rows:
        del row['role'], row['quoted_calibrated']
    args.output.mkdir(parents=True, exist_ok=True)
    with open(args.output / 'validation_records.csv', 'w', newline='') as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    result = score(rows)
    (args.output / 'validation.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=1))


if __name__ == '__main__':
    main()
