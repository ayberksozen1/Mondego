"""The yard calendar: weekly views of work and maintenance and their effect on the
schedule.
"""

import copy

from yard_sim.catalogs.safety import MAINTENANCE_PLAN_DAYS, YARD_CALENDAR_DAYS
from yard_sim.resources import localized_text
from yard_sim.weather import SEVERE_WEATHER


class YardCalendarOperations:
    """`Game` mixin for the yard calendar."""

    def _calendar_crane_forecast(self, last_day, maintenance_day):
        "Forecast operations that have reached the crane stage."
        plan = copy.copy(self)
        plan._isolate_dispatch_state()
        plan.facility_maintenance = copy.deepcopy(self.facility_maintenance)
        plan.maintenance_plan = dict(day=maintenance_day, reason='') if maintenance_day else None
        plan._take_scheduled_shift()
        pending_float_out = any(self.mega_float_out_pending(job) for job in self.jobs)
        payments = self._scheduled_liquid_inflows() if maintenance_day or pending_float_out else {}
        plan.stats = self.stats.copy()
        positions = {}
        for day in range(self.day, last_day + 1):
            queue, maintenance_reason = [], ''
            if day > self.day:
                self._prepare_forecast_day(plan, day)
                track_cash = bool(plan.maintenance_plan or pending_float_out)
                if track_cash:
                    plan.cash = round(plan.cash + payments.get(day, 0.0), 2)
                    reason = plan._advance_planned_maintenance()
                    if day == maintenance_day:
                        maintenance_reason = reason
                stopped = bool(plan.operation_stop_reason())
                completed = {}
                # A pending haul can become eligible once automatic crew is assigned.
                auto_haul = plan.crew_automation_active() and plan.weather not in SEVERE_WEATHER
                has_crane_work = not stopped and (
                    plan._pending_crane_faults()
                    or any(
                        plan._crane_action(job)
                        or plan._refit_transfer_due(job)
                        or plan.mega_float_out_pending(job)
                        or (auto_haul and plan._refit_haul_pending(job))
                        for job in plan.jobs
                    )
                )
                if has_crane_work:
                    plan._advance_deliveries(predictive=True)
                    plan._repair_faulted_cranes()
                    plan._dispatch_shift_crew(log=False)
                if track_cash:
                    plan._money(-plan.daily_cost())
                if has_crane_work:
                    plan._run_dry_dock_float_out()
                    for job in plan._ordered_jobs():
                        plan._dispatch(job)
                    candidates = plan.crane_queue(current_shift=True)
                    completed = plan._run_crane(candidates)
                    completed.update(plan._run_refit_transfers(candidates, completed))
                    queue = [row for row in candidates if row['job_id'] in completed]
                if track_cash:
                    # Update the conditions that affect planned service on future days.
                    count = plan.workers - plan.free_workers()
                    plan._work_shift_wear(count, completed, industrial_stop=stopped)
            recorded = day == self.day
            snapshot = self if recorded else plan
            positions[day] = snapshot._quayside_calendar_row(day, queue, maintenance_reason, recorded)
        return positions

    def _quayside_calendar_row(self, day, queue, maintenance_reason, recorded):
        """End-of-shift berth occupancy, lifts and dry dock transfers."""
        movements = self._refit_calendar_slots(day, actual=recorded)
        queue.extend(move for move in movements if move['crane'] is not None)
        drydock_moves = [move for move in movements if move['crane'] is None]
        float_outs = [
            dict(id=job['id'], name=job['name'], actual=recorded, slot=(event['start_hour'], event['end_hour']))
            for event in self.yard_events
            if event['day'] == day and event['kind'] == 'float_out' and (job := self._job(event['job_id']))
        ]
        reserved = {
            job['id']: job['refit_movement']['dock_bay']
            for job in self.jobs
            if 'refit_movement' in job and job['location'] != 'dock'
        }
        occupied_berths = {job['bay'] for job in self.jobs if job['location'] == 'dock'}
        docks = tuple(
            sorted(
                (reserved.get(job['id'], job['bay']), job['id'], job['name'])
                for job in self.jobs
                if job['location'] == 'dock' or (job['id'] in reserved and reserved[job['id']] not in occupied_berths)
            )
        )
        return (
            docks,
            queue,
            self.planned_maintenance_hours(day),
            maintenance_reason,
            reserved,
            drydock_moves,
            float_outs,
        )

    def calendar_last_week(self):
        """Return the first day of the last calendar page that holds a planned date."""
        latest = max(
            self.day + MAINTENANCE_PLAN_DAYS,
            max((job['due'] for job in self.jobs), default=0),
            max((day for day, *_ in self._quality_inspection_bookings()), default=0),
            max((shipment['arrival'] for shipment in self.shipments), default=0),
            max((site['ready_day'] for site in self.facility_construction_sites()), default=0),
        )
        return self.day + ((latest - self.day) // YARD_CALENDAR_DAYS) * YARD_CALENDAR_DAYS

    def yard_calendar(self, first_day):
        "Show one week of the current plan with contractual due dates alongside estimates."
        week, horizon = self._calendar_week(first_day)
        positions, workshops, facility_services, inspections = {}, {}, {}, {}
        if first_day <= horizon:
            workshops = self._workshop_calendar(
                horizon, facility_services=facility_services, inspections=inspections, quayside=positions
            )
        operating_end = self._calendar_work_through(week[-1])
        construction = [site for site in self.facility_construction_sites() if site['ready_day'] <= operating_end]
        berth_openings = [site['ready_day'] for site in construction if site['kind'] == 'berth']
        days = {}
        for day in week:
            docks, crane, hours, maintenance_reason, reserved, drydock_moves, float_outs = positions.get(
                day, (None, (), 0, '', {}, [], [])
            )
            capacity = self.bays + sum(opening <= day for opening in berth_openings)
            days[day] = dict(
                day=day,
                estimated=docks is not None and day > self.day,
                docks=docks,
                capacity=capacity,
                due=[],
                arrivals=[],
                crane=crane,
                maintenance=hours,
                maintenance_reason=maintenance_reason,
                facility_services=facility_services.get(day, []),
                construction=[],
                workshops=workshops.get(day, ()),
                sea_trials=[],
                technical_inspections=[],
                quality_checks=[],
                float_out=float_outs,
                refit_reservations=reserved,
                refit_transfers=drydock_moves,
            )
            for category, entry in inspections.get(day, ()):
                days[day][category].append(entry)
        for job in self.jobs:
            if job['due'] in days:
                days[job['due']]['due'].append(dict(id=job['id'], name=job['name']))
        # Keep confirmed appointments visible in weeks beyond the workshop forecast.
        for day, job, state, field in self._quality_inspection_bookings():
            if day not in days or not horizon < day <= operating_end:
                continue
            entry = dict(id=job['id'], name=job['name'])
            if field == 'survey_due':
                category = 'sea_trials' if self.trial_required(job) else 'technical_inspections'
                days[day][category].append(entry)
            else:
                kind = {'test_due': 'hull_test', 'repair_due': 'hull_repair'}.get(field) or (
                    'phase_repair' if state['state'] == 'repair' else 'phase_audit'
                )
                days[day]['quality_checks'].append(dict(entry, kind=kind, actual=False))
        if (today := days.get(self.day)) is not None:
            for index, receipt in enumerate(reversed(self.supply_receipts)):
                if receipt['day'] == self.day:
                    today['arrivals'].append(
                        dict(receipt, receipt_index=index, quantity=receipt['accepted'] + receipt['rejected'])
                    )
            for category, entry in self._calendar_inspection_results(self.jobs + self.completed):
                today[category].append(entry)
            for event in self._completed_crane_lifts():
                job_id = event['job_id']
                job = self._job(job_id) or next((job for job in reversed(self.completed) if job['id'] == job_id), None)
                name = job['name'] if job else localized_text('calendar.project_number').format(id=job_id)
                today['crane'].append(
                    dict(
                        job_id=job_id,
                        name=name,
                        action=event['kind'],
                        actual=True,
                        start_hour=event['start_hour'],
                        end_hour=event['end_hour'],
                        crane=event.get('crane', 1),
                    )
                )
        for shipment in self.shipments:
            if shipment['arrival'] in days:
                days[shipment['arrival']]['arrivals'].append(
                    {key: shipment[key] for key in ('id', 'key', 'quantity', 'supplier')}
                )
        for site in construction:
            if site['ready_day'] in days:
                days[site['ready_day']]['construction'].append(site)
        return list(days.values())

    def _calendar_inspection_results(self, jobs, *, projected=False):
        for job in jobs:
            for entry in self._calendar_quality_results(job):
                if projected:
                    entry['actual'] = False
                    entry.pop('passed', None)
                yield 'quality_checks', entry
            reports = job['engineering']['reports']
            if not reports or reports[-1]['day'] != self.day:
                continue
            report = reports[-1]
            category = 'sea_trials' if report['source'] == 'sea_trial' else 'technical_inspections'
            entry = dict(id=job['id'], name=job['name'])
            if not projected:
                entry['passed'] = report['passed']
            yield category, entry

    def _calendar_quality_results(self, job):
        entry = dict(id=job['id'], name=job['name'], actual=True)
        for index, report in enumerate(job.get('hull_test', {}).get('reports', ())):
            if report['day'] == self.day:
                kind = 'hull_repair' if index else 'hull_test'
                passed = min(report['scores']) >= self._hull_profile(job)['limit']
                yield dict(entry, kind=kind, passed=passed)
        audit = job.get('quality_audit')
        if audit:
            if audit['inspected'] == self.day:
                limit = self._quality_audit_terms(job, audit['phase'])['audit_limit']
                yield dict(entry, kind='phase_audit', passed=audit['score'] >= limit)
            if audit['repaired'] == self.day:
                yield dict(entry, kind='phase_repair')

    def maintenance_schedule_impact(self, day):
        "Compare the booked maintenance date with an alternative without changing resources."
        if type(day) is not int or not self.day < day <= self.day + MAINTENANCE_PLAN_DAYS:
            raise ValueError(localized_text('game.maintenance_schedule_impact.1'))
        if not self.arrival_within_session(day):
            raise ValueError(localized_text('maintenance.after_deadline'))
        booked = self.maintenance_plan['day'] if self.maintenance_plan else None
        if day == booked or not self.jobs:
            return []
        last = self.playable_through(self.day + MAINTENANCE_PLAN_DAYS + YARD_CALENDAR_DAYS)

        def slots(service_day):
            proposal = copy.copy(self)
            proposal.maintenance_plan = dict(day=service_day, reason='') if service_day else None
            quayside = {}
            proposal._workshop_calendar(last, quayside=quayside)
            return {
                (row['job_id'], row['action']): (date, row['start_hour'], row['end_hour'], row['crane'])
                for date, (_, queue, *_) in quayside.items()
                for row in queue
            }

        before, after = slots(booked), slots(day)
        rows = []
        for job_id, action in sorted(before.keys() | after.keys()):
            old, new = before.get((job_id, action)), after.get((job_id, action))
            if old != new:
                rows.append(
                    dict(
                        job_id=job_id,
                        action=action,
                        name=self._job(job_id)['name'],
                        before=old[:3] if old else None,
                        after=new[:3] if new else None,
                        before_crane=old[3] if old else None,
                        after_crane=new[3] if new else None,
                    )
                )
        return sorted(rows, key=lambda row: min(slot for slot in (row['before'], row['after']) if slot is not None))
