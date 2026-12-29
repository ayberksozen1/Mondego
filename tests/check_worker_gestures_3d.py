"""Check real protest, shore-line and cast-off poses at their scene entry points."""

import argparse
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from panda3d.core import NodePath, Point3, TextNode

from signing import sign_and_place
from verify import TESTS, load_game


def open_scene(module, game):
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
    app.vessel_scene = module.FleetScene(app, harbor)
    app.yard_staff = module.YardStaffScene(app, harbor)
    return app


def update_scene(app, time_step):
    app.elapsed += time_step
    game = app.game
    app.harbor_scene.update(app.elapsed, time_step, game)
    app.vessel_scene.update(app.elapsed, time_step, game)
    app.yard_staff.update(app.elapsed, time_step, game)


def canoe_awaiting_launch(module):
    game = module.Game.new_free_game(seed=2)
    offer = next(offer['id'] for offer in game.offers if offer['type'] == 'canoe_3')
    for action in (sign_and_place(game, offer), game.assign_engineer(offer), game.assign_workers(offer, 5)):
        assert action[0], action[1]
    for _ in range(2):
        assert game.advance_day()[0]
    assert game.inspect_hull(offer)[0] and game.advance_day()[0]
    assert game.repair_hull(offer)[0]
    for _ in range(3):
        assert game.advance_day()[0]
    job = game._job(offer)
    assert job['location'] == 'slipway' and game.hull_clearance(job)
    return game, job


def palms(worker, space):
    return tuple(space.getRelativePoint(elbow, Point3(0.0, 0.0, -0.246)) for _, elbow in worker.arm_joints)


def rope_contact(worker, line):
    space = line.getParent()
    start = line.getPos()
    route = space.getRelativePoint(line, Point3(0.0, 1.0, 0.0)) - start
    positions = palms(worker, space)
    errors = []
    for palm in positions:
        progress = max(0.0, min(1.0, (palm - start).dot(route) / route.lengthSquared()))
        errors.append((palm - start - route * progress).length())
    return max(errors), (positions[0] - positions[1]).length()


def check_protest(app):
    # Set pollution below the normal protest threshold and let the scene walk in.
    app.game.pollution = 55.0
    assert app.game.protest_active
    poses, gripping_hands, heights = set(), set(), []
    last_free_palms = {}
    worst = max_free_step = 0.0
    sidestepped = False
    for _ in range(260):
        update_scene(app, 1 / 30)
        for person, _, _ in app.yard_staff.environmental_protesters:
            if person.object_node.isHidden():
                last_free_palms.pop(person, None)
                continue
            distances = tuple(palm.length() for palm in palms(person, person.protest_sign))
            grip = min(range(2), key=distances.__getitem__)
            gripping_hands.add(grip)
            worst = max(worst, distances[grip])
            poses.add(person.visible_activity)
            heights.append(person.protest_sign.getZ(person.torso_joint))
            assert distances[1 - grip] > 0.10, 'The gesturing hand crossed the sign'
            free_palm = palms(person, person.torso_joint)[1 - grip]
            if person in last_free_palms:
                previous_pose, previous_palm = last_free_palms[person]
                max_free_step = max(max_free_step, (free_palm - previous_palm).length())
                sidestepped |= previous_pose == 'protest_pose' and person.visible_activity == 'walk_pose'
            last_free_palms[person] = person.visible_activity, free_palm
    assert poses == {'walk_pose', 'protest_pose'} and gripping_hands == {0, 1}
    assert max(heights) - min(heights) > 0.25, 'Protesters never raised their signs'
    app.game.pollution = 35.0
    assert not app.game.protest_active
    for _ in range(200):
        update_scene(app, 1 / 30)
    assert all(person.object_node.isHidden() for person, _, _ in app.yard_staff.environmental_protesters)
    assert worst < 0.010, f'Placard separated from the palm by {worst:.3f} m'
    assert sidestepped and max_free_step < 0.17, f'Free hand jumped {max_free_step:.3f} m in one 30 Hz frame'


