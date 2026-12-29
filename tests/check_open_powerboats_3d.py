"""Measure the actual beam, helm headroom and visibility of the two small powerboats."""

import argparse
from pathlib import Path

from panda3d.core import (
    BitMask32,
    CollisionHandlerQueue,
    CollisionNode,
    CollisionRay,
    CollisionTraverser,
    NodePath,
)

from verify import TESTS, load_game


def hits(mesh, origin, direction):
    """Intersect the actual mesh rendered by the game in design coordinates."""
    ray = CollisionNode('Measurement')
    ray.setFromCollideMask(BitMask32.allOn())
    ray.setIntoCollideMask(BitMask32.allOff())
    ray.addSolid(CollisionRay(*origin, *direction))
    node = mesh.attachNewNode(ray)
    contacts = CollisionHandlerQueue()
    traverser = CollisionTraverser()
    traverser.addCollider(node, contacts)
    traverser.traverse(mesh)
    points = [entry.getSurfacePoint(mesh) for entry in contacts.getEntries()]
    node.removeNode()
    return points


def check(game):
    for kind in ('harbor_rib', 'day_cruiser'):
        boat = game._NavalArchitecture(kind, 4)
        scale = boat.model_length / 10
        root = NodePath('Boat studio')
        mesh = boat.m.attach_vessel_mesh(root, kind)
        if kind == 'harbor_rib':
            low, high = mesh.getTightBounds()
            beam = (high.x - low.x) * scale
            assert abs(beam - game.BOAT_TYPES[kind]['beam']) < 0.02, ('collar exceeds beam', beam)
        else:
            for x, y in ((0.0, 0.20), (0.10, 0.94), (-0.10, 0.94)):
                z = 0.72 + boat.hull_waterline(kind, y)[1]
                roof = hits(mesh, (x, y, z + 0.01), (0.0, 0.0, 1.0))
                assert roof, 'A standing helmsman should be under the canopy'
                headroom = (min(p.z for p in roof) - z) * scale
                assert headroom > 1.80, ('insufficient headroom', x, y, headroom)
        for side in (-1, 1):
            color = boat.sidelight_color(side)
            lens = [p for p, _, finish in boat.m.vertices if finish == color]
            y = (min(p.y for p in lens) + max(p.y for p in lens)) / 2
            z = (min(p.z for p in lens) + max(p.z for p in lens)) / 2
            outer = side * (max(side * p.x for p in lens) + 0.002)
            assert not hits(mesh, (outer, y, z), (side, 0.0, 0.0)), (kind, 'hidden sidelight', side)
        root.removeNode()
    print('PASS inflated beam, standing clearance at three points and four unobstructed sidelights')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    check(load_game(args.game.resolve()))
