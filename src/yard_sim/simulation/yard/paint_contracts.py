"""Outsourced painting: vendor quotes, start, status and delivery forecasts."""

import copy
import random

from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.catalogs.workshops import PAINT_CONTRACTORS
from yard_sim.resources import localized_text


class PaintContractsOperations:
    """`Game` mixin for outsourced painting."""

    def can_offer_paint_outsource(self, job):
        """Return whether a project's painting stage can still be sent to an outside contractor."""
        return bool(
            self.PAINT_OUTSOURCING_ENABLED
            and job is not None
            and self.shop_for(job) == 'painting'
            and job['location'] == 'dock'
            and job['engine_installed']
            and not job['started']
            and 'paint_order' not in job
        )

    def _paint_vendor_quote(self, job, vendor):
        spec = PAINT_CONTRACTORS[vendor]
        length = BOAT_TYPES[job['type']]['length']
        effort = self.project_stages(job)[2]['effort']
        return dict(
            vendor=vendor,
            name=spec['name'],
            days=spec['work'] + spec['transport'],
            transport=spec['transport'],
            cost=round(spec['base'] + length * spec['tow'] + effort * spec['rate']),
            risk=spec['risk'],
            rework_days=spec['rework'],
        )

    def _paint_booking_blocker(self, job):
        if not self._check_open() or self.operation_stop_reason():
            return localized_text('outsource.closed')
        if not self.project_engineering_staffed(job) or self.drawing_blocker(job):
            return localized_text('outsource.engineering')
        if missing_design_team := self._project_specialist_blocker(job):
            return missing_design_team
        check = job.get('intermediate_check', {}).get('state')
        if check in ('inspection', 'repair', 'defect'):
            return localized_text('outsource.check')
        if job.get('change_order', {}).get('state') == 'pending':
            return localized_text('outsource.scope')
        inbound = self._incoming_stage_quantities(job)
        if (
            inbound
            or self.stage_needs(job)
            or any(
                self._issuable_stock(job, key, amount, inbound) < amount
                for key, amount in self._unissued_stage_materials(job).items()
            )
        ):
            return localized_text('outsource.materials')
        return ''

    def _paint_reservations(self, vendor):
        orders = [
            job['paint_order']
            for job in self.jobs
            if self.paint_outsource_pending(job) and job['paint_order']['vendor'] == vendor
        ]
        return sorted(orders, key=lambda order: (order.get('dispatch_day', order['start']), order['promised_day']))

    def _resolve_paint_queue(self, vendor):
        """Push future reservations past the preceding booking without changing promises."""
        available = self.day
        for order in self._paint_reservations(vendor):
            dispatch = order.get('dispatch_day')
            if dispatch is not None and dispatch >= self.day and dispatch < available:
                delay = available - dispatch
                for key in ('dispatch_day', 'work_day', 'finish_day', 'return_day'):
                    order[key] += delay
            available = max(available, order['return_day'])

    def _paint_queue_consistent(self):
        for vendor in PAINT_CONTRACTORS:
            available = 0
            for order in self._paint_reservations(vendor):
                if 'dispatch_day' in order and order['dispatch_day'] < available:
                    return False
                available = max(available, order['return_day'])
        return True

    def _paint_quote_schedule(self, vendor, quote):
        available = max((order['return_day'] for order in self._paint_reservations(vendor)), default=self.day)
        dispatch = max(self.day, available)
        work = dispatch + (quote['transport'] + 1) // 2
        finish = work + PAINT_CONTRACTORS[vendor]['work']
        return dict(
            dispatch_day=dispatch,
            work_day=work,
            finish_day=finish,
            return_day=dispatch + quote['days'],
            wait_days=dispatch - self.day,
        )

    def paint_outsource_quotes(self, job):
        """Return each paint contractor's quote and schedule for a project, with whether it can be booked."""
        if not self.can_offer_paint_outsource(job):
            return []
        reason = self._paint_booking_blocker(job)
        quotes = []
        for vendor in PAINT_CONTRACTORS:
            row = self._paint_vendor_quote(job, vendor)
            dates = self._paint_quote_schedule(vendor, row)
            blocker = reason or self.investment_deadline_reason(dates['return_day'])
            if not blocker and self.cash < row['cost']:
                blocker = localized_text('outsource.funds')
            quotes.append(dict(row, **dates, enabled=not blocker, reason=blocker))
        return quotes

    def start_paint_outsource(self, job_id, vendor):
        """Send a project's painting stage to a contractor, issuing its materials and paying the quote."""
        job = self._job(job_id) if type(job_id) is int else None
        quote = next((row for row in self.paint_outsource_quotes(job) if row['vendor'] == vendor), None)
        if quote is None:
            return False, localized_text('outsource.unavailable')
        if not quote['enabled']:
            return False, quote['reason']
        self._dispatch(job)
        # Booking's material check uses the same stock issue rules as dispatch.
        consume_cutting_kit = getattr(self, '_consume_cutting_kit', None)
        if consume_cutting_kit is not None:
            consume_cutting_kit(job, job['stage'])
        job['started'] = True
        job['kit'] = {}
        job.pop('returnable_kit', None)
        self._release_work_order(job_id)
        self._money(-quote['cost'])
        job['paint_order'] = dict(
            vendor=vendor,
            start=self.day,
            promised_day=quote['return_day'],
            return_day=quote['return_day'],
            completed_day=0,
            state='transit',
            cost=quote['cost'],
            defect=False,
            dispatch_day=quote['dispatch_day'],
            work_day=quote['work_day'],
            finish_day=quote['finish_day'],
        )
        message = localized_text('outsource.booked').format(job=job['name'], day=quote['return_day'])
        self._log(message)
        return True, message

    def paint_outsource_status(self, job):
        """Return the status of a project's outsourced paint order, or an empty string without one."""
        order = job.get('paint_order')
        if not order:
            return ''
        dispatch = order.get('dispatch_day', order['start'])
        if self.day < dispatch and order['state'] == 'transit':
            return localized_text('operations.paint_queued').format(dispatch=dispatch, day=order['return_day'])
        key = (
            localized_text('outsource.complete')
            if order['state'] == 'complete'
            else localized_text('outsource.rework')
            if order['state'] == 'rework'
            else localized_text('outsource.transit')
        )
        return key.format(day=order['return_day'])

    def _advance_paint_orders(self, *, predictive=False):
        if not self.PAINT_OUTSOURCING_ENABLED:
            return
        for vendor in PAINT_CONTRACTORS:
            self._resolve_paint_queue(vendor)
        pending = (job for job in self.jobs if self.paint_outsource_pending(job))
        for job in sorted(pending, key=lambda row: row['paint_order']['return_day']):
            order = job['paint_order']
            if order['return_day'] > self.day:
                continue
            vendor = PAINT_CONTRACTORS[order['vendor']]
            token = f'paint/{self.seed}/{job["id"]}/{order["start"]}/{order["vendor"]}'
            if (
                order['state'] == 'transit'
                and not (predictive or getattr(self, 'PROJECTING_DELIVERY', False))
                and random.Random(token).random() < vendor['risk']
            ):
                delay = self.day + vendor['rework'] - order['return_day']
                order.update(state='rework', defect=True, return_day=self.day + vendor['rework'])
                if 'finish_day' in order:
                    order['finish_day'] += delay
                self._resolve_paint_queue(order['vendor'])
                self._log(f'{job["name"]} · {self.paint_outsource_status(job)}')
                continue
            work = self.project_stages(job)[2]['effort']
            quality = vendor['quality'] - (vendor['penalty'] if order['defect'] else 0)
            self._record_phase_quality(job, 2, work, quality)
            if order['defect']:
                self._phase_quality_row(job, 2)['errors'] += 1
            if self.billing_stage(job) == 2:
                self._invoice(job, 'hull', self.billing_terms(job)['hull'])
            job.update(stage=3, progress=0.0, started=False)
            self._release_phase_specialists(job, 2)
            order.update(state='complete', completed_day=self.day)
            self._log(f'{job["name"]} · {self.paint_outsource_status(job)}')

    def _paint_order_consistent(self, job):
        if 'paint_order' not in job:
            return True
        order = job['paint_order']
        base = {'vendor', 'start', 'promised_day', 'return_day', 'completed_day', 'state', 'cost', 'defect'}
        schedule = {'dispatch_day', 'work_day', 'finish_day'}
        if (
            not isinstance(order, dict)
            or set(order) not in (base, base | schedule)
            or type(order['vendor']) is not str
            or order['vendor'] not in PAINT_CONTRACTORS
            or order['state'] not in ('transit', 'rework', 'complete')
            or type(order['defect']) is not bool
            or job.get('refit')
            or 2 in BOAT_TYPES[job['type']].get('woodwork_stages', ())
            or not job['engine_installed']
            or job['location'] != 'dock'
        ):
            return False
        if any(type(order[key]) is not int for key in ('start', 'promised_day', 'return_day', 'completed_day', 'cost')):
            return False
        start, promised, returned, finished = (
            order[key] for key in ('start', 'promised_day', 'return_day', 'completed_day')
        )
        last = job.get('delivered_day', self.day)
        quote = self._paint_vendor_quote(job, order['vendor'])
        if not job['accepted_day'] <= start <= last or order['cost'] != quote['cost']:
            return False
        extra_work = quote['rework_days'] if order['defect'] else 0
        if 'dispatch_day' in order:
            if any(type(order[key]) is not int for key in schedule):
                return False
            dispatch, work, finish = (order[key] for key in ('dispatch_day', 'work_day', 'finish_day'))
            expected_work = dispatch + (quote['transport'] + 1) // 2
            if not (
                start + quote['days'] <= promised <= dispatch + quote['days']
                and work == expected_work
                and finish == work + quote['days'] - quote['transport'] + extra_work
                and returned == finish + quote['transport'] // 2
            ):
                return False
        elif promised != start + quote['days'] or returned != promised + extra_work:
            return False
        if order['state'] == 'complete':
            return returned <= finished <= last and job['stage'] >= 3
        return (
            job['status'] == 'active'
            and job['stage'] == 2
            and job['started']
            and not job['progress']
            and not finished
            and self.day < returned
            and order['defect'] == (order['state'] == 'rework')
            and (not order['defect'] or promised <= self.day)
        )

    def paint_expansion_delivery(self, job_id):
        """Forecast a project's delivery after adding a paint station, or None if the expansion is refused."""
        plan = copy.deepcopy(self)
        ok, _ = plan.upgrade_shop('painting')
        return plan.paint_delivery_forecast(job_id) if ok else None

    def paint_vendor_delivery(self, job_id, vendor):
        """Forecast a project's delivery after booking a paint contractor, or None if the booking is refused."""
        plan = copy.deepcopy(self)
        ok, _ = plan.start_paint_outsource(job_id, vendor)
        return plan.paint_delivery_forecast(job_id) if ok else None

    def paint_delivery_forecast(self, job_id):
        """Return a project's projected delivery day."""
        return self.projected_delivery(job_id)
