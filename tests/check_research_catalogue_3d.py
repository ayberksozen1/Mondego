"""Replay an interrupted research project and verify its catalogue captions."""

import argparse
from pathlib import Path
from unittest.mock import Mock

from verify import TESTS, load_game


def check(module):
    yard = module.Game.new_free_game(seed=5)
    assert yard.build_support('research')[0]
    while not yard.research_level:
        assert yard.advance_day()[0]
    assert yard.hire_research_engineer()[0]
    key = 'energy_management'
    assert yard.start_research(key)[0]
    for _ in range(2):
        assert yard.advance_day()[0]
    assert yard.assign_research_engineers(0)[0]
    yard = module.Game.from_dict(yard.to_dict())
    hud = Mock(game=yard)
    menu = module.YardMenus(hud)

    def caption():
        hud.reset_mock()
        state = yard.research_status()
        topic = yard.technology_status(key)
        menu.research_catalogue_row(0, state, topic)
        return next(call.args[3] for call in hud.fit_label.call_args_list if call.args[3].startswith(cost))

    cost = menu.format_euros(yard.technology_status(key)['cost'])
    assert yard.research_status()['active']['ready_day'] is None
    assert caption() == cost, 'Paused research advertises a completion time without engineers'
    assert yard.advance_day()[0] and yard.research_status()['active']['work_done'] == 200
    assert yard.assign_research_engineers(1)[0]
    assert caption() == f'{cost} · 4 d'
    finish = yard.research_status()['active']['ready_day']
    while yard.day < finish:
        assert yard.advance_day()[0]
    assert yard.technology_status(key)['completed_day'] == finish


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
    print('PASS R&D catalogue after a staffing pause, save/load, reassignment and completion')
