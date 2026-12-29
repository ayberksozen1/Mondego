"""Replay large build deliveries, checking the visible tow, adjacent traffic and handoffs."""

import argparse
import math
from itertools import product
from pathlib import Path

from panda3d.core import GeomVertexReader, Point3

from check_berth_departure_3d import make_hardware_probe, plan_bounds, separation
from check_dock_reuse_3d import _storm_handover, _yard_scene
from verify import TESTS, load_game


def convex_outline(points):
    def chain(ordered):
        edge = []
        for x, y in ordered:
            while len(edge) >= 2:
                (ax, ay), (bx, by) = edge[-2:]
                if (bx - ax) * (y - ay) > (by - ay) * (x - ax):
                    break
                edge.pop()
            edge.append((x, y))
        return edge[:-1]

    ordered = sorted(set(points))
    if len(ordered) < 3:
        return ordered
    return chain(ordered) + chain(reversed(ordered))


def silhouette_vertices(node):
    # Keep extremes at each actual height. A high bridge changes its projected
    # position in a seaway, so projecting a flat waterline could miss contact.
    layers = {}
    for child in node.findAllMatches('**/+GeomNode'):
        transform = child.getMat(node)
        for geom in child.node().getGeoms():
            vertices = GeomVertexReader(geom.getVertexData(), 'vertex')
            while not vertices.isAtEnd():
                p = transform.xformPoint(vertices.getData3())
                layers.setdefault(p.z, set()).add((p.x, p.y))
    return [Point3(x, y, z) for z, points in layers.items() for x, y in convex_outline(points)]


def world_outline(node, root, vertices):
    transform = node.getMat(root)
    projected = [transform.xformPoint(p) for p in vertices]
    return [Point3(x, y, 0.0) for x, y in convex_outline((p.x, p.y) for p in projected)]


def hulls_clear(first, second):
    for outline in (first, second):
        for a, b in zip(outline, outline[1:] + outline[:1]):
            nx, ny = a.y - b.y, b.x - a.x
            p = [v.x * nx + v.y * ny for v in first]
            q = [v.x * nx + v.y * ny for v in second]
            if max(p) < min(q) or max(q) < min(p):
                return True
    return False


def entire_envelope(node):
    lo, hi = node.getTightBounds(node)
    return [Point3(x, y, z) for x, y, z in product((lo.x, hi.x), (lo.y, hi.y), (lo.z, hi.z))]


def start_flagship(module, *, storm=False):
    game = _storm_handover(module) if storm else module.Game.load(TESTS / 'saves' / 'handover.json')
    if storm:
        assert game.marine_conditions()['harbor_hs'] > 1.8
    fleet = _yard_scene(module, game, waves=True)
    fleet.update(0.0, 0.0, game)
    assert game.deliver_job(263)[0]
    fleet.update(0.0, 0.0, game)
    (motion,) = fleet.recent_launches
    assert motion['id'] == 263 and motion['vessel_type'] == 'superyacht_55'
    return game, fleet, motion


def adjacent_delivery(fleet, kind, bay, now):
    # Put finished native models into the same ordinary handoff as the archived flagship.
    project = dict(id=6000 + bay, type=kind, location='dock', bay=bay)
    origin = fleet.harbor_scene.job_position(project)
    ship = fleet.scene_root_node.attachNewNode('Adjacent ' + kind)
    ship.setPos(*origin)
    model = fleet.build_vessel_model(kind, 4, ship)
    fleet.visual_jobs[project['id']] = dict(
        object_node=ship,
        hull_mesh=model,
        departure=origin,
        shadow_mesh=fleet._vessel_shadow_node(kind),
        location='dock',
        bay=bay,
    )
    fleet._start_departure(now, project)
    return fleet.recent_launches[-1]


