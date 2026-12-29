"""Workshop scheduling: production rates, stage needs and supply, workshop queues
and the shared project calendar.
"""

import copy

from yard_sim.catalogs.management import INDUSTRIAL_WORKSHOP_BONUS, YARD_DISRUPTIONS
from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.policies import SHIFTS
from yard_sim.catalogs.safety import (
    FACILITY_MAINTENANCE,
    MAINTENANCE_PLAN_DAYS,
    SHIFT_PREVIEW_DAYS,
    YARD_CALENDAR_DAYS,
)
from yard_sim.catalogs.scheduling import CRANE_SHIFT_HOURS, CRANE_SHIFT_START
from yard_sim.catalogs.trades import DIVER_REFIT_SPEED_BONUS, ROLES
from yard_sim.catalogs.waste import WASTE_KG_PER_EFFORT
from yard_sim.catalogs.workshops import PROJECT_SPECIALIST_ROLES, SHOP_TYPES
from yard_sim.resources import localized_text


class WorkshopScheduleOperations:
    """`Game` mixin for production rates and workshop queues."""

    def _shift_projection(self, job_id):
        opening, risk = self, None
        if self.has_next_playable_shift():
            opening, _ = self._forecast_shift_opening(dispatch_crew=True)
            approved_crew = getattr(opening, 'next_shift_crew', None)
            exposure = opening.risk_exposure(current_shift=True, crew_prepared=bool(approved_crew))
            risk = opening.incident_risk(exposure)
        result = dict(
            shift=self._shift_on(self.day + 1),
            ready_day=None,
            delivery_day=None,
            job_wages=None,
            blocked='',
            blocker='',
            yard_payroll=opening.payroll_daily(),
            safety=opening.safety_score,
            incident_risk=risk,
        )
        if job_id is None:
            return result
        if not self._check_open():
            return dict(result, blocked='stopped', blocker=self.operation_stop_reason())
        if self._job(job_id) is None:
            return dict(result, blocked='missing', blocker=localized_text('menus.shift_preview.reason_copy.missing.1'))

        forecast = self._delivery_path_simulation(job_id, SHIFT_PREVIEW_DAYS, assume_rework=False)
        for key in ('ready_day', 'delivery_day', 'job_wages'):
            result[key] = forecast[key]
        if result['delivery_day'] is None:
            result['blocked'] = forecast['blocker_kind'] or 'horizon'
            end = self.playable_through(self.day + SHIFT_PREVIEW_DAYS)
            result['blocker'] = forecast['blocker'] or localized_text('shift.no_delivery_by').format(day=end)
        return result

    @staticmethod
    def _workshop_station(clocks):
        return min(range(len(clocks)), key=clocks.__getitem__)

    def workshop_waits_next_shift(self, job, position=None):
        """Whether the current phase would receive no station time next shift."""
        if not self.HOURLY_WORKSHOPS:
            position = position or self.shop_position(job)
            return position is not None and position[0] > position[1]
        shop = self.shop_for(job)
        if not shop:
            return False
        plan = self._next_shift_conditions()
        shift = plan.crane_shift_hours()
        end = CRANE_SHIFT_START + shift
        clocks = [CRANE_SHIFT_START + plan.workshop_hold_hours(plan.day)] * plan.shop_capacity(shop)
        for other in plan.shop_queue(shop):
            if not plan._shop_stage_ready(other, plan.day):
                continue
            station = self._workshop_station(clocks)
            if other['id'] == job['id']:
                return clocks[station] >= end - 0.00001
            rate = plan.production_rate(other)
            if rate > 0:
                effort = plan.project_stages(other)[other['stage']]['effort'] - other['progress']
                clocks[station] += shift * effort / rate
        return False

    def _run_hourly_workshops(
        self, engine_ends, *, power_hold=0, workshop_hold=0, allow_errors=False, productive_hours=None, phase_log=None
    ):
        """Share stations in chronological order, retaining each project's own clock."""
        shift = self.crane_shift_hours()
        closing = CRANE_SHIFT_START + shift - power_hold
        opening = CRANE_SHIFT_START + self.workshop_hold_hours(self.day) + workshop_hold
        clocks = {shop: [opening] * self.shop_capacity(shop) for shop in SHOP_TYPES}
        last_users = {shop: [None] * len(lanes) for shop, lanes in clocks.items()}
        ordered = self._ordered_jobs()
        jobs = {job['id']: job for job in ordered}
        priority = {job['id']: index for index, job in enumerate(ordered)}
        pending = dict.fromkeys(jobs, float(CRANE_SHIFT_START))
        pending.update(engine_ends)
        worked = set()
        rows = []

        def row(job, shop, station=0, start=None, end=None, reason=''):
            return dict(
                shop=shop,
                job_id=job['id'],
                name=job['name'],
                stage=job['stage'],
                station=station,
                start_hour=start,
                end_hour=end,
                reason=reason,
            )

        while pending:
            candidates = []
            waits = {}
            for ident, ready in pending.items():
                job = jobs[ident]
                if (
                    ready >= closing - 0.00001
                    or job['status'] != 'active'
                    or self._crane_action(job)
                    or self.mega_engine_pending(job)
                ):
                    continue
                shop = self.shop_for(job)
                stopped = self._intermediate_stops(job)
                missing = not stopped and self.stage_needs(job)
                unavailable = not (stopped or missing) and self._attendance_block(job)
                if stopped or missing or unavailable:
                    if shop:
                        reason = 'inspection' if stopped else 'materials' if missing else 'crew'
                        waits[ident] = row(job, shop, reason=reason)
                    continue
                station = self._workshop_station(clocks[shop]) if shop else None
                start = max(ready, clocks[shop][station]) if shop else ready
                if start >= closing - 0.00001:
                    reason = 'capacity'
                    if opening >= closing - 0.00001:
                        reason = 'disruption' if workshop_hold else 'maintenance'
                    waits[ident] = row(job, shop, reason=reason)
                    continue
                reserved = shop and self.shop_reservations[shop] == ident
                candidates.append((start, not reserved, priority[ident], station, job, shop))
            if not candidates:
                for wait in waits.values():
                    if wait['reason'] in ('capacity', 'maintenance', 'disruption'):
                        self.shop_waits[wait['shop']] += 1
                rows.extend(waits.values())
                break

            start, _, _, station, job, shop = min(candidates)
            ident = job['id']
            phase = job['stage']
            booking = row(job, shop, station + 1, start) if shop else None
            elapsed = self._produce(
                job,
                available=(closing - start) / shift,
                allow_errors=allow_errors and ident not in worked,
                productive_hours=productive_hours,
                scheduled=True,
                phase_log=phase_log,
            )
            if elapsed <= 0.000001:
                pending.pop(ident)
                continue
            end = min(closing, start + elapsed * shift)
            worked.add(ident)
            if phase == 1 and (
                self.can_offer_paint_outsource(job)
                or (job['stage'] == 2 and job['location'] == 'slipway' and self.land_launch_stage(job) == 3)
            ):
                # The pre-launch coat and optional external paint are separate shift decisions.
                pending.pop(ident)
            else:
                pending[ident] = end
            if shop:
                clocks[shop][station] = end
                last_users[shop][station] = ident
                if self.shop_reservations[shop] == ident:
                    self.shop_reservations[shop] = 0
                booking['end_hour'] = end
                rows.append(booking)

        self.shop_usage = {
            shop: list(dict.fromkeys(ident for ident in users if ident is not None))
            for shop, users in last_users.items()
        }
        return rows

    def _closed_workshops(self):
        return [
            dict(
                shop=shop,
                job_id=job['id'],
                name=job['name'],
                stage=job['stage'],
                station=0,
                start_hour=None,
                end_hour=None,
                reason='closed',
            )
            for job in self._ordered_jobs()
            if (shop := self.shop_for(job))
        ]

    def _workshop_calendar(
        self, last_day, *, project_resources=None, facility_services=None, inspections=None, quayside=None
    ):
        """Last actual shift and deterministic estimates using currently known orders."""
        recap = self.shift_recap or {}
        positions = {self.day: recap.get('workshops', ())}
        if project_resources is not None:
            project_resources[self.day] = self._shared_schedule_resources()
        if quayside is not None:
            quayside[self.day] = self._quayside_calendar_row(self.day, [], '', True)
        service_days = {}
        if facility_services is not None and self.TRACK_FACILITY_MAINTENANCE:
            facility_services[self.day] = []
            for group, spec, state in self._facility_service_records():
                if state['service_day'] == self.day:
                    facility_services[self.day].append(dict(group=group, cost=spec['cost'], status='actual'))
                if state['plan'] and state['plan']['day'] <= last_day:
                    service_days[group] = state['plan']['day']
        has_workshop_work = self.HOURLY_WORKSHOPS and any(job['status'] == 'active' for job in self.jobs)
        has_inspections = any(self._quality_inspection_bookings())
        complete_week = project_resources is not None or quayside is not None
        if last_day <= self.day or not (complete_week or service_days or has_workshop_work or has_inspections):
            return positions
        plan = copy.deepcopy(self)
        plan._take_scheduled_shift()
        for day in range(self.day + 1, last_day + 1):
            self._prepare_forecast_day(plan, day)
            plan._settle_opening_cash()
            plan._advance_shift_receipts(predictive=True)
            service_results = {} if service_days else None
            maintenance_reason = plan._advance_planned_maintenance(facility_results=service_results)
            if service_results:
                facility_services[day] = [
                    dict(
                        group=group,
                        cost=FACILITY_MAINTENANCE[group]['cost'],
                        status='expected' if result == 'complete' else result,
                    )
                    for group, result in service_results.items()
                    if result == 'complete' or service_days.get(group) == day
                ]
            plan._advance_support_buildings()
            stopped = bool(plan.operation_stop_reason())
            bill_before_work = not stopped and any(plan.mega_float_out_pending(job) for job in plan.jobs)
            if not stopped:
                plan._dispatch_shift_crew(log=False)
            if bill_before_work:
                plan._money(-plan.daily_cost())
            assigned = plan.workers - plan.free_workers()
            rows = plan._closed_workshops() if stopped else []
            candidates, crane_hours = ([], {}) if stopped else plan._work_production_shift(workshop_log=rows)
            if quayside is not None:
                lifts = [row for row in candidates if row['job_id'] in crane_hours]
                quayside[day] = plan._quayside_calendar_row(day, lifts, maintenance_reason, False)
            plan._work_shift_wear(assigned, crane_hours, industrial_stop=stopped, workshop_log=rows)
            if has_inspections:
                plan._advance_quality_inspection_shift(stopped)
                if plan._check_open():
                    plan.advance_engineering(stopped=stopped)
                if inspections is not None:
                    inspections[day] = list(plan._calendar_inspection_results(plan.jobs, projected=True))
                has_inspections = any(plan._quality_inspection_bookings())
            elif not stopped:
                plan._advance_hull_checks(False)
                plan.advance_engineering()
            if not bill_before_work:
                plan._money(-plan.daily_cost())
            positions[day] = rows
            if project_resources is not None:
                project_resources[day] = plan._shared_schedule_resources()
            pending_services = any(plan.facility_maintenance[group]['plan'] for group in service_days)
            if not (complete_week or pending_services or has_inspections) and not any(
                job['status'] == 'active' for job in plan.jobs
            ):
                break
        return positions

    def _completed_crane_lifts(self):
        """Yield this shift's ordinary crane lifts and their recorded hours."""
        return (
            event
            for event in self.yard_events
            if event['day'] == self.day
            and event['kind'] in ('launch', 'engine')
            and 'start_hour' in event
            and 'end_hour' in event
        )

    def _shared_schedule_resources(self):
        """End-of-shift occupancy, staffing assignments and the shift's crane work."""
        crane = {}
        for item in (*self._completed_crane_lifts(), *self._refit_calendar_slots(self.day, actual=True)):
            if (lane := item.get('crane', 1)) is not None:
                crane.setdefault(item['job_id'], []).append((lane, item['start_hour'], item['end_hour']))
        rows = []
        for job in sorted(self.jobs, key=lambda item: (item['due'], item['id'])):
            ident = job['id']
            staffed = self.project_staffing(job)
            roles = [
                (role, staffed['assigned'].get(role, 0), staffed['required'].get(role, 0))
                for role in PROJECT_SPECIALIST_ROLES
                if staffed['assigned'].get(role) or staffed['required'].get(role)
            ]
            movement = job.get('refit_movement')
            reserved = movement['dock_bay'] if movement and job['location'] != 'dock' else None
            rows.append(
                dict(
                    id=ident,
                    name=job['name'],
                    due=job['due'],
                    location=job['location'],
                    bay=job['bay'],
                    reserved=reserved,
                    engineer=self.project_engineering_staffed(job),
                    crew=sum(self.present_crew(job).values()),
                    assigned=job['workers'],
                    roles=roles,
                    crane=tuple(sorted(crane.get(ident, ()), key=lambda slot: slot[1])),
                )
            )
        return rows

    def _calendar_work_through(self, day):
        """Bound operating calendar days while retaining contractual dates."""
        return self.playable_through(day) if self.has_next_playable_shift() else self.day

    def _calendar_week(self, first_day):
        if type(first_day) is not int or not self.day <= first_day <= self.calendar_last_week():
            raise ValueError(localized_text('game.yard_calendar.1'))
        week = range(first_day, first_day + YARD_CALENDAR_DAYS)
        horizon = min(week[-1], self.day + MAINTENANCE_PLAN_DAYS + YARD_CALENDAR_DAYS - 1)
        return week, self._calendar_work_through(horizon)

    def shared_project_calendar(self, first_day):
        """Week of actual and estimated resource assignments for open projects."""
        week, horizon = self._calendar_week(first_day)
        resources = {}
        if first_day <= horizon:
            self._workshop_calendar(horizon, project_resources=resources)
        return [(day, resources.get(day)) for day in week]

    def _workshop_slots_consistent(self, rows):
        if not isinstance(rows, list) or len(rows) > 30:
            return False
        clocks = {}
        shift_end = CRANE_SHIFT_START + max(CRANE_SHIFT_HOURS.values())
        for row in rows:
            if not isinstance(row, dict) or set(row) != {
                'shop',
                'job_id',
                'name',
                'stage',
                'station',
                'start_hour',
                'end_hour',
                'reason',
            }:
                return False
            shop, job_id, station = row['shop'], row['job_id'], row['station']
            start, end, reason = row['start_hour'], row['end_hour'], row['reason']
            if (
                shop not in SHOP_TYPES
                or type(job_id) is not int
                or not 0 < job_id < self.next_id
                or not isinstance(row['name'], str)
                or len(row['name']) > 120
                or type(row['stage']) is not int
                or not 0 <= row['stage'] <= 3
                or type(station) is not int
            ):
                return False
            if reason:
                if (
                    reason not in ('crew', 'materials', 'capacity', 'maintenance', 'inspection', 'closed', 'disruption')
                    or station != 0
                    or start is not None
                    or end is not None
                ):
                    return False
                continue
            if not (
                reason == ''
                and 1 <= station <= self.shop_capacity(shop)
                and type(start) in (int, float)
                and type(end) in (int, float)
                and CRANE_SHIFT_START <= start < end <= shift_end
            ):
                return False
            key = shop, station
            if start < clocks.get(key, CRANE_SHIFT_START):
                return False
            clocks[key] = end
        return True

    def _work_production_shift(self, *, forcing=None, productive_hours=None, disruption=None, workshop_log=None):
        self._run_dry_dock_float_out()
        for job in self._ordered_jobs():
            self._dispatch(job)
        self._repair_faulted_cranes()
        queue = self.crane_queue(current_shift=True)
        exposed = queue
        if forcing is not None and not any(row['start_hour'] is not None for row in queue):
            if movement := self._refit_lift_candidate():
                exposed = [movement]
        failed = self._crane_breakdown(exposed, forcing) if forcing is not None else ()
        if failed:
            unavailable = () if self.CRANE_REPAIRS_ENABLED else failed
            queue = self.crane_queue(current_shift=True, unavailable_cranes=unavailable)
        hours = self._run_crane(queue)
        hours.update(self._run_refit_transfers(queue, hours))
        if forcing is not None:
            managed = next((row for row in queue if row.get('manager_priority') and row['job_id'] in hours), None)
            if managed:
                order = self._job(managed['job_id'])
                self._log(
                    localized_text('ops.crane_priority').format(
                        id=managed['job_id'], name=managed['name'], due=order['due']
                    )
                )
        # A canoe's flotation work cannot start before its scheduled hoist ends.
        work_start = {
            row['job_id']: row['end_hour']
            for row in queue
            if row['job_id'] in hours
            and (
                row['action'] == 'engine'
                or (row['action'] == 'launch' and self.land_launch_stage(self._job(row['job_id'])) == 3)
            )
        }
        shift_hours = self.crane_shift_hours()
        power_hold = YARD_DISRUPTIONS['site_voltage_dip']['amount'] if disruption == 'site_voltage_dip' else 0
        workshop_hold = (
            YARD_DISRUPTIONS['workshop_tool_failure']['amount'] if disruption == 'workshop_tool_failure' else 0
        )
        work_start.update(self._run_drydock_engine(power_hold=power_hold, workshop_hold=workshop_hold))
        if self.HOURLY_WORKSHOPS:
            rows = self._run_hourly_workshops(
                work_start,
                power_hold=power_hold,
                workshop_hold=workshop_hold,
                allow_errors=forcing is not None,
                productive_hours=productive_hours,
            )
            if workshop_log is not None:
                workshop_log.extend(rows)
        else:
            for job in self._ordered_jobs():
                start = work_start.get(job['id'], CRANE_SHIFT_START)
                available = max(0.0, (CRANE_SHIFT_START + shift_hours - start - power_hold) / shift_hours)
                self._produce(
                    job,
                    available=available,
                    allow_errors=forcing is not None,
                    productive_hours=productive_hours,
                    workshop_disruption_hours=workshop_hold,
                )
        self._resolve_intermediate_checks()
        return queue, hours

    def industrial_workshop_bonus(self, job=None):
        """The planner shortens workshop preparation for the same unit of work."""
        if self.admin_employed('industrial_engineer') and (job is None or self.shop_for(job)):
            return INDUSTRIAL_WORKSHOP_BONUS * self.admin_experience_factor('industrial_engineer')
        return 0.0

    def industrial_workshop_report(self):
        """Count tomorrow's prepared workshop jobs against the real work positions."""
        plan, stopped = self._crane_preview_state()
        bonus = self.industrial_workshop_bonus()
        rows = {}
        for shop in SHOP_TYPES:
            capacity = plan.shop_capacity(shop)
            ready = (
                []
                if stopped
                else [
                    job['id']
                    for job in plan.shop_queue(shop)
                    if not plan._crane_action(job)
                    and not plan.stage_needs(job)
                    and not plan._attendance_block(job)
                    and not plan._intermediate_stops(job)
                ]
            )
            waiting = (
                [job_id for job_id in ready if self.workshop_waits_next_shift(self._job(job_id))]
                if self.HOURLY_WORKSHOPS
                else ready[capacity:]
            )
            rows[shop] = dict(capacity=capacity, ready=len(ready), waiting=len(waiting), waiting_jobs=waiting)
        return dict(day=plan.day, active=bool(bonus), bonus_percent=round(100 * bonus), stopped=stopped, rows=rows)

    def production_rate(self, job):
        """Return a project's progress per shift from its labor, the yard's equipment, the weather and the shift."""
        capacity = (
            1 + 0.15 * self.upgrades['crane'] + 0.10 * self.upgrades['training'] + 0.12 * self.buildings['workshop']
        )
        capacity *= (1 + self.support_effects()['production_bonus']) * (1.0 + self.research_effect('workflow'))
        capacity *= 1 + self.it_efficiency_bonus()
        labour = self._labour_units(job)
        shop = self.shop_for(job)
        if shop:
            capacity *= 1 + 0.05 * (self.shop_levels[shop] - 1)
            capacity *= 1 + self.industrial_workshop_bonus(job)
            capacity *= self.workshop_condition_factor()
        if job['stage'] == 0 and not job.get('refit'):
            capacity *= 1.0 + self.research_effect('structure_analysis')
        if job['stage'] == 2 and job.get('refit') and self.trial_diver_assigned(job):
            capacity *= 1.0 + DIVER_REFIT_SPEED_BONUS
        if job.get('rush'):
            capacity *= 1.15
        return round(
            labour * capacity * self.weather_factor * SHIFTS[self.shift]['factor'] * self.training_capacity_factor(), 3
        )

    def stage_needs(self, job):
        """Return the materials the current stage still lacks after reserved and free stock, by resource."""
        unissued = self._unissued_stage_materials(job)
        if not unissued:
            return {}
        reserved = job.get('stock_reserve', {})
        free = self.stage_reservable_stock(job)
        return {
            key: missing
            for key, needed in unissued.items()
            if (missing := needed - reserved.get(key, 0) - free.get(key, 0)) > 0
        }

    def stage_supply(self, job, *, include_prepaid=True):
        """Quantities to order and the date covered materials are expected."""
        unissued = self._unissued_stage_materials(job)
        if not unissued:
            return {}, None
        if not self.shipments and not (include_prepaid and self.supply_agreements):
            return self.stage_needs(job), None
        plans, _, _ = self._stage_material_plan(through=job['id'], include_prepaid=include_prepaid)
        stage = plans.get(job['id'])
        return (stage['missing'], stage['arrival']) if stage else ({}, None)

    def _dispatch(self, job):
        """Request materials for this stage and dispatch a forklift for each transfer."""
        if self.drawing_blocker(job) or self._crane_action(job) == 'launch':
            return
        incoming = self._incoming_stage_quantities(job)
        for key, needed in self._unissued_stage_materials(job).items():
            moved = self._issue_stage_stock(job, key, needed, incoming)
            if moved:
                destination = 'workshop' if job['location'] in ('slipway', 'drydock') else 'berths'
                self._event('forklift', job, key, moved, destination, RESOURCE_INFO[key]['label'])

    def _produce(
        self,
        job,
        *,
        available=1.0,
        allow_errors=True,
        productive_hours=None,
        workshop_disruption_hours=0,
        scheduled=False,
        phase_log=None,
    ):
        if job['status'] != 'active' or not job['workers'] or self._crane_action(job):
            return 0.0
        if self._intermediate_stops(job):
            return 0.0
        stages = self.project_stages(job)
        checked_errors = False
        elapsed = 0.0
        while available > 0.00001 and job['status'] == 'active':
            if self._crane_action(job) or self.mega_engine_pending(job) or self._attendance_block(job):
                break
            phase = job['stage']
            if not scheduled and self.shop_for(job):
                hold = self.workshop_hold_hours(self.day) + workshop_disruption_hours
                available = min(available, 1 - hold / self.crane_shift_hours())
                if available <= 0:
                    break
            if not job['started']:
                self._dispatch(job)
                if any(job['kit'].get(k, 0) < v for k, v in self.stage_materials(job, phase).items()):
                    break
            if not scheduled and not self._use_shop(job):
                break
            if not job['started']:
                self._consume_cutting_kit(job, phase)
                job['started'] = True
                job['kit'] = {}
                job.pop('returnable_kit', None)
            if not checked_errors:
                checked_errors = True
                if allow_errors and self._work_error(job):
                    elapsed += available * 0.30
                    available *= 0.70
            rate = self.production_rate(job)
            if rate <= 0:
                break
            used = min(available * rate, stages[phase]['effort'] - job['progress'])
            self.record_quality(job, used)
            self._add_station_waste(used * WASTE_KG_PER_EFFORT[phase])
            self._learn_trade(job, used)
            job['progress'] = round(job['progress'] + used, 6)
            consumed = used / rate
            elapsed += consumed
            trace = getattr(self, '_delivery_schedule_trace', None)
            if trace is not None and trace[0] == job['id'] and consumed > 0.000001:
                trace[1].setdefault(('production', phase), self.day)
            if phase_log is not None:
                phase_log.append(
                    (
                        job['type'],
                        phase,
                        self.shop_for(job),
                        consumed * self.crane_shift_hours(),
                        self._crew_slots(job)[0],
                    )
                )
            if productive_hours is not None:
                job_id = job['id']
                hours = consumed * self.crane_shift_hours() * sum(self.present_crew(job).values())
                productive_hours[job_id] = productive_hours.get(job_id, 0.0) + hours
            available -= consumed
            if job['progress'] < stages[phase]['effort'] - 0.00001:
                break
            job['stage'] += 1
            self._release_phase_specialists(job, phase)
            if phase == self.billing_stage(job):
                self._invoice(job, 'hull', self.billing_terms(job)['hull'])
            job['progress'], job['started'] = 0.0, False
            if job['stage'] == len(stages):
                job['status'], job['workers'] = 'ready', 0
                job['crew'] = dict.fromkeys(ROLES, 0)
                if 'crew_dispatch_state' in job:
                    job['crew_dispatch_state']['workers'] = {}
                if self.mega_float_out_pending(job):
                    self._log(localized_text('dry.build_complete').format(name=job['name']))
                else:
                    self._log(f'{job["name"]} is ready for acceptance testing.')
            else:
                step = self.process_steps(job)[job['stage']].rstrip('.')
                self._log(f'{job["name"]} · {step}.')
            if scheduled:
                break
        return elapsed

    def is_working(self, job):
        """Return whether a project works this shift, with nothing stopping, staffing, crane or material holding it."""
        if self.operation_stop_reason():
            return False
        halted = self.safety_ledger and self.safety_ledger[-1]['day'] == self.day and self.safety_ledger[-1]['incident']
        shop = self.shop_for(job)
        available_shop = (
            not shop or job['id'] in self.shop_usage[shop] or len(self.shop_usage[shop]) < self.shop_capacity(shop)
        )
        return bool(
            not halted
            and job['status'] == 'active'
            and available_shop
            and not self._attendance_block(job)
            and not self._crane_action(job)
            and not self.mega_engine_pending(job)
            and not self.stage_needs(job)
        )
