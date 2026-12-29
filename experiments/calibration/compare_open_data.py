"""Build records of real vessels against the model's catalogue.

Reads the open build records (`experiments/data/open_build_records.csv`) and the model's build times
(`build_times.csv` of `model_build_times.py`), assigns each record to calibration or validation by the
SHA-256 digest of its id, matches it to the catalogue, and writes:

  records_with_durations.csv  every record with its durations, split and matched model values
  fits.json                   log-log fits of duration on length, on calibration records only
  validation.json             the agreement measures on validation records (with --validate
                              only, once the calibration is fixed)

  python experiments/calibration/compare_open_data.py results/model_build_times/build_times.csv OUT
"""

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import random
import statistics
from pathlib import Path

RECORDS = Path(__file__).resolve().parents[1] / 'data' / 'open_build_records.csv'
ROLE_OF_TYPE = {
    # group A, navies and government agencies
    ('A', 'patrol'): 'naval',
    ('A', 'sar'): 'work',
    ('A', 'pilot'): 'work',
    ('A', 'survey_research'): 'naval',
    ('A', 'training'): 'naval',
    ('A', 'fireboat'): 'naval',
    ('A', 'tug'): 'naval',
    ('A', 'buoy_tender'): 'naval',
    ('A', 'logistics'): 'naval',
    ('A', 'other'): 'naval',
    # group B, commercial and leisure
    ('B', 'yacht'): 'leisure',
    ('B', 'dive'): 'leisure',
}


def split_of(record_id):
    """Validation if the last hexadecimal digit of the id's SHA-256 digest is 0 to 4."""
    return 'validation' if hashlib.sha256(record_id.encode('utf-8')).hexdigest()[-1] in '01234' else 'calibration'


def _date(text):
    return dt.date.fromisoformat(text) if text else None


def durations(row):
    contract, start, launch, delivery = (
        _date(row.get(k, '')) for k in ('contract_date', 'start_date', 'launch_date', 'delivery_date')
    )

    def days(a, b):
        return (b - a).days if a and b else None

    return dict(
        contract_to_delivery=days(contract, delivery),
        start_to_delivery=days(start, delivery),
        start_to_launch=days(start, launch),
        launch_to_delivery=days(launch, delivery),
    )


def material_of(text):
    text = (text or '').lower()
    if text.startswith('steel'):
        return 'steel'
    return text or None


def match(row, designs):
    """Model values for a record: the two nearest designs of its role and hull material, in log length."""
    role = ROLE_OF_TYPE.get((row['group'], row['type_class']), 'work')
    material = material_of(row['hull_material'])
    length = float(row['length_m'])
    for pool in (
        [d for d in designs if d['role'] == role and d['hull_material'] == material],
        [d for d in designs if d['hull_material'] == material],
        [d for d in designs if d['role'] == role],
        designs,
    ):
        if len(pool) >= 2:
            break
    pool = sorted(pool, key=lambda d: d['length_m'])
    below = [d for d in pool if d['length_m'] <= length]
    above = [d for d in pool if d['length_m'] >= length]
    if below and above:
        lo, hi = below[-1], above[0]
        extrapolated = False
    else:
        lo, hi = (pool[0], pool[1]) if not below else (pool[-2], pool[-1])
        extrapolated = True

    def interp(key):
        if lo['length_m'] == hi['length_m']:
            return (lo[key] + hi[key]) / 2
        w = (math.log(length) - math.log(lo['length_m'])) / (math.log(hi['length_m']) - math.log(lo['length_m']))
        return math.exp(math.log(lo[key]) + w * (math.log(hi[key]) - math.log(lo[key])))

    return dict(
        model_role=role,
        model_designs=f'{lo["design"]}|{hi["design"]}',
        model_extrapolated=extrapolated,
        model_build_days=round(interp('build_days_median'), 1),
        model_quoted_days=round(interp('quoted_days'), 1),
        model_person_hours=round(interp('person_hours_mean'), 0),
    )


def loglog_fit(points):
    """Least-squares fit of log(duration) = a + b log(length); returns a, b, n and the residual SD."""
    xs = [math.log(x) for x, _ in points]
    ys = [math.log(y) for _, y in points]
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    a = my - b * mx
    resid = [y - (a + b * x) for x, y in zip(xs, ys)]
    sd = math.sqrt(sum(r * r for r in resid) / max(1, len(resid) - 2))
    return dict(a=a, b=b, n=len(points), residual_sd_log=sd)


def spearman(xs, ys):
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2
            i = j + 1
        return r

    rx, ry = ranks(xs), ranks(ys)
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else float('nan')


def agreement(model, observed, seed=1):
    ratios = [m / o for m, o in zip(model, observed)]
    rng = random.Random(seed)
    boots = sorted(statistics.median(rng.choices(ratios, k=len(ratios))) for _ in range(2000))
    return dict(
        n=len(ratios),
        median_ratio=statistics.median(ratios),
        median_ratio_ci95=[boots[49], boots[1949]],
        share_within_factor_1_5=sum(1 for r in ratios if 1 / 1.5 <= r <= 1.5) / len(ratios),
        spearman=spearman(model, observed),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('build_times', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--records', type=Path, default=RECORDS)
    parser.add_argument(
        '--validate',
        action='store_true',
        help='also score the validation records, once the calibration is fixed',
    )
    args = parser.parse_args(argv)
    designs = []
    with open(args.build_times, newline='') as fh:
        for d in csv.DictReader(fh):
            for k in ('length_m', 'quoted_days', 'build_days_median', 'person_hours_mean'):
                d[k] = float(d[k])
            designs.append(d)
    rows = []
    with open(args.records, newline='', encoding='utf-8') as fh:
        for r in csv.DictReader(fh):
            if not r.get('length_m'):
                continue
            r.update(durations(r))
            r['split'] = split_of(r['record_id'])
            r.update(match(r, designs))
            rows.append(r)
    args.output.mkdir(parents=True, exist_ok=True)
    with open(args.output / 'records_with_durations.csv', 'w', newline='', encoding='utf-8') as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    fits, validation = {}, {}
    for key, model_key in (('start_to_delivery', 'model_build_days'), ('contract_to_delivery', 'model_quoted_days')):
        cal = [(float(r['length_m']), r[key]) for r in rows if r['split'] == 'calibration' and (r[key] or 0) > 0]
        if len(cal) >= 3:
            fits[key] = loglog_fit(cal)
        val = [r for r in rows if r['split'] == 'validation' and (r[key] or 0) > 0]
        if args.validate and len(val) >= 3:
            validation[key] = agreement([r[model_key] for r in val], [r[key] for r in val])
    (args.output / 'fits.json').write_text(json.dumps(fits, indent=2) + '\n')
    if args.validate:
        (args.output / 'validation.json').write_text(json.dumps(validation, indent=2) + '\n')
    print(json.dumps(dict(records=len(rows), fits=fits), indent=1))


if __name__ == '__main__':
    main()
