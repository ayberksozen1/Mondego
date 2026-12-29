"""Drive each installed fire engine through its own sectional door and back into its garage."""

import argparse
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

from signing import sign_and_place
from verify import TESTS, load_game


def inside_surface(station, start, axis, sign):
    """Measure the nearest face of the actual building from inside the apparatus bay."""
    direction = Vec3(0)
    direction[axis] = sign
    probe = CollisionNode('Garage clearance probe')
    probe.setIntoCollideMask(BitMask32.allOff())
    probe.setFromCollideMask(BitMask32.allOn())
    probe.addSolid(CollisionRay(start, direction))
    node = station.attachNewNode(probe)
    hits = CollisionHandlerQueue()
    traverser = CollisionTraverser()
    traverser.addCollider(node, hits)
    try:
        traverser.traverse(station)
        hits.sortEntries()
        assert hits.getNumEntries(), ('missing inner surface', axis, sign)
        return hits.getEntry(0).getSurfacePoint(station)[axis]
    finally:
        node.removeNode()


def body_outline(engine):
    """Convex horizontal envelope of the visible cab, wheels, mirrors and ladder."""
    vertices = []
    tire_edges = {}
    for node in engine.findAllMatches('**/+GeomNode'):
        if node.isHidden():
            continue
        model = node.node()
        for i in range(model.getNumGeoms()):
            reader = GeomVertexReader(model.getGeom(i).getVertexData(), 'vertex')
            while not reader.isAtEnd():
                vertex = reader.getData3()
                local = engine.getRelativePoint(node, vertex)
                vertices.append(local)
                if abs(local.z - 0.006) < 0.0001:  # Ground-facing ends of the tire tread.
                    tire_edges[tuple(round(v, 4) for v in local)] = (node, vertex)
    points = sorted({(p.x, p.y) for p in vertices})

    def chain(ordered):
        edge = []
        for x, y in ordered:
            while len(edge) >= 2:
                (ax, ay), (bx, by) = edge[-2:]
                if (bx - ax) * (y - ay) - (by - ay) * (x - ax) > 0.0:
                    break
                edge.pop()
            edge.append((x, y))
        return edge[:-1]

    hull = chain(points) + chain(reversed(points))
    return (
        [Point3(x, y, 0) for x, y in hull],
        min(p.z for p in vertices),
        max(p.z for p in vertices),
        tuple(tire_edges.values()),
    )


def crossing_section(points, front, back):
    # Clip the vehicle footprint to the physical thickness of the doorway.
    section = [v for v in points if front <= v.y <= back]
    for a, b in zip(points, points[1:] + points[:1]):
        lower, upper = sorted((a.y, b.y))
        for y in (front, back):
            if lower < y < upper:
                section.append(a + (b - a) * ((y - a.y) / (b.y - a.y)))
    return section


def check_level(module, app, level):
    game = module.Game.new_free_game(seed=92)
    for _ in range(level):
        assert game.build_support('fire_station')[0]
        ready = game.support_buildings['fire_station']['ready_day']
        while game.day < ready:
            assert game.advance_day({'fire_draw': 0.999999})[0]
    job = next(offer['id'] for offer in game.offers if offer['type'] == 'service')
    assert sign_and_place(game, job)[0] and game.assign_engineer(job)[0] and game.assign_workers(job, 3)[0]
    app._install_session(game, (), '')
    harbor = app.harbor_scene
    response = harbor.fire_response
    station = harbor.support_level_nodes['fire_station', level]
    bays = []
    tires = []
    for index in range(level):
        truck = response.trucks[index][0]
        door = harbor.fire_garage_doors[level, index]
        position = truck.getPos(station)
        outline, bottom, top, tires_on_truck = body_outline(truck)
        assert len(tires_on_truck) == (12 if level == 2 and index == 0 else 8)
        tires.append(tires_on_truck)
        pts = [station.getRelativePoint(truck, v) for v in outline]
        low, high = door.getTightBounds(station)
        assert not truck.isHidden() and door.getPythonTag('opening') == 0.0
        assert low.x < min(p.x for p in pts) < max(p.x for p in pts) < high.x
        assert min(p.y for p in pts) > high.y, ('engine outside closed door', level, index)
        center = position + Vec3(0, 0, 1.3)
        assert max(p.y for p in pts) < inside_surface(station, center, 1, 1)
        assert station.getRelativePoint(truck, Point3(0, 0, top)).z < inside_surface(station, center, 2, 1)
        floor_gap = station.getRelativePoint(truck, Point3(0, 0, bottom)).z - inside_surface(station, center, 2, -1)
        assert -0.002 <= floor_gap <= 0.07, ('engine tires not at garage floor', level, index, floor_gap)
        bays.append((truck, door, position, outline, top, low, high))

    assert game.advance_day({'fire_draw': 0.0})[0] and game.fire_days_remaining()
    trips = [[] for _ in bays]
    junction_trips = [set() for _ in bays]
    previous_openings = [0.0] * level
    for tick in range(1, 36 * 30 + 1):
        response.update(game, tick / 30, 1 / 30)
        for index, (truck, door, _, outline, top, low, high) in enumerate(bays):
            opening = door.getPythonTag('opening')
            assert abs(opening - previous_openings[index]) < 0.16, ('shutter jumped', level, index, tick)
            previous_openings[index] = opening
            if 22.0 < truck.getX() < 33.0 and 32.0 < truck.getY() < 39.0:
                for wheel, edge in tires[index]:
                    world = app.render.getRelativePoint(wheel, edge)
                    if 25.97 < world.x < 29.06 and 32.7 < world.y < 37.8:
                        p = harbor.fire_access.getRelativePoint(wheel, edge)
                        asphalt = inside_surface(harbor.fire_access, p + Vec3(0, 0, 1), 2, -1)
                        gap = p.z - asphalt
                        assert -0.002 <= gap <= 0.02, ('tire at ramp junction', level, index, tick, gap)
                        junction_trips[index].add(response.phase == 'withdraw')
            pos = truck.getPos(station)
            if pos.x < low.x - 1 or pos.x > high.x + 1 or abs(pos.y - low.y) > 5.0:
                continue
            pts = [station.getRelativePoint(truck, v) for v in outline]
            throat = crossing_section(pts, low.y, high.y)
            if not throat:
                continue
            left, right = min(p.x for p in throat), max(p.x for p in throat)
            # While turning on the turnout a corner can reach the facade plane beyond this bay.
            if right < low.x or left > high.x:
                continue
            assert not truck.isHidden()
            # At the throat the entire envelope must clear both jambs and the lowest moving panel.
            assert left > low.x and right < high.x, ('jamb', level, index, tick)
            assert door.getTightBounds(station)[0].z > station.getRelativePoint(truck, Point3(0, 0, top)).z, (
                'shutter',
                level,
                index,
                tick,
            )
            trips[index].append(tick)

    for index, (truck, door, position, _, _, _, _) in enumerate(bays):
        assert junction_trips[index] == {False, True}, 'Missing outbound or return tire contacts'
        crossings = trips[index]
        # Exactly two continuous crossings, one on the way out and one on return.
        assert len(crossings) > 8 and sum(b != a + 1 for a, b in zip(crossings, crossings[1:])) == 1
        assert not truck.isHidden() and truck.getPos(station).almostEqual(position, 0.015)
        assert door.getPythonTag('opening') == 0.0 and not response.road_reserved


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
            for level in (1, 2):
                check_level(module, app, level)
        finally:
            app.destroy()
    print('PASS engines clear both garage doors on departure and return')
