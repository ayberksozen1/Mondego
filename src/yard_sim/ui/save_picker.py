"""Describe the available save slots and restore the revision the player selected."""

from pathlib import Path
from typing import NamedTuple

from yard_sim.game import Game
from yard_sim.presentation.labels import format_euros
from yard_sim.resources import localized_text


class SaveOption(NamedTuple):
    path: Path
    title: str
    detail: str
    readable: bool
    revision: bytes | None

    def restore(self, developer):
        game, checkpoints, revision = Game.read_save_revision(self.path)
        if game.developer_mode != developer:
            raise ValueError(localized_text('saves.wrong_mode'))
        if revision != self.revision:
            raise ValueError(localized_text('saves.selection_changed'))
        return game, checkpoints


def _detail(game):
    if game.developer_mode:
        return localized_text('saves.dev_meta').format(day=game.day, projects=len(game.jobs))
    if game.session_finished:
        mode = 'result_won' if game.timed_session['state'] == 'won' else 'result_lost'
    else:
        mode = 'timed' if game.timed_session else 'free'
    return localized_text('saves.meta').format(
        day=game.day, mode=localized_text('mode.' + mode), cash=format_euros(game.cash, 2), projects=len(game.jobs)
    )


def save_options(paths, manual, developer):
    options = []
    auto = 0
    for path in paths:
        if path == manual:
            title = localized_text('saves.manual')
        else:
            auto += 1
            title = localized_text('saves.automatic').format(number=auto)
        try:
            game, _, revision = Game.read_save_revision(path)
        except (OSError, ValueError):
            detail, revision = localized_text('saves.unreadable'), None
        else:
            if game.developer_mode == developer:
                detail = _detail(game)
            else:
                detail, revision = localized_text('saves.wrong_mode'), None
        options.append(SaveOption(path, title, detail, revision is not None, revision))
    return tuple(options)
