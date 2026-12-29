"""Check the real stem fitting, fairlead and cast-off length on large vessel models."""

import argparse
from pathlib import Path

from panda3d.core import (
    BitMask32,
    CollisionHandlerQueue,
    CollisionNode,
    CollisionRay,
    CollisionTraverser,
    GeomNode,
    Point3,
)

from check_dock_reuse_3d import _yard_scene
from verify import TESTS, load_game


def first_stem_intersection(hull, height, length):
    """Probe the ship's plating alone, excluding the eye installed after assembly."""
    probe = CollisionNode('Independent stem check')
    probe.setFromCollideMask(GeomNode.getDefaultCollideMask())
    probe.setIntoCollideMask(BitMask32.allOff())
    probe.addSolid(CollisionRay(0.0, -length, height, 0.0, 1.0, 0.0))
    caster = hull.attachNewNode(probe)
    hits = CollisionHandlerQueue()
    traverser = CollisionTraverser()
    traverser.addCollider(caster, hits)
    try:
        traverser.traverse(hull.find('**/Plates and fittings'))
        assert hits.getNumEntries(), 'No plating behind the bow lug'
        hits.sortEntries()
        return hits.getEntry(0).getSurfacePoint(hull)
    finally:
        caster.removeNode()


def check(module):
    game = module.Game.new_free_game('normal', 2)
    fleet = _yard_scene(module, game)
    root = fleet.scene_root_node
    kinds = [kind for kind, spec in module.BOAT_TYPES.items() if spec['length'] >= 24]
    assert {'navy_sub_25', 'car_ferry', 'superyacht_55'} <= set(kinds)

    # The yard tender remains a separate compact model for canal work.
    tender, tender_lines = fleet._build_yard_tug()
    low, high = tender.getTightBounds(tender)
    assert 4.0 < high.y - low.y < 4.35
    assert tender.find('**/Aft towing fairlead').isEmpty()
    tender.removeNode()
    for line in tender_lines:
        line.removeNode()

    for kind in kinds:
        ship = root.attachNewNode('Moving vessel')
        hull = fleet.build_vessel_model(kind, 4, ship)
        record = dict(
            vessel_type=kind, object_node=ship, hull_mesh=hull, shadow_mesh=root.attachNewNode('Temporary shadow')
        )
        for step, (pitch, roll, extension) in enumerate(
            ((0.0, 0.0, 0.0), (2.1, -3.6, 0.35), (-4.0, 2.5, 1.0), (1.2, 1.8, 0.70), (0.0, -0.4, 0.0), (0.5, 0.2, 0.0))
        ):
            ship.setPosHpr(10 - step * 0.2, -2 - step * 0.4, 0.12, 72.0 + step, pitch, roll)
            fleet._tow_visual_pose(
                record,
                (*ship.getPos(), ship.getH()),
                1.0,
                extension == 1.0,
                launch_tug=(14.0, -42.0, 67.0, False),
                forward_tow_point=True,
                tow_extension=extension,
                scene_time=step * 9.5,
            )
            eye, tug = record['tow_eye'], record['tug']
            assert eye and eye.getParent() == hull and not eye.isHidden(), kind
            pin = eye.getPos(hull)
            plating = first_stem_intersection(hull, pin.z, module.BOAT_TYPES[kind]['length'])
            low, high = eye.getTightBounds(hull)
            assert pin.y < plating.y < high.y and high.y > plating.y + 0.05, (kind, pin, plating)
            assert high.x - low.x > 0.2 and high.z - low.z > 0.23, (kind, low, high)
            assert hull.findAllMatches('**/Bow towing eye').getNumPaths() == 1
            if step == 0:
                lo, hi = tug.getTightBounds(tug)
                assert tug.getScale(root).almostEqual((1.0, 1.0, 1.0)), 'Rendered hull must use true metres'
                assert abs(lo.y + 9.0) < 0.02 and abs(hi.y - 9.0) < 0.02, (lo, hi)
                assert abs(hi.x - lo.x - 6.2) < 0.02, (lo, hi)
                assert hi.z > 7.0 and lo.z < -1.0, 'Missing keel or wheelhouse mast'
            guide = tug.find('**/Aft towing fairlead')
            assert not guide.isEmpty() and guide.getPos(tug).almostEqual((0.0, 8.42, 2.30), 0.002)
            first, last = record['tow_cables']
            if not extension:
                assert first.isHidden() and last.isHidden()
                continue
            assert not first.isHidden() and not last.isHidden(), kind
            fairlead = guide.getPos(root)
            deployed = fairlead + (eye.getPos(root) - fairlead) * extension
            assert first.getPos(root).almostEqual(deployed, 0.0003), (kind, 'free end')
            assert root.getRelativePoint(last, Point3(0.0, 1.0, 0.0)).almostEqual(fairlead, 0.0003)
            assert root.getRelativePoint(first, Point3(0.0, 1.0, 0.0)).almostEqual(last.getPos(root), 0.0003)

        fleet._remove_vessel_model(record)
        for label in ('Bow towing eye', 'Harbor tug', 'Towing cable'):
            assert root.findAllMatches('**/' + label).getNumPaths() == 0, (kind, label, 'leaked')
    print(f'PASS stem attachment, separate 18.0 m tug, rig payout and cleanup on {len(kinds)} large ship models')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    check(load_game(args.game.resolve()))
