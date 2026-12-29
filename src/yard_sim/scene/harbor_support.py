"""Support buildings of the yard: fire station access, canteen, housing, clinic, laboratory and parking."""

from yard_sim.catalogs.facilities import SUPPORT_BUILDINGS
from yard_sim.resources import localized_text
from yard_sim.scene.fire_garage import BAY_X, PARK_Y, PORTAL_Y, build_station, set_door_opening
from yard_sim.scene.geometry import _HarborMesh


class _HarborSupport:
    """Build the support buildings and their surroundings, and show the ones the yard owns."""

    SUPPORT_BUILDING_SITES = {
        'research': (-26.0, 42.2),
        'canteen': (-4.0, 42.8),
        'parking': (11.6, 41.5),
        'fire_station': (-14.4, 42.3),
        'cafe': (2.85, 42.55),
        'social_housing': (-51.0, 40.6),
        'clinic': (21.8, 42.2),
    }

    # Station-local layout shared by the response vehicles and their access road.
    FIRE_APRON_STALLS = tuple((x, PARK_Y) for x in BAY_X)

    FIRE_ACCESS_BENDS = ((8.70, -7.70), (11.70, -6.20), (16.40, -6.55))

    def set_fire_garage_opening(self, level, index, fraction):
        door = self.fire_garage_doors.get((level, index))
        if door is not None:
            set_door_opening(door, fraction)

    FIRE_JUNCTION_WIDTH = 3.10

    FIRE_APRON_SURFACE = 0.018

    @classmethod
    def _fire_junction_fraction(cls, x):
        start = cls.ENTRANCE_ROAD_X - 1.91 - cls.FIRE_JUNCTION_WIDTH
        return min(1.0, max(0.0, (x - start) / cls.FIRE_JUNCTION_WIDTH))

    @classmethod
    def fire_access_elevation(cls, x, y):
        road = cls.road_elevation(y)
        if y <= 32.0:
            return road  # The elevated working quay continues across the entire yard.
        return cls.SHORE_GROUND_HEIGHT + cls._fire_junction_fraction(x) * (road - cls.SHORE_GROUND_HEIGHT)

    @classmethod
    def fire_road_surface(cls, x, y):
        grade = cls.fire_access_elevation(x, y)
        if y <= 32.0:
            return grade
        return grade + cls.FIRE_APRON_SURFACE * (1.0 - cls._fire_junction_fraction(x))

    def _build_fire_access(self):
        mesh = _HarborMesh()
        station_x, station_y = self.SUPPORT_BUILDING_SITES['fire_station']
        lane_x, lane_y = self.FIRE_ACCESS_BENDS[-1]
        edge = self.ENTRANCE_ROAD_X - station_x - 1.91
        ground = self.FIRE_APRON_SURFACE
        # The wide turnout narrows into the service road beyond the apparatus bays.
        # Consecutive cross-sections share boundaries so the asphalt does not flicker.
        edges = (
            (1.18, -9.24, PORTAL_Y),
            (2.90, -9.41, PORTAL_Y),
            (4.38, -9.78, PORTAL_Y),
            (7.42, -9.78, PORTAL_Y),
            (9.14, -9.39, -2.94),
            (11.70, -8.97, -3.50),
            (14.40, -7.98, -4.13),
            (lane_x, lane_y - 1.54, lane_y + 1.40),
            (edge - self.FIRE_JUNCTION_WIDTH, lane_y - 1.54, lane_y + 1.40),
            (edge, lane_y - 3.10, lane_y + 2.10),
        )
        for (x0, lo0, hi0), (x1, lo1, hi1) in zip(edges, edges[1:-1]):
            mesh.face(((x0, lo0, ground), (x1, lo1, ground), (x1, hi1, ground), (x0, hi0, ground)), '737F7C')
        # Blend the flare into the side of the main road's ramp at its actual elevation.
        start_x, start_lo, start_hi = edges[-2]
        end_x, end_lo, end_hi = edges[-1]

        def junction_vertex(x, y, lift=0.0):
            z = self.fire_road_surface(station_x + x, station_y + y) - self.SHORE_GROUND_HEIGHT
            return x, y, z + lift

        previous = None
        for i in range(25):
            u = i / 24
            apron_x = start_x + u * (end_x - start_x)
            low = start_lo + u * (end_lo - start_lo)
            high = start_hi + u * (end_hi - start_hi)
            row = []
            for apron_y in (low, self.ROAD_RAMP_END_Y - station_y, high):
                row.append(junction_vertex(apron_x, apron_y))
            if previous:
                for j in (0, 1):
                    mesh.face((previous[j], row[j], row[j + 1], previous[j + 1]), '737F7C')
            previous = row
        walk_x = 26.70 - station_x
        for stripe in range(6):
            walk_y = lane_y - 1.13 + stripe * 0.45
            north = self.ROAD_RAMP_END_Y - station_y
            rows = sorted({walk_y - 0.075, walk_y + 0.075, min(walk_y + 0.075, max(walk_y - 0.075, north))})
            for left, right in ((walk_x - 0.825, start_x), (start_x, walk_x + 0.825)):
                for low, high in zip(rows, rows[1:]):
                    mesh.face(
                        tuple(
                            junction_vertex(x, y, 0.004)
                            for x, y in ((left, low), (right, low), (right, high), (left, high))
                        ),
                        'EAE4CB',
                    )
        node = mesh.attach_mesh(self.scene_root_node, 'Fire station access lane')
        node.setPos(station_x, station_y, self.SHORE_GROUND_HEIGHT)
        node.hide()
        return node

    def _build_yard_support(self):
        self.fire_access = self._build_fire_access()
        self.fire_garage_doors = {}
        self.support_level_nodes = {}
        self.previous_support_levels = None
        self.support_worksite_props = {}
        self.previous_support_works = None
        self.charging_scene_active = None
        self.charging_reserved_cars = []
        for key, (x, y) in self.SUPPORT_BUILDING_SITES.items():
            site = self.scene_root_node.attachNewNode(SUPPORT_BUILDINGS[key]['label'])
            site.setPos(x, y, self.SHORE_GROUND_HEIGHT)
            if key == 'parking':
                self.charging_station_scene = self._make_parking_chargers(site)
                self.parking_site = site
                access = _HarborMesh()
                gate_x = self.STAFF_GATE_X - x
                end_y = self.PUBLIC_ROAD_Y - 2.45 - y
                access.add_box((gate_x - 6.0) / 2, 4.65, 0.018, gate_x + 6.0, 1.84, 0.012, '788581')
                access.add_box(gate_x, (4.65 + end_y) / 2, 0.019, 2.78, end_y - 4.65, 0.012, '788581')
                access.add_box(gate_x - 0.46, end_y - 0.70, 0.032, 0.68, 0.15, 0.012, 'DDD6B9')
                access.attach_mesh(site, 'Parking access from the yard gate')
                self.facility_lighting.parking(site)
            for level in range(1, len(SUPPORT_BUILDINGS[key]['levels']) + 1):
                node = site.attachNewNode(f'{key} {level}')
                reserved_car = _HarborMesh() if key == 'parking' else None
                removable = (
                    _HarborMesh()
                    if (key, level)
                    in (
                        ('canteen', 1),
                        ('social_housing', 1),
                        ('social_housing', 2),
                    )
                    else None
                )
                self._build_support_model(node, key, level, reserved_car=reserved_car, removable=removable)
                if reserved_car is not None:
                    self.charging_reserved_cars.append(reserved_car.attach_mesh(node, 'Standard parking space'))
                if removable is not None:
                    self.support_worksite_props[key, level] = removable.attach_mesh(node, 'Existing worksite fittings')
                self._install_campus_lighting(node, key, level)
                node.hide()
                self.support_level_nodes[key, level] = node

    def _install_campus_lighting(self, node, key, level):
        # Each wall-mounted fitting belongs only to its commissioned model.
        fixtures = {
            'cafe': ((1.85, -0.90, 2.33),),
            'canteen': ((-2.26, -2.46, 2.48),),
            'research': ((-2.27, -2.54, 2.75),),
            'social_housing': ((-4.12, -2.05, 2.29),),
            'clinic': ((-2.16, -1.76, 2.48),),
            'fire_station': ((0.82, -1.54, 2.81), (BAY_X[0] + 0.81, PORTAL_Y - 0.14, 3.64)),
        }
        if key in fixtures:
            mounts = fixtures[key]
            if level >= 2:
                second = {
                    'social_housing': (4.11, -1.98, 2.29),
                    'clinic': (2.43, -1.89, 2.81),
                    'research': (4.36, -1.81, 2.28),
                    'fire_station': (BAY_X[1] - 0.86, PORTAL_Y - 0.14, 3.64),
                    'canteen': (2.93, -1.315, 2.18),
                }
                if key in second:
                    mounts += (second[key],)
            self.facility_lighting.mount(node, *mounts)

    def _build_support_model(self, node, key, level, *, sign_models=True, reserved_car=None, removable=None):
        m = _HarborMesh()
        if key == 'parking':
            self._build_staff_parking(m, level, reserved_car=reserved_car)
            m.add_box(-5.1, -3.22, 0.05, 0.58, 0.15, 1.02, '497181')
            if sign_models:
                self._add_scene_text('P', (-5.1, -3.304, 0.49), 0.32, 'EFE5C4', parent_node=node)
        elif key == 'fire_station':
            doors = build_station(node, level)
            for index, door in enumerate(doors):
                self.fire_garage_doors[level, index] = door
            if sign_models:
                self._add_scene_text(
                    SUPPORT_BUILDINGS[key]['sign'], (-0.13, -1.611, 2.40), 0.235, 'F7EBD5', parent_node=node
                )
                for index in range(level):
                    self._add_scene_text(
                        f'0{index + 1}', (BAY_X[index], PORTAL_Y - 0.155, 3.60), 0.21, 'F7EBD5', parent_node=node
                    )
            return
        elif key == 'cafe':
            self._build_yard_cafe(m)
            if sign_models:
                self._add_scene_text(
                    SUPPORT_BUILDINGS[key]['sign'], (0.0, -1.063, 2.20), 0.33, 'F6E6C4', parent_node=node
                )
        elif key == 'social_housing':
            self._build_yard_housing(m, level, removable=removable)
            if sign_models:
                sign = _HarborMesh()
                sign.add_box(-0.06, -2.91, 0.48, 2.27, 0.10, 0.41, '527272')
                for x in (-0.95, 0.84):
                    sign.add_tube((x, -2.91, 0.14), (x, -2.91, 0.52), 0.046, '6F877C', 7)
                sign.attach_mesh(node, 'Housing sign')
                self._add_scene_text(
                    SUPPORT_BUILDINGS[key]['sign'], (-0.06, -2.974, 0.75), 0.21, 'F1E7CF', parent_node=node
                )
        elif key == 'clinic':
            self._build_yard_clinic(m, level)
            if sign_models:
                title = (
                    localized_text('campus_visual.clinic.health_center_sign')
                    if level == 2
                    else SUPPORT_BUILDINGS[key]['sign']
                )
                self._add_scene_text(title, (-0.66, -1.882, 2.26), 0.26, 'F1E9CF', parent_node=node)
        else:
            if key == 'research':
                self._build_yard_laboratory(m, level)
                label_y, label_z = -2.71, 2.40
            else:
                self._build_yard_cafeteria(m, level, removable=removable)
                label_y, label_z = -2.62, 2.08
            if sign_models:
                self._add_scene_text(
                    SUPPORT_BUILDINGS[key]['sign'], (0, label_y, label_z), 0.31, 'F1E7CF', parent_node=node
                )
        m.attach_mesh(node, 'Support facility')

    @staticmethod
    def _patio_seat(mesh, x, y, floor, seat, width, depth, thickness, color):
        mesh.add_box(x, y, seat, width, depth, thickness, color)
        for dx in (-width * 0.34, width * 0.34):
            for dy in (-depth * 0.34, depth * 0.34):
                mesh.add_box(x + dx, y + dy, floor, 0.034, 0.034, seat - floor, '695E50')

    @classmethod
    def _build_yard_cafe(cls, m):
        m.add_box(0, -0.04, 0.012, 5.44, 6.62, 0.12, 'C3B896', top_spacing=1.0)
        m.add_box(0, -1.84, 0.133, 5.29, 2.81, 0.022, 'AEAA90', top_spacing=1.0)
        m.add_box(0, 0.84, 0.132, 4.50, 3.46, 2.28, 'DAAC73')
        m.add_box(0, 0.84, 2.40, 4.64, 3.60, 0.14, '79494A')
        m.add_box(0, 0.84, 2.54, 4.79, 3.74, 0.12, 'A76D57')
        m.add_box(0, -0.96, 1.88, 4.49, 0.18, 0.47, '416A5E')
        m.add_box(0.01, -0.974, 0.155, 1.0, 0.19, 1.54, '536765')
        m.add_box(0.22, -1.080, 0.48, 0.05, 0.036, 0.13, 'EAC77E')
        for x in (-1.34, 1.34):
            m.add_box(x, -0.957, 0.47, 1.31, 0.17, 1.04, '789E96')
            m.add_box(x, -1.055, 0.47, 0.045, 0.03, 1.04, 'E5C792')
            m.add_box(x, -1.06, 0.41, 1.34, 0.12, 0.072, 'EAD09A')
        for i in range(10):
            x = -1.91 + 0.42 * i
            left, right = x - 0.22, x + 0.22
            hue = 'E3C595' if i % 2 else '5E8775'
            m.face([(left, -1.92, 1.74), (right, -1.92, 1.74), (right, -0.92, 2.01), (left, -0.92, 2.01)], hue)
            m.add_box(x, -1.92, 1.64, 0.42, 0.035, 0.105, hue)
        for x, y in ((-1.66, -2.54), (1.66, -2.54)):
            m.add_tube((x, y, 0.16), (x, y, 0.68), 0.048, '5F665D', 7)
            m.add_tube((x, y, 0.65), (x, y, 0.715), 0.31, '977153', 12)
            for dx in (-0.43, 0.43):
                cls._patio_seat(m, x + dx, y, 0.155, 0.35, 0.22, 0.25, 0.057, 'C68959')
                m.add_box(x + dx * 1.17, y, 0.32, 0.045, 0.25, 0.27, '806851')
        m.add_box(1.83, 2.45, 2.66, 0.62, 0.46, 0.30, 'B79074')
        m.add_tube((-2.26, -2.97, 0.16), (-2.26, -2.97, 0.43), 0.16, '86664E', 10, 0.215)
        m.add_tube((-2.26, -2.97, 0.40), (-2.26, -2.97, 0.75), 0.17, '68806A', 11, 0.09)

    @staticmethod
    def _build_yard_housing(m, level, *, removable=None):
        m.add_box(0, 0, 0.012, 13.36, 10.58, 0.10, 'A9B193', top_spacing=1.0)
        m.add_box(0.0, -2.58, 0.114, 10.85, 1.40, 0.037, 'C8C6A7', top_spacing=1.0)
        m.add_box(0, 1.20, 0.114, 1.14, 8.01, 0.035, 'C2C3A3')
        m.add_box(0, 5.02, 0.114, 3.05, 0.53, 0.035, 'C2C3A3')
        blocks = [(-3.3, 0.29, 2, 'DBC7A5', 'A15F54')]
        if level >= 2:
            blocks.append((3.28, 0.36, 2 if level == 2 else 3, 'C9C6B9', '81786D'))
        for x, y, floors, walls, roof in blocks:
            width, depth = 4.82, 4.68
            face = y - depth / 2
            height = 0.15 + 1.63 * floors
            m.add_box(x, y, 0.115, width + 0.19, depth + 0.26, 0.115, 'C1B59B')
            m.add_box(x, y, 0.144, width, depth, height, walls)
            for storey in range(floors):
                z = 0.17 + storey * 1.63
                m.add_box(x, face - 0.045, z + 1.50, width + 0.08, 0.14, 0.094, 'E0D3B7')
                for ix in (-1.55, 0, 1.55):
                    centre = x + ix
                    if storey == 0 and ix == 0:
                        m.add_box(centre, face - 0.09, z, 0.66, 0.18, 1.33, '537274')
                    else:
                        m.add_box(centre, face - 0.055, z + 0.44, 0.82, 0.12, 0.79, 'EBDFC0')
                        m.add_box(centre, face - 0.123, z + 0.53, 0.68, 0.025, 0.61, '799D9E')
                        m.add_box(centre, face - 0.146, z + 0.53, 0.035, 0.033, 0.61, 'D6CCAC')
                        if storey:
                            m.add_box(centre, face - 0.29, z + 0.32, 0.92, 0.50, 0.105, 'BEB898')
                            m.add_box(centre, face - 0.54, z + 0.40, 0.92, 0.056, 0.29, '97A591')
                for oy in (-1.33, 0.12, 1.34):
                    m.add_box(x + width / 2 + 0.039, y + oy, z + 0.54, 0.094, 0.52, 0.68, '809F9C')
            roof_floor = height + 0.15
            roof_mesh = removable if removable is not None and level == 2 and x > 0 else m
            for side, tone in ((-1, roof), (1, '8B665C' if x < 0 else '6F675F')):
                a = y + side * (depth / 2 + 0.16)
                points = [
                    (x - width / 2 - 0.15, a, roof_floor),
                    (x + width / 2 + 0.15, a, roof_floor),
                    (x + width / 2 + 0.15, y, roof_floor + 0.71),
                    (x - width / 2 - 0.15, y, roof_floor + 0.71),
                ]
                roof_mesh.face(points if side == -1 else points[::-1], tone)
                roof_mesh.face(
                    [
                        (x - width / 2 - 0.15, a, roof_floor),
                        (x - width / 2 - 0.15, y, roof_floor + 0.71),
                        (x - width / 2 - 0.15, y, roof_floor),
                    ][::-side],
                    walls,
                )
                roof_mesh.face(
                    [
                        (x + width / 2 + 0.15, a, roof_floor),
                        (x + width / 2 + 0.15, y, roof_floor + 0.71),
                        (x + width / 2 + 0.15, y, roof_floor),
                    ][::side],
                    walls,
                )
            roof_mesh.add_tube(
                (x - width / 2 - 0.14, y, roof_floor + 0.71),
                (x + width / 2 + 0.14, y, roof_floor + 0.71),
                0.075,
                roof,
                7,
            )
        for x in (-5.28, -3.05, 3.28, 5.29):
            m.add_box(x, -3.54, 0.123, 1.52, 0.73, 0.18, 'BDA78B')
            m.add_box(x, -3.55, 0.303, 1.31, 0.57, 0.105, '749479')
        for x, y in ((-5.11, 3.72), (5.15, 3.75)):
            m.add_disc(x, y, 0.115, 1.04, 0.82, '92A488', 13)
            m.add_tube((x, y, 0.14), (x, y, 1.06), 0.075, '806850', 8)
            m.add_tube((x, y, 0.64), (x, y, 1.47), 0.43, '799C6E', 10, 0.29)
            m.add_tube((x, y, 1.26), (x - 0.08, y, 1.75), 0.29, '88A979', 10, 0.09)
        if level == 1:
            garden = removable if removable is not None else m
            garden.add_box(3.20, 0.40, 0.116, 4.72, 4.99, 0.054, '9EB187')
            for y in (-0.70, 0.55, 1.80):
                garden.add_box(3.20, y, 0.17, 3.38, 0.68, 0.18, 'A89472')
                garden.add_box(3.20, y, 0.35, 3.13, 0.42, 0.079, '81976A')
        if level >= 2:
            m.add_box(0, -3.60, 0.15, 0.95, 0.92, 0.066, 'A5A890')
            m.add_tube((0, -3.60, 0.21), (0, -3.60, 0.95), 0.043, '6B7E77', 8)
            m.add_tube((0, -3.60, 0.93), (0, -3.60, 1.08), 0.26, 'E5C899', 10)
        if level == 3:
            for x in (-1.0, 1.0):
                m.add_tube((x, -4.30, 0.113), (x, -4.30, 1.75), 0.044, '677B71', 7)
            m.add_box(0, -4.30, 1.75, 2.27, 0.96, 0.16, 'A77854')
            m.add_box(0, -4.28, 0.59, 1.25, 0.38, 0.086, 'A77854')
            m.add_box(0, -4.36, 0.30, 1.16, 0.13, 0.32, '6D8173')

    @staticmethod
    def _build_yard_clinic(m, level):
        m.add_box(0, 0.03, 0.01, 7.31, 6.80, 0.11, 'BFC7B8', top_spacing=1.0)
        m.add_box(0, -2.48, 0.122, 6.82, 1.71, 0.036, 'A6B5AE', top_spacing=1.0)
        m.add_box(-0.66, 0.24, 0.13, 4.54, 4.0, 2.58, 'E8E5D8')
        m.add_box(-0.66, 0.24, 2.68, 4.73, 4.13, 0.20, '858B83')
        m.add_box(-0.66, -1.80, 1.99, 4.57, 0.14, 0.46, '537E73')
        m.add_box(-0.80, -1.86, 0.153, 1.19, 0.15, 1.63, '688F91')
        m.add_box(-0.79, -1.947, 0.15, 0.065, 0.018, 1.58, 'CFD7BD')
        for x in (-2.04, 0.66):
            m.add_box(x, -1.80, 0.63, 0.89, 0.14, 0.76, '81A8A7')
            m.add_box(x, -1.884, 0.63, 0.035, 0.042, 0.76, 'DCE2CA')
        m.add_box(0.47, 0.88, 2.89, 1.24, 0.72, 0.23, '9EAEA2')
        m.add_box(-1.94, -0.13, 2.89, 1.03, 0.66, 0.096, 'A3B2A1')
        # A green first-aid sign above the entrance reads at harbor distances.
        m.add_box(-0.69, -1.42, 2.89, 0.99, 0.27, 0.92, '529D7D')
        m.add_box(-0.69, -1.569, 3.20, 0.76, 0.022, 0.21, 'EBF0D6')
        m.add_box(-0.69, -1.571, 2.98, 0.20, 0.023, 0.65, 'EBF0D6')
        for x in (-1.63, 0.18):
            m.add_tube((x, -2.32, 0.16), (x, -2.32, 1.94), 0.046, '749187', 7)
        m.add_box(-0.72, -2.16, 1.93, 2.12, 0.92, 0.09, 'BBC1B5')
        if level == 2:
            m.add_box(2.44, 0.52, 0.12, 2.20, 4.81, 2.92, 'D3D7CA')
            m.add_box(2.44, 0.52, 3.04, 2.33, 4.97, 0.21, '737D75')
            m.add_box(2.44, -1.909, 0.87, 1.61, 0.13, 1.32, '73A4A9')
            for x in (1.72, 2.44, 3.15):
                m.add_box(x, -1.985, 0.87, 0.06, 0.045, 1.32, 'DDE3CB')
            m.add_box(2.46, -2.33, 0.158, 1.77, 1.88, 0.025, 'BDD1C2')
            for x in (1.60, 2.46, 3.32):
                m.add_box(x, -2.96, 0.187, 0.37, 0.10, 0.027, 'E7EBDD')
            # Park along the apron, clear of the new wing's front glazing.
            ambulance_x, ambulance_y = 2.44, -2.60
            for axle in (-0.58, 0.52):
                for side in (-0.41, 0.41):
                    x, y = ambulance_x + axle, ambulance_y + side
                    m.add_tube((x, y - 0.04, 0.30), (x, y + 0.04, 0.30), 0.152, '424C4B', 9)
            m.add_box(ambulance_x, ambulance_y, 0.225, 1.55, 0.93, 0.50, 'E8E5CD')
            m.add_box(ambulance_x + 0.30, ambulance_y, 0.71, 0.88, 0.93, 0.30, 'DEEEE1')
            m.add_box(ambulance_x - 0.30, ambulance_y, 0.71, 0.10, 0.84, 0.19, '709B9A')
            m.add_box(ambulance_x - 0.09, ambulance_y, 0.79, 0.11, 0.48, 0.07, '659AAB')
            m.add_box(ambulance_x + 0.13, ambulance_y - 0.471, 0.56, 1.13, 0.019, 0.09, '518F7A')

    @staticmethod
    def _build_yard_laboratory(m, level):
        m.add_box(0, 0.29, 0.004, 10.62, 6.60, 0.14, 'B0B8A9', top_spacing=1.0)
        m.add_box(0, 3.82, 0.004, 2.1, 1.58, 0.10, '919D93')
        m.add_box(0, 0, 0.14, 5.45, 5.08, 2.84, 'C7BCAB')
        m.add_box(0, 0, 2.98, 5.68, 5.30, 0.20, '868A87')
        m.add_box(0, -2.59, 2.20, 3.79, 0.10, 0.56, '464B48')
        m.add_box(0, -2.60, 0.15, 0.96, 0.13, 1.92, 'AAA89B')
        for x in (-1.65, 1.65):
            m.add_box(x, -2.55, 0.91, 1.19, 0.09, 1.18, '7CAABB')
            m.add_box(x, -2.598, 0.93, 0.052, 0.05, 1.16, 'CFD9CE')
        if level >= 2:
            m.add_box(3.55, 0.31, 0.14, 2.60, 4.24, 2.40, 'A59F93')
            m.add_box(3.55, 0.31, 2.54, 2.82, 4.47, 0.17, '939793')
            m.add_box(3.57, -1.82, 1.07, 2.10, 0.08, 0.75, '4D7886')
        if level >= 3:
            m.add_box(-0.32, 0.11, 3.18, 4.48, 4.10, 1.91, 'AFAFA7')
            m.add_box(-0.32, 0.11, 5.09, 4.65, 4.30, 0.19, '858B88')
            for x in (-1.68, -0.34, 1.0):
                m.add_box(x, -1.98, 3.65, 1.00, 0.09, 0.76, '82A9B4')
            m.add_tube((-1.31, 0.24, 5.28), (-1.31, 0.24, 6.57), 0.040, '717572', 7)
            m.add_tube((-1.91, 0.24, 6.30), (-0.71, 0.24, 6.30), 0.026, '9D9F9A', 6)
            m.add_box(0.65, 0.42, 5.29, 1.15, 0.81, 0.37, 'ACADA5')

    @classmethod
    def _build_yard_cafeteria(cls, m, level, *, removable=None):
        # Keep the unused west edge of the terrace clear of the fire station wall.
        m.add_box(0.49, 0.26, 0.004, 6.82, 5.86, 0.14, 'C3BFA8', top_spacing=1.0)
        m.add_box(0, 3.25, 0.003, 1.42, 1.16, 0.10, '9DA895')
        m.add_box(-0.67, -0.18, 0.14, 4.19, 4.55, 2.48, 'D5C6A1')
        m.add_box(-0.67, -0.18, 2.62, 4.43, 4.81, 0.19, '9E624D')
        m.add_box(0, -2.47, 1.92, 2.71, 0.14, 0.48, '745236')
        m.add_box(-0.53, -2.52, 1.74, 3.82, 0.66, 0.10, 'C98D61')
        for x in (-1.73, -0.38, 0.73):
            m.add_box(x, -2.47, 0.48, 0.95, 0.08, 1.07, '709B9B')
        if level >= 2:
            m.add_box(2.18, 0.23, 0.14, 2.65, 3.09, 2.17, 'C1B28D')
            m.add_box(2.18, 0.23, 2.31, 2.82, 3.26, 0.16, '8B5C48')
            m.add_box(2.22, -1.35, 1.0, 1.83, 0.07, 0.77, '729C9A')
        tables = ((1.96, -2.02), (2.96, -2.02), (2.63, 2.40)) if level == 2 else ((2.06, -1.5),)
        terrace = removable if removable is not None else m
        for x, y in tables:
            terrace.add_tube((x, y, 0.145), (x, y, 0.77), 0.043, '576764', 7)
            terrace.add_tube((x, y, 0.69), (x, y, 0.755), 0.34, '997956', 9)
            terrace.add_tube((x, y, 0.755), (x, y, 1.34), 0.027, '7D6D56', 7)
            terrace.add_tube((x, y, 1.26), (x, y, 1.47), 0.44, 'D2A064', 12, 0.04)
            for dx in (-0.31, 0.31):
                cls._patio_seat(terrace, x + dx, y, 0.144, 0.31, 0.19, 0.22, 0.045, '906749')

    @staticmethod
    def _build_staff_parking(m, level, *, reserved_car=None):
        m.add_box(0, 0.21, 0.007, 11.44, 9.26, 0.10, '6D7B77', top_spacing=1.0)
        m.add_box(0, 4.34, 0.007, 2.54, 1.03, 0.105, '6D7B77')
        rows = (-2.31, 2.02) if level == 2 else (-2.31,)
        colors = ('A95143', '6596A2', 'D2C399', '9AABB0', 'C4805D', '5F8177')
        for row, y in enumerate(rows):
            for slot, x in enumerate((-3.31, -1.12, 1.08, 3.28)):
                for dx in (-0.98, 0.98):
                    m.add_box(x + dx, y, 0.111, 0.042, 2.76, 0.009, 'DBD0AC')
                if slot == 0 or (row == 0 and slot == 2):
                    continue
                color_value = colors[(row * 3 + slot) % len(colors)]
                car = reserved_car if reserved_car is not None and row == 0 and slot == 3 else m
                car.add_box(x, y, 0.22, 1.21, 2.49, 0.40, color_value)
                car.add_box(x, y + 0.01, 0.62, 1.00, 1.09, 0.25, color_value)
                for dy in (-0.56, 0.56):
                    car.add_box(x, y + dy, 0.65, 0.93, 0.055, 0.15, '51737A')
                for side in (-1, 1):
                    for dy in (-0.73, 0.73):
                        a = x + side * 0.57
                        car.add_tube((a - 0.055, y + dy, 0.25), (a + 0.055, y + dy, 0.25), 0.174, '344347', 8)
                    car.add_box(x + side * 0.41, y - 1.24, 0.44, 0.16, 0.045, 0.08, 'EEE0A1')
        if level == 2:
            for x in (-4.85, 4.59):
                for y in (1.46, 2.86):
                    m.add_tube((x, y, 0.1), (x, y, 1.76), 0.052, '929691', 7)
            m.add_box(-0.13, 2.16, 1.74, 9.72, 1.82, 0.12, 'ABAEA8')

    def _make_parking_chargers(self, parking):
        name = localized_text('charging_scene.sign')
        scene = parking.attachNewNode(name)
        mesh = _HarborMesh()
        y = -4.00
        for x in (1.08, 3.28):
            mesh.add_box(x, -2.31, 0.124, 1.79, 2.70, 0.012, '326966')
            for side in (-1, 1):
                mesh.add_box(x + side * 0.86, -2.31, 0.138, 0.055, 2.64, 0.006, 'A9DBB7')
                stop = x + side * 0.66
                mesh.add_tube((stop, y + 0.04, 0.111), (stop, y + 0.04, 0.59), 0.059, 'C3D8C8', 8)
                mesh.add_tube((stop, y + 0.04, 0.40), (stop, y + 0.04, 0.49), 0.063, '377F75', 8)
            for polygon in (
                ((-0.21, -0.08), (0.08, -0.08), (0.14, 0.39)),
                ((-0.16, -0.36), (0.22, 0.10), (-0.055, 0.10)),
            ):
                mesh.face([(x + dx, -2.27 + dy, 0.143) for dx, dy in polygon], 'BDDDAF')
            mesh.add_box(x, y, 0.115, 0.79, 0.60, 0.10, 'B1B7A8')
            mesh.add_box(x, y, 0.215, 0.55, 0.39, 1.04, '2D786C')
            mesh.add_box(x, y, 1.25, 0.65, 0.47, 0.16, '39635C')
            mesh.add_box(x, y - 0.204, 0.75, 0.40, 0.045, 0.25, '203D3E')
            mesh.add_box(x, y - 0.234, 0.815, 0.21, 0.021, 0.095, '9BF4BC')
            mesh.add_tube((x + 0.28, y, 0.98), (x + 0.43, y, 0.53), 0.031, '293A3B', 8)
            mesh.add_tube((x + 0.43, y, 0.53), (x + 0.40, y - 0.03, 0.44), 0.031, '293A3B', 8)
            mesh.add_tube((x + 0.40, y - 0.03, 0.44), (x + 0.30, y - 0.094, 0.83), 0.031, '293A3B', 8)
            self._add_scene_text(name, (x, y - 0.238, 1.295), 0.117, 'D6FDDC', parent_node=scene)
        mesh.attach_mesh(scene, name)
        scene.hide()
        return scene

    def _sync_support_buildings(self, game):
        charging = bool(getattr(game, 'charging_station_active', False))
        if charging != self.charging_scene_active:
            self.charging_scene_active = charging
            self.charging_station_scene.show() if charging else self.charging_station_scene.hide()
            for car in self.charging_reserved_cars:
                car.hide() if charging else car.show()
        works = tuple(
            (key, level)
            for key, level in self.support_worksite_props
            if game.support_buildings[key]['level'] == level and game.support_buildings[key]['ready_day'] > game.day
        )
        if works != self.previous_support_works:
            for identity, node in self.support_worksite_props.items():
                node.hide() if identity in works else node.show()
            self.previous_support_works = works
        state = tuple((key, info['level']) for key, info in game.support_buildings.items())
        if state == self.previous_support_levels:
            return
        self.previous_support_levels = state
        self.parking_site.show() if game.support_buildings['parking']['level'] else self.parking_site.hide()
        if game.support_buildings['fire_station']['level']:
            self.fire_access.show()
        else:
            self.fire_access.hide()
        for key, level in state:
            for i in range(1, len(SUPPORT_BUILDINGS[key]['levels']) + 1):
                node = self.support_level_nodes[key, i]
                node.show() if i == level else node.hide()
