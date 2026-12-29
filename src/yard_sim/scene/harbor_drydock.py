"""Dry dock, its access road, works stage and harbour entrance for the harbor scene."""

import math
import random

from panda3d.core import (
    Point3,
)

from yard_sim.catalogs.facilities import MEGA_YARD
from yard_sim.resources import localized_text
from yard_sim.scene.drydock import DryDockBasin, basin_water_level
from yard_sim.scene.fenders import add_rubber_fender
from yard_sim.scene.geometry import _HarborMesh


class _HarborDryDock:
    """Build and animate the dry dock: basin, gate, works stage, access road and entrance marks."""

    DRY_DOCK_ROAD_Y = 26.38

    DRY_DOCK_PLATFORM_X = 37.92

    def _build_drydock_access_road(self, m):
        """Branch a paved road off the entrance road to the dock-head loading platform."""
        y, z = self.DRY_DOCK_ROAD_Y, 1.733
        start, end = self.ENTRANCE_ROAD_X + 1.91, self.DRY_DOCK_PLATFORM_X
        mark = 'D6D0B5'
        m.add_box((start + end) / 2, y, z - 0.004, end - start, 4.2, 0.006, '737F7C')
        for side in (-1, 1):
            # Edge lines turn into the entrance road's curb at the junction.
            m.add_box((start + 0.55 + end - 0.25) / 2, y + side * 1.86, z + 0.002, end - start - 0.8, 0.09, 0.004, mark)
        x = start + 1.05
        while x + 0.45 < end - 1.2:
            m.add_box(x + 0.4, y, z + 0.002, 0.8, 0.09, 0.004, mark)
            x += 1.6
        # Give way to the entrance road, and keep the space in front of the platform clear.
        for k in range(6):
            m.add_box(start + 0.32, y - 1.6 + k * 0.64, z + 0.002, 0.14, 0.38, 0.004, mark)
        m.add_box(end - 0.62, y, z + 0.002, 0.09, 3.5, 0.004, 'DDC17C')
        for k in range(5):
            m.add_box(end - 0.62 - 0.47, y - 1.4 + k * 0.7, z + 0.002, 0.82, 0.09, 0.004, 'DDC17C')
        # A black and yellow edge on the platform face for vehicles backing up.
        for k in range(7):
            m.add_box(end - 0.01, y - 1.8 + k * 0.6, 2.62, 0.025, 0.3, 0.22, '2F3336' if k % 2 else 'E0B564')

    def _build_drydock_scene(self):
        root = self.scene_root_node.attachNewNode('Dry dock and deep-water berth')
        x, y, _ = self.drydock_position()
        m = _HarborMesh()
        floor = self.DRY_DOCK_FLOOR
        gate_y = self.DRY_DOCK_GATE_Y
        m.add_box(x, -3.68, floor - 0.39, 13.66, 62.97, 0.39, 'ACAB99')
        m.add_box(x, 28.95, floor - 0.24, 16.5, 3.44, 3.0 - floor, '87938D')
        for uy in range(-32, 27, 4):
            m.add_box(x, uy, floor + 0.004, 12.8, 0.045, 0.005, '8B8B78')
            for side in (-1, 1):
                xx = x + side * 5.54
                m.add_box(xx, uy, floor + 0.006, 0.61, 0.84, 0.041, '626F69')
                m.add_box(xx, uy + 0.21, floor + 0.045, 0.62, 0.043, 0.013, 'A2A191')
        for side in (-1, 1):
            px = x + side * 5.67
            m.add_box(px, -3.54, floor + 0.006, 0.046, 61.63, 0.006, 'DBAE60')
        m.add_box(x, gate_y, floor, 13.47, 1.28, 0.18, '858F86')
        outside_rails = _HarborMesh()
        for s in (-1, 1):
            wall_x = x + s * DryDockBasin.WALL_OFFSET
            m.add_box(wall_x, y, floor - 0.22, DryDockBasin.WALL_WIDTH, 64.0, 2.74 - floor + 0.22, '8F9D99')
            for elevation, color in ((floor + 0.37, '677B76'), (-2.46, '738884'), (-0.02, 'C5B297')):
                m.add_box(wall_x - s * 1.022, -3.75, elevation, 0.069, 62.0, 0.055, color)
            for uy in (-24.0, -11.0, 2.0, 15.0):
                xx = wall_x - s * 1.066
                m.add_box(xx, uy, floor + 0.24, 0.160, 1.39, 0.63, '465D5D')
                for grid in (-0.38, -0.19, 0.0, 0.19, 0.38):
                    m.add_box(xx - s * 0.085, uy + grid, floor + 0.26, 0.035, 0.033, 0.57, '687E77')
            for level in (-3.7, -2.7, -1.7, -0.7, 0.3, 1.3):
                m.add_box(wall_x - s * 1.063, gate_y + 1.41, level, 0.033, 0.42, 0.052, 'E6CF97')
            m.add_box(wall_x, y, 2.74, 2.26, 64.0, 0.12, 'CDC4A7')
            rails = outside_rails if s == 1 else m
            for uy in (-32, -25, -18, -11, -4, 3, 10, 17, 24):
                m.add_box(wall_x - s * 1.04, uy, 2.865, 0.24, 2.10, 0.037, 'D2A354')
                rails.add_tube((wall_x + s * 0.8, uy, 2.87), (wall_x + s * 0.8, uy, 3.77), 0.042, '677C81', 5)
            for uz in (3.16, 3.74):
                rails.add_tube((wall_x + s * 0.8, -32, uz), (wall_x + s * 0.8, 24, uz), 0.039, '71878B', 5)
        for uy in range(-26, 24, 5):
            for dx in (-3.0, 0.0, 3.0):
                top = self.DRY_DOCK_BLOCK_TOP - (0.47 if dx else 0.0)
                m.add_box(x + dx, uy, floor + 0.015, 1.24, 1.9, top - floor - 0.085, '626D62')
                m.add_box(x + dx, uy, top - 0.08, 1.06, 1.63, 0.08, '8E7254')
        # Shore access and a separate fitting-out pier.
        m.add_box(36.8, 26.38, -0.24, 8.0, 4.2, 1.97, 'B5B3A5')
        m.add_box(39.4, 26.38, 1.73, 2.96, 4.2, 1.12, 'ACAFA1')
        self._build_drydock_access_road(m)
        pier_x = self.DEEP_PIER_X
        pier_y = (1.5 + self.DEEP_PIER_END_Y) / 2.0
        pier_length = 1.5 - self.DEEP_PIER_END_Y
        m.add_box(pier_x, pier_y, -0.25, 2.52, pier_length, 0.97, '4F6F70')
        m.add_box(pier_x, pier_y, 0.72, 2.63, pier_length, 0.095, 'C1B49A')
        self.pier_lighting.install(root, m, pier_x, self.DEEP_PIER_END_Y, 1.315, 0.815)
        for uy in self.DEEP_PIER_BOLLARD_Y:
            if self.DEEP_PIER_END_Y + 1.8 < uy < -4.0:
                add_rubber_fender(m, pier_x + 1.26, uy, -0.34, facing='east', width=1.05, height=1.11, projection=0.235)
            m.add_tube((pier_x, uy, 0.815), (pier_x, uy, 1.13), 0.102, '555F5B', 7)
        for ub in self.DEEP_PIER_GANTRY_Y:
            m.add_box(pier_x, ub, 0.82, 0.58, 0.54, 19.0, '668386')
            m.add_box(pier_x, ub, 0.82, 1.06, 0.85, 0.46, '50676A')
            m.add_box(29.0, ub, 19.73, 8.7, 0.31, 0.54, 'C09059')
            m.add_tube((pier_x, ub, 16.13), (29.9, ub, 19.87), 0.14, '819894', 7)
            # Mount each task light on the deep-water gantry and keep its pool on the pier.
            self.shift_scene.install(
                root,
                ('deep_berth', MEGA_YARD['fitout_berth']),
                (pier_x, ub - 0.30, 4.65),
                (pier_x, ub - 1.42, 0.820, 1.08, 2.4),
                scale=0.74,
            )
        m.add_box(32.7, -30.8, 19.73, 0.38, 5.2, 0.50, 'BA915C')
        m.add_box(51.75, 26.8, 2.86, 3.95, 2.73, 2.26, 'ABA394')
        m.add_box(51.75, 25.39, 3.8, 3.35, 0.10, 0.76, '253D4B')
        m.add_box(51.75, 26.8, 5.12, 4.19, 3.00, 0.12, '757774')
        m.add_box(47.0, 27.26, 3.39, 5.24, 0.16, 0.87, '37525B')
        for side in (-1, 1):
            px = x + side * 5.96
            m.add_box(px, 27.26, 2.86, 0.20, 0.22, 1.4, '526768')
            for uy in (-15.7, 12.8):
                px = x + side * 6.21
                for du in (-0.34, 0.34):
                    m.add_tube((px, uy + du, floor + 0.20), (px, uy + du, 3.26), 0.054, 'D2A05C', 5)
                for rung in range(21):
                    z = floor + 0.35 + 0.375 * rung
                    m.add_tube((px, uy - 0.34, z), (px, uy + 0.34, z), 0.044, 'D2A05C', 5)
        structure = m.attach_mesh(root, 'Basin, quays and seals')
        self.work_lighting.dry_dock(root, structure, x, floor)
        self.drydock_outer_railing = outside_rails.attach_mesh(root, 'Outer dry dock railing')
        for yy in (-22.0, -5.0, 12.0, 24.0):
            self.shift_scene.install(
                root, ('drydock', 0), (x + 7.51, yy, 7.25), (x + 3.9, yy - 1.8, floor + 0.037, 2.45, 4.3), mast=2.86
            )
        self._add_scene_text(localized_text('fleet.drydock.sign'), (x, 27.15, 3.53), 0.57, 'F1E9D1', parent_node=root)
        self.drydock_basin = DryDockBasin(root, x, gate_y, floor, self.DRY_DOCK_SEA_LEVEL)
        rigging = _HarborMesh()
        rigging.add_tube((0, 0, 0), (0, 0, -1), 0.043, '536164', 6)
        self.mega_quay_cable = rigging.attach_mesh(root, 'Deep-water berth engine cable')
        self.mega_quay_cable.hide()
        self._build_drydock_harbour(root)
        self.drydock_scene = root
        self.drydock_building = self.scene_root_node.attachNewNode('Dry dock construction site')
        self.drydock_work_stages = {}

    def _sync_drydock_scene(self, game):
        if not getattr(game, 'mega_dry_dock', None) and not hasattr(self, 'drydock_scene'):
            return
        order = game.mega_dry_dock
        ready = game.dry_dock_ready
        signature = id(game), bool(order), ready, game.day if order and not ready else None
        if signature == getattr(self, '_drydock_scene_signature', None):
            return
        if not hasattr(self, 'drydock_scene'):
            self._build_drydock_scene()
        self._drydock_scene_signature = signature
        self.drydock_scene.show() if ready else self.drydock_scene.hide()
        self.inner_breakwater.hide() if ready else self.inner_breakwater.show()
        construction = game.facility_construction_site('dry_dock', None) if order and not ready else None
        phase = construction['phase'] if construction else None
        if phase and phase not in self.drydock_work_stages:
            self.drydock_work_stages[phase] = self._build_drydock_work_stage(phase)
        for stage, node in self.drydock_work_stages.items():
            node.show() if stage == phase else node.hide()
        self.drydock_building.show() if phase else self.drydock_building.hide()
        dewatered = phase in ('foundation', 'structure', 'finish')
        for patch in self.drydock_sea:
            patch.hide() if ready or dewatered else patch.show()
        node = self.drydock_work_stages.get(phase)
        self._drydock_construction_view = (construction, node, (self.DRY_DOCK_X, -1.0, 0.9)) if node else None

    def marine_construction_view(self, kind, key=None):
        if key is not None:
            return None
        entry = {
            'dry_dock': getattr(self, '_drydock_construction_view', None),
            'breakwater': getattr(self, '_breakwater_construction_view', None),
        }.get(kind)
        if not entry:
            return None
        row, node, target = entry
        low, high = node.getTightBounds(self.scene_root_node)
        bounds = tuple((float(a), float(b)) for a, b in zip(low, high))
        if kind == 'dry_dock':
            x = self.DRY_DOCK_X
            pick_bounds = ((x - 2.72, x + 2.72), (22.08, 22.32), (1.73, 2.76))
            crew = ((x - 0.17, 23.63), (x + 2.53, 25.1))
        else:
            # Follow the wheelhouse as the barge turns and rides the swell.
            transform = self._breakwater_work_barge.getMat(self.scene_root_node)
            cabin = [
                transform.xformPoint(Point3(x, y, z)) for x in (-0.87, 0.87) for y in (1.64, 3.05) for z in (0.53, 1.62)
            ]
            pick_bounds = tuple((min(axis), max(axis)) for axis in zip(*cabin))
            crew = ()
        return dict(row, node=node, bounds=bounds, pick_bounds=pick_bounds, target=target, crew=crew)

    @staticmethod
    def _construction_excavator(mesh, x, y, z):
        for side in (-1, 1):
            tread = x + side * 0.60
            mesh.add_box(tread, y, z, 0.55, 2.53, 0.37, '37494B')
            for step in range(7):
                mesh.add_box(tread, y - 1.03 + 0.34 * step, z + 0.33, 0.58, 0.085, 0.075, '5C6560')
        mesh.add_box(x, y - 0.22, z + 0.38, 1.54, 1.70, 0.64, 'D49C4D')
        mesh.add_box(x - 0.31, y + 0.21, z + 1.02, 0.62, 0.90, 0.70, '4D6E74')
        mesh.add_box(x - 0.31, y + 0.68, z + 1.16, 0.48, 0.032, 0.44, '91C0BD')
        mesh.add_box(x - 0.31, y + 0.21, z + 1.71, 0.73, 1.0, 0.09, 'EAC980')
        foot, joint, end = (
            (x + 0.42, y + 0.40, z + 0.87),
            (x + 0.43, y + 1.62, z + 2.21),
            (x + 0.43, y + 2.85, z + 0.58),
        )
        mesh.add_tube(foot, joint, 0.19, 'E1AA54', 5, 0.14)
        mesh.add_tube(joint, end, 0.13, 'D29447', 5, 0.075)
        mesh.add_tube((x + 0.48, y + 0.76, z + 0.99), (x + 0.48, y + 1.46, z + 1.85), 0.044, '718187', 6)
        mesh.add_box(x + 0.43, y + 2.99, z + 0.25, 0.68, 0.73, 0.42, '596C6D')

    def _build_drydock_work_stage(self, phase):
        root = self.drydock_building.attachNewNode(f'Dry dock work · {phase}')
        x, y = self.DRY_DOCK_X, self.DRY_DOCK_Y
        deck = 1.73
        mesh = _HarborMesh()
        # Working trestle and head platform connect to the same quay approach as the finished dock.
        mesh.add_box(37.65, 26.38, deck - 0.24, 9.6, 3.65, 0.24, '959A85')
        mesh.add_box(x, 25.0, deck - 0.24, 15.0, 5.9, 0.24, 'A6A38A')
        for px, py in (
            (35.1, 25.13),
            (35.1, 27.62),
            (39.0, 25.13),
            (39.0, 27.62),
            (41.0, 23.1),
            (48.8, 23.1),
            (53.0, 23.1),
            (53.0, 27.1),
        ):
            mesh.add_tube((px, py, -1.7), (px, py, deck - 0.08), 0.32, '647371', 8)
        for px in (42.0, 44.1, 46.2, 48.3, 50.4, 52.5):
            mesh.add_box(px, 27.78, deck + 0.02, 0.99, 0.11, 0.18, 'E0B564')
        mesh.add_box(52.20, 26.58, deck, 2.48, 1.59, 1.18, '627D78')
        mesh.add_box(52.20, 26.58, deck + 1.18, 2.58, 1.68, 0.09, 'CACBB2')
        for side in (-1, 1):
            mesh.add_box(x + side * 2.44, 22.22, deck, 0.12, 0.12, 1.03, '947D5C')
        mesh.add_box(x, 22.21, deck + 0.47, 5.42, 0.14, 0.49, '625D47')

        if phase == 'prepare':
            floor = -0.72
            front = 8.4
        else:
            floor = self.DRY_DOCK_FLOOR + 0.85 if phase == 'foundation' else self.DRY_DOCK_FLOOR
            front = self.DRY_DOCK_GATE_Y + 0.14
        # Corrugated temporary sheet piling surrounds the excavated footprint.
        back = 27.5
        for side in (-1, 1):
            xx = x + side * 6.71
            mesh.add_box(xx, (front + back) / 2, floor - 0.28, 0.39, back - front, 1.32 - floor, '765F50')
            for index in range(math.ceil((back - front) / 0.62)):
                yy = front + (index + 0.5) * (back - front) / math.ceil((back - front) / 0.62)
                mesh.add_box(xx - side * 0.22, yy, floor + 0.07, 0.21, 0.38, 1.10 - floor, '9B7760')
            mesh.add_box(xx, (front + back) / 2, 0.98, 0.55, back - front, 0.16, 'AB8970')
        if phase != 'prepare':
            mesh.add_box(x, front, floor - 0.28, 13.77, 0.79, 1.49 - floor, '826B55')
            mesh.add_box(x, back, floor - 0.28, 13.77, 0.79, 1.59 - floor, '826B55')
            for index in range(22):
                px = x - 6.28 + 0.60 * index
                mesh.add_box(px, front + 0.41, floor + 0.04, 0.37, 0.22, 1.13 - floor, '9B7B64')
            mesh.add_box(x, y - 0.8, floor - 0.32, 13.4, 62.25, 0.32, 'A09681' if phase != 'foundation' else '8E795D')

        if phase == 'prepare':
            # Guide piles establish the seaward line before the opening is closed.
            for yy in (5.2, -1.35, -9.65, -18.05, -26.35, self.DRY_DOCK_GATE_Y):
                for side in (-1, 1):
                    xx = x + side * 6.71
                    mesh.add_tube((xx, yy, -0.82), (xx, yy, 2.0), 0.11, 'B18B5B', 7)
                    mesh.add_box(xx, yy, 1.73, 0.36, 0.23, 0.20, 'E7B864')
            self._construction_excavator(mesh, 43.9, 23.7, deck)
        elif phase == 'foundation':
            random_ground = random.Random(1842)
            for side in (-1, 1):
                for index in range(8):
                    xx, yy = x + side * (4.72 + random_ground.uniform(-0.36, 0.36)), -30.0 + 7.65 * index
                    mesh.add_tube((xx, yy, floor), (xx + 0.2, yy + 0.1, floor + 0.60), 1.46, 'A28A65', 5, 0.70)
            self._construction_excavator(mesh, x - 0.85, -7.8, floor)
            for xx in (x - 3.6, x + 3.6):
                mesh.add_box(xx, 21.1, floor, 1.30, 0.96, 0.63, 'C19751')
                mesh.add_tube((xx, 20.80, floor + 0.33), (xx, 25.4, floor + 0.33), 0.14, '435D61', 8)
                mesh.add_tube((xx, 25.40, floor + 0.33), (xx, 25.9, deck + 0.37), 0.14, '435D61', 8)
        elif phase == 'structure':
            for yy in range(-30, 29, 7):
                mesh.add_box(x, yy, floor + 0.004, 12.4, 0.095, 0.025, '747B74')
                for side in (-1, 1):
                    xx = x + side * 5.76
                    mesh.add_box(xx, yy - 0.20, floor + 0.013, 1.28, 6.69, 1.65, 'A7AA9A')
                    mesh.add_box(xx - side * 0.73, yy - 0.20, floor + 0.23, 0.22, 6.74, 1.60, '9D7149')
                    for offset in (-2.95, -1.0, 1.0, 2.95):
                        mesh.add_tube(
                            (xx - side * 0.68, yy + offset, floor + 1.44),
                            (xx - side * 0.94, yy + offset, floor + 2.22),
                            0.058,
                            '576B6B',
                            5,
                        )
            self._construction_excavator(mesh, x - 2.3, 9.2, floor + 0.025)
        else:
            # The closed gate is under inspection. Navigation lamps and operational deck appear at handover.
            mesh.add_box(x, front + 0.76, floor + 0.12, 12.86, 0.58, 6.09, '5E7F88')
            for px in range(-6, 7, 2):
                mesh.add_box(x + px, front + 1.08, floor + 0.19, 0.21, 0.11, 5.89, '9AAEAC')
            for side in (-1, 1):
                xx = x + side * 6.34
                mesh.add_box(xx, y - 0.1, floor + 0.02, 0.69, 61.9, 6.13, '929F98')
                mesh.add_box(xx, y - 0.1, 1.20, 0.98, 61.9, 0.14, 'C4BCA7')
                mesh.add_box(xx, front + 0.70, floor + 0.12, 0.95, 0.80, 6.37, 'AF9C6D')
            for yy in (-19.5, -12.5, -5.5, 1.5, 8.5, 15.5):
                mesh.add_box(x, yy, floor + 0.02, 2.35, 0.54, 0.56, '748072')
            for side in (-1, 1):
                xx = x + side * 4.8
                mesh.add_box(xx, front + 4.2, floor + 0.06, 0.81, 1.6, 0.44, 'D6AC61')

        mesh.attach_mesh(root, 'Temporary marine works')
        self._add_scene_text(
            localized_text('fleet.drydock.building'), (x, 22.12, deck + 0.59), 0.36, 'F5E5BC', parent_node=root
        )
        return root

    def drydock_gate_state(self, flooding=0.0, opening=0.0):
        basin = getattr(self, 'drydock_basin', None)
        if basin is None:
            # Transfers can reset before the yard has commissioned its dry dock.
            return basin_water_level(self.DRY_DOCK_FLOOR, self.DRY_DOCK_SEA_LEVEL + self.tide_offset, flooding)
        basin.sea_level = self.DRY_DOCK_SEA_LEVEL + self.tide_offset
        return basin.set_state(flooding, opening)

    @property
    def drydock_gate(self):
        return self.drydock_basin.gate

    @property
    def drydock_water(self):
        return self.drydock_basin.water

    def _split_drydock_water(self, mesh, parent, name, padding=0.0):
        """Isolate surface water that later gives way to the drained construction basin."""
        # Keep the cut inside the sheet piling as well as the finished dock walls.
        # Otherwise a narrow strip of animated seawater remains in the dewatered works.
        half_width = 6.56 + padding
        x0, x1 = self.DRY_DOCK_X - half_width, self.DRY_DOCK_X + half_width
        y0 = self.DRY_DOCK_GATE_Y - 0.16 - padding
        y1 = 27.36 + padding
        open_water, basin = _HarborMesh(), _HarborMesh()
        for points, color in mesh.faces:
            if (
                max(p[0] for p in points) <= x0
                or min(p[0] for p in points) >= x1
                or max(p[1] for p in points) <= y0
                or min(p[1] for p in points) >= y1
            ):
                open_water.face(points, color)
                continue
            for axis, bound, upper in ((0, x0, False), (0, x1, True), (1, y0, False), (1, y1, True)):
                outside = self._clip_water_polygon(points, axis, bound, not upper)
                if outside:
                    open_water.face(outside, color)
                points = self._clip_water_polygon(points, axis, bound, upper)
                if not points:
                    break
            if points:
                basin.face(points, color)
        open_water.attach_mesh(parent, name)
        self.drydock_sea.append(basin.attach_mesh(parent, 'Temporary dock water'))

    def _build_drydock_harbour(self, parent):
        rng = random.Random(75617)
        wall = _HarborMesh()
        # The eastern arm shelters the basin. The detached arm leaves a western fairway.
        east_arm = ((55.7, 24.8), (59.0, 18.0), (59.0, -78.0), (62.7, -90.0))
        outer_arm = ((47.0, -109.0), (68.5, -110.0), (77.4, -104.9))
        self._breakwater_rocks(wall, east_arm, rng)
        self._breakwater_rocks(wall, outer_arm, rng)
        for (ax, ay), (bx, by) in zip(east_arm, east_arm[1:]):
            length = math.hypot(bx - ax, by - ay)
            ux, uy = (bx - ax) / length, (by - ay) / length
            corners = [
                (x - dy * uy, y + dy * ux, 1.03)
                for x, y, dy in ((ax, ay, 0.72), (ax, ay, -0.72), (bx, by, -0.72), (bx, by, 0.72))
            ]
            wall.face(corners, 'C5B9A0')
        self.drydock_breakwater = wall.attach_mesh(parent, 'Outer dry dock breakwater')

        tower = _HarborMesh()
        x, y = east_arm[-1]
        levels = (
            (-0.10, 1.12, 2.86, 2.36, '747F75'),
            (1.12, 1.58, 2.36, 2.11, 'C9C7AC'),
            (1.58, 3.67, 1.44, 1.25, '9C3238'),
            (3.67, 5.50, 1.25, 1.08, 'C34543'),
            (5.50, 6.22, 1.08, 0.96, 'D6D5BC'),
            (6.22, 6.40, 1.48, 1.48, '9D3438'),
            (6.40, 7.54, 0.76, 0.76, 'EBCA91'),
            (7.54, 7.76, 1.27, 1.17, '94383B'),
            (7.76, 8.60, 1.17, 0.08, 'A9363C'),
        )
        for base, top, width, radius, color in levels:
            if base != 6.40:  # Transparent lantern glazing is built with its rotating optic.
                tower.add_tube((x, y, base), (x, y, top), width, color, 12, radius)
        for index in range(12):
            a = math.tau * index / 12
            b = math.tau * (index + 1) / 12
            px, py = x + 1.34 * math.cos(a), y + 1.34 * math.sin(a)
            tower.add_tube((px, py, 6.39), (px, py, 6.91), 0.027, '502A32', 5)
            tower.add_tube((px, py, 6.88), (x + 1.34 * math.cos(b), y + 1.34 * math.sin(b), 6.88), 0.028, '552E35', 5)
            wx, wy = x + 0.772 * math.cos(a), y + 0.772 * math.sin(a)
            tower.add_tube((wx, wy, 6.40), (wx, wy, 7.54), 0.042, '552E35', 5)
        tower.add_box(x, y + 1.39, 1.59, 0.83, 0.084, 1.41, '4F3D40')
        tower.add_tube((x, y, 8.56), (x, y, 9.16), 0.041, '633538', 6)
        self.drydock_lighthouse = tower.attach_mesh(parent, 'New red harbor light')
        self.navigation_lights.lighthouse(
            self.drydock_lighthouse,
            (x, y, 8.72),
            phase=1.4,
            receivers=(self.drydock_lighthouse, self.drydock_breakwater),
        )
        for x, y, color in self.DRY_DOCK_ENTRANCE_BUOYS:
            self._lateral_mark(parent, 'Harbor entrance buoy', 'drydock', x, y, color)

    def _sync_berth_entrance(self, game):
        # The outer gate is the only entrance once the dry dock exists. An inner pair
        # would leave the deep berth and dry-dock tracks on the wrong side of its green mark.
        if game.dry_dock_ready:
            for buoy in self.berth_entrance_buoys:
                buoy.hide()
            return
        for buoy in self.berth_entrance_buoys:
            buoy.show()
        # Re-lay the paired marks only when a new obstruction extends the fairway.
        # Use the visible pier/arm state so a deferred build never jumps in front of a tow.
        pier_tip = self.PONTOON_END_DEPTHS[self.capacity_level_panel('dock')]
        mouth_y = min(self.BERTH_ENTRANCE_Y, pier_tip - 2.2)
        level = self._harbour_defence_level
        if level:
            mouth_y = min(mouth_y, self.HARBOUR_ARMS[level - 1][-1][1] - 7.5)
        if abs(self.berth_entrance_buoys[0].getY() - mouth_y) > 0.005:
            for buoy in self.berth_entrance_buoys:
                buoy.setY(mouth_y)

    def _lateral_mark(self, parent, name, gate, x, y, color):
        port = color == self.PORT_MARK
        mesh = _HarborMesh()
        mesh.add_tube((0, 0, -0.19), (0, 0, 0.22), 0.39, color, 12, 0.53)
        mesh.add_tube((0, 0, 0.22), (0, 0, 0.46), 0.53, color, 12, 0.34)
        for dx in (-0.20, 0.20):
            mesh.add_tube((dx, 0, 0.44), (dx * 0.4, 0, 1.34), 0.046, color, 6)
        mesh.add_tube((0, 0, 1.30), (0, 0, 1.65), 0.073, color, 8)
        # A red can or a green cone also identifies the side in daylight.
        mesh.add_tube((0, 0, 1.63), (0, 0, 2.00), 0.215, color, 12, 0.215 if port else 0.012)
        mark = mesh.attach_mesh(parent, name)
        mark.setPos(x, y, 0.01)
        mark.setTag('gate', gate)
        mark.setTag('lateral_side', 'port' if port else 'starboard')
        self.navigation_buoys.append(mark)
        self.navigation_lights.buoy(mark, color)
        return mark
