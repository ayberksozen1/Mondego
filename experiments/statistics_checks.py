"""Further statistics of the scheduling runs (PROTOCOL.md, entry 60): the spread of tardiness within a run, whether
30 seeds settle the main contrasts, and the predicted comparisons read with Bonferroni intervals.

  python experiments/statistics_checks.py OUT.json RESULTS [PREDICTIONS.json ...]

RESULTS holds one folder per scenario; each PREDICTIONS.json is an output of capacity_ratio.py, ratio_generality.py or
bar_state.py --compare, whose rows carry the two scenario folders of a comparison.
"""

import argparse
import json
import statistics as st
import sys
from pathlib import Path

from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capacity_ratio import folder, seed_means
from censored_tardiness import SEASONS, ci, load

BASE = 'seasonal_metocean_waves_hourly'
LAYOUTS = {'A': (2, '2'), 'B': (2, '3'), 'C': (3, '2'), 'D': (3, '3')}  # positions, berths


def late_days(order, horizon):
    end = int(order['delivery_day']) if order['delivery_day'] else horizon
    return max(0, end - int(order['due_day']))


def spread(path, rule, berths):
    """Median and maximum tardiness of a run's orders and the share on time: means over runs, intervals over seeds."""
    _, orders, horizon = load(path)
    by_seed = {}
    for (_season, seed, r, b), rows in orders.items():
        if (r, b) != (rule, berths):
            continue
        late = [late_days(o, horizon) for o in rows]
        by_seed.setdefault(seed, []).append((st.median(late), max(late), 100 * st.fmean(x == 0 for x in late)))
    seeds = sorted(by_seed, key=int)
    names = ('median_days', 'maximum_days', 'on_time_pct')
    return {name: ci([st.fmean(run[i] for run in by_seed[s]) for s in seeds]) for i, name in enumerate(names)}


def contrast(a, b):
    """a - b by seed: the interval, the two halves of the seeds, and the seeds needed for a half-width of 5 days."""
    seeds = sorted(a, key=int)
    d = [a[s] - b[s] for s in seeds]
    half = len(d) // 2
    mean, width = ci(d)
    first, second = st.fmean(d[:half]), st.fmean(d[half:])
    needed = 2
    while stats.t.ppf(0.975, needed - 1) * st.stdev(d) / needed**0.5 > 5:
        needed += 1
    settled = bool(abs(mean) > width and (first > 0) == (second > 0) == (mean > 0))
    return dict(
        difference=[mean, width],
        seeds_1_15=round(first, 2),
        seeds_16_30=round(second, 2),
        seeds_for_5_days=needed,
        settled=settled,
    )


def contrasts(results):
    out = {}
    study = results / BASE
    edd, fifo = seed_means(study, '3'), _rule_means(study, 'fifo', '3')
    out['EDD - FIFO, three berths, 2.4 m'] = contrast(edd, fifo)
    out['third berth, EDD, 2.4 m'] = contrast(seed_means(study, '3'), seed_means(study, '2'))
    for code, label in (('24', '2.4'), ('09', '0.9'), ('075', '0.75')):
        for variant, words in (('study', 'independent days'), ('years', 'whole years')):
            two, three = results / folder('offshore', code, variant, 2), results / folder('offshore', code, variant, 3)
            if two.is_dir() and three.is_dir():
                out[f'C - B, {label} m offshore, {words}'] = contrast(seed_means(three, '2'), seed_means(two, '3'))
    return out


def _rule_means(path, rule, berths):
    runs, orders, horizon = load(path)
    seeds = {k[1] for k in runs}
    return {
        s: st.fmean(
            st.fmean(late_days(o, horizon) for o in orders[(season, s, rule, berths)])
            for season in SEASONS
            if (season, s, rule, berths) in orders
        )
        for s in seeds
    }


def bonferroni(files):
    """Each entry's predicted comparisons with intervals at 1 - 0.05 / 2m."""
    out = {}
    for path in files:
        rows = json.loads(path.read_text(encoding='utf-8'))['rows']
        groups = {}
        for row in rows:
            if row.get('predicted', 'open') == 'open' or 'position_minus_berth' not in row:
                continue
            if row.get('origin') == 'stored':
                continue  # the runs the ratio was read from
            groups.setdefault(str(row.get('entry', 55)), []).append(row)
        for entry, group in groups.items():
            m = len(group)
            plain, adjusted = stats.t.ppf(0.975, 29), stats.t.ppf(1 - 0.05 / (2 * m), 29)
            clear = sum(abs(r['position_minus_berth'][0]) > r['position_minus_berth'][1] for r in group)
            wide = sum(
                abs(r['position_minus_berth'][0]) > r['position_minus_berth'][1] * adjusted / plain for r in group
            )
            clear, wide = int(clear), int(wide)
            out[f'entry {entry}'] = dict(predictions=m, exclude_zero=clear, exclude_zero_bonferroni=wide)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('out', type=Path)
    parser.add_argument('results', type=Path)
    parser.add_argument('predictions', type=Path, nargs='*')
    args = parser.parse_args(argv)
    report = {'spread': {}}
    for name, label in (('seasonal_scheduling', 'study'), (BASE, 'hourly waves at 2.4 m')):
        for rule in ('fifo', 'edd', 'slack'):
            if (args.results / name).is_dir():
                report['spread'][f'{label}, {rule}, three berths'] = spread(args.results / name, rule, '3')
    for code, label in (('24', '2.4'), ('075', '0.75')):
        for layout, (positions, berths) in LAYOUTS.items():
            path = args.results / folder('offshore', code, 'years', positions)
            if path.is_dir():
                report['spread'][f'layout {layout}, {label} m offshore, whole years'] = spread(path, 'edd', berths)
    report['thirty_seeds'] = contrasts(args.results)
    report['bonferroni'] = bonferroni(args.predictions)
    args.out.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
