"""Price factors of the simulation ruleset: fit on calibration records, then score on test records.

`fit` uses only calibration-split records (`split_of`) of `data/open_engineering/prices.csv` and
`data/open_build_records.csv` that give a contract value and a length. A record's value per vessel is converted to
2025 euros at Eurostat's annual average rate of its contract year (the value year where one is given, otherwise the
year of the contract date) and the euro-area HICP; a record without a year or with a currency that Eurostat does not
cover is left out and listed. A vessel class enters once, with the record of its lowest series index. Its ratio is the
value per vessel over the uncalibrated catalogue price of the design interpolated at its length and hull material over
all 72 designs. The fit is least squares of ln(ratio) on ln(length); a design's factor is exp(a + b ln L) at its
length, held at the value of the nearest end outside the fit records' lengths.

`score` reads the factors committed in `catalogs/calibration.py` (`SIMULATION_PRICE_FACTORS`) and scores the test
records: the validation split of the same two files, group E records with a contract value, and the group T
contracts whose TED award notice gives exactly one tender value. For a group T contract the observed value per
vessel is that value over the number of group T vessels of the notice, in euros of the notice's year brought to
2025; the model value is the mean model price of those vessels, so a contract enters once; a notice is left out if
any of its vessels has no length. The measures are those of the duration tests, for the uncalibrated and the
calibrated prices, for each source and pooled; agreement is a median ratio between 0.8 and 1.25 and a Spearman
rank correlation of at least 0.5.

  python experiments/calibration/fit_prices.py fit results/price_fit
  python experiments/calibration/fit_prices.py score results/price_fit
"""

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

from compare_open_data import RECORDS, agreement, material_of, split_of
from derive_calibration import ENGINEERING, RATES, interpolate, to_eur_2025

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import DEFAULT_GAME, load_game

RECORDS_E = RECORDS.with_name('open_build_records_E.csv')
RECORDS_T = RECORDS.with_name('public_contracts_T.csv')
NOTICES_T = RECORDS.with_name('ted_award_notices_T.json')


def _read(path):
    with open(path, newline='', encoding='utf-8') as fh:
        return list(csv.DictReader(fh))


def _catalogue(module):
    package = module.Game.__module__.split('.')[0]
    vessels = __import__(package + '.catalogs.vessels', fromlist=['x'])
    calibration = __import__(package + '.catalogs.calibration', fromlist=['x'])
    factors = getattr(calibration, 'SIMULATION_PRICE_FACTORS', {})
    return [
        dict(
            design=k,
            hull_material=v['hull_material'],
            length_m=float(v['length']),
            price_eur=float(v['price']),
            calibrated_price_eur=float(v['price']) * factors.get(k, 1.0),
        )
        for k, v in vessels.BOAT_TYPES.items()
    ], factors


def _length(text):
    return float(text.split('–')[-1].split('-')[-1]) if text else None


def _year(record):
    if record.get('value_year'):
        return record['value_year']
    if record.get('year'):
        return record['year']
    return record['contract_date'][:4] if record.get('contract_date') else None


def _series(record):
    try:
        return int(record.get('series_index') or 1)
    except ValueError:
        return 1


def build_records(rows, split, rates, source, skipped):
    """Priced records of one file and split, one per vessel class: dicts with id, source, length, material, eur."""
    best = {}
    for r in rows:
        if split is not None and split_of(r['record_id']) != split:
            continue
        length = _length(r.get('length_m', ''))
        if not length or not r.get('contract_value'):
            continue
        units = float(r['units']) if r.get('units') else 1.0
        year = _year(r)
        eur = to_eur_2025(float(r['contract_value']) / units, r['currency'], year, rates) if year else None
        if eur is None:
            skipped.append(dict(record_id=r['record_id'], source=source, reason='no year or no Eurostat rate'))
            continue
        key = (source, r.get('class_name') or r.get('vessel_or_class') or r.get('vessel_name') or r['record_id'])
        row = dict(
            record_id=r['record_id'],
            source=source,
            length_m=length,
            material=material_of(r.get('hull_material')),
            eur_2025_per_vessel=eur,
            series=_series(r),
        )
        if key not in best or row['series'] < best[key]['series']:
            best[key] = row
    return list(best.values())


def model_price(designs, length, material, key):
    return interpolate(designs, length, key, material)[0]


def ols(points):
    """Least squares of y on x: intercept, slope, residual SD."""
    n = len(points)
    mx = sum(x for x, _ in points) / n
    my = sum(y for _, y in points) / n
    sxx = sum((x - mx) ** 2 for x, _ in points)
    b = sum((x - mx) * (y - my) for x, y in points) / sxx
    a = my - b * mx
    sd = math.sqrt(sum((y - a - b * x) ** 2 for x, y in points) / max(1, n - 2))
    return a, b, sd


