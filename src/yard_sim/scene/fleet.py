"""Fleet rendering for the 3D harbor."""

import math

from panda3d.core import (
    BitMask32,
    CollisionHandlerQueue,
    CollisionNode,
    CollisionSegment,
    CollisionTraverser,
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
    NodePath,
    Point3,
    TransparencyAttrib,
)

from yard_sim.catalogs.vessels import BOAT_TYPES, FLOATING_HOMES, MOTORLESS_BOATS
from yard_sim.scene import harbor_escort, tow_fittings
from yard_sim.scene.dock_transfer import FLOAT_OUT_CYCLE, FLOAT_OUT_HOLD_TIME, FLOAT_OUT_TOW_START, sample_float_out
from yard_sim.scene.geometry import blend_course_heading
from yard_sim.scene.harbor import HarborScene
from yard_sim.scene.harbor_tow import TOW_DURATION, requires_departure_tug, sample_departure_tow
from yard_sim.scene.hull import _HullConstruction
from yard_sim.scene.project_work import _project_visual_phase, _ProjectWorkKit
from yard_sim.scene.refits import _RefitTransfers
from yard_sim.scene.traffic import _HarborTraffic
from yard_sim.scene.vessel_design import _NavalArchitecture
from yard_sim.scene.vessel_details import _NavalAfloatDetails
from yard_sim.scene.vessel_mesh import _VesselMesh
from yard_sim.scene.wake import _WaveWake
from yard_sim.scene.waste import _WasteTankerScene
from yard_sim.weather import HARBOUR_WAVE_WEAR


