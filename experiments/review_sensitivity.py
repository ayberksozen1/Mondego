"""Two sensitivity checks of the capacity comparison (PROTOCOL.md, entries 61 and 62).

Entry 61 asks whether the turn of the ranking between 0.6 and 0.5 m near the port, on whole reanalysis years, rests
on the years to which the nearshore mapping was fitted: the comparison is run again on the three records fitted to
two of the three years 2023-2025 (calibration/nearshore_folds.py). Entry 62 asks what the crew limit per hull does
to the comparison: 0.40 and 0.68 workers per metre in place of 0.54, under the three sea-trial treatments of
entry 56. The load ratio and its two limits are those of entry 55, unchanged.

  python experiments/review_sensitivity.py --scenarios              write the scenario files and list them
  python experiments/review_sensitivity.py --predict OUT.json RESULTS   the ratios and the predicted additions
  python experiments/review_sensitivity.py --compare OUT.json RESULTS   the same, with the measured differences

RESULTS holds one folder per scenario (SCENARIO/SEASON/experiment_*). --predict needs the two crew limits' runs at
2.4 m with two positions; it is run, and its output committed, before the other runs.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'calibration'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from nearshore_waves import DATA, REPOSITORY, SCENARIOS, open_days, read_record

import ratio_generality as rg
from capacity_ratio import predicted, recorded_wait, seed_means
from censored_tardiness import ci

FOLDS = ('2023_2024', '2023_2025', '2024_2025')
FOLD_LIMITS = {'05': 0.5, '06': 0.6}
CREWS = {
    'crew040': ('crew limit of 0.40 workers per metre', {'hull_crew_per_metre': 0.4}),
    'crew068': ('crew limit of 0.68 workers per metre', {'hull_crew_per_metre': 0.68}),
}
# ratio_generality's functions read the yards from its module; here they are the two crew limits.
rg.YARDS = CREWS


def fold_record(fold):
    return DATA / f'figueira_waves_hourly_nearshore_fit{fold}.csv.gz'


def fold_name(code, fold, added):
    return f'seasonal_metocean_waves_hourly_limit{code}{"_slipways3" if added else ""}_nearshore_years_fit{fold}'


def write_scenarios():
    """Write the scenario files of entries 61 and 62 and return their names, the crew limits' reference runs first."""
    files = {}
    for fold in FOLDS:
        for code in FOLD_LIMITS:
            for added in (False, True):
                base = fold_name(code, fold, added).removesuffix(f'_fit{fold}')
                c = json.loads((SCENARIOS / f'{base}.json').read_text(encoding='utf-8'))
                years = fold.replace('_', ' and ')
                c['name'] = f'{c["name"].split(" (entry")[0]}, mapping fitted to {years} (entry 61)'
                c['source'] = f'As {base}.json, with the nearshore record fitted to {years} (PROTOCOL.md, entry 61)'
                c['wave_record_hourly'] = str(fold_record(fold).relative_to(REPOSITORY))
                files[fold_name(code, fold, added)] = c
    for yard, (label, changes) in CREWS.items():
        for treatment, (waves, limit, years) in rg.TREATMENTS.items():
            for added in (False, True):
                extra = dict(changes)
                if waves == 'nearshore':
                    extra['wave_record_hourly'] = rg.NEARSHORE_HOURS
                if years:
                    extra['weather_sequence'] = 'historical_years'
                sea = f'{waves} waves, sea-trial limit {limit} m' + (', whole reanalysis years' if years else '')
                title = f'{label}{", with a position and a station more" if added else ""}; {sea} (entry 62)'
                c = rg.scenario(title, limit=limit, added_to=3 if added else None, **extra)
                c['source'] = f'As {rg.TEMPLATE}.json under EDD, with the changes named (PROTOCOL.md, entry 62)'
                files[rg.yard_name(yard, treatment, added)] = c
    for name, c in files.items():
        (SCENARIOS / f'{name}.json').write_text(json.dumps(c, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    first = [rg.yard_name(yard, rg.REFERENCE_TREATMENT, False) for yard in CREWS]
    return first + [name for name in files if name not in first]


def rows(results):
    """One row per comparison of entry 61, and of entry 62 for the crew limits whose reference run is there."""
    table = []
    slipway, berth = rg.STUDY_STAYS
    for fold in FOLDS:
        for code, limit in FOLD_LIMITS.items():
            days = open_days(read_record(fold_record(fold)), limit, 4)
            share, wait = 100 * sum(o for _, o in days) / len(days), recorded_wait(days)
            for berths in (2, 3):
                rho = round(((berth + wait) / berths) / (slipway / 2), 2)
                row = dict(entry=61, fitted_to=fold, limit_m=limit, berths=berths, open_days_pct=round(share, 1))
                row.update(wait_days=round(wait, 1), rho=rho, predicted=predicted(rho))
                row.update(base=fold_name(code, fold, False), added=fold_name(code, fold, True))
                table.append(row)
    yards, crew_rows = rg.rows(results)
    for row in crew_rows:
        if row['entry'] == 56:  # ratio_generality's label for a yard's rows; the windows of entry 58 are left out
            table.append(dict(row, entry=62))
    return yards, table


def compare(results, table):
    """Add the measured difference and its verdict to each row whose two runs are there, and return the summary."""
    for row in table:
        base, added = results / row['base'], results / row['added']
        if not (base.is_dir() and added.is_dir()):
            continue
        more = seed_means(added, str(row['berths']))
        berth = seed_means(base, str(row['berths'] + 1))
        row['position_minus_berth'] = ci([more[seed] - berth[seed] for seed in sorted(more, key=int)])
        row['seeds'] = len(more)
        row['verdict'] = rg.verdict(row)
    summary = {}
    for entry in (61, 62):
        scored = [r for r in table if r['entry'] == entry and 'position_minus_berth' in r]
        decisive = [r for r in scored if r['predicted'] != 'open']
        counts = {v: sum(r['verdict'] == v for r in decisive) for v in ('holds', 'fails', 'undecided')}
        summary[entry] = dict(comparisons=len(scored), predicted=len(decisive), **counts)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--scenarios', action='store_true', help='write the scenario files and list them')
    parser.add_argument('--predict', type=Path, nargs=2, metavar=('OUT.json', 'RESULTS'))
    parser.add_argument('--compare', type=Path, nargs=2, metavar=('OUT.json', 'RESULTS'))
    args = parser.parse_args(argv)
    if args.scenarios:
        print('\n'.join(write_scenarios()))
        return
    if not (args.predict or args.compare):
        parser.error('choose --scenarios, --predict or --compare')
    out, results = args.compare or args.predict
    yards, table = rows(results)
    report = dict(limits=dict(position_up_to=0.65, berth_from=0.93), study_stays=rg.STUDY_STAYS, yards=yards)
    report['rows'] = table
    if args.compare:
        report['summary'] = compare(results, table)
        print(json.dumps(report['summary']))
    for row in table:
        where = (
            f'fit {row["fitted_to"]} {row["limit_m"]}' if row['entry'] == 61 else f'{row["yard"]} {row["treatment"]}'
        )
        print(
            where,
            row['berths'],
            row['rho'],
            row['predicted'],
            row.get('position_minus_berth', ''),
            row.get('verdict', ''),
        )
    out.write_text(json.dumps(report, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
