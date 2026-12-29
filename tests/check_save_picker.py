"""Verify that the Load picker restores the file contents the player reviewed."""

from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory


def _must_reject(option, exception):
    try:
        option.restore(False)
    except exception:
        return
    raise AssertionError(f'Loaded stale slot {option.path.name}')


def check(module, save_path):
    package = module.Game.__module__.split('.')[0]
    picker = import_module(f'{package}.ui.save_picker')
    with TemporaryDirectory(prefix='mondego-save-picker-') as directory:
        manual = Path(directory) / 'manual.json'
        checkpoint = Path(directory) / ('a' * 32 + '.json')
        game = module.Game.load(save_path)
        game.save(checkpoint)
        game.save(manual)
        paths = (manual, checkpoint)
        original, automatic = picker.save_options(paths, manual, False)
        assert original.readable and automatic.readable

        writer = module.Game.load(manual)
        writer.first_delivery_guide_paused = True
        writer.save(manual)
        _must_reject(original, ValueError)
        updated, _ = picker.save_options(paths, manual, False)
        assert updated.detail == original.detail and updated.title == original.title
        restored, names = updated.restore(False)
        assert restored.to_dict() == writer.to_dict() and names is None

        # A manual checkpoint list can change even when the game state is identical.
        writer.save(manual, manual_checkpoints=[checkpoint.name])
        _must_reject(updated, ValueError)
        with_history, _ = picker.save_options(paths, manual, False)
        restored, names = with_history.restore(False)
        assert restored.to_dict() == writer.to_dict() and names == [checkpoint.name]

        module.Game.new_free_game(mode='developer').save(manual)
        _must_reject(with_history, ValueError)
        wrong_mode, _ = picker.save_options(paths, manual, False)
        assert not wrong_mode.readable
        (developer,) = picker.save_options((manual,), manual, True)
        assert developer.restore(True)[0].developer_mode
        manual.write_bytes(b'{')
        _must_reject(with_history, ValueError)
        damaged, _ = picker.save_options(paths, manual, False)
        assert not damaged.readable
        manual.unlink()
        _must_reject(with_history, FileNotFoundError)
        (remaining,) = picker.save_options((checkpoint,), manual, False)
        old_game, old_names = remaining.restore(False)
        assert old_game.to_dict() == game.to_dict() and old_names is None

        return dict(
            day=restored.day,
            projects=[job['id'] for job in restored.jobs],
            manual=updated.detail,
            checkpoint=remaining.title,
            manual_guide_paused=restored.first_delivery_guide_paused,
            checkpoint_guide_paused=old_game.first_delivery_guide_paused,
            manual_checkpoint_names=names,
        )
