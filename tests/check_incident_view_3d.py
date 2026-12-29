"""Verify the live fire camera, the player's camera override and the incident panel."""

import argparse
import math
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from panda3d.core import ClockObject, loadPrcFileData

from signing import module_without_design, sign_and_place
from verify import TESTS, load_game


def fire_eve(module, station):
    seed, fire_day = ((92, 5), (43, 9), (61, 11))[station]
    game = module.Game.new_free_game(seed=seed)
    for _ in range(station):
        assert game.build_support('fire_station')[0]
        ready = game.support_buildings['fire_station']['ready_day']
        while game.day < ready:
            assert game.advance_day()[0]
    project = next(offer['id'] for offer in game.offers if offer['type'] == 'service')
    assert sign_and_place(game, project)[0] and game.assign_engineer(project)[0]
    assert game.assign_workers(project, 3)[0]
    assert game.set_shift('intensive')[0] and game.set_policy('safety', 'reduced')[0]
    while game.day < fire_day - 1:
        assert game.advance_day()[0]
    return game


def frame(app):
    app.clock.tick()
    app.frame(SimpleNamespace(cont=None))


def check(module, app):
    game = fire_eve(module, 0)
    app._install_session(game, (), '')
    app.hud.open('', automatic_load=True)
    assert app.next_day() and game.fire_days_remaining()
    response = app.harbor_scene.fire_response
    assert app._fire_focus and not app.hud.tab
    assert math.dist(app.target_point[:2], response.dispatch_origin()) < 0.1

    def button_visible(label):
        return any(node.node().getText() == label for node in app.hud.layer.findAllMatches('**/+TextNode'))

    app.general_view()
    overview = app.target_point
    frame(app)
    assert not app._fire_focus and app.target_point == overview
    app.watch_fire()
    saved = game.to_dict()
    for _ in range(600):
        frame(app)
        if response.phase == 'suppress':
            break
    assert response.phase == 'suppress' and app._fire_focus
    assert math.dist(app.target_point[:2], response.PARKING[0]) < 15.0
    app.hud.open('impact', 4)
    assert button_visible('Watch fire response')
    for _ in range(900):
        frame(app)
        if response.age is None:
            break
    assert not app._fire_focus and response.age is None
    assert not button_visible('Watch fire response') and button_visible('See workshop')
    assert game.to_dict() == saved

    assert game.repair_fire()[0]
    for _ in range(round(20 * response.RECOVERY_SECONDS) + 2):
        frame(app)
    assert response.phase == 'idle' and not button_visible('See workshop')


def check_return(module, app):
    game = fire_eve(module, 2)
    app._install_session(game, (), '')
    app.hud.open('', automatic_load=True)
    assert app.next_day() and game.fire_days_remaining()
    app.watch_fire()
    response = app.harbor_scene.fire_response
    garage = response.dispatch_origin()
    assert math.dist(app.target_point[:2], garage) < 0.1 and app.vertical_elevation <= 25.0
    saw_hoses = False
    for _ in range(1600):
        frame(app)
        if response.phase == 'suppress':
            saw_hoses = True
        if response.age is None:
            break
    assert saw_hoses and response.age is None and not app._fire_focus
    assert math.dist(app.target_point[:2], garage) < 0.5 and app.vertical_elevation <= 25.0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    if sys.platform.startswith('linux'):
        loadPrcFileData('', 'load-display p3headlessgl')
    loadPrcFileData('', 'window-type offscreen\nwin-size 960 600\nnotify-level error\naudio-library-name null')
    # This scene is staged on fixed days from signing, so its hulls start on their berths at once.
    module = module_without_design(load_game(args.game.resolve()))
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        clock = ClockObject.getGlobalClock()
        clock.setMode(ClockObject.MNonRealTime)
        clock.setDt(1 / 20)
        app = module.ShipyardApp()
        try:
            check(module, app)
            check_return(module, app)
        finally:
            app.destroy()
    print('PASS fire dispatch camera, manual overview and live workshop controls')
