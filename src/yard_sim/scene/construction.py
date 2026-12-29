"""Construction rendering for the 3D harbor."""

import math

from panda3d.core import (
    BitMask32,
    CollisionHandlerQueue,
    CollisionNode,
    CollisionSegment,
    CollisionTraverser,
)

from yard_sim.catalogs.facilities import FACILITY_CONSTRUCTION_PHASES
from yard_sim.scene import fire_garage
from yard_sim.scene.geometry import _HarborMesh


def _yard_ray_box(start, direction, bounds):
    near, far = 0.0, 1.0
    for i, (lo, hi) in enumerate(bounds):
        if abs(direction[i]) < 1e-6:
            if not lo <= start[i] <= hi:
                return None
            continue
        t0, t1 = sorted(((lo - start[i]) / direction[i], (hi - start[i]) / direction[i]))
        near, far = max(near, t0), min(far, t1)
        if near > far:
            return None
    return near


class _FacilityConstructionScene:
    """Render the current work on the new footprint, beside any level still operating."""

    SUPPORT_PLOTS = {
        ('research', 1): (0.0, 0.0, 0.04, 5.72, 5.22, 3.12, 'building'),
        ('research', 2): (3.88, 0.31, 0.15, 2.02, 4.26, 2.51, 'building'),
        ('research', 3): (-0.32, 0.11, 3.19, 4.54, 4.17, 2.04, 'building'),
        ('canteen', 1): (-0.67, -0.18, 0.04, 4.29, 4.65, 2.69, 'building'),
        ('canteen', 2): (2.56, 0.38, 0.15, 1.83, 2.70, 2.29, 'building'),
        ('clinic', 1): (-0.66, 0.24, 0.13, 4.62, 4.06, 2.84, 'building'),
        ('clinic', 2): (2.61, 0.60, 0.14, 1.74, 4.55, 2.96, 'building'),
        ('cafe', 1): (0.0, 0.74, 0.06, 4.73, 3.65, 2.55, 'building'),
        ('social_housing', 1): (-3.30, 0.29, 0.04, 4.91, 4.75, 3.72, 'building'),
        ('social_housing', 2): (3.28, 0.36, 0.15, 4.86, 4.73, 3.68, 'building'),
        ('social_housing', 3): (3.28, 0.36, 3.56, 4.82, 4.68, 1.79, 'building'),
        ('parking', 1): (0.05, -1.65, 0.028, 10.50, 5.20, 0.91, 'yard'),
        ('parking', 2): (0.05, 2.18, 0.114, 10.42, 3.75, 1.78, 'yard'),
    }
    CORE_PLOTS = {
        ('workshop', 1): (-7.1, 15.0, 1.71, 4.60, 6.85, 4.95, 'cnc_annex'),
        ('workshop', 2): (-17.0, 16.0, 8.08, 7.72, 2.43, 3.80, 'equipment'),
        # Keep the central and east loading doors open while the west
        # receiving bay is the working section of the loading canopy.
        ('inventory', 1): (-0.68, 12.32, 1.73, 4.04, 3.37, 3.97, 'canopy'),
        ('inventory', 2): (0.1, 20.0, 8.49, 5.71, 6.82, 3.01, 'building'),
        ('administration', 1): (19.25, 15.70, 1.72, 5.8, 4.30, 3.37, 'building'),
        ('administration', 2): (19.25, 15.70, 4.98, 4.25, 3.97, 4.55, 'building'),
    }
    PITCHED_WORK_ROOFS = {'workshop': (15.0, 5.0, 5.0), 'inventory': (19.1, 4.75, 5.4)}
    FRAME_FINISHES = {
        'research': ('C7BCAB', '868A87', '7CAABB'),
        'canteen': ('D5C6A1', '9E624D', '709B9B'),
        'clinic': ('E8E5D8', '858B83', '81A8A7'),
        'cafe': ('DAAC73', 'A76D57', '789E96'),
        'fire_station': ('D4C7AF', '955346', '789CA2'),
        'social_housing': ('C9C6B9', '81786D', '799D9E'),
        'workshop': ('985C47', 'C6C5BC', '6E929E'),
        'inventory': ('BBAD92', '737575', '638A96'),
        'administration': ('D9CBAE', 'AC6349', '5D8997'),
        'guardhouse': ('D4CEBD', '615E57', '769399'),
        'painting': ('AA9876', 'ABA69A', '8AA9AB'),
        'fabrication': ('777977', 'A4A5A0', '8AA9AB'),
        'carpentry': ('9B7653', '827C70', '9BB0A3'),
    }
    GREEN_SHAPES = {
        'treatment': (9.15, 3.95, 2.45, 'tanks'),
        'wind': (4.61, 4.61, 17.40, 'turbine'),
        'waste': (7.68, 5.97, 5.45, 'waste_plant'),
    }
    WASTE_PLOTS = {
        ('station', 2): (-3.29, 0.46, 0.116, 1.62, 2.38, 1.57, 'equipment'),
        ('station', 3): (3.72, 1.08, 0.12, 1.91, 1.96, 2.31, 'equipment'),
        ('recycling', 1): (-3.12, -4.62, 0.03, 2.53, 1.83, 1.36, 'equipment'),
        ('recycling', 2): (-4.18, -4.36, 0.16, 0.76, 0.85, 1.36, 'equipment'),
    }
    CIVIL_KINDS = {'dry_dock', 'breakwater'}
    PICK_MASK = BitMask32.bit(29)

    def __init__(self, harbor):
        self.harbor = harbor
        self.root = harbor.scene_root_node.attachNewNode('Staged facility construction')
        self.active = {}
        self.geometry_keys = {}
        self.pick_segment = CollisionSegment()
        pointer = CollisionNode('Construction pointer')
        pointer.setFromCollideMask(self.PICK_MASK)
        pointer.setIntoCollideMask(BitMask32.allOff())
        pointer.addSolid(self.pick_segment)
        self.pick_queue = CollisionHandlerQueue()
        self.pick_traverser = CollisionTraverser()
        self.pick_traverser.addCollider(harbor.scene_root_node.attachNewNode(pointer), self.pick_queue)

    def surface_hit(self, start, direction, render):
        if not self.active:
            return None
        harbor_root = self.harbor.scene_root_node
        self.pick_segment.setPointA(harbor_root.getRelativePoint(render, start))
        self.pick_segment.setPointB(harbor_root.getRelativePoint(render, start + direction))
        self.pick_traverser.traverse(self.root)
        distance_scale = direction.lengthSquared()
        nearest = None
        # Restrict the cast to temporary meshes. A large plot box would also
        # consume clicks through an empty scaffold onto the operating building.
        for entry in self.pick_queue.getEntries():
            distance = (entry.getSurfacePoint(render) - start).dot(direction) / distance_scale
            if 0.0 <= distance <= 1.0 and (nearest is None or distance < nearest[0]):
                identity = entry.getIntoNodePath().getNetPythonTag('construction_site')
                nearest = distance, 'facility_construction', identity
        self.pick_queue.clearEntries()
        return nearest

    @staticmethod
    def _offset_plot(origin, plot):
        return tuple(a + b for a, b in zip(origin, plot[:3])) + plot[3:]

    def _plot(self, game, row):
        harbor = self.harbor
        kind, key, level = row['kind'], row['key'], row['level']
        if kind == 'support':
            x, y = harbor.SUPPORT_BUILDING_SITES[key]
            if key == 'fire_station':
                # Stage only the new bay, keeping the operating doors and rear staff link clear.
                bay = level - 1
                back = fire_garage.BACK_Y - (0.94 if bay else 0.0)
                front = fire_garage.PORTAL_Y
                return (
                    x + fire_garage.BAY_X[bay],
                    y + (front + back) / 2,
                    harbor.SHORE_GROUND_HEIGHT + 0.025,
                    fire_garage.BAY_WIDTH[bay],
                    back - front,
                    fire_garage.ROOF_Z,
                    'building',
                )
            local = self.SUPPORT_PLOTS[key, level]
            return self._offset_plot((x, y, harbor.SHORE_GROUND_HEIGHT), local)
        if kind == 'building':
            return self.CORE_PLOTS[key, level]
        if kind == 'shop':
            x, y = harbor.WORKSHOP_SITES[key]
            if key == 'painting':
                style = harbor.PAINT_BAY_STYLES[level - 1]
                height = max(style['front_roof'], style['rear_roof'])
                return x + 4.35 * (level - 1), y, 1.70, 4.33, 5.34, height, 'building'
            style = harbor.TRADE_BAY_STYLES[key]
            depth = 5.34 * (harbor.CARPENTRY_DEPTH_SCALE if key == 'carpentry' else 1.0)
            return x + 4.35 * (level - 1), y, 1.70, 4.33, depth, style['peak'], 'building'
        if kind == 'green':
            x, y, ground = harbor.GREEN_FACILITY_SITES[key]
            base = ground if row['phase'] == 'prepare' else ground + 0.115
            return (x, y, base, *self.GREEN_SHAPES[key])
        if kind == 'security':
            if key == 'fence':
                return 22.52, harbor.SECURITY_GATE_Y, harbor.SHORE_GROUND_HEIGHT, 16.0, 0.60, 2.38, 'fence'
            z = harbor.SHORE_GROUND_HEIGHT + (3.19 if game.guard_count else 0.02)
            return harbor.ENTRANCE_ROAD_X + 3.96, 36.0, z, 3.05, 2.26, (1.38 if game.guard_count else 3.1), 'building'
        if kind == 'charging':
            x, y = harbor.SUPPORT_BUILDING_SITES['parking']
            return x + 2.16, y - 4.02, harbor.SHORE_GROUND_HEIGHT + 0.125, 3.42, 0.72, 0.99, 'equipment'
        if kind == 'waste_station':
            return self._offset_plot(
                (*harbor.WASTE_STATION_SITE, harbor.SHORE_GROUND_HEIGHT), self.WASTE_PLOTS[key, level]
            )
        if kind == 'berth':
            depth = -harbor.PONTOON_END_DEPTHS[game.yard_capacity_levels['dock']]
            return harbor.pontoon_x(key), 1.0 - depth / 2, -0.12, 1.14, depth - 0.72, 1.31, 'pier'
        if kind == 'capacity':
            if key == 'dock':
                end = harbor.PONTOON_END_DEPTHS[level]
                old = harbor.PONTOON_END_DEPTHS[level - 1]
                return (
                    harbor.BERTH_POSITIONS_X[0] - harbor.PONTOON_LATERAL_OFFSETS[level],
                    (end + old) / 2,
                    -0.12,
                    1.14,
                    old - end - 0.25,
                    1.31,
                    'pier',
                )
            if key == 'slipway':
                fore = harbor.PLATFORM_FRONT_EDGES[level]
                old = harbor.PLATFORM_FRONT_EDGES[level - 1]
                return -48.0, (fore + old) / 2, 1.55, 2.64, old - fore - 0.19, 1.26, 'yard'
            if key == 'launch_crane':
                # Stage replacement wheel and drive parts in the apron behind the cradle.
                return -41.25, 22.08, 1.72, 3.80, 1.60, 1.62, 'equipment'
        return None

    def sync(self, game):
        active = {}
        source = getattr(game, 'facility_construction_sites', None)
        for row in source() if source else ():
            if row['kind'] in self.CIVIL_KINDS:
                continue
            identity = row['kind'], row['key']
            plot = self._plot(game, row)
            if plot is None:
                continue
            # The colored node survives between frames. A new physical stage
            # replaces it only on a new workday or after a change of footprint.
            drydock_extension = plot[-1] == 'fence' and game.dry_dock_ready
            stamp = row['level'], row['phase'], round(row['progress'], 3), plot, drydock_extension
            previous = self.active.get(identity)
            if stamp == self.geometry_keys.get(identity):
                view = previous
                view.update(row)
            else:
                if previous is not None:
                    previous['node'].removeNode()
                view = self._build_site(game, row, plot)
                self.geometry_keys[identity] = stamp
            active[identity] = view
        for identity in self.active.keys() - active.keys():
            self.active[identity]['node'].removeNode()
            del self.geometry_keys[identity]
        self.active = active

    def _build_site(self, game, row, plot):
        x, y, z, width, depth, height, style = plot
        phase = row['phase']
        phase_progress = row['progress'] * len(FACILITY_CONSTRUCTION_PHASES) - FACILITY_CONSTRUCTION_PHASES.index(phase)
        root = self.root.attachNewNode(f'{row["name"]} · {phase}')
        root.setPos(x, y, z)
        mesh = _HarborMesh()
        if style == 'fence':
            root.setPos(0.0, 0.0, 0.0)
            self._fence(mesh, game, phase, row['progress'])
        elif style == 'pier':
            self._pier(mesh, width, depth, phase)
        else:
            if style == 'turbine':
                self._turbine(mesh, width, phase)
            elif style == 'tanks' and phase != 'prepare':
                self._tanks(mesh, phase)
            elif style == 'waste_plant' and phase in ('structure', 'finish'):
                self._waste_plant(mesh)
            elif phase == 'prepare':
                self._prepare(mesh, width, depth, raised=z > 2.0)
            elif phase == 'foundation':
                self._foundation(mesh, width, depth, phase_progress)
            elif style == 'cnc_annex':
                self._cnc_annex_frame(mesh, phase, phase_progress)
            elif (row['kind'], row['key']) == ('shop', 'painting'):
                self._painting_frame(mesh, row['level'], phase, phase_progress)
            elif row['kind'] == 'shop':
                frame = _HarborMesh()
                self._trade_workshop_frame(frame, row['key'], phase, phase_progress)
                structure = frame.attach_mesh(root, 'Open workshop frame')
                if row['key'] == 'carpentry':
                    structure.setSy(self.harbor.CARPENTRY_DEPTH_SCALE)
            elif style == 'equipment':
                self._equipment(mesh, width, depth, height, phase)
            elif style == 'yard':
                self._yard(mesh, width, depth, height, phase)
            else:
                key = row['key']
                colors = (
                    ('DBC7A5', 'A15F54', '799D9E')
                    if key == 'social_housing' and row['level'] == 1
                    else self.FRAME_FINISHES.get(key, ('9FAEB0', 'D1C5A3', '709AA4'))
                )
                self._frame(
                    mesh,
                    width,
                    depth,
                    height,
                    phase,
                    phase_progress,
                    colors,
                    open_sides=style == 'canopy',
                    gabled=key == 'social_housing',
                )
            self._edge_barriers(mesh, width, depth)
        mesh.attach_mesh(root, phase.title())
        if row['kind'] == 'building' and row['level'] == 2 and row['key'] in self.PITCHED_WORK_ROOFS:
            self._supported_roof_platform(root, row['key'], y, z, width, depth)
        elif (row['kind'], row['key'], row['level']) == ('building', 'administration', 2):
            # Seat the temporary deck on the existing office roof and under the scaffold feet.
            deck = _HarborMesh()
            deck.add_box(0.0, 0.0, -0.042, width, depth, 0.071, '88958D')
            deck.attach_mesh(root, 'Office roof work deck')
        root.setPythonTag('construction_site', (row['kind'], row['key']))
        root.setCollideMask(self.PICK_MASK)
        stage_height = self._stage_height(style, height, phase)
        target = (x, y, z + stage_height * 0.42)
        bounds = ((x - width / 2, x + width / 2), (y - depth / 2, y + depth / 2), (z - 0.16, z + stage_height))
        if style != 'fence':
            a, b = root.getTightBounds(self.harbor.scene_root_node)
            bounds = tuple((min(lo, a[i]), max(hi, b[i])) for i, (lo, hi) in enumerate(bounds))
        if style in ('fence', 'pier', 'turbine', 'yard') or z > 2.0:
            crew = ()
        elif (
            (row['kind'] in ('support', 'shop') or (row['kind'], row['key']) == ('building', 'workshop'))
            and width >= 2.60
            and depth >= 2.1
        ):
            # Both marked spots sit inside the new work apron, in front of the
            # steel and away from a neighboring module's doors.
            crew = ((x - width * 0.18, y - depth * 0.435), (x + width * 0.18, y - depth * 0.435))
        else:
            crew = ()
        return {**row, 'node': root, 'bounds': bounds, 'target': target, 'crew': crew}

    @staticmethod
    def _stage_height(style, height, phase):
        if phase == 'prepare':
            return 0.88
        if phase == 'foundation':
            return 0.78
        if style == 'turbine' and phase == 'structure':
            return 10.2
        if style == 'turbine':
            return 21.75
        return max(1.15, height)

    def _supported_roof_platform(self, root, key, y, z, width, depth):
        mesh = _HarborMesh()
        ridge_y, half_depth, wall_height = self.PITCHED_WORK_ROOFS[key]
        ridge = 1.67 + wall_height + 1.36
        for side in (-1, 1):
            x = side * width * 0.405
            for offset in (-0.395, 0.395):
                foot_y = depth * offset
                roof = ridge - 1.31 * abs(y + foot_y - ridge_y) / (half_depth + 0.30)
                foot = min(-0.09, roof - z - 0.025)
                mesh.add_box(x, foot_y, foot, 0.31, 0.26, 0.078, '657977')
                mesh.add_box(x, foot_y, foot + 0.04, 0.128, 0.128, -0.04 - foot, '768783')
                mesh.add_tube((x, foot_y, foot + 0.05), (x, foot_y - depth * offset * 0.47, -0.045), 0.028, 'A09473', 6)
        mesh.add_box(0.0, 0.0, -0.075, width * 0.985, depth * 0.975, 0.113, '869892')
        for side in (-1, 1):
            mesh.add_box(0.0, side * depth * 0.445, -0.045, width * 0.96, 0.102, 0.068, '5D605C')
        mesh.attach_mesh(root, 'Supported roof platform')

    def _cnc_annex_frame(self, mesh, phase, progress):
        first_edge, panel_depth, eave, peak = self.harbor.CNC_ANNEX_ROOF
        finishing = phase == 'finish'
        mesh.add_box(0.0, 0.0, 0.005, 4.59, 6.83, 0.192, 'AAB8AD')
        for x in (-2.23, 2.23):
            for y in (-3.38, -1.15, 1.15, 3.38):
                mesh.add_box(x, y, 0.19, 0.14, 0.14, eave - 0.18, '696961')
            mesh.add_box(x, 0.0, eave - 0.15, 0.16, 6.85, 0.15, '797971')
        for side in (-1, 1):
            x = 1.78 * side
            mesh.add_box(x, -3.44, 0.19, 0.15, 0.17, 2.62, '62625A')
        mesh.add_box(0.0, -3.44, 2.78, 3.71, 0.17, 0.35, '484845')
        width = 1.57 + progress * 0.74 if finishing else 0.77 + progress * 0.74
        for i in range(3):
            low_y = first_edge + i * panel_depth
            high_y = low_y + panel_depth
            for x in (-2.30, 0.0, 2.30):
                mesh.add_tube((x, low_y, eave), (x, high_y, peak), 0.065, '93948B', 7)
                mesh.add_tube((x, high_y, eave), (x, high_y, peak), 0.057, '757771', 7)
            mesh.add_box(0.0, high_y - 0.03, peak - 0.10, 4.64, 0.12, 0.10, '9B9B93')
            mesh.face(
                [
                    (-2.34, low_y, eave),
                    (-2.34 + width, low_y, eave),
                    (-2.34 + width, high_y, peak),
                    (-2.34, high_y, peak),
                ],
                'C6C5BC',
            )
            if finishing:
                mesh.add_box(0.0, high_y - 0.03, eave, 4.52, 0.075, peak - eave - 0.14, '799093')
        mesh.add_box(2.22, 0.38, 0.20, 0.12, 5.74, 3.34 if finishing else 1.58, '985C47')
        mesh.add_box(0.0, 3.38, 0.20, 4.39, 0.10, 3.34 if finishing else 1.58, '815140')

    @staticmethod
    def _edge_barriers(mesh, width, depth):
        outer = width / 2 - 0.115
        near = -depth * 0.474
        for x in (-outer, outer):
            mesh.add_box(x, near, 0.028, min(0.18, width * 0.16), min(0.18, depth * 0.22), 0.084, '5C6660')
            mesh.add_tube((x, near, 0.10), (x, near, 0.66), 0.031, 'DCA656', 5)
            end = x * 0.57
            mesh.add_tube((x, near, 0.47), (end, near, 0.47), 0.023, 'DA9D4F', 5)
            mesh.add_tube((end, near, 0.11), (end, near, 0.58), 0.022, 'DCA656', 5)

    @staticmethod
    def _prepare(mesh, width, depth, *, raised=False):
        soil = ('98A8A6', 'A9B5AD', '9CA9A4') if raised else ('A29577', 'AB9D82', '9B8E73')
        for i, tint in enumerate(soil):
            x = (i - 1) * width * 0.28
            mesh.add_box(x, 0.075 * depth, 0.025, width * 0.278, depth * 0.71, 0.041, tint)
        for side in (-1, 1):
            for y in (-depth * 0.34, depth * 0.39):
                x = side * width * 0.36
                mesh.add_tube((x, y, 0.05), (x, y, 0.36), 0.024, '776952', 5)
                mesh.add_tube((x, y, 0.30), (x, y, 0.38), 0.027, 'E8B754', 5)
            mesh.add_tube(
                (side * width * 0.36, -depth * 0.34, 0.16),
                (side * width * 0.36, depth * 0.39, 0.16),
                0.013,
                'F2CB80',
                5,
            )
        for i in range(4):
            mesh.add_box(width * 0.18, depth * (0.12 + 0.065 * i), 0.105, width * 0.33, depth * 0.038, 0.071, 'D7BC83')
        # A survey tripod and laser occupy a corner instead of the access aisle.
        x, y = -width * 0.22, depth * 0.18
        for side, dy in ((-1, -1), (1, -1), (0, 1)):
            mesh.add_tube((x + side * 0.11, y + dy * 0.11, 0.067), (x, y, 0.53), 0.020, 'AC7448', 5)
        mesh.add_box(x, y, 0.51, 0.16, 0.13, 0.155, 'E2B759')

    @staticmethod
    def _foundation(mesh, width, depth, progress):
        mesh.add_box(0.0, 0.055 * depth, 0.007, width * 0.84, depth * 0.73, 0.175, '92968A')
        poured = 0.25 + progress * 0.58
        middle = width * (-0.40 + poured * 0.40)
        mesh.add_box(middle, 0.055 * depth, 0.184, width * 0.80 * poured, depth * 0.64, 0.069, 'BBC5B8')
        left, right = middle + width * 0.40 * poured, width * 0.39
        for side in (-1, 1):
            x = side * width * 0.414
            y = side * depth * 0.356 + 0.055 * depth
            mesh.add_box(x, 0.055 * depth, 0.157, 0.065, depth * 0.73, 0.174, 'AC8861')
            mesh.add_box(0, y, 0.158, width * 0.82, 0.064, 0.173, 'A98257')
        for i in range(5):
            y = depth * (-0.24 + i * 0.152)
            mesh.add_tube((left, y, 0.244), (right, y, 0.244), 0.020, '765D50', 5)
        for i in range(4):
            x = left + (right - left) * i / 3
            mesh.add_tube((x, -depth * 0.255, 0.244), (x, depth * 0.371, 0.244), 0.020, '856650', 5)
            for y in (-depth * 0.231, depth * 0.331):
                mesh.add_tube((x, y, 0.22), (x, y, 0.59), 0.024, '795D4D', 5)

    @staticmethod
    def _frame(mesh, width, depth, height, phase, progress, colors, *, open_sides=False, gabled=False):
        finish = phase == 'finish'
        walls, roofing, windows = colors
        x_end, y_end = width * 0.427, depth * 0.369
        rise = min(0.66, height * 0.24) if gabled else 0.0
        top = height - rise - 0.12
        mesh.add_box(0.0, 0.0, 0.011, width * 0.93, depth * 0.82, 0.206, 'AEB6A9')
        for x in (-x_end, x_end):
            for y in (-y_end, y_end):
                mesh.add_box(x, y, 0.217, 0.139, 0.147, top - 0.207, '646660')
            mesh.add_box(x, 0.0, top - 0.05, 0.165, y_end * 2 + 0.16, 0.121, '797A73')
            mesh.add_tube((x, -y_end, 0.26), (x, y_end, top - 0.14), 0.029, '869694', 6)
        for x in (-x_end, 0.0, x_end):
            mesh.add_box(x, 0.0, top - 0.025, 0.117, y_end * 2 + 0.10, 0.10, '888981')
            if gabled:
                for y in (-y_end, y_end):
                    mesh.add_tube((x, y, top + 0.06), (x, 0.0, top + rise + 0.06), 0.041, '969891', 6)
        for y in (-y_end, 0.0, y_end):
            mesh.add_box(0.0, y, top - 0.045, x_end * 2 + 0.17, 0.14, 0.132, '888981')
        left = -x_end - 0.10
        coverage = (0.29 + progress * 0.31) if not finish else (0.77 + progress * 0.23)
        right = left + (x_end + 0.10 - left) * coverage
        span = right - left
        if gabled:
            for side in (-1, 1):
                y = side * (y_end + 0.06)
                points = [
                    (left, y, top + 0.067),
                    (right, y, top + 0.067),
                    (right, 0.0, top + rise + 0.067),
                    (left, 0.0, top + rise + 0.067),
                ]
                mesh.face(points if side < 0 else points[::-1], roofing)
            mesh.add_tube((left, 0.0, top + rise + 0.075), (right, 0.0, top + rise + 0.075), 0.035, roofing, 7)
        else:
            mesh.add_box((left + right) * 0.5, 0.0, top + 0.066, span, y_end * 2 + 0.12, 0.083, roofing)
        panel_height = (top - 0.22) * (0.78 + progress * 0.18 if finish else 0.28 + progress * 0.30)
        if open_sides:
            for x in (-width * 0.19, width * 0.18):
                mesh.add_box(x, depth * 0.14, 0.251, width * 0.23, depth * 0.24, 0.21, 'AD946E')
                mesh.add_box(x, depth * 0.14, 0.461, width * 0.21, depth * 0.23, 0.035, 'C8B587')
        else:
            mesh.add_box(x_end, 0.04 * depth, 0.219, 0.10, depth * 0.66, panel_height, walls)
            mesh.add_box(0.0, y_end, 0.219, width * 0.84, 0.125, panel_height, walls)
        if finish and not open_sides:
            mesh.add_box(width * 0.155, -y_end, 0.219, width * 0.52, 0.105, panel_height, walls)
            for x in (width * 0.04, width * 0.28):
                mesh.add_box(
                    x, -y_end - 0.061, 0.241 + panel_height * 0.42, width * 0.16, 0.036, panel_height * 0.31, windows
                )
        # The front scaffold rests on the slab edge below the work platform.
        sy = -depth * 0.398
        for side in (-1, 1):
            x = side * x_end
            mesh.add_tube((x, sy, 0.18), (x, sy, top + 0.12), 0.026, 'DFAD59', 5)
        mesh.add_tube((-x_end, sy, 0.24), (x_end, sy, top * 0.53), 0.023, 'CD994E', 5)
        mesh.add_tube((-x_end, sy, top * 0.53), (x_end, sy, 0.24), 0.023, 'CD994E', 5)
        mesh.add_box(0, sy, top * 0.51, width * 0.78, 0.19, 0.062, 'B1936B')

    def _painting_frame(self, mesh, level, phase, progress):
        style = self.harbor.PAINT_BAY_STYLES[level - 1]
        front, rear = style['front_roof'], style['rear_roof']
        finishing = phase == 'finish'
        self._open_workshop_shell(mesh, style, front, rear, finishing, progress)
        left, right = self._workshop_roof_span(finishing, progress)
        mesh.face(((left, -2.61, front), (right, -2.61, front), (right, 2.63, rear), (left, 2.63, rear)), style['roof'])
        if level == 3:
            self._painting_clerestory(mesh, style, right, finishing)
        self._workshop_side_scaffold(mesh)

    @staticmethod
    def _open_workshop_shell(mesh, style, front, rear, finishing, progress):
        mesh.add_box(0.0, 0.0, 0.011, 4.33, 5.34, 0.13, 'B9B4A7')
        mesh.add_box(0.0, 0.02, 0.141, 4.09, 4.85, 0.079, '848079')
        for x in (-2.06, 2.06):
            mesh.add_box(x, -2.45, 0.17, 0.22, 0.25, front - 0.29, 'E1D9BC')
            mesh.add_box(x, -2.49, 0.17, 0.25, 0.28, 0.78, 'DEAC5D')
            mesh.add_box(x, 2.43, 0.18, 0.16, 0.20, rear - 0.31, '797A73')
            mesh.add_tube((x, -2.58, front - 0.14), (x, 2.61, rear - 0.14), 0.072, '797A73', 6)
            span = 4.80 if finishing else 2.26 + progress
            mesh.add_box(
                x,
                2.51 - span * 0.50,
                0.18,
                0.15,
                span,
                min(front, rear) - (0.32 if finishing else 1.36),
                style['walls'],
            )
        mesh.add_box(0.0, 2.43, 0.18, 4.24, 0.19, rear - (0.32 if finishing else 1.38), style['walls'])
        # Install the header where the commissioned bay leaves its access open.
        mesh.add_box(0.0, -2.51, front - 0.58, 4.23, 0.19, 0.50 if finishing else 0.18, style['fascia'])
        for y, top in ((-2.39, front), (0.02, (front + rear) * 0.5), (2.40, rear)):
            mesh.add_box(0.0, y, top - 0.21, 4.22, 0.13, 0.13, '888981')

    @staticmethod
    def _workshop_roof_span(finishing, progress):
        left = -2.175
        coverage = 0.77 + progress * 0.23 if finishing else 0.27 + progress * 0.38
        right = left + 4.35 * coverage
        return left, right

    @staticmethod
    def _workshop_side_scaffold(mesh):
        # A narrow standing platform has both feet on the new slab. Keep the
        # middle of the paint bay open instead of putting a wall in the access.
        for x in (1.11, 1.97):
            mesh.add_box(x, -2.36, 0.141, 0.18, 0.20, 0.055, '5C6660')
            mesh.add_tube((x, -2.36, 0.19), (x, -2.36, 2.29), 0.031, 'DFAD59', 6)
        mesh.add_tube((1.11, -2.36, 0.22), (1.97, -2.36, 1.38), 0.024, 'CD994E', 6)
        mesh.add_tube((1.11, -2.36, 1.35), (1.97, -2.36, 1.35), 0.034, 'BA915A', 6)
        mesh.add_tube((1.11, -2.36, 2.17), (1.97, -2.36, 2.17), 0.026, 'DFAD59', 6)
        mesh.add_box(1.54, -2.36, 1.35, 0.89, 0.25, 0.092, 'B1936B')

    @staticmethod
    def _painting_clerestory(mesh, style, covered_edge, finishing):
        center_y, deck, top = 0.23, style['rear_roof'], 4.34
        edges = (center_y - 1.885, center_y + 1.885)
        for wall in edges:
            mesh.add_box(0.0, wall, deck - 0.15, 2.51, 0.14, 0.14, '797A73')
            for x in (-1.22, 0.0, 1.22):
                mesh.add_box(x, wall, deck - 0.01, 0.085, 0.082, 0.72, style['fascia'])
            mesh.add_box(0.0, wall, top - 0.19, 2.51, 0.085, 0.10, style['fascia'])
        glass_span = min(2.51, covered_edge + 1.255)
        if finishing:
            for wall in edges:
                mesh.add_box(-1.255 + glass_span * 0.50, wall, deck + 0.11, glass_span, 0.045, 0.48, '89B8BE')
            for x in (-1.255, 1.255):
                mesh.add_box(x, center_y, deck + 0.11, 0.045, 3.77, 0.48, '89B8BE')
            mesh.add_box(
                -1.38 + (glass_span + 0.25) * 0.50, center_y, top - 0.19, glass_span + 0.25, 3.98, 0.19, 'C7C4B8'
            )

    def _trade_workshop_frame(self, mesh, key, phase, progress):
        style = self.harbor.TRADE_BAY_STYLES[key]
        finishing = phase == 'finish'
        eave, peak = style['eave'], style['peak']
        self._open_workshop_shell(mesh, style, eave, eave, finishing, progress)
        left, right = self._workshop_roof_span(finishing, progress)
        if key == 'carpentry':
            for x in (-2.06, 0.0, 2.06):
                for y in (-2.61, 2.63):
                    mesh.add_tube((x, y, eave - 0.15), (x, 0.0, peak - 0.15), 0.064, '8D6C53', 6)
            mesh.add_tube((-2.06, 0.0, peak - 0.15), (2.06, 0.0, peak - 0.15), 0.077, '8D6C53', 6)
            mesh.face(((left, -2.61, eave), (right, -2.61, eave), (right, 0.0, peak), (left, 0.0, peak)), style['roof'])
            mesh.face(((left, 0.0, peak), (right, 0.0, peak), (right, 2.63, eave), (left, 2.63, eave)), style['roof'])
        else:
            mesh.face(
                ((left, -2.61, eave), (right, -2.61, eave), (right, 2.63, eave), (left, 2.63, eave)), style['roof']
            )
            self._fabrication_roof_monitor(mesh, style, right, finishing)
        self._workshop_side_scaffold(mesh)

    @staticmethod
    def _fabrication_roof_monitor(mesh, style, covered_edge, finishing):
        center_y, width, depth = 0.32, 2.46, 3.52
        eave, peak = style['eave'], style['peak']
        half = width * 0.50
        ends = (center_y - depth * 0.50, center_y + depth * 0.50)
        for y in ends:
            mesh.add_box(0.0, y, eave - 0.16, width, 0.13, 0.15, '797A73')
            mesh.add_box(0.0, y, peak - 0.15, width, 0.10, 0.10, style['fascia'])
            for x in (-half + 0.08, half - 0.08):
                mesh.add_box(x, y, eave - 0.02, 0.12, 0.11, peak - eave - 0.10, style['fascia'])
        for x in (-half + 0.08, half - 0.08):
            mesh.add_box(x, center_y, peak - 0.15, 0.10, depth, 0.10, style['fascia'])
        if finishing:
            span = min(width, covered_edge + half)
            for y in ends:
                mesh.add_box(-half + span * 0.50, y, eave + 0.17, span, 0.062, 0.23, '95B2B9')
            mesh.add_box(-half + span * 0.50, center_y, peak - 0.15, span, depth, 0.15, '93948D')

    @staticmethod
    def _equipment(mesh, width, depth, height, phase):
        finish = phase == 'finish'
        mesh.add_box(0, 0, 0.081, width * 0.79, depth * 0.74, 0.15, 'ADB6AB')
        for x in (-width * 0.28, width * 0.28):
            mesh.add_box(x, 0, 0.233, 0.12, depth * 0.4, 0.10, '647C7D')
            top = max(0.5, height * (0.81 if finish else 0.58))
            radius = min(width * 0.14, depth * 0.27, 0.33)
            mesh.add_tube((x, 0, 0.314), (x, 0, top), radius, 'A2A5A0' if finish else '82847D', 10)
            mesh.add_tube((x, 0, top), (x, 0, top + 0.075), radius * 0.94, 'C5CDBC', 10)
        z = max(0.39, height * 0.43)
        length = width * (0.26 if finish else 0.11)
        mesh.add_tube((-length, -depth * 0.18, z), (length, -depth * 0.18, z), 0.068, 'D6AB65', 7)
        if finish:
            mesh.add_box(0, 0, 0.27, min(0.46, width * 0.25), depth * 0.23, height * 0.48, '737971')
        else:
            mesh.add_tube((0, depth * 0.21, 0.32), (0, depth * 0.21, height * 0.92), 0.051, 'E0AD62', 6)

    @staticmethod
    def _yard(mesh, width, depth, height, phase):
        finish = phase == 'finish'
        mesh.add_box(0, 0, 0.073, width * 0.86, depth * 0.85, 0.163, '848E84')
        if finish:
            for x in (-width * 0.33, -width * 0.11, width * 0.11, width * 0.33):
                mesh.add_box(x, 0, 0.244, 0.042, depth * 0.68, 0.017, 'E5C87E')
        for side in (-1, 1):
            x = side * width * 0.33
            for y in (depth * 0.05, depth * 0.31):
                mesh.add_tube((x, y, 0.246), (x, y, height * 0.78), 0.047, '7B9390', 6)
            mesh.add_tube((x, depth * 0.03, height * 0.77), (x, depth * 0.33, height * 0.77), 0.049, '96A9A3', 6)
        mesh.add_box(0, depth * 0.21, height * 0.78, width * (0.68 if finish else 0.37), depth * 0.28, 0.086, 'AABAAB')

    @staticmethod
    def _turbine(mesh, width, phase):
        if phase == 'prepare':
            _FacilityConstructionScene._prepare(mesh, width, width)
            return
        mesh.add_tube((0, 0, 0.002), (0, 0, 0.29), 1.36, 'A0ABA4', 16, 1.24)
        for i in range(12):
            angle = i * math.tau / 12.0
            x, y = 0.81 * math.cos(angle), 0.81 * math.sin(angle)
            if phase == 'foundation':
                mesh.add_tube((x, y, 0.23), (x, y, 0.61), 0.025, '876B51', 6)
        if phase == 'foundation':
            mesh.add_tube((0, 0, 0.40), (0, 0, 0.52), 0.82, '937B64', 16, 0.70)
            for side in (-1, 1):
                mesh.add_box(side * 1.68, 0, 0.104, 0.26, 3.03, 0.133, 'B49A70')
            return
        finish = phase == 'finish'
        height = 16.79 if finish else 9.55
        mesh.add_tube((0, 0, 0.29), (0, 0, height), 0.40, 'E1E1CE', 14, 0.19 if finish else 0.28)
        for z in (4.88, 9.52, 14.72):
            if z < height:
                mesh.add_tube((0, 0, z), (0, 0, z + 0.12), 0.34 if z < 10.0 else 0.23, '879E99', 14)
        if finish:
            mesh.add_box(0, 0.10, height, 0.66, 1.15, 0.51, 'B3C1B8')
            mesh.add_tube((0, -0.45, height + 0.24), (0, -0.71, height + 0.24), 0.27, 'D5D4BE', 10)
            for a in (0.29, 2.38):
                b, c = math.cos(a), math.sin(a)
                blade = (
                    (0.0, -0.67, height + 0.20),
                    (0.44 * b + 0.18 * c, -0.68, height + 0.23 + 0.44 * c - 0.18 * b),
                    (4.7 * b, -0.68, height + 0.23 + 4.7 * c),
                    (0.44 * b - 0.18 * c, -0.69, height + 0.23 + 0.44 * c + 0.18 * b),
                )
                mesh.face(blade, 'DFE0CE')
                mesh.face(blade[::-1], 'D4D5C4')
            mesh.add_box(1.43, 0.78, 0.119, 0.78, 0.57, 0.64, '567C81')
        else:
            for side in (-1, 1):
                mesh.add_tube((side * 0.54, -0.12, 0.31), (side * 0.54, -0.12, 4.91), 0.034, 'DBB25F', 5)
                mesh.add_tube((side * 0.54, -0.12, 3.08), (0, 0.62, 4.36), 0.031, 'DAAB5B', 5)
            # Chock the horizontal tower section beside the installed footing.
            staging_x = -1.78
            for y in (-0.04, 1.52):
                mesh.add_box(staging_x, y, 0.0, 0.82, 0.28, 0.22, 'A88E65')
                for side in (-1, 1):
                    mesh.add_box(staging_x + side * 0.245, y, 0.22, 0.16, 0.23, 0.13, '74847C')
            mesh.add_tube((staging_x, -0.36, 0.53), (staging_x, 1.85, 0.53), 0.34, 'ADB9B1', 10)

    @staticmethod
    def _tanks(mesh, phase):
        finish = phase == 'finish'
        for x in (-2.5, 0.40):
            mesh.add_tube((x, 0, 0.002), (x, 0, 0.245), 1.33, 'A1ADA6', 16)
            if phase == 'foundation':
                for n in range(16):
                    a = n * math.tau / 16
                    xx, yy = x + 1.08 * math.cos(a), 1.08 * math.sin(a)
                    mesh.add_tube((xx, yy, 0.23), (xx, yy, 0.61), 0.025, '8C6953', 6)
                continue
            top = 1.47 if finish else 0.82
            mesh.add_tube((x, 0, 0.245), (x, 0, top), 1.27, 'B1C0BA' if finish else '93AAA5', 18)
            mesh.add_disc(x, 0, top + 0.002, 1.08, 1.08, '708E8D', 20)
            mesh.add_tube((x - 1.17, 0, top + 0.14), (x + 1.17, 0, top + 0.14), 0.055, 'BDBE9E', 7)
        if phase != 'foundation':
            for x in (-2.5, 0.40):
                mesh.add_tube((x, -1.26, 0.69), (x, -1.78, 0.69), 0.10, 'D5AA5F', 8)
                mesh.add_tube((x, -1.65, 0.04), (x, -1.65, 0.62), 0.047, '607677', 6)
            mesh.add_tube((-2.5, -1.78, 0.69), (0.40, -1.78, 0.69), 0.095, 'D5AA5F', 8)
            mesh.add_box(3.04, 0.21, 0.12, 1.55, 2.94, 1.92 if finish else 0.96, '858F7C')

    def _waste_plant(self, mesh):
        # Use the installed hall and annex locations so the plant opens on the same footprint.
        for x, y, width, depth, height in self.harbor.WASTE_POWER_BUILDINGS:
            dx, dy = width * 0.46, depth * 0.46
            roof = height - 0.03
            mesh.add_box(x, y, 0.002, width, depth, 0.15, 'ACA79D')
            for xx in (x - dx, x + dx):
                for yy in (y - dy, y + dy):
                    mesh.add_box(xx, yy, 0.15, 0.14, 0.14, roof - 0.15, '70736C')
                mesh.add_box(xx, y, roof - 0.11, 0.16, 2 * dy, 0.16, '85867D')
            for yy in (y - dy, y, y + dy):
                mesh.add_box(x, yy, roof - 0.11, 2 * dx, 0.15, 0.16, '8F9187')
            mesh.add_box(x, y + depth * 0.26, roof + 0.05, width, depth * 0.43, 0.13, 'BCBCB1')
            mesh.add_box(x, y + dy, 0.16, width * 0.91, 0.12, roof * 0.63, '8A877B')
        for x, y, top in self.harbor.WASTE_POWER_CHIMNEYS:
            splice = top * 0.78
            mesh.add_tube((x, y, 0.002), (x, y, 0.17), 0.28, '8EA39E', 12)
            mesh.add_tube((x, y, 0.17), (x, y, splice), 0.24, '9DABA6', 12)
            mesh.add_tube((x, y, splice - 0.26), (x, y, splice - 0.18), 0.26, 'B9815F', 12)
            mesh.add_tube((x, y, splice - 0.075), (x, y, splice), 0.27, '607274', 12)

    @staticmethod
    def _pier(mesh, width, depth, phase):
        count = max(2, math.ceil(depth / 2.9))
        for i in range(count):
            y = (i / (count - 1) - 0.5) * depth * 0.92
            if phase == 'prepare':
                mesh.add_tube((0, y, 0.02), (0, y, 0.48), 0.084, 'DBB269', 7)
                mesh.add_disc(0, y, 0.028, 0.28, 0.22, 'A99568', 9)
                continue
            for side in (-1, 1):
                x = side * width * 0.36
                mesh.add_tube((x, y, -0.65), (x, y, 0.43 if phase == 'foundation' else 0.82), 0.081, '718582', 7)
            if phase in ('structure', 'finish'):
                mesh.add_box(0, y, 0.58, width * 0.87, 0.19, 0.12, '84968E')
        if phase in ('structure', 'finish'):
            for side in (-1, 1):
                mesh.add_box(side * width * 0.34, 0, 0.58, 0.08, depth * 0.94, 0.10, '617D7A')
            for i in range(1, 2 * count):
                if phase == 'structure' and i > count:
                    break
                mesh.add_box(
                    0, depth * (i / (2 * count) - 0.5), 0.72, width * 0.93, depth / (2 * count) * 0.78, 0.073, 'BBA684'
                )

    def _fence(self, mesh, game, phase, progress):
        paths = self.harbor._security_fence_paths()
        for path in (paths[0], paths[2 if game.dry_dock_ready else 1]):
            for a, b in zip(path, path[1:]):
                length = math.dist(a, b)
                count = max(1, math.ceil(length / 2.45))
                points = [tuple(x + (y - x) * k / count for x, y in zip(a, b)) for k in range(count + 1)]
                for i, (x, y, z) in enumerate(points):
                    if phase == 'prepare':
                        if i % 3 == 0:
                            mesh.add_box(x, y, z + 0.023, 0.39, 0.39, 0.045, 'A89672')
                            mesh.add_tube((x, y, z + 0.07), (x, y, z + 0.55), 0.029, 'D7A753', 5)
                    else:
                        mesh.add_box(x, y, z + 0.017, 0.29, 0.29, 0.13, '969E92')
                        tall = 0.42 if phase == 'foundation' else 2.33
                        mesh.add_tube(
                            (x, y, z + 0.13), (x, y, z + tall), 0.038 if phase == 'foundation' else 0.091, '748E89', 6
                        )
                if phase in ('structure', 'finish'):
                    for i, (p, q) in enumerate(zip(points, points[1:])):
                        if phase == 'structure' and i % 3 == 2:
                            continue
                        for height in (0.72, 1.66) if phase == 'structure' else (0.52, 1.14, 2.12):
                            mesh.add_tube((p[0], p[1], p[2] + height), (q[0], q[1], q[2] + height), 0.032, '889B91', 5)
                        if phase == 'finish' and i % 4 < math.ceil(progress * 4) - 1:
                            for n in range(1, 5):
                                x, y, z = (a + (b - a) * n / 5 for a, b in zip(p, q))
                                mesh.add_tube((x, y, z + 0.31), (x, y, z + 1.92), 0.018, '82958D', 4)
