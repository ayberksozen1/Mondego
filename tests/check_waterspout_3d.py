"""Check weather effects, entrance buoys and the waste tanker on the rendered harbor."""

import argparse
import math
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from panda3d.core import (
    BitMask32,
    CollisionHandlerQueue,
    CollisionNode,
    CollisionRay,
    CollisionTraverser,
    GeomVertexReader,
    Point3,
    Vec3,
    loadPrcFileData,
)

from verify import TESTS, load_game


def check(module, app):
    game = module.Game.new_free_game('easy', seed=1980)
    for _ in range(4):
        assert game.advance_day()[0]
    app._install_session(game, (), '')
    harbor = app.harbor_scene
    effects = harbor.weather_effects
    event = harbor.current_waterspout(game)
    assert event and event['day'] == 5
    original = game.to_dict()
    for time in (0.0, 2.8, 8.0, 14.0):
        harbor.update(time, 0.03, game)
        foam = effects.waterspout_spray
        assert not foam.isHidden()
        # All foam vertices sit just above the local sea plane before GPU swell.
        vertices = GeomVertexReader(foam.node().getGeom(0).getVertexData(), 'vertex')
        while not vertices.isAtEnd():
            height = harbor.waterline_frame.getRelativePoint(foam, vertices.getData3()).z
            assert 0.085 < height < 0.135, (time, height)
        assert abs(effects.waterspout_core.getR(app.render)) + abs(effects.waterspout_core.getP(app.render)) > 1
        assert (effects.foam_waves.shader is not None) == harbor.shader_water_enabled
        if harbor.shader_water_enabled:
            assert effects.foam_waves.surface is harbor.marine_surface
    assert game.to_dict() == original
    assert game.advance_day()[0]
    harbor.update(15.0, 0.03, game)
    assert effects.waterspout.isHidden()


def rendered_water_height(harbor, x, y, t):
    water_z = harbor.waterline_frame.getZ() + harbor.SEA_SURFACE_Z
    if not harbor.shader_water_enabled:
        return water_z
    # The rendered three-metre grid splits each square along its SW–NE diagonal.
    left, bottom = 3 * math.floor(x / 3), 3 * math.floor(y / 3)
    u, v = (x - left) / 3, (y - bottom) / 3
    surface = harbor.marine_surface
    sw = surface.elevation(left, bottom, t)
    ne = surface.elevation(left + 3, bottom + 3, t)
    if u >= v:
        se = surface.elevation(left + 3, bottom, t)
        return water_z + sw * (1 - u) + se * (u - v) + ne * v
    nw = surface.elevation(left, bottom + 3, t)
    return water_z + sw * (1 - v) + nw * (v - u) + ne * u


def check_rock_clearance(harbor, game, moorings):
    rocks = [
        arm.find('**/Rock armor and navigation mark')
        for arm, _ in getattr(harbor, 'harbour_defences', ())
        if not arm.isHidden()
    ]
    rocks.append(harbor.drydock_breakwater if game.dry_dock_ready else harbor.inner_breakwater)
    rays = CollisionNode('Buoy mooring clearance')
    rays.setFromCollideMask(BitMask32.allOn())
    rays.setIntoCollideMask(BitMask32.allOff())
    for x, y in moorings.values():
        for dx, dy in ((0.0, 0.0), (1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)):
            rays.addSolid(CollisionRay(x + dx, y + dy, 12.0, 0.0, 0.0, -1.0))
    probe = harbor.scene_root_node.attachNewNode(rays)
    contacts = CollisionHandlerQueue()
    traversal = CollisionTraverser()
    traversal.addCollider(probe, contacts)
    try:
        for rock in rocks:
            traversal.traverse(rock)
            assert all(hit.getIntoNodePath() != rock for hit in contacts.getEntries()), rock
    finally:
        probe.removeNode()


