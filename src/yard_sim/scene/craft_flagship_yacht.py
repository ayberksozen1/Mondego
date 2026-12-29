"""The 55 m flagship superyacht: an original tri-deck motor yacht drawn for this game.

A navy steel hull with a plumb stem carries three stepped white decks: a main-deck saloon with
framed windows, a bridge deck whose windscreen leans forward under a visor, and a sun deck with a
hardtop and a single mast. A touch-and-go circle is painted on the foredeck, a pool is set into a
raised terrace on the aft main deck, a spa stands on the sun deck, and two stairs descend across
the transom to a swim platform.

Coordinates follow the other vessel models: the bow points down local Y, ten units are the length
of the vessel, positive X is port and the hull's main deck lies at 0.72 plus the local sheer.
"""

import math

from yard_sim.scene import leisure_hulls

KIND = 'superyacht_55'

# Deck houses as plan stations (y, half-width), from the front wall aft.
MAIN_HOUSE = (
    (-2.35, 0.30),
    (-2.27, 0.52),
    (-2.12, 0.64),
    (-1.88, 0.715),
    (-1.45, 0.76),
    (-0.60, 0.785),
    (0.60, 0.79),
    (1.60, 0.785),
    (2.05, 0.765),
)
MAIN_FLOOR, MAIN_ROOF = 0.86, 1.40
UPPER_HOUSE = (
    (-1.78, 0.26),
    (-1.70, 0.47),
    (-1.55, 0.58),
    (-1.30, 0.645),
    (-0.80, 0.685),
    (0.20, 0.70),
    (1.20, 0.70),
    (1.62, 0.68),
)
UPPER_FLOOR, UPPER_ROOF = 1.455, 1.92
# The main-house roof forms the bridge deck and the upper-house roof the sun deck.
BRIDGE_DECK = (
    (-2.42, 0.30),
    (-2.36, 0.55),
    (-2.20, 0.68),
    (-1.95, 0.76),
    (-1.50, 0.81),
    (-0.60, 0.835),
    (0.60, 0.84),
    (1.70, 0.835),
    (2.50, 0.81),
    (2.72, 0.74),
    (2.78, 0.55),
)
BRIDGE_DECK_TOP = 1.455
SUN_DECK = (
    (-1.98, 0.24),
    (-1.92, 0.50),
    (-1.76, 0.62),
    (-1.48, 0.69),
    (-0.80, 0.735),
    (0.40, 0.75),
    (1.60, 0.75),
    (2.30, 0.72),
    (2.48, 0.62),
    (2.52, 0.45),
)
SUN_DECK_TOP = 1.975
HARDTOP = ((-1.05, 0.30), (-0.98, 0.50), (-0.80, 0.58), (0.30, 0.60), (0.62, 0.56), (0.70, 0.40))
HARDTOP_TOP = 2.40
TRANSOM = 4.50
PLATFORM_TOP = 0.24

WHITE, SHADE = 'EFEEE8', 'D8D9D3'
GLASS = '27394A'
HULL_FRAME, HULL_GLASS = 'B9C3C7', '1C2B38'
NAVY = '22374B'
TEAK, TEAK_DARK = 'C3A177', 'A88660'
CUSHION, CUSHION_BASE = 'EEE8DA', 'D6CFBF'
STEEL, RAIL = 'A5AFB1', 'D4DBD9'
PAINT = 'F1E5B3'
# Finishes of the two basins; the checks find the pool and the spa by these colours.
POOL_FLOOR, POOL_WALL, POOL_COPING, POOL_WATER = '6A9C9E', 'A9CBC8', 'D8D4C6', '3D8FA3'
SPA_FLOOR, SPA_WALL, SPA_COPING, SPA_WATER = '9AB9B3', 'B5D0CB', 'CDBE9F', '5FB3B9'


def _deck(ship, y):
    """Height of the hull's main deck at station y."""
    return 0.72 + ship.hull_waterline(KIND, y)[1]


def _edge(ship, y):
    """Half-width of the deck edge at station y."""
    return 0.98 * ship.hull_waterline(KIND, y)[0]


def _outline(stations):
    """Closed plan of (y, half-width) stations: port side bow to stern, starboard back to the bow."""
    return [(x, y) for y, x in stations] + [(-x, y) for y, x in reversed(stations)]


