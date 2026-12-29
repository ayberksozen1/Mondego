"""Decks and fittings of leisure craft: canoes, pedalos, dinghies, sailing and motor yachts, floating homes and dive boats."""

import math

from yard_sim.scene import (
    craft_passenger,
    craft_superyacht,
)
from yard_sim.scene.craft_light import trim_canoe


class _LeisureDecks:
    """Build the decks and fittings of leisure craft."""

    def _canoe_fitout(self):
        self._add_canoe_fittings(self.m)

    @classmethod
    def _add_canoe_fittings(cls, m):
        for y in (-2.98, 2.87):
            width, _ = cls.hull_waterline('canoe_3', y)
            m.add_box(-0.83 * width, y, 0.755, 0.11, 0.27, 0.095, '6A6050')
        # Each seat follows the taper at both ends of the plank. Its tips
        # meet the inner lining while remaining inside the outer shell.
        for y in (-0.58, 1.30):
            fore, aft = y - 0.12, y + 0.12
            front = 0.955 * cls.hull_waterline('canoe_3', fore)[0]
            back = 0.955 * cls.hull_waterline('canoe_3', aft)[0]
            base = [(-front, fore, 0.66), (front, fore, 0.66), (back, aft, 0.66), (-back, aft, 0.66)]
            m.add_hull_prism(base, [(x, y1, 0.736) for x, y1, _ in base], 'DED0A4')
            for x in (-0.78 * front, 0.0, 0.78 * front):
                m.add_box(x, y, 0.734, 0.047, 0.24, 0.021, '94785A')
        thwart = 0.955 * cls.hull_waterline('canoe_3', -1.62)[0]
        m.add_tube((-thwart, -1.62, 0.745), (thwart, -1.62, 0.745), 0.049, 'DBBD83', 6)
        for offset in (0.0, 0.39):
            x, z = 0.13 + offset, 0.79 - offset * 0.13
            m.add_tube((x - 0.60, -1.31, z), (x + 0.20, 1.82, z), 0.042, '555552', 7)
            tip = (
                (x + 0.13, 1.65, z - 0.038),
                (x + 0.30, 1.63, z - 0.038),
                (x + 0.55, 2.58, z - 0.038),
                (x + 0.20, 2.65, z - 0.038),
                (x + 0.03, 2.11, z - 0.038),
            )
            m.add_hull_prism(tip, [(a, b, c + 0.073) for a, b, c in tip], '854538')
        trim_canoe(m, cls.hull_waterline)

    def _pedalo_fitout(self):
        m = self.m
        for x in (-0.87, 0.87):
            self.crowned_roof(x, 0.69, 1.02, 1.16, 1.38, 0.19, 'EBDFC2', 0.16)
            back = ((x - 0.52, 1.11, 1.17), (x + 0.52, 1.11, 1.17), (x + 0.53, 1.51, 1.17), (x - 0.53, 1.51, 1.17))
            m.add_hull_prism(back, [(a * 0.98, b + 0.20, 1.91) for a, b, _ in back], 'DDE2CB')
            self.crowned_roof(x, 1.52, 1.895, 1.04, 0.42, 0.116, 'E5E4CB', 0.08)
            m.add_tube((x - 0.26, -0.58, 1.10), (x + 0.25, -0.58, 1.10), 0.061, '536A70', 7)
            for side in (-1, 1):
                y = -0.58 + side * 0.21
                m.add_tube((x + side * 0.24, -0.58, 1.10), (x + side * 0.24, y, 1.21), 0.048, '71847C', 6)
                m.add_box(x + side * 0.34, y, 1.17, 0.29, 0.175, 0.107, 'CCA15B')
        self.crowned_roof(0.0, -1.48, 0.986, 0.53, 1.32, 0.43, '91918F', 0.13)
        m.add_tube((0.0, 0.05, 1.04), (0.0, -0.02, 1.51), 0.062, '455F67', 8)
        m.add_tube((-0.13, -0.02, 1.52), (0.13, -0.02, 1.52), 0.055, '515D61', 8)

    def _sailing_yacht_deck(self):
        m = self.m
        # A low coaming seals the coachroof down to the actual sheer deck.
        sill = m.rounded_corners(0.0, -2.14, 1.70, 1.03, 0.733, 0.36)
        m.add_hull_prism(sill, [(x, y, 0.879) for x, y, _ in sill], 'CECFC5')
        self.crowned_roof(0.0, -0.22, 0.86, 2.13, 3.84, 0.38, 'E8E6E1', 0.36)
        for s in (-1, 1):
            for y in (-1.4, -0.65, 0.1, 0.85):
                m.add_box(s * 0.95, y, 1.046, 0.064, 0.44, 0.13, '345563')
            m.add_box(s * 0.74, 2.52, 0.733, 0.37, 1.51, 0.074, '967A59')
            m.add_box(s * 0.74, 2.52, 0.798, 0.43, 1.66, 0.099, 'C9A577')
            m.add_tube((s * 0.78, 1.73, 0.737), (s * 0.78, 1.73, 0.953), 0.096, 'A0B1A8', 8, 0.071)
            m.add_tube((s * 0.78, 1.73, 0.927), (s * 0.78, 1.73, 0.968), 0.098, '607F83', 8)
        m.add_tube((0.0, -0.48, 1.16), (0.0, -0.19, 8.64), 0.076, 'C4D1CA', 8, 0.048)
        m.add_tube((0.0, -0.42, 2.28), (0.22, 3.64, 2.01), 0.055, 'D2D8C6', 8, 0.033)
        m.add_tube((0.0, 3.18, 0.735), (0.0, 3.18, 0.806), 0.17, 'A4B2AB', 10, 0.125)
        m.add_tube((0.0, 3.18, 0.80), (0.0, 3.18, 1.28), 0.103, '708C8A', 8, 0.084)
        hub = (0.0, 3.29, 1.24)
        m.add_tube((0.0, 3.13, 1.24), hub, 0.075, 'ABBEB8', 8)
        rim = [
            (hub[0] + math.cos(a * math.tau / 12) * 0.30, hub[1], hub[2] + math.sin(a * math.tau / 12) * 0.30)
            for a in range(12)
        ]
        for i, a in enumerate(rim):
            m.add_tube(a, rim[(i + 1) % 12], 0.027, '45646B', 6)
            if i % 3 == 0:
                m.add_tube(hub, a, 0.016, 'AABAB1', 5)

    def _floating_home_fittings(self):
        m = self.m
        for s in (-1, 1):
            x = s * self.half_beam * 0.85
            for front, aft in ((-4.39, -3.14), (2.66, 4.39)):
                for y in (front, aft):
                    m.add_tube((x, y, 0.997), (x, y, 1.78), 0.036, 'B9C6B7', 6)
                m.add_tube((x, front, 1.77), (x, aft, 1.77), 0.037, 'D1D8C8', 6)
            for y in (-3.90, 3.78):
                m.add_tube((x, y, 1.00), (x, y, 1.18), 0.077, '475D65', 8)
                m.add_tube((x - s * 0.13, y, 1.17), (x + s * 0.13, y, 1.17), 0.040, '81918A', 7)
            m.add_tube((x, 2.93, 0.98), (x + s * 0.03, 2.93, 0.34), 0.09, '334B56', 8)
        m.add_box(0.0, 3.5, 0.998, 0.32, 0.31, 0.34, '7C9A99')
        m.add_box(0.0, 3.32, 1.21, 0.17, 0.06, 0.08, 'CFB363')

    def _racing_dinghy_deck(self):
        fore, aft, opening = -0.68, 1.96, 0.755
        cuts = sorted({y for y, _, _ in self.RACING_DINGHY_HULL_STATIONS} | {fore, aft})
        edges = []
        for y in cuts:
            beam, sheer = self.hull_waterline('racing_dinghy', y)
            edges.append((0.98 * beam, y, 0.72 + sheer))
        for (w0, y0, z0), (w1, y1, z1) in zip(edges, edges[1:]):
            inside = opening if fore <= y0 and y1 <= aft else 0.0
            for side in (-1, 1):
                inner0, inner1 = (side * inside, y0, z0), (side * inside, y1, z1)
                self.m.face(
                    (inner0, (side * w0, y0, z0), (side * w1, y1, z1), inner1),
                    'E7DFC1' if inside else 'ECE5CC',
                    (0.0, 0.0, 1.0),
                )
                if inside:
                    self.m.face(
                        (inner0, inner1, (side * inside, y1, z1 - 0.06), (side * inside, y0, z0 - 0.06)),
                        'CBC6AE',
                        (-side, 0.0, 0.0),
                    )
        for y, normal in ((fore, 1.0), (aft, -1.0)):
            _, sheer = self.hull_waterline('racing_dinghy', y)
            z = 0.72 + sheer
            self.m.face(
                ((-opening, y, z), (opening, y, z), (opening, y, z - 0.06), (-opening, y, z - 0.06)),
                'CBC6AE',
                (0.0, normal, 0.0),
            )
        # The textured strips stay on the raised deck, clear of the footwell.
        for side in (-1, 1):
            outer, inner = side * 1.28, side * 0.84
            for start, stop in ((-0.54, 0.54), (0.59, 1.78)):
                a = 0.725 + self.hull_waterline('racing_dinghy', start)[1]
                b = 0.725 + self.hull_waterline('racing_dinghy', stop)[1]
                self.m.face(
                    ((inner, start, a), (outer, start, a), (outer, stop, b), (inner, stop, b)), 'AAA8A3', (0, 0, 1)
                )

    def _dinghy_deck(self):
        m = self.m
        opt = self.item_type == 'training_dinghy'
        if opt:
            for x in (-1.40, 1.40):
                m.add_tube((x, -0.72, 0.38), (x, -0.47, 0.38), 0.16, 'C48E42', 9, 0.295)
                m.add_tube((x, -0.47, 0.38), (x, 1.51, 0.38), 0.295, 'D9A652', 9)
                m.add_tube((x, 1.51, 0.38), (x, 1.75, 0.38), 0.295, 'C48E42', 9, 0.16)
                for y in (-0.17, 1.15):
                    m.add_tube((x - 0.312, y, 0.38), (x + 0.31, y, 0.38), 0.032, '8B8064', 6)
                    m.add_tube((x - 0.31, y, 0.38), (x - 0.27, y, 0.050), 0.030, '8B8064', 6)
                    m.add_tube((x + 0.31, y, 0.38), (x + 0.34, y, 0.050), 0.030, '8B8064', 6)
                    m.add_tube((x - 0.28, y, 0.58), (x - 0.035, y, 0.674), 0.026, '827456', 6)
                    m.add_tube((x - 0.035, y, 0.674), (x + 0.23, y, 0.60), 0.026, '827456', 6)
                m.add_box(x, -1.59, 0.048, 0.24, 0.31, 0.65, 'A78A63')
            m.add_box(0.0, -1.59, 0.682, 3.41, 0.32, 0.117, 'E1C487')
        else:
            self._racing_dinghy_deck()
            for y in (0.70, 1.60):
                m.add_box(0.0, y, 0.048, 0.28, 0.19, 0.075, '798F87')
            strap = ((0.70, 0.117), (0.88, 0.229), (1.42, 0.229), (1.60, 0.117))
            for (y, z), (next_y, next_z) in zip(strap, strap[1:]):
                web = ((-0.11, y, z), (0.11, y, z), (0.11, next_y, next_z), (-0.11, next_y, next_z))
                m.add_hull_prism(web, [(x, t, h + 0.027) for x, t, h in web], '536B73')
        # The daggerboard case and the mast socket reach a real deck surface.
        case_width = 0.28 if opt else 0.22
        m.add_box(0.0, 0.04, 0.046, case_width, 0.65, 0.65, 'B8AD8E' if opt else 'C9C18F')
        m.add_box(0.0, 0.04, 0.685, case_width * 0.62, 0.58, 0.028, '697972')
        mast_foot = 0.784 if opt else 0.711 + self.hull_waterline('racing_dinghy', -1.57)[1]
        m.add_tube((0.0, -1.57, mast_foot), (0.0, -1.57, mast_foot + 0.135), 0.13, '667F80', 9, 0.095)
        m.add_tube((0.0, -1.57, mast_foot), (0.0, -1.42, 11.04 if opt else 12.31), 0.063, 'C4C2BD', 8, 0.041)
        m.add_tube((0.0, -1.52, 2.87), (0.42, 3.69, 2.59), 0.054, 'A4B6B0', 8)
        # A shaped foil turns in a small cassette on two transom brackets.
        blade = ((4.70, 0.59), (4.858, 0.57), (4.905, 0.45), (4.87, -0.33), (4.79, -0.53), (4.67, -0.51), (4.64, -0.31))
        for side in (-1, 1):
            m.face(tuple((side * 0.051, y, z) for y, z in blade), '4B6471', (side, 0, 0))
        for a, b in zip(blade, blade[1:] + blade[:1]):
            m.face(
                ((-0.051, *a), (0.051, *a), (0.051, *b), (-0.051, *b)), '3D5A69', (0, a[0] + b[0] - 9.52, a[1] + b[1])
            )
        for z in (0.26, 0.60):
            m.add_box(0.0, 4.76, z, 0.27, 0.25, 0.082, '81948C')
        m.add_box(0.0, 4.74, 0.591, 0.16, 0.28, 0.20, '60777A')
        m.add_tube((0.0, 4.63, 0.786), (0.20, 3.27, 0.99), 0.045, 'A6ABA0', 6)
        m.add_tube((0.154, 3.60, 0.941), (0.20, 3.27, 0.99), 0.054, '586F70', 7)

    def _sailing_keel(self):
        top = ((-0.19, -0.76, -0.61), (0.19, -0.76, -0.61), (0.18, 0.90, -0.61), (-0.18, 0.90, -0.61))
        bottom = ((-0.083, -0.22, -1.42), (0.083, -0.22, -1.42), (0.08, 0.76, -1.42), (-0.08, 0.76, -1.42))
        self.m.add_hull_prism(bottom, top, '595957')

    def large_yacht_deck(self):
        m, kind = self.m, self.item_type
        if kind == 'motor_yacht_22':
            craft_passenger.flybridge_yacht(self)
        elif kind == 'motor_yacht_28':
            salon = (
                (-2.70, 0.57, 0.88, 1.52),
                (-2.27, 0.85, 0.85, 1.62),
                (-1.41, 0.99, 0.80, 1.74),
                (-0.46, 1.00, 0.78, 1.74),
                (0.55, 0.98, 0.78, 1.71),
                (1.43, 0.93, 0.77, 1.64),
                (2.09, 0.84, 0.77, 1.57),
            )
            pilot = (
                (-2.10, 0.58, 1.63, 2.38),
                (-1.70, 0.79, 1.70, 2.45),
                (-0.86, 0.83, 1.72, 2.49),
                (-0.13, 0.81, 1.71, 2.48),
                (0.55, 0.73, 1.68, 2.37),
            )
            craft_passenger.glazed_house(m, salon, 'D4D5C2', 'C6C1AE', ('262D2E', '454E4D'), rake=0.18)
            craft_passenger.glazed_house(m, pilot, 'DEE4D7', 'E1DBCC', ('303737', '5E6563'), rake=-0.14)
            # A trawler-style Portuguese bridge protects the forward working deck.
            rail = (
                (-0.91, -1.62, 1.76),
                (-0.82, -2.36, 1.54),
                (-0.56, -2.69, 1.49),
                (0.56, -2.69, 1.49),
                (0.82, -2.36, 1.54),
                (0.91, -1.62, 1.76),
            )
            for a, b in zip(rail, rail[1:]):
                m.face(
                    (a, b, (b[0], b[1], b[2] - 0.26), (a[0], a[1], a[2] - 0.26)),
                    'BFCDC2',
                    ((a[0] + b[0]) * 0.5, -0.4, 0.15),
                )
                m.add_tube(a, b, 0.027, 'D7DDDC', 6)
            for x in (-0.84, 0.84):
                m.add_box(x, 2.77, 0.86, 0.34, 1.41, 0.47, '88755F')
                m.add_tube((x, 0.46, 1.68), (x * 0.86, 0.61, 2.49), 0.095, '687F7D', 8)
                m.add_tube((x * 0.86, 0.61, 2.49), (x * 0.86, 0.68, 2.64), 0.094, '344950', 8)
            craft_superyacht.stowed_tender(self, 3.26, 0.873, 1.76, 0.86, 'A78256')
            m.add_tube((0.82, 2.28, 0.88), (0.82, 2.28, 2.29), 0.063, self.detail_note, 8)
            m.add_tube((0.82, 2.28, 2.23), (0.40, 3.42, 2.42), 0.063, self.detail_note, 8)
        else:
            self._triple_deck_yacht()

    def _triple_deck_yacht(self):
        # Alternating white overhangs and tinted glass separate the three habitable decks.
        main = (
            (-2.77, 0.44, 0.87, 1.30),
            (-2.51, 0.64, 0.828, 1.386),
            (-2.11, 0.83, 0.81, 1.45),
            (-1.22, 0.91, 0.77, 1.48),
            (0.25, 0.91, 0.754, 1.47),
            (1.63, 0.86, 0.75, 1.43),
            (2.41, 0.77, 0.75, 1.37),
        )
        bridge = (
            (-1.88, 0.58, 1.44, 1.97),
            (-1.54, 0.73, 1.475, 2.07),
            (-0.78, 0.78, 1.478, 2.11),
            (0.51, 0.75, 1.46, 2.08),
            (1.66, 0.65, 1.429, 2.01),
            (2.03, 0.58, 1.41, 1.95),
        )
        upper = (
            (-1.18, 0.42, 2.09, 2.55),
            (-0.78, 0.56, 2.105, 2.62),
            (-0.04, 0.57, 2.10, 2.62),
            (0.64, 0.52, 2.07, 2.61),
            (1.03, 0.43, 2.045, 2.58),
        )
        for stations, roof, rake in ((main, 'D9D5CA', 0.48), (bridge, 'E4E2DD', 0.38), (upper, 'ECF0E7', 0.20)):
            craft_passenger.glazed_house(self.m, stations, 'F0EFDF', roof, glass=('272E32', '505C5E'), rake=rake)
        m = self.m
        for y, width, length, z in (
            (2.80, 1.49, 0.87, 0.753),
            (3.64, 1.40, 0.79, 0.751),
            (4.37, 1.31, 0.48, 0.751),
            (2.33, 1.35, 0.71, 1.395),
            (1.40, 1.12, 0.75, 2.045),
        ):
            m.add_box(0.0, y, z, width, length, 0.075, 'BD956C')
            for side in (-1, 1):
                m.add_box(side * width * 0.49, y, z + 0.072, 0.035, length, 0.024, 'E3DED0')
        for s in (-1, 1):
            m.add_box(s * 0.33, 1.33, 2.126, 0.36, 0.58, 0.086, '8DBDC0')
            m.add_box(s * 0.33, 1.52, 2.210, 0.36, 0.17, 0.042, 'C9E0DA')
            m.add_tube((s * 0.62, 2.18, 1.48), (s * 0.61, 2.74, 1.48), 0.021, 'DDE7DA', 5)
            m.add_tube((s * 0.54, 1.10, 2.126), (s * 0.53, 1.72, 2.13), 0.018, 'DDE7DA', 5)
        craft_superyacht.aft_stairs(self)
        m.add_box(0.0, -3.26, 0.913, 0.69, 0.60, 0.052, '769294')
        m.add_box(0.0, 3.17, 0.831, 0.61, 0.28, 0.16, 'D4E1DB')
        # The sky lounge opens to a covered aft terrace above the boarding steps.
        craft_passenger.terrace(m, 1.82, 3.04, 0.71, 1.39, 0.83)
        craft_passenger.bench(m, 0.0, 2.47, 1.447, 0.74, 0.34, '8BAEAE')
        craft_superyacht.sky_canopy(self)

    def _expedition_deck(self):
        # Forward wheelhouse, high bow and working deck leave the tender clear for launch.
        main = (
            (-2.69, 0.67, 0.91, 1.56),
            (-2.33, 0.81, 0.887, 1.63),
            (-1.38, 0.85, 0.85, 1.67),
            (-0.18, 0.85, 0.824, 1.65),
            (0.90, 0.79, 0.82, 1.61),
            (1.78, 0.70, 0.819, 1.54),
        )
        craft_passenger.glazed_house(self.m, main, 'DBDDCD', 'C5C3BE', glass=('303736', '505857'))
        m = self.m
        wheelhouse = (
            (-2.17, 0.54, 1.63, 2.25),
            (-1.85, 0.66, 1.66, 2.34),
            (-1.22, 0.71, 1.68, 2.39),
            (-0.57, 0.70, 1.68, 2.38),
            (0.08, 0.62, 1.65, 2.29),
        )
        craft_passenger.glazed_house(m, wheelhouse, 'DEE3D6', 'C9C9BD', ('293033', '515B5C'), rake=-0.23)
        # A low outboard visor shelters the forward observation windows.
        self.crowned_roof(0.0, -1.10, 2.36, 1.48, 2.31, 0.084, 'AFACA2', 0.25)
        # Recessed paired exhaust uptakes rise just abaft the forward pilothouse.
        for side in (-1, 1):
            x = side * 0.49
            skirt = ((x - 0.13, 0.40, 1.65), (x + 0.13, 0.40, 1.65), (x + 0.13, 1.02, 1.60), (x - 0.13, 1.02, 1.60))
            crown = ((x - 0.10, 0.65, 2.25), (x + 0.10, 0.65, 2.25), (x + 0.10, 1.02, 2.25), (x - 0.10, 1.02, 2.25))
            m.add_hull_prism(skirt, crown, 'A2AEA1', '384E53')
            for pipe in (0.72, 0.91):
                m.add_tube((x, pipe, 2.24), (x, pipe, 2.32), 0.072, '34484A', 9)
        m.add_box(0, 0.792, 1.641, 1.04, 1.16, 0.085, '858583')
        m.add_box(0, 3.12, 0.822, 1.52, 2.24, 0.067, '797977')
        for x in (-0.43, 0.43):
            m.add_box(x, 3.09, 0.892, 0.11, 1.47, 0.088, 'B09269')
        craft_superyacht.stowed_tender(self, 3.06, 0.898, 1.41, 0.76, 'B87349')
        crane = (0.64, 1.94)
        m.add_tube((*crane, 0.84), (*crane, 1.43), 0.112, '849897', 9)
        m.add_tube((*crane, 1.42), (0.58, 2.38, 1.90), 0.081, 'C49962', 7)
        m.add_tube((0.58, 2.38, 1.90), (0.24, 3.05, 1.58), 0.060, 'C49962', 7)
        m.add_tube((*crane, 1.26), (0.58, 2.38, 1.85), 0.032, '70878B', 6)
        m.add_tube((0.24, 3.05, 1.58), (0.24, 3.05, 1.28), 0.014, '384C51', 5)
        m.add_box(-0.65, 2.48, 0.85, 0.29, 0.72, 0.41, 'CDD2B8')
        for x in (-0.24, 0.24):
            m.add_tube((x, -3.42, 0.982), (x, -3.42, 1.073), 0.103, '859895', 8)
            m.add_tube((x, -3.42, 1.073), (x, -3.42, 1.099), 0.126, 'B5C0A9', 8)
        m.add_box(0, -3.18, 0.964, 0.60, 0.22, 0.086, '465E63')

    def _dive_boat_fittings(self):
        m = self.m
        large = self.item_type == 'dive_boat_15'
        rail_height = 0.42 if large else 0.37
        for side in (-1, 1):
            top = []
            for y in (-4.4, -3.55, -2.60, -1.10, 0.38, 1.85, 3.36):
                width, sheer = self.hull_waterline(self.item_type, y)
                x, z = side * width * 0.93, 0.72 + sheer
                top.append((x, y, z + rail_height))
                m.add_tube((x, y, z), top[-1], 0.026, self.HANDRAIL_COLOR, 6)
            for a, b in zip(top, top[1:]):
                m.add_tube(a, b, 0.031, self.HANDRAIL_COLOR, 6)
            self._rail_sidelight(top)

        # Open transom gates, platform grab bars and ladder steps remain visible from the quay.
        for center in (-0.75, 0.75) if large else (1.05,):
            for x in (center - 0.20, center + 0.20):
                m.add_tube((x, 4.16, 1.15), (x, 4.57, 1.19), 0.034, 'B5CCBF', 6)
                m.add_tube((x, 4.57, 1.19), (x, 4.89, 0.69), 0.034, 'B5CCBF', 6)
                m.add_tube((x, 4.89, 0.69), (x, 4.97, 0.099), 0.034, 'B5CCBF', 6)
            for y, z in ((4.89, 0.62), (4.93, 0.42), (4.96, 0.22)):
                m.add_tube((center - 0.20, y, z), (center + 0.20, y, z), 0.031, '415E65', 6)
        flag_x, flag_y, flag_z = (-1.29, 2.54, 2.28) if large else (-1.15, 1.66, 3.14)
        m.add_tube((flag_x, flag_y, 0.9), (flag_x, flag_y, flag_z), 0.025, '8EACAC', 6)
        # Nautical Alfa flag: white hoist, blue swallowtail.
        white = (
            (flag_x, flag_y, flag_z),
            (flag_x, flag_y + 0.26, flag_z),
            (flag_x, flag_y + 0.26, flag_z - 0.36),
            (flag_x, flag_y, flag_z - 0.36),
        )
        blue = (
            (flag_x, flag_y + 0.26, flag_z),
            (flag_x, flag_y + 0.67, flag_z),
            (flag_x, flag_y + 0.49, flag_z - 0.18),
            (flag_x, flag_y + 0.67, flag_z - 0.36),
            (flag_x, flag_y + 0.26, flag_z - 0.36),
        )
        for side in (-1, 1):
            m.face(white, 'F3EDD9', (side, 0, 0))
            for i in range(1, len(blue) - 1):
                m.face((blue[0], blue[i], blue[i + 1]), '397BB0', (side, 0, 0))
