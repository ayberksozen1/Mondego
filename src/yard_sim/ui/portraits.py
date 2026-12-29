"""Render worker portraits from the 3D worker mesh."""

from panda3d.core import (
    DepthTestAttrib,
    DepthWriteAttrib,
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
    Mat3,
    Mat4,
    TransformState,
    Vec3,
)


def _mesh_worker_portrait(person):
    """Project the actual character's colored meshes into a static HUD portrait."""
    from panda3d.core import GeomVertexReader

    # The models face +Y. A raised, three-quarter view shows the helmet and PPE.
    camera = Vec3(0.38, 1.0, 0.26)
    camera.normalize()
    right = camera.cross(Vec3(0.0, 0.0, 1.0))
    right.normalize()
    up = right.cross(camera)
    sun = Vec3(-0.58, 0.86, 0.92)
    sun.normalize()

    size = person.object_node.getScale()
    body_scale = Mat4.scaleMat(size)
    parts = person.part_templates
    head = Mat4.translateMat(person.head_joint.getPos())
    meshes = [(parts['jacket_mesh'], Mat4.identMat()), (parts['face_mesh'], head)]
    # Use a neutral pose for the cached card, with the forearms clear of the vest.
    for arm, (shoulder, elbow) in enumerate(person.arm_joints):
        side = -1 if arm == 0 else 1
        upper = TransformState.makePosHpr(shoulder.getPos(), Vec3(0.0, 5.0, -side * 10.0)).getMat()
        lower = TransformState.makePosHpr(elbow.getPos(), Vec3(0.0, 18.0, 0.0)).getMat() * upper
        meshes.extend(((parts['sleeve_mesh'], upper), (parts['forearm'], lower), (parts['hands'][arm][0], lower)))
    stripe = getattr(person, 'employment_marker', None)
    if person.category_pick and stripe is not None and not stripe.isEmpty():
        meshes.append((stripe, head))

    triangles = []
    for root, pose in meshes:
        paths = (root,) if isinstance(root.node(), GeomNode) else root.findAllMatches('**/+GeomNode')
        for path in paths:
            transform = path.getMat(root) * pose * body_scale
            normal_transform = Mat3()
            normal_transform.invertTransposeFrom(transform.getUpper3())
            for geometry in path.node().getGeoms():
                source = geometry.getVertexData()
                vertices = GeomVertexReader(source, 'vertex')
                colors = GeomVertexReader(source, 'color')
                normals = GeomVertexReader(source, 'normal')
                count = source.getNumRows()
                points = []
                vertex_colors = []
                for _ in range(count):
                    point = transform.xformPoint(vertices.getData3f())
                    normal = normal_transform.xform(normals.getData3f()).normalized()
                    color = colors.getData4f()
                    light = 0.72 + 0.30 * max(0.0, normal.dot(sun))
                    points.append((right.dot(point), up.dot(point), camera.dot(point)))
                    vertex_colors.append(tuple(min(1.0, color[i] * light) for i in range(3)))
                for primitive in geometry.getPrimitives():
                    for face in range(primitive.getNumPrimitives()):
                        begin = primitive.getPrimitiveStart(face)
                        a, b, c = (primitive.getVertex(begin + i) for i in range(3))
                        ax, ay, _ = points[a]
                        bx, by, _ = points[b]
                        cx, cy, _ = points[c]
                        # The projected axes are right and up. Front faces wind clockwise here,
                        # including faces near the silhouette whose corner normals face away.
                        if (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) >= 0.0:
                            continue
                        triangles.append(
                            ((points[a], points[b], points[c]), (vertex_colors[a], vertex_colors[b], vertex_colors[c]))
                        )
    sx = [point[0] for points, _ in triangles for point in points]
    sy = [point[1] for points, _ in triangles for point in points]
    center_x, center_y = (min(sx) + max(sx)) / 2, (min(sy) + max(sy)) / 2
    # Keep padding around the helmet and hands inside the 84 × 114 card.
    scale = min(0.89 / (max(sx) - min(sx)), 0.89 * 114 / (84 * (max(sy) - min(sy))))
    data = GeomVertexData('Worker portrait', GeomVertexFormat.getV3c4(), Geom.UHStatic)
    vertices, colors = GeomVertexWriter(data, 'vertex'), GeomVertexWriter(data, 'color')
    faces = GeomTriangles(Geom.UHStatic)
    for i, (points, shades) in enumerate(triangles):
        for (x, y, depth), color in zip(points, shades):
            # The HUD camera looks along +Y and has a ±1000 depth range.
            # Keep enough depth precision for the thin PPE over the jacket.
            vertices.addData3f(0.50 + (x - center_x) * scale, -100.0 * depth, -0.50 + (y - center_y) * scale * 84 / 114)
            colors.addData4f(*color, 1.0)
        faces.addVertices(3 * i, 3 * i + 1, 3 * i + 2)
    geometry = Geom(data)
    geometry.addPrimitive(faces)
    node = GeomNode('Crew portrait')
    node.addGeom(geometry)
    node.setAttrib(DepthTestAttrib.make(DepthTestAttrib.MLessEqual))
    node.setAttrib(DepthWriteAttrib.make(DepthWriteAttrib.MOn))
    return node
