"""Bottlenose dolphin with a hinged tail stock and a separate surface ripple."""

from bisect import bisect_right
from math import cos, pi, sin, sqrt, tau

from panda3d.core import (
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
    TransparencyAttrib,
    Vec3,
)

from yard_sim.scene.vessel_mesh import _VesselMesh

# Y runs from tail to beak. Each section gives half-width, center height,
# height above center, and depth below center. The step down from the melon
# forms the bottlenose profile even in a small side-on view.
_BODY = (
    (-0.94, 0.054, -0.047, 0.090, 0.079),
    (-0.80, 0.099, -0.029, 0.141, 0.129),
    (-0.60, 0.148, -0.006, 0.190, 0.158),
    (-0.39, 0.224, 0.015, 0.243, 0.211),
    (-0.12, 0.288, 0.035, 0.291, 0.258),
    (0.15, 0.314, 0.043, 0.304, 0.278),
    (0.39, 0.300, 0.049, 0.280, 0.270),
    (0.59, 0.265, 0.050, 0.262, 0.245),
    (0.75, 0.236, 0.054, 0.270, 0.206),
    (0.89, 0.210, 0.064, 0.238, 0.169),
    (1.000, 0.171, 0.067, 0.175, 0.137),
    (1.057, 0.140, 0.061, 0.092, 0.102),
    (1.092, 0.110, 0.057, 0.058, 0.079),
    (1.230, 0.091, 0.060, 0.045, 0.059),
    (1.378, 0.067, 0.070, 0.034, 0.044),
    (1.441, 0.045, 0.077, 0.028, 0.034),
    (1.467, 0.017, 0.083, 0.018, 0.019),
)
_STATIONS = tuple(s[0] for s in _BODY)
_TAIL_HINGE = (0.0, -0.72, -0.02)


def _skin(mesh, sections):
    count = 18
    rings = []
    for y, width, z, upper, lower in sections:
        ring = []
        for i in range(count):
            angle = tau * i / count
            h = sin(angle)
            ring.append(Vec3(width * cos(angle), y, z + h * (upper if h > 0 else lower)))
        rings.append(ring)
    first = len(mesh.vertices)
    for k, ring in enumerate(rings):
        for i, point in enumerate(ring):
            around = ring[(i + 1) % count] - ring[(i - 1) % count]
            along = rings[min(k + 1, len(rings) - 1)][i] - rings[max(0, k - 1)][i]
            normal = along.cross(around).normalized()
            elevation = sin(tau * i / count)
            if elevation > 0.72:
                tone = '63747D'
            elif elevation > 0.15:
                tone = '7D8D94'
            elif elevation > -0.35:
                tone = '95A3A6'
            elif elevation > -0.8:
                tone = 'B7C0BD'
            else:
                tone = 'D0D1C7'
            mesh.vertices.append((point, normal, tone))
            if k + 1 < len(rings):
                a, b = first + k * count + i, first + k * count + (i + 1) % count
                mesh.faces.extend(((a, a + count, b + count), (a, b + count, b)))
    mesh.face(rings[0], '889699', (0.0, -1.0, 0.0))
    mesh.face(rings[-1], 'A1ACAB', (0.0, 1.0, 0.0))


def _side_surface(y, z):
    i = max(1, min(len(_BODY) - 1, bisect_right(_STATIONS, y)))
    a, b = _BODY[i - 1], _BODY[i]
    t = (y - a[0]) / (b[0] - a[0])
    width, center, upper, lower = (lo + t * (hi - lo) for lo, hi in zip(a[1:], b[1:]))
    return width * sqrt(max(0.0, 1.0 - ((z - center) / (upper if z > center else lower)) ** 2))


def _face_details(mesh, side):
    # The eye sits just behind the melon. The groove follows the actual jaw
    # surface all the way along the tapering beak.
    def surface(y, z, lift=0.002):
        return (side * (_side_surface(y, z) + lift), y, z)

    eye_y, eye_z = 0.692, 0.101
    for ry, rz, lift, tone in ((0.043, 0.026, 0.004, '69787B'), (0.032, 0.018, 0.006, '303B3E')):
        eye = [surface(eye_y + ry * cos(tau * i / 12), eye_z + rz * sin(tau * i / 12), lift) for i in range(12)]
        mesh.face(eye, tone, (side, 0.0, 0.0))
    points = (
        (0.808, 0.035, 0.002),
        (0.891, 0.012, 0.007),
        (1.00, -0.002, 0.008),
        (1.057, 0.001, 0.008),
        (1.092, 0.015, 0.007),
        (1.230, 0.038, 0.006),
        (1.378, 0.058, 0.004),
        (1.441, 0.074, 0.002),
    )
    for (y, z, w), (ny, nz, nw) in zip(points, points[1:]):
        mesh.face(
            (surface(y, z - w), surface(ny, nz - nw), surface(ny, nz + nw), surface(y, z + w)),
            '667577',
            (side, 0.0, 0.0),
        )


def _flipper(mesh, side, sections, top, bottom):
    rings = []
    for span, front, back, z, thick in sections:
        x = side * span
        mid = front - 0.34 * (front - back)
        rings.append(((x, front, z), (x, mid, z + thick), (x, back, z), (x, mid, z - thick)))
    for a, b in zip(rings, rings[1:]):
        for i in range(4):
            j = (i + 1) % 4
            upper = i < 2
            mesh.face((a[i], b[i], b[j], a[j]), top if upper else bottom, (0.0, 0.0, 1.0 if upper else -1.0))
    mesh.face(rings[-1], top, (side, 0.0, 0.0))