def check_mooring(app, job):
    fleet, staff = app.vessel_scene, app.yard_staff
    for _ in range(120):
        update_scene(app, 1 / 30)
    assert app.game.advance_day()[0] and job['location'] == 'dock'
    role = ('canoe_line', job['bay'])
    contacts = []
    previous = None
    approaches = set()
    for _ in range(1060):
        update_scene(app, 1 / 30)
        worker = staff.scene_staff.get(role)
        if worker is None or worker.object_node.isHidden():
            previous = None
            continue
        current = palms(worker, worker.torso_joint)
        if previous is not None:
            jump = max((hand - prior).length() for hand, prior in zip(current, previous))
            assert jump < 0.17, f'Shore worker moved a hand {jump:.3f} m in one 30 Hz frame'
        previous = current
        approaches.add(worker.visible_activity)
        lines = fleet.visual_jobs[job['id']].get('canoe_mooring_lines', ())
        if worker.visible_activity == 'mooring_pose':
            assert lines and not lines[0].isHidden()
            contacts.append(rope_contact(worker, lines[0]))
    assert {'walk_pose', 'pause_state', 'mooring_pose'} <= approaches
    assert len(contacts) >= 70
    assert app.game.paid_survey(job['id'])[0] and app.game.advance_day()[0]
    assert app.game.deliver_job(job['id'])[0]
    still_ashore = False
    for _ in range(100):
        update_scene(app, 1 / 30)
        departure = next(record for record in fleet.recent_launches if record['id'] == job['id'])
        age = app.elapsed - departure['start_reference']
        if 1.15 < age < 3.0:
            worker = staff.scene_staff[role]
            assert departure['canoe_mooring_lines'][0].isHidden()
            assert not worker.object_node.isHidden() and worker.y > -30.0
            assert worker.visible_activity == 'pause_state', 'Worker kept hauling after letting go'
            assert all(elbow.getP() < 25.0 for _, elbow in worker.arm_joints), 'Released arms did not settle'
            still_ashore = True
    assert still_ashore
    assert max(error for error, _ in contacts) < 0.02, ('Hands missed the line', max(contacts))
    assert all(0.075 < separation < 0.15 for _, separation in contacts), 'Hands did not grip separate parts of the line'


def check_strike_pickup(module):
    game = module.Game.new_free_game(seed=42)
    assert game.set_salary('reduced')[0] and game.set_shift('intensive')[0]
    while game.day < 15:
        assert game.advance_day()[0]
    app = open_scene(module, game)
    for _ in range(195):
        update_scene(app, 1 / 30)
    crew = [worker for worker in app.yard_staff.crew_panel if not worker.object_node.isHidden()]
    assert crew and all(worker.protest_sign.isHidden() for worker in crew)
    prior = {worker: palms(worker, worker.torso_joint) for worker in crew}
    assert game.advance_day()[0] and game.strike
    strikers = set()
    for _ in range(20):
        update_scene(app, 1 / 30)
        for worker in crew:
            if not worker.current_intent or worker.current_intent[0] != 'strike':
                continue
            strikers.add(worker)
            assert not worker.object_node.isHidden() and not worker.protest_sign.isHidden()
            assert min(hand.length() for hand in palms(worker, worker.protest_sign)) < 0.010
            current = palms(worker, worker.torso_joint)
            jump = max((hand - previous).length() for hand, previous in zip(current, prior[worker]))
            assert jump < 0.17, f'Worker moved a hand {jump:.3f} m in one 30 Hz frame while picking up a sign'
            prior[worker] = current
    assert len(strikers) >= 3, 'Expected workers from the previous shift to join the strike'


def check(module):
    check_protest(open_scene(module, module.Game.new_free_game(seed=42)))
    game, job = canoe_awaiting_launch(module)
    check_mooring(open_scene(module, game), job)
    check_strike_pickup(module)
    print('PASS continuous protest, strike sign pickup, and first canoe shore-line pickup and release')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
