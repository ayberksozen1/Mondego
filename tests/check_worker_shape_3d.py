"""Verify the curved people rendered in the harbor and contact between their boots and the quay."""

import argparse
from pathlib import Path

from panda3d.core import GeomVertexReader

from check_worker_tools_3d import _staff
from verify import TESTS, load_game


def triangles_of(part):
    for path in part.findAllMatches('**/+GeomNode'):
        for geometry in path.node().getGeoms():
            data = geometry.getVertexData()
            vertices = GeomVertexReader(data, 'vertex')
            normals = GeomVertexReader(data, 'normal')
            points = [vertices.getData3f() for _ in range(data.getNumRows())]
            directions = [normals.getData3f() for _ in range(data.getNumRows())]
            for primitive in geometry.getPrimitives():
                triangles = primitive.decompose()
                for face in range(triangles.getNumPrimitives()):
                    start = triangles.getPrimitiveStart(face)
                    a, b, c = (triangles.getVertex(start + k) for k in range(3))
                    yield (points[a], points[b], points[c]), (directions[a], directions[b], directions[c])


def curved_surface_fraction(part):
    curved_area = total_area = 0.0
    for (a, b, c), (u, v, w) in triangles_of(part):
        cross = (b - a).cross(c - a)
        area = cross.length() / 2
        if area < 1e-9:
            continue
        total_area += area
        # Interpolated normals shift across a rounded face. Flat panels retain one normal.
        if min(u.dot(v), v.dot(w), w.dot(u)) < 0.999:
            assert cross.dot(u + v + w) > 0, (part, 'Curved surface faces inward', a)
            curved_area += area
    assert total_area > 0, ('Empty body part', part)
    return curved_area / total_area


def cross_section(part, height):
    """Measure width and depth at a height along the actual mesh edges."""
    crossings = []
    for (a, b, c), _ in triangles_of(part):
        for start, end in ((a, b), (b, c), (c, a)):
            if min(start.z, end.z) < height <= max(start.z, end.z):
                crossings.append(start + (end - start) * ((height - start.z) / (end.z - start.z)))
    assert crossings, ('Empty cross section', part, height)
    return tuple(max(p[i] for p in crossings) - min(p[i] for p in crossings) for i in (0, 1))


def check(module):
    staff = _staff(module)
    required = ('face_mesh', 'jacket_mesh', 'sleeve_mesh', 'forearm', 'trousers', 'boot_mesh')
    for role, parts in (
        ('yard worker', staff.part_templates[0]),
        ('engineer', staff._worker_uniform('architect', 1)),
        ('welder', staff._worker_uniform('hull', 2)),
        ('civilian', staff._create_mesh(3, civil=True)),
    ):
        for key in required:
            fraction = curved_surface_fraction(parts[key])
            assert fraction > 0.20, (role, key, 'Insufficient curved surface area', round(fraction, 3))
        for relaxed, gripping in parts['hands']:
            for hand in (relaxed, gripping):
                assert curved_surface_fraction(hand) > 0.20, (role, 'Faceted palm or glove', hand)

    jacket = staff.part_templates[0]['jacket_mesh']
    waist_width, _ = cross_section(jacket, 0.148)
    chest_width, chest_depth = cross_section(jacket, 0.400)
    assert chest_width > 1.08 * waist_width and chest_width > 1.15 * chest_depth, (
        'Lost the tapered torso silhouette',
        waist_width,
        chest_width,
        chest_depth,
    )

    person = staff._create_crew_member('mechanical', 0, spawn=(0.0, 0.0))
    for task in ('walk_pose', 'evacuate_pose'):
        for frame in range(60):
            person.pose_worker(1 / 30, frame / 30, True, task)
            soles = [knee.getTightBounds(person.object_node)[0].z for _, knee in person.leg_joints]
            # At least one boot supports the body, even when the other is swinging.
            assert abs(min(soles)) < 0.035, (task, frame, 'Boot lost contact with the quay', soles)
    print('PASS curved staff uniforms, faces and limbs, with grounded walking and running boots')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src/mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
