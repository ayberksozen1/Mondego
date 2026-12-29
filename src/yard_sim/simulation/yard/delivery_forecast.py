"""Delivery forecasts: projected delivery days, the critical path and the effect
of shared project priorities.
"""

import copy
from types import SimpleNamespace

from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.resources import localized_text
from yard_sim.simulation.hull_inspection import _schedule_hull_inspections

# A forecast that ends while the project still changed within this many days ran out of horizon.
FORECAST_STALL_DAYS = 3


class DeliveryForecastOperations:
    """`Game` mixin for delivery forecasts and shared priorities."""

    def _delivery_preview_horizon(self, job):
        if job and (job.get('mega_build') or job.get('mega_refit')):
            return min(240, 45 + max(0, job['due'] - self.day))
        return 45

    def projected_delivery(self, job_id, *, horizon=None):
        """Delivery estimate for the current portfolio, confirmed orders and booked work."""
        if horizon is None:
            horizon = self._delivery_preview_horizon(self._job(job_id))
        return self._delivery_path_simulation(job_id, horizon)['delivery_day']

    def _delivery_path_simulation(
        self,
        job_id,
        horizon,
        intervention=None,
        *,
        trace=False,
        portfolio=False,
        cash_days=None,
        assume_rework=True,
        portfolio_details=False,
        staff_candidate=False,
    ):
        """Simulate a copy of the yard, with an optional intervention, until the project is delivered."""
        result = self._blank_delivery_forecast()
        target = self._job(job_id)
        if target is None and not (job_id is None and portfolio and portfolio_details):
            return result
        wages_before = target['costs']['wages'] if target is not None else 0.0
        refit_scope = intervention and intervention[0] == 'refit_scope'
        self._add_delivery_forecast_sections(result, target, refit_scope, portfolio, portfolio_details)
        plan = copy.deepcopy(self)
        cash = prior_expenditure = None
        if cash_days is not None:
            starting_expenditure = plan._expense
            booked, reason = self._apply_combined_plan(plan, job_id, intervention)
            if not booked:
                return dict(result, blocker=reason)
            prior_expenditure = plan._expense
            cash = self._open_forecast_cash(plan, result, cash_days, starting_expenditure, portfolio_details)
        self._quiet_delivery_forecast(plan, portfolio_details)
        ok, reason = self._apply_forecast_intervention(plan, job_id, intervention, refit_scope)
        if not ok:
            result['blocker'] = reason
            return result
        forcing = self._delivery_forecast_forcing()
        last_day = self.playable_through(self.day + horizon)
        acceptance_not_before = self._forecast_acceptance_floor(plan, job_id, intervention)
        if acceptance_not_before is None:
            return result
        if trace:
            plan._delivery_schedule_trace = job_id, result['operations']
        if intervention and intervention[0] == 'production':
            phase, first_day = intervention[1]
            plan._delivery_phase_hold = job_id, phase, first_day, first_day + intervention[2]
        run = SimpleNamespace(
            plan=plan,
            result=result,
            job_id=job_id,
            intervention=intervention,
            trace=trace,
            portfolio=portfolio,
            portfolio_details=portfolio_details,
            assume_rework=assume_rework,
            staff_candidate=staff_candidate,
            refit_scope=refit_scope,
            wages_before=wages_before,
            cash=cash,
            prior_expenditure=prior_expenditure,
            opening_expenses=plan.stats['expenses'],
            forcing=forcing,
            last_day=last_day,
            last_change_day=self.day,
            acceptance_not_before=acceptance_not_before,
        )
        return self._run_delivery_forecast(run)

    @staticmethod
    def _blank_delivery_forecast():
        """An empty delivery forecast, returned as is when the project cannot be simulated."""
        return dict(
            ready_day=None,
            delivery_day=None,
            job_wages=None,
            blocker='',
            blocker_kind='',
            operations={},
            acceptance=None,
            phase_completion=None,
        )

    def _add_delivery_forecast_sections(self, result, target, refit_scope, portfolio, portfolio_details):
        """Add the refit scope, portfolio and timed-game sections the caller asked for."""
        if refit_scope:
            result['refit_scope'] = dict(
                profit=None,
                direct_cost=None,
                berth_days=None,
                land_days=None,
                site=target.get('refit_movement', {}).get('site', 'dock'),
            )
        if portfolio:
            result['portfolio'] = dict.fromkeys(job['id'] for job in self.jobs)
        if portfolio_details:
            result.update(next_shift=None, mode_end=None)

    @staticmethod
    def _apply_combined_plan(plan, job_id, intervention):
        """Book the expedited freight and the shift of a combined plan on the copied yard."""
        if intervention and intervention[0] == 'combined_plan':
            _, shipment_id, shift_override = intervention
            if shipment_id is not None:
                booked, reason = plan.expedite_freight(job_id, shipment_id)
                if not booked:
                    return False, reason
            if shift_override is not None:
                plan._schedule_combined_shift(shift_override)
        return True, ''

    @staticmethod
    def _open_forecast_cash(plan, result, cash_days, starting_expenditure, portfolio_details):
        """Start the cash window that the forecast tracks over the given number of days."""
        cash = result['cash'] = dict(
            through=plan.day + cash_days,
            last_day=plan.day,
            minimum=round(plan.cash, 2),
            expenditure=round(plan._expense - starting_expenditure, 2),
        )
        if portfolio_details:
            cash.update(opening=cash['minimum'], minimum_day=plan.day, closing=cash['minimum'])
        return cash

    @staticmethod
    def _quiet_delivery_forecast(plan, portfolio_details):
        """Turn off random disruptions, scope changes and leadership events on the copied yard."""
        plan.PROJECTING_DELIVERY = True
        # Yard impact forecasts the remaining campaign and its stopping rules.
        plan._forecast_timed_result = portfolio_details
        plan.TRANSIT_DELAYS_ENABLED = False
        plan.TRACK_YARD_DISRUPTIONS = False
        plan.CHANGE_ORDERS_ENABLED = False
        plan.WARRANTY_ENABLED = False
        plan._advance_leadership = lambda: None
        plan._work_error = lambda _job: False

    def _apply_forecast_intervention(self, plan, job_id, intervention, refit_scope):
        """Apply a priority, decision, scope, shipment or outsourcing change to the copied yard."""
        if intervention and intervention[0] == 'shared_priority':
            ok, reason = plan.apply_shared_project_priority(job_id)
            if not ok:
                return False, reason
        if intervention and intervention[0] == 'project_decision':
            ok, reason = plan._apply_project_decision(job_id, intervention[1])
            if not ok:
                return False, reason
        if refit_scope:
            plan._resolve_refit_scope(plan._job(job_id), intervention[1], charged=True)
        for shipment in plan.shipments:
            if (
                intervention
                and intervention[0] in ('shipment', 'freight_priority')
                and shipment['id'] == intervention[1]
            ):
                if intervention[0] == 'shipment':
                    shipment['arrival'] = max(self.day + 1, shipment['arrival'] + intervention[2])
                elif intervention[0] == 'freight_priority':
                    _, _, new_arrival, fee = intervention
                    plan._money(-fee)
                    shipment.update(arrival=new_arrival, cost=round(shipment['cost'] + fee, 2))
            shipment['defective_units'] = 0
        if intervention and intervention[0] == 'outsource':
            plan._job(job_id)['paint_order']['return_day'] += intervention[2]
        return True, ''

    @staticmethod
    def _delivery_forecast_forcing():
        """Random draws forced so that no incident, fire, strike, theft or breakdown occurs."""
        forcing = dict.fromkeys(('incident_draw', 'fire_draw', 'strike_draw', 'theft_draw', 'breakdown_draw'), 0.999999)
        forcing['market_closed'] = True
        return forcing

    def _forecast_acceptance_floor(self, plan, job_id, intervention):
        """Earliest day the project may book acceptance; None when a delayed survey finds no slot."""
        acceptance_not_before = self.day
        if intervention and intervention[0] == 'acceptance':
            day, delay = intervention[1:]
            engineering = plan._job(job_id)['engineering']
            if engineering['survey_due']:
                earliest = engineering['survey_due'] + delay
                slot = plan.acceptance_day(plan._job(job_id), earliest)
                if slot is None:
                    return None
                engineering['survey_due'] = slot
            else:
                acceptance_not_before = day + delay
        return acceptance_not_before

    def _run_delivery_forecast(self, run):
        """Advance the copied yard shift by shift until the project is delivered or the forecast ends."""
        plan, job_id = run.plan, run.job_id
        self._record_forecast_readiness(run, plan._job(job_id))
        while plan._check_open():
            job = plan._job(job_id)
            cash_pending = run.cash is not None and plan.day < run.cash['through']
            if (not plan.jobs or (job is None and not run.portfolio)) and not cash_pending:
                break
            if plan.day < run.last_day:
                self._plan_forecast_day(plan, job, job_id, run.refit_scope)
                self._record_forecast_cash(run)
            finished = self._settle_ready_forecast_jobs(run)
            if finished is not None:
                return finished
            if (
                plan.session_finished
                or plan.day >= run.last_day
                or (not cash_pending and (not plan.jobs or run.result['delivery_day'] is not None))
            ):
                break
            if not self._advance_forecast_shift(run, job, cash_pending):
                break
        return self._close_delivery_forecast(run)

    @staticmethod
    def _record_forecast_readiness(run, job):
        """Note the first day the project is ready for delivery at its berth."""
        if (
            job
            and run.result['ready_day'] is None
            and job['status'] == 'ready'
            and job['location'] != 'drydock'
            and ('refit_movement' not in job or job['location'] == 'dock')
        ):
            run.result['ready_day'] = run.plan.day

    @staticmethod
    def _record_forecast_cash(run):
        """Update the cash window's closing balance, spending and lowest point."""
        plan, cash = run.plan, run.cash
        if not run.portfolio_details or cash is None or plan.day > cash['through']:
            return
        closing = round(plan.cash, 2)
        cash.update(
            last_day=plan.day, closing=closing, expenditure=round(plan.stats['expenses'] - run.opening_expenses, 2)
        )
        if closing < cash['minimum']:
            cash.update(minimum=closing, minimum_day=plan.day)

    @staticmethod
    def _plan_forecast_day(plan, job, job_id, refit_scope):
        """Book surveys, drawing reviews, hull inspections and refit materials for the coming shift."""
        plan._plan_refit_surveys()
        for row in plan._ordered_jobs():
            if plan.drawing_blocker(row) and not row['production_drawing']['review_day']:
                plan.request_drawing_review(row['id'])
        _schedule_hull_inspections(plan)
        if refit_scope and job and plan.stage_supply(job)[0] and plan.buy_stage_materials(job_id)[0]:
            for shipment in plan.shipments:
                if shipment.get('job_id') == job_id:
                    shipment['defective_units'] = 0

    def _settle_ready_forecast_jobs(self, run):
        """Deliver, test or rework the ready projects; returns the result when the forecast is complete."""
        plan, job_id = run.plan, run.job_id
        for row in list(plan.jobs):
            if row['status'] != 'ready':
                continue
            ident = row['id']
            if plan.spec_can_deliver(row):
                if self._deliver_forecast_job(run, row):
                    return run.result
                if plan.session_finished:
                    break
                continue
            if plan.day >= run.last_day or (ident == job_id and plan.day < run.acceptance_not_before):
                continue
            blocked = self._test_forecast_job(run, row)
            if blocked is not None:
                return blocked
            self._record_forecast_cash(run)
        return None

    def _deliver_forecast_job(self, run, row):
        """Deliver a ready project and record its day; True when the forecast needs nothing more."""
        plan, result, ident = run.plan, run.result, row['id']
        delivered, _ = plan.deliver_job(ident)
        self._record_forecast_cash(run)
        if delivered and ident == run.job_id:
            result['job_wages'] = round(row['costs']['wages'] - run.wages_before, 2)
        if delivered and run.portfolio:
            result['portfolio'][ident] = plan.day
        elif delivered and ident == run.job_id:
            result['delivery_day'] = plan.day
            if run.refit_scope:
                movement = row.get('refit_movement', {})
                land = movement.get('relaunched_day', 0) - movement.get('hauled_day', 0)
                account = plan.project_accounts(row)
                result['refit_scope'].update(
                    profit=account['profit'],
                    direct_cost=round(account['revenue'] - account['profit'], 2),
                    berth_days=plan.day - self.day,
                    land_days=land,
                )
            if run.cash is None:
                return True
        return False

    @staticmethod
    def _test_forecast_job(run, row):
        """Book a ready project's acceptance test or rework; returns a blocked result when rework is not assumed."""
        plan, result, ident = run.plan, run.result, row['id']
        view = plan.engineering_view(row)
        if view['ready_to_test']:
            booked, _ = plan.paid_survey(ident)
            if run.trace and booked and ident == run.job_id and result['acceptance'] is None:
                result['acceptance'] = (plan.day, row['engineering']['survey_due'])
        elif view['can_rework']:
            if run.assume_rework:
                plan.rework_job(ident)
            elif ident == run.job_id and not run.portfolio:
                return dict(result, blocker=localized_text('project.rework'), blocker_kind='technical')
        return None

    def _advance_forecast_shift(self, run, job, cash_pending):
        """Run one shift on the copied yard and record what it changed; False when the day cannot advance."""
        plan, job_id, result, intervention = run.plan, run.job_id, run.result, run.intervention
        operation_day = plan.day + 1
        if run.staff_candidate and plan._job(job_id) is not None and not getattr(plan, 'next_shift_crew', None):
            # Model a one-shift instruction using only staff that the existing
            # projects and their approved roster can leave free.
            plan.next_shift_crew = dict(day=operation_day, projects=[job_id])
        if run.trace and job is not None:
            previous_location, engine_installed = job['location'], job['engine_installed']
            phase_before = job['stage']
        if (
            job is not None
            and intervention
            and intervention[0] == 'operation'
            and (
                job['status'] == 'active'
                or plan.mega_float_out_pending(job)
                or ('refit_movement' in job and job['location'] != 'dock')
            )
        ):
            day, delay = intervention[1:]
            if day <= operation_day < day + delay:
                plan.deferred_jobs[str(job_id)] = operation_day
        before = job and (job['status'], job['location'], job['stage'], job['progress'])
        moved, _ = plan.advance_day(forcing=run.forcing)
        if not moved:
            return False
        after = plan._job(job_id)
        if after is None or before != (after['status'], after['location'], after['stage'], after['progress']):
            run.last_change_day = plan.day
        self._record_forecast_readiness(run, job)
        if run.portfolio_details and result['next_shift'] is None:
            result['next_shift'] = plan._portfolio_shift_snapshot(job_id)
        if run.portfolio_details:
            self._record_forecast_cash(run)
        elif cash_pending:
            entry = plan.history[-1]
            run.cash['last_day'] = plan.day
            run.cash['minimum'] = min(run.cash['minimum'], entry['cash'])
            run.cash['expenditure'] += max(0.0, entry['expense'] - run.prior_expenditure)
            run.prior_expenditure = 0.0
        if run.trace and job is not None:
            self._trace_forecast_operations(run, job, previous_location, engine_installed, phase_before)
        return True

    @staticmethod
    def _trace_forecast_operations(run, job, previous_location, engine_installed, phase_before):
        """Record the first phase completion, launch, haul-out, relaunch or engine fitting of the shift."""
        plan, result = run.plan, run.result
        if phase_before < job['stage'] and result['phase_completion'] is None:
            result['phase_completion'] = plan.day
        if previous_location != job['location']:
            if 'refit_movement' in job:
                route, phase = ('refit_haul', 2) if previous_location == 'dock' else ('refit_relaunch', 4)
            else:
                route, phase = (
                    ('float_out', 4) if previous_location == 'drydock' else ('launch', plan.land_launch_stage(job))
                )
            result['operations'].setdefault((route, phase), plan.day)
        if not engine_installed and job['engine_installed'] and 'propulsion' not in BOAT_TYPES[job['type']]:
            kind = 'drydock_engine' if job['location'] == 'drydock' else 'engine'
            result['operations'].setdefault((kind, 1), plan.day)

    @staticmethod
    def _close_delivery_forecast(run):
        """Add the timed-game end or the project's remaining blocker to the finished forecast."""
        plan, job_id, result = run.plan, run.job_id, run.result
        job = plan._job(job_id)
        if run.portfolio_details and plan.session_finished:
            session = plan.timed_session
            result['mode_end'] = dict(day=session['finished_day'], reason=session['reason'])
        if job is not None and result.get('mode_end'):
            result.update(blocker=f'Timed game ends on day {plan.day}', blocker_kind='timed_end')
        elif job is not None:
            status = (
                plan._portfolio_project_blocker(job, job_id) if run.portfolio_details else plan.project_blocker(job)
            )
            if status['waiting'] and DeliveryForecastOperations._forecast_ran_out(run):
                result['blocker'] = localized_text('menus.shift_preview.reason_copy.horizon.1').rstrip('.')
                result['blocker_kind'] = 'horizon'
            elif status['waiting']:
                result['blocker'] = status['text']
                result['blocker_kind'] = status['kind']
        if run.portfolio and job_id is not None:
            result['delivery_day'] = result['portfolio'][job_id]
        return result

    @staticmethod
    def _forecast_ran_out(run):
        """Whether the forecast reached its horizon while the project was still moving.

        The copy's blocker on its last day is then only the step the project had reached, not
        what holds it, so the forecast reports the horizon. A project that stood still for the
        last days keeps its blocker, which is what stalls it.
        """
        plan = run.plan
        if run.result['delivery_day'] is not None or plan.day < run.last_day or not plan._check_open():
            return False
        return plan.day - run.last_change_day < FORECAST_STALL_DAYS

    def _portfolio_project_blocker(self, job, candidate_id, crane_queue=None):
        status = self.project_blocker(job, crane_queue=crane_queue)
        # The allocator waits to place a free architect on a stage that has no stock.
        if (
            job['id'] == candidate_id
            and status['kind'] == 'engineer'
            and self.free_engineers() > 0
            and job['status'] == 'active'
            and self._crane_action(job) != 'launch'
            and (needs := self.stage_needs(job))
        ):
            return self._project_material_blocker(job, needs)
        return status

    def _portfolio_shift_snapshot(self, candidate_id):
        """Capture shared occupancy and work after the first simulated shift."""
        assignments = self._shared_schedule_resources()
        recap = self.shift_recap or {}
        workshops = recap.get('workshops', ()) if recap.get('day') == self.day else ()
        resources = dict(
            workers_free=self.free_workers(),
            engineers_free=self.free_engineers(),
            berths_free=self.bays - len(self._occupied_positions('dock')),
            slipways_free=self.slipways - len(self._occupied_positions('slipway')),
            crane_hours=sum(end - start for row in assignments for _, start, end in row['crane']),
            workshop_hours=round(
                sum(row['end_hour'] - row['start_hour'] for row in workshops if row['start_hour'] is not None), 2
            ),
        )
        blockers = {}
        queue = self.crane_queue()
        for job in self.jobs:
            status = self._portfolio_project_blocker(job, candidate_id, crane_queue=queue)
            if status['waiting']:
                blockers[job['id']] = {key: status[key] for key in ('kind', 'text')}
        return dict(day=self.day, resources=resources, assignments=assignments, blockers=blockers)

    def shared_priority_preview(self, job_id):
        """Every project's forecast delivery day before and after giving one project priority on shared crews, or None."""
        selected = self._job(job_id)
        if selected is None:
            return None
        horizon, baseline = self.delivery_board_forecast()
        active = self.scheduling_policy == 'manual' and self.priority_id == job_id
        candidate = (
            baseline
            if active
            else self._delivery_path_simulation(job_id, horizon, ('shared_priority',), portfolio=True)['portfolio']
        )
        ordered = sorted(
            self.jobs,
            key=lambda job: (job['id'] != job_id, baseline[job['id']] == candidate[job['id']], job['due'], job['id']),
        )
        rows = [
            dict(id=job['id'], name=job['name'], due=job['due'], before=baseline[job['id']], after=candidate[job['id']])
            for job in ordered
        ]
        return dict(horizon=horizon, active=active, rows=rows)

    def delivery_board_forecast(self):
        """Estimate all pending deliveries in one simulation of the current plan."""
        if not self.jobs:
            return 0, {}
        horizon = max(self._delivery_preview_horizon(job) for job in self.jobs)
        result = self._delivery_path_simulation(self.jobs[0]['id'], horizon, portfolio=True)
        return horizon, result['portfolio']

    def apply_shared_project_priority(self, job_id):
        """Give one project priority under manual scheduling."""
        if not self._check_open() or type(job_id) is not int or self._job(job_id) is None:
            return False, localized_text('schedule.priority_unavailable')
        self.set_scheduling('manual')
        self.set_priority(job_id)
        return True, localized_text('schedule.priority_saved').format(name=self._job(job_id)['name'])

    def critical_path(self, job_id):
        """Measure selected schedule changes against one consistent deterministic forecast."""
        job = self._job(job_id)
        if job is None:
            return None
        horizon, slack_limit = self._delivery_preview_horizon(job), 3
        baseline = self._delivery_path_simulation(job_id, horizon, trace=True)
        due, delivery = job['due'], baseline['delivery_day']
        result = dict(
            project_id=job_id,
            due=due,
            delivery_day=delivery,
            blocker=baseline['blocker'],
            horizon=horizon,
            rows=[],
            omitted_shipments=0,
        )
        if delivery is None:
            return result
        candidates = []
        if job['status'] == 'active':
            first_stage = job['stage'] + int(job['started'])
            resources = set().union(*(self.stage_materials(job, stage) for stage in range(first_stage, 4)))
            orders = sorted(
                (
                    shipment
                    for shipment in self.shipments
                    if shipment['arrival'] <= delivery
                    and shipment['key'] in resources
                    and shipment.get('job_id') in (None, job_id)
                ),
                key=lambda row: (row.get('job_id') != job_id, row['arrival'], row['id']),
            )
            result['omitted_shipments'] = max(0, len(orders) - 5)
            for shipment in orders[:5]:
                caption = RESOURCE_INFO[shipment['key']]['label']
                candidates.append(('shipment', shipment['id'], shipment['arrival'], caption))
            pending_paint = getattr(self, 'paint_outsource_pending', None)
            if pending_paint and pending_paint(job):
                return_day = job['paint_order']['return_day']
                candidates.append(('outsource', None, return_day, localized_text('path.external_paint')))
        operations = {
            'launch': localized_text('path.launch'),
            'engine': localized_text('path.engine'),
            'float_out': localized_text('planning.float_out'),
            'drydock_engine': localized_text('dry.engine_title'),
            'refit_haul': localized_text('refit.calendar_haul'),
            'refit_relaunch': localized_text('refit.calendar_relaunch'),
        }
        for (kind, phase), date in baseline['operations'].items():
            if kind == 'production':
                label = localized_text('path.inhouse').format(task=self.process_steps(job)[phase])
                candidates.append(('production', (phase, date), date, label))
            else:
                candidates.append(('operation', date, date, operations[kind]))
        booked = job['engineering']['survey_due']
        if booked or baseline['acceptance']:
            if booked:
                day, expected = booked, booked
            else:
                day, expected = baseline['acceptance']
            label = localized_text('path.trial') if self.trial_required(job) else localized_text('path.inspection')
            candidates.append(('acceptance', day, expected, label))

        for kind, key, date, label in candidates:
            changes = []
            for offset in range(1, slack_limit + 1):
                other = self._delivery_path_simulation(job_id, horizon, (kind, key, offset))['delivery_day']
                changes.append(other)
                if other is None or other > delivery:
                    break
            late_by = changes[0] - delivery if changes[0] is not None else None
            slack = sum(other is not None and other <= delivery for other in changes)
            early_by = None
            if kind == 'shipment' and date > self.day + 1:
                earlier = self._delivery_path_simulation(job_id, horizon, (kind, key, -1))['delivery_day']
                if earlier is not None:
                    early_by = max(0, delivery - earlier)
            result['rows'].append(
                dict(
                    kind=kind,
                    label=label,
                    day=date,
                    slack=slack,
                    slack_capped=slack == slack_limit,
                    late_by=late_by,
                    early_by=early_by,
                    shipment_id=key if kind == 'shipment' else None,
                )
            )
        result['rows'].sort(key=lambda row: (row['slack'] > 0, row['late_by'] is None, row['day']))
        return result
