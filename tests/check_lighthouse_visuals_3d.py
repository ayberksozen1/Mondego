"""Exercise cosmetic lighthouse choices, offshore variety, and moving tides."""

import argparse
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from panda3d.core import loadPrcFileData

from verify import TESTS, load_game


def check(module, app, folder):
    game = module.Game.load(TESTS / 'saves' / 'drydock.json')
    app._install_session(game, (), '')
    harbor = app.harbor_scene
    lights = harbor.navigation_lights
    assert game.lighthouse_style == 0
    assert len(lights.towers) == 2
    initial = game.to_dict()
    for level in range(4):
        assert game.set_lighthouse_style(level)[0]
        harbor.update(3.1, 0.0, game)
        observed = [
            [not finish.isHidden() for finish in tower['finishes']]
            for tower in lights.towers
            if not tower['source'].isHidden()
        ]
        assert all(row == [step <= level for step in (1, 2, 3)] for row in observed), (level, observed)
    assert game.to_dict() == {**initial, 'lighthouse_style': 3}
    assert not game.set_lighthouse_style(4)[0]
    assert not game.set_lighthouse_style(1.0)[0]
    save = folder / 'lighthouse.json'
    game.save(save)
    restored = module.Game.load(save)
    assert restored.lighthouse_style == 3

    # The finish buttons run through the HUD's action handler, which shows the result message.
    # (A plain True from the game once crashed the click.)
    hud = app.hud
    hud.open('facilities', hud.yard_menu.LIGHTHOUSE_SECTION)

    def finish_button(level):
        for widget in hud.widgets:
            command = widget['command']
            callback = command.args[0] if isinstance(command, partial) and command.args else command
            if isinstance(callback, partial) and callback.args[:2] == (game.set_lighthouse_style, level):
                return widget
        raise AssertionError(f'no button for finish {level}')

    for level in (1, 0, 3):
        finish_button(level)['command'](*finish_button(level)['extraArgs'])
        assert game.lighthouse_style == level and not hud.modal, (level, game.lighthouse_style)

    app._set_harbor_clock(23.0)
    harbor.update(3.1, 0.0, game)
    inner = next(tower for tower in lights.towers if tower['source'] == harbor.inner_breakwater)
    assert harbor.lighthouse_quay in inner['receivers']
    assert all(
        not finish.isHidden()
        for tower in lights.towers
        if not tower['source'].isHidden()
        for finish in tower['finishes']
    )

    # The water is actual scene geometry and its dependent effects move together.
    levels = []
    for hour in (12.0, 18.0):
        app._set_harbor_clock(hour)
        harbor.update(3.1, 0.0, game)
        app.vessel_scene.update(3.1, 0.0, game)
        levels.append(harbor.waterline_frame.getZ())
        expected = (game.tide_status(hour=hour)['height'] - 2.0) * harbor.TIDE_SCENE_SCALE
        assert abs(levels[-1] - expected) < 1.0e-5
        assert abs(app.vessel_scene.scene_root_node.getZ() - expected) < 1.0e-5
        assert abs(inner['water'].getZ() - expected) < 1.0e-5
    assert levels[1] - levels[0] > 0.6, levels

    traffic = app.vessel_scene.harbor_traffic_scene
    observed = [set() for _ in (3, 4)]
    for hour in (12.0, 23.0):
        app._set_harbor_clock(hour)
        harbor.update(3.1, 0.0, game)
        for step in range(50):
            traffic.update(step * 4.0, 4.0, harbor.marine_surface)
            for seen, index in zip(observed, (3, 4)):
                route = traffic.traffic_routes[index]
                if not route['offscreen_delay']:
                    seen.add(route['vessel_type'])
        for index in (3, 4):
            route = traffic.traffic_routes[index]
            assert route['vessel_cycle_types'] == route['night_cycle_types' if hour == 23.0 else 'day_cycle_types']
    assert all(len(seen) >= 3 for seen in observed), observed


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    loadPrcFileData(
        '',
        'load-display p3headlessgl\nwindow-type offscreen\nwin-size 960 600\n'
        'notify-level error\naudio-library-name null',
    )
    module = load_game(args.game.resolve())
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = module.ShipyardApp()
        try:
            check(module, app, Path(home))
        finally:
            app.destroy()
    print('PASS lighthouse finishes, shore light, ship variety and tide')