def check_harbor_tug(node, root):
    # Measure the actual model, including its world scale and rubber fender belt.
    low, high = node.getTightBounds(node)
    size = high - low
    width = root.getRelativeVector(node, (size.x, 0.0, 0.0)).length()
    length = root.getRelativeVector(node, (0.0, size.y, 0.0)).length()
    assert 17.90 <= length <= 18.10 and 6.0 <= width <= 6.50, ('Escort dimensions', length, width)
    fitting = node.find('**/Aft towing fairlead')
    assert not fitting.isEmpty(), 'Missing visible escort fairlead'
    assert fitting.getY(node) > high.y - 1.0, 'Fairlead is not at the stern'
    assert fitting.getZ(node) > 1.0, 'Fairlead is below the working deck'
    # The paid-in cable remains visible on the working deck. Its cut end must
    # actually meet the fairlead marker that is used for the animated hawser.
    end_ring = set()
    for part in node.findAllMatches('**/+GeomNode'):
        relative = part.getMat(fitting)
        for geom in part.node().getGeoms():
            vertices = GeomVertexReader(geom.getVertexData(), 'vertex')
            while not vertices.isAtEnd():
                p = relative.xformPoint(vertices.getData3())
                if abs(p.y) < 0.02 and 0.045 < p.length() < 0.095:
                    end_ring.add(tuple(p))
    assert len(end_ring) >= 6, 'The fixed winch lead does not reach the fairlead'
    assert all(abs(sum(p[axis] for p in end_ring) / len(end_ring)) < 0.018 for axis in range(3))


def check_hawser(root, record, *, fully_attached=True):
    ship, tug = record['object_node'], record['tug']
    eye = ship.find('**/Bow towing eye')
    assert not eye.isEmpty() and not eye.find('**/+GeomNode').isEmpty(), 'Missing visible bow pin'
    first, last = record['tow_cables']
    start = first.getPos(root)
    join = root.getRelativePoint(first, Point3(0.0, 1.0, 0.0))
    end = root.getRelativePoint(last, Point3(0.0, 1.0, 0.0))
    if fully_attached:
        assert start.almostEqual(eye.getPos(root), 0.004), (record['vessel_type'], 'Hawser missed bow pin')
    assert join.almostEqual(last.getPos(root), 0.004), 'Disconnected hawser segments'
    # Read the physical roller opening independently from the animation's target.
    fairlead = tug.find('**/Aft towing fairlead')
    assert not fairlead.isEmpty() and end.almostEqual(fairlead.getPos(root), 0.004), 'Hawser missed aft fairlead'
    assert join.z <= (start.z + end.z) * 0.5 + 0.001
    if fully_attached:
        assert (end - start).length() > 0.2
    assert ship.getRelativePoint(tug, Point3(0)).y < eye.getY(ship), 'Tug must lead the bow'
    possible = (end - eye.getPos(root)).length()
    return (end - start).length() / possible


def check_wake(root, wake, owner):
    if not wake.isHidden():
        assert math.dist(tuple(wake.getPos(root))[:2], tuple(owner.getPos(root))[:2]) < 0.02
        assert abs((wake.getH(root) - owner.getH(root) + 180.0) % 360.0 - 180.0) < 0.1
        assert wake.getShader(), 'Foam lost its water-surface shader'
        return True
    return False


def hardware(fleet, game):
    harbor = fleet.harbor_scene
    level = game.yard_capacity_levels['dock']
    obstacles = [
        ((24.545, -53.9, -0.35), (27.175, 1.5, 0.815)),
        ((27.175, -51.55, -0.70), (27.375, -5.45, 0.77)),
        ((38.59, -35.0, -5.0), (40.61, 29.0, 2.74)),
    ]
    for bay in range(game.bays):
        x = harbor.pontoon_x(bay)
        obstacles.append(((x - 0.61, harbor.PONTOON_END_DEPTHS[level], -0.35), (x + 0.76, 2.05, 0.80)))
    # Test the full optional western extension and both entrance marks alongside
    # the outer dry-dock arm. Use the actual rock/mark bounds built by the game.
    harbor._build_harbour_defences()
    rocks = [arm.find('**/Rock armor and navigation mark') for arm, _ in harbor.harbour_defences]
    for node in [*rocks, harbor.drydock_breakwater, *harbor.navigation_buoys]:
        assert not node.isEmpty()
        low, high = node.getTightBounds(fleet.scene_root_node)
        obstacles.append((low, high))
    probe = make_hardware_probe(fleet.scene_root_node, obstacles)
    plans = [(lo[0], hi[0], lo[1], hi[1]) for lo, hi in obstacles]

    def check(node, bounds, phase):
        # If even the whole rotated model misses the obstacle in plan, its
        # triangles cannot contact it. Only close passes need a collision traversal.
        if any(separation(bounds, obstacle) <= 0.02 for obstacle in plans):
            probe(node, phase)

    return check


