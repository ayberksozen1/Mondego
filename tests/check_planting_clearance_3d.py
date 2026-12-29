"""Check the fully grown green belt against the modeled shoreline, roads and lights."""

import argparse
from bisect import bisect_right
from itertools import combinations
from math import ceil, hypot
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from panda3d.core import GeomVertexReader, Point2, loadPrcFileData

from verify import TESTS, load_game


def check(app, game):
    harbor = app.harbor_scene
    planting = harbor.perimeter_planting
    game.cash = 1_000_000
    for tier in range(1, 4):
        assert game.plant_perimeter(tier)[0]
        harbor.update(0.0, 0.0, game)
        assert [not group.isHidden() for group in planting.groups] == [i <= tier for i in (1, 2, 3)]
        assert all(tree.getSz() < 0.4 for tree, _ in planting.trees[tier - 1])
        game.day += 60
    harbor.update(0.0, 0.0, game)
    assert [len(batch) for batch in planting.trees] == [10, 10, 24]

    shore = {}
    ground = harbor.shore_terrain.node().getGeom(0).getVertexData()
    vertices = GeomVertexReader(ground, 'vertex')
    while not vertices.isAtEnd():
        vertex = vertices.getData3()
        shore[vertex.x] = min(vertex.y, shore.get(vertex.x, vertex.y))
    coast = sorted(shore)

    def bank_at(x):
        east = bisect_right(coast, x)
        a, b = coast[east - 1 : east + 1]
        return shore[a] + (shore[b] - shore[a]) * (x - a) / (b - a)

    # Raised blades need explicit clearance even where paving hides flat turf.
    tufts = harbor.grass_tufts.node()
    assert tufts.getNumGeoms() == 1
    blades = GeomVertexReader(tufts.getGeom(0).getVertexData(), 'vertex')
    assert not blades.isAtEnd() and harbor.shore_terrain.hasTexture()
    while not blades.isAtEnd():
        x, y, z = blades.getData3()
        assert y > bank_at(x) and z >= harbor.SHORE_GROUND_HEIGHT, 'Blade outside dry land'
        assert abs(y - harbor.PUBLIC_ROAD_Y) > 2.85, 'Blade on the public road'
        assert x < harbor.ENTRANCE_ROAD_X or abs(y - harbor.SERVICE_ROAD_Y) > 1.66, 'Blade on the service road'

    lamps, _ = harbor.shift_scene._street_layout()
    plots = harbor.shift_scene._permanent_plots()
    fence = []
    for path in harbor._security_fence_paths():
        for (x, y, _), (xx, yy, _) in zip(path, path[1:]):
            steps = max(1, ceil(hypot(xx - x, yy - y) * 4))
            fence.extend((x + (xx - x) * i / steps, y + (yy - y) * i / steps) for i in range(steps + 1))
    envelopes = []
    app.place_camera(0.0, snap_panel_offset=True)
    visible = [0, 0, 0]
    for i, batch in enumerate(planting.trees):
        for tree, _ in batch:
            x, y, z = tree.getPos(harbor.scene_root_node)
            assert y > bank_at(x) + 0.55, (i, x, y, 'planting bed crosses shoreline')
            lo, hi = tree.getTightBounds(harbor.scene_root_node)
            assert abs(lo.z - z) < 0.001 and abs(z - harbor.SHORE_GROUND_HEIGHT) < 0.001
            assert hi.z - lo.z > 3.0
            assert hi.y < harbor.PUBLIC_ROAD_Y - 2.85
            assert hi.x < harbor.ENTRANCE_ROAD_X - 1.91 or hi.y < harbor.SERVICE_ROAD_Y - 1.66
            assert hi.x < harbor.STAFF_GATE_X - 2.0 or lo.x > harbor.STAFF_GATE_X + 2.0
            for left, right, front, back in plots:
                assert hi.x < left or lo.x > right or hi.y < front or lo.y > back, (x, y, 'facility plot')
            for px, py in fence:
                assert not (lo.x - 0.17 < px < hi.x + 0.17 and lo.y - 0.17 < py < hi.y + 0.17), (x, y, 'fence')
            for px, py, *_ in lamps:
                assert not (lo.x - 1.05 < px < hi.x + 1.05 and lo.y - 1.05 < py < hi.y + 1.05)
            envelopes.append((lo, hi))
            visible[i] += app.port_lens.project(app.camera.getRelativePoint(tree, (0, 0, 2.1)), Point2())
    assert all(visible), 'An investment is entirely outside the default camera'
    for (a, b), (c, d) in combinations(envelopes, 2):
        assert b.x < c.x or d.x < a.x or b.y < c.y or d.y < a.y, (a, b, c, d)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src/mondego.py')
    args = parser.parse_args()
    loadPrcFileData(
        '',
        'load-display p3headlessgl\nwindow-type offscreen\nwin-size 960 600\n'
        'notify-level error\naudio-library-name null',
    )
    module = load_game(args.game.resolve())
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = module.ShipyardApp()
        try:
            game = module.Game.load(TESTS / 'saves' / 'drydock.json')
            app._install_session(game, (), '')
            check(app, game)
        finally:
            app.destroy()
    print('PASS 44 mature trees, three visible planting tiers, grass, shoreline, road and light clearances')
