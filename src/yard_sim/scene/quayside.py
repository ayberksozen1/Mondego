"""Quayside rendering for the 3D harbor."""

import math
import random
from functools import lru_cache

from panda3d.core import (
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
    NodePath,
    Point3,
    TransparencyAttrib,
    Vec3,
)

from yard_sim import SHIPYARD_NAME
from yard_sim.catalogs.facilities import CIVIL_SUBMERSIBLES, MEGA_YARD
from yard_sim.catalogs.materials import ENGINE_MODELS, GENERATOR_MODELS, RESOURCE_INFO
from yard_sim.resources import localized_text
from yard_sim.scene.freight_crane import FreightCraneLift
from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.motion_math import ease_motion
from yard_sim.scene.pedestrian_traffic import shuttle_footprint, traffic_blocks
from yard_sim.scene.road_vehicle_models import add_express_flatbed, add_freight_cab, add_road_wheels
from yard_sim.scene.vessel_design import _NavalArchitecture


class _ForkliftService:
    """Short private-yard shuttle. Its pallet and driver are scenery only."""

    def __init__(
        self,
        operations_panel,
        display_name,
        source_position,
        end_value,
        path_curve,
        palette_colors,
        freight_load,
        animation_delay,
        elevation,
    ):
        self.source_position = source_position
        self.dx, self.dy = end_value[0] - source_position[0], end_value[1] - source_position[1]
        distance = math.hypot(self.dx, self.dy)
        self.welding_arc = (-self.dy * path_curve / distance, self.dx * path_curve / distance)
        self.ferry_crossing = distance / 1.36
        self.loading_wait, self.unloading_wait = 2.6, 1.5
        self.current_period = 2 * self.ferry_crossing + self.loading_wait + self.unloading_wait
        self.animation_phase = self.phase_offset = animation_delay
        self.object_node = operations_panel.scene_root_node.attachNewNode(display_name)
        harbor = operations_panel.harbor_scene
        harbor._build_forklift_model(*palette_colors).attach_mesh(self.object_node, 'Chassis and mast')
        self.forks = harbor._build_fork_carriage(self.object_node, 0.90)
        harbor._attach_forklift_operator(self.object_node)
        ground_shadow = _HarborMesh()
        ground_shadow.add_disc(0.1, 0.05, 0.008, 0.69, 1.06, '89938D', 14)
        ground_shadow.attach_mesh(self.object_node, 'Contact shadow')
        lamp_model = _HarborMesh()
        lamp_model.add_tube((0.43, 0.27, 1.83), (0.43, 0.27, 1.99), 0.082, 'F1AC4A', 9, 0.055)
        self.scene_light = lamp_model.attach_mesh(self.object_node, 'Amber beacon')
        self.scene_light.setLightOff(1)
        self.freight_load = self.object_node.attachNewNode('Staged pallet')
        self.freight_load.setY(-1.18)
        self.freight_load.setScale(0.80)
        operations_panel.freight_batches[freight_load].instanceTo(self.freight_load)
        self.fork_offset = 0.80 * operations_panel.PALLET_DECK_OFFSET - harbor.FORKLIFT_TINE_HEIGHT
        self.operating_elevation = elevation
        self.arrival = self.loading_wait + self.ferry_crossing
        self.release = self.arrival + self.unloading_wait * 0.44
        x, y, h, _, _ = self._pose(self.arrival)
        self.dropped_load = self.freight_load.copyTo(operations_panel.scene_root_node)
        angle = math.radians(h)
        self.dropped_load.setPos(x + 1.18 * math.sin(angle), y - 1.18 * math.cos(angle), elevation + 0.002)
        self.dropped_load.setH(h)
        self.update(0.0, 1.0, ())

    def _pose(self, animation_phase):
        trip_event = animation_phase - self.loading_wait
        return_value = trip_event - self.ferry_crossing - self.unloading_wait
        if trip_event <= 0:
            f = 0.0
        elif trip_event < self.ferry_crossing:
            f = trip_event / self.ferry_crossing
        elif return_value <= 0:
            f = 1.0
        else:
            f = max(0.0, 1.0 - return_value / self.ferry_crossing)
        f = f * f * (3.0 - 2.0 * f)
        arco_x, arco_y = self.welding_arc
        path_curve = math.sin(math.pi * f)
        tangent_vector = math.pi * math.cos(math.pi * f)
        x = self.source_position[0] + self.dx * f + arco_x * path_curve
        y = self.source_position[1] + self.dy * f + arco_y * path_curve
        h = math.degrees(math.atan2(self.dx + arco_x * tangent_vector, -self.dy - arco_y * tangent_vector))
        is_moving = 0.0 < trip_event < self.ferry_crossing or return_value > 0.0
        loaded_pallet = animation_phase < self.release
        return x, y, h, is_moving, loaded_pallet

    def update(self, dt, motion_speed, nearby_people):
        phase = (self.animation_phase + max(0.0, min(dt, 0.12)) * motion_speed) % self.current_period
        x, y, h, is_moving, loaded_pallet = self._pose(phase)
        footprint = shuttle_footprint(x, y, h, loaded_pallet)
        if is_moving and any(traffic_blocks(footprint, px, py) for px, py in nearby_people):
            x, y, h, _, loaded_pallet = self._pose(self.animation_phase)
            is_moving = False
        else:
            self.animation_phase = phase
        self.object_node.setPos(x, y, self.operating_elevation)
        self.object_node.setH(h)
        phase = self.animation_phase
        raised = ease_motion(phase, self.loading_wait * 0.24, self.loading_wait)
        lowered = ease_motion(phase, self.arrival, self.release)
        height = 0.002 + 0.168 * raised * (1.0 - lowered)
        self.forks.setZ(height + self.fork_offset)
        self.freight_load.setZ(height)
        if loaded_pallet:
            self.dropped_load.hide()
            pallet = self.freight_load
            opacity = ease_motion(phase, 0.0, self.loading_wait * 0.23)
        else:
            self.freight_load.hide()
            # Keep the unloaded batch on the apron as the operator reverses out.
            pallet = self.dropped_load
            opacity = 1.0 - ease_motion(phase, self.current_period - 1.1, self.current_period)
        if opacity < 1.0:
            pallet.setTransparency(TransparencyAttrib.MAlpha)
        else:
            pallet.clearTransparency()
        pallet.setAlphaScale(opacity)
        pallet.show()
        light_glow = 0.7 + 0.3 * math.sin(self.animation_phase * 11.0) if motion_speed and is_moving else 0.55
        self.scene_light.setColorScale(light_glow, light_glow, light_glow, 1.0)


