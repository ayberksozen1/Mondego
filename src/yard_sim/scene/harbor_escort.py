"""Eighteen-metre stern-towing harbor tug, modeled directly in scene metres."""

LENGTH = 18.0
BEAM = 6.20
BOW_REACH = STERN_REACH = LENGTH / 2.0
STERN_LEAD = (0.0, 8.42, 2.30)


def _hull(m):
    # The tug has full shoulders for pushing and a long, low afterdeck.
    # Each station carries the same keel, chine, topside and rubber strakes.
    stations = (
        (-8.72, 0.35, 2.25),
        (-8.40, 1.15, 2.24),
        (-7.76, 1.92, 2.17),
        (-6.70, 2.49, 2.03),
        (-5.35, 2.74, 1.88),
        (-3.10, 2.88, 1.73),
        (-0.36, 2.91, 1.66),
        (2.47, 2.89, 1.60),
        (5.13, 2.77, 1.58),
        (7.10, 2.58, 1.55),
        (8.22, 2.21, 1.52),
        (8.77, 1.66, 1.51),
    )
    sides = []
    for side in (-1, 1):
        rings = []
        for y, w, deck in stations:
            rings.append(
                [
                    (side * x, y, z)
                    for x, z in (
                        (0.0, -1.42),
                        (0.63 * w, -1.15),
                        (0.93 * w, -0.52),
                        (0.97 * w, 0.08),
                        (w, deck - 0.47),
                        (min(BEAM / 2.0, w + 0.24), deck - 0.39),
                        (min(BEAM / 2.0, w + 0.24), deck - 0.09),
                        (0.99 * w, deck),
                    )
                ]
            )
        for i, paint in enumerate(('5A4D49', '824F40', '713D38', 'B85843', '384549', '293F44', '58605B')):
            m.add_strake(((row[i], row[i + 1]) for row in rings), paint, (side, 0.0, -0.1))
        sides.append(rings)
    for i in range(len(stations) - 1):
        m.face((sides[0][i][-1], sides[1][i][-1], sides[1][i + 1][-1], sides[0][i + 1][-1]), '819B90', (0, 0, 1))
    for i, normal in ((0, -1), (-1, 1)):
        m.face(sides[0][i][::-1] + sides[1][i][1:], 'A65846', (0, normal, 0))

    # Rubber pushing block around the forefoot. The broad stern block lies
    # below the towing roller so the lead has a clear opening to the tow.
    for y, tip, half, z, height in ((-8.32, -BOW_REACH, 0.91, 1.20, 0.95), (8.46, STERN_REACH, 1.62, 0.76, 0.64)):
        contour = (
            (-half, y),
            (-half * 0.72, tip + 0.08 * (y - tip)),
            (-half * 0.48, tip),
            (half * 0.48, tip),
            (half * 0.72, tip + 0.08 * (y - tip)),
            (half, y),
        )
        m.add_hull_prism(
            [(x, cy, z) for x, cy in contour], [(x, cy, z + height) for x, cy in contour], '31464B', '41545A'
        )
    # Segmented vertical fore fenders take the load when pushing a hull.
    for side in (-1, 1):
        for y, x, z in (
            (-8.38, 1.02, 1.54),
            (-8.02, 1.53, 1.52),
            (-7.64, 1.89, 1.50),
            (-7.15, 2.14, 1.43),
            (-6.64, 2.38, 1.36),
            (-6.10, 2.49, 1.28),
        ):
            m.add_tube((side * x, y, z - 0.43), (side * (x + 0.035), y + 0.061, z + 0.45), 0.174, '293D45', 8)


def _outline(front, aft, half, z, cut):
    return [
        (-half + cut, front, z),
        (half - cut, front, z),
        (half, front + cut, z),
        (half, aft - cut, z),
        (half - cut, aft, z),
        (-half + cut, aft, z),
        (-half, aft - cut, z),
        (-half, front + cut, z),
    ]


