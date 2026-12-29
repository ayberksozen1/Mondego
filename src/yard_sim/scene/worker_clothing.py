"""Tailored jackets and attached equipment for the articulated yard personnel."""

import math

from yard_sim.scene.geometry import _harbor_color
from yard_sim.scene.worker_shapes import WorkerMesh

# Heights are relative to the hip joint. The increasing cross sections describe
# a hem, waist, rib cage, shoulder and neckline in the same local space.
_TORSO = (
    (-0.044, 0.0, -0.010, 0.180, 0.124),
    (0.028, 0.0, -0.010, 0.195, 0.137),
    (0.148, 0.0, -0.004, 0.174, 0.124),
    (0.306, 0.0, 0.005, 0.209, 0.147),
    (0.398, 0.0, 0.001, 0.223, 0.150),
    (0.453, 0.0, -0.008, 0.234, 0.132),
    (0.486, 0.0, -0.011, 0.222, 0.117),
    (0.512, 0.0, -0.009, 0.176, 0.104),
    (0.534, 0.0, -0.004, 0.089, 0.081),
)
_SIDES = 16


def _surface_angle(z, angle, lift):
    """Sample the actual polygon at height z so sewn trims follow the cloth."""
    # The loop finds the band that holds z; its edges are used after it.
    for lower, upper in zip(_TORSO, _TORSO[1:]):  # noqa: B007
        if z <= upper[0]:
            break
    f = (z - lower[0]) / (upper[0] - lower[0])
    cy, rx, ry = (a + f * (b - a) for a, b in zip(lower[2:], upper[2:]))
    angle = math.radians(angle)
    step = math.tau / _SIDES
    chord = math.cos(step / 2.0) / math.cos(angle % step - step / 2.0)
    return (math.sin(angle) * (rx * chord + lift), cy + math.cos(angle) * (ry * chord + lift), z)


def _trim(mesh, color, rows, lift=0.003):
    """Drape a band or pocket on the jacket. Angle zero is the centre front."""
    width = max(right - left for _, left, right in rows)
    cuts = max(1, math.ceil(width / (360.0 / _SIDES)))
    for (z0, l0, r0), (z1, l1, r1) in zip(rows, rows[1:]):
        heights = [z0, *(z for z, *_ in _TORSO if z0 < z < z1), z1]
        previous = None
        for z in heights:
            f = (z - z0) / (z1 - z0)
            left, right = l0 + f * (l1 - l0), r0 + f * (r1 - r0)
            edge = [_surface_angle(z, left + (right - left) * j / cuts, lift) for j in range(cuts + 1)]
            if previous is not None:
                for j in range(cuts):
                    mesh.face((previous[j + 1], previous[j], edge[j], edge[j + 1]), color)
            previous = edge


def _band(mesh, color, low, high, lift=0.003):
    _trim(mesh, color, ((low, -180.0, 180.0), (high, -180.0, 180.0)), lift)


def _pilot_lifejacket(mesh):
    """A narrow horseshoe inflatable over a bridge jacket."""
    for side in (-1, 1):
        x = side * 0.090
        mesh.profile(
            (
                (0.165, x, 0.121, 0.025, 0.024),
                (0.188, x, 0.139, 0.043, 0.033),
                (0.323, x, 0.145, 0.045, 0.036),
                (0.430, x, 0.124, 0.049, 0.040),
                (0.485, x, 0.093, 0.044, 0.042),
                (0.511, x, 0.061, 0.039, 0.043),
                (0.529, x, 0.018, 0.034, 0.049),
            ),
            'AA5949',
            12,
        )
        mesh.oval((x, -0.013, 0.522), (0.037, 0.095, 0.027), 'AA5949', 12)
        mesh.oval((x, 0.160, 0.346), (0.029, 0.011, 0.018), 'DFD8C0', 10)
        mesh.oval((side * 0.164, -0.005, 0.505), (0.047, 0.056, 0.012), '263B49', 10)
        for y in (-0.019, -0.004, 0.011, 0.026):
            mesh.add_box(side * 0.164, y, 0.514, 0.060, 0.007, 0.004, 'C6A063')
    mesh.oval((0.0, -0.091, 0.508), (0.113, 0.053, 0.031), 'AA5949', 12)
    _band(mesh, '323F42', 0.155, 0.177, 0.005)
    mesh.add_box(0.0, 0.129, 0.151, 0.039, 0.013, 0.028, 'B6B7A1')


