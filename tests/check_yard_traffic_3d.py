"""Replay offshore traffic, a freight delivery and both yard shuttles with Panda3D nodes."""

import argparse
import math
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from panda3d.core import GeomVertexReader, NodePath, Point3, TextNode, Vec3

from verify import TESTS, load_game


def check_service_zones(staff, game):
    service = staff.harbor_scene.maintenance_scene
    for group in ('crane', 'workshop', 'site'):
        assert game.service_maintenance_group(group)[0]
    saved = game.to_dict()
    service.update(0.0, game)
    _, obstacles, _ = staff._update_shift_traffic()
    route = next(route for key, _, _, route, _, _ in staff.VISITOR_ROUTES if key == 'customer')
    (x, y), (end_x, end_y) = route
    for i in range(31):
        assert not staff._traffic_blocks(obstacles, x + (end_x - x) * i / 30, y + (end_y - y) * i / 30), (
            'Crane maintenance blocked the customer walkway'
        )
    for group, zone in service.zones.items():
        root, worker = zone['node'], zone['worker']
        assert not worker.object_node.isHidden()
        x, y, _z = root.getPos(staff.scene_root_node)
        assert staff._traffic_blocks(obstacles, x, y), 'Active barrier missing from pedestrian traffic'
        sign_z = sum(zone['bounds'][2]) / 2
        assert any(hit[2] == group for hit in service.hits((x, y - 2, sign_z), (0.0, 4.0, 0.0)))
        if group != 'site':
            bench = worker.workbench_prop
            _lower, upper = bench.getTightBounds(root)
            assert upper.y < -0.15, (group, 'Workbench intersects the sign uprights')
            center = bench.getPos(staff.scene_root_node)
            assert staff._traffic_blocks(obstacles, center.x, center.y), 'Walkers can enter the workbench'
    service.update(service.VISUAL_SECONDS + 0.1, game)
    assert not service.active and all(z['node'].isHidden() for z in service.zones.values())
    _, obstacles, _ = staff._update_shift_traffic()
    for zone in service.zones.values():
        x, y, _ = zone['node'].getPos(staff.scene_root_node)
        assert not staff._traffic_blocks(obstacles, x, y), 'Hidden barrier still blocks the route'
    assert game.to_dict() == saved


def check_passage(traffic):
    route = traffic.traffic_routes[0]
    elapsed = 0.0

    def tick(dt):
        nonlocal elapsed
        elapsed += dt
        traffic.update(elapsed, dt, None)

    def end_of_wait(timer):
        for _ in range(1600):
            tick(0.05)
            if 0.0 < route[timer] <= 0.10:
                return route[timer]
        raise AssertionError(f'West lane did not reach the end of {timer}')

    tick(0.0)
    old_hull, old_shadow, old_wake = route['traffic_nodes']
    assert all(not node.isHidden() for node in (old_hull, old_shadow, old_wake))
    remaining = end_of_wait('pause_state')
    stopped = (old_hull.getX(), old_hull.getY())
    assert old_wake.isHidden() and route['current_route_speed'] == 0.0
    tick(0.15)
    travelled = math.dist(stopped, (old_hull.getX(), old_hull.getY()))
    assert 0.0 < travelled <= route['cruising_speed'] * (0.15 - remaining), 'Missed departure from stop'
    assert not old_wake.isHidden()

    remaining = end_of_wait('offscreen_delay')
    assert all(node.isHidden() for node in (old_hull, old_shadow, old_wake))
    tick(0.15)
    assert route['voyage_index'] == 1 and not route['outbound_route']
    assert math.isclose(route['route_distance'], route['cruising_speed'] * (0.15 - remaining)), (
        'Offscreen wait counted as sailing'
    )
    assert all(node.isHidden() for node in (old_hull, old_shadow, old_wake))
    hull, shadow, wake = route['traffic_nodes']
    assert all(not node.isHidden() for node in (hull, shadow, wake))
    assert (wake.getX(), wake.getY()) == (hull.getX(), hull.getY())


