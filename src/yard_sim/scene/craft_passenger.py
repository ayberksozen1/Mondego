"""Glazed deckhouses and passenger spaces for yachts and ferries."""


def glazed_house(mesh, stations, skin, roof, glass=('203C52', '345772'), *, rake=0.34, pillars='C8D3D0'):
    """Loft a wheelhouse with a raked front, inset windows and overhanging eaves."""
    rings = []
    first, last = stations[0][0], stations[-1][0]
    for y, width, sill, top in stations:
        fore = max(0.0, 1.0 - (y - first) / min(1.35, (last - first) * 0.48))
        aft = max(0.0, 1.0 - (last - y) / min(0.8, (last - first) * 0.34))
        lean = rake * fore - 0.12 * aft
        courses = (
            (0.93, 0.0),
            (1.0, 0.17),
            (0.975, 0.28),
            (0.923, 0.67),
            (0.89, 0.81),
            (0.975, 0.86),
            (0.953, 0.97),
            (0.84, 1.0),
        )
        rings.append([(width * w, y + lean * t, sill + (top - sill) * t) for w, t in courses])

    bands = (skin, skin, glass[0], glass[1], 'AABCBF', skin, roof)
    for left, right in zip(rings, rings[1:]):
        for side in (-1, 1):
            for i, tint in enumerate(bands):
                pts = tuple((side * x, y, z) for x, y, z in (left[i], right[i], right[i + 1], left[i + 1]))
                mesh.face(pts, tint, (side, 0.0, 0.18))
            a, b = left[-1], right[-1]
            mesh.face(
                (
                    (side * a[0], a[1], a[2]),
                    (side * b[0], b[1], b[2]),
                    (0, b[1], b[2] + 0.025),
                    (0, a[1], a[2] + 0.025),
                ),
                roof,
                (0, 0, 1),
            )
    # Mullions follow the actual window belt instead of protruding past either end.
    for ring in rings[1:-1]:
        for side in (-1, 1):
            a, b = ring[2], ring[4]
            mesh.face(
                (
                    (side * (a[0] + 0.006), a[1] - 0.030, a[2]),
                    (side * (a[0] + 0.006), a[1] + 0.030, a[2]),
                    (side * (b[0] + 0.006), b[1] + 0.030, b[2]),
                    (side * (b[0] + 0.006), b[1] - 0.030, b[2]),
                ),
                pillars,
                (side, 0.0, 0.1),
            )
    for ring, outward in ((rings[0], -1), (rings[-1], 1)):
        for i, tint in enumerate(bands):
            a, b = ring[i], ring[i + 1]
            mesh.face((a, b, (-b[0], b[1], b[2]), (-a[0], a[1], a[2])), tint, (0, outward, 0.1))
        x, y, z = ring[-1]
        mesh.face(((x, y, z), (0, y, z + 0.025), (-x, y, z)), roof, (0, outward, 0))
        a, b = ring[2], ring[4]
        mesh.add_tube((0, a[1] + outward * 0.007, a[2]), (0, b[1] + outward * 0.007, b[2]), 0.019, pillars, 5)


def bench(mesh, x, y, z, width, depth, fabric):
    mesh.add_box(x, y, z, width * 0.86, depth * 0.84, 0.075, '987858')
    mesh.add_box(x, y, z + 0.075, width, depth, 0.072, fabric)
    mesh.add_box(x, y + depth * 0.39, z + 0.146, width, depth * 0.22, 0.102, fabric)


def _deck_socket(vessel, y, depth=0.0):
    """Seat an attachment below the sloped main deck at its footprint."""
    kind = vessel.item_type
    front, aft = y - depth * 0.5, y + depth * 0.5
    points = [front, aft, *(p for p, _, _ in vessel.hull_station_table(kind) if front < p < aft)]
    return 0.71 + min(vessel.hull_waterline(kind, p)[1] for p in points)


