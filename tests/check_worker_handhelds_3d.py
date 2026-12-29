"""Check actual glove-to-prop contact for yard carriers, readers and couriers."""

import argparse
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from panda3d.core import NodePath, Point3, TextNode, Vec3

from verify import TESTS, load_game


def palms(worker, prop):
    return [prop.getRelativePoint(elbow, Point3(0, 0, -0.246)) for _, elbow in worker.arm_joints]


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
    for index, role in enumerate(('hull', 'architect', 'visitor', 'trial')):
        worker = staff._create_crew_member(role, index, spawn=(0.0, 0.0))
        for frame in range(60):
            worker.pose_worker(1 / 30, frame / 30, True, 'walk_pose')
        previous = palms(worker, worker.object_node)
        for task, item, walking in [
            ('review_pose', 'clipboard', False),
            ('inspect_pose', 'design_tablet', False),
            ('walk_pose', 'design_tablet', True),
            ('review_pose', 'rugged_tablet', False),
            ('carried_crate', 'clipboard', True),
            ('carried_crate', None, False),
            ('walk_pose', 'document_wallet', True),
            ('review_pose', 'document_wallet', False),
            ('evacuate_pose', 'document_wallet', True),
            ('walk_pose', None, True),
        ]:
            active = (
                None if task in ('carried_crate', 'evacuate_pose') or (walking and item != 'document_wallet') else item
            )
            for frame in range(90):
                worker.pose_worker(1 / 30, frame / 30, walking, task, handheld=item)
                points = palms(worker, worker.object_node)
                travel = max((a - b).length() for a, b in zip(previous, points))
                assert travel < 0.13, ('Hand snapped between poses', role, task, item, frame, travel)
                previous = points
                shown = worker.active_handheld
                assert all(node.isHidden() == (key != shown) for key, node in worker.handheld_props.items())
                if frame < 16:
                    # While the support hand opens/closes, the carrying hand keeps contact even during stow.
                    if shown in ('clipboard', 'design_tablet', 'rugged_tablet'):
                        width = 0.17 if shown == 'clipboard' else 0.179
                        grip = palms(worker, worker.handheld_props[shown])[1]
                        assert abs(grip.x + width) < 0.015 and abs(grip.y) < 0.016 and -0.12 < grip.z < 0.13
                    if not worker.carried_case.isHidden():
                        grip = palms(worker, worker.carried_case)[1]
                        assert abs(grip.x - 0.24) < 0.02 and abs(grip.z + 0.105) < 0.02
                    continue
                assert shown == active
                assert worker.carried_case.isHidden() == (task != 'carried_crate')
                if task == 'carried_crate':
                    for side, palm in zip((-1, 1), palms(worker, worker.carried_case)):
                        assert (
                            abs(palm.x - side * 0.24) < 0.02 and abs(palm.y) < 0.145 and abs(palm.z + 0.105) < 0.02
                        ), ('Palm lost the lower case edge', role, walking, palm)
                elif active == 'document_wallet':
                    wallet = worker.handheld_props[active]
                    grip = palms(worker, wallet)[1]
                    _, high = wallet.getTightBounds(wallet)
                    # The handle is the mesh's highest bar, with a 14 mm tube radius.
                    assert (
                        abs(grip.x) < 0.081 and abs(grip.y - 0.007) < 0.015 and abs(grip.z - (high.z - 0.014)) < 0.016
                    ), ('Courier missed the handle', role, walking, grip, high)
                    up = worker.object_node.getRelativeVector(wallet, Vec3.up()).normalized()
                    assert up.z > 0.99, 'Case tipped with the forearm'
                elif active:
                    board = worker.handheld_props[active]
                    width = 0.17 if active == 'clipboard' else 0.179
                    for side, palm in zip((1, -1), palms(worker, board)):
                        assert abs(palm.y) < 0.016 and abs(palm.x - side * width) < 0.015 and -0.12 < palm.z < 0.10, (
                            'Palm missed the edge of the document',
                            role,
                            active,
                            palm,
                        )
                    eye = board.getRelativePoint(worker.head_joint, Point3(0.0, 0.08, 0.10))
                    assert eye.y > 0.05 and worker.torso_joint.getRelativeVector(board, Vec3.up()).z > 0.25
                supporting = task == 'carried_crate' or active in ('clipboard', 'design_tablet', 'rugged_tablet')
                assert worker.hand_grips == (supporting, supporting or active == 'document_wallet')
        # Brief traffic stops can reverse a visitor's reach while the board is halfway out.
        for reading, count in ((True, 5), (False, 3), (True, 20), (False, 20)):
            for frame in range(count):
                worker.pose_worker(
                    1 / 30, frame / 30, not reading, 'review_pose' if reading else 'walk_pose', handheld='clipboard'
                )
                points = palms(worker, worker.object_node)
                assert max((a - b).length() for a, b in zip(previous, points)) < 0.13
                previous = points
            if count >= 20:
                assert worker.clipboard_prop.isHidden() != reading
    print('PASS case, courier and three reading props retain their grips across lifts, stows and interrupted reaches')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
