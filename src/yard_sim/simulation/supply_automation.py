"""Automatic purchasing: the purchase plan, prepaid lots and the demand of each project stage."""

from collections import deque

from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.suppliers import (
    SUPPLY_AGREEMENT_DAYS,
    SUPPLY_AUTOMATION_MAX,
)
from yard_sim.presentation.labels import format_number
from yard_sim.resources import localized_text


class SupplyAutomation:
    """Plan purchases from project demand and buy automatically within the agreed limit."""

    def stock_purchase_plan(self):
        """Allocate stock and timely arrivals once, then quote uncovered quantities."""
        rows = []
        for key, coverage in self.stock_projection(sorted(self.stock_thresholds)).items():
            projects = coverage['projects']
            replenish = max(0, self.stock_thresholds.get(key, 0) - coverage['expected'])
            shortage = replenish + sum(quantity for _, quantity in projects)
            if shortage:
                quantity = min(100000, shortage)
                rows.append(
                    dict(
                        key=key,
                        shortage=shortage,
                        quantity=quantity,
                        projects=projects,
                        replenish=replenish,
                        quote=self.supplier_quote(key, quantity),
                    )
                )
        return rows

    @staticmethod
    def _claim_prepaid_lots(lots, needed):
        last_arrival = None
        while needed and lots:
            last_arrival, quantity = lots.popleft()
            covered = min(needed, quantity)
            needed -= covered
            if covered < quantity:
                lots.appendleft((last_arrival, quantity - covered))
        return needed, last_arrival

    def _prepaid_purchase_coverage(self, key, needs):
        """Allocate timely releases to signed projects and retain the unused dated lots."""
        lots = deque(self._prepaid_deliveries_due_by_spot(key))
        uncovered = []
        for job_id, needed in needs:
            needed, _ = self._claim_prepaid_lots(lots, needed)
            if needed:
                uncovered.append((job_id, needed))
        return uncovered, lots

    def _prepaid_deliveries_due_by_spot(self, key):
        """List expiry releases due no later than even a small spot order."""
        record = (self.supply_agreements or {}).get(key)
        if not record or not record['remaining']:
            return ()
        release = record['signed_day'] + SUPPLY_AGREEMENT_DAYS
        earliest_spot = self.day + self.supplier_lead_days(key, 1)
        if release >= earliest_spot:
            return ()
        lots = (
            (release + self.supplier_lead_days(key, quantity, record['supplier']), quantity)
            for quantity in self._material_order_lots(record['remaining'], record['lot_size'])
        )
        return sorted(
            (arrival, quantity)
            for arrival, quantity in lots
            if arrival <= earliest_spot and self.arrival_within_session(arrival)
        )

    @staticmethod
    def _project_purchase_demands(stages):
        demand = {}
        for job_id, stage in stages.items():
            if not stage['drawing_blocked']:
                for key, quantity in stage['missing'].items():
                    demand.setdefault(key, []).append((job_id, quantity))
        return demand

    def _stage_material_plan(
        self, *, through=None, intervention=None, include_late=False, include_depot=True, include_prepaid=False
    ):
        """Allocate physical stock and incoming lots to each stage in production order."""
        stock = self.inventory.copy()
        for job in self.jobs:
            for key, quantity in job.get('stock_reserve', {}).items():
                stock[key] -= quantity

        project_lots, depot_lots = {}, {}
        for lot in self.shipments:
            owner = lot.get('job_id')
            if owner is None and not include_depot:
                continue
            arrival = intervention[1] if intervention and lot['id'] == intervention[0] else lot['arrival']
            if not include_late and not self.arrival_within_session(arrival):
                continue
            if owner is not None:
                lots = project_lots.setdefault((owner, lot['stage'], lot['key']), [])
            else:
                lots = depot_lots.setdefault(lot['key'], [])
            lots.append((arrival, lot['id'], lot))
        depot = {
            key: deque((arrival, lot, lot['quantity']) for arrival, _, lot in sorted(lots))
            for key, lots in depot_lots.items()
        }

        prepaid = (
            {key: deque(self._prepaid_deliveries_due_by_spot(key)) for key in self.supply_agreements or ()}
            if include_prepaid
            else {}
        )
        stages = {}
        for job in self._stage_supply_order():
            unissued = self._unissued_stage_materials(job)
            drawing_blocked = bool(unissued and self.drawing_blocker(job))
            reserved = job.get('stock_reserve', {})
            assigned, reservable, missing, latest = [], {}, {}, None
            for key, quantity in unissued.items():
                needed = max(0, quantity - reserved.get(key, 0))
                # Project orders are earmarked. As in dispatch, only the remaining need
                # can draw from unreserved physical stock and depot shipments.
                for arrival, _, lot in sorted(project_lots.get((job['id'], job['stage'], key), ())):
                    if not needed:
                        break
                    supplied = min(needed, lot['quantity'])
                    assigned.append((lot, supplied))
                    latest = max(latest or arrival, arrival)
                    needed -= supplied
                if not drawing_blocked and needed:
                    from_stock = min(needed, stock[key])
                    if from_stock:
                        reservable[key] = from_stock
                        stock[key] -= from_stock
                        needed -= from_stock
                    pool = depot.get(key)
                    while needed and pool:
                        arrival, lot, available = pool.popleft()
                        supplied = min(needed, available)
                        assigned.append((lot, supplied))
                        latest = max(latest or arrival, arrival)
                        needed -= supplied
                        if supplied < available:
                            pool.appendleft((arrival, lot, available - supplied))
                    if needed and prepaid.get(key):
                        needed, arrival = self._claim_prepaid_lots(prepaid[key], needed)
                        latest = max(latest or arrival, arrival)
                if needed:
                    missing[key] = needed
            stages[job['id']] = dict(
                missing=missing,
                arrival=None if missing else latest,
                reservable=reservable,
                lots=assigned,
                drawing_blocked=drawing_blocked,
            )
            if job['id'] == through:
                return stages, stock, {}
        return stages, stock, depot

    def _stage_supply_order(self):
        return sorted(self._ordered_jobs(), key=lambda job: self._crane_action(job) == 'launch')

    def effective_supply_automation_limit(self):
        """The spending ceiling of automatic purchases: the lower of the warehouse and delegated budgets set, or 0."""
        warehouse_limit = self.supply_automation['limit']
        delegated_limit = self.management_purchase_limit()
        if warehouse_limit and delegated_limit:
            return min(warehouse_limit, delegated_limit)
        return warehouse_limit or delegated_limit

    def _quantity_arriving_within_session(self, key, quantity, supplier=None):
        """Keep the largest lot that still fits the timed supplier window."""
        if not self.timed_session:
            return quantity
        if self.arrival_within_session(self.day + self.supplier_lead_days(key, quantity, supplier)):
            return quantity
        low, high = 0, quantity - 1
        # Lead times can get longer for larger loads when a logistics hire is active.
        while low < high:
            size = (low + high + 1) // 2
            if self.arrival_within_session(self.day + self.supplier_lead_days(key, size, supplier)):
                low = size
            else:
                high = size - 1
        return low

    def _advance_supply_automation(self, *, limit_override=None):
        state = self.supply_automation
        limit = self.effective_supply_automation_limit()
        if limit_override is not None:
            if type(limit_override) is not int or not 0 <= limit_override <= SUPPLY_AUTOMATION_MAX:
                raise ValueError(localized_text('purchasing.invalid_override'))
            limit = min(limit, limit_override) if limit else limit_override
        if not limit or not self._check_open() or state['last_day'] == self.day:
            return
        rows = self.stock_purchase_plan()
        eligible = {row['key']: self._quantity_arriving_within_session(row['key'], row['quantity']) for row in rows}
        budget = min(limit * 100, max(0, round(self.cash * 100)))
        planned = {}
        # Fund current projects before any reserve top-up, including when the
        # same material has both needs. Keep one priced lot per material.
        for replenish in (False, True):
            for row in rows:
                key = row['key']
                desired = eligible[key] if replenish else min(eligible[key], row['shortage'] - row['replenish'])
                previous_quantity, previous_cost = planned.get(key, (0, 0))
                if desired <= previous_quantity:
                    continue
                quote = row['quote']
                allowance = budget + previous_cost
                unit_cents = round(quote['unit_price'] * 100)
                bulk_units = quote.get('bulk_units', 0)
                regular_units = min(desired, row['quantity'] - bulk_units)
                quantity = min(regular_units, allowance // unit_cents)
                cost = quantity * unit_cents
                if quantity == regular_units and desired > regular_units:
                    bulk_cents = round(quote['bulk_unit_price'] * 100)
                    extra = min(desired - regular_units, (allowance - cost) // bulk_cents)
                    quantity += extra
                    cost += extra * bulk_cents
                if quantity > previous_quantity:
                    planned[key] = (quantity, cost)
                    budget -= cost - previous_cost

        ordered, unfilled = [], 0
        for row in rows:
            key = row['key']
            quantity = planned.get(key, (0, 0))[0]
            if quantity:
                quote = row['quote'] if quantity == row['quantity'] else self.supplier_quote(key, quantity)
                success, _ = self._buy_quoted_material(key, quantity, self.supplier, quote=quote)
                if success:
                    ordered.append(dict(key=key, quantity=quantity, total=quote['total'], arrival=quote['arrival']))
                else:
                    quantity = 0
            unfilled += int(quantity < row['shortage'])
        state.update(last_day=self.day, ordered=ordered, unfilled=unfilled)
        if ordered:
            total = sum(item['total'] for item in ordered)
            spent = format_number(total, 2)
            self._log(
                localized_text('procurement.advance_supply_automation.log.format.1').format(
                    count=len(ordered), spent=spent, unfilled=unfilled
                )
            )

    def _supply_automation_consistent(self):
        state = self.supply_automation
        if not isinstance(state, dict) or set(state) != {'limit', 'last_day', 'ordered', 'unfilled'}:
            return False
        if type(state['limit']) is not int or not 0 <= state['limit'] <= SUPPLY_AUTOMATION_MAX:
            return False
        day, ordered, unfilled = state['last_day'], state['ordered'], state['unfilled']
        if (
            type(day) is not int
            or not 0 <= day <= self.day
            or type(unfilled) is not int
            or not 0 <= unfilled <= len(RESOURCE_INFO)
            or not isinstance(ordered, list)
            or len(ordered) > len(RESOURCE_INFO)
        ):
            return False
        if not day:
            return not (ordered or unfilled)
        seen, cents = set(), 0
        for record in ordered:
            if not isinstance(record, dict) or set(record) != {'key', 'quantity', 'total', 'arrival'}:
                return False
            key, quantity, total, arrival = (record[field] for field in ('key', 'quantity', 'total', 'arrival'))
            if (
                not isinstance(key, str)
                or key not in RESOURCE_INFO
                or key in seen
                or type(quantity) is not int
                or not 1 <= quantity <= 100000
                or type(total) not in (int, float)
                or not 0 < total <= SUPPLY_AUTOMATION_MAX
                or round(total, 2) != total
                or type(arrival) is not int
                or not day < arrival <= day + 4
            ):
                return False
            seen.add(key)
            cents += round(total * 100)
        return cents <= SUPPLY_AUTOMATION_MAX * 100
