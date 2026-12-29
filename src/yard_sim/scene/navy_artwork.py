"""Wheelhouses and role-specific deck fittings for the catalog display models."""

import math

from panda3d.core import Vec3


def wheelhouse(ship, y, length, width, z, height, skin, roof, *, raked=False):
    """Fit individual panes to the pitched facets and keep the roof stack datum."""
    m = ship.m
    half = width / 2
    front, aft = y - length / 2, y + length / 2
    cut = min(0.38, half * 0.42, length * 0.16)

    def ring(forward, rear, w, level):
        return (
            (-0.54 * w, forward, level),
            (0.54 * w, forward, level),
            (0.90 * w, forward + cut * 0.54, level),
            (w, forward + cut * 1.35, level),
            (w, rear - cut * 0.68, level),
            (0.82 * w, rear, level),
            (-0.82 * w, rear, level),
            (-w, rear - cut * 0.68, level),
            (-w, forward + cut * 1.35, level),
            (-0.90 * w, forward + cut * 0.54, level),
        )

    foot = ring(front, aft, 0.99 * half, z)
    sill = ring(front + 0.10, aft - 0.04, half, z + height * 0.43)
    head = ring(front + (0.32 if raked else 0.012), aft - 0.13, half * (0.81 if raked else 0.95), z + height * 0.87)
    eaves = ring(front + (0.34 if raked else -0.016), aft - 0.10, half * (0.82 if raked else 0.99), z + height)
    cap = ring(front + (0.43 if raked else 0.09), aft - 0.19, half * (0.75 if raked else 0.91), z + height + 0.12)
    m.add_hull_prism(foot, sill, skin)
    m.add_hull_prism(sill, head, skin)
    m.add_hull_prism(head, eaves, skin)
    m.add_hull_prism(eaves, cap, roof, roof)
    for i, a in enumerate(sill):
        j = (i + 1) % len(sill)
        b, c, d = sill[j], head[j], head[i]
        dx, dy = b[0] - a[0], b[1] - a[1]
        span = math.hypot(dx, dy)
        nx, ny = dy / span, -dx / span
        panels = max(1, round(span / 0.55))

        def pane_point(u, v):
            return (
                (a[0] * (1 - u) + b[0] * u) * (1 - v) + (d[0] * (1 - u) + c[0] * u) * v + 0.006 * nx,
                (a[1] * (1 - u) + b[1] * u) * (1 - v) + (d[1] * (1 - u) + c[1] * u) * v + 0.006 * ny,
                a[2] + (d[2] - a[2]) * v,
            )

        for cell in range(panels):
            lo, hi = (cell + 0.055) / panels, (cell + 0.945) / panels
            color = ('355F70', '406879', '315463')[(cell + i) % 3]
            m.face(
                (pane_point(lo, 0.10), pane_point(hi, 0.10), pane_point(hi, 0.88), pane_point(lo, 0.88)),
                color,
                (nx, ny, 0),
            )
            m.face(
                (pane_point(lo, 0.88), pane_point(hi, 0.88), pane_point(hi, 0.96), pane_point(lo, 0.96)),
                '81A3A6',
                (nx, ny, 0),
            )
    return z + height + 0.12


def deck_panel(ship, front, aft, half_width, color):
    # Sample the sheer and beam at each hull station inside the panel.
    ys = [front, *(row[0] for row in ship.hull_station_table(ship.item_type) if front < row[0] < aft), aft]
    edges = []
    for y in ys:
        width, sheer = ship.hull_waterline(ship.item_type, y)
        x = min(half_width, width * 0.91)
        edges.append(((-x, y, 0.734 + sheer), (x, y, 0.734 + sheer)))
    for (a, b), (d, c) in zip(edges, edges[1:]):
        ship.m.face((a, b, c, d), color, (0, 0, 1))


def cargo_saddles(ship, x, y, container_bottom, width, length):
    """Use two transverse seats to carry the flat container on the sheered deck."""
    for offset in (-0.34, 0.34):
        station = y + offset * length
        deck = 0.72 + ship.hull_waterline(ship.item_type, station)[1]
        bottom = min(deck - 0.008, container_bottom - 0.017)
        ship.m.add_box(x, station, bottom, width * 0.93, 0.092, container_bottom - bottom + 0.007, '536D73')


