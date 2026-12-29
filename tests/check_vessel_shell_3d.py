"""Check the hull's shading, triangle winding and every catalog model at delivery."""

import argparse
import math
from pathlib import Path

from verify import TESTS, load_game


def check_cargo_foredecks(design):
    for kind in ('navy_logistics_32', 'navy_fleet_logistics_46'):
        # Before fitting the rails, the loading platform and its hardware must
        # stay within the narrowing bow at both ends of each deck panel.
        ship = design(kind, 3)
        forward = [p for p, _, _ in ship.m.vertices if -4.8 < p.y < -4.0 and p.z > 0.83]
        assert forward
        for p in forward:
            half_width, _ = design.hull_waterline(kind, p.y)
            assert abs(p.x) <= half_width + 0.001, (kind, 'loading deck overhangs bow', tuple(p))


def deck_heights(mesh, x=0.0, y=0.0):
    from panda3d.core import BitMask32, CollisionHandlerQueue, CollisionNode, CollisionRay, CollisionTraverser, NodePath

    root = NodePath('Hull deck check')
    hull = mesh.attach_vessel_mesh(root, 'Hull')
    ray = CollisionNode('Deck sounding')
    ray.setFromCollideMask(BitMask32.allOn())
    ray.setIntoCollideMask(BitMask32.allOff())
    ray.addSolid(CollisionRay(x, y, 5.0, 0.0, 0.0, -1.0))
    contact = CollisionHandlerQueue()
    traverser = CollisionTraverser()
    traverser.addCollider(root.attachNewNode(ray), contact)
    traverser.traverse(hull)
    return [entry.getSurfacePoint(root).z for entry in contact.getEntries() if entry.getSurfaceNormal(root).z > 0.8]


def check_launch_decks(game):
    design = game._NavalArchitecture
    for kind in game.BOAT_TYPES:
        if kind in design.OPEN_HULL_TYPES or kind in ('tourist_sub_16', 'bathyscaphe_10', 'navy_sub_25'):
            continue
        ready = deck_heights(game._HullConstruction(kind, 4).m)
        if kind in design.TWIN_HULL_TYPES:
            afloat = deck_heights(design(kind, 2).m)
            assert ready and afloat and abs(max(ready) - max(afloat)) < 0.001, (kind, ready, afloat)
        else:
            _, sheer = design.hull_waterline(kind, 0.0)
            assert any(abs(z - (0.72 + sheer)) < 0.012 for z in ready), (kind, ready, sheer)


def check(game):
    design = game._NavalArchitecture
    check_cargo_foredecks(design)
    check_launch_decks(game)
    # A bent length of plating must share vertices at the frames but keep its
    # chine independent of the next strake. Check both port and starboard.
    for sign in (-1, 1):
        mesh = game._VesselMesh()
        ribs = [
            ((sign * x, y, 0.0), (sign * x, y, 1.0)) for x, y in ((0.1, -2.0), (0.65, -1.0), (1.0, 0.0), (1.0, 1.0))
        ]
        mesh.add_strake(ribs, 'ABCDEF', (sign, 0.0, 0.0))
        assert len(mesh.vertices) == 2 * len(ribs)
        assert len(mesh.faces) == 2 * (len(ribs) - 1)
        for ia, ib, ic in mesh.faces:
            a, b, c = (mesh.vertices[i][0] for i in (ia, ib, ic))
            face_normal = (b - a).cross(c - a)
            assert face_normal.x * sign > 0.0
            for i in (ia, ib, ic):
                normal = mesh.vertices[i][1]
                assert normal.dot(face_normal) > 0.0 and abs(normal.length() - 1.0) < 1e-5
        assert mesh.vertices[2][1].almostEqual(mesh.vertices[3][1])
        assert not mesh.vertices[0][1].almostEqual(mesh.vertices[-1][1])

    for kind in game.BOAT_TYPES:
        ship = design(kind, 4)
        assert ship.m.faces and ship.m.vertices, kind
        assert all(math.isfinite(value) for point, normal, _ in ship.m.vertices for value in (*point, *normal)), kind
        assert all(0 <= i < len(ship.m.vertices) for tri in ship.m.faces for i in tri), kind
    print(f'PASS hull normals, winding and finished geometry of {len(game.BOAT_TYPES)} vessels')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    check(load_game(args.game.resolve()))
