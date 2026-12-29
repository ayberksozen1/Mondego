"""Civil workboat wheelhouses and task equipment, in normalized hull coordinates."""

from math import cos, sin, tau

from yard_sim.scene import craft_fishing

# Stern and bow join the existing hull envelope. Unique cabin profiles use
# front/aft stations, beam, floor, height, windows, rake, wall and roof colors.
WHEELHOUSES = {
    'service': (-2.72, 0.10, 2.26, 0.82, 1.18, 3, 0.28, 'E6E0CF', 'A79367'),
    'fishing': (-3.03, -0.56, 2.16, 0.834, 1.82, 3, -0.075, 'E5D9C1', '8F4D3D'),
    'electric': (-2.43, 2.26, 2.61, 0.83, 1.02, 5, 0.61, 'EAE6D8', 'E4DDD1'),
    'pilot': (-2.70, 0.83, 2.48, 0.85, 1.23, 3, 0.40, 'DC692E', 'E5CF9E'),
    'steel_workboat': (-2.87, -0.63, 2.61, 0.87, 1.22, 3, 0.11, 'D3CBB7', 'A68A50'),
    'rescue_launch': (-2.58, 0.54, 2.32, 0.82, 1.13, 3, 0.47, 'DC732C', 'DBD8CD'),
    'electric_taxi': (-2.61, 2.02, 2.20, 0.84, 0.97, 6, 0.69, 'E7E1D2', '994B49'),
    'harbor_tug': (-2.52, -0.18, 2.21, 1.27, 1.09, 3, 0.04, 'E2D0A7', 'CC9B3D'),
    'coastal_freighter': (1.19, 3.67, 1.96, 1.42, 0.78, 4, 0.12, 'E4DCCA', 'C0B59E'),
    'electric_cat_9': (-2.22, 1.40, 2.92, 0.85, 0.91, 4, 0.16, 'EBE8DB', 'E2DAC5'),
    'pilot_boat_14': (-3.00, 1.13, 2.43, 0.85, 1.29, 4, 0.66, 'DA762D', 'DD9A42'),
    'crew_cat_18': (-0.97, 2.58, 2.54, 1.14, 1.02, 4, 0.26, 'E3DCC9', 'CF783B'),
    'buoy_tender_24': (-3.05, -0.74, 2.39, 0.87, 1.19, 3, 0.09, 'DED2B6', 'B88A42'),
    'research_vessel_48': (-2.77, -0.44, 1.51, 1.54, 0.58, 4, 0.19, 'E6DED0', 'C7BEA8'),
    'dive_boat_15': (-2.98, -0.02, 2.39, 0.84, 1.25, 4, 0.37, 'D9D6C9', '9C5C43'),
    'coastal_patrol_13': (-2.86, 1.13, 1.92, 0.80, 1.08, 3, 0.78, 'E7E5D9', '8D4435'),
    'dock_tug_17': (-2.06, 0.48, 2.24, 0.93, 1.25, 3, 0.10, 'E2CCA4', 'C78E3A'),
    'fireboat_21': (-2.75, 0.72, 2.29, 0.83, 1.22, 3, 0.42, 'E2D6C8', 'A23C32'),
    'sea_ambulance_12': (-2.79, 2.16, 2.28, 0.82, 1.26, 4, 0.56, 'ECEADF', 'ECE7D8'),
    'campus_research_17': (-2.57, -0.52, 2.06, 0.83, 1.28, 3, 0.15, 'E5E1C9', 'B5A98D'),
}


def _lerp(a, b, weight):
    return tuple(x + (y - x) * weight for x, y in zip(a, b))


