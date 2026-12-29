"""Inflatable collars and open hardtop cruisers for the small-boat fleet."""

from math import cos, hypot, sin, tau

from yard_sim.scene.light_craft_parts import console, deck_height, hull_edge, seat, tube_run

# Tube centerline (x, y), height above sheer, and local radius from stem to cone.
_RIB_STATIONS = (
    (0.0, -4.65, 0.12, 0.29),
    (0.34, -4.48, 0.12, 0.31),
    (0.70, -4.17, 0.11, 0.33),
    (0.99, -3.76, 0.10, 0.35),
    (1.22, -3.24, 0.10, 0.36),
    (1.40, -2.50, 0.09, 0.37),
    (1.48, -1.72, 0.09, 0.38),
    (1.49, -0.74, 0.09, 0.38),
    (1.49, 0.65, 0.09, 0.38),
    (1.48, 1.94, 0.09, 0.38),
    (1.44, 3.04, 0.09, 0.37),
    (1.39, 3.89, 0.09, 0.35),
    (1.36, 4.24, 0.10, 0.32),
    (1.34, 4.83, 0.12, 0.08),
)


def _rib_collar(boat):
    """Sweep one watertight inflatable tube around the bow, ending in two cones."""
    path = [(-x, y, rise, r) for x, y, rise, r in reversed(_RIB_STATIONS[1:])] + list(_RIB_STATIONS)
    rings = []
    sectors = 16
    for i, (x, y, rise, radius) in enumerate(path):
        prev, following = path[max(0, i - 1)], path[min(len(path) - 1, i + 1)]
        dx, dy = following[0] - prev[0], following[1] - prev[1]
        span = hypot(dx, dy)
        nx, ny = dy / span, -dx / span
        center_z = deck_height(boat, y) + rise
        ring = []
        for j in range(sectors):
            theta = tau * j / sectors
            ring.append(
                (x + radius * cos(theta) * nx, y + radius * cos(theta) * ny, center_z + 0.94 * radius * sin(theta))
            )
        rings.append(ring)
    m = boat.m
    for i, (a, b) in enumerate(zip(rings, rings[1:])):
        center_x = (path[i][0] + path[i + 1][0]) * 0.5
        center_y = (path[i][1] + path[i + 1][1]) * 0.5
        center_z = (
            deck_height(boat, path[i][1]) + path[i][2] + deck_height(boat, path[i + 1][1]) + path[i + 1][2]
        ) * 0.5
        for j in range(sectors):
            k = (j + 1) % sectors
            panel = (a[j], b[j], b[k], a[k])
            outward = tuple(
                sum(p[axis] for p in panel) * 0.25 - center
                for axis, center in enumerate((center_x, center_y, center_z))
            )
            tint = '393C3D' if j in (0, 15) else '626561'
            m.face(panel, tint, outward)
    for end in (rings[0], rings[-1]):
        m.face(end, '384A49', (0, 1, 0))


def _collar_section(y):
    """Interpolate the center, sheer offset and radius at a grab line fitting."""
    for a, b in zip(_RIB_STATIONS, _RIB_STATIONS[1:]):
        if a[1] <= y <= b[1]:
            fraction = (y - a[1]) / (b[1] - a[1])
            return tuple(a[k] + fraction * (b[k] - a[k]) for k in (0, 2, 3))
    raise ValueError(f'No inflatable tube at station {y}')


def rigid_inflatable(boat):
    m = boat.m
    _rib_collar(boat)
    boat.crowned_roof(0.0, -2.95, deck_height(boat, -2.95) - 0.08, 1.43, 1.26, 0.19, '959592', 0.24)
    console(boat, 0.0, -0.77, 0.98, 1.13, 'DDE0CB', 0.91)
    for y in (0.60, 1.86):
        seat(boat, 0.0, y, 0.70, 0.94, 'A78864')
        z = deck_height(boat, y)
        m.add_box(0.0, y + 0.30, z + 0.29, 0.51, 0.18, 0.42, '596E6A')
        boat.crowned_roof(0.0, y + 0.30, z + 0.69, 0.55, 0.24, 0.079, 'AF9471', 0.08)
    for side in (-1, 1):
        for start, end in ((-2.45, -1.24), (-1.06, 0.22), (0.40, 1.68), (1.85, 3.10)):
            # Grab lines follow the exposed quarter of the collar even at mid-bight.
            line = []
            for t, theta in ((0.0, 1.02), (0.25, 0.79), (0.50, 0.70), (0.75, 0.79), (1.0, 1.02)):
                y = start + (end - start) * t
                x, rise, radius = _collar_section(y)
                x = side * (x + (radius + 0.038) * cos(theta))
                z = deck_height(boat, y) + rise + (0.94 * radius + 0.038) * sin(theta)
                if t in (0.0, 1.0):
                    m.add_box(x, y, z - 0.067, 0.12, 0.13, 0.083, '475955')
                line.append((x, y, z))
            tube_run(m, line, 0.038, 'DBA668', 7)
        # A low transom arch carries the all-round light clear of the outboard well.
        pad = deck_height(boat, 3.30)
        m.add_box(side * 0.88, 3.30, pad - 0.027, 0.19, 0.39, 0.082, '647A76')
        m.add_tube((side * 0.88, 3.27, pad + 0.03), (side * 0.76, 3.55, 2.50), 0.054, '879C97', 8)
        m.add_tube((side * 0.88, 3.92, deck_height(boat, 3.92) - 0.023), (side * 0.77, 3.53, 2.30), 0.040, '879C97', 7)
    m.add_tube((-0.76, 3.55, 2.50), (0.76, 3.55, 2.50), 0.054, '879C97', 8)
    m.add_tube((0.0, 3.55, 2.51), (0.0, 3.55, 2.72), 0.068, '496362', 8)


