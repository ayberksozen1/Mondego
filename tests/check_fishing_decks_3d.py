"""Sound the skiff cockpit and the trawler's hauling alley on the actual Panda meshes."""

import argparse
from pathlib import Path

from verify import TESTS, load_game


def deck_soundings(mesh, positions):
    from panda3d.core import (
        BitMask32,
        CollisionHandlerQueue,
        CollisionNode,
        CollisionRay,
        CollisionTraverser,
        NodePath,
    )

    root = NodePath('Deck sounding')
    target = mesh.attach_vessel_mesh(root, 'Vessel')
    probe = CollisionNode('Vertical probe')
    probe.setIntoCollideMask(BitMask32.allOff())
    probe.setFromCollideMask(BitMask32.allOn())
    ray = CollisionRay()
    ray.setDirection(0.0, 0.0, -1.0)
    probe.addSolid(ray)
    contacts = CollisionHandlerQueue()
    traverser = CollisionTraverser()
    traverser.addCollider(root.attachNewNode(probe), contacts)
    heights = []
    for x, y in positions:
        ray.setOrigin(x, y, 5.0)
        contacts.clearEntries()
        traverser.traverse(target)
        candidates = [
            entry.getSurfacePoint(root).z for entry in contacts.getEntries() if entry.getSurfaceNormal(root).z > 0.3
        ]
        assert candidates, ('open to water', x, y)
        heights.append(max(candidates))
    root.removeNode()
    return heights


def check(game):
    design = game._NavalArchitecture
    # The four stations lie between thwarts, away from gear and sole ribs.
    wells = ((0.0, -2.27), (0.40, -0.66), (0.39, 0.66), (0.38, 1.76))
    for stage, mesh in [('cradle', game._HullConstruction('fishing_skiff', 4).m)] + [
        (n, design('fishing_skiff', n).m) for n in (design.PRIMER_HULL, 2, 3, 4)
    ]:
        for (_, y), z in zip(wells, deck_soundings(mesh, wells)):
            sheer = 0.72 + design.hull_waterline('fishing_skiff', y)[1]
            assert 0.18 < z < sheer - 0.44, (stage, 'cockpit filled or too deep', z, sheer)
        ends = ((0.0, -3.85), (0.57, 4.10))
        for (_, y), z in zip(ends, deck_soundings(mesh, ends)):
            sheer = 0.72 + design.hull_waterline('fishing_skiff', y)[1]
            assert abs(z - sheer) < 0.02, (stage, 'raised end deck', y, z)
    # The water shadow stays below the inboard edge of the sole even when
    # a storm heels the boat at the most exposed berth.
    from panda3d.core import NodePath

    scene = game.HarborScene.__new__(game.HarborScene)
    berth = NodePath('Skiff berth')
    node = berth.attachNewNode('Skiff')
    shadow = berth.attachNewNode('Contact shadow')
    node.setPos(*scene.job_position({'type': 'fishing_skiff', 'location': 'dock', 'bay': 0}, dock_level=0))
    node.setScale(design.MODEL_PALETTE['fishing_skiff'][0] / 10.0)
    game.FleetScene._place_mesh_shadow(shadow, node)
    sole = [p for p, _, color in design('fishing_skiff', 4).m.vertices if color == '9FA19A']
    assert sole
    for roll in (-0.82, 0.82):
        node.setR(roll)
        assert min(berth.getRelativePoint(node, p).z for p in sole) > shadow.getZ(berth) + 0.04
    berth.removeNode()
    for stage in (2, 3, 4):
        ship = design('fishing_skiff', stage)
        colors = {color for _, _, color in ship.m.vertices}
        assert '35444A' in colors  # transom-mounted outboard
        assert ('AF865B' in colors) == (stage >= 3)  # fixed seating
        assert ('536F63' in colors) == (stage >= 4)  # fishing pot

    trawler = design('fishing', 4)
    # A full beam scan between the winch and stern roller covers the working
    # deck. No locker, rail, hatch lip or bollard may block the net.
    alley = [(x, y) for x in (-0.69, -0.34, 0.0, 0.34, 0.69) for y in (1.2, 1.7, 2.1, 2.6, 3.0, 3.4, 4.0, 4.19)]
    for (_, y), z in zip(alley, deck_soundings(trawler.m, alley)):
        sheer = 0.72 + design.hull_waterline('fishing', y)[1]
        if abs(y - 3.91) < 0.20:  # handling gantry is deliberately overhead
            assert z > sheer + 1.9, (y, z)
        else:
            assert abs(z - sheer) < 0.035, ('obstructed hauling alley', y, z)
    stage2 = {c for _, _, c in design('fishing', 2).m.vertices}
    stage3 = {c for _, _, c in design('fishing', 3).m.vertices}
    assert not {'517E74', '86978B'} & stage2
    assert {'517E74', '86978B'} <= stage3
    print('PASS skiff recessed cockpit, raised ends and staged outboard/gear; trawler net handling alley')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    check(load_game(args.game.resolve()))
