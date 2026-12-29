"""Quality control: inspection capacity and dates, intermediate inspections, audits
and defect repairs.
"""

from yard_sim.catalogs.engineering import superyacht_quality_checks
from yard_sim.catalogs.performance import (
    INTERMEDIATE_CHECK_COST,
    INTERMEDIATE_CHECK_LIMIT,
    INTERMEDIATE_REPAIR_COST,
)
from yard_sim.catalogs.quality import (
    QUALITY_AUDIT_FEE,
    QUALITY_AUDIT_LIMIT,
    QUALITY_AUDIT_REPAIR_COST,
    QUALITY_PHASE_TARGET,
)
from yard_sim.resources import localized_text


class QualityCalendarOperations:
    """`Game` mixin for quality inspections and audits."""

    def quality_inspection_capacity(self):
        """Return how many quality inspections fit in a day: two with a quality controller, otherwise one."""
        return 1 + int(self.admin_employed('quality_controller'))

    def _quality_inspection_bookings(self):
        for job in self.jobs:
            hull = job.get('hull_test', {})
            audit = job.get('quality_audit', {})
            if audit.get('state') not in ('pending', 'repair'):
                audit = {}
            for state, field in (
                (job['engineering'], 'survey_due'),
                (hull, 'test_due'),
                (hull, 'repair_due'),
                (audit, 'due'),
            ):
                if day := state.get(field, 0):
                    yield day, job, state, field

    def next_quality_inspection_day(self, earliest):
        """Find a quality inspection slot without moving existing bookings."""
        if not self.QUALITY_CALENDAR_ENABLED:
            return earliest
        booked = {}
        for day, _, _, _ in self._quality_inspection_bookings():
            if day >= earliest:
                booked[day] = booked.get(day, 0) + 1
        capacity = self.quality_inspection_capacity()
        while booked.get(earliest, 0) >= capacity:
            earliest += 1
        return earliest

    def next_playable_quality_inspection_day(self, earliest):
        """Return the next quality inspection slot from a day, or None if it falls after the campaign."""
        day = self.next_quality_inspection_day(earliest)
        return day if self.arrival_within_session(day) else None

    def _quality_deadline_message(self):
        return localized_text('quality.deadline').format(day=self.last_playable_day)

    def _earliest_quality_work_day(self, duration):
        first_day = self._first_work_day_after_fire(self.day + 1)
        return first_day + duration - 1

    def _inspection_booking_stop_reason(self):
        """A collective strike has no reopening date until workers agree to return."""
        if self.strike and self.workers_union['notice_day']:
            after_fire = self._first_work_day_after_fire(self.day + 1)
            return self.operation_stop_reason(day=after_fire)
        return ''

    def _quality_appointment(self, duration=1):
        if reason := self._inspection_booking_stop_reason():
            return None, reason
        day = self.next_playable_quality_inspection_day(self._earliest_quality_work_day(duration))
        return day, self._quality_deadline_message() if day is None else ''

    def _postpone_inspection_booking(self, job, state, field, earliest):
        if field == 'survey_due':
            # Retain the earliest retry for a paid booking if emergency repairs reopen the yard.
            day = self.acceptance_day(job, earliest, assume_emergency_repair=True)
            if day is None and self.trial_required(job):
                day = self.next_sea_trial_day(earliest, job, check_weather=False)
        else:
            day = self.next_playable_quality_inspection_day(earliest)
        if day is not None:
            state[field] = day
        elif self.timed_session:
            self._expire_inspection_booking(job, state, field)
        return day

    def _expire_inspection_booking(self, job, state, field):
        if field == 'survey_due':
            job['inspection'] = 'none'
            state[field] = 0
            message = self._acceptance_deadline_message()
        else:
            if field != 'due':
                state[field] = 0
            elif state['state'] == 'pending':
                del job['quality_audit']
            else:
                state.update(state='defect', due=0, repair_ordered=0)
            message = self._quality_deadline_message()
        self._log(f'{job["name"]} · {message}')

    def _rebook_overflow_inspections(self, *, due_only=False):
        """Reassign overflow after a capacity change or before a previously overbooked shift."""
        if not self.QUALITY_CALENDAR_ENABLED:
            return
        bookings = {}
        for day, job, state, field in self._quality_inspection_bookings():
            trial = field == 'survey_due' and self.trial_required(job)
            if due_only and (
                day > self.day
                or (trial and self._trial_sailing_window(job, self.day)[1])
                or (field == 'due' and not self.project_engineering_staffed(job))
            ):
                continue
            bookings.setdefault(max(day, self.day), []).append((day, job, state, field))
        capacity = self.quality_inspection_capacity()
        for day, slots in sorted(bookings.items()):
            # Protect the customer acceptance visit if appointments share the same date.
            slots.sort(key=lambda item: (item[0], item[3] != 'survey_due', item[1]['id']))
            for _, job, state, field in slots[capacity:]:
                new_day = self._postpone_inspection_booking(job, state, field, day + 1)
                if new_day is None:
                    continue
                message = localized_text('acceptance.capacity_rebooked').format(name=job['name'], day=new_day)
                self._log(message)

    def _advance_quality_inspection_shift(self, stopped):
        if not stopped:
            self._rebook_overflow_inspections(due_only=True)
        self._advance_hull_checks(stopped)
        self._advance_quality_audits(stopped)

    def inspect_job(self, job_id):
        """Order a paid technical inspection of a finished project."""
        return self.paid_survey(job_id)

    @staticmethod
    def _intermediate_stops(job):
        return job.get('intermediate_check', {}).get('state') in ('inspection', 'repair')

    def intermediate_inspection(self, job):
        "Show the optional inspection status during fit-out."
        check = job.get('intermediate_check')
        if check is None and (job.get('refit') or job['stage'] != 2 or job['status'] != 'active'):
            return None
        state = check['state'] if check else 'available'
        pending = (
            state in ('available', 'inspection', 'defect', 'repair')
            and not job.get('refit')
            and job['stage'] == 2
            and job['status'] == 'active'
        )
        day = self._next_project_crew_work_day(job) if pending else None
        deadline_reason = self.project_work_deadline_reason(day) if pending else ''
        allowed = (
            pending
            and not deadline_reason
            and self._check_open()
            and not self.operation_stop_reason()
            and not self._attendance_block(job, day=day)
        )
        if check is None:
            return dict(
                state='available',
                score=None,
                can_request=allowed and self.cash >= INTERMEDIATE_CHECK_COST,
                can_repair=False,
                deadline_reason=deadline_reason,
            )
        return dict(
            check,
            can_request=False,
            deadline_reason=deadline_reason,
            can_repair=allowed and check['state'] == 'defect' and self.cash >= INTERMEDIATE_REPAIR_COST,
        )

    def request_intermediate_inspection(self, job_id):
        """Book an intermediate quality inspection of a project, paying its cost."""
        job = self._job(job_id)
        view = self.intermediate_inspection(job) if job is not None else None
        if view is None:
            return False, localized_text('game.request_intermediate_inspection.1')
        if not view['can_request']:
            return False, view['deadline_reason'] or localized_text('game.request_intermediate_inspection.1')
        job['intermediate_check'] = dict(
            state='inspection', requested_day=self.day, inspected_day=0, repair_day=0, repaired_day=0, score=None
        )
        self._money(-INTERMEDIATE_CHECK_COST)
        job['costs']['survey'] = round(job['costs']['survey'] + INTERMEDIATE_CHECK_COST, 2)
        self._log(job['name'] + ' · ' + localized_text('game.request_intermediate_inspection.log.1'))
        return True, localized_text('game.request_intermediate_inspection.2')

    def repair_intermediate_defect(self, job_id):
        """Order the repair of a defect found by the intermediate inspection, charged as rework."""
        job = self._job(job_id)
        view = self.intermediate_inspection(job) if job is not None else None
        if view is None:
            return False, localized_text('game.repair_intermediate_defect.1')
        if not view['can_repair']:
            return False, view['deadline_reason'] or localized_text('game.repair_intermediate_defect.1')
        job['intermediate_check'].update(state='repair', repair_day=self.day)
        self._charge_project_rework(job, INTERMEDIATE_REPAIR_COST)
        self._log(job['name'] + ' · ' + localized_text('game.repair_intermediate_defect.log.1'))
        return True, localized_text('game.repair_intermediate_defect.2')

    def _resolve_intermediate_checks(self):
        for job in self.jobs:
            if not self._intermediate_stops(job) or self._attendance_block(job):
                continue
            check = job['intermediate_check']
            if check['state'] == 'inspection' and self.day > check['requested_day']:
                sample = round(0.6 * self.job_quality(job) + 0.4 * self.quality_factors(job)['forecast'], 1)
                found = sample < INTERMEDIATE_CHECK_LIMIT
                check.update(state='defect' if found else 'clear', inspected_day=self.day, score=sample)
                self._log(
                    job['name']
                    + ' · '
                    + (
                        localized_text('game.resolve_intermediate_checks.log.1')
                        if found
                        else localized_text('game.resolve_intermediate_checks.log.2')
                    )
                )
            elif check['state'] == 'repair' and self.day > check['repair_day']:
                # The repair corrects the work done so far: every stage with recorded work gains
                # the same 7 points, and the project's total gains exactly what the stages gained.
                work = job['quality_work']
                gain = (
                    sum(self._adjust_phase_quality(job, phase, bonus=7.0) for phase in range(3))
                    if job.get('quality_trace')
                    else 7 * work
                )
                job['quality_sum'] = min(100 * work, job['quality_sum'] + gain)
                check.update(state='repaired', repaired_day=self.day)
                self._log(job['name'] + ' · ' + localized_text('game.resolve_intermediate_checks.log.3'))

    @classmethod
    def _intermediate_consistent(cls, job, last_day):
        check = job.get('intermediate_check')
        fields = {'state', 'requested_day', 'inspected_day', 'repair_day', 'repaired_day', 'score'}
        if not isinstance(check, dict) or set(check) != fields or job.get('refit') or job['stage'] < 2:
            return False
        request, inspected, repair, done = (
            check[key] for key in ('requested_day', 'inspected_day', 'repair_day', 'repaired_day')
        )
        if any(type(day) is not int or not 0 <= day <= last_day for day in (request, inspected, repair, done)):
            return False
        if not job['accepted_day'] <= request:
            return False
        state, score = check['state'], check['score']
        if state in ('inspection', 'repair') and (job['status'] != 'active' or job['stage'] != 2):
            return False
        if state == 'inspection':
            return inspected == repair == done == 0 and score is None
        if not request < inspected or type(score) not in (int, float) or not 0 <= score <= 100:
            return False
        if state == 'clear':
            return score >= INTERMEDIATE_CHECK_LIMIT and repair == done == 0
        if score >= INTERMEDIATE_CHECK_LIMIT:
            return False
        if state == 'defect':
            return repair == done == 0
        if state == 'repair':
            return inspected <= repair and done == 0
        return state == 'repaired' and inspected <= repair < done

    @staticmethod
    def _quality_audit_terms(job, phase):
        checks = superyacht_quality_checks(job)
        required = {specific: target for _, specific, target in checks}
        minimum = required.get(phase, QUALITY_AUDIT_LIMIT)
        floor = max(QUALITY_PHASE_TARGET, minimum + 1.0)
        return dict(
            audit_limit=minimum,
            repair_target=floor,
            audit_fee=QUALITY_AUDIT_FEE * (2 if checks else 1),
            repair_fee=QUALITY_AUDIT_REPAIR_COST * (3 if checks else 1),
        )

    def quality_audit_status(self, job):
        """Return a project's quality audit: its booked state, or whether and when one can be booked, with its fees."""
        check = job.get('quality_audit')
        if check:
            terms = self._quality_audit_terms(job, check['phase'])
            needs_architect = check['state'] in (
                'pending',
                'defect',
                'repair',
            ) and not self.project_engineering_staffed(job)
            slot, reason = None, ''
            if needs_architect:
                reason = localized_text('menus.engineer_action.project_action.3')
            elif check['state'] == 'defect' and self._check_open():
                if self.cash < terms['repair_fee']:
                    reason = localized_text('quality.audit.repair_unavailable')
                else:
                    slot, reason = self._quality_appointment()
            return dict(
                check,
                can_book=False,
                can_repair=slot is not None,
                repair_day=slot,
                needs_architect=needs_architect,
                reason=reason,
                **terms,
            )
        report = self.phase_quality_report(job)
        weakest = report['weakest']
        if superyacht_quality_checks(job):
            measured = [
                row for row in report['rows'] if row['score'] is not None and row['acceptance_target'] is not None
            ]
            weakest = max(measured, key=lambda row: (row['risk_weight'], -row['score']), default=None)
        phase = weakest['phase'] if weakest else None
        terms = self._quality_audit_terms(job, phase)
        if job['status'] != 'ready' or 'delivered_day' in job:
            reason = localized_text('quality.audit.before_test')
        elif not self.admin_employed('quality_controller'):
            reason = localized_text('quality.audit.staff')
        elif not weakest:
            reason = localized_text('quality.audit.no_data')
        elif (
            job['inspection'] != 'none'
            or job['engineering']['rework_until'] > self.day
            or not self.project_engineering_staffed(job)
        ):
            reason = localized_text('quality.audit.unavailable')
        elif not self._check_open() or self.cash < terms['audit_fee']:
            reason = localized_text('quality.audit.funds')
        else:
            reason = ''
        slot = None
        if not reason:
            slot, reason = self._quality_appointment()
        return dict(
            state='available', reason=reason, phase=phase, due=slot or 0, can_book=bool(slot), can_repair=False, **terms
        )

    def schedule_quality_audit(self, job_id):
        """Book a quality audit of a project's weakest phase, paying its fee."""
        job = self._job(job_id)
        if job is None:
            return False, localized_text('quality.audit.unavailable')
        view = self.quality_audit_status(job)
        if not view['can_book']:
            return False, view.get('reason') or localized_text('quality.audit.unavailable')
        phase, due = view['phase'], view['due']
        job['quality_audit'] = dict(
            state='pending',
            phase=phase,
            booked=self.day,
            due=due,
            inspected=0,
            score=None,
            repair_ordered=0,
            repaired=0,
        )
        self._money(-view['audit_fee'])
        job['costs']['survey'] = round(job['costs']['survey'] + view['audit_fee'], 2)
        message = localized_text('quality.audit.pending').format(day=due)
        self._log(f'{job["name"]} · {message}')
        return True, message

    def repair_quality_audit(self, job_id):
        """Order the repair of a defect found by the quality audit, charged as rework."""
        job = self._job(job_id)
        view = self.quality_audit_status(job) if job is not None else None
        if not view:
            return False, localized_text('quality.audit.repair_unavailable')
        if not view['can_repair']:
            return False, view['reason'] or localized_text('quality.audit.repair_unavailable')
        due = view['repair_day']
        job['quality_audit'].update(state='repair', due=due, repair_ordered=self.day)
        self._charge_project_rework(job, view['repair_fee'])
        message = localized_text('quality.audit.repair_wait').format(day=due)
        self._log(f'{job["name"]} · {message}')
        return True, message

    def _advance_quality_audits(self, stopped):
        for job in self.jobs:
            check = job.get('quality_audit')
            if not check or not check['due'] or check['due'] > self.day:
                continue
            if stopped or not self.project_engineering_staffed(job):
                self._postpone_inspection_booking(job, check, 'due', self.day + 1)
                continue
            terms = self._quality_audit_terms(job, check['phase'])
            if check['state'] == 'pending':
                row = self.phase_quality_report(job)['rows'][check['phase']]
                score = row['score']
                good = score >= terms['audit_limit']
                check.update(state='clear' if good else 'defect', due=0, inspected=self.day, score=score)
                message = localized_text('quality.audit.clear') if good else localized_text('quality.audit.defect')
            else:
                improvement = self._adjust_phase_quality(job, check['phase'], floor=terms['repair_target'])
                job['quality_sum'] = min(100 * job['quality_work'], job['quality_sum'] + improvement)
                check.update(state='repaired', due=0, repaired=self.day)
                message = localized_text('quality.audit.repaired')
            self._log(f'{job["name"]} · {message}')

    def _quality_audit_consistent(self, job):
        check = job['quality_audit']
        keys = {'state', 'phase', 'booked', 'due', 'inspected', 'score', 'repair_ordered', 'repaired'}
        if not isinstance(check, dict) or set(check) != keys or job['status'] != 'ready':
            return False
        phase, state = check['phase'], check['state']
        if type(phase) is not int or not 0 <= phase < 4:
            return False
        trace = job.get('quality_trace')
        if not trace or not trace[phase]['work']:
            return False
        last_day = job.get('delivered_day', self.day)
        booked, inspected, ordered, repaired = (check[k] for k in ('booked', 'inspected', 'repair_ordered', 'repaired'))
        if (
            any(type(day) is not int or not 0 <= day <= last_day for day in (booked, inspected, ordered, repaired))
            or booked < job['accepted_day']
        ):
            return False
        due = check['due']
        if type(due) is not int or due < 0:
            return False
        pending = state in ('pending', 'repair')
        # Other projects can be cancelled without moving an existing appointment.
        # Capacity includes berths, slipways, and the single dry dock.
        last_possible_day = self.day + self.bays + self.slipways + 1 + self._fire_booking_delay_bound()
        if pending and (
            'delivered_day' in job or job['inspection'] != 'none' or not self.day < due <= last_possible_day
        ):
            return False
        if not pending and due:
            return False
        score = check['score']
        if state == 'pending':
            return score is None and not (inspected or ordered or repaired)
        if not booked < inspected or type(score) not in (int, float) or not 0 <= score <= 100:
            return False
        limit = self._quality_audit_terms(job, phase)['audit_limit']
        if state == 'clear':
            return score >= limit and not (ordered or repaired)
        if score >= limit:
            return False
        if state == 'defect':
            return not (ordered or repaired) and job['inspection'] == 'none' and 'delivered_day' not in job
        if state == 'repair':
            return inspected <= ordered and not repaired
        return state == 'repaired' and inspected <= ordered < repaired
