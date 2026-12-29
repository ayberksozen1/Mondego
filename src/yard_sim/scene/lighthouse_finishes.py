"""Optional, cosmetic details for both harbor lighthouse models."""

import math

from panda3d.core import TransparencyAttrib

from yard_sim.scene.geometry import _HarborMesh


def build_lighthouse_finishes(parent, position):
    """Return three additive visual stages; none alter the navigation light."""
    x, y, top = position
    large = top > 6.0
    stages = []

    paint = _HarborMesh()
    if large:
        bands = ((2.18, 1.51), (4.72, 1.32), (5.66, 1.10))
    else:
        bands = ((1.38, 0.79), (2.68, 0.75), (3.77, 0.68))
    for z, radius in bands:
        paint.add_tube((x, y, z), (x, y, z + 0.12), radius, 'EFE8D6', 16)
    paint.add_tube((x, y, 0.13), (x, y, 0.22), 1.68 if large else 1.60, '617B83', 16)
    stages.append(paint.attach_mesh(parent, 'Lighthouse finish 1 - coastal paint'))

    glass = _HarborMesh()
    panes = _HarborMesh()
    low, high, radius = (6.48, 7.42, 0.84) if large else (4.31, 4.73, 0.49)
    for index in range(10):
        a = math.tau * index / 10
        b = math.tau * (index + 1) / 10
        ca, sa, cb, sb = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
        panes.face(
            (
                (x + radius * ca, y + radius * sa, low),
                (x + radius * cb, y + radius * sb, low),
                (x + radius * cb, y + radius * sb, high),
                (x + radius * ca, y + radius * sa, high),
            ),
            '779FA8' if index % 2 else '8BAFB3',
        )
        glass.add_tube(
            (x + radius * ca, y + radius * sa, low), (x + radius * ca, y + radius * sa, high), 0.031, 'E2D9C0', 5
        )
    for z in (low, high):
        glass.add_tube((x, y, z), (x, y, z + 0.045), radius + 0.065, 'DFD4BC', 16)
    stages.append(glass.attach_mesh(parent, 'Lighthouse finish 2 - glazed lantern'))
    glazing = panes.attach_mesh(stages[-1], 'Clear upgrade glass')
    glazing.setTransparency(TransparencyAttrib.MAlpha)
    glazing.setAlphaScale(0.16)
    glazing.setDepthWrite(False)
    glazing.setTwoSided(True)

    crown = _HarborMesh()
    rim_z, rim_radius = (7.82, 1.29) if large else (4.84, 0.66)
    crown.add_tube((x, y, rim_z), (x, y, rim_z + 0.10), rim_radius, 'C9A97C', 16)
    crown.add_tube((x, y, rim_z + 0.10), (x, y, rim_z + 0.39), rim_radius * 0.98, 'B27650', 16, rim_radius * 0.49)
    crown.add_tube((x, y, top + 0.42), (x, y, top + 0.86), 0.072, 'D6BE8D', 8, 0.035)
    for index in range(8):
        a = math.tau * index / 8
        radius = 1.35 if large else 0.81
        px, py = x + radius * math.cos(a), y + radius * math.sin(a)
        crown.add_tube((px, py, rim_z - 0.30), (px, py, rim_z + 0.08), 0.048, 'D9C9A8', 6)
    stages.append(crown.attach_mesh(parent, 'Lighthouse finish 3 - copper crown'))

    for stage in stages:
        stage.hide()
    return tuple(stages)
