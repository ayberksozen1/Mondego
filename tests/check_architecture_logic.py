"""Keep the simulation independent of the 3D client.

The rules of the game (`yard_sim.game`, `simulation`, `catalogs`, `storage`, `analysis`,
`presentation` and the weather, tide and daylight models) must run, be tested and be used in
headless experiments without Panda3D. This check reads every source file of the model layer
and rejects any import of Panda3D or of the client packages, then runs a short campaign in a
fresh interpreter in which Panda3D cannot be imported at all.
"""

import ast
import subprocess
import sys
import textwrap
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / 'src'
PACKAGE = SOURCE / 'yard_sim'

# The model layer: packages and single modules that hold the rules and their data.
MODEL_PACKAGES = ('analysis', 'catalogs', 'presentation', 'simulation', 'storage')
MODEL_MODULES = (
    '__init__',
    'coastal_climate',
    'daylight',
    'game',
    'marine_wildlife',
    'resources',
    'sea_trials',
    'tides',
    'weather',
)
# What the model layer may not import, at module level or inside a function.
CLIENT = (
    'panda3d',
    'direct',
    'yard_sim.application',
    'yard_sim.audio',
    'yard_sim.desktop',
    'yard_sim.scene',
    'yard_sim.ui',
)


def model_files():
    for name in MODEL_PACKAGES:
        yield from sorted((PACKAGE / name).rglob('*.py'))
    for name in MODEL_MODULES:
        yield PACKAGE / f'{name}.py'


def imported_modules(path):
    """Absolute names of every module that `path` imports, with relative imports resolved."""
    # A relative import counts from the package that holds the file (for __init__.py, the package itself).
    package = '.'.join(path.relative_to(SOURCE).parts[:-1])
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'), str(path))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ''
            if node.level:
                parent = package.split('.')
                parent = parent[: len(parent) - node.level + 1]
                base = '.'.join(parent + ([base] if base else []))
            yield base
            yield from (f'{base}.{alias.name}' for alias in node.names)


def check_static_imports():
    files = list(model_files())
    assert len(files) > 60, f'model layer not found under {PACKAGE}'
    for path in files:
        for name in imported_modules(path):
            if any(name == client or name.startswith(client + '.') for client in CLIENT):
                raise AssertionError(
                    f'{path.relative_to(SOURCE)} imports {name}; the model layer must not depend on the 3D client'
                )


HEADLESS_CAMPAIGN = textwrap.dedent("""
    import importlib.abc, sys

    sys.path.insert(0, sys.argv[1])

    class NoRenderer(importlib.abc.MetaPathFinder):
        def find_spec(self, name, path=None, target=None):
            if name.split('.')[0] in ('panda3d', 'direct'):
                raise ImportError(f'{name} is not available to the model layer')
            return None

    sys.meta_path.insert(0, NoRenderer())
    from yard_sim.game import Game

    game = Game.new_free_game('normal', seed=7)
    game.start_yard_assistant()
    offer = next(offer for offer in game.offers if not game.offer_readiness(offer['id'])['blockers'])
    assert game.accept_offer(offer['id'])[0]
    for _ in range(5):
        assert game.advance_day()[0]
    restored = Game.from_dict(game.to_dict())
    assert restored.to_dict() == game.to_dict()
    loaded = sorted(name for name in sys.modules if name.split('.')[0] in ('panda3d', 'direct'))
    assert not loaded, loaded
    print(game.day, len(game.jobs) + len(game.design_queue))
""")


def check_headless_campaign():
    result = subprocess.run(
        [sys.executable, '-I', '-B', '-c', HEADLESS_CAMPAIGN, str(SOURCE)],
        cwd=SOURCE,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if result.returncode:
        raise AssertionError('a campaign could not run without Panda3D:\n' + result.stderr[-2000:])
    day, jobs = map(int, result.stdout.split())
    # The signed contract is either on its berth or still in design and procurement.
    assert day == 6 and jobs == 1, result.stdout


def check(game=None):
    """Called by verify.py with the game under test; this check reads the checkout's source."""
    check_static_imports()
    check_headless_campaign()


if __name__ == '__main__':
    check()
    print('PASS check_architecture_logic')
