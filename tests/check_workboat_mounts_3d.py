"""Verify supports for the transfer deck, dive canopy, and naval freight."""

import argparse
from pathlib import Path

from verify import TESTS, load_game


def points(ship, finish):
    result = [p for p, _, color in ship.m.vertices if color == finish]
    assert result, (ship.item_type, finish, 'missing mount geometry')
    return result


def check(module):
    design = module._NavalArchitecture
    transfer = design('crew_cat_18', 4)
    beam = points(transfer, '879591')
    assert min(p.y for p in beam) < -3.83 and max(p.y for p in beam) > -2.90
    assert min(p.x for p in beam) < -1.04 and max(p.x for p in beam) > 1.04
    assert min(p.z for p in beam) < 0.72 and abs(max(p.z for p in beam) - 0.88) < 0.001

    diver = design('dive_boat_7', 4)
    plates, poles = points(diver, '7A9892'), points(diver, 'A5B9B1')
    for x in (-1.31, 1.31):
        for y in (-2.15, 1.81):
            deck = 0.72 + diver.hull_waterline(diver.item_type, y)[1]
            plate = [p for p in plates if abs(p.x - x) < 0.081 and abs(p.y - y) < 0.091]
            support = [p for p in poles if abs(p.x - x) < 0.052 and abs(p.y - y) < 0.052]
            assert min(p.z for p in plate) < deck
            assert deck < min(p.z for p in support) < max(p.z for p in plate)

    for kind, slots, sides, base, span in (
        ('navy_logistics_32', (-3.47, -2.26, -1.05), (-0.51, 0.51), 0.943, 1.04),
        ('navy_fleet_logistics_46', (-3.24, -2.05, -0.84), (-0.52, 0.48), 0.931, 1.10),
    ):
        freighter = design(kind, 4)
        mounts = points(freighter, '536D73')
        for x in sides:
            for slot in slots:
                for offset in (-0.34, 0.34):
                    y = slot + span * offset
                    saddle = [p for p in mounts if abs(p.x - x) < 0.38 and abs(p.y - y) < 0.048]
                    deck = 0.72 + freighter.hull_waterline(kind, y)[1]
                    assert min(p.z for p in saddle) < deck and max(p.z for p in saddle) > base
    print('PASS transfer-deck beam, four canopy feet and 24 cargo saddles')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
