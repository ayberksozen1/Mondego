"""Superstructures and working decks on the larger naval service craft."""

from math import cos, sin, tau

from yard_sim.scene import navy_artwork
from yard_sim.scene.craft_workboats import _drum, _gantry, _jib, _locker
from yard_sim.scene.light_craft_parts import deck_height

# The first tier's floor, position and footprint also locate the framing
# installed in dry dock before the completed wheelhouse appears.
# Each tier: centre Y, length, fraction of full beam, vertical rise, skin, roof.
HOUSES = {
    'navy_survey_cat_29': (
        (-0.91, 4.04, 0.81, 0.70, 'DEDCD7', 'A6A49F'),
        (-1.36, 2.45, 0.66, 0.53, 'EAE8E3', 'ABA9A4'),
    ),
    'navy_fireboat_32': ((-0.62, 4.04, 0.78, 0.65, 'A64D42', 'C8C5AE'), (-1.32, 2.36, 0.63, 0.57, 'E6E4DF', 'AB5547')),
    'navy_cable_service_35': (
        (-1.92, 2.78, 0.78, 0.76, 'D8D6D1', 'A7A5A0'),
        (-2.03, 1.94, 0.64, 0.50, 'D4D2CD', '80807D'),
    ),
    'navy_buoy_tender_39': ((1.85, 3.73, 0.78, 0.66, 'C7C7A9', 'B0AEA9'), (1.18, 2.15, 0.66, 0.51, 'D7DDDC', 'A7A5A0')),
    'navy_relief_43': ((-1.48, 3.66, 0.81, 0.76, 'E2E0DB', 'B6B4AF'), (-2.09, 2.17, 0.65, 0.56, 'EFEDE8', 'A7A5A0')),
    'navy_academy_48': (
        (0.30, 5.57, 0.81, 0.62, 'DBE0E0', 'B5A68B'),
        (-0.02, 4.13, 0.69, 0.51, 'E1E6E7', 'C6BB9D'),
        (-0.97, 1.64, 0.57, 0.39, 'E4E2DD', 'A8A6A1'),
    ),
}


def _foundation(boat):
    y, length, *_ = HOUSES[boat.item_type][0]
    if boat.item_type == 'navy_survey_cat_29':
        return 0.85
    return min(deck_height(boat, station) for station in (y - length / 2, y, y + length / 2)) - 0.008


def build_frames(boat):
    y, length, fraction, height, _, _ = HOUSES[boat.item_type][0]
    z = _foundation(boat)
    half = boat.half_beam * fraction
    sections = ((-0.49, 0.57), (-0.39, 0.94), (-0.18, 1.0), (0.05, 1.0), (0.27, 1.0), (0.46, 0.93))
    for (u, w), (v, width) in zip(sections, sections[1:]):
        for side in (-1, 1):
            boat.m.add_tube(
                (side * half * w, y + length * u, z + height),
                (side * half * width, y + length * v, z + height),
                0.023,
                '7A9395',
                6,
            )
    for position, width in sections:
        station = y + length * position
        for side in (-1, 1):
            boat.m.add_tube(
                (side * half * width, station, z), (side * half * width, station, z + height), 0.023, '92A8A6', 6
            )
        boat.m.add_tube((-half * width, station, z + height), (half * width, station, z + height), 0.027, 'A1B3AF', 6)


def _upper_roof(boat):
    return _foundation(boat) + sum(tier[3] + 0.12 for tier in HOUSES[boat.item_type])


def _cable_deck(boat):
    m = boat.m
    # Forward working drum pays out over a second wide fairlead on the stern.
    for y, radius, length, tone in ((1.17, 0.69, 1.22, '9D7854'), (3.12, 0.33, 1.44, '777B72')):
        z = deck_height(boat, y) + radius * 1.14 + 0.085
        _drum(m, 0.0, y, z, radius, length, tone)
        for side in (-1, 1):
            x = side * length * 0.55
            for i in range(6):
                a = i * tau / 6
                m.add_tube((x, y, z), (x, y + 0.91 * radius * cos(a), z + 0.91 * radius * sin(a)), 0.035, 'D6B378', 6)
    y = 4.11
    z = deck_height(boat, y)
    for x in (-0.48, 0.48):
        m.add_box(x, y, z, 0.135, 0.50, 0.29, 'A0AAA1')
    m.add_tube((-0.48, y, z + 0.23), (0.48, y, z + 0.23), 0.127, 'B9A17F', 12)