def check_yard(staff, game):
    root = staff.harbor_scene.scene_root_node
    ops = staff.harbor_scene.operations_panel
    worker = staff._create_crew_member('hull', 0)
    worker.duty_assignment = ('unassigned_worker', 'quay', 0, 0, None)

    def floor_point(node, x, y):
        point = root.getRelativePoint(node, Point3(x, y, 0.0))
        return point.x, point.y

    def stand_at(position):
        worker.x, worker.y = position
        worker.object_node.setPos(root, *position, staff._pedestrian_floor(game, *position))
        staff._prepare_pedestrians(game)

    def recover(position, traffic, rigid):
        stand_at(position)
        staff._recover_pedestrian_overlaps(game, traffic, rigid)
        assert math.dist(position, (worker.x, worker.y)) > 0.10, 'Stationary worker still inside vehicle'
        assert not staff._traffic_blocks(rigid, worker.x, worker.y)
        assert math.dist((worker.x, worker.y), tuple(worker.object_node.getPos(root))[:2]) < 1e-5

    event = next(e for e in reversed(game.yard_events) if e['kind'] == 'truck')
    ops.transfer_queues['truck'].append(dict(event))
    ops._animate_delivery_vehicles(0.0)
    truck = ops.delivery_truck
    # Approach on the entrance road, then turn across the receiving apron to unload.
    for t, low, high in ((2.2, -1.0, 1.0), (3.52, -60.0, -20.0), (5.1, -91.0, -89.0)):
        ops._animate_delivery_vehicles(t)
        heading = (truck.getH() + 180.0) % 360.0 - 180.0
        assert not truck.isHidden() and low < heading < high
        traffic, rigid, job_id = staff._update_shift_traffic()
        assert job_id == event['job_id']
        for local_y in (-3.05, 3.30):
            assert staff._traffic_blocks(rigid, *floor_point(truck, 0.0, local_y)), 'Cab or flatbed unprotected'
        assert not staff._traffic_blocks(traffic, *floor_point(truck, 2.25, 0.0)), 'Clear side passage blocked'
        recover(floor_point(truck, 0.0, 3.30), traffic, rigid)

    # A worker crossing the back of the parked flatbed takes a detour around its tail.
    stand_at(floor_point(truck, 2.25, 3.30))
    destination = floor_point(truck, -2.25, 3.30)
    worker.target_point = [destination]
    for _ in range(90):
        if not worker.target_point:
            break
        staff._pedestrian_step(worker, 0.12, 1.0, traffic)
        position = truck.getRelativePoint(root, Point3(worker.x, worker.y, truck.getZ()))
        assert abs(position.x) >= 1.09 or not -3.1 < position.y < 3.37, 'Walked through the flatbed'
    assert not worker.target_point and math.dist(destination, (worker.x, worker.y)) < 0.03

    ops._animate_delivery_vehicles(6.0)
    assert event['id'] in ops.received_pallets
    ops._animate_delivery_vehicles(12.0)
    traffic, rigid, job_id = staff._update_shift_traffic()
    assert truck.isHidden() and job_id is None
    assert not staff._traffic_blocks(traffic, *floor_point(truck, 0.0, 3.30))
    assert staff._traffic_blocks(rigid, *floor_point(ops.delivery_forklift, 0.28, -2.16)), 'Parked fork tip unprotected'

    # The receiving forklift stays parked between deliveries. A shift route may
    # lead to its service position or through the same intermediate waypoint.
    park_x, park_y = ops.FORKLIFT_PARK
    occupied = park_x - 0.63, park_y + 0.055
    clear = park_x - 1.10, park_y + 3.14
    for route in ((occupied,), (occupied, clear)):
        stand_at((park_x - 3.38, park_y + 0.055))
        staff._set_worker_route(worker, route, route[-1])
        for _ in range(150):
            if not worker.target_point:
                break
            previous = worker.x, worker.y
            staff._pedestrian_step(worker, 0.10, 1.0, traffic)
            assert not staff._traffic_blocks(rigid, worker.x, worker.y, previous)
            assert math.dist(previous, (worker.x, worker.y)) <= 0.18, 'Walk jumped around forklift'
        assert not worker.target_point, f'Worker stuck at forklift with route {route}'
        distance = math.dist(route[-1], (worker.x, worker.y))
        if route[-1] == clear:
            assert distance < 0.04, 'Clear endpoint beyond the forklift was dropped'
        else:
            assert distance < 1.55, 'Worker stopped too far from the service position'

    staff.harbor_scene.shift_scene.sectors = (True, True)
    for shuttle in ops.local_forklifts:
        traffic, rigid, _ = staff._update_shift_traffic()
        node = shuttle.object_node
        recover(floor_point(node, 0.28, -1.62), traffic, rigid)
        phase = shuttle.animation_phase
        x, y, heading, moving, loaded = shuttle._pose(phase + 0.12)
        assert moving and loaded
        angle = math.radians(heading)
        stand_at((x + 1.99 * math.sin(angle), y - 1.99 * math.cos(angle)))
        previous = node.getPos(root)
        ops._sync_site_services(0.12, game)
        assert node.getPos(root) == previous, 'Loaded shuttle advanced into worker'
        stand_at((staff.harbor_scene.ENTRANCE_ROAD_X, 12.0))
        ops._sync_site_services(0.12, game)
        assert (node.getPos(root) - previous).length() > 0.01, 'Shuttle stayed stopped after worker left'

    for shuttle in ops.local_forklifts:
        check_shuttle_transfer(shuttle, staff, root)


