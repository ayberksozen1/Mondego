"""Verify that completed construction hulls close at both end sections."""

import argparse
from math import isclose
from pathlib import Path

from verify import TESTS, load_game


def section_area(beam, sheer, flat, keel):
    profile = (
        ((0.0, keel), (0.91 * beam, keel), (0.97 * beam, 0.16))
        if flat
        else ((0.0, keel), (0.70 * beam, -0.22), (0.94 * beam, 0.24))
    )
    profile += ((beam, 0.71 + sheer),)
    return sum((a + b) * (z1 - z0) for (a, z0), (b, z1) in zip(profile, profile[1:]))


def check(module):
    design = module._NavalArchitecture
    for kind in ('training_dinghy', 'racing_dinghy', 'floating_home_6', 'canoe_3'):
        hull = module._HullConstruction(kind, 4)
        center, beam = design.TWIN_HULL_TYPES.get(kind, (0.0, design.MODEL_PALETTE[kind][1]))
        ends = design.hull_station_table(kind)
        for (y, fraction, sheer), outward in ((ends[0], -1), (ends[-1], 1)):
            expected = section_area(
                beam * fraction, sheer, kind in design.FLAT_BOTTOM_HULL_TYPES, design.keel_height(kind)
            )
            for origin in (-center, center) if center else (0.0,):
                areas = {-1: 0.0, 1: 0.0}
                for indices in hull.m.faces:
                    vertices = [hull.m.vertices[i] for i in indices]
                    a, b, c = [p for p, _, _ in vertices]
                    normal = vertices[0][1]
                    if abs(normal.y) < 0.9999 or any(abs(p.y - y) > 0.00001 for p in (a, b, c)):
                        continue
                    if center and (a.x + b.x + c.x) * origin < 0:
                        continue
                    areas[1 if normal.y > 0 else -1] += abs((b.x - a.x) * (c.z - a.z) - (b.z - a.z) * (c.x - a.x)) / 2
                assert isclose(areas[outward], expected, rel_tol=0.00001), f'{kind} has an open end at {y=}'
                if kind != 'canoe_3':  # The canoe has its own raised interior sole and smaller lining.
                    assert isclose(areas[-outward], expected, rel_tol=0.00001), f'{kind} end is invisible from inside'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
    print('PASS Training dinghy, racing dinghy, pontoon and canoe construction hull end coverage')
