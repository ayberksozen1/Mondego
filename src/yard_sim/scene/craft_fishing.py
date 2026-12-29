"""Cockpit, fixed gear and working decks of the inshore fishing fleet."""

from math import cos, pi, sin

SKIFF_FLOOR = 0.235
SKIFF_WELL = (-3.26, 3.68)


def skiff_liner(mesh, design, primer=False):
    """Continuous molded sole, seat-side shelves, foredeck and motor well."""
    fore, aft = SKIFF_WELL
    stops = sorted({y for y, _, _ in design.hull_station_table('fishing_skiff')} | {fore, aft})
    lip, liner, floor = ('A1B3B2', 'B7C4BF', '9DAFAB') if primer else ('DCC8A2', 'C7C5C0', '9FA19A')

    def section(y):
        beam, sheer = design.hull_waterline('fishing_skiff', y)
        return (0.98 * beam, 0.82 * beam, 0.69 * beam, 0.72 + sheer)

    for a, b in zip(stops, stops[1:]):
        ao, ai, af, az = section(a)
        bo, bi, bf, bz = section(b)
        if b <= fore or a >= aft:
            mesh.face(((-ao, a, az), (ao, a, az), (bo, b, bz), (-bo, b, bz)), lip, (0, 0, 1))
            continue
        mesh.face(
            ((-af, a, SKIFF_FLOOR), (af, a, SKIFF_FLOOR), (bf, b, SKIFF_FLOOR), (-bf, b, SKIFF_FLOOR)), floor, (0, 0, 1)
        )
        for side in (-1, 1):
            mesh.face(((side * ao, a, az), (side * ai, a, az), (side * bi, b, bz), (side * bo, b, bz)), lip, (0, 0, 1))
            mesh.face(
                ((side * ai, a, az), (side * af, a, SKIFF_FLOOR), (side * bf, b, SKIFF_FLOOR), (side * bi, b, bz)),
                liner,
                (-side, 0, 0.2),
            )
            mesh.add_tube((side * ao, a, az), (side * bo, b, bz), 0.025, '727D6D', 6)
    for y, facing in ((fore, 1), (aft, -1)):
        _, inner, lower, z = section(y)
        mesh.face(
            ((-inner, y, z), (inner, y, z), (lower, y, SKIFF_FLOOR), (-lower, y, SKIFF_FLOOR)), liner, (0, facing, 0)
        )


def skiff_seating(boat):
    m = boat.m
    # A full-width rowing thwart and a shorter tiller seat leave a working
    # passage forward of the outboard. Both rest on molded flotation boxes.
    for x, y, width, length in ((0.0, -1.71, 2.52, 0.47), (-0.49, 2.44, 1.64, 0.77)):
        for end in (-1, 1):
            m.add_box(x + end * (width * 0.39), y, SKIFF_FLOOR, 0.25, length * 0.83, 0.438, 'BEBCB7')
        m.add_box(x, y, 0.668, width, length, 0.095, 'AF865B')
        m.add_box(x, y, 0.763, width * 0.94, 0.034, 0.008, 'D9BD8C')
    for y in (-2.60, -0.85, 0.30, 1.39):
        m.add_box(0.0, y, SKIFF_FLOOR, 2.10, 0.038, 0.023, 'B2BFB0')


def skiff_outfit(boat):
    m = boat.m
    # Low wire pot with an inset funnel, lashed against the side of the open well.
    x, cy = -0.91, 0.26
    radius, spring = 0.300, SKIFF_FLOOR + 0.15
    for dy in (-0.46, -0.20, 0.06, 0.33, 0.46):
        arc = [(x + radius * cos(i * pi / 6), cy + dy, spring + radius * sin(i * pi / 6)) for i in range(7)]
        for a, b in zip(arc, arc[1:]):
            m.add_tube(a, b, 0.023, '536F63', 5)
        for side in (-1, 1):
            px = x + side * radius
            m.add_tube((px, cy + dy, SKIFF_FLOOR), (px, cy + dy, spring), 0.024, '536F63', 5)
    for i in range(7):
        px, z = x + radius * cos(i * pi / 6), spring + radius * sin(i * pi / 6)
        m.add_tube((px, cy - 0.46, z), (px, cy + 0.46, z), 0.015, '819487', 5)
    for side in (-1, 1):
        m.add_tube(
            (x + side * radius, cy - 0.47, SKIFF_FLOOR + 0.028),
            (x + side * radius, cy + 0.47, SKIFF_FLOOR + 0.028),
            0.036,
            '936C4D',
            6,
        )
    m.add_tube((x, cy - 0.46, spring + 0.115), (x, cy - 0.10, spring + 0.096), 0.135, '54675A', 8, 0.061)
    # Oars are clipped to the inner coaming, leaving the center sole free.
    for px, height in ((1.26, 0.55), (1.32, 0.68)):
        m.add_tube((px, -1.69, height), (px, 1.30, height), 0.038, 'B89163', 7)
        m.add_tube((px, 1.27, height), (px, 1.91, height), 0.069, '9E7656', 7, 0.094)
    for y in (-1.09, 0.86):
        m.add_tube((1.27, y, 0.49), (1.38, y, 0.74), 0.036, '6A8277', 6)
    m.add_tube((0.0, 4.62, 0.819), (-0.35, 3.54, 0.79), 0.048, '4F625F', 7)
    m.add_tube((-0.35, 3.54, 0.79), (-0.40, 3.38, 0.786), 0.055, '394E50', 7)


