"""Material orders: lot quotes, order terms, split orders and suggested purchases."""

import random

from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.suppliers import (
    MATERIAL_ORDER_MAX,
    SUPPLIERS,
    SUPPLY_AGREEMENT_DAYS,
)
from yard_sim.resources import localized_text

ORDER_CHANGED = 'Order details changed. Review the updated quantity, cost and arrival before ordering.'


class MaterialOrders:
    """Quote and place material orders."""

    @staticmethod
    def _material_order_lots(quantity, maximum=MATERIAL_ORDER_MAX):
        for used in range(0, quantity, maximum):
            yield min(quantity - used, maximum)

    def material_lot_quotes(self, needs):
        """A supplier quote for each order lot of the needed materials, as (material, lot quantity, quote) rows."""
        return [
            (key, lot, self.supplier_quote(key, lot))
            for key, quantity in needs.items()
            for lot in self._material_order_lots(quantity)
        ]

    def material_order_terms(self, quote, *, prepaid=False, expected_quote=None):
        """Add live purchase terms to a single or split supplier quote."""
        split = 'lots' in quote
        lots = quote['lots'] if split else (quote,)
        deadline_reason = ''
        if any(not self.arrival_within_session(lot['arrival']) for lot in lots):
            deadline_reason = localized_text('supply.split_deadline' if split else 'planning.arrival_after_deadline')
        affordable = prepaid or quote['total'] <= self.cash
        if not self._check_open():
            blocker = 'closed'
            reason = localized_text('procurement.buy_material_split.1' if split else 'procurement.buy_material.1')
        elif expected_quote is not None and quote != expected_quote:
            blocker, reason = 'quote_changed', ORDER_CHANGED
        elif deadline_reason:
            blocker, reason = 'deadline', deadline_reason
        elif not affordable:
            blocker = 'funds'
            reason = localized_text('procurement.buy_material_split.2' if split else 'procurement.buy_material.7')
        else:
            blocker, reason = '', ''
        return dict(
            quote,
            eligible=not blocker,
            blocker=blocker,
            reason=reason,
            deadline_reason=deadline_reason,
            affordable=affordable,
        )

    def stage_order_terms(self, missing, *, stage=None):
        """Quote the complete stage against one delivery cutoff and one available cash balance."""
        quotes = self.material_lot_quotes(missing)
        order = (stage, self.supplier, quotes)
        total = round(sum(row['total'] for _, _, row in quotes), 2)
        arrival = max((row['arrival'] for _, _, row in quotes), default=None)
        if arrival is None:
            return dict(
                quotes=quotes,
                order=order,
                total=total,
                arrival=None,
                eligible=False,
                blocker='covered',
                affordable=True,
                deadline_reason='',
                reason=localized_text('procurement.buy_stage_materials.2'),
            )
        terms = self.material_order_terms(dict(total=total, arrival=arrival))
        if terms['blocker'] == 'funds':
            terms['reason'] = localized_text('procurement.buy_stage_materials.3')
        return dict(terms, quotes=quotes, order=order)

    def buy_stage_materials(self, job_id, expected_order=None):
        """Order the materials a job's current stage still lacks and reserve the stock already on hand for it.

        Refused when ``expected_order`` no longer matches the current order.
        """
        job = self._job(job_id)
        if not self._check_open() or not job or not self._unissued_stage_materials(job):
            return False, localized_text('procurement.buy_stage_materials.1')
        if self.drawing_blocker(job):
            return False, localized_text('eng.review_buy')
        missing, _ = self.stage_supply(job)
        terms = self.stage_order_terms(missing, stage=job['stage'])
        if expected_order is not None and expected_order != terms['order']:
            return False, ORDER_CHANGED
        if not terms['eligible']:
            return False, terms['reason']
        for key, quantity, quote in terms['quotes']:
            ok, message = self._buy_quoted_material(key, quantity, self.supplier, quote=quote, job_id=job_id)
            if not ok:
                return ok, message
        for key, quantity in self.stage_reservable_stock(job).items():
            self._release_displaced_stage_shipments(job, key, quantity)
            self._reserve_units(job, key, quantity)
        _, stage_arrival = self.stage_supply(job)
        arrival = stage_arrival or terms['arrival']
        return True, f'Materials ordered for project {job_id}. Estimated arrival is day {arrival}.'

    def buy_material(
        self,
        key,
        quantity,
        express=False,
        supplier=None,
        *,
        defect_draw=None,
        job_id=None,
        agreement=False,
        expected_quote=None,
    ):
        """Order a lot of a material from a supplier, the express supplier or under a supply agreement.

        With ``job_id`` the lot is earmarked for that job's current stage. Raises ValueError for an invalid
        ``defect_draw``.
        """
        if not self._check_open():
            return False, localized_text('procurement.buy_material.1')
        if (
            not isinstance(key, str)
            or key not in RESOURCE_INFO
            or type(quantity) is not int
            or not 1 <= quantity <= MATERIAL_ORDER_MAX
        ):
            return False, localized_text('procurement.buy_material.2')
        if type(express) is not bool:
            return False, localized_text('procurement.buy_material.3')
        record = None
        if agreement:
            record = self.supply_agreements and self.supply_agreements.get(key)
            if (
                express
                or supplier is not None
                or not record
                or quantity > min(record['lot_size'], record['remaining'])
                or self.day >= record['signed_day'] + SUPPLY_AGREEMENT_DAYS
            ):
                return False, 'This quantity is no longer available under the supply agreement.'
        choice = (
            record['supplier']
            if record
            else supplier
            if supplier is not None
            else ('fast' if express else self.supplier)
        )
        if not isinstance(choice, str) or choice not in SUPPLIERS:
            return False, localized_text('procurement.buy_material.4')
        if defect_draw is not None and (type(defect_draw) not in (int, float) or not 0 <= defect_draw < 1):
            raise ValueError(localized_text('procurement.buy_material.5'))
        return self._buy_quoted_material(
            key,
            quantity,
            choice,
            job_id=job_id,
            defect_draw=defect_draw,
            agreement_record=record,
            expected_quote=expected_quote,
        )

    def _buy_quoted_material(
        self,
        key,
        quantity,
        choice,
        *,
        quote=None,
        job_id=None,
        defect_draw=None,
        agreement_record=None,
        expected_quote=None,
    ):
        """Use the same lot quote for arrival checks, charging, and shipment creation."""
        target = None
        if job_id is not None:
            target = self._job(job_id) if type(job_id) is int else None
            if target and self.drawing_blocker(target):
                return False, localized_text('eng.review_buy')
            if not target or quantity > self.stage_supply(target, include_prepaid=False)[0].get(key, 0):
                return False, localized_text('procurement.buy_material.6')
        if quote is None:
            quote = self.supplier_quote(key, quantity, choice)
        terms = self.material_order_terms(quote, prepaid=bool(agreement_record), expected_quote=expected_quote)
        if terms['reason']:
            return False, terms['reason']
        if agreement_record:
            return self._enqueue_supply_agreement_release(
                key, quantity, agreement_record, quote, defect_draw=defect_draw, target=target
            )

        return self._enqueue_material_order(key, quantity, choice, quote, defect_draw=defect_draw, target=target)

    def _enqueue_material_order(self, key, quantity, choice, quote, *, defect_draw=None, target=None, prepaid=False):
        # The same seed, day, material, and purchase index produce the same lot variation,
        # even when IDs assigned to customers and ships differ.
        ordinal = sum(s['ordered_day'] == self.day and not s['replacement'] and s['key'] == key for s in self.shipments)
        rng = random.Random(f'qualidade-lote/{self.seed}/{self.day}/{key}/{ordinal}')
        roll = rng.random() if defect_draw is None else defect_draw
        fraction = random.Random(f'fracao-lote/{self.seed}/{self.day}/{key}/{ordinal}').uniform(0.05, 0.20)
        rejected = max(1, round(quantity * fraction)) if roll < quote['defect_rate'] else 0
        if not prepaid:
            self._money(-quote['total'])
        shipment = dict(
            id=self._id(),
            key=key,
            quantity=quantity,
            arrival=quote['arrival'],
            cost=quote['total'],
            supplier=choice,
            replacement=False,
            defective_units=rejected,
            ordered_day=self.day,
        )
        if 'delay_chance' in quote:
            shipment['promised_day'] = quote['arrival']
        if target:
            self._release_displaced_stage_shipments(target, key, quantity)
        self.shipments.append(shipment)
        destination = ''
        if target:
            shipment.update(job_id=target['id'], stage=target['stage'])
            reserved = self.stage_reservable_stock(target).get(key, 0)
            self._release_displaced_stage_shipments(target, key, reserved)
            self._reserve_units(target, key, reserved)
            destination = f' · project {target["id"]}'
        label = SUPPLIERS[choice]['label']
        timing = (
            localized_text('freight.promise').format(day=shipment['promised_day'])
            if 'promised_day' in shipment
            else f'Arrival on day {shipment["arrival"]}'
        )
        action = 'Released prepaid' if prepaid else 'Purchased'
        self._log(
            f'{action} {quantity} {RESOURCE_INFO[key]["unit"]} of {RESOURCE_INFO[key]["label"]} from {label}{destination}. {timing}.'
        )
        status = 'Prepaid materials are on the way' if prepaid else 'Materials are on the way'
        return True, f'{status}{destination}. Supplier {label} · {timing}.'

    def split_supplier_quote(self, key, quantity, first_supplier, first_quantity, second_supplier):
        """The quote for an order split between two suppliers, with one lot from each and the combined total.

        Raises ValueError for an invalid material, quantity or supplier pair.
        """
        if (
            not isinstance(key, str)
            or key not in RESOURCE_INFO
            or type(quantity) is not int
            or not 2 <= quantity <= 100000
            or type(first_quantity) is not int
            or not 1 <= first_quantity < quantity
            or not all(isinstance(s, str) and s in SUPPLIERS for s in (first_supplier, second_supplier))
            or first_supplier == second_supplier
        ):
            raise ValueError(localized_text('procurement.split_supplier_quote.1'))
        lots = tuple(
            dict(self.supplier_quote(key, units, supplier), supplier=supplier, quantity=units)
            for supplier, units in ((first_supplier, first_quantity), (second_supplier, quantity - first_quantity))
        )
        return dict(lots=lots, total=round(sum(lot['total'] for lot in lots), 2))

    def buy_material_split(
        self, key, quantity, first_supplier, first_quantity, second_supplier, *, expected_quote=None
    ):
        """Order a material in two lots from two different suppliers, both or neither."""
        if not self._check_open():
            return False, localized_text('procurement.buy_material_split.1')
        try:
            quote = self.split_supplier_quote(key, quantity, first_supplier, first_quantity, second_supplier)
        except ValueError as error:
            return False, str(error)
        terms = self.material_order_terms(quote, expected_quote=expected_quote)
        if terms['reason']:
            return False, terms['reason']
        # Preflight the entire purchase before either shipment is enqueued.
        first, second = quote['lots']
        for lot in (first, second):
            self._enqueue_material_order(key, lot['quantity'], lot['supplier'], lot)
        return True, localized_text('procurement.buy_material_split.format.1').format(
            first_day=first['arrival'], second_day=second['arrival']
        )

    def buy_suggested_material(self, key, supplier, *, expected_terms=None):
        """Charge a reviewed order only while its demand, price and ETA still match."""
        row = next((item for item in self.stock_purchase_plan() if item['key'] == key), None)
        if row is None:
            return False, localized_text('menus.confirm_suggested_purchase.notice.1')
        quantity = row['quantity']
        supplier = self.supplier if supplier is None else supplier
        if not isinstance(supplier, str) or supplier not in SUPPLIERS:
            return False, localized_text('procurement.buy_material.4')
        quote = row['quote'] if supplier == self.supplier else self.supplier_quote(key, quantity, supplier)
        if expected_terms is not None and quantity != expected_terms[0]:
            return False, ORDER_CHANGED
        expected_quote = expected_terms[1] if expected_terms is not None else None
        return self._buy_quoted_material(key, quantity, supplier, quote=quote, expected_quote=expected_quote)