def _deck_gear(mesh, trim):
    # A foam work vest wraps the rib cage. The fronts meet at a zip and
    # angle toward the shoulders, leaving a V neck and open armholes.
    gold = 'D9A348'
    _trim(
        mesh,
        gold,
        (
            (0.136, 52.0, 308.0),
            (0.245, 52.0, 308.0),
            (0.356, 68.0, 292.0),
            (0.442, 104.0, 256.0),
            (0.485, 139.0, 221.0),
        ),
        0.014,
    )
    for side in (-1, 1):
        panels = ((0.136, 2.0, 55.0), (0.245, 2.0, 55.0), (0.356, 2.0, 70.0), (0.425, 13.0, 70.0), (0.481, 27.0, 55.0))
        _trim(mesh, gold, tuple((z, *sorted((side * a, side * b))) for z, a, b in panels), 0.017)
        tape = sorted((side * 18.0, side * 36.0))
        _trim(mesh, trim, ((0.356, *tape), (0.385, *tape)), 0.020)
    _band(mesh, '495450', 0.194, 0.218, 0.019)
    mesh.add_box(0.0, 0.152, 0.192, 0.042, 0.015, 0.029, 'BDBCA4')
    # A short coiled heaving line hangs at the left hip, leaving both hands free.
    for loop in range(3):
        line = []
        for index in range(13):
            angle = math.tau * index / 12
            line.append(
                (
                    -0.154 - 0.012 * loop + 0.022 * math.cos(angle),
                    -0.040 + 0.052 * math.cos(angle),
                    0.041 + 0.075 * math.sin(angle),
                )
            )
        for a, b in zip(line, line[1:]):
            mesh.add_tube(a, b, 0.0067, 'BC9768', 6)
    mesh.add_tube((-0.166, -0.044, 0.110), (-0.161, -0.035, 0.140), 0.010, '44534A', 7)


def _dive_gear(mesh):
    for side in (-1, 1):
        # Harness straps and side bladders wrap around a close-fitting drysuit.
        center = side * 34
        _trim(
            mesh,
            '778F82',
            ((0.119, center - 5, center + 5), (0.397, center - 7, center + 7), (0.484, center - 8, center + 8)),
            0.006,
        )
        mesh.oval((side * 0.165, -0.028, 0.234), (0.051, 0.082, 0.165), '24373C', 10)
        mesh.add_box(side * 0.098, 0.136, 0.325, 0.043, 0.012, 0.029, 'A9AC96')
    _band(mesh, '27373A', 0.107, 0.145, 0.007)
    mesh.add_box(0.0, 0.134, 0.109, 0.040, 0.021, 0.036, 'B7B7A4')
    # One rounded dive cylinder, retained by two tank bands and a first-stage valve.
    mesh.profile(
        (
            (0.029, 0.0, -0.198, 0.046, 0.048),
            (0.047, 0.0, -0.199, 0.083, 0.086),
            (0.083, 0.0, -0.199, 0.093, 0.094),
            (0.393, 0.0, -0.199, 0.093, 0.094),
            (0.445, 0.0, -0.199, 0.081, 0.082),
            (0.470, 0.0, -0.199, 0.042, 0.046),
            (0.482, 0.0, -0.199, 0.024, 0.026),
        ),
        'C8B767',
        16,
    )
    for z in (0.141, 0.309):
        mesh.profile(((z, 0.0, -0.199, 0.095, 0.096), (z + 0.027, 0.0, -0.199, 0.095, 0.096)), '424D4D', 16)
    mesh.add_tube((0.0, -0.199, 0.475), (0.0, -0.199, 0.509), 0.023, 'A5A9A1', 10)
    mesh.add_tube((-0.034, -0.199, 0.507), (0.045, -0.199, 0.507), 0.016, '647168', 10)
    hose = (
        (0.034, -0.199, 0.506),
        (0.121, -0.164, 0.464),
        (0.148, -0.079, 0.485),
        (0.148, 0.026, 0.480),
        (0.138, 0.112, 0.408),
        (0.110, 0.153, 0.283),
    )
    for a, b in zip(hose, hose[1:]):
        mesh.add_tube(a, b, 0.010, '35464A', 8)
    mesh.oval((0.107, 0.153, 0.262), (0.034, 0.017, 0.031), 'C9A84E', 10)
    mesh.oval((0.107, 0.168, 0.263), (0.018, 0.008, 0.017), '57685F', 8)


