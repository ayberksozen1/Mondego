"""Deliveries of material: transit delays, receiving, quality and supplier performance."""

import random

from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.suppliers import (
    CRITICAL_FREIGHT,
    FREIGHT_PRIORITY_DAYS,
    FREIGHT_PRIORITY_MINIMUM,
    FREIGHT_PRIORITY_RATE,
    OPENING_MATERIAL_QUALITY,
    SUPPLIER_HISTORY_LIMIT,
    SUPPLIER_TRANSIT_RISK,
    SUPPLIERS,
)
from yard_sim.presentation.labels import format_number
from yard_sim.resources import localized_text


class SupplyDeliveries:
    """Deliver orders, receive the material and keep the suppliers' record."""

    def _transit_delay_days(self, shipment):
        """Draw once at the promised date, without changing the campaign RNG."""
        chance, maximum = SUPPLIER_TRANSIT_RISK[shipment['supplier']]
        token = f'transit/{self.seed}/{shipment["id"]}/{shipment["ordered_day"]}/{shipment["key"]}'
        draw = random.Random(token)
        return draw.randint(1, maximum) if draw.random() < chance else 0

    def _advance_deliveries(self, *, shift_notes=None, predictive=False):
        for shipment in self.shipments[:]:
            if shipment['arrival'] > self.day:
                continue
            promised = shipment.get('promised_day')
            if (
                not predictive
                and self.TRANSIT_DELAYS_ENABLED
                and promised == self.day
                and 'freight_priority' not in shipment
            ):
                delay = self._transit_delay_days(shipment)
                if delay:
                    shipment['arrival'] += delay
                    material = RESOURCE_INFO[shipment['key']]['label']
                    detail = localized_text('freight.delayed').format(
                        name=material, promised=promised, arrival=shipment['arrival']
                    )
                    self._event(
                        'transit_delay',
                        self._job(shipment.get('job_id')),
                        resource=shipment['key'],
                        quantity=shipment['quantity'],
                        detail=detail,
                    )
                    self.yard_events[-1]['shipment_id'] = shipment['id']
                    self._log(detail)
                    if shift_notes is not None and len(shift_notes) < 12:
                        shift_notes.append(
                            dict(
                                kind='transit_delay',
                                job=shipment.get('job_id', 0),
                                resource=shipment['key'],
                                next_day=shipment['arrival'],
                            )
                        )
                    continue
            self._receive_supply(shipment, predictive=predictive)

    def _transit_consistent(self, shipment):
        observed_day, active_arrival = self.day, shipment['arrival']
        if 'freight_priority' in shipment:
            priority = shipment['freight_priority']
            if not isinstance(priority, dict) or set(priority) != {'booked', 'previous_arrival', 'fee'}:
                return False
            booked, previous, fee = (priority[key] for key in ('booked', 'previous_arrival', 'fee'))
            if (
                type(booked) is not int
                or type(previous) is not int
                or not 1 <= shipment['ordered_day'] <= booked <= self.day < active_arrival
                or active_arrival != booked + FREIGHT_PRIORITY_DAYS
                or not active_arrival < previous <= 10**9
                or shipment['replacement']
                or shipment.get('expedited')
                or shipment['supplier'] not in SUPPLIERS
                or type(fee) not in (int, float)
                or not 0 < fee <= shipment['cost']
            ):
                return False
            base = round(shipment['cost'] - fee, 2)
            if fee != round(max(FREIGHT_PRIORITY_MINIMUM, base * FREIGHT_PRIORITY_RATE), 2):
                return False
            observed_day, active_arrival = booked, previous
        if 'promised_day' not in shipment:
            return True
        promised, ordered = shipment['promised_day'], shipment['ordered_day']
        if (
            type(promised) is not int
            or type(ordered) is not int
            or not 0 < ordered < promised
            or shipment['replacement']
            or shipment.get('expedited')
            or shipment['key'] not in CRITICAL_FREIGHT
            or shipment['supplier'] not in SUPPLIER_TRANSIT_RISK
        ):
            return False
        maximum = SUPPLIER_TRANSIT_RISK[shipment['supplier']][1]
        if observed_day < promised:
            return active_arrival == promised
        return promised < active_arrival <= promised + maximum

    def _receive_supply(self, shipment, *, predictive=False):
        key, choice = shipment['key'], shipment['supplier']
        rejected = 0 if predictive else shipment['defective_units']
        accepted = shipment['quantity'] - rejected
        terms = SUPPLIERS.get(choice)
        quality = terms['quality'] if terms else OPENING_MATERIAL_QUALITY
        # Split the original payment between accepted stock and the remaining
        # in-transit inventory value. A warranty replacement has no cash charge.
        carried_cost = round(shipment['cost'] * rejected / shipment['quantity'], 2)
        link = {field: shipment[field] for field in ('job_id', 'stage')} if 'job_id' in shipment else {}
        project = self._job(link['job_id']) if link else None
        if accepted:
            self._store_material(key, accepted, shipment['cost'] - carried_cost, quality)
            if link:
                self._reserve_units(project, key, accepted)
        self.shipments.remove(shipment)
        if not shipment['replacement']:
            self.supply_totals['lots'] += 1
        desc = RESOURCE_INFO[key]['label']
        detail = (
            localized_text('procurement.receive_supply.detail.1')
            if shipment['replacement']
            else localized_text('procurement.receive_supply.detail.2')
        )
        if shipment.get('expedited'):
            detail = localized_text('procurement.receive_supply.detail.3')
        elif 'freight_priority' in shipment:
            detail = localized_text('freight.received_priority')
        self._event('truck', project, resource=key, quantity=shipment['quantity'], detail=detail)
        self.yard_events[-1].update(supplier=choice, accepted=accepted)
        self.supply_receipts.append(
            dict(day=self.day, supplier=choice, key=key, accepted=accepted, rejected=rejected, quality=quality, **link)
        )
        self.supply_receipts = self.supply_receipts[-60:]
        self._record_supplier_delivery(shipment, rejected)
        if rejected:
            self.supply_totals['affected_lots'] += 1
            self.supply_totals['units_rejected'] += rejected
            arrival = self.day + self.supplier_lead_days(key, rejected, choice)
            self.shipments.append(
                dict(
                    id=self._id(),
                    key=key,
                    quantity=rejected,
                    arrival=arrival,
                    cost=carried_cost,
                    supplier=choice,
                    replacement=True,
                    defective_units=0,
                    ordered_day=self.day,
                    supplier_order_id=shipment['id'],
                    **link,
                )
            )
            self._log(
                f'Accepted {accepted} units and rejected {rejected} from the {desc} lot. Replacements arrive on day {arrival}.'
            )
        else:
            self._log(
                f'Received {accepted} {RESOURCE_INFO[key]["unit"]} of {desc} into stock. Quality {format_number(quality, 0)}/100.'
            )

    def _issue_material_quality(self, job, key, units):
        # Reference values make stock in kilograms, engines, and components comparable.
        # Equivalent lots keep the same weight when prices change.
        weight = units * RESOURCE_INFO[key]['base_price']
        old = job['material_weight']
        job['material_quality'] = (old * job['material_quality'] + weight * self.stock_quality[key]) / (old + weight)
        job['material_weight'] = old + weight

    def _record_supplier_delivery(self, shipment, rejected):
        supplier = shipment['supplier']
        if supplier not in SUPPLIERS or not shipment['ordered_day']:
            return
        orders = self.supplier_order_history[supplier]
        if shipment['replacement']:
            origin = shipment.get('supplier_order_id')
            if not any(row['id'] == origin for row in orders):
                return
            orders = [dict(row, completed_day=self.day) if row['id'] == origin else row for row in orders]
        else:
            order = dict(
                id=shipment['id'],
                key=shipment['key'],
                quantity=shipment['quantity'],
                ordered_day=shipment['ordered_day'],
                promised_day=self._promised_freight_day(shipment),
                received_day=self.day,
                rejected=rejected,
                completed_day=0 if rejected else self.day,
            )
            if priority := shipment.get('freight_priority'):
                order['priority_booked'] = priority['booked']
            orders = sorted([*orders, order], key=lambda row: (row['ordered_day'], row['id']))[-SUPPLIER_HISTORY_LIMIT:]
        # Preview incoming shipments on shallow copies of the yard state.
        self.supplier_order_history = dict(self.supplier_order_history, **{supplier: orders})

    def supplier_performance(self, supplier):
        """A supplier's recent orders, newest first, counting pending, completed, on-time and defect-free orders."""
        orders = [row.copy() for row in reversed(self.supplier_order_history[supplier])]
        pending = sum(not row['completed_day'] for row in orders)
        return dict(
            orders=orders,
            pending=pending,
            completed=len(orders) - pending,
            on_time=sum(0 < row['completed_day'] <= row['promised_day'] for row in orders),
            defect_free=sum(row['rejected'] == 0 for row in orders),
        )

    def _supplier_history_consistent(self):
        histories = self.supplier_order_history
        if not isinstance(histories, dict) or set(histories) != set(SUPPLIERS):
            return False
        replacements = {}
        for shipment in self.shipments:
            if 'supplier_order_id' not in shipment:
                continue
            origin = shipment['supplier_order_id']
            if (
                not shipment['replacement']
                or shipment['supplier'] not in SUPPLIERS
                or type(origin) is not int
                or not 0 < origin < shipment['id']
                or origin in replacements
            ):
                return False
            replacements[origin] = shipment
        seen = set()
        fields = {'id', 'key', 'quantity', 'ordered_day', 'promised_day', 'received_day', 'rejected', 'completed_day'}
        for supplier, rows in histories.items():
            if not isinstance(rows, list) or len(rows) > SUPPLIER_HISTORY_LIMIT:
                return False
            ordered = (0, 0)
            for row in rows:
                if (
                    not isinstance(row, dict)
                    or not fields <= set(row)
                    or set(row) - fields - {'priority_booked'}
                    or row['key'] not in RESOURCE_INFO
                ):
                    return False
                if any(type(row[key]) is not int for key in fields - {'key'}):
                    return False
                if (
                    not 0 < row['id'] < self.next_id
                    or row['id'] in seen
                    or not 1 <= row['quantity'] <= 100000
                    or not 0 <= row['rejected'] <= row['quantity']
                    or not 1 <= row['ordered_day'] < row['received_day'] <= self.day
                    or not row['ordered_day'] < row['promised_day'] <= 10**9
                ):
                    return False
                if 'priority_booked' in row:
                    booked = row['priority_booked']
                    if (
                        type(booked) is not int
                        or not row['ordered_day'] <= booked
                        or row['received_day'] != booked + FREIGHT_PRIORITY_DAYS
                    ):
                        return False
                elif row['promised_day'] > row['received_day']:
                    return False
                seen.add(row['id'])
                date = row['ordered_day'], row['id']
                if date <= ordered:
                    return False
                ordered = date
                replacement = replacements.get(row['id'])
                completed = row['completed_day']
                if completed:
                    earliest = row['received_day'] + bool(row['rejected'])
                    if replacement or not earliest <= completed <= self.day:
                        return False
                    if not row['rejected'] and completed != row['received_day']:
                        return False
                elif (
                    not row['rejected']
                    or not replacement
                    or replacement['supplier'] != supplier
                    or replacement['key'] != row['key']
                    or replacement['quantity'] != row['rejected']
                ):
                    return False
        return True