def _slab(mesh, stations, top, thickness, edge=WHITE, surface=WHITE):
    plan = _outline(stations)
    mesh.add_hull_prism([(x, y, top - thickness) for x, y in plan], [(x, y, top) for x, y in plan], edge, surface)


def _lerp(a, b, t):
    return tuple(p + (q - p) * t for p, q in zip(a, b))


def _house(mesh, stations, floor, roof, *, lean, bands, inset=0.03):
    """Raise a deck house and set framed windows into its walls.

    `lean` moves the front of the roof aft (positive, a raked front) or forward (negative, a
    windscreen leaning out). `bands` maps 'front', 'side' and 'aft' to the sill and head, as
    fractions of the wall height, and the length of a window pane.
    """
    first = stations[0][0]
    plan = _outline(stations)
    bottom = [(x, y, floor) for x, y in plan]
    top = [(x * (1.0 - inset), y + lean * max(0.0, 1.0 - (y - first) / 0.55), roof) for x, y in plan]
    mesh.add_hull_prism(bottom, top, WHITE, SHADE)
    center_y = sum(y for _, y in plan) / len(plan)
    mullion = 0.045
    for i, (a, b) in enumerate(zip(bottom, bottom[1:] + bottom[:1])):
        j = (i + 1) % len(bottom)
        d, c = top[i], top[j]
        dx, dy = b[0] - a[0], b[1] - a[1]
        if abs(dy) >= abs(dx):
            kind = 'side'
        else:
            kind = 'front' if (a[1] + b[1]) * 0.5 < center_y else 'aft'
        sill, head, pane = bands[kind]
        length = math.hypot(dx, dy)
        count = max(1, round(length / pane))
        width = (length - mullion * (count + 1)) / count
        if width < 0.06:
            continue
        # Offset the glass slightly off the wall along its outward normal.
        u = (dx, dy, 0.0)
        v = tuple(q - p for p, q in zip(a, d))
        normal = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        size = math.sqrt(sum(n * n for n in normal)) or 1.0
        normal = tuple(n / size for n in normal)
        middle = ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5 - center_y)
        if normal[0] * middle[0] + normal[1] * middle[1] < 0:
            normal = tuple(-n for n in normal)
        for k in range(count):
            u0 = (mullion + k * (width + mullion)) / length
            u1 = u0 + width / length
            corners = []
            for uu, f in ((u0, sill), (u1, sill), (u1, head), (u0, head)):
                point = _lerp(_lerp(a, b, uu), _lerp(d, c, uu), f)
                corners.append(tuple(p + n * 0.005 for p, n in zip(point, normal)))
            mesh.face(corners, GLASS, normal)


def _railing(mesh, feet, height=0.115):
    """Stanchions at each foot point, joined by a top rail and a mid rail."""
    tops = []
    for x, y, z in feet:
        mesh.add_tube((x, y, z), (x, y, z + height), 0.007, STEEL, 5)
        tops.append((x, y, z + height))
    for a, b in zip(tops, tops[1:]):
        mesh.add_tube(a, b, 0.010, RAIL, 6)
    for a, b in zip(feet, feet[1:]):
        mesh.add_tube((a[0], a[1], a[2] + height * 0.5), (b[0], b[1], b[2] + height * 0.5), 0.006, STEEL, 5)
    return tops


def _rail_loop(mesh, stations, z, inset=0.965, spacing=0.42):
    """Rail round the edge of a deck slab, with a stanchion at least every `spacing` units."""
    loop = [(x * inset, y) for x, y in _outline(stations)]
    loop.append(loop[0])
    feet = []
    for (xa, ya), (xb, yb) in zip(loop, loop[1:]):
        steps = max(1, math.ceil(math.hypot(xb - xa, yb - ya) / spacing))
        feet.extend((xa + (xb - xa) * s / steps, ya + (yb - ya) * s / steps, z) for s in range(steps))
    feet.append(feet[0])
    _railing(mesh, feet, 0.10)


def _sofa(mesh, x, y, z, width, depth, back):
    """Upholstered bench with its backrest forward (back=-1) or aft (back=1)."""
    mesh.add_box(x, y, z, width, depth, 0.05, CUSHION_BASE)
    mesh.add_box(x, y, z + 0.05, width * 0.98, depth * 0.92, 0.03, CUSHION)
    mesh.add_box(x, y + back * depth * 0.41, z + 0.05, width, depth * 0.18, 0.085, CUSHION_BASE)


