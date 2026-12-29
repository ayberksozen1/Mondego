"""Replay a crane service and office rounds beside parked and working forklifts."""

import argparse
import math
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from panda3d.core import loadPrcFileData

from check_workshop_receiving_3d import Replay, succeed
from verify import TESTS, load_game


def check(module, scene):
    from yard_sim.scene.pedestrian_traffic import shuttle_footprint, warehouse_forklift_footprint

    game = module.Game.new_free_game(seed=42)
    succeed(game.service_maintenance_group('crane'))
    scene.install(game)
    saved = game.to_dict()
    ops = scene.ops
    warehouse = ops.delivery_forklift
    shuttle = max(ops.local_forklifts, key=lambda truck: truck.source_position[0])
    travel_disc_samples, office_posts = [], set()
    station_times, previous = {}, {}
    longest_step = {'mechanical': 0.0, 'electrical': 0.0, 'architect': 0.0}
    east_x = []
    min_parked_clearance = math.inf

    for time in scene.frames(110):
        assert not warehouse.isHidden() and not ops.current_freight['forklift']
        parked = warehouse_forklift_footprint(
            warehouse.getX(), warehouse.getY(), warehouse.getH(), ops.FORKS_REACH, False
        )
        lift = shuttle.object_node
        assert not lift.isHidden()
        east_x.append(lift.getX())
        travel_disc_samples.extend(
            shuttle_footprint(lift.getX(), lift.getY(), lift.getH(), not shuttle.freight_load.isHidden())
        )

        for person in scene.app.yard_staff.crew_panel:
            if person.object_node.isHidden():
                continue
            at_office = person.scene_role == ('architect', 0)
            on_service = person.current_intent == ('maintenance', ('crane', True))
            if not (at_office or on_service):
                continue
            role = person.trade
            position = (person.x, person.y)
            if role in previous:
                longest_step[role] = max(longest_step[role], math.dist(previous[role], position))
            previous[role] = position
            if at_office and not person.target_point and not person.is_walking:
                office_posts.add(position)
            if on_service:
                for x, y, radius2 in parked:
                    gap = math.dist(position, (x, y)) - math.sqrt(radius2)
                    min_parked_clearance = min(min_parked_clearance, gap)
                if not person.target_point and person.visible_activity == 'repair_pose':
                    assert math.dist(position, ops.FORKLIFT_PARK) < 4.0, 'Repair crew stopped off site'
                    station_times.setdefault(role, time)

    assert game.to_dict() == saved
    assert min_parked_clearance >= -0.01, f'Worker inside the parked forklift by {-min_parked_clearance:.2f} m'
    assert set(station_times) == {'mechanical', 'electrical'}, f'Repair posts reached: {station_times}'
    assert max(station_times.values()) <= 35.0, f'Crew still circling the parked forklift: {station_times}'
    assert max(longest_step.values()) <= 0.30, f'Worker jumped between adjacent frames: {longest_step}'
    assert max(east_x) - min(east_x) > 10.0, 'The yard shuttle did not visit both ends of its lane'
    assert len(office_posts) >= 2, 'The architect did not visit the office rounds'
    # A worker may cross the lane, but a standing work post must leave the entire
    # vehicle free to pass, including the forward tines and the loaded pallet.
    office_gap = min(
        math.dist(post, (x, y)) - math.sqrt(radius2) for post in office_posts for x, y, radius2 in travel_disc_samples
    )
    assert office_gap >= -0.01, f'Office work post is {-office_gap:.2f} m inside the shuttle lane'
    return station_times, office_gap


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    if sys.platform.startswith('linux'):
        loadPrcFileData('forklift workstations', 'load-display p3headlessgl')
    loadPrcFileData(
        'forklift workstations', 'window-type offscreen\nwin-size 640 400\nnotify-level error\naudio-library-name null'
    )
    module = load_game(args.game.resolve())
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = module.ShipyardApp()
        try:
            arrivals, margin = check(module, Replay(app))
            print(
                f'PASS parked and moving forklift clearance, repair arrivals {arrivals}, office margin {margin:.2f} m'
            )
        finally:
            app.destroy()