def _wheelhouse(d, front, aft, beam, base, height, panes, rake, wall, roof):
    m = d.m
    half, corner = beam / 2, min(0.23, beam * 0.15)
    sill, header, top = base + 0.37 * height, base + 0.86 * height, base + height
    lower = d._beveled_outline_corners(0.0, front, aft, half, base, corner)
    band = d._beveled_outline_corners(0.0, front + 0.06, aft - 0.04, half * 0.98, sill, corner)
    brow = d._beveled_outline_corners(0.0, front + rake, aft - 0.12, half * 0.88, header, corner * 0.91)
    crown = [(x * 0.985, y, top) for x, y, _ in brow]
    m.add_hull_prism(lower, band, wall)
    m.add_hull_prism(band, brow, '414745', '525654')
    m.add_hull_prism(brow, crown, wall, roof)
    for i, a in enumerate(band):
        n = (i + 1) % len(band)
        b, c, e = band[n], brow[n], brow[i]
        side = i in (2, 6)
        count = panes if side else 3 if i == 0 else 2 if i == 4 else 1
        for window in range(count):
            left, right = (window + 0.07) / count, (window + 0.93) / count
            p, q = (_lerp(a, b, u) for u in (left, right))
            s, r = (_lerp(e, c, u) for u in (left, right))
            exterior = ((a[0] + b[0]) / 2, (a[1] + b[1] - front - aft) / 2, 0.0)
            dx, dy = exterior[:2]
            scale = 0.012 / max(abs(dx), abs(dy), 0.01)
            corners = (_lerp(p, s, 0.10), _lerp(q, r, 0.10), _lerp(q, r, 0.93), _lerp(p, s, 0.93))
            m.face(
                [(x + dx * scale, y + dy * scale, z) for x, y, z in corners],
                '777774' if side else '7299A1' if i in (0, 1, 7) else '416675',
                exterior,
            )
        m.add_tube(a, b, 0.020, 'B6B4AF', 5)
    d.crowned_roof(
        0.0, (front + rake + aft - 0.12) * 0.5, top, beam * 0.94, aft - front - rake + 0.08, 0.11, roof, corner
    )
    return top + 0.11


def _locker(m, x, y, z, width, length, height, color, lid):
    m.add_box(x, y, z, width, length, height, color)
    m.add_box(x, y, z + height, width + 0.028, length + 0.027, 0.045, lid)
    m.add_box(x, y - length * 0.5 - 0.018, z + height * 0.70, min(0.15, width * 0.65), 0.037, 0.045, 'C0CCC1')


def _nonskid(m, y, width, length, z=0.89, color='767674'):
    m.add_box(0.0, y, z, width, length, 0.050, color)
    for mark in range(5):
        m.add_box(0.0, y + length * (mark - 2) * 0.18, z + 0.05, width * 0.92, 0.038, 0.010, 'AEC0AB')


def _drum(m, x, y, z, radius, length, color='B38859'):
    for side in (-1, 1):
        end = x + side * length * 0.53
        m.add_box(end, y, z - radius - 0.09, 0.105, radius * 1.89, radius + 0.09, '656563')
        m.add_tube((end - 0.03, y, z), (end + 0.03, y, z), radius * 1.19, '898986', 10)
    for mark in range(9):
        a = x + length * (mark / 9 - 0.5)
        m.add_tube((a, y, z), (a + length / 9, y, z), radius * (0.94 if mark % 2 else 1.0), color, 9)


def _gantry(m, y, half, bottom, top, color, beam):
    cross = (y + 0.27, top)
    for side in (-1, 1):
        shoulder = (side * half * 0.74, *cross)
        m.add_tube((side * half, y - 0.47, bottom), shoulder, 0.062, color, 7)
        m.add_tube((side * half, y + 0.51, bottom), shoulder, 0.040, '778A82', 6)
        m.add_box(side * half, y - 0.47, bottom - 0.04, 0.20, 0.27, 0.11, '5B7374')
    m.add_tube((-half * 0.74, *cross), (half * 0.74, *cross), 0.073, beam, 7)
    m.add_tube((0.0, *cross), (0.0, cross[0], top - 0.41), 0.018, '4A5E61', 5)


def _jib(m, foot, knee, point, color):
    x, y, z = foot
    m.add_tube(foot, (x, y, z + 0.23), 0.162, '5D6A65', 9)
    m.add_tube((x, y, z + 0.19), knee, 0.083, color, 7)
    m.add_tube(knee, point, 0.077, color, 7)
    m.add_tube(_lerp(foot, knee, 0.54), _lerp(knee, point, 0.60), 0.039, '899A90', 6)
    x, y, z = point
    m.add_tube(point, (x, y, z - 0.58), 0.016, '42595D', 5)
    m.add_tube((x, y, z - 0.58), (x - 0.087, y, z - 0.62), 0.040, 'C5A466', 7)


