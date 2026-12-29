"""Refits rendering for the 3D harbor."""

import math

from yard_sim.catalogs.vessels import BOAT_TYPES, FLOATING_HOMES, MOTORLESS_BOATS
from yard_sim.scene.dock_transfer import REFIT_CYCLE, sample_refit_gate
from yard_sim.scene.geometry import blend_course_heading
from yard_sim.scene.harbor import HarborScene
from yard_sim.scene.harbor_tow import TOW_DURATION, requires_departure_tug
from yard_sim.scene.vessel_design import _NavalArchitecture


class _RefitTransfers:
    """Render confirmed refit log entries using the shared lift and dry dock."""

    KINDS = ('refit_arrival', 'refit_haul', 'refit_relaunch', 'refit_departure')
    WORK_MOVEMENTS = ('refit_haul', 'refit_relaunch')
    GATE_TIME = REFIT_CYCLE.duration
    TUG_WAKE_LENGTH = 4.3

    def __init__(self, fleet):
        self.fleet, self.harbor_scene = fleet, fleet.harbor_scene
        self.pending = []
        self.active = None
        self.seen = 0

    def reset(self):
        self._finish()
        self.pending.clear()

    def _finish(self):
        if self.active is None:
            return
        motion = self.active
        self.fleet._release_tow(motion)
        for key in ('ship', 'shadow', 'wake', 'escort_wake'):
            if (node := motion.get(key)) is not None:
                node.removeNode()
        if self.uses_drydock:
            self.harbor_scene.drydock_gate_state()
        self.active = None

    @property
    def uses_drydock(self):
        return self.active is not None and self.active['steps'][0][0].startswith('dry_')

    @property
    def uses_slipway(self):
        if self.active is None:
            return False
        event = self.active['event']
        return 'slipway' in (event['location'], event.get('from_location'))

    def relaunch_slipways(self):
        """Keep the physical cradles clear until their refits are afloat."""
        occupied = {
            event['from_bay']
            for event in self.pending
            if event['kind'] == 'refit_relaunch' and event.get('from_location') == 'slipway'
        }
        if self.active is not None:
            phase, bay, _ = self.active['steps'][0]
            if phase == 'lift_relaunch':
                occupied.add(bay)
        return occupied

    def relaunch_holds_drydock(self):
        """A queued refit still rests on the blocks until its gate cycle finishes."""
        return bool(self.active and self.active['steps'][0][0] == 'dry_relaunch') or any(
            event['kind'] == 'refit_relaunch' and event.get('from_location') == 'drydock' for event in self.pending
        )

    def motion_for(self, jid):
        if self.active and self.active['event']['job_id'] == jid:
            return self.active
        return None

    def work_movement_pending(self, game):
        if self.fleet.yard_game is not game:
            return False
        return (
            bool(self.active and self.active['event']['kind'] in self.WORK_MOVEMENTS)
            or any(event['kind'] in self.WORK_MOVEMENTS for event in self.pending)
            or any(event['id'] > self.seen and event['kind'] in self.WORK_MOVEMENTS for event in game.yard_events)
        )

    def owns(self, jid):
        return self.motion_for(jid) is not None or any(e['job_id'] == jid for e in self.pending)

    def berth_cleared(self, jid):
        if any(e['job_id'] == jid and e['kind'] == 'refit_haul' for e in self.pending):
            return False
        motion = self.motion_for(jid)
        return motion is None or motion['steps'][0][0] != 'clear_berth'

    def holding_pose(self, jid):
        if self.motion_for(jid) is not None:
            return None
        queued = next((e for e in self.pending if e['job_id'] == jid), None)
        if queued is not None and queued['kind'] != 'refit_arrival':
            pose = self._station(queued, origin=True)
            if queued.get('from_location') in ('slipway', 'drydock'):
                return self.fleet._from_shore_frame(pose)
            return pose
        return None

    def inside_drydock(self, x, y):
        return abs(x - self.harbor_scene.DRY_DOCK_X) < 6.3 and y >= self.harbor_scene.DRY_DOCK_GATE_Y

    def _station(self, event, origin=False):
        location = event.get('from_location', 'dock') if origin else event['location']
        bay = event['from_bay'] if origin else event['bay']
        kind = event['kind']
        if origin and kind == 'refit_departure':
            location, bay = event['location'], event['bay']
        return (
            *self.harbor_scene.job_position(
                dict(
                    location=location,
                    bay=bay,
                    type=event['resource'],
                    mega_refit=self.fleet.yard_game.mega_required(event['resource']),
                )
            ),
            0.0,
        )

    def _arrival_or_departure(self, event):
        berth = self._station(event)
        length = BOAT_TYPES[event['resource']]['length']
        sea_y = min(-88.0, -106.0 + length * 0.33)
        sea = (berth[0], sea_y, berth[2], 0.0)
        if event['kind'] == 'refit_arrival':
            return [('water', (sea, berth), 11.0)]
        duration = TOW_DURATION if requires_departure_tug(event['resource']) else 9.0
        return [('exit', (berth, sea), duration)]

    def _exchange_build(self, event, game):
        if event['kind'] != 'refit_haul' or event['location'] != 'drydock':
            return None
        berth, day = event['from_bay'], event['day']
        # A handover may archive the build while this haul is queued behind another refit.
        for jid, motion in getattr(self.fleet, 'refit_transfer_panel', {}).items():
            if (
                motion.get('paired_refit') == event['job_id']
                and motion['float_out_day'] == day
                and motion['berth_reference'] == berth
            ):
                return jid
        return next(
            (
                job['id']
                for projects in (game.jobs, getattr(game, 'completed', ()))
                for job in projects
                if job.get('mega_build')
                and job['location'] == 'dock'
                and job['bay'] == berth
                and job.get('float_out_day') == day
            ),
            None,
        )

    def _steps(self, event, game):
        kind = event['kind']
        if kind in ('refit_arrival', 'refit_departure'):
            return self._arrival_or_departure(event)
        haul = kind == 'refit_haul'
        land = event['location'] if haul else event['from_location']
        land_bay = event['bay'] if haul else event['from_bay']
        berth = self._station(event, origin=haul)
        if land == 'drydock':
            _, y, dry_z, _ = self._station(event, origin=not haul)
            wet = (self.harbor_scene.DRY_DOCK_X, -72.0, berth[2], 0.0)
            channel = (berth, (berth[0], wet[1], berth[2], 0.0), wet)
            water = ('dock_fairway', channel if haul else channel[::-1], 7.0)
            gate = ('dry_haul' if haul else 'dry_relaunch', (wet, y, dry_z), self.GATE_TIME)
            if exchange_build := self._exchange_build(event, game):
                holding = (berth[0], -130.0, berth[2], 0.0)
                return [
                    ('clear_berth', (berth, holding), 8.0),
                    ('wait_float_out', (holding, exchange_build), 0.0),
                    ('exchange_approach', (holding, wet), 7.0),
                    gate,
                ]
            return [water, gate] if haul else [gate, water]
        wet = self.harbor_scene.launch_pose(land_bay, 1.0, berth[2])
        # Use the permanent western fairway. A fixed tow route can outlast a
        # construction phase or even a fresh breakwater order made mid-tow.
        arm_tip = min(y for arm in self.harbor_scene.HARBOUR_ARMS for _, y in arm)
        length = BOAT_TYPES[event['resource']]['length']
        fairway = min(arm_tip, wet[1] - 5.0) - length * 0.5 - self.harbor_scene.BREAKWATER_WORK_CLEARANCE
        path = (berth, (berth[0], fairway, berth[2], 0.0), (wet[0], fairway, wet[2], 0.0), wet)
        distance = sum(math.dist(a[:2], b[:2]) for a, b in zip(path, path[1:]))
        water = ('water', path if haul else path[::-1], max(8.0, distance / 13.0))
        crane = ('lift_haul' if haul else 'lift_relaunch', land_bay, self.harbor_scene.launch_duration)
        return [water, crane] if haul else [crane, water]

    def _start(self, event, game):
        jid, boat_type = event['job_id'], event['resource']
        job = game._job(jid) or next((row for row in reversed(game.completed) if row['id'] == jid), {})
        pack = job.get('engineering', {}).get('pack', 'normal')
        ship = self.fleet.build_vessel_model(boat_type, 4, self.fleet.scene_root_node, pack)
        departing_under_power = event['kind'] == 'refit_departure' and boat_type not in FLOATING_HOMES
        wake_length = (
            _NavalArchitecture.MODEL_PALETTE[boat_type][0]
            if departing_under_power
            else self.fleet._tug_length(boat_type)
        )
        shadow = self.fleet._vessel_shadow_node(boat_type)
        wake = self.fleet._transfer_wake(shadow, wake_length)
        self.active = dict(
            event=event,
            vessel_type=boat_type,
            animation_phase='refit',
            animation_time=0.0,
            ship=ship,
            wake=wake,
            shadow=shadow,
            steps=self._steps(event, game),
            lift_started=False,
        )
        if departing_under_power and requires_departure_tug(boat_type):
            self.active.update(
                departure=self._station(event)[:3], hull_mesh=ship, tow_mouth_y=self.fleet._tow_mouth_y()
            )

    @staticmethod
    def _water_pose(path, progress):
        legs = []
        for start, end in zip(path, path[1:]):
            # Approach a pier or sling in its recorded orientation, including stern-first.
            # Face across the fairway only after turning at its open-water waypoint.
            dx, dy = end[0] - start[0], end[1] - start[1]
            heading = math.degrees(math.atan2(dx, -dy)) if dx else start[3]
            departure, arrival = (*start[:3], heading), (*end[:3], heading)
            turn_distance = 8.0
            if departure != start:
                legs.append((start, departure, turn_distance))
            distance = math.dist(start[:3], end[:3])
            if distance:
                legs.append((departure, arrival, distance))
            if arrival != end:
                legs.append((arrival, end, turn_distance))
        target = sum(length for _, _, length in legs) * progress
        for start, end, length in legs:
            if target <= length:
                fraction = HarborScene._ease_motion(target, 0.0, length)
                position = tuple(a + (b - a) * fraction for a, b in zip(start[:3], end[:3]))
                heading = blend_course_heading(start[3], end[3], fraction)
                return (*position, heading)
            target -= length
        return path[-1]

    @staticmethod
    def _exchange_approach_pose(path, progress):
        start, end = path
        dx, dy = end[0] - start[0], end[1] - start[1]
        cross = HarborScene._ease_motion(progress, 0.0, 1.0)
        # Back west of the detached arm. Let the stern lead toward the gate
        # while the bow and tow stay clear of the rocks and the berthed vessel.
        heading = math.degrees(math.atan2(-6.0 * dx * progress * (1.0 - progress), dy))
        return start[0] + dx * cross, start[1] + dy * progress, start[2], heading

    @staticmethod
    def _exchange_tug_offset(progress):
        # Stay west of the green buoy as the bow passes the detached arm.
        ease = HarborScene._ease_motion
        return -3.5 * ease(progress, 0.70, 0.87) * (1.0 - ease(progress, 0.956, 1.0))

    def _hide_tug(self, motion):
        if 'tug' in motion:
            motion['tug'].hide()
            for cable in motion['tow_cables']:
                cable.hide()

    def _tow(self, motion, pose, side_shift, tug_x_offset, surface, scene_time):
        if tug_x_offset:
            self.fleet._tow_visual_pose(
                motion, pose, 1.0, True, tug_x_offset=tug_x_offset, surface=surface, scene_time=scene_time
            )
        else:
            self.fleet._parallel_tow(motion, pose, side_shift, surface=surface, scene_time=scene_time)
        motion['tug'].show()

    def _dry_pose(self, phase, station, age):
        harbor = self.harbor_scene
        wet, dock_y, dry_z = station
        offset = self.fleet.tide_offset
        frame = sample_refit_gate(
            phase, (wet, dock_y, dry_z - offset), age, harbor.DRY_DOCK_FLOOR - offset, harbor.DRY_DOCK_SEA_LEVEL
        )
        harbor.drydock_gate_state(frame.flooding, frame.opening)
        return frame.pose

    def _lift_pose(self, motion, phase, bay):
        haul = phase == 'lift_haul'
        pose = self.harbor_scene.haul_pose if haul else self.harbor_scene.launch_pose
        afloat_z = self._station(motion['event'], origin=haul)[2]
        if not motion['lift_started']:
            if self.harbor_scene.operations_panel.ongoing_engine_lift is None and not self.fleet.worker_or_item_order:
                motion['lift_started'] = self.harbor_scene.start_launch(
                    bay, motion['vessel_type'], haul=haul, afloat_z=afloat_z
                )
            return self.fleet._from_shore_frame(pose(bay, 0.0, afloat_z)), False
        progress = self.harbor_scene.launch_progress(bay)
        return self.fleet._from_shore_frame(
            pose(bay, 1.0 if progress is None else progress, afloat_z)
        ), progress is None

    def _draw(self, motion, pose, surface, scene_time):
        ship, shadow = motion['ship'], motion['shadow']
        x, y, z, h = pose
        ship.setPos(x, y, z)
        ship.setHpr(h, 0.0, 0.0)
        self.fleet._follow_sea(ship, BOAT_TYPES[motion['vessel_type']]['length'], surface, scene_time)
        self.fleet._place_mesh_shadow(shadow, ship)
        if self.inside_drydock(x, y):
            shadow.setZ(self.harbor_scene.drydock_basin.shadow_height() - self.fleet.tide_offset)
        elif x < -32.0 and y >= 2.0:
            shadow.setZ(1.735 - self.fleet.tide_offset)

    def _update_wake(self, motion, actor, dt):
        wake = motion['wake']
        if wake is None:
            return
        if actor is None:
            wake.hide()
            motion.pop('wake_position', None)
            return
        point = actor.getX(), actor.getY()
        previous = motion.get('wake_position', point)
        motion['wake_position'] = point
        dx, dy = point[0] - previous[0], point[1] - previous[1]
        speed = math.hypot(dx, dy) / dt if dt > 0.0 else 0.0
        strength = min(0.82, speed / 9.0)
        if actor == motion['ship'] and motion['vessel_type'] in MOTORLESS_BOATS:
            strength *= 0.34
        heading = math.degrees(math.atan2(dx, -dy))
        self.fleet._place_wake(wake, actor, strength, heading)

    def update(self, game, dt, *, scene_time=0.0):
        if game.event_serial != self.seen:
            self.pending.extend(
                event for event in game.yard_events if event['id'] > self.seen and event['kind'] in self.KINDS
            )
            self.seen = game.event_serial
        if self.active is None and self.pending:
            deferred_projects = set()
            float_outs = {
                jid
                for jid, motion in self.fleet.refit_transfer_panel.items()
                if motion['animation_phase'] == 'floating_out'
            }
            for index, event in enumerate(self.pending):
                jid = event['job_id']
                if jid in deferred_projects:
                    continue
                # A different vessel can move while a shared berth is occupied.
                # Keep the pending events for each boat in their recorded order.
                incoming = event['kind'] in ('refit_arrival', 'refit_relaunch')
                dry = 'drydock' in (event['location'], event.get('from_location'))
                if (incoming and self.fleet.departure_uses_berth(event['bay'], jid)) or (
                    dry and float_outs and self._exchange_build(event, game) not in float_outs
                ):
                    deferred_projects.add(jid)
                    continue
                self._start(self.pending.pop(index), game)
                break
        motion = self.active
        if motion is None:
            return
        phase, route, duration = motion['steps'][0]
        motion['animation_time'] += dt
        age = min(duration, motion['animation_time'])
        side_shift, tug_x_offset = 0.0, 0.0
        assisted_exit = 'tow_mouth_y' in motion
        if assisted_exit:
            surface = self.harbor_scene.marine_surface if self.harbor_scene.shader_water_enabled else None
            pose = self.fleet._draw_assisted_departure(
                motion, motion['ship'], motion['shadow'], age, surface, scene_time
            )
            done = age >= duration
        elif phase.startswith('lift_'):
            pose, done = self._lift_pose(motion, phase, route)
        elif phase.startswith('dry_'):
            pose, done = self._dry_pose(phase, route, age), age >= duration
        elif phase == 'wait_float_out':
            pose, build = route
            motions = self.fleet.refit_transfer_panel
            done = build not in motions and not any(
                m['animation_phase'] == 'floating_out' and not m.get('paired_refit') for m in motions.values()
            )
        elif phase == 'exchange_approach':
            progress = self.harbor_scene._ease_motion(age, 0.0, duration)
            pose, done = self._exchange_approach_pose(route, progress), age >= duration
            tug_x_offset = self._exchange_tug_offset(progress)
        else:
            pose, done = self._water_pose(route, age / duration), age >= duration
            if phase == 'dock_fairway':
                # Use the course's eased turn to reposition the tug only.
                side_shift = pose[3] / 90.0
                pose = (*pose[:3], 0.0)
        if phase == 'water' and motion['event']['kind'] == 'refit_relaunch':
            land_bay = motion['event']['from_bay']
            self.harbor_scene.operations_panel.clear_launch_slings(land_bay, pose[1])
        moving_afloat = phase in ('water', 'dock_fairway', 'clear_berth', 'wait_float_out', 'exchange_approach')
        afloat = moving_afloat or phase == 'exit' or (phase.startswith('dry_') and not self.inside_drydock(*pose[:2]))
        if not assisted_exit:
            surface = self.harbor_scene.marine_surface if afloat and self.harbor_scene.shader_water_enabled else None
            self._draw(motion, pose, surface, scene_time)
            if (
                moving_afloat
                or (phase == 'exit' and motion['vessel_type'] in FLOATING_HOMES)
                or (phase.startswith('dry_') and pose[1] < -15.0)
            ):
                self._tow(motion, pose, side_shift, tug_x_offset, surface, scene_time)
                wake_source = motion['tug']
            else:
                self._hide_tug(motion)
                wake_source = motion['ship'] if phase == 'exit' else None
            self._update_wake(motion, wake_source, dt)
        event = motion['event']
        self.fleet._update_naval_details(
            motion, motion['ship'], motion['vessel_type'], event['job_id'], scene_time, game.weather, afloat=afloat
        )
        if done:
            if phase.startswith('dry_'):
                self.harbor_scene.drydock_gate_state()
            if len(motion['steps']) == 1:
                self._finish()
            else:
                motion['steps'].pop(0)
                motion['animation_time'] = 0.0
