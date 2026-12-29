"""Procurement: suppliers, prices and lead times, supply agreements, stock levels and
alerts, shipments and stage kits.
"""

import math

from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.suppliers import (
    CUTTING_RATES,
    OPENING_MATERIAL_QUALITY,
    SUPPLIERS,
    WARRANTY_DISPATCH_DAYS,
)
from yard_sim.simulation.freight import Freight
from yard_sim.simulation.material_orders import MaterialOrders
from yard_sim.simulation.stock_issue import StockIssue
from yard_sim.simulation.supply_agreements import SupplyAgreements
from yard_sim.simulation.supply_automation import SupplyAutomation
from yard_sim.simulation.supply_deliveries import SupplyDeliveries


class Procurement(SupplyAgreements, SupplyAutomation, StockIssue, MaterialOrders, Freight, SupplyDeliveries):
    """`Game` mixin for suppliers, stock and shipments."""

    TRANSIT_DELAYS_ENABLED = True
    TRACK_CUTTING_RECOVERY = True
    # This key is saved once the first agreement is signed. Updates replace the
    # whole mapping so read-only forecasts can safely copy the game.
    supply_agreements = None

    def _init_supply(self):
        self.supplier = 'reliable'
        self.stock_quality = dict.fromkeys(RESOURCE_INFO, OPENING_MATERIAL_QUALITY)
        self.stock_thresholds = {}
        self.supply_automation = self._new_supply_automation()
        self.supply_receipts = []
        self.supplier_order_history = {key: [] for key in SUPPLIERS}
        self.supply_totals = {'lots': 0, 'affected_lots': 0, 'units_rejected': 0}

    @staticmethod
    def prepare_supply_job(job):
        """Give a new job the opening material quality and no material weight yet."""
        job['material_quality'] = OPENING_MATERIAL_QUALITY
        job['material_weight'] = 0.0

    def _supply_consistent(self):
        if not (
            self._supplier_history_consistent()
            and self._supply_automation_consistent()
            and self._supply_agreements_consistent()
        ):
            return False

        def score(value):
            return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 100

        def link_ok(record):
            if 'job_id' not in record and 'stage' not in record:
                return True
            return (
                type(record.get('job_id')) is int
                and 0 < record['job_id'] < self.next_id
                and type(record.get('stage')) is int
                and 0 <= record['stage'] < 4
            )

        for event in self.yard_events:
            if 'supplier' in event and (event['kind'] != 'truck' or event['supplier'] not in SUPPLIERS):
                return False
            if 'accepted' in event and (
                event['kind'] != 'truck'
                or type(event['accepted']) is not int
                or type(event.get('quantity')) is not int
                or not 0 <= event['accepted'] <= event['quantity']
            ):
                return False
        if (
            self.supplier not in SUPPLIERS
            or not isinstance(self.stock_quality, dict)
            or set(self.stock_quality) != set(RESOURCE_INFO)
        ):
            return False
        if not all(score(v) for v in self.stock_quality.values()):
            return False
        totals = self.supply_totals
        if not isinstance(totals, dict) or set(totals) != {'lots', 'affected_lots', 'units_rejected'}:
            return False
        if any(type(n) is not int or n < 0 for n in totals.values()):
            return False
        if totals['affected_lots'] > totals['lots'] or totals['units_rejected'] < totals['affected_lots']:
            return False
        if not isinstance(self.supply_receipts, list) or len(self.supply_receipts) > 60:
            return False
        receipt_fields = {'day', 'supplier', 'key', 'accepted', 'rejected', 'quality'}
        for r in self.supply_receipts:
            if (
                not isinstance(r, dict)
                or not receipt_fields <= set(r)
                or set(r) - receipt_fields - {'job_id', 'stage'}
                or not link_ok(r)
            ):
                return False
            if r['key'] not in RESOURCE_INFO or r['supplier'] not in SUPPLIERS or not score(r['quality']):
                return False
            if type(r['day']) is not int or not 1 <= r['day'] <= self.day:
                return False
            if (
                any(type(r[k]) is not int or r[k] < 0 for k in ('accepted', 'rejected'))
                or not 1 <= r['accepted'] + r['rejected'] <= 100000
            ):
                return False
        inbound = {}
        for shipment in self.shipments:
            if not self._transit_consistent(shipment):
                return False
            if shipment['supplier'] not in SUPPLIERS or type(shipment['replacement']) is not bool:
                return False
            rejected = shipment['defective_units']
            if type(rejected) is not int or not 0 <= rejected <= shipment['quantity']:
                return False
            if shipment['replacement'] and rejected:
                return False
            if type(shipment['ordered_day']) is not int or not 0 <= shipment['ordered_day'] <= self.day:
                return False
            if 'expedited' in shipment and (
                shipment['expedited'] is not True
                or not shipment['replacement']
                or shipment['supplier'] not in SUPPLIERS
                or shipment['arrival'] != shipment['ordered_day'] + WARRANTY_DISPATCH_DAYS
            ):
                return False
            if not link_ok(shipment):
                return False
            if 'job_id' in shipment:
                job = self._job(shipment['job_id'])
                if not job or job['status'] != 'active' or job['started'] or shipment['stage'] != job['stage']:
                    return False
                quantities = inbound.setdefault(job['id'], {})
                key = shipment['key']
                quantities[key] = quantities.get(key, 0) + shipment['quantity']
        reserved_totals = dict.fromkeys(RESOURCE_INFO, 0)
        assigned_offcuts = dict.fromkeys(CUTTING_RATES, 0)
        for job in self.jobs + self.completed:
            if not score(job['material_quality']):
                return False
            weight = job['material_weight']
            if type(weight) not in (int, float) or not math.isfinite(weight) or not 0 <= weight <= 1e15:
                return False
            reserved = job.get('stock_reserve', {})
            if not isinstance(reserved, dict) or set(reserved) - set(RESOURCE_INFO):
                return False
            demand = self._unissued_stage_materials(job)
            pending = inbound.get(job['id'], {})
            for key in reserved.keys() | pending.keys():
                units = reserved.get(key, 0)
                if (
                    type(units) is not int
                    or (key in reserved and units <= 0)
                    or units + pending.get(key, 0) > demand.get(key, 0)
                ):
                    return False
                reserved_totals[key] += units

            kit = job.get('returnable_kit', {})
            if not isinstance(kit, dict) or set(kit) - set(job['kit']):
                return False
            kit_value = 0.0
            for key, item in kit.items():
                if not isinstance(item, dict) or set(item) - {'offcuts'} != {'quantity', 'cost', 'quality'}:
                    return False
                if type(item['quantity']) is not int or not 1 <= item['quantity'] <= job['kit'][key]:
                    return False
                if 'offcuts' in item:
                    named = item['offcuts']
                    if key not in CUTTING_RATES or type(named) is not int or not 1 <= named <= item['quantity']:
                        return False
                    assigned_offcuts[key] += named
                cost = item['cost']
                if not score(item['quality']) or type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0:
                    return False
                kit_value += cost
            if round(kit_value, 2) > job['costs']['materials']:
                return False
        if any(reserved_totals[key] > self.inventory[key] for key in RESOURCE_INFO):
            return False
        return self._cutting_consistent(assigned_offcuts)