def _buoy_deck(boat):
    m = boat.m
    # Lattice lifting boom and buoy storage occupy the long forward well deck.
    _jib(m, (-0.60, -0.28, deck_height(boat, -0.28)), (-0.64, -0.20, 2.38), (0.10, -2.36, 2.85), 'D6A352')
    for x, y, color, conical in ((-0.37, -2.73, 'BC6651', False), (0.41, -1.69, '598C73', True)):
        z = deck_height(boat, y)
        m.add_box(x, y, z - 0.015, 0.62, 0.65, 0.065, '606F70')
        m.add_tube((x, y, z + 0.05), (x, y, z + 0.30), 0.21, color, 12, 0.31)
        m.add_tube((x, y, z + 0.30), (x, y, z + 0.43), 0.31, color, 12, 0.21)
        for a in range(3):
            dx, dy = 0.145 * cos(a * tau / 3), 0.145 * sin(a * tau / 3)
            m.add_tube((x + dx, y + dy, z + 0.42), (x + dx * 0.38, y + dy * 0.38, z + 0.88), 0.025, 'E2C39B', 5)
        m.add_tube((x, y, z + 0.84), (x, y, z + 1.02), 0.085, color, 8, 0.014 if conical else 0.085)


def _relief_hut(boat, x, y):
    m = boat.m
    z = deck_height(boat, y)
    w, length = 0.32, 1.35
    for side in (-1, 1):
        m.add_box(x + side * w * 0.95, y, z, 0.034, length, 0.40, 'B6B398')
        m.face(
            (
                (x + side * w, y - length / 2, z + 0.40),
                (x, y - length / 2, z + 0.62),
                (x, y + length / 2, z + 0.62),
                (x + side * w, y + length / 2, z + 0.40),
            ),
            'C8CBC6' if side > 0 else 'BAB798',
            (side, 0, 1),
        )
    for side in (-1, 1):
        end = y + side * length / 2
        m.face(
            (
                (x - w, end, z + 0.01),
                (x + w, end, z + 0.01),
                (x + w, end, z + 0.40),
                (x, end, z + 0.62),
                (x - w, end, z + 0.40),
            ),
            'B5AD8E',
            (0, side, 0),
        )
        m.add_box(x, end + side * 0.007, z + 0.017, 0.28, 0.015, 0.32, '807F6D')


def _academy_davits(boat):
    m = boat.m
    for side in (-1, 1):
        x, y = side * 0.73, 2.79
        z = deck_height(boat, y)
        navy_artwork.boarding_boat(boat, x, y, z, 1.15, 0.42, 'BB8255')
        for end in (-0.34, 0.34):
            m.add_tube((x - side * 0.29, y + end, z), (x - side * 0.25, y + end, z + 0.48), 0.035, '899D9B', 6)
            m.add_tube((x - side * 0.25, y + end, z + 0.48), (x, y + end, z + 0.52), 0.031, '899D9B', 6)
            m.add_tube((x, y + end, z + 0.51), (x, y + end, z + 0.22), 0.010, '707F7F', 5)


def _sample_frame(boat):
    m = boat.m
    y = 2.62
    z = 0.861
    # A stainless rosette with six closed water-sample bottles in its cage.
    for step in range(6):
        a, b = step * tau / 6, (step + 1) * tau / 6
        for h in (0.06, 0.62):
            m.add_tube(
                (0.33 * cos(a), y + 0.33 * sin(a), z + h), (0.33 * cos(b), y + 0.33 * sin(b), z + h), 0.023, 'CCC9AC', 5
            )
        x, dy = 0.246 * cos(a), 0.246 * sin(a)
        m.add_tube((x, y + dy, z + 0.105), (x, y + dy, z + 0.53), 0.083, '7E9CA5', 8)
        m.add_tube(
            (0.33 * cos(a), y + 0.33 * sin(a), z + 0.07),
            (0.33 * cos(a), y + 0.33 * sin(a), z + 0.62),
            0.017,
            'AFC1BA',
            5,
        )
    _gantry(m, 3.54, 0.99, z, 2.08, 'E0B965', 'C4AB70')
    m.add_tube((0.0, 2.62, z + 0.62), (0.0, 3.81, 2.02), 0.017, '5B7379', 5)


