"""When a berth prevents more delay than a slipway position: the berth-to-slipway load ratio (PROTOCOL.md, entry 55).

A new build holds a slipway position for TS days and then an outfitting berth for TO days plus the wait W for a day
whose waves let its sea trial sail. With S positions and B berths the two stages pass S / TS and B / (TO + W) hulls a
day, so the ratio of their loads is

  rho = [(TO + W) / B] / [TS / S].

TS and TO come from one reference run without strict limits, and W from the wave record alone: the mean number of days
from a day of the record to the first day with an open trial window, either with the days drawn independently within
their season, as the study draws them, or in the order in which they were recorded.

  python experiments/capacity_ratio.py --scenarios             write the scenario files of entry 55
  python experiments/capacity_ratio.py --predict OUT.json      the waits, the ratios and the predicted signs
  python experiments/capacity_ratio.py --compare OUT.json RESULTS     the same, with the measured differences
  python experiments/capacity_ratio.py --cost OUT.json RESULTS     what the limits cost on whole reanalysis years

RESULTS is the folder that holds one folder per scenario (SCENARIO/SEASON/experiment_*).
"""

import argparse
import datetime as dt
import itertools
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'calibration'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from nearshore_waves import NEARSHORE_RECORD, OFFSHORE_RECORD, SCENARIOS, open_days, read_record, season

from censored_tardiness import censored, ci, load

BASE = 'seasonal_metocean_waves_hourly'
RECORDS = {'offshore': OFFSHORE_RECORD, 'nearshore': NEARSHORE_RECORD}
# Stored runs, whose results were known when the ratio was written down: (waves, limit, load).
STORED = [(w, x, 'study') for w in RECORDS for x in ('24', '12', '10', '09', '075', '06')]
STORED += [(w, x, 'x4') for w in RECORDS for x in ('24', '09', '075', '06')]
# New runs: the days in their recorded order (whole reanalysis years), and nearshore limits not run before.
NEW = [('offshore', x, 'years') for x in ('24', '12', '10', '09', '075')]
NEW += [('nearshore', x, 'years') for x in ('24', '075', '06', '05')]
NEW += [('nearshore', x, 'study') for x in ('05', '045')]
# Two positions only, to find the limit from which sea trials cost more than 5 days per order on whole years.
COST = [('offshore', x, 'years') for x in ('21', '18', '15')] + [('nearshore', x, 'years') for x in ('12', '10', '09')]
# With the limits known to leave the ranking unchanged and to turn it, from the stored runs.
SLIPWAY_BELOW, BERTH_FROM = 0.65, 0.93
REFERENCE = BASE


def metres(code):
    return float(f'{code[0]}.{code[1:]}')


def folder(waves, code, variant, positions):
    if (waves, code, variant, positions) == ('offshore', '24', 'study', 2):
        return REFERENCE
    if (waves, code, variant, positions) == ('offshore', '06', 'study', 2):
        return f'{BASE}_limit06_long'
    name = f'{BASE}_limit{code}' + ('_slipways3' if positions == 3 else '')
    name += '_nearshore' if waves == 'nearshore' else ''
    return name + {'study': '', 'x4': '_x4', 'years': '_years'}[variant]


def write_scenarios():
    """Write the scenario files of the new runs, EDD only, from the offshore and nearshore files at 0.75 m."""
    names = []
    for cells, layouts in ((NEW, (2, 3)), (COST, (2,))):
        for (waves, code, variant), positions in itertools.product(cells, layouts):
            base = folder(waves, '075', 'study', positions)
            c = json.loads((SCENARIOS / f'{base}.json').read_text(encoding='utf-8'))
            c['trial_wave_limit_m'] = metres(code)
            c['rules'] = ['edd']
            order = ''
            if variant == 'years':
                c['weather_sequence'] = 'historical_years'
                order = ', whole reanalysis years'
            c['name'] = (
                f'{positions} slipway positions, {waves} waves, sea-trial limit {metres(code)} m{order} (entry 55)'
            )
            c['source'] = f'As {base}.json, with this limit and weather sequence (PROTOCOL.md, entry 55)'
            name = folder(waves, code, variant, positions)
            (SCENARIOS / f'{name}.json').write_text(
                json.dumps(c, indent=2, ensure_ascii=False) + '\n', encoding='utf-8'
            )
            names.append(name)
    return names


def independent_wait(days):
    """The mean wait over a year of days drawn independently within their season, each open with its season's share."""
    by_season = {}
    for date, is_open in days:
        by_season.setdefault(season(date), []).append(is_open)
    share = {k: st.fmean(v) for k, v in by_season.items()}
    year = [share[season((dt.date(2001, 1, 1) + dt.timedelta(i)).isoformat())] for i in range(365)]
    # wait(i) = (1 - p_i) (1 + wait(i + 1)), solved around the year.
    constant, slope = 0.0, 1.0
    for p in reversed(year):
        constant, slope = (1 - p) * (1 + constant), (1 - p) * slope
    wait = constant / (1 - slope)
    total = 0.0
    for p in reversed(year):
        wait = (1 - p) * (1 + wait)
        total += wait
    return total / len(year)


