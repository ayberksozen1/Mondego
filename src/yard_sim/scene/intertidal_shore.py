"""Fixed rock outcrops and shingle exposed by the harbor's existing tidal water plane."""

import random
from math import cos, sin, tau

from yard_sim.scene.geometry import _HarborMesh


def _outcrop(mesh, rng, x, y, length, width, bearing, crest):
    """A low fractured stone bedded in the shore, with a sloping crown."""
    n = rng.randrange(6, 9)
    shoulder, foot, crown = [], [], []
    c, s = cos(bearing), sin(bearing)

    def point(dx, dy, z):
        return x + c * dx - s * dy, y + s * dx + c * dy, z

    for i in range(n):
        angle = tau * (i + rng.uniform(-0.16, 0.16)) / n
        dx = length * cos(angle) * rng.uniform(0.83, 1.04)
        dy = width * sin(angle) * rng.uniform(0.83, 1.04)
        foot.append(point(dx * 0.98, dy * 0.98, -0.93))
        shoulder.append(point(dx, dy, crest - rng.uniform(0.14, 0.30)))
        crown.append(point(dx * 0.60 + 0.06 * length, dy * 0.62, crest - rng.uniform(0.02, 0.10)))
    peak = point(-length * 0.09, width * 0.14, crest)
    granite = rng.choice(('79786C', '8C887B', '857F70', '938D7C', '797B74'))
    for i in range(n):
        j = (i + 1) % n
        mesh.face((foot[i], foot[j], shoulder[j], shoulder[i]), '545D53')
        mesh.face((shoulder[i], shoulder[j], crown[j], crown[i]), granite)
        mesh.face((crown[i], crown[j], peak), granite)


def _beach(root, border, start_x, end_x, rng, name):
    """Continue the existing sandy bank below its toe onto a shallow gravel ramp."""
    edge = [(x, y - 3.0) for x, y in border if start_x <= x <= end_x]
    mesh = _HarborMesh()
    apron = []
    for index, (x, y) in enumerate(edge):
        # Taper the shelf into the bank at both ends.
        reach = min(1.0, index * 0.56, (len(edge) - 1 - index) * 0.56)
        apron.append((x, y - reach * rng.uniform(3.9, 5.1), -0.25 - 0.66 * reach))
    for (x, y), (x1, y1), a, b in zip(edge, edge[1:], apron, apron[1:]):
        if a[2] == -0.25:
            mesh.face((a, b, (x1, y1, -0.25)), '8D8973')
        elif b[2] == -0.25:
            mesh.face((a, b, (x, y, -0.25)), '8D8973')
        else:
            mesh.face((a, b, (x1, y1, -0.25), (x, y, -0.25)), '8D8973')
    for index, (x, y) in enumerate(edge[1:-1], 1):
        next_y = edge[index + 1][1]
        along = rng.uniform(-1.3, 1.8)
        bank_y = y + along * (next_y - y) / 6.0 - rng.uniform(1.7, 3.1)
        size = rng.uniform(0.82, 1.72)
        _outcrop(mesh, rng, x + along, bank_y, size, size * 0.67, rng.uniform(-0.65, 0.45), rng.uniform(-0.27, -0.08))
        # Smaller fragments fan out around the slab rather than following
        # the regular spacing of the coastline mesh.
        heading = rng.uniform(-2.2, -0.6)
        for _ in range(rng.randrange(2, 6)):
            angle = heading + rng.uniform(-1.40, 1.40)
            distance = rng.uniform(0.9, 2.45) * size
            radius = rng.uniform(0.27, 0.65) * size
            _outcrop(
                mesh,
                rng,
                x + along + distance * cos(angle),
                bank_y + distance * sin(angle),
                radius,
                radius * rng.uniform(0.5, 0.83),
                rng.uniform(-0.9, 0.9),
                rng.uniform(-0.45, -0.20),
            )
    mesh.attach_mesh(root, name)


def build_intertidal_shore(parent, coastline):
    root = parent.attachNewNode('Intertidal shore')
    rng = random.Random(7051)
    _beach(root, coastline, -96, -66, rng, 'West intertidal shore')
    _beach(root, coastline, 66, 90, rng, 'East intertidal shore')
    return root


def build_lighthouse_toe(mole):
    # The low spill of armor stone hugs the outside face of the original
    # lighthouse mole and is removed with it during the dry dock conversion.
    riprap = _HarborMesh()
    rng = random.Random(4712)
    for x, y, length, width, bearing, crest in (
        (35.15, -15.58, 1.10, 0.72, 0.24, -0.12),
        (36.27, -14.72, 1.10, 0.69, 0.78, -0.32),
        (35.79, -12.78, 1.41, 0.84, 0.83, -0.06),
        (36.67, -11.08, 1.10, 0.71, 0.99, -0.21),
        (35.70, -9.76, 1.42, 0.84, 0.81, 0.035),
        (36.58, -8.25, 0.84, 0.54, 0.39, -0.40),
        (35.79, -6.69, 1.25, 0.78, 1.10, -0.14),
        (35.34, -5.45, 0.78, 0.62, 0.34, -0.33),
        (35.82, -2.36, 1.30, 0.72, 1.24, -0.11),
        (36.45, -1.27, 0.85, 0.58, 0.74, -0.39),
    ):
        _outcrop(riprap, rng, x, y, length, width, bearing, crest)
    return riprap.attach_mesh(mole, 'Intertidal lighthouse toe')
