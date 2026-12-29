"""Superstructure and fittings of the 50 m naval support flagship."""

import math

from yard_sim.scene import navy_artwork

# Longitudinal stations: y, half beam, floor, crown. The frames visible in the
# dry dock use the same roof lines as the finished accommodation and bridge.
FLAG_ACCOMMODATION = (
    (-3.14, 0.42, 0.90, 1.12),
    (-2.77, 0.67, 0.87, 1.45),
    (-2.12, 0.85, 0.82, 1.56),
    (-1.18, 0.88, 0.79, 1.57),
    (0.14, 0.86, 0.77, 1.56),
    (0.98, 0.77, 0.76, 1.52),
    (1.39, 0.60, 0.76, 1.42),
)
FLAG_BRIDGE = (
    (-2.53, 0.39, 1.47, 1.86),
    (-2.13, 0.62, 1.50, 2.13),
    (-1.63, 0.69, 1.52, 2.20),
    (-1.08, 0.72, 1.52, 2.21),
    (-0.53, 0.65, 1.52, 2.17),
    (-0.20, 0.49, 1.52, 2.07),
)


def deck_frames(ship):
    for house in (FLAG_ACCOMMODATION, FLAG_BRIDGE):
        previous = None
        for y, half, floor, crown in house:
            bow = ((-half, y, floor), (-half * 0.89, y, crown), (half * 0.89, y, crown), (half, y, floor))
            for a, b in zip(bow, bow[1:]):
                ship.m.add_tube(a, b, 0.026, '94A8AB', 6)
            if previous:
                for i in (0, 1, 2, 3):
                    ship.m.add_tube(previous[i], bow[i], 0.023, '778E96', 6)
            previous = bow


def _ring(mesh, outline, bottom, top, skin, roof, *, inset=0.0, aft=0.0):
    """Raise a closed plan, tapering its top toward its own centreline."""
    base = [(x, y, bottom) for x, y in outline]
    crown = [(x * (1.0 - inset), y + aft, top) for x, y in outline]
    mesh.add_hull_prism(base, crown, skin, roof)


def _mirror_outline(stations):
    return [(x, y) for y, x in stations] + [(-x, y) for y, x in reversed(stations)]


def _domed_aerial(mesh, x, y, base, size):
    for a, b, lo, hi in (
        (0.0, 0.22, 0.46, 0.64),
        (0.22, 0.56, 0.64, 0.72),
        (0.56, 0.82, 0.72, 0.56),
        (0.82, 1.0, 0.56, 0.16),
    ):
        mesh.add_tube((x, y, base + a * size), (x, y, base + b * size), lo * size, 'DAE4E9', 12, hi * size)


def support_deck(ship):
    m = ship.m
    # Long solid accommodation casement under a forward-facing wheelhouse.
    for idx, color in enumerate(('A9A7A2', 'BFBDB8')):
        roof = (1.35, 1.49)[idx]
        outline = _mirror_outline(
            (
                (-3.18 + idx * 0.22, 0.43),
                (-2.63 + idx * 0.10, 0.75),
                (-1.92, 0.88 - idx * 0.08),
                (-0.82, 0.89 - idx * 0.08),
                (0.20, 0.86 - idx * 0.08),
                (1.20 - idx * 0.12, 0.72 - idx * 0.07),
                (1.44 - idx * 0.10, 0.54 - idx * 0.05),
            )
        )
        _ring(m, outline, 0.765 if idx == 0 else 1.335, roof, color, '989896', inset=0.07, aft=0.06)
    navy_artwork.wheelhouse(ship, -1.60, 2.21, 1.53, 1.47, 0.56, 'D0CEC9', 'BCBAB5', raked=False)
    for s in (-1, 1):
        for y in (-2.03, -1.60, -1.17, -0.74, -0.31, 0.12, 0.55, 0.95):
            x = min(0.870, 0.880 - max(0, y) * 0.12)
            wall_z = 1.13
            m.face(
                (
                    (s * (x + 0.004), y - 0.098, wall_z),
                    (s * (x + 0.004), y + 0.096, wall_z),
                    (s * (x - 0.006), y + 0.096, wall_z + 0.095),
                    (s * (x - 0.006), y - 0.098, wall_z + 0.095),
                ),
                '373C3B',
                (s, 0, 0),
            )
    # Broad, uncluttered working stern with recessed safety lanes.
    navy_artwork.deck_panel(ship, 1.54, 4.76, 0.99, '686D67')
    for y in (2.20, 3.16, 4.00):
        for s in (-1, 1):
            half, sheer = ship.hull_waterline(ship.item_type, y)
            m.add_box(s * half * 0.72, y, 0.739 + sheer, 0.098, 0.28, 0.009, 'E6CC85')
    for s in (-1, 1):
        navy_artwork.vent_casing(ship, s * 0.49, 0.88, 1.45, 0.31, 0.52, 0.33, '758A8D')
    # Profiled funnel with a dark exhaust cap behind the signal tower.
    outline = _mirror_outline(((-0.19, 0.24), (-0.04, 0.36), (0.44, 0.38), (0.65, 0.27)))
    _ring(m, outline, 1.47, 2.13, '829694', '8D9E97', inset=0.17, aft=0.20)
    cap = [(x * 0.83, y + 0.20) for x, y in outline]
    _ring(m, cap, 2.13, 2.26, '4A6066', '344B54', inset=0.06, aft=0.04)


