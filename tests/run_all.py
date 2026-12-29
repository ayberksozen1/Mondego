"""Run the verification suite and summarise the results.

Stages, in order:
  rules      tests/verify.py: reference replays and rule checks. Standard library only.
  interface  every tests/check_*_3d.py, each in its own offscreen Panda3D window, in parallel.
  release    tests/check_release.py: publish a disposable release and rebuild it byte for byte.

Examples:
  python tests/run_all.py                 every stage (about 4 minutes on four cores)
  python tests/run_all.py --quick         the rule stage only, in about 20 seconds
  python tests/run_all.py --only harbor   only the interface checks whose name contains "harbor"

Each check's output is written to a log directory, named at the end. The exit status is 0 when
every check that ran passed and 1 otherwise.
"""

import argparse
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

TESTS = Path(__file__).resolve().parent
TIMEOUT = 1500  # seconds for one check


def run(script, args, log):
    """Run one check in a fresh interpreter. Return (passed, seconds)."""
    start = time.monotonic()
    with open(log, 'w', encoding='utf-8') as output:
        try:
            result = subprocess.run(
                [sys.executable, '-B', str(script), *args],
                cwd=TESTS,
                stdout=output,
                stderr=subprocess.STDOUT,
                timeout=TIMEOUT,
            )
            passed = result.returncode == 0
        except subprocess.TimeoutExpired:
            output.write(f'\nTimed out after {TIMEOUT} s\n')
            passed = False
    return passed, time.monotonic() - start


def report(passed, seconds, name, log=None):
    print(f'{"PASS" if passed else "FAIL"} {seconds:6.0f}s  {name}' + ('' if passed else f'  (log: {log})'), flush=True)


def rules_stage(game, logs):
    log = logs / 'verify.log'
    passed, seconds = run(TESTS / 'verify.py', ['--game', str(game)], log)
    lines = log.read_text(encoding='utf-8').splitlines()
    count = sum(line.startswith('PASS ') for line in lines)
    report(passed, seconds, f'rules: {count} replays and rule checks passed', log)
    if not passed:
        print('\n'.join('    ' + line for line in lines if not line.startswith('PASS '))[-3000:])
    return passed


def interface_stage(game, logs, jobs, pattern):
    try:
        import panda3d  # noqa: F401
    except ImportError:
        print(
            'The interface checks need Panda3D: python -m pip install -r requirements.txt. '
            'Use --quick to run the rule checks alone.',
            file=sys.stderr,
        )
        return False
    scripts = sorted(path for path in TESTS.glob('check_*_3d.py') if pattern in path.stem)
    if not scripts:
        print(f'No interface check matches {pattern!r}.', file=sys.stderr)
        return False
    print(f'interface: {len(scripts)} check{"s" if len(scripts) != 1 else ""}, {jobs} at a time', flush=True)
    failed = []
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = {
            pool.submit(run, script, ['--game', str(game)], logs / f'{script.stem}.log'): script for script in scripts
        }
        for future in as_completed(futures):
            script = futures[future]
            passed, seconds = future.result()
            report(passed, seconds, script.stem, logs / f'{script.stem}.log')
            if not passed:
                failed.append(script.stem)
    print(f'interface: {len(scripts) - len(failed)} of {len(scripts)} passed', flush=True)
    return not failed


def release_stage(logs):
    log = logs / 'check_release.log'
    passed, seconds = run(TESTS / 'check_release.py', [], log)
    report(passed, seconds, 'release: disposable release rebuilt byte for byte', log)
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--quick', action='store_true', help='run the rule checks only (no Panda3D needed)')
    parser.add_argument('--only', metavar='TEXT', help='run only the interface checks whose name contains TEXT')
    parser.add_argument(
        '--jobs',
        type=int,
        default=max(1, min(4, (os.cpu_count() or 2) - 1)),
        help='interface checks to run at the same time (default: %(default)s)',
    )
    parser.add_argument(
        '--game',
        type=Path,
        default=TESTS.parent / 'src' / 'mondego.py',
        help='game launcher to test (default: the source tree)',
    )
    parser.add_argument('--logs', type=Path, help='directory for the logs (default: a new temporary directory)')
    args = parser.parse_args()
    if args.quick and args.only:
        parser.error('--quick and --only select different stages; use one of them.')
    logs = args.logs or Path(tempfile.mkdtemp(prefix='mondego-tests-'))
    logs.mkdir(parents=True, exist_ok=True)
    game = args.game.resolve()
    start = time.monotonic()
    results = []
    if not args.only:
        results.append(rules_stage(game, logs))
    if not args.quick:
        results.append(interface_stage(game, logs, max(1, args.jobs), args.only or ''))
    if not (args.quick or args.only):
        results.append(release_stage(logs))
    minutes = (time.monotonic() - start) / 60
    verdict = 'All checks passed' if all(results) else 'Some checks failed'
    print(f'{verdict} in {minutes:.1f} min. Logs: {logs}')
    return 0 if all(results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