class FleetScene:
    "Show projects in their building cradles and animate departing vessels after delivery."

    def __init__(self, app, harbor_scene):
        self.harbor_scene = harbor_scene
        self.scene_root_node = app.render.attachNewNode('Vessels')
        self.visual_jobs = {}
        self.recent_launches = []
        self.model_mesh = None
        self.yard_game = None
        self._cache = {}
        self._work_kit_cache = {}
        self._work_cart_frame = None
        self._work_cart_loads = {}
        self._paint_cover_cache = {}
        self.refit_transfer_panel = {}
        self.pending_departures = {}
        self.worker_or_item_order = []
        self.finished_records = set()
        self._wake_templates = {}
        self.transfer_waves = _WaveWake(
            self.scene_root_node.attachNewNode('Refit and departure water'), harbor_scene.shader_water_enabled
        )
        self.harbor_traffic_scene = _HarborTraffic(self)
        self.waste_tanker = _WasteTankerScene(self)
        self.refit_transfers = _RefitTransfers(self)

    @property
    def tide_offset(self):
        return getattr(self.harbor_scene, 'tide_offset', 0.0)

    def _from_shore_frame(self, pose):
        """Convert a sling or dry-berth world pose to the floating fleet frame."""
        x, y, z, heading = pose
        return x, y, z - self.tide_offset, heading

    def build_vessel_model(self, item_type, step_value, parent_node, pack='normal'):
        key = (item_type, step_value, pack if item_type == 'electric' else 'normal')
        if key not in self._cache:
            if item_type == 'canoe_3' and step_value == self.CANOE_FITTINGS_ON_LAND:
                value_formatter = _HullConstruction(item_type, 4)
                _NavalArchitecture._add_canoe_fittings(value_formatter.m)
            else:
                value_formatter = (
                    _HullConstruction(item_type, -step_value - 1)
                    if step_value < 0
                    else _NavalArchitecture(item_type, step_value, pack)
                )
            data_source = NodePath('Vessel template')
            value_formatter.m.attach_vessel_mesh(data_source, 'Plates and fittings')
            data_source.setScale(value_formatter.model_length / 10)
            self._cache[key] = data_source
        node = parent_node.attachNewNode('Vessel ' + item_type)
        self._cache[key].instanceTo(node)
        return node

    @staticmethod
    def _update_naval_details(record, parent, kind, identity, t, weather, *, afloat):
        if details := record.get('naval_details'):
            if not afloat:
                details.root.hide()
                return
        elif afloat and BOAT_TYPES[kind].get('naval_order'):
            details = record['naval_details'] = _NavalAfloatDetails(parent, kind, identity)
        else:
            return
        details.root.show()
        details.update(t, weather)

    def _vessel_shadow_node(self, item_type):
        # Water shadow with a soft edge fading to transparent.
        value_formatter = GeomVertexFormat.getV3c4()
        data = GeomVertexData('Water occlusion', value_formatter, Geom.UHStatic)
        pos = GeomVertexWriter(data, 'vertex')
        color_value = GeomVertexWriter(data, 'color')
        tris = GeomTriangles(Geom.UHStatic)
        length, beam_width = _NavalArchitecture.MODEL_PALETTE[item_type][:2]
        scale = length / 10
        sides = 32
        for mesh_ring, (radius, alpha_channel) in enumerate(((0.02, 0.29), (0.74, 0.26), (1.0, 0.16), (1.25, 0.0))):
            for i in range(sides):
                a = math.tau * i / sides
                # The outline follows the narrow bow and wide stern.
                y = math.cos(a)
                x = math.sin(a) * beam_width * (1 - 0.22 * max(0, -y))
                pos.addData3(scale * x * radius, scale * (5.1 * y * radius - 0.06), 0)
                color_value.addData4(0.028, 0.17, 0.22, alpha_channel)
                if mesh_ring:
                    prior_value = (mesh_ring - 1) * sides
                    current_index = mesh_ring * sides
                    j = (i + 1) % sides
                    tris.addVertices(prior_value + i, current_index + j, current_index + i)
                    tris.addVertices(prior_value + i, prior_value + j, current_index + j)
        geom = Geom(data)
        geom.addPrimitive(tris)
        mesh_node = GeomNode('Hull shadow')
        mesh_node.addGeom(geom)
        node = self.scene_root_node.attachNewNode(mesh_node)
        node.setTwoSided(True)
        node.setLightOff(5)
        node.setTransparency(TransparencyAttrib.MAlpha)
        node.setDepthWrite(False)
        return node

    @staticmethod
    def _place_mesh_shadow(ground_shadow, hull_shell):
        # The shadow follows vessel position and heading, independent of roll.
        ground_shadow.setPos(hull_shell.getX() + 0.23, hull_shell.getY() + 0.10, 0.052)
        ground_shadow.setH(hull_shell.getH())

    def _transfer_wake(self, shadow, length):
        shadow.reparentTo(self.transfer_waves.parent)
        wake = self._surface_wake(self.transfer_waves.parent, length)
        self.transfer_waves.attach(shadow)
        self.transfer_waves.attach(wake)
        return wake

    @staticmethod
    def _follow_sea(hull, length, surface, scene_time):
        """Add the local sea motion to this frame's base pose."""
        if surface is not None:
            x, y, z = hull.getPos()
            h, p, r = hull.getHpr()
            heave, pitch, roll = surface.boat_motion(x, y, h, length, scene_time)
            hull.setZ(z + heave)
            hull.setHpr(h, p + pitch, r + roll)

    WAKE_START = 4.57

    @staticmethod
    def _wake_geometry(scale):
        data = GeomVertexData('Prop wash and divergent waves', GeomVertexFormat.getV3c4(), Geom.UHStatic)
        vertices = GeomVertexWriter(data, 'vertex')
        colors = GeomVertexWriter(data, 'color')
        triangles = GeomTriangles(Geom.UHStatic)
        count = 0

        def subdivide(points, distance):
            yield points[0]
            for start, end in zip(points, points[1:]):
                steps = max(1, math.ceil(scale * distance(start, end)))
                for step in range(1, steps + 1):
                    yield tuple(a + (b - a) * step / steps for a, b in zip(start, end))

        def ribbon(rows, tint):
            nonlocal count
            # Foam vertices sample the displaced three-metre sea mesh. Keep both
            # directions finely spaced when a long hull scales up its wake.
            width = max(row[2] for row in rows)
            profile = ((-1.0, 0.0), (-0.24, 0.73), (0.18, 1.0), (1.0, 0.0))
            edges = tuple(subdivide(profile, lambda a, b: (b[0] - a[0]) * width))
            sections = subdivide(rows, lambda a, b: math.dist(a[:2], b[:2]) + abs(b[2] - a[2]))
            for index, (x, y, width, opacity) in enumerate(sections):
                for edge, blend in edges:
                    vertices.addData3(x + edge * width, y, 0.0)
                    colors.addData4(*tint, opacity * blend)
                if index:
                    for edge in range(len(edges) - 1):
                        a = count - len(edges) + edge
                        b = count + edge
                        triangles.addVertices(a, a + 1, b + 1)
                        triangles.addVertices(a, b + 1, b)
                count += len(edges)

        # The churn starts just behind the stern and disperses into the water.
        ribbon(
            (
                (0.0, FleetScene.WAKE_START, 0.40, 0.11),
                (0.05, 5.35, 0.66, 0.38),
                (-0.07, 6.40, 0.81, 0.28),
                (0.15, 7.90, 0.87, 0.18),
                (-0.14, 9.70, 0.99, 0.075),
                (0.23, 12.3, 1.25, 0.0),
            ),
            (0.74, 0.90, 0.88),
        )
        for side in (-1.0, 1.0):
            # Thin foam crests break up along the two diverging branches.
            for segment in range(6):
                begin = segment * 1.48 + 0.11 * (side < 0.0)
                span = 1.65 - 0.10 * segment
                intensity = 0.65 - 0.064 * segment
                rows = []
                for portion, fade in ((0.0, 0.0), (0.25, 1.0), (0.68, 0.82), (1.0, 0.0)):
                    delta = begin + portion * span
                    edge = 0.59 + 0.355 * delta + 0.09 * math.sin(delta * 1.14 + side)
                    rows.append((side * edge, 4.73 + delta, 0.10 + 0.021 * delta, intensity * fade))
                ribbon(rows, (0.84, 0.97, 0.94))

            # Softer, wider water farther off the centerline.
            ribbon(
                tuple(
                    (side * x, y, width, opacity)
                    for x, y, width, opacity in (
                        (0.79, 4.75, 0.22, 0.0),
                        (1.10, 5.80, 0.33, 0.20),
                        (1.73, 7.28, 0.39, 0.18),
                        (2.35, 8.94, 0.47, 0.12),
                        (3.32, 11.52, 0.52, 0.05),
                        (3.98, 13.9, 0.58, 0.0),
                    )
                ),
                (0.65, 0.86, 0.84),
            )

        geom = Geom(data)
        geom.addPrimitive(triangles)
        shape = GeomNode('Waterline wake mesh')
        shape.addGeom(geom)
        return NodePath(shape)

    def _surface_wake(self, parent, length, *, max_length=math.inf):
        wake = parent.attachNewNode('Surface wake')
        wake_length = min(length, max_length)
        scale_band = math.ceil(wake_length / 10.0) if self.harbor_scene.shader_water_enabled else 0
        if scale_band not in self._wake_templates:
            self._wake_templates[scale_band] = self._wake_geometry(scale_band)
        wake.setScale(wake_length / 10.0)
        anchor = wake
        if wake_length < length:
            # Cap the foam footprint without moving its origin forward of the propeller.
            anchor = wake.attachNewNode('Wake stern anchor')
            anchor.setY(self.WAKE_START * (length / wake_length - 1.0))
        self._wake_templates[scale_band].instanceTo(anchor)
        wake.setLightOff(5)
        wake.setTwoSided(True)
        wake.setTransparency(TransparencyAttrib.MAlpha)
        wake.setDepthWrite(False)
        wake.hide()
        return wake

    @staticmethod
    def _place_wake(wake, hull, strength, heading=None):
        if strength <= 0.015:
            wake.hide()
            return
        # Wake and hull share a stationary parent. The foam stays level when
        # the boat rolls, pitches or bobs on top of the sea.
        wake.setPos(hull.getX(), hull.getY(), 0.042)
        wake.setH(hull.getH() if heading is None else heading)
        wake.setAlphaScale(strength)
        wake.show()

    def world_position(self, job_id):
        if motion := self.refit_transfers.motion_for(job_id):
            return tuple(motion['ship'].getPos(self.scene_root_node.getParent()))
        record = self.visual_jobs.get(job_id)
        return tuple(record['object_node'].getPos(self.scene_root_node.getParent())) if record else None

    def worksite_label_position(self, job_id):
        record = self.visual_jobs.get(job_id)
        if record is None or self.is_launching(job_id) or self.refit_transfers.owns(job_id):
            return None
        hull = record['object_node']
        if not hull.isHidden():
            return tuple(hull.getPos(self.scene_root_node.getParent()))
        # Outsourced painting deliberately marks the project's reserved worksite.
        if record['visual_phase'] == 'offsite' and not record.get('kit_hidden'):
            return record['departure']
        return None

    def is_launching(self, job_id):
        return job_id in self.refit_transfer_panel

    def drydock_worksite_held(self, job):
        # The model frees the dock before the outgoing hull and water have cleared it visually.
        return (
            job['location'] == 'drydock'
            and not job.get('refit')
            and (
                self.refit_transfers.relaunch_holds_drydock()
                or any(motion['animation_phase'] == 'floating_out' for motion in self.refit_transfer_panel.values())
            )
        )

    def departure_uses_berth(self, bay, arriving_id):
        if any(record['bay'] == bay for record in self.recent_launches):
            return True
        refit = self.refit_transfers.active
        if refit is not None and refit['event']['kind'] == 'refit_departure' and refit['event']['bay'] == bay:
            return True
        # A delivery and a booking can both occur before the next scene update.
        # If several archived hulls still need to sail, respect completion order.
        present = {
            jid
            for jid, record in self.visual_jobs.items()
            if record['location'] == 'dock' and record['bay'] == bay and jid != arriving_id
        }
        if present:
            for completed in self.yard_game.completed:
                if completed['id'] == arriving_id:
                    break
                if completed['id'] in present:
                    return True
        return False

    def breakwater_clear(self, level):
        harbor = self.harbor_scene
        arm = harbor.HARBOUR_ARMS[level - 1]
        left = min(x for x, _ in arm) - 5.3
        right = max(x for x, _ in arm) + 3.7
        seaward = min(y for _, y in arm) - harbor.BREAKWATER_WORK_CLEARANCE
        shoreward = max(y for _, y in arm) + 2.5
        for jid, motion in self.refit_transfer_panel.items():
            if motion['animation_phase'] not in ('hoisting', 'sailing'):
                continue
            record = self.visual_jobs.get(jid)
            hull = record['object_node'] if record else None
            for node in (hull, motion.get('tug'), *motion.get('tow_cables', ())):
                if node is None or node.isEmpty() or node.isHidden():
                    continue
                low, high = node.getTightBounds(harbor.scene_root_node)
                if (
                    low is not None
                    and low.z < 2.7
                    and high.x > left
                    and low.x < right
                    and high.y > seaward
                    and low.y < shoreward
                ):
                    return False
        return True

    def pontoons_clear(self, bays, level):
        harbor = self.harbor_scene
        pontoon_centers = tuple(harbor.pontoon_x(bay, dock_level=level) for bay in bays)
        if not pontoon_centers:
            return True
        seaward = harbor.PONTOON_END_DEPTHS[level]
        nodes = [
            record['object_node']
            for jid in self.refit_transfer_panel
            if (record := self.visual_jobs.get(jid)) is not None
        ]
        nodes.extend(motion.get('tug') for motion in self.refit_transfer_panel.values())
        for record in self.recent_launches:
            nodes.extend((record['object_node'], record.get('tug')))
        if refit := self.refit_transfers.active:
            nodes.extend((refit['ship'], refit.get('tug')))
            # A refit already under way has a fixed route. Preserve its visual
            # fairway until it clears any new pontoon crossed by that route.
            length, beam = _NavalArchitecture.MODEL_PALETTE[refit['vessel_type']][:2]
            for phase, route, _ in refit['steps']:
                if phase != 'water':
                    continue
                for a, b in zip(route, route[1:]):
                    if (
                        min(a[1], b[1]) - length * 0.52 <= 2.1
                        and max(a[1], b[1]) + length * 0.52 >= seaward
                        and any(
                            min(a[0], b[0]) - beam * length / 10.0 - 1.0
                            < x
                            < max(a[0], b[0]) + beam * length / 10.0 + 1.0
                            for x in pontoon_centers
                        )
                    ):
                        return False
        for node in nodes:
            if node is None or node.isEmpty() or node.isHidden():
                continue
            lower, upper = node.getTightBounds(harbor.scene_root_node)
            # Leave room for a frame of movement as the new deck appears.
            if (
                lower is not None
                and lower.z <= 0.96
                and upper.z >= -0.84
                and lower.y < 2.8
                and upper.y > seaward - 0.80
                and any(lower.x - 1.62 < x < upper.x + 1.62 for x in pontoon_centers)
            ):
                return False
        return True

    def departure_position(self, job_id):
        record = next((record for record in self.recent_launches if record['id'] == job_id), None)
        return tuple(record['object_node'].getPos(self.scene_root_node.getParent())) if record is not None else None

    def canoe_berth_activity(self, time):
        for job in (*self.yard_game.jobs, *self.pending_departures.values()):
            if job['type'] != 'canoe_3' or job['location'] != 'dock':
                continue
            record = self.visual_jobs.get(job['id'], {})
            if self.is_launching(job['id']) or time < record.get('canoe_berthed_until', 0.0):
                yield job['bay'], job, 'incoming'
            elif job['status'] == 'ready':
                yield job['bay'], job, 'handover'
        for record in self.recent_launches:
            if record['vessel_type'] == 'canoe_3' and time - record['start_reference'] < 4.2:
                yield record['bay'], None, 'departure'

    def motion_for(self, job_id):
        return self.refit_transfer_panel.get(job_id) or self.refit_transfers.motion_for(job_id)

    def start_float_out(self, job_id, game, from_bay=0):
        if self.yard_game is not game or job_id in self.finished_records or job_id in self.refit_transfer_panel:
            return False
        job = next(
            (job for job in game.jobs if job['id'] == job_id and job['location'] == 'dock' and job.get('mega_build')),
            None,
        )
        if job is None:
            return False
        paired_refit = next(
            (
                e['job_id']
                for e in reversed(game.yard_events)
                if e['day'] == job['float_out_day']
                and e['kind'] == 'refit_haul'
                and e['location'] == 'drydock'
                and e['from_bay'] == job['bay']
            ),
            None,
        )
        self.refit_transfer_panel[job_id] = dict(
            slipway_reference=from_bay,
            berth_reference=job['bay'],
            vessel_type=job['type'],
            animation_phase='floating_out',
            animation_time=0.0,
            float_out_destination=self.harbor_scene.job_position(job),
            paired_refit=paired_refit,
            float_out_day=job['float_out_day'],
        )
        return True

    @staticmethod
    def _hull_side_contact(hull, item_type, station):
        length = _NavalArchitecture.MODEL_PALETTE[item_type][0]
        _, sheer = _NavalArchitecture.hull_waterline(item_type, station)
        # Round pressure hulls can sit below a conventional sheer line.
        probe = CollisionNode('Hull contact probe')
        segment = CollisionSegment()
        probe.addSolid(segment)
        probe.setFromCollideMask(GeomNode.getDefaultCollideMask())
        probe.setIntoCollideMask(BitMask32.allOff())
        node = hull.attachNewNode(probe)
        hits = CollisionHandlerQueue()
        traverser = CollisionTraverser()
        traverser.addCollider(node, hits)
        try:
            for height in (0.69 + sheer, 0.46, 0.10):
                y, z = station * length / 10.0, height * length / 10.0
                segment.setPointA(length * 0.5, y, z)
                segment.setPointB(0.0, y, z)
                traverser.traverse(hull)
                if hits.getNumEntries():
                    hits.sortEntries()
                    hit = hits.getEntry(0)
                    return hit.getSurfacePoint(hull), hit.getSurfaceNormal(hull).normalized()
        finally:
            node.removeNode()

    @classmethod
    def _bow_contact(cls, hull, item_type):
        return cls._hull_side_contact(hull, item_type, -4.28)

    def _new_christening(self, item_type, hull):
        contact = self._bow_contact(hull, item_type)
        if contact is None:
            return None
        point, normal = contact
        root = hull.attachNewNode('Launch ceremony')
        root.setPos(point)
        # Local +X points away from the hull. The flat base strikes the plating first.
        root.setHpr(
            math.degrees(math.atan2(normal.y, normal.x)),
            0.0,
            -math.degrees(math.atan2(normal.z, math.hypot(normal.x, normal.y))),
        )
        # A player can advance production and replace the mesh while the spray is still visible.
        root.wrtReparentTo(hull.getParent())
        bottle = _VesselMesh()
        bottle.add_tube((0, 0, 0), (0, 0, 0.50), 0.132, '3C715B', 9)
        bottle.add_tube((0, 0, 0.50), (0, 0, 0.64), 0.131, '407A5A', 9, 0.058)
        bottle.add_tube((0, 0, 0.64), (0, 0, 0.89), 0.057, 'CFA250', 8)
        bottle.add_tube((0, 0, 0.891), (0, 0, 0.94), 0.050, 'D6AF76', 7)
        bottle.add_tube((0, 0, 0.21), (0, 0, 0.38), 0.135, 'F2E1AE', 9)
        bottle_node = bottle.attach_vessel_mesh(root, 'Champagne bottle')
        burst = root.attachNewNode('Champagne spray')
        burst.setLightOff()
        droplets = []
        colors = ('F7D283', 'FFF4CC')
        for i in range(13):
            drop = _VesselMesh()
            drop.add_tube((0, 0, -0.14), (0, 0, 0.14), 0.048, colors[i % 3 != 0], 5, 0.014)
            bit = drop.attach_vessel_mesh(burst, 'Droplet')
            angle = i * 2.399963
            droplets.append((bit, math.cos(angle), math.sin(angle), 0.9 + (i % 5) * 0.2))
        burst.hide()
        size = _NavalArchitecture.MODEL_PALETTE[item_type][0] / 10.0
        root.setScale(0.49 if item_type == 'canoe_3' else 1.12 + 0.092 * size)
        # Only the swing and spray scale up. The bottle is 46 cm long on every vessel.
        bottle_node.setScale(0.49 / root.getSx())
        return dict(root=root, bottle=bottle_node, burst=burst, drops=droplets, age=0.0)

    def _christen(self, vessel_motion, hull, dt):
        if vessel_motion.get('christened'):
            return
        fx = vessel_motion.get('christening')
        if fx is None:
            fx = self._new_christening(vessel_motion['vessel_type'], hull)
            if fx is None:
                vessel_motion['christened'] = True
                return
            vessel_motion['christening'] = fx
        fx['age'] += dt
        age = fx['age']
        if age <= 0.50 or age - dt < 0.50:
            # At lower frame rates the swing can cross the impact time between updates.
            u = min(1.0, age / 0.50)
            fx['bottle'].setPos((1 - u) * 1.95, -0.22 * (1 - u), 0.43 * (1 - u) + 0.68 * math.sin(math.pi * u))
            fx['bottle'].setR(36.0 + 54.0 * u)
        else:
            fx['bottle'].hide()
            fx['burst'].show()
            u = age - 0.50
            for drop, cos_a, sin_a, speed in fx['drops']:
                drop.setPos(
                    u * (0.54 + 0.50 * cos_a) * speed,
                    u * sin_a * speed,
                    u * (1.05 + 0.47 * cos_a) * speed - 1.45 * u * u,
                )
                drop.setScale(max(0.05, 1.36 - 1.55 * u))
        if age >= 1.18:
            fx['root'].removeNode()
            vessel_motion.pop('christening')
            vessel_motion['christened'] = True

    def _float_out(self, jid, vessel_motion, dt):
        time = vessel_motion['animation_time'] + dt
        if (refit := vessel_motion['paired_refit']) and not self.refit_transfers.berth_cleared(refit):
            time = min(time, FLOAT_OUT_HOLD_TIME)
        vessel_motion['animation_time'] = time
        harbor = self.harbor_scene
        dry = self._from_shore_frame((*harbor.drydock_position(vessel_motion['vessel_type']), 0.0))[:3]
        frame = sample_float_out(
            time,
            dry,
            vessel_motion['float_out_destination'],
            getattr(harbor, 'DRY_DOCK_FLOOR', HarborScene.DRY_DOCK_FLOOR) - self.tide_offset,
            harbor.DRY_DOCK_SEA_LEVEL,
        )
        harbor.drydock_gate_state(frame.flooding, frame.opening)
        pose = frame.pose
        if FLOAT_OUT_TOW_START <= time < FLOAT_OUT_CYCLE.duration:
            self._float_out_tow(vessel_motion, pose, time)
        if time >= 5.0:
            self._christen(vessel_motion, self.visual_jobs[jid]['hull_mesh'], dt)
        if time >= FLOAT_OUT_CYCLE.duration:
            self._finish_refit_transfer(jid)
            self.finished_records.add(jid)
            self.model_mesh = None
        return pose

    def _float_out_tow(self, vessel_motion, pose, time):
        ease = self.harbor_scene._ease_motion
        cast_off = 19.55
        if time < cast_off:
            westward = ease(time, 12.65, 14.3) * (1.0 - ease(time, FLOAT_OUT_HOLD_TIME, 18.85))
            self._parallel_tow(vessel_motion, pose, -westward)
            return
        # Back off along the fairway as the last length of cable reels in. Keep
        # the narrow basin tug visible until the hull is at its assigned berth.
        x, y = pose[:2]
        length = _NavalArchitecture.MODEL_PALETTE[vessel_motion['vessel_type']][0]
        peel = ease(time, cast_off, FLOAT_OUT_CYCLE.duration)
        tug = (x + 1.02 + 1.30 * peel, y - length * 0.48 - 4.29 - 15.0 * peel, 0.0, False)
        extension = 1.0 - ease(time, cast_off, cast_off + 0.55)
        self._tow_visual_pose(vessel_motion, pose, 1.0, False, launch_tug=tug, tow_extension=extension)
        escort = vessel_motion['tug']
        escort.setTransparency(TransparencyAttrib.MAlpha)
        escort.setAlphaScale(1.0 - ease(time, 20.48, FLOAT_OUT_CYCLE.duration))

    def _parallel_tow(self, vessel_motion, pose, side_shift, *, surface=None, scene_time=0.0):
        if not side_shift:
            self._tow_visual_pose(vessel_motion, pose, 1.0, True, surface=surface, scene_time=scene_time)
            return
        # Keep the hull parallel to the quay inside the two breakwater arms.
        amount = abs(side_shift)
        x, y, z, _ = pose
        item_type = vessel_motion['vessel_type']
        length = _NavalArchitecture.MODEL_PALETTE[item_type][0]
        scale = length / 10.0
        beam, sheer = _NavalArchitecture.hull_waterline(item_type, -4.25)
        bow_x, bow_y = math.copysign(0.98 * beam * scale, side_shift), -4.25 * scale
        pull_x = bow_x + math.copysign(4.75, side_shift)
        tug_x = 1.02 + (pull_x - 1.02) * amount
        # Arc around the bow so the tug's stern stays clear while changing sides.
        tug_y = (-length * 0.48 - 4.29) * (1.0 - amount) + bow_y * amount - 13.0 * amount * (1.0 - amount)
        local_bollard = Point3(
            bow_x * amount,
            -length * 0.45 * (1.0 - amount) + bow_y * amount,
            length * 0.075 * (1.0 - amount) + (0.69 + sheer) * scale * amount,
        )
        bollard = (
            self.scene_root_node.getRelativePoint(vessel_motion['ship'], local_bollard)
            if surface is not None
            else Point3(x, y, z) + local_bollard
        )
        self._tow_visual_pose(
            vessel_motion,
            pose,
            1.0,
            True,
            launch_tug=(x + tug_x, y + tug_y, 90.0 * side_shift, False),
            hull_bollard=bollard,
            surface=surface,
            scene_time=scene_time,
        )

    def start_launch(self, job_id, game, from_bay=None):
        "Launch animations are visual. Reloading uses the position confirmed by the model."
        if self.yard_game is not game or job_id in self.finished_records or job_id in self.refit_transfer_panel:
            return False
        j = next((j for j in game.jobs if j['id'] == job_id and j['location'] == 'dock'), None)
        if not j:
            return False
        r = self.visual_jobs.get(job_id)
        if from_bay is None:
            if not r or r['location'] != 'slipway':
                return False
            from_bay = r['bay']
        if from_bay not in (0, 1):
            return False
        self.refit_transfer_panel[job_id] = dict(
            slipway_reference=from_bay,
            berth_reference=j['bay'],
            vessel_type=j['type'],
            animation_phase='waiting_phase',
            animation_time=0.0,
            berth_destination=self.harbor_scene.job_position(j, dock_level=game.yard_capacity_levels['dock']),
            waterway_layout=self._launch_waterway_layout(),
        )
        self.worker_or_item_order.append(job_id)
        return True

    def _remove_vessel_model(self, r):
        self._release_tow(r)
        self._clear_work_kit(r)
        r['object_node'].removeNode()
        r['shadow_mesh'].removeNode()
        if 'wake' in r:
            r['wake'].removeNode()
        if 'escort_wake' in r:
            r['escort_wake'].removeNode()
        for line in r.get('canoe_mooring_lines', ()):
            line.removeNode()

    def clear_fleet_scene(self):
        for r in list(self.visual_jobs.values()) + self.recent_launches:
            self._remove_vessel_model(r)
        self.visual_jobs.clear()
        self.recent_launches.clear()
        self.pending_departures.clear()
        for vessel_motion in self.refit_transfer_panel.values():
            self._release_tow(vessel_motion)
            if wake := vessel_motion.get('launch_wake'):
                wake.removeNode()
        self.refit_transfer_panel.clear()
        self.worker_or_item_order.clear()
        self.finished_records.clear()
        self.refit_transfers.reset()
        self.harbor_scene.cancel_launch()
        self.harbor_scene.drydock_gate_state()
        self.model_mesh = None

    CANOE_FITTINGS_ON_LAND = -6

    @staticmethod
    def _stage_work(job, phase):
        """A stage's catalogue work, times the job's work-content factor under the simulation ruleset."""
        return BOAT_TYPES[job['type']]['stages'][phase]['effort'] * job.get('work_factor', 1)

    @staticmethod
    def step_value(assigned_job, walking_state=False):
        if assigned_job.get('refit'):
            return 4
        phase = assigned_job['stage']
        if assigned_job['type'] == 'canoe_3':
            if phase >= 3:
                return 4
            if phase == 2 and assigned_job['location'] == 'slipway':
                return FleetScene.CANOE_FITTINGS_ON_LAND
        if assigned_job.get('mega_build'):
            visual = _NavalArchitecture
            if phase == 0:
                ratio = assigned_job['progress'] / FleetScene._stage_work(assigned_job, 0)
                if ratio >= 0.86:
                    return visual.PRIMER_HULL
                return -1 - min(3, int(4 * ratio))
            if phase == 1:
                return visual.DRYDOCK_POWERTRAIN if assigned_job['engine_installed'] else visual.PRIMER_HULL
            if phase == 2:
                halfway = FleetScene._stage_work(assigned_job, 2) * 0.50
                if assigned_job['progress'] < halfway:
                    return (
                        visual.DECK_FRAMING
                        if assigned_job['type'] in visual.DECK_FRAME_TYPES
                        else visual.DRYDOCK_POWERTRAIN
                    )
                return 3
            return 4
        if phase == 0:
            total = FleetScene._stage_work(assigned_job, 0)
            return -1 - min(3, int(4 * assigned_job['progress'] / total))
        if (
            walking_state
            or assigned_job['location'] in ('slipway', 'drydock')
            or (phase == 1 and not assigned_job['engine_installed'])
        ):
            return -5
        return min(4, phase + 1)

    def _work_kit_position(self, job, position):
        harbor = self.harbor_scene
        x, y, _ = position
        bay, location = job['bay'], job['location']
        if location == 'slipway':
            return x + (-5.28 if bay == 0 else 5.28), y + 4.0 + bay * 2.0, 1.712
        if location == 'drydock':
            return x - 5.79, y + 8.50, harbor.DRY_DOCK_FLOOR + 0.008
        if position == harbor.MEGA_QUAY:
            return 25.57, y - 3.40, 0.820
        level = harbor.capacity_level_panel('dock')
        # Keep the staging strip away from the ladder and mooring posts.
        return harbor.pontoon_x(bay) - 0.16, (-5.40, -12.56, -17.57)[level], 0.709

    @staticmethod
    def _clear_work_kit(record):
        for key in ('work_cart_load', 'work_cart', 'work_kit', 'paint_cover'):
            if node := record.pop(key, None):
                node.removeNode()

    def _sync_work_kit(self, game, job, record, phase):
        kind = job['type']
        if record.get('visual_phase') != phase:
            self._clear_work_kit(record)
            record['visual_phase'] = phase
            record.pop('kit_hidden', None)
            if phase in ('offsite', 'ready'):
                return
            if phase == 'assembly':
                variant = BOAT_TYPES[kind]['hull_material']
            elif phase == 'machinery':
                variant = 'canoe_paddles' if kind == 'canoe_3' else kind not in MOTORLESS_BOATS
            elif phase == 'outfit':
                variant = bool(game.project_stages(job)[2]['materials'].get('electronics'))
            else:
                variant = None
            key = phase, variant
            if key not in self._work_kit_cache:
                self._work_kit_cache[key] = _ProjectWorkKit.create(*key)
            record['work_kit'] = kit = self.scene_root_node.getParent().attachNewNode(f'{phase.title()} worksite')
            self._work_kit_cache[key].instanceTo(kit)
            if phase in _ProjectWorkKit.CART_POSITION:
                if self._work_cart_frame is None:
                    self._work_cart_frame = _ProjectWorkKit.cart_frame()
                if key not in self._work_cart_loads:
                    self._work_cart_loads[key] = _ProjectWorkKit.cart_load(*key)
                record['work_cart'] = cart = kit.attachNewNode(f'{phase.title()} cart')
                record['work_cart_load'] = load = cart.attachNewNode('Site-specific cart load')
                self._work_cart_frame.instanceTo(cart)
                self._work_cart_loads[key].instanceTo(load)
            if phase == 'painting':
                if kind not in self._paint_cover_cache:
                    self._paint_cover_cache[kind] = _ProjectWorkKit.cover(kind)
                record['paint_cover'] = record['object_node'].attachNewNode('Temporary paint cover')
                self._paint_cover_cache[kind].instanceTo(record['paint_cover'])
        if kit := record.get('work_kit'):
            kit.setPos(*self._work_kit_position(job, record['departure']))

    @staticmethod
    def _pose_work_cart(record, job, t, working, lifted_engine):
        cart = record.get('work_cart')
        if cart is None:
            return
        phase = record['visual_phase']
        offset = _ProjectWorkKit.CART_POSITION[phase]
        if working and phase in ('assembly', 'outfit'):
            offset += 0.22 * (0.5 + 0.5 * math.sin(1.45 * t + job['id']))
        cart.setY(offset)
        if phase == 'machinery' and job['type'] not in MOTORLESS_BOATS:
            load = record['work_cart_load']
            if job['engine_installed'] or lifted_engine == job['id']:
                load.hide()
            else:
                load.show()

    def _sync_construction_sites(self, t, game, visual_phases):
        ids = {j['id'] for j in game.jobs}
        for jid in self.visual_jobs.keys() - ids:
            if jid in self.pending_departures:
                continue
            delivered = next((j for j in reversed(game.completed) if j['id'] == jid), None)
            if self.refit_transfers.owns(jid):
                self._finish_refit_transfer(jid)
                self._remove_vessel_model(self.visual_jobs.pop(jid))
            elif delivered is not None and jid in self.refit_transfer_panel:
                self._clear_work_kit(self.visual_jobs[jid])
                self.pending_departures[jid] = delivered
            elif delivered is not None:
                self._start_departure(t, delivered)
            else:
                self._finish_refit_transfer(jid)
                self._remove_vessel_model(self.visual_jobs.pop(jid))
        for j in game.jobs:
            jid = j['id']
            r = self.visual_jobs.get(jid)
            if r is None:
                node = self.scene_root_node.attachNewNode('Contrato ' + str(jid))
                r = self.visual_jobs[jid] = dict(
                    object_node=node,
                    bay=j['bay'],
                    location=j['location'],
                    hull_mesh=None,
                    shape_signature=None,
                    shadow_mesh=self._vessel_shadow_node(j['type']),
                )
            if j['location'] == 'dock' and not j.get('refit'):
                if r['location'] == 'slipway':
                    self.start_launch(jid, game, r['bay'])
                elif r['location'] == 'drydock':
                    self.start_float_out(jid, game, r['bay'])
            r.update(bay=j['bay'], location=j['location'], departure=self.harbor_scene.job_position(j))
            step_value = self.step_value(j, jid in self.refit_transfer_panel)
            pack = j.get('engineering', {}).get('pack', 'normal')
            visual_shape_key = (step_value, pack)
            if r['shape_signature'] != visual_shape_key:
                if r['hull_mesh'] is not None:
                    r['hull_mesh'].removeNode()
                r['hull_mesh'] = self.build_vessel_model(j['type'], step_value, r['object_node'], pack)
                r['shape_signature'] = visual_shape_key
            self._sync_work_kit(game, j, r, visual_phases[jid])

    def _start_departure(self, t, delivered):
        jid, kind = delivered['id'], delivered['type']
        record = self.visual_jobs.pop(jid)
        self._clear_work_kit(record)
        boat = record['object_node']
        boat.show()
        record['vessel_type'], record['id'] = kind, jid
        wake_length = (
            self._tug_length(kind)
            if kind in FLOATING_HOMES or kind == 'canoe_3'
            else _NavalArchitecture.MODEL_PALETTE[kind][0]
        )
        record['wake'] = self._transfer_wake(record['shadow_mesh'], wake_length)
        record['start_reference'] = t
        boat.setHpr(0, 0, 0)
        record['harbour_exit'] = record['departure'] == self.harbor_scene.MEGA_QUAY
        if requires_departure_tug(kind):
            record['tow_mouth_y'] = self._tow_mouth_y()
        self.recent_launches.append(record)

    def _tow_mouth_y(self):
        harbor = self.harbor_scene
        if self.yard_game.dry_dock_ready:
            # Handover between the lateral marks at the outer entrance.
            return harbor.DRY_DOCK_ENTRANCE_Y
        level, defense, planned_dock, _ = self._launch_waterway_layout()
        mouth = min(-46.0, harbor.PONTOON_END_DEPTHS[max(level, planned_dock)] - 12.0)
        if defense:
            mouth = min(mouth, min(y for _, y in harbor.HARBOUR_ARMS[defense - 1]) - 7.0)
        return mouth

    def _draw_assisted_departure(self, record, hull, shadow, age, surface, scene_time):
        kind = record['vessel_type']
        length = BOAT_TYPES[kind]['length']
        frame = sample_departure_tow(record['departure'], length, record['tow_mouth_y'], age)
        x, y, z, heading = frame.ship
        hull.setPosHpr(x, y, z + 0.065 * math.sin(age * 2.1), heading, 0.0, 1.1 * math.sin(age * 1.8))
        self._follow_sea(hull, length, surface, scene_time)
        self._place_mesh_shadow(shadow, hull)
        self._tow_visual_pose(
            record,
            (*hull.getPos(), heading),
            1.0,
            frame.connected,
            launch_tug=frame.tug,
            forward_tow_point=True,
            tow_extension=frame.tow_extension,
            hull_mesh=record.get('hull_mesh') or hull,
            surface=surface,
            scene_time=scene_time,
        )
        if 'escort_wake' not in record:
            record['escort_wake'] = self._surface_wake(self.transfer_waves.parent, self.OUTBOUND_TUG_LENGTH)
            self.transfer_waves.attach(record['escort_wake'])
        # Ease out the last distant silhouettes while the harbor camera returns.
        fade = 1.0 - self.harbor_scene._ease_motion(age, TOW_DURATION - 1.35, TOW_DURATION)
        if fade < 1.0:
            for node in (hull, record['tug']):
                node.setTransparency(TransparencyAttrib.MAlpha)
                node.setAlphaScale(fade)
            shadow.setAlphaScale(fade)
        self._place_wake(record['escort_wake'], record['tug'], fade * frame.tug_wash)
        self._place_wake(record['wake'], hull, fade * frame.ship_wash)
        return frame.ship

    def _finish_pending_arrivals(self, t, dt):
        for jid, delivered in tuple(self.pending_departures.items()):
            record = self.visual_jobs[jid]
            boat = record['object_node']
            if jid in self.refit_transfer_panel:
                x, y, z, heading = self._move_inbound_vehicle(jid, dt)
                boat.setPos(x, y, z)
                boat.setHpr(heading, 0, 0)
                shadow = record['shadow_mesh']
                self._place_mesh_shadow(shadow, boat)
                if x < -32.0 and y >= 2.0:
                    shadow.setZ(1.735 - self.tide_offset)
                if jid in self.refit_transfer_panel:
                    continue
                record['departure'] = x, y, z
            if self.harbor_scene.capacity_level_panel('dock') != self.yard_game.yard_capacity_levels['dock']:
                # Let the physical pier appear before casting off from it.
                continue
            pack = delivered.get('engineering', {}).get('pack', 'normal')
            if record['shape_signature'] != (4, pack):
                record['hull_mesh'].removeNode()
                record['hull_mesh'] = self.build_vessel_model(delivered['type'], 4, boat, pack)
                record['shape_signature'] = 4, pack
            self._start_departure(t, delivered)
            del self.pending_departures[jid]

    def _finish_refit_transfer(self, jid):
        vessel_motion = self.refit_transfer_panel.pop(jid, None)
        self._release_tow(vessel_motion)
        if (
            vessel_motion
            and vessel_motion['animation_phase'] == 'floating_out'
            and not self.refit_transfers.uses_drydock
        ):
            self.harbor_scene.drydock_gate_state()
        if vessel_motion:
            operations = self.harbor_scene.operations_panel
            leg = operations.returning_leg
            if vessel_motion['animation_phase'] == 'hoisting' or (
                vessel_motion['animation_phase'] == 'sailing'
                and leg
                and leg['holding_slings']
                and leg['slipway'] == vessel_motion['slipway_reference']
            ):
                self.harbor_scene.cancel_launch()
            if wake := vessel_motion.get('launch_wake'):
                wake.removeNode()
        if jid in self.worker_or_item_order:
            self.worker_or_item_order.remove(jid)

    OUTBOUND_TUG_LENGTH = harbor_escort.LENGTH
    TENDER_SCALE = 0.66
    TUG_SIDE_LEAD = (-0.86, 0.68, 0.87)

    @classmethod
    def _tug_length(cls, kind):
        return _RefitTransfers.TUG_WAKE_LENGTH * (cls.TENDER_SCALE if kind == 'canoe_3' else 1.0)

    def _build_yard_tug(self, *, compact=False, outbound=False):
        """Use the harbor escort for departures, and the yard tender for basin work."""
        if not outbound and not hasattr(self, 'tug_template'):
            scene_root_node = NodePath('Tug template')
            m = _VesselMesh()
            floor_level = [
                (-0.54, -1.75, 0.02),
                (0.54, -1.75, 0.02),
                (0.85, -1.05, -0.03),
                (0.86, 1.63, -0.03),
                (0.68, 1.96, -0.03),
                (-0.68, 1.96, -0.03),
                (-0.86, 1.63, -0.03),
                (-0.85, -1.05, -0.03),
            ]
            tomb = [(x * 1.14, y * 1.10, 0.64 + 0.12 * max(0, -y / 1.75)) for x, y, z in floor_level]
            m.add_hull_prism(floor_level, tomb, 'B56241', 'A39E85')
            m.add_hull_prism(tomb, [(x, y, z + 0.11) for x, y, z in tomb], '304752', '9CA497')
            m.add_box(0, -0.45, 0.83, 1.35, 1.49, 0.42, 'E8CF86')
            m.add_box(0, -0.45, 1.25, 1.25, 1.34, 0.36, '356071')
            m.add_box(0, -0.45, 1.61, 1.54, 1.66, 0.15, 'E7AB46')
            for x in (-0.57, 0.57):
                for y in (-1.04, -0.52, 0.16):
                    m.add_box(x, y, 1.24, 0.067, 0.075, 0.38, 'EBDDB9')
            m.add_tube((-0.49, 0.35, 0.77), (-0.49, 0.35, 1.95), 0.118, '414F55', 7)
            m.add_tube((0.47, 0.35, 0.77), (0.47, 0.35, 1.95), 0.118, '414F55', 7)
            m.add_tube((0, -0.26, 1.77), (0, -0.26, 2.28), 0.043, 'DADFCF', 6)
            m.add_tube((-0.25, -0.26, 2.20), (0.25, -0.26, 2.20), 0.043, 'DADFCF', 6)
            m.add_tube((-0.29, 1.06, 1.0), (0.29, 1.06, 1.0), 0.15, '394F57', 10)
            for x in (-0.32, 0.32):
                m.add_box(x, 1.07, 0.80, 0.11, 0.35, 0.31, 'BB8C5B')
            tow_fittings.stern_fairlead(m)
            x, y, z = self.TUG_SIDE_LEAD
            m.add_box(x, y, 0.75, 0.15, 0.41, 0.05, '536367')
            for offset in (-0.11, 0.11):
                m.add_tube((x, y + offset, 0.79), (x, y + offset, z), 0.052, 'D1B27D', 8)
            m.add_tube((x, y - 0.24, z), (x, y + 0.24, z), 0.041, 'D1B27D', 8)
            for s in (-1, 1):
                for y in (-1.08, -0.45, 0.35, 1.09):
                    m.add_tube((s * 0.89, y, 0.70), (s * 0.96, y + 0.10, 0.24), 0.125, '334751', 7)
            m.attach_vessel_mesh(scene_root_node, 'Auxiliary tug')
            self.tug_template = scene_root_node
        tug = self.scene_root_node.attachNewNode('Harbor tug')
        if outbound:
            if not hasattr(self, 'outbound_tug_template'):
                self.outbound_tug_template = harbor_escort.build_template()
            self.outbound_tug_template.instanceTo(tug)
        else:
            self.tug_template.instanceTo(tug)
            if compact:
                tug.setScale(self.TENDER_SCALE)
        cable_radius = 0.071 if outbound else 0.021 if compact else 0.047
        cable_models = []
        for _ in range(2):
            m = _VesselMesh()
            m.add_tube((0, 0, 0), (0, 1, 0), cable_radius, 'D6BE83' if outbound else 'C9B488', 7 if outbound else 6)
            cable_piece = m.attach_vessel_mesh(self.scene_root_node, 'Towing cable')
            cable_piece.hide()
            cable_models.append(cable_piece)
        return tug, cable_models

    def _tow_visual_pose(
        self,
        vessel_motion,
        pose,
        approach_amount,
        is_connected,
        *,
        launch_tug=None,
        hull_bollard=None,
        hull_mesh=None,
        tug_x_offset=0.0,
        surface=None,
        scene_time=0.0,
        forward_tow_point=False,
        tow_extension=None,
    ):
        compact = vessel_motion['vessel_type'] == 'canoe_3'
        if 'tug' not in vessel_motion:
            vessel_motion['tug'], vessel_motion['tow_cables'] = self._build_yard_tug(
                compact=compact, outbound=forward_tow_point
            )
        tug = vessel_motion['tug']
        x, y, z, current_heading = pose
        a = math.radians(current_heading)
        fx, fy = math.sin(a), -math.cos(a)
        measured_lengths = _NavalArchitecture.MODEL_PALETTE[vessel_motion['vessel_type']][0]
        # The tug leads at the bow and slows the vessel during final berthing.
        dist = measured_lengths * 0.48 + 4.29
        lateral = 1.02 + 5.3 * (1 - approach_amount)
        tx = x + fx * dist - fy * lateral + tug_x_offset
        ty = y + fy * dist + fx * lateral - 7 * (1 - approach_amount)
        tug_heading = current_heading
        if launch_tug is not None:
            tx, ty, tug_heading, alongside = launch_tug
        else:
            alongside = False
        tug.setPos(tx, ty, 0.03)
        tug.setHpr(tug_heading, 0.0, 0.0)
        tow_length = self.OUTBOUND_TUG_LENGTH if forward_tow_point else self._tug_length(vessel_motion['vessel_type'])
        self._follow_sea(tug, tow_length, surface, scene_time)
        if forward_tow_point and 'tow_eye' not in vessel_motion:
            hull = hull_mesh if hull_mesh is not None else vessel_motion['hull_mesh']
            vessel_motion['tow_eye'] = tow_fittings.attach_bow_eye(hull, vessel_motion['vessel_type'])
        # A partial pay-out leaves the free end between the vessel and tug.
        # The route supplies this length directly so seeking never replays a release.
        extension = float(is_connected) if tow_extension is None else min(1.0, max(0.0, tow_extension))
        if extension <= 0.0 or (forward_tow_point and not vessel_motion['tow_eye']):
            for cable in vessel_motion['tow_cables']:
                cable.hide()
            return
        if alongside:
            if 'side_lead' not in vessel_motion:
                station = 2.2
                contact = self._hull_side_contact(hull_mesh, vessel_motion['vessel_type'], station)
                if contact is None:
                    # An unfinished open frame can have a gap between its ribs.
                    width, sheer = _NavalArchitecture.hull_waterline(vessel_motion['vessel_type'], station)
                    offset = _NavalArchitecture.TWIN_HULL_TYPES.get(vessel_motion['vessel_type'], (0.0,))[0]
                    contact_point = Point3(offset + width * 0.98, station, 0.69 + sheer) * (measured_lengths / 10.0)
                else:
                    contact_point = contact[0]
                vessel_motion['side_lead'] = contact_point
            lx, ly, lz = vessel_motion['side_lead']
            p1 = (x - fy * lx - fx * ly, y + fx * lx - fy * ly, z + lz)
            fairlead = Point3(*self.TUG_SIDE_LEAD)
        else:
            if forward_tow_point:
                hull_bollard = vessel_motion['tow_eye'].getPos(self.scene_root_node)
            if hull_bollard is None and surface is not None:
                bow = Point3(0.0, -measured_lengths * 0.45, measured_lengths * 0.075)
                ship = vessel_motion.get('ship') or vessel_motion['object_node']
                hull_bollard = self.scene_root_node.getRelativePoint(ship, bow)
            p1 = hull_bollard or (
                x + fx * measured_lengths * 0.45,
                y + fy * measured_lengths * 0.45,
                z + measured_lengths * 0.075,
            )
            fairlead = Point3(*harbor_escort.STERN_LEAD) if forward_tow_point else Point3(0.0, 1.68, 0.97)
        p2 = tug.getParent().getRelativePoint(tug, fairlead)
        if extension < 1.0:
            p1 = p2 + (Point3(*p1) - p2) * extension
        sag = (0.045 if compact else 0.21) * extension
        middle_z = ((p1[2] + p2[2]) * 0.5 if forward_tow_point else min(p1[2], p2[2])) - sag
        central_point = ((p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5, middle_z)
        for cable_piece, start, end_value in zip(vessel_motion['tow_cables'], (p1, central_point), (central_point, p2)):
            cable_piece.setPos(*start)
            cable_piece.lookAt(*end_value)
            cable_piece.setSy(math.dist(start, end_value))
            cable_piece.show()

    @staticmethod
    def _release_tow(vessel_motion):
        if vessel_motion and 'christening' in vessel_motion:
            vessel_motion['christening']['root'].removeNode()
        if vessel_motion and 'tug' in vessel_motion:
            vessel_motion['tug'].removeNode()
            for cable_piece in vessel_motion['tow_cables']:
                cable_piece.removeNode()

    def _launch_waterway_layout(self):
        game = self.yard_game
        order = game.harbour_breakwater
        breakwater = order['target'] if order else game.breakwater_level
        dock = game.yard_capacity_levels['dock']
        worksite = dock + bool(game._facility_order('capacity', 'dock'))
        return dock, breakwater, worksite, game.dry_dock_ready

    def _sync_launch_waterway(self, record, motion):
        layout = self._launch_waterway_layout()
        if layout == motion['waterway_layout']:
            return
        motion['berth_destination'] = self.harbor_scene.job_position(
            dict(location='dock', bay=motion['berth_reference'], type=motion['vessel_type']), dock_level=layout[0]
        )
        motion['waterway_layout'] = layout
        motion.pop('waterway', None)
        if motion['animation_phase'] == 'sailing':
            # Restart from the rendered pose when the pier or breakwater
            # footprint changes while the tug is underway.
            hull = record['object_node']
            motion['course_origin'] = (*hull.getPos(), hull.getH())
            if tug := motion.get('tug'):
                motion['tender_origin'] = (tug.getX(), tug.getY(), tug.getH())
            motion['animation_time'] = 0.0

    def _berth_entrance_y(self, motion):
        harbor = self.harbor_scene
        edge = harbor.PONTOON_END_DEPTHS[motion['waterway_layout'][2]]
        # Once the deep pier opens, all transfers turn outside the new berth gate.
        # Before then Berth 04 already reserves room for the future deep pier.
        if motion['waterway_layout'][3] or motion['berth_reference'] == len(harbor.BERTH_POSITIONS_X) - 1:
            edge = min(edge, harbor.DEEP_PIER_END_Y)
        return edge

    def _launch_waterway(self, motion):
        origin = motion.get('course_origin')
        if origin is None:
            origin = self.harbor_scene.launch_pose(motion['slipway_reference'], 1.0)
        x, water_y = origin[:2]
        dock_x, dock_y, _ = motion['berth_destination']
        vessel_length = _NavalArchitecture.MODEL_PALETTE[motion['vessel_type']][0]
        harbor = self.harbor_scene
        breakwater = motion['waterway_layout'][1]
        piers = self._berth_entrance_y(motion)
        radius = min(0.46 * abs(dock_x - x), max(5.4, 0.28 * vessel_length))
        edge = min(piers - 4.5, water_y - radius - 3.3)
        if breakwater:
            arm_tip = min(y for _, y in harbor.HARBOUR_ARMS[breakwater - 1])
            edge = min(edge, arm_tip - harbor.BREAKWATER_WORK_CLEARANCE - radius)
        fairway = edge - 0.51 * vessel_length
        run_out = water_y - fairway - radius
        bend = radius * math.pi / 2.0
        across = abs(dock_x - x) - 2.0 * radius
        channel = run_out + bend + across + bend
        reverse = dock_y - fairway + radius
        return x, water_y, dock_x, dock_y, radius, fairway, run_out, bend, across, channel, reverse

    def _launch_water_pose(self, waterway, traveled, z):
        x, water_y, dock_x, _, radius, fairway, straight, bend, across, channel, _ = waterway
        direction = 1.0 if dock_x >= x else -1.0
        if traveled <= straight:
            return x, water_y - traveled, z, 0.0
        if traveled <= straight + bend:
            angle = (traveled - straight) / radius
            return (
                x + direction * radius * (1.0 - math.cos(angle)),
                fairway + radius * (1.0 - math.sin(angle)),
                z,
                direction * math.degrees(angle),
            )
        if traveled <= straight + bend + across:
            return x + direction * (radius + traveled - straight - bend), fairway, z, direction * 90.0
        if traveled <= channel:
            angle = (channel - traveled) / radius
            return (
                dock_x - direction * radius * (1.0 - math.cos(angle)),
                fairway - radius * (1.0 - math.sin(angle)),
                z,
                direction * math.degrees(angle),
            )
        return dock_x, fairway - radius + traveled - channel, z, 0.0

    @staticmethod
    def _blend_course_heading(start, end, amount):
        return blend_course_heading(start, end, amount)

    def _berthing_tug(self, motion, pose):
        kind = motion['vessel_type']
        canoe = kind == 'canoe_3'
        length, beam = _NavalArchitecture.MODEL_PALETTE[kind][:2]
        dock_y = motion['berth_destination'][1]
        width = beam * length / 10.0 + (1.42 if canoe else 1.72)
        cast_off = dock_y - (2.75 if canoe else max(6.0, 0.40 * length + 3.0))
        if not canoe:
            # The tug cannot fit abreast of a wide hull between finger piers.
            cast_off = min(cast_off, self._berth_entrance_y(motion) - self._tug_length(kind) * 0.5)
        alongside_y = pose[1] + 0.48
        peel = self.harbor_scene._ease_motion(alongside_y, cast_off - 2.5, cast_off + 1.5)
        tug = (pose[0] + width + 1.85 * peel, alongside_y * (1.0 - peel) + (cast_off - 3.7) * peel, 25.0 * peel, True)
        return tug, alongside_y < cast_off

    def _align_with_expanded_berth(self, motion):
        x, y, elevation, heading = motion['course_origin']
        dx, dy, z = motion['berth_destination']
        age = motion['animation_time']
        duration = max(2.8, math.hypot(dx - x, dy - y) / 3.25)
        move = self.harbor_scene._ease_motion(age, 0.0, duration)
        pose = (
            x + (dx - x) * move,
            y + (dy - y) * move,
            elevation + (z - elevation) * move,
            self._blend_course_heading(heading, 0.0, move),
        )
        tug, connected = self._berthing_tug(motion, pose)
        return pose, tug, connected, age >= duration

    def _navigate_vessel(self, motion):
        if origin := motion.get('course_origin'):
            destination_x = motion['berth_destination'][0]
            # If the hull is already inside its own open channel, adjusting
            # its position along the pier avoids a second loop around the port.
            berth = motion['berth_reference']
            pontoon = self.harbor_scene.pontoon_x(berth, dock_level=motion['waterway_layout'][0])
            length, beam = _NavalArchitecture.MODEL_PALETTE[motion['vessel_type']][:2]
            if origin[0] >= pontoon + 0.63 + length * beam / 10.0 and abs(origin[0] - destination_x) < 4.5:
                return self._align_with_expanded_berth(motion)
        if 'waterway' not in motion:
            motion['waterway'] = self._launch_waterway(motion)
        waterway = motion['waterway']
        channel, reverse = waterway[-2:]
        vessel_length, beam = _NavalArchitecture.MODEL_PALETTE[motion['vessel_type']][:2]
        z = motion['berth_destination'][2]
        canoe = motion['vessel_type'] == 'canoe_3'
        transition = max(5.8, channel / (4.5 if canoe else 7.2))
        back_time = max(6.1, reverse / 3.6) if canoe else max(5.1, reverse / 5.5)
        age = motion['animation_time']
        smooth = self.harbor_scene._ease_motion
        if age < transition:
            fraction = smooth(age, 0.0, transition)
            pose = self._launch_water_pose(waterway, channel * fraction, z)
            x, y, _, heading = pose
            # The tender passes the forequarter before drawing alongside. Give
            # the towed hull clearance from the tender throughout both turns.
            side = smooth(fraction, 0.60, 0.80)
            alongside = smooth(fraction, 0.80, 1.0)
            dock_offset = beam * vessel_length / 10.0 + (1.42 if canoe else 1.72)
            longitudinal = (0.52 * vessel_length + (2.30 if canoe else 3.10)) * (1.0 - alongside) - 0.48 * alongside
            azimuth = math.radians(heading)
            lateral = dock_offset * side
            tug = (
                x + math.sin(azimuth) * longitudinal + math.cos(azimuth) * lateral,
                y - math.cos(azimuth) * longitudinal + math.sin(azimuth) * lateral,
                heading,
                alongside >= 0.95,
            )
            connected = side < 0.48 or alongside >= 0.95
        else:
            fraction = smooth(age, transition, transition + back_time)
            pose = self._launch_water_pose(waterway, channel + reverse * fraction, z)
            tug, connected = self._berthing_tug(motion, pose)
        if origin is not None:
            orient = smooth(age, 0.0, 1.1)
            pose = (*pose[:3], self._blend_course_heading(origin[3], pose[3], orient))
        return pose, tug, connected, age >= transition + back_time

    def _wet_launch(self, motion, dt):
        kind = motion['vessel_type']
        if 'launch_wake' not in motion:
            motion['launch_wake'] = self._surface_wake(self.scene_root_node, self._tug_length(kind))
        tug = motion['tug']
        point = tug.getX(), tug.getY()
        previous = motion.get('tug_wake_position', point)
        motion['tug_wake_position'] = point
        dx, dy = point[0] - previous[0], point[1] - previous[1]
        heading = math.radians(tug.getH())
        # Only headway produces this forward-running V wake. During the
        # tender's sideways shift or backing maneuver it fades at the stern.
        headway = (dx * math.sin(heading) - dy * math.cos(heading)) / dt if dt > 0.0 else 0.0
        strength = min(0.43, headway * 0.095) if kind == 'canoe_3' else min(0.75, headway * 0.13)
        self._place_wake(motion['launch_wake'], tug, strength)

    @staticmethod
    def _place_mooring_line(line, begin, end):
        line.setPos(*begin)
        line.lookAt(*end)
        line.setSy(math.dist(begin, end))
        line.show()

    def _canoe_mooring_lines(self, record, boat, *, visible=(True, True)):
        if 'canoe_mooring_lines' not in record and any(visible):
            line = _VesselMesh()
            line.add_tube((0, 0, 0), (0, 1, 0), 0.020, 'DEBC7B', 6)
            record['canoe_mooring_lines'] = tuple(
                line.attach_vessel_mesh(self.scene_root_node, 'Canoe mooring line') for _ in range(2)
            )
        x = self.harbor_scene.pontoon_x(record['bay']) + 0.47
        for mark, (line, shown) in enumerate(zip(record.get('canoe_mooring_lines', ()), visible)):
            if not shown:
                line.hide()
                continue
            side = 1 if mark == 0 else -1
            start = self.scene_root_node.getRelativePoint(boat, Point3(-0.28, side * 0.86, 0.243))
            end = (x, record['departure'][1] + side * 1.04, 0.793 - self.tide_offset)
            self._place_mooring_line(line, start, end)

    def canoe_shore_line(self, bay):
        for record in (*self.visual_jobs.values(), *self.recent_launches):
            if record.get('bay') != bay or not record.get('canoe_mooring_lines'):
                continue
            line = record['canoe_mooring_lines'][0]
            if not line.isHidden():
                return line
        return None

    def hold_canoe_line(self, bay, hand, *, line=None):
        if line is None:
            line = self.canoe_shore_line(bay)
        if line is not None:
            self._place_mooring_line(line, line.getPos(), hand)

    def _canoe_departure(self, record, age, surface, scene_time):
        boat = record['object_node']
        x, y, z = record['departure']
        # Two lines are cast off before the tender applies power. A light canoe
        # sits steadily behind it without a motorboat's speed or deep wake.
        underway = max(0.0, age - 1.20)
        distance = 2.05 * (underway - 1.36 * (1.0 - math.exp(-underway / 1.36)))
        steer = self.harbor_scene._ease_motion(underway, 0.45, 6.0)
        heading = 17.0 * math.sin(math.pi * steer)
        angle = math.radians(heading)
        boat.setPos(x + 2.3 * steer, y - distance, z + 0.014 * math.sin(underway * 3.2))
        boat.setHpr(heading, 0.7 * math.sin(underway * 2.5), 1.3 * math.sin(underway * 2.9))
        self._follow_sea(boat, 3.0, surface, scene_time)
        self._canoe_mooring_lines(record, boat, visible=(age < 0.67, age < 1.20))
        pose = (*boat.getPos(), heading)
        tender = (pose[0] + 0.64 + 3.68 * math.sin(angle), pose[1] - 3.68 * math.cos(angle), heading, False)
        self._tow_visual_pose(record, pose, 1.0, True, launch_tug=tender, surface=surface, scene_time=scene_time)
        self._place_wake(record['wake'], record['tug'], 0.32 * (1.0 - math.exp(-underway / 1.75)))
        self._place_mesh_shadow(record['shadow_mesh'], boat)

    def _move_inbound_vehicle(self, jid, dt):
        motion = self.refit_transfer_panel[jid]
        if motion['animation_phase'] == 'floating_out':
            if self.refit_transfers.uses_drydock:
                return self._from_shore_frame((*self.harbor_scene.drydock_position(motion['vessel_type']), 0.0))
            return self._float_out(jid, motion, dt)
        self._sync_launch_waterway(self.visual_jobs[jid], motion)
        bay = motion['slipway_reference']
        z_water = motion['berth_destination'][2]
        harbor = self.harbor_scene
        if (
            motion['animation_phase'] == 'waiting_phase'
            and self.worker_or_item_order
            and self.worker_or_item_order[0] == jid
            and not self.departure_uses_berth(motion['berth_reference'], jid)
        ) and harbor.start_launch(bay, motion['vessel_type'], afloat_z=z_water, job_id=jid):
            motion['animation_phase'] = 'hoisting'
        if motion['animation_phase'] == 'waiting_phase':
            return self._from_shore_frame((*harbor.cradle_position(bay), 0.0))
        if motion['animation_phase'] == 'hoisting':
            progress = harbor.launch_progress(bay)
            if progress is not None:
                pose = self._from_shore_frame(harbor.launch_pose(bay, progress, z_water))
                if harbor.LAUNCH_SLINGS_DOWN <= progress < harbor.LAUNCH_TRAVEL:
                    self._christen(motion, self.visual_jobs[jid]['hull_mesh'], dt)
                if progress >= harbor.LAUNCH_LOWER:
                    u = harbor._ease_motion(progress, harbor.LAUNCH_LOWER, harbor.LAUNCH_RELEASE)
                    _, (tx, ty, heading, alongside), _, _ = self._navigate_vessel(motion)
                    approach = tx + (1.0 - u) * 2.1, ty - (1.0 - u) * 4.5, heading, alongside
                    self._tow_visual_pose(motion, pose, 1.0, progress >= 0.98, launch_tug=approach)
                return pose
            motion['animation_phase'] = 'sailing'
            if self.worker_or_item_order and self.worker_or_item_order[0] == jid:
                self.worker_or_item_order.pop(0)
        motion['animation_time'] += dt
        pose, tug, connected, finished = self._navigate_vessel(motion)
        if origin := motion.get('tender_origin'):
            blend = harbor._ease_motion(motion['animation_time'], 0.0, 1.2)
            tug = (
                origin[0] + (tug[0] - origin[0]) * blend,
                origin[1] + (tug[1] - origin[1]) * blend,
                self._blend_course_heading(origin[2], tug[2], blend),
                tug[3],
            )
            connected = connected and blend > 0.8
        harbor.operations_panel.clear_launch_slings(bay, pose[1])
        self._tow_visual_pose(
            motion, pose, 1.0, connected, launch_tug=tug, hull_mesh=self.visual_jobs[jid]['hull_mesh']
        )
        self._wet_launch(motion, dt)
        if finished:
            self._finish_refit_transfer(jid)
            self.finished_records.add(jid)
            self.model_mesh = None
            if motion['vessel_type'] == 'canoe_3':
                self.visual_jobs[jid]['canoe_berthed_until'] = self.harbor_scene.app.elapsed + 2.9
        return pose

    def update(self, t, dt, game):
        if self.yard_game is not game:
            self.clear_fleet_scene()
            self.yard_game = game
            self.refit_transfers.seen = game.event_serial
        self.scene_root_node.setZ(self.tide_offset)
        self.refit_transfers.update(game, dt, scene_time=t)
        visual_phases = {j['id']: _project_visual_phase(game, j) for j in game.jobs}
        scene_signature = (
            tuple(game.yard_capacity_levels.values()),
            tuple(self.harbor_scene.capacity_level_panel(key) for key in ('dock', 'slipway')),
            tuple(
                (
                    j['id'],
                    j['bay'],
                    j['location'],
                    self.step_value(j),
                    j.get('engineering', {}).get('pack', 'normal'),
                    visual_phases[j['id']],
                )
                for j in game.jobs
            ),
            tuple(self.refit_transfer_panel),
        )
        if scene_signature != self.model_mesh:
            self._sync_construction_sites(t, game, visual_phases)
            self.model_mesh = scene_signature
        sea = {'storm': 2.2, 'strong_winds': 1.7}.get(game.weather, 1.0)
        if game.breakwater_level and sea > 1.0:
            open_water = HARBOUR_WAVE_WEAR[game.weather]
            berth_swell = 1.0 + (sea - 1.0) * game.harbour_wave_exposure() / open_water
        else:
            berth_swell = sea
        occupied_slipways = self.refit_transfers.relaunch_slipways()
        occupied_slipways.update(
            m['slipway_reference']
            for m in self.refit_transfer_panel.values()
            if m['animation_phase'] in ('waiting_phase', 'hoisting')
        )
        self.harbor_scene.operations_panel.sync_small_craft_stands(game.jobs, occupied_slipways)
        work_today = {row['id'] for row in (game.shift_recap or {}).get('jobs', ()) if row['work_hours'] > 0.0}
        if game.operation_stop_reason():
            work_today.clear()
        engine_lift = self.harbor_scene.operations_panel.ongoing_engine_lift
        lifted_engine = engine_lift['lift_event']['job_id'] if engine_lift else None
        for j in game.jobs:
            jid = j['id']
            r = self.visual_jobs[jid]
            node = r['object_node']
            ground_shadow = r['shadow_mesh']
            land_surface = j['location'] in ('slipway', 'drydock')
            refit_pose = self.refit_transfers.holding_pose(jid)
            site_occupied = (
                j['location'] == 'slipway' and j['bay'] in occupied_slipways
            ) or self.drydock_worksite_held(j)
            hidden_kit = self.refit_transfers.owns(jid) or jid in self.refit_transfer_panel or site_occupied
            if r.get('kit_hidden') != hidden_kit:
                r['kit_hidden'] = hidden_kit
                for key in ('work_kit', 'paint_cover'):
                    if kit := r.get(key):
                        kit.hide() if hidden_kit else kit.show()
            if not hidden_kit:
                self._pose_work_cart(r, j, t, jid in work_today and j['started'] and bool(j['workers']), lifted_engine)
            if (
                (self.refit_transfers.owns(jid) and refit_pose is None)
                or site_occupied
                or (game.paint_outsource_pending(j) and jid not in self.refit_transfer_panel)
            ):
                node.hide()
                ground_shadow.hide()
                continue
            node.show()
            ground_shadow.show()
            if jid in self.refit_transfer_panel:
                x, y, z, h = self._move_inbound_vehicle(jid, dt)
            elif refit_pose is not None:
                x, y, z, h = refit_pose
            else:
                x, y, z = r['departure']
                if land_surface:
                    z -= self.tide_offset
                h = 0.0
            node.setPos(x, y, z)
            node.setHpr(
                h,
                0,
                0 if land_surface or jid in self.refit_transfer_panel else berth_swell * 0.37 * math.sin(t * 1.5 + jid),
            )
            if j['type'] == 'canoe_3' and not land_surface and refit_pose is None:
                berth_x, berth_y, _ = r['departure']
                near_pier = abs(x - berth_x) < 0.8 and y >= berth_y - 2.5 and z < 0.2
                self._canoe_mooring_lines(r, node, visible=(near_pier, near_pier and y >= berth_y - 1.3))
            self._place_mesh_shadow(ground_shadow, node)
            motion = self.refit_transfer_panel.get(jid)
            if (j['location'] == 'drydock' and refit_pose is None) or (
                refit_pose is not None and self.refit_transfers.inside_drydock(x, y)
            ):
                ground_shadow.setZ(self.harbor_scene.DRY_DOCK_FLOOR + 0.038 - self.tide_offset)
            elif motion and motion['animation_phase'] == 'floating_out' and y >= self.harbor_scene.DRY_DOCK_GATE_Y:
                ground_shadow.setZ(self.harbor_scene.drydock_basin.shadow_height() - self.tide_offset)
            if y >= 2 and x < -32:
                ground_shadow.setZ(1.735 - self.tide_offset)
                ground_shadow.setColorScale(1, 1, 1, 0.68)
            else:
                ground_shadow.setColorScale(1, 1, 1, 1)
            afloat = (
                not land_surface
                and r['shape_signature'][0] == 4
                and (j['status'] == 'ready' or j.get('refit'))
                and (
                    motion is None or (motion['animation_phase'] == 'floating_out' and motion['animation_time'] >= 7.0)
                )
                and (refit_pose is None or not self.refit_transfers.inside_drydock(x, y))
            )
            self._update_naval_details(r, node, j['type'], jid, t, game.weather, afloat=afloat)
        self._finish_pending_arrivals(t, dt)
        surface = self.harbor_scene.marine_surface if self.harbor_scene.shader_water_enabled else None
        for r in self.recent_launches[:]:
            elapsed_age = t - r['start_reference']
            towed = r.get('vessel_type') in FLOATING_HOMES
            assisted = 'tow_mouth_y' in r
            duration = TOW_DURATION if assisted else (17.0 if towed else 11.0)
            if elapsed_age >= duration:
                self._remove_vessel_model(r)
                self.recent_launches.remove(r)
                continue
            if r['vessel_type'] == 'canoe_3':
                self._canoe_departure(r, elapsed_age, surface, t)
                continue
            if assisted:
                self._draw_assisted_departure(r, r['object_node'], r['shadow_mesh'], elapsed_age, surface, t)
                self._update_naval_details(r, r['object_node'], r['vessel_type'], r['id'], t, game.weather, afloat=True)
                continue
            x, y, z = r['departure']
            # Each berth has a straight fairway to open water. Crossing the
            # next lane here can swing the stern through the fitting-out pier.
            movement = elapsed_age * 0.65 if towed else elapsed_age
            distance = movement**2 * (0.8 if r['harbour_exit'] else 0.55)
            moving_hull = r['object_node']
            moving_hull.setPos(x, y - distance, z + 0.065 * math.sin(elapsed_age * 2.1))
            moving_hull.setHpr(0.0, 0.0, 1.1 * math.sin(elapsed_age * 1.8))
            self._follow_sea(moving_hull, BOAT_TYPES[r['vessel_type']]['length'], surface, t)
            if towed:
                self._tow_visual_pose(
                    r, (*moving_hull.getPos(), moving_hull.getH()), 1.0, True, surface=surface, scene_time=t
                )
                moving_hull = r['tug']
            motion_fraction = min(1.0, elapsed_age / 2.5)
            if r['vessel_type'] in MOTORLESS_BOATS and not towed:
                motion_fraction *= 0.31
            self._place_wake(r['wake'], moving_hull, motion_fraction)
            self._place_mesh_shadow(r['shadow_mesh'], r['object_node'])
            self._update_naval_details(r, r['object_node'], r['vessel_type'], r['id'], t, game.weather, afloat=True)
        self.harbor_traffic_scene.update(t, dt, self.harbor_scene.marine_surface)
        self.waste_tanker.update(game, dt, surface, t)
        if self.recent_launches or self.refit_transfers.active is not None or self.waste_tanker.active is not None:
            self.transfer_waves.sync(t, surface)
