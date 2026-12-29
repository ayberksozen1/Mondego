"""FIFO against EDD when the length-scaled sea-trial limits are shuffled among the designs.

Reads the folder of the ITTC-derived limits run to completion and the folders of its permutations
(SEASON/experiment_*/runs.csv, orders.csv and scenario.json, as `src/mondego.py --experiment` writes them) and
reports, at three berths:

  per permutation   FIFO - EDD in mean tardiness (an order undelivered at the horizon counted as late until it),
                    paired by seed with the seasons pooled, with a 95 % interval over the seeds; the runs that
                    delivered every order; and the Pearson correlation between the designs' limits and lengths;
  pooled            the permutation-averaged FIFO - EDD: each seed's difference averaged over the permutations first,
                    then the interval over the seeds;
  association       the Spearman correlation, over the permutations, between FIFO - EDD and that limit-length
                    correlation (descriptive);

beside the same measures for the original assignment, in which the limits rise with length; and

  paired change     for each seed, the permutation-averaged FIFO - EDD minus the original FIFO - EDD, with a 95 %
                    interval over the seeds, conditional on the permutations drawn;
  least slack       under the original assignment, least slack - FIFO and least slack - EDD at three berths
                    (descriptive).

  python experiments/limit_permutations.py OUT.json ORIGINAL_FOLDER PERM_FOLDER [PERM_FOLDER ...]
"""

import argparse
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from censored_tardiness import _one, censored, ci, load

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))


def _lengths():
    from yard_sim.catalogs.vessels import BOAT_TYPES

    return {kind: spec['length'] for kind, spec in BOAT_TYPES.items()}


def _limits(folder, lengths):
    """The design -> limit mapping a folder's runs used (the ITTC formula when the scenario says 'ittc')."""
    from yard_sim.analysis import experiments

    for season in ('spring', 'summer', 'autumn', 'winter'):
        path = _one(folder, season, 'scenario.json')
        if path:
            scenario = json.loads(Path(path).read_text(encoding='utf-8-sig'))
            break
    else:
        raise SystemExit(f'no scenario.json under {folder}')
    limit = scenario['trial_wave_limit_m']
    if limit == 'ittc':
        designs = experiments._portfolio_designs(experiments._read_scenario(scenario))
        return {kind: experiments.ittc_trial_wave_limit(lengths[kind]) for kind in designs}
    return limit


def _rank(values):
    order = sorted(range(len(values)), key=values.__getitem__)
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def per_seed_difference(folder, berths='3'):
    runs, orders, horizon = load(folder)
    seasons = sorted({k[0] for k in runs})
    seeds = sorted({k[1] for k in runs}, key=int)
    diff = {}
    for sd in seeds:
        fifo = st.fmean(censored(orders[(s, sd, 'fifo', berths)], horizon) for s in seasons)
        edd = st.fmean(censored(orders[(s, sd, 'edd', berths)], horizon) for s in seasons)
        diff[sd] = fifo - edd
    complete = sum(runs[k]['outcome'] == 'complete' for k in runs if k[3] == berths and k[2] in ('fifo', 'edd'))
    total = sum(1 for k in runs if k[3] == berths and k[2] in ('fifo', 'edd'))
    return diff, complete, total


def per_seed_rule_difference(folder, first, second, berths='3'):
    """first - second in mean tardiness, each seed's seasons averaged."""
    runs, orders, horizon = load(folder)
    seasons = sorted({k[0] for k in runs})
    seeds = sorted({k[1] for k in runs}, key=int)
    return {
        sd: st.fmean(censored(orders[(s, sd, first, berths)], horizon) for s in seasons)
        - st.fmean(censored(orders[(s, sd, second, berths)], horizon) for s in seasons)
        for sd in seeds
    }


def summarize(folder, lengths):
    diff, complete, total = per_seed_difference(folder)
    limits = _limits(folder, lengths)
    kinds = sorted(limits)
    corr = st.correlation([lengths[k] for k in kinds], [limits[k] for k in kinds])
    return dict(
        folder=str(folder),
        fifo_minus_edd_3=ci(list(diff.values())),
        complete_runs_3=[complete, total],
        limit_length_correlation=round(corr, 3),
        limits=limits,
    ), diff


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('out', type=Path)
    parser.add_argument('original', type=Path)
    parser.add_argument('permutations', type=Path, nargs='+')
    args = parser.parse_args(argv)
    lengths = _lengths()
    original, original_diff = summarize(args.original, lengths)
    perms, diffs = [], []
    for folder in args.permutations:
        entry, diff = summarize(folder, lengths)
        perms.append(entry)
        diffs.append(diff)
    seeds = sorted(set.intersection(*(set(d) for d in diffs)), key=int)
    pooled = [st.fmean(d[sd] for d in diffs) for sd in seeds]
    means = [p['fifo_minus_edd_3'][0] for p in perms]
    corrs = [p['limit_length_correlation'] for p in perms]
    spearman = st.correlation(_rank(means), _rank(corrs)) if len(perms) > 2 else None
    change = [st.fmean(d[sd] for d in diffs) - original_diff[sd] for sd in seeds if sd in original_diff]
    slack_fifo = per_seed_rule_difference(args.original, 'slack', 'fifo')
    slack_edd = per_seed_rule_difference(args.original, 'slack', 'edd')
    report = dict(
        original=original,
        paired_change_permuted_minus_original=ci(change),
        original_slack_minus_fifo_3=ci(list(slack_fifo.values())),
        original_slack_minus_edd_3=ci(list(slack_edd.values())),
        permutations=perms,
        pooled_fifo_minus_edd_3=ci(pooled),
        seeds=len(seeds),
        spearman_difference_vs_limit_length_correlation=round(spearman, 3) if spearman is not None else None,
        permutations_with_fifo_ahead=sum(m < 0 for m in means),
    )
    args.out.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('original', original['fifo_minus_edd_3'], original['complete_runs_3'], original['limit_length_correlation'])
    for p in perms:
        print(Path(p['folder']).name, p['fifo_minus_edd_3'], p['complete_runs_3'], p['limit_length_correlation'])
    print('paired change', report['paired_change_permuted_minus_original'])
    print('slack - fifo', report['original_slack_minus_fifo_3'], 'slack - edd', report['original_slack_minus_edd_3'])
    print(
        'pooled',
        report['pooled_fifo_minus_edd_3'],
        'spearman',
        report['spearman_difference_vs_limit_length_correlation'],
    )


if __name__ == '__main__':
    main()