def boarding_boat(ship, x, y, z, length, width, collar):
    """Open rescue tender on two cradles; the recessed cockpit is visible from above."""
    m = ship.m
    for fore in (-0.24, 0.26):
        m.add_box(x, y + fore * length, z, width * 0.85, 0.10, 0.088, '60777A')
    outline = (
        (0.0, -0.50),
        (0.35, -0.42),
        (0.50, -0.22),
        (0.48, 0.37),
        (0.38, 0.48),
        (-0.38, 0.48),
        (-0.48, 0.37),
        (-0.50, -0.22),
        (-0.35, -0.42),
    )

    def ring(beam, span, top):
        return [(x + u * width * beam, y + v * length * span, top) for u, v in outline]

    keel = ring(0.65, 0.84, z + 0.078)
    outer, inner = ring(1.0, 1.0, z + width * 0.39), ring(0.68, 0.77, z + width * 0.40)
    bottom = ring(0.62, 0.70, z + width * 0.20)
    m.face(keel, '4E6064', (0, 0, -1))
    for i in range(len(outer)):
        j = (i + 1) % len(outer)
        outward = (outer[i][0] + outer[j][0] - 2 * x, outer[i][1] + outer[j][1] - 2 * y, 0)
        m.face((keel[i], keel[j], outer[j], outer[i]), collar, outward)
        m.face((outer[i], outer[j], inner[j], inner[i]), collar, (0, 0, 1))
        m.face((inner[i], inner[j], bottom[j], bottom[i]), '414E50', (0, 0, 1))
    m.face(bottom, '415E67', (0, 0, 1))
    for fore in (-0.13, 0.14):
        m.add_box(x, y + fore * length, z + width * 0.305, width * 0.60, 0.085, 0.044, 'C5B19A')
    m.add_box(x, y + 0.43 * length, z + width * 0.29, 0.16, 0.17, 0.15, '405659')


def vent_casing(ship, x, y, z, width, length, height, skin):
    foot = ship._beveled_outline_corners(x, y - length / 2, y + length / 2, width / 2, z, min(0.11, width * 0.20))
    cap = ship._beveled_outline_corners(
        x, y - length * 0.33, y + length * 0.43, width * 0.36, z + height, min(0.07, width * 0.15)
    )
    ship.m.add_hull_prism(foot, cap, skin, '435C65')
    for offset in (-0.16, 0.0, 0.16):
        ship.m.add_box(x, y + offset * length, z + height + 0.003, width * 0.48, 0.035, 0.014, '92A6A5')


def view_port(mesh, origin, normal, radius, rim):
    """Domed glazing and a concentric frame, aimed up slightly on observation craft."""
    axis = Vec3(*normal).normalized()
    u = axis.cross(Vec3(0, 0, 1)).normalized()
    v = axis.cross(u)
    anchor = Vec3(*origin)
    sides = 16
    rays = [u * math.cos(i * math.tau / sides) + v * math.sin(i * math.tau / sides) for i in range(sides)]
    # Connected rings share vertices around each material band; only the outer
    # lens closes the fitting. There are no buried caps between frame and glass.
    profile = ((-0.27, 1.0), (0.0, 0.97), (0.025, 0.80), (0.09, 0.75), (0.22, 0.56), (0.26, 0.45))
    for (d0, r0), (d1, r1), shade in zip(profile, profile[1:], (rim, rim, '243F50', '757573', 'AFADA8')):
        first = len(mesh.vertices)
        for ray in rays:
            n = (ray * (d1 - d0) + axis * (r0 - r1)).normalized()
            mesh.vertices.extend(
                (
                    (anchor + (axis * d0 + ray * r0) * radius, n, shade),
                    (anchor + (axis * d1 + ray * r1) * radius, n, shade),
                )
            )
        for i in range(sides):
            a = first + 2 * i
            b = first + 2 * ((i + 1) % sides)
            mesh.faces.extend(((a, b, b + 1), (a, b + 1, a + 1)))
    mesh.face([anchor + (axis * 0.26 + ray * 0.45) * radius for ray in rays], 'AFADA8', axis)