def _radar(m, y, z, *, span=0.60, rise=0.41):
    m.add_box(0.0, y, z, 0.28, 0.21, 0.08, 'ADBDB5')
    m.add_tube((0.0, y, z + 0.077), (0.0, y, z + rise), 0.064, 'C7D3C7', 7)
    m.add_box(0.0, y, z + rise, span, 0.135, 0.071, 'D4DED1')


def _solar_canopy(m, roof, span, length, y):
    for side in (-1, 1):
        x = side * span * 0.265
        m.add_box(x, y, roof - 0.031, span * 0.475, length, 0.062, '575755')
        for rib in (-0.34, -0.11, 0.12, 0.35):
            m.add_box(x, y + rib * length, roof + 0.032, span * 0.467, 0.022, 0.008, '5F98A4')
        m.add_box(x, y, roof + 0.033, 0.018, length * 0.95, 0.009, '729CA1')


def _service_fit(d, roof):
    m = d.m
    _nonskid(m, 2.50, 1.58, 2.32)
    _locker(m, -0.76, 0.61, 0.90, 0.63, 0.69, 0.50, '527675', 'D5B278')
    _locker(m, 0.79, 1.02, 0.87, 0.49, 0.92, 0.35, 'A89160', 'CDBB8D')
    m.add_tube((-0.60, -0.81, roof - 0.04), (-0.60, -0.81, roof + 0.27), 0.091, 'DEE7D9', 9)
    for y in (1.43, 2.26, 3.04):
        m.add_box(0.0, y, 0.951, 1.14, 0.043, 0.020, 'D8B877')


def _electric_fit(d, roof):
    m, kind = d.m, d.item_type
    if kind == 'electric':
        _solar_canopy(m, roof, 2.13, 3.54, 0.02)
        for y in (2.68, 3.31):
            m.add_box(0.0, y, 0.88, 1.09, 0.39, 0.18, '67968D')
    elif kind == 'electric_cat_9':
        _solar_canopy(m, roof, 2.44, 2.06, -0.53)
        m.add_box(0.0, 1.98, 0.93, 2.37, 1.04, 0.086, 'A0A09D')
        for x in (-1.25, 1.25):
            _locker(m, x, 3.13, 0.86, 0.54, 0.69, 0.21, '658678', '9DBDAB')
    else:
        for x in (-0.76, 0.76):
            m.add_tube((x, 3.41, 0.84), (x, 3.35, 1.65), 0.034, '90B3A3', 6)
        d.crowned_roof(0.0, 2.83, 1.65, 1.82, 1.52, 0.069, 'BAB8B3')
        for y in (2.48, 3.12):
            m.add_box(0.0, y, 0.90, 1.44, 0.32, 0.13, '7EA997')
    _locker(m, 0.76, 3.77, 0.84, 0.35, 0.33, 0.31, '89AC8F', 'B7CFA1')
    m.add_tube((0.938, 3.77, 1.07), (0.97, 3.77, 1.07), 0.078, '517C70', 8)


def _uncrewed_patrol(d):
    m = d.m
    base = ((-0.69, -2.62, 0.90), (0.69, -2.62, 0.90), (1.05, 1.79, 0.86), (-1.05, 1.79, 0.86))
    shoulder = ((-0.34, -1.89, 1.28), (0.34, -1.89, 1.28), (0.68, 1.33, 1.44), (-0.68, 1.33, 1.44))
    m.add_hull_prism(base, shoulder, '7D7D7A', 'CBC9C4')
    for x in (-0.37, 0.37):
        m.add_box(x, -1.70, 1.35, 0.40, 0.65, 0.16, '405D69')
        m.add_tube((x, -1.97, 1.43), (x, -2.09, 1.43), 0.086, '203D4F', 9)
    for y in (0.16, 0.64, 1.10):
        m.add_box(0.0, y, 1.39, 1.13, 0.21, 0.12, 'A5A39E')
    _radar(m, -0.51, 1.50, span=0.85, rise=0.65)
    m.add_tube((0.44, 1.43, 1.42), (0.48, 1.53, 2.34), 0.032, 'A9BAB6', 6)
    m.add_tube((-0.47, 1.30, 1.40), (-0.53, 1.37, 2.29), 0.032, 'A9BAB6', 6)
    _nonskid(m, 2.84, 1.29, 1.75, 0.841)