def check_departures(module, *, storm=False):
    game, fleet, flagship = start_flagship(module, storm=storm)
    initial = game.to_dict()
    root, clear = fleet.scene_root_node, hardware(fleet, game)
    records, envelopes, outlines, retained = [flagship], {}, {}, []
    timeline, wakes, castoff, feed = {}, set(), {}, {}
    prior_tug_positions, turning_seconds = {}, {}
    # Sample staggered neighboring departures across the full width of a four-berth yard.
    neighbors = {6: ('car_ferry', 3), 15: ('buoy_tender_24', 2), 20: ('motor_yacht_22', 1)}
    if storm:
        # Reverse the adjacent pair on the western edge and change their release offset.
        neighbors = {3: ('buoy_tender_24', 1), 39: ('car_ferry', 0), 57: ('motor_yacht_22', 2)}
    large = {'superyacht_55', 'car_ferry', 'buoy_tender_24'}
    for frame in range(1, 25 * 30 + 1):
        now = frame / 30
        if frame in neighbors:
            kind, bay = neighbors[frame]
            records.append(adjacent_delivery(fleet, kind, bay, now))
        fleet.update(now, 1 / 30, game)
        occupied = []
        for route in fleet.harbor_traffic_scene.traffic_routes:
            traffic = route.get('traffic_nodes')
            if traffic and not traffic[0].isHidden():
                node = traffic[0]
                name = 'offshore ' + route['vessel_type']
                if name not in envelopes:
                    envelopes[name] = entire_envelope(node)
                occupied.append((name, node, plan_bounds(node, root, envelopes[name])))
        for record in fleet.recent_launches:
            ship, kind = record['object_node'], record['vessel_type']
            nodes = [(kind, ship)]
            age = now - record['start_reference']
            tug = record.get('tug')
            if kind not in large:
                assert not tug and not record.get('tow_cables'), 'Small motor yacht gained an escort'
            else:
                assert tug and not tug.isEmpty() and not tug.isHidden(), (kind, age, 'Missing escort')
                nodes.append((kind + ' escort', tug))
                if kind not in timeline:
                    check_harbor_tug(tug, root)
                segments = record['tow_cables']
                connected = not segments[0].isHidden()
                assert connected == (not segments[-1].isHidden())
                states = timeline.setdefault(kind, [])
                if not states or states[-1] != connected:
                    states.append(connected)
                    if len(states) == 3:
                        castoff[kind] = ship.getPos(root)
                if age < 2.7:
                    assert math.dist(tuple(ship.getPos(root))[:2], record['departure'][:2]) < 0.02
                if connected:
                    extension = check_hawser(root, record, fully_attached=2.15 <= age < 15.8)
                    if 1.65 < age < 2.0 or 15.9 < age < 16.3:
                        prior = feed.get(kind)
                        if prior and (prior[0] < 2.0) == (age < 2.0):
                            assert (extension > prior[1]) if age < 2.0 else (extension < prior[1]), (kind, age)
                        feed[kind] = age, extension
                    if 4.0 < age < 15.7:
                        assert record['wake'].isHidden(), 'Ship churned its propeller while under tow'
                    if abs(age - 15.8) < 0.017:
                        assert abs(ship.getY(root) - record['tow_mouth_y']) < 0.2, 'Cast off before clearing the harbor'
                if kind in castoff:
                    # Measure the heading against the tug's actual course. The faster
                    # escort from an inner berth turns more shallowly over the same offset.
                    tx, ty, _ = tug.getPos(root)
                    prior = prior_tug_positions.get(kind)
                    prior_tug_positions[kind] = (tx, ty)
                    side = -1 if record['departure'][0] < 0 else 1
                    if prior and side * (tx - ship.getX(root)) > 1.0 and abs(tx - prior[0]) > 0.01:
                        dx, dy = tx - prior[0], ty - prior[1]
                        assert side * dx > 0 and dy < 0, ('Unexpected escort course', kind, dx, dy)
                        course = math.degrees(math.atan2(dx, -dy))
                        assert abs(tug.getH(root) - course) < 0.5, ('Escort heading differs from track', kind)
                        turning_seconds[kind] = turning_seconds.get(kind, 0.0) + 1 / 30
                if kind in castoff and (ship.getPos(root) - castoff[kind]).length() > 5.0:
                    if check_wake(root, record['wake'], ship):
                        wakes.add((kind, 'released'))
                if check_wake(root, record['escort_wake'], tug):
                    wakes.add((kind, 'tug'))
                if 3.0 < age < 3.1:
                    retained.extend([tug, *segments, record['escort_wake'], record['wake']])
            for label, node in nodes:
                if label not in envelopes:
                    envelopes[label] = entire_envelope(node)
                bounds = plan_bounds(node, root, envelopes[label])
                clear(node, bounds, (label, now))
                for other, other_node, other_bounds in occupied:
                    if separation(bounds, other_bounds) > 0.02:
                        continue
                    for name, obj in ((label, node), (other, other_node)):
                        if name not in outlines:
                            outlines[name] = silhouette_vertices(obj)
                    own = world_outline(node, root, outlines[label])
                    theirs = world_outline(other_node, root, outlines[other])
                    assert hulls_clear(own, theirs), ('vessels intersect', label, other, now)
                occupied.append((label, node, bounds))
    assert all(timeline.get(k) == [False, True, False] for k in large), timeline
    assert set(turning_seconds) == set(feed) == large
    assert all(seconds >= 1.0 for seconds in turning_seconds.values()), turning_seconds
    assert wakes == {(kind, source) for kind in large for source in ('tug', 'released')}, wakes
    assert not fleet.recent_launches and all(r['object_node'].isEmpty() for r in records)
    assert all(n.isEmpty() for n in retained) and game.to_dict() == initial