def _seat_base(vessel, x, y, z, width, depth):
    bottom = _deck_socket(vessel, y, depth)
    vessel.m.add_box(x, y, bottom, width, depth, z - bottom + 0.012, 'A49070')


def terrace(mesh, front, aft, width, z, shelter):
    """A rounded teak balcony, with stanchions down to the deck below."""
    edge = (
        (-0.88, front),
        (0.88, front),
        (1.0, front + 0.12),
        (1.0, aft - 0.22),
        (0.91, aft - 0.08),
        (0.72, aft),
        (-0.72, aft),
        (-0.91, aft - 0.08),
        (-1.0, aft - 0.22),
        (-1.0, front + 0.12),
    )
    underside = [(x * width, y, z) for x, y in edge]
    mesh.add_hull_prism(underside, [(x * width, y, z + 0.057) for x, y in edge], 'CFDAD5', 'AD8967')
    for s in (-1, 1):
        mesh.add_tube((s * width * 0.84, aft - 0.26, shelter), (s * width * 0.84, aft - 0.26, z), 0.031, '81979B', 7)
    rail = [(x * width * 0.95, y, z + 0.204) for x, y in edge[2:-1]]
    for x, y, top in rail:
        mesh.add_tube((x, y, z + 0.057), (x, y, top), 0.012, '95A7A8', 6)
    for a, b in zip(rail, rail[1:]):
        mesh.add_tube(a, b, 0.017, 'E6E4D6', 6)


def express_yacht(vessel):
    """Low enclosed express yacht, with a single hardtop over the cockpit."""
    mesh = vessel.m
    salon = (
        (-2.85, 0.54, 0.87, 1.22),
        (-2.20, 0.86, 0.84, 1.58),
        (-1.32, 1.01, 0.81, 1.72),
        (-0.38, 1.04, 0.80, 1.71),
        (0.68, 0.99, 0.79, 1.65),
        (1.72, 0.87, 0.79, 1.55),
    )
    glazed_house(mesh, salon, 'E9DECC', 'E4E2DD', ('3A3D3E', '466673'), rake=0.57, pillars='82938D')
    # Aft roof is supported at the cockpit corners and shades the rear seating.
    vessel.crowned_roof(0.0, 1.54, 1.56, 1.81, 1.57, 0.087, 'E0E4E2', 0.25)
    for s in (-1, 1):
        mesh.add_tube((s * 0.78, 2.38, _deck_socket(vessel, 2.38, 0.08)), (s * 0.77, 2.17, 1.56), 0.044, '536C72', 7)
        _seat_base(vessel, s * 0.66, 3.35, 0.84, 0.44, 0.47)
        bench(mesh, s * 0.66, 3.35, 0.84, 0.59, 0.63, 'E1C094')
        mesh.add_box(s * 0.35, -3.37, 0.96, 0.58, 1.07, 0.064, 'BAA18B')
        mesh.add_box(s * 0.35, -3.02, 1.023, 0.58, 0.24, 0.051, 'DDD1AC')
    _seat_base(vessel, 0.0, 2.97, 0.85, 0.27, 0.23)
    mesh.add_box(0.0, 2.97, 0.85, 0.66, 0.47, 0.12, '9F8464')
    mesh.add_box(0.0, -0.19, 1.697, 1.31, 1.04, 0.088, '6B6B68')