def _pilot_fit(d, roof):
    m = d.m
    _nonskid(m, 2.49, 1.42, 2.04)
    for s in (-1, 1):
        width, _ = d.hull_waterline(d.item_type, 1.60)
        x = s * (width - 0.12)
        for y in (1.37, 2.02):
            m.add_tube((x, y, 0.39), (x, y, 1.19), 0.038, 'DCA45E', 7)
        for z in (0.52, 0.75, 0.98):
            m.add_tube((x, 1.38, z), (x, 2.02, z), 0.025, 'A7BCB7', 6)
        for y in (-2.58, -0.38, 2.14, 3.44):
            radius, _ = d.hull_waterline(d.item_type, y)
            px = s * radius * 0.91
            m.add_tube((px, y, 0.83), (px, y + 0.11, 0.41), 0.092, '2D4144', 7)
    _radar(m, -1.17, roof, span=0.76, rise=0.38)
    m.add_box(0.0, -0.81, roof + 0.035, 0.29, 0.48, 0.15, 'D7A55B')


def _steel_fit(d, roof):  # noqa: ARG001 - every fit-out builder takes the same arguments
    m = d.m
    _nonskid(m, 1.87, 2.06, 3.41, 0.91)
    for x in (-0.82, 0.82):
        m.add_box(x, 2.06, 0.964, 0.067, 2.62, 0.055, 'C3A367')
    _locker(m, -0.85, 0.13, 0.90, 0.61, 0.68, 0.39, '797977', 'A5AB93')
    _jib(m, (1.13, 0.37, 0.93), (1.13, 0.35, 1.93), (0.43, 2.91, 2.34), 'C5A365')
    m.add_box(0.0, 3.85, 0.91, 1.61, 0.22, 0.11, 'D3AE61')


def _rescue_fit(d, roof):
    m = d.m
    _nonskid(m, 2.67, 1.45, 2.44, 0.868)
    for x in (-0.90, 0.90):
        _locker(m, x, 1.48, 0.87, 0.39, 0.65, 0.43, 'A86A41', 'D9AE69')
        m.add_tube((x * 0.65, 2.33, 0.96), (x * 0.59, 3.75, 1.03), 0.039, 'CCCABA', 7)
    m.add_box(0.0, 2.81, 0.95, 0.57, 1.13, 0.096, 'C8A069')
    m.add_tube((0.0, -1.68, roof), (0.0, -2.02, roof + 0.046), 0.124, 'EAC477', 10)
    m.add_box(0.0, -0.76, roof + 0.021, 0.86, 0.19, 0.082, '4C91AD')


def _tug_fit(d, roof):
    m, harbor = d.m, d.item_type == 'harbor_tug'
    y = 0.17 if harbor else 0.81
    for s in (-1, 1):
        x = s * (0.68 if harbor else 0.79)
        z = roof + 0.37 if harbor else roof + 0.18
        m.add_tube((x, y, 0.94), (x, y, z - 0.13), 0.139, '565D57', 10, 0.10)
        m.add_tube((x, y, z - 0.13), (x, y + 0.08, z), 0.098, 'AD996E', 9)
        for pos in (-3.50, -2.14, -0.47, 1.21, 2.61, 3.49):
            width, _ = d.hull_waterline(d.item_type, pos)
            px = s * (width - 0.101)
            m.add_tube((px, pos, 0.88), (px, pos + 0.08, 0.45), 0.096, '353839', 8)
    if harbor:
        m.add_box(0.0, -1.04, 0.89, 2.24, 2.91, 0.54, 'ADABA6')
        m.add_box(0.0, 0.70, 0.895, 1.25, 0.79, 0.43, 'BCA77B')
    _nonskid(m, 2.28, 1.60, 2.72, 0.906)
    _drum(m, 0.0, 2.23, 1.23, 0.187, 1.03)
    m.add_tube((0.0, 2.26, 1.23), (0.0, 2.95, 1.38), 0.044, 'C3A269', 7)
    y = -4.52
    width, _ = d.hull_waterline(d.item_type, y)
    m.add_tube((-width * 0.91, y, 0.68), (width * 0.91, y, 0.68), 0.16, '293E41', 9)


