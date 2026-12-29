"""Finished joinery and passenger fittings for three coastal leisure craft."""

import math

from .light_craft_parts import deck_height, tube_run


def _sidelight(boat, side, x, y, z):
    x *= side
    boat.m.add_box(x, y, z, 0.13, 0.20, 0.06, 'D6D7C6')
    boat.m.add_box(x, y, z + 0.06, 0.13, 0.20, 0.085, boat.sidelight_color(x))


def _picnic_benches(boat):
    m = boat.m
    for side in (-1, 1):
        x = side * boat.half_beam * 0.63
        m.add_box(x, 0.15, 0.69, 0.54, 4.1, 0.52, 'AA8055')
        boat.crowned_roof(x, 0.15, 1.21, 0.71, 4.14, 0.18, 'DDD3BB', 0.23)
        boat.crowned_roof(x + side * 0.24, 0.15, 1.33, 0.18, 3.94, 0.36, '767673', 0.08)
    m.add_tube((0, 0.63, 0.73), (0, 0.63, 1.51), 0.10, '666C63', 8)
    boat.crowned_roof(0, 0.63, 1.50, 0.79, 1.73, 0.13, 'B6844F', 0.23)
    m.add_box(0, -2.02, 0.76, 0.64, 0.50, 0.73, '94704A')
    boat.crowned_roof(0, -2.02, 1.49, 0.74, 0.55, 0.12, 'E8D2A6')


def _picnic_awning(boat):
    m = boat.m
    half = boat.half_beam * 0.88
    for side in (-1, 1):
        for y in (-1.88, 2.19):
            m.add_tube((side * half * 0.91, y, deck_height(boat, y) - 0.02), (side * half, y, 2.67), 0.041, 'D2C5A6')
        tube_run(m, [(side * half, -2.06, 2.66), (side * half, 2.40, 2.66)], 0.04, 'C8B99B')
    # Each crosswise canvas stripe follows the cambered bows and shares its hem with the next.
    arch = ((-1, 2.67), (-0.70, 2.84), (0, 2.91), (0.70, 2.84), (1, 2.67))
    for i in range(7):
        y = -2.13 + i * 0.66
        color = '7F403B' if i % 2 == 0 else 'EBE9E4'
        for (x1, z1), (x2, z2) in zip(arch, arch[1:]):
            m.face(
                ((x1 * half, y, z1), (x2 * half, y, z2), (x2 * half, y + 0.66, z2), (x1 * half, y + 0.66, z1)),
                color,
                (0, 0, 1),
            )
        for side in (-1, 1):
            x = side * half
            m.face(
                ((x, y, 2.67), (x, y + 0.66, 2.67), (x, y + 0.66, 2.59), (x, y + 0.33, 2.52), (x, y, 2.59)),
                color,
                (side, 0, 0),
            )
    # The bent end bows support the edge of the canvas when seen from below.
    for y in (-2.13, 2.49):
        tube_run(m, [(x * half, y, z - 0.02) for x, z in arch], 0.035, 'D9C8A6')
    # A small wooden wheel faces the benches; the column meets the back of the console.
    hub = (0, -1.60, 1.49)
    m.add_tube((0, -1.84, 1.40), hub, 0.058, 'A39778', 7)
    rim = [
        (
            0.204 * math.cos(i * math.tau / 12),
            hub[1] - 0.076 * math.sin(i * math.tau / 12),
            hub[2] + 0.192 * math.sin(i * math.tau / 12),
        )
        for i in range(12)
    ]
    tube_run(m, rim + rim[:1], 0.026, '8D6341', 5)
    for point in rim[::4]:
        m.add_tube(hub, point, 0.023, 'CDBB94', 5)
    for side in (-1, 1):
        # A low brass rail follows the foredeck but leaves access to both boarding sides.
        posts = []
        for y in (-4.29, -3.72, -3.05):
            x = side * 0.83 * boat.hull_waterline(boat.item_type, y)[0]
            z = deck_height(boat, y)
            m.add_tube((x, y, z - 0.014), (x, y, z + 0.24), 0.028, 'C3AB7D')
            posts.append((x, y, z + 0.24))
        tube_run(m, posts, 0.033, 'D9B889')
        _sidelight(boat, side, boat.half_beam * 0.62, -3.03, deck_height(boat, -3.03) - 0.012)
    z = deck_height(boat, 3.42)
    boat.crowned_roof(0, 3.42, z - 0.008, 1.40, 0.79, 0.085, 'AE8359', 0.18)
    m.add_box(0, 3.50, z + 0.076, 0.28, 0.056, 0.035, 'D6C5A3')


