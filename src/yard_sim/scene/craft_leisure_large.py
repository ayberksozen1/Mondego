"""Decks and rigging for the cruising catamaran, wooden gulet and classic yacht."""

import math

from yard_sim.scene.craft_light import _sail
from yard_sim.scene.craft_passenger import bench, glazed_house
from yard_sim.scene.light_craft_parts import deck_height, tube_run
from yard_sim.scene.navy_artwork import boarding_boat


def _rails(boat, positions, height, handrail):
    """Follow the actual sheer and fit the running lights on top of two posts."""
    mesh = boat.m
    offset = boat.TWIN_HULL_TYPES.get(boat.item_type, (0.0, 0.0))[0]
    for side in (-1, 1):
        tops = []
        for y in positions:
            width, _ = boat.hull_waterline(boat.item_type, y)
            x, z = side * (offset + 0.90 * width), deck_height(boat, y) - 0.013
            top = (x, y, z + height)
            mesh.add_tube((x, y, z), top, 0.017, 'BCC9BE', 6)
            tops.append(top)
        tube_run(mesh, tops, 0.026, handrail)
        boat._rail_sidelight(tops)


def _catamaran(boat):
    mesh = boat.m
    beam = boat.half_beam
    glazed_house(
        mesh,
        (
            (-1.96, 0.43 * beam, 0.85, 1.56),
            (-1.72, 0.62 * beam, 0.85, 1.83),
            (-1.20, 0.72 * beam, 0.85, 1.92),
            (0.12, 0.75 * beam, 0.85, 1.94),
            (0.99, 0.73 * beam, 0.85, 1.92),
            (1.54, 0.68 * beam, 0.85, 1.83),
        ),
        'E9EBDF',
        'E8E6E1',
        ('454849', '4A7881'),
        rake=0.32,
    )
    for side in (-1, 1):
        x = side * beam * 0.64
        mesh.add_tube((x, 3.37, 0.85), (x * 0.95, 3.10, 1.86), 0.045, 'D2DACF', 8)
        bench(mesh, side * beam * 0.45, 3.06, 0.87, beam * 0.65, 0.47, '88B4B1')
    boat.crowned_roof(0.0, 2.23, 1.82, beam * 1.41, 2.38, 0.115, 'E5EBEB', 0.27)
    mesh.add_tube((0.0, -1.31, 1.76), (0.0, -0.98, 8.05), 0.087, 'CECCC7', 9, 0.045)
    mesh.add_tube((0.0, -1.26, 2.65), (0.30, 3.13, 2.46), 0.065, 'A7BCBC', 8, 0.043)
    # The open mesh foredeck is lashed between the two bows and the bridge deck.
    offset = boat.TWIN_HULL_TYPES[boat.item_type][0]
    for index in range(-5, 6):
        x = offset * index / 5
        mesh.add_tube((x, -3.50, 0.788), (x, -2.27, 0.863), 0.014, '899E96', 5)
    for index in range(1, 5):
        t = index / 5
        mesh.add_tube(
            (-offset, -3.50 + 1.23 * t, 0.788 + 0.075 * t),
            (offset, -3.50 + 1.23 * t, 0.788 + 0.075 * t),
            0.013,
            'BEC4AC',
            5,
        )


def _catamaran_rig(boat):
    mesh = boat.m
    main = (
        ((0.02, -1.25, 2.70), (0.30, 3.12, 2.50), 0.06),
        ((0.02, -1.21, 3.44), (0.38, 2.92, 3.33), 0.25),
        ((0.02, -1.15, 4.52), (0.36, 2.47, 4.46), 0.32),
        ((0.02, -1.05, 6.32), (0.23, 1.61, 6.28), 0.24),
        ((0.02, -0.98, 7.99), (0.10, -0.31, 7.94), 0.055),
    )
    _sail(mesh, main, (('6E6E6B', '356C74'), ('ECEDDD', 'D3E1D9'), ('F2EEE0', 'DBE6E0'), ('E8EBDE', 'D7E1DC')), (2, 3))
    jib = (
        ((-0.04, -3.49, 0.95), (-0.21, -0.14, 2.32), 0.04),
        ((-0.04, -2.74, 2.91), (-0.24, -0.35, 3.81), 0.22),
        ((-0.03, -1.89, 5.08), (-0.17, -0.70, 5.74), 0.15),
        ((-0.02, -1.04, 7.35), (-0.025, -1.01, 7.35), 0.003),
    )
    _sail(mesh, jib, (('DDEBD9', 'BFD2C8'), ('E9F0DF', 'CDDED5'), ('EDF0E3', 'CADBD4')), (1,))
    mesh.add_tube((0.0, -3.50, 0.78), (0.0, -1.01, 7.45), 0.023, '879E9F', 5)
    for side in (-1, 1):
        x = side * boat.TWIN_HULL_TYPES[boat.item_type][0]
        mesh.add_tube((0.0, -0.99, 7.83), (x, -0.55, deck_height(boat, -0.55)), 0.019, '8CA3A4', 5)
    _rails(boat, (-4.16, -3.52, -2.18, -0.78, 0.63, 2.03, 3.50, 4.18), 0.34, 'AEC3BC')


