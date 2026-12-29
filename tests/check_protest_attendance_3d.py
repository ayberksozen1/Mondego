"""Follow press, civil police and the site officer through a real environmental protest."""

import argparse
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from panda3d.core import NodePath, Point3, TextNode

from signing import sign_and_place
from verify import TESTS, load_game


def check(module):
    game = module.Game.new_free_game(seed=42)
    assert game.set_policy('environment', 'reduced')[0]
    job = next(o['id'] for o in game.offers if o['type'] == 'service')
    assert sign_and_place(game, job)[0] and game.assign_engineer(job)[0] and game.assign_workers(job, 3)[0]
    for _ in range(20):
        if game.protest_active:
            break
        assert game.advance_day()[0]
    assert game.protest_active and game.guard_count == 0
    app = SimpleNamespace(
        game=game,
        elapsed=0.0,
        render=NodePath('Yard'),
        ui_fonts=(None, TextNode.getDefaultFont()),
        win=Mock(),
        setBackgroundColor=Mock(),
        BUILDING_BOUNDS=module.ShipyardApp.BUILDING_BOUNDS,
        _facility_worksites=lambda: (),
    )
    app.win.getGsg.return_value.getSupportsGlsl.return_value = False
    harbor = app.harbor_scene = module.HarborScene(app)
    app.structure_volumes = module.ShipyardApp._collect_structure_volumes(app)
    fleet = app.vessel_scene = module.FleetScene(app, harbor)
    staff = app.yard_staff = module.YardStaffScene(app, harbor)
    attendance = staff.protest_attendance
    guard = staff.protection_officers[1]
    crossings = []
    last = None

    def play(seconds):
        nonlocal last
        for _ in range(round(30 * seconds)):
            dt = 1 / 30
            app.elapsed += dt
            harbor.update(app.elapsed, dt, game)
            fleet.update(app.elapsed, dt, game)
            staff.update(app.elapsed, dt, game)
            if 'guard' in attendance.responding:
                point = guard.object_node.getPos(staff.scene_root_node)
                if last is not None and (point.y < harbor.SECURITY_GATE_Y) != (last.y < harbor.SECURITY_GATE_Y):
                    assert abs(point.x - harbor.SECURITY_PEDESTRIAN_X) < 0.64, ('Guard missed pedestrian gate', point)
                    crossings.append(point.y > last.y)
                last = point
            people = [person for person in attendance.visitors.values() if not person.object_node.isHidden()]
            if 'guard' in attendance.responding:
                people.append(guard)
            neighbors = [p for p, _, _ in staff.environmental_protesters if not p.object_node.isHidden()]
            for i, person in enumerate(people):
                pos = person.object_node.getPos(staff.scene_root_node)
                for other in people[i + 1 :] + neighbors:
                    assert (pos - other.object_node.getPos(staff.scene_root_node)).length() > 0.53, (
                        'Visitors overlapped'
                    )

    def at_interview():
        assert all(attendance.responding[k] for k in ('reporter', 'camera_operator', 'community_police', 'guard'))
        assert attendance.interview_target() and guard.attention > 0.95
        for role, arm, grip in [
            ('reporter', 1, (0, 0, 0)),
            ('camera_operator', 0, (-0.085, 0.087, 0.006)),
            ('camera_operator', 1, (0.120, -0.023, 0.074)),
        ]:
            actor = attendance.visitors[role]
            prop = attendance.gear[role]
            assert not prop.isHidden() and actor.attention > 0.95
            palm = prop.getRelativePoint(actor.arm_joints[arm][1], Point3(0, 0, -0.246))
            assert (palm - Point3(*grip)).length() < 0.015, (role, 'Lost grip on press equipment')

    saved = game.to_dict()
    play(25.0)
    at_interview()
    assert game.to_dict() == saved and crossings == [True]
    assert game.set_guards(1)[0]
    saved = game.to_dict()
    play(1.0)
    at_interview()
    assert game.to_dict() == saved and staff.protection_officers[1] is guard
    hired_checkpoint = saved
    assert game.set_guards(0)[0]
    play(1.0)
    at_interview()
    for zone in ('berths', *game.zones):
        if not game.protest_active:
            break
        game.clean_zone(zone)
    assert not game.protest_active
    saved = game.to_dict()
    play(0.2)
    assert attendance.responding and not any(attendance.responding.values()) and not attendance.interview_target()
    assert not guard.object_node.isHidden()
    play(22.0)
    assert not attendance.responding and all(p.object_node.isHidden() for p in attendance.visitors.values())
    assert guard.object_node.isHidden() and crossings == [True, False]
    assert game.to_dict() == saved

    # Load a campaign where security is hired. After the same protest resolves the
    # officer must resume the old post, while outside visitors leave the yard entirely.
    game = app.game = module.Game.from_dict(hired_checkpoint)
    last = None
    crossings.clear()
    play(20.0)
    at_interview()
    assert game.clean_zone('berths')[0] and not game.protest_active
    play(22.0)
    assert game.guard_count == 1 and not guard.object_node.isHidden() and not attendance.responding
    home = staff._protection_position(1, app.elapsed, game)
    assert (guard.object_node.getPos(staff.scene_root_node) - Point3(*home[:3])).length() < 0.02
    assert crossings == [True, False]
    print('PASS press interview, hand grips, gate crossings, police and on-call guard, payroll changes and recovery')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