def _freighter_fit(d, roof):
    m = d.m
    m.add_box(0.0, 2.32, 0.89, 2.08, 2.78, 0.53, 'B3B1AC')
    for x in (-0.75, 0.75):
        m.add_box(x, 3.04, roof - 0.21, 0.25, 0.40, 0.42, '687775')
    _nonskid(m, -1.15, 1.99, 4.04, 0.89)
    for y, color in ((-2.58, '9B7759'), (-1.14, '999997'), (0.29, 'A0A09E')):
        m.add_box(0.0, y, 0.948, 1.76, 1.21, 0.21, '666664')
        m.add_box(0.0, y, 1.157, 1.67, 1.13, 0.13, color)
        for x in (-0.62, -0.22, 0.22, 0.62):
            m.add_box(x, y, 1.288, 0.033, 1.09, 0.019, 'C3B092')
    _drum(m, 0.0, -3.49, 1.03, 0.105, 0.76, 'B09D68')
    _radar(m, 2.25, roof, span=0.68, rise=0.42)


def _crew_transfer_fit(d, roof):
    m = d.m
    # Carry the forward landing deck between the demi-hulls. The main crossdeck
    # begins farther aft, so the part over the tunnel needs its own box beam.
    m.add_box(0.0, -3.29, 0.695, 2.10, 1.10, 0.185, '879591')
    _nonskid(m, -2.68, 2.11, 2.31, 0.88)
    m.add_box(0.0, 0.80, 0.849, 2.67, 3.74, 0.36, 'AC9D79')
    for x in (-1.28, 1.28):
        m.add_tube((x, -4.41, 0.73), (x, -3.72, 0.78), 0.145, '2A4346', 9)
        m.add_tube((x, -3.70, 0.90), (x, -2.06, 1.29), 0.043, 'C4AC71', 7)
        _locker(m, x * 0.78, 3.31, 0.87, 0.56, 0.67, 0.26, '928665', 'CFB376')
    _radar(m, 0.06, roof, span=0.77, rise=0.38)


def _buoy_tender_fit(d, roof):
    m = d.m
    _nonskid(m, 2.10, 2.23, 3.73, 0.90)
    _jib(m, (1.06, 0.21, 0.95), (1.05, 0.23, 2.20), (0.29, 2.16, 2.50), 'D0A259')
    for x, y, color in ((-0.48, 1.86, 'C88649'), (-0.29, 3.24, '9E9E9C')):
        m.add_box(x, y, 0.95, 0.91, 0.98, 0.15, '6A6A67')
        m.add_tube((x, y, 1.10), (x, y, 1.48), 0.37, color, 12, 0.44)
        m.add_tube((x, y, 1.48), (x, y, 1.64), 0.44, color, 12, 0.20)
        for s in (-1, 1):
            m.add_tube((x + s * 0.21, y, 1.59), (x, y, 1.98), 0.038, 'B9A170', 6)
        m.add_tube((x, y, 1.93), (x, y, 2.03), 0.074, '95B3AC', 8)
    _radar(m, -1.77, roof, span=0.56, rise=0.35)


def _research_fit(d, roof):
    m, large = d.m, d.item_type == 'research_vessel_48'
    if large:
        d.add_vessel_cabin(-0.76, 4.53, 1.62, 0.86, 0.59, 'D5D3CE', 'DBD8CC')
        for x in (-0.53, 0.53):
            _locker(m, x, 0.49, 1.45, 0.37, 0.80, 0.35, '6E989B', 'BCD4CA')
        _nonskid(m, 2.73, 1.45, 2.48, 0.89)
        _gantry(m, 3.61, 0.65, 0.91, 2.20, 'BE7661', 'D2A778')
    else:
        d.add_vessel_cabin(0.56, 2.02, 1.91, 0.87, 0.73, 'C6C4BF', 'DFDDD8')
        _nonskid(m, 2.92, 1.66, 1.97, 0.86)
        _gantry(m, 3.46, 0.79, 0.90, 2.21, '88B3A5', 'D1A65F')
    _drum(m, 0.0, 2.34 if large else 2.10, 1.11, 0.16, 0.72, 'B59067')
    x, y = (-0.43, 1.81) if large else (-0.56, 2.48)
    _locker(m, x, y, 0.94, 0.40, 0.43, 0.19, '708F87', 'B1BC9F')
    for i in range(6):
        angle = tau * i / 6
        a, b = 0.14 * cos(angle), 0.14 * sin(angle)
        m.add_tube((x + a, y + b, 0.97), (x + a, y + b, 1.34), 0.017, 'B7C6BA', 5)
    _radar(m, -1.53, roof, span=0.58, rise=0.33)


