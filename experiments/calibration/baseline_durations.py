"""A simple reference predictor for build durations.

Ordinary least squares of log contract-to-delivery days on log length, with a separate intercept for naval designs,
fitted to the calibration records that have a contract-to-delivery span. It predicts the held-out records and the
group E records with both dates (with and without the hulls of classes already collected); the model's calibrated
predictions on the same records are reported beside: median ratio of predicted to observed, median absolute error in
days, Spearman rank correlation and the share within a factor of 1.5. Paired by record: each record's absolute error
of the model minus that of the regression, in days and in absolute log ratio, with its median, a 95 % percentile
bootstrap interval of that median (10,000 resamples of the records, seed 43) and the number of records on which the
model's error is the smaller.

  python experiments/calibration/baseline_durations.py OUT.json
"""

import argparse
import csv
import json
import math
import random
import statistics
import sys
from pathlib import Path

from compare_open_data import RECORDS, split_of
from validate import catalogue, predict, role_of

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import DEFAULT_GAME, load_game

RECORDS_E = RECORDS.with_name('open_build_records_E.csv')
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 43


def read(path):
    with open(path, newline='', encoding='utf-8') as fh:
        return list(csv.DictReader(fh))


def features(record):
    return [1.0, math.log(float(record['length_m'])), 1.0 if role_of(record) == 'naval' else 0.0]


def least_squares(x, y):
    n = len(x[0])
    ata = [[sum(row[i] * row[j] for row in x) for j in range(n)] for i in range(n)]
    aty = [sum(row[i] * v for row, v in zip(x, y, strict=True)) for i in range(n)]
    a = [ata[i] + [aty[i]] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(col + 1, n):
            f = a[r][col] / a[col][col]
            for c in range(col, n + 1):
                a[r][c] -= f * a[col][c]
    coef = [0.0] * n
    for r in reversed(range(n)):
        coef[r] = (a[r][n] - sum(a[r][c] * coef[c] for c in range(r + 1, n))) / a[r][r]
    return coef


def ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    out = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            out[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return out


def spearman(a, b):
    ra, rb = ranks(a), ranks(b)
    ma, mb = statistics.fmean(ra), statistics.fmean(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb, strict=True))
    den = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return num / den if den else float('nan')


def measures(predicted, observed):
    ratios = [p / o for p, o in zip(predicted, observed, strict=True)]
    return dict(
        n=len(observed),
        median_ratio=round(statistics.median(ratios), 3),
        median_absolute_error_days=round(
            statistics.median(abs(p - o) for p, o in zip(predicted, observed, strict=True)), 1
        ),
        spearman=round(spearman(predicted, observed), 3),
        within_factor_1_5_pct=round(100 * sum(1 / 1.5 <= r <= 1.5 for r in ratios) / len(ratios), 1),
    )


def paired(model, reference, observed):
    """The model's absolute error minus the regression's, record by record."""

    def summary(differences, digits):
        rng = random.Random(BOOTSTRAP_SEED)
        n = len(differences)
        medians = sorted(
            statistics.median(rng.choice(differences) for _ in range(n)) for _ in range(BOOTSTRAP_RESAMPLES)
        )
        low = medians[int(0.025 * BOOTSTRAP_RESAMPLES)]
        high = medians[int(0.975 * BOOTSTRAP_RESAMPLES) - 1]
        return dict(
            median=round(statistics.median(differences), digits),
            bootstrap_95=[round(low, digits), round(high, digits)],
            model_smaller=sum(d < 0 for d in differences),
            reference_smaller=sum(d > 0 for d in differences),
            ties=sum(d == 0 for d in differences),
        )

    days = [abs(m - o) - abs(r - o) for m, r, o in zip(model, reference, observed, strict=True)]
    logs = [abs(math.log(m / o)) - abs(math.log(r / o)) for m, r, o in zip(model, reference, observed, strict=True)]
    return dict(absolute_error_days=summary(days, 1), absolute_log_ratio=summary(logs, 3))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('output', type=Path)
    args = parser.parse_args(argv)
    designs, time_scale, design_share = catalogue(load_game(DEFAULT_GAME))
    first = read(RECORDS)

    def scored(records):
        rows = []
        for r in records:
            row = predict(r, designs, None, time_scale, design_share)
            if row and row['observed_contract_to_delivery'] != '':
                rows.append((r, row))
        return rows

    training = scored([r for r in first if split_of(r['record_id']) == 'calibration'])
    coef = least_squares(
        [features(r) for r, _ in training],
        [math.log(float(row['observed_contract_to_delivery'])) for _, row in training],
    )
    group_e = read(RECORDS_E)
    sets = {
        'held_out': scored([r for r in first if split_of(r['record_id']) == 'validation']),
        'group_E': scored(group_e),
        'group_E_without_classes_already_collected': scored(
            [r for r in group_e if r['class_in_first_collection'] != '1']
        ),
    }
    result = dict(
        training_records=len(training),
        coefficients=dict(intercept=round(coef[0], 4), log_length=round(coef[1], 4), naval=round(coef[2], 4)),
        sets={},
    )
    for name, rows in sets.items():
        observed = [float(row['observed_contract_to_delivery']) for _, row in rows]
        model = [float(row['calibrated_contract_to_delivery']) for _, row in rows]
        reference = [math.exp(sum(c * f for c, f in zip(coef, features(r), strict=True))) for r, _ in rows]
        result['sets'][name] = dict(
            model=measures(model, observed),
            reference=measures(reference, observed),
            model_minus_reference=paired(model, reference, observed),
        )
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=1))


if __name__ == '__main__':
    main()