def _table(mesh, x, y, z, width, depth):
    mesh.add_tube((x, y, z), (x, y, z + 0.058), 0.012, STEEL, 6)
    mesh.add_box(x, y, z + 0.058, width, depth, 0.012, TEAK_DARK)


def _sunbed(mesh, x, y, z, width, length):
    mesh.add_box(x, y, z, width, length, 0.035, CUSHION_BASE)
    mesh.add_box(x, y + length * 0.03, z + 0.035, width * 0.94, length * 0.9, 0.022, CUSHION)


def _section_height(ship, y, height):
    """The height on the hull section that the raked ends lift to `height` at station y."""
    _, bow_rise, _, stern_rise, upper = ship.RAKED_ENDS[KIND]
    top = upper + ship.hull_waterline(KIND, y)[1]
    if height >= top:
        return height
    span = top + 0.63
    rise = ((max(0.0, -y - 2.55) / 2.45) ** 2 * bow_rise + (max(0.0, y - 2.45) / 2.55) ** 2 * stern_rise) / span
    return (height - top * rise) / (1.0 - rise)


def _hull_band(ship, side, stations, finish, offset=0.005):
    """Paint or glaze the shell between two heights above the waterline, following its sections."""

    def ribbon(y, lower, upper):
        half, sheer = ship.hull_waterline(KIND, y)
        ring = ship.hull_section_outline(half, sheer)

        def point(z, k):
            (xa, za), (xb, zb) = ring[k : k + 2]
            x = xa + (xb - xa) * (z - za) / (zb - za)
            return leisure_hulls.shape_ends(ship.RAKED_ENDS[KIND], side * min(ship.half_beam, x + offset), y, z, sheer)

        lower, upper = _section_height(ship, y, lower), _section_height(ship, y, upper)
        return [
            [point(max(za, min(zb, h)), k) for h in (lower, upper)]
            for k, ((_, za), (_, zb)) in enumerate(zip(ring, ring[1:]))
        ]

    for (a, low_a, high_a), (b, low_b, high_b) in zip(stations, stations[1:]):
        # Break the band only where the shell's own flat panels break, so that it lies on them.
        ys = sorted({a, b, *(y for y, _, _ in ship.hull_station_table(KIND) if a < y < b)})
        previous = None
        for y in ys:
            f = (y - a) / (b - a)
            current = ribbon(y, low_a + (low_b - low_a) * f, high_a + (high_b - high_a) * f)
            if previous:
                for (p0, p1), (q0, q1) in zip(previous, current):
                    points = tuple(dict.fromkeys((p0, q0, q1, p1)))
                    if len(points) >= 3:
                        ship.m.face(points, finish, (side, 0, 0))
            previous = current


def deck_frames(ship):
    """Steel frames of the two deck houses, standing on the hull before the decks are plated."""
    for stations, floor, roof in ((MAIN_HOUSE, MAIN_FLOOR, MAIN_ROOF), (UPPER_HOUSE, MAIN_ROOF, UPPER_ROOF)):
        previous = None
        for y, half in stations:
            frame = ((-half, y, floor), (-half * 0.96, y, roof), (half * 0.96, y, roof), (half, y, floor))
            for a, b in zip(frame, frame[1:]):
                ship.m.add_tube(a, b, 0.026, '94A8AB', 6)
            if previous:
                for a, b in zip(previous, frame):
                    ship.m.add_tube(a, b, 0.023, '778E96', 6)
            previous = frame


def _bulwarks(ship):
    """Solid bulwarks run from the stem to the forward corners of the main house."""
    mesh = ship.m
    stations = (-4.97, -4.85, -4.65, -4.40, -4.10, -3.75, -3.35, -2.90, -2.45, -2.05)
    for side in (-1, 1):
        rings = []
        for y in stations:
            x, z = _edge(ship, y), _deck(ship, y)
            rise = 0.13 + 0.05 * max(0.0, (-y - 3.9) / 1.07)
            inner = max(0.004, x - 0.035)
            rings.append(
                (
                    (side * x, y, z - 0.01),
                    (side * x, y, z + rise),
                    (side * inner, y, z + rise),
                    (side * inner, y, z - 0.01),
                )
            )
        for p, q in zip(rings, rings[1:]):
            mesh.face((p[0], q[0], q[1], p[1]), NAVY, (side, 0, 0))
            mesh.face((p[1], q[1], q[2], p[2]), TEAK, (0, 0, 1))
            mesh.face((p[2], q[2], q[3], p[3]), WHITE, (-side, 0, 0))
        end = rings[-1]
        mesh.face(end, WHITE, (0, 1, 0))


