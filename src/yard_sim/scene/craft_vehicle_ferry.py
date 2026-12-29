"""Double-ended 32 m island ferry. Mesh coordinates use the 10-unit hull datum."""

from math import cos, radians, sin

HULL_STATIONS = (
    (-5.0, 0.78, 0.18),
    (-4.72, 0.89, 0.17),
    (-4.28, 0.965, 0.16),
    (-3.55, 1.0, 0.15),
    (-1.65, 1.0, 0.15),
    (0.0, 1.0, 0.15),
    (1.65, 1.0, 0.15),
    (3.55, 1.0, 0.15),
    (4.28, 0.965, 0.16),
    (4.72, 0.89, 0.17),
    (5.0, 0.78, 0.18),
)
LANE_EDGE = 0.92
RAMP_WIDTH = 2.046
RAMP_LENGTH = 1.07
HINGE_Y = 4.965
HINGE_Z = 0.907
STOW_ANGLE = 99.0
WHEELHOUSE_PLATFORM = 2.24


def _rail(mesh, points, height):
    tops = []
    for x, y, z in points:
        top = (x, y, z + height)
        mesh.add_tube((x, y, z), top, 0.016, '8EA6A6', 6)
        tops.append(top)
    for a, b in zip(tops, tops[1:]):
        mesh.add_tube(a, b, 0.020, 'DCE2D4', 7)
        mesh.add_tube((a[0], a[1], a[2] - height * 0.48), (b[0], b[1], b[2] - height * 0.48), 0.010, '879F9E', 6)
    return tops


def add_loading_ramp(mesh, end, angle=STOW_ANGLE):
    """The steel leaf and its helpers rotate about the same sill at either end."""
    c, s = cos(radians(angle)), sin(radians(angle))

    def point(x, along, above=0.0):
        return (x, end * (HINGE_Y + along * c - above * s), HINGE_Z + along * s + above * c)

    half = RAMP_WIDTH / 2.0
    # The upper traction plate and underside ribs form a closed loading leaf.
    contour = (
        (-half, 0.0),
        (half, 0.0),
        (half, 0.84),
        (half - 0.085, RAMP_LENGTH),
        (-half + 0.085, RAMP_LENGTH),
        (-half, 0.84),
    )
    upper = [point(x, y) for x, y in contour]
    lower = [point(x, y, -0.022 if y in (0.0, RAMP_LENGTH) else -0.062) for x, y in contour]
    mesh.face(upper, '626561', (0.0, -end * s, c))
    mesh.face(lower, 'C6C4BF', (0.0, end * s, -c))
    for j in range(len(contour)):
        k = (j + 1) % len(contour)
        x, y = contour[j]
        nx, ny = contour[k]
        mesh.face(
            (upper[j], upper[k], lower[k], lower[j]),
            'D4AA54',
            (x + nx, end * (y + ny - RAMP_LENGTH) * c, (y + ny - RAMP_LENGTH) * s),
        )
    for x in (-0.87, -0.47, 0.0, 0.47, 0.87):
        mesh.add_tube(point(x, 0.29, -0.045), point(x, 0.90, -0.052), 0.027, '667F80', 5)
    for along in (0.20, 0.43, 0.66, 0.89):
        mesh.add_tube(point(-0.98, along, -0.042), point(0.98, along, -0.042), 0.016, '58747A', 5)
        mesh.add_tube(point(-0.91, along, 0.009), point(0.91, along, 0.009), 0.015, 'A4ADA2', 5)
    for side in (-1, 1):
        for along in (0.09, 0.39, 0.69):
            edge = side * (half - 0.040)
            mesh.face(
                (
                    point(edge, along, 0.012),
                    point(edge - side * 0.070, along + 0.045, 0.012),
                    point(edge - side * 0.070, along + 0.17, 0.012),
                    point(edge, along + 0.125, 0.012),
                ),
                'EFC35B',
                (0.0, -end * s, c),
            )
        # Fixed inboard cheeks carry the hinge and the hydraulic cylinder pin.
        x = side * 1.065
        mesh.add_box(x, end * 4.74, 0.902, 0.11, 0.38, 0.14, '677E7E')
        mesh.add_tube((x, end * 4.57, 1.03), (x, end * 4.57, 1.33), 0.064, 'B28E50', 8)
        pin = point(side * 1.018, 0.60, -0.008)
        base = (x, end * 4.57, 1.28)
        knuckle = tuple(a + 0.57 * (b - a) for a, b in zip(base, pin))
        mesh.add_tube(base, knuckle, 0.041, 'D9A544', 8)
        mesh.add_tube(knuckle, pin, 0.023, 'C8D1C9', 7)
        mesh.add_tube(point(side * 0.98, 0.0), point(side * 1.069, 0.0), 0.034, '435C63', 8)