def check_entrance_buoys(module, app):
    harbor = app.harbor_scene
    starter = module.Game.new_free_game(seed=42)
    western = module.Game.new_free_game(seed=34)
    while western.day < 24:
        if western.day in (8, 16):
            assert western.order_breakwater()[0]
        assert western.advance_day()[0]
    assert western.breakwater_level == 2 and not western.dry_dock_ready
    expanded = module.Game.load(TESTS / 'saves' / 'drydock.json')
    for _ in range(3):
        assert expanded.advance_day()[0]
    assert expanded.advance_day({'weather_factor': module.WEATHER_FACTORS['storm']})[0]
    assert expanded.weather == 'storm' and expanded.dry_dock_ready

    starter_moorings = None
    for game in (starter, western, expanded, starter):
        app._install_session(game, (), '')
        app._set_harbor_clock(12.0)
        harbor.update(0.0, 0.03, game)
        original = game.to_dict()
        marks = [n for n in harbor.navigation_buoys if not n.isHidden()]
        assert len(marks) == 2, 'Each layout has one paired entrance gate'
        lamps = {lens.getParent(): (lens, halo) for lens, halo, _ in harbor.navigation_lights.buoys}
        assert all(n in lamps and lamps[n][0].isHidden() for n in marks)
        moorings = {n: (n.getX(app.render), n.getY(app.render)) for n in marks}
        check_rock_clearance(harbor, game, moorings)
        if game is starter:
            if starter_moorings is not None:
                assert set(moorings.values()) == starter_moorings, 'Previous yard left displaced moorings'
            starter_moorings = set(moorings.values())
        # Check the render, not just side labels: when arriving from open water,
        # the red hull and lens must be on the west and the green pair on the east.
        by_station = {}
        for n in marks:
            x, y = moorings[n]
            by_station.setdefault(round(y, 3), []).append(n)
        for y, station in by_station.items():
            assert len(station) == 2, ('Missing opposite mark at channel cross-section', y)
            west, east = sorted(station, key=lambda n: moorings[n][0])
            left, right = moorings[west][0], moorings[east][0]
            # Every berth departure, and after expansion the deep berth and the
            # dry-dock exchange approach, must cross the gate between the marks.
            lanes = [harbor.bay_position(bay)[0] for bay in range(game.bays)]
            depth = harbor.PONTOON_END_DEPTHS[game.yard_capacity_levels['dock']]
            if game.breakwater_level:
                depth = min(depth, *(arm[-1][1] for arm in harbor.HARBOUR_ARMS[: game.breakwater_level]))
            if west.getName() == 'Navigation buoy':
                assert not game.dry_dock_ready, 'The inner pair would put the deep berth outside its green mark'
            else:
                assert game.dry_dock_ready
                holding, wet = harbor.MEGA_QUAY[0], harbor.DRY_DOCK_X
                lanes += [holding, holding + (wet - holding) * (-130.0 - y) / (-130.0 + 72.0)]
                depth = min(depth, harbor.DEEP_PIER_END_Y)
                assert abs(y - app.vessel_scene._tow_mouth_y()) < 1e-6, (
                    'Departure tugs must let go between the outer marks'
                )
            assert all(left + 6.0 < x < right - 6.0 for x in lanes), (left, right, lanes)
            assert y < depth, 'The approach must be seaward of pontoons, piers and built western arms'
            for node, red in ((west, True), (east, False)):
                for mesh in (node, lamps[node][0]):
                    color = GeomVertexReader(mesh.node().getGeom(0).getVertexData(), 'color').getData3()
                    assert color.x > color.y if red else color.y > color.x, (node, mesh, color)

        # A marker follows the tide and the surface beneath its own mooring.
        # Its lamp and halo blink together after dark, while every anchor stays fixed.
        app._set_harbor_clock(23.0)
        flashes = {n: set() for n in marks}
        for step in range(21):
            t = step * 0.2
            harbor.update(t, 0.03, game)
            for n, (x, y) in moorings.items():
                assert abs(n.getZ(app.render) - rendered_water_height(harbor, x, y, t)) < 0.10
                assert (n.getX(app.render), n.getY(app.render)) == (x, y)
                lens, halo = lamps[n]
                assert lens.isHidden() == halo.isHidden()
                flashes[n].add(not lens.isHidden())
        assert all(seen == {False, True} for seen in flashes.values())
        assert game.to_dict() == original


