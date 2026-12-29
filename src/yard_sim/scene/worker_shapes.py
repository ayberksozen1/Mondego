"""Indexed surfaces for character models, batched with their flat uniform details."""

import math
from functools import lru_cache

from yard_sim.scene.geometry import _harbor_color, _harbor_unit_vector, _HarborMesh


@lru_cache(maxsize=32)
def _circle(sides):
    return tuple((math.cos(math.tau * i / sides), math.sin(math.tau * i / sides)) for i in range(sides))


class WorkerMesh(_HarborMesh):
    def __init__(self):
        super().__init__()
        self._vertices = []
        self._triangles = []

    def _vertex(self, point, normal, rgb):
        index = len(self._vertices)
        self._vertices.append((point, normal, rgb))
        return index

    def _join(self, lower, upper):
        if len(lower) == 1:
            for i, current in enumerate(upper):
                self._triangles.append((lower[0], upper[(i + 1) % len(upper)], current))
        elif len(upper) == 1:
            for i, current in enumerate(lower):
                self._triangles.append((current, lower[(i + 1) % len(lower)], upper[0]))
        else:
            for i, current in enumerate(lower):
                j = (i + 1) % len(lower)
                self._triangles.extend(((current, lower[j], upper[j]), (current, upper[j], upper[i])))

    def profile(self, rows, color, sides=12):
        """Loft horizontal ellipses (z, x, y, x radius, y radius) from bottom to top."""
        rgb = _harbor_color(color)
        rows = tuple(rows)
        previous = None
        for k, (z, x, y, rx, ry) in enumerate(rows):
            low, high = rows[max(0, k - 1)], rows[min(k + 1, len(rows) - 1)]
            dz, dx, dy, drx, dry = (b - a for a, b in zip(low, high))
            if rx == ry == 0:
                ring = [self._vertex((x, y, z), (0.0, 0.0, -1.0 if k == 0 else 1.0), rgb)]
            else:
                ring = []
                for c, s in _circle(sides):
                    point = (x + rx * c, y + ry * s, z)
                    # Tangents around and up the surface include taper and any shifted joint centres.
                    normal = _harbor_unit_vector(
                        (ry * c * dz, rx * s * dz, -rx * s * (dy + dry * s) - ry * c * (dx + drx * c))
                    )
                    ring.append(self._vertex(point, normal, rgb))
                if k == 0 or k == len(rows) - 1:
                    cap = [self._vertices[i][0] for i in ring]
                    self.face(cap[::-1] if k == 0 else cap, rgb)
            if previous is not None:
                self._join(previous, ring)
            previous = ring

    def oval(self, center, radii, color, sides=10):
        """Closed ellipsoid with analytical normals and a single vertex at each pole."""
        x, y, z = center
        rx, ry, rz = radii
        rgb = _harbor_color(color)
        lower = [self._vertex((x, y, z - rz), (0.0, 0.0, -1.0), rgb)]
        bands = max(4, (sides + 1) // 2)
        for i in range(1, bands):
            angle = math.pi * i / bands - math.pi / 2
            width, height = math.cos(angle), math.sin(angle)
            ring = []
            for c, s in _circle(sides):
                point = (x + rx * width * c, y + ry * width * s, z + rz * height)
                normal = _harbor_unit_vector((width * c / rx, width * s / ry, height / rz))
                ring.append(self._vertex(point, normal, rgb))
            self._join(lower, ring)
            lower = ring
        self._join(lower, [self._vertex((x, y, z + rz), (0.0, 0.0, 1.0), rgb)])

    def attach_mesh(self, parent_node, display_name):
        node = super().attach_mesh(
            parent_node, display_name, smooth_vertices=self._vertices, smooth_triangles=self._triangles
        )
        self._vertices.clear()
        self._triangles.clear()
        return node