def _vehicle_deck(vessel, ramp_angle):
    m = vessel.m

    # Match the slight sheer of the plated deck. Painted geometry is flush with
    # its substrate, including the continuous transitions at the two ramp sills.
    def surface(y):
        return 0.72 + vessel.hull_waterline('car_ferry', y)[1]

    def stripe(x, width, a, b, color, lift=0.006):
        m.face(
            (
                (x - width / 2, a, surface(a) + lift),
                (x + width / 2, a, surface(a) + lift),
                (x + width / 2, b, surface(b) + lift),
                (x - width / 2, b, surface(b) + lift),
            ),
            color,
            (0, 0, 1),
        )

    for first, last in zip(HULL_STATIONS, HULL_STATIONS[1:]):
        a, b = max(-HINGE_Y, first[0]), min(HINGE_Y, last[0])
        if b <= a:
            continue
        stripe(0.0, 2.06, a, b, '535650')
        for side in (-1, 1):
            stripe(side * LANE_EDGE, 0.023, a, b, 'DCC576', 0.009)
    for i in range(-5, 6):
        stripe(0, 0.026, i * 0.72 - 0.16, i * 0.72 + 0.16, 'E1DEC1', 0.010)
    for end in (-1, 1):
        for x in (-0.47, 0.47):
            y = end * 3.31
            z = surface(y) + 0.010
            m.face(
                (
                    (x - 0.045, y - end * 0.17, z),
                    (x + 0.045, y - end * 0.17, z),
                    (x + 0.045, y + end * 0.015, z),
                    (x - 0.045, y + end * 0.015, z),
                ),
                'E8E2BF',
                (0, 0, 1),
            )
            m.face(
                ((x - 0.11, y + end * 0.015, z), (x + 0.11, y + end * 0.015, z), (x, y + end * 0.18, z)),
                'E8E2BF',
                (0, 0, 1),
            )
        stripe(0.0, 1.74, end * 4.12 - 0.017, end * 4.12 + 0.017, 'E8E2BF', 0.011)
        add_loading_ramp(m, end, ramp_angle)