def _helipad(ship):
    """Touch-and-go circle and a letter H painted on the cambered foredeck."""
    mesh, cy = ship.m, -3.30

    def at(x, y):
        return x, y, _deck(ship, y) + 0.006

    for i in range(40):
        a, b = math.tau * i / 40, math.tau * (i + 1) / 40
        mesh.face(
            [at(r * math.cos(t), cy + r * math.sin(t)) for r, t in ((0.52, a), (0.52, b), (0.475, b), (0.475, a))],
            PAINT,
            (0, 0, 1),
        )
    for x0, y0, x1, y1 in (
        (-0.15, cy - 0.19, -0.105, cy + 0.19),
        (0.105, cy - 0.19, 0.15, cy + 0.19),
        (-0.105, cy - 0.022, 0.105, cy + 0.022),
    ):
        mesh.face((at(x0, y0), at(x1, y0), at(x1, y1), at(x0, y1)), PAINT, (0, 0, 1))


def _ground_tackle(ship):
    """Twin windlasses, their chains to the hawse pipes, and a jackstaff on the stem."""
    mesh = ship.m
    for side in (-1, 1):
        x, y = side * 0.16, -4.40
        z = _deck(ship, y)
        mesh.add_box(x, y, z - 0.005, 0.12, 0.15, 0.03, '5B676B')
        mesh.add_tube((x, y, z + 0.025), (x, y, z + 0.095), 0.048, '7D888B', 10)
        mesh.add_tube((x, y, z + 0.095), (x, y, z + 0.11), 0.03, '9BA5A7', 10)
        hawse_y = -4.74
        hawse = (side * _edge(ship, hawse_y) * 0.72, hawse_y, _deck(ship, hawse_y) + 0.008)
        mesh.add_tube((x, y - 0.05, z + 0.03), hawse, 0.011, '3B4346', 5)
        mesh.add_tube(hawse, hawse, 0.022, '3B4346', 8)
    stem = -4.93
    z = _deck(ship, stem)
    mesh.add_tube((0, stem, z + 0.05), (0, stem, z + 0.30), 0.008, STEEL, 5)


def _pool_terrace(ship):
    """A raised teak terrace on the aft main deck holds the pool; water goes in at handover."""
    mesh = ship.m
    front, aft, half, top = 2.86, 3.96, 0.72, 1.03
    cy, basin_half, basin_length = 3.41, 0.34, 0.37
    floor, water = 0.88, 0.985
    b0, b1 = cy - basin_length, cy + basin_length
    # Terrace walls, standing on the cambered main deck.
    corners = ((-half, front), (half, front), (half, aft), (-half, aft))
    for (xa, ya), (xb, yb) in zip(corners, corners[1:] + corners[:1]):
        mesh.face(
            ((xa, ya, _deck(ship, ya) - 0.01), (xb, yb, _deck(ship, yb) - 0.01), (xb, yb, top), (xa, ya, top)),
            WHITE,
            ((xa + xb) * 0.5, (ya + yb) * 0.5 - cy, 0),
        )
    # Teak around the opening, then a stone coping round its edge.
    for x0, y0, x1, y1 in (
        (-half, front, half, b0),
        (-half, b1, half, aft),
        (-half, b0, -basin_half, b1),
        (basin_half, b0, half, b1),
    ):
        mesh.face(((x0, y0, top), (x1, y0, top), (x1, y1, top), (x0, y1, top)), TEAK, (0, 0, 1))
    lip = 0.045
    for x0, y0, x1, y1 in (
        (-basin_half - lip, b0 - lip, basin_half + lip, b0),
        (-basin_half - lip, b1, basin_half + lip, b1 + lip),
        (-basin_half - lip, b0, -basin_half, b1),
        (basin_half, b0, basin_half + lip, b1),
    ):
        z = top + 0.003
        mesh.face(((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)), POOL_COPING, (0, 0, 1))
    _basin(mesh, (-basin_half, b0, basin_half, b1), top, floor, POOL_WALL, POOL_FLOOR)
    if ship.step_value == 4:
        mesh.face(
            ((-basin_half, b0, water), (basin_half, b0, water), (basin_half, b1, water), (-basin_half, b1, water)),
            POOL_WATER,
            (0, 0, 1),
        )
    # Two steps lead up from the deck at the forward end.
    base = _deck(ship, front)
    for i, rise in enumerate((0.112, 0.056)):
        y = front - 0.035 - 0.07 * i
        z = base + rise + 0.001
        mesh.add_box(0.0, y, base - 0.02, 0.62, 0.07, rise + 0.02, WHITE)
        mesh.face(
            ((-0.31, y - 0.035, z), (0.31, y - 0.035, z), (0.31, y + 0.035, z), (-0.31, y + 0.035, z)), TEAK, (0, 0, 1)
        )


