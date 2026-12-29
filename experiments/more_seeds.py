"""Undecided predictions read again with 60 seeds (PROTOCOL.md, entry 60).

A prediction of entry 56 that 30 seeds leave undecided is run again for seeds 31 to 60, in a second results folder.
This script joins the two sets of seeds and applies the criterion of entry 56 to the 60.

  python experiments/more_seeds.py COMPARED.json RESULTS RESULTS_31_60 OUT.json

COMPARED.json is the output of ratio_generality.py --compare.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from capacity_ratio import seed_means
from censored_tardiness import ci
from ratio_generality import verdict


def joined(first, second, name, berths):
    """Seed means of one scenario over both sets of seeds; the two sets must not share a seed."""
    one, two = seed_means(first / name, berths), seed_means(second / name, berths)
    if set(one) & set(two):
        raise SystemExit(f'{name}: the two folders share seeds')
    return {**one, **two}


def main(argv=None):
    compared, first, second, out = (Path(a) for a in (argv or sys.argv[1:]))
    rows = []
    for row in json.loads(compared.read_text(encoding='utf-8'))['rows']:
        if row.get('verdict') != 'undecided' or not (second / row['base']).is_dir():
            continue
        more = joined(first, second, row['added'], str(row['berths']))
        berth = joined(first, second, row['base'], str(row['berths'] + 1))
        again = dict(row, thirty_seeds=row['position_minus_berth'], seeds=len(more))
        again['position_minus_berth'] = ci([more[seed] - berth[seed] for seed in sorted(more, key=int)])
        again['verdict'] = verdict(again)
        rows.append(again)
        print(
            row['yard'],
            row['treatment'],
            row['berths'],
            row['rho'],
            row['predicted'],
            again['thirty_seeds'],
            '->',
            again['position_minus_berth'],
            again['seeds'],
            again['verdict'],
        )
    out.write_text(json.dumps({'rows': rows}, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