def check_shuttle_transfer(shuttle, staff, root):
    node, pallet = shuttle.object_node, shuttle.freight_load

    def pose_at(phase):
        shuttle.animation_phase = phase
        shuttle.update(0.0, 1.0, ())

    # Measure the two actual meshes in chassis coordinates, irrespective of how they are batched.
    pose_at(shuttle.loading_wait + 0.5)
    fork_z, deck_z = [], []
    for part in node.findAllMatches('**/+GeomNode'):
        for geom in part.node().getGeoms():
            data = geom.getVertexData()
            colors, positions = GeomVertexReader(data, 'color'), GeomVertexReader(data, 'vertex')
            while not positions.isAtEnd():
                rgb = tuple(round(v * 255) for v in tuple(colors.getData4())[:3])
                pt = node.getRelativePoint(part, positions.getData3())
                if rgb == (74, 96, 103) and pt.y < -1.30 and abs(abs(pt.x) - 0.28) < 0.06:
                    fork_z.append(pt.z)
                elif rgb == (186, 155, 113):
                    deck_z.append(pt.z)
    assert fork_z and deck_z
    gap = min(deck_z) - max(fork_z)
    assert abs(gap) < 0.001, f'{node} pallet deck is {gap:.3f} m above its tines'
    travelling_z = pallet.getZ(node)
    arrival = shuttle.loading_wait + shuttle.ferry_crossing
    release = arrival + shuttle.unloading_wait * 0.44
    pose_at((arrival + release) / 2)
    assert 0.01 < pallet.getZ(node) < travelling_z - 0.01 and not pallet.isHidden()
    pose_at(release - 0.001)
    last_carried = pallet.getPos(root)
    assert not pallet.isHidden() and abs(last_carried.z - node.getZ(root)) < 0.005
    shuttle.update(0.002, 1.0, ())
    stored = shuttle.dropped_load
    assert pallet.isHidden() and not stored.isHidden()
    assert (stored.getPos(root) - last_carried).length() < 0.001, 'Pallet jumped at release'
    assert abs(stored.getH(root) - node.getH(root)) < 0.01
    at_drop = node.getPos(root)
    pose_at(arrival + shuttle.unloading_wait + shuttle.ferry_crossing * 0.45)
    assert (node.getPos(root) - at_drop).length() > 2.0 and not stored.isHidden()
    assert (stored.getPos(root) - last_carried).length() < 0.001, 'Unloaded cargo travelled with the vehicle'
    _, rigid, _ = staff._update_shift_traffic()
    assert staff._traffic_blocks(rigid, stored.getX(root), stored.getY(root)), (
        'Workers can walk through unloaded pallet'
    )
    pose_at(shuttle.current_period - 0.001)
    shuttle.update(0.002, 1.0, ())
    assert stored.isHidden() and not pallet.isHidden(), 'Previous delivery leaked into the next cycle'


