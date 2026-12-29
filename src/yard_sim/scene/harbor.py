"""Harbor rendering for the 3D harbor."""

import math
import random
from functools import cached_property

from panda3d.core import (
    AmbientLight,
    CardMaker,
    DirectionalLight,
    Fog,
    TextNode,
    TransparencyAttrib,
)

from yard_sim import SHIPYARD_NAME
from yard_sim.catalogs.facilities import FLAGSHIP_BUILD_TYPE, MEGA_YARD
from yard_sim.catalogs.scheduling import CRANE_SHIFT_START
from yard_sim.catalogs.vessels import MOTORLESS_BOATS, SAILING_DINGHIES
from yard_sim.resources import localized_text
from yard_sim.scene.air_traffic import AirTraffic
from yard_sim.scene.construction import _FacilityConstructionScene
from yard_sim.scene.dolphins import DolphinVisits
from yard_sim.scene.facility_lighting import FacilityLighting
from yard_sim.scene.fenders import add_rubber_fender
from yard_sim.scene.geometry import _harbor_color, _HarborMesh
from yard_sim.scene.harbor_cranes import _HarborCranes
from yard_sim.scene.harbor_defences import _HarborDefences
from yard_sim.scene.harbor_drydock import _HarborDryDock
from yard_sim.scene.harbor_landscape import _HarborLandscape
from yard_sim.scene.harbor_launch import _HarborLaunch
from yard_sim.scene.harbor_security import _HarborSecurity
from yard_sim.scene.harbor_support import _HarborSupport
from yard_sim.scene.harbor_sustainability import _HarborSustainability
from yard_sim.scene.harbor_water import _HarborWater
from yard_sim.scene.harbor_workshops import _HarborWorkshops
from yard_sim.scene.lighting import _ShiftLighting
from yard_sim.scene.marine_lights import MarineNavigationLights
from yard_sim.scene.perimeter_planting import PerimeterPlanting
from yard_sim.scene.pier_lighting import PierLighting
from yard_sim.scene.quayside import QuayOperations
from yard_sim.scene.road_traffic import RoadTraffic
from yard_sim.scene.seagulls import SeagullFlights
from yard_sim.scene.service_yard import _ServiceYardScene
from yard_sim.scene.vessel_design import _NavalArchitecture
from yard_sim.scene.weather_effects import HarborWeatherEffects
from yard_sim.scene.workshop_doors import WorkshopDoors
from yard_sim.scene.workyard_lighting import WorkyardLighting
from yard_sim.tides import SPRING_PEAK_RATE


