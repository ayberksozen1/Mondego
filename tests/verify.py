"""Replay the reference saves and seeded scenarios, then run the rule checks, against a Mondego build.

Each replay compares its observed result with tests/expected/NAME.json. After an intended change
to a rule, `--update NAME` records the new result as the reference; say why in the commit message.
"""

import argparse
import difflib
import importlib
import importlib.abc
import importlib.util
import json
import runpy
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent


class ReleasePackage(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Serve `yard_sim` and its modules from the package that a single-file release carries.

    A single-file release installs its package under a private name, so that it cannot clash with
    a copy of the source. Checks that import a `yard_sim` module by name then get the release's own
    module, instead of an ImportError or, if the source were on the path, the source by mistake.
    """

    def __init__(self, package):
        self.package = package
        self.own_specs = {}

    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'yard_sim' or fullname.startswith('yard_sim.'):
            return importlib.util.spec_from_loader(fullname, self)
        return None

    def create_module(self, spec):
        module = importlib.import_module(self.package + spec.name[len('yard_sim') :])
        self.own_specs[spec.name] = module.__spec__
        return module

    def exec_module(self, module):
        # The import system has given the module the alias's spec; restore the module's own.
        module.__spec__ = self.own_specs.pop(module.__spec__.name)


def write_reference(path, observed):
    """Record `observed` as the reference result, in the JSON layout the file already uses."""
    raw = path.read_text(encoding='utf-8')
    current = json.loads(raw)
    layouts = [
        dict(indent=2, sort_keys=sort_keys, ensure_ascii=ascii_only)
        for sort_keys in (True, False)
        for ascii_only in (False, True)
    ]
    layout = next((layout for layout in layouts if json.dumps(current, **layout) + '\n' == raw), layouts[0])
    path.write_text(json.dumps(observed, **layout) + '\n', encoding='utf-8')


def load_game(path):
    """Load a launcher: the source tree's, an installed copy's or a single-file release."""
    # A modular launcher imports the package beside it.
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location('mondego_test_target', path)
    game = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = game
    spec.loader.exec_module(game)
    package = getattr(getattr(game, 'main', None), '__module__', 'yard_sim').partition('.')[0]
    if package != 'yard_sim' and not any(isinstance(finder, ReleasePackage) for finder in sys.meta_path):
        sys.meta_path.insert(0, ReleasePackage(package))
    return game


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--game',
        type=Path,
        default=TESTS.parent / 'src' / 'mondego.py',
        help='game launcher to compare against the recorded results',
    )
    parser.add_argument(
        '--update',
        metavar='NAME',
        action='append',
        default=[],
        help='record the observed result of replay NAME as its new reference (repeatable)',
    )
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run the checks with assertions enabled (omit -O).')
    game = load_game(args.game.resolve())
    failures = 0
    cases = (
        ('handover', 'handover'),
        ('first_handover', None),
        ('drydock', 'drydock'),
        ('dock_transfer', 'drydock'),
        ('harbor_routes', None),
        ('save_picker', 'drydock'),
        ('checkpoint_history', None),
        ('save_schema', None),
        ('non_campaign_yard', None),
        ('quote', 'handover'),
        ('cancellation', None),
        ('steel', None),
        ('crane_stock', None),
        ('stock_loss', None),
        ('shift_opening', 'drydock'),
        ('shift_expenses', None),
        ('crew_dispatch', None),
        ('roster_leave_cover', None),
        ('facility_service', None),
        ('marine_weather', 'drydock'),
        ('opening_sea', None),
        ('storm_lift', 'storm_engine'),
    )
    unknown = set(args.update).difference(name for name, _ in cases)
    if unknown:
        parser.error(f'no replay named {", ".join(sorted(unknown))}')
    for name, starting_save in cases:
        reference = TESTS / 'expected' / f'{name}.json'
        expected = json.loads(reference.read_text(encoding='utf-8'))
        check = runpy.run_path(str(TESTS / f'check_{name}.py'))['check']
        try:
            save_path = TESTS / 'saves' / f'{starting_save}.json' if starting_save else None
            observed = check(game, save_path)
        except Exception as error:
            print(f'FAIL {name}: {type(error).__name__}: {error}', file=sys.stderr)
            failures += 1
            continue
        if name in args.update:
            write_reference(reference, observed)
            print(f'UPDATED {name}')
        elif observed == expected:
            print(f'PASS {name}')
        else:
            before = json.dumps(expected, indent=2, sort_keys=True, ensure_ascii=False).splitlines()
            after = json.dumps(observed, indent=2, sort_keys=True, ensure_ascii=False).splitlines()
            print('\n'.join(difflib.unified_diff(before, after, 'reference', 'observed', lineterm='')), file=sys.stderr)
            failures += 1
    for path in sorted(TESTS.glob('check_*_logic.py')):
        try:
            runpy.run_path(str(path))['check'](game)
        except Exception as error:
            print(f'FAIL {path.stem}: {type(error).__name__}: {error}', file=sys.stderr)
            failures += 1
        else:
            print(f'PASS {path.stem}', flush=True)
    return int(bool(failures))


if __name__ == '__main__':
    raise SystemExit(main())
