"""Replay a manual save whose three checkpoints rotate out of the Load picker."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


def _advance(game):
    ok, message = game.advance_day()
    assert ok, message


def _record(history, game, ancestors):
    _advance(game)
    paths = history.record(game, ancestors)
    assert history.read() == paths and paths[1:] == ancestors[:2]
    return paths


def _check_snapshots(history, active, manual):
    assert history.read() == active
    expected = set(active) | set(manual)
    stored = set(history.directory.glob('[0-9a-f]' * 32 + '.json'))
    assert stored == expected, f'Expected {len(expected)} checkpoint files, found {len(stored)}'


def _failed_replace(destination, write):
    replace = os.replace
    error = OSError('simulated publication failure')

    def fail(source, target):
        if Path(target) == destination:
            raise error
        return replace(source, target)

    with patch.object(os, 'replace', fail):
        try:
            write()
        except OSError as caught:
            assert caught is error
        else:
            raise AssertionError(f'Expected a write failure for {destination.name}')


def _check_filters(module, root):
    # Construct an on-disk index and a manual save referencing the listed files.
    history = module.SaveHistory(root / 'autosaves')
    game = module.Game.new_free_game(seed=74)
    valid, future, foreign = [history.directory / (letter * 32 + '.json') for letter in 'abc']
    game.save(valid)
    _advance(game)
    _advance(game)
    game.save(future)
    module.Game.new_free_game(seed=75).save(foreign)
    paths = (future, foreign, valid)
    names = [path.name for path in paths]
    history.index.write_text(json.dumps(names), encoding='utf-8')
    manual = root / 'mondego.json'
    game = module.Game.load(valid)
    _advance(game)
    game.save(manual, manual_checkpoints=names)
    loaded, references = module.Game.load_with_manual_checkpoints(manual)
    assert history.manual_ancestors(loaded, history.read(), references) == (valid,)

    # A manual save without references can inherit only from an exact state match.
    assert history.manual_ancestors(loaded, history.read(), None) == ()
    assert history.manual_ancestors(module.Game.load(valid), (valid,), None) == (valid,)

    # A mixed-order manual names days 2, 3, 1. Selecting Day 2 from that
    # branch must not give the new shift a Day 3 checkpoint as its parent.
    day_two = history.directory / ('d' * 32 + '.json')
    loaded.save(day_two)
    mixed = (day_two, future, valid)
    module.Game.load(future).save(manual, manual_checkpoints=[path.name for path in mixed])
    loaded, references = module.Game.load_with_manual_checkpoints(manual)
    ancestors = history.manual_ancestors(loaded, history.read(), references)
    assert day_two in ancestors and ancestors[ancestors.index(day_two) :] == (day_two, valid)


def _check_manual_replacement(module, root):
    history = module.SaveHistory(root / 'autosaves')
    game = module.Game.new_free_game(seed=74)
    (first,) = history.record(game, ())
    second, _ = history.record(game, (first,))
    history.save_manual(game, (first,))

    # A second window can replace the slot with the same size and timestamp.
    # The next shift must protect the checkpoint named by the replacement.
    manual = root / 'mondego.json'
    original = manual.stat()
    replacement = root / 'replacement.json'
    game.save(replacement, manual_checkpoints=[second.name])
    assert replacement.stat().st_size == original.st_size
    os.utime(replacement, ns=(original.st_atime_ns, original.st_mtime_ns))
    os.replace(replacement, manual)
    active = history.record(game, ())
    _check_snapshots(history, active, (second,))


def check(module, save_path):
    with TemporaryDirectory(prefix='mondego-checkpoint-history-') as directory:
        root = Path(directory)
        history = module.SaveHistory(root / 'autosaves')
        manual = root / 'mondego.json'
        game = module.Game.new_free_game(seed=74)
        active = ()
        for _ in range(3):
            active = _record(history, game, active)
        originals = active

        # Write a manual save that includes a change made between shifts.
        # Load its unmodified Day 4 checkpoint to start a fork.
        assert game.set_salary('improved')[0]
        game.save(manual, manual_checkpoints=[path.name for path in originals])
        original_save = manual.read_bytes()
        game = module.Game.load(originals[0])
        for _ in range(3):
            active = _record(history, game, active)
            _check_snapshots(history, active, originals)
        assert set(active).isdisjoint(originals)
        later = active
        later_days = [module.Game.load(path).day for path in later]

        _failed_replace(manual, lambda: history.save_manual(game, active))
        _failed_replace(history.index, lambda: history.record(game, active))
        assert manual.read_bytes() == original_save
        _check_snapshots(history, later, originals)

        # Reopen the store as on a fresh launch, restore the manual and advance.
        history = module.SaveHistory(history.directory)
        game, names = module.Game.load_with_manual_checkpoints(manual)
        restored = history.manual_ancestors(game, history.read(), names)
        assert restored == originals
        restored_days = [module.Game.load(path).day for path in restored]

        # Saving again before the next shift still uses the manual's own parents.
        history.save_manual(game, restored)
        game, names = module.Game.load_with_manual_checkpoints(manual)
        restored = history.manual_ancestors(game, history.read(), names)
        assert restored == originals
        _check_snapshots(history, later, originals)
        active = _record(history, game, restored)
        restored_shift = module.Game.load(active[0])
        assert restored_shift.to_dict() == game.to_dict() and restored_shift.salary_policy == 'improved'
        _check_snapshots(history, active, originals)
        branch_days = [module.Game.load(path).day for path in active]

        # Replacing the manual releases its old pins, keeping the visible branch.
        for _ in range(3):
            active = _record(history, game, active)
        _check_snapshots(history, active, originals)
        history.save_manual(game, active)
        _check_snapshots(history, active, active)
        new_game, new_names = module.Game.load_with_manual_checkpoints(manual)
        assert new_game.to_dict() == game.to_dict()
        assert history.manual_ancestors(new_game, history.read(), new_names) == active
        _check_filters(module, root / 'filters')
        _check_manual_replacement(module, root / 'second-window')

        return dict(
            later_branch=later_days,
            restored_manual_ancestors=restored_days,
            resumed_branch=branch_days,
            resumed_salary=restored_shift.salary_policy,
            replacement_manual_ancestors=[module.Game.load(path).day for path in active],
        )