def _basin(mesh, rect, top, floor, wall, bottom):
    x0, y0, x1, y1 = rect
    rim = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
    for (xa, ya), (xb, yb) in zip(rim, rim[1:] + rim[:1]):
        mesh.face(
            ((xa, ya, top), (xb, yb, top), (xb, yb, floor), (xa, ya, floor)),
            wall,
            (cx - (xa + xb) * 0.5, cy - (ya + yb) * 0.5, 0),
        )
    mesh.face([(x, y, floor) for x, y in rim], bottom, (0, 0, 1))


def _sun_deck(ship):
    """Hardtop over a bar, the spa aft of it and sunbeds behind the spa."""
    mesh = ship.m
    z = SUN_DECK_TOP
    _slab(mesh, HARDTOP, HARDTOP_TOP, 0.045)
    for x, y in ((-0.50, -0.80), (0.50, -0.80), (-0.50, 0.48), (0.50, 0.48)):
        mesh.add_tube((x, y, z), (x, y + 0.05, HARDTOP_TOP - 0.045), 0.02, WHITE, 7)
    mesh.add_box(0.0, -0.62, z, 0.62, 0.11, 0.10, WHITE)
    mesh.add_box(0.0, -0.62, z + 0.10, 0.66, 0.14, 0.012, TEAK_DARK)
    for x in (-0.22, 0.0, 0.22):
        mesh.add_tube((x, -0.46, z), (x, -0.46, z + 0.065), 0.008, STEEL, 5)
        mesh.add_tube((x, -0.46, z + 0.065), (x, -0.46, z + 0.075), 0.028, CUSHION, 8)
    _sofa(mesh, 0.0, 0.30, z, 0.78, 0.17, 1)
    _table(mesh, 0.0, 0.08, z, 0.40, 0.14)
    # Spa in a raised tub; it is filled at handover.
    half, front, aft, top = 0.37, 1.24, 1.86, 2.09
    inner = (-0.29, 1.32, 0.29, 1.78)
    corners = ((-half, front), (half, front), (half, aft), (-half, aft))
    for (xa, ya), (xb, yb) in zip(corners, corners[1:] + corners[:1]):
        mesh.face(
            ((xa, ya, z - 0.005), (xb, yb, z - 0.005), (xb, yb, top), (xa, ya, top)),
            WHITE,
            ((xa + xb) * 0.5, (ya + yb) * 0.5 - 1.55, 0),
        )
    x0, y0, x1, y1 = inner
    for a0, c0, a1, c1 in ((-half, front, half, y0), (-half, y1, half, aft), (-half, y0, x0, y1), (x1, y0, half, y1)):
        mesh.face(((a0, c0, top), (a1, c0, top), (a1, c1, top), (a0, c1, top)), SPA_COPING, (0, 0, 1))
    _basin(mesh, inner, top, 1.99, SPA_WALL, SPA_FLOOR)
    if ship.step_value == 4:
        mesh.face(((x0, y0, 2.065), (x1, y0, 2.065), (x1, y1, 2.065), (x0, y1, 2.065)), SPA_WATER, (0, 0, 1))
    for x in (-0.21, 0.21):
        _sunbed(mesh, x, 2.14, z, 0.30, 0.36)