def _dive_fit(d, roof):
    m, large = d.m, d.item_type == 'dive_boat_15'
    reach = 1.18 if large else 1.31
    if not large:
        m.add_box(0.39, -1.73, 0.86, 0.63, 0.59, 0.65, 'C6D9C8')
        m.add_box(0.39, -1.88, 1.51, 0.64, 0.082, 0.34, '5F8995')
        for x in (-reach, reach):
            for y in (-2.15, 1.81):
                deck = 0.72 + d.hull_waterline(d.item_type, y)[1]
                m.add_box(x, y, deck - 0.012, 0.15, 0.16, 0.043, '7A9892')
                m.add_tube((x, y, deck + 0.022), (x * 0.92, y * 0.90, 2.98), 0.045, 'A5B9B1', 6)
        d.crowned_roof(0.0, -0.12, 2.98, 2.64, 4.24, 0.127, 'AF603E')
    else:
        m.add_box(0.0, -1.62, roof - 0.04, 1.31, 0.57, 0.10, '708D94')
    for side in (-1, 1):
        x = side * reach
        m.add_box(x, 1.49, 0.89, 0.26, 2.59, 0.102, '787876')
        m.add_box(x * 0.72, 1.49, 0.91, 0.37, 2.21, 0.18, 'ACAAA5')
        for y in (0.63, 1.19, 1.75, 2.31):
            m.add_tube((x, y, 0.98), (x, y, 1.44 if large else 1.56), 0.097, 'C4D2BC', 8, 0.075)
            m.add_tube((x, y, 1.16), (x, y, 1.22), 0.104, 'B88B5C', 8)
    m.add_box(0.0, 4.18, 0.74, 2.17, 1.20, 0.12, 'A9A79C')
    m.add_box(0.0, 4.77, 0.863, 1.84, 0.12, 0.026, 'D3AA62')


def _coastal_patrol_fit(d, roof):
    m = d.m
    _nonskid(m, 2.48, 1.48, 2.60, 0.851)
    _locker(m, -0.66, 1.63, 0.90, 0.36, 0.78, 0.28, '759C96', 'B6C7AB')
    _locker(m, 0.74, 2.03, 0.90, 0.42, 0.49, 0.42, '5E8185', 'CEB17B')
    _radar(m, -1.11, roof, span=0.86, rise=0.35)
    m.add_tube((0.48, -1.41, roof), (0.54, -1.67, roof + 0.20), 0.11, 'A9C0BA', 9)
    m.add_tube((0.54, -1.67, roof + 0.20), (0.53, -1.78, roof + 0.16), 0.081, 'D2C6A0', 9)


def _fireboat_fit(d, roof):
    m = d.m
    _nonskid(m, 2.31, 1.78, 2.33)
    for x, y, z, direction in ((0.0, -3.57, 0.96, -1), (0.26, -1.00, roof, -1), (-0.56, 2.12, 0.96, 1)):
        m.add_tube((x, y, z), (x, y, z + 0.19), 0.141, '876B59', 9)
        m.add_tube((x, y, z + 0.17), (x, y, z + 0.39), 0.104, 'A64F44', 9)
        m.add_tube((x, y, z + 0.36), (x, y + direction * 0.31, z + 0.46), 0.072, 'BF6452', 8)
        m.add_tube((x, y + direction * 0.30, z + 0.46), (x, y + direction * 0.41, z + 0.50), 0.062, 'CBB777', 8)
    _drum(m, 0.24, 2.76, 1.23, 0.205, 0.78, 'A78C65')
    for x in (-0.64, 0.64):
        m.add_box(x, -1.50, roof, 0.32, 0.16, 0.09, '7EA5AD')
        _locker(m, x, 3.47, 0.90, 0.42, 0.50, 0.30, 'AC6E5B', 'D09D7B')