def flybridge_yacht(vessel):
    """Open flybridge and raised helm beneath a swept, freestanding bimini."""
    mesh = vessel.m
    salon = (
        (-2.80, 0.55, 0.85, 1.36),
        (-2.25, 0.78, 0.85, 1.53),
        (-1.62, 0.94, 0.80, 1.62),
        (-0.47, 0.99, 0.78, 1.65),
        (0.67, 0.96, 0.77, 1.62),
        (1.76, 0.89, 0.76, 1.54),
        (2.32, 0.82, 0.77, 1.48),
    )
    glazed_house(mesh, salon, 'EEE7D6', 'D9DEDF', ('3B3E3F', '49636B'), rake=0.42)
    vessel.crowned_roof(0, 0.29, 1.665, 1.80, 3.23, 0.050, 'B79C77', 0.23)
    wheel = ((-1.34, 0.53, 1.71, 1.79), (-1.10, 0.71, 1.71, 1.98), (-0.78, 0.74, 1.71, 2.04), (-0.45, 0.64, 1.71, 1.89))
    glazed_house(mesh, wheel, 'D7DFD7', '47646B', ('466772', '6D9398'), rake=0.10, pillars='537078')
    bench(mesh, -0.28, -0.35, 1.718, 0.42, 0.34, 'DDD7C4')
    bench(mesh, 0.25, 0.85, 1.718, 0.69, 0.46, 'D6BE9A')
    for s in (-1, 1):
        mesh.add_tube((s * 0.64, 0.84, 1.72), (s * 0.64, 0.32, 2.36), 0.050, 'D3DAD0', 7)
    vessel.crowned_roof(0, 0.08, 2.35, 1.62, 1.93, 0.079, '8B8B89', 0.23)
    _seat_base(vessel, 0.0, 3.35, 0.83, 0.91, 0.43)
    bench(mesh, 0.0, 3.35, 0.83, 1.15, 0.59, 'DDC4A5')
    for s in (-1, 1):
        mesh.add_box(s * 0.35, -3.48, 0.94, 0.55, 1.00, 0.07, 'B9AAA0')


def passenger_ferry(vessel):
    """Enclosed saloon below an open excursion deck and forward wheelhouse."""
    mesh = vessel.m
    cabin = (
        (-3.44, 0.78, 0.90, 1.61),
        (-3.02, 1.10, 0.88, 1.73),
        (-2.24, 1.24, 0.86, 1.77),
        (-1.35, 1.27, 0.85, 1.77),
        (-0.46, 1.27, 0.85, 1.77),
        (0.45, 1.27, 0.85, 1.77),
        (1.34, 1.26, 0.85, 1.77),
        (2.14, 1.22, 0.84, 1.76),
        (2.84, 1.16, 0.83, 1.73),
        (3.20, 1.03, 0.82, 1.68),
    )
    glazed_house(mesh, cabin, 'DADFCB', 'CAC7A6', ('353C3D', '61615F'), rake=0.32, pillars='E0DDC7')
    wheel = (
        (-2.49, 0.72, 1.75, 2.34),
        (-2.15, 0.99, 1.77, 2.46),
        (-1.54, 1.00, 1.77, 2.49),
        (-0.94, 0.97, 1.77, 2.46),
        (-0.61, 0.87, 1.77, 2.36),
    )
    glazed_house(mesh, wheel, 'DFE4D1', '9E9E9B', ('274B57', '4B6D75'), rake=-0.12)
    # The upper deck bears on the cambered saloon roof. Its edge carries the
    # full width of the safety posts and their mounting sockets.
    mesh.add_box(0, 1.20, 1.71, 2.02, 3.12, 0.14, 'B59D78')
    for y in (0.22, 0.84, 1.46, 2.08):
        for s in (-1, 1):
            bench(mesh, s * 0.48, y, 1.85, 0.57, 0.30, '828280')
    for s in (-1, 1):
        for y in (-0.30, 0.65, 1.65, 2.7):
            mesh.add_box(s * 0.953, y, 1.842, 0.075, 0.075, 0.031, '648681')
            mesh.add_tube((s * 0.953, y, 1.86), (s * 0.953, y, 2.16), 0.024, '849F9C', 6)
        mesh.add_tube((s * 0.953, -0.30, 2.16), (s * 0.953, 2.7, 2.16), 0.028, 'E2E0CC', 6)
    mesh.add_box(0, 3.70, 0.88, 1.66, 0.58, 0.13, 'A99C7C')