def _bridge(m):
    # Lower deckhouse carries the pilothouse and both wing walkways.
    foot = _outline(-5.32, 1.65, 1.77, 1.63, 0.43)
    coaming = _outline(-5.29, 1.62, 1.74, 1.98, 0.43)
    landing = _outline(-5.13, 1.46, 1.69, 3.54, 0.43)
    m.add_hull_prism(foot, coaming, '365764')
    m.add_hull_prism(coaming, landing, 'DEDCC9')
    wing = _outline(-5.36, 1.67, 2.20, 3.53, 0.61)
    m.add_hull_prism(wing, [(x, y, 3.71) for x, y, z in wing], '5F7776', 'BCA986')
    for s in (-1, 1):
        for y in (-4.35, -3.63, -2.91, -2.19):
            m.add_box(s * 1.753, y, 2.50, 0.053, 0.49, 0.48, '355561')
        m.add_box(s * 1.735, 0.37, 1.91, 0.068, 0.69, 1.48, 'A2B1A5')
        m.add_box(s * 1.773, 0.37, 2.74, 0.043, 0.47, 0.46, '426374')
        for y in (-3.81, -2.63, -1.45, -0.27, 0.91):
            m.add_tube((s * 2.00, y, 3.69), (s * 2.00, y, 4.35), 0.032, 'A0B4A7', 6)
        for z in (4.02, 4.35):
            m.add_tube((s * 2.00, -3.83, z), (s * 2.00, 0.92, z), 0.035, 'D4D8C1', 6)
    lower = _outline(-5.12, 0.54, 1.63, 3.71, 0.56)
    sill = _outline(-5.12, 0.53, 1.63, 4.15, 0.56)
    header = _outline(-5.40, 0.75, 1.92, 5.86, 0.64)
    cap = _outline(-5.47, 0.84, 2.01, 6.03, 0.67)
    m.add_hull_prism(lower, sill, 'EAE5CE')
    m.add_hull_prism(sill, header, '385E6F', '4F7581')
    m.add_hull_prism(header, cap, 'E5DCC0', '456A70')
    m.add_crowned_roof(0.0, -2.32, 6.03, 4.15, 6.56, 0.225, '3C6971', 0.78)
    for i, (a, b) in enumerate(zip(sill, header)):
        m.add_tube(a, b, 0.055, 'C3D1C4', 7)
        end = (i + 1) % len(sill)
        count = 4 if i in (2, 6) else 3 if i in (0, 4) else 1
        for n in range(1, count):
            t = n / count
            p = tuple(x + (u - x) * t for x, u in zip(a, sill[end]))
            q = tuple(x + (u - x) * t for x, u in zip(b, header[end]))
            m.add_tube(p, q, 0.055, 'C8D2C6', 7)
    # Twin exhaust uptakes rise behind the glass, leaving the aft view open.
    for s in (-1, 1):
        x = s * 1.46
        m.add_box(x, 1.70, 1.65, 0.71, 0.83, 2.75, 'BDB8A0')
        m.add_tube((x, 1.75, 4.34), (x, 2.06, 5.87), 0.287, 'C58155', 9)
        m.add_tube((x, 2.055, 5.81), (x, 2.18, 6.15), 0.289, '374D50', 9)
        for z in (2.12, 2.36, 2.60, 2.84):
            m.add_box(x + s * 0.36, 1.68, z, 0.037, 0.53, 0.074, '5F7371')
    m.add_box(0.08, -2.38, 6.20, 0.42, 0.49, 0.21, 'E0DEC9')
    m.add_tube((0.08, -2.36, 6.39), (0.08, -2.10, 7.60), 0.095, 'D4D5C2', 8)
    m.add_box(0.08, -2.23, 7.15, 1.48, 0.20, 0.14, 'EEE8CE')
    m.add_tube((0.08, -2.10, 7.55), (0.08, -2.03, 8.06), 0.033, 'AAB9B1', 6)
    for x, color in ((-1.91, '75B793'), (1.91, 'C96252')):
        m.add_box(x, -2.74, 4.30, 0.24, 0.31, 0.16, '415F62')
        m.add_box(x, -2.74, 4.46, 0.21, 0.27, 0.11, color)


