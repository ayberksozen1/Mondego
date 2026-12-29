"""Project staffing for working shifts and their forecasts."""

from collections import Counter

from yard_sim.catalogs.facilities import MEGA_YARD
from yard_sim.catalogs.trades import ROLES
from yard_sim.catalogs.workshops import PROJECT_SPECIALIST_ROLES, SHOP_TYPES
from yard_sim.resources import localized_text


class CrewDispatchOperations:
    """`Game` mixin for automatic crews: who works on which project in a shift."""

    def crew_automation_active(self):
        """Return whether crews are dispatched automatically, by the player's switch or the operations manager."""
        mode = self.leadership_mode('operations_manager')
        return self.auto_crew_enabled or mode == 'full' or (mode == 'limited' and self.management_delegation['crew'])

    def _free_auto_project_specialists(self, ordered, booked_checks):
        if not self.PROJECT_SPECIALTIES_ENABLED:
            return {}
        for job in ordered:
            if state := job.get('specialty_staff'):
                required = (
                    self.project_requirements(job)
                    if job['id'] in booked_checks and job['engineer'] and not self._missing_project_specialists(job)
                    else {}
                )
                for role, count in tuple(state['automatic'].items()):
                    if role in required:
                        continue
                    if state['assigned'][role] > count:
                        state['assigned'][role] -= count
                    else:
                        state['assigned'].pop(role)
                    state['automatic'].pop(role)
        return {role: self.free_project_specialists(role) for role in PROJECT_SPECIALIST_ROLES}

    def _assign_auto_project_specialists(self, job, free):
        state = job.get('specialty_staff')
        if (
            not free
            or not state
            or self.refit_survey_blocker(job)
            or self._refit_haul_pending(job)
            or self.drawing_blocker(job)
            or self.mega_hull_check_pending(job)
        ):
            return True
        missing = self._missing_project_specialists(job)
        if any(role in state['manual'] or free[role] < short for role, short in missing.items()):
            return False
        for role, short in missing.items():
            state['assigned'][role] = state['assigned'].get(role, 0) + short
            state['automatic'][role] = short
            free[role] -= short
        return True

    @staticmethod
    def _crew_dispatch_state(job):
        return job.get('crew_dispatch_state') or dict(
            workers={}, engineer=False, manual_crew=bool(job['workers']), manual_engineer=job['engineer']
        )

    def set_auto_crew(self, enabled):
        """Switch automatic crew dispatch on or off."""
        if type(enabled) is not bool or not self._check_open():
            return False, localized_text('crew_and_workshops.set_auto_crew.1')
        self.auto_crew_enabled = enabled
        return True, localized_text('crew_and_workshops.set_auto_crew.2') if enabled else localized_text(
            'crew_and_workshops.set_auto_crew.3'
        )

    @classmethod
    def _preserve_manual_crew(cls, job, *, engineering=False):
        state = cls._crew_dispatch_state(job)
        if engineering:
            state.update(engineer=False, manual_engineer=True)
        else:
            state.update(workers={}, manual_crew=True)
        job['crew_dispatch_state'] = state

    def enable_project_auto_crew(self, job_id):
        """Hand a project's staffing back to automatic dispatch, dropping its manual assignments."""
        job = self._job(job_id) if type(job_id) is int else None
        if not self._check_open() or not job:
            return False, localized_text('crew_and_workshops.enable_project_auto_crew.1')
        job['crew_dispatch_state'] = dict(
            workers={role: count for role, count in job['crew'].items() if count},
            engineer=job['engineer'],
            manual_crew=False,
            manual_engineer=False,
        )
        if state := job.get('specialty_staff'):
            state['manual'].clear()
            state['automatic'] = state['assigned'].copy()
        return True, localized_text('crew_and_workshops.enable_project_auto_crew.2')

    def _auto_crew_group(self, job):
        if self.paint_outsource_pending(job) or self.refit_scope_decision(job):
            return None
        if self.project_deferred_on(job['id'], self.day):
            return None
        state = self._crew_dispatch_state(job)
        crew_unassigned = state['manual_crew'] and not job['workers']
        if self._intermediate_stops(job):
            if crew_unassigned or (state['manual_engineer'] and not job['engineer']):
                return None
            return -1
        survey_state = job.get('refit_survey', {}).get('state')
        if survey_state in ('waiting', 'inspecting'):
            return -1 if survey_state == 'inspecting' else 0
        if job['status'] == 'ready':
            if job.get('quality_audit', {}).get('due'):
                return -1
            return 2 if self._auto_crew_waits_for_trial_staff(job) else 0
        if self._refit_haul_pending(job):
            if self._refit_transfer_hold(job, day=self.day) or crew_unassigned:
                return None
            return 1
        action = self._crane_action(job)
        if self.mega_hull_check_pending(job):
            return 0 if self.hull_status(job)['state'] in ('ready', 'failed') else None
        if action == 'launch':
            if not self.hull_clearance(job):
                return 0 if self.hull_status(job)['state'] in ('ready', 'failed') else None
            if self.crane_weather_hold(self.weather, launch=True) or self._free_position('dock') is None:
                return None
        elif crew_unassigned:
            return None
        elif self.stage_needs(job):
            # Materials cannot be ordered while the drawing is on hold, and its review needs the architect.
            return 1 if self.drawing_blocker(job) else None
        return None if action and self.crane_operation_hours(job, action) > self.crane_shift_hours() else 1

    def _auto_crew_waits_for_trial_staff(self, job):
        if all(self.trial_crew[role] for role in self.trial_crew_requirements(job)):
            return False
        engineering = job['engineering']
        # A vessel awaiting a captain can still need its architect for a different task.
        if (
            engineering['survey_due']
            or engineering['rework_until']
            or self.spec_can_deliver(job)
            or self.acceptance_quality_block(job)
            or self.mega_float_out_pending(job)
            or ('refit_movement' in job and job['location'] != 'dock')
        ):
            return False
        if reports := engineering['reports']:
            latest = reports[-1]
            return latest['passed'] or latest['revision'] != engineering['revision']
        return True

    def _auto_crew_prepares_refit(self, job):
        survey = job.get('refit_survey', {}).get('state') in ('waiting', 'inspecting')
        return survey or self._refit_haul_pending(job)

    def _auto_crew_worker_block(self, job):
        if self._auto_crew_prepares_refit(job):
            return self._crew_attendance_block(job, require_preferred=False)
        return self._attendance_block(job)

    def _auto_crew_add_worker(self, job, free, crew_jobs, absence_counts, *, cover_absences=False, unchecked=()):
        # Inspections and refit preparation need one attending worker.
        inspection = self._auto_crew_prepares_refit(job) or self._intermediate_stops(job)
        cover_inspection = inspection and cover_absences
        target = 1 if inspection else self.hull_crew_limit(job['type'])
        if not cover_inspection and target is not None and job['workers'] >= target:
            return False
        on_duty = self.present_crew(job) if absence_counts or cover_inspection else {}
        if cover_inspection and any(on_duty.values()):
            return False
        preferred = self.preferred_role(job)
        roles = (role for role in ROLES if free[role] and (not cover_absences or absence_counts[role]))
        roles = sorted(roles, key=lambda role: (role != preferred, -free[role]))
        for role in roles:
            # A new assignment can consume an idle worker who already covers
            # an absence on this project or another shift assignment.
            absences = absence_counts[role]
            ready_peers = (
                [
                    (other, self.present_crew(other)[role] if cover_absences or other['id'] in unchecked else 0)
                    for other in crew_jobs
                    if other is not job and other['crew'][role] and not self._auto_crew_worker_block(other)
                ]
                if absences
                else ()
            )
            limit = 1
            if cover_absences:
                # Nominal slots can include staff on leave. For a check, the
                # one-worker limit applies to the people actually on shift.
                capacity = free[role] if target is None or cover_inspection else target - job['workers']
                limit = min(free[role], capacity, absences + 1)
            for count in range(1, limit + 1):
                job['crew'][role] += count
                job['workers'] += count
                gains_attendee = True
                if absences:
                    attending = self.present_crew(job)
                    gains_attendee = attending[role] > on_duty[role] and (
                        not cover_inspection or sum(attending.values()) == 1
                    )
                if (
                    gains_attendee
                    and not self._auto_crew_worker_block(job)
                    and not any(
                        self._auto_crew_worker_block(other) or (minimum and self.present_crew(other)[role] < minimum)
                        for other, minimum in ready_peers
                    )
                ):
                    reserve = job['crew_dispatch_state']['workers']
                    reserve[role] = reserve.get(role, 0) + count
                    free[role] -= count
                    return True
                job['crew'][role] -= count
                job['workers'] -= count
        return False

    def _auto_crew_fitout_clearance(self):
        if not any(self.mega_float_out_pending(job) for job in self.jobs) or self._mega_refit_at_fitout() is not None:
            return None  # A coordinated exchange still needs both projects staffed.
        berth = MEGA_YARD['fitout_berth']
        docked = next((job for job in self.jobs if job['location'] == 'dock' and job['bay'] == berth), None)
        return docked or next(
            (job for job in self.jobs if job.get('refit_movement', {}).get('dock_bay') == berth), None
        )

    def _staff_engineering_for_shift(self, ordered):
        """Staff eligible projects in priority order and return that dispatch order."""
        clearance = self._auto_crew_fitout_clearance()
        groups = {
            job['id']: None if clearance and self.mega_float_out_pending(job) else self._auto_crew_group(job)
            for job in ordered
        }
        needs = [job for job in ordered if groups[job['id']] is not None]
        booked_checks = {job['id'] for job in needs if self._intermediate_stops(job)}
        for job in ordered:
            state = job['crew_dispatch_state']
            staffed_check = job['id'] in booked_checks and not self._missing_project_specialists(job)
            if state['engineer'] and not staffed_check and not self.engineer_assignment_locked(job):
                job['engineer'] = state['engineer'] = False
        # Keep booked checks and actionable berth clearance ahead of ordinary work.
        # A vessel blocked solely by missing trial staff uses an architect only if one is spare.
        needs.sort(
            key=lambda job: (groups[job['id']] > 1, groups[job['id']] >= 0, job is not clearance, groups[job['id']])
        )
        project_specialists = self._free_auto_project_specialists(ordered, booked_checks)
        engineers = self.free_engineers()
        for job in needs:
            state = job['crew_dispatch_state']
            if not job['engineer'] and (not engineers or state['manual_engineer']):
                continue
            # A phase cannot start with only part of its required specialist team.
            if not self._assign_auto_project_specialists(job, project_specialists):
                continue
            if not job['engineer']:
                job['engineer'] = state['engineer'] = True
                engineers -= 1
        return needs

    def _workshop_queue_candidates(self):
        """Projects that would take workers on the next shift if a workshop station were free."""
        return {
            job['id']
            for job in self.jobs
            if job['status'] == 'active'
            and job['engineer']
            and self._crane_action(job) != 'launch'
            and not self._intermediate_stops(job)
        }

    def _workshop_queue_holds(self, candidates):
        """Projects among candidates that wait behind a full workshop for the whole shift.

        Automatic crews leave them out, because their crew would stand idle; the people
        join projects that can work. A project keeps its crew when a station could free
        up during the shift. Returns {project id: (workshop, queue position)}.
        """
        held = {}
        for shop in SHOP_TYPES:
            queue = [job for job in self.shop_queue(shop) if job['id'] in candidates and not self.stage_needs(job)]
            capacity = self.shop_capacity(shop)
            ahead = queue[:capacity]
            stages_left = [self.project_stages(job)[job['stage']]['effort'] - job['progress'] for job in ahead]
            if len(ahead) == capacity and all(left > self.PLANNING_RATE for left in stages_left):
                held.update(
                    (job['id'], (shop, position)) for position, job in enumerate(queue[capacity:], capacity + 1)
                )
        return held

    def _assign_shift_workers(self, needs, selected_jobs):
        workable = {
            job['id']
            for job in needs
            if job['status'] == 'active'
            and job['engineer']
            and self._crane_action(job) != 'launch'
            and not self._intermediate_stops(job)
            and not (self.drawing_blocker(job) and self.stage_needs(job))
            and (not job['crew_dispatch_state']['manual_crew'] or not self._attendance_block(job))
        }
        # A fabrication or paint bay can only serve its configured number of jobs.
        # Take the same queue and reservations used by production.
        if not self.HOURLY_WORKSHOPS:
            for shop in SHOP_TYPES:
                queue = [job['id'] for job in self.shop_queue(shop) if job['id'] in workable]
                workable.difference_update(queue[self.shop_capacity(shop) :])
        else:
            workable.difference_update(self._workshop_queue_holds(workable))
        free = self.free_specialists()
        crew_jobs = [
            job for job in needs if job['id'] in workable or (job['engineer'] and self._intermediate_stops(job))
        ]
        waiting = [job for job in crew_jobs if not job['crew_dispatch_state']['manual_crew']]
        absence_counts = Counter(row['role'] for row in self._active_absences(self.day))
        unchecked = set()
        if selected_jobs is not None and absence_counts:
            # Unchecked projects keep their roster and any existing coverage.
            retained = [
                job
                for job in self.jobs
                if job['id'] not in selected_jobs
                and job['engineer']
                and job['workers']
                and (
                    (job['status'] == 'active' and self._crane_action(job) != 'launch') or self._intermediate_stops(job)
                )
                and self._auto_crew_group(job) is not None
            ]
            crew_jobs.extend(retained)
            unchecked = {job['id'] for job in retained}
        # One place per project on each pass leaves people on concurrent, staffed work.
        eligible = waiting
        while waiting and any(free.values()):
            waiting = [
                job
                for job in waiting
                if self._auto_crew_add_worker(job, free, crew_jobs, absence_counts, unchecked=unchecked)
            ]
        # An absent first roster slot can otherwise leave the healthy ones idle.
        while any(free[role] for role in absence_counts):
            placed = [
                self._auto_crew_add_worker(job, free, crew_jobs, absence_counts, cover_absences=True)
                for job in eligible
            ]
            if not any(placed):
                break

    def _dispatch_auto_crew(self, *, log=True, selected_jobs=None):
        if selected_jobs is None and not self.crew_automation_active():
            return ()
        if not self.jobs or self.operation_stop_reason():
            return ()
        ordered = [job for job in self._ordered_jobs() if selected_jobs is None or job['id'] in selected_jobs]
        before = {
            job['id']: (job['crew'].copy(), job['engineer'], job.get('specialty_staff', {}).get('assigned', {}).copy())
            for job in ordered
        }
        for job in ordered:
            state = self._crew_dispatch_state(job)
            job['crew_dispatch_state'] = state
            for role, count in state['workers'].items():
                job['crew'][role] -= count
                job['workers'] -= count
            state['workers'] = {}

        needs = self._staff_engineering_for_shift(ordered)
        self._assign_shift_workers(needs, selected_jobs)

        changes = []
        for job in ordered:
            crew, engineer, specialists = before[job['id']]
            assigned = job.get('specialty_staff', {}).get('assigned', {})
            if (crew, engineer, specialists) == (job['crew'], job['engineer'], assigned):
                continue
            differences = [
                (ROLES[role]['label'], job['crew'][role] - crew[role])
                for role in ROLES
                if job['crew'][role] != crew[role]
            ]
            differences.extend(
                (spec['label'], assigned.get(role, 0) - specialists.get(role, 0))
                for role, spec in PROJECT_SPECIALIST_ROLES.items()
                if assigned.get(role, 0) != specialists.get(role, 0)
            )
            if job['engineer'] != engineer:
                differences.append(('Naval architect', 1 if job['engineer'] else -1))
            old_workers = sum(crew.values())
            row = dict(
                job_id=job['id'],
                name=job['name'],
                workers_before=old_workers,
                workers_after=job['workers'],
                engineer_before=engineer,
                engineer_after=job['engineer'],
                crew_changes=tuple(differences),
            )
            changes.append(row)
            if log:
                engineer = (
                    localized_text('crew_and_workshops.dispatch_auto_crew.engineer.1')
                    if row['engineer_after']
                    else localized_text('crew_and_workshops.dispatch_auto_crew.engineer.2')
                )
                self._log(
                    localized_text('crew_and_workshops.dispatch_auto_crew.log.format.1').format(
                        name=row['name'], workers=row['workers_after'], engineer=engineer
                    )
                )
        return tuple(changes)

    def _approved_shift_projects(self, day):
        approved = getattr(self, 'next_shift_crew', None)
        if approved and approved['day'] == day:
            return set(approved['projects']).intersection(job['id'] for job in self.jobs) or None
        return None

    def _prune_shift_crew_plan(self):
        """Keep a booked shift scoped to projects still open."""
        approved = getattr(self, 'next_shift_crew', None)
        if approved is None:
            return
        projects = self._approved_shift_projects(approved['day'])
        if projects is None:
            del self.next_shift_crew
        elif len(projects) != len(approved['projects']):
            self.next_shift_crew = dict(approved, projects=sorted(projects))

    def _dispatch_shift_crew(self, *, log=True):
        """Use the approved scope on its shift, or the regular automation policy."""
        return self._dispatch_auto_crew(log=log, selected_jobs=self._approved_shift_projects(self.day))

    def _staff_work_shift(self, industrial_stop):
        """Run daily crew dispatch, retire the due plan and record staffing notices."""
        approved_crew = getattr(self, 'next_shift_crew', None)
        automatic_staff = self._dispatch_shift_crew() if not industrial_stop else ()
        if approved_crew and approved_crew['day'] == self.day:
            del self.next_shift_crew
            if industrial_stop:
                self._log('The approved crew plan could not run because the yard was closed.')
        if automatic_staff and self.leadership_mode('operations_manager') == 'full':
            self._leadership_log('operations_manager', 'crew', count=len(automatic_staff))
        if not industrial_stop:
            self._log_hr_backups()
        return len(automatic_staff), bool(approved_crew)

    def auto_crew_preview(self):
        """Preview the next shift without committing staff or counting new absences."""
        plan, _ = self._forecast_shift_opening(dispatch_crew=True)
        shift_hours = plan.crane_shift_hours()
        held = plan._workshop_queue_holds(plan._workshop_queue_candidates()) if plan.HOURLY_WORKSHOPS else {}
        rows = []
        for job in plan._ordered_jobs():
            state = plan._crew_dispatch_state(job)
            role, duration = None, None
            shop = plan.shop_for(job)
            wait_workshop = bool(
                (
                    not plan.HOURLY_WORKSHOPS
                    and shop
                    and not job['workers']
                    and sum(
                        other is not job and not plan.stage_needs(other) and not plan._attendance_block(other)
                        for other in plan.shop_queue(shop)
                    )
                    >= plan.shop_capacity(shop)
                )
                or (job['id'] in held and not job['workers'])
            )
            if job['status'] == 'active' and not plan._crane_action(job):
                role = plan.preferred_role(job)
                if (
                    not plan.operation_stop_reason()
                    and not plan._attendance_block(job)
                    and not plan.stage_needs(job)
                    and not plan._intermediate_stops(job)
                ):
                    rate = plan.production_rate(job)
                    if rate > 0:
                        effort = plan.project_stages(job)[job['stage']]['effort'] - job['progress']
                        duration = round(shift_hours * effort / rate, 1)
            rows.append(
                dict(
                    job_id=job['id'],
                    name=job['name'],
                    workers=job['workers'],
                    engineer=job['engineer'],
                    role=role,
                    duration_hours=duration,
                    wait_workshop=wait_workshop,
                    missing_specialties=plan._missing_project_specialists(job),
                    crew_manual=state['manual_crew'],
                    engineer_manual=state['manual_engineer'],
                )
            )
        return dict(day=plan.day, shift_hours=shift_hours, weather=plan.weather, rows=rows)

    @staticmethod
    def _crew_dispatch_consistent(job):
        if 'crew_dispatch_state' not in job:
            return True
        state = job['crew_dispatch_state']
        if not isinstance(state, dict) or set(state) != {'workers', 'engineer', 'manual_crew', 'manual_engineer'}:
            return False
        if any(type(state[field]) is not bool for field in ('engineer', 'manual_crew', 'manual_engineer')):
            return False
        workers = state['workers']
        if not isinstance(workers, dict) or not all(
            role in ROLES and type(count) is int and 0 < count <= job['crew'][role] for role, count in workers.items()
        ):
            return False
        return (not workers or not state['manual_crew']) and (
            not state['engineer'] or (job['engineer'] and not state['manual_engineer'])
        )
