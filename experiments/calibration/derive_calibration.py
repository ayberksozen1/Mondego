"""Calibration targets from the open records, on calibration records only.

Durations come from `data/open_build_records.csv`; prices and weights from `data/open_engineering/`. Every record is
split by the SHA-256 digest of its id, and only calibration records enter a fit. Prices are converted to euros at
Eurostat's annual average exchange rate of their year and to 2025 euros with the euro-area HICP (both in
`eurostat_rates.json`).

  targets.json   duration fits by group, design-and-procurement time, share of build time before launch,
                 price and weight ratios to the catalogue
  prices.csv     each priced record against the catalogue
  weights.csv    each weighed record against the catalogue

  python experiments/calibration/derive_calibration.py results/model_build_times/build_times.csv OUT
"""

import argparse
import csv
import json
import math
import statistics
import sys
from pathlib import Path

from compare_open_data import RECORDS, durations, material_of, split_of

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import DEFAULT_GAME, load_game

HERE = Path(__file__).resolve().parent
ENGINEERING = HERE.parent / 'data' / 'open_engineering'
RATES = HERE / 'eurostat_rates.json'


def fit_with_offset(points):
    """Least squares of log(duration) on log(length) and a naval indicator: (a, b, c, n, residual SD)."""
    rows = [(1.0, math.log(length), 1.0 if naval else 0.0, math.log(value)) for length, naval, value in points]
    n = len(rows)
    xtx = [[sum(r[i] * r[j] for r in rows) for j in range(3)] for i in range(3)]
    xty = [sum(r[i] * r[3] for r in rows) for i in range(3)]
    a = [row[:] + [v] for row, v in zip(xtx, xty)]
    for col in range(3):
        pivot = max(range(col, 3), key=lambda r: abs(a[r][col]))
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(3):
            if r != col:
                f = a[r][col] / a[col][col]
                for c in range(col, 4):
                    a[r][c] -= f * a[col][c]
    beta = [a[i][3] / a[i][i] for i in range(3)]
    resid = [r[3] - sum(b * x for b, x in zip(beta, r[:3])) for r in rows]
    sd = math.sqrt(sum(e * e for e in resid) / max(1, n - 3))
    return dict(a=beta[0], b=beta[1], naval_offset=beta[2], n=n, residual_sd_log=sd)


def median_iqr(values):
    values = sorted(values)
    q = statistics.quantiles(values, n=4) if len(values) >= 4 else [values[0], statistics.median(values), values[-1]]
    return dict(n=len(values), median=statistics.median(values), q1=q[0], q3=q[2])


def interpolate(designs, length, key, material=None, role=None):
    pool = [d for d in designs if (material is None or d['hull_material'] == material)]
    pool = [d for d in pool if role is None or d['role'] == role] or pool
    pool = sorted(pool or designs, key=lambda d: d['length_m'])
    below = [d for d in pool if d['length_m'] <= length]
    above = [d for d in pool if d['length_m'] >= length]
    lo, hi = (below[-1], above[0]) if below and above else ((pool[0], pool[1]) if not below else (pool[-2], pool[-1]))
    if lo['length_m'] == hi['length_m']:
        return (lo[key] + hi[key]) / 2, f'{lo["design"]}|{hi["design"]}'
    w = (math.log(length) - math.log(lo['length_m'])) / (math.log(hi['length_m']) - math.log(lo['length_m']))
    value = math.exp(math.log(lo[key]) + w * (math.log(hi[key]) - math.log(lo[key])))
    return value, f'{lo["design"]}|{hi["design"]}'