def _working_deck(m):
    # Twin cheek plates and a segmented drum carry the tow winch low on deck.
    for x in (-1.20, 1.20):
        m.add_box(x, 4.16, 1.56, 0.34, 1.54, 0.16, '627C7A')
        for y in (3.53, 4.79):
            m.add_tube((x, y, 1.69), (x, 4.16, 2.45), 0.145, 'A48B63', 8)
        m.add_tube((x - 0.095, 4.16, 2.45), (x + 0.095, 4.16, 2.45), 0.25, 'BAB8A2', 9)
        m.add_tube((x * 0.81, 4.16, 2.45), (x * 0.91, 4.16, 2.45), 0.72, 'A87849', 12)
    for i in range(11):
        x = -0.972 + i * 0.177
        m.add_tube(
            (x, 4.16, 2.45), (x + 0.177, 4.16, 2.45), 0.525 if i % 2 else 0.543, 'BFA879' if i % 2 else 'CBBA92', 12
        )
    m.add_box(-1.61, 4.16, 1.64, 0.52, 1.19, 0.57, '688F8A')
    m.add_tube((0.0, 4.62, 2.56), STERN_LEAD, 0.071, 'D6BE83', 9)
    # Guides are clear of the lead from the drum all the way to the stern.
    _, aft, center = STERN_LEAD
    m.add_box(0.0, aft, 1.51, 1.84, 0.77, 0.13, '667C77')
    for x in (-0.58, 0.58):
        m.add_tube((x, aft, 1.63), (x, aft, 2.78), 0.145, '758B87', 10)
        m.add_tube((x, aft, 2.72), (x, aft, 2.85), 0.175, 'C2B89C', 10)
    m.add_tube((-0.61, aft, center + 0.53), (0.61, aft, center + 0.53), 0.120, 'B4A887', 10)
    m.add_tube((-0.51, aft, center - 0.16), (0.51, aft, center - 0.16), 0.14, '8F9D91', 10)
    for s in (-1, 1):
        for y in (4.86, 5.55, 6.23):
            m.add_box(s * 1.89, y, 1.61, 0.80, 0.23, 0.04, 'A48F71')
        for y in (6.65, 7.11):
            x = s * 1.63
            m.add_tube((x, y, 1.54), (x, y, 2.06), 0.121, '405C60', 8)
            m.add_tube((x, y, 2.04), (x, y, 2.15), 0.167, '87998D', 8)
        # Bulwarks turn down before the open towing stern.
        ys = (1.87, 3.60, 5.45, 7.02, 8.12)
        xs = (2.76, 2.74, 2.65, 2.47, 2.06)
        tops = (2.11, 2.04, 1.97, 1.91, 1.82)
        for i in range(len(ys) - 1):
            a, b = (s * xs[i], ys[i], tops[i]), (s * xs[i + 1], ys[i + 1], tops[i + 1])
            quad = ((a[0], a[1], 1.54), (b[0], b[1], 1.51), b, a)
            m.face(quad, 'A75340', (s, 0, 0))
            m.face(quad, '92A69A', (-s, 0, 0))
            m.add_tube(a, b, 0.057, '465D5C', 7)


def build_template():
    """Full-sized harbor tug. All fittings are expressed in the same frame as the wake."""
    from panda3d.core import NodePath

    from yard_sim.scene.vessel_mesh import _VesselMesh

    template = NodePath('18 m harbor escort')
    mesh = _VesselMesh()
    _hull(mesh)
    _bridge(mesh)
    _working_deck(mesh)
    mesh.attach_vessel_mesh(template, 'Escort hull, bridge and deck machinery')
    template.attachNewNode('Aft towing fairlead').setPos(*STERN_LEAD)
    return template