def check_strike(staff, game):
    assert game.set_salary('reduced')[0] and game.set_shift('intensive')[0]
    for _ in range(25):
        if game.strike:
            break
        assert game.advance_day()[0]
    assert game.strike
    staff.app.vessel_scene.update(0.0, 0.0, game)
    saved = game.to_dict()
    poses = set()
    for frame in range(95):
        staff.update(frame / 15, 1 / 15, game)
        for worker in staff.crew_panel:
            if worker.current_intent[0] != 'strike':
                continue
            sign = worker.protest_sign
            assert not sign.isHidden()
            # At least one palm must be on the shaft in both moving and standing poses.
            distances = [sign.getRelativePoint(elbow, Point3(0, 0, -0.246)).length() for _, elbow in worker.arm_joints]
            assert min(distances) < 0.02, 'Strike placard detached from both hands'
            poses.add(worker.is_walking)
    assert poses == {False, True}
    sign = staff.crew_panel[0].protest_sign
    captions = [n for n in sign.findAllMatches('**/+TextNode') if n.node().getText() == 'STRIKE']
    assert len(captions) == 2 and {round(n.getH(sign)) % 360 for n in captions} == {0, 180}
    assert game.to_dict() == saved
    assert game.settle_strike()[0]
    staff.update(7.0, 1 / 15, game)
    assert all(w.protest_sign.isHidden() for w in staff.crew_panel)


def check_theft_pickup(staff, game_type):
    scene = staff.theft_scene
    for seed, heavy in ((18, False), (0, True)):
        game = game_type.new_free_game(seed=seed)
        for _ in range(50):
            if game.latest_theft:
                break
            assert game.advance_day()[0]
        saved = game.to_dict()
        assert scene.start(game, 0.0) and scene.heavy == heavy
        cargo = scene.cart if heavy else scene.crate
        start = cargo.getPos()
        previous = start
        for frame in range(1, 534):
            t = frame / 60
            scene.update(t, 1 / 60, game)
            pos = cargo.getPos()
            assert not cargo.isHidden() and scene.actor.carried_case.isHidden(), 'Cargo switched meshes mid-replay'
            assert (pos - previous).length() < 0.09, 'Cargo jumped between frames'
            if t <= scene.CARRY_START:
                assert (pos - start).length() < 0.001
            if t >= scene.CARRY_START:
                for side, (_, elbow) in zip((-1, 1), scene.actor.arm_joints):
                    grip = Point3(side * 0.22, -0.55, 0.88) if heavy else Point3(side * 0.079, 0, 0.206)
                    palm = cargo.getRelativePoint(elbow, Point3(0, 0, -0.246))
                    assert (palm - grip).length() < 0.012, 'Hand lost contact with the handle'
            if heavy:
                assert abs(pos.z - start.z) < 0.001, 'Cart wheels left the apron'
            elif scene.CARRY_START < t < scene.PATH[2][0]:
                assert pos.z >= previous.z - 0.001, 'Case sank during the lift'
            previous = pos
        assert heavy or previous.z > start.z + 0.8
        scene.update(9.0, 1 / 60, game)
        assert all(node.isHidden() for node in (scene.actor.object_node, scene.crate, scene.cart))
        assert game.to_dict() == saved


