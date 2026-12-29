"""Verify large delivery framing through the live handover menu."""

import argparse
import sys
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from panda3d.core import Point2, Point3, loadPrcFileData

from verify import TESTS, load_game


def _tick(app, dt):
    app.elapsed += dt
    app.harbor_scene.update(app.elapsed, dt, app.game)
    app.vessel_scene.update(app.elapsed, dt, app.game)
    app.place_camera(dt)


def _pose(app):
    return app.target_point, app.heading_angle, app.vertical_elevation, app.view_span


def _start(app, game, job_id):
    app._install_session(game, (), '')
    app.hud.open('production', 0, current_project=job_id)
    app.place_camera(0.0, snap_panel_offset=True)
    return _pose(app)


def _in_view(app, node):
    low, high = node.getTightBounds(node)
    panel_edge = 2.0 * app.hud.panel_x / app.hud.w - 1.0
    for corner in product(*zip(low, high)):
        point = Point2()
        camera_point = app.cam.getRelativePoint(node, Point3(*corner))
        assert app.port_lens.project(camera_point, point)
        assert -0.98 < point.x < panel_edge - 0.018, (node.getName(), point, panel_edge)
        assert -0.80 < point.y < 0.82, (node.getName(), point)


def check(module, app):
    game = module.Game.load(TESTS / 'saves' / 'handover.json')
    job_id = 263
    previous = _start(app, game, job_id)
    app.hud.yard_menu.hand_over_vessel(job_id)
    assert app.hud.tab == 'journal' and app.hud.yard_menu.summary_delivery_id == job_id
    app.place_camera(0.0)
    assert _pose(app) == previous, 'Camera left before the outgoing hull appeared'
    saved = game.to_dict()
    frames = 0
    for _ in range(120):
        _tick(app, 0.2)
        if not app.vessel_scene.recent_launches:
            break
        (record,) = app.vessel_scene.recent_launches
        for node in (record['object_node'], record['tug']):
            _in_view(app, node)
        frames += 1
    assert frames >= 100
    for _ in range(5):
        _tick(app, 0.2)
    assert app._delivery_departure_view is None
    assert _pose(app) == previous and game.to_dict() == saved

    game = module.Game.load(TESTS / 'saves' / 'refit_relaunch.json')
    assert game.deliver_job(371)[0]
    clear = {'weather_factor': module.WEATHER_FACTORS['clear']}
    assert game.advance_day(clear)[0] and game.paid_survey(380)[0] and game.advance_day(clear)[0]
    job_id = 380
    assert not game.handover_blocker(game._job(job_id))
    previous = _start(app, game, job_id)
    fleet = app.vessel_scene
    # A previous refit transfer keeps the delivered 42m yacht queued.
    fleet.refit_transfers._start(
        dict(kind='refit_arrival', job_id=6001, resource='dive_boat_7', location='dock', bay=0), game
    )
    app.hud.yard_menu.hand_over_vessel(job_id)
    for _ in range(5):
        _tick(app, 0.2)
        assert _pose(app) == previous and fleet.refit_transfers.motion_for(job_id) is None
    refit = None
    for _ in range(70):
        _tick(app, 0.2)
        refit = fleet.refit_transfers.motion_for(job_id)
        if refit:
            break
    assert refit and refit['event']['kind'] == 'refit_departure'
    _in_view(app, refit['ship'])
    _in_view(app, refit['tug'])
    # Dragging the harbor immediately yields control to the player.
    with patch.object(app, 'mouse_xy', return_value=(115.0, 215.0)):
        app.start_drag()
    assert app.drag is not None and app._delivery_departure_view is None
    previous = _pose(app)
    _tick(app, 0.2)
    assert _pose(app) == previous

    game = module.Game.load(TESTS / 'saves' / 'handover.json')
    game.timed_session = dict(
        objective='flagship', deadline=game.day + 1, target=None, state='playing', finished_day=None, reason=None
    )
    _start(app, game, 263)
    app.hud.yard_menu.hand_over_vessel(263)
    assert app.hud.modal == 'mode-result' and game.session_finished
    assert app._delivery_departure_view is None


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    parser.add_argument('--size', type=int, nargs=2, default=(1600, 900))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    if sys.platform.startswith('linux'):
        loadPrcFileData('delivery camera', 'load-display p3headlessgl')
    width, height = args.size
    loadPrcFileData(
        'delivery camera',
        f'window-type offscreen\nwin-size {width} {height}\nnotify-level error\naudio-library-name null',
    )
    game_module = load_game(args.game.resolve())
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        native_app = game_module.ShipyardApp()
        try:
            check(game_module, native_app)
        finally:
            native_app.destroy()
    print('PASS delivery summary camera, active refit, manual camera and timed outcome')
