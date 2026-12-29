"""Hull rendering for the 3D harbor."""

import math

from yard_sim.catalogs.facilities import CIVIL_SUBMERSIBLES
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.scene import craft_fishing, leisure_hulls
from yard_sim.scene.vessel_design import _NavalArchitecture
from yard_sim.scene.vessel_mesh import _VesselMesh


class _HullConstruction:
    "The hull under construction follows the completed vessel's outline and scale."

    def __init__(self, item_type, scene_panel):
        self.m = _VesselMesh()
        self.item_type = item_type
        self.model_length, beam_width, foreground_color, _, _ = _NavalArchitecture.MODEL_PALETTE[item_type]
        self.material = BOAT_TYPES[item_type]['hull_material']
        if item_type == 'navy_sub_25':
            _NavalArchitecture._submarine_hull(self.m, beam_width, foreground_color, scene_panel, construction=True)
            return
        if item_type in CIVIL_SUBMERSIBLES:
            _NavalArchitecture._civil_submersible_hull(self.m, item_type, scene_panel, construction=True)
            return
        if item_type in _NavalArchitecture.TWIN_HULL_TYPES:
            center, half_beam = _NavalArchitecture.TWIN_HULL_TYPES[item_type]
            hull_sections = [(-center, half_beam), (center, half_beam)]
        else:
            hull_sections = [(0, beam_width)]
        for center, half_beam in hull_sections:
            self.build_hull_construction_module(center, half_beam, foreground_color, scene_panel)
        if scene_panel < 4 and item_type in ('service', 'steel_workboat', 'wood_launch', 'rescue_launch'):
            self._alignment_fixtures(scene_panel)
        if item_type in _NavalArchitecture.TWIN_HULL_TYPES and scene_panel >= 2:
            _NavalArchitecture.build_crossdeck(self.m, item_type, deck_fitted=scene_panel == 4)

    def _alignment_fixtures(self, stage):
        # Temporary crossbars and clamps hold the hull shape while plating is fitted.
        for y in (-1.68, 1.03, 3.19) if stage < 2 else (1.03, 3.19):
            beam, sheer = _NavalArchitecture.hull_waterline(self.item_type, y)
            z = 0.70 + sheer
            self.m.add_box(0.0, y, z, beam * 2.04, 0.15, 0.11, '7C6453')
            for side in (-1.0, 1.0):
                x = side * beam * 0.97
                self.m.add_box(x, y, z - 0.09, 0.17, 0.26, 0.22, 'DDA654')
                self.m.add_box(x, y, z + 0.13, 0.24, 0.12, 0.057, 'F8D583')

    def build_hull_construction_module(self, cx, b, foreground_color, upgrade_level):
        m = self.m
        station_rows = _NavalArchitecture.hull_station_table(self.item_type)
        wood_construction = self.material == 'wood'
        supporting_structure = self.material != 'composite'
        is_passenger_ferry = self.item_type in _NavalArchitecture.FLAT_BOTTOM_HULL_TYPES
        hull_keel = _NavalArchitecture.keel_height(self.item_type)
        hull_rib, longitudinal_beam, stacked_rows = {
            'steel': ('898783', '676867', ('706F6C', '83817D', '777774')),
            'wood': ('B67D51', '906546', ('A06A44', 'B98254', 'CD9D69')),
        }.get(self.material, ('C7C7C3', 'A3A4A1', ('AAAAA6', 'B6B7B3', 'B0B1AE')))
        hull_sections = []
        for y, beam_fraction, section_height in station_rows:
            width = b * beam_fraction
            hull_bilge, hull_bilge_z = (0.91, hull_keel) if is_passenger_ferry else (0.70, -0.22)
            hull_side, hull_side_z = (0.97, 0.16) if is_passenger_ferry else (0.94, 0.24)
            section = [
                (cx + s * width * f, y, z)
                for s, f, z in (
                    (-1, 1, 0.71 + section_height),
                    (-1, hull_side, hull_side_z),
                    (-1, hull_bilge, hull_bilge_z),
                    (1, 0, hull_keel),
                    (1, hull_bilge, hull_bilge_z),
                    (1, hull_side, hull_side_z),
                    (1, 1, 0.71 + section_height),
                )
            ]
            if self.item_type in _NavalArchitecture.RAKED_ENDS:
                section = [
                    leisure_hulls.shape_ends(_NavalArchitecture.RAKED_ENDS[self.item_type], *point, section_height)
                    for point in section
                ]
            hull_sections.append(section)
        contour_segments = len(hull_sections) - 1
        limit = (
            0,
            math.ceil(3 * contour_segments / 7),
            math.ceil(5 * contour_segments / 7),
            contour_segments,
            contour_segments,
        )[upgrade_level]
        for i, sec in enumerate(hull_sections):
            if supporting_structure or upgrade_level >= 4:
                for a, bb in zip(sec, sec[1:]):
                    m.add_tube(
                        a,
                        bb,
                        0.068 if supporting_structure else 0.045,
                        hull_rib if supporting_structure else 'D8C9AD',
                        5,
                    )
                m.add_tube(sec[1], sec[5], 0.042, longitudinal_beam, 5)
            if not i:
                continue
            ant = hull_sections[i - 1]
            for k in range(6):
                s = -1 if k < 3 else 1
                # Leave frames and longitudinal stiffeners visible until plating arrives.
                if supporting_structure:
                    if upgrade_level < 4:
                        m.add_tube(ant[k], sec[k], 0.033, longitudinal_beam, 5)
                    if i > limit:
                        continue
                    color_value = (
                        stacked_rows[(i + k) % 3] if upgrade_level < 4 or wood_construction else foreground_color
                    )
                    m.face((ant[k], sec[k], sec[k + 1], ant[k + 1]), color_value, (s, 0, -0.2))
                    if upgrade_level <= 2 and k not in (2, 3):
                        # The inner face of the plate is visible from above in the building cradle.
                        m.face(
                            (ant[k + 1], sec[k + 1], sec[k], ant[k]),
                            'C78F65' if wood_construction else hull_rib,
                            (-s, 0, 0.15),
                        )
                elif upgrade_level == 4:
                    m.face((ant[k], sec[k], sec[k + 1], ant[k + 1]), foreground_color, (s, 0, -0.2))
                    m.face((ant[k], sec[k], sec[k + 1], ant[k + 1]), 'CBBE9E', (-s, 0, 0.2))
                else:

                    def exterior(p):
                        x, y, z = p
                        return cx + (x - cx) * 1.13, y * 1.015, z - 0.11

                    m.face(tuple(exterior(p) for p in (ant[k], sec[k], sec[k + 1], ant[k + 1])), '676764', (s, 0, -0.3))
                    infused = (contour_segments - i) * 7 < 2 * upgrade_level * contour_segments
                    interior = '908D88' if upgrade_level == 0 else ('C8A96E' if infused else 'DFCF99')
                    m.face((ant[k], sec[k], sec[k + 1], ant[k + 1]), interior, (-s, 0, 0.28))
            if supporting_structure and upgrade_level < 4:
                m.add_tube(ant[-1], sec[-1], 0.041, hull_rib, 5)
            elif not supporting_structure and upgrade_level < 4:
                for k, sg in ((0, -1), (-1, 1)):
                    a, bb = ant[k], sec[k]
                    m.face(
                        (a, bb, (bb[0] + sg * 0.18, bb[1], bb[2]), (a[0] + sg * 0.18, a[1], a[2])), 'DAB75E', (0, 0, 1)
                    )
                if upgrade_level in (2, 3):
                    aa, ab, ba, bb = ant[0], ant[-1], sec[0], sec[-1]
                    if upgrade_level == 3:
                        m.face((aa, ab, bb, ba), 'BCB19D' if i % 2 else 'D1C9B6', (0, 0, 1))
                    else:
                        m.add_tube(aa, ab, 0.026, 'F1DBA0', 5)
                    m.add_tube(
                        (aa[0], aa[1], aa[2] + 0.04),
                        (bb[0], bb[1], bb[2] + 0.04),
                        0.022,
                        '736F62' if upgrade_level == 3 else 'B7A179',
                        5,
                    )
            if upgrade_level == 4 and self.item_type not in _NavalArchitecture.OPEN_HULL_TYPES:
                # The launch-ready deck joins the sheer. A plate at the chine
                # jumped up by an entire deck height when the engine was installed.
                left, right = ant[0], ant[-1]
                l2, r2 = sec[0], sec[-1]
                m.face(
                    (left, right, r2, l2),
                    _NavalArchitecture.MODEL_PALETTE[self.item_type][4]
                    if wood_construction or is_passenger_ferry
                    else ('ADADA7' if supporting_structure else 'D9C9A6'),
                    (0, 0, 1),
                )
        if self.item_type == 'canoe_3' and upgrade_level == 4:
            _NavalArchitecture._canoe_interior(m, construction=True)
        elif self.item_type == 'fishing_skiff' and upgrade_level == 4:
            craft_fishing.skiff_liner(m, _NavalArchitecture, primer=True)
        if upgrade_level == 4:
            for contour, outward in ((hull_sections[0], -1), (hull_sections[-1], 1)):
                m.face(contour, foreground_color, (0, outward, 0))
                # The canoe already has inward-facing end panels in its lining.
                if self.item_type != 'canoe_3':
                    inside = foreground_color if supporting_structure else 'CBBE9E'
                    m.face(contour, inside, (0, -outward, 0))
        if not supporting_structure and upgrade_level < 4:
            # Mold ribs, a vacuum line, and the reel distinguish curing from plating.
            for i in (2, 4, 6):
                for k, sg in ((0, -1), (-1, 1)):
                    x, y, z = hull_sections[i][k]
                    m.add_tube((cx + sg * (b * 0.56), y, -0.82), (x + sg * 0.16, y, z - 0.08), 0.061, '767775', 5)
            if upgrade_level == 3:
                m.add_tube((cx + b * 0.98, -1.8, 0.86), (cx + b * 1.11, -1.15, 0.04), 0.040, '36747B', 6)
                m.add_tube((cx + b * 1.11, -1.15, 0.04), (cx + b * 1.11, 1.6, 0.05), 0.04, '36747B', 6)
