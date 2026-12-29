"""Land around the yard: ground, verges, roads, pavement, hills, horizon and seasons."""

import math
import random

from yard_sim.scene.coastal_grass import build_grass_surface
from yard_sim.scene.geometry import _harbor_color, _HarborMesh
from yard_sim.scene.grass_tufts import build_grass_tufts
from yard_sim.scene.intertidal_shore import build_intertidal_shore


class _HarborLandscape:
    """Build the landscape and roads around the yard and colour them by season."""

    def _build_landscape(self, m):
        # The continuous shoreline runs beneath the fill and leaves the quay open to the river.
        rng = random.Random(2811)
        land_surface = self.SHORE_GROUND_HEIGHT
        border = []
        for x in range(-270, 271, 6):
            separation_distance = max(0.0, -61.6 - x, x - 33.5)
            land_relief = rng.uniform(-1.25, 1.25) if abs(x) <= 156 else 1.25 * math.sin(x * 0.39)
            wave_contour = land_relief * min(1.0, separation_distance / 14.0)
            border.append((x, 30.2 + 14.0 * (1 - math.exp(-separation_distance / 30.0)) + wave_contour))
        self.intertidal_shore = build_intertidal_shore(self.scene_root_node, border)
        for (x, y), (xx, yy) in zip(border, border[1:]):
            m.face([(x, y - 3.0, -0.25), (xx, yy - 3.0, -0.25), (xx, yy, land_surface), (x, y, land_surface)], 'C1B595')
        self.shore_terrain = build_grass_surface(self.scene_root_node, border, land_surface, self.PUBLIC_ROAD_Y)
        self.grass_tufts = build_grass_tufts(self.scene_root_node, border, land_surface, self.PUBLIC_ROAD_Y)
        for left_edge, right_edge in ((-61.58, self.ENTRANCE_ROAD_X - 1.98), (self.ENTRANCE_ROAD_X + 1.98, 33.48)):
            m.face(
                [
                    (left_edge, 31.92, 1.67),
                    (right_edge, 31.92, 1.67),
                    (right_edge, 33.2, land_surface + 0.006),
                    (left_edge, 33.2, land_surface + 0.006),
                ],
                'A2A99C',
            )
        self._build_access_road(m)
        self._build_roadside_verge()
        # Pedestrian space at the entrance connects to the public road.
        m.add_box(23.0, 34.9, land_surface, 10.8, 3.25, 0.012, 'B9BCAB')
        m.add_box(26.7, 41.2, land_surface, 1.8, 9.7, 0.012, 'B9BCAB')
        m.add_box(-12.15, 45.5, land_surface, 79.5, 1.22, 0.014, 'B9BCAB')
        plaza_left, plaza_right = 16.4, 28.52
        plaza_front, plaza_back = self.SECURITY_GATE_Y + 0.43, self.PUBLIC_ROAD_Y - 3.16
        self._paint_surface(
            m,
            (plaza_left + plaza_right) / 2,
            (plaza_front + plaza_back) / 2,
            land_surface + 0.015,
            plaza_right - plaza_left,
            plaza_back - plaza_front,
            'B8BCA9',
        )
        self._paint_surface(m, self.SECURITY_PEDESTRIAN_X, 47.95, land_surface + 0.018, 1.32, 5.14, 'D1D2B8')
        self._paint_surface(m, 27.22, 45.6, land_surface + 0.019, 2.28, 1.03, 'D1D2B8')
        # Paths connect the plots and the public sidewalk.
        for x, y, width, depth in ((-50.9, 45.5, 2.3, 1.05), (2.85, 45.54, 1.28, 1.18), (21.8, 45.4, 1.54, 1.42)):
            m.add_box(x, y, land_surface + 0.015, width, depth, 0.008, 'CDD0B6')
        beyond_road = self.PUBLIC_ROAD_Y + 7.0
        available_groups = (
            (-70.0, 39.0, 4),
            (-35.0, beyond_road + 4.0, 5),
            (-15.0, beyond_road, 3),
            (1.0, beyond_road, 3),
            (38.0, beyond_road + 4.0, 4),
            (-71.0, beyond_road, 6),
            (-48.0, beyond_road + 9.0, 6),
            (14.0, beyond_road + 5.0, 6),
            (51.0, beyond_road + 11.0, 6),
            (76.0, beyond_road, 5),
        )
        evergreen, deciduous = _HarborMesh(), _HarborMesh()
        for group, (xx, yy, n) in enumerate(available_groups):
            for k in range(n):
                broadleaf = (group + k) % 3 != 0
                leaves = deciduous if broadleaf else evergreen
                x = xx + rng.uniform(-4.8, 4.8)
                y = yy + rng.uniform(0, 3.5)
                z = land_surface
                h = rng.uniform(2.6, 4.7)
                m.add_disc(x + 0.55, y + 0.18, z + 0.005, 1.62, 0.83, '91A38A', 10)
                m.add_tube((x, y, z), (x + 0.08, y, z + h * 0.76), 0.14, '6F7364', 7, 0.085)
                for v in range(3):
                    rotation_angle = math.tau * v / 3 + rng.random() * 0.8
                    dx, dy = math.cos(rotation_angle) * 0.7, math.sin(rotation_angle) * 0.7
                    high = z + h + rng.uniform(-0.38, 0.21)
                    m.add_tube((x, y, z + h * 0.55), (x + dx, y + dy, high - 0.42), 0.08, '7C7D69', 5, 0.045)
                    rr = rng.uniform(0.94, 1.42)
                    if broadleaf:
                        tx, ty = x + dx, y + dy
                        m.add_tube(
                            (tx, ty, high - 0.63),
                            (tx + dx * 0.70, ty + dy * 0.53, high + 0.09),
                            0.043,
                            '796F5C',
                            5,
                            0.023,
                        )
                        m.add_tube(
                            (tx, ty, high - 0.67),
                            (tx + dy * 0.60, ty - dx * 0.62, high - 0.25),
                            0.038,
                            '827662',
                            5,
                            0.017,
                        )
                    leaves.add_tube(
                        (x + dx, y + dy, high - 0.91), (x + dx, y + dy, high - 0.35), rr * 0.35, '5B806F', 7, rr
                    )
                    color = rng.choice(('739580', '779C84', '739382'))
                    leaves.add_tube(
                        (x + dx, y + dy, high - 0.35), (x + dx + 0.08, y + dy, high + 0.1), rr, color, 7, rr * 0.40
                    )
        self.evergreen_crowns = evergreen.attach_mesh(self.scene_root_node, 'Evergreen crowns')
        self.deciduous_crowns = deciduous.attach_mesh(self.scene_root_node, 'Deciduous crowns')

    def _build_roadside_verge(self):
        # Plant the far side of the public road, beyond the yard's walking routes.
        rng = random.Random(5749)
        mesh = _HarborMesh()
        road_edge = self.PUBLIC_ROAD_Y + 2.86
        ground = self.SHORE_GROUND_HEIGHT
        for center_x in (-62.0, -39.0, -23.0, -1.0, 24.0, 45.0, 64.0):
            for index in range(3):
                x = center_x + index * 1.25 + rng.uniform(-0.37, 0.37)
                y = road_edge + rng.uniform(2.22, 3.72)
                width = rng.uniform(0.33, 0.69)
                height = rng.uniform(0.29, 0.58)
                mesh.add_disc(x + 0.11, y - 0.10, ground + 0.016, width * 1.1, width * 0.69, '8FA489', 8)
                mesh.add_tube((x, y, ground), (x, y, ground + height * 0.55), width * 0.57, '718C6F', 6, width)
                mesh.add_tube(
                    (x, y, ground + height * 0.55),
                    (x + 0.07, y - 0.06, ground + height),
                    width,
                    rng.choice(('7C9C7D', '8CA779', '86A386')),
                    6,
                    width * 0.22,
                )
        self.roadside_vegetation = mesh.attach_mesh(self.scene_root_node, 'Roadside grasses and scrub')

    @classmethod
    def road_elevation(cls, y):
        outcome_fraction = (y - cls.ROAD_RAMP_START_Y) / (cls.ROAD_RAMP_END_Y - cls.ROAD_RAMP_START_Y)
        return cls.ACCESS_ROAD_HEIGHT + (cls.SHORE_GROUND_HEIGHT - cls.ACCESS_ROAD_HEIGHT) * max(
            0.0, min(1.0, outcome_fraction)
        )

    def _build_access_road(self, m):
        x = self.ENTRANCE_ROAD_X
        start, end_value = self.ROAD_RAMP_START_Y, self.ROAD_RAMP_END_Y
        a, b = self.ACCESS_ROAD_HEIGHT, self.SHORE_GROUND_HEIGHT
        via = '737F7C'
        # The road and truck positions share the same sloped elevation profile.
        m.add_box(x, (9.4 + start) / 2, a - 0.028, 3.82, start - 9.4, 0.028, via)
        m.face([(x - 1.91, start, a), (x + 1.91, start, a), (x + 1.91, end_value, b), (x - 1.91, end_value, b)], via)
        for side in (-1, 1):
            xx = x + side * 1.91
            points = [(xx, start, a), (xx, end_value, b), (xx, start, b)]
            m.face(points if side == 1 else points[::-1], '9DA69A')
        m.add_box(x, (end_value + self.PUBLIC_ROAD_Y) / 2, b - 0.004, 3.82, self.PUBLIC_ROAD_Y - end_value, 0.008, via)
        m.add_box(0.0, self.PUBLIC_ROAD_Y, b + 0.003, 528.0, 5.7, 0.021, '7D8881')
        # Municipal responders approach from the east on a paved service road.
        # The public traffic lanes are beyond it, including through the gate bend.
        outer = 266.0
        self._paint_surface(m, (x + outer) / 2, self.SERVICE_ROAD_Y, b + 0.016, outer - x, 3.32, '74817E')
        self._paint_surface(m, x + 1.6, self.SERVICE_ROAD_Y - 1.6, b + 0.017, 3.3, 3.3, '74817E')

        for y in (*range(14, 30, 4), *range(37, int(self.PUBLIC_ROAD_Y - 1), 3)):
            m.add_box(x, y, self.road_elevation(y) + 0.008, 0.095, 1.45, 0.007, 'D6D0B5')
        for xx in range(-259, 260, 6):
            if abs(xx - x) > 3.6:
                m.add_box(xx, self.PUBLIC_ROAD_Y, b + 0.028, 2.45, 0.10, 0.006, 'D6D0B5')

    def _build_pavement(self, m):
        # Painted markings, contact shadows, and scale cues in work areas.
        z = 1.716
        color_value = '8F9D94'
        building_shadows = (
            (-17, 15, 15.8, 10, 2.55, -1.22),
            (4, 19.1, 15.6, 9.5, 2.84, -1.42),
            (24.6, 15.5, 4.55, 4.4, 3.2, -1.60),
        )
        container_pads = dict.fromkeys((x, y) for x, y, _ in self.CONTAINER_SITES)
        container_shadows = tuple((x, y, 5.4, 2.34, 1.0, -0.53) for x, y in container_pads)
        for x, y, w, d, dx, dy in building_shadows + container_shadows:
            x0, x1, y0, y1 = x - w / 2, x + w / 2, y - d / 2, y + d / 2
            # These patches are on the concrete, below the painted staging lanes.
            shadow_z = self.WORKSHOP_BASE_Z + 0.001
            m.face(
                [
                    (x0, y0, shadow_z),
                    (x0 + dx, y0 + dy, shadow_z),
                    (x1 + dx, y0 + dy, shadow_z),
                    (x1 + dx, y1 + dy, shadow_z),
                    (x1, y1, shadow_z),
                    (x0, y1, shadow_z),
                ],
                color_value,
            )
        for x in (9.7, 23.7):
            m.face(
                [(x - 0.25, 5.6, z), (x + 0.18, 5.6, z), (x + 3.46, 3.63, z), (x + 3.11, 3.54, z)][::-1], color_value
            )
        m.face([(12.75, 3.29, z), (26.51, 3.29, z), (26.44, 3.65, z), (12.36, 3.65, z)], color_value)
        for x in (-17, -12.6, -21.4, -0.25, 4, 8.25):
            y = 10.00 if x < 0 - 0.5 else 14.30
            for side in (-1, 1):
                self._paint_surface(m, x + side * 1.70, y - 0.65, z + 0.005, 0.075, 1.13, 'DDC17C')
                self._paint_surface(m, x + side * 1.51, y - 1.10, z + 0.005, 0.26, 0.064, 'DDC17C')
            self._paint_surface(m, x, y - 1.20, z + 0.005, 3.43, 0.066, 'DDC17C')
        # Crossbeams and cradles sit in front of the assembly workshop.
        for i in range(3):
            x, y = -2.4 + i * 1.63, 4.9
            for dy in (-0.67, 0.67):
                m.add_tube((x - 0.47, y + dy, 1.69), (x, y + dy, 2.39), 0.061, '87765F', 5)
                m.add_tube((x + 0.47, y + dy, 1.69), (x, y + dy, 2.39), 0.061, '87765F', 5)
            m.add_box(x, y, 2.35, 0.20, 1.76, 0.10, 'AF8B5F')

    def _build_coastal_hills(self):
        # The terrain follows the existing shoreline beyond the public road.
        opaque_parts = (
            (
                range(-156, -59, 6),
                range(60, 127, 6),
                ((-129, 88, 25, 26, 14), (-106, 98, 25, 26, 19), (-87, 85, 22, 25, 12)),
            ),
            (
                range(48, 151, 6),
                range(60, 127, 6),
                ((77, 89, 26, 27, 13), (104, 98, 30, 27, 18), (125, 88, 25, 26, 14)),
            ),
        )
        base, positive_color, coastal_rock = map(_harbor_color, ('A7B79D', '8DA68D', 'A1A392'))
        m = _HarborMesh()
        for xs, ys, crest_points in opaque_parts:
            points = {}
            for x in xs:
                for y in ys:
                    height = max(
                        h * max(0.0, 1.0 - ((x - cx) / rx) ** 2 - ((y - cy) / ry) ** 2) ** 1.35
                        for cx, cy, rx, ry, h in crest_points
                    )
                    height *= 1.0 + 0.09 * math.sin(x * 0.37 + y * 0.24) + 0.07 * math.cos(x * 0.29 - y * 0.30)
                    points[x, y] = (x, y, self.SHORE_GROUND_HEIGHT + height)
            for x, xx in zip(xs, xs[1:]):
                for y, yy in zip(ys, ys[1:]):
                    a, b, c, d = (points[p] for p in ((x, y), (xx, y), (xx, yy), (x, yy)))
                    faces = ((a, b, c), (a, c, d)) if ((x + y) // 6) % 2 else ((a, b, d), (b, c, d))
                    for face in faces:
                        surface_heights = [p[2] - self.SHORE_GROUND_HEIGHT for p in face]
                        if max(surface_heights) < 0.03:
                            continue
                        h = sum(surface_heights) / 3.0
                        rock_color = min(
                            0.78,
                            max(0.0, (h - 8.0) / 12.0 + (max(surface_heights) - min(surface_heights) - 3.0) / 18.0),
                        )
                        grass_patch = min(1.0, h / 4.5)
                        light = math.sin(x * 0.94 + y * 0.78 + face[0][0] * 0.33) * min(0.018, h * 0.008)
                        color_value = tuple(
                            a + grass_patch * (b - a) + rock_color * (c - b) + light
                            for a, b, c in zip(base, positive_color, coastal_rock)
                        )
                        m.face(face, color_value)
        self.coastal_hills = m.attach_mesh(self.scene_root_node, 'Coastal terrain')

    def _build_horizon(self, m):
        self._build_coastal_hills()
        # The landscape turbines belong to the distant hills, outside the working yard.
        for x, y in ((-47, 97), (-29, 104), (-7, 109), (13, 111)):
            m.add_tube((x, y, self.SHORE_GROUND_HEIGHT), (x, y, 10), 0.27, 'B9CAC5', 8, 0.14)
            m.add_box(x, y - 0.09, 9.88, 0.47, 0.70, 0.49, 'D6DAD0')
            g = _HarborMesh()
            for j in range(3):
                a = math.tau * j / 3 + 0.23
                dx, dz = math.cos(a), math.sin(a)
                # Turbine blades with narrow trailing edges.
                pts = [
                    (-dz * 0.12, -0.04, dx * 0.12),
                    (0.91 * dx - 0.22 * dz, -0.04, 0.91 * dz + 0.22 * dx),
                    (3.71 * dx - 0.07 * dz, -0.04, 3.71 * dz + 0.07 * dx),
                    (3.94 * dx, -0.04, 3.94 * dz),
                    (0.64 * dx + 0.095 * dz, -0.04, 0.64 * dz - 0.095 * dx),
                ]
                g.face(pts[::-1], 'D9E1D9')
                g.face(pts, 'D9E1D9')
            n = g.attach_mesh(self.scene_root_node, 'Wind turbine rotor')
            n.setPos(x, y - 0.48, 10.13)
            self.turbine_rotors.append(n)

    def _update_land_season(self, season):
        if season == self.land_season:
            return
        self.land_season = season
        soil, leaves, evergreen, hills = self.LAND_SEASON_COLORS[season]
        for patch in (self.shore_terrain, self.grass_tufts, self.roadside_vegetation):
            patch.setColorScale(*soil, 1.0)
        self.deciduous_crowns.setColorScale(*leaves, 1.0)
        self.deciduous_crowns.hide() if season == 'winter' else self.deciduous_crowns.show()
        self.evergreen_crowns.setColorScale(*evergreen, 1.0)
        self.perimeter_planting.root.setColorScale(*evergreen, 1.0)
        self.coastal_hills.setColorScale(*hills, 1.0)

    # Ground, deciduous leaves, evergreen foliage and coastal hills.
    LAND_SEASON_COLORS = {
        'spring': ((0.95, 1.04, 0.96), (0.94, 1.13, 0.87), (0.95, 1.06, 0.98), (0.97, 1.03, 0.97)),
        'summer': ((1.09, 1.02, 0.79), (1.06, 1.09, 0.87), (0.98, 1.04, 0.91), (1.05, 1.01, 0.89)),
        'autumn': ((1.10, 0.96, 0.74), (1.43, 0.91, 0.48), (0.97, 0.99, 0.87), (1.10, 0.97, 0.80)),
        'winter': ((0.88, 0.93, 0.95), (0.94, 1.0, 1.0), (0.87, 0.96, 1.01), (0.94, 0.98, 1.03)),
    }
