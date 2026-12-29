"""Breakwaters, harbour arms, their works barge and the breaking sea along them."""

import math
import random

from panda3d.core import (
    TransparencyAttrib,
)

from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.intertidal_shore import build_lighthouse_toe
from yard_sim.scene.lighting import _ShiftLighting


class _HarborDefences:
    """Build and animate the breakwaters, the harbour defences works and the sea breakers."""

    @staticmethod
    def _breakwater_rocks(mesh, points, rng):
        colors = ('526969', '6E7F7B', '84948A', '596F70', '9E9E88')
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            length = math.hypot(bx - ax, by - ay)
            for number in range(math.ceil(length / 1.45) + 1):
                f = min(1.0, number * 1.45 / length)
                x, y = ax + f * (bx - ax), ay + f * (by - ay)
                for band in (-1, 0, 1):
                    jitter_x, jitter_y = rng.uniform(-0.46, 0.46), rng.uniform(-0.46, 0.46)
                    rx = x + jitter_x - band * (by - ay) * 1.46 / length
                    ry = y + jitter_y + band * (bx - ax) * 1.46 / length
                    width = rng.uniform(0.86, 1.48)
                    z = 0.57 - abs(band) * 0.42 + rng.uniform(-0.15, 0.42)
                    mesh.add_tube(
                        (rx, ry, -0.46), (rx + jitter_y, ry - jitter_x, z), width, rng.choice(colors), 5, width * 0.63
                    )

    HARBOUR_ARMS = (
        ((-34.1, 0.5), (-34.1, -20.0), (-33.0, -31.0)),
        ((-33.0, -31.0), (-33.7, -46.0), (-31.7, -56.6), (-29.4, -59.2)),
    )

    BREAKWATER_WORK_CLEARANCE = 9.5

    @staticmethod
    def _breakwater_reach(path, fraction):
        lengths = [math.dist(a, b) for a, b in zip(path, path[1:])]
        remaining = sum(lengths) * fraction
        reach = [path[0]]
        for length, a, b in zip(lengths, path, path[1:]):
            if remaining < length:
                if remaining > 0.0:
                    reach.append(tuple(start + (end - start) * remaining / length for start, end in zip(a, b)))
                break
            reach.append(b)
            remaining -= length
        return tuple(reach)

    BREAKWATER_WORK_BARGE_LENGTH = 6.46

    def _build_breakwater_work_stage(self, tier, phase):
        root = self.scene_root_node.attachNewNode(f'Breakwater {tier} work · {phase}')
        path = self.HARBOUR_ARMS[tier - 1]
        fraction = {'prepare': 0.13, 'foundation': 0.43, 'structure': 0.77, 'finish': 0.97}[phase]
        reach = self._breakwater_reach(path, fraction)
        if phase != 'prepare':
            stone = _HarborMesh()
            self._breakwater_rocks(stone, reach, random.Random(3562 + tier))
            bedding = stone.attach_mesh(root, 'Unfinished rock bedding and armor')
            bedding.setSz({'foundation': 0.35, 'structure': 0.73, 'finish': 0.92}[phase])
        # Temporary marks are smaller and use a construction palette instead of navigation green.
        markers = _HarborMesh()
        for f in (0.13, 0.33, 0.53, 0.74, 0.94):
            mx, my = self._breakwater_reach(path, f)[-1]
            mx += 2.78
            markers.add_tube((mx, my, -0.21), (mx, my, 0.28), 0.28, 'A6644A', 8, 0.24)
            markers.add_tube((mx, my, 0.27), (mx, my, 0.86), 0.074, 'DBAC55', 7)
            markers.add_box(mx + 0.05, my, 0.73, 0.23, 0.038, 0.18, 'E7C273')
        if phase == 'finish':
            for first, last in zip(reach, reach[1:]):
                dx, dy = last[0] - first[0], last[1] - first[1]
                length = math.hypot(dx, dy)
                for offset in range(2, int(length), 4):
                    px, py = first[0] + dx * offset / length, first[1] + dy * offset / length
                    markers.add_box(px, py, 1.06, 0.86, 0.43, 0.20, 'BCAF8D')
        markers.attach_mesh(root, 'Survey marks and crest stock')

        # Work from the head of the arm, clear of the western slipway approach.
        barge = root.attachNewNode('Rock crane work barge')
        x, y = reach[-1]
        barge.setPos(x - 1.12, y - 5.65, 0.02)
        barge.setH(math.degrees(math.atan2(5.65, 1.12)))
        mesh = _HarborMesh()
        length = self.BREAKWATER_WORK_BARGE_LENGTH
        mesh.add_box(0, 0, -0.49, 3.43, length, 0.93, '3C5A61')
        mesh.add_box(0, 0, 0.39, 3.51, length, 0.11, '8A927F')
        mesh.add_box(0, 2.31, 0.53, 1.65, 1.32, 1.09, 'BDC8B6')
        mesh.add_box(0, 3.0, 0.90, 1.30, 0.067, 0.42, '456771')
        for px in (-1.45, 1.45):
            mesh.add_tube((px, -2.52, -1.02), (px, -2.52, 2.65), 0.12, '83968B', 7)
            mesh.add_box(px, -2.52, 2.51, 0.32, 0.32, 0.15, 'CBAD70')
        for index in range(6):
            px, py = (-0.87 + (index % 3) * 0.78), (-0.52 - (index // 3) * 0.77)
            mesh.add_tube((px, py, 0.50), (px + 0.07, py - 0.08, 0.91), 0.42, '777C70', 5, 0.29)
        mesh.add_tube((-0.48, 0.48, 0.50), (-0.48, 0.48, 1.64), 0.49, '718682', 8)
        mesh.add_box(-0.66, 0.48, 1.58, 1.11, 1.13, 0.53, 'D29B4D')
        mesh.add_box(-0.73, 0.94, 2.04, 0.72, 0.63, 0.62, '486B73')
        a, b = (-0.44, 0.44, 2.03), (3.99, 0.44, 6.12)
        for side in (-1, 1):
            mesh.add_tube((a[0], a[1] + side * 0.23, a[2]), (b[0], b[1] + side * 0.1, b[2]), 0.075, 'D7AB59', 5)
        for index in range(6):
            f = index * 0.145
            lo = tuple(x + (y - x) * f for x, y in zip(a, b))
            hi = tuple(x + (y - x) * (f + 0.145) for x, y in zip(a, b))
            mesh.add_tube((lo[0], lo[1] - 0.19, lo[2]), (hi[0], hi[1] + 0.19, hi[2]), 0.049, 'B4874E', 5)
        mesh.attach_mesh(barge, 'Working deck, spuds and crane')
        load = _HarborMesh()
        load.add_tube((3.99, 0.44, 1.30), b, 0.035, '57706C', 6)
        load.add_tube((3.99, 0.44, 1.20), (3.99, 0.44, 1.59), 0.29, 'C19758', 7)
        if phase != 'prepare':
            load.add_tube((3.99, 0.44, 0.62), (3.94, 0.46, 1.24), 0.64, '838C7C', 6, 0.40)
        load.attach_mesh(barge, 'Crane pendant and grab')
        return root, barge, (x - 1.0, y, 1.6)

    def _build_harbour_defences(self):
        rng = random.Random(63379)
        arms = []
        for tier, path in enumerate(self.HARBOUR_ARMS, 1):
            arm = self.scene_root_node.attachNewNode(f'Breakwater {tier}')
            stone = _HarborMesh()
            self._breakwater_rocks(stone, path, rng)
            for (x, y), (dx, dy) in zip(path, path[1:]):
                length = math.hypot(dx - x, dy - y)
                ox, oy = (dy - y) * 0.53 / length, (x - dx) * 0.53 / length
                stone.face(
                    [
                        (x + ox, y + oy, 1.14),
                        (dx + ox, dy + oy, 1.14),
                        (dx - ox, dy - oy, 1.14),
                        (x - ox, y - oy, 1.14),
                    ],
                    'B2AE9D',
                )
            if tier == 1:
                stone.add_box(-34.1, 0.26, -0.20, 2.4, 3.4, 1.49, '8B968D')
            else:
                toes = ((-35.35, -34.0), (-35.6, -46.0), (-33.35, -55.7))
                self._breakwater_rocks(stone, toes, rng)
            x, y = path[-1]
            stone.add_tube((x, y, 0.77), (x, y, 1.10), 0.46, '636F67', 9)
            stone.add_tube((x, y, 1.10), (x, y, 1.66), 0.20, '387761', 8)
            stone.add_tube((x, y, 1.66), (x, y, 1.81), 0.23, 'CFDEC3', 8)
            stone.attach_mesh(arm, 'Rock armor and navigation mark')

            splash = self._breakwater_foam(arm, path, 2.92)
            arms.append((arm, splash))
        self.harbour_defences = tuple(arms)

    @staticmethod
    def _breakwater_foam(parent, path, offset):
        """Soft wash along the rock line without hard cyan triangles."""
        foam = parent.attachNewNode('Riprap wash')
        rng = random.Random(5571)
        for (ax, ay), (bx, by) in zip(path, path[1:]):
            length = math.hypot(bx - ax, by - ay)
            dx, dy = (bx - ax) / length, (by - ay) / length
            nx, ny = dy, -dx
            for count in range(1, int(length), 2):
                distance = count + rng.uniform(-0.33, 0.33)
                side = offset + rng.uniform(-0.31, 0.43)
                span = rng.uniform(0.62, 1.24)
                cx, cy = ax + dx * distance + nx * side, ay + dy * distance + ny * side
                patch = _ShiftLighting._pool(foam, cx, cy, 0.022, span, 0.28, color=(0.52, 0.68, 0.69))
                patch.show()
        foam.flattenStrong()
        foam.setLightOff(1)
        foam.setTransparency(TransparencyAttrib.MAlpha)
        foam.setDepthWrite(False)
        return foam

    def _update_harbour_defences(self, game, t):
        wave = {'storm': 0.76, 'strong_winds': 0.46, 'heavy_rain': 0.34, 'light_rain': 0.28}.get(game.weather, 0.26)
        self.inner_breakwater_foam.setZ(self.tide_offset)
        self.inner_breakwater_foam.setColorScale(1.0, 1.0, 1.0, wave * (0.70 + 0.28 * math.sin(t * 1.64)))
        level = game.breakwater_level
        order = game.harbour_breakwater
        planned = order['target'] if order else level
        pending = planned > level
        signature = id(game), level, planned, game.day if pending else None
        previous = getattr(self, '_breakwater_construction_signature', None)
        if previous is not None and previous[0] == id(game) and signature != previous and planned:
            fleet = getattr(self.app, 'vessel_scene', None)
            if fleet is not None and not fleet.breakwater_clear(planned):
                level, signature = self._harbour_defence_level, previous
        if level and not hasattr(self, 'harbour_defences'):
            self._build_harbour_defences()
        if level != getattr(self, '_harbour_defence_level', None):
            for tier, (arm, _) in enumerate(getattr(self, 'harbour_defences', ()), 1):
                arm.show() if tier <= level else arm.hide()
            self._harbour_defence_level = level
        for i, (_, foam) in enumerate(getattr(self, 'harbour_defences', ())[:level]):
            pulse = 0.72 + 0.26 * math.sin(t * (1.9 + wave) + 1.8 * i)
            foam.setZ(self.tide_offset)
            foam.setColorScale(1.0, 1.0, 1.0, wave * pulse)
        if signature != previous:
            self._breakwater_construction_signature = signature
            moving = getattr(self, '_breakwater_construction_view', None)
            if moving:
                moving[1].hide()
            self._breakwater_construction_view = self._breakwater_work_barge = None
            row = game.facility_construction_site('breakwater', None) if pending else None
            if row:
                if not hasattr(self, 'breakwater_work_stages'):
                    self.breakwater_work_stages = {}
                key = row['level'], row['phase']
                if key not in self.breakwater_work_stages:
                    self.breakwater_work_stages[key] = self._build_breakwater_work_stage(*key)
                node, self._breakwater_work_barge, target = self.breakwater_work_stages[key]
                node.show()
                self._breakwater_construction_view = row, node, target

    def _pose_breakwater_work_barge(self, t):
        if self._breakwater_work_barge is None:
            return
        barge = self._breakwater_work_barge
        heave, pitch, roll = 0.0, 0.0, 0.0
        if self.shader_water_enabled and self.marine_surface is not None:
            heave, pitch, roll = self.marine_surface.boat_motion(
                barge.getX(), barge.getY(), barge.getH(), self.BREAKWATER_WORK_BARGE_LENGTH, t
            )
        barge.setZ(self.tide_offset + 0.03 + heave + 0.045 * math.sin(1.43 * t))
        barge.setP(pitch)
        barge.setR(roll + 0.6 * math.cos(1.38 * t))

    def _build_breakwater(self, m):
        # Harbor light and riprap at the dock entrance.
        m = _HarborMesh()
        r = self.rng
        x, y = 33.5, -13.0
        m.add_box(x, 1, -0.5, 1.60, 29, 1.23, '9C9D88')
        m.add_box(x, 1, 0.735, 1.46, 29, 0.15, 'C7BDA0')
        for _ in range(48):
            yy = r.uniform(-15.6, 12)
            xx = x + r.choice((-1, 1)) * r.uniform(0.85, 1.85)
            z = r.uniform(-0.42, -0.05)
            radius = r.uniform(0.47, 1.32)
            m.add_tube(
                (xx, yy, z),
                (xx + r.uniform(-0.2, 0.2), yy + r.uniform(-0.2, 0.2), z + r.uniform(0.58, 1.22)),
                radius,
                r.choice(('708580', '92A197', '758D8A', 'A2AC9C')),
                5,
                radius * 0.69,
            )
        m.add_tube((x, y, 0.27), (x, y, 1.15), 1.52, 'CBC6AE', 12, 1.41)
        m.add_tube((x, y, 1.15), (x, y, 2.47), 0.74, 'E0DDC7', 10, 0.67)
        m.add_tube((x, y, 2.47), (x, y, 3.30), 0.67, 'BD6148', 10, 0.62)
        m.add_tube((x, y, 3.30), (x, y, 4.12), 0.62, 'ECE7CE', 10, 0.55)
        m.add_tube((x, y, 4.12), (x, y, 4.29), 0.82, '4C696F', 12)
        m.add_tube((x, y, 4.80), (x, y, 5.18), 0.62, 'BC5B43', 10, 0.09)
        m.add_tube((x, y, 5.16), (x, y, 5.52), 0.050, '52696B', 6)
        for i in range(8):
            a = math.tau * i / 8
            b = math.tau * (i + 1) / 8
            p = (x + 0.76 * math.cos(a), y + 0.76 * math.sin(a))
            q = (x + 0.76 * math.cos(b), y + 0.76 * math.sin(b))
            m.add_tube((*p, 4.26), (*p, 4.72), 0.032, '5D6B67', 5)
            m.add_tube((*p, 4.70), (*q, 4.70), 0.037, '5D6B67', 5)
        self.inner_breakwater = m.attach_mesh(self.scene_root_node, 'Inner breakwater and harbor light')
        self.intertidal_lighthouse_toe = build_lighthouse_toe(self.inner_breakwater)
        self.navigation_lights.lighthouse(
            self.inner_breakwater, (x, y, 4.83), receivers=(self.inner_breakwater, self.lighthouse_quay)
        )
        self.inner_breakwater_foam = self._breakwater_foam(
            self.inner_breakwater,
            ((x, -15.3), (x, 12.2)),
            2.47,
        )
        # Enclose all four parallel berth fairways. The eastern mark sits midway
        # between Berth 04 and the deep-berth track used after expansion.
        east = (self.BERTH_POSITIONS_X[-1] + self.MEGA_QUAY[0]) * 0.5
        self.berth_entrance_buoys = tuple(
            self._lateral_mark(self.scene_root_node, 'Navigation buoy', 'berths', bx, self.BERTH_ENTRANCE_Y, color)
            for bx, color in ((self.ENTRANCE_PORT_X, self.PORT_MARK), (east, self.STARBOARD_MARK))
        )

    def _build_sea_breakers(self):
        self.sea_breakers = self.waterline_frame.attachNewNode('Open water waves')
        rng = random.Random(49229)
        rows = []
        # Breakers extend seaward from the longest docks and outside both harbour arms.
        groups = (
            (-47.0, 7, (-106, -81, -55, -30, -6, 19, 44, 70, 96)),
            (-17.0, 3, (-107, -82, -56, -41)),
            (-22.0, 3, (76, 101)),
        )
        profile = ((-5.0, -0.14), (-2.7, 0.14), (-1.3, 0.48), (-0.37, 0.90), (0.18, 1.0), (0.87, 0.66), (1.90, -0.15))
        colors = ('184C62', '245E70', '357885', '4B8F98', '2E6C7D', '184B5E')
        for start, count, centres in groups:
            for row_index in range(count):
                body, foam = _HarborMesh(), _HarborMesh()
                for center in centres:
                    x = center + rng.uniform(-3.4, 3.4)
                    y = rng.uniform(-2.5, 2.5)
                    length = rng.uniform(17.0, 26.0)
                    drift = rng.uniform(-2.4, 2.4)
                    height = rng.uniform(0.73, 1.22)
                    bend = rng.uniform(0.8, 2.5)
                    sections = []
                    for number in range(10):
                        u = number / 9
                        arc = y + bend * math.sin(math.pi * u) + drift * (u - 0.5)
                        swell = height * math.sin(math.pi * u) ** 0.62 * (1.0 + 0.12 * math.sin(7 * u))
                        spacing = 0.58 + 0.42 * math.sin(math.pi * u)
                        sections.append(
                            [
                                (x + (u - 0.5) * length, arc + side * spacing, -0.14 + (z + 0.14) * swell)
                                for side, z in profile
                            ]
                        )
                    for index, (a, b) in enumerate(zip(sections, sections[1:])):
                        for k, color in enumerate(colors):
                            body.face((a[k], b[k], b[k + 1], a[k + 1]), color)
                        if 0 < index < 8 and rng.random() > 0.16:
                            p, q = a[4], b[4]
                            foam.face(
                                (
                                    (p[0], p[1] - 0.62, p[2] + 0.08),
                                    (q[0], q[1] - 0.47, q[2] + 0.09),
                                    (q[0], q[1] + 0.62, q[2] - 0.10),
                                    (p[0], p[1] + 0.40, p[2] - 0.02),
                                ),
                                rng.choice(('DFF4EE', 'C9ECE8', 'AAD4D9')),
                            )
                            foam.face(
                                (
                                    (p[0] - 0.17, p[1] + 0.38, p[2] + 0.21),
                                    (p[0] + 0.44, p[1] + 0.52, p[2] + 0.32),
                                    (p[0] + 0.81, p[1] + 0.91, p[2] + 0.02),
                                ),
                                'BED9D7',
                            )
                group = self.sea_breakers.attachNewNode('Wave row')
                surface = body.attach_mesh(group, 'Rising wave face')
                caps = foam.attach_mesh(group, 'Breaking wave foam')
                for node in (surface, caps):
                    node.setLightOff(1)
                    node.setTwoSided(True)
                caps.setTransparency(TransparencyAttrib.MAlpha)
                caps.setDepthWrite(False)
                rows.append((group, caps, start - row_index * 12.4, rng.random(), rng.uniform(0.87, 1.13)))
        self.sea_breaker_rows = tuple(rows)

    def _update_sea_breakers(self, t, surface):
        root = getattr(self, 'sea_breakers', None)
        if surface.breaking <= 0.17:
            if root is not None:
                root.hide()
            return
        if root is None:
            self._build_sea_breakers()
        self.sea_breakers.show()
        duration = math.tau / surface.wind[2]
        reach = 4.0 + 5.0 * surface.breaking
        height = min(2.8, surface.offshore_height * 0.57)
        for row, caps, y, seed, speed in self.sea_breaker_rows:
            phase = (seed + t * speed / duration) % 1.0
            lift = math.sin(math.pi * phase) ** 0.72
            row.setY(y + reach * (phase - 0.55))
            row.setZ(-0.19 + 0.22 * lift)
            row.setSz(0.03 + height * lift)
            caps.setColorScale(1.0, 1.0, 1.0, lift * surface.breaking)
