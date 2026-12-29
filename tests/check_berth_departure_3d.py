"""Measure fitted ship models against the outer berths while they leave or return."""

import argparse
from itertools import product
from pathlib import Path

from panda3d.core import BitMask32, CollisionBox, CollisionHandlerQueue, CollisionNode, CollisionTraverser, Point3

from check_dock_reuse_3d import _storm_handover, _yard_scene
from verify import TESTS, load_game


def waterline_envelope(node):
    low, high = node.getTightBounds(node)
    # The whole model's beam and length at the height of the pier, including roll.
    # An overhead mast or flying bridge may safely pass over the deck of a pier.
    return tuple(
        Point3(x, y, z) for x, y, z in product((low.x, high.x), (low.y, high.y), (max(low.z, -2.0), min(high.z, 2.0)))
    )


def plan_bounds(node, root, local_points):
    points = [root.getRelativePoint(node, point) for point in local_points]
    return (min(p.x for p in points), max(p.x for p in points), min(p.y for p in points), max(p.y for p in points))


def separation(a, b):
    return max(a[0] - b[1], b[0] - a[1], a[2] - b[3], b[2] - a[3])


def check(module):
    game = module.Game.load(TESTS / 'saves' / 'handover.json')
    fleet = _yard_scene(module, game)
    harbor, root = fleet.harbor_scene, fleet.scene_root_node
    fleet.update(0.0, 0.0, game)
    assert game.deliver_job(263)[0]
    fleet.update(0.0, 0.0, game)
    flagship = fleet.recent_launches[0]
    assert flagship['vessel_type'] == 'superyacht_55'

    # Feed the ordinary berth delivery animation real full-size project meshes.
    # Stagger the neighboring departures so a faster ship can pass the houseboat.
    hulls = [(flagship, waterline_envelope(flagship['object_node']))]
    for bay, kind, start in ((3, 'car_ferry', 0.8), (2, 'coastal_ferry', 0.3), (1, 'floating_home_11', 0.0)):
        job = dict(id=6000 + bay, type=kind, location='dock', bay=bay)
        node = fleet.build_vessel_model(kind, 4, root)
        fleet.visual_jobs[job['id']] = dict(
            object_node=node,
            shadow_mesh=fleet._vessel_shadow_node(kind),
            departure=harbor.job_position(job),
            location='dock',
            bay=bay,
        )
        fleet._start_departure(start, job)
        hulls.append((fleet.recent_launches[-1], waterline_envelope(node)))

    # Physical deck sizes, including ordinary ladder/posts on both pontoon edges.
    piers = [(harbor.DEEP_PIER_X - 1.315, harbor.DEEP_PIER_X + 1.495, harbor.DEEP_PIER_END_Y, 1.5)]
    for bay in range(game.bays):
        x = harbor.pontoon_x(bay)
        piers.append((x - 0.90, x + 0.90, harbor.PONTOON_END_DEPTHS[2], 2.05))
    hardware = make_hardware_probe(root, [((lo, tip, -0.35), (hi, shore, 0.815)) for lo, hi, tip, shore in piers])
    for bay in (0, 3):
        case = dict(type='car_ferry', location='dock', bay=bay)
        motion = dict(
            vessel_type=case['type'],
            slipway_reference=0,
            berth_reference=bay,
            berth_destination=harbor.job_position(case),
            waterway_layout=fleet._launch_waterway_layout(),
        )
        ship = fleet.build_vessel_model(case['type'], 4, root)
        for frame in range(600):
            motion['animation_time'] = frame * 0.1
            pose, escort, connected, done = fleet._navigate_vessel(motion)
            ship.setPosHpr(*pose[:3], pose[3], 0.0, 0.0)
            fleet._tow_visual_pose(motion, pose, 1.0, connected, launch_tug=escort, hull_mesh=ship)
            hardware(ship, ('inbound ferry', bay, frame))
            hardware(motion['tug'], ('inbound escort', bay, frame))
            if done:
                break
        assert done and ship.getPos().almostEqual(motion['berth_destination'])
        fleet._release_tow(motion)
        ship.removeNode()

    saved = game.to_dict()
    # Follow the last escort through cast-off, even when deliveries start apart.
    for tick in range(12, 30 * 15):
        if not fleet.recent_launches:
            break
        t = tick / 15
        fleet.update(t, 1 / 15, game)
        occupied = []
        for record, envelope in hulls:
            node = record['object_node']
            if node.isEmpty():
                continue
            bounds = plan_bounds(node, root, envelope)
            for obstacle in (*piers, *occupied):
                assert separation(bounds, obstacle) > 0.02, (record['vessel_type'], t, bounds, obstacle)
            occupied.append(bounds)
            tug = record.get('tug')
            if tug is not None:
                low, high = tug.getTightBounds(root)
                tender = (low.x, high.x, low.y, high.y)
                assert all(separation(tender, pier) > 0.02 for pier in piers), (record['vessel_type'], t)
    assert not fleet.recent_launches
    transfers = fleet.refit_transfers
    for kind in ('refit_arrival', 'refit_departure'):
        event = dict(job_id=6003, resource='car_ferry', kind=kind, location='dock', bay=3)
        transfers._start(event, game)
        ship = transfers.active['ship']
        envelope = waterline_envelope(ship)
        while transfers.active:
            transfers.update(game, 0.1)
            if not ship.isEmpty():
                bounds = plan_bounds(ship, root, envelope)
                assert all(separation(bounds, pier) > 0.02 for pier in piers), (kind, bounds)
    assert game.to_dict() == saved