def _equipment(mesh, role, trim):
    """Position gear against the back, chest or belt, leaving both shoulder joints free."""
    if role in ('hull', 'mechanical', 'electrical', 'carpentry', 'logistics', 'marine_engineer'):
        leather = '836548' if role == 'carpentry' else '465457'
        mesh.profile(
            (
                (-0.033, 0.159, 0.059, 0.044, 0.030),
                (-0.015, 0.159, 0.060, 0.069, 0.043),
                (0.065, 0.159, 0.060, 0.071, 0.044),
                (0.098, 0.159, 0.060, 0.065, 0.037),
            ),
            leather,
            10,
        )
        mesh.add_box(0.156, 0.097, 0.050, 0.079, 0.014, 0.028, '697679')
        if role == 'carpentry':
            mesh.add_tube((0.172, 0.075, 0.088), (0.181, 0.074, 0.190), 0.010, 'C6A171', 7)
        elif role == 'marine_engineer':
            mesh.add_tube((0.168, 0.068, 0.075), (0.174, 0.071, 0.172), 0.009, '9AA49E', 7)
            for dx in (-0.008, 0.008):
                mesh.add_tube((0.174 + dx * 0.6, 0.071, 0.168), (0.174 + dx, 0.072, 0.190), 0.005, 'AAB3AD', 6)
    if role in ('electrical', 'safety', 'guard', 'naval_patrol', 'community_police', 'logistics', 'marine_engineer'):
        mesh.add_box(-0.125, 0.100, 0.319, 0.054, 0.044, 0.084, '35474F')
        mesh.add_box(-0.125, 0.126, 0.361, 0.035, 0.009, 0.021, '91AAA2')
        mesh.add_tube((-0.144, 0.116, 0.400), (-0.152, 0.119, 0.478), 0.005, '364754', 6)
    if role == 'architect':
        # The strap holds a roll of blueprints diagonally against the back.
        mesh.add_tube((0.144, -0.122, 0.057), (-0.139, -0.150, 0.448), 0.034, 'CFCCB6', 10)
        mesh.add_tube((-0.107, -0.147, 0.405), (-0.151, -0.151, 0.466), 0.031, 'F3EDDA', 10)
        mesh.add_tube((-0.070, -0.143, 0.352), (-0.084, -0.145, 0.372), 0.036, '6A8793', 10)
        for x, color in ((0.087, '44667B'), (0.102, 'B6774C')):
            mesh.add_tube((x, 0.137, 0.322), (x, 0.145, 0.372), 0.005, color, 6)
    elif role == 'naval_patrol':
        for side in (-1, 1):
            mesh.oval((side * 0.161, -0.005, 0.485), (0.062, 0.063, 0.017), 'D9D7BB', 10)
            mesh.add_box(side * 0.163, 0.012, 0.498, 0.066, 0.015, 0.006, '9B8055')
    elif role == 'visitor':
        for side in (-1, 1):
            a, b = sorted((side * 25.0 - 2.0, side * 25.0 + 2.0))
            _trim(mesh, '576878', ((0.276, side * 3.0 - 2.0, side * 3.0 + 2.0), (0.471, a, b)), 0.005)
        _trim(mesh, 'F1DFBA', ((0.216, -11.0, 11.0), (0.282, -11.0, 11.0)), 0.008)
    elif role == 'captain':
        _pilot_lifejacket(mesh)
    elif role == 'deckhand':
        _deck_gear(mesh, trim)
    elif role == 'diver':
        _dive_gear(mesh)
    elif role == 'trial':
        for side in (-1, 1):
            x = side * 0.110
            mesh.profile(
                (
                    (0.100, x, 0.109, 0.045, 0.032),
                    (0.133, x, 0.122, 0.079, 0.050),
                    (0.348, x, 0.125, 0.076, 0.057),
                    (0.443, x, 0.100, 0.057, 0.044),
                    (0.485, x, 0.045, 0.038, 0.034),
                ),
                'EE9B58',
                10,
            )
            mesh.add_box(x, 0.171, 0.320, 0.073, 0.013, 0.028, trim)
        mesh.add_box(0.0, 0.162, 0.189, 0.268, 0.024, 0.031, '44565D')
        mesh.add_box(0.0, 0.180, 0.189, 0.048, 0.019, 0.034, 'ABB5A9')
    elif role == 'fire':
        for side in (-1, 1):
            x = side * 0.075
            mesh.profile(
                (
                    (0.062, x, -0.175, 0.025, 0.025),
                    (0.088, x, -0.176, 0.063, 0.060),
                    (0.396, x, -0.175, 0.065, 0.061),
                    (0.431, x, -0.174, 0.047, 0.044),
                    (0.447, x, -0.174, 0.019, 0.019),
                ),
                '81928B',
                10,
            )
            mesh.add_tube((x, -0.176, 0.216), (x, -0.176, 0.241), 0.067, '445959', 10)
    elif role == 'laminate':
        mesh.profile(
            (
                (0.013, 0.135, -0.081, 0.039, 0.036),
                (0.030, 0.135, -0.087, 0.052, 0.044),
                (0.137, 0.135, -0.087, 0.052, 0.044),
                (0.161, 0.135, -0.087, 0.036, 0.032),
            ),
            '42696B',
            8,
        )
    elif role == 'reporter':
        _trim(mesh, 'E4DBBF', ((0.298, 11, 45), (0.345, 11, 45)), 0.007)
    elif role == 'camera_operator':
        _trim(mesh, '51636A', ((0.067, -65, -52), (0.475, 25, 38)), 0.007)