def _bridge(vessel):
    m = vessel.m
    # The stair tower sits on the side deck. Four knees support the inboard
    # bridge wing above truck height, leaving both marked lanes clear below.
    m.add_box(1.165, -0.23, 0.864, 0.405, 2.27, 1.321, 'DEDCC4')
    for y in (-1.12, -0.48, 0.18, 0.72):
        m.add_box(1.371, y, 1.31, 0.024, 0.36, 0.34, '365561')
        m.add_box(0.958, y, 1.32, 0.018, 0.35, 0.29, '3D5B65')
    m.add_box(0.965, 0.52, 0.87, 0.018, 0.30, 0.67, '55706F')
    for y in (-1.10, -0.25, 0.65):
        m.add_tube((1.02, y, 1.65), (0.976, y, 2.106), 0.042, '718B89', 7)
        m.add_tube((0.976, y, 2.106), (0.58, y, 2.218), 0.036, '718B89', 7)
    # The brackets are slanted back from the vehicle envelope below the deckhead.
    # Their whole face is carried by the outside of the trunk to full truck height.
    width, center = 1.04, 0.878

    def octagon(front, back, half, z):
        x1, x2 = center - half, center + half
        return [
            (x1 + 0.12, front, z),
            (x2 - 0.12, front, z),
            (x2, front + 0.13, z),
            (x2, back - 0.13, z),
            (x2 - 0.12, back, z),
            (x1 + 0.12, back, z),
            (x1, back - 0.13, z),
            (x1, front + 0.13, z),
        ]

    lip = octagon(-1.51, 1.15, width / 2, WHEELHOUSE_PLATFORM - 0.065)
    upper = octagon(-1.51, 1.15, width / 2, WHEELHOUSE_PLATFORM)
    m.add_hull_prism(lip, upper, '537575', 'B5A781')
    # A raked, wraparound wheelhouse provides views of both ramps.
    base = octagon(-1.19, 0.81, 0.398, WHEELHOUSE_PLATFORM)
    sill = octagon(-1.19, 0.81, 0.398, 2.415)
    window = octagon(-1.27, 0.89, 0.436, 2.822)
    roof = octagon(-1.29, 0.91, 0.464, 2.875)
    m.add_hull_prism(base, sill, 'F1E9CC')
    m.add_hull_prism(sill, window, '434647')
    m.add_hull_prism(window, roof, 'E6E0C8', 'B45F4D')
    vessel.crowned_roof(center, -0.19, 2.875, 0.970, 2.25, 0.071, 'AC5B49', 0.16)
    for a, b in zip(sill, window):
        m.add_tube(a, b, 0.014, 'D4DDCE', 6)
    for sx in (-1, 1):
        for y in (-0.57, 0.14, 0.56):
            m.add_tube((center + sx * 0.402, y, 2.415), (center + sx * 0.441, y, 2.821), 0.019, 'D0D9C9', 6)
    for ey in (-1, 1):
        near, far = (-1.195, -1.276) if ey < 0 else (0.815, 0.896)
        m.add_tube((center, near, 2.414), (center, far, 2.823), 0.017, 'D0D9C9', 6)
    # Full-pitch stair (19 risers, roughly 23 cm each) connects the side deck
    # to the aft wheelhouse landing. Railings follow its stringers.
    start, stop, lower = 2.99, 1.13, 0.872
    for side in (-1, 1):
        x = 1.151 + side * 0.173
        m.add_tube((x, start, lower + 0.010), (x, stop, WHEELHOUSE_PLATFORM - 0.038), 0.024, '627A77', 6)
        line = []
        for f in (0.0, 0.33, 0.66, 1.0):
            line.append((x, start + (stop - start) * f, lower + (WHEELHOUSE_PLATFORM - lower) * f))
        _rail(m, line, 0.275)
    for i in range(1, 20):
        f = i / 19
        m.add_box(
            1.151,
            start + (stop - start) * f,
            lower + (WHEELHOUSE_PLATFORM - lower) * f - 0.033,
            0.352,
            0.108,
            0.033,
            'BAA777',
        )


def _shelter(mesh):
    # Foot passengers wait on the side opposite the bridge, clear of the lanes.
    mesh.add_box(-1.167, -0.06, 0.866, 0.386, 3.55, 0.064, 'BAAC87')
    mesh.add_box(-1.33, -0.05, 0.926, 0.070, 2.81, 0.59, 'D9DCC4')
    for y in (-1.24, -0.62, 0.02, 0.66, 1.19):
        mesh.add_box(-1.369, y, 1.14, 0.017, 0.37, 0.27, '62818A')
    for y in (-1.56, -0.52, 0.52, 1.42):
        mesh.add_tube((-0.985, y, 0.925), (-0.985, y, 1.676), 0.022, 'A9BCAB', 7)
    base = [(-1.38, -1.69, 1.66), (-0.956, -1.69, 1.66), (-0.956, 1.54, 1.66), (-1.38, 1.54, 1.66)]
    mesh.add_hull_prism(base, [(x, y, z + 0.070) for x, y, z in base], '567675', '9CAE9D')
    for y in (-0.81, 0.40):
        mesh.add_box(-1.244, y, 0.927, 0.15, 0.65, 0.135, '81968D')
        mesh.add_box(-1.231, y, 1.062, 0.22, 0.71, 0.044, 'C49E68')
        mesh.add_box(-1.315, y, 1.104, 0.044, 0.71, 0.128, 'B9986C')


