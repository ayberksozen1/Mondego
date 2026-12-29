"""Handover: delivery checks, final invoices, cancellation, project accounts and
delivery summaries.
"""

import copy

from yard_sim.catalogs.materials import ENGINE_MODELS
from yard_sim.catalogs.safety import ELECTRIC_DELIVERY_POLLUTION_REDUCTION
from yard_sim.catalogs.trades import INSPECTION_PREMIUM
from yard_sim.presentation.labels import format_euros, format_number
from yard_sim.resources import localized_text


class HandoverOperations:
    """`Game` mixin for delivery, cancellation and project accounts."""

    def _credit_electric_delivery(self, job):
        if not self.ELECTRIC_DELIVERY_BONUS_ENABLED or job.get('refit'):
            return ''
        drive, _ = self.propulsion_kit(job)
        if ENGINE_MODELS.get(drive, {}).get('fuel') != 'electric':
            return ''
        before_water, before_air = self.pollution, self.air_pollution
        before_score, was_protest = self.environment_score, self.protest_active
        points = ELECTRIC_DELIVERY_POLLUTION_REDUCTION
        for zone, level in self.zones.items():
            self.zones[zone] = max(0.0, round(level - points, 3))
        self.dock_pollution = [max(0.0, round(level - points, 2)) for level in self.dock_pollution]
        self.pollution = round(sum(self.zones.values()) / len(self.zones), 2)
        self.air_pollution = max(0.0, round(self.air_pollution - points, 3))
        self._update_protest(was_protest)
        water, air = before_water - self.pollution, before_air - self.air_pollution
        if water or air:
            self._log(
                localized_text('electric_delivery.effect').format(
                    water=format_number(water, 1), air=format_number(air, 1)
                )
            )
        gain = self.environment_score - before_score
        return localized_text('electric_delivery.score').format(gain=format_number(gain, 1)) if gain > 0 else ''

    def _close_active_job(self, job, job_id, *, delivered=False):
        if 'refit_movement' in job:
            self._refit_event('refit_departure', job, origin=('dock', job['bay']))
        if delivered:
            self.completed.append(copy.deepcopy(job))
        self.jobs.remove(job)
        self._release_work_order(job_id)
        self._prune_shift_crew_plan()
        if self.priority_id == job_id:
            self.priority_id = 0
        if self.crane_reservation and self.crane_reservation['job_id'] == job_id:
            self.crane_reservation = None
        if self.crane_shift_priority and self.crane_shift_priority['job_id'] == job_id:
            self.crane_shift_priority = None

    def handover_blocker(self, job):
        """Return the reason an active project cannot be handed over today."""
        if not self._check_open():
            return localized_text('game.deliver_job.1')
        if not job or job['status'] != 'ready':
            return localized_text('game.deliver_job.2')
        if not self.project_engineering_staffed(job):
            return localized_text('game.deliver_job.3')
        if job['inspection'] == 'pending':
            return localized_text('game.deliver_job.4')
        if not self.spec_can_deliver(job):
            return localized_text('game.deliver_job.5')
        return ''

    def deliver_job(self, job_id):
        """Hand a finished project over to its customer, invoicing the final payment and starting the warranty."""
        job = self._job(job_id)
        if reason := self.handover_blocker(job):
            return False, reason
        performance_late = max(0, self.day - self.performance_due(job))
        amounts = self.handover_invoice_amounts(job)
        payment, premium, rush_bonus = amounts['payment'], amounts['premium'], amounts['rush_bonus']
        self._invoice(job, 'final', payment)
        self._credit_delivery(job, performance_late)
        self.stats['delivered'] += 1
        self.stats['late'] += bool(performance_late)
        job.update(delivered_day=self.day, penalty=amounts['penalty'], premium=premium)
        self._start_warranty(job)
        if self.marine_incident_risk(job):
            job['marine_exposure'] = self._marine_incident_plan(job)
        job['engineer'] = False
        job.pop('crew_dispatch_state', None)
        job.pop('specialty_staff', None)
        job.pop('yacht_preflight', None)
        job.pop('trial_diver', None)
        self._close_active_job(job, job_id, delivered=True)
        inv = job['billing']['final']
        status = (
            localized_text('game.deliver_job.status.1') if inv['paid_day'] else f'· payment due on day {inv["due"]}'
        )
        receipt = f'{job["name"]} delivered. Final payment {format_euros(payment)} {status}. Customer satisfaction {format_number(job["satisfaction"], 0)}/100.'
        if premium:
            receipt += f' Includes a {format_euros(premium)} technical inspection bonus.'
        if rush_bonus:
            receipt += f' Includes a {format_euros(rush_bonus)} early delivery bonus.'
        credit = self._credit_electric_delivery(job)
        if credit:
            receipt += ' ' + credit
        self._log(receipt)
        self.check_mode_outcome()
        return True, receipt

    @staticmethod
    def refit_cancellation_blocker(job):
        """Explain why a refit cannot be canceled while hauled out, or return an empty string."""
        if 'refit_movement' in job and job['location'] != 'dock':
            return localized_text('refit.cancel_ashore')
        return ''

    def cancel_job(self, job_id):
        """Cancel an open contract, refunding payments with compensation at a cost to reputation."""
        if not self._check_open():
            return False, localized_text('game.cancel_job.1')
        job = next((j for j in self.jobs if j['id'] == job_id), None)
        if not job and (entry := self.design_entry(job_id)) is not None:
            return self._cancel_design(entry)
        if not job:
            return False, localized_text('game.cancel_job.2')
        if reason := self.refit_cancellation_blocker(job):
            return False, reason
        charge = self.cancellation_charge(job)
        if self.cash < charge:
            amount = format_euros(charge, 2)
            return False, f'Insufficient cash for the refund and compensation ({amount}).'
        self._money(-charge)
        self._release_project_supply(job)
        self._close_active_job(job, job_id)
        self.reputation = max(0, self.reputation - 12)
        self._log(
            f'Canceled the contract for {job["name"]}. Payments refunded, receivables canceled, and 10% compensation paid.'
        )
        return True, localized_text('game.cancel_job.3')

    def _cancel_design(self, entry):
        """Cancel a contract still in design and procurement on the same terms as one on a berth."""
        job = entry['job']
        charge = self.cancellation_charge(job)
        if self.cash < charge:
            amount = format_euros(charge, 2)
            return False, f'Insufficient cash for the refund and compensation ({amount}).'
        self._money(-charge)
        self.design_queue.remove(entry)
        self.reputation = max(0, self.reputation - 12)
        self._log(
            f'Canceled the contract for {job["name"]} during design. Payments refunded and 10% compensation paid.'
        )
        return True, localized_text('game.cancel_job.3')

    def project_accounts(self, job):
        "Direct project margin, excluding yard overhead."
        account = dict(job['costs'])
        future_handling = 0
        if movement := job.get('refit_movement'):
            account['refit_handling'] = movement['haul_cost'] + movement['return_cost']
            total_handling = 2 * self._refit_transfer_fee(job['type'], movement['site'])
            future_handling = total_handling - account['refit_handling']
        if order := job.get('paint_order'):
            account['outsourcing'] = order['cost']
        if fee := job.get('delivery_extension', {}).get('fee'):
            account['delivery_extension'] = fee
        warranty = job.get('warranty')
        account['warranty'] = warranty['cost'] if warranty else 0.0
        if (job.get('marine_exposure') or {}).get('incident_day'):
            account['marine_claim'] = next(
                (case['cost'] for case in self.marine_claims if case['job_id'] == job['id']), 0.0
            )
        if policy := self.project_insurance_status(job):
            account['insurance_premium'] = policy['premium']
        completed = 'delivered_day' in job
        penalty = job.get('penalty', 0.0)
        payments = self._contract_payments(job)
        revenue, received = payments['billed'], payments['received']
        reimbursement = policy['paid'] if policy else 0.0
        expense = sum(account.values()) - reimbursement
        if reimbursement:
            account['insurance_reimbursement'] = reimbursement
        remaining = 0.0
        future_hull_control = 0.0
        if not completed:
            for stage in range(job['stage'], 4):
                if stage == job['stage'] and job['started']:
                    continue
                for key, amount in self.stage_materials(job, stage).items():
                    outstanding = amount - (job['kit'].get(key, 0) if stage == job['stage'] else 0)
                    if self.admin_employed('purchasing') and outstanding > 0:
                        remaining += sum(
                            self.supplier_quote(key, lot)['total'] for lot in self._material_order_lots(outstanding)
                        )
                    else:
                        remaining += outstanding * self.material_price(key)
            hull = self.hull_status(job)
            if hull['state'] in ('building', 'ready'):
                future_hull_control = hull['inspection_cost']
            elif hull['state'] == 'failed':
                future_hull_control = hull['repair_cost']
        projected = None
        days = self.eta(job) if not completed and self.project_engineering_staffed(job) else None
        phase_audit = job.get('quality_audit', {})
        if days is not None and phase_audit.get('state') != 'defect':
            production_end = self.day + days
            engineering = job['engineering']
            earliest = max(production_end, engineering['rework_until'], phase_audit.get('due', 0))
            deliverable = self.spec_can_deliver(job)
            future_acceptance = 0.0
            if engineering['survey_due']:
                earliest = self._forecast_booked_acceptance_day(job)
            elif self.ACCEPTANCE_TRIALS_ENABLED and not deliverable:
                future_acceptance = self.acceptance_fee(job)
                report = engineering['reports'][-1] if engineering['reports'] else None
                if report and not report['passed'] and report['revision'] == engineering['revision']:
                    repair = self.engineering_view(job)
                    future_acceptance += repair['rework_cost']
                    earliest += repair['rework_days']
                earliest = self.acceptance_day(job, earliest + 1)
            if earliest is not None:
                future_wages = self._forecast_job_wages(job, days)
                if earliest > production_end:
                    # Production releases workshop staff. The architect stays assigned for acceptance.
                    acceptance_crew = (
                        job
                        if job['status'] == 'ready'
                        else dict(job, crew=dict.fromkeys(job['crew'], 0), specialty_staff={})
                    )
                    future_wages += self._forecast_job_wages(
                        acceptance_crew, earliest - production_end, first_day=production_end + 1
                    )
                late_days = max(0, earliest - job['due'])
                expected_penalty = min(0.20, 0.01 * late_days) * job['price']
                certified_bonus = (
                    job['price'] * INSPECTION_PREMIUM if deliverable and earliest <= self.performance_due(job) else 0
                )
                projected = round(
                    job['price']
                    + self.change_order_fee(job)
                    + certified_bonus
                    + self.rush_bonus(job, earliest)
                    - expected_penalty
                    - expense
                    - remaining
                    - future_wages
                    - future_hull_control
                    - future_acceptance
                    - future_handling,
                    2,
                )
        margin = round(revenue - expense, 2)
        return dict(
            account,
            penalty=penalty,
            revenue=round(revenue, 2),
            profit=margin,
            received=round(received, 2),
            outstanding=round(revenue - received, 2),
            expected_profit=margin if completed else projected,
        )

    def delivery_profit_comparison(self, job, accounts=None):
        """Compare a delivered project's accounts with the projection made at signing, or return None without one.

        Each row holds (planned, actual, difference) in euros.
        """
        snapshot = job.get('signed_projection')
        if snapshot is None or 'delivered_day' not in job:
            return None
        accounts = self.project_accounts(job) if accounts is None else accounts
        bonuses = job['premium'] + self.rush_bonus(job, job['delivered_day'])
        # Recognize the surcharge as revenue when the final invoice is issued.
        change_fee = self.change_order_fee(job)
        contract_income = round(accounts['revenue'] + accounts['penalty'] - bonuses - change_fee, 2)
        amounts = {
            'contract': (snapshot['price'], contract_income),
            'scope': (0.0, change_fee),
            'materials': (-snapshot['materials'], -accounts['materials']),
            'wages': (-snapshot['wages'], -accounts['wages']),
            'delay': (-snapshot['penalty'], -accounts['penalty']),
            'inspections': (
                -snapshot['survey'],
                -round(
                    accounts['survey']
                    + accounts['rework']
                    + accounts.get('outsourcing', 0.0)
                    + accounts.get('refit_handling', 0.0),
                    2,
                ),
            ),
            'bonuses': (snapshot['rush_bonus'], round(bonuses, 2)),
            'warranty': (0.0, -accounts['warranty']),
        }
        if accounts.get('marine_claim'):
            amounts['marine_claim'] = (0.0, -accounts['marine_claim'])
        if accounts.get('insurance_premium'):
            amounts['insurance_premium'] = (0.0, -accounts['insurance_premium'])
        if accounts.get('insurance_reimbursement'):
            amounts['insurance_reimbursement'] = (0.0, accounts['insurance_reimbursement'])
        if accounts.get('delivery_extension'):
            amounts['delivery_extension'] = (0.0, -accounts['delivery_extension'])
        rows = {key: (planned, actual, round(actual - planned, 2)) for key, (planned, actual) in amounts.items()}
        estimate = self._signed_projection_profit(snapshot)
        return dict(
            estimate=estimate, actual=accounts['profit'], difference=round(accounts['profit'] - estimate, 2), rows=rows
        )

    def delivery_summary(self, job):
        """Return a delivered project's accounts with its duration, lateness, bonuses and crane waiting days."""
        delivered = job['delivered_day']
        accepted = job['accepted_day']
        timing = job.get('crane_wait')
        tracked_from = timing['from_day'] if timing else None
        fully_tracked = tracked_from == accepted + 1
        has_wait_data = fully_tracked or (tracked_from is not None and tracked_from <= delivered)
        accounts = self.project_accounts(job)
        return dict(
            accounts,
            profit_comparison=self.delivery_profit_comparison(job, accounts),
            duration=delivered - accepted,
            late_days=max(0, delivered - job['due']),
            premium=job['premium'],
            rush_bonus=self.rush_bonus(job, delivered),
            crane_wait_days=timing['days'] if has_wait_data else None,
            crane_wait_from=tracked_from if has_wait_data and not fully_tracked else None,
        )

    def delivery_budget_report(self, job, accounts=None):
        """Rebuild the margin at delivery from persisted accounts and signing terms."""
        accounts = self.project_accounts(job) if accounts is None else accounts
        comparison = self.delivery_profit_comparison(job, accounts)
        after_delivery = (
            accounts['warranty'] + accounts.get('marine_claim', 0.0) - accounts.get('insurance_reimbursement', 0.0)
        )
        realised = round(accounts['profit'] + after_delivery, 2)
        tracker = job.get('acceptance_spend', {})
        retests, repairs = tracker.get('retests', 0.0), tracker.get('corrections', 0.0)
        other_repairs = max(0.0, round(accounts['rework'] - repairs, 2))
        controls = round(
            accounts['survey'] + accounts.get('outsourcing', 0.0) + accounts.get('refit_handling', 0.0) - retests, 2
        )
        if comparison is not None:
            rows = {
                key: values[:2]
                for key, values in comparison['rows'].items()
                if key not in ('warranty', 'marine_claim', 'insurance_reimbursement')
            }
            rows['inspections'] = (rows['inspections'][0], -controls)
        else:
            bonuses = job['premium'] + self.rush_bonus(job, job['delivered_day'])
            scope = self.change_order_fee(job)
            rows = {
                'contract': (None, round(accounts['revenue'] + accounts['penalty'] - bonuses - scope, 2)),
                'scope': (None, scope),
                'materials': (None, -accounts['materials']),
                'wages': (None, -accounts['wages']),
                'delay': (None, -accounts['penalty']),
                'inspections': (None, -controls),
                'bonuses': (None, round(bonuses, 2)),
                'insurance_premium': (None, -accounts.get('insurance_premium', 0.0)),
                'delivery_extension': (None, -accounts.get('delivery_extension', 0.0)),
            }
        planned_extra = 0.0 if comparison is not None else None
        for key, amount in (('retests', retests), ('acceptance_repairs', repairs), ('other_repairs', other_repairs)):
            rows[key] = (planned_extra, -amount)
        lines = []
        for key, (planned, actual) in rows.items():
            if not (planned or actual) and key not in ('materials', 'wages', 'inspections'):
                continue
            sign = 1 if key in ('contract', 'scope', 'bonuses') else -1
            impact = round(actual - planned, 2) if planned is not None else None
            lines.append(
                dict(
                    key=key,
                    planned=sign * planned if planned is not None else None,
                    actual=sign * actual,
                    change=sign * impact if impact is not None else None,
                    impact=impact,
                )
            )
        duration = self.job_duration_report(job)
        waiting = (
            sum(duration['days'].get(key, 0) for key in ('materials', 'crane_wait', 'team', 'halt'))
            if duration['measured']
            else None
        )
        estimate = comparison['estimate'] if comparison is not None else None
        return dict(
            rows=lines,
            estimate=estimate,
            actual=realised,
            difference=round(realised - estimate, 2) if estimate is not None else None,
            duration=duration,
            waiting=waiting,
            partial_test_costs=tracker.get('from_day', job['delivered_day']) > job['accepted_day'],
        )
