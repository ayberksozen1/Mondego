"""Check supported yacht stairs, open tenders and the flagship's two staged pools."""

import argparse
from pathlib import Path

from check_vessel_shell_3d import deck_heights
from verify import TESTS, load_game


def finish_points(yacht, color):
    return [point for point, _, finish in yacht.m.vertices if finish == color]


def check_basin(building, handover, early_stages, floor_finish, rim_finish, water_finish):
    water = finish_points(handover, water_finish)
    assert water
    front, aft = min(p.y for p in water), max(p.y for p in water)
    center_y = (front + aft) / 2
    for yacht, filled in ((building, False), (handover, True)):
        floor = finish_points(yacht, floor_finish)
        rim = [p for p in finish_points(yacht, rim_finish) if front - 0.3 <= p.y <= aft + 0.3]
        assert floor and rim
        floor_z, water_z = max(p.z for p in floor), min(p.z for p in water)
        assert floor_z < water_z < min(p.z for p in rim)
        visible_z = max(deck_heights(yacht.m, y=center_y))
        assert abs(visible_z - (water_z if filled else floor_z)) < 0.015, 'Basin opening is covered'
    assert not finish_points(building, water_finish), 'Basin was filled before final fitting'
    for bare in early_stages:
        assert not finish_points(bare, floor_finish) and not finish_points(bare, water_finish)
    return center_y, water_z


def check(module):
    architecture = module._NavalArchitecture
    tri_deck = architecture('motor_yacht_35', 4)
    stairs = finish_points(tri_deck, 'A78467')
    for side in (-1, 1):
        for index in range(8):
            y = 2.69 + 0.192 * index
            deck = 0.72 + tri_deck.hull_waterline(tri_deck.item_type, y)[1]
            tread = [p for p in stairs if p.x * side > 0.48 and abs(abs(p.y - y) - 0.108) < 0.001]
            assert tread and min(p.z for p in tread) < deck, 'Aft tread not supported by the hull'
            assert abs(max(p.z for p in tread) - (1.418 - 0.083 * index)) < 0.001
    assert finish_points(tri_deck, '77939C'), 'Rounded flybridge shade missing'

    for kind in ('motor_yacht_28', 'superyacht_42'):
        yacht = architecture(kind, 4)
        sole = finish_points(yacht, '415E67')
        sides = finish_points(yacht, '414E50')
        assert sole and all(2.45 < p.y < 4.1 for p in sole)
        assert max(p.z for p in sole) < max(p.z for p in sides) - 0.07, 'Tender cockpit was capped'
        pads = finish_points(yacht, '708785')
        assert pads and max(p.z for p in pads) < min(p.z for p in sole)

    building = architecture('superyacht_55', 3)
    handover = architecture('superyacht_55', 4)
    early_stages = [
        architecture('superyacht_55', stage)
        for stage in (architecture.PRIMER_HULL, architecture.DRYDOCK_POWERTRAIN, architecture.DECK_FRAMING)
    ]
    pool_y, pool_z = check_basin(building, handover, early_stages, '6A9C9E', 'D8D4C6', '3D8FA3')
    spa_y, spa_z = check_basin(building, handover, early_stages, '9AB9B3', 'CDBE9F', '5FB3B9')
    # The pool lies on the aft main deck, behind the saloon; the spa is on the sun deck above it.
    assert pool_y > 2.5 and spa_y < pool_y and spa_z > pool_z + 0.9
    print('PASS supported aft stairs, two inset tenders, and visible staged flagship pool and spa')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