def make_hardware_probe(root, boxes):
    """Collide real outfitted mesh triangles with the protected volume at each face."""
    hardware = CollisionNode('Berth contact probe')
    hardware.setFromCollideMask(BitMask32.allOn())
    hardware.setIntoCollideMask(BitMask32.allOff())
    for lower, upper in boxes:
        hardware.addSolid(CollisionBox(Point3(*lower), Point3(*upper)))
    traverser, queue = CollisionTraverser(), CollisionHandlerQueue()
    traverser.addCollider(root.attachNewNode(hardware), queue)

    def verify_clear(ship, phase):
        traverser.traverse(ship)
        assert not queue.getNumEntries(), (phase, ship.getPos(), ship.getHpr(), queue.getNumEntries())

    return verify_clear


def check_contact(module):
    game = _storm_handover(module)
    fleet = _yard_scene(module, game, waves=True)
    fleet.update(0.0, 0.0, game)
    root = fleet.scene_root_node
    # The east face of the fitting pier and the west exterior of the dry dock are
    # independent obstructions. Pad the rubber by 2 cm in this clearance check.
    deep = make_hardware_probe(
        root,
        [
            ((24.545, -53.9, -0.25), (27.175, 1.5, 0.815)),
            ((27.175, -51.55, -0.70), (27.375, -5.45, 0.77)),
            ((38.59, -35.0, -5.0), (40.61, 29.0, 2.74)),
        ],
    )
    transfers = fleet.refit_transfers
    for kind in ('refit_arrival', 'refit_haul', 'refit_relaunch', 'refit_departure'):
        haul = kind == 'refit_haul'
        event = dict(
            job_id=6006,
            day=game.day,
            resource='navy_fleet_logistics_46',
            kind=kind,
            location='drydock' if haul else 'dock',
            bay=0 if haul else 3,
            from_location='drydock' if kind == 'refit_relaunch' else 'dock',
            from_bay=0 if kind == 'refit_relaunch' else 3,
        )
        transfers._start(event, game)
        ship = transfers.active['ship']
        frame = 0
        while transfers.active:
            frame += 1
            transfers.update(game, 0.15, scene_time=68.0 + frame * 0.15)
            if not ship.isEmpty():
                deep(ship, kind)

    # The tutorial canoe casts off with both lines and heels as the tow starts.
    # Make the pierced volume continuous along the face, including between pads.
    harbor = fleet.harbor_scene
    level = game.yard_capacity_levels['dock']
    x = harbor.pontoon_x(0)
    pontoon = make_hardware_probe(root, [((x - 0.61, harbor.PONTOON_END_DEPTHS[level], -0.35), (x + 0.76, 2.05, 0.80))])
    event.update(job_id=6010, resource='canoe_3', kind='refit_arrival', location='dock', bay=0)
    transfers._start(event, game)
    ship = transfers.active['ship']
    for frame in range(110):
        transfers.update(game, 0.1, scene_time=42.0 + frame * 0.1)
        if not ship.isEmpty():
            pontoon(ship, 'canoe arrival')

    game = module.Game.load(TESTS / 'saves' / 'drydock.json')
    fleet = _yard_scene(module, game)
    fleet.update(0.0, 0.0, game)
    assert game.advance_day()[0] and fleet.start_float_out(224, game)
    deep = make_hardware_probe(fleet.scene_root_node, [((24.54, -53.9, -0.70), (27.375, 1.5, 0.815))])
    for frame in range(1, 150):
        fleet.update(0.15 * frame, 0.15, game)
        deep(fleet.visual_jobs[224]['object_node'], 'flagship float-out')
    assert not fleet.is_launching(224)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    module = load_game(args.game.resolve())
    check(module)
    check_contact(module)
    print('PASS: build departures, inbound tug, towed houseboat, storm refit and dry-dock float-out clearance')
