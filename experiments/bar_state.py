"""The port's record of its bar against the wave records, and sea trials under its frequencies (PROTOCOL.md, entry 59).

From 2012 to mid-2016 the harbour master of Figueira da Foz restricted the bar for vessels under 11 m, under 35 m, or
closed it, on days that a government report lists by month. The model has no bar; this script asks whether the wave
records it uses for sea trials follow those days, and runs the study with limits that close as often as the bar did.

  python experiments/bar_state.py --check OUT.json            the limits that match the record, and how well
  python experiments/bar_state.py --scenarios OUT.json        write the four scenario files from those limits
  python experiments/bar_state.py --predict OUT.json          add the ratios and the predicted additions
  python experiments/bar_state.py --compare OUT.json RESULTS  add the measured differences
"""

import argparse
import csv
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'calibration'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from nearshore_waves import SCENARIOS, open_days, read_record

from capacity_ratio import RECORDS, independent_wait, predicted, recorded_wait, seed_means
from censored_tardiness import ci
from ratio_generality import STUDY_STAYS, scenario, verdict
from yard_sim.analysis.experiments import BOAT_TYPES, EXPERIMENT_REFERENCE_BOATS

RECORD = Path(__file__).resolve().parent / 'data' / 'figueira_bar_state_2012_2016.csv'
STATES = {'under_11m': 'restricted_under_11m_days', 'under_35m': 'restricted_under_35m_days', 'closed': 'closed_days'}
LIMITS = [round(0.05 * i, 2) for i in range(10, 161)]  # 0.5 to 8 m
LAST_DAY = '2016-07-14'
DESIGNS = [kind for kind in EXPERIMENT_REFERENCE_BOATS if BOAT_TYPES[kind]['yard_tier'] == 0]


def bar_record():
    """{(year, month): {state: days}} as the report prints it."""
    with open(RECORD, encoding='utf-8') as fh:
        rows = csv.DictReader(line for line in fh if not line.startswith('#'))
        return {(int(r['year']), int(r['month'])): {s: int(r[c]) for s, c in STATES.items()} for r in rows}


