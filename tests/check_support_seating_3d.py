"""Check terrace seating on the live canteen, its extension and the commissioned café."""

import argparse
from pathlib import Path

from panda3d.core import GeomVertexReader, NodePath, TextNode

from verify import TESTS, load_game


def check_seats(node, tables, spacing, floor, seat):
    assert not node.isHidden()
    vertices = set()
    for path in node.findAllMatches('**/+GeomNode'):
        if path.isHidden():
            continue
        for geom in path.node().getGeoms():
            reader = GeomVertexReader(geom.getVertexData(), 'vertex')
            while not reader.isAtEnd():
                point = node.getRelativePoint(path, reader.getData3())
                vertices.add(tuple(round(v, 4) for v in point))
    for tx, y in tables:
        for x in (tx - spacing, tx + spacing):

            def contacts(height):
                return {
                    (px, py) for px, py, pz in vertices if pz == height and abs(px - x) <= 0.12 and abs(py - y) <= 0.13
                }

            assert contacts(floor) & contacts(seat), f'{node.getName()} seat at {x}, {y} has no ground support'


def check(module):
    game = module.Game.new_free_game(seed=42)
    harbor = module.HarborScene.__new__(module.HarborScene)
    harbor.scene_root_node = NodePath('Test support facilities')
    harbor.sign_font = TextNode.getDefaultFont()
    harbor._build_yard_support()
    harbor._sync_support_buildings(game)
    levels = harbor.support_level_nodes
    check_seats(levels['canteen', 1], [(2.06, -1.50)], 0.31, 0.144, 0.31)
    assert game.build_support('canteen')[0] and game.build_support('cafe')[0]
    harbor._sync_support_buildings(game)
    assert harbor.support_worksite_props['canteen', 1].isHidden()
    assert levels['cafe', 1].isHidden()
    ready = max(game.support_buildings[key]['ready_day'] for key in ('cafe', 'canteen'))
    while game.day < ready:
        assert game.advance_day()[0]
        harbor._sync_support_buildings(game)
    assert levels['canteen', 1].isHidden()
    check_seats(levels['cafe', 1], [(-1.66, -2.54), (1.66, -2.54)], 0.43, 0.155, 0.35)
    check_seats(levels['canteen', 2], [(1.96, -2.02), (2.96, -2.02), (2.63, 2.40)], 0.31, 0.144, 0.31)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
    print('PASS café and canteen seating, terrace clearance and recommissioning')
