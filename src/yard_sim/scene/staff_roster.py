"""Crew members on the scene: spawning, standing spots, dispatch and the roster of each trade."""

import math

from yard_sim.catalogs.safety import FACILITY_MAINTENANCE
from yard_sim.catalogs.trades import STAGE_ROLES
from yard_sim.scene import shop_floor
from yard_sim.scene.worker import _YardWorker


class _StaffRoster:
    """Create the crew members, keep them in step with the roster and schedule their movement."""

    @classmethod
    def _standing_grid(cls, x, y, slot, columns):
        row, column = divmod(slot, columns)
        return x + column * cls.STANDING_STEP, y + row * cls.STANDING_STEP

    def _preparation_spots(self, trade, *, walking=False):
        layout = self.PREPARATION_WALK if walking else self.PREPARATION_SITES
        x, y, columns = layout[trade]
        return [self._standing_grid(x, y, slot, columns) for slot in range(self.PREPARATION_CAPACITY)]

    def _crew_spawn_point(self, trade):
        spots = self._preparation_spots(trade)
        for other in self.PREPARATION_SITES:
            if other != trade:
                spots.extend(self._preparation_spots(other))
        occupied = [(person.x, person.y) for person in self.crew_panel if not person.object_node.isHidden()]

        def clearance(spot):
            return min((math.dist(spot, point) for point in occupied), default=math.inf)

        return next((spot for spot in spots if clearance(spot) >= 0.78), None) or max(spots, key=clearance)

    def _show_crew_member(self, person):
        if person.object_node.isHidden():
            person.workshop_inside = person.workshop_target = person.workshop_exit = None
            person.current_intent = None
            person.x, person.y = self._crew_spawn_point(person.trade)
            person.object_node.setPos(person.x, person.y, 1.716)
        person.object_node.show()

    def _assign_standing_spots(self, crew):
        overflow, available = [], []
        assignments = []
        for trade in self.PREPARATION_SITES:
            team = [person for person in crew if person.trade == trade]
            spots = list(zip(self._preparation_spots(trade), self._preparation_spots(trade, walking=True)))
            assignments.extend(zip(team, spots))
            overflow.extend(team[len(spots) :])
            available.extend(spots[len(team) :])
        assignments.extend(zip(overflow, available))
        for person, (spot, stop) in assignments:
            if getattr(person, 'preparation_site', None) != spot and person.current_project is None:
                person.current_intent = None
            person.preparation_site = spot
            person.preparation_stop = stop
        for slot, person in enumerate(crew):
            if (
                getattr(person, 'standing_slot', None) != slot
                and person.current_intent
                and person.current_intent[0]
                in ('fire', 'incident', 'strike', 'training', 'closed', 'shelter', 'receive', 'maintenance')
            ):
                person.current_intent = None
            person.standing_slot = slot

    def _create_crew_member(self, role, worker_or_item_order, temporary_worker=False, *, spawn=None):
        p = _YardWorker(self, len(self.crew_panel), role=role)
        p.trade_roster_index = worker_or_item_order
        p.temporary_worker = temporary_worker
        p.current_intent = None
        p.workshop_inside = p.workshop_target = p.workshop_exit = None
        p.last_shop_check = None
        p.waiting_for_shutter = False
        p.initial_shift_position = False
        p.yielding_to_traffic = False
        p.is_walking = False
        p.x, p.y = self._crew_spawn_point(role) if spawn is None else spawn
        p.object_node.setPos(p.x, p.y, 1.716)
        self.crew_panel.append(p)
        return p

    def _dispatch_staff(self, g):
        first_roster = not self.crew_panel
        assignments = {role: {} for role in g.specialists}
        for job in g.jobs:
            if job['status'] != 'active':
                continue
            working, _ = g._crew_slots(job)
            for role, slots in working.items():
                assignments[role].update((slot, job['id']) for slot in slots if slot[1])
        for role, jobs_by_slot in assignments.items():
            self._sync_trade_roster(g, role, jobs_by_slot)
        self.yard_projects = {j['id']: j for j in g.jobs}
        workstations = {}
        for jid in self.yard_projects:
            job_crew = [p for p in self.crew_panel if not p.object_node.isHidden() and p.current_project == jid]
            available_groups = {role: [p for p in job_crew if p.trade == role] for role in g.specialists}
            j = self.yard_projects[jid]
            main_item = g.preferred_role(j) if hasattr(g, 'preferred_role') else STAGE_ROLES[min(j['stage'], 3)]
            trade_order = [main_item] + [role for role in available_groups if role != main_item]
            workstations[jid] = [
                available_groups[role][n]
                for n in range(max([len(v) for v in available_groups.values()] + [0]))
                for role in trade_order
                if n < len(available_groups[role])
            ]
        crew = [person for person in self.crew_panel if person.scene_role is None and not person.object_node.isHidden()]
        self._assign_standing_spots(crew)
        for p in crew:
            if first_roster:
                p.initial_shift_position = True
            jid = p.current_project
            if jid is None:
                assignment_role = ('unassigned_worker', 'quay', 0, 0, None)
            else:
                j = self.yard_projects[jid]
                order = workstations[jid].index(p)
                maximum_value = 5 if j['location'] in ('slipway', 'drydock') else 3
                assignment_role = (
                    'workstation_post' if order < maximum_value else 'support_station',
                    j['location'],
                    j['bay'],
                    order,
                    jid,
                )
            if p.duty_assignment != assignment_role:
                p.duty_assignment = assignment_role
                p.activity_step = 0
                p.current_intent = None

    def _sync_trade_roster(self, game, role, jobs_by_slot):
        """Show each model employee or its designated replacement once."""
        roster = game._career_slots(role)
        actors = [person for person in self.crew_panel if person.scene_role is None and person.trade == role]
        temporary_actor = next((person for person in actors if person.temporary_worker), None)
        permanent = {person.workforce_slot: person for person in actors if not person.temporary_worker}
        unused = [person for member, person in permanent.items() if member not in roster]
        now = {}
        for index, member in enumerate(roster):
            person = permanent.get(member)
            if person is None:
                if unused:
                    person = unused.pop()
                    person.current_intent = None
                else:
                    person = self._create_crew_member(role, index)
                    actors.append(person)
            person.workforce_slot, person.trade_roster_index = member, index
            person.linked_target('intern_assignment' if member[0] == 'intern' else '')
            now[member] = person

        day = game.day
        contract = next(
            (row for row in game.temporary_staff if row['role'] == role and row['start'] <= day <= row['end']), None
        )
        if contract:
            if temporary_actor is None:
                temporary_actor = self._create_crew_member(role, 0, True)
                actors.append(temporary_actor)
            temporary_actor.workforce_slot = ('specialist', -contract['start'])
            temporary_actor.linked_target('temporary_assignment')
            now[temporary_actor.workforce_slot] = temporary_actor

        replacements, _ = game._crew_replacements(role, roster, day)
        leave = [row for row in game.absences if row['role'] == role and row['start'] <= day <= row['end']]
        absent = set(replacements) | {game._absence_slot(row) for row in leave if 'worker' in row}
        if not any(job['crew'][role] for job in game.jobs) and any('worker' not in row for row in leave):
            # An anonymous leave still removes one actor from the unassigned pool.
            absent.add(next((member for member in roster if member not in absent), None))
        for person in actors:
            member = person.workforce_slot
            person.current_project = None
            if now.get(member) is person and member not in absent:
                person.current_project = jobs_by_slot.get(member)
                self._show_crew_member(person)
            else:
                person.object_node.hide()
                person.duty_assignment = None

    def _land_plot_center(self, b):
        return self.harbor_scene.cradle_position(b)[0]

    @staticmethod
    def _worker_quay_elevation(y):
        return 1.716 if y >= 2.3 else 0.712 + 0.98 * max(0.0, (y + 0.1) / 2.4)

    def _scheduled_shop_post(self, p):
        kind, _, _, order, jid = p.duty_assignment
        if kind != 'workstation_post' or jid is None:
            return None
        stations = self.active_shop_posts.get(jid, ())
        # The lead works the booked trade bench. A second member can staff the
        # hull hall when the same slipway build also has an active hall bay.
        return stations[order] if order < len(stations) else None

    def _prep_station(self, p, g):
        if p.temporary_worker or p.trade_roster_index:
            return None
        key = shop_floor.PREP_TRADES.get(p.trade)
        if not key or not self.shop_shift_open or not g.shop_levels[key]:
            return None
        hour = self.harbor_scene.harbor_hour()
        period = g.day, int(hour) // 2
        if p.last_shop_check == period or (key, 0) in self.active_shop_bookings:
            return None
        # A quick tool check in the first third of alternate opening hours.
        if hour % 2 < 1 / 3 or (p.current_intent == ('shop_prep', (key, 0)) and hour % 2 < 1):
            return key, 0
        return None

    def _schedule_staff_movement(self, g, active_movements, completed_delivery):
        if g.fire_days_remaining():
            selected_mode = 'fire'
        elif g.strike:
            selected_mode = 'strike'
        elif not g._check_open():
            selected_mode = 'closed'
        elif g.safety_ledger and g.safety_ledger[-1]['day'] == g.day and g.safety_ledger[-1]['incident']:
            selected_mode = 'incident'
        else:
            selected_mode = 'normal'

        jobs = {}
        work_queue = None
        for jid, j in self.yard_projects.items():
            if jid in active_movements:
                jobs[jid] = 'move', ''
            elif g.is_working(j):
                jobs[jid] = 'work', ''
            elif j['workers']:
                if work_queue is None:
                    work_queue = g.crane_queue()
                activity_reason = g.project_blocker(j, work_queue)
                jobs[jid] = activity_reason['kind'], activity_reason['text']
        maintenance_assignments = []
        if selected_mode == 'normal':
            for key in ('crane', *FACILITY_MAINTENANCE):
                row = g.maintenance_group_view(key)
                if row['service_day'] == g.day:
                    maintenance_assignments.append((key, True))
                elif row['condition'] < row['threshold'] or key in g.waterspout_damage:
                    maintenance_assignments.append((key, False))
        return dict(
            activity_mode=selected_mode,
            project_activities=jobs,
            service_checks=maintenance_assignments,
            delivery_job=completed_delivery,
        )

    def _staff_observation_point(self, job, slot):
        if job['location'] == 'drydock':
            return (29.32 + 0.78 * slot, 21.35), 'Dry dock access'
        if job['location'] == 'slipway':
            return (-31.15 + 0.82 * slot, 10.48), 'Slipway approach'
        if job.get('mega_build') or job.get('mega_refit'):
            return (25.72 - 0.83 * slot, 3.92), 'Deep-water berth approach'
        x = self._dock_walkway_x(job['bay'])
        return (x + 0.71 + 0.90 * slot, 6.14), f'Berth {job["bay"] + 1:02d} approach'