def to_eur_2025(value, currency, year, rates):
    if currency == 'EUR':
        eur = value
    else:
        rate = rates['fx_per_eur'].get(currency, {}).get(str(year))
        if rate is None:
            return None
        eur = value / rate
    hicp = rates['hicp_ea']
    return eur * hicp['2025'] / hicp[str(min(int(year), 2025))]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('build_times', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args(argv)
    designs = []
    with open(args.build_times, newline='') as fh:
        for d in csv.DictReader(fh):
            for k in ('length_m', 'quoted_days', 'build_days_median', 'person_hours_mean'):
                d[k] = float(d[k])
            designs.append(d)
    rates = json.loads(RATES.read_text())
    args.output.mkdir(parents=True, exist_ok=True)
    # Prices and launch masses come from the whole catalogue, including the designs that the one-order runs
    # could not build in the study yard.
    module = load_game(DEFAULT_GAME)
    package = module.Game.__module__.split('.')[0]
    catalogue = __import__(package + '.catalogs.vessels', fromlist=['x'])
    full = [
        dict(
            design=k,
            role=catalogue.vessel_role(k),
            hull_material=v['hull_material'],
            length_m=float(v['length']),
            price_eur=float(v['price']),
            launch_mass_t=float(v['launch_mass_t']),
        )
        for k, v in catalogue.BOAT_TYPES.items()
    ]

    with open(RECORDS, newline='', encoding='utf-8') as fh:
        records = [dict(r, **durations(r)) for r in csv.DictReader(fh)]
    cal = [r for r in records if split_of(r['record_id']) == 'calibration' and r['length_m']]
    targets = dict(records=len(records), calibration_records=len(cal))
    for key in ('start_to_delivery', 'contract_to_delivery'):
        pts = [(float(r['length_m']), r['group'] == 'A', r[key]) for r in cal if (r[key] or 0) > 0]
        targets[key + '_fit'] = fit_with_offset(pts)
        for group in 'AB':
            vals = [r[key] for r in cal if r['group'] == group and (r[key] or 0) > 0]
            if vals:
                targets[f'{key}_group_{group}'] = median_iqr(vals)
    pre = [
        r['contract_to_delivery'] - r['start_to_delivery']
        for r in cal
        if r['contract_to_delivery'] and r['start_to_delivery']
    ]
    targets['contract_to_start'] = median_iqr([p for p in pre if p > 0])
    for group in 'AB':
        shares = [
            r['start_to_launch'] / r['start_to_delivery']
            for r in cal
            if r['group'] == group and r['start_to_launch'] and (r['start_to_delivery'] or 0) > 0
        ]
        if shares:
            targets[f'share_before_launch_group_{group}'] = median_iqr(shares)
        post = [r['launch_to_delivery'] for r in cal if r['group'] == group and (r['launch_to_delivery'] or 0) > 0]
        if post:
            targets[f'launch_to_delivery_group_{group}'] = median_iqr(post)

    price_rows = []
    with open(ENGINEERING / 'prices.csv', newline='', encoding='utf-8') as fh:
        for r in csv.DictReader(fh):
            length = r['length_m'].split('–')[-1] if r['length_m'] else ''
            if not length or not r['contract_value'] or not r['units']:
                continue
            per_vessel = float(r['contract_value']) / float(r['units'])
            eur = to_eur_2025(per_vessel, r['currency'], r['year'], rates)
            if eur is None:
                continue
            model, pair = interpolate(full, float(length), 'price_eur', material_of(r['hull_material']))
            price_rows.append(
                dict(
                    record_id=r['record_id'],
                    split=split_of(r['record_id']),
                    type_class=r['type_class'],
                    length_m=float(length),
                    eur_2025_per_vessel=round(eur),
                    model_price_eur=round(model),
                    model_designs=pair,
                    ratio_real_to_model=round(eur / model, 2),
                )
            )
    with open(args.output / 'prices.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(price_rows[0]))
        w.writeheader()
        w.writerows(price_rows)
    for band, test in (('under_25m', lambda x: x < 25), ('25m_and_over', lambda x: x >= 25)):
        ratios = [p['ratio_real_to_model'] for p in price_rows if p['split'] == 'calibration' and test(p['length_m'])]
        if ratios:
            targets[f'price_ratio_{band}'] = median_iqr(ratios)

    weight_rows = []
    with open(ENGINEERING / 'weights.csv', newline='', encoding='utf-8') as fh:
        for r in csv.DictReader(fh):
            mass = r['lightship_t'] or r['displacement_t']
            if not r['length_m'] or not mass:
                continue
            model, pair = interpolate(full, float(r['length_m']), 'launch_mass_t', material_of(r['hull_material']))
            weight_rows.append(
                dict(
                    record_id=r['record_id'],
                    split=split_of(r['record_id']),
                    type_class=r['type_class'],
                    length_m=float(r['length_m']),
                    basis='lightship' if r['lightship_t'] else 'displacement',
                    real_t=float(mass),
                    model_launch_mass_t=round(model, 1),
                    model_designs=pair,
                    ratio_real_to_model=round(float(mass) / model, 2),
                )
            )
    with open(args.output / 'weights.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(weight_rows[0]))
        w.writeheader()
        w.writerows(weight_rows)
    for basis in ('lightship', 'displacement'):
        ratios = [w['ratio_real_to_model'] for w in weight_rows if w['split'] == 'calibration' and w['basis'] == basis]
        if ratios:
            targets[f'weight_ratio_{basis}'] = median_iqr(ratios)

    model_ratio = [
        r['start_to_delivery'] / interpolate(designs, float(r['length_m']), 'build_days_median')[0]
        for r in cal
        if (r['start_to_delivery'] or 0) > 0
    ]
    targets['real_build_over_model_single_order'] = median_iqr(model_ratio)
    (args.output / 'targets.json').write_text(json.dumps(targets, indent=2) + '\n')
    print(json.dumps(targets, indent=1))


if __name__ == '__main__':
    main()