def _stern(ship):
    """Swim platform, a door into the beach club and two stairs across the transom."""
    mesh = ship.m
    deck = _deck(ship, TRANSOM)
    sheer = ship.hull_waterline(KIND, TRANSOM)[1]
    shape = ship.RAKED_ENDS[KIND]
    mesh.add_box(0.0, 4.735, PLATFORM_TOP - 0.055, 1.62, 0.49, 0.055, WHITE)
    mesh.face(
        (
            (-0.79, 4.49, PLATFORM_TOP + 0.001),
            (0.79, 4.49, PLATFORM_TOP + 0.001),
            (0.79, 4.975, PLATFORM_TOP + 0.001),
            (-0.79, 4.975, PLATFORM_TOP + 0.001),
        ),
        TEAK,
        (0, 0, 1),
    )

    def on_transom(x, z, offset):
        x, y, z = leisure_hulls.shape_ends(shape, x, TRANSOM, z, sheer)
        return x, y + offset, z

    for x, half, low, high in ((0.0, 0.25, 0.30, 0.64), (-0.40, 0.07, 0.50, 0.62), (0.40, 0.07, 0.50, 0.62)):
        mesh.face(
            [
                on_transom(x + dx, z, 0.006)
                for dx, z in (
                    (-half - 0.02, low - 0.02),
                    (half + 0.02, low - 0.02),
                    (half + 0.02, high + 0.02),
                    (-half - 0.02, high + 0.02),
                )
            ],
            WHITE,
            (0, 1, 0),
        )
        mesh.face(
            [on_transom(x + dx, z, 0.010) for dx, z in ((-half, low), (half, low), (half, high), (-half, high))],
            GLASS,
            (0, 1, 0),
        )
    # Each flight descends from a corner of the aft deck towards the middle of the platform.
    steps = 8
    for side in (-1, 1):
        for k in range(steps):
            outer = 0.80 - k * 0.06
            height = deck - 0.02 - (k + 1) * (deck - PLATFORM_TOP) / (steps + 1)
            x = side * (outer - 0.03)
            mesh.add_box(x, 4.57, PLATFORM_TOP, 0.06, 0.18, height - PLATFORM_TOP, WHITE)
            mesh.face(
                (
                    (x - 0.03, 4.48, height + 0.001),
                    (x + 0.03, 4.48, height + 0.001),
                    (x + 0.03, 4.66, height + 0.001),
                    (x - 0.03, 4.66, height + 0.001),
                ),
                TEAK,
                (0, 0, 1),
            )
        _railing(mesh, [(side * 0.83, 4.66, deck - 0.03), (side * 0.35, 4.66, PLATFORM_TOP + 0.06)], 0.11)


def build_deck(ship):
    """Hull bulwarks, the three decks, the foredeck, the pool terrace, the spa and the stern."""
    mesh = ship.m
    _bulwarks(ship)
    _house(
        mesh,
        MAIN_HOUSE,
        MAIN_FLOOR,
        MAIN_ROOF,
        lean=0.10,
        bands={'front': (0.36, 0.88, 0.24), 'side': (0.30, 0.86, 0.42), 'aft': (0.04, 0.88, 0.30)},
    )
    _slab(mesh, BRIDGE_DECK, BRIDGE_DECK_TOP, 0.06, WHITE, TEAK)
    _house(
        mesh,
        UPPER_HOUSE,
        UPPER_FLOOR,
        UPPER_ROOF,
        lean=-0.08,
        bands={'front': (0.24, 0.92, 0.20), 'side': (0.30, 0.88, 0.40), 'aft': (0.05, 0.90, 0.28)},
    )
    _slab(mesh, SUN_DECK, SUN_DECK_TOP, 0.055, WHITE, 'E3E1DA')
    # Slim columns carry the aft overhangs of the bridge deck and the sun deck.
    for side in (-1, 1):
        mesh.add_tube(
            (side * 0.66, 2.62, _deck(ship, 2.62)), (side * 0.66, 2.62, BRIDGE_DECK_TOP - 0.06), 0.022, WHITE, 7
        )
        mesh.add_tube((side * 0.58, 2.40, BRIDGE_DECK_TOP), (side * 0.58, 2.40, SUN_DECK_TOP - 0.055), 0.02, WHITE, 7)
    _pool_terrace(ship)
    _sun_deck(ship)
    _stern(ship)
    # Aft main deck lounge under the overhang, and the upper deck's own aft lounge.
    z = _deck(ship, 2.35)
    _sofa(mesh, 0.0, 2.24, z, 1.02, 0.2, -1)
    _table(mesh, 0.0, 2.52, z, 0.44, 0.16)
    _sofa(mesh, 0.0, 1.86, BRIDGE_DECK_TOP, 0.92, 0.19, -1)
    _table(mesh, 0.0, 2.12, BRIDGE_DECK_TOP, 0.40, 0.15)
    _sofa(mesh, 0.0, -2.56, _deck(ship, -2.56), 0.66, 0.15, 1)


