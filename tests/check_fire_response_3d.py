"""Replay a workshop fire and check the responders' physical hose connections."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from panda3d.core import GeomVertexReader, Point3, loadPrcFileData

from signing import module_without_design, sign_and_place
from verify import TESTS, load_game


def rectangle(x0, y0, x1, y1):
    return ((x0, y0), (x1, y0), (x1, y1), (x0, y1))


def overlaps(first, second):
    for polygon in (first, second):
        for a, b in zip(polygon[:2], polygon[1:3]):
            dx, dy = b[1] - a[1], a[0] - b[0]
            p = [x * dx + y * dy for x, y in first]
            q = [x * dx + y * dy for x, y in second]
            if max(p) < min(q) or max(q) < min(p):
                return False
    return True


def check_access(harbor, level, visited, hazards):
    response = harbor.fire_response
    footprints = []
    for index, (truck, _) in enumerate(response.trucks):
        if truck.isHidden():
            continue
        extent = 2.98 if level == 2 and index == 0 else 2.48
        corners = [
            tuple(harbor.scene_root_node.getRelativePoint(truck, Point3(x, y, 0.8)))[:2]
            for x, y in rectangle(-1.13, -2.49, 1.13, extent)
        ]
        for name, obstacle in hazards.items():
            assert not overlaps(corners, obstacle), (level, index, response.phase, name, truck.getPos())
        footprints.append(corners)
        ys = [p[1] for p in corners]
        if level:
            assert max(ys) < harbor.SECURITY_GATE_Y, 'Station engine left the secured campus'
            if max(p[0] for p in corners) < 20.0 and min(ys) > 32.0:
                # The western service lane and garage share one flat shore-level slab.
                assert abs(truck.getZ() - harbor.SHORE_GROUND_HEIGHT - 0.02) < 0.002
                assert abs(truck.getP()) < 0.02, 'Engine pitched on the level station apron'
        elif min(ys) <= harbor.SECURITY_GATE_Y <= max(ys):
            xs = [p[0] for p in corners]
            assert min(xs) > harbor.ENTRANCE_ROAD_X - 2.2 and max(xs) < harbor.ENTRANCE_ROAD_X + 2.2
            visited.add(('gate', response.phase))
        if response.phase == 'withdraw' and 17 < truck.getY() < 28 and truck.getX() > 28:
            forward = harbor.scene_root_node.getRelativePoint(truck, Point3(0, -1, 0))
            assert forward.y > truck.getY(harbor.scene_root_node), 'Engine returned up the main road in reverse'
            visited.add(('return', index))
    assert len(footprints) < 2 or not overlaps(*footprints), 'Fire engines collided'


def check_line(response, team, person):
    root = response.root
    _, hose, nozzle, stream, jet, _ = response.lines[team]
    base = nozzle.getPos(root)
    tip = root.getRelativePoint(nozzle, Point3(0, 1, 0))
    axis = (tip - base).normalized()
    grips = []
    for arm, (_, elbow) in enumerate(person.arm_joints):
        switch = elbow.find('Hand shape')
        assert not switch.isEmpty() and switch.node().getVisibleChild() == 1, 'Nozzle held with an open hand'
        palm = root.getRelativePoint(elbow, Point3(0, 0, -0.246))
        along = (palm - base).dot(axis)
        gap = (palm - (base + axis * along)).length()
        assert 0 < along < (tip - base).length() and gap < 0.065, (team, along, gap)
        hand = switch.getChild(1).find('**/+GeomNode')
        vertices = GeomVertexReader(hand.node().getGeom(0).getVertexData(), 'vertex')
        touches_barrel = False
        while not vertices.isAtEnd():
            vertex = root.getRelativePoint(hand, vertices.getData3())
            offset = vertex - base
            station = offset.dot(axis)
            if abs(station - along) < 0.035 and abs((offset - axis * station).length() - 0.047) < 0.009:
                touches_barrel = True
                break
        assert touches_barrel, (team, arm, 'fingers missed the visible barrel')
        grips.append(along)
    assert 0.12 < grips[0] - grips[1] < 0.24
    assert 0.44 < (tip - base).length() < 0.48
    start = response.trucks[team][0].getRelativePoint(hose[0], Point3(0, 0, 0))
    assert start.almostEqual(Point3(-1.10, 1.62, 1.20), 0.001)
    end = root.getRelativePoint(hose[-1], Point3(0, 1, 0))
    assert end.almostEqual(base, 0.001)
    if not stream.isHidden():
        assert jet[0].getPos(root).almostEqual(tip, 0.001)
        for current, following in zip(jet, jet[1:]):
            end = root.getRelativePoint(current, Point3(0, 1, 0))
            assert end.almostEqual(following.getPos(root), 0.001)


def check(module, app, station_level):
    game = module.Game.new_free_game(seed=92)
    for _ in range(station_level):
        assert game.build_support('fire_station')[0]
        ready = game.support_buildings['fire_station']['ready_day']
        while game.day < ready:
            assert game.advance_day({'fire_draw': 0.999999})[0]
    project = next(offer['id'] for offer in game.offers if offer['type'] == 'service')
    assert sign_and_place(game, project)[0] and game.assign_engineer(project)[0]
    assert game.assign_workers(project, 3)[0]
    if not station_level:
        assert game.set_shift('intensive')[0] and game.set_policy('safety', 'reduced')[0]
        while game.day < 4:
            assert game.advance_day()[0]
    app._install_session(game, (), '')
    harbor = app.harbor_scene
    harbor.update(0.0, 0.0, game)
    # The unprotected yard catches fire on day five through normal gameplay.
    # A controlled fire draw exercises the second truck after both station upgrades.
    assert (game.advance_day({'fire_draw': 0.0}) if station_level else game.advance_day())[0]
    assert game.fire_days_remaining()
    saved = game.to_dict()
    response = harbor.fire_response
    teams = 2 if station_level == 2 else 1
    dry, spraying = set(), set()
    previous = {}
    handoffs = set()
    visited = set()
    hazards = {
        key: rectangle(*bounds)
        for key, bounds in {
            'workshop': (-24.9, 10.0, -9.1, 20.0),
            'warehouse': (-3.9, 14.2, 11.9, 23.8),
            'canteen frontage': (-6.89, 39.96, -2.14, 45.10),
            'parking': (7.69, 37.94, 8.90, 40.42),
            'treatment plant': (-22.20, 33.52, -13.53, 37.31),
            'gatehouse': (33.37, 34.8, 36.51, 37.2),
            'east perimeter': (33.08, 2.7, 33.4, 32.0),
            'quay guardrail': (-32.0, 31.54, 28.30, 31.66),
        }.items()
    }
    for tick in range(1, 36 * 30 + 1):
        response.update(game, tick / 30, 1 / 30)
        check_access(harbor, station_level, visited, hazards)
        for team in range(teams):
            group, _, _, stream, *_ = response.lines[team]
            person = response.people[(0, 3)[team]]
            if person.object_node.isHidden():
                previous.pop(team, None)
            else:
                holding = not group.isHidden()
                wrists = [response.root.getRelativePoint(elbow, Point3(0, 0, -0.246)) for _, elbow in person.arm_joints]
                if team in previous:
                    old_holding, anchors = previous[team]
                    step = max((current - last).length() for current, last in zip(wrists, anchors))
                    assert step < 0.14, (team, tick, 'wrist snapped while turning or walking', step)
                    if holding != old_holding:
                        assert step < 0.065, (team, tick, 'wrist snapped at hose handoff', step)
                        handoffs.add((team, holding))
                previous[team] = holding, wrists
            if group.isHidden():
                if not person.object_node.isHidden():
                    for _, elbow in person.arm_joints:
                        switch = elbow.find('Hand shape')
                        assert not switch.isEmpty() and switch.node().getVisibleChild() == 0, (
                            'Hands must relax after release'
                        )
                continue
            check_line(response, team, person)
            (dry if stream.isHidden() else spraying).add(team)
    assert dry == spraying == set(range(teams))
    assert all(('return', index) in visited for index in range(teams))
    if not station_level:
        assert {('gate', 'approach'), ('gate', 'withdraw')} <= visited
    assert handoffs == {(team, state) for team in range(teams) for state in (False, True)}
    assert all(line[0].isHidden() for line in response.lines) and game.to_dict() == saved


def check_commissioning(module, app, original_level):
    game = module.Game.new_free_game(seed=92)
    if original_level:
        assert game.build_support('fire_station')[0]
        while game.support_buildings['fire_station']['ready_day']:
            assert game.advance_day({'fire_draw': 0.999999})[0]
    assert game.build_support('fire_station')[0]
    opening = game.support_buildings['fire_station']['ready_day']
    while game.day < opening - 2:
        assert game.advance_day({'fire_draw': 0.999999})[0]
    offer = next(o['id'] for o in game.offers if o['type'] == 'service')
    assert sign_and_place(game, offer)[0] and game.assign_engineer(offer)[0] and game.assign_workers(offer, 3)[0]
    app._install_session(game, (), '')
    harbor = app.harbor_scene
    response = harbor.fire_response
    harbor.update(0.0, 0.0, game)
    assert game.advance_day({'fire_draw': 0.0})[0] and game.fire_days_remaining()
    harbor.update(0.1, 0.1, game)
    assert response.level == original_level
    assert game.advance_day({'fire_draw': 0.999999})[0] and game.day == opening
    saved = game.to_dict()
    next_level = original_level + 1
    door = harbor.fire_garage_doors[next_level, 0]
    opened_on_return = False
    outside_again = False
    for tick in range(2, 400):
        harbor.update(tick * 0.1, 0.1, game)
        if response.road_reserved:
            assert response.level == original_level and response.heavy_equipment.isHidden()
            if response.phase == 'withdraw':
                truck = response.trucks[0][0]
                outside_again |= not truck.isHidden() and truck.getY() > harbor.SECURITY_GATE_Y
                opened_on_return |= door.getPythonTag('opening') > 0.95
    assert (opened_on_return, outside_again) == ((True, False) if original_level else (False, True))
    assert door.getPythonTag('opening') == 0.0 and response.parked_level == next_level
    assert game.to_dict() == saved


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
        app = module.ShipyardApp()
        try:
            for level in (0, 1, 2):
                check(module, app, level)
            for level in (0, 1):
                check_commissioning(module, app, level)
        finally:
            app.destroy()
    print('PASS fire crews, pump outlets and water jets through deployment and withdrawal')
