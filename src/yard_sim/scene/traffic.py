"""Traffic rendering for the 3D harbor."""

import math
import random

from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.harbor_navigation import (
    TRAFFIC_LANES,
    advance_traffic_route,
    create_traffic_route,
    route_leg_distances,
    traffic_route_position,
)
from yard_sim.scene.lighting import night_lamp_gain
from yard_sim.scene.vessel_design import _NavalArchitecture
from yard_sim.scene.wake import _WaveWake


class _HarborTraffic:
    "Show one background vessel per route, independent of active contracts."

    TRAFFIC_LANES = TRAFFIC_LANES
    _route_leg_distances = staticmethod(route_leg_distances)
    _traffic_route_position = staticmethod(traffic_route_position)

    def __init__(self, vessel_scene):
        self.vessel_scene = vessel_scene
        self.scene_root_node = vessel_scene.scene_root_node.attachNewNode('Offshore traffic')
        self.rng = random.Random(4229)
        self.vessel_hulls = {}
        self.running_lamps = {}
        self.traffic_routes = []
        self.wave_wakes = _WaveWake(self.scene_root_node, vessel_scene.harbor_scene.shader_water_enabled)
        for index, lane in enumerate(self.TRAFFIC_LANES):
            route = create_traffic_route(lane, self.rng)
            if index >= 3:
                route['idle_range'] = (6.0, 12.0) if index == 4 else (7.0, 13.0)
                route['offscreen_delay'] = 2.5 if index == 4 else 7.0
                route['day_cycle_types'] = lane[1]
                route['night_cycle_types'] = (
                    ('coastal_freighter', 'motor_yacht_35', 'car_ferry', 'research_vessel_48', 'buoy_tender_24')
                    if index == 4
                    else (
                        'sea_ambulance_12',
                        'motor_yacht_22',
                        'dock_tug_17',
                        'coastal_patrol_13',
                        'campus_research_17',
                    )
                )
            self.traffic_routes.append(route)
            if not route['offscreen_delay']:
                self._show_hull(route)

    def _build_hull_shell(self, item_type):
        if item_type not in self.vessel_hulls:
            hull = self.vessel_scene.build_vessel_model(item_type, 4, self.scene_root_node)
            ground_shadow = self.vessel_scene._vessel_shadow_node(item_type)
            ground_shadow.reparentTo(self.scene_root_node)
            self.wave_wakes.attach(ground_shadow)
            length = _NavalArchitecture.MODEL_PALETTE[item_type][0]
            water_reading = self.vessel_scene._surface_wake(self.scene_root_node, length)
            self.wave_wakes.attach(water_reading)
            scale = length / 10.0
            half_beam = _NavalArchitecture.MODEL_PALETTE[item_type][1] * scale
            lamps = _HarborMesh()
            lamps.add_tube(
                (-half_beam * 0.75, -length * 0.14, 0.80 * scale),
                (-half_beam * 0.75, -length * 0.14, 0.94 * scale),
                0.095 * scale,
                'FF6157',
                8,
            )
            lamps.add_tube(
                (half_beam * 0.75, -length * 0.14, 0.80 * scale),
                (half_beam * 0.75, -length * 0.14, 0.94 * scale),
                0.095 * scale,
                '79ECA6',
                8,
            )
            lamps.add_tube(
                (0.0, length * 0.055, 1.12 * scale), (0.0, length * 0.055, 1.28 * scale), 0.085 * scale, 'FFF1CE', 8
            )
            running = lamps.attach_mesh(hull, 'Port, starboard and masthead lights')
            running.setLightOff(1)
            running.hide()
            self.running_lamps[item_type] = running
            self.vessel_hulls[item_type] = hull, ground_shadow, water_reading
        return self.vessel_hulls[item_type]

    def _show_hull(self, route):
        hull, shadow, wake = self._build_hull_shell(route['vessel_type'])
        route['traffic_nodes'] = hull, shadow, wake
        hull.show()
        shadow.show()
        wake.hide()
        lamp = self.running_lamps[route['vessel_type']]
        lamp.show() if night_lamp_gain(self.vessel_scene.harbor_scene.shift_scene.sun) > 0.05 else lamp.hide()

    def update(self, t, dt, surface):
        # Match the motion of the visible water without changing any contracts.
        water_area = 1.0 + min(1.2, max(0.0, surface.offshore_height - 0.35) * 0.22) if surface else 1.0
        self.wave_wakes.sync(t, surface)
        night = night_lamp_gain(self.vessel_scene.harbor_scene.shift_scene.sun) > 0.05
        for lamps in self.running_lamps.values():
            lamps.show() if night else lamps.hide()
        for route in self.traffic_routes:
            if 'day_cycle_types' in route:
                hour = self.vessel_scene.harbor_scene.harbor_hour()
                route['vessel_cycle_types'] = (
                    route['night_cycle_types'] if hour < 6.0 or hour >= 19.0 else route['day_cycle_types']
                )
            previous = None if route['offscreen_delay'] else route['vessel_type']
            advance_traffic_route(route, dt, water_area, self.rng)
            current = None if route['offscreen_delay'] else route['vessel_type']
            if previous != current:
                if previous is not None:
                    for node in route['traffic_nodes']:
                        node.hide()
                if current is not None:
                    self._show_hull(route)
            if current is None:
                continue
            hull, ground_shadow, water_reading = route['traffic_nodes']
            x, y, current_heading = self._traffic_route_position(route)
            phase = route['animation_phase']
            heave, pitch, roll = 0.0, 0.0, 0.0
            harbor = self.vessel_scene.harbor_scene
            if surface and harbor.shader_water_enabled:
                length = _NavalArchitecture.MODEL_PALETTE[route['vessel_type']][0]
                heave, pitch, roll = surface.boat_motion(x, y, current_heading, length, t)
            hull.setPos(x, y, 0.15 + heave + 0.042 * water_area * math.sin(t * 1.43 + phase))
            hull.setHpr(
                current_heading, pitch + 0.42 * math.sin(t * 1.6 + phase), roll + 1.15 * math.sin(t * 1.28 + phase)
            )
            self.vessel_scene._place_mesh_shadow(ground_shadow, hull)
            fraction = min(1.0, route['current_route_speed'] / route['cruising_speed'])
            spread = 0.86 - 0.24 * surface.breaking if surface else 0.86
            self.vessel_scene._place_wake(water_reading, hull, fraction * (spread + 0.08 * math.sin(t * 2.04 + phase)))
