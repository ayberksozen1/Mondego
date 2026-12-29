"""Naval details: wordmarks, bridges, masts, turrets, service gantries, cargo modules and service decks."""

import math

from yard_sim.catalogs.facilities import (
    LARGE_NAVAL_SERVICE_TYPES,
    NAVAL_FLAGSHIP_BUILD_TYPE,
)
from yard_sim.scene import (
    auxiliary_hulls,
    navy_artwork,
)


class _NavalDesign:
    """Build the details of naval vessels."""

    def _navy_wordmark(self, *, submarine=False):
        strokes = (
            (((0.0, 0.0), (0.0, 1.0)), ((0.0, 1.0), (0.60, 0.0)), ((0.60, 0.0), (0.60, 1.0))),
            (((0.0, 0.0), (0.30, 1.0)), ((0.30, 1.0), (0.60, 0.0)), ((0.12, 0.38), (0.48, 0.38))),
            (((0.0, 1.0), (0.30, 0.0)), ((0.30, 0.0), (0.60, 1.0))),
            (((0.0, 1.0), (0.30, 0.49)), ((0.60, 1.0), (0.30, 0.49)), ((0.30, 0.49), (0.30, 0.0))),
        )
        center, bottom, length_scale, height = (-0.28, 0.77, 0.46, 0.30) if submarine else (0.57, 0.29, 0.66, 0.36)
        if self.item_type in LARGE_NAVAL_SERVICE_TYPES:
            length_scale, height = 0.72, 0.36
        if self.item_type == NAVAL_FLAGSHIP_BUILD_TYPE:
            center, bottom, length_scale, height = 0.25, 0.34, 0.47, 0.24
        if self.item_type in auxiliary_hulls.COLORS:
            # A single painted strake keeps the diagonal lettering outside the chine.
            center, bottom, length_scale, height = 0.36, 0.275, 0.58, 0.24
        color = '345761' if self.item_type in ('navy_hospital_36', 'navy_medical_19') else 'E5EBE0'

        def position(side, u, v):
            y = center + side * (u - 1.59) * length_scale
            z = bottom + v * height
            if submarine:
                half = 0.28 + (0.165 - 0.28) * ((z - 0.588) / (1.21 - 0.588))
            else:
                width, sheer = self.hull_waterline(self.item_type, y)
                section = self.hull_section_outline(
                    width, sheer, self.item_type in self.FLAT_BOTTOM_HULL_TYPES, self.keel_height(self.item_type)
                )
                lower, upper = next((a, b) for a, b in zip(section, section[1:]) if a[1] <= z < b[1])
                half = lower[0] + (upper[0] - lower[0]) * ((z - lower[1]) / (upper[1] - lower[1]))
            offset = self.TWIN_HULL_TYPES.get(self.item_type, (0.0,))[0]
            if self.item_type == NAVAL_FLAGSHIP_BUILD_TYPE:
                # This is hull paint. Keep the decal inside the vessel's beam.
                return side * min(self.half_beam, half + 0.003), y, z
            return side * (offset + half + 0.014), y, z

        for side in (-1, 1):
            for index, letter in enumerate(strokes):
                offset = index * 0.86
                for (au, av), (bu, bv) in letter:
                    unit = 0.092 / math.hypot(bu - au, bv - av)
                    du, dv = (bv - av) * unit, (au - bu) * unit
                    points = ((au + du, av + dv), (bu + du, bv + dv), (bu - du, bv - dv), (au - du, av - dv))
                    self.m.face(tuple(position(side, offset + u, v) for u, v in points), color, (side, 0.0, 0.0))

    def _navy_bridge(self, y, length, width, z, height, skin, roof):
        raked = self.item_type in ('navy_patrol_16', 'navy_patrol_24', NAVAL_FLAGSHIP_BUILD_TYPE)
        return navy_artwork.wheelhouse(self, y, length, width, z, height, skin, roof, raked=raked)

    def _navy_mast(self, roof):
        x, y, z = self.navy_radar_anchor(self.item_type)
        m = self.m
        base = self._beveled_outline_corners(x, y - 0.16, y + 0.16, 0.13, roof - 0.012, 0.055)
        top = self._beveled_outline_corners(x, y - 0.10, y + 0.10, 0.06, z - 0.12, 0.028)
        m.add_hull_prism(base, top, '859CA2', 'B4C7C5')
        m.add_tube((x, y, z - 0.13), (x, y, z - 0.022), 0.073, 'D3DFDB', 7, 0.045)
        m.add_box(x, y + 0.04, roof + 0.22, 0.43, 0.083, 0.028, 'B8CBC9')

    def _navy_turret_prop(self, y, size, color):
        # A sealed, single-piece display prop. There are no moving parts.
        m = self.m
        z = 0.72 + self.hull_waterline(self.item_type, y)[1]
        m.add_tube((0.0, y, z - 0.008), (0.0, y, z + 0.10 * size), 0.38 * size, '344D60', 9)
        lower = self._beveled_outline_corners(
            0.0, y - 0.36 * size, y + 0.37 * size, 0.34 * size, z + 0.10 * size, 0.125 * size
        )
        upper = self._beveled_outline_corners(
            0.0, y - 0.20 * size, y + 0.30 * size, 0.249 * size, z + 0.39 * size, 0.105 * size
        )
        m.add_hull_prism(lower, upper, color, '9CACB2')
        m.add_box(0.0, y - 0.29 * size, z + 0.20 * size, 0.25 * size, 0.202 * size, 0.11 * size, '465C6D')
        m.add_tube(
            (0.0, y - 0.30 * size, z + 0.277 * size),
            (0.0, y - 0.88 * size, z + 0.296 * size),
            0.059 * size,
            '687F8B',
            6,
            0.045 * size,
        )
        m.add_tube(
            (0.0, y - 0.88 * size, z + 0.296 * size),
            (0.0, y - 0.91 * size, z + 0.297 * size),
            0.048 * size,
            'AAB4AE',
            6,
        )

    def _navy_service_gantry(self, y, *, width, top, color):
        m = self.m
        z = 0.72 + self.hull_waterline(self.item_type, y)[1]
        for side in (-1, 1):
            x = side * width
            for foot_y in (y - 0.32, y + 0.35):
                m.add_box(x, foot_y, z, 0.21, 0.23, 0.084, '546D72')
                m.add_tube((x, foot_y, z + 0.06), (x * 0.86, y + 0.16, top), 0.061, color, 7)
        m.add_box(0.0, y + 0.16, top - 0.068, width * 1.86, 0.13, 0.14, color)
        m.add_tube((-0.14, y + 0.15, top - 0.084), (0.14, y + 0.15, top - 0.084), 0.095, '647D7C', 8)
        m.add_tube((0.0, y + 0.15, top - 0.15), (0.0, y + 0.15, top - 0.46), 0.018, '415961', 6)
        m.add_box(0.0, y + 0.15, top - 0.51, 0.14, 0.12, 0.10, 'DBAF6C')

    def _navy_landing_mark(self, y, width, color):
        m = self.m
        deck = 0.72 + self.hull_waterline(self.item_type, y)[1]
        base = self._beveled_outline_corners(
            0.0, y - width * 0.565, y + width * 0.565, width / 2, deck - 0.012, width * 0.14
        )
        top = [(x, ay, deck + 0.041) for x, ay, _ in base]
        m.add_hull_prism(base, top, '60777A', color)
        z = deck + 0.044
        for i in range(20):
            a, b = math.tau * i / 20, math.tau * (i + 1) / 20

            def mark(angle, radius):
                return width * radius * math.cos(angle), y + width * radius * math.sin(angle), z

            m.face((mark(a, 0.409), mark(b, 0.409), mark(b, 0.38), mark(a, 0.38)), 'C8D6C9', (0, 0, 1))
        for x in (-width * 0.115, width * 0.115):
            m.add_box(x, y, z, 0.063, 0.44 * width, 0.006, 'E3EBDD')
        m.add_box(0.0, y, z + 0.002, 0.28 * width, 0.062, 0.007, 'E3EBDD')

    def _navy_cargo_module(self, x, y, z, dimensions, color):
        width, length, height = dimensions
        self.m.add_box(x, y, z, width, length, height, color)
        for side in (-1, 1):
            self.m.add_box(x + side * width * 0.42, y, z + height, 0.034, length * 0.94, 0.024, 'CABD9F')
            wall = x + side * (width * 0.50 + 0.003)
            for n in (-0.32, -0.11, 0.11, 0.32):
                y0 = y + length * n
                self.m.face(
                    (
                        (wall, y0 - 0.020, z + 0.023),
                        (wall, y0 + 0.020, z + 0.023),
                        (wall, y0 + 0.020, z + height - 0.02),
                        (wall, y0 - 0.020, z + height - 0.02),
                    ),
                    '829191',
                    (side, 0, 0),
                )
        for dx in (-0.23, 0.23):
            lock = x + dx * width
            front = y - length * 0.50 - 0.003
            self.m.face(
                (
                    (lock - 0.014, front, z + 0.031),
                    (lock + 0.014, front, z + 0.031),
                    (lock + 0.014, front, z + height - 0.015),
                    (lock - 0.014, front, z + height - 0.015),
                ),
                'D0CBB3',
                (0, -1, 0),
            )

    def _navy_service_deck(self):
        m, kind = self.m, self.item_type
        deck = self._navy_bridge
        roof = deck(*self.NAVY_BRIDGES[kind])
        if kind == 'navy_patrol_16':
            self._navy_turret_prop(-3.33, 0.90, '768F9A')
            m.add_box(0.0, 2.54, 0.824, 1.40, 2.01, 0.051, 'ADABA6')
            navy_artwork.boarding_boat(self, 0.0, 2.60, 0.875, 2.14, 0.91, 'CC8859')
            for x in (-0.46, 0.46):
                m.add_box(x, 3.26, 0.893, 0.17, 0.61, 0.12, '69838C')
        elif kind == 'navy_patrol_24':
            roof = deck(-0.90, 2.51, 1.53, roof - 0.012, 0.62, 'CECCC7', 'BDBBB6')
            self._navy_turret_prop(-3.64, 1.07, '6E8795')
            m.add_box(0.0, 2.47, 0.826, 1.69, 1.98, 0.057, '898986')
            for side in (-1, 1):
                navy_artwork.vent_casing(self, side * 0.50, 1.66, 0.885, 0.52, 0.86, 0.75, '878784')
                m.add_box(side * 0.53, 3.26, 0.879, 0.33, 0.62, 0.16, '849E9E')
        elif kind == 'navy_training_26':
            m.add_box(0.0, 1.83, 0.83, 1.85, 3.06, 0.047, 'B19E7F')
            for x in (-0.60, 0.60):
                for y in (0.70, 1.43, 2.16, 2.89):
                    m.add_box(x, y, 0.877, 0.41, 0.21, 0.107, 'D8BD8A')
            for x in (-0.77, 0.77):
                for y in (0.60, 2.62):
                    m.add_tube((x, y, 0.87), (x, y, 1.65), 0.027, '839394', 6)
            self.crowned_roof(0.0, 1.61, 1.64, 1.76, 2.30, 0.096, 'C3B183', 0.22)
            m.add_box(0.0, 3.30, 0.878, 0.61, 0.58, 0.149, '718582')
            for y in (0.13, 1.88, 3.59):
                m.add_box(0.0, y, 0.887, 1.47, 0.033, 0.016, 'E2CC9F')
        elif kind == 'navy_logistics_32':
            navy_artwork.deck_panel(self, -4.30, -0.60, 1.10, '848482')
            for y, tones in (
                (-3.47, ('A98462', '708D8B')),
                (-2.26, ('C6A96B', '889597')),
                (-1.05, ('B38C61', '718C93')),
            ):
                for x, tone in zip((-0.51, 0.51), tones):
                    navy_artwork.cargo_saddles(self, x, y, 0.943, 0.75, 1.04)
                    self._navy_cargo_module(x, y, 0.943, (0.75, 1.04, 0.33), tone)
            self._navy_service_gantry(0.27, width=0.76, top=1.96, color='D7AD65')
            navy_artwork.deck_panel(self, -4.73, -4.13, 0.77, '98A6A0')
            for x in (-0.39, 0.39):
                m.add_tube((x, -4.33, 1.0), (x, -4.33, 1.15), 0.101, '53696D', 8)
                m.add_tube((x, -4.33, 1.14), (x, -4.33, 1.18), 0.121, 'B0A98C', 8)
        elif kind == 'navy_survey_29':
            m.add_box(0.0, 2.14, 0.815, 1.63, 2.86, 0.057, '8B8B89')
            m.add_tube((-0.52, 1.56, 1.10), (0.39, 1.56, 1.10), 0.215, '48717A', 10)
            for x in (-0.49, 0.33):
                m.add_tube((x, 1.56, 1.10), (x + 0.06, 1.56, 1.10), 0.251, 'D7AA72', 9)
            self._navy_service_gantry(3.08, width=0.60, top=1.69, color='BD9569')
            for i in range(6):
                a = math.tau * i / 6
                x, y = 0.33 * math.cos(a), 2.72 + 0.33 * math.sin(a)
                m.add_tube((x, y, 0.912), (x, y, 1.36), 0.076, 'DDB56F', 8)
            m.add_tube((0.0, 2.72, 0.88), (0.0, 2.72, 0.94), 0.41, '526D72', 12)
            m.add_tube((0.0, 2.72, 1.36), (0.0, 2.72, 1.405), 0.36, '9AAEA1', 12)
        elif kind == 'navy_rescue_34':
            roof = deck(-0.84, 2.34, 1.56, roof - 0.014, 0.53, 'E2E0DB', 'D6D4CF')
            m.add_box(0.0, -0.12, roof - 0.015, 1.50, 0.24, 0.075, 'CC7952')
            m.add_box(0.0, 2.68, 0.849, 1.80, 2.23, 0.072, '9C8968')
            for x in (-0.48, 0.48):
                navy_artwork.boarding_boat(self, x, 2.63, 0.917, 1.95, 0.72, 'D48450')
                m.add_tube((x * 1.70, 1.96, 0.916), (x * 1.70, 1.96, 1.58), 0.039, '789494', 7)
                m.add_tube((x * 1.70, 1.96, 1.58), (x, 2.18, 1.64), 0.034, 'A8BCAD', 7)
            self._navy_service_gantry(3.63, width=0.65, top=1.66, color='BACBC1')
        elif kind == 'navy_support_44':
            roof = deck(-0.81, 2.52, 1.61, roof - 0.012, 0.55, 'D4D2CD', 'BDBBB6')
            for side in (-1, 1):
                navy_artwork.vent_casing(self, side * 0.56, 0.88, 1.65, 0.42, 0.71, 0.64, '799296')
                m.add_box(side * 0.80, 1.39, 0.878, 0.35, 0.81, 0.23, 'BAA273')
            self._navy_landing_mark(3.30, 1.72, '70706D')
        elif kind == 'navy_hospital_36':
            roof = deck(-1.43, 3.56, 1.62, roof - 0.014, 0.60, 'E2E8E8', 'E0DED9')
            for side in (-1, 1):
                m.add_box(side * 0.88, -0.16, 1.032, 0.030, 2.75, 0.15, 'B6524B')
                for y in (-0.37, 0.69, 1.67):
                    m.add_box(side * 0.86, y, 1.23, 0.014, 0.27, 0.20, '456C72')
            self._navy_landing_mark(3.04, 1.61, '828280')
            # The forward upper roof is clear of the radar and readable from above.
            m.add_box(0.0, -2.40, roof - 0.004, 0.23, 0.86, 0.026, 'B6524B')
            m.add_box(0.0, -2.40, roof - 0.003, 0.82, 0.23, 0.027, 'B6524B')
            for x in (-0.67, 0.67):
                m.add_box(x, 1.32, 1.76, 0.46, 0.99, 0.094, 'E0DDD0')
                m.add_tube((x, 1.09, 1.82), (x, 1.45, 1.82), 0.11, 'D9AE7D', 10)
        elif kind == 'navy_ocean_research_41':
            roof = deck(-1.94, 2.94, 1.73, roof - 0.013, 0.65, 'DFDDD8', 'BDBBB6')
            m.add_box(0.0, 1.73, 0.846, 1.75, 3.09, 0.061, '898987')
            for x, y, tone in ((-0.44, 1.01, '8E9E92'), (0.45, 1.41, 'B48E66'), (0.38, 2.38, '82979F')):
                self._navy_cargo_module(x, y, 0.912, (0.63, 0.86, 0.31), tone)
            self._navy_service_gantry(3.47, width=0.76, top=2.05, color='DCA759')
            # Suspended survey sampler, centered beneath the gantry hoist.
            m.add_tube((0.0, 3.63, 1.26), (0.0, 3.63, 1.54), 0.24, 'D4AD60', 10)
            m.add_tube((0.0, 3.63, 1.53), (0.0, 3.63, 1.59), 0.28, '86A9A2', 10)
            m.add_tube((0.0, 0.18, 1.31), (0.0, 0.37, 2.151), 0.090, '728D92', 8)
        elif kind == 'navy_fleet_logistics_46':
            roof = deck(2.76, 2.57, 1.72, roof - 0.012, 0.62, 'D3D1CC', 'C0BEB9')
            navy_artwork.deck_panel(self, -4.05, -0.05, 1.06, '828280')
            for x, y, tone in (
                (-0.52, -3.24, 'A28B63'),
                (0.48, -3.24, '6E9293'),
                (-0.52, -2.05, 'C1A271'),
                (0.48, -2.05, '768B94'),
                (-0.52, -0.84, '78988B'),
                (0.48, -0.84, 'AE8463'),
            ):
                navy_artwork.cargo_saddles(self, x, y, 0.931, 0.80, 1.10)
                self._navy_cargo_module(x, y, 0.931, (0.80, 1.10, 0.38), tone)
            for x, y, tone in ((-0.52, -2.05, '7E9791'), (0.48, -0.84, 'C0A37A')):
                self._navy_cargo_module(x, y, 1.32, (0.77, 0.97, 0.24), tone)
            self._navy_service_gantry(0.38, width=0.74, top=2.33, color='C9A66F')
            navy_artwork.deck_panel(self, -4.65, -4.04, 0.73, 'AC9671')
            for side in (-1, 1):
                m.add_box(side * 0.88, 2.68, roof - 0.75, 0.31, 0.80, 0.056, 'A7BCB4')
                m.add_box(side * 0.995, 2.68, roof - 0.70, 0.038, 0.80, 0.16, 'B7C7BC')
        self._navy_mast(roof)

    def _navy_service_fittings(self):
        m, kind = self.m, self.item_type
        self._navy_wordmark()
        offset = self.TWIN_HULL_TYPES.get(kind, (0.0,))[0]
        # Scale the railing against the real length. One normalized height
        # would give a 16 m patrol boat shin-high wire and a 50 m ship full rails.
        rail_height = min(0.52, 9.0 / self.model_length)
        radius = min(0.026, 0.43 / self.model_length)
        ys = [row[0] for row in self.hull_station_table(kind)[1:-1]]
        knots = [ys[0]]
        for a, b in zip(ys, ys[1:]):
            spans = max(1, math.ceil((b - a) * self.model_length / 28.0))
            knots.extend(a + (b - a) * i / spans for i in range(1, spans + 1))
        for side in (-1, 1):
            rails = []
            for y in knots:
                width, sheer = self.hull_waterline(kind, y)
                x, z = side * (offset + width * 0.92), 0.72 + sheer
                rails.append((x, y, z + rail_height))
                m.add_tube((x, y, z), rails[-1], radius, self.HANDRAIL_COLOR, 5)
            for a, b in zip(rails, rails[1:]):
                m.add_tube(a, b, radius, self.HANDRAIL_COLOR, 5)
                m.add_tube(
                    (a[0], a[1], a[2] - rail_height * 0.48),
                    (b[0], b[1], b[2] - rail_height * 0.48),
                    radius * 0.61,
                    'B0AEA9',
                    5,
                )
            for y in (-2.98, 3.63):
                width, sheer = self.hull_waterline(kind, y)
                x, z = side * (offset + width * 0.82), 0.72 + sheer
                m.add_box(x, y, z, 0.154, 0.135, 0.091, '859F9F')
                m.add_box(x, y, z + 0.088, 0.161, 0.149, 0.043, 'BCCDC5')
        if kind == 'navy_training_26':
            m.add_tube((0.0, 0.71, 0.865), (0.0, 0.78, 2.65), 0.032, 'A8BEBD', 7)
            m.add_tube((-0.45, 0.78, 2.39), (0.45, 0.78, 2.39), 0.024, 'A8BEBD', 6)
            for x, color in ((-0.34, 'C88354'), (-0.15, '9FB7B0'), (0.12, 'C1A265'), (0.30, '6B8FA5')):
                m.face(((x, 0.78, 2.38), (x + 0.12, 0.79, 2.29), (x, 0.78, 2.20)), color, (0.0, -1.0, 0.0))