def _runabout_joinery(boat):
    mesh = boat.m
    # Insert the cockpit breaks along the same sheer stations used by the hull.
    stations = tuple(row[0] for row in boat.hull_station_table(boat.item_type))
    ends = sorted({*stations, -1.65, -0.10, 0.40, 1.90})
    # Closed deck sections are cambered. Two openings expose the lower sole between
    # the continuous side decks, with a solid bridge separating the two cockpits.
    bands = (
        (-0.97, -0.74, '9B5838'),
        (-0.74, -0.47, 'B7754B'),
        (-0.47, -0.11, '9E5E3C'),
        (-0.11, -0.075, 'E6C795'),
        (-0.075, 0.075, 'B77C4E'),
        (0.075, 0.11, 'E6C795'),
        (0.11, 0.47, '9E5E3C'),
        (0.47, 0.74, 'B7754B'),
        (0.74, 0.97, '9B5838'),
    )

    def point(fraction, y, rise=True):
        half = boat.hull_waterline(boat.item_type, y)[0]
        top = 0.15 + (1 - abs(fraction)) * 0.095 if rise else -0.009
        return fraction * half, y, deck_height(boat, y) + top

    for fore, aft in zip(ends, ends[1:]):
        cockpit = -1.65 <= fore < -0.10 or 0.40 <= fore < 1.90
        for left, right, color in bands:
            if cockpit and left >= -0.74 and right <= 0.74:
                continue
            mesh.face((point(left, fore), point(right, fore), point(right, aft), point(left, aft)), color, (0, 0, 1))
        for side in (-1, 1):
            outer = side * 0.97
            mesh.face(
                (point(outer, fore, False), point(outer, fore), point(outer, aft), point(outer, aft, False)),
                '8D5036',
                (side, 0, 0),
            )
            if cockpit:
                inner = side * 0.74
                mesh.face(
                    (point(inner, fore, False), point(inner, fore), point(inner, aft), point(inner, aft, False)),
                    '693F32',
                    (-side, 0, 0),
                )
    for y, outward in ((-1.65, 1), (-0.10, -1), (0.40, 1), (1.90, -1)):
        for left, right, _ in bands[1:-1]:
            mesh.face(
                (point(left, y), point(right, y), point(right, y, False), point(left, y, False)),
                '724631',
                (0, outward, 0),
            )
    for y in (ends[0], ends[-1]):
        for left, right, _ in bands:
            mesh.face(
                (point(left, y), point(right, y), point(right, y, False), point(left, y, False)),
                '8D5036',
                (0, -1 if y < 0 else 1, 0),
            )
    for y in (-0.68, 1.28):
        sill = deck_height(boat, y)
        width = 1.39 * boat.hull_waterline(boat.item_type, y)[0]
        mesh.add_box(0, y, sill - 0.015, width * 0.91, 0.54, 0.145, '8B674F')
        boat.crowned_roof(0, y, sill + 0.13, width, 0.62, 0.14, 'AF977B')
        boat.crowned_roof(0, y + 0.25, sill + 0.246, width * 0.98, 0.21, 0.235, 'AA947D', 0.095)


def _runabout_fittings(boat):
    mesh = boat.m
    # Curved glazing with trailing ends, divided at the helm by a single chrome post.
    for side in (-1, 1):
        lower = [
            (side * boat.half_beam * x, y, deck_height(boat, y) + z)
            for x, y, z in ((0, -1.71, 0.25), (0.53, -1.66, 0.21), (0.78, -1.46, 0.18), (0.84, -0.83, 0.17))
        ]
        upper = [
            (x * 0.955, y + setback, z + height)
            for (x, y, z), setback, height in zip(lower, (0.24, 0.24, 0.16, 0.04), (0.54, 0.51, 0.42, 0.16))
        ]
        for i in range(3):
            panel = (lower[i], lower[i + 1], upper[i + 1], upper[i])
            mesh.face(panel, ('557D93', '719CA2', '567D83')[i], (side * (i + 0.1), -1, 0.5))
            mesh.face(panel[::-1], '658586', (-side * (i + 0.1), 1, -0.5))
        tube_run(mesh, upper, 0.029, 'DCDCC7')
        tube_run(mesh, lower, 0.028, 'C4CBB7')
        mesh.add_tube(lower[-1], upper[-1], 0.026, 'C9CFBD')
        if side > 0:
            mesh.add_tube(lower[0], upper[0], 0.032, 'DCDCC7')
        _sidelight(boat, side, boat.half_beam * 0.69, -2.63, deck_height(boat, -2.63) + 0.17)
    # Aft hatch ventilation keeps the distinctive polished engine cover visibly clear.
    for side in (-1, 1):
        for i in range(3):
            y = 2.77 + 0.17 * i
            mesh.add_box(side * boat.half_beam * 0.47, y, deck_height(boat, y) + 0.202, 0.40, 0.061, 0.041, 'C2B498')