def build_deck(vessel, *, ramp_angle=STOW_ANGLE):
    _vehicle_deck(vessel, ramp_angle)
    _bridge(vessel)
    _shelter(vessel.m)


def fit_out(vessel):
    m = vessel.m
    for side in (-1, 1):

        def rail_points(ys):
            stations = []
            for y in ys:
                beam, sheer = vessel.hull_waterline('car_ferry', y)
                stations.append((side * (beam * 0.965 - 0.020), y, 0.72 + sheer))
            return stations

        # The outer handrails protect the side decks, not the ramp thresholds.
        for ys in ((-4.58, -4.14, -3.49, -2.83, -2.20, -1.63), (1.60, 2.25, 2.92, 3.56, 4.14, 4.58)):
            row = _rail(m, rail_points(ys), 0.31)
            if ys[0] < -4:
                vessel._rail_sidelight(row)
        for y in (-3.72, 3.70):
            m.add_box(side * 1.19, y, 0.867, 0.201, 0.272, 0.048, '647879')
            for offset in (-0.075, 0.075):
                x = side * 1.19
                m.add_tube((x, y + offset, 0.915), (x, y + offset, 1.045), 0.039, '586D70', 8)
                m.add_tube((x, y + offset, 1.045), (x, y + offset, 1.067), 0.049, 'BBC1AB', 8)
        for y in (-3.25, -1.91, 1.84, 3.23):
            m.add_tube((side * 1.403, y - 0.19, 0.52), (side * 1.403, y + 0.19, 0.52), 0.032, '263F49', 7)
    # Rails on the inboard wheelhouse wing follow the platform, with the
    # boarding stair left open on the outboard side of the aft landing.
    _rail(
        m,
        [
            (0.421, 1.06, WHEELHOUSE_PLATFORM),
            (0.395, 0.38, WHEELHOUSE_PLATFORM),
            (0.395, -0.48, WHEELHOUSE_PLATFORM),
            (0.419, -1.40, WHEELHOUSE_PLATFORM),
        ],
        0.188,
    )
    _rail(
        m,
        [(0.435, -1.42, WHEELHOUSE_PLATFORM), (0.82, -1.46, WHEELHOUSE_PLATFORM), (1.24, -1.42, WHEELHOUSE_PLATFORM)],
        0.188,
    )
    for y in (-2.77, -2.14, 1.95, 2.65):
        m.add_tube((-0.979, y, 0.868), (-0.979, y, 1.18), 0.018, 'ABC0AF', 6)
    for a, b in ((-2.77, -2.14), (1.95, 2.65)):
        m.add_tube((-0.979, a, 1.18), (-0.979, b, 1.18), 0.024, 'CFD6B9', 6)
    # Sheltered passenger escape gear and a compact mast on the bridge crown.
    for y in (-0.83, 0.64):
        for dy in (-0.16, 0.16):
            m.add_box(-1.16, y + dy, 1.728, 0.18, 0.079, 0.055, '6F8380')
        m.add_tube((-1.16, y - 0.29, 1.856), (-1.16, y + 0.29, 1.856), 0.092, 'E1D8B8', 9)
    m.add_tube((0.88, -0.28, 2.939), (0.88, -0.18, 3.307), 0.033, 'A3B4B1', 8)
    m.add_box(0.88, -0.19, 3.185, 0.49, 0.077, 0.055, 'E0DECB')
    m.add_tube((0.88, -0.18, 3.303), (0.88, -0.18, 3.455), 0.012, '91A7AA', 6)


def fit_machinery(vessel):
    # The double-ended machinery installation has one unit at either end.
    # Installed machinery is below closed flush hatches on the delivered vessel.
    if vessel.step_value not in (2, vessel.DRYDOCK_POWERTRAIN):
        return
    m = vessel.m
    for end in (-1, 1):
        cy = end * 3.1
        m.add_box(0.0, cy, 0.866, 0.48, 0.84, 0.077, '576E72')
        m.add_box(0.0, cy, 0.941, 0.38, 0.69, 0.245, '748C88')
        for dy in (-0.22, 0.0, 0.22):
            m.add_box(0.0, cy + dy, 1.186, 0.35, 0.080, 0.050, 'B4C0B5')
