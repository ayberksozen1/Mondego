"""Small clumps of maritime grass on undisturbed ground around the yard."""

from bisect import bisect_right
from math import cos, sin, sqrt, tau
from random import Random

from panda3d.core import GeomVertexRewriter, Vec3

from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.perimeter_planting import PLANTING_SITES

# Shaded bases and sunlit tips of rushes, fescue and occasional dry blades.
_LEAF_TONES = (
    ('889571', '9FAB84'),
    ('8E9A79', 'A7B18D'),
    ('85977C', '9CAD8F'),
    ('93987C', 'ABAD8B'),
    ('97977B', 'B3AD8A'),
)


def _add_tuft(mesh, rng, x, y, z, size, breeze, tone):
    angle = rng.uniform(0.0, tau)
    count = rng.randint(4, 7)
    for i in range(count):
        a = angle + (i + rng.uniform(-0.27, 0.27)) * tau / count
        dx, dy = cos(a), sin(a)
        reach = size * rng.uniform(0.40, 0.96)
        width = size * rng.uniform(0.078, 0.14)
        height = size * rng.uniform(0.55, 1.00)
        base_x, base_y = x + dx * width, y + dy * width
        drift_x = reach * dx + breeze[0] * size
        drift_y = reach * dy + breeze[1] * size
        mid_x, mid_y = base_x + 0.33 * drift_x, base_y + 0.33 * drift_y
        mid_z = z + 0.69 * height
        # A bent, tapering ribbon has a bright upper blade and darker sheath.
        cross_x, cross_y = -dy * width, dx * width
        left = (mid_x - 0.61 * cross_x, mid_y - 0.61 * cross_y, mid_z)
        right = (mid_x + 0.61 * cross_x, mid_y + 0.61 * cross_y, mid_z)
        base, tip = rng.choice(_LEAF_TONES) if rng.random() < 0.24 else tone
        mesh.face(((base_x + cross_x, base_y + cross_y, z), (base_x - cross_x, base_y - cross_y, z), left, right), base)
        mesh.face((right, left, (base_x + drift_x, base_y + drift_y, z + height)), tip)

    if rng.random() < 0.16:
        # A few flowering stems carry a small, feathered seed head above the leaves.
        dx, dy = cos(angle), sin(angle)
        head_x, head_y = x + 0.24 * size * dx, y + 0.24 * size * dy
        head_z = z + 1.12 * size
        cross_x, cross_y = -dy * size * 0.028, dx * size * 0.028
        mesh.face(((x - cross_x, y - cross_y, z), (x + cross_x, y + cross_y, z), (head_x, head_y, head_z)), 'A6A484')
        for side, depth in ((-1, 0.21), (1, 0.14), (-1, 0.07)):
            mesh.face(
                (
                    (head_x, head_y, head_z - depth * size),
                    (head_x - side * dy * 0.105 * size, head_y + side * dx * 0.105 * size, head_z),
                    (head_x + dx * 0.023 * size, head_y + dy * 0.023 * size, head_z + (0.10 - depth) * size),
                ),
                'BAB38F',
            )


def build_grass_tufts(parent, border, ground_z, public_road_y):
    """Build one fixed, opaque mesh on wild verges outside all buildable plots."""
    rng = Random(62173)
    mesh = _HarborMesh()
    trees = [site for tier in PLANTING_SITES for site in tier]

    # Leave space for the blades themselves at the fence, pavement and beach.
    # The eastern service lane is south of the public highway. Inland grass
    # north of the highway stays in the flat valley between the coastal hills.
    strips = (
        (-61.0, 10.8, 49.25, public_road_y - 3.55, 17),
        (-102.0, -64.0, 30.0, public_road_y - 3.55, 13),
        (59.0, 99.0, 32.0, public_road_y - 7.50, 11),
        (-57.0, 45.0, public_road_y + 3.48, public_road_y + 7.35, 18),
        (-55.0, 44.0, public_road_y + 7.35, public_road_y + 16.0, 9),
    )

    def land_edge(x):
        j = min(len(border) - 1, max(1, bisect_right(border, (x, float('inf')))))
        x0, y0 = border[j - 1]
        x1, y1 = border[j]
        return y0 + (y1 - y0) * (x - x0) / (x1 - x0)

    for x0, x1, y0, y1, patches in strips:
        for i in range(patches):
            # Jittered intervals leave irregular gaps without empty stretches.
            cx = x0 + (i + rng.random()) * (x1 - x0) / patches
            cy = rng.uniform(max(y0, land_edge(cx) + 0.80), y1)
            rx, ry = rng.uniform(1.1, 3.15), rng.uniform(0.55, 1.38)
            a = rng.uniform(0.0, tau)
            breeze = (0.11 + 0.09 * cos(a), 0.10 * sin(a))
            tone = rng.choice(_LEAF_TONES)
            size = rng.uniform(0.22, 0.40)
            for _ in range(rng.randint(4, 11)):
                distance, direction = sqrt(rng.random()), rng.uniform(0.0, tau)
                x = cx + rx * distance * cos(direction)
                y = cy + ry * distance * sin(direction)
                if not (x0 <= x <= x1 and y0 <= y <= y1 and y >= land_edge(x) + 0.70):
                    continue
                if any((x - tx) ** 2 + (y - ty) ** 2 < 0.87**2 for tx, ty in trees):
                    continue
                _add_tuft(mesh, rng, x, y, ground_z + 0.006, size * rng.uniform(0.79, 1.15), breeze, tone)
    grass = mesh.attach_mesh(parent, 'Coastal grass tufts')
    # Thin leaves transmit light. Blend their normals toward the meadow normal
    # so both sides share its daylight, while still responding to sun and lamps.
    vertices = grass.node().modifyGeom(0).modifyVertexData()
    normals = GeomVertexRewriter(vertices, 'normal')
    while not normals.isAtEnd():
        n = normals.getData3()
        normals.setData3(Vec3(n.x * 0.20, n.y * 0.20, 1.0).normalized())
    grass.setTwoSided(True)
    return grass
