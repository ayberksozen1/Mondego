"""Check the fitted single-handed dinghy deck against the actual 3D hull contour and cockpit."""

import argparse
from math import isclose
from pathlib import Path

from verify import TESTS, load_game


def check(module):
    design = module._NavalArchitecture
    for stage in (3, 4):
        boat = design('racing_dinghy', stage)
        outline = [(y, 0.98 * beam * boat.half_beam) for y, beam, _ in boat.RACING_DINGHY_HULL_STATIONS]
        area = sum((y1 - y0) * (w0 + w1) for (y0, w0), (y1, w1) in zip(outline, outline[1:]))
        cockpit_front, cockpit_aft, half_width = -0.68, 1.96, 0.755
        deck_area = 0.0
        for triangle in boat.m.faces:
            points = [boat.m.vertices[i] for i in triangle]
            if points[0][2] not in ('ECE5CC', 'E7DFC1') or points[0][1].z < 0.9:
                continue
            a, b, c = [p for p, _, _ in points]
            for p in (a, b, c):
                assert abs(p.x) <= 0.98 * boat.hull_waterline('racing_dinghy', p.y)[0] + 0.00001, (
                    'Deck projects outside the hull'
                )
            x, y = (a.x + b.x + c.x) / 3.0, (a.y + b.y + c.y) / 3.0
            assert abs(x) >= half_width or not cockpit_front < y < cockpit_aft, 'Cockpit covered by deck'
            deck_area += abs((b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)) / 2.0
        assert isclose(deck_area, area - (cockpit_aft - cockpit_front) * 2.0 * half_width, abs_tol=0.0001), (
            'Gaps in the deck'
        )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
    print('PASS single-handed dinghy outfitting and finished deck, hull perimeter and open cockpit')
