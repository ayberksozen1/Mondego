"""Rerun the paper's scheduling study and compare its output files byte for byte with recorded digests.

The scheduling study (paper, Section 7.2) runs 30 replications of nine cases in each of four
starting seasons. This script runs one or all seasons with the same command as the paper,

    python src/mondego.py --experiment --runs 30 --seed 1 \\
        --scenario experiments/scenarios/seasonal_scheduling.json --start-season SEASON --output DIR

and compares the SHA-256 digest of each output file with the digests recorded in
experiments/reference/seasonal_scheduling.json, which were taken from the runs behind the paper.
The manifest and the scenario copy are left out: the manifest records the date, the Python version
and the digests of the source, which differ between machines. The script prints `identical` or
the files that differ, and exits with status 1 if any differs. One season takes about 5 minutes
on one core; `--season all` runs the four in parallel.

  python experiments/verify_reproduction.py --season summer
  python experiments/verify_reproduction.py --season all

`--record` writes the digests of a run as the new reference, for a deliberate change of the model.
"""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parent.parent
SCENARIO = REPOSITORY / 'experiments' / 'scenarios' / 'seasonal_scheduling.json'
REFERENCE = REPOSITORY / 'experiments' / 'reference' / 'seasonal_scheduling.json'
SEASONS = ('spring', 'summer', 'autumn', 'winter')
FILES = ('runs.csv', 'orders.csv', 'pairs.csv', 'summary.csv', 'portfolio.csv', 'calendar.csv')
RUNS, SEED = 30, 1


def digests(folder):
    """SHA-256 of each compared output file of one experiment folder."""
    found = {path.name: path for path in Path(folder).rglob('*.csv')}
    return {name: hashlib.sha256(found[name].read_bytes()).hexdigest() for name in FILES if name in found}


def run_season(season, out):
    """Run one starting season of the study with the paper's command; return its output folder."""
    target = Path(out) / season
    command = [
        sys.executable,
        str(REPOSITORY / 'src' / 'mondego.py'),
        '--experiment',
        '--runs',
        str(RUNS),
        '--seed',
        str(SEED),
        '--scenario',
        str(SCENARIO),
        '--start-season',
        season,
        '--output',
        str(target),
    ]
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--season', default='summer', choices=(*SEASONS, 'all'), help='season to run (default summer)')
    parser.add_argument('--out', type=Path, default=None, help='folder for the outputs (default: a temporary folder)')
    parser.add_argument('--existing', type=Path, default=None, help='compare existing outputs (DIR/SEASON) instead')
    parser.add_argument('--record', action='store_true', help='write the digests as the new reference')
    args = parser.parse_args(argv)
    seasons = SEASONS if args.season == 'all' else (args.season,)
    with tempfile.TemporaryDirectory() as scratch:
        if args.existing is not None:
            folders = {s: args.existing / s for s in seasons}
        else:
            out = args.out or Path(scratch)
            with ThreadPoolExecutor(max_workers=len(seasons)) as pool:
                folders = dict(zip(seasons, pool.map(lambda s: run_season(s, out), seasons)))
        measured = {s: digests(folder) for s, folder in folders.items()}
    if args.record:
        reference = json.loads(REFERENCE.read_text(encoding='utf-8')) if REFERENCE.exists() else {}
        reference.update(scenario=SCENARIO.name, runs=RUNS, seed=SEED, files=list(FILES))
        reference.setdefault('seasons', {}).update(measured)
        REFERENCE.parent.mkdir(parents=True, exist_ok=True)
        REFERENCE.write_text(json.dumps(reference, indent=2) + '\n', encoding='utf-8')
        print('recorded', ', '.join(measured), 'in', REFERENCE.relative_to(REPOSITORY))
        return 0
    reference = json.loads(REFERENCE.read_text(encoding='utf-8'))['seasons']
    failed = False
    for season, files in measured.items():
        expected = reference.get(season, {})
        differ = [name for name in FILES if files.get(name) != expected.get(name)]
        print(f'{season}: ' + ('identical' if not differ else 'differs in ' + ', '.join(differ)))
        failed |= bool(differ)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