def trawler_deck(boat, roof):
    m = boat.m

    # The non-slip hauling alley follows the sheer. A wide catch-hold hatch
    # is flush with that surface so gear can run aft from the net drum.
    def surface(x, y, rise=0.007):
        return (x, y, 0.72 + boat.hull_waterline('fishing', y)[1] + rise)

    for a, b in ((-0.45, -0.20), (-0.20, 2.0), (2.0, 3.80), (3.80, 4.52)):
        m.face(tuple(surface(x, y) for x, y in ((-1.21, a), (1.21, a), (1.21, b), (-1.21, b))), '7B7B78', (0, 0, 1))
    # A narrow frame stays level with the slight sheer of the hold access.
    for x in (-0.77, 0.77):
        for a, b in ((1.69, 2.0), (2.0, 2.87)):
            m.face(
                (
                    surface(x - 0.019, a, 0.012),
                    surface(x + 0.019, a, 0.012),
                    surface(x + 0.019, b, 0.012),
                    surface(x - 0.019, b, 0.012),
                ),
                'A3B4A7',
                (0, 0, 1),
            )
    for y in (1.69, 2.87):
        m.face(
            tuple(
                surface(x, y + dy, 0.012) for x, dy in ((-0.79, -0.025), (0.79, -0.025), (0.79, 0.025), (-0.79, 0.025))
            ),
            'A3B4A7',
            (0, 0, 1),
        )
    # The wheelhouse coaming meets the sloping deck. Its aft door faces the
    # walkway between the bulkhead and the winch, away from the shooting lane.
    base = boat._beveled_outline_corners(0.0, -3.03, -0.56, 1.079, 0.725, 0.23)
    m.add_hull_prism(base, [(x, y, 0.84) for x, y, _ in base], 'ABB8A4')
    door = ((-0.83, -0.550, 0.846), (-0.25, -0.550, 0.846), (-0.25, -0.650, 2.37), (-0.83, -0.650, 2.37))
    m.face(door, 'A7B7A7', (0, 1, 0.05))
    m.face(
        ((-0.756, -0.619, 1.94), (-0.324, -0.619, 1.94), (-0.324, -0.640, 2.26), (-0.756, -0.640, 2.26)),
        '456571',
        (0, 1, 0.05),
    )
    m.add_tube((-0.41, -0.584, 1.47), (-0.32, -0.584, 1.47), 0.025, 'E0CC98', 6)
    # Bedplates and bearings physically carry the net drum at the cabin bulkhead.
    axis_y, axis_z = 0.49, 1.37
    for side in (-1, 1):
        x = side * 0.95
        m.add_box(x, axis_y, 0.74, 0.23, 0.90, 0.09, '68807C')
        for dy in (-0.34, 0.34):
            m.add_tube((x, axis_y + dy, 0.80), (x, axis_y, axis_z), 0.082, '70847E', 7)
        m.add_tube((x - 0.068, axis_y, axis_z), (x + 0.068, axis_y, axis_z), 0.144, 'A3ACA0', 9)
        m.add_tube((side * 0.83, axis_y, axis_z), (side * 0.91, axis_y, axis_z), 0.48, 'BB884F', 12)
    m.add_tube((-1.03, axis_y, axis_z), (1.03, axis_y, axis_z), 0.073, '5C706C', 8)
    rings = (
        (-0.826, 0.405),
        (-0.57, 0.412),
        (-0.23, 0.359),
        (0.06, 0.388),
        (0.38, 0.356),
        (0.63, 0.409),
        (0.826, 0.397),
    )
    for (x, r), (nx, nr) in zip(rings, rings[1:]):
        m.add_tube((x, axis_y, axis_z), (nx, axis_y, axis_z), r, '517E74', 12, nr)
    for i in range(0, 12, 2):
        for direction in (-1, 1):
            line = [
                (
                    x,
                    axis_y + (r + 0.008) * cos((i + direction * j) * pi / 6),
                    axis_z + (r + 0.008) * sin((i + direction * j) * pi / 6),
                )
                for j, (x, r) in enumerate(rings)
            ]
            for a, b in zip(line, line[1:]):
                m.add_tube(a, b, 0.013, '9BB097', 5)
    # Stern goalposts carry the two trawl blocks. The roller below forms a
    # fair lead over the transom; nothing is hung in the middle of the net lane.
    for side in (-1, 1):
        x = side * 1.22
        for y in (2.65, 4.20):
            z = 0.72 + boat.hull_waterline('fishing', y)[1]
            m.add_box(x, y, z - 0.041, 0.25, 0.31, 0.095, '586F70')
            m.add_tube((x, y, z + 0.015), (side * 1.09, 3.91, 2.91), 0.082 if y > 3 else 0.064, 'A18A65', 8)
        m.add_tube((side * 1.09, 3.91, 2.74), (side * 0.73, 3.91, 2.92), 0.050, 'A18A65', 7)
        m.add_tube((side * 0.87, 3.91, 2.88), (side * 0.87, 3.91, 2.67), 0.035, '667879', 6)
        m.add_tube((side * 0.87 - 0.06, 3.91, 2.64), (side * 0.87 + 0.06, 3.91, 2.64), 0.106, '6E817D', 9)
        m.add_box(side * 0.99, 4.46, 0.792, 0.205, 0.28, 0.234, '75877F')
    m.add_tube((-1.16, 3.91, 2.92), (1.16, 3.91, 2.92), 0.097, 'C59763', 8)
    m.add_tube((-0.985, 4.46, 0.986), (0.985, 4.46, 0.986), 0.116, '86978B', 12)
    # A short raised exhaust and mast are fixed to the wheelhouse.
    m.add_tube((0.77, -0.74, 0.90), (0.77, -0.74, roof + 0.17), 0.095, '6C726B', 8)
    m.add_tube((0.77, -0.74, roof + 0.16), (0.77, -0.58, roof + 0.28), 0.091, '65716B', 8)
    m.add_tube((0.0, -1.64, roof - 0.045), (0.0, -1.53, roof + 0.65), 0.058, '9BAEA4', 8)
    m.add_tube((-0.52, -1.55, roof + 0.48), (0.52, -1.55, roof + 0.48), 0.060, 'CEC6A6', 7)
    m.add_tube((0.0, -1.53, roof + 0.63), (0.0, -1.51, roof + 0.92), 0.020, '9AAEA7', 6)


def trawler_outfit(boat):
    m = boat.m
    # Solid low bulwarks protect the working deck but stop before the stern roller.
    for side in (-1, 1):
        stations = (-4.35, -3.6, -2.1, -0.2, 1.12, 1.50, 2.0, 2.55, 2.94, 3.8, 4.55)
        points = []
        for y in stations:
            bw, sheer = boat.hull_waterline('fishing', y)
            x, z = side * 0.956 * bw, 0.72 + sheer
            points.append((x, y, z))
        tops = [(x, y, z + (0.38 if y <= -2.1 else 0.49)) for x, y, z in points]
        for a, b, av, bv in zip(points, points[1:], tops, tops[1:]):
            # A pair of open freeing ports lets wash drain over each side.
            lip = 0.135 if a[1] in (1.12, 2.55) else 0.0
            quad = ((a[0], a[1], a[2] + lip), (b[0], b[1], b[2] + lip), bv, av)
            m.face(quad, 'A65D4D', (side, 0, 0))
            m.face(quad, 'B3B1AC', (-side, 0, 0))
            m.add_tube(av, bv, 0.032, 'BFAB83', 7)
        boat._rail_sidelight(tops)
    boat.buoy_trim_ring(-1, 1.085, -1.31, 1.48, 0.20)