def _working_circle(ship):
    """Paint the winching circle on the deck camber without adding a raised pad."""
    m = ship.m
    cy = 3.82

    def point(theta, radius):
        x, y = radius * math.cos(theta), cy + radius * math.sin(theta)
        return x, y, 0.744 + ship.hull_waterline(ship.item_type, y)[1]

    for i in range(32):
        a, b = i * math.tau / 32, (i + 1) * math.tau / 32
        m.face((point(a, 0.60), point(b, 0.60), point(b, 0.55), point(a, 0.55)), 'E8D297', (0, 0, 1))
    for s in (-1, 1):
        z = 0.745 + ship.hull_waterline(ship.item_type, cy)[1]
        m.add_box(s * 0.14, cy, z, 0.050, 0.23, 0.007, 'E6DEB8')
        for y in (3.3, 3.8, 4.3):
            h = 0.747 + ship.hull_waterline(ship.item_type, y)[1]
            m.add_tube((s * 0.745, y, h), (s * 0.745, y, h + 0.011), 0.030, '445959', 8)


def support_fittings(ship):
    m = ship.m
    # Faceted signal tower with a broad foot beneath its lattice communications mast.
    outline = _mirror_outline(((-1.52, 0.19), (-1.37, 0.39), (-0.85, 0.36), (-0.72, 0.22)))
    _ring(m, outline, 2.13, 2.61, 'A3B4B2', 'AAB8B3', inset=0.54, aft=0.15)
    for s in (-1, 1):
        m.add_tube((s * 0.19, -1.12, 2.59), (s * 0.047, -0.96, 3.21), 0.029, '728B90', 7)
        m.add_tube((s * 0.19, -1.12, 2.59), (-s * 0.083, -0.99, 2.99), 0.016, '879EA1', 6)
        _domed_aerial(m, s * 0.50, -1.69, 2.148, 0.27)
    m.add_tube((-0.36, -1.0, 2.95), (0.36, -1.0, 2.95), 0.024, '849698', 7)
    m.add_tube((0, -0.96, 3.15), (0, -0.94, 3.29), 0.032, 'A9B6B4', 8)
    # One bright rescue launch stowed in chocks and a folding service davit.
    for y in (1.88, 2.42):
        base = 0.72 + ship.hull_waterline(ship.item_type, y)[1]
        m.add_box(0.36, y, base - 0.009, 0.51, 0.14, 0.955 - base, '788B88')
    navy_artwork.boarding_boat(ship, 0.36, 2.18, 0.944, 1.72, 0.63, 'C7784D')
    for y in (1.76, 2.52):
        deck = 0.72 + ship.hull_waterline(ship.item_type, y)[1]
        m.add_tube((0.81, y, deck), (0.81, y, 1.37), 0.038, 'ADB9AF', 7)
        m.add_tube((0.81, y, 1.37), (0.38, y + 0.10, 1.54), 0.039, 'CCD0B9', 7)
    _working_circle(ship)
    # Stowed knuckle-boom crane on the side opposite the rescue launch.
    deck = 0.72 + ship.hull_waterline(ship.item_type, 1.81)[1]
    base = (-0.56, 1.81, deck)
    shoulder = (-0.56, 1.81, 1.29)
    elbow = (-0.56, 2.28, 1.61)
    hook = (-0.56, 2.82, 1.27)
    m.add_tube(base, shoulder, 0.14, '648087', 10, 0.105)
    m.add_tube(shoulder, elbow, 0.092, 'DDAD62', 6, 0.078)
    m.add_tube(elbow, hook, 0.067, 'C79758', 6, 0.045)
    m.add_tube((hook[0], hook[1], 1.16), hook, 0.017, '5B7379', 6)
    for x, y, z in (shoulder, elbow):
        m.add_tube((x - 0.10, y, z), (x + 0.10, y, z), 0.059, '748985', 8)
    for s in (-1, 1):
        m.add_tube((s * 0.17, -3.65, 0.96), (s * 0.17, -3.65, 1.034), 0.088, '6C8181', 8)
    ship._navy_service_fittings()
