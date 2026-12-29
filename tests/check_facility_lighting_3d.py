"""Play facility construction at night and verify that light reaches rendered surfaces."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from panda3d.core import ClockObject, LightAttrib, PointLight, Spotlight, loadPrcFileData

from verify import TESTS, load_game


def local_lights(node):
    lights = node.getNetState().getAttrib(LightAttrib)
    if not lights:
        return []
    return [light for light in lights.getOnLights() if isinstance(light.node(), (PointLight, Spotlight))]


def pixels(app):
    app.graphicsEngine.renderFrame()
    app.graphicsEngine.renderFrame()
    return bytes(app.win.getScreenshot().getRamImageAs('RGB'))


def brighter_pixels(on, off):
    return sum(a > b + 4 for a, b in zip(on[1::3], off[1::3]))


def rendered_receiver(app, receiver, target):
    """Switch off just the incident lamps on the receiver, keeping the lenses visible."""
    assert not receiver.isEmpty() and not receiver.isHidden()
    lights = local_lights(receiver)
    assert lights, f'No local lighting reaches {receiver}'
    app.target_point = target
    app._set_camera_view(10.0, 50.0, 26.0)
    app.place_camera(0.0, snap_panel_offset=True)
    state = receiver.getState()
    illuminated = pixels(app)
    try:
        for light in lights:
            receiver.setLightOff(light, 100)
        unlit = pixels(app)
    finally:
        receiver.setState(state)
    # A lit lens or a painted patch on a neighbouring mesh cannot change this comparison.
    changed = brighter_pixels(illuminated, unlit)
    assert changed >= 12, f'{receiver} did not visibly receive light ({changed} pixels)'
    return changed


def check(app, module):
    game = module.Game.new_free_game(seed=42)
    app._install_session(game, (), '')
    app.clock.setMode(ClockObject.MNonRealTime)
    app.clock.setDt(1 / 60)
    app.pixel2d.hide()
    app.aspect2d.hide()
    harbor = app.harbor_scene

    def hour(h):
        app._set_harbor_clock(h)
        app.taskMgr.step()

    def support(key, level):
        return harbor.support_level_nodes[key, level]

    def glass(key, level):
        light = support(key, level).find('**/Exterior lamp glass')
        assert not light.isEmpty(), (key, level)
        return light

    hour(22.0)
    car = support('parking', 1).find('**/Standard parking space')
    parking = support('parking', 1).find('**/Support facility')
    spot = (*harbor.SUPPORT_BUILDING_SITES['parking'], harbor.SHORE_GROUND_HEIGHT + 0.3)
    print(
        'Parking and parked car lit pixels:', rendered_receiver(app, parking, spot), rendered_receiver(app, car, spot)
    )
    parking_glass = harbor.parking_site.find('**/Exterior lamp glass')
    assert not parking_glass.isEmpty() and not parking_glass.isHidden()
    assert not support('parking', 1).isHidden() and support('parking', 2).isHidden()
    assert glass('cafe', 1).isHidden()
    assert game.build_support('cafe')[0] and game.build_support('parking')[0]
    cafe_ready = game.support_buildings['cafe']['ready_day']
    parking_ready = game.support_buildings['parking']['ready_day']
    while game.day < max(cafe_ready, parking_ready):
        previous_day = game.day
        app.next_day()
        assert game.day == previous_day + 1, (game.day, app.hud.modal)
        hour(22.0)
        assert glass('cafe', 1).isHidden() == (game.day < cafe_ready)
        assert support('parking', 2).isHidden() == (game.day < parking_ready)
        assert support('parking', 1).isHidden() == (game.day >= parking_ready)

    cafe = support('cafe', 1).find('**/Support facility')
    spot = (*harbor.SUPPORT_BUILDING_SITES['cafe'], harbor.SHORE_GROUND_HEIGHT + 0.9)
    print('Completed cafe lit pixels:', rendered_receiver(app, cafe, spot))
    hour(12.0)
    assert glass('cafe', 1).isHidden() and parking_glass.isHidden()
    assert not local_lights(cafe)
    # A yard without a car park cannot show poles on the empty plot.
    bare = module.Game(90)
    bare.support_buildings['parking']['level'] = 0
    app._install_session(bare, (), '')
    hour(22.0)
    assert harbor.parking_site.isHidden() and parking_glass.isHidden()
    expanded = module.Game.load(TESTS / 'saves/handover.json')
    app._install_session(expanded, (), '')
    hour(22.0)
    # An unlocked berth must use its own fittings. Loading the first campaign must clear them.
    dock = harbor.drydock_scene.find('**/Dry dock work lights')
    assert not dock.isEmpty() and not dock.isHidden()
    walls = dock.find('**/Basin wall wash')
    floor = dock.find('**/Basin floor wash')
    assert not walls.isEmpty() and not floor.isEmpty()
    app.target_point = (harbor.DRY_DOCK_X, -7.5, 0.0)
    app._set_camera_view(20.0, 60.0, 35.0)
    app.place_camera(0.0, snap_panel_offset=True)

    def wash_pixels(surface):
        on = pixels(app)
        surface.hide()
        try:
            return brighter_pixels(on, pixels(app))
        finally:
            surface.show()

    basin = harbor.drydock_basin
    basin.set_state(flooding=0.0)
    dry_floor, dry_walls = wash_pixels(floor), wash_pixels(walls)
    assert min(dry_floor, dry_walls) > 50, (dry_floor, dry_walls)
    basin.set_state(flooding=1.0)
    submerged_floor = wash_pixels(floor)
    assert submerged_floor == 0, f'Floor lights leaked through flooded dock: {submerged_floor}'
    print('Dry dock lit pixels, floor/walls/flooded floor:', dry_floor, dry_walls, submerged_floor)
    for title in ('Slipway apron lights', 'Quay crane work lights'):
        groups = list(harbor.scene_root_node.findAllMatches('**/' + title))
        assert any(not item.isHidden() for item in groups), title
    rig = harbor.quay_crane_models[1]
    cab = rig['pivot'].find('**/Cab and counterweight')
    print('Crane cab lit pixels:', rendered_receiver(app, cab, rig['pivot'].getPos(app.render)))
    hour(12.0)
    assert dock.isHidden() and not local_lights(cab)
    app._install_session(game, (), '')
    hour(22.0)
    assert dock.isHidden() and not glass('cafe', 1).isHidden() and not parking_glass.isHidden()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if sys.platform.startswith('linux'):
        loadPrcFileData('facility lights', 'load-display p3headlessgl')
    loadPrcFileData(
        'facility lights', 'window-type offscreen\nwin-size 960 600\nnotify-level error\naudio-library-name null'
    )
    game_module = load_game(args.game.resolve())
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = game_module.ShipyardApp()
        try:
            check(app, game_module)
        finally:
            app.destroy()
    print('PASS facility handover, parking and facade receivers, crane, slipways, dry dock, daylight and save switch')
