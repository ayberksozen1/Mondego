"""Models of the yard staff: uniforms, worker meshes, props and names."""

import math
from functools import lru_cache

from panda3d.core import NodePath

from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.worker import _YardWorker
from yard_sim.scene.worker_clothing import uniform_torso
from yard_sim.scene.worker_head import paint_respirator, worker_head
from yard_sim.scene.worker_limbs import build_limbs


class _StaffModels:
    """Build the worker meshes and their props, and name the workers."""

    WORKER_UNIFORMS = {
        # Vest, helmet, and coveralls. Preserve role colors at silhouette scale.
        'hull': ('E78B43', 'EDB847', '354D61'),
        'laminate': ('62B9AE', 'EBF3E8', '285862'),
        'mechanical': ('528BB5', '86BFE0', '364F67'),
        'electrical': ('EACB54', 'F4E477', '414158'),
        'carpentry': ('93B969', 'B97D55', '465F53'),
        'safety': ('B6C958', 'F7ECD3', '3E555E'),
        'guard': ('4F667F', '536F8C', '3D4D62'),
        'naval_patrol': ('254B68', 'EDEEE3', '27394F'),
        'fire': ('BB583F', 'EDC75E', '303D45'),
        'theft': ('413F5A', '57516B', '424959'),
        'architect': ('DBE3D4', 'F9F2DF', '355875'),
        'visitor': ('B2BED9', 'F1DFC1', '6B5370'),
        'logistics': ('DCC451', 'E38953', '3F575E'),
        'construction': ('E59E4F', 'EEE1AE', '455970'),
        'trial': ('EE9651', 'F6ECD8', '34586D'),
        'captain': ('344759', 'F2EDE1', '334657'),
        'marine_engineer': ('476776', 'E3AC52', '3C5764'),
        'deckhand': ('52635A', 'AF623E', '4B625D'),
        'diver': ('33484D', '25353B', '334046'),
        'reporter': ('B66F54', '523D37', '474E60'),
        'camera_operator': ('4B848A', '594C42', '354A54'),
        'community_police': ('C6CA69', '384D68', '354961'),
    }

    def _worker_uniform(self, role, visual_style):
        key = role, visual_style
        if key not in self.workwear_templates:
            self.workwear_templates[key] = self._create_mesh(
                visual_style,
                civil=role in ('theft', 'reporter', 'camera_operator'),
                workwear_colors=self.WORKER_UNIFORMS[role],
                role=role,
            )
        return self.workwear_templates[key]

    @staticmethod
    def _create_mesh(i, civil=False, workwear_colors=None, role=None):
        safety_vest = (('6C889D', 'AA6958', '467B70', '957EA1') if civil else ('FE943F', 'D5DF50', 'FF8246', 'F1B83F'))[
            i
        ]
        helmet_color = (
            ('3D3026', '392926', '524035', '3E312E') if civil else ('F4B63D', 'F2EAD7', 'E9A832', 'F2E9CB')
        )[i]
        skin_color = ('BE875F', '936B55', 'BF926F', 'A87453')[i]
        coverall_fabric = safety_vest if civil else ('39576B', '426A71', '465D78', '37616A')[i]
        if workwear_colors:
            safety_vest, helmet_color, coverall_fabric = workwear_colors
        trousers_color = coverall_fabric if workwear_colors else '354F63'
        ref = (
            coverall_fabric
            if civil
            else {
                'architect': '6595A4',
                'visitor': 'F0E4BC',
                'trial': 'F6E4AF',
                'guard': 'A6B8C1',
                'fire': 'EBDF87',
                'naval_patrol': '8ABCC8',
                'captain': 'D0AA65',
                'marine_engineer': 'DDC789',
                'deckhand': 'EBDBAC',
                'diver': 'D5B752',
            }.get(role, 'F0EABE')
        )
        parts = {}

        def store_mesh_part(item_key, m):
            model_mount = NodePath(item_key)
            m.attach_mesh(model_mount, item_key)
            parts[item_key] = model_mount

        store_mesh_part(
            'jacket_mesh', uniform_torso(role, civil, safety_vest, coverall_fabric, trousers_color, ref, skin_color)
        )
        store_mesh_part('face_mesh', worker_head(i, civil, role, skin_color, helmet_color, ref))
        parts['hands'] = build_limbs(
            store_mesh_part, role, civil, skin_color, coverall_fabric, trousers_color, safety_vest, ref
        )
        return parts if civil or workwear_colors else parts | _StaffModels._create_props()

    @staticmethod
    @lru_cache(maxsize=1)
    def _create_props():
        parts = {}

        def store_mesh_part(item_key, mesh_builder):
            model_mount = NodePath(item_key)
            mesh_builder.attach_mesh(model_mount, item_key)
            parts[item_key] = model_mount

        m = _HarborMesh()
        m.add_box(0, 0, -0.105, 0.48, 0.29, 0.254, 'C99054')
        m.add_box(0, 0, 0.130, 0.49, 0.30, 0.034, 'DEB581')
        for x in (-0.184, 0.184):
            m.add_box(x, 0, -0.103, 0.029, 0.302, 0.259, '687975')
            m.add_box(x, 0.153, 0.078, 0.048, 0.022, 0.056, '465E63')
            m.add_tube((x * 0.565, 0, 0.171), (x * 0.565, 0, 0.206), 0.012, '465E63', 6)
        m.add_tube((-0.104, 0, 0.206), (0.104, 0, 0.206), 0.015, '465E63', 8)
        m.add_box(0, 0.153, -0.011, 0.118, 0.018, 0.076, 'F0DBA8')
        store_mesh_part('carried_crate', m)
        m = _HarborMesh()
        m.add_box(0.0, 0.0, -0.143, 0.34, 0.036, 0.286, '667771')
        m.add_box(0.0, 0.020, -0.126, 0.291, 0.012, 0.238, 'EADEBE')
        m.add_box(0.0, 0.030, 0.102, 0.126, 0.016, 0.040, '9DA99C')
        for z in (-0.084, -0.037, 0.010, 0.055):
            m.add_box(-0.016, 0.029, z, 0.183, 0.010, 0.008, '688785')
        store_mesh_part('clipboard_mesh', m)

        for name, shell, screen, thickness in (
            ('design_tablet', 'AFBFC1', '214B63', 0.026),
            ('rugged_tablet', '343E48', '355E55', 0.041),
        ):
            tablet = _HarborMesh()
            tablet.add_box(0.0, 0.0, -0.133, 0.358, thickness, 0.266, shell)
            tablet.add_box(0.0, thickness / 2.0, -0.122, 0.339, 0.010, 0.243, '1F303D')
            tablet.add_box(0.0, thickness / 2.0 + 0.007, -0.103, 0.293, 0.006, 0.204, screen)
            front = thickness / 2.0 + 0.012
            if name == 'design_tablet':
                for x in (-0.105, -0.052, 0.0, 0.052, 0.105):
                    tablet.add_box(x, front, -0.080, 0.003, 0.002, 0.151, '386C82')
                for z in (-0.077, -0.029, 0.019, 0.067):
                    tablet.add_box(0.0, front, z, 0.239, 0.002, 0.003, '386C82')
                plan = (
                    (-0.103, -0.057),
                    (0.086, -0.057),
                    (0.123, -0.020),
                    (0.056, 0.035),
                    (-0.084, 0.035),
                    (-0.103, -0.057),
                )
                for (x0, z0), (x1, z1) in zip(plan, plan[1:]):
                    tablet.add_tube((x0, front + 0.002, z0), (x1, front + 0.002, z1), 0.004, '83D2DE', 5)
            else:
                for x in (-0.165, 0.165):
                    for z in (-0.134, 0.101):
                        tablet.add_box(x, 0.0, z, 0.050, 0.062, 0.036, 'D49A48')
                for z in (-0.064, -0.014, 0.036):
                    tablet.add_box(-0.098, front, z, 0.019, 0.004, 0.015, 'B8E2AF')
                    tablet.add_box(0.016, front, z + 0.004, 0.146, 0.004, 0.008, 'BED9BF')
            store_mesh_part(name, tablet)

        wallet = _HarborMesh()
        wallet.add_box(0.0, 0.0, -0.197, 0.259, 0.066, 0.211, '6D483A')
        wallet.add_box(0.0, 0.040, -0.166, 0.238, 0.029, 0.168, '995E48')
        wallet.add_box(0.0, 0.057, -0.077, 0.063, 0.021, 0.032, 'CCB376')
        for x in (-0.081, 0.081):
            wallet.add_tube((x, 0.007, 0.008), (x, 0.007, 0.063), 0.013, '67443B', 7)
        wallet.add_tube((-0.081, 0.007, 0.063), (0.081, 0.007, 0.063), 0.014, '67443B', 7)
        store_mesh_part('document_wallet', wallet)
        m = _HarborMesh()
        for x in (-0.235, 0.235):
            for y in (-0.135, 0.135):
                m.add_tube((x, y, 0.031), (x, y, 0.704), 0.026, '61777A', 6)
                m.add_box(x, y, 0.005, 0.111, 0.094, 0.029, '394D55')
            m.add_tube((x, -0.135, 0.212), (x, 0.135, 0.212), 0.021, '61777A', 6)
        m.add_box(0, 0, 0.225, 0.476, 0.259, 0.031, '647F7D')
        m.add_box(0, 0, 0.740, 0.562, 0.336, 0.040, 'B39975')
        for y in (-0.154, 0.154):
            m.add_box(0, y, 0.717, 0.567, 0.037, 0.036, '48686D')
        m.add_box(-0.184, -0.037, 0.258, 0.176, 0.163, 0.096, 'A18459')
        m.add_box(-0.184, -0.037, 0.346, 0.177, 0.165, 0.026, 'CFA367')
        store_mesh_part('workbench_mesh', m)
        m = _HarborMesh()
        m.add_disc(0.052, 0.012, 0.022, 0.26, 0.176, '718182', 10)
        store_mesh_part('shadow_mesh', m)
        m = _HarborMesh()
        # A wraparound shell meets the helmet at the two hinge pins and covers the chin.
        outline = (
            (-0.111, 0.259),
            (0.111, 0.259),
            (0.153, 0.199),
            (0.142, 0.069),
            (0.085, -0.009),
            (-0.085, -0.009),
            (-0.142, 0.069),
            (-0.153, 0.199),
        )
        back = [(x, 0.072, z + 0.006) for x, z in outline]
        front = [(x * 0.85, 0.183, z) for x, z in outline]
        for i in range(len(front)):
            j = (i + 1) % len(front)
            m.face((back[i], back[j], front[j], front[i]), '374A50')
        m.face(front, '4C5F62')
        for side in (-1, 1):
            m.add_tube((side * 0.142, 0.066, 0.188), (side * 0.161, 0.066, 0.188), 0.028, 'BD995F', 8)
        m.add_box(0, 0.185, 0.126, 0.197, 0.025, 0.096, '25383E')
        m.add_box(0, 0.201, 0.141, 0.169, 0.010, 0.066, '3A7379')
        m.add_box(0, 0.208, 0.193, 0.165, 0.006, 0.010, '92B5A7')
        store_mesh_part('visor_mesh', m)
        store_mesh_part('paint_mask_mesh', paint_respirator())
        m = _HarborMesh()
        for j in range(8):
            a = j * 2.39996
            m.add_tube(
                (0, 0, 0),
                (0.19 * math.cos(a), 0.13 * math.sin(a), 0.075 + 0.045 * (j % 4)),
                0.010,
                'EAFBFF' if j % 3 == 0 else 'FFC66C',
                4,
                0.003,
            )
        m.add_box(0, 0, -0.017, 0.063, 0.057, 0.059, 'EBFCFF')
        store_mesh_part('weld_arc_mesh', m)
        m = _HarborMesh()
        m.add_tube((0, -0.045, 0.011), (0, 0.049, -0.003), 0.028, '344951', 8, 0.036)
        m.add_tube((0, 0.044, -0.003), (0, 0.096, -0.019), 0.023, 'D99B51', 8, 0.020)
        m.add_tube((0, 0.096, -0.019), (0, 0.137, -0.074), 0.016, 'B68D68', 8)
        m.add_tube((0, 0.127, -0.061), (0, 0.146, -0.090), 0.023, 'C6976D', 8, 0.015)
        m.add_tube((0, 0.146, -0.090), _YardWorker.TORCH_TIP, 0.006, 'D6D6B9', 6, 0.003)
        store_mesh_part('welding_torch', m)
        m = _HarborMesh()
        for x in (-0.10, 0.10):
            m.add_box(x, 0, 0.004, 0.194, 0.213, 0.034, '96AFB5')
        m.add_box(0, -0.006, 0.033, 0.044, 0.183, 0.055, '9DAFB3')
        m.add_box(-0.176, 0.082, 0.036, 0.052, 0.052, 0.043, 'AC875C')
        store_mesh_part('metal_plate', m)
        m = _HarborMesh()
        m.add_tube((0, 0, 0), (0, 0.106, -0.009), 0.018, 'B8AC7B', 6)
        m.add_tube((-0.09, 0.116, -0.012), (0.093, 0.116, -0.012), 0.042, 'D8CB98', 8)
        store_mesh_part('lamination_roller', m)
        m = _HarborMesh()
        m.add_box(0, 0.077, -0.046, 0.102, 0.164, 0.023, '977853')
        m.add_box(0, 0.077, -0.023, 0.098, 0.156, 0.036, 'B19167')
        m.add_tube((0, -0.013, 0.003), (0, 0.105, 0.003), 0.028, '52544C', 8)
        store_mesh_part('finishing_pad', m)
        m = _HarborMesh()
        for k, c in enumerate(('487C7E', '879B78', 'DACB95')):
            m.add_box(0, 0, k * 0.018, 0.40 - k * 0.045, 0.187 - k * 0.016, 0.017, c)
        m.add_tube((-0.14, 0, 0.077), (-0.014, 0, 0.077), 0.035, 'E4C877', 7)
        store_mesh_part('fabric_sheet', m)
        m = _HarborMesh()
        m.add_tube((0, -0.055, 0.007), (0, 0.065, -0.006), 0.021, 'E5A347', 8)
        m.add_tube((0, 0.063, -0.006), (0.008, 0.127, -0.020), 0.014, 'D15F4F', 8, 0.009)
        m.add_tube((0.008, 0.126, -0.020), (0.011, 0.154, -0.025), 0.006, 'D7DECF', 6, 0.003)
        store_mesh_part('test_probe', m)
        m = _HarborMesh()
        m.add_box(0, 0.015, 0.005, 0.36, 0.18, 0.064, '586B73')
        m.add_box(0, 0.080, 0.066, 0.36, 0.031, 0.173, 'A5B7AF')
        for k, c in enumerate(('D87754', 'D9B551', '689EAD', '7CAC78')):
            x = -0.135 + k * 0.082
            m.add_box(x, 0.056, 0.106, 0.050, 0.023, 0.052, c)
            m.add_tube((x, 0.046, 0.132), (x, 0.035, 0.132), 0.012, 'CAC9A6', 8)
            m.add_tube((x, 0.049, 0.104), (x - 0.008, -0.02, 0.08), 0.009, c, 4)
        store_mesh_part('electrical_panel', m)
        m = _HarborMesh()
        m.add_tube((0, -0.015, 0), (0, 0.15, 0.055), 0.021, '8CA3A8', 6)
        for s in (-1, 1):
            m.add_tube((0, 0.13, 0.045), (s * 0.029, 0.177, 0.055), 0.014, 'B2C1C2', 5)
        store_mesh_part('wrench_mesh', m)
        m = _HarborMesh()
        m.add_tube((-0.14, 0, 0.082), (0.11, 0, 0.082), 0.074, '649687', 8)
        m.add_tube((0.11, 0, 0.082), (0.20, 0, 0.082), 0.029, 'A6B4B6', 8)
        for x in (-0.10, -0.06, -0.02, 0.02):
            m.add_tube((x, 0, 0.082), (x + 0.012, 0, 0.082), 0.080, '7C9694', 8)
        m.add_box(0.068, -0.018, 0.132, 0.093, 0.083, 0.035, '536E71')
        m.add_tube((0.068, -0.018, 0.166), (0.068, -0.018, 0.194), 0.021, 'DDC48F', 6)
        store_mesh_part('motor', m)
        m = _HarborMesh()
        m.add_tube((0, -0.010, -0.041), (0, 0.012, 0.037), 0.020, 'B87849', 8)
        m.add_tube((0, 0.012, 0.037), (0, 0.068, 0.018), 0.015, 'A36A42', 7)
        m.add_tube((0, -0.010, -0.041), (0, 0.050, -0.059), 0.015, 'A36A42', 7)
        m.add_tube((0, 0.050, -0.059), (0, 0.068, 0.018), 0.014, '96623D', 7)
        # The blade tapers toward its nose. Each tooth has two visible faces.
        blade = ((0.058, 0.012), (0.287, -0.061), (0.282, -0.097), (0.051, -0.097))
        for side in (-1, 1):
            corners = [(side * 0.006, y, z) for y, z in blade]
            m.face(corners[::-1] if side > 0 else corners, 'AABABB')
        for i in range(len(blade)):
            (y0, z0), (y1, z1) = blade[i], blade[(i + 1) % len(blade)]
            m.face(((-0.006, y0, z0), (0.006, y0, z0), (0.006, y1, z1), (-0.006, y1, z1)), '8D9FA1')
        for k in range(11):
            y = 0.055 + 0.020 * k
            for side in (-1, 1):
                tooth = [
                    (side * 0.005, y, -0.096),
                    (side * 0.005, y + 0.009, -0.108),
                    (side * 0.005, y + 0.020, -0.096),
                ]
                m.face(tooth if side > 0 else tooth[::-1], '809397')
        store_mesh_part('hand_saw', m)
        m = _HarborMesh()
        m.add_box(0, 0, 0.015, 0.41, 0.174, 0.044, 'C59361')
        for y in (-0.052, 0, 0.052):
            m.add_box(0, y, 0.058, 0.39, 0.005, 0.004, 'A9784F')
        store_mesh_part('wood_board', m)
        m = _HarborMesh()
        m.add_tube((0, -0.015, -0.079), (0, 0.012, 0.014), 0.029, '576D72', 8)
        m.add_tube((0, 0.006, 0.016), (0, 0.133, 0.016), 0.029, '7C9E9C', 8)
        m.add_tube((0, 0.126, 0.014), (0, 0.170, 0.014), 0.036, 'BDC7AD', 8)
        m.add_tube((0, 0.053, 0.041), (0, 0.053, 0.131), 0.043, 'D6C794', 9, 0.039)
        store_mesh_part('spray_gun', m)
        m = _HarborMesh()
        m.add_box(0, 0, -0.002, 0.425, 0.185, 0.044, '546D73')
        for index, color in enumerate(('CCD1B1', 'A3BFAD', '5F9A92')):
            m.add_box(-0.132 + 0.133 * index, 0, 0.038, 0.135, 0.162, 0.016, color)
        for x in (-0.209, 0.209):
            m.add_tube((x, 0.092, 0.041), (x, 0.092, 0.139), 0.013, '9CA6A1', 6)
        m.add_tube((-0.21, 0.092, 0.136), (0.21, 0.092, 0.136), 0.012, '9CA6A1', 6)
        store_mesh_part('paint_sample_board', m)
        m = _HarborMesh()
        m.add_box(0.138, 0, 0.002, 0.18, 0.191, 0.077, '566B70')
        m.add_box(0.138, 0, 0.074, 0.18, 0.193, 0.026, 'CDD0B4')
        m.add_tube((0.135, -0.032, 0.100), (0.135, -0.032, 0.135), 0.021, 'C3A06B', 6)
        m.add_tube((-0.184, 0, 0.051), (0.025, 0, 0.051), 0.051, '778986', 8)
        m.add_tube((-0.193, 0, 0.051), (-0.157, 0, 0.051), 0.064, 'ACB4A4', 10)
        m.add_tube((-0.023, 0, 0.051), (0.038, 0, 0.051), 0.064, '92A7AA', 10)
        store_mesh_part('maintenance_assembly', m)
        m = _HarborMesh()
        m.add_tube((0, 0, 0.048), (0, 0, -0.274), 0.023, '566D72', 8)
        m.add_tube((0, -0.025, -0.302), (0, 0.025, -0.302), 0.119, 'F0A948', 12)
        for s in (-1, 1):
            m.add_tube((0, s * 0.022, -0.302), (0, s * 0.038, -0.302), 0.097, 'D96843', 12)
        store_mesh_part('signal_paddle', m)
        m = _HarborMesh()
        m.add_box(0, 0.071, -0.027, 0.041, 0.235, 0.029, 'B8C4B8')
        for y in (-0.030, 0.132):
            m.add_box(-0.054, y, -0.028, 0.116, 0.029, 0.031, 'B8C4B8')
        m.add_box(0, 0.066, -0.036, 0.070, 0.065, 0.044, '587273')
        m.add_box(0, 0.061, 0.006, 0.046, 0.036, 0.007, 'D3D7BA')
        # A turned shaft sits between the two jaws and extends into the other hand.
        m.add_tube((-0.242, 0.051, -0.018), (-0.039, 0.051, -0.018), 0.066, '8FA6AC', 12)
        m.add_tube((-0.245, 0.051, -0.018), (-0.222, 0.051, -0.018), 0.070, '566A70', 12)
        store_mesh_part('caliper_mesh', m)
        return parts

    _WORKER_GIVEN_NAMES = (
        'Leonor',
        'Duarte',
        'Rita',
        'Tiago',
        'Inês',
        'Hugo',
        'Lia',
        'Diogo',
        'Vera',
        'Rui',
        'Eva',
        'Tomé',
        'Lara',
        'Nuno',
        'Célia',
        'João',
        'Sara',
        'Ivo',
        'Filipa',
        'Luís',
    )

    _WORKER_SURNAMES = ('Vaz', 'Costa', 'Melo', 'Ramos', 'Amaro', 'Reis', 'Moura', 'Neves', 'Santos', 'Nobre')