class QuayOperations:
    YARD_DISTRICTS = {
        'workshop': (-46.0, -4.0, 13.0, 8.0),
        'berths': (-4.0, -5.0, 18.0, 8.0),
        'channel': (17.0, -23.0, 17.0, 9.0),
    }
    LEG_REST_ANGLES = (-3.92, 3.92)
    SITE_FRONTS = (-3.55, 3.55)
    OPERATING_HEIGHT = 1.70
    SLING_RECOVERY_SECONDS = 1.1
    FREIGHT_STAGING = (13.80, 6.30)
    FORKLIFT_EXIT = (13.55, 8.15)
    # Keep the waiting forklift clear of the quay edge and square to the pallet beside the truck bay.
    FORKLIFT_PARK = tuple(
        stage + 1.10 * (stage - exit_point) for stage, exit_point in zip(FREIGHT_STAGING, FORKLIFT_EXIT)
    )
    FORKLIFT_PARK_HEADING = math.degrees(
        math.atan2(FORKLIFT_EXIT[0] - FREIGHT_STAGING[0], FREIGHT_STAGING[1] - FORKLIFT_EXIT[1])
    )
    FORKS_REACH = 1.82
    EAST_SHUTTLE_Y = 20.05
    EAST_SHUTTLE_BOW = 0.55
    # Staff can cross this lane, but work parties must stand clear of its entire sweep.
    EAST_APRON_SOUTH = EAST_SHUTTLE_Y - 1.33
    EAST_APRON_NORTH = EAST_SHUTTLE_Y + EAST_SHUTTLE_BOW + 1.65
    FREIGHT_DROP_OFFSET = 1.18
    PALLET_DECK_OFFSET = 0.095
    PALLET_GROUND_OFFSET = 0.012

    def __init__(self, harbor_scene):
        self.harbor_scene = harbor_scene
        self.scene_root_node = harbor_scene.scene_root_node.attachNewNode('Onshore construction yard')
        self.hull_cradles = []
        self.hull_beds = []
        self.small_craft_stands = {}
        self.slipway_id_signs = []
        self.launch_land_tracks = []
        self.launch_water_tracks = []
        self.launch_platform_extensions = []
        self.previous_capacity = None
        self.pollution_patches = {}
        self.transfer_queues = {'truck': [], 'forklift': []}
        self.current_freight = {'truck': None, 'forklift': None}
        self.received_pallets = {}
        self.first_value = {}
        self.freight_batches = {}
        self.ongoing_lift = None
        self.returning_leg = None
        self.yard_game = None
        self.last_event_marker = 0
        self.elapsed_time = 0.0
        self._build_vehicle_yard()
        self._build_gantry()
        self._sync_logistics_activity()
        self._build_service_actors()
        self._build_engine_assembly()
        self.source_items = dict(self.YARD_DISTRICTS)
        for i, x in enumerate(harbor_scene.BERTH_POSITIONS_X):
            self.source_items[f'doca{i}'] = (x, -5.0, 5.9, 4.7)
        self._build_emission_plumes()
        self.cancel_lift_animation()

    def _build_vehicle_yard(self):
        g = _HarborMesh()
        # The new lot extends the yard fill to the furnace access road.
        g.add_box(-47.55, 16.98, -1.25, 28.10, 29.96, 2.85, '859B99')
        g.add_box(-47.55, 16.98, 1.60, 28.10, 29.96, 0.10, 'B3B6A5')
        g.add_box(-47.55, 2.03, 0.89, 28.10, 0.22, 0.72, 'D3C8A8')
        g.add_box(-47.55, 24.10, 1.704, 28.10, 2.42, 0.015, '868E82')
        for i in range(7):
            g.add_box(-60 + i * 3.9, 24.1, 1.722, 1.82, 0.09, 0.013, 'E3DBC0')
        for level, front_edge in enumerate(self.harbor_scene.PLATFORM_FRONT_EDGES[1:], 1):
            m = _HarborMesh()
            central_point, length = (front_edge + 2.05) / 2, 2.05 - front_edge
            m.add_box(-47.55, central_point, -0.26, 28.1, length, 1.87, '859B99')
            m.add_box(-47.55, central_point, 1.61, 28.1, length, 0.09, 'B3B6A5')
            m.add_box(-47.55, front_edge, 0.89, 28.1, 0.22, 0.72, 'D3C8A8')
            variant = m.attach_mesh(self.scene_root_node, f'Platform extension {level}')
            variant.hide()
            self.launch_platform_extensions.append(variant)
        for i, x in enumerate(self.harbor_scene.SLIPWAY_POSITIONS_X):
            scene_root_node = self.scene_root_node.attachNewNode(f'Onshore slipway {i + 1}')
            self.hull_cradles.append(scene_root_node)
            scene_root_node.setX(x)
            m = _HarborMesh()
            m.add_box(0, 9.2, 1.701, 7.14, 14.22, 0.03, '7A8988')
            m.add_box(0, 9.2, 1.735, 5.78, 13.84, 0.024, '92A09A')
            # Alignment marks and adjustable blocks support the keel and sides.
            for y in (4.52, 7.68, 10.72, 13.78):
                m.add_box(0, y, 1.76, 4.91, 0.40, 0.13, '455F68')
                m.add_box(0, y, 1.89, 0.87, 0.70, 0.53, '827461')
                m.add_box(0, y, 2.42, 0.83, 0.64, 0.15, 'B29165')
                for s in (-1, 1):
                    m.add_box(s * 1.69, y, 1.84, 0.70, 0.60, 0.12, '6F8080')
                    m.add_tube((s * 1.86, y, 1.92), (s * 1.33, y, 2.65), 0.114, '657A7E', 8)
                    m.add_tube((s * 1.33, y, 2.65), (s * 1.21, y, 2.80), 0.09, 'B8BCAD', 8)
                    m.add_box(s * 1.26, y, 2.75, 0.41, 0.61, 0.14, 'A3815B')
            for k in range(6):
                m.add_box(0, 15.85 - k * 2.59, 1.77, 0.12, 0.6, 0.015, 'DFCC9B')
            self.hull_beds.append(m.attach_mesh(scene_root_node, 'Hull bed and supports'))
            side = 1.0 if i == 0 else -1.0
            self.harbor_scene.shift_scene.install(
                scene_root_node,
                ('slipway', i),
                (side * 7.1, 14.8, 7.25),
                (side * 3.65, 13.0, 1.804, 2.55, 5.3),
                mast=1.72,
            )
            land_surface, water_reading = _HarborMesh(), _HarborMesh()
            for s in (-1, 1):
                xx = s * 3.92
                land_surface.add_box(xx, 12, 1.728, 1.42, 20.0, 0.022, '82908C')
                land_surface.add_box(xx + s * 0.86, 11.95, 1.755, 0.092, 19.5, 0.010, 'DEC187')
                # The travel lift runs on two concrete tracks supported by piles.
                water_reading.add_box(xx, -7.3, 1.23, 1.48, 18.66, 0.47, 'A8B1A5')
                water_reading.add_box(xx, -7.3, 1.702, 1.53, 18.66, 0.036, 'CAD0BA')
                for yy in (-14.8, -9.9, -4.8, 0.3):
                    water_reading.add_tube((xx, yy, -1.16), (xx, yy, 1.28), 0.32, '728D8A', 8)
                    water_reading.add_box(xx, yy, 1.03, 1.39, 0.53, 0.25, '7F9791')
                    water_reading.add_box(xx + s * 0.58, yy, 0.34, 0.28, 0.51, 0.82, '455858')
                for k in range(8):
                    y = -15.8 + k * 2.12
                    water_reading.add_box(xx + s * 0.64, y, 1.743, 0.13, 1.10, 0.016, 'D49D46')
                for y in (-15.55, -5.85):
                    water_reading.add_box(xx + s * 0.62, y, 1.74, 0.15, 0.15, 0.42, '647D78')
                    water_reading.add_tube((xx + s * 0.62, y, 2.15), (xx + s * 0.62, y, 2.30), 0.103, 'E8BB70', 8)
            self.launch_land_tracks.append(land_surface.attach_mesh(scene_root_node, 'Yard tracks'))
            self.launch_water_tracks.append(water_reading.attach_mesh(scene_root_node, 'Launch tracks'))
            self.harbor_scene.work_lighting.slipway(
                scene_root_node, side, self.hull_beds[-1], self.launch_land_tracks[-1], self.launch_water_tracks[-1]
            )
            m = _HarborMesh()
            for s in (-1, 1):
                m.add_box(s * 3.11, 17.0, 1.70, 0.13, 0.15, 1.22, '647F80')
            m.add_box(0, 17.0, 2.68, 6.32, 0.17, 0.64, '244F5C')
            sign = scene_root_node.attachNewNode('Slipway identifier')
            m.attach_mesh(sign, 'Slipway sign')
            self.slipway_id_signs.append(sign)
            slipway = localized_text('yard_app.update_tooltip.location.1').upper()
            self.harbor_scene._add_scene_text(
                f'{slipway} {i + 1:02d}', (0, 16.89, 2.79), 0.35, 'F4E3BC', parent_node=sign
            )
        # Preparation workshop with a vaulted roof and a recessed gable.
        x, y = -49.3, 28.1
        w, d, z = 13.2, 5.55, 1.72
        g.add_box(x, y, z, w, d, 3.10, 'B1A58A')
        for i in range(8):
            ang1, ang2 = math.pi * i / 8, math.pi * (i + 1) / 8

            def vertex_at_edge(a, ext):
                return (x + w / 2 * math.cos(a), y + ext * d / 2, z + 3.05 + 2.43 * math.sin(a))

            a, b, c, e = (
                vertex_at_edge(ang1, -1),
                vertex_at_edge(ang1, 1),
                vertex_at_edge(ang2, 1),
                vertex_at_edge(ang2, -1),
            )
            g.face([a, b, c, e], 'B5B5AA' if i % 2 else 'C2C1B5')
            g.face([e, c, b, a], 'B5B5AA')
            g.face([(x, y - d / 2, z + 3.0), a, e], '9E947E')
        for k in range(3):
            xx = x + (k - 1) * 3.8
            g.add_box(xx, y - d / 2 - 0.06, z, 3.19, 0.12, 2.83, '655C50')
            for h in range(5):
                g.add_box(xx, y - d / 2 - 0.14, z + 0.45 + h * 0.43, 3.05, 0.06, 0.07, '8F8777')
        g.add_box(x, y - d / 2 - 0.11, z + 3.06, 10.21, 0.18, 0.75, '244D5A')
        self.harbor_scene._add_scene_text(
            localized_text('dock_operations.equipment_yard.text_line.1'),
            (x, y - d / 2 - 0.22, z + 3.20),
            0.51,
            'EBE5CA',
            parent_node=self.scene_root_node,
        )
        for x in (-60.0, -36.1):
            g.add_tube((x, 18.3, 1.70), (x, 18.3, 6.8), 0.088, '637D80', 8)
            g.add_box(x, 18.25, 6.74, 1.52, 0.40, 0.20, '445F69')
            g.add_box(x, 18.22, 6.70, 1.38, 0.37, 0.06, 'EFDAA2')
        for i in range(4):
            x = -60.5 + i * 0.47
            g.add_tube((x, 25.6, 2.05), (x, 29.8, 2.05), 0.23, '7D9194', 10)
        # Leave enough clearance for trucks below the sign.
        for xx in (28.8, 33.0):
            g.add_box(xx, 31.6, 1.67, 0.32, 0.33, 3.7, '527277')
            g.add_box(xx, 31.6, 4.13, 0.36, 0.37, 0.38, 'DAA958')
        x = self.harbor_scene.ENTRANCE_ROAD_X
        g.add_box(x, 31.6, 4.65, 4.65, 0.27, 0.68, '214A56')
        self.harbor_scene._add_scene_text(
            SHIPYARD_NAME, (x, 31.45, 4.81), 0.47, 'F1E9CE', parent_node=self.scene_root_node
        )
        self.harbor_scene._add_scene_text(
            SHIPYARD_NAME, (x, 31.75, 4.81), 0.47, 'F1E9CE', hpr=(180, 0, 0), parent_node=self.scene_root_node
        )
        g.attach_mesh(self.scene_root_node, 'Yard paving, workshop and truck access')

    def _build_gantry(self):
        self.crane_rig = self.scene_root_node.attachNewNode('Mobile lifting gantry')
        self.crane_superstructure = self.crane_rig.attachNewNode('Gantry frame')
        self.wheel_sets = []
        self.wheel_angle = 0.0
        self.previous_crane_selection = None
        m = _HarborMesh()
        blue, secondary_blue = '287A85', '235B6B'
        # Open four-module chassis with a steerable twin-wheel set on each module.
        for x in self.LEG_REST_ANGLES:
            for y in self.SITE_FRONTS:
                pivot = self.crane_superstructure.attachNewNode('Wheel steering')
                pivot.setPos(x, y, 0.65)
                wheel_model = _HarborMesh()
                for dx in (-0.27, 0.27):
                    wheel_model.add_tube((dx - 0.13, 0, 0), (dx + 0.13, 0, 0), 0.65, '354A50', 12)
                    wheel_model.add_tube((dx - 0.136, 0, 0), (dx + 0.136, 0, 0), 0.36, '8B9C98', 10)
                    wheel_model.add_tube((dx - 0.144, 0, 0), (dx + 0.144, 0, 0), 0.175, 'CFA75D', 8)
                    for n in range(6):
                        rotation_angle = n * math.tau / 6
                        yy, zz = 0.269 * math.sin(rotation_angle), 0.269 * math.cos(rotation_angle)
                        wheel_model.add_tube((dx - 0.14, yy, zz), (dx + 0.14, yy, zz), 0.050, '5B767B', 6)
                rotor = wheel_model.attach_mesh(pivot, 'Tires, rims and pins')
                self.wheel_sets.append((pivot, rotor))
                m.add_box(x, y, 1.15, 1.09, 1.58, 0.47, secondary_blue)
                m.add_box(x, y, 1.61, 0.66, 0.87, 5.96, blue)
                m.add_box(x, y, 1.64, 0.76, 0.98, 0.29, 'DEB46B')
                for b in range(3):
                    m.add_box(x, y, 2.26 + b * 0.73, 0.675, 0.90, 0.110, '54909A')
                m.add_box(x, y, 7.48, 1.06, 1.26, 0.46, secondary_blue)
                m.add_tube((x, y, 6.10), (x, y * 0.66, 7.49), 0.15, '468E90', 6)
            m.add_box(x, 0, 2.06, 0.64, 7.20, 0.52, secondary_blue)
            m.add_box(x, 0, 7.47, 0.81, 7.97, 0.58, blue)
            m.add_box(x, 0, 7.98, 0.91, 7.98, 0.105, '62A5A5')
            # Side walkways, railings, and steel cable winches.
            xx = x + (1 if x > 0 else -1) * 0.5
            m.add_box(xx, 0, 7.27, 0.53, 6.65, 0.105, '8BA3A2')
            for y in (-2.92, -1.46, 0, 1.46, 2.92):
                m.add_tube((xx, y, 7.36), (xx, y, 7.90), 0.034, 'D8B76B', 5)
            m.add_tube((xx, -3.12, 7.89), (xx, 3.12, 7.89), 0.044, 'D8B76B', 5)
        for y in self.SITE_FRONTS:
            m.add_box(0, y, 7.58, 7.96, 0.68, 0.54, secondary_blue)
            m.add_box(0, y, 8.10, 8.16, 0.78, 0.19, '41929A')
            for s in (-1, 1):
                m.add_tube((s * 3.83, y, 6.51), (s * 2.76, y, 7.61), 0.17, '499397', 6)
                m.add_tube((s * 2.10, y - 0.35, 7.50), (s * 2.10, y + 0.35, 7.50), 0.295, 'DEAF62', 12)
                m.add_box(s * 2.1, y, 7.25, 0.80, 0.86, 0.15, '52666A')
        m.add_box(-3.88, 1.6, 2.88, 1.15, 1.68, 1.32, 'E9E5CB')
        m.add_box(-3.88, 1.6, 3.33, 1.19, 1.71, 0.72, '486F7C')
        for dx in (-0.58, 0.58):
            m.add_box(-3.88 + dx, 1.6, 3.32, 0.06, 0.08, 0.75, 'DFE0CA')
        m.add_box(-3.88, 1.6, 4.19, 1.38, 1.90, 0.18, 'D9AC62')
        m.add_box(3.94, 2.07, 2.53, 0.95, 1.65, 0.87, '78959A')
        for i in range(6):
            m.add_box(4.42, 1.49 + i * 0.19, 2.72, 0.045, 0.08, 0.47, '435D64')
        for y in (-0.06, 0.37):
            m.add_tube((-4.31, y, 1.20), (-4.31, y, 3.49), 0.035, 'D8C594', 5)
        for i in range(8):
            h = 1.27 + i * 0.29
            m.add_tube((-4.32, -0.06, h), (-4.32, 0.37, h), 0.030, 'D8C594', 5)
        m.add_box(0, -3.91, 7.56, 4.28, 0.065, 0.53, '225160')
        frame = m.attach_mesh(self.crane_superstructure, 'Frame, steering wheels, walkways and cab')
        self.harbor_scene.work_lighting.gantry(self.crane_superstructure, frame, 0.0, -3.69, 7.54, 2.85, mobile=True)
        self.crane_sign = self.harbor_scene._add_scene_text(
            f'{SHIPYARD_NAME}  |  40 t', (0, -3.95, 7.65), 0.335, 'F2E6C8', parent_node=self.crane_superstructure
        ).node()
        self.lifting_slings = []
        self.sling_profiles = {}
        for _ in range(2):
            station = self.crane_rig.attachNewNode('Slings and hoist cables')
            strap = station.attachNewNode('Webbing position')
            cables = []
            loose_ends = []
            for side in (-1, 1):
                cable = _HarborMesh()
                for offset in (-0.08, 0.08):
                    cable.add_tube((0, offset, 0), (0, offset, 1), 0.029, '53666B', 6)
                cables.append((side, cable.attach_mesh(station, 'Twin hoist cables')))
                end = _HarborMesh()
                end.add_box(0, 0, -1.0, 0.057, 0.29, 1.0, 'F2BE61')
                loose_ends.append(end.attach_mesh(station, 'Open sling tail'))
            self.lifting_slings.append(dict(station=station, strap=strap, cables=cables, loose_ends=loose_ends))

    def sync_small_craft_stands(self, jobs, reserved_slipways):
        projects = {j['bay']: j['type'] for j in jobs if j['location'] == 'slipway'}
        for bay in (projects.keys() | self.small_craft_stands.keys()) - reserved_slipways:
            self._fit_small_craft_stands(bay, projects.get(bay))

    def _fit_small_craft_stands(self, bay, kind):
        """Fit ground-mounted padded trestles between the full-size keel blocks."""
        design = _NavalArchitecture
        scale = design.MODEL_PALETTE[kind][0] / 10.0 if kind else 0.0
        level = self.harbor_scene.capacity_level_panel('slipway')
        previous = self.small_craft_stands.get(bay)
        if previous:
            if previous[:2] == (kind, level):
                return
            previous[2].removeNode()
            del self.small_craft_stands[bay]
        if not 0.0 < scale <= 0.5:
            return

        mesh = _HarborMesh()
        _, origin_y, origin_z = self.harbor_scene.cradle_position(bay)
        floor = self.OPERATING_HEIGHT + 0.059 * self.harbor_scene.BERTH_ELEVATIONS[level]
        keel = origin_z + design.keel_height(kind) * scale
        center = design.TWIN_HULL_TYPES.get(kind, (0.0,))[0] * scale
        feet = []
        for station in (-1.35, 1.35):
            y = origin_y + station * scale
            beam, sheer = design.hull_waterline(kind, station)
            half = design.hull_section_outline(
                beam, sheer, kind in design.FLAT_BOTTOM_HULL_TYPES, design.keel_height(kind)
            )
            pad_width, rise = half[1][0] * scale * 0.9, (half[1][1] - half[0][1]) * scale * 0.9
            bottom = keel - 0.075
            span = max(0.26, (bottom - floor) * 0.22, center + pad_width + 0.055)
            feet.append((span, y))
            mesh.add_box(0.0, y, bottom - 0.10, 2.0 * span, 0.19, 0.10, '657C7F')
            for side in (-1.0, 1.0):
                mesh.add_box(side * (span + 0.09), y, floor, 0.20, 0.30, 0.055, '53696D')
                mesh.add_tube(
                    (side * (span + 0.09), y, floor + 0.04),
                    (side * (span - 0.055), y, bottom - 0.03),
                    0.056,
                    'C79754',
                    8,
                )
            for offset in (-center, center) if center else (0.0,):
                for side in (-1.0, 1.0):
                    outer = offset + side * pad_width
                    top = [
                        (offset, y - 0.09, keel),
                        (outer, y - 0.09, keel + rise),
                        (outer, y + 0.09, keel + rise),
                        (offset, y + 0.09, keel),
                    ]
                    if side < 0:
                        top.reverse()
                    mesh.face(top, '705E4D')
                    for a, b in zip(top, top[1:] + top[:1]):
                        mesh.face(((a[0], a[1], bottom), (b[0], b[1], bottom), b, a), 'B39166')
        (fore, y0), (aft, y1) = feet
        for side in (-1.0, 1.0):
            mesh.add_tube(
                (side * (fore + 0.05), y0, floor + 0.18), (side * (aft - 0.04), y1, keel - 0.24), 0.027, '647C7E', 6
            )
            mesh.add_tube(
                (side * (aft + 0.05), y1, floor + 0.18), (side * (fore - 0.04), y0, keel - 0.24), 0.027, '647C7E', 6
            )
        node = mesh.attach_mesh(self.hull_cradles[bay], 'Small-craft padded trestles')
        self.small_craft_stands[bay] = kind, level, node

    def _sync_capacity_upgrades(self, yard_game):
        hull_bed = yard_game.yard_capacity_levels['slipway']
        crane = yard_game.yard_capacity_levels['launch_crane']
        levels = hull_bed, crane
        if levels == self.previous_capacity:
            return
        # Keep the working cradle, runway and gantry in one visual layout
        # until the lift and its return clear. Model capacity is already active.
        if self.yard_game is yard_game and self.previous_capacity is not None:
            fleet = getattr(self.harbor_scene.app, 'vessel_scene', None)
            if (
                self.ongoing_lift is not None
                or self.returning_leg is not None
                or (fleet is not None and fleet.refit_transfers.uses_slipway)
            ):
                return
        self.previous_capacity = levels
        width, distance, height = self.harbor_scene.GANTRY_DIMENSION_SCALES[crane]
        self.crane_superstructure.setScale(width, distance, height)
        mass = yard_game.yard_capacity('launch_crane')['launch_mass_t']
        self.crane_sign.setText(f'{SHIPYARD_NAME}  |  {mass} t')
        for level, platform in enumerate(self.launch_platform_extensions, 1):
            platform.show() if level == hull_bed else platform.hide()
        for cradle_model, land_surface, water_reading, sign in zip(
            self.hull_beds, self.launch_land_tracks, self.launch_water_tracks, self.slipway_id_signs
        ):
            length = (1.0, 1.54, 2.40)[hull_bed]
            vertical_scale = self.harbor_scene.BERTH_ELEVATIONS[hull_bed]
            cradle_model.setScale((1.0, 1.33, 1.78)[hull_bed], length, vertical_scale)
            cradle_model.setPos(0, (0.0, -0.30, -1.14)[hull_bed] + 9.2 * (1 - length), 1.70 * (1 - vertical_scale))
            land_surface.setSx(width)
            extension_size = (1.0, 1.47, 2.05)[hull_bed]
            water_reading.setScale(width, extension_size, 1.0)
            water_reading.setY(2.03 * (1 - extension_size))
            sign.setY((0.0, 3.5, 7.25)[hull_bed])
        if self.ongoing_lift is None:
            self._place_lifting_slings(self._hoist_stowed_height(), None, 'stowed')

    def _hoist_stowed_height(self):
        return (5.05, 6.65, 8.4)[self.harbor_scene.capacity_level_panel('launch_crane')]

    def cancel_lift_animation(self):
        self.ongoing_lift = None
        self.returning_leg = None
        self.crane_rig.setPos(-48.0, 19.1, self.OPERATING_HEIGHT)
        self._place_lifting_slings(self._hoist_stowed_height(), None, 'stowed')

    def start_lift_animation(self, item_index, item_type='service', *, haul=False, afloat_z=0.25, job_id=None):
        if (
            item_index not in (0, 1)
            or self.ongoing_lift is not None
            or self.ongoing_engine_lift is not None
            or (
                self.returning_leg
                and (self.returning_leg['holding_slings'] or self.elapsed_time < self.returning_leg['stowed_at'])
            )
        ):
            return False
        self.returning_leg = None
        self._fit_small_craft_stands(item_index, item_type)
        self.ongoing_lift = dict(
            berth_reference_used=item_index,
            vessel_type=item_type,
            lift_progress=0.0,
            start_reference=self.elapsed_time,
            haul=haul,
            afloat_z=afloat_z,
            job_id=job_id,
            start_anchor=(self.crane_rig.getX(), self.crane_rig.getY()),
        )
        return True

    @staticmethod
    def _interpolate_route_position(mesh_points, f):
        # Interpolate by distance traveled to keep speed consistent along the path.
        measured_lengths = [math.dist(a, b) for a, b in zip(mesh_points, mesh_points[1:])]
        target = max(0.0, min(1.0, f)) * sum(measured_lengths)
        for j, (a, b, d) in enumerate(zip(mesh_points, mesh_points[1:], measured_lengths)):
            if d > 0.001 and (target <= d or j == len(measured_lengths) - 1):
                u = max(0.0, min(1.0, target / d))
                return (
                    a[0] + u * (b[0] - a[0]),
                    a[1] + u * (b[1] - a[1]),
                    math.degrees(math.atan2(b[0] - a[0], a[1] - b[1])),
                )
            target -= d
        return (*mesh_points[-1], 0.0)

    @staticmethod
    @lru_cache(maxsize=64)
    def _freight_path(points, radius):
        """Join the freight lanes with tangent circular arcs inside each road bend."""
        corners = [points[0]]
        for point in points[1:]:
            if math.dist(corners[-1], point) > 0.001:
                corners.append(point)
        segments = []
        start = corners[0]

        def straight(end):
            distance = math.dist(start, end)
            if distance > 0.001:
                angle = math.atan2(end[1] - start[1], end[0] - start[0])
                segments.append((start, angle, 0.0, distance))

        for previous, corner, following in zip(corners, corners[1:], corners[2:]):
            before, after = math.dist(previous, corner), math.dist(corner, following)
            ux, uy = (corner[0] - previous[0]) / before, (corner[1] - previous[1]) / before
            vx, vy = (following[0] - corner[0]) / after, (following[1] - corner[1]) / after
            turn = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
            if abs(turn) < 0.001 or math.pi - abs(turn) < 0.001:
                straight(corner)
                start = corner
                continue
            tangent = math.tan(abs(turn) / 2)
            # Leave a straight section between adjacent turns, even on short lanes.
            trim = min(radius * tangent, 0.45 * before, 0.45 * after)
            turn_radius = trim / tangent
            entry = corner[0] - trim * ux, corner[1] - trim * uy
            straight(entry)
            segments.append(
                (entry, math.atan2(uy, ux), math.copysign(1.0 / turn_radius, turn), turn_radius * abs(turn))
            )
            start = corner[0] + trim * vx, corner[1] + trim * vy
        straight(corners[-1])
        return segments, sum(segment[3] for segment in segments)

    def _freight_route_pose(self, route, progress, kind):
        segments, total = self._freight_path(route, 3.0 if kind == 'truck' else 1.65)
        remaining = max(0.0, min(1.0, progress)) * total
        for (x, y), angle, curvature, length in segments:
            if remaining <= length:
                heading = angle + curvature * remaining
                if curvature:
                    x += (math.sin(heading) - math.sin(angle)) / curvature
                    y += (math.cos(angle) - math.cos(heading)) / curvature
                else:
                    x += remaining * math.cos(angle)
                    y += remaining * math.sin(angle)
                return x, y, math.degrees(heading) + 90.0
            remaining -= length
        return self._interpolate_route_position(route, 1.0)

    def _sling_profile(self, item_type, index):
        key = item_type, index
        if key in self.sling_profiles:
            return self.sling_profiles[key]
        if item_type is None:
            length, y = 0.31, (-3.15, 3.15)[index]
            outline = ((-1.75, 0.62), (-1.07, -0.04), (0.0, -0.12), (1.07, -0.04), (1.75, 0.62))
        else:
            architecture = _NavalArchitecture
            scale = architecture.MODEL_PALETTE[item_type][0] / 10.0
            station = (-2.36, 2.30)[index]
            y = station * scale
            breadth, sheer = architecture.hull_waterline(item_type, station)
            half = architecture.hull_section_outline(
                breadth, sheer, item_type in architecture.FLAT_BOTTOM_HULL_TYPES, architecture.keel_height(item_type)
            )
            if item_type == 'navy_sub_25' or item_type in CIVIL_SUBMERSIBLES:
                height, z = {
                    'navy_sub_25': (0.68, 0.05),
                    'tourist_sub_16': (0.91, 0.10),
                    'bathyscaphe_10': (0.72, 0.68),
                }[item_type]
                radius = breadth / architecture.MODEL_PALETTE[item_type][1]
                half = [
                    (breadth * math.sin(n * math.pi / 6), z - height * radius * math.cos(n * math.pi / 6))
                    for n in range(4)
                ]
                if item_type == 'bathyscaphe_10':
                    # Leave room for the separate diving capsule under the hull.
                    half = [(0.0, -1.93), (breadth * 0.64, -1.93), *half[1:]]
            elif item_type in architecture.TWIN_HULL_TYPES:
                center = architecture.TWIN_HULL_TYPES[item_type][0]
                half = [(0.0, half[0][1]), *((center + x, z) for x, z in half)]
            # Offset the webbing just outside the plating. The overlap along the
            # cradle axis stays inside the hull at both stations, even on dinghies.
            edge = max(x for x, _ in half)
            end = edge * scale + 0.16
            outer_height = max(1.18 * scale, half[-1][1] * scale + 0.27)
            side = [(x * scale + (0.035 if x else 0.0), z * scale - 0.055) for x, z in half]
            side = [*side, (end, outer_height)]
            outline = [(-x, z) for x, z in reversed(side[1:])] + side
            length = max(0.15, min(0.35, 0.29 * scale))
        mesh = _HarborMesh()
        for strip, ((xa, za), (xb, zb)) in enumerate(zip(outline, outline[1:])):
            face = ((xa, -length / 2, za), (xb, -length / 2, zb), (xb, length / 2, zb), (xa, length / 2, za))
            mesh.face(face, 'F5BE61' if strip % 2 else 'FFD798')
            mesh.face(face[::-1], 'BF884B')
        tip_x, tip_z = outline[-1]
        for x in (-tip_x, tip_x):
            mesh.add_box(x, 0.0, tip_z - 0.08, 0.11, length + 0.06, 0.123, '6A6D69')
        root = NodePath('Sling template')
        mesh.attach_mesh(root, 'Textile support sling')
        self.sling_profiles[key] = root, y, tip_x, tip_z
        return self.sling_profiles[key]

    def _place_lifting_slings(self, hull_origin_z, item_type, state, *, open_fraction=1.0, fitting=None):
        harbor = self.harbor_scene
        width, distance, height = harbor.GANTRY_DIMENSION_SCALES[harbor.capacity_level_panel('launch_crane')]
        for index, sling in enumerate(self.lifting_slings):
            stowed = state == 'stowed'
            profile_key = None if stowed else item_type
            profile, y, tip, tip_z = self._sling_profile(profile_key, index)
            station_y = y * distance if stowed else y
            strap = sling['strap']
            lower = hull_origin_z - self.OPERATING_HEIGHT
            folded = fitting is not None and fitting < 0.35
            if fitting is not None:
                parked, parked_y, parked_tip, parked_z = self._sling_profile(None, index)
                station_y = (1.0 - fitting) * parked_y * distance + fitting * station_y
                tip = (1.0 - fitting) * parked_tip + fitting * tip
                tip_z = (1.0 - fitting) * parked_z + fitting * tip_z
                if folded:
                    profile, profile_key = parked, None
            if folded:
                # Let the folded webbing follow the eyes as its free ends pay out.
                strap.setSx(tip / parked_tip)
                strap.setZ(lower + tip_z - parked_z)
                strap.setTransparency(TransparencyAttrib.MAlpha)
                strap.setAlphaScale(1.0 - harbor._ease_motion(fitting, 0.0, 0.35))
            else:
                strap.setSx(1.0)
                strap.setZ(lower)
                strap.clearTransparency()
                strap.clearColorScale()
            if sling.get('profile', False) != profile_key:
                sling['profile'] = profile_key
                strap.getChildren().detach()
                profile.instanceTo(strap)
            strap.show() if folded or state in ('stowed', 'engaged', 'slack') else strap.hide()
            sling['station'].setY(station_y)
            lower_tip_z = lower + tip_z
            sling['state'] = state
            for (side, cable), tail in zip(sling['cables'], sling['loose_ends']):
                # The hoist runs on the original end crossbeams. Adjust both
                # longitudinal and transverse cable angles to the sewn sling eyes.
                eye = (side * tip, 0.0, lower_tip_z)
                drum = (side * 2.10 * width, math.copysign(3.55 * distance, y) - station_y, 7.48 * height)
                cable.setPos(*eye)
                cable.lookAt(Point3(*drum), Vec3(0, 0, 1))
                cable.setP(cable.getP() - 90.0)
                cable.setSz(math.dist(eye, drum))
                tail.setPos(*eye)
                tail.setSz(max(0.03, (tip_z + 0.46) * open_fraction))
                tail.show() if state == 'open' else tail.hide()

    def _animate_lift(self, t):
        harbor = self.harbor_scene
        smooth = harbor._ease_motion
        if self.ongoing_lift is None:
            if leg := self.returning_leg:
                stowed = self._hoist_stowed_height()
                if leg['holding_slings']:
                    self._place_lifting_slings(leg['height'], leg['kind'], 'slack')
                elif t < leg['stowed_at']:
                    raised = smooth(t, leg['stowed_at'] - self.SLING_RECOVERY_SECONDS, leg['stowed_at'])
                    z = leg['height'] + (stowed - leg['height']) * raised
                    self._place_lifting_slings(z, leg['kind'], 'open', open_fraction=1.0 - raised, fitting=1.0 - raised)
                else:
                    origin = leg['position']
                    p = smooth(t, leg['stowed_at'], leg['stowed_at'] + 5.5)
                    x, y, _ = self._interpolate_route_position((origin, (origin[0], 19.1), (-48.0, 19.1)), p)
                    self.crane_rig.setPos(x, y, self.OPERATING_HEIGHT)
                    self._place_lifting_slings(stowed, None, 'stowed')
                    if p >= 1.0:
                        self.returning_leg = None
            return
        lift = self.ongoing_lift
        p = min(1.0, max(0.0, (t - lift['start_reference']) / harbor.launch_duration))
        staff = getattr(harbor.app, 'yard_staff', None)
        if (
            lift['job_id'] is not None
            and staff is not None
            and p >= 0.18
            and lift['lift_progress'] <= 0.18
            and not staff.launch_lane_clear(lift['job_id'], lift['berth_reference_used'])
        ):
            p = 0.18
            lift['start_reference'] = t - p * harbor.launch_duration
        lift['lift_progress'] = p
        bay, kind, haul, afloat_z = (lift[key] for key in ('berth_reference_used', 'vessel_type', 'haul', 'afloat_z'))
        pose = harbor.haul_pose if haul else harbor.launch_pose
        x, y, z, _ = pose(bay, p, afloat_z)
        stowed = self._hoist_stowed_height()
        fitting = None
        if p < harbor.LAUNCH_POSITIONED:
            origin = lift['start_anchor']
            route = (origin, (origin[0], 19.1), (x, 19.1), (x, y))
            x, y, _ = self._interpolate_route_position(route, smooth(p, 0.0, harbor.LAUNCH_POSITIONED))
            height, state, feed = stowed, 'stowed', 0.0
        elif p < harbor.LAUNCH_SLINGS_DOWN:
            lowered = smooth(p, harbor.LAUNCH_POSITIONED, harbor.LAUNCH_SLINGS_DOWN)
            seat = z - (harbor.LAUNCH_SLACK if haul else 0.0)
            height, state, feed = stowed + (seat - stowed) * lowered, 'open', lowered
            fitting = lowered
        elif p < harbor.LAUNCH_RELEASE:
            tensioned = smooth(p, harbor.LAUNCH_SLINGS_DOWN, harbor.LAUNCH_LIFT)
            height = z - (harbor.LAUNCH_SLACK * (1.0 - tensioned) if haul else 0.0)
            state, feed = 'engaged', 1.0
        elif haul:
            raised = smooth(p, harbor.LAUNCH_RELEASE, 1.0)
            height, state, feed = z + (stowed - z) * raised, 'open', 1.0 - raised
            fitting = feed
        else:
            height = z - harbor.LAUNCH_SLACK * smooth(p, harbor.LAUNCH_RELEASE, 0.98)
            state, feed = 'slack', 1.0
        self.crane_rig.setPos(x, y, self.OPERATING_HEIGHT)
        self._place_lifting_slings(height, kind, state, open_fraction=feed, fitting=fitting)
        if p >= 1.0:
            # Do not winch the empty straps back up through an afloat vessel.
            self.returning_leg = dict(
                position=(x, y),
                holding_slings=not haul,
                stowed_at=t if haul else None,
                height=height,
                kind=kind,
                slipway=bay,
            )
            self.ongoing_lift = None

    def clear_launch_slings(self, bay, vessel_y):
        leg = self.returning_leg
        if (
            leg
            and leg['holding_slings']
            and leg['slipway'] == bay
            and vessel_y < leg['position'][1] - _NavalArchitecture.MODEL_PALETTE[leg['kind']][0] * 0.76 - 0.4
        ):
            leg['holding_slings'] = False
            leg['stowed_at'] = self.elapsed_time + self.SLING_RECOVERY_SECONDS

    def _sync_logistics_activity(self):
        self.delivery_truck = self.scene_root_node.attachNewNode('Supply truck')
        m = _HarborMesh()
        m.add_box(0, 0, 0.49, 1.79, 5.95, 0.35, '425967')
        m.add_box(0, 0.91, 0.84, 2.19, 4.92, 0.24, '938A71')
        add_freight_cab(m, -3.08, -1.34, 2.12, 2.42, 'C5835C')
        add_road_wheels(m, 2.30, (-2.03, 1.55, 2.50), 0.50)
        for side in (-1, 1):
            m.add_box(side * 0.80, -3.10, 0.96, 0.34, 0.06, 0.17, 'F5E1AE')
            m.add_box(side * 0.80, 3.38, 0.82, 0.30, 0.06, 0.15, 'B85D4C')
            m.add_box(side * 1.04, 0.91, 1.03, 0.13, 4.85, 0.15, 'CCB994')
            m.add_box(side * 1.03, -1.47, 0.77, 0.22, 0.39, 0.10, '778886')
        self.unmarked_truck = self.delivery_truck.attachNewNode('Unmarked supplier')
        standard_body = m.attach_mesh(self.unmarked_truck, 'Cab, platform and wheels')
        self.unmarked_truck.hide()
        self.delivery_truck.hide()
        # Use the same carrier identifiers in quotes and at the dock.
        self.supplier_vehicle_models = {}
        for supplier_name, color_value in (('cheap', 'B8774F'), ('fast', 'C69344'), ('reliable', '4B918A')):
            m = _HarborMesh()
            if supplier_name == 'fast':
                add_express_flatbed(m)
            else:
                m.add_box(0, -1.99, 2.416, 1.82, 1.04, 0.040, color_value)
                for side in (-1, 1):
                    m.add_box(side * 1.064, -2.13, 0.88, 0.024, 1.38, 0.24, color_value)
            if supplier_name == 'reliable':
                # Enclosed truck body for certified transport.
                m.add_box(0, 0.91, 1.10, 2.02, 3.93, 1.40, '6A9892')
                for i in range(7):
                    m.add_box(1.022, -0.78 + i * 0.54, 1.18, 0.043, 0.066, 1.19, 'AAD1C0')
                m.add_box(0, 0.91, 2.49, 2.11, 4.01, 0.09, 'DDE0CD')
                for y in (-0.64, 2.40):
                    m.add_box(0, y, 2.58, 2.13, 0.08, 0.038, 'D0B373')
            n = m.attach_mesh(self.delivery_truck, 'Supplier vehicle ' + supplier_name)
            if supplier_name != 'fast':
                standard_body.instanceTo(n)
            n.hide()
            self.supplier_vehicle_models[supplier_name] = n
        self.delivery_forklift = self.harbor_scene.delivery_forklift
        self.forklift_tines = self.harbor_scene.delivery_forklift_tines
        self.forklift_operator = self.harbor_scene._attach_forklift_operator(self.delivery_forklift)
        self.cargo_item = {
            'truck': self.delivery_truck.attachNewNode('Flatbed load'),
            'forklift': self.delivery_forklift.attachNewNode('Pallet on the forks'),
        }
        self.cargo_item['truck'].setPos(0.0, 0.91, 1.08)
        self.cargo_item['forklift'].setY(-self.FORKS_REACH)
        self._park_delivery_forklift()
        self.freight_crane = None
        self.freight_bridle = FreightCraneLift.make_bridle(self.scene_root_node)
        self.pallet_models = []
        pallet = _HarborMesh()
        for x in (-0.48, 0.0, 0.48):
            pallet.add_box(x, 0, 0, 0.14, 0.96, 0.1, '967758')
        pallet.add_box(0, 0, self.PALLET_DECK_OFFSET, 1.17, 1.04, 0.095, 'BA9B71')
        self.vacant_pallet = pallet.attach_mesh(self.scene_root_node, 'Transport platform')
        self.vacant_pallet.detachNode()
        self.engine_rigs = {}
        for resource_key in RESOURCE_INFO:
            batch = NodePath('Palletized ' + resource_key)
            self.vacant_pallet.instanceTo(batch)
            m = _HarborMesh()
            if resource_key in ENGINE_MODELS:
                unit = ENGINE_MODELS[resource_key]
                if unit['fuel'] == 'electric':
                    radius = 0.205 if resource_key == 'engine_electric_60' else 0.245
                    lug_x, lug_ys, lug_z = 0.68 * radius, (-0.28, 0.28), 0.19 + 1.70 * radius
                    mat = '4D8B76' if resource_key == 'engine_electric_60' else '345C6B'
                    m.add_tube((0, -0.40, 0.19 + radius), (0, 0.40, 0.19 + radius), radius, mat, 12)
                    m.add_tube((0, -0.42, 0.19 + radius), (0, -0.30, 0.19 + radius), radius + 0.014, '95B6A9', 12)
                    m.add_box(0, 0, 0.18 + 2 * radius, 0.34, 0.34, 0.14, mat)
                    m.add_box(radius, -0.06, 0.43, 0.11, 0.21, 0.16, 'D89A4D')
                elif unit['fuel'] == 'gasoline':
                    mat = 'DB9F4A' if resource_key == 'engine_outboard_40' else '6EA3A2'
                    width = 0.42 if resource_key == 'engine_outboard_40' else 0.59
                    lug_x, lug_ys, lug_z = width * 0.34, (-0.39, -0.07), 0.56
                    m.add_box(0, -0.23, 0.19, width, 0.51, 0.38, '384950')
                    m.add_box(0, -0.23, 0.47, width + 0.018, 0.52, 0.061, mat)
                    m.add_tube((0, -0.035, 0.35), (0, 0.51, 0.29), 0.11, '788984', 10)
                    m.add_tube((0, 0.50, 0.29), (0, 0.58, 0.30), 0.15, '9BAFAC', 9)
                else:
                    width, background_color, height_value, color_value = {
                        'engine': (0.66, 0.60, 0.38, '4E8A8C'),
                        'engine_medium': (0.86, 0.75, 0.47, '406E84'),
                        'engine_heavy': (1.06, 0.88, 0.59, '344C5C'),
                        'engine_diesel_350': (1.13, 0.97, 0.67, '44667B'),
                        'engine_diesel_650': (1.26, 1.04, 0.73, '4A7886'),
                        'engine_diesel_1000': (1.38, 1.14, 0.83, '754D46'),
                    }[resource_key]
                    lug_x = 0.39 * width
                    lug_ys, lug_z = (-0.36 * background_color, 0.36 * background_color), 0.19 + height_value
                    m.add_box(0, 0, 0.19, width, background_color, height_value, color_value)
                    for y in (-0.31 * background_color, 0, 0.31 * background_color):
                        m.add_tube(
                            (-0.52 * width, y, 0.13 + height_value),
                            (0.52 * width, y, 0.13 + height_value),
                            0.103,
                            '7F9A9B',
                            8,
                        )
                    m.add_tube((0, 0.26, 0.16 + height_value), (0, 0.26, 0.37 + height_value), 0.081, 'BAC1AE', 8)
            elif resource_key in GENERATOR_MODELS:
                model = GENERATOR_MODELS[resource_key]
                grade = (model['power_kw'] - 35) / 64
                length, height = 0.84 + 0.15 * grade, 0.34 + 0.23 * grade
                m.add_box(0, 0, 0.18, 0.92, 1.03, 0.13, '35444A')
                if model['compact']:
                    m.add_box(-0.14, -0.13, 0.31, 0.51, 0.60, height, model['case_color'])
                    m.add_tube((0.15, 0.12, 0.53), (0.15, 0.47, 0.53), 0.16, '728388', 10)
                    m.add_tube((-0.32, -0.12, 0.63), (-0.32, 0.20, 0.69), 0.035, 'A1AFAC', 8)
                else:
                    m.add_box(0, 0, 0.31, 0.83, length, height, model['case_color'])
                    m.add_box(0.435, 0, 0.40, 0.04, 0.63, height * 0.64, '364751')
                    for z in (0.435, 0.50, 0.565):
                        m.add_box(0.454, 0, z, 0.015, 0.56, 0.025, '778B90')
                m.add_box(0, -length / 2, 0.46, 0.14, 0.013, 0.08, 'EBBE68')
            elif resource_key == 'battery':
                for x in (-0.25, 0.25):
                    m.add_box(x, 0, 0.19, 0.43, 0.86, 0.53, '4D6170')
                    m.add_box(x, 0, 0.67, 0.45, 0.89, 0.09, '85ACA0')
                    m.add_box(x, -0.46, 0.40, 0.26, 0.035, 0.14, 'D2AE68')
            elif resource_key in ('aluminium', 'steel'):
                colors = ('92ADB2', 'B8C5C4') if resource_key == 'aluminium' else ('566977', '7B8993')
                for k in range(5):
                    m.add_box(0.02 * (k % 2), 0, 0.19 + k * 0.08, 1.26, 1.81, 0.055, colors[k % 2])
                for y in (-0.52, 0.52):
                    m.add_box(0, y, 0.565, 1.27, 0.067, 0.03, '687C7E')
            elif resource_key == 'wood':
                for layer in range(4):
                    for x in (-0.42, -0.14, 0.14, 0.42):
                        m.add_box(x, 0, 0.19 + layer * 0.10, 0.265, 1.56, 0.085, 'C89563' if layer % 2 else 'A77047')
                for y in (-0.48, 0.48):
                    m.add_box(0, y, 0.58, 1.15, 0.058, 0.032, '546160')
            elif resource_key == 'coatings':
                for x in (-0.28, 0.28):
                    m.add_tube((x, 0, 0.19), (x, 0, 0.72), 0.225, '77918F', 12)
                    m.add_tube((x, 0, 0.41), (x, 0, 0.55), 0.228, 'E7CA9C', 12)
                    m.add_tube((x, 0, 0.71), (x, 0, 0.75), 0.235, '596B69', 12)
            else:
                for x in (-0.255, 0.255):
                    m.add_box(x, 0, 0.19, 0.48, 0.89, 0.61, 'AA8A68' if resource_key == 'composite' else 'B99C75')
                    m.add_box(x, 0, 0.8, 0.062, 0.90, 0.019, 'DBCA9D')
                    m.add_box(x, -0.45, 0.49, 0.205, 0.018, 0.15, 'E3DCC0')
            unit = m.attach_mesh(batch, 'Cargo ' + resource_key)
            self.freight_batches[resource_key] = batch
            if resource_key in ENGINE_MODELS:
                # The hook takes the very unit seen on the pallet, with a bridle fitted to its casing.
                eye_height = lug_z + 0.72
                rig = _HarborMesh()
                for x in (-lug_x, lug_x):
                    for y in lug_ys:
                        rig.add_tube((x, y, lug_z), (0.0, 0.0, eye_height), 0.030, 'E0AF55', 6)
                bridle = rig.attach_mesh(self.scene_root_node, 'Engine lifting bridle')
                bridle.detachNode()
                self.engine_rigs[resource_key] = unit, bridle, eye_height

    def _build_service_actors(self):
        # Both lanes stay clear of the gate, forward cargo road and quay.
        # The western lane stays east of the travel lift's maximum wheel clearance.
        lanes = (
            (
                'West yard forklift',
                (-33.45, 21.85),
                (-33.45, 29.70),
                -0.20,
                ('D78A46', 'F3B757'),
                'fittings',
                4.7,
                self.OPERATING_HEIGHT,
            ),
            (
                'East yard forklift',
                (13.15, self.EAST_SHUTTLE_Y),
                (27.15, self.EAST_SHUTTLE_Y),
                self.EAST_SHUTTLE_BOW,
                ('418E8C', '86BFB5'),
                'electronics',
                5.4,
                self.harbor_scene.WORKSHOP_BASE_Z,
            ),
        )
        self.local_forklifts = tuple(_ForkliftService(self, *lane) for lane in lanes)
        foreground_color = _HarborMesh()
        for _, origin, end_value, *_, elevation in lanes:
            vertical = origin[0] == end_value[0]
            for x, y in (origin, end_value):
                for side in (-1, 1):
                    if vertical:
                        # The west lane straddles the seam between the two quay slabs.
                        z = elevation if side < 0 else self.harbor_scene.WORKSHOP_BASE_Z
                        self.harbor_scene._paint_surface(
                            foreground_color, x + side * 0.87, y, z + 0.003, 0.075, 2.65, 'D7C994'
                        )
                    else:
                        self.harbor_scene._paint_surface(
                            foreground_color, x, y + side * 0.87, elevation + 0.003, 2.65, 0.075, 'D7C994'
                        )
        foreground_color.attach_mesh(self.scene_root_node, 'Traffic lane staging marks')

    def _sync_site_services(self, dt, yard_game):
        if yard_game.weather == 'storm' or yard_game.operation_stop_reason():
            motion_speed = 0.0
        else:
            motion_speed = {'light_rain': 0.72, 'heavy_rain': 0.58}.get(yard_game.climate_on().sky, 1.0)
        yard_staff = getattr(self.harbor_scene.app, 'yard_staff', None)
        nearby_people = (
            tuple(
                (p.x, p.y)
                for p in yard_staff.crew_panel
                if 18.0 < p.y < 33.0 and p.duty_assignment is not None and not p.object_node.isHidden()
            )
            if yard_staff and motion_speed
            else ()
        )
        # Real deliveries use a separate route and still follow their events.
        for service_vehicle, active in zip(self.local_forklifts, self.harbor_scene.shift_scene.sectors):
            activity = 1.0 if active else 0.26
            service_vehicle.update(dt, motion_speed * activity, nearby_people)

    def _prepare_lift_load(self, item_type, e):
        menu_group = self.cargo_item[item_type]
        menu_group.getChildren().detach()
        model_template = self.freight_batches.get(e.get('resource'), self.freight_batches['fittings'])
        if item_type == 'truck':
            supplier = e.get('supplier')
            if supplier in self.supplier_vehicle_models:
                self.unmarked_truck.hide()
            else:
                self.unmarked_truck.show()
            for key, node in self.supplier_vehicle_models.items():
                node.show() if supplier == key else node.hide()
            if not e.get('accepted', e['quantity']):
                menu_group.hide()
                return
            if e.get('_crane_lift'):
                lot = menu_group.attachNewNode('Quayside material sling load')
                model_template.instanceTo(lot)
                menu_group.show()
                return
            # Two full-size pallets fit on the flatbed and inside the certified carrier's box.
            for y in (-0.96, 0.96):
                node = menu_group.attachNewNode('Material lot')
                node.setY(y)
                model_template.instanceTo(node)
        else:
            model_template.instanceTo(menu_group)
            self.forklift_operator.show()
        menu_group.show()

    def _crew_activity_destination(self, e):
        b = e.get('bay', -1)
        if e.get('location') == 'slipway' and b in (0, 1):
            separation_distance = 3.02 + 1.12 * self.harbor_scene.capacity_level_panel('slipway')
            return self.harbor_scene.SLIPWAY_POSITIONS_X[b] + separation_distance, 9.2
        if e['location'] == 'drydock':
            return 36.9, 26.38
        if e.get('location') == 'dock' and 0 <= b < len(self.harbor_scene.BERTH_POSITIONS_X):
            if e.get('resource') in ENGINE_MODELS:
                # The forklift sets the load down at the rail-mounted crane's pickup point.
                target = self._engine_handling_positions(e)
                return target['pickup_reference'][0], target['pickup_reference'][1] + self.FREIGHT_DROP_OFFSET
            if b == MEGA_YARD['fitout_berth'] and self.yard_game.dry_dock_ready:
                project = self.yard_game._job(e['job_id'])
                if project and (project.get('mega_build') or project.get('mega_refit')):
                    return 25.86, self.harbor_scene.MEGA_QUAY[1] + 5.0
            return self.harbor_scene.BERTH_POSITIONS_X[b] - 1.65, 3.68
        return -11.3, 6.22

    def _place_logistics_pallet(self, e, xy, t, heading, *, pallet=None):
        node = pallet if pallet is not None else self.scene_root_node.attachNewNode('Unloaded pallet')
        z = self._cargo_quay_height(*xy)
        node.setPos(*xy, z + self.PALLET_GROUND_OFFSET)
        node.setH(heading)
        if pallet is None:
            model_template = self.freight_batches.get(e.get('resource'), self.freight_batches['fittings'])
            model_template.instanceTo(node)
        if e.get('kind') == 'forklift' and e.get('resource') in ENGINE_MODELS:
            node.setTag('engine-at-destination', str(e['job_id']))
        if e['kind'] == 'truck':
            # Stock already moved off the bay leaves room for the next receipt.
            issues = self.transfer_queues['forklift']
            for receipt_id, (receipt, old_pallet) in list(self.received_pallets.items()):
                if not any(self._matches_receipt(receipt, issue) for issue in issues):
                    old_pallet.hide()
                    del self.received_pallets[receipt_id]
            node.setPythonTag('receipt_id', e['id'])
            self.received_pallets[e['id']] = (e, node)
        self.pallet_models.append((node, t + 9.0 if e['kind'] == 'truck' else t + 6.0))

    @staticmethod
    def _matches_receipt(receipt, issue):
        return (
            receipt['id'] < issue['id']
            and receipt['day'] == issue['day']
            and receipt['resource'] == issue['resource']
            and receipt['job_id'] in (0, issue['job_id'])
            and receipt.get('accepted', receipt['quantity']) > 0
        )

    def _forklift_pickup(self, issue):
        for receipt_id, (receipt, pallet) in self.received_pallets.items():
            if self._matches_receipt(receipt, issue):
                issue['_pickup_receipt'] = receipt_id
                return pallet.getX(), pallet.getY()
        return self.FREIGHT_STAGING

    def _park_delivery_forklift(self):
        self.delivery_forklift.show()
        self.delivery_forklift.setPos(*self.FORKLIFT_PARK, self.OPERATING_HEIGHT)
        self.delivery_forklift.setH(self.FORKLIFT_PARK_HEADING)
        self.forklift_operator.hide()
        self._set_forklift_load_height(self.PALLET_GROUND_OFFSET)

    def _set_forklift_load_height(self, height):
        self.cargo_item['forklift'].setZ(height)
        self.forklift_tines.setZ(height + self.PALLET_DECK_OFFSET - self.harbor_scene.FORKLIFT_TINE_HEIGHT)

    def _forklift_route(self, issue):
        destination = self._crew_activity_destination(issue)
        x, y = self._forklift_pickup(issue)
        exit_x, exit_y = self.FORKLIFT_EXIT
        crane_landing = math.dist((x, y), FreightCraneLift.LANDING) < 0.02
        if crane_landing:
            exit_x = x
        reach = self.FORKS_REACH / math.hypot(exit_x - x, exit_y - y)
        chassis = x - (exit_x - x) * reach, y - (exit_y - y) * reach
        common = (chassis, (exit_x, exit_y))
        if crane_landing:
            # Approach along the waterside of the steel stacks, facing the deposited pallet.
            issue['_approach_route'] = (self.FORKLIFT_PARK, (11.8, 3.98), (x, 3.75), chassis)
        if issue['location'] == 'drydock':
            route = (*common, (29.1, exit_y), (29.1, 26.38))
        else:
            route = (*common, (destination[0], exit_y))
        # A longer fork carriage must still set each pallet on its original crane or ground pickup point.
        entry = route[-1]
        offset = (self.FORKS_REACH - self.FREIGHT_DROP_OFFSET) / math.dist(entry, destination)
        stop = tuple(end + (start - end) * offset for start, end in zip(entry, destination))
        return (*route, stop)

    def _forklift_cargo_position(self, x, y, heading):
        rad = math.radians(heading)
        return x + math.sin(rad) * self.FORKS_REACH, y - math.cos(rad) * self.FORKS_REACH

    def _can_use_freight_crane(self, event):
        g = self.yard_game
        # Keep the long lift for a clear receiving lane. Bulk day advances must drain promptly.
        if (
            g is None
            or self.transfer_queues['truck']
            or len(self.transfer_queues['forklift']) > 1
            or event.get('supplier') not in ('cheap', 'fast')
            or event.get('resource') not in ('steel', 'aluminium', 'wood')
            or not event.get('accepted', event['quantity'])
            or self.ongoing_lift
            or self.ongoing_engine_lift
            or self.engine_lift_queue
        ):
            return False
        vessel_scene = getattr(self.harbor_scene.app, 'vessel_scene', None)
        return not (vessel_scene and vessel_scene.worker_or_item_order) and not self.harbor_scene.quay_crane_stopped(g)

    def _animate_delivery_vehicles(self, t, dt=0.0, *, playing=True):
        forklift_queue = self.transfer_queues['forklift']
        staged_pickup = forklift_queue and any(
            self._matches_receipt(receipt, forklift_queue[0]) for receipt, _ in self.received_pallets.values()
        )
        vehicle_order = ('forklift', 'truck') if staged_pickup else ('truck', 'forklift')
        for variant_kind in vehicle_order:
            work_queue = self.transfer_queues[variant_kind]
            e = self.current_freight[variant_kind]
            if not playing:
                if e is not None:
                    self.first_value[variant_kind] += dt
                continue
            if self.harbor_scene.fire_response.road_reserved:
                if e is not None:
                    self.first_value[variant_kind] += dt
                    service_vehicle = self.delivery_truck if variant_kind == 'truck' else self.delivery_forklift
                    # A stopped crane truck is already clear of the emergency access road.
                    if not (
                        variant_kind == 'truck'
                        and self.freight_crane
                        and FreightCraneLift.ARRIVE <= t - self.first_value['truck'] <= FreightCraneLift.CLEAR
                    ):
                        service_vehicle.hide()
                continue
            if e is None and work_queue:
                other = 'forklift' if variant_kind == 'truck' else 'truck'
                # Both routes use the loading bay and its narrow approach.
                if self.current_freight[other] is not None:
                    continue
                if variant_kind == 'forklift':
                    upcoming = (self.current_freight['truck'], *self.transfer_queues['truck'])
                    if any(
                        receipt and not receipt.get('_unloaded') and self._matches_receipt(receipt, work_queue[0])
                        for receipt in upcoming
                    ):
                        continue
                e = work_queue.pop(0)
                e['_unloaded'] = False
                self.current_freight[variant_kind] = e
                self.first_value[variant_kind] = t
                # A large queue speeds up trips while keeping movements in order.
                e['_transfer_duration'] = (11.6 if variant_kind == 'truck' else 9.5) / min(
                    2.6, 1.0 + 0.21 * len(work_queue)
                )
                if variant_kind == 'truck' and self._can_use_freight_crane(e):
                    e['_crane_lift'] = True
                    e['_transfer_duration'] = FreightCraneLift.LEAVE
                self._prepare_lift_load(variant_kind, e)
                if e.get('_crane_lift'):
                    self.freight_crane = FreightCraneLift(self, e)
                if variant_kind == 'forklift':
                    e['_route'] = self._forklift_route(e)
            if e is None:
                continue
            p = (t - self.first_value[variant_kind]) / e['_transfer_duration']
            if variant_kind == 'truck':
                service_vehicle = self.delivery_truck
                service_vehicle.show()
                entrance_road_position = self.harbor_scene.ENTRANCE_ROAD_X
                # Stay on the seaward road beside the upgraded receiving platform.
                stop = FreightCraneLift.TRUCK_STOP if self.freight_crane else (12.65, 8.5)
                route = (
                    (entrance_road_position, self.harbor_scene.SERVICE_ROAD_Y - 1.7),
                    (entrance_road_position, 11.40),
                    (28.35, stop[1]),
                    stop,
                )
                if self.freight_crane:
                    if not self.freight_crane.cleared and self.harbor_scene.quay_crane_stopped(self.yard_game):
                        self.first_value['truck'] += dt
                    seconds = t - self.first_value['truck']
                    self.freight_crane.update(seconds, t)
                    p = self.freight_crane.truck_progress(seconds)
            else:
                service_vehicle = self.delivery_forklift
                service_vehicle.show()
                route = e['_route']
                if p >= 0.10 and (receipt := self.received_pallets.pop(e.pop('_pickup_receipt', None), None)):
                    receipt[1].hide()
            if variant_kind == 'forklift' and p < 0.10:
                self.cargo_item['forklift'].hide()
                approach = self.harbor_scene._ease_motion(p, 0.0, 0.10)
                approach_route = e.get('_approach_route', (self.FORKLIFT_PARK, route[0]))
                x, y, h = self._freight_route_pose(approach_route, approach, 'forklift')
            elif p < 0.43:
                if variant_kind == 'forklift':
                    self.cargo_item['forklift'].show()
                    progress = (p - 0.10) / 0.33
                else:
                    progress = p / 0.43
                x, y, h = self._freight_route_pose(route, progress, variant_kind)
            elif p < 0.58:
                x, y, h = self._freight_route_pose(route, 1.0, variant_kind)
                if p >= 0.49 and not e['_unloaded']:
                    e['_unloaded'] = True
                    self.cargo_item[variant_kind].hide()
                    if variant_kind != 'truck' or e.get('accepted', e['quantity']):
                        if variant_kind == 'truck':
                            self._place_logistics_pallet(e, self.FREIGHT_STAGING, t, self.FORKLIFT_PARK_HEADING)
                        else:
                            self._place_logistics_pallet(e, self._forklift_cargo_position(x, y, h), t, h)
            elif p < 1:
                return_route = tuple(reversed(route))
                if variant_kind == 'forklift':
                    return_route += tuple(reversed(e.get('_approach_route', (self.FORKLIFT_PARK, route[0]))[:-1]))
                x, y, h = self._freight_route_pose(return_route, (p - 0.58) / 0.42, variant_kind)
                # Reverse out of the unloading lane while keeping the cab or forks aligned.
                h += 180.0
                if variant_kind == 'forklift':
                    rotation = (self.FORKLIFT_PARK_HEADING - h + 180.0) % 360.0 - 180.0
                    h += rotation * self.harbor_scene._ease_motion(p, 0.92, 1.0)
            else:
                self.current_freight[variant_kind] = None
                if variant_kind == 'truck':
                    self.freight_crane = None
                    self.delivery_truck.hide()
                else:
                    self._park_delivery_forklift()
                self.cargo_item[variant_kind].hide()
                continue
            if variant_kind == 'truck':
                label_projection = 1.95 * math.cos(math.radians(h))
                front_edge = self.harbor_scene.road_elevation(y - label_projection)
                rear_section = self.harbor_scene.road_elevation(y + label_projection)
                elevation = (front_edge + rear_section) * 0.5
                service_vehicle.setP(math.degrees(math.atan2(rear_section - front_edge, 3.9)))
            else:
                elevation = self._cargo_quay_height(x, y)
                ease = self.harbor_scene._ease_motion
                lower = ease(p, 0.43, 0.49)
                height = self.PALLET_GROUND_OFFSET + 0.158 * ease(p, 0.10, 0.165) * (1.0 - lower)
                if 0.43 <= p < 0.58:
                    height += lower * (self._cargo_quay_height(*self._forklift_cargo_position(x, y, h)) - elevation)
                self._set_forklift_load_height(height)
            service_vehicle.setPos(x, y, elevation)
            service_vehicle.setH(h)
        if not playing or self.harbor_scene.fire_response.road_reserved:
            if dt and self.pallet_models:
                self.pallet_models[:] = [(node, end + dt) for node, end in self.pallet_models]
            return
        for node, end_value in self.pallet_models[:]:
            if t >= end_value:
                lift = self.ongoing_engine_lift
                if lift and lift['pickup_pallet'] == node and lift['animation_time'] < 3.2:
                    continue
                receipt_id = node.getPythonTag('receipt_id')
                receipt = self.received_pallets.get(receipt_id)
                active_issue = self.current_freight['forklift']
                if receipt and (
                    (active_issue and receipt_id == active_issue.get('_pickup_receipt'))
                    or any(self._matches_receipt(receipt[0], issue) for issue in forklift_queue)
                ):
                    continue
                self.received_pallets.pop(receipt_id, None)
                node.removeNode()
                self.pallet_models.remove((node, end_value))

    def _build_emission_plumes(self):
        # A radial gradient uses vertex colors so the water retains the
        # pollution overlay position and size on GPUs without shader support.
        rng = random.Random(85433)
        for key, (cx, cy, rx, ry) in self.source_items.items():
            menu_group = self.harbor_scene.waterline_frame.attachNewNode('Local pollution · ' + key)
            data = GeomVertexData('Surface concentration', GeomVertexFormat.getV3c4(), Geom.UHStatic)
            pos = GeomVertexWriter(data, 'vertex')
            color_value = GeomVertexWriter(data, 'color')
            prim = GeomTriangles(Geom.UHStatic)
            sectors = 36
            profile = [rng.uniform(0.85, 1.12) for _ in range(sectors)]
            for j, (radius, alpha_channel) in enumerate(
                ((0.001, 0.93), (0.24, 0.85), (0.53, 0.60), (0.78, 0.25), (1.0, 0.0))
            ):
                for k in range(sectors):
                    a = k * math.tau / sectors
                    dx = rx * radius * profile[k] * math.cos(a)
                    dy = ry * radius * profile[k] * math.sin(a)
                    pos.addData3f(dx, dy + 0.12 * dx, 0.041 + j * 0.0006)
                    color_value.addData4f(0.12 + 0.015 * j, 0.19 + 0.017 * j, 0.15 + 0.02 * j, alpha_channel)
                if j:
                    for k in range(sectors):
                        a0 = (j - 1) * sectors + k
                        a1 = (j - 1) * sectors + (k + 1) % sectors
                        prim.addVertices(a0, a0 + sectors, a1 + sectors)
                        prim.addVertices(a0, a1 + sectors, a1)
            geom = Geom(data)
            geom.addPrimitive(prim)
            gn = GeomNode('Tidal dispersion')
            gn.addGeom(geom)
            menu_group.attachNewNode(gn)
            m = _HarborMesh()
            for _ in range(23):
                u, v = rng.uniform(-0.72, 0.72), rng.uniform(-0.6, 0.60)
                if u * u + v * v > 0.55:
                    continue
                x, y = u * rx, v * ry
                width = rng.uniform(0.5, 2.0)
                points = [
                    (x - width, y, 0.061),
                    (x - 0.17 * width, y - 0.11, 0.061),
                    (x + width, y + 0.19, 0.061),
                    (x + 0.08 * width, y + 0.10, 0.061),
                ]
                m.face(points, rng.choice(('555B4A', '73705B', '697269', '415447')))
            m.attach_mesh(menu_group, 'Floating slick and debris')
            menu_group.setTransparency(TransparencyAttrib.MAlpha)
            menu_group.setLightOff(2)
            menu_group.setDepthWrite(False)
            menu_group.setPos(cx, cy, 0)
            menu_group.hide()
            self.pollution_patches[key] = menu_group
        self.harbor_scene.waste_water_nodes = list(self.pollution_patches.values())

    def refresh_scene(self, t, dt, yard_game, *, playing=True):
        self.elapsed_time = t
        self._sync_capacity_upgrades(yard_game)
        event_history = yard_game.yard_events
        if self.yard_game is not yard_game:
            self.yard_game = yard_game
            self.cancel_lift_animation()
            self.last_event_marker = event_history[-1]['id'] if event_history else 0
            if self.freight_crane and self.freight_crane.attached and not self.freight_crane.event['_unloaded']:
                self.freight_crane.pallet.removeNode()
            self.freight_crane = None
            self.engine_lift_queue.clear()
            self.ongoing_engine_lift = None
            self.suspended_engine.hide()
            for kind in self.transfer_queues:
                self.transfer_queues[kind].clear()
                self.current_freight[kind] = None
                self.cargo_item[kind].hide()
            self.delivery_truck.hide()
            self._park_delivery_forklift()
            for service_vehicle in self.local_forklifts:
                service_vehicle.animation_phase = service_vehicle.phase_offset
            for node, _ in self.pallet_models:
                node.removeNode()
            self.pallet_models.clear()
            self.received_pallets.clear()
        elif event_history and event_history[-1]['id'] > self.last_event_marker:
            for e in event_history:
                if e['id'] <= self.last_event_marker:
                    continue
                if e['kind'] in self.transfer_queues:
                    self.transfer_queues[e['kind']].append(dict(e))
                elif e['kind'] == 'engine' and e['location'] == 'dock':
                    self.engine_lift_queue.append(dict(e))
            self.last_event_marker = event_history[-1]['id']
        self._animate_delivery_vehicles(t, dt, playing=playing)
        self._sync_site_services(dt, yard_game)
        self._animate_lift(t)
        self._animate_engine_installation(t, dt)
        anchor_point = (self.crane_rig.getX(), self.crane_rig.getY())
        if self.previous_crane_selection is not None:
            dx = anchor_point[0] - self.previous_crane_selection[0]
            dy = anchor_point[1] - self.previous_crane_selection[1]
            distance = math.hypot(dx, dy)
            if distance > 0.0001:
                self.wheel_angle = (self.wheel_angle + math.degrees(distance / 0.65)) % 360.0
                direction_vector = math.degrees(math.atan2(dx, -dy))
                for axis, wheel_model in self.wheel_sets:
                    axis.setH(direction_vector)
                    wheel_model.setP(self.wheel_angle)
        self.previous_crane_selection = anchor_point
        water_flow = self.harbor_scene.tidal_drift
        for i, (key, node) in enumerate(self.pollution_patches.items()):
            if key in self.YARD_DISTRICTS:
                field_value = yard_game.zones[key] * (0.5 if key == 'berths' else 1.0)
            else:
                field_value = yard_game.dock_pollution[int(key[-1])]
            p = max(0.0, min(1.0, field_value / 100.0))
            if p <= 0.002:
                node.hide()
                continue
            node.show()
            node.setAlphaScale((p**0.82) * 0.85)
            cx, cy, _, _ = self.source_items[key]
            node.setPos(cx + water_flow * (1.6 + 0.77 * math.sin(0.15 * t + i)), cy + 0.63 * math.cos(0.12 * t + i), 0)
            node.setScale(0.72 + 0.28 * p, 0.70 + 0.30 * p, 1.0)

    def _build_engine_assembly(self):
        self.engine_lift_queue = []
        self.ongoing_engine_lift = None
        self.suspended_engine = self.scene_root_node.attachNewNode('Propulsion unit under assembly')
        self.suspended_engine.hide()

    def _cargo_quay_height(self, x, y):
        if getattr(self.yard_game, 'dry_dock_ready', False):
            if abs(x - 25.86) < 1.32:
                return self.OPERATING_HEIGHT + (0.815 - self.OPERATING_HEIGHT) * self.harbor_scene._ease_motion(
                    -y, -2.0, 0.0
                )
            if x > 33.4 and abs(y - 26.38) < 2.10:
                return self.OPERATING_HEIGHT + (0.745 - self.OPERATING_HEIGHT) * self.harbor_scene._ease_motion(
                    x, 33.4, 36.8
                )
        return self.OPERATING_HEIGHT

    def _mega_quay_motor(self, o, p):
        # The small fitting crane handles engines only. It has no hull sling.
        cable = self.harbor_scene.mega_quay_cable
        if p >= 0.94:
            cable.hide()
            self.suspended_engine.hide()
            return
        u = self.harbor_scene._ease_motion
        dx, dy = o['target_anchor']
        x = 25.86 + (dx - 25.86) * u(p, 0.36, 0.61)
        floor = self._cargo_quay_height(*o['pickup_reference']) + self.PALLET_GROUND_OFFSET
        height = floor + (9.03 - floor) * u(p, 0.04, 0.35) + (o['lift_height'] - 9.03) * u(p, 0.61, 0.88)
        cable.setPos(x, dy, 19.74)
        cable.setSz(max(0.25, 19.74 - height - o['eye_height']))
        cable.show()
        self.engine_lifting_slings.show()
        self.suspended_engine.setPos(x, dy, height)
        self.suspended_engine.show()

    def _engine_handling_positions(self, e):
        assigned_job = next((j for j in self.yard_game.jobs if j['id'] == e['job_id']), None)
        kind = assigned_job['type'] if assigned_job else 'service'
        scale = _NavalArchitecture.MODEL_PALETTE[kind][0] / 10
        if (
            assigned_job
            and assigned_job.get('mega_build')
            and assigned_job['bay'] == 3
            and hasattr(self.harbor_scene, 'mega_quay_cable')
        ):
            px, py, z = self.harbor_scene.job_position(assigned_job)
            y_motor = py + 0.95 * scale
            return dict(
                mega_quay=True,
                target_anchor=(px, y_motor),
                pickup_reference=(25.86, y_motor),
                lift_height=z + 0.85 * scale,
            )
        px, py, z = self.harbor_scene.bay_position(e['bay'])
        # Center the visible engine block 0.95 units aft.
        final_y_coordinate = py + 0.95 * scale
        radius = self.harbor_scene.crane_boom_reach
        final_heading = math.acos(max(-1.0, min(1.0, (4.15 - final_y_coordinate) / radius)))
        base = px - radius * math.sin(final_heading)
        initial_heading = math.radians(86.0)
        pickup = (base + radius * math.sin(initial_heading), 4.15 - radius * math.cos(initial_heading))
        return {
            'base': base,
            'h0': 86.0,
            'h1': math.degrees(final_heading),
            'pickup_reference': pickup,
            'lift_height': z + 0.85 * scale,
            'target_anchor': (px, final_y_coordinate),
        }

    def _animate_engine_installation(self, t, dt):
        vessel_scene = getattr(self.harbor_scene.app, 'vessel_scene', None)
        is_launch = self.ongoing_lift is not None or bool(vessel_scene and vessel_scene.worker_or_item_order)
        # The two operations share a daily booking. A launch already underway
        # keeps animation priority when the player advances several days.
        if self.ongoing_engine_lift is None:
            self.suspended_engine.hide()
            # A committed supply lift finishes and clears its hook before the next engine booking.
            if self.freight_crane and not self.freight_crane.cleared:
                return
            while self.engine_lift_queue:
                e = self.engine_lift_queue[0]
                j = next(
                    (
                        j
                        for j in self.yard_game.jobs
                        if j['id'] == e['job_id'] and j['location'] == 'dock' and j['bay'] == e['bay']
                    ),
                    None,
                )
                if not j:
                    self.engine_lift_queue.pop(0)
                    continue
                deliveries = self.transfer_queues['forklift'] + [self.current_freight['forklift']]
                pending = any(
                    v is not None
                    and v['id'] < e['id']
                    and v['job_id'] == e['job_id']
                    and v['resource'] in ENGINE_MODELS
                    and not v.get('_unloaded')
                    for v in deliveries
                )
                moving = vessel_scene and (
                    vessel_scene.is_launching(j['id']) or vessel_scene.refit_transfers.owns(j['id'])
                )
                if is_launch or pending or moving:
                    return
                self.engine_lift_queue.pop(0)
                # Leave the pallet on the quay when the hoist takes the engine's weight.
                number = 1
                crane = self.harbor_scene.quay_crane_models[number]
                targets = self._engine_handling_positions(e)
                pallet = None
                for node, _ in self.pallet_models:
                    if node.getTag('engine-at-destination') == str(j['id']):
                        pallet = node
                        node.getChildren().detach()
                        self.vacant_pallet.instanceTo(node)
                        node.clearTag('engine-at-destination')
                if pallet is None:
                    # Loaded campaigns may start after the delivery vehicle has left.
                    px, py = targets['pickup_reference']
                    pallet = self.scene_root_node.attachNewNode('Engine pickup pallet')
                    pallet.setPos(px, py, self._cargo_quay_height(px, py) + self.PALLET_GROUND_OFFSET)
                    self.vacant_pallet.instanceTo(pallet)
                    self.pallet_models.append((pallet, t + 6.0))
                key = e.get('resource')
                if key not in self.engine_rigs:
                    key = self.yard_game.propulsion_kit(j)[0] or 'engine'
                unit, rig, eye = self.engine_rigs[key]
                self.suspended_engine.getChildren().detach()
                unit.instanceTo(self.suspended_engine)
                self.engine_lifting_slings = rig.instanceTo(self.suspended_engine)
                self.suspended_engine.setH(pallet.getH(self.scene_root_node))
                targets['eye_height'] = eye
                self.ongoing_engine_lift = dict(
                    lift_event=e,
                    engine_targets=targets,
                    animation_time=0.0,
                    pickup_pallet=pallet,
                    crane_number=number,
                    base0=crane['pos'],
                    h0=crane['pivot'].getH(),
                )
                break
        a = self.ongoing_engine_lift
        if a is None:
            return
        jid = a['lift_event']['job_id']
        number = a['crane_number']
        crane = self.harbor_scene.quay_crane_models[number]
        if not any(
            j['id'] == jid and j['location'] == 'dock' and j['bay'] == a['lift_event']['bay']
            for j in self.yard_game.jobs
        ):
            if a['engine_targets'].get('mega_quay'):
                self.harbor_scene.mega_quay_cable.hide()
            self.suspended_engine.hide()
            self.ongoing_engine_lift = None
            return
        if is_launch:
            self.suspended_engine.hide()
            if a['engine_targets'].get('mega_quay'):
                self.harbor_scene.mega_quay_cable.hide()
            return
        a['animation_time'] += max(0.0, dt)
        p = min(1.0, a['animation_time'] / 7.8)
        o = a['engine_targets']
        if o.get('mega_quay'):
            self._mega_quay_motor(o, p)
            if p >= 1.0:
                self.ongoing_engine_lift = None
            return
        muted_color = self.harbor_scene._ease_motion
        approach_phase = muted_color(p, 0, 0.23)
        base_x_coordinate = a['base0'] + (o['base'] - a['base0']) * approach_phase
        h = a['h0'] + (o['h0'] - a['h0']) * approach_phase + (o['h1'] - o['h0']) * muted_color(p, 0.40, 0.70)
        floor = self._cargo_quay_height(*o['pickup_reference']) + self.PALLET_GROUND_OFFSET
        height = (
            floor + (5.1 - floor) * muted_color(p, 0.23, 0.4) + (o['lift_height'] - 5.1) * muted_color(p, 0.70, 0.91)
        )
        release_fraction = muted_color(p, 0.91, 1.0)
        hook_z_coordinate = height + o['eye_height'] + 0.45
        # Lower the empty hook from above, then guide the engine into its cradle.
        hook_z_coordinate += 4.9 * (1 - approach_phase) + 5.3 * release_fraction
        self.harbor_scene._set_crane_pose(crane, base_x_coordinate, h, 16.83 - hook_z_coordinate)
        if p < 0.91:
            self.suspended_engine.show()
            if p < 0.23:
                x, y = o['pickup_reference']
                self.engine_lifting_slings.hide()
            else:
                rad = math.radians(h)
                x = base_x_coordinate + self.harbor_scene.crane_boom_reach * math.sin(rad)
                y = 4.15 - self.harbor_scene.crane_boom_reach * math.cos(rad)
                self.engine_lifting_slings.show()
            self.suspended_engine.setPos(x, y, height)
        else:
            self.suspended_engine.hide()
        if p >= 1.0:
            self.ongoing_engine_lift = None
