"""Verify that the berth's contact shadow stays below both sailing dinghy cockpits."""

import argparse
from pathlib import Path

from panda3d.core import NodePath

from verify import TESTS, load_game


def check(module):
    harbor = module.HarborScene.__new__(module.HarborScene)
    berth = NodePath('Test berth')
    hull = berth.attachNewNode('Dinghy')
    shadow = berth.attachNewNode('Water shadow')
    for kind in ('training_dinghy', 'racing_dinghy'):
        hull.setPos(*harbor.job_position({'type': kind, 'location': 'dock', 'bay': 0}, dock_level=0))
        module.FleetScene._place_mesh_shadow(shadow, hull)
        for stage in (2, 3, 4):
            boat = module._NavalArchitecture(kind, stage)
            lining = [p for p, _, color in boat.m.vertices if color == 'C0BA9F']
            assert lining and min(p.z for p in lining) < 0.24, 'Expected a recessed cockpit'
            hull.setScale(boat.model_length / 10.0)
            for roll in (-0.82, 0.0, 0.82):  # The unprotected berth reaches 0.814° in a storm.
                hull.setR(roll)
                sole_z = min(berth.getRelativePoint(hull, p).z for p in lining)
                assert sole_z > shadow.getZ(berth), f'{kind} hull shadow reaches inside at {roll=}'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
    print('PASS Training and racing dinghy cockpit clearance through maximum berth roll')
