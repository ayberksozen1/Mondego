"""Station apparatus bays and their sectional overhead doors, in station coordinates."""

import math

from panda3d.core import TransparencyAttrib

from yard_sim.scene.geometry import _HarborMesh

# The primary bay also accommodates the longer ladder engine after the upgrade.
BAY_X = (5.825, 2.84)
BAY_WIDTH = (3.02, 2.84)
PARK_Y = 0.90
PORTAL_Y = -2.80
BACK_Y = 4.85
SILL_Z = 0.018
OPEN_HEIGHT = 3.40
WALL = 0.085
ROOF_Z = 3.77
SECTIONS = 8
TRACK_RADIUS = 0.265


def _track(distance):
    """Position along the vertical track, its curved elbow, and the overhead rail."""
    if distance <= OPEN_HEIGHT:
        return 0.0, distance + SILL_Z
    turn = math.pi * TRACK_RADIUS / 2
    distance -= OPEN_HEIGHT
    angle = min(distance, turn) / TRACK_RADIUS
    return (
        TRACK_RADIUS * (1 - math.cos(angle)) + max(0.0, distance - turn),
        OPEN_HEIGHT + SILL_Z + TRACK_RADIUS * math.sin(angle),
    )


def set_door_opening(door, fraction):
    fraction = min(1.0, max(0.0, fraction))
    if door.getPythonTag('opening') == fraction:
        return
    door.setPythonTag('opening', fraction)
    travel = fraction * (OPEN_HEIGHT + math.pi * TRACK_RADIUS / 2 + 0.02)
    height = OPEN_HEIGHT / SECTIONS
    for i, section in enumerate(door.getChildren()):
        y0, z0 = _track(travel + i * height)
        y1, z1 = _track(travel + (i + 1) * height)
        section.setPos(0.0, y0, z0)
        section.setP(-math.degrees(math.atan2(y1 - y0, z1 - z0)))
        section.setSz(math.hypot(y1 - y0, z1 - z0) / height)


def _sectional_door(parent, index):
    width = BAY_WIDTH[index] - 0.015
    height = OPEN_HEIGHT / SECTIONS
    door = parent.attachNewNode(f'Fire garage door {index + 1}')
    door.setPos(BAY_X[index], PORTAL_Y, 0)
    for i in range(SECTIONS):
        panel = _HarborMesh()
        if i in (0, SECTIONS - 1):
            panel.add_box(0.0, 0.0, 0.0, width, 0.044, height - 0.005, 'C26351')
            panel.add_box(0.0, -0.024, height * 0.48, width, 0.012, 0.030, 'D78565')
        else:
            for side in (-1, 1):
                panel.add_box(side * (width / 2 - 0.030), 0.0, 0.0, 0.060, 0.048, height, 'B26453')
            panel.add_box(0.0, 0.0, 0.0, width, 0.048, 0.031, 'AF6354')
            panel.add_box(0.0, 0.0, height - 0.016, width, 0.041, 0.016, 'CF9480')
            panel.add_box(0.0, 0.0, 0.029, 0.028, 0.038, height - 0.045, '7E837E')
        section = panel.attach_mesh(door, f'Door section {i + 1}')
        if 0 < i < SECTIONS - 1:
            pane = _HarborMesh()
            pane.face(
                (
                    (-width / 2 + 0.06, 0.0, 0.031),
                    (width / 2 - 0.06, 0.0, 0.031),
                    (width / 2 - 0.06, 0.0, height - 0.016),
                    (-width / 2 + 0.06, 0.0, height - 0.016),
                ),
                'A4CFD1',
            )
            glass = pane.attach_mesh(section, 'Glazing')
            glass.setTransparency(TransparencyAttrib.MAlpha)
            glass.setAlphaScale(0.18)
            glass.setDepthWrite(False)
    set_door_opening(door, 0.0)
    return door


