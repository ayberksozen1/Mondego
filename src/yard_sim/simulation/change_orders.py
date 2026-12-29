"""Change orders and delivery extensions of a signed contract."""

import random

from yard_sim.catalogs.vessels import (
    BOAT_TYPES,
)
from yard_sim.resources import localized_text
from yard_sim.simulation.refit_surveys import RefitSurveys


class ChangeOrders:
    """Quote, accept and apply change orders and delivery extensions."""

    @staticmethod
    def _change_order_spec(job):
        length = BOAT_TYPES[job['type']]['length']
        units = 1 + int(length >= 16) + int(length >= 28)
        return units, 6 * units

    @staticmethod
    def change_order_fee(job):
        """The fee of a job's scope change: the renegotiated refit fee, the accepted change-order fee, or 0."""
        survey = job.get('refit_survey')
        if survey and survey['state'] == 'renegotiated':
            return RefitSurveys._refit_change_spec(job, survey['defect'])[2]
        record = job.get('change_order')
        return record['fee'] if record and record['state'] == 'accepted' else 0

    @staticmethod
    def delivery_extension_days(job):
        """The days an accepted delivery extension added to the due date, or 0 when none was accepted."""
        record = job.get('delivery_extension')
        return record['proposed_due'] - record['original_due'] if record and record['state'] == 'accepted' else 0

    @classmethod
    def performance_due(cls, job):
        """Deadline for quality premiums and punctuality, retaining agreed scope changes."""
        return job['due'] - cls.delivery_extension_days(job)

    @staticmethod
    def _extension_limit(job, day, original_due):
        # More advance notice and satisfied repeat business allow more flexibility.
        allowance = min(14, 3 + (original_due - day) // 2 + 3 * job['returning_customer'])
        if job.get('tender_program') or job.get('negotiation', {}).get('mode') == 'rush':
            allowance = min(3, allowance)
        return allowance

    @staticmethod
    def _extension_fee(job, days):
        return round(job['price'] * (0.004 + 0.003 * days), 2)

    @classmethod
    def _delivery_extension_consistent(cls, job, last_day):
        record = job['delivery_extension']
        fields = {'day', 'original_due', 'proposed_due', 'state', 'fee'}
        if not isinstance(record, dict) or set(record) != fields:
            return False
        day, original_due, proposed_due = (record[key] for key in ('day', 'original_due', 'proposed_due'))
        fee, state = record['fee'], record['state']
        if (
            any(type(value) is not int for value in (day, original_due, proposed_due))
            or not job['accepted_day'] <= day <= last_day
            or not day < original_due < proposed_due <= 10**9
            or proposed_due - original_due > 240
            or state not in ('accepted', 'rejected')
            or type(fee) not in (int, float)
            or type(job.get('returning_customer')) is not bool
        ):
            return False
        change, survey, negotiated = (job.get(key, {}) for key in ('change_order', 'refit_survey', 'negotiation'))
        if not all(isinstance(row, dict) for row in (change, survey, negotiated)):
            return False
        days = proposed_due - original_due
        accepted = days <= cls._extension_limit(job, day, original_due)
        if state != ('accepted' if accepted else 'rejected') or fee != (
            cls._extension_fee(job, days) if accepted else 0
        ):
            return False
        if survey:
            status = survey.get('state')
            settled = survey.get('inspected_day') if status == 'clean' else survey.get('decision_day')
            if (
                status not in ('clean', 'renegotiated', 'absorbed')
                or type(settled) is not int
                or not 0 < settled <= day
            ):
                return False
        if change:
            requested, resolved = change.get('requested_day'), change.get('resolved_day')
            if type(requested) is not int or type(resolved) is not int:
                return False
            if requested <= day and not requested <= resolved <= day:
                return False
            if change.get('state') == 'accepted' and resolved > day:
                return original_due == change.get('original_due')
        return original_due == cls.performance_due(job)

    @staticmethod
    def pre_change_due(job):
        """The due date a job had before its refit renegotiation or change order."""
        survey = job.get('refit_survey')
        if survey:
            return survey['original_due']
        record = job.get('change_order')
        return record['original_due'] if record else ChangeOrders.performance_due(job)

    @staticmethod
    def _can_change_scope(job):
        return (
            not job.get('refit')
            and job['status'] == 'active'
            and (job['stage'] < 2 or (job['stage'] == 2 and not job['started']))
        )

    @classmethod
    def _valid_change_quote(cls, job, fee, extra_days):
        units, _ = cls._change_order_spec(job)
        return (
            type(fee) is int
            and 6000 * units <= fee <= 12500 * units
            and fee % (500 * units) == 0
            and type(extra_days) is int
            and 0 <= extra_days <= 6
        )

    @classmethod
    def change_order_limit(cls, job, extra_days):
        """The highest change-order fee the customer accepts with the given extra days."""
        units, _ = cls._change_order_spec(job)
        return units * (12000 - 500 * extra_days)

    def change_order_view(self, job):
        """The job's change order with its quote limits and work estimate, or None when there is none."""
        record = job.get('change_order')
        if record is None:
            return None
        units, effort = self._change_order_spec(job)
        drawing = job.get('production_drawing')
        if drawing:
            rate = self.production_rate(dict(job, stage=2))
            hours = round(effort / rate * self.crane_shift_hours(), 1) if rate else None
        else:
            hours = None
        return dict(
            record,
            units=units,
            effort=effort,
            default_fee=8000 * units,
            default_days=3,
            min_fee=6000 * units,
            max_fee=12500 * units,
            fee_step=500 * units,
            max_days=6,
            work_hours=hours,
            drawing_fee=self._drawing_fee(job, 2) if drawing else 0,
        )

    def _advance_change_orders(self):
        if not self.CHANGE_ORDERS_ENABLED:
            return
        for job in self.jobs:
            existing = job.get('change_order')
            eligible = self._can_change_scope(job) and self.day < job['due']
            if existing is not None:
                if existing['state'] == 'pending' and not eligible:
                    existing.update(state='expired', resolved_day=self.day)
                continue
            if (
                not eligible
                or not self._check_open()
                or self.day < job['accepted_day'] + 2
                or (job['stage'] == 0 and not job['started'])
            ):
                continue
            chance = random.Random(f'alteracao-projeto/{self.seed}/{job["id"]}').random()
            if chance < 0.35:
                job['change_order'] = dict(
                    requested_day=self.day,
                    resolved_day=0,
                    state='pending',
                    original_due=self.performance_due(job),
                    fee=0,
                    extra_days=0,
                )
                self._log(f'{job["name"]} · The customer requested additional navigation equipment.')

    def respond_change_order(self, job_id, fee=None, extra_days=None):
        """Quote or decline a pending change order.

        With no fee and no extra days the request is declined. A quote within the customer's limit is accepted: it moves
        the due date by the extra days and sends the production drawing back for revision.
        """
        job = self._job(job_id)
        record = job.get('change_order') if job is not None else None
        if (
            not self._check_open()
            or record is None
            or record['state'] != 'pending'
            or not self._can_change_scope(job)
            or self.day >= job['due']
        ):
            return False, localized_text('commercial.respond_change_order.1')
        if fee is None and extra_days is None:
            state, fee, extra_days, message = 'declined', 0, 0, localized_text('commercial.respond_change_order.2')
        elif not self._valid_change_quote(job, fee, extra_days) or job['due'] + extra_days > 10**9:
            return False, localized_text('commercial.respond_change_order.3')
        elif fee > self.change_order_limit(job, extra_days):
            state, message = 'rejected', localized_text('commercial.respond_change_order.4')
        else:
            state, message = 'accepted', localized_text('commercial.respond_change_order.5')
            job['due'] += extra_days
            if drawing := job.get('production_drawing'):
                drawing.update(revision=2, review_day=0)
        record.update(state=state, resolved_day=self.day, fee=fee, extra_days=extra_days)
        self._log(f'{job["name"]} · {message}')
        return True, message

    def _change_order_consistent(self, job):
        record = job['change_order']
        keys = {'requested_day', 'resolved_day', 'state', 'original_due', 'fee', 'extra_days'}
        if job.get('refit') or not isinstance(record, dict) or set(record) != keys:
            return False
        requested, resolved, due, fee, days = (
            record[key] for key in ('requested_day', 'resolved_day', 'original_due', 'fee', 'extra_days')
        )
        state = record['state']
        last = job.get('delivered_day', self.day)
        extension = self.delivery_extension_days(job)
        extension_day = job['delivery_extension']['day'] if extension else 0
        if (
            any(type(value) is not int for value in (requested, resolved, due, fee, days))
            or not job['accepted_day'] + 2 <= requested <= last
            or not 1 <= due <= 10**9
            or requested >= due + (extension if extension_day <= requested else 0)
        ):
            return False
        if state == 'pending':
            return (
                resolved == fee == days == 0
                and self.performance_due(job) == due
                and self.day < job['due']
                and self._can_change_scope(job)
            )
        if not requested <= resolved <= last:
            return False
        if state in ('declined', 'expired'):
            return fee == days == 0 and self.performance_due(job) == due
        if state not in ('accepted', 'rejected') or not self._valid_change_quote(job, fee, days):
            return False
        accepted = fee <= self.change_order_limit(job, days)
        return (
            resolved < due + (extension if extension_day <= resolved else 0)
            and (state == 'accepted') == accepted
            and self.performance_due(job) == due + (days if accepted else 0)
        )
