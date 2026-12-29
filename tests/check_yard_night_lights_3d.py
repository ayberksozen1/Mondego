"""Play a full dusk/dawn cycle and inspect the road, pier decks and tide-lit water."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from direct.showbase.MessengerGlobal import messenger
from panda3d.core import ClockObject, loadPrcFileData

from verify import TESTS, load_game


def check_clearance(app):
    harbor = app.harbor_scene
    lights = harbor.shift_scene
    streets, access = lights._street_layout()
    assert len(streets) == len(lights.street_emitters) == 15 and len(access) == 2
    physical = [(bounds[0], bounds[1]) for _, _, bounds in app.structure_volumes]
    for x, y, _ in harbor.CONTAINER_SITES:
        physical.append(((x - 2.75, x + 2.75), (y - 1.25, y + 1.25)))
    for group in (*harbor.green_facility_pad_nodes.values(), harbor.waste_station_scene, harbor.security_booth):
        lo, hi = group.getTightBounds(harbor.scene_root_node)
        physical.append(((lo.x, hi.x), (lo.y, hi.y)))
    for index, (x, y, z, dx, dy, *_) in enumerate(streets):
        hx, hy, hz = lights.street_emitters[index]
        assert abs(hx - x - 1.06 * dx) < 1e-5 and abs(hy - y - 1.06 * dy) < 1e-5 and abs(hz - z - 4.22) < 1e-5
        for (x0, x1), (y0, y1) in physical:
            # Check the whole pole, arm and lens from above, even for inactive buildings.
            assert (
                max(x + 0.17, hx + 0.41) < x0
                or min(x - 0.17, hx - 0.41) > x1
                or max(y + 0.17, hy + 0.41) < y0
                or min(y - 0.17, hy - 0.41) > y1
            ), (x, y, x0, y0)
    for x, y in access:
        assert all(x + 0.42 < x0 or x - 0.42 > x1 or y + 0.42 < y0 or y - 0.42 > y1 for (x0, x1), (y0, y1) in physical)
    # Reserve the original first site for a hypothetical new wing. The whole
    # installation still fits, with the displaced pole on the same curb.
    x, y = streets[0][:2]
    with patch.object(
        lights, '_permanent_plots', return_value=lights._permanent_plots() + [(x - 1, x + 1, y - 1, y + 2)]
    ):
        moved, _ = lights._street_layout()
    assert len(moved) == len(streets) and moved[0][1] == y and abs(moved[0][0] - x) > 1.4


def check(app, module):
    check_clearance(app)
    harbor = app.harbor_scene
    street = harbor.shift_scene
    game = module.Game.new_free_game(seed=42)
    app._install_session(game, (), '')
    app.clock.setMode(ClockObject.MNonRealTime)
    app.clock.setDt(0.5)
    app.taskMgr.step()
    messenger.send('4')
    assert app.speed == 4 and not app.auto
    assert not game.jobs  # Path and pier lights must work while the yard is idle.

    def sample():
        lit = not street.street_pools.isHidden()
        assert lit == (not street.street_lenses.isHidden())
        visible = [(group, water) for group, water in harbor.pier_lighting.groups if not group.isHidden()]
        assert len(visible) == ((app.game.bays + int(app.game.dry_dock_ready)) if lit else 0)
        if not lit:
            return 0.0, 0.0
        gain = street.street_pools.getColorScale().w
        assert gain > 0.0
        for group, water in visible:
            assert not group.find('**/Walkway pools').isHidden()
            assert not group.find('**/Walkway lamp lenses').isHidden()
            assert not water.isHidden()
            assert abs(water.getZ(harbor.scene_root_node) - harbor.tide_offset) < 0.001
            assert abs(group.getColorScale().w - gain) < 0.002
        return gain, visible[0][1].getColorScale().w

    def play_to(hour):
        # A half-second of active manual play at 4x is half a game hour.
        remaining_minutes = hour * 60 - app.harbor_clock_minute()
        assert remaining_minutes >= 0 and remaining_minutes % 30 == 0
        for _ in range(remaining_minutes // 30):
            app.taskMgr.step()
        assert app.harbor_clock_minute() == hour * 60
        return sample()

    assert play_to(12)[0] == 0.0
    evening = [play_to(hour)[0] for hour in (16, 17, 18, 19)]
    assert 0.0 == evening[0] < evening[1] < evening[2] < evening[3]
    # Low water falls at 21:12 on day one and high water at 03:24 on day two.
    assert play_to(22)[0] == 1.0
    low_height = game.tide_status(hour=22)['height']
    low_light = sample()[1]
    assert play_to(23)[0] == 1.0
    app.taskMgr.step()
    app.taskMgr.step()
    assert app.harbor_clock_minute() == 1439
    messenger.send('n')
    assert game.day == 2 and app.harbor_clock_minute() == 0
    high_gain, high_light = play_to(3)
    assert high_gain == 1.0 and high_light < low_light
    assert game.tide_status(hour=3)['height'] > low_height + 2.0
    dawn = [play_to(hour)[0] for hour in (5, 6, 7, 8)]
    assert dawn[0] > dawn[1] > dawn[2] > dawn[3] == 0.0

    # Replacing a campaign at night must attach the correct upgrade and unlock
    # lights without leaving ghost lamps on the old pier configuration.
    for game in (module.Game.load(TESTS / 'saves/refit_relaunch.json'), module.Game.new_free_game(seed=73)):
        app._install_session(game, (), '')
        app._set_harbor_clock(22.0)
        app.taskMgr.step()
        assert sample()[0] == 1.0
        active_level = game.yard_capacity_levels['dock']
        for bay in range(game.bays):
            variant = harbor.pontoon_level_models[bay][active_level]
            group = variant.find('**/Pier night lights')
            assert not group.isEmpty() and not group.isHidden()
        deep = harbor.drydock_scene.find('**/Pier night lights')
        assert not deep.isEmpty() and deep.isHidden() != game.dry_dock_ready


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if sys.platform.startswith('linux'):
        loadPrcFileData('night playtest', 'load-display p3headlessgl')
    loadPrcFileData(
        'night playtest', 'window-type offscreen\nwin-size 960 600\nnotify-level error\naudio-library-name null'
    )
    game_module = load_game(args.game.resolve())
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = game_module.ShipyardApp()
        try:
            check(app, game_module)
        finally:
            app.destroy()
    print('PASS clock-driven night and dawn lighting, tidal attenuation, idle piers, upgraded and locked berths')
