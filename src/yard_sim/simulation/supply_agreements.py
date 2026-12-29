"""Suppliers, their prices and lead times, supply agreements, and stock thresholds."""

from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.suppliers import (
    CRITICAL_FREIGHT,
    LOGISTICS_OVERSIZE_DRIVES,
    LOGISTICS_STANDARD_LOT,
    MATERIAL_ORDER_MAX,
    PURCHASING_BULK_DISCOUNT,
    PURCHASING_BULK_THRESHOLD,
    STOCK_THRESHOLD_MAX,
    SUPPLIER_TRANSIT_RISK,
    SUPPLIERS,
    SUPPLY_AGREEMENT_DAYS,
    SUPPLY_AGREEMENT_LOT_SIZES,
    SUPPLY_AGREEMENT_LOTS,
    SUPPLY_AGREEMENT_PREMIUM,
    SUPPLY_AUTOMATION_MAX,
)
from yard_sim.presentation.labels import format_number
from yard_sim.resources import localized_text


class SupplyAgreements:
    """Choose suppliers, sign supply agreements and watch the stock against its thresholds."""

    def set_supplier(self, supplier):
        """Choose the default supplier of future purchases."""
        if not self._check_open():
            return False, localized_text('procurement.set_supplier.1')
        if not isinstance(supplier, str) or supplier not in SUPPLIERS:
            return False, localized_text('procurement.set_supplier.2')
        self.supplier = supplier
        return True, f'Future purchases will use {SUPPLIERS[supplier]["label"]}.'

    def material_price(self, key):
        """Today's unit price of a material from the default supplier."""
        return round(self._base_material_price(key) * SUPPLIERS[self.supplier]['price_factor'], 2)

    def supplier_lead_days(self, key, quantity, supplier=None):
        """Plan a new physical shipment using the selected carrier's freight limits."""
        choice = self.supplier if supplier is None else supplier
        base = max(1, SUPPLIERS[choice]['lead_days'] - int(self.research_effect('logistics')))
        if base <= 1:
            return base
        experience = self.admin_experience_factor('logistics')
        standard = LOGISTICS_STANDARD_LOT.get(key)
        if not experience or not standard:
            return base
        if choice == 'cheap':
            # Consolidation saves at most two days. Experienced staff can fit larger loads.
            maximum = standard * (3 if experience >= 1.5 else 2 if experience >= 1 else 1)
            if quantity > maximum:
                return base
            two_day_limit = standard * (2 if experience >= 1.5 else 1)
            days_saved = 2 if experience >= 1.25 and quantity <= two_day_limit else 1
            return max(1, base - days_saved)
        # The certified next-day lane has a restricted physical load and no oversized engines.
        overnight_limit = standard * 3 // 2 if experience >= 1.5 else standard
        if (
            choice == 'reliable'
            and experience >= 1
            and quantity <= overnight_limit
            and key not in LOGISTICS_OVERSIZE_DRIVES
        ):
            return max(1, base - 1)
        return base

    def supplier_quote(self, key, quantity, supplier=None, *, day=None):
        """The unit price, total, lead time, arrival and lot quality of an order from a supplier.

        Includes the transit delay risk, logistics savings and bulk discount when they apply. Raises ValueError for an
        invalid material, supplier, quantity or day.
        """
        choice = self.supplier if supplier is None else supplier
        if (
            key not in RESOURCE_INFO
            or choice not in SUPPLIERS
            or type(quantity) is not int
            or not 1 <= quantity <= MATERIAL_ORDER_MAX
        ):
            raise ValueError(localized_text('procurement.supplier_quote.1'))
        terms = SUPPLIERS[choice]
        day = self.day if day is None else day
        if type(day) is not int or day < 1:
            raise ValueError(localized_text('procurement.supplier_quote.1'))
        base = self._base_material_price(key) if day == self.day else self._base_material_price_on(key, day)
        unit = round(base * terms['price_factor'], 2)
        lead = self.supplier_lead_days(key, quantity, choice)
        quote = dict(
            unit_price=unit,
            total=round(unit * quantity, 2),
            lead_days=lead,
            arrival=day + lead,
            defect_rate=terms['defect_rate'],
            quality=terms['quality'],
        )
        if self.TRANSIT_DELAYS_ENABLED and key in CRITICAL_FREIGHT:
            chance, maximum = SUPPLIER_TRANSIT_RISK[choice]
            quote.update(delay_chance=chance, latest_arrival=quote['arrival'] + maximum)
        if lead < terms['lead_days']:
            quote['logistics_days_saved'] = terms['lead_days'] - lead
        threshold = PURCHASING_BULK_THRESHOLD.get(key)
        if threshold is not None and quantity > threshold and choice != 'fast' and self.admin_employed('purchasing'):
            # The negotiated price applies to the marginal units above the lot threshold.
            # Buying one extra unit never makes the full order cheaper.
            bulk_units = quantity - threshold
            discount = PURCHASING_BULK_DISCOUNT * self.admin_experience_factor('purchasing')
            bulk_price = round(unit * (1 - discount), 2)
            total = round(unit * threshold + bulk_price * bulk_units, 2)
            quote.update(
                total=total,
                bulk_units=bulk_units,
                bulk_unit_price=bulk_price,
                bulk_savings=round(quote['total'] - total, 2),
            )
        return quote

    def supply_agreement(self, key):
        """Describe the latest agreement for this material, including a live market comparison."""
        record = self.supply_agreements and self.supply_agreements.get(key)
        if not record:
            return None
        signed, size, supplier = (record[name] for name in ('signed_day', 'lot_size', 'supplier'))
        return dict(
            record,
            end_day=signed + SUPPLY_AGREEMENT_DAYS,
            units=SUPPLY_AGREEMENT_LOTS * size,
            paid=round(record['unit_price'] * size * SUPPLY_AGREEMENT_LOTS, 2),
            spot=self.supplier_quote(key, size, supplier)['total'],
        )

    def supply_agreement_quote(self, key, lot_size):
        """Quote a prepaid minimum of three lots with a known 30-day release window."""
        if (
            not isinstance(key, str)
            or type(lot_size) is not int
            or lot_size not in SUPPLY_AGREEMENT_LOT_SIZES.get(key, ())
        ):
            return None
        spot = self.supplier_quote(key, lot_size)
        unit = round(spot['total'] * (1 + SUPPLY_AGREEMENT_PREMIUM) / lot_size, 2)
        units = lot_size * SUPPLY_AGREEMENT_LOTS
        total = round(unit * units, 2)
        deadline_reason = (
            '' if self.arrival_within_session(spot['arrival']) else localized_text('planning.arrival_after_deadline')
        )
        return dict(
            day=self.day,
            end_day=self.day + SUPPLY_AGREEMENT_DAYS,
            supplier=self.supplier,
            lot_size=lot_size,
            units=units,
            unit_price=unit,
            total=total,
            spot_total=round(spot['total'] * SUPPLY_AGREEMENT_LOTS, 2),
            cash_after=round(self.cash - total, 2),
            lead_days=spot['lead_days'],
            arrival=spot['arrival'],
            deadline_reason=deadline_reason,
        )

    def sign_supply_agreement(self, key, lot_size, day, supplier, total):
        """Prepay a supply agreement for a material on the quoted terms.

        ``day``, ``supplier`` and ``total`` must still match the current quote.
        """
        if not self._check_open():
            return False, 'The yard must be open to sign a supply agreement.'
        quote = self.supply_agreement_quote(key, lot_size)
        if not quote or (day, supplier, total) != (quote['day'], quote['supplier'], quote['total']):
            return False, 'The quote has changed. Review the current offer.'
        current = self.supply_agreement(key)
        if current and current['remaining']:
            return False, 'Release the balance of the current agreement first.'
        if quote['deadline_reason']:
            return False, quote['deadline_reason']
        if quote['total'] > self.cash:
            return False, 'Cash cannot cover the minimum order commitment.'
        self._money(-quote['total'])
        contract = dict(
            signed_day=self.day,
            supplier=supplier,
            lot_size=lot_size,
            unit_price=quote['unit_price'],
            remaining=quote['units'],
        )
        self.supply_agreements = {**(self.supply_agreements or {}), key: contract}
        message = (
            f'Signed prepaid supply agreement for {RESOURCE_INFO[key]["label"]}. '
            f'Paid €{format_number(quote["total"], 2)} · Release by day {quote["end_day"]}.'
        )
        self._log(message)
        return True, message

    def supply_agreement_project_options(self, key):
        """The jobs that can take a prepaid release of a material, as (id, name, units) rows."""
        record = self.supply_agreement(key)
        if not record or not record['remaining']:
            return ()
        size = min(record['lot_size'], record['remaining'])
        return tuple(
            (job['id'], job['name'], min(size, missing))
            for job in self._ordered_jobs()
            if not self.drawing_blocker(job) and (missing := self.stage_supply(job, include_prepaid=False)[0].get(key))
        )

    def release_supply_agreement(self, key, job_id=None):
        """Ship a lot of a material's prepaid balance to stock or to a job's current stage."""
        if not isinstance(key, str):
            return False, 'Choose a material with a prepaid balance.'
        record = self.supply_agreement(key)
        if not record or not record['remaining']:
            return False, 'No prepaid quantity remains for this material.'
        size = min(record['lot_size'], record['remaining'])
        if job_id is not None:
            size = next(
                (
                    units
                    for ident, _, units in self.supply_agreement_project_options(key)
                    if type(job_id) is int and ident == job_id
                ),
                0,
            )
            if not size:
                return False, 'This project no longer needs a shipment of this material.'
        return self.buy_material(key, size, job_id=job_id, agreement=True)

    def _enqueue_supply_agreement_release(self, key, quantity, record, quote, *, defect_draw=None, target=None):
        price = record['unit_price']
        prepaid_quote = dict(quote, unit_price=price, total=round(price * quantity, 2))
        result = self._enqueue_material_order(
            key, quantity, record['supplier'], prepaid_quote, defect_draw=defect_draw, target=target, prepaid=True
        )
        self.supply_agreements = dict(
            self.supply_agreements, **{key: dict(record, remaining=record['remaining'] - quantity)}
        )
        return result

    def _advance_supply_agreements(self, *, predictive=False):
        deterministic = 0.999999 if predictive else None
        for key, record in (self.supply_agreements or {}).items():
            if self.day < record['signed_day'] + SUPPLY_AGREEMENT_DAYS or not record['remaining']:
                continue
            if not predictive:
                self._log(f'{RESOURCE_INFO[key]["label"]} agreement ended. Its prepaid balance ships to inventory.')
            for quantity in self._material_order_lots(record['remaining'], record['lot_size']):
                quote = self.supplier_quote(key, quantity, record['supplier'])
                self._enqueue_supply_agreement_release(key, quantity, record, quote, defect_draw=deterministic)
                record = self.supply_agreements[key]

    def _supply_agreements_consistent(self):
        # Missing keys are normal for saves in early formats and for a yard that has never signed.
        if 'supply_agreements' not in vars(self):
            return True
        agreements = self.supply_agreements
        if not isinstance(agreements, dict) or not agreements or agreements.keys() - SUPPLY_AGREEMENT_LOT_SIZES.keys():
            return False
        fields = {'signed_day', 'supplier', 'lot_size', 'unit_price', 'remaining'}
        for key, record in agreements.items():
            if not isinstance(record, dict) or record.keys() != fields:
                return False
            signed, size, remaining, price = (
                record[name] for name in ('signed_day', 'lot_size', 'remaining', 'unit_price')
            )
            if (
                type(signed) is not int
                or not 1 <= signed <= self.day
                or type(size) is not int
                or size not in SUPPLY_AGREEMENT_LOT_SIZES[key]
                or type(remaining) is not int
                or not 0 <= remaining <= size * SUPPLY_AGREEMENT_LOTS
                or type(price) not in (float, int)
                or not 0 < price <= 10**9
                or price != round(price, 2)
                or not isinstance(record['supplier'], str)
                or record['supplier'] not in SUPPLIERS
                or (remaining and self.day >= signed + SUPPLY_AGREEMENT_DAYS)
            ):
                return False
        return True

    def stock_reserved(self, key, job_id=None):
        """The units of a material reserved by all jobs, or by one job when ``job_id`` is given."""
        return sum(
            job.get('stock_reserve', {}).get(key, 0) for job in self.jobs if job_id is None or job['id'] == job_id
        )

    def stock_available(self, key, job_id=None):
        """The unreserved units of a material in stock, plus those reserved by ``job_id`` when it is given."""
        free = self.inventory[key] - self.stock_reserved(key)
        return free if job_id is None else free + self.stock_reserved(key, job_id)

    def set_stock_threshold(self, key, limit):
        """Set the stock alert threshold of a material, or remove it with a limit of 0."""
        if not self._check_open():
            return False, self.operation_stop_reason()
        if (
            not isinstance(key, str)
            or key not in RESOURCE_INFO
            or type(limit) is not int
            or not 0 <= limit <= STOCK_THRESHOLD_MAX
        ):
            return False, localized_text('procurement.set_stock_threshold.1')
        if limit:
            self.stock_thresholds[key] = limit
            return True, localized_text('procurement.set_stock_threshold.2')
        self.stock_thresholds.pop(key, None)
        return True, localized_text('procurement.set_stock_threshold.3')

    def incoming_stock(self, key):
        "Ordered quantity still available for unreserved inventory."
        return sum(
            shipment['quantity'] for shipment in self.shipments if shipment['key'] == key and 'job_id' not in shipment
        )

    def stock_projection(self, additional_materials=()):
        """Allocate stock, incoming lots and timely prepaid releases in project order."""
        stages, stock, depot = self._stage_material_plan()
        demand = self._project_purchase_demands(stages)
        projection = {}
        for key in dict.fromkeys((*demand, *additional_materials)):
            projects, unused = self._prepaid_purchase_coverage(key, demand.get(key, ()))
            prepaid = sum(quantity for _, quantity in unused)
            inbound = sum(quantity for _, _, quantity in depot.get(key, ()))
            projection[key] = dict(projects=projects, expected=stock[key] + inbound + prepaid)
        return projection

    @staticmethod
    def stock_threshold_state(available, expected, threshold):
        """The alert state of a stock threshold: 'low', 'projected', 'inbound' or 'ready'."""
        if expected < threshold:
            return 'low' if available < threshold else 'projected'
        return 'inbound' if available < threshold else 'ready'

    def stock_threshold_rows(self, *, below_only=False):
        """One row per stock threshold with available, expected and incoming stock, most urgent first.

        With ``below_only`` set, thresholds in the 'ready' state are left out.
        """
        if not self.stock_thresholds:
            return []
        projection = self.stock_projection(self.stock_thresholds)
        rows = []
        for key, threshold in self.stock_thresholds.items():
            available = self.stock_available(key)
            expected = projection[key]['expected']
            state = self.stock_threshold_state(available, expected, threshold)
            if not below_only or state != 'ready':
                rows.append(
                    dict(
                        key=key,
                        available=available,
                        threshold=threshold,
                        expected=expected,
                        inbound=self.incoming_stock(key),
                        state=state,
                    )
                )
        return sorted(
            rows,
            key=lambda row: (
                row['expected'] >= row['threshold'],
                min(row['available'], row['expected']) / row['threshold'],
                row['key'],
            ),
        )

    def stock_alerts(self):
        """The stock threshold rows that are not in the 'ready' state."""
        return self.stock_threshold_rows(below_only=True)

    @staticmethod
    def _new_supply_automation():
        return dict(limit=0, last_day=0, ordered=[], unfilled=0)

    def set_supply_automation(self, limit):
        """Set the warehouse spending ceiling. Zero leaves any delegated budget in place."""
        if not self._check_open():
            return False, self.operation_stop_reason()
        if type(limit) is not int or not 0 <= limit <= SUPPLY_AUTOMATION_MAX:
            return False, localized_text('procurement.set_supply_automation.1')
        self.supply_automation['limit'] = limit
        if limit:
            message = localized_text('inventory.auto.notice_budget').format(amount=format_number(limit))
        elif self.management_purchase_limit():
            message = localized_text('inventory.auto.notice_delegated')
        else:
            message = localized_text('inventory.auto.notice_off')
        return True, message