def _dorsal_fin(mesh):
    rings = []
    # The leading edge sweeps back; the concave trailing edge turns forward
    # below the tip. This separates the silhouette from a straight triangle.
    for z, front, back, thick in (
        (0.16, 0.135, -0.54, 0.083),
        (0.285, 0.080, -0.49, 0.066),
        (0.405, -0.009, -0.380, 0.047),
        (0.535, -0.129, -0.335, 0.032),
        (0.633, -0.246, -0.352, 0.020),
        (0.695, -0.347, -0.386, 0.009),
        (0.702, -0.395, -0.402, 0.002),
    ):
        mid = front - 0.36 * (front - back)
        rings.append(((0.0, front, z), (thick, mid, z), (0.0, back, z), (-thick, mid, z)))
    for a, b in zip(rings, rings[1:]):
        for i in range(4):
            j = (i + 1) % 4
            mesh.face(
                (a[i], b[i], b[j], a[j]), '657781' if i in (0, 3) else '5E707A', (1.0 if i < 2 else -1.0, 0.0, 0.0)
            )
    mesh.face(rings[-1], '687A82', (0.0, 0.0, 1.0))


def build_dolphin(parent):
    """Return a +Y-facing adult and the local pitch joint for its flukes."""
    root = parent.attachNewNode('Bottlenose dolphin')
    body = _VesselMesh()
    _skin(body, _BODY)
    _dorsal_fin(body)
    for side in (-1, 1):
        _face_details(body, side)
        _flipper(
            body,
            side,
            (
                (0.212, 0.55, 0.22, -0.064, 0.044),
                (0.295, 0.51, 0.19, -0.11, 0.042),
                (0.44, 0.365, 0.095, -0.182, 0.031),
                (0.569, 0.185, 0.002, -0.239, 0.024),
                (0.646, 0.043, -0.050, -0.265, 0.013),
                (0.667, -0.048, -0.062, -0.269, 0.003),
            ),
            '76868D',
            '9FAAA8',
        )

    # A shallow crescent lies on the crown directly behind the melon.
    def rim(angle, depth):
        x = 0.041 * cos(angle)
        y = 0.556 + depth * sin(angle)
        return (x, y, 0.318 + 0.007 * (0.556 - y) / 0.034 - 0.0014 * (x / 0.041) ** 2)

    for i in range(7):
        a, b = pi * i / 7, pi * (i + 1) / 7
        body.face((rim(a, 0.022), rim(b, 0.022), rim(b, 0.037), rim(a, 0.037)), '4F6065', (0.0, 0.0, 1.0))
    body.attach_vessel_mesh(root, 'Countershaded body, melon and fins')

    tail = root.attachNewNode('Tail stock and flukes')
    tail.setPos(*_TAIL_HINGE)
    stock = _VesselMesh()
    # Joint surfaces overlap inside the body throughout the swimming stroke.
    _skin(
        stock,
        (
            (-0.647, 0.080, -0.099, 0.041, 0.045),
            (-0.56, 0.087, -0.088, 0.071, 0.075),
            (-0.40, 0.065, -0.076, 0.105, 0.108),
            (-0.23, 0.072, -0.057, 0.128, 0.120),
            (-0.090, 0.090, -0.028, 0.137, 0.129),
            (0.040, 0.102, -0.012, 0.133, 0.119),
            (0.13, 0.072, 0.000, 0.097, 0.083),
        ),
    )
    for side in (-1, 1):
        _flipper(
            stock,
            side,
            (
                (0.000, -0.453, -0.653, -0.111, 0.024),
                (0.084, -0.472, -0.746, -0.099, 0.041),
                (0.226, -0.531, -0.845, -0.084, 0.043),
                (0.368, -0.635, -0.885, -0.083, 0.035),
                (0.476, -0.731, -0.888, -0.097, 0.025),
                (0.550, -0.832, -0.905, -0.119, 0.014),
                (0.577, -0.901, -0.914, -0.130, 0.003),
            ),
            '6D8089',
            '9AA8AA',
        )
    stock.attach_vessel_mesh(tail, 'Peduncle and notched horizontal flukes')
    return root, tail


def build_surfacing_trace(parent):
    """A pair of broken water creases. Position in XY independently of body roll."""
    data = GeomVertexData('Surfacing ripples', GeomVertexFormat.getV3c4(), Geom.UHStatic)
    pos, color = GeomVertexWriter(data, 'vertex'), GeomVertexWriter(data, 'color')
    tris = GeomTriangles(Geom.UHStatic)
    for side in (-1, 1):
        for x, y, spread, run in ((0.20, 0.74, 0.36, 1.52), (0.53, -0.78, 0.16, 0.53)):
            first = pos.getWriteRow()
            for i in range(10):
                t = i / 9
                envelope = sin(pi * t) ** 0.68
                width = 0.023 * envelope
                px = x + spread * (1.0 - (1.0 - t) ** 1.9)
                py = y - run * t + (0.07 if side < 0 else 0.0)
                for edge in (-1, 1):
                    pos.addData3(side * px + edge * width, py, 0.012)
                    color.addData4(0.77, 0.85, 0.85, 0.62 * envelope)
                if i:
                    a = first + 2 * i
                    tris.addVertices(a - 2, a, a + 1)
                    tris.addVertices(a - 2, a + 1, a - 1)
    geom = Geom(data)
    geom.addPrimitive(tris)
    n = GeomNode('Dolphin surface trace')
    n.addGeom(geom)
    trace = parent.attachNewNode(n)
    trace.setLightOff(1)
    trace.setTransparency(TransparencyAttrib.MAlpha)
    trace.setDepthWrite(False)
    return trace