def check_time_jump_and_reload(module):
    game, fleet, motion = start_flagship(module)
    fleet.update(9.6, 9.6, game)
    assert not motion['tow_cables'][0].isHidden()
    check_hawser(fleet.scene_root_node, motion)
    tracked = [motion['object_node'], motion['tug'], *motion['tow_cables'], motion['wake'], motion['escort_wake']]
    fleet.update(100.0, 90.4, game)
    assert not fleet.recent_launches and all(n.isEmpty() for n in tracked)

    game, fleet, motion = start_flagship(module)
    fleet.update(7.0, 7.0, game)
    saved = game.to_dict()
    tracked = [motion['object_node'], motion['tug'], *motion['tow_cables'], motion['wake'], motion['escort_wake']]
    restored = module.Game.from_dict(saved)
    fleet.harbor_scene.app.game = restored
    fleet.update(7.1, 0.1, restored)
    assert not fleet.recent_launches and not fleet.pending_departures
    assert all(n.isEmpty() for n in tracked) and restored.to_dict() == saved

    game = module.Game.load(TESTS / 'saves' / 'refit_relaunch.json')
    fleet = _yard_scene(module, game)
    fleet.update(0.0, 0.0, game)
    assert game.cancel_job(371)[0]
    fleet.update(0.1, 0.1, game)
    assert not fleet.recent_launches and not fleet.pending_departures, 'Canceled order generated a departure'


def check_float_out_handoff(module):
    # Advance simulation days faster than the presentation: a delivered hull still leaving
    # its building dock must finish its inbound tug cycle before the outbound crew takes it.
    game = module.Game.load(TESTS / 'saves' / 'drydock.json')
    fleet = _yard_scene(module, game)
    (job,) = game.jobs
    fleet.update(0.0, 0.0, game)
    for role in game.trial_crew_status(job)['missing']:
        assert game.hire_trial_crew(role)[0]

    def advance():
        assert game.day < 350 and game.advance_day({'weather_factor': 1.0})[0]

    advance()
    fleet.update(0.1, 0.1, game)
    assert fleet.is_launching(job['id']) and job['location'] == 'dock'
    assert game.paid_survey(job['id'])[0]
    while job['engineering']['survey_due']:
        advance()
    assert game.rework_job(job['id'])[0]
    while game.day < job['engineering']['rework_until']:
        advance()
    assert game.paid_survey(job['id'])[0]
    while job['engineering']['survey_due']:
        advance()
    assert game.deliver_job(job['id'])[0]
    fleet.update(0.2, 0.1, game)
    assert job['id'] in fleet.pending_departures and not fleet.recent_launches
    handoffs = 0
    for step in range(1, 481):
        time = 0.2 + step / 10
        fleet.update(time, 0.1, game)
        if job['id'] in fleet.pending_departures:
            assert not fleet.recent_launches
        elif fleet.recent_launches:
            assert not fleet.is_launching(job['id'])
            (record,) = fleet.recent_launches
            assert record['id'] == job['id'] and record['harbour_exit']
            if not handoffs:
                origin = record['object_node'].getPos(fleet.scene_root_node)
                assert math.dist(tuple(origin)[:2], fleet.harbor_scene.MEGA_QUAY[:2]) < 0.02
            handoffs += 1
    assert handoffs and not fleet.recent_launches and not fleet.pending_departures


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    module = load_game(parser.parse_args().game.resolve())
    check_departures(module)
    check_departures(module, storm=True)
    check_time_jump_and_reload(module)
    check_float_out_handoff(module)
    print('PASS: large-vessel hawsers, escort wakes, neighboring handoffs, frame gaps and reset')
