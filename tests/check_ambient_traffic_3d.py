"""Check road lanes, passing vessels and clock-controlled navigation lights."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from panda3d.core import Point2, loadPrcFileData

from verify import TESTS, load_game


def check(module, app):
    game = module.Game.load(TESTS / 'saves' / 'drydock.json')
    app._install_session(game, (), '')
    harbor = app.harbor_scene
    traffic = harbor.road_traffic
    marine = harbor.navigation_lights
    fleet = app.vessel_scene.harbor_traffic_scene
    assert {car['kind'] for car, _, _ in traffic.vehicles} == {'car', 'van', 'box_truck', 'semi'}
    assert len(fleet.traffic_routes) == 5
    assert fleet.traffic_routes[3]['offscreen_delay'] > 0.0
    assert fleet.traffic_routes[-1]['offscreen_delay'] > 0.0

    app._set_harbor_clock(12.0)
    harbor.update(0.0, 0.0, game)
    before = [car['node'].getX() for car, _, _ in traffic.vehicles]
    assert all(car['lamps'].isHidden() and car['pool'].isHidden() for car, _, _ in traffic.vehicles)
    assert all(tower['lens'].isHidden() and tower['beam'].isHidden() for tower in marine.towers)
    assert all(tower['water'].isHidden() for tower in marine.towers)
    assert all(lens.isHidden() for lens, _, _ in marine.buoys)

    app._set_harbor_clock(23.0)
    harbor.update(0.0, 0.0, game)
    assert traffic.lamp_gain > 0.9 and marine.gain > 0.9
    assert any(not tower['beam'].isHidden() for tower in marine.towers)
    assert sum(not tower['water'].isHidden() for tower in marine.towers) == 1
    active_tower = next(tower for tower in marine.towers if not tower['water'].isHidden())
    assert active_tower['shore_active'] and not active_tower['lens'].isHidden()
    assert active_tower['receivers'], 'The lighthouse has no shore geometry to illuminate'
    assert abs(active_tower['water'].getZ() - harbor.tide_offset) < 1e-5
    origin = active_tower['pivot'].getPos(harbor.scene_root_node)
    reflection = active_tower['water'].getPos(harbor.scene_root_node)
    assert abs(origin.x - reflection.x) < 1e-5 and abs(origin.y - reflection.y) < 1e-5
    assert (
        abs(active_tower['pivot'].getH(harbor.scene_root_node) - active_tower['water'].getH(harbor.scene_root_node))
        < 1e-5
    )
    # The dry-dock yard keeps one entrance gate, at the outer arm; the berth pair is gone.
    gate = [(lens, flash, phase) for lens, flash, phase in marine.buoys if not lens.getParent().isHidden()]
    assert len(gate) == 2, 'The dry-dock yard needs exactly one pair of entrance lights'
    assert {lens.getParent().getY(harbor.scene_root_node) for lens, _, _ in gate} == {harbor.DRY_DOCK_ENTRANCE_Y}
    for lens, flash, phase in gate:
        assert lens.isHidden() == ((phase % marine.BUOY_PERIOD) >= marine.BUOY_FLASH) == flash.isHidden()
    for (car, direction, _), x in zip(traffic.vehicles, before):
        assert car['node'].getX() == x
        assert abs(car['node'].getY() - harbor.PUBLIC_ROAD_Y - direction * 1.34) < 1e-4
        assert not car['lamps'].isHidden() and not car['pool'].isHidden()

    harbor.update(1.0, 1.0, game)
    assert not active_tower['lens'].isHidden(), 'The lens went dark while its beam was visible'
    # Each gate light flashes for 0.62 s in every 3.8 s, with its glare and reflection.
    for lens, flash, phase in gate:
        on = (-phase) % marine.BUOY_PERIOD + 0.05
        marine.update(on, harbor.shift_scene.sun, game.lighthouse_style)
        assert not lens.isHidden() and not flash.isHidden(), 'A gate light did not flash at night'
        assert flash.getColorScale()[3] > 0.9
        marine.update(on + 1.0, harbor.shift_scene.sun, game.lighthouse_style)
        assert lens.isHidden() and flash.isHidden(), 'A gate light did not blink off'
    assert any(abs(car['node'].getX() - x) > 7.0 for (car, _, _), x in zip(traffic.vehicles, before))
    harbor.update(6.1, 0.0, game)
    assert any(not tower['lens'].isHidden() for tower in marine.towers)
    fleet.update(8.0, 8.0, harbor.marine_surface)
    assert not fleet.traffic_routes[-1]['offscreen_delay']
    assert fleet.traffic_routes[-1]['vessel_type'] == 'coastal_freighter'
    assert not fleet.running_lamps['coastal_freighter'].isHidden()
    app._set_harbor_clock(12.0)
    harbor.update(8.0, 0.0, game)
    fleet.update(8.0, 0.0, harbor.marine_surface)
    assert fleet.running_lamps['coastal_freighter'].isHidden()
    assert all(tower['water'].isHidden() for tower in marine.towers)
    assert not any(tower['shore_active'] for tower in marine.towers)
    distance = fleet.traffic_routes[-1]['route_distance']
    fleet.update(9.0, 1.0, harbor.marine_surface)
    assert fleet.traffic_routes[-1]['route_distance'] > distance, 'Transit traffic stopped during daylight'
    assert game.to_dict() == module.Game.load(TESTS / 'saves' / 'drydock.json').to_dict()

    # The original breakwater must receive the same rotating light before the dry dock exists.
    starter = module.Game(90)
    app._install_session(starter, (), '')
    app._set_harbor_clock(23.0)
    app.harbor_scene.update(3.1, 0.0, starter)
    towers = app.harbor_scene.navigation_lights.towers
    inner = next(tower for tower in towers if tower['source'] == app.harbor_scene.inner_breakwater)
    assert inner['shore_active'] and not inner['lens'].isHidden()
    assert all(tower['water'].isHidden() for tower in towers if tower is not inner)

    from yard_sim.scene.air_traffic import FLYBYS, PERIOD

    aircraft = harbor.air_traffic.aircraft
    app.place_camera(0.0, snap_panel_offset=True)
    prop, airliner, freighter = FLYBYS
    assert prop.center[2] == 34.0 and prop.center[2] + 23.0 <= airliner.center[2] < freighter.center[2]
    with patch.object(starter, 'weather', 'clear'):
        for cycle, hour in enumerate((12.0, 23.0)):
            app._set_harbor_clock(hour)
            for index, flight in enumerate(FLYBYS):
                middle = cycle * PERIOD + flight.midpoint
                harbor.update(middle, 0.0, starter)
                node, _, lamps = aircraft[index]
                assert [n for n, _, _ in aircraft if not n.isHidden()] == [node]
                assert lamps.isHidden() == (hour == 12.0) and node.getZ() == flight.center[2]
                if flight is not prop:
                    camera_point = app.camera.getRelativePoint(node, (0.0, 0.0, 0.0))
                    frame = Point2()
                    assert app.port_lens.project(camera_point, frame)
                    assert 0.4 < frame.y < 0.85, 'Large aircraft must clear the yard and the top bar'
                    assert app.port_lens.getNear() < camera_point.y < app.port_lens.getFar()
                previous = node.getPos()
                harbor.update(middle + 1.0, 1.0, starter)
                assert node.getPos() != previous and node.getZ() == previous.z
                harbor.update(middle + flight.seconds / 2 + 1.0, 0.0, starter)
                assert all(n.isHidden() for n, _, _ in aircraft)
    with patch.object(starter, 'weather', 'storm'):
        harbor.update(2 * PERIOD + FLYBYS[0].midpoint, 0.0, starter)
        assert all(n.isHidden() for n, _, _ in aircraft), 'Propeller flight launched in a storm'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src/mondego.py')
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
            check(module, app)
        finally:
            app.destroy()
    print('PASS road and sea traffic, aircraft flybys, weather holds and night signals')
