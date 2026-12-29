"""Green installations, the waste station and the emergency scene."""

import math

from panda3d.core import (
    TransparencyAttrib,
)

from yard_sim.catalogs.sustainability import GREEN_INSTALLATIONS
from yard_sim.resources import localized_text
from yard_sim.scene.construction import _yard_ray_box
from yard_sim.scene.fire import _FireResponseScene
from yard_sim.scene.geometry import _HarborMesh
from yard_sim.weather import WIND_GENERATION_INDEX


class _HarborSustainability:
    """Build the sustainability facilities and show the ones the yard owns."""

    GREEN_FACILITY_PADS = {'treatment': (9.4, 4.18), 'wind': (4.8, 4.8), 'waste': (10.4, 8.5)}

    WASTE_POWER_BUILDINGS = ((-0.74, 0.10, 4.70, 4.85, 3.45), (2.32, -0.68, 1.40, 3.30, 2.70))

    WASTE_POWER_CHIMNEYS = ((2.05, 1.26, 6.2), (2.94, 1.26, 5.4))

    WASTE_STATION_SITE = (-38.9, 40.2)

    def _build_waste_station(self):
        root = self.scene_root_node.attachNewNode('Waste station site')
        root.setPos(*self.WASTE_STATION_SITE, self.SHORE_GROUND_HEIGHT)
        self.waste_station_scene = root
        self.waste_station_stages = {}
        self.waste_station_rails = {}
        self.waste_recycling_stages = {}
        self.waste_station_signature = None

        path = _HarborMesh()
        path.add_box(0.25, 4.78, 0.008, 2.96, 3.23, 0.027, '838E8C')
        path.add_box(0.25, 5.48, 0.039, 0.065, 1.15, 0.006, 'E9D4A6')
        path.attach_mesh(root, 'Waste station access')
        for level, (width, depth) in enumerate(((6.3, 4.5), (8.6, 5.4), (10.25, 6.35)), 1):
            section = root.attachNewNode(f'Waste station {level}')
            section.hide()
            self.waste_station_stages[level] = section
            m = _HarborMesh()
            m.add_box(0, 0, 0.01, width, depth, 0.102, 'B2B6A7')
            lane = depth / 2 - 0.58
            m.add_box(0.45, -lane, 0.115, width - 0.25, 0.17, 0.015, 'D9B779')
            m.add_box(1.10, 0.94, 0.117, 3.13, 1.80, 1.46, '857960')
            m.add_box(1.10, 0.94, 1.58, 3.32, 1.96, 0.112, 'A6A89A')
            m.add_box(1.10, 0.022, 1.21, 2.56, 0.022, 0.24, '47473F')
            for x in (0.03, 1.02, 1.99):
                m.add_box(x, 0.02, 0.26, 0.80, 0.047, 0.82, '6D7165')
                m.add_box(x, -0.010, 0.41, 0.64, 0.038, 0.052, 'BCBDAC')
            for x, tint in ((0.24, '4C9183'), (1.13, 'AF8A53'), (2.03, '647E95')):
                m.add_box(x, -0.89, 0.14, 0.72, 0.67, 0.69, tint)
                m.add_box(x, -0.89, 0.82, 0.79, 0.74, 0.11, '536968')
                m.add_box(x, -1.249, 0.56, 0.34, 0.016, 0.13, 'DDDDC7')
                for wheel in (x - 0.24, x + 0.24):
                    m.add_tube((wheel, -0.96, 0.16), (wheel + 0.09, -0.96, 0.16), 0.094, '465757', 6)
            self._waste_station_tank(m, -1.72, 0.47, 0.65, '929692')
            if level >= 2:
                self._waste_station_tank(m, -2.98, 0.48, 0.52, 'A7AAA0')
                m.add_box(3.25, -0.81, 0.122, 1.00, 0.95, 0.52, 'BC9F76')
                m.add_box(3.25, -0.81, 0.68, 1.04, 0.95, 0.126, '4D666A')
                for j in (3.01, 3.36, 3.60):
                    m.add_box(j, -0.62, 0.818, 0.16, 0.055, 0.09, 'EAC480')
            if level >= 3:
                m.add_tube((3.68, 0.96, 0.153), (3.68, 0.96, 2.40), 0.58, 'B2BFBB', 14)
                m.add_tube((3.68, 0.96, 2.39), (3.68, 0.96, 2.59), 0.57, 'A4B8B4', 14, 0.42)
                for z in (0.63, 1.64, 2.26):
                    m.add_tube((3.68, 0.96, z), (3.68, 0.96, z + 0.076), 0.594, '69706B', 14)
                m.add_box(-0.18, 2.04, 0.14, 4.85, 0.59, 0.49, '828175')
                for x in (-1.83, -0.55, 0.79, 2.00):
                    m.add_box(x, 2.03, 0.635, 1.05, 0.51, 0.059, '9B9989')
            for side in (-1, 1):
                x = side * (width / 2 - 0.18)
                rail = _HarborMesh()
                for y in (-depth / 2 + 0.19, depth / 2 - 0.19):
                    rail.add_tube((x, y, 0.12), (x, y, 0.94), 0.052, '758B8D', 5)
                rail.add_tube((x, -depth / 2 + 0.19, 0.86), (x, depth / 2 - 0.19, 0.86), 0.028, '8DA2A0', 5)
                name = 'West waste bay rail' if side < 0 else 'East waste bay rail'
                self.waste_station_rails[level, side] = rail.attach_mesh(section, name)
            m.attach_mesh(section, 'Waste bays and tanks')
            self.facility_lighting.mount(section, (2.25, 0.04, 1.48))
            self._add_scene_text(
                localized_text('waste_scene.sign'), (1.10, -0.005, 1.27), 0.190, 'F1E7CB', parent_node=section
            )

        access = _HarborMesh()
        access.add_box(-2.90, -3.38, 0.015, 0.83, 1.05, 0.04, '87948F')
        access.attach_mesh(root, 'Recycling apron access')
        for level in (1, 2):
            section = root.attachNewNode(f'Recycling station {level}')
            section.setPos(-2.68, -4.49, 0)
            m = _HarborMesh()
            m.add_box(-0.42, -0.17, 0.024, 2.76, 2.10, 0.119, 'A5ADA0')
            m.add_box(-0.28, -0.25, 0.15, 1.52, 1.20, 0.88, '6B7163')
            m.add_box(-0.28, -0.25, 1.03, 1.52, 0.92, 0.29, '616A56')
            m.add_box(-0.28, -0.13, 1.31, 1.16, 0.57, 0.115, 'A0A38E')
            m.add_box(-0.28, -0.73, 0.36, 1.11, 0.023, 0.24, '4F5649')
            m.add_box(-0.28, -0.749, 0.57, 1.11, 0.035, 0.026, 'DAB76F')
            if level == 2:
                m.add_box(-1.27, 0.08, 0.16, 0.79, 0.71, 0.56, 'AF8F63')
                m.add_tube((-0.98, -0.35, 0.72), (-0.45, -0.35, 1.38), 0.095, 'B8A077', 7)
                m.add_tube((0.25, 0.12, 1.34), (0.25, 0.12, 1.92), 0.109, 'ADC3B9', 9)
                m.add_tube((0.25, 0.12, 1.90), (0.50, 0.12, 1.90), 0.113, '858E7F', 9)
                m.add_box(-0.02, -0.15, 1.44, 0.32, 0.46, 0.22, '6A7068')
            m.attach_mesh(section, 'Waste sorting and compaction line')
            self.facility_lighting.mount(section, (-0.28, -0.71, 1.18))
            self._add_scene_text(
                localized_text('waste_scene.recycling'), (-0.28, -0.756, 0.71), 0.11, 'E6EACB', parent_node=section
            )
            section.hide()
            self.waste_recycling_stages[level] = section

    @staticmethod
    def _waste_station_tank(mesh, x, y, radius, tint):
        for dy in (-0.68, 0.68):
            mesh.add_box(x, y + dy, 0.125, radius * 1.52, 0.25, 0.22, '686A63')
        z = radius + 0.30
        mesh.add_tube((x, y - 1.12, z), (x, y + 1.08, z), radius, tint, 14)
        mesh.add_tube((x, y - 1.29, z), (x, y - 1.12, z), radius * 0.77, 'AFB2AA', 12, radius)
        for dy in (-0.69, 0.65):
            mesh.add_tube((x, y + dy, z), (x, y + dy + 0.092, z), radius + 0.025, '737670', 14)
        mesh.add_tube((x, y + 0.52, z + radius - 0.025), (x, y + 0.52, z + radius + 0.25), 0.095, 'B6C3B7', 9)
        mesh.add_tube((x, y + 0.52, z + radius + 0.25), (x + 0.20, y + 0.52, z + radius + 0.25), 0.096, 'D3AB70', 9)
        mesh.add_box(x, y - 1.306, z - 0.11, 0.28, 0.021, 0.235, 'F0CA80')

    def _sync_waste_station(self, game):
        expanding = game.waste_station['station_ready_day'] > game.day
        signature = game.waste_station_level, game.waste_recycling_level, expanding
        if self.waste_station_signature == signature:
            return
        self.waste_station_signature = signature
        level, recycling, _ = signature
        # Opening the adjoining bay requires clearing that edge of the existing pad.
        open_side = -1 if level == 1 else 1
        for stage, node in self.waste_station_stages.items():
            node.show() if stage == level else node.hide()
        for (stage, side), node in self.waste_station_rails.items():
            node.hide() if expanding and stage == level and side == open_side else node.show()
        for stage, node in self.waste_recycling_stages.items():
            node.show() if stage == recycling else node.hide()

    def _build_waste_model(self, root, *, sign_model=True):
        m = _HarborMesh()
        m.add_box(0, 0, -0.06, 7.8, 6.1, 0.24, 'ABBAAD')
        hall, annex = self.WASTE_POWER_BUILDINGS
        for (x, y, width, depth, height), siding in ((hall, '887C69'), (annex, '706D61')):
            m.add_box(x, y, 0.1, width, depth, height, siding)
        m.add_box(*hall[:2], 3.55, 4.9, 5.04, 0.23, 'A8A89B')
        m.add_box(*annex[:2], 2.8, 1.54, 3.47, 0.17, '96988E')
        for x in (-2.48, -1.19, 0.10):
            m.add_box(x, -2.35, 0.47, 0.9, 0.085, 1.92, '505149')
            for z in (0.85, 1.2, 1.55, 1.9):
                m.add_box(x, -2.41, z, 0.86, 0.035, 0.06, '8E8F80')
        for x, y, top in self.WASTE_POWER_CHIMNEYS:
            m.add_tube((x, y, 0.12), (x, y, top), 0.24, '9DABA6', 12)
            m.add_tube((x, y, top - 0.75), (x, y, top - 0.42), 0.247, 'B9815F', 12)
            m.add_tube((x, y, top - 0.13), (x, y, top), 0.28, '607274', 12)
        m.add_tube((1.5, 0.85, 2.15), (2.0, 0.85, 2.15), 0.17, 'D1B68B', 8)
        for x in (-2.15, -0.42):
            m.add_box(x, 1.72, 3.78, 1.11, 0.75, 0.31, '868A80')
        m.attach_mesh(root, 'Power plant')
        if sign_model:
            self._add_scene_text(
                localized_text('yard_scene.waste_plant_model.text_line.1'),
                (-0.64, -2.40, 2.83),
                0.33,
                'F0D9AE',
                parent_node=root,
            )

    def _build_green_infrastructure(self):
        self.green_facility_plots = {}
        self.green_facility_pad_nodes = {}
        self.green_facility_models = {}
        for key, spec in GREEN_INSTALLATIONS.items():
            site = self.scene_root_node.attachNewNode(spec['label'] + ' site')
            site.setPos(*self.GREEN_FACILITY_SITES[key])
            self.green_facility_plots[key] = site
            width, depth = self.GREEN_FACILITY_PADS[key]
            pad = _HarborMesh()
            if key == 'treatment':
                # Drop the unused edge to road grade where the reserve engine turns.
                edge = width / 2
                pad.add_box(0, 0, -0.05, width, depth, 0.064, 'A3AAA0')
                pad.add_box(-0.31, 0, 0.014, width - 0.62, depth, 0.076, 'A3AAA0')
                pad.add_box(-0.255, 0, 0.09, width - 0.73, depth - 0.22, 0.025, 'BEC4B2')
                west, east, half_depth = edge - 0.62, edge - 0.44, depth / 2 - 0.11
                pad.face(
                    (
                        (west, -half_depth, 0.115),
                        (east, -half_depth, 0.014),
                        (east, half_depth, 0.014),
                        (west, half_depth, 0.115),
                    ),
                    'B7BEB0',
                )
            else:
                pad.add_box(0, 0, -0.05, width, depth, 0.14, 'A3AAA0')
                pad.add_box(0, 0, 0.09, width - 0.22, depth - 0.22, 0.025, 'BEC4B2')
            if key == 'waste':
                # The plant spur connects to the internal access road, below the perimeter.
                road_edge = self.ENTRANCE_ROAD_X + 1.89 - self.GREEN_FACILITY_SITES[key][0]
                pad_edge = -width / 2 + 0.19
                spur_center = (road_edge + pad_edge) / 2
                pad.add_box(spur_center, 2.85, 0.006, pad_edge - road_edge, 2.1, 0.048, '7D8882')
                for x in (-3.95, -2.1, 0.0, 2.1, 3.95):
                    pad.add_box(x, -3.55, 0.117, 1.05, 0.08, 0.015, 'DBBC77')
                for y in (-3.49, 3.58):
                    pad.add_box(-4.49, y, 0.113, 0.27, 0.25, 0.54, 'B89C6D')
            self.green_facility_pad_nodes[key] = pad.attach_mesh(site, 'Utility foundations and access')

            root = site.attachNewNode('Installed ' + key)
            self.green_facility_models[key] = root
            m = _HarborMesh()
            if key == 'treatment':
                for x in (-2.5, 0.4):
                    m.add_tube((x, 0, 0.12), (x, 0, 1.55), 1.35, 'B6C4BD', 20)
                    m.add_disc(x, 0, 1.56, 1.20, 1.20, '4D9B9C', 24)
                    m.add_tube((x - 1.12, 0, 1.65), (x + 1.12, 0, 1.65), 0.06, 'DCE3CA', 6)
                    for a in range(0, 360, 45):
                        xx, yy = x + 1.32 * math.cos(math.radians(a)), 1.32 * math.sin(math.radians(a))
                        m.add_tube((xx, yy, 1.45), (xx, yy, 2.06), 0.028, 'D1DBCE', 5)
                m.add_box(3.0, 0.1, 0.115, 1.7, 3.5, 2.185, '90977E')
                m.add_box(3.0, 0.1, 2.3, 1.9, 3.7, 0.17, 'B7B6A8')
                self.facility_lighting.mount(root, (3.0, -1.65, 2.15))
                m.add_tube((-2.5, -1.35, 0.7), (-2.5, -1.81, 0.7), 0.12, 'E7B95C', 8)
                m.add_tube((-2.5, -1.81, 0.7), (0.4, -1.81, 0.7), 0.12, 'E7B95C', 8)
                m.add_tube((0.4, -1.81, 0.7), (0.4, -1.35, 0.7), 0.12, 'E7B95C', 8)
                m.add_box(-0.60, -1.96, 0.115, 2.58, 0.12, 0.55, '4C5546')
                self._add_scene_text(
                    localized_text('yard_scene.green_infrastructure.text_line.1'),
                    (-0.60, -2.027, 0.35),
                    0.26,
                    'F3F1D8',
                    parent_node=root,
                )
            elif key == 'wind':
                # A cast footing with anchored flange visibly carries the wind tower.
                m.add_tube((0, 0, 0.115), (0, 0, 0.31), 1.29, '98A7A4', 12, 1.17)
                m.add_tube((0, 0, 0.31), (0, 0, 0.41), 0.66, '617A7D', 12)
                for index in range(8):
                    angle = math.tau * index / 8
                    x, y = 0.54 * math.cos(angle), 0.54 * math.sin(angle)
                    m.add_tube((x, y, 0.41), (x, y, 0.48), 0.047, 'C9C2A9', 6)
                m.add_tube((0, 0, 0.41), (0, 0, 17), 0.4, 'E0E5D7', 16, 0.18)
                self.facility_lighting.mount(root, (0.0, -0.38, 2.10))
                m.add_box(1.55, 0.93, 0.115, 0.81, 0.90, 0.62, '5D7F7E')
                m.add_box(1.55, 0.93, 0.72, 0.91, 0.99, 0.10, 'BAC4AB')
                m.add_box(1.55, 0.466, 0.34, 0.47, 0.035, 0.14, 'D7B76C')
                m.add_box(0, 0.15, 16.7, 0.65, 1.3, 0.67, 'B2C3B8')
                self.wind_turbine_rotor = root.attachNewNode('Yard turbine rotor')
                self.wind_turbine_rotor.setPos(0, -0.7, 17)
                blades = _HarborMesh()
                blades.add_tube((0, -0.14, 0), (0, 0.14, 0), 0.3, 'F3EAD0', 12)
                for i in range(3):
                    a = math.tau * i / 3
                    dx, dz = math.cos(a), math.sin(a)
                    pts = [
                        (-dz * 0.15, -0.08, dx * 0.15),
                        (dx * 1.2 - dz * 0.31, -0.08, dz * 1.2 + dx * 0.31),
                        (dx * 5.5, -0.08, dz * 5.5),
                        (dx * 1.1 + dz * 0.11, -0.08, dz * 1.1 - dx * 0.11),
                    ]
                    blades.face(pts, 'F0EBD4')
                    blades.face(pts[::-1], 'D3DFD0')
                blades.attach_mesh(self.wind_turbine_rotor, 'Three turbine blades')
                self._add_scene_text(
                    localized_text('yard_scene.green_infrastructure.text_line.2'),
                    (0, -1.7, 0.44),
                    0.28,
                    '234F59',
                    parent_node=root,
                )
            else:
                self._build_waste_model(root)
                self.facility_lighting.mount(root, (-2.35, -2.325, 3.28))
                m.add_tube((0, 0, 0), (0, 0, 0.55), 0.31, '8B9391', 9, 0.42)
                exhaust = m.attach_mesh(root, 'Chimney exhaust geometry')
                self.waste_plant_smoke = []
                for _ in range(6):
                    plume = root.attachNewNode('Power plant smoke')
                    exhaust.instanceTo(plume)
                    plume.setTransparency(TransparencyAttrib.MAlpha)
                    plume.hide()
                    self.waste_plant_smoke.append(plume)
                exhaust.detachNode()
            if key != 'waste':
                m.attach_mesh(root, 'Installed equipment')

            site.hide()
            root.hide()

    def green_facility_hits(self, start, direction, game):
        for key, (x, y, z) in self.GREEN_FACILITY_SITES.items():
            if not game.green[key]['ordered_day']:
                continue
            ready = game.green_ready(key)
            width, depth = self.GREEN_FACILITY_PADS[key]
            # Use the pad and equipment separately so the tower doesn't make its whole plot tall.
            volumes = [
                (
                    (x - width / 2, x + width / 2),
                    (y - depth / 2, y + depth / 2),
                    (z - 0.05, z + (1.1 if not ready else 0.28)),
                )
            ]
            if ready and key == 'wind':
                volumes.append(((x - 0.43, x + 0.43), (y - 0.43, y + 0.43), (z + 0.28, z + 17.4)))
                volumes.append(((x - 5.5, x + 5.5), (y - 0.90, y - 0.48), (z + 11.5, z + 22.5)))
            elif ready and key == 'waste':
                volumes.append(((x - 3.21, x + 3.13), (y - 2.45, y + 2.62), (z + 0.11, z + 3.92)))
                for dx, dy, top in self.WASTE_POWER_CHIMNEYS:
                    volumes.append(
                        ((x + dx - 0.28, x + dx + 0.28), (y + dy - 0.28, y + dy + 0.28), (z + 0.12, z + top))
                    )
            elif ready:
                volumes.append(((x - 3.85, x + 4.0), (y - 1.93, y + 1.97), (z + 0.11, z + 2.47)))
            for bounds in volumes:
                distance = _yard_ray_box(start, direction, bounds)
                if distance is not None:
                    yield distance, 'green_facility', key

    def _build_emergency_scene(self):
        self.fire_response = _FireResponseScene(self)
        m = _HarborMesh()
        z = 1.729
        depth = self.MUSTER_ROWS * self.MUSTER_STEP
        y = self.MUSTER_FRONT + (depth - self.MUSTER_STEP) / 2
        for x0, columns in self.MUSTER_GROUPS:
            width = columns * self.MUSTER_STEP
            x = x0 + (width - self.MUSTER_STEP) / 2
            m.add_box(x, y, z, width, depth, 0.005, '527A61')
            for dx in (-width * 0.30, width * 0.30):
                for dy in (-0.80, 0.80):
                    sd, sy = math.copysign(1.0, dx), math.copysign(1.0, dy)
                    m.face(
                        [
                            (x + dx + sd * 0.30, y + dy + sy * 0.24, z + 0.008),
                            (x + dx - sd * 0.30, y + dy - sy * 0.25, z + 0.008),
                            (x + dx + sd * 0.13, y + dy - sy * 0.24, z + 0.008),
                        ][:: int(-sd * sy)],
                        'DFEAD8',
                    )
        m.attach_mesh(self.scene_root_node, 'Emergency assembly point')
        self.strike_banner = self.scene_root_node.attachNewNode('Staff protest')
        m = _HarborMesh()
        m.add_box(25, 7.91, 3.0, 6.9, 0.12, 1.0, 'B4473A')
        for x in (21.8, 28.2):
            m.add_tube((x, 7.91, 1.7), (x, 7.91, 4.1), 0.06, 'DECCA4', 6)
        m.attach_mesh(self.strike_banner, 'Strike banner')
        self._add_scene_text(
            localized_text('yard_scene.visual_emergencies.text_line.2'),
            (25, 7.82, 3.34),
            0.36,
            'FFF1D0',
            parent_node=self.strike_banner,
        )
        self.strike_banner.hide()

    def _sync_sustainability_facilities(self, game, t, dt):
        self._sync_waste_station(game)
        for key, root in self.green_facility_models.items():
            ready = game.green_ready(key)
            ordered = bool(game.green[key]['ordered_day'])
            plot = self.green_facility_plots[key]
            plot.show() if ordered else plot.hide()
            work = self.facility_construction_scene.active.get(('green', key))
            pad = self.green_facility_pad_nodes[key]
            pad.show() if ready or (work and work['phase'] != 'prepare') else pad.hide()
            root.show() if ready else root.hide()
        if game.green_operating('wind') and game.weather in WIND_GENERATION_INDEX:
            wind_speed = game.marine_conditions()['wind_speed']
            tempo_rotor = min(82.0, 15.0 + 3.3 * wind_speed)
            self.wind_turbine_rotor.setR((self.wind_turbine_rotor.getR() + dt * tempo_rotor) % 360)
        # Use the current dispatch, since utility_day records the last charged shift.
        exhaust_visible = game.green_operating('waste') and game.utility_projection()['waste_used_kwh'] > 0
        drift = 2.4 if game.weather in ('storm', 'strong_winds') else 1.6
        for i, plume in enumerate(self.waste_plant_smoke):
            if exhaust_visible:
                x, y, z = self.WASTE_POWER_CHIMNEYS[i % len(self.WASTE_POWER_CHIMNEYS)]
                q = (t * 0.22 + (i // 2) / 3 + (i % 2) * 0.16) % 1
                plume.setPos(x + q * drift, y + q * 1.3, z + q * 3.1)
                plume.setScale(0.72 + q * 1.6)
                plume.setColorScale(1, 1, 1, 0.36 * (1 - q))
                plume.show()
            else:
                plume.hide()
        self.fire_response.update(game, t, dt)
        self.strike_banner.show() if game.strike else self.strike_banner.hide()
