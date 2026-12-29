"""Hull inspection before launch: bookings, findings, repairs and launch clearance."""

import random

from yard_sim.catalogs.hull_tests import HULL_INSPECTION_DAYS, HULL_TESTS
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.presentation.labels import format_number
from yard_sim.resources import localized_text


class HullInspection:
    "Inspect the hull on land before clearing it for the launch crane."

    @staticmethod
    def prepare_hull_job(job):
        """Give a job an empty hull inspection record."""
        job['hull_test'] = dict(test_due=0, repair_due=0, reports=[])

    @staticmethod
    def _hull_profile(job):
        boat = BOAT_TYPES[job['type']]
        spec = HULL_TESTS[boat['hull_material']]
        if 'propulsion' in boat:
            fee = boat['survey_fee']
            return dict(spec, inspection_cost=fee, repair_cost=fee * 2)
        return spec

    def hull_clearance(self, job):
        """Whether the job's hull is cleared for launch; jobs without a hull inspection record always are."""
        test = job.get('hull_test')
        if test is None:
            return True
        return bool(test['reports'] and min(test['reports'][-1]['scores']) >= self._hull_profile(job)['limit'])

    @staticmethod
    def land_launch_stage(job):
        # Canoes can be fully fitted and painted on the slipway.
        """The stage at which a hull built on the slipway is ready for launch."""
        return 3 if job['type'] == 'canoe_3' and not job.get('refit') else 1

    def awaiting_hull_release(self, job):
        """Whether the job has reached the stage at which its hull must be inspected before launch."""
        if job['location'] == 'slipway':
            return job['stage'] == self.land_launch_stage(job)
        return job['location'] == 'drydock' and job['stage'] == 1

    def hull_status(self, job):
        """The hull inspection state of a job with its measurements, costs, next appointment and available actions."""
        profile = self._hull_profile(job)
        test = job.get('hull_test')
        reports = test['reports'] if test else []
        report = reports[-1] if reports else None
        score = min(report['scores']) if report else None
        due = 0
        if test is None:
            state = 'not_required'
        elif test['test_due']:
            state, due = 'testing', test['test_due']
        elif test['repair_due']:
            state, due = 'repairing', test['repair_due']
        elif score is not None and score >= profile['limit']:
            state = 'passed'
        else:
            state = 'failed' if report else 'ready' if self.awaiting_hull_release(job) else 'building'
        appointment, deadline_reason = None, ''
        if state in ('ready', 'failed'):
            duration = profile['repair_days'] if state == 'failed' else HULL_INSPECTION_DAYS
            appointment, deadline_reason = self._quality_appointment(duration)
        can_book = appointment is not None and self._check_open() and self.project_engineering_staffed(job)
        measurements = report['scores'] if report else ()
        checks = [
            dict(label=label, score=value, issue=issue if value < profile['limit'] else '')
            for (label, _, issue), value in zip(profile['checks'], measurements)
        ]
        return dict(
            label=profile['label'],
            state=state,
            due=due,
            attempts=len(reports),
            inspection_cost=profile['inspection_cost'],
            repair_cost=profile['repair_cost'],
            repair_days=profile['repair_days'],
            limit=profile['limit'],
            appointment=appointment,
            deadline_reason=deadline_reason,
            can_inspect=state == 'ready' and can_book and self.cash >= profile['inspection_cost'],
            can_repair=state == 'failed' and can_book and self.cash >= profile['repair_cost'],
            score=score,
            checks=checks,
            issue=' '.join(check['issue'] for check in checks if check['issue']),
        )

    def hull_blocker(self, job):
        """A sentence explaining why the hull inspection holds the launch, or an empty string when it does not."""
        view = self.hull_status(job)
        state = view['state']
        if view['deadline_reason']:
            return view['deadline_reason']
        if state == 'ready':
            return localized_text('hull_inspection.hull_blocker.1')
        if state == 'testing':
            return f'Hull inspection runs through day {view["due"]}.'
        if state == 'failed':
            return localized_text('hull_inspection.hull_blocker.2')
        if state == 'repairing':
            return f'Hull repairs run through day {view["due"]}.'
        return ''

    def hull_wait_days(self, job):
        """The days until the job's hull can be cleared at the earliest, or 0 when it already is."""
        if self.hull_clearance(job):
            return 0
        view = self.hull_status(job)
        if view['due']:
            return view['due'] - self.day
        duration = view['repair_days'] if view['state'] == 'failed' else HULL_INSPECTION_DAYS
        earliest = self._earliest_quality_work_day(duration)
        return self.next_quality_inspection_day(earliest) - self.day

    def inspect_hull(self, job_id):
        """Pay for and book an inspection of the job's hull."""
        return self._book_hull_work(job_id, repair=False)

    def repair_hull(self, job_id):
        """Pay for and book a repair of a failed hull, which includes a reinspection."""
        return self._book_hull_work(job_id, repair=True)

    def _book_hull_work(self, job_id, *, repair):
        action = 'repair_hull' if repair else 'inspect_hull'
        key = f'hull_inspection.{action}'
        job = self._job(job_id)
        if not self._check_open() or not job:
            return False, localized_text(f'{key}.1')
        if not self.project_engineering_staffed(job):
            return False, localized_text(f'{key}.2')
        view = self.hull_status(job)
        if view['state'] != ('failed' if repair else 'ready'):
            return False, localized_text(f'{key}.3')
        if not view['can_repair' if repair else 'can_inspect']:
            return False, view['deadline_reason'] or localized_text(f'{key}.4')
        day = view['appointment']
        if repair:
            self._charge_project_rework(job, view['repair_cost'])
            message = f'{job["name"]} is undergoing hull repairs. Reinspection is scheduled for day {day}.'
        else:
            cost = view['inspection_cost']
            self._money(-cost)
            job['costs']['survey'] += cost
            message = f'Hull inspection requested for {job["name"]}. Results are due on day {day}.'
        job['hull_test']['repair_due' if repair else 'test_due'] = day
        self._log(message)
        return True, message

    def _advance_hull_checks(self, stopped):
        for job in self.jobs:
            test = job.get('hull_test')
            if not test:
                continue
            pending = 'repair_due' if test['repair_due'] else 'test_due'
            due = test[pending]
            if not due or (self.QUALITY_CALENDAR_ENABLED and due > self.day):
                continue
            if stopped:
                if not self.QUALITY_CALENDAR_ENABLED:
                    test[pending] += 1
                elif (new_day := self._postpone_inspection_booking(job, test, pending, self.day + 1)) is not None:
                    self._log(localized_text('acceptance.hull_rescheduled').format(name=job['name'], day=new_day))
            elif due == self.day or self.QUALITY_CALENDAR_ENABLED:
                self._finish_hull_check(job, repaired=pending == 'repair_due')

    def _finish_hull_check(self, job, repaired):
        test = job['hull_test']
        profile = self._hull_profile(job)
        limit = profile['limit']
        if repaired:
            # Repairs address measurements below their thresholds.
            # The same repair operation includes a reinspection.
            previous = test['reports'][-1]['scores']
            scores = [max(score, limit + 3) if score < limit else score for score in previous]
            improvement = self._adjust_phase_quality(job, 0, floor=min(scores))
            job['quality_sum'] = max(job['quality_sum'] + improvement, job['quality_work'] * min(scores))
        else:
            # Use actual construction work to measure material, experience, rush, and fatigue effects.
            # Measurement variation is specific to each project.
            quality = self.job_quality(job)
            sample = random.Random(f'inspecao-casco/{self.seed}/{job["id"]}')
            scores = [
                round(max(0, min(100, quality + offset + sample.uniform(-2.0, 2.0))), 1)
                for _, offset, _ in profile['checks']
            ]
        test['repair_due' if repaired else 'test_due'] = 0
        test['reports'].append(dict(day=self.day, scores=scores))
        if self.hull_clearance(job):
            if job['location'] == 'drydock':
                self._log(
                    localized_text('dry.hull_cleared').format(name=job['name'], score=format_number(min(scores), 1))
                )
            else:
                self._log(
                    f'{job["name"]} passed hull inspection · {format_number(min(scores), 1)}/100. Ready to launch.'
                )
        else:
            issue = self.hull_status(job)['issue']
            self._log(f'{job["name"]} failed hull inspection · {format_number(min(scores), 1)}/100. {issue}')

    def _hull_job_consistent(self, job):
        if 'hull_test' not in job:
            return True
        test = job['hull_test']
        if not isinstance(test, dict) or set(test) != {'test_due', 'repair_due', 'reports'}:
            return False
        profile = self._hull_profile(job)
        queue_bound = (
            self.slipways + self.bays - 1 + self._fire_booking_delay_bound() if self.QUALITY_CALENDAR_ENABLED else 0
        )
        for field, duration in (('test_due', HULL_INSPECTION_DAYS), ('repair_due', profile['repair_days'])):
            day = test[field]
            if type(day) is not int or (day != 0 and not self.day < day <= self.day + duration + queue_bound):
                return False
        reports = test['reports']
        if not isinstance(reports, list) or len(reports) > 2:
            return False
        last_day = job['accepted_day']
        end = job.get('delivered_day', self.day)
        for report in reports:
            if not isinstance(report, dict) or set(report) != {'day', 'scores'}:
                return False
            day, scores = report['day'], report['scores']
            if type(day) is not int or not last_day < day <= end:
                return False
            if not isinstance(scores, list) or len(scores) != len(profile['checks']):
                return False
            if not all(type(score) in (int, float) and 0 <= score <= 100 for score in scores):
                return False
            last_day = day
        approved = self.hull_clearance(job)
        pending = bool(test['test_due'] or test['repair_due'])
        if test['test_due'] and (reports or test['repair_due']):
            return False
        if test['repair_due'] and (len(reports) != 1 or approved):
            return False
        if len(reports) == 2 and (min(reports[0]['scores']) >= profile['limit'] or not approved):
            return False
        if job['stage'] == 0:
            return not reports and not pending
        if job['location'] == 'dock':
            return approved and not pending
        return True


def _schedule_hull_inspections(g):
    for job in g._ordered_jobs():
        if not g.awaiting_hull_release(job) or g.hull_clearance(job):
            continue
        status = g.hull_status(job)
        if status['can_inspect']:
            g.inspect_hull(job['id'])
        elif status['can_repair']:
            g.repair_hull(job['id'])
