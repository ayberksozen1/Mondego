"""Helpers shared by the experiment scripts: locating and loading a build, and writing results."""

import json
import sys
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1]
DEFAULT_GAME = REPOSITORY / 'src' / 'mondego.py'

sys.path.insert(0, str(REPOSITORY / 'tests'))
from verify import load_game as _load_game  # noqa: E402  (the tests folder is added to the path above)


def load_game(path=DEFAULT_GAME):
    """Import a game launcher, either the source tree's or a single-file release build."""
    return _load_game(Path(path).resolve())


def game_version(module):
    """The version of a loaded build, such as '1.0.0'."""
    package = module.Game.__module__.partition('.')[0]
    return sys.modules[package].__version__


def seed_list(text):
    """Parse '1,2,5' or '1-20' (inclusive) or a mix such as '1-4,9' into a list of seeds."""
    seeds = []
    for part in text.split(','):
        first, _, last = part.partition('-')
        seeds.extend(range(int(first), int(last or first) + 1))
    return seeds


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str) + '\n', encoding='utf-8')
    return path


def open_projects(game):
    """The signed contracts not yet delivered: projects on a berth and new builds still in design."""
    return len(game.jobs) + len(getattr(game, 'design_queue', ()))
