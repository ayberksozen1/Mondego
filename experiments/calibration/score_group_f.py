"""Score the third test collection, group F: commercial craft of 7 to 25 m.

Group F records are all test records, kept in `experiments/data/open_build_records_F.csv` with the columns of group E.
They are scored as group E is: the matching and measures of `validate.py`, for group F alone and pooled with group E
and the first validation set, each with and without the records flagged `class_in_first_collection`; and the implied
time scale for commercial records, from all dated records. Every group F record is commercial, so it takes the roles
of group B.

  python experiments/calibration/score_group_f.py OUT [--uncalibrated-build-times build_times.csv]
"""

import argparse
import csv
import json
import sys
from pathlib import Path

from compare_open_data import RECORDS, split_of
from score_group_e import RECORDS_E, _read, implied_time_scale
from validate import catalogue, predict, read_build_times, score

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import DEFAULT_GAME, load_game

RECORDS_F = RECORDS.with_name('open_build_records_F.csv')


def as_commercial(record):
    """A group F record in the form validate.py reads: a commercial record of group E."""
    return dict(record, group='E', operator='commercial')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('output', type=Path)
    parser.add_argument('--uncalibrated-build-times', type=Path)
    parser.add_argument('--records-f', type=Path, default=RECORDS_F)
    args = parser.parse_args(argv)
    designs, time_scale, design_share = catalogue(load_game(DEFAULT_GAME))
    built = read_build_times(args.uncalibrated_build_times) if args.uncalibrated_build_times else None
    versions = ('uncalibrated', 'calibrated') if built else ('calibrated',)
    first, group_e, group_f = _read(RECORDS), _read(RECORDS_E), _read(args.records_f)
    assert all(r['group'] == 'F' and r['operator'] == 'commercial' for r in group_f)
    assert not {r['record_id'] for r in group_f} & {r['record_id'] for r in first + group_e}

    def rows_of(records):
        rows = []
        for record in records:
            row = predict(record, designs, built, time_scale, design_share)
            if row:
                row['class_in_first_collection'] = int(record.get('class_in_first_collection') == '1')
                rows.append(row)
        return rows

    rows_f = rows_of([as_commercial(r) for r in group_f])
    for row in rows_f:
        row['group'] = 'F'
    rows_e = rows_of(group_e)
    rows_validation = rows_of([r for r in first if split_of(r['record_id']) == 'validation'])
    sets = {
        'group_F': rows_f,
        'group_F_without_flagged': [r for r in rows_f if not r['class_in_first_collection']],
        'pooled_E_F_validation': rows_validation + rows_e + rows_f,
        'pooled_without_flagged': [r for r in rows_validation + rows_e + rows_f if not r['class_in_first_collection']],
    }
    result = dict(
        records=dict(
            group_F=len(group_f),
            group_F_scored=len(rows_f),
            group_F_flagged=sum(r['class_in_first_collection'] for r in rows_f),
            group_E_scored=len(rows_e),
            first_validation_scored=len(rows_validation),
        ),
        scores={name: score(rows, versions) for name, rows in sets.items()},
        by_role={
            role: score([r for r in rows_f if r['role'] == role], versions)
            for role in sorted({r['role'] for r in rows_f})
        },
        implied_time_scale=implied_time_scale(
            first + group_e + [as_commercial(r) for r in group_f], designs, design_share
        ),
        model_time_scale=time_scale,
    )
    args.output.mkdir(parents=True, exist_ok=True)
    with open(args.output / 'group_F_records.csv', 'w', newline='') as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows_f[0]))
        writer.writeheader()
        writer.writerows(rows_f)
    (args.output / 'group_F.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=1))


if __name__ == '__main__':
    main()
