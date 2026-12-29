"""The berth-to-slipway load ratio in other yards and with other sea-trial windows (PROTOCOL.md, entries 56 and 58).

Entry 55 read the two limits of the ratio rho = [(TO + W) / B] / [TS / S] in one yard. This script keeps the ratio and
the limits as they are and asks whether they name the better capacity addition in seven other yards, each under three
sea-trial treatments, and in the study's yard with sea-trial windows of 2 and 6 hours.

  python experiments/ratio_generality.py --scenarios              write the scenario files and list them
  python experiments/ratio_generality.py --predict OUT.json RESULTS   the stays, the ratios and the predicted additions
  python experiments/ratio_generality.py --compare OUT.json RESULTS   the same, with the measured differences

RESULTS holds one folder per scenario (SCENARIO/SEASON/experiment_*). --predict needs only the run of each yard at
2.4 m with its starting positions; it is run, and its output committed, before the other runs.
"""

import argparse
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'calibration'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from nearshore_waves import SCENARIOS, open_days, read_record

from capacity_ratio import RECORDS, independent_wait, predicted, recorded_wait, seed_means
from censored_tardiness import ci, load

SMALL = ['harbor_rib', 'service', 'electric_taxi', 'wood_launch', 'day_cruiser', 'electric', 'fishing']
LARGE = ['fishing', 'rescue_launch', 'patrol', 'steel_workboat', 'yacht', 'coastal_ferry']
AFLOAT_HALF, AFLOAT_FAST = [1, 0.5, 0.5, 0.5], [1, 1.9, 1.9, 1.9]
# Each yard is the study's yard with these scenario fields changed.
YARDS = {
    'workers12': ('12 workers', {'workers': 12}),
    'one_position': ('one position and one fabrication station', {'slipways': 1, 'workshops': {'fabrication': 1}}),
    'share60': ('60 % of the work before launch', {'stage_productivity': AFLOAT_HALF}),
    'share85': ('85 % of the work before launch', {'stage_productivity': AFLOAT_FAST}),
    'small': ('22 orders of the designs of 6 to 10 m', {'portfolio_vessels': SMALL + SMALL[:4]}),
    'large': ('12 orders of the designs of 10 to 20 m', {'portfolio_vessels': LARGE}),
    'combined': (
        '24 workers, 60 % before launch, larger hulls, arrivals spread twofold',
        {
            'workers': 24,
            'stage_productivity': AFLOAT_HALF,
            'portfolio_vessels': LARGE,
            'order_arrival_stretch': 2,
        },
    ),
}
# Sea-trial treatments: wave record, limit (m), whole reanalysis years or independent days.
TREATMENTS = {
    'offshore24': ('offshore', 2.4, False),
    'nearshore06y': ('nearshore', 0.6, True),
    'offshore075y': ('offshore', 0.75, True),
}
REFERENCE_TREATMENT = 'offshore24'
# Entry 58: the study's yard, offshore waves, independent days, with these windows and limits.
WINDOWS, WINDOW_LIMITS = (2, 6), (0.9, 0.75)
STUDY_STAYS = (75.5, 30.9)  # TS and TO of the study's yard (entry 55)
TEMPLATE = 'seasonal_metocean_waves_hourly_limit075'
NEARSHORE_HOURS = 'experiments/data/figueira_waves_hourly_nearshore.csv.gz'


def yard_name(yard, treatment, added):
    return f'generality_{yard}_{treatment}' + ('_added' if added else '')


def window_name(hours, limit, added):
    return f'{TEMPLATE[:-3]}{str(limit).replace(".", "")}' + ('_slipways3' if added else '') + f'_window{hours}'


def positions(yard):
    return YARDS[yard][1].get('slipways', 2)


def scenario(title, *, limit, added_to, **changes):
    """The template scenario under EDD with this limit and these changes; `added_to` positions and stations if set."""
    c = json.loads((SCENARIOS / f'{TEMPLATE}.json').read_text(encoding='utf-8'))
    c.update(changes, trial_wave_limit_m=limit, rules=['edd'], name=title)
    if added_to:
        c.update(slipways=added_to, workshops={'fabrication': added_to})
    return c