def spearman(a, b):
    def ranks(values):
        order = sorted(range(len(values)), key=values.__getitem__)
        out, i = [0.0] * len(values), 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
                j += 1
            for k in range(i, j + 1):
                out[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return out

    return st.correlation(ranks(a), ranks(b))


def closed_by_month(rows, limit, months):
    """Days of each month without an open 4-hour window in the shift at this limit."""
    count = dict.fromkeys(months, 0)
    for date, is_open in open_days(rows, limit):
        key = (int(date[:4]), int(date[5:7]))
        if key in count and date <= LAST_DAY and not is_open:
            count[key] += 1
    return count


def check():
    record = bar_record()
    months = sorted(record)
    winter = [m for m in months if m[1] >= 10 or m[1] <= 3]
    report = dict(months=len(months), winter_months=len(winter), records={})
    for waves in ('offshore', 'nearshore'):
        rows = [r for r in read_record(RECORDS[waves]) if '2012' <= r[0][:4] <= '2016']
        counts = {limit: closed_by_month(rows, limit, months) for limit in LIMITS}
        states = {}
        for state in STATES:
            observed = [record[m][state] for m in months]
            limit = min(LIMITS, key=lambda h: (abs(sum(counts[h].values()) - sum(observed)), h))
            model = [counts[limit][m] for m in months]
            states[state] = dict(
                recorded_days=sum(observed),
                limit_m=limit,
                model_days=sum(model),
                spearman_all=round(spearman(observed, model), 2),
                spearman_october_to_march=round(
                    spearman([record[m][state] for m in winter], [counts[limit][m] for m in winter]), 2
                ),
                mean_abs_difference_days=round(st.fmean(abs(a - b) for a, b in zip(observed, model, strict=True)), 1),
            )
        at_24 = [counts[2.4][m] for m in months]
        small = [record[m]['under_11m'] for m in months]
        states['reference_2.4m'] = dict(
            model_days=sum(at_24), recorded_days_under_11m=sum(small), spearman_all=round(spearman(small, at_24), 2)
        )
        report['records'][waves] = states
    small = report['records']['offshore']['under_11m']
    report['criterion_met'] = small['spearman_all'] >= 0.7 and small['spearman_october_to_march'] >= 0.5
    return report


def limits(report):
    """The limit of each design: that of the state under 11 m for shorter hulls, of the state under 35 m for the rest."""
    states = report['records']['offshore']
    return {
        kind: states['under_11m' if BOAT_TYPES[kind]['length'] < 11 else 'under_35m']['limit_m'] for kind in DESIGNS
    }


def name(years, added):
    return 'bar_state_limits' + ('_years' if years else '') + ('_slipways3' if added else '')


def write_scenarios(report):
    names = []
    for years in (False, True):
        for added in (False, True):
            extra = {'weather_sequence': 'historical_years'} if years else {}
            title = (
                f'Sea-trial limits that close as often as the bar did, {3 if added else 2} positions'
                + (', whole reanalysis years' if years else '')
                + ' (entry 59)'
            )
            c = scenario(title, limit=limits(report), added_to=3 if added else None, **extra)
            c['source'] = 'As seasonal_metocean_waves_hourly_limit075.json under EDD (PROTOCOL.md, entry 59)'
            (SCENARIOS / f'{name(years, added)}.json').write_text(
                json.dumps(c, indent=2, ensure_ascii=False) + '\n', encoding='utf-8'
            )
            names.append(name(years, added))
    return names


def predictions(report):
    slipway, berth = STUDY_STAYS
    by_design, table = limits(report), []
    rows = read_record(RECORDS['offshore'])
    for years in (False, True):
        waits = {h: (recorded_wait if years else independent_wait)(open_days(rows, h)) for h in set(by_design.values())}
        days = st.fmean(waits[by_design[kind]] for kind in DESIGNS)  # each design is ordered twice
        for berths in (2, 3):
            rho = round(((berth + days) / berths) / (slipway / 2), 2)
            row = dict(entry=59, whole_years=years, berths=berths, wait_days=round(days, 1), rho=rho)
            row.update(predicted=predicted(rho), base=name(years, False), added=name(years, True))
            table.append(row)
    return table


def compare(results, table):
    for row in table:
        base, added = results / row['base'], results / row['added']
        if not (base.is_dir() and added.is_dir()):
            continue
        more = seed_means(added, str(row['berths']))
        berth = seed_means(base, str(row['berths'] + 1))
        row['position_minus_berth'] = ci([more[seed] - berth[seed] for seed in sorted(more, key=int)])
        third = seed_means(base, '3')
        two = seed_means(base, '2')
        row['third_berth'] = ci([third[seed] - two[seed] for seed in sorted(two, key=int)])
        row['tardiness'] = round(st.fmean(seed_means(base, str(row['berths'])).values()), 1)
        row['verdict'] = verdict(row)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--check', type=Path, metavar='OUT.json')
    parser.add_argument('--scenarios', type=Path, metavar='OUT.json')
    parser.add_argument('--predict', type=Path, metavar='OUT.json')
    parser.add_argument('--compare', type=Path, nargs=2, metavar=('OUT.json', 'RESULTS'))
    args = parser.parse_args(argv)
    if args.check:
        report = check()
        args.check.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(report, indent=1))
        return
    out = args.scenarios or args.predict or (args.compare or [None])[0]
    if out is None:
        parser.error('choose --check, --scenarios, --predict or --compare')
    report = json.loads(out.read_text(encoding='utf-8'))
    if args.scenarios:
        print('\n'.join(write_scenarios(report)))
        return
    report['design_limits_m'] = limits(report)
    report.setdefault('rows', predictions(report))
    if args.compare:
        compare(args.compare[1], report['rows'])
    out.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    for row in report['rows']:
        print(*row.values())


if __name__ == '__main__':
    main()