def fit(args, designs, rates):
    skipped = []
    records = build_records(_read(ENGINEERING / 'prices.csv'), 'calibration', rates, 'prices', skipped)
    records += build_records(_read(RECORDS), 'calibration', rates, 'build_records', skipped)
    for r in records:
        r['catalogue_price_eur'] = model_price(designs, r['length_m'], r['material'], 'price_eur')
        r['ratio'] = r['eur_2025_per_vessel'] / r['catalogue_price_eur']
    a, b, sd = ols([(math.log(r['length_m']), math.log(r['ratio'])) for r in records])
    lo, hi = min(r['length_m'] for r in records), max(r['length_m'] for r in records)
    factors = {d['design']: round(math.exp(a + b * math.log(min(max(d['length_m'], lo), hi))), 2) for d in designs}
    args.output.mkdir(parents=True, exist_ok=True)
    _write(args.output / 'fit_records.csv', records)
    _write(args.output / 'fit_skipped.csv', skipped or [dict(record_id='', source='', reason='')])
    with open(args.output / 'factors.csv', 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['design', 'length_m', 'factor'])
        for d in sorted(designs, key=lambda d: d['length_m']):
            w.writerow([d['design'], d['length_m'], factors[d['design']]])
    summary = dict(
        n=len(records),
        a=a,
        b=b,
        residual_sd_log=sd,
        length_range_m=[lo, hi],
        factor_at_range=[round(math.exp(a + b * math.log(lo)), 2), round(math.exp(a + b * math.log(hi)), 2)],
        skipped=len(skipped),
    )
    (args.output / 'fit.json').write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))


def test_records(rates, designs):
    skipped = []
    out = build_records(_read(ENGINEERING / 'prices.csv'), 'validation', rates, 'prices', skipped)
    out += build_records(_read(RECORDS), 'validation', rates, 'build_records', skipped)
    out += build_records(_read(RECORDS_E), None, rates, 'group_E', skipped)
    for r in out:
        r['uncalibrated_eur'] = model_price(designs, r['length_m'], r['material'], 'price_eur')
        r['calibrated_eur'] = model_price(designs, r['length_m'], r['material'], 'calibrated_price_eur')
    vessels = defaultdict(list)
    for r in _read(RECORDS_T):
        vessels[r['ted_notice']].append(r)
    for notice in json.loads(NOTICES_T.read_text()):
        rows = vessels.get(notice['publication_number'])
        if not rows:
            continue
        values = notice.get('tender_value') or []
        if len(values) != 1:
            skipped.append(
                dict(record_id=notice['publication_number'], source='group_T', reason=f'{len(values)} values')
            )
            continue
        if any(not _length(r['length_m']) for r in rows):
            skipped.append(
                dict(record_id=notice['publication_number'], source='group_T', reason='vessel without length')
            )
            continue
        year = notice['publication_date'][:4]
        eur = to_eur_2025(float(values[0]) / len(rows), 'EUR', year, rates)
        model = [(_length(r['length_m']), material_of(r['hull_material'])) for r in rows]
        out.append(
            dict(
                record_id=notice['publication_number'],
                source='group_T',
                length_m=model[0][0],
                material=model[0][1],
                eur_2025_per_vessel=eur,
                series=len(rows),
                uncalibrated_eur=sum(model_price(designs, L, m, 'price_eur') for L, m in model) / len(model),
                calibrated_eur=sum(model_price(designs, L, m, 'calibrated_price_eur') for L, m in model) / len(model),
            )
        )
    return out, skipped


def score(args, designs, factors, rates):
    if not factors:
        sys.exit('no SIMULATION_PRICE_FACTORS in catalogs/calibration.py: commit the fitted factors first')
    records, skipped = test_records(rates, designs)
    result = {}
    groups = {'pooled': records}
    for source in ('prices', 'build_records', 'group_E', 'group_T'):
        groups[source] = [r for r in records if r['source'] == source]
    for name, rows in groups.items():
        if len(rows) < 3:
            result[name] = dict(n=len(rows))
            continue
        observed = [r['eur_2025_per_vessel'] for r in rows]
        for version in ('uncalibrated', 'calibrated'):
            measures = agreement([r[f'{version}_eur'] for r in rows], observed)
            measures['agreement'] = 0.8 <= measures['median_ratio'] <= 1.25 and measures['spearman'] >= 0.5
            result[f'{name}_{version}'] = measures
    args.output.mkdir(parents=True, exist_ok=True)
    _write(args.output / 'test_records.csv', records)
    _write(args.output / 'test_skipped.csv', skipped or [dict(record_id='', source='', reason='')])
    (args.output / 'score.json').write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))


def _write(path, rows):
    with open(path, 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('step', choices=('fit', 'score'))
    parser.add_argument('output', type=Path)
    args = parser.parse_args(argv)
    designs, factors = _catalogue(load_game(DEFAULT_GAME))
    rates = json.loads(RATES.read_text())
    if args.step == 'fit':
        fit(args, designs, rates)
    else:
        score(args, designs, factors, rates)


if __name__ == '__main__':
    main()