def uniform_torso(role, civil, vest, fabric, trousers, trim, skin):
    mesh = WorkerMesh()
    mesh.profile(_TORSO, vest, _SIDES)
    mesh.profile(
        ((-0.083, 0.0, -0.012, 0.160, 0.110), (-0.054, 0.0, -0.013, 0.191, 0.132), (0.008, 0.0, -0.010, 0.191, 0.132)),
        trousers,
        _SIDES,
    )
    mesh.profile(
        (
            (0.502, 0.0, 0.0, 0.069, 0.070),
            (0.539, 0.0, 0.0, 0.077, 0.070),
            (0.594, 0.0, 0.007, 0.067, 0.067),
            (0.610, 0.0, 0.009, 0.061, 0.063),
        ),
        '2E3F42' if role == 'diver' else skin,
        12,
    )

    # A short shirt opening and narrow zip leave the reflective strips clearly visible.
    collar = tuple(0.45 * outer + 0.55 * inner for outer, inner in zip(_harbor_color(vest), _harbor_color(fabric)))
    _trim(mesh, collar, ((0.482, -1.0, 1.0), (0.502, -8.0, 8.0), (0.520, -16.0, 16.0), (0.534, -21.0, 21.0)))
    _trim(mesh, '526162', ((0.033, -1.3, 1.3), (0.482, -1.3, 1.3)), 0.004)

    if not civil:
        _band(mesh, '3E4F56', 0.021, 0.046)
        mesh.add_box(0.0, 0.125, 0.023, 0.052, 0.015, 0.023, '7C898A')
        # Wide marine and dive harnesses have their own stripes and chest pieces.
        if role not in ('trial', 'captain', 'deckhand', 'diver', 'naval_patrol', 'guard'):
            _band(mesh, trim, 0.146, 0.175)
            for center in (-146.0, -34.0, 34.0, 146.0):
                _trim(
                    mesh,
                    trim,
                    ((0.176, center - 4, center + 4), (0.396, center - 4, center + 4), (0.492, center - 5, center + 5)),
                )
        if role not in ('trial', 'captain', 'deckhand', 'fire', 'diver'):
            _trim(mesh, fabric, ((0.253, 18.0, 40.0), (0.264, 12.0, 47.0), (0.336, 12.0, 47.0)), 0.005)
            _trim(mesh, trim, ((0.324, 12.0, 47.0), (0.335, 12.0, 47.0)), 0.007)
    if role:
        _equipment(mesh, role, trim)
    return mesh
