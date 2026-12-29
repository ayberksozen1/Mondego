"""Score the second test collection, group E, against the calibrated catalogue.

Group E records are all test records: none was used to choose or fit anything. They are kept in
`experiments/data/open_build_records_E.csv`, with the columns of the first collection plus `operator` (government or
commercial, which sets the role as for groups A and B) and `class_in_first_collection` (1 when a vessel of the same
design and builder is in the first collection).

The matching and the measures of `validate.py`, for group E alone and pooled with the first validation set, each with
and without the flagged records. Secondary: the time scale that all dated records imply, the median of observed
contract-to-delivery days over the matched design's quoted period, for government and for commercial records, with a
bootstrap 95 % interval, set against the range 4.7 to 8.25 that the article's robustness test samples.

  python experiments/calibration/score_group_e.py OUT [--uncalibrated-build-times build_times.csv]
"""

import argparse
import csv
import json
import random
import statistics
import sys
from pathlib import Path

from compare_open_data import RECORDS, split_of
from validate import catalogue, predict, read_build_times, score

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import DEFAULT_GAME, load_game

RECORDS_E = RECORDS.with_name('open_build_records_E.csv')
ROBUSTNESS_RANGE = (4.7, 8.25)


def _read(path):
    with open(path, newline='', encoding='utf-8') as fh:
        return list(csv.DictReader(fh))


def operator_of(record):
    """Government for group A, commercial for group B, the recorded operator for group E."""
    if record['group'] == 'E':
        return record['operator']
    return 'government' if record['group'] == 'A' else 'commercial'


def median_ci(values, seed=1, draws=2000):
    """Median with a bootstrap 95 % interval."""
    rng = random.Random(seed)
    boots = sorted(statistics.median(rng.choices(values, k=len(values))) for _ in range(draws))
    return dict(
        n=len(values),
        median=statistics.median(values),
        ci95=[boots[int(0.025 * draws) - 1], boots[int(0.975 * draws) - 1]],
    )


def implied_time_scale(records, designs, design_share):
    """Observed contract-to-delivery days over the matched design's calibrated quoted period, by operator."""
    ratios = {'government': [], 'commercial': []}
    for record in records:
        row = predict(record, designs, None, 1.0, design_share)
        if row and row['observed_contract_to_delivery'] != '':
            ratios[operator_of(record)].append(float(row['observed_contract_to_delivery']) / row['quoted_calibrated'])
    result = {key: median_ci(values) for key, values in ratios.items() if len(values) >= 3}
    for key, values in result.items():
        result[key]['within_robustness_range'] = ROBUSTNESS_RANGE[0] <= values['median'] <= ROBUSTNESS_RANGE[1]
    result['robustness_range'] = list(ROBUSTNESS_RANGE)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('output', type=Path)
    parser.add_argument('--uncalibrated-build-times', type=Path)
    parser.add_argument('--records-e', type=Path, default=RECORDS_E)
    args = parser.parse_args(argv)
    designs, time_scale, design_share = catalogue(load_game(DEFAULT_GAME))
    built = read_build_times(args.uncalibrated_build_times) if args.uncalibrated_build_times else None
    versions = ('uncalibrated', 'calibrated') if built else ('calibrated',)
    first = _read(RECORDS)
    group_e = _read(args.records_e)
    assert all(r['group'] == 'E' for r in group_e) and not {r['record_id'] for r in group_e} & {
        r['record_id'] for r in first
    }

    def rows_of(records):
        return [row for row in (predict(r, designs, built, time_scale, design_share) for r in records) if row]

    flagged = {r['record_id'] for r in group_e if r['class_in_first_collection'] == '1'}
    rows_e = rows_of(group_e)
    for row in rows_e:
        row['class_in_first_collection'] = int(row['record_id'] in flagged)
    rows_validation = rows_of([r for r in first if split_of(r['record_id']) == 'validation'])
    sets = {
        'group_E': rows_e,
        'group_E_without_flagged': [r for r in rows_e if not r['class_in_first_collection']],
        'pooled': rows_validation + rows_e,
        'pooled_without_flagged': rows_validation + [r for r in rows_e if not r['class_in_first_collection']],
    }
    result = dict(
        records=dict(
            group_E=len(group_e),
            group_E_scored=len(rows_e),
            group_E_flagged=len(flagged),
            first_validation_scored=len(rows_validation),
        ),
        scores={name: score(rows, versions) for name, rows in sets.items()},
        by_role={
            role: score([r for r in rows_e if r['role'] == role], versions)
            for role in sorted({r['role'] for r in rows_e})
        },
        implied_time_scale=implied_time_scale(first + group_e, designs, design_share),
        model_time_scale=time_scale,
    )
    args.output.mkdir(parents=True, exist_ok=True)
    with open(args.output / 'group_E_records.csv', 'w', newline='') as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows_e[0]))
        writer.writeheader()
        writer.writerows(rows_e)
    (args.output / 'group_E.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=1))


if __name__ == '__main__':
    main()