def write_scenarios():
    """Write the scenario files of entries 56 and 58 and return their names, the reference runs first."""
    files = {}
    for yard, (label, changes) in YARDS.items():
        for treatment, (waves, limit, years) in TREATMENTS.items():
            for added in (False, True):
                extra = dict(changes)
                if waves == 'nearshore':
                    extra['wave_record_hourly'] = NEARSHORE_HOURS
                if years:
                    extra['weather_sequence'] = 'historical_years'
                sea = f'{waves} waves, sea-trial limit {limit} m' + (', whole reanalysis years' if years else '')
                title = f'{label}{", with a position and a station more" if added else ""}; {sea} (entry 56)'
                c = scenario(title, limit=limit, added_to=positions(yard) + 1 if added else None, **extra)
                c['source'] = f'As {TEMPLATE}.json under EDD, with the changes named (PROTOCOL.md, entry 56)'
                files[yard_name(yard, treatment, added)] = c
    for hours in WINDOWS:
        for limit in WINDOW_LIMITS:
            for added in (False, True):
                title = f'Sea-trial window of {hours} hours, limit {limit} m, {3 if added else 2} positions (entry 58)'
                c = scenario(title, limit=limit, added_to=3 if added else None, trial_window_hours=hours)
                c['source'] = f'As {TEMPLATE}.json under EDD, with this window and limit (PROTOCOL.md, entry 58)'
                files[window_name(hours, limit, added)] = c
    for name, c in files.items():
        (SCENARIOS / f'{name}.json').write_text(json.dumps(c, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    first = [yard_name(yard, REFERENCE_TREATMENT, False) for yard in YARDS]
    return first + [name for name in files if name not in first]


def stays(results, yard):
    """Mean days per order on a position and at a berth in the yard's run at 2.4 m with its starting positions and two
    berths (EDD), the counted trial waits taken off the berth."""
    runs, _, _ = load(results / yard_name(yard, REFERENCE_TREATMENT, False))
    rows = [r for k, r in runs.items() if k[2] == 'edd' and k[3] == '2']
    places = positions(yard)

    def per_order(r, share, number):
        return float(r[share]) / 100 * number * float(r['observation_days']) / float(r['orders'])

    waits = st.fmean(float(r['trial_weather_wait_days']) / float(r['orders']) for r in rows)
    slipway = st.fmean(per_order(r, 'slipway_utilization_pct', places) for r in rows)
    return slipway, st.fmean(per_order(r, 'berth_utilization_pct', 2) for r in rows) - waits


def wait(waves, limit, years, window=4):
    days = open_days(read_record(RECORDS[waves]), limit, window)
    return 100 * st.fmean(o for _, o in days), (recorded_wait if years else independent_wait)(days)


def rows(results):
    """One row per comparison: the yard or window, the treatment, the berths to start, rho and the prediction."""
    table, yards = [], {}
    for yard in YARDS:
        if not (results / yard_name(yard, REFERENCE_TREATMENT, False)).is_dir():
            continue  # its reference run has not been made yet
        slipway, berth = stays(results, yard)
        yards[yard] = dict(positions=positions(yard), slipway_days=round(slipway, 1), berth_days=round(berth, 1))
        for treatment, (waves, limit, years) in TREATMENTS.items():
            share, days = wait(waves, limit, years)
            for berths in (2, 3):
                rho = round(((berth + days) / berths) / (slipway / positions(yard)), 2)
                row = dict(entry=56, yard=yard, treatment=treatment, waves=waves, limit_m=limit, whole_years=years)
                row.update(berths=berths, open_days_pct=round(share, 1), wait_days=round(days, 1), rho=rho)
                row.update(predicted=predicted(rho), base=yard_name(yard, treatment, False))
                row['added'] = yard_name(yard, treatment, True)
                table.append(row)
    slipway, berth = STUDY_STAYS
    for hours in WINDOWS:
        for limit in WINDOW_LIMITS:
            share, days = wait('offshore', limit, False, hours)
            for berths in (2, 3):
                rho = round(((berth + days) / berths) / (slipway / 2), 2)
                row = dict(entry=58, yard='study', window_hours=hours, waves='offshore', limit_m=limit)
                row.update(whole_years=False, berths=berths, open_days_pct=round(share, 1), wait_days=round(days, 1))
                row.update(rho=rho, predicted=predicted(rho), base=window_name(hours, limit, False))
                row['added'] = window_name(hours, limit, True)
                table.append(row)
    return yards, table


def verdict(row):
    """Whether the measured difference bears the prediction out: 'holds', 'fails' or 'undecided'; None if open."""
    mean, half = row['position_minus_berth']
    if row['predicted'] == 'open':
        return None
    if abs(mean) <= half:
        return 'undecided'
    return 'holds' if (mean < 0) == (row['predicted'] == 'slipway') else 'fails'


def wilson(hits, n, z=1.96):
    """The 95 % Wilson interval of a share, in per cent."""
    if not n:
        return None
    centre = (hits + z * z / 2) / (n + z * z)
    half = z * ((hits * (n - hits) / n + z * z / 4) ** 0.5) / (n + z * z)
    return [round(100 * (centre - half), 1), round(100 * (centre + half), 1)]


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
        row['verdict'] = verdict(row)
    summary = {}
    for entry in (56, 58):
        scored = [r for r in table if r['entry'] == entry and 'position_minus_berth' in r]
        decisive = [r for r in scored if r['predicted'] != 'open']
        counts = {v: sum(r['verdict'] == v for r in decisive) for v in ('holds', 'fails', 'undecided')}
        summary[entry] = dict(comparisons=len(scored), predicted=len(decisive), **counts)
        summary[entry]['holds_pct_wilson'] = wilson(counts['holds'], len(decisive))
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
    report = dict(limits=dict(position_up_to=0.65, berth_from=0.93), study_stays=STUDY_STAYS, yards=yards, rows=table)
    if args.compare:
        report['summary'] = compare(results, table)
        print(json.dumps(report['summary']))
    for row in table:
        where = row['yard'] if row['entry'] == 56 else f'window {row["window_hours"]} h'
        sea = row.get('treatment') or row['limit_m']
        print(
            where,
            sea,
            row['berths'],
            row['rho'],
            row['predicted'],
            row.get('position_minus_berth', ''),
            row.get('verdict', ''),
        )
    out.write_text(json.dumps(report, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
