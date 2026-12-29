"""Project planning: process steps, progress, the estimated finish, scheduling
rules and priorities.
"""

import math

from yard_sim.catalogs.trades import PROCESS, SCHEDULING_POLICIES
from yard_sim.catalogs.vessels import REFIT_PROFILES
from yard_sim.catalogs.workshops import SHOP_TYPES
from yard_sim.resources import localized_text


class ProjectPlanningOperations:
    """`Game` mixin for process steps, progress, scheduling rules and priorities."""

    def process_steps(self, job):
        """Return the step labels of a project's four stages; a refit's first two are empty."""
        if job.get('refit'):
            return ('', '', REFIT_PROFILES[job['type']]['work'], localized_text('game.process_steps.1'))
        return PROCESS[job['type']]

    def progress_fraction(self, job):
        """Return the share of a project's total stage effort completed, from 0 to 1."""
        steps = self.project_stages(job)
        completed = sum(step['effort'] for step in steps[: job['stage']])
        return min(1, (completed + job['progress']) / sum(step['effort'] for step in steps))

    def eta(self, job):
        "Workdays with the current crew and hull inspection. Excludes purchases and final trials."
        if self.mega_float_out_pending(job):
            if self._mega_refit_at_fitout() is not None:
                maintenance = self.maintenance_plan['day'] if self.maintenance_plan else None
                forecast = self._calendar_crane_forecast(self.day + 14, maintenance)
                return next(
                    (
                        day - self.day
                        for day, (*_, moves) in forecast.items()
                        if day > self.day and any(move['id'] == job['id'] for move in moves)
                    ),
                    None,
                )
            return next(
                (
                    days
                    for days in range(1, 15)
                    if self.mega_float_out_plan(job, day=self.day + days)['slot'] is not None
                ),
                None,
            )
        if job['status'] == 'ready':
            return 0
        if not job['workers'] or not self.project_engineering_staffed(job):
            return None
        stages = self.project_stages(job)
        pending = self.paint_outsource_pending(job)
        # The paint comes back at the start of its return day's shift, which then works on the
        # last stage: only the shifts before it are spent waiting.
        duration = max(0, job['paint_order']['return_day'] - self.day - 1) if pending else 0
        survey_state = job.get('refit_survey', {}).get('state')
        if survey_state == 'decision':
            return None
        duration += int(survey_state in ('waiting', 'inspecting'))
        hull_days = 0
        for n in range(job['stage'] + int(pending), len(stages)):
            projected = dict(job, stage=n)
            work = stages[n]['effort'] - (job['progress'] if n == job['stage'] else 0)
            rate = self.production_rate(projected)
            if rate <= 0:
                return None
            stage_days = work / rate
            if n == 0:
                # A completed hull can join the crane queue the next day.
                hull_days = math.ceil(stage_days)
            else:
                duration += stage_days
        # Launch the hull and release the crane for its next task.
        if job['location'] == 'slipway':
            duration += 1
        if job['location'] == 'drydock':
            duration += 2
        return max(1, hull_days + math.ceil(duration) + self.hull_wait_days(job))

    def set_scheduling(self, policy):
        """Set the scheduling policy; leaving manual scheduling clears the priority and reservations."""
        if not self._check_open() or policy not in SCHEDULING_POLICIES:
            return False, localized_text('game.set_scheduling.1')
        if policy != 'manual':
            self.priority_id, self.crane_reservation = 0, None
            self.shop_reservations = dict.fromkeys(SHOP_TYPES, 0)
        self.scheduling_policy = policy
        return True, f'Scheduling policy set to {SCHEDULING_POLICIES[policy]}.'

    def set_priority(self, job_id):
        """Give a project priority under manual scheduling, or clear the priority with a false id."""
        if self.scheduling_policy != 'manual':
            return False, localized_text('game.set_priority.1')
        if not self._check_open() or (job_id and not self._job(job_id)):
            return False, localized_text('game.set_priority.2')
        self.priority_id = job_id or 0
        return True, localized_text('game.set_priority.3')

    def _planning_key(self, project):
        "Use stable queue order and estimate slack at the nominal work rate."
        arrival = project.get('accepted_day', project.get('release_day', project.get('offered_day', 1)))
        fifo = (arrival, project['id'])
        if self.scheduling_policy == 'manual':
            return (project['id'] != self.priority_id, *fifo)
        if self.scheduling_policy == 'fifo':
            return fifo
        due = project['due']
        if self.scheduling_policy == 'edd':
            return (due, *fifo)
        stages = self.project_stages(project)
        remaining = sum(s['effort'] for s in stages[project.get('stage', 0) :]) - project.get('progress', 0)
        credit = 0.0
        location = project.get('location')
        if (location == 'dock' and self._free_position('dock') is None) or (
            location == 'slipway'
            and self._crane_action(project) == 'launch'
            and self._free_position('slipway') is None
            and self._free_position('dock') is not None
        ):
            credit = self.CONGESTION_CREDIT
        slack = due - self.day - remaining / self.PLANNING_RATE - credit
        return (slack, due, *fifo)

    def ordered_offers(self, offers=None):
        "Suggest an intake order while leaving contract acceptance to the player."
        return sorted(self.offers if offers is None else offers, key=self._planning_key)

    def _ordered_jobs(self):
        return sorted(self.jobs, key=self._planning_key)
