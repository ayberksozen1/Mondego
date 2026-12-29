"""Verify that the dinghy rigging and sailing yacht fittings reach their supports."""

import argparse
from math import hypot
from pathlib import Path

from check_passenger_fittings_3d import _surface_heights
from verify import TESTS, load_game


def _points(vessel, color):
    return [point for point, _, tint in vessel.m.vertices if tint == color]


def check(module):
    design = module._NavalArchitecture
    for kind, casing in (('training_dinghy', 'B8AD8E'), ('racing_dinghy', 'C9C18F')):
        raw = design(kind, 2)
        fitted = design(kind, 3)
        complete = design(kind, 4)
        floor = max(_surface_heights(fitted, 0.0, 0.04, 'C0BA9F'))
        assert not _points(raw, casing)
        for boat in (fitted, complete):
            case = _surface_heights(boat, 0.0, 0.04, casing)
            assert case and min(case) <= floor < max(case), (kind, 'daggerboard case')
            hinges = _points(boat, '81948C')
            blade = _points(boat, '4B6471')
            assert hinges and blade and max(point.y for point in hinges) > min(point.y for point in blade)
        assert not _points(fitted, '6A7E7C'), (kind, 'sail fitted too early')
        tie = _points(complete, '6A7E7C')
        for x, y, z in (
            (0.415, 3.65, 2.592),
            (0.459 if kind == 'training_dinghy' else 0.477, 3.66 if kind == 'training_dinghy' else 3.67, 2.60),
        ):
            assert any((point.x - x) ** 2 + (point.y - y) ** 2 + (point.z - z) ** 2 < 0.04**2 for point in tie), (
                kind,
                'clew attachment',
            )
        assert bool(_points(complete, '9E7C57')) == (kind == 'training_dinghy'), (kind, 'sprit')
        assert bool(_points(complete, 'B0C7CA')) == (kind == 'racing_dinghy'), (kind, 'luff sleeve')
        if kind == 'racing_dinghy':
            for y in (0.70, 1.60):
                floor = max(_surface_heights(complete, 0.0, y, 'C0BA9F'))
                socket = _surface_heights(complete, 0.0, y, '798F87')
                strap = _surface_heights(complete, 0.0, y, '536B73')
                assert min(socket) <= floor and min(strap) <= max(socket), 'hiking strap socket'

    for stage in (3, 4):
        cruiser = design('sailing_yacht_12', stage)
        deck = max(_surface_heights(cruiser, 0.0, 0.0, cruiser.vessel_deck))
        sill = _surface_heights(cruiser, 0.0, 0.0, 'CECFC5')
        assert sill and min(sill) <= deck <= 0.86 <= max(sill), 'saloon coaming'
        deck = max(_surface_heights(cruiser, 0.0, 3.18, cruiser.vessel_deck))
        foot = _surface_heights(cruiser, 0.0, 3.18, 'A4B2AB')
        assert foot and min(foot) <= deck < max(foot), 'helm is clear of deck'
        rim = _points(cruiser, '45646B')
        assert rim and min(hypot(point.x, point.z - 1.24) for point in rim) > 0.25, 'helm has no open rim'
        assert _points(cruiser, 'AABAB1'), 'wheel has no spokes'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
    print('PASS Training dinghy sprit rig, racing dinghy footwell and sailing yacht helm supports')
