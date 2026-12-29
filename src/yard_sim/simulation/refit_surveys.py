"""Refit surveys: the hull survey before a refit, its defects and the scope the owner accepts."""

import math
import random

from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.vessels import (
    BOAT_TYPES,
    REFIT_PROFILES,
)
from yard_sim.resources import localized_text


class RefitSurveys:
    """Run the survey of a refit and settle its scope with the owner."""

    @staticmethod
    def _refit_change_spec(job, defect, *, scope=None):
        length = BOAT_TYPES[job['type']]['length']
        size = 1 + int(length >= 12) + int(length >= 22) + int(length >= 34)
        if defect == 'mechanical':
            materials, work = {'fittings': 2 * size}, 7 * size
        elif defect == 'electrical':
            materials, work = {'electronics': size}, 6 * size
        else:
            hull = BOAT_TYPES[job['type']]['hull_material']
            materials, work = {hull: 18 * size, 'coatings': 9 * size}, 9 * size
        if scope is None:
            scope = job.get('refit_survey', {}).get('scope', 'essential')
        days = 1 + size
        if scope == 'renewal':
            if defect == 'mechanical':
                materials['fittings'] += 2 * size
            elif defect == 'electrical':
                materials['electronics'] += size
                materials['fittings'] = size
            else:
                materials[hull] += 10 * size
                materials['coatings'] += 6 * size
            work += 5 + 4 * size
            days += 2 + size
        parts = sum(RESOURCE_INFO[key]['base_price'] * count for key, count in materials.items())
        charge = math.ceil((parts + 250 * work) * 1.18 / 100) * 100
        return materials, work, charge, days

    @staticmethod
    def _refit_renewal_limits(job):
        repeat = bool(job.get('returning_customer'))
        budget = round(job['price'] * (0.20 + 0.055 * repeat), 2)
        days = max(5, min(14, math.ceil(REFIT_PROFILES[job['type']]['duration'] * 0.45) + 2 * repeat))
        return budget, days

    def refit_scope_options(self, job_id):
        """Compare two scopes on the actual shift, procurement, berth and crew model."""
        job = self._job(job_id)
        if not job or job.get('refit_survey', {}).get('state') != 'decision':
            return ()
        record = job['refit_survey']
        budget, max_days = self._refit_renewal_limits(job)
        horizon = self._delivery_preview_horizon(job)
        rows = []
        for scope in ('essential', 'renewal'):
            materials, work, fee, days = self._refit_change_spec(job, record['defect'], scope=scope)
            accepted = scope == 'essential' or (fee <= budget and days <= max_days)
            projection = self._delivery_path_simulation(job_id, horizon, ('refit_scope', scope))
            rows.append(
                dict(
                    scope=scope,
                    materials=materials,
                    work=work,
                    fee=fee,
                    extra_days=days,
                    due=record['original_due'] + days,
                    inspected_day=record['inspected_day'],
                    accepted=accepted,
                    refused=scope == 'renewal' and bool(record.get('renewal_rejected_day')),
                    budget=budget,
                    max_days=max_days,
                    delivery=projection['delivery_day'],
                    blocker=projection['blocker'],
                    **projection['refit_scope'],
                )
            )
        return rows

    @staticmethod
    def _refit_survey_fee(job):
        return max(480, round(BOAT_TYPES[job['type']]['length'] * 60))

    @staticmethod
    def refit_survey_status(state):
        """The display text of a refit survey state."""
        return {
            'waiting': localized_text('refit.status_waiting'),
            'inspecting': localized_text('refit.status_inspecting'),
            'decision': localized_text('refit.status_decision'),
            'clean': localized_text('refit.status_clean'),
            'renegotiated': localized_text('refit.status_renegotiated'),
            'absorbed': localized_text('refit.status_absorbed'),
        }[state]

    @staticmethod
    def _refit_defect_label(job, defect):
        if defect == 'hull':
            hull = BOAT_TYPES[job['type']]['hull_material']
            if hull == 'wood':
                return localized_text('refit.defect_rot')
            if hull == 'composite':
                return localized_text('refit.defect_laminate')
        return {
            'mechanical': localized_text('refit.defect_mechanical'),
            'electrical': localized_text('refit.defect_electrical'),
            'hull': localized_text('refit.defect_hull'),
        }[defect]

    def refit_survey_view(self, job):
        """The job's refit survey with its fee, whether it can start, and the defect's extra scope, price and days.

        Returns None when the job has no refit survey.
        """
        record = job.get('refit_survey')
        if not record:
            return None
        view = dict(
            record,
            survey_fee=self._refit_survey_fee(job),
            can_start=False,
            materials={},
            work=0,
            extra_price=0,
            extra_days=0,
            defect_label='',
            deadline_reason='',
        )
        if record['state'] in ('waiting', 'inspecting'):
            day = self._next_project_crew_work_day(job)
            view['deadline_reason'] = self.project_work_deadline_reason(day)
            view['can_start'] = (
                record['state'] == 'waiting'
                and self._check_open()
                and not self.operation_stop_reason()
                and not view['deadline_reason']
                and self.cash >= view['survey_fee']
                and self._refit_survey_staffed(job, day=day)
            )
        if record['defect']:
            materials, work, charge, days = self._refit_change_spec(job, record['defect'])
            view.update(
                materials=materials,
                work=work,
                extra_price=charge,
                extra_days=days,
                defect_label=self._refit_defect_label(job, record['defect']),
            )
        return view

    def _refit_survey_staffed(self, job, *, day=None):
        return self.project_engineering_staffed(job) and not self._crew_attendance_block(
            job, day=day, require_preferred=False
        )

    def start_refit_survey(self, job_id):
        """Pay for and start the inspection of a refit vessel waiting for its survey."""
        job = self._job(job_id)
        view = self.refit_survey_view(job) if job else None
        if not view:
            return False, localized_text('refit.cannot_start')
        if not view['can_start']:
            return False, view['deadline_reason'] or localized_text('refit.cannot_start')
        self._money(-view['survey_fee'])
        job['costs']['survey'] += view['survey_fee']
        job['refit_survey'].update(state='inspecting', started_day=self.day)
        message = localized_text('refit.started')
        self._log(f'{job["name"]} · {message}')
        return True, message

    @staticmethod
    def refit_survey_blocker(job):
        """The status text of a refit survey that still holds the work, or an empty string when none does."""
        record = job.get('refit_survey')
        if record and record['state'] in ('waiting', 'inspecting', 'decision'):
            return RefitSurveys.refit_survey_status(record['state'])
        return ''

    @staticmethod
    def refit_scope_decision(job):
        """The survey is complete. Only the owner's choice can release the repair."""
        if job.get('refit_survey', {}).get('state') == 'decision':
            return RefitSurveys.refit_survey_status('decision')
        return ''

    def _advance_refit_surveys(self, *, stopped):
        if stopped or not self.PRODUCTION_VARIANCE_ENABLED:
            return
        for job in self.jobs:
            record = job.get('refit_survey')
            if (
                not record
                or record['state'] != 'inspecting'
                or self.day <= record['started_day']
                or self.project_deferred_on(job['id'], self.day)
                or not self._refit_survey_staffed(job)
            ):
                continue
            # Forecasts show the quoted base scope before the real inspection reveals defects.
            draw = (
                1.0
                if getattr(self, 'PROJECTING_DELIVERY', False)
                else random.Random(f'refit-survey/{self.seed}/{job["id"]}').random()
            )
            defect = 'mechanical' if draw < 0.24 else 'electrical' if draw < 0.45 else 'hull' if draw < 0.65 else ''
            if not self.propulsion_kit(job)[0]:
                defect = 'hull' if draw < 0.52 else ''
            if defect == 'hull' and (move := job.get('refit_movement')) and move['site'] == 'dock':
                move['site'] = self._refit_land_site(job['type'])
            record.update(state='decision' if defect else 'clean', inspected_day=self.day, defect=defect)
            message = self._refit_defect_label(job, defect) if defect else localized_text('refit.status_clean')
            self._log(f'{job["name"]} · {message}')

    def respond_refit_survey(self, job_id, renegotiate):
        """Settle a found defect with the essential repair, renegotiating its price and days or absorbing the cost."""
        job = self._job(job_id)
        if (
            not self._check_open()
            or type(renegotiate) is not bool
            or not job
            or job.get('refit_survey', {}).get('state') != 'decision'
        ):
            return False, localized_text('refit.cannot_respond')
        return self._resolve_refit_scope(job, 'essential', charged=renegotiate)

    def submit_refit_scope(self, job_id, scope, inspected_day):
        """Propose the essential or renewal repair scope for a found defect at an extra charge.

        ``inspected_day`` must match the survey. An owner who finds a renewal too expensive or too long rejects it
        and the survey stays open for another decision.
        """
        job = self._job(job_id) if type(job_id) is int else None
        record = job.get('refit_survey', {}) if job else {}
        if (
            not self._check_open()
            or not isinstance(scope, str)
            or scope not in ('essential', 'renewal')
            or type(inspected_day) is not int
            or record.get('state') != 'decision'
            or record['inspected_day'] != inspected_day
            or (scope == 'renewal' and record.get('renewal_rejected_day'))
        ):
            return False, localized_text('refit.cannot_respond')
        if scope == 'renewal':
            _, _, fee, days = self._refit_change_spec(job, record['defect'], scope=scope)
            budget, max_days = self._refit_renewal_limits(job)
            if fee > budget or days > max_days:
                record['renewal_rejected_day'] = self.day
                message = localized_text('refit.rejected')
                self._log(f'{job["name"]} · {message}')
                return True, message
        return self._resolve_refit_scope(job, scope, charged=True)

    def _resolve_refit_scope(self, job, scope, *, charged):
        record = job['refit_survey']
        state = 'renegotiated' if charged else 'absorbed'
        if charged:
            _, _, _, days = self._refit_change_spec(job, record['defect'], scope=scope)
            job['due'] += days
        if scope == 'renewal':
            record['scope'] = 'renewal'
        record.update(state=state, decision_day=self.day)
        message = self.refit_survey_status(state)
        self._log(f'{job["name"]} · {message}')
        return True, message

    def _plan_refit_surveys(self):
        """Forecasts allow the buyer to authorize a pending diagnostic, without seeing its outcome."""
        if self.PRODUCTION_VARIANCE_ENABLED:
            for job in self.jobs:
                if job.get('refit_survey', {}).get('state') == 'waiting':
                    self.start_refit_survey(job['id'])

    def _refit_survey_consistent(self, job):
        record = job['refit_survey']
        fields = {'state', 'started_day', 'inspected_day', 'decision_day', 'defect', 'original_due'}
        if (
            not job.get('refit')
            or not isinstance(record, dict)
            or set(record) - {'scope', 'renewal_rejected_day'} != fields
        ):
            return False
        state, defect = record['state'], record['defect']
        if state not in ('waiting', 'inspecting', 'decision', 'clean', 'renegotiated', 'absorbed'):
            return False
        started, inspected, decision, original = (
            record[key] for key in ('started_day', 'inspected_day', 'decision_day', 'original_due')
        )
        if (
            any(type(value) is not int for value in (started, inspected, decision, original))
            or not 1 <= original <= 10**9
        ):
            return False
        last = job.get('delivered_day', self.day)
        scope_due = self.performance_due(job)
        if 'scope' in record and (
            record['scope'] != 'renewal' or state != 'renegotiated' or 'renewal_rejected_day' in record
        ):
            return False
        if 'renewal_rejected_day' in record:
            rejected = record['renewal_rejected_day']
            if (
                state not in ('decision', 'renegotiated', 'absorbed')
                or type(rejected) is not int
                or not inspected <= rejected <= (decision or last)
            ):
                return False
        if state in ('waiting', 'inspecting', 'decision') and (job['stage'] != 2 or job['started']):
            return False
        if state == 'waiting':
            return started == inspected == decision == 0 and defect == '' and scope_due == original
        if not job['accepted_day'] <= started <= last or job['costs']['survey'] < self._refit_survey_fee(job):
            return False
        if state == 'inspecting':
            return inspected == decision == 0 and defect == '' and scope_due == original
        if not started < inspected <= last:
            return False
        if state == 'clean':
            return decision == 0 and defect == '' and scope_due == original
        if defect not in ('mechanical', 'electrical', 'hull'):
            return False
        if 'scope' in record or 'renewal_rejected_day' in record:
            _, _, fee, days = self._refit_change_spec(job, defect, scope='renewal')
            budget, max_days = self._refit_renewal_limits(job)
            if (fee <= budget and days <= max_days) != ('scope' in record):
                return False
        if state == 'decision':
            return decision == 0 and scope_due == original
        return inspected <= decision <= last and scope_due == original + (
            self._refit_change_spec(job, defect)[3] if state == 'renegotiated' else 0
        )