def _mast(ship):
    """A single swept mast on the hardtop, with a yard, two radar scanners and a satellite dome."""
    mesh = ship.m
    plan = [(0.0, -0.34), (0.032, -0.27), (0.048, -0.12), (0.045, 0.02), (0.026, 0.10), (0.0, 0.13)]
    loop = plan + [(-x, y) for x, y in reversed(plan[1:-1])]
    mesh.add_hull_prism(
        [(x * 1.2, y, HARDTOP_TOP - 0.01) for x, y in loop],
        [(x * 0.6, y * 0.55 + 0.17, 2.95) for x, y in loop],
        WHITE,
        SHADE,
    )
    mesh.add_tube((-0.32, -0.01, 2.78), (0.32, -0.01, 2.78), 0.015, WHITE, 7)
    mesh.add_tube((0.0, 0.07, 2.945), (0.0, 0.07, 2.99), 0.03, '596367', 8)
    mesh.add_box(0.0, 0.07, 2.99, 0.52, 0.045, 0.028, '30373B')
    mesh.add_tube((0.0, -0.04, 2.78), (0.0, -0.14, 2.805), 0.016, '596367', 6)
    mesh.add_box(0.0, -0.14, 2.805, 0.40, 0.04, 0.024, '30373B')
    for x in (-0.32, 0.32):
        mesh.add_box(x, -0.01, 2.79, 0.035, 0.05, 0.03, ship.sidelight_color(x))
        mesh.add_tube((x * 0.92, -0.01, 2.79), (x * 0.96, 0.01, 3.08), 0.004, '5D676B', 4)
    # Satellite dome on a short pedestal at the aft end of the hardtop.
    x, y, z, r = 0.0, 0.47, HARDTOP_TOP, 0.085
    mesh.add_tube((x, y, z), (x, y, z + 0.3 * r), 0.5 * r, SHADE, 10)
    for a, b, lo, hi in (
        (0.3, 0.75, 0.92, 1.0),
        (0.75, 1.2, 1.0, 0.87),
        (1.2, 1.55, 0.87, 0.55),
        (1.55, 1.75, 0.55, 0.08),
    ):
        mesh.add_tube((x, y, z + a * r), (x, y, z + b * r), lo * r, 'F5F5F1', 12, hi * r)


def add_fittings(ship):
    """Hull windows, railings, the touch-and-go circle, ground tackle, the mast and the lights."""
    mesh = ship.m
    for side in (-1, 1):
        # Paired guest-cabin windows on the lower deck, small crew portlights forward.
        windows = [
            (center + a, center + b, 0.36, 0.48)
            for center in (-1.90, -0.95, 0.0, 0.95, 1.90)
            for a, b in ((-0.29, -0.05), (0.05, 0.29))
        ]
        windows += [(y - 0.045, y + 0.045, 0.40, 0.48) for y in (-3.55, -3.25, -2.95)]
        windows.append((3.15, 3.95, 0.34, 0.50))
        for a, b, low, high in windows:
            _hull_band(ship, side, ((a, low, high), (b, low, high)), HULL_FRAME, 0.004)
            _hull_band(
                ship,
                side,
                ((a + 0.014, low + 0.014, high - 0.014), (b - 0.014, low + 0.014, high - 0.014)),
                HULL_GLASS,
                0.008,
            )
        _hull_band(ship, side, ((-4.66, 0.52, 0.64), (-4.50, 0.52, 0.64)), '1A2530')
        _hull_band(ship, side, ((-4.6, 0.012, 0.05), (4.47, 0.012, 0.05)), 'ECEBE4', 0.006)
        # Side-deck rails continue aft from the forward bulwarks.
        feet = []
        for y in (-2.02, -1.55, -1.10, -0.65, -0.20, 0.25, 0.70, 1.15, 1.60, 2.05, 2.50, 2.95, 3.40, 3.85, 4.30):
            feet.append((side * 0.955 * ship.hull_waterline(KIND, y)[0], y, _deck(ship, y)))
        ship._rail_sidelight(_railing(mesh, feet))
    _railing(mesh, [(x, TRANSOM - 0.04, _deck(ship, TRANSOM)) for x in (-0.70, -0.35, 0.0, 0.35, 0.70)])
    _rail_loop(mesh, BRIDGE_DECK, BRIDGE_DECK_TOP)
    _rail_loop(mesh, SUN_DECK, SUN_DECK_TOP)
    _helipad(ship)
    _ground_tackle(ship)
    _mast(ship)