def _fire_deck(boat, roof):
    m = boat.m
    # Painted waterway, wheel handles and hose reels distinguish the fire deck.
    for x, y, z, direction in (
        (0.0, -3.68, deck_height(boat, -3.68), -1),
        (0.0, -1.57, roof, -1),
        (-0.38, 2.24, deck_height(boat, 2.24), 1),
    ):
        m.add_tube((x, y, z), (x, y, z + 0.12), 0.125, 'B24739', 10)
        m.add_tube((x, y, z + 0.09), (x, y, z + 0.34), 0.075, 'BA5746', 8)
        m.add_tube((x, y, z + 0.30), (x, y + direction * 0.22, z + 0.45), 0.085, 'C45645', 9)
        m.add_tube((x, y + direction * 0.22, z + 0.45), (x, y + direction * 0.40, z + 0.50), 0.073, 'C2AC71', 8, 0.10)
    for x in (-0.42, 0.42):
        y = 3.50
        _drum(m, x, y, deck_height(boat, y) + 0.24, 0.15, 0.46, 'A87052')


def build_deck(boat):
    kind = boat.item_type
    z = _foundation(boat)
    for y, length, beam, height, wall, roof in HOUSES[kind]:
        z = navy_artwork.wheelhouse(
            boat,
            y,
            length,
            2.0 * beam * boat.half_beam,
            z,
            height,
            wall,
            roof,
            raked=kind in ('navy_fireboat_32', 'navy_survey_cat_29'),
        )
    if kind == 'navy_cable_service_35':
        _cable_deck(boat)
    elif kind == 'navy_buoy_tender_39':
        _buoy_deck(boat)
    elif kind == 'navy_relief_43':
        for x in (-0.48, 0.48):
            _relief_hut(boat, x, 1.78)
    elif kind == 'navy_survey_cat_29':
        _sample_frame(boat)
    elif kind == 'navy_academy_48':
        _academy_davits(boat)
    else:
        _fire_deck(boat, z)


def _mast(boat, y, z, height):
    m = boat.m
    top = (0.0, y + 0.13, z + height)
    m.add_tube((0.0, y, z), top, 0.036, '84999E', 7, 0.023)
    m.add_tube((-0.29, y + 0.105, z + height * 0.79), (0.29, y + 0.105, z + height * 0.79), 0.025, 'C9CEC5', 6)


def add_fittings(boat):
    m, kind = boat.m, boat.item_type
    roof = _upper_roof(boat)
    y = HOUSES[kind][-1][0]
    if kind == 'navy_academy_48':
        _mast(boat, -2.79, deck_height(boat, -2.79), 1.68)
        _mast(boat, 1.66, roof - 0.52, 1.00)
        for side in (-1, 1):
            m.add_tube((side * 0.49, -3.0, deck_height(boat, -3.0)), (0.0, -2.67, 2.36), 0.012, '90A19E', 5)
        m.add_tube((0.0, -0.18, roof - 0.13), (0.0, -0.09, roof + 0.31), 0.127, 'BB956A', 9, 0.12)
        m.add_tube((0.0, -0.09, roof + 0.31), (0.0, -0.07, roof + 0.395), 0.118, '485965', 9)
    elif kind == 'navy_relief_43':
        _mast(boat, y + 0.15, roof, 0.57)
        _jib(m, (-0.58, 0.44, deck_height(boat, 0.44)), (-0.52, 0.46, 1.92), (0.12, 1.00, 2.05), 'D1B06B')
        for side in (-1, 1):
            navy_artwork.boarding_boat(boat, side * 0.48, 3.52, deck_height(boat, 3.52), 1.24, 0.53, 'C18961')
    else:
        _mast(boat, y + 0.28, roof, 0.62)
        if kind == 'navy_survey_cat_29':
            _locker(m, -0.77, 1.44, 0.862, 0.58, 0.98, 0.46, '83AAA7', 'ABCCC1')
        elif kind == 'navy_fireboat_32':
            for side in (-1, 1):
                _locker(m, side * 0.53, 1.38, deck_height(boat, 1.38), 0.53, 0.81, 0.38, 'B16A59', 'C9AA93')
        elif kind == 'navy_cable_service_35':
            for side in (-1, 1):
                _locker(m, side * 0.60, -0.13, deck_height(boat, -0.13), 0.50, 0.65, 0.29, '97A39B', 'B2B4A6')
        else:
            _drum(m, 0.17, -0.41, deck_height(boat, -0.41) + 0.23, 0.14, 0.56, 'C4A87C')
