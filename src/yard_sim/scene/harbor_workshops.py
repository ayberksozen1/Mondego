"""Main workshop, capacity additions and the production sectors with their equipment."""

import math

from yard_sim.resources import localized_text
from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.lighting import _STORM_CUE_PERIOD, _STORM_LIGHT_TIME
from yard_sim.scene.workshop_doors import add_hall_workstation


class _HarborWorkshops:
    """Build the workshops, their annexes and the production bays, and show the work in them."""

    def _build_workshop(self, x, y, w, d, h, color_value, display_name, sector):
        m = _HarborMesh()
        z = self.WORKSHOP_BASE_Z
        m.add_box(x + 0.35, y - 0.20, z + 0.004, w + 0.72, d + 0.72, 0.019, '99978D')
        front_edge = y - d / 2
        floor = z + 0.045
        opening_h = h * 0.68
        portal_w = w * 0.238 - 0.25
        # The three openings are real cutouts through the end wall.
        m.add_box(x, y + d * 0.5 - 0.08, floor, w, 0.16, h, color_value)
        for side in (-1, 1):
            m.add_box(x + side * (w * 0.5 - 0.075), y, floor, 0.15, d, h, color_value)
        m.add_box(x, front_edge + 0.076, floor + opening_h, w, 0.152, h - opening_h, color_value)
        left = x - w * 0.5
        for offset in (-w * 0.274, 0.0, w * 0.274):
            a = x + offset - portal_w * 0.5
            m.add_box((left + a) * 0.5, front_edge + 0.076, floor, a - left, 0.152, opening_h, color_value)
            left = x + offset + portal_w * 0.5
        right = x + w * 0.5
        m.add_box((left + right) * 0.5, front_edge + 0.076, floor, right - left, 0.152, opening_h, color_value)
        m.add_box(x, y, z - 0.026, w - 0.22, d - 0.20, 0.068, '959184')
        liner_y = y + d * 0.5 - 0.17
        m.add_box(x, liner_y, floor, w - 0.21, 0.033, h * 0.71, 'AAA799' if sector == 'warehouse' else '98988D')
        for side in (-1, 0, 1):
            m.add_box(x + side * w * 0.274, liner_y - 0.020, floor + h * 0.71, w * 0.25, 0.055, 0.09, '74766E')

        # Steel columns and a header tie the upright portals into the side walls.
        for side in (-1, 1):
            for depth in (0.24, 0.52, 0.78):
                m.add_box(x + side * (w * 0.5 - 0.20), front_edge + d * depth, floor, 0.19, 0.23, h - 0.10, '666660')
        m.add_box(x, front_edge + d * 0.60, floor + h - 0.34, w - 0.25, 0.16, 0.24, '7E7C70')
        stores = sector == 'warehouse'
        accent = 'B68543' if stores else 'D0B99A'
        siding = '9B907B' if stores else '815140'
        door = '504A42' if stores else '484845'
        seam = '626561' if stores else '9C9E99'
        shutter_rib = '756E63' if stores else '70716B'
        # Pitched roof with longitudinal ribs and skylights.
        eave, ridge, overhang = self.PITCHED_WORKSHOP_ROOF
        roof_eave, roof_ridge = z + h + eave, z + h + ridge
        roofs = ('737575', '5D6060') if stores else ('C6C5BC', 'A8AAA4')
        for s in (-1, 1):
            q = [
                (x - w / 2 - 0.25, front_edge - overhang, roof_eave),
                (x + w / 2 + 0.25, front_edge - overhang, roof_eave),
                (x + w / 2 + 0.25, y, roof_ridge),
                (x - w / 2 - 0.25, y, roof_ridge),
            ]
            if s == 1:
                q = [(a, 2 * y - b, c) for a, b, c in q][::-1]
            m.face(q, roofs[0 if s < 0 else 1])
            m.add_box(x, y + s * (d / 2 + 0.29), roof_eave - 0.066, w + 0.49, 0.16, 0.12, siding)
            for i in range(int(w / 1.2)):
                xx = x - w / 2 + 0.5 + i * 1.2
                m.add_tube(
                    (xx, y, roof_ridge + 0.03), (xx, y + s * (d / 2 + overhang), roof_eave + 0.03), 0.046, seam, 5
                )
            for xx in (x - w * 0.25, x + w * 0.23):
                y0, y1 = y + s * 0.5, y + s * 1.6
                z0, z1 = (
                    roof_ridge - 0.5 * (roof_ridge - roof_eave) / (d / 2 + overhang),
                    roof_ridge - 1.6 * (roof_ridge - roof_eave) / (d / 2 + overhang),
                )
                q = [
                    (xx - 1.0, y0, z0 + 0.07),
                    (xx + 1.0, y0, z0 + 0.07),
                    (xx + 1.0, y1, z1 + 0.07),
                    (xx - 1.0, y1, z1 + 0.07),
                ]
                m.face(q if s == 1 else q[::-1], '709AA4')
        for side in (-1, 1):
            xx = x + side * (w / 2)
            pts = [(xx, front_edge, z + h), (xx, y + d / 2, z + h), (xx, y, roof_ridge)]
            m.face(pts if side == 1 else pts[::-1], color_value)
            for index in range(8):
                yy = front_edge + 0.28 + index * (d - 0.56) / 7
                m.add_box(xx, yy, z + 0.37, 0.068, 0.066, h - 0.41, siding)
            m.add_box(xx, y, z + 0.04, 0.15, d + 0.03, 0.35, 'A5A094')
            m.add_box(xx, y, z + h * 0.74, 0.13, d - 0.38, 0.10, accent)
            for offset in (-d * 0.28, 0.0, d * 0.28):
                yy = y + offset
                window_z = z + h * 0.64
                m.add_box(xx + side * 0.071, yy, window_z, 0.082, d * 0.185, h * 0.102, '354E57')
                for pane in (-0.038, 0.038):
                    m.add_box(
                        xx + side * 0.119,
                        yy + pane * d,
                        window_z + 0.081,
                        0.024,
                        d * 0.067,
                        h * 0.066,
                        '95B8B7' if pane < 0 else '779F9F',
                    )
        for j in range(3):
            xx = x + (j - 1) * w * 0.274
            width = w * 0.238
            # Narrow tracks and jambs leave the door opening unobstructed.
            for side in (-1, 1):
                m.add_box(
                    xx + side * (portal_w * 0.5 + 0.054),
                    front_edge - 0.040,
                    floor,
                    0.114,
                    0.14,
                    opening_h + 0.12,
                    'D1CABC',
                )
            m.add_box(xx, front_edge - 0.043, floor + opening_h, portal_w + 0.22, 0.14, 0.16, 'D1CABC')
            furnishings = _HarborMesh()
            add_hall_workstation(furnishings, xx, front_edge, floor, portal_w, stores, j)
            interior = furnishings.attach_mesh(self.scene_root_node, sector + f' bay {j + 1} interior')
            self.workshop_doors.install(
                self.scene_root_node,
                (sector, j),
                (xx, front_edge - 0.097, floor),
                portal_w,
                opening_h,
                door,
                shutter_rib,
                interior,
                floor=floor,
            )
            m.add_box(xx, front_edge - 0.225, z + 0.026, width - 0.28, 0.085, 0.079, '777975')
            m.add_box(xx, front_edge - 0.16, z + h * 0.751, width - 0.24, 0.21, 0.095, accent)
            for side in (-1, 1):
                guard_x = xx + side * (width / 2 - 0.07)
                m.add_box(guard_x, front_edge - 0.117, z + 0.026, 0.102, 0.18, 0.56, '515D60')
                m.add_box(guard_x, front_edge - 0.224, z + 0.32, 0.10, 0.045, 0.144, 'D7AA61')
        vents = (-w * 0.32, 0.0, w * 0.32) if stores else (-w * 0.35, w * 0.35)
        for offset in vents:
            xx = x + offset
            # This ventilator is taken off the roof before the storage tower is built.
            vent = _HarborMesh() if stores and offset < 0 else m
            vent.add_box(xx, y + 0.21, roof_ridge - 0.03, 0.71, 0.81, 0.27, '797B76')
            vent.add_box(xx, y + 0.21, roof_ridge + 0.242, 0.85, 0.91, 0.057, 'ADADA6')
            if vent is not m:
                self.inventory_roof_vent = vent.attach_mesh(self.scene_root_node, 'West warehouse roof ventilator')
        m.add_box(x, front_edge - 0.12, z + h * 0.79, w * 0.88, 0.16, 0.77, '164654')
        for side in (-1, 1):
            m.add_box(x + side * (w * 0.409), front_edge - 0.204, z + h * 0.79 + 0.115, 0.156, 0.022, 0.535, accent)
        self._add_scene_text(display_name, (x, front_edge - 0.215, z + h * 0.79 + 0.14), 0.53, 'F0EEE0')
        for bay, offset in enumerate((-w * 0.274, 0.0, w * 0.274)):
            xx = x + offset
            self.shift_scene.install(
                self.scene_root_node,
                (sector, bay),
                (xx, front_edge - 0.31, z + h * 0.72),
                (xx, front_edge - 1.9, 1.757, 2.5, 2.95),
                scale=0.89,
            )
        for side in (-1, 1):
            xx = x + side * (w / 2 - 0.22)
            m.add_box(xx, front_edge - 0.14, z + 0.15, 0.13, 0.18, h - 0.2, 'E1CB9F')
            m.add_box(xx, front_edge - 0.17, z + 0.02, 0.22, 0.25, 0.78, 'DDA54D')

        shell = m.attach_mesh(self.scene_root_node, display_name + ' facade')
        self.facility_lighting.mount(
            shell, (x - w * 0.406, front_edge - 0.15, z + h * 0.77), (x + w * 0.406, front_edge - 0.15, z + h * 0.77)
        )

    def _create_capacity_additions(self):
        # Each upgrade adds a building section or equipment to the existing structure.
        # Build meshes once and reuse them after loading or restarting.
        construction_blueprints = (
            ('workshop', 1, (-7.1, 15.0, 1.69), 4.7, 7.0, 5.0, self._build_cnc_annex),
            ('workshop', 2, (-17.0, 16.0, 1.69), 10.6, 3.8, 9.8, self._build_extraction_system),
            ('inventory', 1, (4.0, 12.15, 1.69), 14.8, 3.75, 4.1, self._build_loading_platform),
            ('inventory', 2, (0.1, 20.0, 1.69), 6.8, 7.6, 9.7, self._create_storage_tower),
            ('administration', 1, (19.25, 15.7, 1.69), 5.8, 4.7, 3.9, self._build_offices),
            ('administration', 2, (19.25, 15.7, 1.69), 4.8, 4.5, 9.4, self._build_control_tower),
        )
        for key, level, pos, _width, _depth, _height, drawing in construction_blueprints:
            scene_root_node = self.scene_root_node.attachNewNode(f'{key} · expansion {level}')
            scene_root_node.setPos(*pos)
            m = _HarborMesh()
            drawing(m, scene_root_node)
            m.attach_mesh(scene_root_node, 'Structure and equipment')
            scene_root_node.hide()
            self.expansion_nodes[key, level] = scene_root_node

    def _build_cnc_annex(self, m, parent_node):
        # CNC annex with sawtooth skylights and a roll-up door.
        first_edge, panel_depth, eave, peak = self.CNC_ANNEX_ROOF
        m.add_box(0, 0, 0.02, 4.6, 6.85, 3.55, '985C47')
        m.add_box(0, -3.44, 0.04, 3.48, 0.12, 2.70, '484845')
        for i in range(6):
            m.add_box(0, -3.54, 0.26 + i * 0.36, 3.33, 0.05, 0.061, '76746C')
        for j in range(3):
            low_y = first_edge + j * panel_depth
            high_y = low_y + panel_depth
            m.face([(-2.4, low_y, eave), (2.4, low_y, eave), (2.4, high_y, peak), (-2.4, high_y, peak)], 'C6C5BC')
            m.add_box(0, high_y - 0.04, eave - 0.02, 4.70, 0.11, peak - eave - 0.02, '57868D')
            for s in (-1, 1):
                xx = s * 2.305
                face = [(xx, low_y, eave - 0.02), (xx, high_y, eave - 0.02), (xx, high_y, peak - 0.01)]
                m.face(face if s == 1 else face[::-1], '815140')
        m.add_box(0, -3.53, 2.78, 4.12, 0.13, 0.59, '247685')
        self.facility_lighting.mount(parent_node, (-1.38, -3.43, 3.48))
        self._add_scene_text(
            localized_text('yard_scene.cnc_annex.text_line.1'),
            (0, -3.605, 2.89),
            0.40,
            'F8E9C8',
            parent_node=parent_node,
        )

    def _build_extraction_system(self, m, parent_node):
        # Two extraction towers with a cyclone separator and a maintenance walkway.
        _, ridge_y, _, depth, height = self.MAIN_WORKSHOP_FOOTPRINT
        eave, ridge, overhang = self.PITCHED_WORKSHOP_ROOF
        slope = (ridge - eave) / (depth / 2 + overhang)
        duct_y = 1.70
        roof_z = (
            self.WORKSHOP_BASE_Z + height + ridge - parent_node.getZ() - slope * (parent_node.getY() + duct_y - ridge_y)
        )
        # A collar follows the rear roof pitch and the vertical duct enters it.
        flashing_base, flashing_top = -0.022, 0.118
        for x, h in ((-2.95, 10.22), (2.88, 9.2)):
            for dx in (-0.63, 0.63):
                for y in (-0.66, 0.66):
                    m.add_box(x + dx, y, 5.37, 0.12, 0.12, 2.07, '555F60')
            m.add_tube((x, 0, 6.08), (x, 0, 7.36), 0.27, 'AAA9A1', 12, 1.0)
            m.add_tube((x, 0, 7.36), (x, 0, 8.25), 1.0, 'CCCBC4', 12)
            m.add_tube((x, 0, 8.25), (x, 0, 8.57), 1.0, 'ADADA7', 12, 0.64)
            m.add_tube((x, 0, 8.51), (x, 0, h), 0.52, 'B9B9B2', 12, 0.43)
            m.add_tube((x, 0, h - 0.47), (x, 0, h - 0.18), 0.46, 'B87354', 12)
            m.add_tube((x, 0, h), (x, 0, h + 0.105), 0.51, '595955', 12)
            m.add_tube((x, 0.74, 7.56), (x, duct_y, 7.56), 0.30, 'C8C7BE', 10)
            m.add_tube((x, duct_y, 7.56), (x, duct_y, roof_z - 0.29 * slope - 0.018), 0.29, 'B0B0AA', 10)
            m.add_tube(
                (x, duct_y + slope * flashing_base, roof_z + flashing_base),
                (x, duct_y + slope * flashing_top, roof_z + flashing_top),
                0.39,
                '918F88',
                12,
            )
        m.add_box(0, -0.84, 6.95, 7.65, 0.87, 0.19, 'B98255')
        for x in (-3.73, -1.85, 0, 1.85, 3.73):
            m.add_tube((x, -1.24, 7.12), (x, -1.24, 7.79), 0.046, 'DDB76E', 6)
        m.add_tube((-3.77, -1.24, 7.79), (3.77, -1.24, 7.79), 0.042, 'DDB76E', 6)
        m.add_box(0, -1.29, 6.96, 3.66, 0.10, 0.53, '3D6873')
        self.facility_lighting.mount(parent_node, (2.65, -1.275, 7.07))
        self._add_scene_text(
            localized_text('yard_scene.extraction.text_line.1'),
            (0, -1.35, 7.045),
            0.335,
            'E8E6D2',
            parent_node=parent_node,
        )

    def _build_loading_platform(self, m, parent_node):
        # Industrial canopy, pallets, and three receiving platforms.
        m.add_box(0, 0, 0.02, 14.65, 3.67, 0.50, 'A8A59A')
        m.add_box(0, -1.85, 0.02, 14.75, 0.16, 0.49, '77766E')
        for x in (-6.87, -2.35, 2.35, 6.87):
            for y in (-1.53, 1.35):
                m.add_box(x, y, 0.52, 0.13, 0.13, 2.93, 'D5AD6D')
            m.add_box(x, -1.54, 0.53, 0.23, 0.23, 0.62, 'CB944E')
        m.add_box(0, 0, 3.47, 15.26, 4.0, 0.20, '737575')
        m.add_box(0, -2.02, 3.38, 15.23, 0.13, 0.43, '555653')
        self.facility_lighting.mount(parent_node, (-3.0, -2.085, 3.61), (3.0, -2.085, 3.61))
        for i, x in enumerate((-5.0, -0.45, 4.0)):
            m.add_box(x, -0.72, 0.52, 1.85, 1.29, 0.10, '9F805E')
            for n in range(2 + i % 2):
                xx = x + (n % 2) * 0.78 - 0.36
                z = 0.62 + (n // 2) * 0.63
                m.add_box(xx, -0.74, z, 0.71, 1.15, 0.60, 'BB956E')
                m.add_box(xx, -1.33, z + 0.37, 0.74, 0.041, 0.075, 'D4BF94')
            self._add_scene_text(f'0{i + 1}', (x, -2.10, 3.44), 0.30, 'F6E7C7', parent_node=parent_node)

    def _create_storage_tower(self, m, parent_node):
        # Automated high-bay storage with a pallet lift visible on the front.
        m.add_box(0, 0, 5.48, 6.48, 7.15, 3.88, 'BBAD92')
        m.add_box(0, 0, 9.36, 6.87, 7.49, 0.25, '737575')
        for x in (-3.12, -2.08, -1.04, 0, 1.04, 2.08, 3.12):
            m.add_box(x, -3.61, 5.55, 0.085, 0.10, 3.77, '9B907B')
        for y in (-3.33, -2, -0.66, 0.66, 2, 3.33):
            m.add_box(3.29, y, 5.56, 0.09, 0.10, 3.72, '9B907B')
        m.add_box(1.9, -3.77, 5.51, 1.58, 0.31, 3.9, '51524E')
        for x in (1.22, 2.58):
            m.add_box(x, -4.03, 5.46, 0.12, 0.20, 4.18, 'E1AF69')
        m.add_box(1.90, -4.07, 7.01, 1.70, 0.92, 0.14, 'D8A662')
        m.add_box(1.91, -4.0, 7.15, 1.03, 0.67, 0.70, 'B69269')
        m.add_box(-0.95, -3.72, 7.97, 3.67, 0.12, 0.90, '294F60')
        self.facility_lighting.mount(parent_node, (0.0, -3.65, 7.32))
        self._add_scene_text(
            localized_text('yard_scene.vertical_storage.text_line.1'),
            (-0.95, -3.80, 8.15),
            0.44,
            'F9EAC8',
            parent_node=parent_node,
        )
        for x in (-2.01, -0.1):
            m.add_box(x, 0.12, 9.61, 1.28, 2.34, 0.43, 'BABAB1')
            for i in range(5):
                m.add_box(x, -0.77 + i * 0.42, 10.04, 1.14, 0.062, 0.047, '757671')

    def _build_offices(self, m, parent_node):
        # Glass reception wing, stairs, and a canopy with a sign.
        m.add_box(0, 0, 0.03, 5.87, 4.56, 0.33, 'B7B3A7')
        m.add_box(0, 0, 0.35, 5.54, 4.22, 2.70, 'D9CBAE')
        m.add_box(0, -2.16, 0.75, 5.48, 0.10, 1.88, '477788')
        m.add_box(2.80, 0, 0.75, 0.11, 4.12, 1.88, '578394')
        for x in (-2.69, -1.62, -0.54, 0.54, 1.62, 2.69):
            m.add_box(x, -2.24, 0.72, 0.11, 0.10, 1.96, 'DED7C8')
        for x in (-1.75, -0.60, 0.6, 1.75):
            m.add_box(2.85, x, 0.70, 0.11, 0.105, 2, 'D2CBBB')
        m.add_box(0, 0, 2.99, 6.10, 4.63, 0.26, 'AC6349')
        m.add_box(0, -2.38, 2.72, 5.70, 0.08, 0.45, '305D67')
        self.facility_lighting.mount(parent_node, (2.55, -2.315, 3.21))
        self._add_scene_text(
            localized_text('yard_scene.offices.text_line.1'), (0, -2.43, 2.805), 0.30, 'F4E7CB', parent_node=parent_node
        )
        # The side entrance leaves the shared apron clear of the woodworking bays.
        m.add_box(-2.79, 0.54, 0.35, 0.085, 0.94, 2.05, '575A57')
        m.add_box(-3.10, 0.54, 0, 0.65, 1.93, 0.21, 'CFCCB7')
        m.add_box(-3.49, 0.54, 0, 0.67, 1.93, 0.12, 'CFCCB7')

    def _build_control_tower(self, m, parent_node):
        # New upper floor with panoramic views, a walkway, and a radar antenna.
        m.add_box(0, 0.15, 3.25, 2.88, 2.81, 2.22, 'D9CBAE')
        for s in (-1, 1):
            m.add_box(s * 1.49, -0.22, 3.46, 0.09, 1.02, 1.63, '517682')
        m.add_box(0, 0, 5.43, 4.91, 4.43, 0.33, 'AC6349')
        m.add_box(0, 0, 5.76, 4.15, 3.79, 1.86, '3B697A')
        for x in (-2.04, -1, 0, 1, 2.04):
            for s in (-1, 1):
                m.add_box(x, s * 1.93, 5.75, 0.105, 0.10, 1.89, 'DCD6C9')
        for y in (-1.73, -0.6, 0.6, 1.73):
            m.add_box(2.1, y, 5.76, 0.10, 0.105, 1.88, 'DCD6C9')
        m.add_box(0, 0, 7.63, 4.76, 4.31, 0.26, 'C5BFB1')
        m.add_tube((0, 0, 7.88), (0, 0, 8.91), 0.16, '819299', 9)
        m.add_tube((0, 0, 8.86), (0, 0, 9.04), 0.33, 'B5C4B9', 9)
        r = _HarborMesh()
        r.add_box(0, 0, 0, 2.20, 0.25, 0.28, 'ECECD6')
        r.add_box(0, 0, -0.13, 0.54, 0.34, 0.18, 'CD9764')
        self.radar = r.attach_mesh(parent_node, 'Operations radar')
        self.radar.setPos(0, 0, 9.02)
        m.add_box(0, -2.22, 5.43, 3.69, 0.071, 0.36, '315969')
        self.facility_lighting.mount(parent_node, (2.16, -2.215, 5.62))
        self._add_scene_text(
            localized_text('yard_scene.command_tower.text_line.1'),
            (0, -2.27, 5.485),
            0.27,
            'F7E9D1',
            parent_node=parent_node,
        )

    # The modules open south onto the service road. Each opening serves
    # a workstation the simulation can reserve for a job.
    WORKSHOP_SITES = {'painting': (-21.2, 27.4), 'fabrication': (-7.3, 27.4), 'carpentry': (15.8, 11.5)}

    SHOP_DISPLAY_NAMES = {
        'painting': localized_text('yard_scene.sector_names.painting.1'),
        'fabrication': localized_text('yard_scene.sector_names.fabrication.1'),
        'carpentry': localized_text('yard_scene.sector_names.carpentry.1'),
    }

    WORKSHOP_SIGN_TEXTS = {
        'fabrication': localized_text('yard_scene.sector_signs.fabrication.1'),
        'carpentry': localized_text('yard_scene.sector_signs.carpentry.1'),
    }

    CARPENTRY_DEPTH_SCALE = 0.58

    PAINT_BAY_STYLES = (
        dict(
            label='PREP', walls='AA9876', fascia='695845', roof='ABA69A', seam='918C81', front_roof=3.06, rear_roof=3.48
        ),
        dict(
            label='SPRAY',
            walls='E5E1D2',
            fascia='924E3C',
            roof='C7C7BD',
            seam='A7A8A1',
            front_roof=3.68,
            rear_roof=3.68,
        ),
        dict(
            label='FINISH',
            walls='C9B89A',
            fascia='68584E',
            roof='737475',
            seam='666765',
            front_roof=3.44,
            rear_roof=3.44,
        ),
    )

    TRADE_BAY_STYLES = {
        'fabrication': dict(walls='777977', fascia='505453', roof='A4A5A0', eave=3.62, peak=4.20),
        'carpentry': dict(walls='9B7653', fascia='6B4E3A', roof='827C70', eave=3.40, peak=3.98),
    }

    def _build_production_sectors(self):
        self.shop_module_nodes = {}
        self.shop_module_geometry = {}
        self.workshop_status_lamps = {}
        self.previous_workshop_usage = None
        paint_fittings = (
            self._build_paint_prep_equipment,
            self._build_painting_equipment,
            self._build_paint_finish_equipment,
        )
        draw_fittings = {'fabrication': self._build_fabrication_equipment, 'carpentry': self._build_carpentry_equipment}
        for key, (x, y) in self.WORKSHOP_SITES.items():
            for i in range(3):
                module = self.scene_root_node.attachNewNode(self.SHOP_DISPLAY_NAMES[key] + f' · bay {i + 1}')
                module.setPos(x + 4.35 * i, y, 1.70)
                if key == 'carpentry':
                    module.setSy(self.CARPENTRY_DEPTH_SCALE)
                m = _HarborMesh()
                m.add_box(0, 0, 0, 4.33, 5.34, 0.14, 'B9B4A7', top_spacing=1.0)
                m.add_box(0, 0.02, 0.14, 4.09, 4.85, 0.08, '848079', top_spacing=1.0)
                if key == 'painting':
                    profile = self.PAINT_BAY_STYLES[i]
                    self._build_paint_bay_shell(m, profile)
                    fascia_base = profile['front_roof'] - 0.58
                    name = f'PAINT {profile["label"]} {i + 1}'
                    sign_height, sign_scale = profile['front_roof'] - 0.38, 0.31
                    fittings = paint_fittings[i]
                else:
                    profile = self.TRADE_BAY_STYLES[key]
                    self._build_trade_bay_shell(m, key, profile)
                    fascia_base = profile['eave'] - 0.58
                    name = f'{self.WORKSHOP_SIGN_TEXTS[key]} {i + 1}'
                    sign_height, sign_scale = fascia_base + 0.20, 0.30
                    fittings = draw_fittings[key]
                self._add_scene_text(name, (0, -2.62, sign_height), sign_scale, 'F1E6C7', parent_node=module)
                # The jamb holds the occupancy signal alongside the open entrance.
                m.add_box(1.90, -2.55, 2.44, 0.42, 0.21, 0.12, '536970')
                m.add_box(1.71, -2.65, 2.24, 0.38, 0.12, 0.57, '293D43')
                light = _HarborMesh()
                light.add_tube((1.71, -2.70, 2.53), (1.71, -2.80, 2.53), 0.13, 'FFFFFF', 12)
                signal = light.attach_mesh(module, 'Worksite status')
                signal.setLightOff(1)
                fitout = module.attachNewNode('Equipped bay')
                self.shop_module_geometry[key, i + 1] = fitout
                m.attach_mesh(fitout, 'Walls and roof')
                furnishings = _HarborMesh()
                fittings(furnishings)
                interior = furnishings.attach_mesh(fitout, 'Workshop equipment')
                panel = {
                    'painting': ('A89B84', 'B9BDB5', '9B978C'),
                    'fabrication': ('707774',) * 3,
                    'carpentry': ('9F8D76',) * 3,
                }[key][i]
                self.workshop_doors.install(
                    module,
                    (key, i),
                    (0.0, -2.56, 0.225),
                    3.81,
                    fascia_base - 0.225,
                    panel,
                    '88877D',
                    interior,
                    floor=0.225,
                )
                self.facility_lighting.mount(module, (-1.47, -2.59, fascia_base + 0.23))
                lamp_scale = 0.57
                lamp_base = fascia_base - 0.25 * lamp_scale + 0.004
                self.shift_scene.install(
                    module, (key, i), (0.0, -2.58, lamp_base), (0.0, -2.65, 0.230, 1.89, 2.0), scale=lamp_scale
                )
                # Show the moving equipment only while its bay is in use.
                visible_activity = _HarborMesh()
                if key == 'painting':
                    self._build_paint_bay_activity(visible_activity, i)
                elif key == 'carpentry':
                    self._build_carpentry_activity(visible_activity)
                else:
                    self._build_fabrication_activity(visible_activity)
                piece = visible_activity.attach_mesh(module, 'Part in production')
                self.shop_module_nodes[key, i + 1] = module
                self.workshop_status_lamps[key, i + 1] = (signal, piece)
        self._build_paint_booth_extraction()
        self._build_air_monitor()

    @staticmethod
    def _build_trade_bay_shell(m, key, profile):
        wall, fascia, roof = profile['walls'], profile['fascia'], profile['roof']
        eave, peak = profile['eave'], profile['peak']
        ceiling = eave - 0.15
        carpentry = key == 'carpentry'
        rear_beam = ceiling + 0.05 if carpentry else ceiling
        m.add_box(0, 2.43, 0.18, 4.24, 0.19, rear_beam - 0.173, wall)
        for side in (-1, 1):
            x = 2.06 * side
            post = 'D0AD83' if carpentry else 'B2B0A6'
            m.add_box(x, 0.05, 0.18, 0.15, 4.92, ceiling - 0.18, wall)
            m.add_box(x, -2.45, 0.17, 0.22, 0.25, ceiling - 0.14, post)
            m.add_box(x, -2.49, 0.17, 0.22, 0.28, 0.68, 'AA754C' if carpentry else 'D5A45B')
            if carpentry:
                for z in (0.68, 1.22, 1.76, 2.30, 2.84):
                    m.add_box(x + side * 0.078, 0.05, z, 0.031, 4.81, 0.051, 'BF986D')
                gable = [
                    (x + side * 0.075, -2.59, ceiling),
                    (x + side * 0.075, 2.61, ceiling),
                    (x + side * 0.075, 0.0, peak - 0.15),
                ]
                m.face(gable[::side], wall)
                m.face([(u - side * 0.15, v, w) for u, v, w in gable[::-side]], wall)
            else:
                for y in (-1.56, -0.62, 0.36, 1.34, 2.16):
                    m.add_box(x + side * 0.08, y, 0.22, 0.042, 0.093, ceiling - 0.25, '8F918C')
                m.add_box(x, -0.02, ceiling - 0.16, 0.15, 5.18, 0.19, '666966')
        m.add_box(0, -2.51, eave - 0.58, 4.24, 0.20, 0.50, fascia)
        if carpentry:
            section = ((-2.61, eave), (0.0, peak), (2.63, eave), (2.63, ceiling), (0.0, peak - 0.15), (-2.61, ceiling))
            for i, (y, z) in enumerate(section):
                next_y, next_z = section[(i + 1) % len(section)]
                m.face(
                    [(-2.175, y, z), (2.175, y, z), (2.175, next_y, next_z), (-2.175, next_y, next_z)],
                    roof if i < 2 else fascia,
                )
            for x in (-1.65, -0.83, 0.0, 0.83, 1.65):
                for y in (-2.56, 2.58):
                    m.add_tube((x, y, eave + 0.013), (x, 0.0, peak + 0.01), 0.022, '6E685F', 6)
        else:
            # A low filtered skylight and ventilation monitor sits above the steel cutting floor.
            m.add_box(0, 0.01, ceiling, 4.35, 5.24, 0.15, roof)
            m.add_box(0, 0.32, eave, 2.46, 3.52, peak - eave - 0.13, '696C69')
            m.add_box(0, 0.32, peak - 0.13, 2.46, 3.52, 0.13, '93948D')
            for y in (-1.459, 2.10):
                m.add_box(0, y, eave + 0.11, 2.18, 0.063, 0.25, '85ACB2')
                for x in (-0.61, 0.0, 0.61):
                    m.add_box(x, y, eave + 0.10, 0.056, 0.075, 0.28, '646964')
            for x in (-1.65, 1.65):
                m.add_box(x, 0.02, eave, 0.064, 5.13, 0.054, '7F817D')

    @staticmethod
    def _build_paint_bay_shell(m, profile):
        front, rear = profile['front_roof'], profile['rear_roof']
        wall, fascia, roof = profile['walls'], profile['fascia'], profile['roof']
        pitched = front < rear
        front_eave, rear_eave = front - 0.15, rear - 0.15
        # The jambs and rear wall carry the canopy. The bay stays open to the apron.
        m.add_box(0, 2.43, 0.18, 4.24, 0.19, rear_eave - 0.17, wall)
        for side in (-1, 1):
            x = side * 2.06
            m.add_box(x, 0.05, 0.18, 0.15, 4.92, front_eave - 0.18, wall)
            m.add_box(x, -2.45, 0.17, 0.22, 0.25, front_eave - 0.145, 'E1D9BC')
            m.add_box(x, -2.49, 0.17, 0.22, 0.28, 0.78, 'DEAC5D')
            for y in (-1.48, -0.56, 0.39, 1.31, 2.15):
                m.add_box(x + side * 0.08, y, 0.22, 0.044, 0.075, front - 0.45, 'A29C90')
            if pitched:
                edge = x + side * 0.075
                infill = [(edge, -2.59, front_eave), (edge, 2.53, front_eave), (edge, 2.53, rear_eave)]
                m.face(infill[::side], wall)
                m.face([(u - side * 0.15, v, w) for u, v, w in infill[::-side]], wall)
        m.add_box(0, -2.51, front - 0.58, 4.24, 0.20, 0.50, fascia)
        top = [(-2.175, -2.61, front), (2.175, -2.61, front), (2.175, 2.63, rear), (-2.175, 2.63, rear)]
        underside = [(x, y, z - 0.15) for x, y, z in top]
        m.face(top, roof)
        m.face(underside[::-1], '777771')
        for i in range(4):
            next_i = (i + 1) % 4
            m.face([underside[i], underside[next_i], top[next_i], top[i]], fascia)
        for x in (-1.63, -0.81, 0.0, 0.81, 1.63):
            m.add_tube((x, -2.57, front + 0.013), (x, 2.58, rear + 0.013), 0.023, profile['seam'], 6)

        if profile['label'] == 'SPRAY':
            # Low intake plenums are visible beside the taller working exhaust.
            for x in (-1.24, 1.24):
                m.add_box(x, 0.78, rear, 0.80, 2.24, 0.24, '989C96')
                for y in (-0.08, 0.22, 0.52, 0.82, 1.12, 1.42):
                    m.add_box(x, y, rear + 0.24, 0.82, 0.067, 0.05, 'C7C8C0')
        elif profile['label'] == 'FINISH':
            m.add_box(0, 0.23, rear, 2.51, 3.77, 0.71, '9B9489')
            m.add_box(0, 0.23, rear + 0.71, 2.76, 3.98, 0.19, 'C7C4B8')
            for side in (-1, 1):
                y = 0.23 + side * 1.89
                m.add_box(0, y, rear + 0.17, 2.27, 0.070, 0.43, '79ADB5')
                for x in (-0.75, 0.0, 0.75):
                    m.add_box(x, y + side * 0.038, rear + 0.15, 0.057, 0.019, 0.48, 'C8C4B6')
                x = side * 1.26
                for y in (-0.84, 0.23, 1.30):
                    m.add_box(x, y, rear + 0.17, 0.071, 0.94, 0.43, '8BB6BD')

    @staticmethod
    def _build_paint_prep_equipment(m):
        # Sanding table, vacuum and masking supplies leave the forward bay clear.
        for x in (-1.38, 0.61):
            for y in (0.58, 1.46):
                m.add_box(x, y, 0.218, 0.14, 0.14, 0.72, '67675F')
        m.add_box(-0.39, 1.02, 0.93, 2.25, 1.03, 0.12, 'A69C86')
        m.add_box(-0.94, 1.02, 1.05, 0.54, 0.45, 0.12, 'B38A50')
        m.add_tube((0.22, 1.00, 1.05), (0.22, 1.00, 1.39), 0.16, '79776F', 10)
        m.add_tube((1.27, 1.05, 0.218), (1.27, 1.05, 0.89), 0.27, 'BEA56D', 12)
        m.add_tube((1.27, 1.05, 0.88), (0.75, 1.02, 1.14), 0.065, '52534E', 8)
        m.add_tube((0.75, 1.02, 1.14), (0.35, 1.01, 1.17), 0.065, '52534E', 8)
        for x in (-1.55, 1.56):
            m.add_box(x, 2.31, 0.22, 0.13, 0.22, 1.66, '77776D')
        m.add_tube((-1.55, 2.31, 1.81), (1.56, 2.31, 1.81), 0.067, '93948D', 8)
        for x, color in ((-1.15, 'D9C385'), (-0.47, 'B9C5AB'), (0.31, 'E9D6A3'), (1.05, 'B9AB8F')):
            m.add_tube((x - 0.25, 2.31, 1.81), (x + 0.25, 2.31, 1.81), 0.136, color, 12)

    @staticmethod
    def _build_painting_equipment(m):
        # Anchor the filter bank and the pressure vessel to the bay slab.
        for x in (-1.49, 1.49):
            m.add_box(x, 1.66, 0.218, 0.34, 0.47, 0.146, '686B66')
        m.add_box(0, 1.66, 0.36, 3.6, 0.31, 1.92, 'D5D4C9')
        for k in range(11):
            m.add_box(-1.60 + k * 0.32, 1.47, 0.48, 0.12, 0.048, 1.68, 'A3A29B')
        m.add_box(0, 1.53, 3.52, 1.44, 1.30, 0.55, 'AAA9A0')
        m.add_tube((0, 1.53, 4.0), (0, 1.53, 4.78), 0.28, 'C4C5BD', 12)
        m.add_tube((0, 1.53, 4.7), (0, 1.53, 4.86), 0.39, '878982', 12)
        for x, color_value in ((-0.83, 'B16654'), (-0.30, '5599A0'), (0.23, 'D2AE67')):
            m.add_tube((x, -0.12, 0.22), (x, -0.12, 0.86), 0.23, color_value, 12)
            m.add_tube((x, -0.12, 0.77), (x, -0.12, 0.84), 0.243, 'D8CEC0', 12)
        m.add_box(1.46, -0.72, 0.218, 0.56, 0.56, 0.126, '7D7D75')
        m.add_tube((1.46, -0.72, 0.34), (1.46, -0.72, 1.43), 0.22, 'C77D55', 10)
        m.add_tube((1.46, -0.72, 1.35), (1.30, -0.74, 1.62), 0.062, 'C7CABA')

    @staticmethod
    def _build_paint_finish_equipment(m):
        # Polishing and inspection bench below a ceiling-mounted lamp.
        for x in (-1.43, 0.45):
            for y in (0.63, 1.52):
                m.add_box(x, y, 0.218, 0.15, 0.15, 0.71, '727671')
        m.add_box(-0.49, 1.08, 0.92, 2.18, 1.07, 0.12, '9D9689')
        m.add_tube((-0.98, 1.13, 1.04), (-0.98, 1.13, 1.23), 0.215, 'DDBE83', 12)
        m.add_tube((-0.99, 0.95, 1.17), (-0.99, 0.84, 1.17), 0.12, 'DCE1CB', 12)
        m.add_box(1.29, 1.16, 0.218, 0.83, 0.96, 1.26, '92938D')
        for z in (0.50, 0.75, 1.0, 1.25):
            m.add_box(1.29, 0.66, z, 0.72, 0.045, 0.086, '575A56')
        for x in (-1.22, 0.62):
            m.add_tube((x, 1.13, 3.32), (x, 1.13, 1.96), 0.037, '858680', 7)
        m.add_box(-0.30, 1.13, 1.93, 2.21, 0.39, 0.12, '686A65')
        m.add_box(-0.30, 1.13, 1.909, 2.04, 0.31, 0.026, 'E9DFB0')

    @staticmethod
    def _build_paint_bay_activity(m, index):
        if index == 0:
            for x in (-1.10, 1.10):
                for y in (-1.91, -1.17):
                    m.add_tube((x, y, 0.22), (x, -1.52, 0.86), 0.061, 'AD946B', 7)
            m.add_box(0, -1.51, 0.80, 2.79, 0.44, 0.16, 'A28C6C')
            m.add_box(0, -1.58, 0.96, 2.65, 0.31, 0.25, 'D2B879')
            for x in (-0.93, -0.31, 0.31, 0.93):
                m.add_box(x, -1.75, 1.09, 0.10, 0.023, 0.119, 'E4D59E')
        elif index == 1:
            for x in (-1.18, 1.18):
                m.add_tube((x, -1.95, 0.22), (x, -1.62, 1.23), 0.048, 'BFA774', 7)
                m.add_tube((x, -1.28, 0.22), (x, -1.62, 1.23), 0.048, 'BFA774', 7)
            for height, depth, width, color in (
                (0.72, -1.62, 2.75, '397B98'),
                (0.95, -1.57, 2.59, '51A0AB'),
                (1.18, -1.52, 2.43, '93BAC2'),
            ):
                m.add_box(0, depth, height, width, 0.14, 0.25, color)
        else:
            m.add_box(0, -1.55, 0.39, 2.89, 0.85, 0.13, '52757C')
            for x in (-1.11, 1.11):
                for y in (-1.83, -1.28):
                    m.add_tube((x - 0.091, y, 0.36), (x + 0.091, y, 0.36), 0.14, '475654', 10)
            m.add_box(0, -1.55, 0.52, 2.63, 0.50, 0.43, '547D89')
            m.add_box(0, -1.55, 0.95, 2.73, 0.48, 0.16, 'E2DAC0')
            m.add_box(0, -1.79, 0.75, 2.65, 0.027, 0.08, 'A4C7C2')

    @staticmethod
    def _build_fabrication_equipment(m):
        m.add_box(0, -0.55, 0.218, 2.80, 1.76, 0.57, '4E6772')
        m.add_box(0, -0.55, 0.78, 2.95, 1.92, 0.15, '9CAAA5')
        for k in range(9):
            m.add_box(-1.27 + k * 0.32, -0.54, 0.93, 0.044, 1.71, 0.042, '627C80')
        for xx in (-1.53, 1.53):
            m.add_box(xx, -0.24, 0.22, 0.24, 2.74, 0.22, '607781')
            m.add_box(xx, 0.25, 0.4, 0.20, 0.29, 1.29, 'D9A44E')
        m.add_box(0, 0.25, 1.64, 3.27, 0.31, 0.25, 'E4B65F')
        m.add_box(0.6, 0.24, 1.37, 0.48, 0.42, 0.38, '526E78')
        m.add_tube((0.61, 0.24, 1.40), (0.61, 0.24, 1.01), 0.072, 'BDC9BA', 8, 0.028)
        m.add_box(-1.65, -1.47, 0.218, 0.35, 0.42, 0.237, '637D83')
        m.add_box(-1.65, -1.47, 0.45, 0.24, 0.23, 0.92, '849894')
        m.add_box(-1.64, -1.47, 1.26, 0.52, 0.25, 0.49, '586F77')
        m.add_box(-1.64, -1.605, 1.43, 0.36, 0.025, 0.18, 'A3CCCC')
        # Flat stock waits behind the cutting bed, on raised handling rails.
        for x in (-0.86, 0.86):
            m.add_box(x, 1.73, 0.218, 0.20, 0.89, 0.17, '647B83')
        for z, color in ((0.381, '648490'), (0.453, 'A4B6B6'), (0.508, '79939A')):
            m.add_box(0.02, 1.72, z, 2.35, 0.76, 0.071, color)

    @staticmethod
    def _build_fabrication_activity(m):
        # The sheet and clamps sit on the slats of the cutting table.
        m.add_box(0, -0.68, 0.97, 2.57, 1.35, 0.09, '5C879A')
        m.add_box(0.12, -0.71, 1.059, 1.55, 0.025, 0.013, 'BFCECA')
        m.add_box(0.12, -0.38, 1.059, 1.55, 0.025, 0.013, 'BFCECA')
        for x in (-1.16, 1.16):
            m.add_box(x, -1.18, 1.057, 0.24, 0.19, 0.10, 'DAB36A')
            m.add_box(x, -1.18, 1.147, 0.09, 0.09, 0.072, '597786')

    @staticmethod
    def _build_carpentry_equipment(m):
        # Main workbench, guarded table saw, and timber shelving.
        for x in (-1.26, 1.26):
            for y in (-1.56, -0.61):
                m.add_box(x, y, 0.18, 0.18, 0.18, 0.70, '4B6260')
        m.add_box(0, -1.1, 0.87, 2.86, 1.28, 0.09, 'BD9160')
        m.add_box(0.65, 0.78, 0.18, 1.16, 1.27, 0.94, '526D67')
        m.add_box(0.65, 0.78, 1.12, 1.37, 1.43, 0.09, 'ACB7AD')
        m.add_tube((0.57, 0.78, 1.19), (0.71, 0.78, 1.19), 0.24, 'C2CCC5', 16)
        # A fixed arm supports the shroud clear of the saw disc.
        for side in (-1, 1):
            m.add_box(0.64 + side * 0.144, 0.78, 1.28, 0.053, 0.55, 0.18, 'DEA257')
        m.add_box(0.64, 0.78, 1.45, 0.34, 0.55, 0.062, 'DEA257')
        m.add_tube((1.10, 1.12, 1.20), (1.10, 1.12, 1.52), 0.059, 'A67A4C', 7)
        m.add_tube((1.10, 1.12, 1.52), (0.67, 0.93, 1.495), 0.049, 'A67A4C', 7)
        for x in (-1.73, -0.72):
            m.add_box(x, 1.58, 0.18, 0.08, 0.79, 1.91, '566F67')
        for z in (0.43, 0.97, 1.54):
            m.add_box(-1.23, 1.58, z, 1.13, 0.82, 0.075, '677D73')
            for offset, color_value in zip((-0.26, 0, 0.26), ('A8744A', 'D0A677', 'BC8B58')):
                m.add_box(-1.23, 1.58 + offset, z + 0.075, 1.23, 0.20, 0.076, color_value)
        m.add_tube((1.66, 1.54, 0.2), (1.66, 1.54, 1.26), 0.24, '738B7D', 12)
        m.add_tube((1.66, 1.54, 1.26), (1.50, 1.54, 1.70), 0.074, 'B5BCAF')
        m.add_tube((1.50, 1.54, 1.70), (0.67, 0.93, 1.51), 0.067, 'B5BCAF')

    @staticmethod
    def _build_carpentry_activity(m):
        # Planks and the glued lamination sit on the forward workbench.
        for y, width, color in ((-1.46, 2.59, 'B78157'), (-1.19, 2.43, 'D6AB79'), (-0.87, 2.26, 'BC8F64')):
            m.add_box(0, y, 0.959, width, 0.21, 0.093, color)
        m.add_box(0.06, -0.86, 1.05, 1.75, 0.17, 0.075, '9A6F4E')
        for x in (-0.83, 0.84):
            m.add_box(x, -0.86, 1.12, 0.071, 0.23, 0.05, '6C8784')

    def _build_paint_booth_extraction(self):
        self.paint_ventilation = self.scene_root_node.attachNewNode('Extraction and activated carbon unit')
        xx, yy = self.WORKSHOP_SITES['painting']
        self.paint_ventilation.setPos(xx - 2.72, yy, 1.7)
        m = _HarborMesh()
        m.add_box(0, -0.12, 0, 1.03, 3.0, 0.17, 'B4AEA1')
        m.add_box(0, -0.32, 0.18, 0.91, 2.13, 1.32, '827D72')
        for k in range(6):
            m.add_box(-0.47, -1.13 + k * 0.30, 0.31, 0.055, 0.063, 0.98, 'C1C1B6')
        # Enter the first booth through its west wall above the filter housing.
        m.add_tube((0, 0.33, 1.44), (0, 0.33, 2.67), 0.23, 'C6C6BF', 12)
        m.add_box(0, 0.33, 2.42, 0.49, 0.49, 0.48, 'ADAEA7')
        m.add_tube((0.18, 0.33, 2.65), (0.69, 0.33, 2.65), 0.23, 'C6C6BF', 12)
        m.add_box(0.57, 0.33, 2.31, 0.10, 0.70, 0.68, '82837C')
        m.add_box(0, -0.98, 1.49, 0.91, 0.85, 0.14, '555957')
        m.attach_mesh(self.paint_ventilation, 'Duct and heat exchanger')
        rotor = _HarborMesh()
        for k in range(5):
            a = math.tau * k / 5
            dx, dy = math.cos(a), math.sin(a)
            blade = [
                (0, 0, 0),
                (0.34 * dx - 0.10 * dy, 0.34 * dy + 0.1 * dx, 0),
                (0.30 * dx + 0.12 * dy, 0.30 * dy - 0.12 * dx, 0),
            ]
            rotor.face(blade, 'E8DDC0')
            rotor.face(blade[::-1], 'E8DDC0')
        self.fan_rotor = rotor.attach_mesh(self.paint_ventilation, 'Extraction fan')
        self.fan_rotor.setPos(0, -0.98, 1.65)
        self.paint_ventilation.hide()

    def _build_air_monitor(self):
        # The air monitoring station shows a reading independent of water pollution.
        self.air_quality_station = self.scene_root_node.attachNewNode('Air quality station')
        self.air_quality_station.setPos(-25.22, 12.95, 1.71)
        m = _HarborMesh()
        m.add_box(0, 0, 0, 0.75, 0.73, 0.20, 'B9C2B3')
        m.add_tube((0, 0, 0.2), (0, 0, 3.72), 0.072, 'A9BAB1', 8)
        m.add_box(0, 0, 1.1, 0.68, 0.56, 0.99, 'D1D7C7')
        for i in range(5):
            m.add_box(-0.11, -0.30, 1.23 + i * 0.12, 0.32, 0.05, 0.036, '7C9593')
        for z in (2.58, 2.69, 2.8, 2.91):
            m.add_disc(0, 0, z, 0.23, 0.23, 'D3DCCA', 12)
        m.add_tube((0, 0, 3.66), (0.58, 0, 3.66), 0.050, '839895')
        m.attach_mesh(self.air_quality_station, 'Probe and sampler')
        windsock = _HarborMesh()
        for i in range(5):
            windsock.add_tube(
                (0.27 * i, 0, -0.04 * i),
                (0.27 * (i + 1), 0, -0.04 * (i + 1)),
                0.22 - 0.024 * i,
                'D88E50' if i % 2 == 0 else 'DEDCC7',
                10,
                0.196 - 0.024 * i,
            )
        self.windsock = windsock.attach_mesh(self.air_quality_station, 'Windsock')
        self.windsock.setPos(0.58, 0, 3.65)
        m = _HarborMesh()
        m.add_tube((0, 0, 3.17), (0, 0, 3.48), 0.17, 'FFFFFF', 12)
        self.air_monitor_light = m.attach_mesh(self.air_quality_station, 'Air sensor signal')
        self.air_monitor_light.setLightOff(1)
        self.previous_air_state = None

    def _sync_workshop_areas(self, g, t):
        levels = g.shop_levels
        stations = self.workshop_doors.frame_stations(g)
        summary = tuple(
            (key, levels[key], tuple((key, i) in stations for i in range(3))) for key in self.WORKSHOP_SITES
        )
        if summary != self.previous_workshop_usage:
            self.previous_workshop_usage = summary
            for key, level, occupied in summary:
                for i, in_use in enumerate(occupied, 1):
                    module = self.shop_module_nodes[key, i]
                    module.show() if i <= level else module.hide()
                    signal, piece = self.workshop_status_lamps[key, i]
                    if in_use:
                        piece.show()
                        signal.setColorScale(0.98, 0.55, 0.19, 1)
                    else:
                        piece.hide()
                        signal.setColorScale(0.34, 0.81, 0.55, 1)
        self.paint_ventilation.show() if g.air_filter_installed else self.paint_ventilation.hide()
        if g.air_filter:
            self.fan_rotor.setH((t * 195) % 360)
        pollution = max(0.0, min(1.0, g.air_pollution / 100))
        calendar = getattr(g, 'seasonal_weather', None)
        season = calendar()['key'] if calendar is not None else 'spring'
        self._update_land_season(season)
        climate = g.climate_on()
        foggy = climate.fog_at(self.harbor_hour())
        lighting = climate.sky
        if g.weather == 'storm':
            lighting = 'storm'
        elif climate.snow_kind:
            lighting = climate.snow_kind
        if foggy:
            lighting = 'fog'
        sun = self.shift_scene.sun
        atmospheric_scene = lighting, climate.hot, round(pollution, 3), sun, season
        if self.previous_air_state != atmospheric_scene:
            self.previous_air_state = atmospheric_scene
            sky_color, sunlight, ambient_tint, near_clip, far_clip = self.HARBOR_LIGHTING[lighting]
            sun_pitch, sun_tint = self.SUN_SEASON[season]
            if climate.hot and not foggy:
                sunlight = tuple(c * scale for c, scale in zip(sunlight, (1.07, 1.02, 0.94)))
            haze = (0.46, 0.44, 0.37)
            # A natural marine fog stays neutral even when there is urban haze.
            haze_weight = pollution * (0.44 if foggy else 1.0)
            horizon = tuple(c + (n - c) * haze_weight for c, n in zip(sky_color, haze))
            rgb = sun.tint(horizon, (0.12, 0.16, 0.265), (0.88, 0.41, 0.13))
            self.app.setBackgroundColor(*rgb, 1.0)
            self.fog_effect.setColor(*rgb)
            near = near_clip + (20.0 - near_clip) * haze_weight
            far = far_clip + (118.0 - far_clip) * haze_weight
            self.fog_effect.setLinearRange(near, far)
            if self.shader_water_enabled:
                self.water_reading.setShaderInput('atmosphere_color', *rgb)
                self.water_reading.setShaderInput('atmosphere_range', near, far)
            sky = sun.tint(ambient_tint, (0.42, 0.49, 0.63), (0.41, 0.17, 0.025))
            self.ambient_scene_light.setColor((*sky, 1.0))
            direct = tuple(c * tone * (1.0 - 0.47 * haze_weight) for c, tone in zip(sunlight, sun_tint))
            self._weather_sun = sun.tint(direct, (0.070, 0.105, 0.17), (0.96, 0.46, 0.085))
            self.sun_angle.setHpr(sun.heading, -10.0 + (sun_pitch + 10.0) * sun.elevation, 0.0)
            self.sunlight.setColor((*self._weather_sun, 1.0))
            self._storm_glow = -1.0
            self.air_monitor_light.setColorScale(
                *(
                    (0.35, 0.82, 0.59, 1)
                    if pollution < 0.35
                    else ((1.0, 0.69, 0.24, 1) if pollution < 0.65 else (0.94, 0.31, 0.18, 1))
                )
            )
        phase = t % _STORM_CUE_PERIOD - _STORM_LIGHT_TIME
        # Distant sky illumination fades once per storm cycle; there is no screen overlay.
        wet_storm = g.weather == 'storm' and climate.sky in ('light_rain', 'heavy_rain')
        glow = 0.20 * math.sin(math.pi * phase / 0.42) ** 2 if wet_storm and 0.0 < phase < 0.42 else 0.0
        # A passing cloud softens direct sun on the quay without dimming the entire interface.
        shade = round(0.055 * (1.0 + math.sin(t * 0.17 + g.day)), 2) if lighting == 'partly_cloudy' else 0.0
        if (glow, shade) != self._storm_glow:
            self._storm_glow = glow, shade
            self.sunlight.setColor(
                tuple(c * (1.0 - shade) + glow * mult for c, mult in zip(self._weather_sun, (0.8, 0.93, 1.0))) + (1.0,)
            )
            if self.shader_water_enabled:
                self.water_reading.setShaderInput('storm_light', glow)
        wind = g.weather in ('strong_winds', 'storm')
        self.windsock.setH(
            19.0 + (21.0 if wind else 11.0) * math.sin(t * (2.35 if wind else 0.48)) + (28.0 if wind else 0.0)
        )
        self.windsock.setP((8.0 if wind else 4.0) * math.sin(t * (3.7 if wind else 1.6)))