class HarborScene(
    _HarborDryDock,
    _HarborLaunch,
    _HarborDefences,
    _HarborWater,
    _HarborLandscape,
    _HarborWorkshops,
    _HarborCranes,
    _HarborSupport,
    _HarborSustainability,
    _HarborSecurity,
):
    "Atlantic shipyard with gantry cranes, workshops, and four building positions."

    MAIN_WORKSHOP_FOOTPRINT = (-17.0, 15.0, 15.8, 10.0, 5.0)
    BUILDING_BOUNDS = {
        'workshop': ((-17, 15), (8.0, 5.0), 7.1),
        'inventory': ((4, 19), (7.9, 4.8), 7.5),
        'administration': ((24.81, 15.77), (3.15, 2.54), 10.52),
    }
    QUAY_CROSSINGS = (-28.25, -1.05, 26.7)
    WORKSHOP_BASE_Z = 1.67
    PITCHED_WORKSHOP_ROOF = (0.05, 1.36, 0.30)
    CNC_ANNEX_ROOF = (-3.45, 2.30, 3.56, 4.95)
    BERTH_POSITIONS_X = (-20, -7, 6, 19)
    ENTRANCE_ROAD_X = 30.98
    ROAD_RAMP_START_Y = 31.70
    ROAD_RAMP_END_Y = 35.55
    SERVICE_ROAD_Y = 52.95
    PUBLIC_ROAD_Y = 57.85
    STAFF_GATE_X = 15.0
    SECURITY_GATE_Y = 48.42
    SECURITY_PEDESTRIAN_X = 27.72
    CHECKPOINT_CAMERA_Y = SECURITY_GATE_Y - 0.96
    SECURITY_WEST_EDGE = -61.19
    SECURITY_UTILITY_EDGE = 51.0
    SECURITY_DRYDOCK_EDGE = 56.6
    SHORE_GROUND_HEIGHT = 1.055
    ACCESS_ROAD_HEIGHT = 1.705
    MUSTER_GROUPS = ((11.85, 6), (20.05, 3))
    MUSTER_FRONT = 3.32
    MUSTER_ROWS = 4
    MUSTER_STEP = 0.82

    PONTOON_END_DEPTHS = (-13.15, -23.85, -36.25)
    BERTH_CENTER_DEPTHS = (-7.0, -11.6, -17.4)
    PONTOON_LATERAL_OFFSETS = (4.15, 5.18, 6.15)
    LAUNCH_WATER_DEPTHS = (-9.0, -18.4, -28.0)
    CRADLE_CENTER_HEIGHTS = (3.15, 3.74, 4.64)
    BERTH_ELEVATIONS = (1.0, 1.35, 1.65)
    PLATFORM_FRONT_EDGES = (2.03, -4.8, -9.35)
    QUAY_CRANE_REACH = (11.56, 16.0, 23.0)
    GANTRY_DIMENSION_SCALES = ((1.0, 1.0, 1.0), (1.23, 1.26, 1.28), (1.53, 1.50, 1.62))

    def capacity_level_panel(self, key):
        if key == 'dock' and self.previous_berth_state is not None:
            return self.previous_berth_state[1]
        if key in ('slipway', 'launch_crane'):
            operations = getattr(self, 'operations_panel', None)
            if (
                operations is not None
                and operations.yard_game is self.app.game
                and operations.previous_capacity is not None
            ):
                index = 0 if key == 'slipway' else 1
                return operations.previous_capacity[index]
        return self.app.game.yard_capacity_levels[key]

    def bay_position(self, index, *, dock_level=None):
        level = self.capacity_level_panel('dock') if dock_level is None else dock_level
        return self.BERTH_POSITIONS_X[index], self.BERTH_CENTER_DEPTHS[level], 0.25

    def pontoon_x(self, index, *, dock_level=None):
        level = self.capacity_level_panel('dock') if dock_level is None else dock_level
        return self.BERTH_POSITIONS_X[index] - self.PONTOON_LATERAL_OFFSETS[level]

    DRY_DOCK_X = 47.0
    DRY_DOCK_Y = -3.0
    # Keep the widest outfitting hull between the pier fenders and the basin wall.
    MEGA_QUAY = (33.0, -35.0, 0.25)
    DEEP_PIER_X = 25.86
    DEEP_PIER_END_Y = -53.9
    DEEP_PIER_GANTRY_Y = (-33.2, -28.4)
    DEEP_PIER_BOLLARD_Y = range(-51, 2, 5)
    DRY_DOCK_GATE_Y = -34.8
    DRY_DOCK_FLOOR = -4.95
    DRY_DOCK_BLOCK_TOP = -3.76
    SEA_SURFACE_Z = -0.014
    DRY_DOCK_SEA_LEVEL = SEA_SURFACE_Z
    # The compact quay has an exaggerated horizontal scale. Limit vertical
    # movement to the freeboard represented by the existing berth models.
    REFERENCE_TIDE_METRES = 2.0
    TIDE_SCENE_SCALE = 0.42
    tidal_drift = 0.0
    tide_offset = 0.0
    # Inbound vessels head towards +Y. The IALA A port hand is west (−X).
    BERTH_ENTRANCE_Y = -16.3
    PORT_MARK = 'B4483D'
    STARBOARD_MARK = '24815D'
    # Every inbound track keeps the red mark to port, so it sits clear west of Berth 01.
    ENTRANCE_PORT_X = BERTH_POSITIONS_X[0] - 8.5
    DRY_DOCK_ENTRANCE_Y = -109.5
    # With the dry dock the harbor mouth moves out to the detached arm. One gate
    # then spans every berth, the deep berth and the dry-dock approach, and the
    # departure tugs let go between its marks.
    DRY_DOCK_ENTRANCE_BUOYS = (
        (ENTRANCE_PORT_X, DRY_DOCK_ENTRANCE_Y, PORT_MARK),
        (44.0, DRY_DOCK_ENTRANCE_Y, STARBOARD_MARK),
    )

    @classmethod
    def drydock_position(cls, item_type=None):
        kind = item_type or FLAGSHIP_BUILD_TYPE
        scale = _NavalArchitecture.MODEL_PALETTE[kind][0] / 10.0
        z = cls.DRY_DOCK_BLOCK_TOP - scale * _NavalArchitecture.keel_height(kind)
        return cls.DRY_DOCK_X, cls.DRY_DOCK_Y, z

    @staticmethod
    def berth_site(job, bay):
        if bay == MEGA_YARD['fitout_berth'] and (job.get('mega_build') or job.get('mega_refit')):
            return 'deep_berth'
        return 'dock'

    def job_position(self, job, *, dock_level=None):
        if job['location'] == 'drydock':
            return self.drydock_position(job['type'])
        if job['location'] == 'slipway':
            return self.cradle_position(job['bay'])
        if self.berth_site(job, job['bay']) == 'deep_berth':
            return self.MEGA_QUAY
        x, y, z = self.bay_position(job['bay'], dock_level=dock_level)
        if job['type'] == 'canoe_3':
            # Moor beside the piled berth. The standard berth center has
            # several meters of clearance for boats much wider than the canoe.
            return self.pontoon_x(job['bay'], dock_level=dock_level) + 1.29, y, 0.115
        if job['type'] in MOTORLESS_BOATS:
            z = 0.1 if job['type'] in SAILING_DINGHIES else 0.055
        return x, y, z

    @cached_property
    def work_lighting(self):
        return WorkyardLighting(self)

    @cached_property
    def facility_lighting(self):
        return FacilityLighting(self)

    def __init__(self, app):
        self.app = app
        self.sign_font = app.ui_fonts[1]
        self.scene_root_node = app.render.attachNewNode(SHIPYARD_NAME)
        self.waterline_frame = self.scene_root_node.attachNewNode('Tidal waterline')
        self.rng = random.Random(6417)
        self.workshop_doors = WorkshopDoors(self)
        self._storm_glow = 0.0
        self.previous_berth_state = None
        self._berth_yard_game = None
        self.pontoon_models = []
        self.pontoon_level_models = []
        self.pier_water_marks = []
        self.expansion_nodes = {}
        self.previous_building_levels = {}
        self.previous_yard_game = None
        self.facility_construction_scene = _FacilityConstructionScene(self)
        self.previous_water_quality = None
        self.waste_water_nodes = []
        self.navigation_buoys = []
        self.turbine_rotors = []
        self.shift_scene = _ShiftLighting(self)
        self._build_scene_lights()
        self._build_harbor_surface()
        self.navigation_lights = MarineNavigationLights(self)
        self.pier_lighting = PierLighting(self)
        self._build_water_reflections()
        lot = _HarborMesh()
        self._build_quays(lot)
        for i, center in enumerate(self.BERTH_POSITIONS_X):
            self._build_pontoon(i, center)
        self._build_landscape(lot)
        self.perimeter_planting = PerimeterPlanting(self.scene_root_node, self.SHORE_GROUND_HEIGHT)
        self._build_pavement(lot)
        self._build_yard_buildings(lot)
        self._build_workshop(
            *self.MAIN_WORKSHOP_FOOTPRINT, '985C47', localized_text('yard_scene.init.workshop.1'), 'workshop'
        )
        self._build_workshop(
            4, 19.1, 15.6, 9.5, 5.4, 'BBAD92', localized_text('yard_scene.init.workshop.2'), 'warehouse'
        )
        self._create_containers(lot)
        self._build_crane(lot)
        self._build_breakwater(lot)
        self._build_horizon(lot)
        lot.attach_mesh(self.scene_root_node, 'Buildings and equipment')
        self._create_capacity_additions()
        self._build_green_infrastructure()
        self._build_waste_station()
        self._build_yard_support()
        self._build_emergency_scene()
        self._build_security_facilities()
        self._build_production_sectors()
        self._build_harbor_traffic()
        self.road_traffic = RoadTraffic(self)
        self.air_traffic = AirTraffic(self.scene_root_node)
        self.weather_effects = HarborWeatherEffects(
            self.scene_root_node,
            self.water_reading if self.shader_water_enabled else None,
            self.SHORE_GROUND_HEIGHT,
            self.waterline_frame,
        )
        self.land_season = None
        self.operations_panel = QuayOperations(self)
        self.maintenance_scene = _ServiceYardScene(self)
        self.shift_scene.install_streetlights()
        self.berth_occupancy_signs = {}
        self.launch_signal_card = self._current_work_signal(
            self.operations_panel.crane_rig, (0.0, 0.0, 8.85), localized_text('project.world.launch')
        )
        self.haul_out_signal_card = self._current_work_signal(
            self.operations_panel.crane_rig, (0.0, 0.0, 8.85), localized_text('refit.world.haul')
        )
        self.crane_signal_cards = {
            numeric_text: self._current_work_signal(
                crane_rig['base'], (crane_rig['start_anchor'], 4.15, 9.2), localized_text('project.world.motor')
            )
            for numeric_text, crane_rig in self.quay_crane_models.items()
        }
        for i, x in enumerate(self.SLIPWAY_POSITIONS_X):
            self._build_occupancy_sign('slipway', i, (x, -7.90, 2.19))
        for i, x in enumerate(self.BERTH_POSITIONS_X):
            self._build_occupancy_sign('dock', i, (x - 2.10, -2.23, 2.46))
        self._build_occupancy_sign('deep_berth', MEGA_YARD['fitout_berth'], (25.86, -44.0, 2.46))
        self.facility_lighting.finish()

    def _build_occupancy_sign(self, site_name, item_index, pos):
        self.berth_occupancy_signs[site_name, item_index] = self._build_status_sign(self.scene_root_node, pos)

    STATUS_SIGN_SCALE = 1.24
    # Berth signs keep their world size down to this camera opening, then shrink
    # with the zoom so a close-up stays readable instead of filling the screen.
    STATUS_SIGN_FULL_OPENING = 80.0

    def fit_status_signs(self, opening):
        scale = self.STATUS_SIGN_SCALE * min(1.0, max(0.12, opening / self.STATUS_SIGN_FULL_OPENING))
        if abs(scale - getattr(self, '_status_sign_scale', self.STATUS_SIGN_SCALE)) < 1e-3:
            return
        self._status_sign_scale = scale
        for sign, *_ in self.berth_occupancy_signs.values():
            sign.setScale(scale)

    def _current_work_signal(self, parent, pos, label):
        indicator, background, text, accent = self._build_status_sign(parent, pos)
        text.setText(label)
        text.setTextColor(*_harbor_color('FFF1CC'), 1.0)
        self._update_nameplate(background, text, accent)
        background.setColor(*_harbor_color('39291A'), 0.98)
        accent.setColor(*_harbor_color('FFC482'), 1.0)
        indicator.setScale(1.05)
        indicator.hide()
        return indicator

    def _build_status_sign(self, parent, pos):
        sign = parent.attachNewNode('Worksite status')
        sign.setPos(*pos)
        sign.setScale(self.STATUS_SIGN_SCALE)
        sign.setBillboardPointEye()
        sign.setLightOff(1)
        sign.setFogOff(1)
        sign.setDepthTest(False)
        sign.setDepthWrite(False)
        sign.setTransparency(TransparencyAttrib.MAlpha)
        sign_card = CardMaker('Status background')
        sign_card.setFrame(-0.5, 0.5, -0.24, 0.94)
        background_color = sign.attachNewNode(sign_card.generate())
        background_color.setColor(*_harbor_color('102631'), 0.98)
        background_color.setBin('fixed', 1)
        indicator_marker = CardMaker('Status bar')
        indicator_marker.setFrame(0.0, 0.14, -0.24, 0.94)
        band = sign.attachNewNode(indicator_marker.generate())
        band.setBin('fixed', 2)
        display_caption = TextNode('Worksite status')
        display_caption.setFont(self.sign_font)
        display_caption.setAlign(TextNode.ACenter)
        caption = sign.attachNewNode(display_caption)
        caption.setBin('fixed', 3)
        return sign, background_color, display_caption, band

    @staticmethod
    def _update_nameplate(background_color, display_caption, decorative_band):
        width = display_caption.getWidth() + 0.78
        background_color.setSx(width)
        decorative_band.setX(-width / 2)

    def refresh_occupancy(self, yard_game, scene_visible, blockers, *, interactive=False, selected_id=None):
        tags = {
            'materials': localized_text('project.world.materials'),
            'shipment': localized_text('project.world.shipment'),
            'engineer': localized_text('project.world.staff'),
            'crew': localized_text('project.world.staff'),
            'dock': localized_text('project.world.dock'),
            'workshop': localized_text('project.world.shop'),
            'quality': localized_text('yard_scene.update_occupancy.1'),
            'survey': localized_text('yard_scene.update_occupancy.1'),
            'crane': localized_text('project.world.crane'),
            'delivery': localized_text('yard_scene.update_occupancy.display_label.1'),
            'active': localized_text('yard_scene.update_occupancy.get.1'),
        }
        jobs = {}
        selected_sign = None
        reserved = {('dock', bay) for bay in yard_game._occupied_positions('dock')}
        for job in yard_game.jobs:
            bay, site = job['bay'], job['location']
            if site == 'dock':
                site = self.berth_site(job, bay)
            elif move := job.get('refit_movement'):
                return_bay = move['dock_bay']
                reserved.add((self.berth_site(job, return_bay), return_bay))
            jobs[site, bay] = job['id']
        for (site_name, index), (sign, background_color, caption, band) in self.berth_occupancy_signs.items():
            land_surface = site_name == 'slipway'
            ident = jobs.get((site_name, index))
            status = blockers[ident] if ident is not None else None
            if (
                not scene_visible
                or index >= (yard_game.slipways if land_surface else yard_game.bays)
                or (site_name == 'deep_berth' and not status and (site_name, index) not in reserved)
                or (interactive and status is not None)
            ):
                sign.hide()
                continue
            sign.show()
            if ident is not None and ident == selected_id:
                selected_sign = sign
            if status:
                caption_text = tags.get(status['kind'], localized_text('project.world.waiting'))
                elapsed_hour = status.get('crane_hour')
                if elapsed_hour is not None:
                    caption_text = localized_text('project.world.slot').format(hour=elapsed_hour)
                color_value = 'FFC482' if status['waiting'] else 'D6EBC0' if status['kind'] == 'delivery' else 'B7DAEF'
            elif (site_name, index) in reserved:
                caption_text, color_value = localized_text('refit.world.reserved'), 'FFC482'
            else:
                caption_text, color_value = localized_text('yard_scene.update_occupancy.2'), '86E4CE'
            prefix = (
                localized_text('yard_scene.update_occupancy.prefix.1')
                if land_surface
                else localized_text('yard_scene.update_occupancy.prefix.2')
            )
            site_label = 'Deep berth' if site_name == 'deep_berth' else f'{prefix}{index + 1:02d}'
            display_caption = f'{site_label}  {caption_text}'
            rgb = (*_harbor_color(color_value), 1.0)
            if caption.getText() != display_caption:
                caption.setText(display_caption)
                self._update_nameplate(background_color, caption, band)
            if caption.getTextColor() != rgb:
                caption.setTextColor(*rgb)
                band.setColor(*rgb)
        return selected_sign

    # Sky, direct light, diffuse fill and haze distances per weather state.
    HARBOR_LIGHTING = {
        'clear': ((0.70, 0.83, 0.87), (0.71, 0.66, 0.55), (0.49, 0.55, 0.64), 137.0, 360.0),
        'partly_cloudy': ((0.65, 0.78, 0.85), (0.58, 0.56, 0.52), (0.53, 0.59, 0.65), 124.0, 339.0),
        'overcast': ((0.59, 0.67, 0.71), (0.38, 0.42, 0.46), (0.56, 0.61, 0.67), 106.0, 304.0),
        'fog': ((0.73, 0.79, 0.80), (0.28, 0.34, 0.39), (0.63, 0.68, 0.70), 76.0, 158.0),
        'snow': ((0.66, 0.75, 0.81), (0.36, 0.44, 0.53), (0.58, 0.65, 0.73), 89.0, 256.0),
        'moderate_snow': ((0.67, 0.73, 0.78), (0.35, 0.40, 0.48), (0.58, 0.64, 0.70), 72.0, 205.0),
        'very_heavy_snow': ((0.76, 0.80, 0.83), (0.30, 0.35, 0.42), (0.64, 0.68, 0.73), 42.0, 139.0),
        'light_rain': ((0.51, 0.61, 0.68), (0.38, 0.42, 0.47), (0.56, 0.62, 0.69), 88.0, 259.0),
        'heavy_rain': ((0.41, 0.50, 0.58), (0.31, 0.35, 0.40), (0.47, 0.54, 0.60), 68.0, 208.0),
        'strong_winds': ((0.57, 0.72, 0.81), (0.61, 0.58, 0.52), (0.50, 0.58, 0.68), 110.0, 330.0),
        'storm': ((0.28, 0.36, 0.46), (0.26, 0.32, 0.43), (0.43, 0.51, 0.60), 62.0, 188.0),
    }

    SUN_SEASON = {
        'spring': (-49.0, (1.0, 1.0, 1.0)),
        'summer': (-57.0, (1.08, 1.04, 0.91)),
        'autumn': (-42.0, (1.08, 1.01, 0.91)),
        'winter': (-34.0, (0.89, 0.99, 1.12)),
    }

    def _build_scene_lights(self):
        sky, direct, diffuse, near, far = self.HARBOR_LIGHTING['clear']
        self.ambient_scene_light = AmbientLight('Marine skylight')
        self.ambient_scene_light.setColor((*diffuse, 1.0))
        self.app.render.setLight(self.scene_root_node.attachNewNode(self.ambient_scene_light))
        self.sunlight = DirectionalLight('Harbor sun and moon')
        self.sunlight.setColor((*direct, 1.0))
        self.sun_angle = self.scene_root_node.attachNewNode(self.sunlight)
        self.sun_angle.setHpr(-32.0, -49.0, 0.0)
        self.app.render.setLight(self.sun_angle)
        self.fog_effect = Fog('Atmospheric perspective')
        self.fog_effect.setLinearRange(near, far)
        self.fog_effect.setColor(*sky)
        self.app.render.setFog(self.fog_effect)
        self.app.setBackgroundColor(*sky, 1.0)

    def _add_scene_text(self, display_name, xyz, item_size, color_value, hpr=(0, 0, 0), parent_node=None):
        t = TextNode(display_name)
        t.setFont(self.sign_font)
        t.setText(display_name)
        t.setAlign(TextNode.ACenter)
        t.setTextColor(*_harbor_color(color_value), 1)
        n = (parent_node if parent_node is not None else self.scene_root_node).attachNewNode(t)
        n.setPos(*xyz)
        n.setHpr(*hpr)
        n.setScale(item_size)
        n.setLightOff(1)
        return n

    @staticmethod
    def _paint_surface(mesh, x, y, z, width, depth, color):
        left, right = x - width / 2, x + width / 2
        front, back = y - depth / 2, y + depth / 2
        mesh.face(((left, front, z), (right, front, z), (right, back, z), (left, back, z)), color)

    def _build_quays(self, m):
        # Seawall, fenders, and service road.
        # Keep the land near the harbor beacon in short faces: a spotlight on
        # one 67 m face would brighten the whole quay through vertex lighting.
        beacon_quay = _HarborMesh()
        for y, z, width, depth, height, color in (
            (17.0, -2.0, 67.0, 30.0, 3.55, '899A9A'),
            (17.0, 1.55, 66.9, 29.9, 0.12, 'AAAEA3'),
            (2.03, 0.91, 67.0, 0.26, 0.65, 'D5CCAE'),
            (2.04, -0.25, 67.0, 0.2, 0.48, '647F7D'),
        ):
            section = width / 14.0
            for index in range(14):
                x = -width / 2 + section * (index + 0.5)
                (beacon_quay if x > 26.0 else m).add_box(x, y, z, section, depth, height, color)

        def surface_at_end(y, z, width, depth, color):
            section = width / 14.0
            for index in range(14):
                x = -width / 2 + section * (index + 0.5)
                self._paint_surface(beacon_quay if x > 26.0 else m, x, y, z, section, depth, color)

        # Large concrete pours divided by joints. The paint stays flush with the walking route.
        for index, x in enumerate(range(-30, 32, 5)):
            shade = ('B6B8A9', 'AFB3A6', 'B4B7AA')[index % 3]
            self._paint_surface(beacon_quay if x >= 25 else m, x, 4.45, 1.683, 4.95, 4.18, shade)
        surface_at_end(6.96, 1.687, 65.7, 1.02, '7E9D93')
        for y in (6.48, 7.44):
            surface_at_end(y, 1.690, 65.7, 0.058, 'DEDBBC')
        for index in range(14):
            width = 65.7 / 14.0
            x = -65.7 / 2 + width * (index + 0.5)
            (beacon_quay if x > 26.0 else m).add_box(x, 8.58, 1.675, width, 2.23, 0.018, '697876')
        for y in (7.49, 9.67):
            surface_at_end(y, 1.698, 65.7, 0.074, 'B2BDB0')
        crossings = self.QUAY_CROSSINGS
        for x in range(-30, 31, 4):
            if all(abs(x - crossing) > 1.95 for crossing in crossings):
                self._paint_surface(m, x, 8.58, 1.700, 1.58, 0.09, 'DBD4B6')
        for x in crossings:
            for stripe in range(5):
                self._paint_surface(m, x, 7.82 + stripe * 0.38, 1.719, 1.52, 0.214, 'ECE6CA')
            for side in (-1, 1):
                self._paint_surface(m, x + side * 1.15, 8.58, 1.700, 0.087, 2.03, 'D4A35B')
        for x in (-22.5, -11.3, 4.75, 15.95, 23.45):
            self._paint_surface(m, x, 9.55, 1.700, 0.67, 0.18, '3E4D51')
            for offset in (-0.24, -0.12, 0.0, 0.12, 0.24):
                self._paint_surface(m, x + offset, 9.55, 1.704, 0.031, 0.145, 'A3A99B')
        for x in range(-32, 34, 2):
            (beacon_quay if x >= 26 else m).add_box(x, 2.30, 1.678, 1, 0.24, 0.035, 'DDAF5D' if x % 4 else '526267')
        gangways = tuple(berth - offset for berth in self.BERTH_POSITIONS_X for offset in self.PONTOON_LATERAL_OFFSETS)
        for x in range(-31, 33, 4):
            target = beacon_quay if x >= 25 else m
            if all(abs(x - gangway) > 1.04 for gangway in gangways):
                add_rubber_fender(target, x, 2.0, -0.29, facing='south', width=0.80, height=1.47, projection=0.45)
            target.add_tube((x, 2.72, 1.68), (x, 2.72, 2.12), 0.16, '283D43', 8)
            target.add_tube((x, 2.72, 2.08), (x, 2.72, 2.21), 0.23, 'D99F50', 8)
        # A low rail protects the quay level where the campus ramp starts.
        for x in range(-32, 30, 2):
            m.add_tube((x, 31.6, 1.67), (x, 31.6, 3.18), 0.052, '697F7C', 5)
        for z in (2.0, 2.57, 3.10):
            m.add_tube((-32, 31.6, z), (28.3, 31.6, z), 0.042, '7E9390', 5)
        self._build_tide_staff(beacon_quay)
        self.lighthouse_quay = beacon_quay.attach_mesh(
            self.scene_root_node, 'Quay masonry and fenders near harbor light'
        )

    def _build_tide_staff(self, mesh):
        # Permanent enamel gauge. Its horizontal marks are in HUD chart metres.
        x, y = 23.18, 1.87
        scale = self.TIDE_SCENE_SCALE
        zero = self.SEA_SURFACE_Z - self.REFERENCE_TIDE_METRES * scale
        mesh.add_box(x, y, zero - 0.06, 0.71, 0.12, 5.0 * scale + 0.14, '56544C')
        mesh.add_box(x, y - 0.073, zero - 0.034, 0.625, 0.032, 5.0 * scale + 0.09, 'EAE4CB')
        for fifth in range(26):
            value = fifth / 5.0
            whole = fifth % 5 == 0
            width = 0.30 if whole else 0.14
            z = zero + value * scale
            ink = '8C433B' if int(value) % 2 else '363C3B'
            mesh.add_box(x - 0.28 + width * 0.5, y - 0.093, z - 0.010, width, 0.014, 0.02, ink)
            if whole:
                self._add_scene_text(str(fifth // 5), (x + 0.14, y - 0.102, z - 0.065), 0.16, ink)

        # The riprap has feathered wash in _breakwater_foam. Hard cyan lozenges here would cut through the rocks as
        # bright triangles at night.

    def _build_yard_buildings(self, lot):
        m = _HarborMesh()
        # Harbormaster tower with wraparound balcony, glazed walkway, and antenna.
        x, y, z = 24.6, 15.5, 1.68
        m.add_box(x + 0.21, y + 0.27, z, 6.3, 5.08, 0.03, 'A09B8E')
        m.add_box(x, y, z + 0.04, 4.55, 4.4, 4.3, 'D9CBAE')
        m.add_box(x, y, z + 3.8, 5.5, 5.0, 0.24, '575A57')
        for s in (-1, 1):
            for xx in (-2.5, 0, 2.5):
                m.add_tube((x + xx, y + s * 2.29, z + 4.03), (x + xx, y + s * 2.29, z + 4.65), 0.031, 'D0CCC0', 5)
            m.add_tube((x - 2.57, y + s * 2.29, z + 4.65), (x + 2.57, y + s * 2.29, z + 4.65), 0.046, 'D0CCC0', 5)
        m.add_box(x, y, z + 4.08, 4.45, 4.07, 2.23, 'E2D6C1')
        m.add_box(x, y, z + 4.36, 4.55, 4.16, 1.43, '315665')
        for xx in (-2.16, -1, 0, 1, 2.16):
            m.add_box(x + xx, y - 2.12, z + 4.36, 0.11, 0.12, 1.44, 'D5CDBE')
        for yy in (-1.95, -0.65, 0.65, 1.95):
            m.add_box(x + 2.3, y + yy, z + 4.36, 0.09, 0.11, 1.44, 'D5CDBE')
        m.add_box(x, y, z + 6.31, 5.27, 4.85, 0.28, 'AC6349')
        m.add_tube((x + 0.48, y + 0.33, z + 6.59), (x + 0.48, y + 0.33, z + 8.83), 0.075, 'D5D4CD')
        m.add_box(x, y - 2.24, z + 0.03, 1.15, 0.17, 2.25, '746657')
        m.add_box(x + 1.45, y - 2.23, z + 1.2, 0.9, 0.14, 0.92, '588A99')
        self._add_scene_text(
            localized_text('yard_scene.buildings.text_line.1'), (x, y - 2.225, z + 2.86), 0.35, '31545A'
        )
        tower = m.attach_mesh(self.scene_root_node, 'Harbormaster tower')
        self.facility_lighting.mount(tower, (x + 0.87, y - 2.2, z + 3.45))
        m = lot
        # Compressed air tanks and pipes.
        for dx in (-1.33, 1.33):
            xx, yy = -28 + dx, 24
            m.add_tube((xx, yy, z + 0.15), (xx, yy, z + 4.55), 1.08, 'C2C1B8', 12)
            m.add_tube((xx, yy, z + 4.55), (xx, yy, z + 5.05), 1.09, 'A7AAA6', 12, 0.15)
            m.add_tube((xx, yy, z + 2.57), (xx, yy, z + 2.82), 1.1, 'C78663', 12)
            m.add_tube((xx, yy, z + 5.0), (xx, yy, z + 5.4), 0.14, '606561', 8)
        m.add_tube((-29.33, 24, z + 0.5), (-26.67, 24, z + 0.5), 0.18, '9D9F98', 8)
        for xx in (-31.3, -23.7):
            m.add_box(xx, 3.83, z, 0.18, 0.18, 2.20, '455D62')
        m.add_box(-27.5, 3.8, z + 0.84, 8.4, 0.21, 1.74, '214A56')
        m.add_box(-27.5, 3.680, z + 0.98, 7.94, 0.021, 0.065, '5FBCAC')
        self._add_scene_text(SHIPYARD_NAME, (-27.5, 3.670, z + 1.24), 1.05, 'F1E9CE')

    # Two-high stacks on four pads. A third column would reach x = 31.2, across
    # the entrance road (from x = 29.07) and the forklift lane to the dry dock.
    CONTAINER_SITES = (
        (15.5, 23.85, 0),
        (22.0, 23.85, 1),
        (15.5, 27.3, 3),
        (22.0, 27.3, 0),
        (15.5, 23.85, 4),
        (22.0, 27.3, 2),
        (22.0, 23.85, 2),
        (15.5, 27.3, 1),
        (-28.55, 19.65, 2),
        (-28.55, 19.65, 1),
    )

    def _create_containers(self, m):
        drawing_palette = ['B9674D', '397984', 'C59650', '596F87', '9DA994']
        applied_count = {}
        for x, y, idx in self.CONTAINER_SITES:
            n = applied_count.get((x, y), 0)
            z = 1.70 + n * 2.12
            applied_count[x, y] = n + 1
            c = drawing_palette[idx]
            m.add_box(x, y, z, 5.4, 2.34, 2.10, c)
            v = tuple(a * 0.82 for a in _harbor_color(c))
            for k in range(13):
                xx = x - 2.47 + k * 0.41
                m.add_box(xx, y - 1.18, z + 0.14, 0.063, 0.055, 1.82, v)
            for yy in (-0.72, -0.25, 0.25, 0.72):
                m.add_box(x + 2.72, y + yy, z + 0.1, 0.05, 0.052, 1.90, 'BCD0BE')
            for yy in (-1.17, 1.17):
                m.add_box(x, y + yy, z + 1.99, 5.5, 0.12, 0.13, v)
            # Identification panels and locking hardware stay on the existing stacking pads.
            m.add_box(x - 1.62, y - 1.213, z + 1.42, 0.93, 0.035, 0.27, 'DDD5B7')
            m.add_box(x - 1.91, y - 1.235, z + 1.47, 0.13, 0.011, 0.17, '6A807A')
            for off in (-2.58, 2.58):
                m.add_box(x + off, y - 1.204, z + 0.12, 0.16, 0.041, 0.16, '627377')
                m.add_box(x + off, y - 1.204, z + 1.84, 0.16, 0.041, 0.16, '627377')
            m.add_box(x + 2.757, y, z + 0.17, 0.032, 0.047, 1.75, '5B7378')
            m.add_box(x + 2.776, y - 0.32, z + 0.93, 0.048, 0.32, 0.08, 'B4AD90')
        # Stacks of steel plates and cable coils.
        for j in range(3):
            for k in range(3 + j):
                m.add_box(
                    9 + j * 0.11,
                    5.45 + j * 0.30,
                    1.69 + k * 0.115,
                    4.2 - j * 0.17,
                    0.72,
                    0.095,
                    '7D979E' if k % 2 else '657E89',
                )
        for x in (17, 18.6):
            for yy in (3.92, 4.82):
                m.add_tube((x, yy, 2.31), (x, yy + 0.12, 2.31), 0.63, 'A78660', 12)
            m.add_tube((x, 4.04, 2.31), (x, 4.82, 2.31), 0.43, '54656A', 12)

    def _build_harbor_traffic(self):
        self.delivery_forklift = self._build_forklift_model('DB9D43', 'DEA855', 'D4A453').attach_mesh(
            self.scene_root_node, 'Warehouse forklift'
        )
        self.delivery_forklift_tines = self._build_fork_carriage(self.delivery_forklift, 1.50)
        self.seabirds = SeagullFlights(self.scene_root_node)
        self.dolphins = DolphinVisits(self.scene_root_node)

    def gull_call_cue(self):
        return self.seabirds.call_candidate(self.app.camera, self.app.port_lens)

    def current_waterspout(self, game):
        return self.weather_effects.current_waterspout(game)

    waterspout_position = staticmethod(HarborWeatherEffects.waterspout_position)

    def _sync_berth_layout(self, game):
        level = game.yard_capacity_levels['dock']
        state = game.bays, level
        if self._berth_yard_game is game and self.previous_berth_state and level != self.previous_berth_state[1]:
            lift = self.operations_panel.freight_crane
            if lift and not lift.cleared:
                return
        if state == self.previous_berth_state:
            self._berth_yard_game = game
            return
        fleet = getattr(self.app, 'vessel_scene', None)
        if fleet is not None and self._berth_yard_game is game:
            old_count, old_level = self.previous_berth_state
            first_changed = old_count if old_level == level else 0
            if not fleet.pontoons_clear(range(first_changed, game.bays), level):
                return
        self._berth_yard_game, self.previous_berth_state = game, state
        for i, pontoon_model in enumerate(self.pontoon_models):
            pontoon_model.show() if i < game.bays else pontoon_model.hide()
            for variant_level, variant in enumerate(self.pontoon_level_models[i]):
                variant.show() if variant_level == level else variant.hide()
        self.crane_boom_reach = self.QUAY_CRANE_REACH[level]
        for crane in self.quay_crane_models.values():
            crane['crane_boom'].setSy(self.crane_boom_reach / self.QUAY_CRANE_REACH[0])
            crane['hoist_rig'].setY(-self.crane_boom_reach)

    def update(self, t, dt, game, *, playing=True, gulls_playing=None):
        "Play visual animations independently of shift length."
        if self.shader_water_enabled:
            self.water_reading.setShaderInput('elapsed_time', t)
        tide = game.tide_status(hour=self.harbor_hour())
        self.tide_offset = (tide['height'] - self.REFERENCE_TIDE_METRES) * self.TIDE_SCENE_SCALE
        self.waterline_frame.setZ(self.tide_offset)
        # Ebb carries surface material toward the outer channel; slack at each turn.
        self.tidal_drift = max(-1.0, min(1.0, -tide['rate_m_per_hour'] / SPRING_PEAK_RATE))
        for mark in self.pier_water_marks:
            mark.setZ(self.tide_offset)
        self._update_harbour_defences(game, t)
        self._sync_berth_layout(game)
        self._sync_drydock_scene(game)
        self._sync_berth_entrance(game)
        self.workshop_doors.sample(game)
        self.shift_scene.update(t, dt, game)
        self.perimeter_planting.update(game)
        self.road_traffic.update(t, self.shift_scene.sun, game)
        self.air_traffic.update(t, self.shift_scene.sun, game.weather)
        self.seabirds.update(
            t, self.shift_scene.sun, game.weather, playing=playing if gulls_playing is None else gulls_playing
        )
        self.navigation_lights.update(t, self.shift_scene.sun, game.lighthouse_style)
        self.facility_lighting.update(self.shift_scene.sun)
        self._sync_construction_sites(game, t)
        self.facility_construction_scene.sync(game)
        self._update_harbor_water(game, t)
        self.dolphins.update(
            game,
            dt,
            t,
            self.marine_surface,
            self.SEA_SURFACE_Z + self.tide_offset,
            playing=playing,
            waves=self.shader_water_enabled,
            daylight=self.shift_scene.sun.daylight,
            fleet=getattr(self.app, 'vessel_scene', None),
        )
        self.pier_lighting.update(t)
        self.work_lighting.update(self.shift_scene.sun)
        self.weather_effects.update(game, t, dt, self.marine_surface)
        self._pose_breakwater_work_barge(t)
        self._sync_workshop_areas(game, t)
        self._sync_sustainability_facilities(game, t, dt)
        self._sync_support_buildings(game)
        campus = game.naval_security_status()
        self.security_booth.show() if game.guard_count or campus['guardhouse']['ready'] else self.security_booth.hide()
        self.guardhouse_upgrade.show() if campus['guardhouse']['ready'] else self.guardhouse_upgrade.hide()
        fenced = campus['fence']['ready']
        self.security_perimeter.show() if fenced else self.security_perimeter.hide()
        if fenced and game.dry_dock_ready:
            self.security_land_return.hide()
            self.security_drydock_return.show()
        else:
            self.security_land_return.show()
            self.security_drydock_return.hide()
        if hasattr(self, 'drydock_outer_railing'):
            self.drydock_outer_railing.hide() if fenced else self.drydock_outer_railing.show()
        self.security_certificate_sign.show() if campus['active'] else self.security_certificate_sign.hide()
        self.cctv_scene.show() if game.cameras['installed'] else self.cctv_scene.hide()
        self.active_camera_indicators.show() if game.cameras['enabled'] else self.active_camera_indicators.hide()
        self.closure_notice.show() if game.inspection['closed'] else self.closure_notice.hide()
        storm = game.weather == 'storm'
        windy = storm or game.weather == 'strong_winds'
        sea_motion_speed = 3.6 if storm else 2.6 if windy else 1.0
        for i, n in enumerate(self.water_streaks):
            n.setPos(
                0.52 * math.sin(t * 0.54 * sea_motion_speed + i * 2.6),
                0.32 * math.cos(t * 0.49 * sea_motion_speed + i * 2.7),
                0.005,
            )
        self._sync_quay_cranes(game, dt, playing=playing)
        self.operations_panel.refresh_scene(t, dt, game, playing=playing)
        self.workshop_doors.update(game, dt if playing else 0.0)
        self.maintenance_scene.update(t, game)
        lifting = self.operations_panel.ongoing_lift
        haul = lifting and lifting['haul']
        self.launch_signal_card.show() if lifting and not haul else self.launch_signal_card.hide()
        self.haul_out_signal_card.show() if haul else self.haul_out_signal_card.hide()
        propulsion_unit = self.operations_panel.ongoing_engine_lift if not lifting else None
        active = propulsion_unit['crane_number'] if propulsion_unit else None
        for number, signal in self.crane_signal_cards.items():
            signal.show() if number == active else signal.hide()
        for i, buoy in enumerate(self.navigation_buoys):
            if buoy.isHidden():
                continue
            swell = (
                self.marine_surface.mesh_elevation(buoy.getX(), buoy.getY(), t) if self.shader_water_enabled else 0.0
            )
            buoy.setZ(self.tide_offset + swell + 0.02 + 0.06 * math.sin(t * 1.46 + i * 2.41))
            buoy.setR(3.9 * math.sin(t * 1.61 + i))
        for i, n in enumerate(self.turbine_rotors):
            if not storm:
                n.setR((t * (33 if windy else 20) + i * 49) % 360)

    def _build_pontoon(self, item_index, model_center):
        "Each upgrade adds the complete berth, including its access gangway."
        scene_root_node = self.scene_root_node.attachNewNode(f'Pontoon {item_index + 1:02d}')
        self.pontoon_models.append(scene_root_node)
        self.pontoon_level_models.append(
            tuple(
                self._build_pontoon_frame(scene_root_node, item_index, model_center, upgrade_level)
                for upgrade_level in range(3)
            )
        )
        for variant in self.pontoon_level_models[-1][1:]:
            variant.hide()
        if item_index >= 2:
            scene_root_node.hide()

    def _build_pontoon_frame(self, scene_root_node, item_index, model_center, upgrade_level):
        node = scene_root_node.attachNewNode(f'Capacity {upgrade_level}')
        x = model_center - self.PONTOON_LATERAL_OFFSETS[upgrade_level]
        tip = self.PONTOON_END_DEPTHS[upgrade_level]
        central_point = (2.05 + tip) / 2
        length = 2.05 - tip
        support_posts = (-12.5, -8, -3) if upgrade_level == 0 else tuple(range(math.ceil(tip + 1), 0, 5))
        accent = ('5CA5A0', 'CDAB70', '7896B2', '88A381')[item_index]
        m = _HarborMesh()
        # Short lines for light craft attach to cleats at the water-side edge.
        for y in (self.BERTH_CENTER_DEPTHS[upgrade_level] - 1.04, self.BERTH_CENTER_DEPTHS[upgrade_level] + 1.04):
            m.add_box(x + 0.47, y, 0.711, 0.17, 0.21, 0.045, '546B6B')
            m.add_tube((x + 0.47, y - 0.078, 0.785), (x + 0.47, y + 0.078, 0.785), 0.033, '576862', 6)
        m.add_box(x, central_point, -0.16, 1.08, length - 0.05, 0.68, '44676A')
        m.add_box(x, central_point, 0.49, 1.22, length, 0.21, 'BBA581')
        decking = ('C4B18E', 'C8B38F', 'BCA684', 'C0AF8C')
        for plank, y in enumerate(range(math.ceil(tip + 1), 1)):
            self._paint_surface(m, x, y, 0.703, 1.184, 0.923, decking[plank % 4])
            self._paint_surface(m, x, y - 0.48, 0.705, 1.186, 0.034, '988870')
        for side in (-1, 1):
            self._paint_surface(m, x + side * 0.545, central_point, 0.709, 0.06, length - 0.24, accent)
        self._paint_surface(m, x, tip + 0.39, 0.710, 1.08, 0.17, accent)
        for y in support_posts:
            m.add_tube((x + 0.52, y, -1.34), (x + 0.52, y, 0.86), 0.14, '475753', 8)
            m.add_tube((x - 0.46, y, 0.69), (x - 0.46, y, 0.95), 0.08, '394F53', 6)
            fender_y = max(y, tip + 1.08)
            add_rubber_fender(m, x + 0.54, fender_y, -0.27, facing='east', width=0.72, height=0.94, projection=0.20)
            if abs(fender_y + 10.3) > 0.85:
                add_rubber_fender(m, x - 0.54, fender_y, -0.27, facing='west', width=0.72, height=0.94, projection=0.20)
        y0, y1, z0, z1 = -0.10, 2.30, 0.715, 1.71
        m.face([(x - 0.58, y0, z0), (x + 0.58, y0, z0), (x + 0.58, y1, z1), (x - 0.58, y1, z1)], 'B3B7A5')
        for pos in (x - 0.54, x + 0.54):
            for f in (0, 0.5, 1):
                y, z = y0 + (y1 - y0) * f, z0 + (z1 - z0) * f
                m.add_tube((pos, y, z), (pos, y, z + 0.59), 0.034, 'DBB260', 6)
            m.add_tube((pos, y0, z0 + 0.59), (pos, y1, z1 + 0.59), 0.043, 'E5BD71', 6)
        for i in range(8):
            f = i / 8
            y, z = y0 + f * (y1 - y0), z0 + f * (z1 - z0) + 0.015
            m.add_tube((x - 0.51, y, z), (x + 0.51, y, z), 0.022, '6F827D', 5)
        # Keep the safety gear outside the gangway tread.
        ring_x, ring_y, ring_z = x + 0.604, y1 - 0.29, z1 + 0.31
        for section in range(12):
            a, b = math.tau * section / 12, math.tau * (section + 1) / 12
            points = [
                (ring_x, ring_y + radius * math.cos(angle), ring_z + radius * math.sin(angle))
                for radius, angle in ((0.24, a), (0.24, b), (0.157, b), (0.157, a))
            ]
            m.face(points, 'F1E2C5' if section % 3 == 0 else 'D47956')
        # This berth includes a rescue ladder, number sign, and fenders.
        for xx in (x - 0.80, x - 0.50):
            m.add_tube((xx, -10.3, -0.32), (xx, -10.3, 0.97), 0.043, 'EFC36F', 5)
        for k in range(5):
            z = -0.23 + k * 0.25
            m.add_tube((x - 0.80, -10.3, z), (x - 0.50, -10.3, z), 0.036, 'EFC36F', 5)
        m.add_box(x + 1.67, 2.03, 0.74, 1.90, 0.22, 0.75, '1E4F5A')
        m.add_box(x + 1.67, 1.908, 0.78, 1.83, 0.031, 0.105, accent)
        self.pier_lighting.install(node, m, x, tip, 0.61, 0.711)
        m.attach_mesh(node, 'Deck, piles, bollards and access')
        self.shift_scene.install(
            node,
            ('dock', item_index),
            (x + 0.54, central_point, 3.29),
            (x + 0.02, central_point - 1.0, 0.724, 0.58, 3.30),
            scale=0.50,
            mast=0.70,
        )
        self._add_scene_text(f'BERTH {item_index + 1:02d}', (x + 1.67, 1.879, 1.032), 0.257, 'F4E6BE', parent_node=node)
        g = _HarborMesh()
        g.face(
            [(x - 0.45, tip - 0.17, 0.021), (x + 0.92, tip - 0.10, 0.021), (x + 0.94, 2, 0.021), (x - 0.40, 2, 0.021)],
            '33878F',
        )
        for y in support_posts:
            for travel_direction in (-1, 1):
                pts = [
                    (x + 0.45, y + 0.12, 0.024),
                    (x + travel_direction * 0.23, y + 0.33, 0.024),
                    (x + travel_direction * 1.09, y + 0.62, 0.024),
                    (x + travel_direction * 0.45, y + 0.29, 0.024),
                ]
                g.face(pts, '70B7B2')
                g.face(pts[::-1], '70B7B2')
        water_reading = g.attach_mesh(node, 'Pile shadows and foam')
        self.pier_water_marks.append(water_reading)
        water_reading.setLightOff(1)
        return node

    def _sync_construction_sites(self, game, t):
        levels = game.buildings
        if game is not self.previous_yard_game or levels != self.previous_building_levels:
            for (key, level), node in self.expansion_nodes.items():
                node.show() if level <= levels[key] else node.hide()
            self.previous_building_levels = dict(levels)
            self.previous_yard_game = game
        if (vent := getattr(self, 'inventory_roof_vent', None)) is not None:
            inventory_level = levels['inventory']
            tower_work = inventory_level == 1 and game._facility_order('building', 'inventory')
            vent.hide() if inventory_level >= 2 or tower_work else vent.show()
        if levels['administration'] >= 2:
            self.radar.setH((t * 48) % 360)

    def facility_construction_view(self, kind, key=None):
        view = self.facility_construction_scene.active.get((kind, key))
        if view is not None:
            return view
        marine = getattr(self, 'marine_construction_view', None)
        return marine(kind, key) if marine is not None else None

    GREEN_FACILITY_SITES = {
        'treatment': (-17.5, 35.34, SHORE_GROUND_HEIGHT),
        'wind': (-29.5, 35.75, SHORE_GROUND_HEIGHT),
        'waste': (44.0, 41.3, SHORE_GROUND_HEIGHT),
    }

    def harbor_hour(self):
        """Static previews show the opening shift; the live scene follows its shared clock."""
        clock = getattr(self.app, 'harbor_clock_hour', None)
        return clock() if clock else float(CRANE_SHIFT_START)
