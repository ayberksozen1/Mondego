"""Freight of material orders: the freight offer, expediting and warranty shipments."""

from yard_sim.catalogs.materials import ENGINE_MODELS
from yard_sim.catalogs.suppliers import (
    FREIGHT_PRIORITY_DAYS,
    FREIGHT_PRIORITY_MINIMUM,
    FREIGHT_PRIORITY_RATE,
    SUPPLIERS,
    WARRANTY_DISPATCH_DAYS,
    WARRANTY_DISPATCH_MINIMUM,
    WARRANTY_DISPATCH_RATE,
)
from yard_sim.presentation.labels import format_number
from yard_sim.resources import localized_text


class Freight:
    """Offer, expedite and dispatch the freight of material orders."""

    def _stage_freight_plan(self, job, intervention=None):
        """Existing lots needed by this stage and their current readiness estimate."""
        if not self.shipments or self.drawing_blocker(job) or self._crane_action(job) == 'launch':
            return [], None
        plans, _, _ = self._stage_material_plan(
            through=job['id'], intervention=intervention, include_late=True, include_prepaid=True
        )
        stage = plans.get(job['id'])
        return (stage['lots'], stage['arrival']) if stage else ([], None)

    @staticmethod
    def _last_freight_lot(lots):
        def priority(claim):
            lot, _ = claim
            return (
                lot['arrival'],
                lot['key'] in ENGINE_MODELS,
                lot.get('promised_day', lot['arrival']) < lot['arrival'],
                -lot['id'],
            )

        return max(lots, key=priority, default=None)

    @staticmethod
    def _promised_freight_day(shipment):
        priority = shipment.get('freight_priority')
        return shipment.get('promised_day', priority['previous_arrival'] if priority else shipment['arrival'])

    def stage_freight_bottleneck(self, job):
        """Return a lightweight shipment card without running a delivery simulation."""
        lots, stage = self._stage_freight_plan(job)
        if not lots or stage is None:
            return None
        shipment, _ = self._last_freight_lot(lots)
        if shipment['arrival'] < stage:
            return None  # The last required units still await release under a prepaid agreement.
        return dict(
            shipment_id=shipment['id'],
            key=shipment['key'],
            arrival=shipment['arrival'],
            promised_day=self._promised_freight_day(shipment),
        )

    def _freight_offer(self, job, shipment_id=None):
        lots, wait_stage = self._stage_freight_plan(job)
        if shipment_id is None:
            claim = self._last_freight_lot(lots)
        else:
            claim = next((claim for claim in lots if claim[0]['id'] == shipment_id), None)
        if claim is None:
            return None
        shipment, stage_quantity = claim
        depot = 'job_id' not in shipment
        wait_day, key = shipment['arrival'], shipment['key']
        priority_day, fee = None, None
        if shipment.get('expedited') or shipment.get('freight_priority'):
            reason = 'already'
        elif shipment['supplier'] not in SUPPLIERS or (
            (shipment['replacement'] and not depot and not self._warranty_serves_stage(shipment, job))
            or (not shipment['replacement'] and not shipment['ordered_day'])
        ):
            reason = 'unavailable'
        else:
            priority_day, fee, reason = self._freight_dispatch_terms(shipment)
        priority_stage = wait_stage
        if priority_day is not None and priority_day < wait_day:
            intervention = shipment['id'], priority_day
            if depot:
                current, _, _ = self._stage_material_plan(include_late=True, include_prepaid=True)
                revised, _, _ = self._stage_material_plan(
                    intervention=intervention, include_late=True, include_prepaid=True
                )
                priority_stage = revised[job['id']]['arrival']
                if not reason and (wait_stage is None or priority_stage is None or priority_stage >= wait_stage):
                    reason = 'no_stage_gain'
                if not reason:
                    for ident, previous in current.items():
                        updated = revised[ident]
                        lost_units = any(
                            units > previous['missing'].get(material, 0)
                            for material, units in updated['missing'].items()
                        )
                        lost_time = previous['arrival'] is not None and (
                            updated['arrival'] is None or updated['arrival'] > previous['arrival']
                        )
                        if ident != job['id'] and (lost_units or lost_time):
                            reason = 'shared_stage_loss'
                            break
            else:
                _, priority_stage = self._stage_freight_plan(job, intervention)
                # Preserve the warranty route. For ordinary freight, another lot can hold the stage.
                if (
                    not reason
                    and not shipment['replacement']
                    and wait_stage is not None
                    and priority_stage == wait_stage
                ):
                    reason = 'no_stage_gain'
        return dict(
            job_id=job['id'],
            name=job['name'],
            stage=job['stage'],
            shipment=shipment['id'],
            key=key,
            quantity=shipment['quantity'],
            stage_quantity=stage_quantity,
            supplier=shipment['supplier'],
            due=job['due'],
            promised_day=self._promised_freight_day(shipment),
            wait_day=wait_day,
            priority_day=priority_day,
            fee=fee,
            reason=reason,
            reason_text=self.freight_decision_reason(reason),
            wait_stage=wait_stage,
            priority_stage=priority_stage,
            replacement=shipment['replacement'],
            depot=depot,
            enabled=not reason,
        )

    @staticmethod
    def freight_decision_reason(reason):
        """The sentence explaining a freight refusal code, or an empty string for an unknown code."""
        messages = {
            'already': localized_text('freight.already'),
            'unavailable': localized_text('freight.unavailable'),
            'closed': localized_text('procurement.warranty_dispatch_message.get.closed.1'),
            'same_day': localized_text('freight.same_day'),
            'cash': localized_text('procurement.warranty_dispatch_message.get.cash.1'),
            'value_limit': localized_text('procurement.warranty_dispatch_message.get.value_limit.1'),
            'deadline': localized_text('planning.arrival_after_deadline'),
            'no_stage_gain': localized_text('freight.no_stage_gain'),
            'shared_stage_loss': localized_text('supply.shared_stage_loss'),
        }
        return messages.get(reason, '')

    def freight_decision(self, job_id, shipment_id=None):
        """Compare one freight reroute for the target and the rest of the portfolio."""
        if type(job_id) is not int or (shipment_id is not None and type(shipment_id) is not int):
            return None
        job = self._job(job_id)
        if job is None or (offer := self._freight_offer(job, shipment_id)) is None:
            return None
        requested_end = self.day + self._delivery_preview_horizon(job)
        through_day = self.playable_through(requested_end)
        horizon = through_day - self.day
        wait = self._delivery_path_simulation(job_id, horizon, portfolio=True)
        priority = (
            self._delivery_path_simulation(
                job_id,
                horizon,
                ('freight_priority', offer['shipment'], offer['priority_day'], offer['fee']),
                portfolio=True,
            )
            if offer['enabled']
            else dict(delivery_day=None, blocker=offer['reason_text'])
        )
        wait_delivery, priority_delivery = wait['delivery_day'], priority['delivery_day']
        days_saved = (
            wait_delivery - priority_delivery if wait_delivery is not None and priority_delivery is not None else None
        )
        return dict(
            offer,
            wait_delivery=wait_delivery,
            priority_delivery=priority_delivery,
            wait_blocker=wait['blocker'],
            priority_blocker=priority['blocker'],
            days_saved=days_saved,
            horizon=horizon,
            through_day=through_day,
            deadline_limited=through_day < requested_end,
            wait_portfolio=wait['portfolio'],
            priority_portfolio=priority.get('portfolio'),
        )

    def expedite_freight(self, job_id, shipment_id):
        """Pay for priority freight on a shipment for a job's current stage, bringing its arrival forward."""
        if type(job_id) is not int or type(shipment_id) is not int or (job := self._job(job_id)) is None:
            return False, localized_text('freight.unavailable')
        offer = self._freight_offer(job, shipment_id)
        if offer is None:
            return False, localized_text('freight.unavailable')
        if not offer['enabled']:
            return False, offer['reason_text']
        shipment = next(lot for lot in self.shipments if lot['id'] == shipment_id)
        return self._apply_freight_dispatch(shipment, offer['priority_day'], offer['fee'])

    def _warranty_serves_stage(self, shipment, job):
        return (
            shipment['stage'] == job['stage']
            and shipment['arrival'] > self.day
            and self._unissued_stage_materials(job).get(shipment['key'], 0) >= shipment['quantity']
        )

    def warranty_supply_options(self, shipment_id):
        "Compare two arrival estimates for a replacement serving an active project."
        if type(shipment_id) is not int:
            return None
        shipment = next(
            (
                item
                for item in self.shipments
                if item['id'] == shipment_id
                and item['replacement']
                and item['supplier'] in SUPPLIERS
                and not item.get('expedited')
            ),
            None,
        )
        if shipment is None or (job := self._job(shipment.get('job_id'))) is None:
            return None
        if not self._warranty_serves_stage(shipment, job):
            return None

        wait_day = shipment['arrival']
        priority_day, fee, reason = self._freight_dispatch_terms(shipment)
        _, wait_stage = self._stage_freight_plan(job)
        priority_stage = wait_stage
        if priority_day < wait_day and wait_stage is not None:
            _, priority_stage = self._stage_freight_plan(job, (shipment_id, priority_day))
        return dict(
            shipment=shipment_id,
            job=job['id'],
            key=shipment['key'],
            quantity=shipment['quantity'],
            supplier=shipment['supplier'],
            wait_day=wait_day,
            priority_day=priority_day,
            wait_stage=wait_stage,
            priority_stage=priority_stage,
            fee=fee,
            reason=reason,
        )

    def _freight_dispatch_terms(self, shipment):
        if shipment['replacement']:
            days, minimum, rate = WARRANTY_DISPATCH_DAYS, WARRANTY_DISPATCH_MINIMUM, WARRANTY_DISPATCH_RATE
        else:
            days, minimum, rate = FREIGHT_PRIORITY_DAYS, FREIGHT_PRIORITY_MINIMUM, FREIGHT_PRIORITY_RATE
        priority_day = self.day + days
        fee = round(max(minimum, shipment['cost'] * rate), 2)
        reason = ''
        if not self._check_open():
            reason = 'closed'
        elif not self.arrival_within_session(priority_day):
            reason = 'deadline'
        elif priority_day >= shipment['arrival']:
            reason = 'same_day'
        elif self.cash < fee:
            reason = 'cash'
        elif shipment['cost'] + fee > 10**12:
            reason = 'value_limit'
        return priority_day, fee, reason

    def expedite_warranty_shipment(self, shipment_id):
        """Pay for express dispatch of a warranty replacement serving an active project."""
        options = self.warranty_supply_options(shipment_id)
        if options is None:
            return False, localized_text('procurement.expedite_warranty_shipment.1')
        if options['reason']:
            return False, self.warranty_dispatch_message(options['reason'])

        shipment = next(item for item in self.shipments if item['id'] == shipment_id)
        return self._apply_freight_dispatch(shipment, options['priority_day'], options['fee'])

    def _apply_freight_dispatch(self, shipment, priority_day, fee):
        previous_arrival = shipment['arrival']
        self._money(-fee)
        shipment.update(arrival=priority_day, cost=round(shipment['cost'] + fee, 2))
        if shipment['replacement']:
            shipment.update(ordered_day=self.day, expedited=True)
            message = f'Warranty shipment expedited. Estimated arrival is day {priority_day}.'
        else:
            shipment['freight_priority'] = dict(booked=self.day, previous_arrival=previous_arrival, fee=fee)
            message = localized_text('freight.booked').format(day=priority_day, amount=format_number(fee, 2))
        self._log(message)
        return True, message

    @staticmethod
    def warranty_dispatch_message(reason):
        """The sentence explaining a warranty dispatch refusal code, or an empty string when it has none."""
        if reason in {'closed', 'deadline', 'same_day', 'cash', 'value_limit'}:
            return Freight.freight_decision_reason(reason)
        return ''
