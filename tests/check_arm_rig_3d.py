"""Check both arm chains and hand shapes across body scales and task transitions."""

import argparse
import math
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from panda3d.core import NodePath, Point3, TextNode, Vec3

from verify import TESTS, load_game


def check(module):
    app = SimpleNamespace(
        game=module.Game.new_free_game(seed=42),
        render=NodePath('Yard'),
        elapsed=0.0,
        ui_fonts=(None, TextNode.getDefaultFont()),
        win=Mock(),
        setBackgroundColor=Mock(),
    )
    app.win.getGsg.return_value.getSupportsGlsl.return_value = False
    harbor = app.harbor_scene = module.HarborScene(app)
    staff = module.YardStaffScene(app, harbor)
    for index in range(5):
        worker = module._YardWorker(staff, index, role='hull')
        torso = worker.torso_joint
        for arm, side in enumerate((-1, 1)):
            shoulder, elbow = worker.arm_joints[arm]
            for i in range(41):
                grip = Point3(side * 0.03, 0.31 + 0.04 * math.sin(i * 0.15), 0.17 + i * 0.01)
                assert worker.reach_for(arm, torso, grip, 0.246)
                hand = torso.getRelativePoint(elbow, Point3(0.0, 0.0, -0.246))
                assert (hand - grip).length() < 1e-5, (index, arm, grip, hand)
                assert elbow.getX(torso) * side > 0.205, 'Elbow folded into the chest'
            origin = shoulder.getPos()
            for offset in (Vec3.zero(), Vec3(side * 0.65, -0.55, -0.85), Vec3(0.0, 0.80, 0.0)):
                assert not worker.reach_for(arm, torso, origin + offset, 0.246)
                hand = torso.getRelativePoint(elbow, Point3(0.0, 0.0, -0.246))
                assert abs((hand - origin).length() - (0.533 if offset.length() else 0.041)) < 1e-5
            old = shoulder.getQuat()
            worker.reach_for(arm, torso, Point3(0.0, 0.3, 0.45), 0.246, 0.0)
            assert abs(old.dot(shoulder.getQuat())) > 0.99999
        for task, walking, handheld, grips in (
            ('walk_pose', True, None, (False, False)),
            ('saw_pose', False, None, (False, True)),
            ('measure_pose', False, None, (True, True)),
            ('pause_state', False, None, (False, False)),
            ('review_pose', False, 'clipboard', (True, True)),
            ('evacuate_pose', True, None, (False, False)),
            ('walk_pose', True, 'document_wallet', (False, True)),
            ('carried_crate', True, None, (True, True)),
            ('inspect_pose', False, None, (False, False)),
        ):
            for frame in range(19):
                worker.pose_worker(1 / 30, 2.0 + frame / 30, walking, task, handheld=handheld)
                if frame == 0 and handheld == 'clipboard':
                    assert worker.hand_grips == (False, True), 'Both hands closed before the board was raised'
            assert tuple(s.getVisibleChild() for s in worker.hand_switches) == grips, (task, grips)
        previous = None
        for task in (
            'pause_state',
            'walk_pose',
            'inspect_pose',
            'walk_pose',
            'evacuate_pose',
            'pause_state',
            'evacuate_pose',
            'walk_pose',
        ):
            walking = task in ('walk_pose', 'evacuate_pose')
            for frame in range(60):
                worker.pose_worker(1 / 30, frame / 30, walking, task)
                hands = [torso.getRelativePoint(el, Point3(0.0, 0.0, -0.246)) for _, el in worker.arm_joints]
                if previous:
                    step = max((a - b).length() for a, b in zip(hands, previous))
                    assert step < 0.17, (task, 'unloaded arm jumped in a single frame', step)
                previous = hands
    print('PASS mirrored arm reach, elbow clearance, anatomical limits and grip release on five body scales')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