def build_station(parent, level):
    """The west office and the primary bay stay in place when the second bay opens."""
    doors = []
    for index in range(level):
        x, width = BAY_X[index], BAY_WIDTH[index]
        left, right = x - width / 2, x + width / 2
        depth = BACK_Y - PORTAL_Y
        mid = (BACK_Y + PORTAL_Y) / 2
        shared_edge = ((BAY_X[0] - BAY_WIDTH[0] / 2) + (BAY_X[1] + BAY_WIDTH[1] / 2)) / 2
        roof_left = left - WALL if index == level - 1 else shared_edge
        roof_right = right + WALL if index == 0 else shared_edge
        roof_x, roof_width = (roof_left + roof_right) / 2, roof_right - roof_left
        mesh = _HarborMesh()
        mesh.add_box(roof_x, mid, 0.001, roof_width, depth, SILL_Z - 0.001, 'A4AAA1')
        mesh.add_box(roof_x, BACK_Y + WALL / 2, SILL_Z, roof_width, WALL, ROOF_Z - SILL_Z, 'AFACA0')
        for side in (-1, 1):
            mesh.add_box(x + side * (width / 2 - 0.080), mid, SILL_Z, 0.041, depth - 0.16, 0.002, 'E4C77B')
            mesh.add_box(x + side * (width / 2 - 0.09), BACK_Y - 0.016, 0.15, 0.12, 0.028, 1.18, 'BD9558')
        for side in (-1, 1):
            guide_x = x + side * (width / 2 - 0.12)
            mesh.add_box(guide_x, PORTAL_Y - 0.62, SILL_Z + 0.002, 0.047, 0.97, 0.001, 'D9C489')
        # A clear-span roof over the twin hall only needs a slim guide between doors.
        exterior = []
        if index == 0:
            exterior.append(right + WALL / 2)
        if index == level - 1:
            exterior.append(left - WALL / 2)
        for wall_x in exterior:
            mesh.add_box(wall_x, mid, SILL_Z, WALL, depth + 2 * WALL, ROOF_Z - SILL_Z, 'D4C7AF')
            for z in (0.23, 1.08):
                mesh.add_box(wall_x, PORTAL_Y - WALL / 2, z, WALL, 0.037, 0.22, 'BF8152')
        if index == 1:
            gap = BAY_X[0] - BAY_WIDTH[0] / 2 - right
            mesh.add_box(right + gap / 2, PORTAL_Y, SILL_Z, gap, 0.14, OPEN_HEIGHT, 'B4B5A9')
        mesh.add_box(
            roof_x, PORTAL_Y - 0.095, OPEN_HEIGHT + SILL_Z, roof_width, 0.095, ROOF_Z - OPEN_HEIGHT - SILL_Z, 'A3473C'
        )
        mesh.add_box(roof_x, mid, ROOF_Z, roof_width, depth + 2 * WALL, 0.16, '955346')
        mesh.add_box(x, mid, ROOF_Z + 0.16, width - 0.04, depth - 0.06, 0.048, 'B6B7A5')
        mesh.add_box(x, PORTAL_Y - 0.152, 3.535, width - 0.17, 0.014, 0.030, 'D79774')
        for side in (-1, 1):
            mesh.add_box(x + side * (width / 2 - 0.022), PORTAL_Y + 1.93, 3.715, 0.043, 3.60, ROOF_Z - 3.715, '6C7E7C')
        mesh.add_box(x, BACK_Y - 0.022, 3.08, width * 0.54, 0.032, 0.077, 'F2E3B2')
        mesh.attach_mesh(parent, f'Fire garage bay {index + 1} shell')
        doors.append(_sectional_door(parent, index))

    office = _HarborMesh()
    office.add_box(-0.13, 1.69, 0.012, 2.76, 6.42, 3.0, 'CEBEA4')
    office.add_box(-0.13, 1.69, 3.01, 2.84, 6.48, 0.17, '8B5348')
    office.add_box(-0.13, 1.69, 3.18, 2.64, 6.29, 0.041, 'B9B8A4')
    office.add_box(-0.13, -1.54, 2.24, 2.76, 0.13, 0.52, '9D4A40')
    office.add_box(0.57, -1.545, 0.025, 0.86, 0.11, 1.94, '617076')
    office.add_box(0.57, -1.609, 0.85, 0.62, 0.025, 0.82, '97BCBE')
    office.add_box(0.83, -1.629, 0.70, 0.032, 0.035, 0.20, 'DECEAA')
    office.add_box(-0.73, -1.556, 0.70, 1.03, 0.12, 1.08, '7E9FA3')
    office.add_box(-0.73, -1.625, 0.70, 0.044, 0.032, 1.08, 'E7D5B4')
    office.add_box(-0.73, -1.625, 1.22, 1.06, 0.032, 0.044, 'E7D5B4')
    office.add_box(-0.18, 3.83, 3.22, 1.30, 1.26, 0.64, 'B37A60')
    office.add_box(-0.18, 3.83, 3.86, 1.43, 1.39, 0.13, '84554C')
    office.add_tube((-0.18, 3.83, 3.99), (-0.18, 3.83, 5.01), 0.036, '63787A', 8)
    office.add_tube((-0.18, 3.83, 4.91), (-0.18, 3.83, 5.03), 0.091, 'E0AE5E', 8)
    if level == 1:
        # The rear staff link becomes part of the second hall on expansion.
        office.add_box(2.74, 4.49, 0.018, 2.98, 0.83, 2.60, 'C0AF99')
        office.add_box(2.74, 4.49, 2.618, 3.02, 0.87, 0.14, '986253')
    office.attach_mesh(parent, 'Fire station dispatch office')
    return doors
