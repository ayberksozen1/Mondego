"""Lighting rendering for the 3D harbor."""

import logging
import math

from panda3d.core import (
    ColorBlendAttrib,
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
    TransparencyAttrib,
)

from yard_sim.daylight import solar_light
from yard_sim.scene.geometry import _HarborMesh
from yard_sim.weather import SEVERE_WEATHER

# Shared visual/audio cadence. These cues never sample or update game state.
_STORM_CUE_PERIOD = 23.0


_STORM_LIGHT_TIME = 7.2


_STORM_RUMBLE_DELAY = 1.35


def night_lamp_gain(sun):
    """A dusk sensor shared by the lights along the pedestrian and marine routes."""
    light = min(1.0, max(0.0, (0.58 - sun.daylight) / 0.55))
    return light * light * (3.0 - 2.0 * light)


class _ShiftLighting:
    """Harbor daylight and practical lighting for occupied work areas and access roads."""

    def __init__(self, harbor_scene):
        self.harbor_scene = harbor_scene
        self.sun = solar_light(8 * 60)
        self.dusk = 1.0 - self.sun.daylight
        self.lamps = {}
        self.light_state = None
        self.active = set()
        self.sectors = (False, False)
        self.sample_at = 0.0
        self.game = None

    def _permanent_plots(self):
        # Use the built geometry for every possible level, including hidden future wings.
        h = self.harbor_scene
        plots = [(x - rx, x + rx, y - ry, y + ry) for (x, y), (rx, ry), _ in h.BUILDING_BOUNDS.values()]
        nodes = (
            *h.support_level_nodes.values(),
            *h.expansion_nodes.values(),
            *h.shop_module_geometry.values(),
            *h.green_facility_pad_nodes.values(),
            h.security_booth,
            h.charging_station_scene,
            h.waste_station_scene,
        )
        for node in nodes:
            lo, hi = node.getTightBounds(h.scene_root_node)
            plots.append((lo.x, hi.x, lo.y, hi.y))
        for x, y in dict.fromkeys((x, y) for x, y, _ in h.CONTAINER_SITES):
            plots.append((x - 2.75, x + 2.75, y - 1.25, y + 1.25))
        for x, y, _ in h._security_camera_sites():
            plots.append((x - 0.3, x + 0.3, y - 0.3, y + 0.3))
        return plots

    def _street_layout(self):
        harbor = self.harbor_scene
        plots = self._permanent_plots()
        # Keep pole bases off marked crossings, the cargo and fire approaches and gantry feet.
        # Overhead arms may extend over the pavement, but never into a future building.
        road = harbor.ENTRANCE_ROAD_X
        lanes = [(x - 1.18, x + 1.18, 6.44, 9.79) for x in harbor.QUAY_CROSSINGS]
        lanes += [
            (road - 1.91, road + 1.91, 9.4, harbor.PUBLIC_ROAD_Y),
            (27.85, 30.25, 7.65, 27.5),  # dry-dock forklift approach
            (28.0, 40.8, 24.28, 28.48),  # future dock entrance
            (25.8, 27.6, 36.35, 46.05),  # campus footpath
            (25.9, road - 1.91, 32.5, 38.0),  # fire engine turnout
            (-35.0, 27.0, 2.4, 6.0),  # moving quay crane
            (9.1, 10.3, 5.35, 7.75),
            (23.1, 24.3, 5.35, 7.75),
        ]
        for lift in harbor.operations_panel.local_forklifts:
            x, y = lift.source_position
            ex, ey = x + lift.dx, y + lift.dy
            lanes.append((min(x, ex) - 1.4, max(x, ex) + 1.4, min(y, ey) - 1.4, max(y, ey) + 1.4))

        # Search outwards along the same paved curb, including its far end if needed.
        def place(x, y, dx, dy, along_x, limits, radius):
            low, high = limits
            for step in range(math.ceil((high - low) * 2) + 2):
                for offset in (-step * 0.5, step * 0.5) if step else (0.0,):
                    px, py = (x + offset, y) if along_x else (x, y + offset)
                    if not low <= (px if along_x else py) <= high:
                        continue
                    hx, hy = px + 1.06 * dx, py + 1.06 * dy
                    left, right = min(px - radius - 0.18, hx - 0.52), max(px + radius + 0.18, hx + 0.52)
                    front, back = min(py - radius - 0.18, hy - 0.52), max(py + radius + 0.18, hy + 0.52)
                    if any(left < b and right > a and front < d and back > c for a, b, c, d in plots):
                        continue
                    if any(a - radius < px < b + radius and c - radius < py < d + radius for a, b, c, d in lanes):
                        continue
                    plots.append((px - 1.0, px + 1.0, py - 1.0, py + 1.0))
                    return px, py
            # A custom site can reserve the entire curb; retain the rest of the lighting.
            logging.getLogger(__name__).warning('No unobstructed curb for the street lamp near (%s, %s)', x, y)
            return None

        upper, shore = harbor.ACCESS_ROAD_HEIGHT, harbor.SHORE_GROUND_HEIGHT
        quay = (-32.0, 32.0)
        sites = [
            (x, 7.22, upper, 0.0, 1.0, width, 2.9, quay)
            for x, width in ((-29.0, 4.2), (-17.5, 5.3), (-5.0, 5.3), (7.5, 5.3), (18.7, 5.3), (28.2, 4.5))
        ]
        sites += [(road - 3.85, y, upper, 1.0, 0.0, 3.8, 4.8, (10.0, 31.0)) for y in (17.4, 29.8)]
        sites += [(road - 2.25, 41.3, shore, 1.0, 0.0, 2.9, 4.8, (39.0, 46.0))]
        sites += [(x, 47.72, shore, 0.0, -1.0, 5.5, 3.2, (-58.0, 25.0)) for x in (-48.0, -22.0, 2.0, 19.0)]
        sites += [(x, harbor.PUBLIC_ROAD_Y - 3.12, shore, 0.0, 1.0, 5.3, 3.1, (-58.0, 49.0)) for x in (23.0, 42.0)]
        streets, access = [], []
        for x, y, z, dx, dy, width, depth, curb in sites:
            location = place(x, y, dx, dy, bool(dy), curb, 0.24)
            if location is not None:
                streets.append((*location, z, dx, dy, width, depth))
        for x, y, curb in ((27.95, 29.8, (13.0, 28.0)), (-31.7, 22.8, (-32.0, -24.0))):
            location = place(x, y, 0.0, 0.0, True, curb, 0.49)
            if location is not None:
                access.append(location)
        return streets, access

    def install_streetlights(self):
        harbor = self.harbor_scene
        paving, lit_glass = _HarborMesh(), _HarborMesh()
        self.street_pools = harbor.scene_root_node.attachNewNode('Street light on pavement')
        sites, access = self._street_layout()
        self.street_emitters = []
        for x, y in access:
            self.install(
                harbor.scene_root_node, ('access', 0), (x, y, 5.9), (x, y - 1.0, 1.77, 3.8, 4.3), scale=0.64, mast=1.70
            )
        for x, y, z, dx, dy, width, depth in sites:
            top = z + 4.35
            tip_x, tip_y = x + 1.06 * dx, y + 1.06 * dy
            self.street_emitters.append((tip_x, tip_y, top - 0.13))
            paving.add_box(x, y, z - 0.04, 0.33, 0.33, 0.18, '86938F')
            paving.add_tube((x, y, z + 0.12), (x, y, top - 0.42), 0.094, '556970', 8, 0.065)
            paving.add_tube((x, y, top - 0.45), (tip_x, tip_y, top), 0.068, '697C7C', 8)
            w, d = 0.38 + 0.44 * abs(dx), 0.38 + 0.44 * abs(dy)
            paving.add_box(tip_x, tip_y, top + 0.01, w, d, 0.15, '41565B')
            paving.add_box(tip_x, tip_y, top - 0.12, w - 0.06, d - 0.06, 0.13, 'B4B6A8')
            lit_glass.add_box(tip_x, tip_y, top - 0.13, w - 0.045, d - 0.045, 0.13, 'FFF1CE')
            pool = self._pool(self.street_pools, tip_x + 0.18 * dx, tip_y + 0.18 * dy, z + 0.042, width, depth)
            pool.show()
        # All poles share one lens draw and one pool draw, even in a fully built yard.
        paving.attach_mesh(harbor.scene_root_node, 'Streetlight standards')
        self.street_pools.flattenStrong()
        self.street_pools.setAttrib(
            ColorBlendAttrib.make(ColorBlendAttrib.MAdd, ColorBlendAttrib.OIncomingAlpha, ColorBlendAttrib.OOne)
        )
        self.street_lenses = lit_glass.attach_mesh(harbor.scene_root_node, 'Street lamp lenses')
        self.street_lenses.setLightOff(1)
        self.street_lenses.setTransparency(TransparencyAttrib.MAlpha)
        self.street_lenses.hide()
        self.street_pools.hide()

    def install(self, parent, key, position, pool, *, scale=1.0, mast=None):
        x, y, z = position
        fitting = _HarborMesh()
        if mast is not None:
            fitting.add_tube((x, y, mast), (x, y, z), 0.085, '637681', 8)
            fitting.add_box(x, y, mast, 0.42, 0.37, 0.15, '74848A')
        fitting.add_box(x, y, z, 1.3 * scale, 0.46 * scale, 0.25 * scale, '465F69')
        fitting.add_box(x, y - 0.245 * scale, z + 0.023 * scale, 1.12 * scale, 0.06 * scale, 0.16 * scale, 'B5BAB0')
        fitting.attach_mesh(parent, 'Industrial floodlight')
        warm = _HarborMesh()
        warm.add_box(x, y - 0.282 * scale, z + 0.029 * scale, 1.03 * scale, 0.041 * scale, 0.145 * scale, 'FFE9B6')
        warm.add_box(x, y - 0.035 * scale, z - 0.014 * scale, 1.03 * scale, 0.33 * scale, 0.018 * scale, 'F8D89E')
        lens = warm.attach_mesh(parent, 'Lit lens')
        lens.setLightOff(1)
        lens.hide()
        halo = self._pool(parent, *pool)
        self.lamps.setdefault(key, []).append((lens, halo))
        self.light_state = None

    @staticmethod
    def _pool(parent, x, y, z, width, depth, *, color=(1.0, 0.77, 0.43)):
        # A feathered patch of light avoids per-pixel lights on every world mesh.
        sides = 20
        rings = ((0.001, 0.56), (0.36, 0.43), (0.69, 0.19), (1.0, 0.0))
        data = GeomVertexData('Diffuse light', GeomVertexFormat.getV3c4(), Geom.UHStatic)
        vertices, colors = GeomVertexWriter(data, 'vertex'), GeomVertexWriter(data, 'color')
        triangles = GeomTriangles(Geom.UHStatic)
        for ring, (radius, alpha) in enumerate(rings):
            for side in range(sides):
                angle = math.tau * side / sides
                vertices.addData3f(x + width * radius * math.cos(angle), y + depth * radius * math.sin(angle), z)
                colors.addData4f(*color, alpha)
                if ring:
                    a, b = (ring - 1) * sides + side, (ring - 1) * sides + (side + 1) % sides
                    triangles.addVertices(a, a + sides, b)
                    triangles.addVertices(b, a + sides, b + sides)
        geometry = Geom(data)
        geometry.addPrimitive(triangles)
        node = GeomNode('Task lighting')
        node.addGeom(geometry)
        path = parent.attachNewNode(node)
        path.setLightOff(1)
        path.setTransparency(TransparencyAttrib.MAlpha)
        path.setDepthWrite(False)
        path.hide()
        return path

    def _sample(self, game):
        harbor_scene = self.harbor_scene
        active = set()
        yard_staff = getattr(harbor_scene.app, 'yard_staff', None)
        plan = yard_staff.activity_plan if yard_staff is not None and yard_staff.yard_game is game else {}
        if plan.get('activity_mode') == 'normal' and game.weather != 'storm' and not game.operation_stop_reason():
            scenes = {'work', 'move', 'quality', 'quality_audit', 'refit_survey', 'survey'}
            busy = {jid for jid, (kind, _) in plan['project_activities'].items() if kind in scenes}
            for job in game.jobs:
                if job['id'] in busy and not (game.weather in SEVERE_WEATHER and job['location'] != 'slipway'):
                    zone = job['location']
                    if zone == 'dock':
                        zone = harbor_scene.berth_site(job, job['bay'])
                    active.add((zone, 0 if zone == 'drydock' else job['bay']))
            if ('workshop', True) in plan['service_checks']:
                active.add(('workshop', 0))
        active.update(harbor_scene.workshop_doors.frame_stations(game))
        active.update(harbor_scene.workshop_doors.freight_stations())
        areas = {zone for zone, _ in active}
        self.active = active
        self.sectors = (
            bool(areas & {'slipway', 'workshop', 'fabrication', 'painting'}),
            bool(areas & {'dock', 'deep_berth', 'drydock', 'warehouse', 'carpentry'}),
        )

    def update(self, t, dt, game):
        self.sun = solar_light(int(self.harbor_scene.harbor_hour() * 60))
        self.dusk = 1.0 - self.sun.daylight
        wet = game.weather in SEVERE_WEATHER or game.weather in (
            'light_rain',
            'heavy_rain',
            'moderate_snow',
            'very_heavy_snow',
        )
        if t >= self.sample_at or not dt or game is not self.game:
            self.game = game
            self._sample(game)
            self.sample_at = t + 0.30
        light = round(max((self.dusk - 0.30) / 0.70, 0.40 if wet else 0.0), 3)
        street_gain = round(night_lamp_gain(self.sun), 3)
        state = light, street_gain, self.active
        if state == self.light_state:
            return
        self.light_state = state
        if street_gain:
            self.street_lenses.show()
            self.street_pools.show()
            self.street_lenses.setColorScale(1.0, 1.0, 1.0, street_gain)
            self.street_pools.setColorScale(1.0, 1.0, 1.0, street_gain)
        else:
            self.street_lenses.hide()
            self.street_pools.hide()
        for key, lamps in self.lamps.items():
            gain = light if key in self.active else 0.50 * light if key[0] == 'access' else 0.0
            for lens, halo in lamps:
                if gain <= 0.025:
                    lens.hide()
                    halo.hide()
                    continue
                lens.show()
                halo.show()
                lamp = 0.68 + 0.32 * gain
                lens.setColorScale(lamp, lamp, lamp, 1.0)
                halo.setColorScale(1.0, 1.0, 1.0, gain)