def _ambulance_fit(d, roof):
    m = d.m
    m.add_box(0.0, 3.29, 0.87, 1.60, 1.43, 0.075, '939391')
    m.add_box(0.0, 3.22, 0.945, 0.57, 0.93, 0.091, 'D4C6AA')
    for x in (-0.38, 0.38):
        m.add_tube((x, 2.71, 1.0), (x, 3.73, 1.045), 0.039, 'BDD2CA', 6)
    for y in (-2.10, 1.69):
        m.add_box(0.0, y, roof - 0.032, 0.86, 0.19, 0.099, '5298AF')
    m.add_box(0.0, -0.02, roof + 0.003, 0.97, 0.185, 0.021, 'BE6251')
    for y in (-0.27, 0.23):
        m.add_box(0.0, y, roof + 0.003, 0.19, 0.321, 0.021, 'BE6251')


DECK_FITTINGS = {
    'service': _service_fit,
    'fishing': craft_fishing.trawler_deck,
    'pilot': _pilot_fit,
    'electric': _electric_fit,
    'electric_taxi': _electric_fit,
    'electric_cat_9': _electric_fit,
    'steel_workboat': _steel_fit,
    'rescue_launch': _rescue_fit,
    'harbor_tug': _tug_fit,
    'coastal_freighter': _freighter_fit,
    'pilot_boat_14': _pilot_fit,
    'crew_cat_18': _crew_transfer_fit,
    'buoy_tender_24': _buoy_tender_fit,
    'research_vessel_48': _research_fit,
    'dive_boat_7': _dive_fit,
    'dive_boat_15': _dive_fit,
    'coastal_patrol_13': _coastal_patrol_fit,
    'dock_tug_17': _tug_fit,
    'fireboat_21': _fireboat_fit,
    'sea_ambulance_12': _ambulance_fit,
    'campus_research_17': _research_fit,
}


def build_workboat_superstructure(design):
    kind = design.item_type
    if kind == 'patrol':
        _uncrewed_patrol(design)
        return True
    if kind not in DECK_FITTINGS:
        return False
    cabin = WHEELHOUSES.get(kind)
    roof = _wheelhouse(design, *cabin) if cabin else None
    DECK_FITTINGS[kind](design, roof)
    return True


def build_workboat_fittings(design):
    kind, m = design.item_type, design.m
    if kind == 'fishing':
        craft_fishing.trawler_outfit(design)
        return True
    if kind in ('dive_boat_7', 'dive_boat_15'):
        design._dive_boat_fittings()
        return True
    if kind not in DECK_FITTINGS and kind != 'patrol':
        return False
    twin = design.TWIN_HULL_TYPES.get(kind)
    rail_height = 0.29 if kind in ('patrol', 'research_vessel_48') else 0.39
    boarding_gate = kind in ('pilot', 'pilot_boat_14', 'electric_taxi', 'rescue_launch', 'sea_ambulance_12')
    for side in (-1, 1):
        posts = []
        for y, fraction, sheer in design.hull_station_table(kind)[1:]:
            x = side * (twin[0] + fraction * twin[1] * 0.87 if twin else design.half_beam * fraction * 0.92)
            base = 0.72 + sheer
            posts.append((x, y, base + rail_height))
            m.add_tube((x, y, base - 0.024), posts[-1], 0.027, 'BFCFC5', 6)
        for a, b in zip(posts, posts[1:]):
            if not (boarding_gate and a[1] < 2.7 < b[1]):
                m.add_tube(a, b, 0.032, 'DEDCD7', 6)
        design._rail_sidelight(posts)
    for y in (-3.34, 3.91):
        for x in (-0.47, 0.47):
            m.add_tube((x, y, 0.84), (x, y, 0.97), 0.065, '688184', 7)
            m.add_tube((x - 0.077, y, 0.957), (x + 0.077, y, 0.957), 0.034, 'A7B3A5', 6)
    return True
