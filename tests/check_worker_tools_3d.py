"""Exercise the articulated hands, tool contacts and paint direction on native Panda3D meshes."""

import argparse
from pathlib import Path
from types import SimpleNamespace

from panda3d.core import NodePath, Point3, TextNode, Vec3

from verify import TESTS, load_game


def _staff(module):
    # Use the same meshes, arm joints and equipment that the yard creates for its roster.
    staff = module.YardStaffScene.__new__(module.YardStaffScene)
    staff.harbor_scene = SimpleNamespace(sign_font=TextNode.getDefaultFont())
    staff.scene_root_node = NodePath('Work cell')
    staff.strike_placard = NodePath('Placard')
    staff.part_templates = [staff._create_mesh(style) for style in range(4)]
    staff.workwear_templates = {}
    staff.crew_panel = []
    return staff


def _sample(worker, task):
    tool, *parts = worker.active_tool_props
    left, right = (elbow for _, elbow in worker.arm_joints)
    grip = right.getRelativePoint(tool, Point3(0))
    assert (grip - Point3(0, 0, -0.251)).length() < 0.001, (task, 'tool left the hand', grip)
    anchor = parts[0] if parts else worker.torso_joint
    if task in ('mechanical_pose', 'repair_pose'):
        motor = task == 'mechanical_pose'
        bolt = Point3(0.068, -0.018, 0.180) if motor else Point3(0.135, -0.032, 0.121)
        jaws = anchor.getRelativePoint(tool, Point3(0, 0.161, 0.055))
        assert (bolt - jaws).length() < 0.003, (task, 'jaws missed the fastener', jaws)
        support = Point3(-0.126, -0.075, 0.126) if motor else Point3(-0.151, -0.063, 0.095)
        motion = tool.getH(anchor)
    elif task == 'electrical_pose':
        tip = anchor.getRelativePoint(tool, Point3(0.011, 0.154, -0.025))
        assert abs(tip.x - 0.029) < 0.003 and abs(tip.z - 0.132) < 0.003
        assert 0.012 < tip.y < 0.036, ('probe missed test socket', tip)
        support = Point3(-0.146, -0.060, 0.108)
        motion = tip.y
    elif task == 'surface_pose':
        support = Point3(-0.168, -0.072, 0.070)
        pad = anchor.getRelativePoint(tool, Point3(0.0, 0.077, -0.046))
        assert abs(pad.z - 0.054) < 0.003 and abs(pad.y + 0.034) <= 0.025
        motion = pad.x
    elif task == 'laminate_pose':
        support = Point3(-0.168, -0.072, 0.077)
        motion = anchor.getRelativePoint(tool, Point3(0, 0.116, -0.054)).y
    elif task == 'saw_pose':
        support = Point3(-0.197, -0.077, 0.099)
        motion = anchor.getRelativePoint(tool, Point3(0, 0.164, -0.108)).y
    elif task == 'paint_pose':
        nozzle = anchor.getRelativePoint(tool, Point3(0, 0.170, 0.014))
        aim = anchor.getRelativeVector(tool, Vec3(0, 1, 0))
        assert aim.z < -0.5, ('spray points away from panel', aim)
        distance = (0.054 - nozzle.z) / aim.z
        hit = nozzle + aim * distance
        assert 0.168 < distance < 0.172 and abs(hit.x) < 0.1 and abs(hit.y) < 0.005, (distance, hit)
        return hit.x
    elif task == 'measure_pose':
        palm = tool.getRelativePoint(left, Point3(0, 0, -0.246))
        assert (palm - Point3(-0.203, 0.051, -0.091)).length() < 0.003, ('sample unsupported', palm)
        return tool.getP(anchor)
    else:  # signal paddle
        disc = anchor.getRelativePoint(tool, Point3(0, 0, -0.302))
        hand = anchor.getRelativePoint(tool, Point3(0))
        assert disc.z > hand.z + 0.23 and disc.z > 0.7
        return disc.x
    palm = anchor.getRelativePoint(left, Point3(0, 0, -0.246))
    assert (palm - support).length() < 0.008, (task, 'support hand missed its hold', palm)
    return motion


