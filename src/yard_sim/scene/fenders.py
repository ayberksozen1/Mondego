"""Batched wall-mounted rubber fenders for the harbor's wet edges."""


def add_rubber_fender(mesh, x, y, base_z, *, facing, width, height, projection):
    """Place a rubber pad on a wall face, within the given clearances."""
    nx, ny = {'east': (1, 0), 'west': (-1, 0), 'south': (0, -1)}[facing]

    def point(across, depth, up):
        return (
            x + width * across * ny + projection * depth * nx,
            y - width * across * nx + projection * depth * ny,
            base_z + height * up,
        )

    def prism(profile, lower, upper, top, sides):
        foot = [point(u, v, lower) for u, v in profile]
        head = [point(u, v, upper) for u, v in profile]
        mesh.face(foot[::-1], top)
        mesh.face(head, top)
        for i, color in enumerate(sides):
            after = (i + 1) % len(profile)
            mesh.face((foot[i], foot[after], head[after], head[i]), color)

    # A thin galvanized backplate has recessed bolts above and below the pad.
    plate = ((-0.5, 0.0), (0.5, 0.0), (0.5, 0.24), (-0.5, 0.24))
    prism(plate, 0.0, 1.0, '6F817D', ('475C59', '62726D', '778986', '62726D'))
    for level in (0.056, 0.944):
        for side in (-0.30, 0.30):
            radius = min(width * 0.066, height * 0.045)
            mesh.add_tube(point(side, 0.24, level), point(side, 0.38, level), radius, 'A4A69A', 6)
    # The beveled rubber face stands proud of every steel fitting.
    pad = ((-0.45, 0.22), (0.45, 0.22), (0.45, 0.63), (0.29, 1.0), (-0.29, 1.0), (-0.45, 0.63))
    prism(pad, 0.105, 0.895, '435550', ('263635', '344746', '3A4B49', '263534', '334442', '30413F'))
    # Tip paint makes the working width readable while leaving the contact face bare.
    for level in (0.15, 0.81):
        for (u0, v0), (u1, v1) in (((0.450, 0.637), (0.310, 0.969)), ((-0.310, 0.969), (-0.450, 0.637))):
            mesh.face(
                (
                    point(u0, v0, level),
                    point(u1, v1, level),
                    point(u1, v1, level + 0.034),
                    point(u0, v0, level + 0.034),
                ),
                'C7A267',
            )
