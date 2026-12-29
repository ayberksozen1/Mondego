"""Vessel mesh rendering for the 3D harbor."""

import math

from panda3d.core import (
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
    Vec3,
)


class _VesselMesh:
    "Draw the hull and its fittings in one draw call."

    def __init__(self):
        self.vertices = []
        self.faces = []

    def face(self, mesh_points, color_value, exterior=None):
        mesh_points = [Vec3(*p) for p in mesh_points]
        normal = (mesh_points[1] - mesh_points[0]).cross(mesh_points[2] - mesh_points[0])
        if normal.lengthSquared() < 1e-12:
            return
        normal.normalize()
        if exterior is not None and normal.dot(Vec3(*exterior)) < 0:
            mesh_points.reverse()
            normal = -normal
        index = len(self.vertices)
        self.vertices.extend((p, normal, color_value) for p in mesh_points)
        self.faces.extend((index, index + i, index + i + 1) for i in range(1, len(mesh_points) - 1))

    def add_hull_prism(self, base, top_offset, color_value, cap_face=None):
        center = sum((Vec3(*p) for p in base), Vec3(0)) / len(base)
        self.face(base, color_value, (0, 0, -1))
        self.face(top_offset, cap_face or color_value, (0, 0, 1))
        for i in range(len(base)):
            j = (i + 1) % len(base)
            exterior = (Vec3(*base[i]) + Vec3(*base[j])) * 0.5 - center
            self.face((base[i], base[j], top_offset[j], top_offset[i]), color_value, exterior)

    def add_strake(self, stations, color, outward):
        """Share longitudinal normals along a hull panel, leaving the chines sharp."""
        rails = [(Vec3(*low), Vec3(*high)) for low, high in stations]
        normals = []
        facing = Vec3(*outward)
        first = len(self.vertices)
        for i, ((a, d), (b, c)) in enumerate(zip(rails, rails[1:])):
            normal = (c - a).cross(d - b)
            normal.normalize()
            j = first + 2 * i
            if normal.dot(facing) < 0:
                normal = -normal
                self.faces.extend(((j + 1, j + 3, j + 2), (j + 1, j + 2, j)))
            else:
                self.faces.extend(((j, j + 2, j + 3), (j, j + 3, j + 1)))
            normals.append(normal)
        for i, (low, high) in enumerate(rails):
            normal = normals[max(0, i - 1)] + normals[min(i, len(normals) - 1)]
            normal.normalize()
            self.vertices.extend(((low, normal, color), (high, normal, color)))

    @staticmethod
    def rounded_corners(x, front, aft, half, z, radius):
        radius = min(radius, half * 0.85, (aft - front) * 0.38)
        # Three short arcs at each corner with long straight sides between them.
        arc = ((0.0, -1.0), (0.5, -0.8660254), (0.8660254, -0.5), (1.0, 0.0))
        points = []
        for cx, cy in (
            (half - radius, front + radius),
            (half - radius, aft - radius),
            (-half + radius, aft - radius),
            (-half + radius, front + radius),
        ):
            points.extend((x + cx + radius * dx, cy + radius * dy, z) for dx, dy in arc)
            arc = tuple((-dy, dx) for dx, dy in arc)
        return points

    def add_crowned_roof(self, x, y, z, width, length, height, color, cut=0.17):
        # A shallow tapered crown and radiused corners leave a clear roof edge at game scale.
        half = width * 0.5
        front, aft = y - length * 0.5, y + length * 0.5
        base = self.rounded_corners(x, front, aft, half, z, cut)
        rim = self.rounded_corners(x, front, aft, half, z + height * 0.43, cut)
        crown = self.rounded_corners(x, front + 0.087, aft - 0.082, half * 0.865, z + height, cut * 0.85)
        self.add_hull_prism(base, rim, color)
        self.add_hull_prism(rim, crown, color)

    def add_box(self, x, y, z, width_value, model_length, height_value, color_value):
        base = [
            (x + dx * width_value / 2, y + dy * model_length / 2, z) for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))
        ]
        self.add_hull_prism(base, [(a, b, z + height_value) for a, b, _ in base], color_value)

    def add_tube(self, a, b, tube_radius, color_value, tube_sides=6, taper_radius=None):
        a, b = Vec3(*a), Vec3(*b)
        axis = b - a
        if axis.lengthSquared() < 1e-9:
            return
        axis.normalize()
        u = axis.cross(Vec3(0, 0, 1) if abs(axis.z) < 0.88 else Vec3(1, 0, 0))
        u.normalize()
        v = axis.cross(u)
        ring_directions = [
            u * math.cos(2 * math.pi * i / tube_sides) + v * math.sin(2 * math.pi * i / tube_sides)
            for i in range(tube_sides)
        ]
        base = [a + p * tube_radius for p in ring_directions]
        top_offset = [b + p * (tube_radius if taper_radius is None else taper_radius) for p in ring_directions]
        for i in range(tube_sides):
            j = (i + 1) % tube_sides
            self.face(
                (base[i], base[j], top_offset[j], top_offset[i]), color_value, ring_directions[i] + ring_directions[j]
            )
        self.face(base, color_value, -axis)
        self.face(top_offset, color_value, axis)

    def attach_vessel_mesh(self, parent_node, display_name):
        data = GeomVertexData(display_name, GeomVertexFormat.getV3n3c4(), Geom.UHStatic)
        data.setNumRows(len(self.vertices))
        pos = GeomVertexWriter(data, 'vertex')
        norm = GeomVertexWriter(data, 'normal')
        colors = GeomVertexWriter(data, 'color')
        drawing_palette = {}
        for anchor_point, normal, color_value in self.vertices:
            if color_value not in drawing_palette:
                drawing_palette[color_value] = tuple(int(color_value[i : i + 2], 16) / 255 for i in (0, 2, 4))
            pos.addData3(anchor_point)
            norm.addData3(normal)
            colors.addData4(*drawing_palette[color_value], 1)
        tris = GeomTriangles(Geom.UHStatic)
        for a, b, c in self.faces:
            tris.addVertices(a, b, c)
        geom = Geom(data)
        geom.addPrimitive(tris)
        mesh_node = GeomNode(display_name)
        mesh_node.addGeom(geom)
        return parent_node.attachNewNode(mesh_node)