def _check_handoffs(staff):
    roles = {
        'weld_pose': 'hull',
        'saw_pose': 'carpentry',
        'laminate_pose': 'laminate',
        'surface_pose': 'laminate',
        'paint_pose': 'laminate',
        'electrical_pose': 'electrical',
        'mechanical_pose': 'mechanical',
        'repair_pose': 'mechanical',
        'measure_pose': 'construction',
        'signal_pose': 'logistics',
    }
    for task, trade in roles.items():
        worker = staff._create_crew_member(trade, 0, spawn=(0, 0))
        for offset in (0.0, 11.38, 29.61):
            last = None
            time = offset
            for mode, count in (
                ('walk_pose', 50),
                (task, 42),
                ('walk_pose', 45),
                (task, 36),
                ('pause_state', 30),
                (task, 36),
            ):
                for frame in range(count):
                    time += 1 / 30
                    worker.pose_worker(1 / 30, time, mode == 'walk_pose', mode)
                    palms = [
                        worker.object_node.getRelativePoint(elbow, Point3(0, 0, -0.246))
                        for _, elbow in worker.arm_joints
                    ]
                    if last is not None:
                        step = max((hand - prior).length() for hand, prior in zip(palms, last))
                        assert step < 0.18, (task, mode, frame, 'hand jumped', step)
                    if mode == task:
                        tool = worker.active_tool_props[0]
                        assert (
                            worker.arm_joints[1][1].getRelativePoint(tool, Point3(0)) - Point3(0, 0, -0.251)
                        ).length() < 0.001
                        if task == 'weld_pose' and not worker.welding_sparks.isHidden():
                            _, piece = worker.active_tool_props
                            spark = piece.getRelativePoint(worker.welding_sparks, Point3(0))
                            assert abs(spark.z - 0.088) < 0.004 and abs(spark.x) < 0.022
                    else:
                        assert worker.active_tool_props is None and worker.workbench_prop.isHidden()
                    last = palms


def _check_quayside_equipment(staff):
    diver = staff._create_crew_member('diver', 0, spawn=(0, 0))
    deckhand = staff._create_crew_member('deckhand', 0, spawn=(0, 0))
    palm = Point3(0, 0, -0.246)
    for frame in range(90):
        on_station = 12 <= frame < 70
        for person, duty in ((diver, 'dive_gauge_pose'), (deckhand, 'line_check_pose')):
            person.pose_worker(1 / 30, frame / 30, not on_station, duty if on_station else 'walk_pose')
        if not on_station:
            assert deckhand.check_line.isHidden()
        elif frame >= 24:
            assert not deckhand.check_line.isHidden()
            for (_, elbow), grip in zip(deckhand.arm_joints, (Point3(-0.226, 0, 0), Point3(0))):
                assert (deckhand.check_line.getRelativePoint(elbow, palm) - grip).length() < 0.003
            left, right = (elbow for _, elbow in diver.arm_joints)
            assert not left.find('**/Wrist dive computer').isEmpty()
            eye = left.getRelativePoint(diver.head_joint, Point3(0.0, 0.08, 0.145))
            assert (eye - Point3(0, 0.062, -0.169)).normalized().y > 0.80, 'Dial faces away from diver'
            assert (left.getRelativePoint(right, palm) - Point3(0.005, -0.055, -0.165)).length() < 0.003


def check(module):
    staff = _staff(module)
    _check_handoffs(staff)
    _check_quayside_equipment(staff)
    travel = {
        'mechanical_pose': 35.0,
        'repair_pose': 35.0,
        'electrical_pose': 0.018,
        'saw_pose': 0.13,
        'surface_pose': 0.10,
        'laminate_pose': 0.08,
        'paint_pose': 0.16,
        'measure_pose': 8.0,
        'signal_pose': 0.25,
    }
    for style in range(5):
        worker = staff._create_crew_member('mechanical', style, spawn=(0, 0))
        for task, expected in travel.items():
            cycle = []
            for frame in range(120):
                worker.pose_worker(1 / 30, frame / 30, False, task)
                if frame >= 24:
                    cycle.append(_sample(worker, task))
            assert max(cycle) - min(cycle) > expected, (task, 'no complete tool stroke')
            props = worker.active_tool_props
            worker.pose_worker(1 / 30, 4.0, True, 'walk_pose')
            assert all(prop.isHidden() for prop in props) and worker.workbench_prop.isHidden()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
    print('PASS workbench tool contacts, support hands, spray aim, caliper and signal paddle')
