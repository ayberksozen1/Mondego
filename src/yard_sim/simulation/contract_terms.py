"""Terms of an offer: negotiation, advance payment, rush bonus and series orders."""

import math

from yard_sim.catalogs.campaign import MAX_OPEN_OFFERS, MAX_SERIES_ORDER
from yard_sim.catalogs.contracts import (
    OFFER_ADVANCE_DISCOUNT,
    OFFER_ADVANCE_RATE,
    OFFER_EXTENSION_DAYS,
    OFFER_EXTENSION_DISCOUNT,
    OFFER_HIGH_ADVANCE_RATE,
    OFFER_MODES,
    OFFER_PAYMENT_MODES,
    OFFER_RUSH_DAYS,
    OFFER_RUSH_RATE,
)
from yard_sim.catalogs.engineering import _SERIES_REUSE
from yard_sim.catalogs.management import ADMIN_GRADES, LAWYER_CONCESSION_REDUCTION
from yard_sim.catalogs.vessels import (
    BOAT_TYPES,
)
from yard_sim.resources import localized_text
from yard_sim.simulation.change_orders import ChangeOrders


class ContractTerms:
    """Quote and negotiate the terms of an offer and the discounts of a series."""

    @staticmethod
    def lawyer_extension_discount(grade=None):
        """The price discount granted for an extended deadline, reduced by a lawyer of the given grade."""
        if grade is None:
            return OFFER_EXTENSION_DISCOUNT
        return OFFER_EXTENSION_DISCOUNT * (1 - LAWYER_CONCESSION_REDUCTION * ADMIN_GRADES[grade]['effect'])

    @classmethod
    def _negotiated_terms(cls, price, due, mode, legal_grade=None):
        if mode == 'rush':
            return price, due - OFFER_RUSH_DAYS
        if mode == 'extended':
            return round(price * (1 - cls.lawyer_extension_discount(legal_grade)), 2), due + OFFER_EXTENSION_DAYS
        return price, due

    @staticmethod
    def _discounted_advance_price(price):
        return max(1.0, round(price * (1 - OFFER_ADVANCE_DISCOUNT), 2))

    @staticmethod
    def contract_advance_rate(job):
        """The share of the price paid in advance under the job's payment terms."""
        return OFFER_HIGH_ADVANCE_RATE if job.get('payment_terms') else OFFER_ADVANCE_RATE

    def offer_terms(self, offer_id, mode='standard', *, payment='standard'):
        """A copy of a live offer with the price and due date of the chosen negotiation and payment mode.

        Returns None when the offer is not live or a mode is unknown.
        """
        offer = self._live_offer(offer_id)
        if offer is None or mode not in OFFER_MODES or payment not in OFFER_PAYMENT_MODES:
            return None
        result = dict(offer)
        if mode != 'standard':
            legal_grade = (
                self.admin_grades.get('lawyer') if mode == 'extended' and self.admin_employed('lawyer') else None
            )
            price, due = self._negotiated_terms(offer['price'], offer['due'], mode, legal_grade)
            origin = dict(mode=mode, base_price=offer['price'], base_due=offer['due'])
            if legal_grade is not None:
                origin['legal_grade'] = legal_grade
            result.update(price=price, due=due, negotiation=origin)
        if payment == 'high_advance':
            price = result['price']
            result.update(
                price=self._discounted_advance_price(price), payment_terms=dict(mode=payment, base_price=price)
            )
        return result

    @staticmethod
    def rush_bonus(job, delivery_day):
        """The bonus for a rush contract delivered by its original due date, or 0."""
        if job.get('negotiation', {}).get('mode') == 'rush' and delivery_day <= ChangeOrders.pre_change_due(job):
            return round(job['price'] * OFFER_RUSH_RATE, 2)
        return 0.0

    @staticmethod
    def _rush_feasible(projection):
        slack = projection['slack']
        return slack is not None and slack >= 0 and not projection['blockers']

    def offer_choices(self, offer_id, *, pack=None, payment='standard'):
        """Each negotiation mode of an offer with its terms, delivery projection and whether it can be chosen."""
        choices = []
        for mode in OFFER_MODES:
            offer = self.offer_terms(offer_id, mode, payment=payment)
            if offer is None:
                return choices
            projection = self._project_offer(offer, pack=pack)
            choices.append(
                dict(
                    mode=mode,
                    offer=offer,
                    projection=projection,
                    available=mode != 'rush' or self._rush_feasible(projection),
                )
            )
        return choices

    @classmethod
    def _negotiation_consistent(cls, job):
        origin = job['negotiation']
        required = {'mode', 'base_price', 'base_due'}
        if not isinstance(origin, dict) or not required <= set(origin) or set(origin) - required - {'legal_grade'}:
            return False
        mode, price, due = origin['mode'], origin['base_price'], origin['base_due']
        if (
            mode not in ('rush', 'extended')
            or type(price) not in (int, float)
            or not 1 <= price <= 10**9
            or type(due) is not int
            or not 1 <= due <= 10**9
        ):
            return False
        if mode == 'rush' and job['accepted_day'] >= cls.pre_change_due(job):
            return False
        legal_grade = origin.get('legal_grade')
        if 'legal_grade' in origin and (
            mode != 'extended' or not isinstance(legal_grade, str) or legal_grade not in ADMIN_GRADES
        ):
            return False
        effective_price = job.get('payment_terms', {}).get('base_price', job['price'])
        return (effective_price, cls.pre_change_due(job)) == cls._negotiated_terms(price, due, mode, legal_grade)

    @classmethod
    def _payment_terms_consistent(cls, job):
        payment = job['payment_terms']
        if not isinstance(payment, dict) or set(payment) != {'mode', 'base_price'}:
            return False
        price = payment['base_price']
        billing = job.get('billing')
        signed = job.get('signed_projection')
        return (
            payment['mode'] == 'high_advance'
            and type(price) in (int, float)
            and 1 <= price <= 10**9
            and isinstance(billing, dict)
            and cls._discounted_advance_price(price) == job['price']
            and (signed is None or (isinstance(signed, dict) and signed.get('price') == job['price']))
        )

    def series_reuse(self, job):
        """A signed job keeps the reuse level recorded at its admission."""
        if 'accepted_day' in job:
            return job.get('serial_reuse', 0)
        if not self.PRODUCTION_VARIANCE_ENABLED or job.get('refit'):
            return 0
        boat_type = job['type']
        released = 0
        for collection in (self.jobs, self.completed):
            for prior in reversed(collection):
                if prior['type'] == boat_type and not prior.get('refit') and prior['stage'] >= 1:
                    released += 1
                    if released == 2:
                        return released
        return released

    @staticmethod
    def series_percent(level):
        """The design reuse of a series level, in percent."""
        return round(100 * _SERIES_REUSE[level][0])

    def can_request_series(self, offer, count):
        """Whether an offer can be extended into a series of the given number of vessels."""
        return (
            self.PRODUCTION_VARIANCE_ENABLED
            and self.has_next_playable_shift()
            and offer is not None
            and not offer.get('refit')
            and 'series_order' not in offer
            and 'tender_program' not in offer
            and type(count) is int
            and 2 <= count <= MAX_SERIES_ORDER
            and len(self.offers) + count - 1 <= MAX_OPEN_OFFERS
            and self.hull_fits(offer['type'])
        )

    def request_series(self, offer_id, count):
        """Turn an offer into a series order, adding a discounted, later-dated offer for each further vessel."""
        offer = self._live_offer(offer_id)
        if not self.can_request_series(offer, count):
            return False, self.contract_signing_blocker() or localized_text('series.unavailable')
        order = dict(group=offer_id, index=1, count=count)
        offer['series_order'] = order
        duration = BOAT_TYPES[offer['type']]['duration']
        # Later quotes stay open long enough to release a production berth.
        spacing = max(7, math.ceil(duration * 0.85))
        for index in range(2, count + 1):
            ident, delay = self._id(), (index - 1) * spacing
            proposal = dict(
                offer,
                id=ident,
                due=offer['due'] + delay,
                expires=offer['expires'] + delay,
                price=max(1, round(offer['price'] * 0.97 / 100) * 100),
                series_order=dict(order, index=index),
            )
            proposal.pop('marketing_lead', None)
            proposal.pop('repeat_source_id', None)
            proposal.update(self._new_customer(ident))
            self.offers.append(proposal)
        message = localized_text('series.created').format(count=count)
        self._log(f'{offer["name"]} · {message}')
        return True, message

    @staticmethod
    def _series_consistent(job):
        order = job['series_order']
        if (
            job.get('refit')
            or not isinstance(order, dict)
            or set(order) != {'group', 'index', 'count'}
            or any(type(value) is not int for value in order.values())
        ):
            return False
        group, index, count = (order[key] for key in ('group', 'index', 'count'))
        return (
            2 <= count <= MAX_SERIES_ORDER
            and 1 <= index <= count
            and 0 < group <= job['id']
            and (group == job['id']) == (index == 1)
        )
