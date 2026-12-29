"""Recompute the main paired differences of Section 7.5 from the raw `orders.csv` files.

This is a second implementation, written without reading the analysis scripts of this
folder, so that an error in their shared helpers would show as a difference. It uses the
standard library only, checks the run sets for missing seeds, seasons and duplicate rows,
and compares each value with the one reported in the article at one decimal.

    python experiments/independent_recompute.py results
"""

import csv
import glob
import json
import math
import os
import sys
from collections import defaultdict

ROOT = sys.argv[1]
SEASONS = ['spring', 'summer', 'autumn', 'winter']
T29 = 2.045
P = 'seasonal_metocean_waves_hourly'
oddities = []
_cache = {}


def odd(msg):
    if msg not in oddities:
        oddities.append(msg)


def load(scen):
    """-> {(rule, berths): {seed: mean over seasons of run mean tardiness}}"""
    if scen in _cache:
        return _cache[scen]
    sdir = os.path.join(ROOT, scen)
    if not os.path.isdir(sdir):
        near = sorted(n for n in os.listdir(ROOT) if n.startswith(scen[: len(scen) // 2]))
        raise SystemExit('MISSING scenario %s; closest: %s' % (scen, near[:10]))
    per_season = {}  # season -> {(rule,berths,seed): mean tardiness}
    undel_runs = 0
    undel_orders = 0
    n_runs = 0
    for season in SEASONS:
        exps = sorted(glob.glob(os.path.join(sdir, season, 'experiment_*')))
        if len(exps) != 1:
            odd('%s/%s: %d experiment dirs' % (scen, season, len(exps)))
            if not exps:
                continue
        acc = defaultdict(list)
        seen = set()
        for e in exps:
            with open(os.path.join(e, 'scenario.json'), encoding='utf-8-sig') as f:
                horizon = json.load(f)['horizon_days']
            with open(os.path.join(e, 'orders.csv'), encoding='utf-8-sig', newline='') as f:
                for row in csv.DictReader(f):
                    key = (row['rule'], int(row['berths']), int(row['seed']))
                    ident = key + (row['id'],)
                    if ident in seen:
                        odd('%s/%s: duplicate order row %s' % (scen, season, ident))
                        continue
                    seen.add(ident)
                    dd = row['delivery_day'].strip()
                    if dd == '':
                        D = float(horizon)
                        und = True
                    else:
                        D = float(dd)
                        und = False
                    tard = max(0.0, D - float(row['due_day']))
                    # cross-check against the simulator's own late_days column
                    ld = row.get('late_days', '').strip()
                    if ld != '' and abs(float(ld) - tard) > 1e-9:
                        odd(
                            '%s: late_days column differs from my tardiness in some rows (e.g. %s/%s late_days=%s mine=%s)'
                            % (scen, season, ident, ld, tard)
                        )
                    acc[key].append((tard, und))
            # cross-check run set against runs.csv
            with open(os.path.join(e, 'runs.csv'), encoding='utf-8-sig', newline='') as f:
                runkeys = [(r['rule'], int(r['berths']), int(r['seed'])) for r in csv.DictReader(f)]
            if len(runkeys) != len(set(runkeys)):
                odd('%s/%s: duplicate rows in runs.csv' % (scen, season))
            if set(runkeys) != set(acc):
                odd(
                    '%s/%s: runs.csv has %d runs, orders.csv has %d (runs with no orders: %d)'
                    % (scen, season, len(set(runkeys)), len(acc), len(set(runkeys) - set(acc)))
                )
        res = {}
        for key, lst in acc.items():
            res[key] = sum(t for t, _ in lst) / len(lst)
            n_runs += 1
            u = sum(1 for _, x in lst if x)
            if u:
                undel_runs += 1
                undel_orders += u
        per_season[season] = res
    out = defaultdict(dict)
    keys = set()
    for s in per_season.values():
        keys |= set(s)
    for rule, b, seed in keys:
        vals = [per_season[s][(rule, b, seed)] for s in SEASONS if s in per_season and (rule, b, seed) in per_season[s]]
        if len(vals) != 4:
            odd('%s: %s berths=%d seed=%d present in only %d seasons' % (scen, rule, b, seed, len(vals)))
            continue
        out[(rule, b)][seed] = sum(vals) / 4.0
    for k, d in out.items():
        if len(d) != 30 or sorted(d) != list(range(1, 31)):
            odd('%s: %s has %d seeds (%s..%s)' % (scen, k, len(d), min(d), max(d)))
    info = dict(n_runs=n_runs, undel_runs=undel_runs, undel_orders=undel_orders, configs=sorted(out))
    _cache[scen] = (out, info)
    return _cache[scen]


def series(scen, rule, berths):
    out, _ = load(scen)
    if (rule, berths) not in out:
        raise SystemExit('no runs for %s rule=%s berths=%s; have %s' % (scen, rule, berths, sorted(out)))
    return out[(rule, berths)]


def stats(vals):
    n = len(vals)
    m = sum(vals) / n
    sd = math.sqrt(sum((v - m) ** 2 for v in vals) / (n - 1))
    assert n == 30, n
    return m, T29 * sd / math.sqrt(n), n


def paired(x, y):
    if set(x) != set(y):
        odd('seed sets differ in a pairing: %s vs %s' % (sorted(set(x) - set(y)), sorted(set(y) - set(x))))
    seeds = sorted(set(x) & set(y))
    return stats([x[s] - y[s] for s in seeds])


def c_minus_b(b_scen, c_scen):
    return paired(series(c_scen, 'edd', 2), series(b_scen, 'edd', 3))


def third_berth(scen):
    return paired(series(scen, 'edd', 2), series(scen, 'edd', 3))


rows = []  # (label, reported_mean, reported_hw or None, mean, hw)


def add(label, rep_m, rep_h, res):
    rows.append((label, rep_m, rep_h, res[0], res[1]))


add('1  EDD-FIFO, 3 berths, P', -23.5, 6.4, paired(series(P, 'edd', 3), series(P, 'fifo', 3)))
add('2  C-B 2.4 m (P ; P_limit24_slipways3)', -69.5, 4.1, c_minus_b(P, P + '_limit24_slipways3'))
add('3  C-B 0.9 m', -36.0, 8.0, c_minus_b(P + '_limit09', P + '_limit09_slipways3'))
add('4  C-B 0.75 m', 24.7, 9.8, c_minus_b(P + '_limit075', P + '_limit075_slipways3'))
add('5a C-B 2.4 m years', -69.3, 4.4, c_minus_b(P + '_limit24_years', P + '_limit24_slipways3_years'))
add('5b C-B 0.9 m years', -6.9, 7.8, c_minus_b(P + '_limit09_years', P + '_limit09_slipways3_years'))
add('5c C-B 0.75 m years', 70.3, 14.4, c_minus_b(P + '_limit075_years', P + '_limit075_slipways3_years'))
add('6a 3rd berth saving 1.0 m', 7.1, 2.1, third_berth(P + '_limit10'))
add('6b 3rd berth saving 0.9 m', 15.9, 3.8, third_berth(P + '_limit09'))
add('6c 3rd berth saving 0.75 m', 52.8, 6.4, third_berth(P + '_limit075'))
add('7  3rd berth saving 0.6 m nearshore', 12.5, 2.7, third_berth(P + '_limit06_nearshore'))
add(
    '8a C-B 0.6 m nearshore years',
    -16.6,
    8.5,
    c_minus_b(P + '_limit06_nearshore_years', P + '_limit06_slipways3_nearshore_years'),
)
add(
    '8b C-B 0.5 m nearshore years',
    23.1,
    12.1,
    c_minus_b(P + '_limit05_nearshore_years', P + '_limit05_slipways3_nearshore_years'),
)
add('8c C-B 0.5 m nearshore indep', -9.7, 8.6, c_minus_b(P + '_limit05_nearshore', P + '_limit05_slipways3_nearshore'))
add('9a C-B 2.4 m x4', -11.5, 1.6, c_minus_b(P + '_limit24_x4', P + '_limit24_slipways3_x4'))
add('9b C-B 0.75 m x4', 12.2, 8.5, c_minus_b(P + '_limit075_x4', P + '_limit075_slipways3_x4'))
s = series(P, 'edd', 3)
m, h, _ = stats([s[k] for k in sorted(s)])
rows.append(('10 mean tardiness edd, 3 berths, P', 242.3, None, m, h))


def r1(x):
    # round half away from zero at one decimal, on the 2-decimal-safe value
    return math.floor(abs(x) * 10 + 0.5 + 1e-9) / 10 * (1 if x >= 0 else -1)


print('%-40s %18s %20s  %s' % ('claim', 'reported', 'recomputed', 'match(1dp)'))
nmatch = 0
for label, rm, rh, m, h in rows:
    okm = abs(r1(m) - rm) < 1e-9
    okh = rh is None or abs(r1(h) - rh) < 1e-9
    ok = okm and okh
    nmatch += ok
    rep = '%+.1f' % rm + (' +- %.1f' % rh if rh is not None else '')
    rec = '%+.2f +- %.2f' % (m, h) if rh is not None else '%.2f (hw %.2f)' % (m, h)
    extra = '' if ok else '  diff mean %+.2f%s' % (m - rm, '' if rh is None else ', hw %+.2f' % (h - rh))
    print('%-40s %18s %20s  %s%s' % (label, rep, rec, 'YES' if ok else 'NO', extra))
print('matched %d of %d rows' % (nmatch, len(rows)))

print('\nPer-scenario load info (runs = rule x berths x seed x season):')
for scen in sorted(_cache):
    info = _cache[scen][1]
    print(
        '  %-62s runs=%4d runs_with_undelivered=%4d undelivered_orders=%5d configs=%s'
        % (
            scen,
            info['n_runs'],
            info['undel_runs'],
            info['undel_orders'],
            ','.join('%s/%d' % c for c in info['configs']),
        )
    )
print('\nOddities:')
for o in oddities:
    print('  -', o)
if not oddities:
    print('  none')
