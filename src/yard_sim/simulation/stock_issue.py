"""Stage stock: reservations, cutting kits and offcuts, and issuing material to a project."""

from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.suppliers import (
    CUTTING_EMPTY,
    CUTTING_RATES,
    CUTTING_RETRIM_RATE,
    CUTTING_STOCK_VALUE_FACTOR,
)
from yard_sim.presentation.labels import format_number
from yard_sim.resources import localized_text
from yard_sim.simulation.workshops import WorkshopOperations


class StockIssue:
    """Reserve, cut and issue stock to the stages of a project."""

    def _stage_shipments(self, job):
        return [s for s in self.shipments if s.get('job_id') == job['id'] and s.get('stage') == job['stage']]

    def _incoming_stage_quantities(self, job):
        quantities = {}
        for shipment in self._stage_shipments(job):
            if not self.arrival_within_session(shipment['arrival']):
                continue
            key = shipment['key']
            quantities[key] = quantities.get(key, 0) + shipment['quantity']
        return quantities

    def _release_displaced_stage_shipments(self, job, key, quantity):
        """Release late earmarks only when usable material takes their place."""
        if not self.timed_session or not quantity:
            return
        lots = [lot for lot in self._stage_shipments(job) if lot['key'] == key]
        reserved = job.get('stock_reserve', {}).get(key, 0)
        needed = self._unissued_stage_materials(job).get(key, 0)
        excess = reserved + quantity + sum(lot['quantity'] for lot in lots) - needed
        if excess <= 0:
            return
        released = set()
        for lot in sorted(lots, key=lambda row: (row['arrival'], row['id']), reverse=True):
            if self.arrival_within_session(lot['arrival']):
                break
            released.add(lot['id'])
            excess -= lot['quantity']
            if excess <= 0:
                break
        if released:
            self.shipments = [
                {field: value for field, value in lot.items() if field not in ('job_id', 'stage')}
                if lot['id'] in released
                else lot
                for lot in self.shipments
            ]

    def _unissued_stage_materials(self, job):
        if job['status'] != 'active' or job['started']:
            return {}
        return {
            key: remaining
            for key, total in self.stage_materials(job, job['stage']).items()
            if (remaining := total - job['kit'].get(key, 0)) > 0
        }

    def stage_reservable_stock(self, job):
        """Preview the physical stock offered to this stage before shared freight."""
        plans, _, _ = self._stage_material_plan(through=job['id'], include_depot=False)
        stage = plans.get(job['id'])
        return stage['reservable'] if stage else {}

    @staticmethod
    def _reserve_units(job, key, quantity):
        if quantity:
            reserved = job.setdefault('stock_reserve', {})
            reserved[key] = reserved.get(key, 0) + quantity

    @staticmethod
    def _unreserve_units(job, key, quantity):
        if quantity:
            reserved = job['stock_reserve']
            reserved[key] -= quantity
            if not reserved[key]:
                del reserved[key]
            if not reserved:
                del job['stock_reserve']

    def _lose_reserved_stock(self, key, quantity):
        reserved_loss = quantity - self.stock_available(key)
        if reserved_loss <= 0:
            return
        for job in reversed(self._ordered_jobs()):
            used = min(reserved_loss, job.get('stock_reserve', {}).get(key, 0))
            self._unreserve_units(job, key, used)
            reserved_loss -= used
            if not reserved_loss:
                break

    def _cutting_row(self, material):
        return getattr(self, 'cutting_recovery', {}).get(material, CUTTING_EMPTY)

    def _write_cutting_row(self, material, **changes):
        # Forecasts sometimes use a shallow Game copy. Replace the whole entry.
        rows = getattr(self, 'cutting_recovery', {}).copy()
        rows[material] = dict(self._cutting_row(material), **changes)
        self.cutting_recovery = rows

    @staticmethod
    def _cutting_phase(job, phase, material):
        if phase == 0 and not job.get('refit', False):
            return True
        return phase == 2 and material == 'wood' and WorkshopOperations.shop_for(job) == 'carpentry'

    def _take_cutting_offcuts(self, material, quantity):
        row = self._cutting_row(material)
        taken = min(quantity, row['offcuts'])
        if taken:
            self._write_cutting_row(material, offcuts=row['offcuts'] - taken)
        return taken

    def _lose_cutting_offcuts(self, material, quantity):
        row = self._cutting_row(material)
        # Assume ordinary full stock is lost first. Tags are only lost once
        # the remaining physical inventory no longer covers all offcuts.
        lost = max(0, row['offcuts'] - (self.inventory[material] - quantity))
        if lost:
            self._write_cutting_row(material, offcuts=row['offcuts'] - lost, lost=row['lost'] + lost)

    def _consume_cutting_kit(self, job, phase):
        if not self.TRACK_CUTTING_RECOVERY:
            return
        lots = job.get('returnable_kit', {})
        for material, quantity in job['kit'].items():
            if material not in CUTTING_RATES:
                continue
            lot = lots.get(material)
            reused = lot.get('offcuts', 0) if lot else 0
            row = self._cutting_row(material)
            if not self._cutting_phase(job, phase, material):
                if reused:
                    self._write_cutting_row(material, reused=row['reused'] + reused)
                continue
            # The BOM lists gross cut blanks. Existing usable small pieces are
            # consumed first, and cannot generate another reusable piece.
            recovered_rate, waste_rate, _ = CUTTING_RATES[material]
            uncut = quantity - reused
            recovered = uncut * recovered_rate // 100
            waste = uncut * waste_rate // 100 + reused * CUTTING_RETRIM_RATE // 100
            # CNC nesting recovers extra pieces out of scrap without changing gross input.
            extra = min(waste, uncut * int(self.research_effect('cutting_optimization')) // 100)
            recovered += extra
            waste -= extra
            used = quantity - recovered - waste
            if recovered:
                credit = (
                    round(lot['cost'] * recovered / lot['quantity'] * CUTTING_STOCK_VALUE_FACTOR, 2) if lot else 0.0
                )
                grade = lot['quality'] if lot else self.stock_quality[material]
                self._store_material(material, recovered, credit, grade)
                job['costs']['materials'] = round(job['costs']['materials'] - credit, 2)
            self._write_cutting_row(
                material,
                drawn=row['drawn'] + quantity,
                used=row['used'] + used,
                recovered=row['recovered'] + recovered,
                reused=row['reused'] + reused,
                offcuts=row['offcuts'] + recovered,
                waste=row['waste'] + waste,
            )

    def cutting_view(self, material):
        """A material's cutting record with its unsold scrap and the scrap's sale value."""
        row = self._cutting_row(material)
        _, _, price = CUTTING_RATES[material]
        scrap = row['waste'] - row['sold']
        return dict(row, scrap=scrap, sale_value=round(scrap * price, 2))

    def sell_cutting_scrap(self, material):
        """Sell a material's unsold cutting scrap."""
        if not self._check_open() or not isinstance(material, str) or material not in CUTTING_RATES:
            return False, localized_text('cutting.closed')
        view = self.cutting_view(material)
        if not view['scrap']:
            return False, localized_text('cutting.empty')
        self._write_cutting_row(material, sold=view['waste'])
        self._money(view['sale_value'])
        message = localized_text('cutting.sale').format(
            material=RESOURCE_INFO[material]['label'],
            quantity=format_number(view['scrap']),
            value=format_number(view['sale_value'], 2),
        )
        self._log(message)
        self.check_mode_outcome()
        return True, message

    def _cutting_consistent(self, assigned):
        rows = getattr(self, 'cutting_recovery', {})
        if not isinstance(rows, dict) or set(rows) - CUTTING_RATES.keys():
            return False
        for material in CUTTING_RATES:
            row = self._cutting_row(material)
            if (
                not isinstance(row, dict)
                or set(row) != CUTTING_EMPTY.keys()
                or any(type(value) is not int or not 0 <= value <= 10**15 for value in row.values())
            ):
                return False
            if (
                row['drawn'] != row['used'] + row['recovered'] + row['waste']
                or row['recovered'] != row['offcuts'] + row['reused'] + row['lost'] + assigned[material]
                or row['offcuts'] > self.inventory[material]
                or row['sold'] > row['waste']
            ):
                return False
        return True

    def _store_material(self, key, quantity, cost, quality):
        old = self.inventory[key]
        self.stock_quality[key] = (old * self.stock_quality[key] + quantity * quality) / (old + quantity)
        self.inventory[key] += quantity
        self.stock_value[key] = round(self.stock_value[key] + cost, 2)

    def _withdraw_stock(self, key, quantity, *, booked_cost=None):
        """Remove available units at average cost, or at the cost already assigned to a kit."""
        on_hand = self.inventory[key]
        value = self.stock_value[key]
        if booked_cost is None:
            booked_cost = round(value / on_hand * quantity, 2)
        remaining = on_hand - quantity
        self.stock_value[key] = round(value - booked_cost, 2) if remaining else 0.0
        self.inventory[key] = remaining
        return booked_cost

    def _write_off_lost_stock(self, key, quantity):
        # Reservations and offcut tags are reconciled against the stock before the loss.
        self._lose_reserved_stock(key, quantity)
        if self.TRACK_CUTTING_RECOVERY and key in CUTTING_RATES:
            self._lose_cutting_offcuts(key, quantity)
        return self._withdraw_stock(key, quantity)

    def _issuable_stock(self, job, key, needed, incoming):
        reserved = job.get('stock_reserve', {}).get(key, 0)
        free_need = max(0, needed - reserved - incoming.get(key, 0))
        return reserved + min(self.stock_available(key), free_need)

    def _issue_stage_stock(self, job, key, needed, incoming):
        """Transfer available units and their booked cost into the project's returnable kit."""
        quantity = self._issuable_stock(job, key, needed, incoming)
        if quantity <= 0:
            return 0

        reserved = min(quantity, job.get('stock_reserve', {}).get(key, 0))
        self._release_displaced_stage_shipments(job, key, quantity - reserved)
        self._issue_material_quality(job, key, quantity)
        cost = round(self.stock_value[key] * quantity / self.inventory[key], 2)

        kit = job.setdefault('returnable_kit', {})
        lot = kit.setdefault(key, dict(quantity=0, cost=0.0, quality=0.0))
        total_units = lot['quantity'] + quantity
        quality = (lot['quantity'] * lot['quality'] + quantity * self.stock_quality[key]) / total_units
        lot.update(quantity=total_units, cost=round(lot['cost'] + cost, 2), quality=quality)
        if self.TRACK_CUTTING_RECOVERY and key in CUTTING_RATES:
            offcuts = self._take_cutting_offcuts(key, quantity)
            if offcuts:
                lot['offcuts'] = lot.get('offcuts', 0) + offcuts

        self._unreserve_units(job, key, reserved)
        self._withdraw_stock(key, quantity, booked_cost=cost)
        job['kit'][key] = job['kit'].get(key, 0) + quantity
        job['costs']['materials'] = round(job['costs']['materials'] + cost, 2)
        return quantity

    def _release_project_supply(self, job):
        job.pop('stock_reserve', None)
        for shipment in self.shipments:
            if shipment.get('job_id') == job['id']:
                del shipment['job_id'], shipment['stage']
        for key, item in job.pop('returnable_kit', {}).items():
            self._store_material(key, item['quantity'], item['cost'], item['quality'])
            if units := item.get('offcuts', 0):
                row = self._cutting_row(key)
                self._write_cutting_row(key, offcuts=row['offcuts'] + units)

    def reserve_stage_stock(self, job_id):
        """Reserve the stock on hand that a job's current stage still needs."""
        job = self._job(job_id)
        if not self._check_open() or not job or not self._unissued_stage_materials(job):
            return False, localized_text('procurement.reserve_stage_stock.1')
        if self.drawing_blocker(job):
            return False, localized_text('eng.review_buy')
        available = self.stage_reservable_stock(job)
        if not available:
            return False, localized_text('procurement.reserve_stage_stock.2')
        for key, quantity in available.items():
            self._release_displaced_stage_shipments(job, key, quantity)
            self._reserve_units(job, key, quantity)
        message = f'Stock reserved for {job["name"]}, project {job_id}.'
        self._log(message)
        return True, message
