"""Project work rendering for the 3D harbor."""

from panda3d.core import NodePath

from yard_sim.catalogs.facilities import SUBMERSIBLES
from yard_sim.catalogs.vessels import MOTORLESS_BOATS
from yard_sim.scene.vessel_design import _NavalArchitecture
from yard_sim.scene.vessel_mesh import _VesselMesh


def _project_visual_phase(game, job):
    """Identify the work shown in the yard without changing the production stage."""
    if game.paint_outsource_pending(job):
        return 'offsite'
    stage = job['stage']
    if stage == 0 or (stage == 1 and job['location'] == 'slipway' and job['type'] not in MOTORLESS_BOATS):
        return 'assembly'
    if stage == 1:
        return 'machinery'
    if stage >= 3:
        return 'ready' if stage == 4 and game.spec_can_deliver(job) else 'acceptance'
    outfit = game.project_stages(job)[2]
    if outfit['materials'].get('coatings'):
        progress = job['progress'] / outfit['effort']
        # Builds are masked before fittings go on; refits get their finish after repairs.
        if (progress >= 0.5) == bool(job.get('refit')):
            return 'painting'
    return 'outfit'


class _ProjectWorkKit:
    """Small, staged equipment fits on the berth, including the narrow fingers."""

    PLATE_COLORS = {
        'steel': ('7A94A0', 'A7B8BB'),
        'aluminium': ('AEBFBB', 'D3D6C5'),
        'wood': ('B58056', 'D6A977'),
        'composite': ('CAE0D1', '9DBDB2'),
    }

    @staticmethod
    def _trestle(mesh, y, height, color='C89752'):
        for side in (-1, 1):
            mesh.add_tube((side * 0.257, y, 0.05), (side * 0.17, y, height), 0.044, color, 5)
            mesh.add_box(side * 0.257, y, 0.008, 0.125, 0.17, 0.048, '475B5E')
        mesh.add_box(0.0, y, height - 0.035, 0.52, 0.096, 0.073, color)

    @classmethod
    def create(cls, phase, variant):
        mesh = _VesselMesh()
        getattr(cls, phase)(mesh, variant)
        template = NodePath(f'{phase.title()} equipment template')
        mesh.attach_vessel_mesh(template, 'Worksite equipment')
        return template

    @classmethod
    def assembly(cls, mesh, material):
        skin, seam = cls.PLATE_COLORS[material]
        for y in (-0.64, 0.64):
            cls._trestle(mesh, y, 0.77)
        # A slanted rack holds unfinished shell sections. The visible lip shows each plate.
        for x in (-0.18, -0.05, 0.08):
            mesh.add_hull_prism(
                [(x - 0.03, -0.93, 0.35), (x + 0.014, -0.93, 0.35), (x + 0.014, 0.93, 0.35), (x - 0.03, 0.93, 0.35)],
                [(x + 0.105, -0.83, 1.05), (x + 0.149, -0.83, 1.05), (x + 0.149, 0.83, 1.05), (x + 0.105, 0.83, 1.05)],
                skin,
                seam,
            )
            mesh.add_tube((x + 0.14, -0.81, 1.058), (x + 0.14, 0.81, 1.058), 0.017, seam, 5)
        mesh.add_box(0.0, 1.03, 0.015, 0.56, 0.36, 0.085, '867F69')
        mesh.add_box(-0.03, 1.03, 0.10, 0.39, 0.25, 0.14, 'B5AAA0')

    @classmethod
    def machinery(cls, mesh, _motorized):
        # Keep the transfer frame beside the cart. The animated quay hoist moves the engine itself.
        for y in (-0.66, 0.54):
            cls._trestle(mesh, y, 0.44, '8A9895')
        for x in (-0.294, 0.294):
            mesh.add_box(x, -0.07, 0.39, 0.088, 1.38, 0.074, '5A7272')
            mesh.add_box(x, -0.75, 0.457, 0.104, 0.093, 0.102, 'C49C60')
        mesh.add_box(0.0, 1.13, 0.014, 0.53, 0.34, 0.28, '557786')
        mesh.add_box(0.0, 1.13, 0.293, 0.54, 0.355, 0.036, '82A7A8')

    @staticmethod
    def painting(mesh, _variant):
        # Used paint tins and folded sheets stay on the pier, away from the overspray.
        mesh.add_box(0.0, -0.25, 0.015, 0.55, 1.52, 0.10, '886C51')
        for x, y, height, color in (
            (-0.09, -0.7, 0.33, 'D7B85E'),
            (0.075, -0.25, 0.41, '5A90A3'),
            (-0.075, 0.17, 0.23, '6EA99C'),
        ):
            mesh.add_tube((x, y, 0.114), (x, y, 0.114 + height), 0.153, color, 10)
            mesh.add_tube((x, y, 0.108 + height), (x, y, 0.136 + height), 0.16, 'DFDFCC', 10)
            mesh.add_tube((x, y, 0.18), (x, y, 0.25), 0.155, 'F0E7CE', 10)
        for i, color in enumerate(('8DACA4', 'ACCBC1', 'DDE6D1')):
            mesh.add_box(0.0, 0.66, 0.014 + i * 0.077, 0.52 - i * 0.037, 0.73 - i * 0.052, 0.08, color)
        mesh.add_box(0.0, 0.64, 0.248, 0.46, 0.044, 0.015, 'C2A35D')
        mesh.add_box(0.132, 0.66, 0.248, 0.047, 0.63, 0.015, 'C2A35D')

    @staticmethod
    def outfit(mesh, uses_electrics):
        mesh.add_box(0.0, -0.38, 0.018, 0.56, 1.32, 0.115, '826D53')
        for y, radius in ((-0.59, 0.285), (0.012, 0.215)):
            if uses_electrics:
                mesh.add_tube((-0.19, y, radius + 0.132), (0.19, y, radius + 0.132), radius * 0.78, '3E5358', 12)
                for side in (-1, 1):
                    x = side * 0.19
                    mesh.add_tube((x, y, radius + 0.132), (x + side * 0.058, y, radius + 0.132), radius, 'DEA251', 12)
                    mesh.add_tube(
                        (x + side * 0.058, y, radius + 0.132),
                        (x + side * 0.085, y, radius + 0.132),
                        radius * 0.31,
                        '64766D',
                        8,
                    )
            else:
                mesh.add_box(0.0, y, 0.13, 0.45, 0.54, 0.27, 'BF956F')
                for x in (-0.16, 0.16):
                    mesh.add_box(x, y, 0.391, 0.053, 0.56, 0.045, 'DCC491')
        mesh.add_box(0.0, 0.80, 0.015, 0.55, 0.69, 0.34, '4F7785')
        mesh.add_box(0.0, 0.80, 0.342, 0.57, 0.71, 0.062, '93B6B2')
        for y in (0.53, 1.07):
            mesh.add_box(0.0, y, 0.391, 0.27, 0.07, 0.032, 'C2A765')

    @staticmethod
    def acceptance(mesh, _variant):
        for x, y in ((-0.24, -0.29), (0.24, -0.29), (0.0, 0.31)):
            mesh.add_tube((x, y, 0.018), (0.0, 0.0, 1.15), 0.039, 'D3B071', 6)
        mesh.add_tube((0.0, 0.0, 0.55), (0.0, 0.0, 1.32), 0.052, '6E8689', 8)
        mesh.add_box(0.0, 0.0, 1.16, 0.43, 0.31, 0.24, '72A7A6')
        mesh.add_tube((0.0, -0.23, 1.28), (0.0, -0.13, 1.28), 0.093, '4F6975', 10)
        mesh.add_tube((0.0, -0.248, 1.28), (0.0, -0.23, 1.28), 0.062, '94CBC9', 10)
        mesh.add_box(0.0, 0.02, 1.40, 0.31, 0.32, 0.065, 'E7C37D')
        mesh.add_box(0.0, 0.80, 0.012, 0.51, 0.66, 0.26, '3F6B73')
        mesh.add_box(0.0, 0.80, 0.27, 0.55, 0.69, 0.054, '97B4AA')
        mesh.add_box(0.0, 0.79, 0.327, 0.23, 0.08, 0.063, 'DAB064')

    CART_POSITION = {'assembly': 1.74, 'machinery': -0.10, 'painting': 1.66, 'outfit': 1.59}

    @staticmethod
    def cart_frame():
        mesh = _VesselMesh()
        for x in (-0.226, 0.226):
            mesh.add_box(x, 0.0, 0.115, 0.082, 0.82, 0.056, '4F6367')
            mesh.add_tube((x, 0.414, 0.18), (x, 0.414, 0.72), 0.027, 'B77843', 6)
            for y in (-0.316, 0.316):
                mesh.add_tube((x - 0.039, y, 0.087), (x + 0.039, y, 0.087), 0.085, '293A40', 10)
                mesh.add_tube((x - 0.042, y, 0.087), (x + 0.042, y, 0.087), 0.035, 'B0B3A2', 7)
        mesh.add_box(0.0, 0.0, 0.171, 0.56, 0.88, 0.066, 'BD8F50')
        mesh.add_box(0.0, 0.0, 0.236, 0.51, 0.76, 0.024, '6F766E')
        mesh.add_tube((-0.226, 0.414, 0.72), (0.226, 0.414, 0.72), 0.031, '465950', 7)
        node = NodePath('Low wheeled equipment cart')
        mesh.attach_vessel_mesh(node, 'Low frame, wheels and padded handle')
        return node

    @classmethod
    def cart_load(cls, phase, variant):
        mesh = _VesselMesh()
        if phase == 'assembly':
            skin, edge = cls.PLATE_COLORS[variant]
            height = 0.074 if variant == 'wood' else 0.035
            for index in range(3):
                x, z = (-0.035, 0.027, -0.009)[index], 0.260 + index * height
                mesh.add_box(x, -0.04, z, 0.43, 0.68, height, skin)
                mesh.add_box(x, -0.38, z, 0.44, 0.035, height, edge)
            mesh.add_box(-0.13, -0.04, 0.260 + 3 * height, 0.035, 0.70, 0.014, 'C99B59')
            mesh.add_box(0.13, -0.04, 0.260 + 3 * height, 0.035, 0.70, 0.014, 'C99B59')
        elif phase == 'machinery' and variant == 'canoe_paddles':
            # One shaped blade and a timber blank stay on the bench until the fittings go in.
            for x, length, wood in ((-0.109, 0.81, 'C89555'), (0.109, 0.96, 'DFBC82')):
                mesh.add_tube((x, -0.53, 0.305), (x, length - 0.53, 0.32), 0.028, wood, 8)
                mesh.add_box(x, length - 0.37, 0.296, 0.11, 0.35, 0.052, wood)
        elif phase == 'machinery' and variant:
            mesh.add_box(0.0, -0.06, 0.261, 0.46, 0.57, 0.26, '668C98')
            mesh.add_box(0.0, -0.06, 0.52, 0.32, 0.48, 0.09, 'B4BCAD')
            for y in (-0.24, -0.09, 0.06):
                mesh.add_tube((-0.245, y, 0.44), (0.245, y, 0.44), 0.078, '344F5B', 8)
            mesh.add_tube((0.0, 0.19, 0.42), (0.0, 0.34, 0.42), 0.127, '879C9B', 9)
            mesh.add_tube((0.0, 0.342, 0.42), (0.0, 0.40, 0.42), 0.043, 'C6BAAB', 8)
            mesh.add_box(0.0, -0.07, 0.610, 0.20, 0.037, 0.050, 'D1A263')
        elif phase == 'machinery':
            for x in (-0.146, 0.012, 0.159):
                mesh.add_tube((x, -0.32, 0.325), (x, 0.31, 0.392), 0.029, 'B99362', 6)
                mesh.add_box(x, -0.34, 0.310, 0.074, 0.17, 0.052, 'D2B481')
            mesh.add_box(0.11, 0.13, 0.266, 0.24, 0.33, 0.074, '7C9C9D')
        elif phase == 'painting':
            mesh.add_tube((0.0, -0.28, 0.415), (0.0, 0.25, 0.415), 0.146, '598F89', 12)
            for y in (-0.18, 0.17):
                mesh.add_tube((0.0, y - 0.034, 0.415), (0.0, y + 0.034, 0.415), 0.151, 'BCB59B', 10)
            mesh.add_box(0.0, -0.135, 0.542, 0.26, 0.31, 0.14, '485F62')
            mesh.add_tube((0.016, 0.13, 0.554), (0.016, 0.13, 0.65), 0.028, 'E3BE70', 7)
            mesh.add_tube((0.0, 0.24, 0.66), (0.0, 0.302, 0.66), 0.051, 'D7DDC4', 9)
            hose = (
                (0.14, 0.18, 0.42),
                (0.227, 0.26, 0.39),
                (0.249, 0.36, 0.305),
                (0.116, 0.37, 0.275),
                (0.069, 0.24, 0.274),
            )
            for first, last in zip(hose, hose[1:]):
                mesh.add_tube(first, last, 0.026, '333F46', 6)
        else:
            mesh.add_box(0.0, -0.06, 0.264, 0.45, 0.58, 0.34, '658793')
            mesh.add_box(0.0, -0.06, 0.602, 0.48, 0.61, 0.075, 'D7A552')
            for z in (0.30, 0.405, 0.51):
                mesh.add_box(0.0, -0.357, z, 0.37, 0.025, 0.082, 'A7BAAF')
                mesh.add_box(0.0, -0.375, z + 0.036, 0.151, 0.03, 0.028, '4A696B')
            for x in (-0.12, 0.13):
                mesh.add_box(x, 0.23, 0.663, 0.094, 0.24, 0.042, 'C8B78C')
        node = NodePath(f'{phase.title()} cart load')
        mesh.attach_vessel_mesh(node, 'Staged materials and tools')
        return node

    @staticmethod
    def cover(kind):
        architecture = _NavalArchitecture
        mesh = _VesselMesh()
        # Use the hull stations so canvas stays close to the curved plating.
        first, last = (-3.47, 2.44) if kind not in SUBMERSIBLES else (-2.11, 2.32)
        knots = {y for y, _, _ in architecture.hull_station_table(kind) if first < y < last}
        knots.update((first, last))
        edges = sorted(knots)
        folds = sorted(knots | {(a + b) / 2 for a, b in zip(edges, edges[1:])})
        center = architecture.TWIN_HULL_TYPES.get(kind, (0.0,))[0]
        sub_height, sub_center = {
            'navy_sub_25': (0.68, 0.05),
            'tourist_sub_16': (0.91, 0.10),
            'bathyscaphe_10': (0.72, 0.68),
        }.get(kind, (0.0, 0.0))
        for side in (-1, 1):
            bands = []
            for i, y in enumerate(folds):
                width, sheer = architecture.hull_waterline(kind, y)
                extra = 0.094 if i % 2 else 0.054
                if sub_height:
                    relative_radius = width / architecture.MODEL_PALETTE[kind][1]
                    row = [
                        (
                            side * (angle_x * width + extra),
                            y,
                            sub_center + angle_z * sub_height * relative_radius + 0.061,
                        )
                        for angle_x, angle_z in ((0.259, 0.966), (0.61, 0.793), (0.866, 0.50), (0.972, 0.235))
                    ]
                else:
                    row = [
                        (side * (center + width * ratio + extra), y, z + sheer)
                        for ratio, z in ((0.78, 0.788), (0.981, 0.758), (1.0, 0.548), (0.967, 0.18))
                    ]
                bands.append(row)
            for i, (a, b) in enumerate(zip(bands, bands[1:])):
                mesh.face((a[0], b[0], b[1], a[1]), ('DFEBD9', 'B9D3C8')[i % 2], (0, 0, 1))
                mesh.face((a[1], b[1], b[2], a[2]), ('D3E8DB', 'B1D1C6')[i % 2], (side, 0, 0.4))
                mesh.face((a[2], b[2], b[3], a[3]), ('BFD9CA', '9BBDB0')[i % 2], (side, 0, 0.2))
                for k in (0, 3):
                    mesh.add_tube(a[k], b[k], 0.018, 'E6B95E', 5)
            for row in (bands[0], bands[-1]):
                for a, b in zip(row, row[1:]):
                    mesh.add_tube(a, b, 0.024, 'D7A34E', 5)
        template = NodePath('Hull masking template')
        mesh.attach_vessel_mesh(template, 'Pleated canvas and masking tape')
        template.setScale(architecture.MODEL_PALETTE[kind][0] / 10)
        return template
