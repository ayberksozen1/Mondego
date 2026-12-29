"""Contracts and the market: offers and tenders, prices and payment terms, the yard
focus, change orders, warranty, insurance, marine claims and vessel services.
"""

import math

from yard_sim.catalogs.contracts import (
    MARKET_TENDERS,
    TENDER_OPEN_DAYS,
)
from yard_sim.simulation.change_orders import ChangeOrders
from yard_sim.simulation.contract_market import ContractMarket
from yard_sim.simulation.contract_terms import ContractTerms
from yard_sim.simulation.project_insurance import ProjectInsurance
from yard_sim.simulation.refit_surveys import RefitSurveys
from yard_sim.simulation.warranty_claims import WarrantyClaims


class ContractOperations(ContractMarket, ContractTerms, RefitSurveys, ChangeOrders, ProjectInsurance, WarrantyClaims):
    """`Game` mixin for the contract market, offer terms and obligations after delivery."""

    VESSEL_SERVICES_ENABLED = True
    WARRANTY_ENABLED = True
    CHANGE_ORDERS_ENABLED = True
    SEASONAL_MARKET_ENABLED = True
    NAVAL_MARKET_RULES_ENABLED = True
    yard_focus = 'hybrid'

    def _commercial_consistent(self):
        def number(v, lo, hi):
            return type(v) in (int, float) and math.isfinite(v) and lo <= v <= hi

        reconstructed = {}
        series_groups = {}
        if not isinstance(self.customer_book, dict):
            return False
        if any(a['delivered_day'] > b['delivered_day'] for a, b in zip(self.completed, self.completed[1:])):
            return False
        tender_slots = set()
        for group in (self.offers, self.jobs, self.completed):
            for job in group:
                key = job['customer_id']
                if (
                    type(key) is not int
                    or not 0 < key < self.next_id
                    or job['customer_name'] != self._new_customer(key)['customer_name']
                    or type(job['returning_customer']) is not bool
                    or job['returning_customer'] != (key != job['id'])
                ):
                    return False
                if key != job['id'] and str(key) not in self.customer_book:
                    return False
                if 'marketing_lead' in job and (job['marketing_lead'] is not True or 'offered_day' not in job):
                    return False
                if 'tender_program' in job:
                    program, day = job['tender_program'], job.get('offered_day')
                    spec = MARKET_TENDERS.get(program) if isinstance(program, str) else None
                    if (
                        spec is None
                        or not self.SEASONAL_MARKET_ENABLED
                        or job['type'] not in spec['models']
                        or job.get('refit')
                        or job.get('marketing_lead')
                        or 'series_order' in job
                        or type(day) is not int
                        or not day <= self.day
                        or not self._is_tender_day(spec, day)
                        or (program, day) in tender_slots
                        or job.get('offer_reputation', -1) < spec['reputation']
                        or job['expires'] != day + TENDER_OPEN_DAYS - 1
                        or not day <= job.get('accepted_day', day) <= job['expires']
                    ):
                        return False
                    tender_slots.add((program, day))
                if 'marketing_reference' in job and (
                    group is not self.completed
                    or job['marketing_reference'] is not True
                    or not job.get('marketing_lead')
                    or job['delivered_day'] > self.performance_due(job)
                    or not number(job.get('satisfaction'), 80, 100)
                ):
                    return False
                if 'payment_terms' in job and (group is self.offers or not self._payment_terms_consistent(job)):
                    return False
                if 'change_order' in job and (group is self.offers or not self._change_order_consistent(job)):
                    return False
                if 'series_order' in job:
                    if not self._series_consistent(job):
                        return False
                    order = job['series_order']
                    kind, count, indices = series_groups.setdefault(
                        order['group'], (job['type'], order['count'], set())
                    )
                    if (kind, count) != (job['type'], order['count']) or order['index'] in indices:
                        return False
                    indices.add(order['index'])
                if 'serial_reuse' in job and (
                    group is self.offers
                    or job.get('refit')
                    or type(job['serial_reuse']) is not int
                    or job['serial_reuse'] not in (1, 2)
                ):
                    return False
                if 'refit_survey' in job and (group is self.offers or not self._refit_survey_consistent(job)):
                    return False
                if 'negotiation' in job and (group is self.offers or not self._negotiation_consistent(job)):
                    return False
                if group is self.offers:
                    continue
                b = job['billing']
                if not isinstance(b, dict) or set(b) != {'hull', 'final'}:
                    return False
                done = group is self.completed
                if (b['hull'] is not None) != (job['stage'] > self.billing_stage(job)):
                    return False
                if (b['final'] is not None) != done:
                    return False
                terms = self.billing_terms(job)
                for milestone in ('hull', 'final'):
                    inv = b[milestone]
                    if inv is None:
                        continue
                    if not isinstance(inv, dict) or set(inv) != {'amount', 'issued', 'due', 'settlement', 'paid_day'}:
                        return False
                    amount = terms[milestone]
                    if milestone == 'final':
                        amount += job['premium'] - job['penalty'] + self.rush_bonus(job, job['delivered_day'])
                    if not number(inv['amount'], 0, 2e9) or abs(inv['amount'] - amount) > 0.011:
                        return False
                    issued, due, settle, paid = (inv[k] for k in ('issued', 'due', 'settlement', 'paid_day'))
                    if any(type(v) is not int for v in (issued, due, settle, paid)):
                        return False
                    days = 2 if milestone == 'hull' else 1
                    if (
                        not job['accepted_day'] <= issued <= job.get('delivered_day', self.day)
                        or due != issued + days
                        or not due <= settle <= due + 6
                        or (milestone == 'final' and issued != job['delivered_day'])
                        or paid != (settle if settle <= self.day else 0)
                    ):
                        return False
                score, env = job['satisfaction'], job['delivery_environment']
                if done:
                    if not number(score, 0, 100) or not number(env, 0, 100):
                        return False
                    buyer = reconstructed.setdefault(str(key), dict(deliveries=0))
                    buyer.update(
                        name=job['customer_name'],
                        deliveries=buyer['deliveries'] + 1,
                        last_day=job['delivered_day'],
                        last_score=score,
                    )
                elif score is not None or env is not None:
                    return False
        if not self._vessel_links_consistent() or not self._repeat_customer_links_consistent():
            return False
        if self.customer_book != reconstructed:
            return False
        return all(
            type(buyer['deliveries']) is int
            and type(buyer['last_day']) is int
            and type(buyer['last_score']) in (int, float)
            for buyer in self.customer_book.values()
        )
