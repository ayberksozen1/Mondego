"""Rendered towing fittings for completed vessels and the harbor tug."""

from panda3d.core import (
    BitMask32,
    CollisionHandlerQueue,
    CollisionNode,
    CollisionSegment,
    CollisionTraverser,
    GeomNode,
    Vec3,
)

from yard_sim.scene.vessel_design import _NavalArchitecture
from yard_sim.scene.vessel_mesh import _VesselMesh


def _stem_contact(hull, kind):
    """Probe the existing bow in the ship's own metre-scale coordinates."""
    length = _NavalArchitecture.MODEL_PALETTE[kind][0]
    _, sheer = _NavalArchitecture.hull_waterline(kind, -5.0)
    # Below the bulwark or an upright vehicle ramp. A surfaced pressure
    # hull has a rounded nose without a flat foredeck at the same elevation.
    height = 0.16 if kind == 'navy_sub_25' else 0.74 * (0.72 + sheer)
    ray = CollisionSegment()
    probe = CollisionNode('Find stem plate')
    probe.addSolid(ray)
    probe.setFromCollideMask(GeomNode.getDefaultCollideMask())
    probe.setIntoCollideMask(BitMask32.allOff())
    caster = hull.attachNewNode(probe)
    hits = CollisionHandlerQueue()
    traverser = CollisionTraverser()
    traverser.addCollider(caster, hits)
    try:
        for z in (height, height * 0.65, height * 0.35):
            ray.setPointA(0.0, -0.6 * length, z * length / 10.0)
            ray.setPointB(0.0, -0.32 * length, z * length / 10.0)
            hits.clearEntries()
            traverser.traverse(hull)
            if hits.getNumEntries():
                hits.sortEntries()
                return hits.getEntry(0).getSurfacePoint(hull)
    finally:
        caster.removeNode()
    return None


def attach_bow_eye(hull, kind):
    """Install a welded bow lug and return the pin that takes the hawser."""
    contact = _stem_contact(hull, kind)
    if contact is None:
        return None
    scale = min(1.32, max(0.90, _NavalArchitecture.MODEL_PALETTE[kind][0] / 36.0))
    # The origin sits on the exposed steel pin. Each cheek reaches back
    # through the stem skin, and is open around the pin at the forward end.
    eye = hull.attachNewNode('Bow towing eye')
    eye.setPos(contact + Vec3(0.0, -0.257 * scale, 0.0))
    eye.setScale(scale)
    m = _VesselMesh()
    for x in (-0.081, 0.081):
        for side in (-1, 1):
            m.add_tube((x, 0.36, 0.15 * side), (x, 0.142, 0.138 * side), 0.042, '657775', 7)
            m.add_tube((x, 0.142, 0.138 * side), (x, 0.0, 0.04 * side), 0.042, 'A7AAA0', 7)
        m.add_tube((x, 0.36, -0.14), (x, 0.36, 0.14), 0.045, '657775', 7)
    m.add_tube((-0.143, 0.0, 0.0), (0.143, 0.0, 0.0), 0.067, 'C7AB70', 9)
    m.attach_vessel_mesh(eye, 'Stem lug and shackle pin')
    return eye


def stern_fairlead(mesh):
    """The paid-out hawser runs from the drum through the closed aft fairlead."""
    mesh.add_box(0.0, 1.62, 0.75, 0.48, 0.26, 0.074, '627575')
    for x in (-0.16, 0.16):
        mesh.add_tube((x, 1.64, 0.817), (x, 1.68, 1.075), 0.056, 'D1B27D', 8)
    mesh.add_tube((-0.168, 1.68, 1.070), (0.168, 1.68, 1.070), 0.052, 'CBB384', 8)
    mesh.add_tube((0.0, 1.15, 0.975), (0.0, 1.68, 0.970), 0.031, 'BAA984', 7)