def _gulet(boat):
    mesh = boat.m
    beam = boat.half_beam
    # The varnished pilothouse sits forward of a shaded guest and dining cockpit.
    boat.add_vessel_cabin(0.34, 2.31, beam * 1.34, 0.73, 0.60, '935E3C', 'D9D7D2')
    for side in (-1, 1):
        x = side * 0.64 * beam
        for y in (1.80, 3.80):
            mesh.add_tube((x, y, deck_height(boat, y) - 0.02), (x * 0.95, y, 1.69), 0.033, 'A3744D', 7)
        bench(mesh, side * 0.44 * beam, 3.45, deck_height(boat, 3.45), beam * 0.62, 0.43, 'D7B97F')
    boat.crowned_roof(0.0, 2.81, 1.68, beam * 1.40, 2.35, 0.094, '636361', 0.24)
    # A bowsprit continues the timber stem, with a bobstay returned to the hull.
    mesh.add_tube((0.0, -4.17, deck_height(boat, -4.17) - 0.03), (0.0, -5.58, 1.32), 0.075, 'AD8253', 8, 0.035)
    mesh.add_tube((0.0, -4.86, 0.55), (0.0, -5.57, 1.32), 0.024, '7D7967', 5)
    for y, tip, boom_end in ((-1.49, 5.58, 0.91), (1.91, 4.51, 4.03)):
        mesh.add_tube((0.0, y, deck_height(boat, y) - 0.035), (0.0, y + 0.19, tip), 0.070, '997047', 8, 0.039)
        mesh.add_tube((0.0, y + 0.06, 1.99), (0.19, boom_end, 1.87), 0.050, 'BA8C5D', 7, 0.031)


def _gulet_rig(boat):
    mesh = boat.m
    for y, end, head, peak, cloth in (
        (-1.49, 0.91, 4.71, 5.39, ('D9AA71', 'C59766')),
        (1.91, 4.03, 3.85, 4.34, ('EDDBAD', 'D3BF93')),
    ):
        gaff = (0.11, y + 0.95, peak)
        mesh.add_tube((0.0, y + 0.13, head), gaff, 0.036, 'A8794E', 7, 0.026)
        sections = (
            ((0.018, y + 0.055, 2.04), (0.19, end, 1.92), 0.04),
            ((0.018, y + 0.09, 2.76), (0.21, end - 0.18, 2.72), 0.16),
            ((0.018, y + 0.13, head - 0.14), (0.16, y + 1.15, peak - 0.27), 0.105),
            ((0.018, y + 0.13, head), gaff, 0.012),
        )
        _sail(mesh, sections, (cloth, cloth, cloth), (1,))
        for side in (-1, 1):
            width, _ = boat.hull_waterline(boat.item_type, y + 0.25)
            mesh.add_tube(
                (side * width * 0.85, y + 0.25, deck_height(boat, y + 0.25)),
                (0.0, y + 0.18, head + 0.31),
                0.019,
                '8B836F',
                5,
            )
    forestay = ((0.0, -5.57, 1.32), (0.0, -1.31, 5.49))
    mesh.add_tube(*forestay, 0.025, 'A19276', 6)
    jib = (
        ((0.008, -5.27, 1.62), (-0.13, -2.32, 1.73), 0.035),
        ((0.008, -4.10, 2.79), (-0.14, -2.08, 2.91), 0.15),
        ((0.008, -2.22, 4.60), (-0.015, -2.14, 4.60), 0.003),
    )
    _sail(mesh, jib, (('E3E9E9', 'D6CCB0'), ('F0E7CD', 'DED1AC')), (1,))
    _rails(boat, (-4.28, -3.40, -2.35, -1.25, 0.04, 1.35, 2.42, 3.45, 4.28), 0.25, '956B48')