def check_waste_collection(module, app):
    game = module.Game.load(TESTS / 'saves' / 'storm_engine.json')
    while game.day < 83:
        assert game.advance_day()[0]
    app._install_session(game, (), '')
    assert game.order_waste_tanker(200)[0]
    while game.waste_tanker_order['state'] != 'complete':
        assert game.advance_day({'weather_factor': module.WEATHER_FACTORS['light_rain']})[0]
    assert game.day == 85 and game.waste_tanker_order['collected'] > 0
    before = game.to_dict()
    fleet, harbor = app.vessel_scene, app.harbor_scene
    harbor.update(18.1, 0.0, game)
    fleet.update(18.1, 1.2, game)
    tanker = fleet.waste_tanker
    assert tanker.phase == 'approach' and not tanker.wake.isHidden()
    ship = tanker.ship
    heave = 0.0
    if harbor.shader_water_enabled:
        heave, _, _ = harbor.marine_surface.boat_motion(ship.getX(), ship.getY(), ship.getH(), 15.2, 18.1)
        assert heave < -0.45 and tanker.wake.getShader()
    assert abs(ship.getZ() - (0.12 + 0.047 * math.sin(1.2 * 2.1) + heave)) < 0.0001

    harbor.update(27.1, 0.0, game)
    fleet.update(27.1, 9.0, game)
    assert tanker.phase == 'collect' and tanker.wake.isHidden() and not tanker.hose.isHidden()
    start = tanker.pier.getRelativePoint(tanker.hose, Point3(0, 0, 0))
    end = ship.getRelativePoint(tanker.hose, Point3(0, 1, 0))
    assert end.almostEqual(Point3(-2.25, -0.16, 1.55), 0.0001)
    # Check that a flange on the fixed pump meets the hose and encircles its start.
    vertices = GeomVertexReader(tanker.pier.node().getGeom(0).getVertexData(), 'vertex')
    rim = []
    while not vertices.isAtEnd():
        point = vertices.getData3()
        if abs(point.x - start.x) < 0.001 and 0.13 < (point - start).length() < 0.15:
            rim.append(point)
    assert len(rim) >= 8 and min(p.z for p in rim) < start.z < max(p.z for p in rim)
    label = ship.find('**/WASTE SERVICE')
    assert not label.isEmpty() and ship.getRelativeVector(label, Vec3(0, -1, 0)).x < 0

    fleet.update(35.0, 7.9, game)
    assert tanker.phase == 'depart' and tanker.hose.isHidden()
    fleet.update(48.0, 13.0, game)
    assert tanker.watch_position is None and tanker.wake.isHidden() and tanker.hose.isHidden()
    assert game.to_dict() == before


def check_passing_vessels(module, app):
    game = module.Game.load(TESTS / 'saves' / 'drydock.json')
    for _ in range(4):
        assert game.advance_day()[0]
    app._install_session(game, (), '')
    harbor = app.harbor_scene
    harbor.update(0.0, 0.0, game)
    traffic = app.vessel_scene.harbor_traffic_scene
    (commercial,) = (r for r in traffic.traffic_routes if 'coastal_freighter' in r['vessel_cycle_types'])
    arm_low, arm_high = harbor.drydock_breakwater.getTightBounds(harbor.scene_root_node)
    points = [y for x, y in commercial['route_points'] if arm_low.x <= x <= arm_high.x]
    assert points and max(points) < arm_low.y - 6.0, 'Commercial lane cuts across the outer rock arm'
    seen = set()
    for i in range(1, 1801):
        traffic.update(i * 0.16, 0.16, harbor.marine_surface)
        for route in traffic.traffic_routes:
            if route['offscreen_delay']:
                continue
            hull, shadow, wake = route['traffic_nodes']
            seen.add(route['vessel_type'])
            # Project on the water mesh in world space. Pitching the shadow
            # as a flat sheet leaves its ends hanging over the next trough.
            assert abs(shadow.getZ(harbor.waterline_frame) - 0.052) < 0.001
            assert abs(shadow.getP(app.render)) + abs(shadow.getR(app.render)) < 0.001
            assert abs(shadow.getX(app.render) - hull.getX(app.render) - 0.23) < 0.001
            if harbor.shader_water_enabled:
                assert shadow.getShader() == wake.getShader() == traffic.wave_wakes.shader
                assert shadow.getParent() == traffic.wave_wakes.parent
    assert seen == {kind for lane in traffic.TRAFFIC_LANES for kind in lane[1]}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    if sys.platform.startswith('linux'):
        loadPrcFileData('', 'load-display p3headlessgl')
    loadPrcFileData('', 'window-type offscreen\nwin-size 960 600\nnotify-level error\naudio-library-name null')
    module = load_game(args.game.resolve())
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = module.ShipyardApp()
        try:
            check(module, app)
            check_entrance_buoys(module, app)
            check_waste_collection(module, app)
            check_passing_vessels(module, app)
        finally:
            app.destroy()
    print('PASS waterspout foam, entrance buoys, waste tanker and passing vessels')