def _cruiser_windscreen(boat):
    """A wraparound windscreen on a continuous molded sill below the hardtop."""
    m = boat.m
    path = (
        (-1.11, 0.49),
        (-1.16, -0.57),
        (-1.04, -1.05),
        (-0.74, -1.38),
        (0.0, -1.52),
        (0.74, -1.38),
        (1.04, -1.05),
        (1.16, -0.57),
        (1.11, 0.49),
    )
    lower, upper = [], []
    for x, y in path:
        h = 1.05 if y < -0.50 else 0.85
        lower.append((x, y, deck_height(boat, y) + 0.36))
        upper.append((x * 0.92, y + 0.29, deck_height(boat, y) + h))
    for i, (a, b) in enumerate(zip(lower, lower[1:])):
        c, d = upper[i + 1], upper[i]
        facing = ((a[0] + b[0]) * 0.5, min(0.0, (a[1] + b[1]) * 0.5), 0.20)
        foot_a = (a[0], a[1], deck_height(boat, a[1]) - 0.022)
        foot_b = (b[0], b[1], deck_height(boat, b[1]) - 0.022)
        sill = (foot_a, foot_b, b, a)
        pane = (a, b, c, d)
        for corners, color, inside in ((sill, 'EAE3CD', 'D5CDB8'), (pane, '555D5C', '717775')):
            m.face(corners, color, facing)
            m.face(corners, inside, tuple(-v for v in facing))
    for i in (0, 2, 4, 6, 8):
        m.add_tube(lower[i], upper[i], 0.031, 'B6CBC5', 7)
    tube_run(m, upper, 0.037, 'CED9C9', 7)
    tube_run(m, lower, 0.029, '607A7A', 7)


def day_cruiser(boat):
    m = boat.m
    _cruiser_windscreen(boat)
    seat(boat, -0.52, 0.34, 0.70, 0.58, 'D8C8A8')
    seat(boat, 0.52, 0.34, 0.70, 0.58, 'D8C8A8')
    for x in (-0.52, 0.52):
        z = deck_height(boat, 0.34)
        m.add_box(x, 0.58, z + 0.28, 0.62, 0.13, 0.38, 'BCAC8D')
        boat.crowned_roof(x, 0.58, z + 0.64, 0.66, 0.20, 0.08, 'E5D6B6', 0.08)
    dash_z = deck_height(boat, -0.69)
    m.add_box(-0.50, -0.69, dash_z - 0.02, 0.71, 0.52, 0.57, 'AFA88D')
    m.add_box(-0.50, -0.69, dash_z + 0.54, 0.73, 0.53, 0.06, '485F60')
    m.add_tube((-0.50, -0.45, dash_z + 0.44), (-0.50, -0.31, dash_z + 0.48), 0.12, '465A5F', 9, 0.11)
    seat(boat, 0.0, 2.74, 2.24, 1.10, 'DFCEAF')
    m.add_box(0.0, 3.18, deck_height(boat, 2.74) + 0.30, 2.09, 0.20, 0.30, 'AF967A')
    boat.crowned_roof(0.0, 3.18, deck_height(boat, 2.74) + 0.59, 2.17, 0.23, 0.09, 'E8DBBC', 0.10)
    boat.crowned_roof(0.0, -2.75, deck_height(boat, -2.75) - 0.07, 1.42, 1.54, 0.18, 'C7B590', 0.29)
    for s in (-1, 1):
        boat.crowned_roof(s * 0.34, -2.70, deck_height(boat, -2.75) + 0.10, 0.64, 1.29, 0.109, 'E6D7B3', 0.17)
        for y, top_y in ((-1.06, -0.81), (1.43, 1.12)):
            m.add_tube((s * 1.04, y, deck_height(boat, y) - 0.025), (s * 0.93, top_y, 3.065), 0.060, '989896', 8)
        row = [hull_edge(boat, s, y, 0.81, 0.40) for y in (-4.12, -3.66, -3.16, -2.47)]
        tube_run(m, row, 0.034, 'C0D1C9', 7)
        for top in (row[0], row[2], row[3]):
            m.add_tube((top[0], top[1], deck_height(boat, top[1]) - 0.025), top, 0.029, 'ABBDB8', 7)
    boat.crowned_roof(0.0, 0.20, 3.045, 2.17, 3.07, 0.145, 'EAE8E3', 0.31)
    boat.crowned_roof(0.0, 0.21, 3.184, 0.91, 0.86, 0.036, '747471', 0.15)
