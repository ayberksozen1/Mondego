"""Trees planted on the landward edge of the shipyard."""

from math import cos, sin, tau

from panda3d.core import NodePath

from yard_sim.scene.geometry import _HarborMesh

# The first row occupies the grass between the north fence and public road.
# The extension turns at the western boundary and follows the utility shore
# beyond the largest dry dock, clear of the service road and both gates. The
# third planting fills gaps between trees and adds depth to both end groves.
PLANTING_SITES = (
    (
        (-43.9, 51.4),
        (-38.3, 52.1),
        (-32.4, 51.5),
        (-26.5, 51.9),
        (-20.7, 51.3),
        (-14.9, 52.0),
        (-8.9, 51.4),
        (-3.1, 52.0),
        (2.6, 51.3),
        (8.5, 51.8),
    ),
    (
        (-49.5, 52.0),
        (-55.1, 51.5),
        (-60.4, 51.7),
        (-59.3, 46.2),
        (-59.4, 40.4),
        (-59.1, 35.2),
        (60.0, 41.6),
        (59.8, 47.2),
        (65.8, 44.3),
        (66.1, 49.0),
    ),
    (
        (-58.0, 53.1),
        (-52.3, 50.4),
        (-46.8, 53.2),
        (-41.1, 50.4),
        (-35.4, 53.25),
        (-29.45, 50.35),
        (-23.6, 53.2),
        (-17.8, 50.35),
        (-11.9, 53.3),
        (-6.0, 50.35),
        (-0.25, 53.25),
        (5.55, 50.35),
        (-63.7, 53.15),
        (-66.9, 49.5),
        (-63.5, 46.6),
        (-63.8, 42.2),
        (-63.2, 38.2),
        (-63.8, 34.3),
        (62.95, 40.95),
        (63.05, 45.55),
        (62.9, 49.05),
        (68.9, 42.05),
        (69.9, 46.8),
        (73.3, 49.0),
    ),
)


def _leaf_cluster(mesh, x, y, z, width, depth, height, twist, shades):
    """Irregular overlapping crowns with an open, shaded underside."""
    count = 8
    outline = [1.0 + 0.085 * cos(3 * tau * i / count + twist) for i in range(count)]
    previous = None
    for ring, (elevation, radius) in enumerate(((-0.80, 0.36), (-0.36, 0.93), (0.28, 1.0), (0.76, 0.62))):
        points = []
        for i, bulge in enumerate(outline):
            angle = tau * i / count + twist + 0.085 * ring
            points.append(
                (
                    x + width * radius * bulge * cos(angle),
                    y + depth * radius * bulge * sin(angle),
                    z + height * (elevation + 0.05 * sin(2 * angle)),
                )
            )
        if previous is None:
            mesh.face(points[::-1], shades[0])
        else:
            for i in range(count):
                j = (i + 1) % count
                mesh.face((previous[i], previous[j], points[j], points[i]), shades[ring - 1])
        previous = points
    apex = (x + 0.10 * width, y - 0.07 * depth, z + height)
    for i in range(count):
        mesh.face((previous[i], previous[(i + 1) % count], apex), shades[-1])


def _tree_template(parent, pine):
    mesh = _HarborMesh()
    bark = '75644F' if pine else '807361'
    crown_z = 3.50 if pine else 2.85
    shades = ('4C6958', '5C7D61', '78906C', '879B71') if pine else ('506D5E', '688571', '7F997E', '94A98D')
    mesh.add_tube((0.0, 0.0, 0.0), (0.0, 0.0, 1.62), 0.14, bark, 7, 0.115)
    mesh.add_tube((0.0, 0.0, 1.61), (0.14, 0.06, crown_z), 0.116, bark, 7, 0.043)
    for i, reach in enumerate((0.77, 0.62, 0.68)):
        angle = tau * i / 3 + 0.27
        x, y = reach * cos(angle), reach * sin(angle)
        z = crown_z + (0.10, -0.11, 0.13)[i]
        fork = (0.07 + x * 0.62, y * 0.60, z - 0.58)
        mesh.add_tube((0.07, 0.0, 1.56 + i * 0.16), fork, 0.081, bark, 6, 0.055)
        mesh.add_tube(fork, (x, y, z), 0.055, bark, 6, 0.029)
        _leaf_cluster(mesh, x, y, z, 0.84, 0.71, 0.66 if pine else 0.90, angle, shades)
    _leaf_cluster(mesh, 0.10, 0.05, crown_z + 0.42, 0.94, 0.72, 0.64 if pine else 0.89, 0.22, shades)
    return mesh.attach_mesh(parent, 'Coastal pine' if pine else 'Evergreen oak')


def _cypress_template(parent):
    mesh = _HarborMesh()
    mesh.add_tube((0.0, 0.0, 0.0), (0.0, 0.0, 2.85), 0.115, '756752', 7, 0.055)
    shades = ('405D55', '506B58', '617E65', '7F9472')
    # Taper the dense evergreen crown to a single leader.
    for z, width, height, twist in (
        (1.74, 0.66, 1.03, 0.14),
        (2.43, 0.64, 0.94, 0.46),
        (3.08, 0.50, 0.85, 0.27),
        (3.66, 0.32, 0.76, 0.50),
    ):
        _leaf_cluster(mesh, 0.0, 0.0, z, width, width * 0.91, height, twist, shades)
    return mesh.attach_mesh(parent, 'Mediterranean cypress')


class PerimeterPlanting:
    def __init__(self, parent, ground):
        self.root = parent.attachNewNode('Perimeter planting')
        self.groups = []
        self.trees = []
        self.growth = [None] * len(PLANTING_SITES)
        self.last_state = None
        mesh_library = NodePath('Planting prototypes')
        oak = _tree_template(mesh_library, pine=False)
        pine = _tree_template(mesh_library, pine=True)
        cypress = _cypress_template(mesh_library)
        for tier, sites in enumerate(PLANTING_SITES):
            group = self.root.attachNewNode(f'Planting tier {tier + 1}')
            self.groups.append(group)
            trees = []
            soil = _HarborMesh()
            for index, (x, y) in enumerate(sites):
                soil.add_disc(x, y, ground + 0.024, 0.52, 0.47, '99866C', 11)
                root = group.attachNewNode('Planted tree')
                root.setPos(x, y, ground)
                root.setH((index * 79 + tier * 55) % 360)
                size = (0.92, 1.07, 0.98, 1.02, 0.90)[index % 5]
                tree_model = pine if (index + tier) % 3 == 0 else oak
                if tier == 2 and index % 2 == 1:
                    tree_model = cypress
                tree_model.instanceTo(root)
                trees.append((root, size))
            soil.attach_mesh(group, 'Planting beds')
            self.trees.append(trees)
            group.hide()

    def update(self, game):
        state = (game.day, tuple(game.planting_days))
        if state == self.last_state:
            return
        self.last_state = state
        for tier, (group, trees) in enumerate(zip(self.groups, self.trees), start=1):
            growth = game.planting_growth(tier) if tier <= len(game.planting_days) else None
            if growth == self.growth[tier - 1]:
                continue
            self.growth[tier - 1] = growth
            if growth is None:
                group.hide()
                continue
            # A planted sapling is just over a metre tall; its crown fills out
            # as it establishes. Scale at the root so soil and spacing stay put.
            spread, height = 0.19 + 0.81 * growth, 0.30 + 0.70 * growth
            for tree, size in trees:
                tree.setScale(size * spread, size * spread, size * height)
            group.show()