def _classic_yacht(boat):
    beam = boat.half_beam
    mesh = boat.m
    main_roof = boat.add_vessel_cabin(-0.07, 4.62, beam * 1.50, 0.755, 0.57, 'DCDFDD', 'B89972')
    upper_roof = boat.add_vessel_cabin(-1.055, 1.63, beam * 1.14, main_roof - 0.026, 0.45, 'AB7650', 'E0E4E3')
    # The slender oval funnel is raked aft, with a black cap over an open throat.
    rings = []
    for y, z, rx, ry in (
        (0.42, main_roof - 0.05, 0.176, 0.26),
        (0.60, 2.37, 0.160, 0.247),
        (0.62, 2.43, 0.166, 0.256),
        (0.66, 2.62, 0.159, 0.248),
        (0.66, 2.63, 0.118, 0.181),
    ):
        rings.append([(rx * math.cos(i * math.tau / 16), y + ry * math.sin(i * math.tau / 16), z) for i in range(16)])
    for lower, upper, color in zip(rings, rings[1:], ('D8AE70', 'B79262', '273839', '394747')):
        for i in range(16):
            j = (i + 1) % 16
            mesh.face(
                (lower[i], lower[j], upper[j], upper[i]),
                color,
                (math.cos((i + 0.5) * math.tau / 16), math.sin((i + 0.5) * math.tau / 16), 0.15),
            )
    mesh.face(rings[-1], '202B2C', (0, 0, 1))
    for y, z, top in ((-2.67, deck_height(boat, -2.67), 3.29), (1.40, main_roof, 2.97)):
        mesh.add_tube((0.0, y, z - 0.022), (0.0, y + 0.15, top), 0.043, 'A97B4C', 8, 0.020)
        mesh.add_tube((-0.30, y + 0.12, top - 0.36), (0.30, y + 0.12, top - 0.36), 0.022, 'BD9868', 7)
    for side in (-1, 1):
        mesh.add_tube(
            (side * 0.17, -1.13, upper_roof - 0.012), (side * 0.17, -1.13, upper_roof + 0.11), 0.042, 'B1A47E', 8
        )
        mesh.add_tube(
            (side * 0.17, -1.13, upper_roof + 0.105), (side * 0.17, -1.25, upper_roof + 0.14), 0.045, 'D4C28E', 8, 0.062
        )


def _classic_fittings(boat):
    mesh = boat.m
    boarding_boat(boat, 0.0, 2.88, deck_height(boat, 2.88) - 0.024, 1.02, 0.37, 'B5AA8C')
    mesh.add_tube((0.0, 1.43, 1.63), (0.0, 2.95, 2.13), 0.037, 'AD8357', 7, 0.025)
    mesh.add_tube((0.0, 1.54, 2.64), (0.0, 2.95, 2.13), 0.015, 'A9ACA0', 5)
    # Project each bronze scuttle onto the flared hull instead of using a protruding box.
    for side in (-1, 1):
        for y in (-2.55, -1.98, -1.41, -0.84, -0.27, 0.30, 0.87, 1.44, 2.01):
            _, sheer = boat.hull_waterline(boat.item_type, y)
            for radius, lift, color in ((0.065, 0.0018, 'BBAC82'), (0.046, 0.0035, '344A51')):
                rim = []
                for i in range(12):
                    angle = i * math.tau / 12
                    at_y = y + radius * math.cos(angle)
                    z = 0.409 + sheer + radius * math.sin(angle)
                    width, rise = boat.hull_waterline(boat.item_type, at_y)
                    section = boat.hull_section_outline(width, rise)
                    (lo_x, lo_z), (hi_x, hi_z) = section[2:4]
                    x = lo_x + (hi_x - lo_x) * (z - lo_z) / (hi_z - lo_z)
                    rim.append((side * (x + lift), at_y, z))
                mesh.face(rim, color, (side, 0, 0))
    _rails(boat, (-4.30, -3.60, -2.65, -1.65, -0.55, 0.55, 1.65, 2.75, 3.65, 4.28), 0.215, 'AF9570')


_DECKS = {'sailing_cat_19': _catamaran, 'gulet_31': _gulet, 'classic_yacht_47': _classic_yacht}
_FITTINGS = {'sailing_cat_19': _catamaran_rig, 'gulet_31': _gulet_rig, 'classic_yacht_47': _classic_fittings}


def build_deck(boat):
    _DECKS[boat.item_type](boat)


def add_fittings(boat):
    _FITTINGS[boat.item_type](boat)
