"""Check deck contact for pedal bearings, yacht furnishings and excursion rails."""

import argparse
from pathlib import Path

from verify import TESTS, load_game


def _surface_heights(model, x, y, color):
    """Intersect the actual mesh triangles with a vertical line."""
    heights = []
    for triangle in model.m.faces:
        vertices = [model.m.vertices[i] for i in triangle]
        if vertices[0][2] != color:
            continue
        a, b, c = [point for point, _, _ in vertices]
        determinant = (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)
        if abs(determinant) < 1e-8:
            continue
        u = ((x - a.x) * (c.y - a.y) - (y - a.y) * (c.x - a.x)) / determinant
        v = ((b.x - a.x) * (y - a.y) - (b.y - a.y) * (x - a.x)) / determinant
        if u >= -1e-6 and v >= -1e-6 and u + v <= 1.0 + 1e-6:
            heights.append(a.z + u * (b.z - a.z) + v * (c.z - a.z))
    return heights


def _seated(model, x, y, base, surface, fitting):
    heights = _surface_heights(model, x, y, base)
    assert heights, (model.item_type, x, y, 'missing foundation')
    assert min(heights) <= surface + 1e-5, (model.item_type, x, y, 'foundation floats')
    assert max(heights) >= fitting - 1e-5, (model.item_type, x, y, 'fitting floats')


def check(module):
    architecture = module._NavalArchitecture
    for stage in (3, 4):
        pedalo = architecture('pedalo_4', stage)
        for x in (-1.04, -0.70, 0.70, 1.04):
            deck = max(_surface_heights(pedalo, x, -0.58, 'E8D39D'))
            axle = min(_surface_heights(pedalo, x, -0.58, '536A70'))
            _seated(pedalo, x, -0.58, '71847C', deck, axle)

        for kind, seats in (
            ('yacht', ((-0.66, 3.35, 0.84), (0.66, 3.35, 0.84), (0.0, 2.97, 0.85))),
            ('motor_yacht_22', ((0.0, 3.35, 0.83),)),
        ):
            yacht = architecture(kind, stage)
            for x, y, furniture_bottom in seats:
                deck = max(_surface_heights(yacht, x, y, yacht.vessel_deck))
                _seated(yacht, x, y, 'A49070', deck, furniture_bottom)
            if kind == 'yacht':
                for x in (-0.78, 0.78):
                    deck = max(_surface_heights(yacht, x, 2.38, yacht.vessel_deck))
                    post = min(_surface_heights(yacht, x, 2.38, '536C72'))
                    assert post <= deck + 1e-5, (kind, x, 'hardtop post floats')

        ferry = architecture('coastal_ferry', stage)
        for x in (-0.953, 0.953):
            for y in (-0.30, 0.65, 1.65, 2.70):
                roof = max(_surface_heights(ferry, x, y, 'CAC7A6'))
                _seated(ferry, x, y, 'B59D78', roof, 1.842)
                post = min(_surface_heights(ferry, x, y, '849F9C'))
                _seated(ferry, x, y, '648681', 1.85, post)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
    print('PASS deck-mounted pedalo bearings, yacht fittings and coastal ferry safety rails')
