"""Shift life of the crew: the shift opening, breaks, each worker's intent, destination, route and pose."""

import math

from yard_sim.catalogs.safety import FACILITY_MAINTENANCE
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.resources import localized_text
from yard_sim.scene import shop_floor
from yard_sim.scene.quayside import QuayOperations
from yard_sim.weather import SEVERE_WEATHER


class _StaffActivities:
    """Decide what each crew member does during the shift, where it goes and how it stands."""

    def note_shift_transition(self, game, mode):
        self.executed_shift = game, game.day, game.shift, mode

    def visual_shift_mode(self, game):
        if self.executed_shift and self.executed_shift[:3] == (game, game.day, game.shift):
            return self.executed_shift[3]
        return game.shift

    def _opening_seconds(self):
        if getattr(self.app, 'auto', False):
            return 1.05 / self.app.speed
        return self.SHIFT_OPENING_SECONDS

    @staticmethod
    def _break_candidate(worker, intent):
        return (
            not worker.temporary_worker
            and worker.duty_assignment[1] in ('quay', 'slipway')
            and (intent[0] == 'idle' or (intent[0] == 'work' and worker.duty_assignment[3] > 0))
        )

    def _update_shift_life(self, t, game):
        auto = getattr(self.app, 'auto', False)
        if self.shift_day != game.day:
            self.shift_day, self.shift_started = game.day, t
            if not auto:
                self.shift_breaks.clear()
                self.next_break = t + self.BREAK_START_SECONDS
        if (
            self.activity_plan['activity_mode'] != 'normal'
            or game.weather in SEVERE_WEATHER
            or self.harbor_scene.fire_response.road_reserved
        ):
            self.shift_breaks.clear()
            return
        for number, (_, _, departure) in tuple(self.shift_breaks.items()):
            if t > departure + self.BREAK_MAX_SECONDS:
                del self.shift_breaks[number]
        start = 0.24 / self.app.speed if auto else self.BREAK_START_SECONDS
        age = t - self.shift_started
        if self.shift_breaks or t < self.next_break or not start <= age <= start + 5.0:
            return
        venues = [key for key in ('canteen', 'cafe') if game.support_buildings[key]['level']]
        if not venues:
            return
        eligible = [
            p
            for p in self.crew_panel
            if p.duty_assignment
            and p.scene_role is None
            and not p.object_node.isHidden()
            and p.y < self.harbor_scene.ROAD_RAMP_START_Y
            and self._break_candidate(p, self._crew_activity_intent(p, game))
        ]
        eligible.sort(
            key=lambda p: (
                p.duty_assignment[0] != 'unassigned_worker',
                abs(p.x - self.harbor_scene.ENTRANCE_ROAD_X),
                p.n,
            )
        )
        for i, person in enumerate(eligible[:4]):
            venue = venues[i % len(venues)]
            x, y = self.harbor_scene.SUPPORT_BUILDING_SITES[venue]
            offset = i // len(venues) - 0.5 * (1 if len(eligible) > len(venues) else 0)
            destination = (x + 0.83 * offset, y - (3.85 if venue == 'canteen' else 3.77))
            self.shift_breaks[person.n] = venue, destination, t + 0.55 * i
        if eligible:
            # In fast play, let the walk finish across cosmetic day changes and
            # avoid sending another group immediately when the calendar ticks.
            self.next_break = t + 55.0

    def _shift_intent(self, p, intent, t):
        reservation = self.shift_breaks.get(p.n)
        if reservation:
            venue, destination, departure = reservation
            arrived = p.current_intent is not None and p.current_intent[0] == 'meal_break' and not p.target_point
            if not self._break_candidate(p, intent) or (arrived and p.wait_time >= self.BREAK_DWELL_SECONDS):
                self.shift_breaks.pop(p.n)
            elif t >= departure:
                return 'meal_break', (venue, destination)
        if intent[0] == 'idle' and p.n % 2 == 0 and t - self.shift_started < self._opening_seconds():
            return 'shift_start', None
        return intent

    def _crew_activity_intent(self, p, g):
        item_type, site_name, _, order, jid = p.duty_assignment
        selected_mode = self.activity_plan['activity_mode']
        if selected_mode != 'normal':
            return selected_mode, None
        if g.weather == 'storm' or (g.weather in SEVERE_WEATHER and site_name in ('dock', 'drydock')):
            return 'shelter', None
        if g.training_in_progress() and p.n % 2 == g.day % 2:
            return 'training', None
        kind, _ = self.activity_plan['project_activities'].get(jid, ('idle', ''))
        if kind == 'move':
            fleet = self.app.vessel_scene
            motion = fleet.refit_transfer_panel.get(jid)
            if motion and motion['animation_phase'] in ('waiting_phase', 'hoisting'):
                return ('signal' if order == 0 else 'clear'), motion['slipway_reference']
            return ('signal' if order == 0 else 'clear'), None
        station = self._scheduled_shop_post(p)
        if station:
            return 'shop_work', station
        if kind in ('materials', 'shipment'):
            # One representative checks the missing lot while the assigned team
            # stays at its berth or slipway rather than crowding the receiving lane.
            return ('receive', kind) if order == 0 else ('standby', kind)
        if kind == 'work':
            if (
                not self.shop_shift_open
                and item_type == 'workstation_post'
                and order < 2
                and (site_name == 'slipway' or g.shop_for(self.yard_projects[jid]))
            ):
                return 'standby', 'Outside working hours'
            return (
                ('receive', 'cargo')
                if item_type == 'support_station' and self.activity_plan['delivery_job'] == jid
                else ('work', None)
            )
        if kind in ('refit_survey', 'quality', 'quality_audit', 'survey'):
            return 'measure' if order == 0 else 'standby', kind
        if jid is not None:
            return 'standby', kind
        if (
            self.activity_plan['service_checks']
            and p.trade in ('mechanical', 'electrical')
            and p.trade_roster_index == 0
        ):
            return 'maintenance', self.activity_plan['service_checks'][p.n % len(self.activity_plan['service_checks'])]
        if (
            self.activity_plan['delivery_job'] is not None
            and p.trade in ('hull', 'mechanical')
            and p.trade_roster_index == 0
        ):
            return 'receive', 'cargo'
        prep = self._prep_station(p, g)
        return ('shop_prep', prep) if prep else ('idle', None)

    def _crew_activity_destination(self, p):
        kind, site_name, b, k, jid = p.duty_assignment
        action, detail = p.current_intent
        slot = p.standing_slot
        if action in shop_floor.SHOP_ACTIONS:
            return shop_floor.post(self.harbor_scene.workshop_doors, detail)[0]
        if action == 'meal_break':
            return detail[1]
        if action == 'shift_start':
            x, y = p.preparation_site
            return x, y - 0.11
        if action in ('fire', 'incident'):
            harbor = self.harbor_scene
            columns = [(x + index * harbor.MUSTER_STEP) for x, count in harbor.MUSTER_GROUPS for index in range(count)]
            row, column = divmod(slot, len(columns))
            return columns[column], harbor.MUSTER_FRONT + row * harbor.MUSTER_STEP
        if action == 'strike':
            return self._standing_grid(22.25, 8.55, slot, 7)
        if action in ('training', 'closed', 'shelter'):
            return self._standing_grid(19.85, QuayOperations.EAST_APRON_NORTH, slot, 7)
        if action in ('signal', 'clear'):
            if detail is not None:
                width = self.harbor_scene.GANTRY_DIMENSION_SCALES[
                    self.harbor_scene.capacity_level_panel('launch_crane')
                ][0]
                x = self._land_plot_center(detail) + width * 4.80 + 1.12
                if action == 'signal':
                    return x, 6.95
                # Queue the rest of the team along the marked apron, clear of wheels.
                return x + (k - 1) % 2 * 0.85, 7.90 + (k - 1) // 2 * 0.85
            x = (
                27.8
                if site_name == 'drydock'
                else self._land_plot_center(b) + 4.80
                if site_name == 'slipway'
                else self._dock_walkway_x(b)
            )
            return (x, 3.70) if action == 'signal' else self._standing_grid(x - 2 * self.STANDING_STEP, 4.56, k - 1, 5)
        if action == 'receive':
            return self._standing_grid(12.25, 14.0, slot, 5)
        if action == 'maintenance':
            maintenance_kind, _ = detail
            if maintenance_kind == 'crane':
                # Approach the parked receiving lift from its quay-side service aisle.
                park_x, park_y = QuayOperations.FORKLIFT_PARK
                return park_x - 1.75 - (self.STANDING_STEP if p.trade == 'electrical' else 0.0), park_y
            x, y = {'workshop': (-22.8, 9.28), 'site': (24.6, 5.68)}[maintenance_kind]
            return x + (self.STANDING_STEP if p.trade == 'electrical' else 0.0), y
        e = p.activity_step
        if kind == 'workstation_post':
            if site_name == 'drydock':
                x, y, _ = self.harbor_scene.drydock_position()
                return x - 7.40, y - 12.0 + k * 6.0 + 0.38 * (e % 2)
            job = self.yard_projects[jid]
            if self.harbor_scene.berth_site(job, b) == 'deep_berth':
                return self.harbor_scene.DEEP_PIER_X + self.DEEP_PIER_LANE_OFFSET, -49.0 + k * 11.0 + 0.38 * (e % 2)
            if site_name == 'slipway':
                passage_offset = 2.76 + 1.2 * self.harbor_scene.capacity_level_panel('slipway')
                return self._land_plot_center(b) + passage_offset, (4.65, 6.87, 9.10, 11.5, 13.82)[k] + 0.38 * (e % 2)
            centro_y = self.harbor_scene.bay_position(b)[1]
            return self._dock_walkway_x(b), centro_y + (-3.16, 0.58, 4.37)[k] + 0.38 * (e % 2)
        if kind == 'support_station':
            if site_name == 'slipway':
                return self._standing_grid(self._land_plot_center(b) + 5.70, 3.78, k - 5, 3)
            if site_name == 'drydock':
                return self._standing_grid(13.4, QuayOperations.EAST_APRON_NORTH, k - 5, 7)
            return self._standing_grid(self._dock_walkway_x(b) - 2 * self.STANDING_STEP, 3.78, k - 3, 5)
        if e % 4 == 2:
            return p.preparation_stop
        x, y = p.preparation_site
        return x, y - 0.11 * (e % 2)

    def _route_crew_member(self, p):
        origin = (p.x, p.y)
        destination = self._crew_activity_destination(p)
        action, detail = p.current_intent
        target = detail if action in shop_floor.SHOP_ACTIONS else None
        doors = self.harbor_scene.workshop_doors
        p.workshop_target = target
        if p.workshop_inside == target and target:
            p.workshop_exit = None
            self._set_worker_route(p, [destination], destination)
            return
        exit_leg, entry_leg = [], []
        if p.workshop_inside:
            p.workshop_exit = p.workshop_inside
        if p.workshop_exit:
            origin = shop_floor.apron(doors, p.workshop_exit)
            exit_leg.append(origin)
        if target:
            entry_leg.append(destination)
            destination = shop_floor.apron(doors, target)
        if not exit_leg and action in ('signal', 'clear') and detail is not None and p.x < -33.2:
            x, y = destination
            # Workers on the slipway step out laterally before the lift advances.
            exit_point = (x, max(3.87, p.y))
            if self._land_plot_center(detail) - 6.9 <= p.x < x and p.y <= 16.4:
                self._set_worker_route(p, [exit_point, destination], destination)
                return
        if not exit_leg and action in ('signal', 'clear') and detail is not None:
            x, y = destination
            if x <= p.x <= -28.5 and 4.1 <= p.y <= 16.4:
                # Existing west-apron approach is open. Each worker takes their
                # own diagonal to the assigned waiting point.
                self._set_worker_route(p, [destination], destination)
                return
        if action == 'strike' and 20.7 <= p.x <= 29.5 and 3.0 <= p.y <= 12.2:
            self._set_worker_route(p, [destination], destination)
            return
        muster = action in ('fire', 'incident')
        goal = destination
        if muster:
            x, y = destination
            group_x, columns = self.harbor_scene.MUSTER_GROUPS[int(x >= self.harbor_scene.MUSTER_GROUPS[1][0])]
            end_x = group_x + (columns - 1) * self.harbor_scene.MUSTER_STEP
            if group_x - 0.65 <= p.x <= end_x + 0.55 and 3.07 <= p.y <= self.QUAY_WALKWAY_Y:
                self._set_worker_route(p, [destination], destination)
                return
            # Begin a diagonal approach before the standing row. Personnel do not
            # turn through the exact same coordinate above each column.
            row = round((y - self.harbor_scene.MUSTER_FRONT) / self.harbor_scene.MUSTER_STEP)
            side = -1 if p.x <= x else 1
            entry_x = max(group_x - 0.95, min(end_x + 0.64, x + side * (0.99 + 0.25 * row)))
            goal = entry_x, self.QUAY_WALKWAY_Y
        entrance = self.harbor_scene.ROAD_RAMP_START_Y
        if origin[1] > entrance or goal[1] > entrance:
            gate_x = self.harbor_scene.ENTRANCE_ROAD_X + 1.15
            gate = gate_x, self.QUAY_WALKWAY_Y
            # Line up with the ramp before crossing the edge of the raised quay.
            ramp_foot = gate_x, entrance
            transverse = self.CAMPUS_PATH_Y
            if goal[1] > entrance:
                if origin[1] > entrance:
                    path = (
                        [(origin[0], transverse), (goal[0], transverse), goal] if math.dist(origin, goal) > 0.03 else []
                    )
                else:
                    path = self._quay_route(origin, gate)
                    path.extend((ramp_foot, (gate_x, transverse), (goal[0], transverse), goal))
            else:
                path = [ramp_foot, gate]
                if abs(origin[0] - gate_x) >= 0.1 or origin[1] >= transverse:
                    path[:0] = ((origin[0], transverse), (gate_x, transverse))
                path += self._quay_route(gate, goal)
        else:
            path = self._quay_route(origin, goal)
        if muster:
            path.append(destination)
        self._set_worker_route(p, exit_leg + path + entry_leg, entry_leg[-1] if entry_leg else destination)

    def _quay_route(self, origin, destination):
        pier = self.harbor_scene.DEEP_PIER_X
        on_pier = origin[1] < 2.2 and abs(origin[0] - pier) < 1.32
        to_pier = destination[1] < 2.2 and abs(destination[0] - pier) < 1.32
        if self.app.game.dry_dock_ready and (on_pier or to_pier):
            # Leave the vessel side free for working crew. Arrivals follow the
            # shore-side lane and cross between fittings at their own station.
            lane = pier + (self.DEEP_PIER_LANE_OFFSET if on_pier and origin[0] > pier else -self.DEEP_PIER_LANE_OFFSET)
            entrance = lane, self.QUAY_WALKWAY_Y
            pier_head = lane, 2.3
            if on_pier and to_pier:
                return [(lane, origin[1]), (lane, destination[1]), destination]
            if to_pier:
                return self._quay_route(origin, entrance) + [pier_head, (lane, destination[1]), destination]
            return [(lane, origin[1]), pier_head, entrance] + self._quay_route(entrance, destination)
        axis = self.harbor_scene.DRY_DOCK_X - 7.40
        access_lane = (axis, self.DRY_DOCK_ACCESS[1])
        leaving_dry_dock = abs(origin[0] - axis) < 0.92
        entering_dry_dock = abs(destination[0] - axis) < 0.92
        # Follow the basin wall to its shore walkway before changing banks.
        if leaving_dry_dock and entering_dry_dock:
            return [destination]
        departure_path = [access_lane, self.DRY_DOCK_ACCESS] if leaving_dry_dock else []
        arrival = [self.DRY_DOCK_ACCESS, access_lane] if entering_dry_dock else []
        return (
            departure_path
            + self._plan_land_route(
                departure_path[-1] if departure_path else origin, arrival[0] if arrival else destination
            )
            + arrival
            + [destination]
        )

    @staticmethod
    def _set_worker_route(worker, path, destination):
        worker.target_point = []
        previous = worker.x, worker.y
        for point in path:
            if math.dist(previous, point) > 0.03:
                worker.target_point.append(point)
                previous = point
        worker.route_destination = destination
        worker.wait_time = 0.0
        worker.yielding_to_traffic = False

    def _crew_activity_pose(self, p):
        kind, _, _, _, jid = p.duty_assignment
        j = self.yard_projects.get(jid)
        action, detail = p.current_intent
        activity_reason = self.activity_plan['project_activities'].get(jid, ('', ''))[1]
        if action in shop_floor.SHOP_ACTIONS and (
            p.target_point or p.workshop_inside != detail or math.dist((p.x, p.y), p.route_destination) > 0.36
        ):
            return (
                'pause_state',
                'Heading to the workshop' if not p.waiting_for_shutter else 'Waiting for the workshop door',
                '',
            )
        if p.yielding_to_traffic:
            return 'review_pose', localized_text('npc.traffic'), ''
        if action == 'shift_start':
            return 'inspect_pose', 'Checking equipment at the start of the shift', ''
        if action == 'meal_break':
            venue = 'Canteen' if detail[0] == 'canteen' else 'Café'
            return 'pause_state', f'Short break · {venue}', ''
        if action == 'fire':
            return (
                'evacuate_pose',
                localized_text('yard_people.status_line.3'),
                localized_text('yard_people.status_line.4'),
            )
        if action == 'strike':
            return (
                'protest_pose',
                localized_text('yard_people.status_line.1'),
                localized_text('yard_people.status_line.2'),
            )
        if action == 'training':
            return (
                'review_pose',
                localized_text('yard_people.status_line.5'),
                localized_text('yard_people.status_line.6'),
            )
        if action == 'closed':
            return (
                'review_pose',
                localized_text('yard_people.status_line.7'),
                localized_text('yard_people.status_line.8'),
            )
        if action == 'incident':
            return 'review_pose', localized_text('npc.incident'), ''
        if action == 'shelter':
            return 'review_pose', localized_text('npc.shelter'), ''
        if action == 'signal':
            return 'signal_pose', localized_text('npc.signal'), ''
        if action == 'clear':
            return (
                'review_pose',
                localized_text('yard_people.status_line.15'),
                localized_text('yard_people.status_line.16'),
            )
        if action == 'maintenance':
            menu_group, currently_repairing = detail
            name = (
                localized_text('maintenance.crane')
                if menu_group == 'crane'
                else FACILITY_MAINTENANCE[menu_group]['label']
            )
            if currently_repairing:
                return 'repair_pose', localized_text('npc.service').format(group=name), ''
            return 'measure_pose', localized_text('npc.mechanical_check').format(group=name), ''
        if action == 'receive':
            if detail == 'cargo':
                return 'carried_crate', localized_text('npc.receiving'), ''
            return 'review_pose', localized_text('npc.tracking'), activity_reason
        if action == 'measure':
            return 'measure_pose', localized_text('npc.measuring'), activity_reason
        if action == 'standby':
            return 'review_pose', localized_text('yard_people.status_line.17'), activity_reason
        if action == 'idle':
            if p.temporary_worker:
                return (
                    'review_pose',
                    localized_text('yard_people.status_line.9'),
                    localized_text('yard_people.status_line.10'),
                )
            if p.activity_step % 4 == 2:
                return 'pause_state', localized_text('people.on_break'), ''
            return 'inspect_pose', localized_text('people.inspects_gear'), ''
        if action == 'shop_prep':
            return 'measure_pose', 'Checking hand tools before a job', ''
        if action == 'shop_work':
            if detail[0] == 'painting':
                if detail[1] == 1:
                    return 'paint_pose', 'Spraying the finish in the ventilated booth', ''
                return (
                    'surface_pose',
                    'Sanding a coating sample' if detail[1] == 0 else 'Polishing and checking the finish',
                    '',
                )
            if detail[0] == 'carpentry':
                return 'saw_pose', localized_text('yard_people.status_line.19'), ''
            if detail[0] == 'workshop':
                return 'mechanical_pose', 'Fitting an assembly in the shipbuilding hall', ''
            if BOAT_TYPES[j['type']].get('hull_material') in ('steel', 'aluminium'):
                return 'weld_pose', 'Joining metal components', ''
            return 'measure_pose', 'Checking the cut dimensions', ''
        if kind == 'support_station':
            return 'carried_crate', localized_text('yard_people.status_line.21'), ''
        phase = j['stage']
        project = BOAT_TYPES[j['type']]
        material = project.get('hull_material')
        if phase in project.get('woodwork_stages', ()) and p.trade in ('carpentry', 'hull'):
            return 'saw_pose', localized_text('yard_people.status_line.22'), ''
        if p.trade == 'carpentry':
            return 'review_pose', localized_text('yard_people.status_line.23'), ''
        if p.trade == 'hull':
            if phase == 0 and material in ('steel', 'aluminium'):
                return 'weld_pose', localized_text('yard_people.status_line.24'), ''
            return 'mechanical_pose', localized_text('yard_people.status_line.25'), ''
        if p.trade == 'laminate':
            if phase == 0 and material == 'composite':
                normalized_fraction = j['progress'] / (project['stages'][0]['effort'] * j.get('work_factor', 1))
                if normalized_fraction >= 0.75:
                    return 'review_pose', localized_text('yard_people.status_line.26'), ''
                return 'laminate_pose', localized_text('yard_people.status_line.27'), ''
            return 'review_pose', localized_text('yard_people.status_line.28'), ''
        if p.trade == 'electrical':
            if phase <= 1:
                return 'electrical_pose', localized_text('yard_people.status_line.29'), ''
            return (
                'electrical_pose',
                (
                    localized_text('yard_people.status_line.30')
                    if j['type'] == 'electric'
                    else localized_text('yard_people.status_line.31')
                ),
                '',
            )
        if phase == 0:
            return 'mechanical_pose', localized_text('yard_people.status_line.32'), ''
        if phase == 1:
            return 'mechanical_pose', localized_text('yard_people.status_line.33'), ''
        return 'mechanical_pose', localized_text('yard_people.status_line.34'), ''
