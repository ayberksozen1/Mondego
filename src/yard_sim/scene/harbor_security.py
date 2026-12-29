"""Security gate, fences and cameras around the yard."""

import math

from yard_sim.resources import localized_text
from yard_sim.scene.geometry import _HarborMesh


class _HarborSecurity:
    """Build the security facilities: gatehouse, fence lines and cameras."""

    def _build_security_facilities(self):
        self.security_booth = self.scene_root_node.attachNewNode('Security booth')
        # Put the entry checkpoint on the verge, clear of trucks and the container stacks.
        x, y, z = self.ENTRANCE_ROAD_X + 3.96, 36.0, self.SHORE_GROUND_HEIGHT
        front = y - 1.16
        booth = _HarborMesh()
        booth.add_box(x, y, z, 3.48, 3.05, 0.28, 'B8B8A4')
        booth.add_box(x, y, z + 0.28, 3.14, 2.32, 2.64, 'BCB5A5')
        booth.add_box(x, y, z + 2.92, 3.45, 2.74, 0.24, '767A74')
        booth.add_box(x, front - 0.22, z + 2.94, 3.43, 0.075, 0.14, 'D4A250')
        for offset in (-1.02, 0.0, 1.02):
            booth.add_box(x + offset, front - 0.025, z + 1.27, 0.94, 0.08, 1.12, '283F49')
            booth.add_box(x + offset, front - 0.072, z + 1.35, 0.80, 0.024, 0.94, '87BCC2')
            booth.add_box(x + offset, front - 0.089, z + 2.03, 0.78, 0.013, 0.17, 'BDD7CB')
        for side in (-1, 1):
            booth.add_box(x + side * 1.59, y, z + 1.3, 0.07, 1.84, 1.08, '283F49')
            booth.add_box(x + side * 1.63, y, z + 1.37, 0.031, 1.69, 0.91, '8FBEC0')
            booth.add_box(x + side * 1.65, y, z + 1.35, 0.039, 0.073, 1.0, '474D49')
        booth.add_box(x + 0.44, y + 1.185, z + 0.28, 0.96, 0.09, 2.14, '5B605A')
        booth.add_box(x + 0.76, y + 1.243, z + 1.23, 0.14, 0.04, 0.067, 'DACCAC')
        booth.add_box(x, front - 0.071, z + 2.43, 2.70, 0.11, 0.37, '444A45')
        booth.attach_mesh(self.security_booth, 'Glazed security booth')
        self.facility_lighting.mount(self.security_booth, (x + 1.39, front, z + 2.84))
        self._add_scene_text(
            localized_text('yard_scene.visual_surveillance.text_line.1'),
            (x, front - 0.139, z + 2.52),
            0.27,
            'F3E9CA',
            parent_node=self.security_booth,
        )
        self.guardhouse_upgrade = self.security_booth.attachNewNode('Guardhouse upgrade')
        upgraded = _HarborMesh()
        upgraded.add_box(x, y, z + 3.16, 3.04, 2.1, 0.43, '949386')
        upgraded.add_box(x, y, z + 3.59, 3.24, 2.31, 0.10, '747872')
        upgraded.add_box(x + 0.92, y + 0.53, z + 3.68, 0.56, 0.43, 0.27, '777B73')
        upgraded.add_tube((x - 0.88, y + 0.5, z + 3.68), (x - 0.88, y + 0.5, z + 4.72), 0.047, 'DBDBC7', 6)
        upgraded.attach_mesh(self.guardhouse_upgrade, 'Guardhouse radio equipment')
        self.shift_scene.install(
            self.guardhouse_upgrade,
            ('access', 0),
            (x, front - 0.32, z + 3.22),
            (x, front - 0.48, z + 0.29, 1.45, 0.84),
            scale=0.84,
        )
        self.security_perimeter = self.scene_root_node.attachNewNode('Reinforced perimeter and gate')
        self.security_certificate_sign = self.scene_root_node.attachNewNode('Yard certificate')
        self._build_security_fence()
        self._build_security_cameras()
        self.closure_notice = self.scene_root_node.attachNewNode('Environmental closure')
        m = _HarborMesh()
        m.add_box(23, 25.5, 2.7, 7, 0.15, 1.2, 'A24439')
        for x in (20, 26):
            m.add_tube((x, 25.5, 1.7), (x, 25.5, 4), 0.07, 'DAC79E', 6)
        m.attach_mesh(self.closure_notice, 'Authority notice')
        self._add_scene_text(
            localized_text('yard_scene.visual_surveillance.text_line.2'),
            (23, 25.38, 3.1),
            0.64,
            'FFF0CC',
            parent_node=self.closure_notice,
        )
        self.security_booth.hide()
        self.guardhouse_upgrade.hide()
        self.security_perimeter.hide()
        self.security_certificate_sign.hide()
        self.cctv_scene.hide()
        self.closure_notice.hide()

    def _security_fence_paths(self):
        y, ground = self.SECURITY_GATE_Y, self.SHORE_GROUND_HEIGHT
        west, east, expansion = self.SECURITY_WEST_EDGE, self.SECURITY_UTILITY_EDGE, self.SECURITY_DRYDOCK_EDGE
        gate = (self.ENTRANCE_ROAD_X + 2.23, y, ground)
        return (
            (
                (west, 2.72, 1.69),
                (west, 31.92, 1.69),
                (west, 33.20, ground),
                (west, y, ground),
                (self.SECURITY_PEDESTRIAN_X - 0.86, y, ground),
            ),
            (
                gate,
                (east, y, ground),
                (east, 36.55, ground),
                (38.40, 33.28, ground),
                (33.24, 33.20, ground),
                (33.24, 31.92, 1.69),
                (33.24, 2.72, 1.69),
            ),
            (
                gate,
                (expansion, y, ground),
                (expansion, 39.45, ground),
                (55.06, 30.34, 2.76),
                (55.06, 28.8, 2.86),
                (55.06, -33.2, 2.86),
            ),
        )

    @staticmethod
    def _build_security_fence_line(mesh, points):
        for segment, (start, end) in enumerate(zip(points, points[1:])):
            x1, y1, z1 = start
            x2, y2, z2 = end
            length = math.hypot(x2 - x1, y2 - y1)
            panels = math.ceil(length / 2.45)
            dx, dy, dz = (x2 - x1) / panels, (y2 - y1) / panels, (z2 - z1) / panels
            # Beveled base and three rails follow the actual embankment slope.
            mesh.add_tube((x1, y1, z1 + 0.15), (x2, y2, z2 + 0.15), 0.18, '3A6264', 4)
            for index in range(int(segment > 0), panels + 1):
                x, y, z = x1 + dx * index, y1 + dy * index, z1 + dz * index
                mesh.add_box(x, y, z, 0.32, 0.32, 2.38, '38636A')
                mesh.add_box(x, y, z + 2.27, 0.35, 0.35, 0.14, 'D2AC66')
            for height in (0.44, 1.22, 2.09):
                mesh.add_tube((x1, y1, z1 + height), (x2, y2, z2 + height), 0.066, 'AFC4BC', 4)
            for index in range(panels * 7):
                position = (index + 0.5) / 7
                x, y, z = x1 + dx * position, y1 + dy * position, z1 + dz * position
                mesh.add_box(x, y, z + 0.35, 0.047, 0.047, 1.76, '536F72')

    @staticmethod
    def _build_drydock_fence_shoulder(mesh, shore, dock):
        # Reclaimed ground below the fence joins the rear basin wall to the bank.
        x1, y1, z1 = shore
        x2, y2, z2 = dock
        length = math.hypot(x2 - x1, y2 - y1)
        dx, dy = -(y2 - y1) * 1.04 / length, (x2 - x1) * 1.04 / length
        deck = ((x1 - dx, y1 - dy, z1), (x2 - dx, y2 - dy, z2), (x2 + dx, y2 + dy, z2), (x1 + dx, y1 + dy, z1))
        mesh.face(deck, 'AAAFA3')
        for a, b in zip(deck, (*deck[1:], deck[0])):
            mesh.face(((a[0], a[1], -0.38), (b[0], b[1], -0.38), b, a), '87968F')

    def _build_security_fence(self):
        west, east, drydock = self._security_fence_paths()
        mesh = _HarborMesh()
        # Gateposts flank the staff drive. Retain the perimeter up to the
        # pedestrian checkpoint on the other side of the opening.
        gate_x, y, z = self.STAFF_GATE_X, self.SECURITY_GATE_Y, self.SHORE_GROUND_HEIGHT
        self._build_security_fence_line(mesh, (*west[:-1], (gate_x - 1.68, y, z)))
        self._build_security_fence_line(mesh, ((gate_x + 1.68, y, z), west[-1]))
        mesh.add_box(gate_x + 1.68, y, z + 1.05, 0.40, 0.37, 0.30, '6C806F')
        mesh.attach_mesh(self.security_perimeter, 'West quay and campus fence')
        mesh = _HarborMesh()
        self._build_security_fence_line(mesh, east)
        self.security_land_return = mesh.attach_mesh(self.security_perimeter, 'Utility shore fence')
        mesh = _HarborMesh()
        self._build_drydock_fence_shoulder(mesh, *drydock[2:4])
        self._build_security_fence_line(mesh, drydock)
        self.security_drydock_return = mesh.attach_mesh(self.security_perimeter, 'Dry dock perimeter extension')
        self.security_drydock_return.hide()

        road = self.ENTRANCE_ROAD_X
        y, z = self.SECURITY_GATE_Y, self.SHORE_GROUND_HEIGHT
        gate = _HarborMesh()
        for side in (-1, 1):
            x = road + side * 2.23
            gate.add_box(x, y, z, 0.55, 0.76, 0.33, '707F78')
            gate.add_box(x, y, z + 0.34, 0.40, 0.49, 4.67, '3B6068')
            gate.add_box(x, y - 0.25, z + 0.48, 0.42, 0.032, 0.82, 'D9A951')
            gate.add_box(x, y - 0.27, z + 0.77, 0.42, 0.025, 0.22, '3B5357')
        gate.add_box(road, y, z + 4.98, 5.18, 1.07, 0.66, '254E5A')
        gate.add_box(road, y, z + 5.63, 5.36, 1.20, 0.14, 'E6CE94')
        gate.add_box(road, y - 0.55, z + 5.04, 4.96, 0.045, 0.075, '71B7A7')
        foot = self.SECURITY_PEDESTRIAN_X
        gate.add_box(foot, y, z + 2.26, 1.90, 0.36, 0.25, '345F68')
        gate.add_box(foot - 0.86, y, z, 0.26, 0.34, 2.51, '345F68')
        gate.add_box(foot, y - 0.188, z + 2.37, 1.72, 0.024, 0.065, '89C1AB')
        # The arm is raised above the open lane.
        arm_x, arm_z = road + 1.98, z + 1.27
        gate.add_box(arm_x + 0.17, y - 0.62, z, 0.44, 0.46, 1.44, 'D3A354')
        for index in range(12):
            start = (arm_x - 0.14 * index, y - 0.83, arm_z + 0.28 * index)
            end = (start[0] - 0.14, start[1], start[2] + 0.28)
            gate.add_tube(start, end, 0.10, ('F2E5C8', 'B86249')[index % 2], 4)
        gate.attach_mesh(self.security_perimeter, 'Raised road gate and canopy')
        self._add_scene_text(
            localized_text('security.scene_checkpoint'),
            (road, y - 0.56, z + 5.23),
            0.38,
            'F5EACE',
            parent_node=self.security_perimeter,
        )
        self._add_scene_text(
            localized_text('security.scene_checkpoint'),
            (road, y + 0.56, z + 5.23),
            0.38,
            'F5EACE',
            hpr=(180, 0, 0),
            parent_node=self.security_perimeter,
        )
        self.shift_scene.install(
            self.security_perimeter,
            ('access', 0),
            (road, y + 0.08, z + 4.77),
            (road, y + 0.76, z + 0.018, 1.65, 0.99),
            scale=1.05,
        )

        plaque = _HarborMesh()
        x, y = road - 5.45, self.SECURITY_GATE_Y - 1.02
        for side in (-1, 1):
            post = x + side * 1.13
            plaque.add_box(post, y, z, 0.21, 0.24, 2.46, '4E7370')
        plaque.add_box(x, y, z + 1.75, 2.95, 0.14, 0.74, '265B54')
        plaque.attach_mesh(self.security_certificate_sign, 'Certification sign')
        self._add_scene_text(
            localized_text('security.scene_sign'),
            (x, y - 0.08, z + 2.04),
            0.26,
            'E1F2DE',
            parent_node=self.security_certificate_sign,
        )

    def _security_camera_sites(self):
        return (
            (-24.35, 10.13, 1.70),
            (10.43, 14.18, 1.70),
            (-20.85, 47.50, self.SHORE_GROUND_HEIGHT),
            (self.ENTRANCE_ROAD_X + 2.25, self.CHECKPOINT_CAMERA_Y, self.SHORE_GROUND_HEIGHT),
        )

    def _build_security_cameras(self):
        self.cctv_scene = self.scene_root_node.attachNewNode('Video surveillance system')
        cameras, indicators = _HarborMesh(), _HarborMesh()
        for x, y, base in self._security_camera_sites():
            top = base + 4.83
            cameras.add_box(x, y, base, 0.46, 0.46, 0.23, '617A7A')
            cameras.add_tube((x, y, base + 0.19), (x, y, top), 0.097, '496871', 7, 0.075)
            cameras.add_box(x, y - 0.06, base + 1.02, 0.32, 0.29, 0.51, '708A8B')
            cameras.add_tube((x, y, top), (x, y - 0.57, top - 0.18), 0.113, '597D83', 7)
            cameras.add_box(x, y - 0.65, top - 0.31, 0.63, 0.94, 0.43, 'CAD9CD')
            cameras.add_box(x, y - 0.69, top + 0.10, 0.69, 0.99, 0.12, 'EEE5C9')
            cameras.add_box(x, y - 1.136, top - 0.26, 0.52, 0.05, 0.34, '294751')
            cameras.add_tube((x, y - 1.16, top - 0.09), (x, y - 1.21, top - 0.09), 0.116, '76A9B3', 12)
            indicators.add_box(x + 0.19, y - 1.172, top - 0.212, 0.064, 0.028, 0.063, '9CEBC9')
        cameras.attach_mesh(self.cctv_scene, 'Mounted CCTV housings')
        self.active_camera_indicators = indicators.attach_mesh(self.cctv_scene, 'Active camera lights')
        self.active_camera_indicators.setLightOff(1)
        self.active_camera_indicators.hide()
