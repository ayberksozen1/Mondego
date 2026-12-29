"""Geometry rendering for the 3D harbor."""

import math

from panda3d.core import (
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
)


def _harbor_color(color_value):
    if isinstance(color_value, str):
        color_value = color_value.lstrip('#')
        return tuple(int(color_value[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return color_value


def _harbor_vector(a, b):
    return tuple(y - x for x, y in zip(a, b))


def _harbor_cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _harbor_unit_vector(a):
    length = math.sqrt(sum(v * v for v in a)) or 1.0
    return tuple(v / length for v in a)


class _HarborMesh:
    "Batch opaque surfaces with per-face color and normals."

    def __init__(self):
        self.faces = []

    def face(self, mesh_points, color_value):
        self.faces.append((mesh_points, _harbor_color(color_value)))

    def add_box(self, x, y, z, a, b, h, color_value, *, top_spacing=None):
        # Use the part's base as the vertical reference.
        x0, x1, y0, y1 = x - a / 2, x + a / 2, y - b / 2, y + b / 2
        p = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
        q = [(u, v, z + h) for u, v, _ in p]
        if top_spacing is None:
            self.face(q, color_value)
        else:
            # Local lights need interior samples on broad, otherwise flat paved slabs.
            cols, rows = max(1, math.ceil(a / top_spacing)), max(1, math.ceil(b / top_spacing))
            for col in range(cols):
                left, right = x0 + a * col / cols, x0 + a * (col + 1) / cols
                for row in range(rows):
                    front, back = y0 + b * row / rows, y0 + b * (row + 1) / rows
                    self.face(
                        [(left, front, z + h), (right, front, z + h), (right, back, z + h), (left, back, z + h)],
                        color_value,
                    )
        for i in range(4):
            k = (i + 1) % 4
            self.face([p[i], p[k], q[k], q[i]], color_value)
        self.face(p[::-1], color_value)

    def add_tube(self, a, b, tube_radius, color_value, tube_sides=6, tip_radius=None):
        direction_vector = _harbor_unit_vector(_harbor_vector(a, b))
        axis = (0, 0, 1) if abs(direction_vector[2]) < 0.9 else (1, 0, 0)
        u = _harbor_unit_vector(_harbor_cross(direction_vector, axis))
        v = _harbor_cross(direction_vector, u)
        cross_section_rings = []
        for p, r in ((a, tube_radius), (b, tube_radius if tip_radius is None else tip_radius)):
            mesh_ring = []
            for i in range(tube_sides):
                rotation_angle = math.tau * i / tube_sides
                ca, sa = r * math.cos(rotation_angle), r * math.sin(rotation_angle)
                mesh_ring.append(tuple(p[k] + ca * u[k] + sa * v[k] for k in range(3)))
            cross_section_rings.append(mesh_ring)
        base, top_offset = cross_section_rings
        self.face(base[::-1], color_value)
        self.face(top_offset, color_value)
        for i in range(tube_sides):
            j = (i + 1) % tube_sides
            self.face([base[i], base[j], top_offset[j], top_offset[i]], color_value)

    def add_disc(self, x, y, z, rx, ry, color_value, tube_sides=16):
        self.face(
            [
                (x + rx * math.cos(math.tau * i / tube_sides), y + ry * math.sin(math.tau * i / tube_sides), z)
                for i in range(tube_sides)
            ],
            color_value,
        )

    def attach_mesh(self, parent_node, display_name, *, smooth_vertices=(), smooth_triangles=()):
        data = GeomVertexData(display_name, GeomVertexFormat.getV3n3c4(), Geom.UHStatic)
        data.setNumRows(sum(len(p) for p, _ in self.faces) + len(smooth_vertices))
        vw = GeomVertexWriter(data, 'vertex')
        nw = GeomVertexWriter(data, 'normal')
        cw = GeomVertexWriter(data, 'color')
        prim = GeomTriangles(Geom.UHStatic)
        # Large water or quay meshes may require 32-bit indices.
        if data.getNumRows() > 65000:
            prim.setIndexType(Geom.NTUint32)
        base = 0
        for points, rgb in self.faces:
            normal = _harbor_unit_vector(
                _harbor_cross(_harbor_vector(points[0], points[1]), _harbor_vector(points[0], points[2]))
            )
            for anchor_point in points:
                vw.addData3f(*anchor_point)
                nw.addData3f(*normal)
                cw.addData4f(*rgb, 1)
            for j in range(1, len(points) - 1):
                prim.addVertices(base, base + j, base + j + 1)
            base += len(points)
        for point, normal, rgb in smooth_vertices:
            vw.addData3f(*point)
            nw.addData3f(*normal)
            cw.addData4f(*rgb, 1)
        for a, b, c in smooth_triangles:
            prim.addVertices(base + a, base + b, base + c)
        mesh = Geom(data)
        mesh.addPrimitive(prim)
        node = GeomNode(display_name)
        node.addGeom(mesh)
        self.faces.clear()
        return parent_node.attachNewNode(node)


def blend_course_heading(start, end, amount):
    """Interpolate a vessel heading along the shorter rotation."""
    return start + ((end - start + 180.0) % 360.0 - 180.0) * amount
