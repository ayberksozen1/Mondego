"""Hulls, decks and fittings of submarines and civil submersibles."""

import math

from yard_sim.scene import (
    navy_artwork,
)


class _SubmarineDesign:
    """Build submarines and civil submersibles."""

    @classmethod
    def _submarine_hull(
        cls, mesh, beam, paint, stage, construction=False, *, profile=None, height=0.68, center=0.05, underside='262929'
    ):
        # The framed and plated forms use the same section stations and scale.
        profile = profile or cls.SUBMARINE_HULL_STATIONS
        framed = (construction and stage < 4) or (not construction and stage < 2)
        sides = 12 if framed else 24
        angles = tuple(i * math.tau / sides for i in range(sides))
        rings = [
            tuple((beam * radius * math.cos(a), y, center + height * radius * math.sin(a)) for a in angles)
            for y, radius, _ in profile
        ]
        if not framed:
            for j, a in enumerate(angles):
                k = (j + 1) % sides
                mid = a + math.pi / sides
                shade = paint if math.sin(mid) >= -0.10 else underside
                mesh.add_strake(((ring[j], ring[k]) for ring in rings), shade, (math.cos(mid), 0.0, math.sin(mid)))
            mesh.face(rings[0], paint, (0.0, -1.0, 0.0))
            mesh.face(rings[-1], paint, (0.0, 1.0, 0.0))
            return
        for i, ring in enumerate(rings):
            if i % 2 == 0:
                for a, b in zip(ring, ring[1:] + ring[:1]):
                    mesh.add_tube(a, b, 0.031, '809698', 5)
            if i == 0:
                continue
            previous = rings[i - 1]
            for j, angle in enumerate(angles):
                k = (j + 1) % sides
                if i <= 2 * stage:
                    mid = angle + math.pi / sides
                    mesh.face(
                        (previous[j], ring[j], ring[k], previous[k]), '6D7F86', (math.cos(mid), 0.0, math.sin(mid))
                    )
                elif j % 3 == 0:
                    mesh.add_tube(previous[j], ring[j], 0.023, '95A5A4', 5)

    @classmethod
    def _civil_submersible_hull(cls, mesh, kind, step, construction=False):
        _, beam, paint, _, _ = cls.MODEL_PALETTE[kind]
        if kind == 'tourist_sub_16':
            cls._submarine_hull(
                mesh,
                beam,
                paint,
                step,
                construction,
                profile=cls.TOURIST_SUBMERSIBLE_STATIONS,
                height=0.91,
                center=0.10,
                underside='645E43',
            )
            return
        cls._submarine_hull(
            mesh,
            beam,
            paint,
            step,
            construction,
            profile=cls.BATHYSCAPHE_STATIONS,
            height=0.72,
            center=0.68,
            underside='9A694D',
        )
        if step >= (2 if construction else 1):
            cls._submarine_hull(
                mesh,
                1.17,
                '92928F',
                step,
                construction,
                profile=cls.CAPSULE_HULL_STATIONS,
                height=1.18,
                center=-1.32,
                underside='636360',
            )
            for side in (-1, 1):
                for y in (-0.76, 0.76):
                    mesh.add_tube((side * 0.82, y, 0.142), (side * 0.71, y, -0.68), 0.087, '7E8E87', 7)

    def _civil_submersible_deck(self):
        m = self.m
        if self.item_type == 'tourist_sub_16':
            foot = self._beveled_outline_corners(0.0, -1.39, 0.44, 0.48, 0.952, 0.26)
            top = self._beveled_outline_corners(0.0, -1.01, 0.28, 0.36, 1.37, 0.16)
            m.add_hull_prism(foot, top, 'CCCAC5', 'D7E0C9')
            navy_artwork.view_port(m, (0.0, -1.22, 1.15), (0.0, -1.0, 0.51), 0.21, 'C4D7CA')
            m.add_tube((0.0, -0.32, 1.366), (0.0, -0.32, 1.465), 0.225, '537F83', 16, 0.205)
            for side in (-1, 1):
                for y in (-3.03, -2.19, -1.34, -0.49, 0.36, 1.21, 2.06, 2.90):
                    radius = self.hull_waterline(self.item_type, y)[0] / self.half_beam
                    dx = self.half_beam * radius * math.sqrt(1.0 - (0.31 / (0.91 * radius)) ** 2)
                    navy_artwork.view_port(m, (side * (dx - 0.026), y, 0.41), (side, 0.0, 0.39), 0.304, 'E0BB71')
                for y in (0.70, 1.36, 2.02):
                    m.add_tube((side * 0.38, y, 0.95), (side * 0.38, y, 1.38), 0.027, 'A0B4A9', 7)
                m.add_tube((side * 0.38, 0.70, 1.38), (side * 0.38, 2.02, 1.38), 0.029, 'B6CCBF', 7)
            self.crowned_roof(0.0, 1.38, 0.965, 0.84, 1.68, 0.083, '6C6D61', 0.17)
            for y in (0.83, 1.10, 1.37, 1.64, 1.91):
                m.add_box(0.0, y, 1.047, 0.62, 0.053, 0.012, 'C1C9AD')
            navy_artwork.view_port(m, (0.0, -4.76, 0.35), (0.0, -0.82, 0.57), 0.423, '95BAB4')
        else:
            # The exposed orange retrieval frame and spherical cabin set the silhouette.
            m.add_box(0.0, -0.69, 1.32, 1.31, 1.46, 0.21, 'D6B781')
            for side in (-1, 1):
                x = side * 1.28
                for base_y in (-1.96, 1.91):
                    top = (side * 0.69, base_y * 0.71, 2.14)
                    m.add_tube((x, base_y, 1.15), top, 0.090, 'D6AD70', 8)
                    m.add_tube(top, (0.0, base_y * 0.72, 2.23), 0.077, 'D6AD70', 8)
                m.add_tube((side * 0.69, -1.39, 2.14), (side * 0.69, 1.36, 2.14), 0.062, 'E9C08A', 7)
                navy_artwork.view_port(m, (side * 1.16, 0.06, -1.23), (side, 0.0, 0.13), 0.365, 'D3AE79')
                for y in (-1.71, 1.71):
                    m.add_tube((side * 1.09, y, 0.13), (side * 0.93, y, -2.34), 0.068, '7D7D7B', 8)
                m.add_tube((side * 0.93, -2.57, -2.30), (side * 0.93, -2.18, -2.38), 0.073, '838381', 8)
                m.add_tube((side * 0.93, -2.18, -2.38), (side * 0.93, 2.49, -2.38), 0.073, '838381', 8)
                m.add_tube((side * 0.93, 2.49, -2.38), (side * 0.93, 2.72, -2.28), 0.073, '838381', 8)
            navy_artwork.view_port(m, (0.0, -1.42, -1.22), (0.0, -1.0, 0.16), 0.39, 'DBB67C')
            m.add_tube((0.0, -1.39, 2.18), (0.0, 1.36, 2.18), 0.072, 'E7B075', 7)
            self.crowned_roof(0.0, 2.52, 1.29, 1.24, 1.62, 0.21, 'D2D0CB', 0.21)
            for y in (2.02, 2.26, 2.50, 2.74, 2.98):
                m.add_box(0.0, y, 1.495, 0.76, 0.101, 0.027, '647E80')

    def _civil_submersible_fittings(self):
        m = self.m
        if self.item_type == 'tourist_sub_16':
            for side in (-1, 1):
                for y in (-2.70, -1.80):
                    x = side * 0.36
                    m.add_tube((x, y, 0.88), (x, y, 1.21), 0.029, 'AAC4B8', 7)
                m.add_tube((side * 0.36, -2.70, 1.21), (side * 0.36, -1.80, 1.21), 0.030, 'BDD3C5', 7)
                tail = (
                    (side * 0.31, 3.40, -0.05),
                    (side * 0.78, 4.17, 0.006),
                    (side * 0.61, 4.65, 0.027),
                    (side * 0.12, 4.56, -0.023),
                )
                m.add_hull_prism(tail, [(x, y, z + 0.052) for x, y, z in tail], '7F7F7D')
            m.add_tube((0.0, -0.31, 1.36), (0.0, -0.31, 1.62), 0.031, 'A5BDBC', 7)
            m.add_box(0.0, -0.32, 1.612, 0.31, 0.085, 0.043, 'CEDCCF')
        else:
            for side in (-1, 1):
                m.add_tube((side * 0.56, -1.34, -1.35), (side * 0.69, -1.68, -1.14), 0.075, '899E93', 7)
                m.add_tube((side * 0.69, -1.68, -1.14), (side * 0.74, -1.89, -1.10), 0.118, 'D5BD86', 10, 0.100)
                m.add_tube((side * 1.19, 3.11, 0.29), (side * 1.19, 3.80, 0.10), 0.191, '737370', 10)
            m.add_tube((0.0, 0.07, 2.20), (0.0, 0.07, 2.48), 0.052, 'B8A880', 7)
            m.add_tube((-0.22, 0.07, 2.46), (0.22, 0.07, 2.46), 0.044, 'E9CF9A', 7)

    def _submarine_deck(self):
        m = self.m
        foot = self._beveled_outline_corners(0.0, -1.12, 0.95, 0.28, 0.588, 0.14)
        top = self._beveled_outline_corners(0.0, -0.91, 0.50, 0.165, 1.21, 0.10)
        m.add_hull_prism(foot, top, '454A46', '91A8AA')
        deck_stations = (
            (-3.68, 0.06),
            (-3.13, 0.19),
            (-2.44, 0.27),
            (-1.60, 0.31),
            (0.0, 0.34),
            (1.32, 0.30),
            (2.34, 0.23),
            (3.10, 0.13),
            (3.52, 0.04),
        )
        rows = []
        for y, beam in deck_stations:
            radius = self.hull_waterline(self.item_type, y)[0] / self.half_beam
            crown = 0.05 + 0.68 * radius
            rows.append(
                (
                    (-beam, y, crown - 0.043),
                    (-beam * 0.76, y, crown + 0.039),
                    (beam * 0.76, y, crown + 0.039),
                    (beam, y, crown - 0.043),
                )
            )
        for a, b in zip(rows, rows[1:]):
            for i, color in enumerate(('434844', '565C58', '434844')):
                m.face((a[i], a[i + 1], b[i + 1], b[i]), color, (0, 0, 1))
        m.add_tube((0.0, -0.43, 1.204), (0.0, -0.43, 1.243), 0.129, '304E5B', 14)
        for y in (-2.15, 1.48):
            crown = 0.05 + 0.68 * self.hull_waterline(self.item_type, y)[0] / self.half_beam + 0.038
            m.add_tube((0.0, y, crown), (0.0, y, crown + 0.032), 0.160, '9CAFA9', 14)
            m.add_tube((0.0, y, crown + 0.031), (0.0, y, crown + 0.047), 0.122, '617F83', 14)

    def _submarine_fittings(self):
        m = self.m
        self._navy_wordmark(submarine=True)
        m.add_tube((0.0, -0.36, 1.205), (0.0, -0.36, 1.59), 0.049, '8FA6AC', 8, 0.036)
        m.add_tube((0.0, -0.36, 1.599), (0.0, -0.55, 1.597), 0.043, 'B5C9C6', 7, 0.036)
        m.add_tube((0.0, -0.03, 1.182), (0.0, 0.07, 1.44), 0.028, '839DA2', 6)
        for y in (-2.53, 1.53, 2.34):
            m.add_box(0.0, y, 0.695 if y < 1.65 else 0.652, 0.41, 0.12, 0.028, 'A4B6B4')
        for side in (-1, 1):
            for z in (0.07, 0.078):
                m.face(
                    ((side * 0.23, 3.65, z), (side * 0.69, 4.25, z), (side * 0.55, 4.69, z), (side * 0.12, 4.60, z)),
                    '767674',
                    (0.0, 0.0, -1 if z < 0.075 else 1),
                )
        fin_base = ((-0.073, 3.50, 0.24), (0.073, 3.50, 0.24), (0.073, 4.71, 0.14), (-0.073, 4.71, 0.14))
        fin_top = ((-0.037, 4.00, 0.64), (0.037, 4.00, 0.64), (0.037, 4.62, 0.53), (-0.037, 4.62, 0.53))
        m.add_hull_prism(fin_base, fin_top, '6C6C69')