def build_reef_crossdeck(mesh, deck_fitted, deck_color):
    """Split the bridge deck into walkways so the viewing well has real depth."""
    for y in (-3.27, -1.29, 1.62, 3.57):
        mesh.add_tube((-1.44, y, 0.63), (1.44, y, 0.63), 0.09, '90908D')
    if not deck_fitted:
        return
    for side in (-1, 1):
        mesh.add_box(side * 1.25, 0.48, 0.70, 1.00, 7.60, 0.22, deck_color)
    mesh.add_box(0, -2.31, 0.70, 1.50, 2.02, 0.22, deck_color)
    mesh.add_box(0, 2.95, 0.70, 1.50, 2.66, 0.22, deck_color)

    # Clear-bottom tour window. Its bevel and cross mullions sit below the side decks.
    glass_z = 0.68
    for side in (-1, 1):
        mesh.face(
            (
                (side * 0.75, -1.30, 0.92),
                (side * 0.75, 1.62, 0.92),
                (side * 0.63, 1.53, glass_z),
                (side * 0.63, -1.21, glass_z),
            ),
            '548C8E',
            (-side, 0, 0.4),
        )
    for y, inside in ((-1.30, -1.21), (1.62, 1.53)):
        mesh.face(
            ((-0.75, y, 0.92), (0.75, y, 0.92), (0.63, inside, glass_z), (-0.63, inside, glass_z)),
            '477C80',
            (0, 1 if y < 0 else -1, 0.4),
        )
    mesh.add_box(0, 0.16, glass_z - 0.035, 1.26, 2.74, 0.035, '9A9A98')
    for y in (-0.58, 0.34):
        mesh.add_box(0, y, glass_z, 1.275, 0.05, 0.035, 'BCD6C2')
    for x, y in ((-0.38, -0.86), (0.11, -0.13), (-0.16, 1.00)):
        z = glass_z + 0.003
        mesh.face(((x, y, z), (x + 0.14, y, z), (x + 0.45, y + 0.34, z), (x + 0.39, y + 0.34, z)), 'A1D5C6', (0, 0, 1))


def _reef_cabin(boat):
    m = boat.m
    boat.add_vessel_cabin(-2.39, 1.86, 2.83, 0.917, 1.24, 'F0E7CB', 'E2E0DB')
    boat.crowned_roof(0, -2.39, 2.139, 3.04, 2.15, 0.13, 'B4884C', 0.26)
    for side in (-1, 1):
        x = side * 1.28
        m.add_box(x, 1.01, 0.92, 0.37, 1.56, 0.24, '898987')
        boat.crowned_roof(x, 1.01, 1.16, 0.50, 1.63, 0.13, 'E4B463', 0.14)


def _reef_rails(boat):
    m = boat.m
    for side in (-1, 1):
        x = side * 1.71
        for y in (-1.21, 0.22, 1.64, 3.91):
            m.add_tube((x, y, 0.91), (x, y, 1.50), 0.032, 'DCE2CE')
        tube_run(m, [(x, -1.21, 1.50), (x, 3.91, 1.50), (side * 0.64, 3.91, 1.50)], 0.035, 'DCE2CE')
        m.add_tube((side * 0.64, 3.91, 0.92), (side * 0.64, 3.91, 1.51), 0.032, 'DCE2CE')
        # Aft shade leaves the amidships observation well open to daylight.
        for y in (1.90, 3.72):
            m.add_tube((side * 1.55, y, 0.91), (side * 1.49, y, 2.10), 0.046, 'CFD7C5')
        _sidelight(boat, side, 1.25, -2.26, 2.22)
    boat.crowned_roof(0, 2.82, 2.085, 3.29, 2.27, 0.155, 'AEA489', 0.30)
    for x in (-0.65, 0.65):
        m.add_box(x, 2.91, 0.92, 0.48, 0.84, 0.21, '898987')
        boat.crowned_roof(x, 2.91, 1.13, 0.65, 0.99, 0.15, 'E4B463')


def build_deck(boat):
    if boat.item_type == 'picnic_launch_5':
        _picnic_benches(boat)
    elif boat.item_type == 'mahogany_runabout_10':
        _runabout_joinery(boat)
    else:
        _reef_cabin(boat)


def add_fittings(boat):
    if boat.item_type == 'picnic_launch_5':
        _picnic_awning(boat)
    elif boat.item_type == 'mahogany_runabout_10':
        _runabout_fittings(boat)
    else:
        _reef_rails(boat)
