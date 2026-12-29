"""Exercise the outdoor crowd, keeping simulation and animation clocks separate."""

import argparse
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from check_worker_gestures_3d import open_scene, update_scene
from verify import TESTS, load_game


def visible_crowd(app):
    return {
        person.n: (person.x, person.y)
        for person, _, _ in app.yard_staff.environmental_protesters
        if not person.object_node.isHidden()
    }


def set_fixture_pollution(game, pollution):
    game.pollution = pollution
    game.zones = dict.fromkeys(game.zones, pollution)


def watch(app, seconds):
    previous = visible_crowd(app)
    counts = []
    for _ in range(round(30 * seconds)):
        update_scene(app, 1 / 30)
        current = visible_crowd(app)
        for key in previous.keys() & current.keys():
            assert math.dist(current[key], previous[key]) < 0.16, 'Resident skipped part of the sidewalk'
        for key in previous.keys() - current.keys():
            assert previous[key][0] < 16.8, 'Resident vanished inside the protest'
        for key in current.keys() - previous.keys():
            assert current[key][0] < 16.8, 'Resident appeared inside the protest'
        sites = tuple(current.values())
        for index, (x, y) in enumerate(sites):
            assert 16.4 <= x <= 26.4 and 48.85 <= y <= 51.19, 'Resident left the public sidewalk'
            assert all(math.dist((x, y), other) >= 0.70 for other in sites[index + 1 :]), 'Residents crossed paths'
        counts.append(len(current))
        previous = current
    return counts


def check(module):
    game = module.Game.new_free_game(seed=42)
    set_fixture_pollution(game, 55.0)
    assert game.protest_active
    app = open_scene(module, game)
    campaign = game.to_dict()
    gathering = watch(app, 11.0)
    assert min(gathering) <= 2 and gathering[-1] == 10
    attendance = watch(app, 110.0)
    assert min(attendance) >= 6 and len(set(attendance)) >= 4, 'Protest did not keep a core while the crowd varied'
    smaller_groups = [count <= 7 for count in attendance]
    assert sum(now and not before for before, now in zip(smaller_groups, smaller_groups[1:])) >= 2
    assert game.to_dict() == campaign, 'Visual turnout altered the simulation'

    # Improve briefly and then relapse while some people are still walking away.
    set_fixture_pollution(game, 35.0)
    leaving = watch(app, 5.0)
    assert 0 < leaving[-1] < leaving[0]
    people_before_rebound = visible_crowd(app)
    set_fixture_pollution(game, 55.0)
    returning = watch(app, 10.2)
    assert returning[-1] == 10 and people_before_rebound.keys() <= visible_crowd(app).keys()

    with TemporaryDirectory(prefix='mondego-protest-') as directory:
        path = Path(directory) / 'protest.json'
        game.save(path)
        app.game = module.Game.load(path)
        assert app.game.protest_active
        update_scene(app, 1 / 30)
        assert max(x for x, _ in visible_crowd(app).values()) < 16.8
        assert watch(app, 11.0)[-1] == 10
    set_fixture_pollution(app.game, 35.0)
    clearing = watch(app, 8.0)
    assert clearing[0] == 10 and clearing[-1] == 0
    assert not any(watch(app, 2.0))
    print('PASS repeating outdoor attendance, gradual dispersal, rebound and restored active protest')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