def check_workbench(staff):
    worker = staff._create_crew_member('laminate', 0)
    top_z = worker.part_templates['workbench_mesh'].getTightBounds()[1].z
    for task, props in worker.TASK_TOOL_PROPS.items():
        if props[1] is None:
            continue
        worker.pose_worker(0.15, 0.0, False, task)
        _, piece = worker.active_tool_props
        bottom_z = piece.getTightBounds(worker.workbench_prop)[0].z
        assert abs(bottom_z - top_z) < 0.001, (task, 'workpiece does not rest on bench', bottom_z, top_z)

    travel = []
    for frame in range(120):
        worker.pose_worker(1 / 30, frame / 30, False, 'laminate_pose')
        roller, sheet = worker.active_tool_props
        if frame > 20:
            # Follow the actual drum through a full forward and return stroke.
            center = sheet.getRelativePoint(roller, Point3(0, 0.116, -0.012))
            assert abs(center.z - 0.042 - 0.053) < 0.006, ('roller missed the plies', center)
            assert abs(center.y) < 0.076
            travel.append(center.y)
    assert max(travel) - min(travel) > 0.08
    worker.pose_worker(0.15, 4.0, True, 'walk_pose')
    assert worker.workbench_prop.isHidden() and roller.isHidden() and sheet.isHidden()
    worker.pose_worker(0.15, 4.15, True, 'walk_pose')
    assert abs(worker.arm_joints[1][0].getH()) < 0.01, 'Rolling stance carried into the walk'

    for role, task in (('hull', 'weld_pose'), ('carpentry', 'saw_pose')):
        worker = staff._create_crew_member(role, 0)
        travel = []
        weld = task == 'weld_pose'
        tip = Point3(0.0, 0.151, -0.102) if weld else Point3(0.0, 0.164, -0.108)
        for frame in range(120):
            worker.pose_worker(1 / 30, frame / 30, False, task)
            tool, piece = worker.active_tool_props
            contact = piece.getRelativePoint(tool, tip)
            if weld and not worker.welding_sparks.isHidden():
                arc = piece.getRelativePoint(worker.welding_sparks, Point3(0))
                assert (arc - contact).length() < 0.001 and abs(arc.z - 0.088) < 0.004
            if frame < 20:
                continue
            gaze = worker.object_node.getRelativeVector(worker.head_joint, Vec3(0, 1, 0))
            assert gaze.z < -0.30, (task, 'worker looks above the bench', gaze)
            if weld:
                assert abs(contact.x) < 0.022 and abs(contact.z - 0.088) < 0.004, ('torch missed seam', contact)
            else:
                assert abs(contact.x - 0.146) < 0.005 and 0.015 < contact.z < 0.059, ('saw missed board', contact)
                assert worker.workbench_prop.getRelativePoint(tool, tip).x > 0.284, 'Teeth hit the bench'
            assert abs(contact.y) < 0.087
            travel.append(contact.y)
        assert max(travel) - min(travel) > 0.115, (task, 'tool froze in workpiece')
        worker.pose_worker(0.15, 4.0, True, 'walk_pose')
        assert worker.workbench_prop.isHidden() and tool.isHidden() and worker.safety_visor.isHidden()
        assert worker.welding_sparks.isHidden()
        worker.pose_worker(0.15, 4.15, True, 'walk_pose')
        assert worker.welding_sparks.isHidden() and abs(worker.arm_joints[1][0].getH()) < 0.01


def check(module):
    game = module.Game.load(TESTS / 'saves' / 'drydock.json')
    saved = game.to_dict()
    app = SimpleNamespace(
        game=game,
        render=NodePath('Test yard'),
        ui_fonts=(None, TextNode.getDefaultFont()),
        win=Mock(),
        setBackgroundColor=Mock(),
        BUILDING_BOUNDS=module.ShipyardApp.BUILDING_BOUNDS,
    )
    app.win.getGsg.return_value.getSupportsGlsl.return_value = False
    app.harbor_scene = module.HarborScene(app)
    app.structure_volumes = module.ShipyardApp._collect_structure_volumes(app)
    app.vessel_scene = fleet = module.FleetScene(app, app.harbor_scene)
    app.elapsed = 0.0
    app._facility_worksites = lambda: ()
    app.yard_staff = module.YardStaffScene(app, app.harbor_scene)
    check_passage(fleet.harbor_traffic_scene)
    check_theft_pickup(app.yard_staff, module.Game)
    check_yard(app.yard_staff, game)
    assert game.to_dict() == saved
    app.game = module.Game.new_free_game(seed=42)
    check_strike(app.yard_staff, app.game)
    check_workbench(app.yard_staff)
    app.game = module.Game.new_free_game(seed=42)
    check_service_zones(app.yard_staff, app.game)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
    print('PASS offshore stops and return passages, delivery clearance and yard shuttles')
