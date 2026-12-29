"""Check real rendered fender contact faces at every normal berth size and the deep pier."""

import argparse
from pathlib import Path

from panda3d.core import GeomVertexReader

from check_worker_gestures_3d import open_scene, update_scene
from verify import TESTS, load_game


def contact_vertices(root, batch):
    assert not batch.isEmpty() and batch.node().getNumGeoms() == 1, 'Keep fenders in the existing opaque batch'
    data = batch.node().getGeom(0).getVertexData()
    colors = GeomVertexReader(data, 'color')
    vertices = GeomVertexReader(data, 'vertex')
    points = []
    while not colors.isAtEnd():
        color, vertex = colors.getData4f(), vertices.getData3f()
        if tuple(round(float(c) * 255) for c in (color.x, color.y, color.z)) == (38, 53, 52):
            points.append(root.getRelativePoint(batch, vertex))
    assert points, batch.getName()
    return points


def check(module):
    game = module.Game.load(TESTS / 'saves/handover.json')
    app = open_scene(module, game)
    update_scene(app, 1 / 30)
    harbor = app.harbor_scene
    root = harbor.scene_root_node
    for berth, variants in enumerate(harbor.pontoon_level_models):
        for level, variant in enumerate(variants):
            center = harbor.pontoon_x(berth, dock_level=level)
            tip = harbor.PONTOON_END_DEPTHS[level]
            points = contact_vertices(root, variant.find('Deck, piles, bollards and access'))
            assert {round(float(p.x - center), 2) for p in points} == {-0.74, 0.74}
            assert min(p.z for p in points) < 0 < max(p.z for p in points)
            assert all(tip + 0.71 < p.y < -0.10 for p in points), 'Pad entered the access or rounding at the pier head'
            assert all(p.x > center or abs(p.y + 10.3) > 0.48 for p in points), 'Pad blocked the rescue ladder'

    quay = contact_vertices(root, root.find('Buildings and equipment'))
    assert all(abs(p.y - 1.55) < 0.001 for p in quay)
    assert all(
        abs(p.x - position + offset) > 0.63
        for p in quay
        for position in harbor.BERTH_POSITIONS_X
        for offset in harbor.PONTOON_LATERAL_OFFSETS
    )

    deep = contact_vertices(root, harbor.drydock_scene.find('Basin, quays and seals'))
    assert all(abs(p.x - 27.355) < 0.001 for p in deep)
    assert all(harbor.DEEP_PIER_END_Y + 2.2 < p.y < -4.0 for p in deep)
    print('PASS batched rubber faces and clear access at all twelve pontoons, seawall and deep berth')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