def recorded_wait(days):
    """The mean wait over the days of the record in their own order; the days after its last open day are left out."""
    waits, following = [], None
    for i in range(len(days) - 1, -1, -1):
        if days[i][1]:
            following = i
        if following is not None:
            waits.append(following - i)
    return st.fmean(waits)


def stays(results):
    """Mean days per order on a slipway position and at a berth in the reference run (EDD, two of each), the counted
    trial waits taken off."""
    runs, _, _ = load(results / REFERENCE)
    rows = [r for k, r in runs.items() if k[2] == 'edd' and k[3] == '2']

    def per_order(r, share, places):
        return float(r[share]) / 100 * places * float(r['observation_days']) / float(r['orders'])

    waits = st.fmean(float(r['trial_weather_wait_days']) / float(r['orders']) for r in rows)
    slipway = st.fmean(per_order(r, 'slipway_utilization_pct', 2) for r in rows)
    return slipway, st.fmean(per_order(r, 'berth_utilization_pct', 2) for r in rows) - waits


def predicted(rho):
    return 'slipway' if rho <= SLIPWAY_BELOW else 'berth' if rho >= BERTH_FROM else 'open'


def seed_means(path, berths):
    runs, orders, horizon = load(path)
    keys = [k for k in runs if k[2] == 'edd' and k[3] == berths]
    seasons, seeds = {k[0] for k in keys}, {k[1] for k in keys}
    return {sd: st.fmean(censored(orders[(s, sd, 'edd', berths)], horizon) for s in seasons) for sd in seeds}


def difference(results, cell, berths):
    """Three positions with `berths` berths minus two positions with one berth more, days per order."""
    three = seed_means(results / folder(*cell, 3), str(berths))
    two = seed_means(results / folder(*cell, 2), str(berths + 1))
    return ci([three[sd] - two[sd] for sd in sorted(three, key=int)])


def table(slipway, berth, results=None):
    rows, waits = [], {}
    for origin, cells in (('stored', STORED), ('new', NEW)):
        for cell in cells:
            waves, code, variant = cell
            key = (waves, code)
            if key not in waits:
                days = open_days(read_record(RECORDS[waves]), metres(code))
                waits[key] = (100 * st.fmean(o for _, o in days), independent_wait(days), recorded_wait(days))
            share, independent, recorded = waits[key]
            wait = recorded if variant == 'years' else independent
            for berths in (2, 3):
                rho = ((berth + wait) / berths) / (slipway / 2)
                row = dict(origin=origin, waves=waves, limit_m=metres(code), variant=variant, berths=berths)
                row.update(open_days_pct=round(share, 1), wait_days=round(wait, 1), rho=round(rho, 2))
                row['predicted'] = predicted(round(rho, 2))
                if results is not None and (results / folder(*cell, 3)).is_dir():
                    row['position_minus_berth'] = difference(results, cell, berths)
                rows.append(row)
    return rows


def cost(results):
    """On whole years, under EDD with two positions: tardiness with three berths less that at 2.4 m, and the effect of
    the third berth, days per order."""
    rows = []
    for waves in RECORDS:
        start = seed_means(results / folder(waves, '24', 'years', 2), '3')
        for _, code, variant in sorted(
            (c for c in NEW + COST if c[0] == waves and c[2] == 'years'), key=limit, reverse=True
        ):
            path = results / folder(waves, code, variant, 2)
            two, three = seed_means(path, '2'), seed_means(path, '3')
            seeds = sorted(three, key=int)
            row = dict(waves=waves, limit_m=metres(code), tardiness=round(st.fmean(three.values()), 1))
            row['above_2.4_m'] = ci([three[sd] - start[sd] for sd in seeds])
            row['third_berth'] = ci([three[sd] - two[sd] for sd in seeds])
            rows.append(row)
    return rows


def limit(cell):
    return metres(cell[1])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--scenarios', action='store_true', help='write the scenario files and list them')
    parser.add_argument('--predict', type=Path, metavar='OUT.json')
    parser.add_argument('--compare', type=Path, nargs=2, metavar=('OUT.json', 'RESULTS'))
    parser.add_argument('--cost', type=Path, nargs=2, metavar=('OUT.json', 'RESULTS'))
    parser.add_argument('--stays', type=float, nargs=2, default=(75.5, 30.9), metavar=('SLIPWAY', 'BERTH'))
    args = parser.parse_args(argv)
    if args.scenarios:
        print('\n'.join(write_scenarios()))
        return
    if args.cost:
        rows = cost(args.cost[1])
        for r in rows:
            print(*r.values())
        args.cost[0].write_text(json.dumps(rows, indent=1) + '\n', encoding='utf-8')
        return
    if not (args.predict or args.compare):
        parser.error('choose --scenarios, --predict, --compare or --cost')
    out, results = args.compare or (args.predict, None)
    if results is not None:
        measured = stays(results)
        print(f'reference stays, days: slipway {measured[0]:.1f}, berth {measured[1]:.1f}')
    rows = table(*args.stays, results)
    for r in rows:
        print(*r.values())
    out.write_text(json.dumps(dict(stays=list(args.stays), rows=rows), indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
