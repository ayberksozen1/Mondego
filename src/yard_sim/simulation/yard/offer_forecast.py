"""Offer forecasts: projected delivery, readiness and supplier scenarios for an offer
before it is signed, and comparisons of offer portfolios.
"""

import copy
import math
from types import SimpleNamespace

from yard_sim.catalogs.contracts import (
    CASH_PROJECTION_DAYS,
    MARKET_TENDERS,
    SUPPLIER_SCENARIO_CASH_DAYS,
    SUPPLIER_SCENARIO_DELAY,
)
from yard_sim.catalogs.engineering import MARINE_BATTERY_PACKS
from yard_sim.catalogs.facilities import MEGA_YARD
from yard_sim.catalogs.hull_tests import HULL_INSPECTION_DAYS
from yard_sim.catalogs.materials import ENGINE_MODELS
from yard_sim.catalogs.safety import WORKSHOP_SERVICE_HOURS
from yard_sim.catalogs.scheduling import CRANE_SHIFT_START
from yard_sim.catalogs.trades import ROLES
from yard_sim.catalogs.workshops import PROJECT_SPECIALIST_ROLES
from yard_sim.resources import localized_text


class OfferForecastOperations:
    """`Game` mixin that forecasts offers before they are signed."""

    def _proposal_crane_slot(self, first_day, hours, *, launch=False, job=None):
        day_maintenance = None
        for day in range(first_day, first_day + 14):
            shift_hours = self.crane_shift_hours(day)
            held = self.crane_maintenance_hold(day)
            if held:
                day_maintenance = day_maintenance or day
            if self.CRANE_REPAIRS_ENABLED:
                available = max(self.crane_lane_hours(day, crane) for crane in range(1, self.crane_count + 1))
                held = shift_hours - available
            if shift_hours - held < hours:
                continue
            weather = self._forecast_weather_on(day)[0]
            if self.crane_weather_hold(weather, launch=launch):
                continue
            if launch and job is not None and self.launch_tide_slot(job, day, CRANE_SHIFT_START + held, hours) is None:
                continue
            return day, held, day_maintenance
        return None

    def offer_projection(self, offer_id, *, pack=None, mode='standard', payment='standard'):
        "Estimate one offer using available crew and current yard conditions."
        offer = self.offer_terms(offer_id, mode, payment=payment)
        return None if offer is None else self._project_offer(offer, pack=pack)

    def offer_portfolio_comparison(self, offer_id, *, pack=None, mode='standard', payment='standard'):
        """Compare the same yard with and without a proposed signed contract."""
        result = dict(
            day=self.day,
            through_day=None,
            cash_through=None,
            blocker='',
            candidate=None,
            rows=[],
            baseline=None,
            accepted=None,
            staffing=None,
        )
        if reason := self.contract_signing_blocker():
            return dict(result, blocker=reason)
        proposed = copy.deepcopy(self)
        ok, reason = proposed.accept_offer(offer_id, pack=pack, mode=mode, payment=payment)
        if not ok:
            return dict(result, blocker=reason)

        candidate = proposed._job(offer_id)
        # A new build signed into design is not on a berth yet: the yard is simulated with it in the design
        # office, and its own delivery comes from the forecast made at signing.
        design = None if candidate else proposed.design_entry(offer_id)
        if design is not None:
            candidate = design['job']
        horizon_jobs = proposed.jobs if design is None else [*proposed.jobs, candidate]
        horizon = min(90, max(self._delivery_preview_horizon(job) for job in horizon_jobs))
        through_day, _ = self._finance_forecast_period(horizon)
        cash_through, _ = self._finance_forecast_period(CASH_PROJECTION_DAYS)
        staffing = 'standing_automation' if self.crew_automation_active() else 'available_only'
        options = dict(portfolio=True, cash_days=cash_through - self.day, portfolio_details=True)
        baseline = self._delivery_path_simulation(None, through_day - self.day, **options)
        accepted = proposed._delivery_path_simulation(
            offer_id if design is None else None,
            through_day - self.day,
            staff_candidate=design is None and staffing == 'available_only',
            **options,
        )
        if design is not None:
            signed = candidate.get('signed_projection')
            blocker = ''
            if signed is None:
                # No forecast was kept at signing (SIGNED_PROJECTIONS off): forecast the offer as it stands.
                offer = next((row for row in self.offers if row['id'] == offer_id), None)
                projection = self._project_offer(offer, pack=pack) if offer is not None else {}
                signed = projection.get('signed_numbers') or {}
                blocker = next(iter(projection.get('blockers') or ()), '')
            accepted = dict(accepted, delivery_day=signed.get('delivery_day'), blocker=blocker, blocker_kind='')
            pack = design['pack']
        else:
            pack = candidate['engineering'].get('pack')

        rows = []
        for job in sorted(self.jobs, key=lambda row: (row['due'], row['id'])):
            ident = job['id']
            before, after = baseline['portfolio'][ident], accepted['portfolio'][ident]
            delta = after - before if before is not None and after is not None else None
            rows.append(dict(id=ident, name=job['name'], due=job['due'], before=before, after=after, delta=delta))
        intake = dict(
            id=offer_id,
            name=candidate['name'],
            due=candidate['due'],
            price=candidate['price'],
            advance=proposed.billing_terms(candidate)['advance'],
            pack=pack if candidate['type'] == 'electric' else None,
            delivery=accepted['delivery_day'],
            blocker=accepted['blocker'],
            blocker_kind=accepted['blocker_kind'],
        )
        branch_fields = ('cash', 'next_shift', 'mode_end')
        return dict(
            result,
            through_day=through_day,
            cash_through=cash_through,
            candidate=intake,
            rows=rows,
            baseline={key: baseline[key] for key in branch_fields},
            staffing=staffing,
            accepted={key: accepted[key] for key in branch_fields},
        )

    def _offer_crane_demand(self, offer):
        """Count contract work on the shared crane, apart from dry dock equipment."""
        if offer.get('refit'):
            transfer = offer.get('refit_site') == 'slipway'
            return dict(launch=0, engine=0, refit=2 * self.crane_operation_hours(offer, 'launch') if transfer else 0)
        if self.mega_required(offer['type']):
            return dict(launch=0, engine=0, refit=0)
        return dict(
            launch=self.crane_operation_hours(offer, 'launch'),
            engine=self.crane_operation_hours(offer, 'engine'),
            refit=0,
        )

    def offer_readiness(self, offer_id, *, pack=None, mode='standard', payment='standard'):
        """Inspect readiness with the unreserved resources available to a new project."""
        offer = self.offer_terms(offer_id, mode, payment=payment)
        if offer is None:
            return None
        kind, refit = offer['type'], offer.get('refit', False)
        projection = self._project_offer(offer, pack=pack, inventory_details=True)
        start_site = self._new_project_location(kind, refit=refit)
        start_bay = self._offer_start_bay(kind, refit=refit) if self.hull_fits(kind, refit=refit) else None
        locations = [(start_site, start_bay)]
        warnings = list(projection['blockers'])
        rush_blocked = mode == 'rush' and not self._rush_feasible(projection)
        if rush_blocked:
            warnings.append(localized_text('game.accept_offer.6'))
        signing_blocker = self.contract_signing_blocker()
        if signing_blocker and signing_blocker not in warnings:
            warnings.insert(0, signing_blocker)
        if refit:
            if (site := offer.get('refit_site', 'dock')) != 'dock':
                bay = self._free_position(site)
                locations.append((site, bay))
                if bay is None:
                    warnings.append(localized_text('refit.transfer_space'))
        else:
            berth = self._free_position('dock')
            if self.mega_required(kind):
                berth = MEGA_YARD['fitout_berth'] if self._mega_fitout_available() else None
            locations.append(('dock', berth))
        specialty_phases = self._project_specialist_phases(offer) if self.PROJECT_SPECIALTIES_ENABLED else {}
        staff = {
            role: (required, self.free_project_specialists(role))
            for role in PROJECT_SPECIALIST_ROLES
            if (required := max((needs.get(role, 0) for needs in specialty_phases.values()), default=0))
        }
        trial_gap = self.trial_crew_blocker(offer)
        target = MARKET_TENDERS.get(offer.get('tender_program'), {}).get('reputation', 0)
        if target > self.reputation:
            warnings.insert(0, localized_text('market.tender.reputation').format(score=target))
        if signing_blocker or rush_blocked or projection['delivery_day'] is None or target > self.reputation:
            risk = 'blocked'
        elif projection['slack'] < 0:
            risk = 'late'
        elif (
            warnings
            or trial_gap
            or projection['shortages']
            or projection['risk'] != 'low'
            or projection['profit'] < 0
            or any(free < need for need, free in staff.values())
            or any(row['incoming'] for row in projection['inventory_plan'].values())
        ):
            risk = 'warning'
        else:
            risk = 'ready'
        return dict(
            projection,
            offer=offer,
            locations=locations,
            staff=staff,
            engineers=self.free_engineers(),
            trial_gap=trial_gap,
            warnings=warnings,
            readiness_risk=risk,
        )

    def offer_supplier_scenarios(self, offer_id, *, pack=None, mode='standard', payment='standard'):
        """Estimate the same offer with one needed supplier lot arriving three days late."""
        offer = self.offer_terms(offer_id, mode, payment=payment)
        if offer is None:
            return None
        base = self._project_offer(offer, pack=pack, inventory_details=True, supply_details=True)
        delayed, lot = None, None
        if base['delivery_day'] is not None and base['supplier_lots']:
            starts = base['phase_starts']

            def delay_priority(lot):
                token, key, phase, _, ready = lot
                motor_on_order = token[0] == 'shipment' and key in ENGINE_MODELS
                return not motor_on_order, starts[phase] - ready, key not in ENGINE_MODELS, phase

            token, key, _, arrival, _ = min(base['supplier_lots'], key=delay_priority)
            lot = dict(key=key, source=token[0], arrival=arrival, delayed_arrival=arrival + SUPPLIER_SCENARIO_DELAY)
            delayed = self._project_offer(
                offer, pack=pack, inventory_details=True, supply_details=True, delayed_lot=token
            )
        latest_delivery = max(
            (plan['delivery_day'] for plan in (base, delayed) if plan and plan['delivery_day'] is not None),
            default=self.day,
        )
        cash_days = min(latest_delivery + 1 - self.day, SUPPLIER_SCENARIO_CASH_DAYS)
        horizon, _ = self._finance_forecast_period(cash_days)
        for plan in (base, delayed):
            if plan and plan['delivery_day'] is not None:
                plan.update(self._offer_cash_minimum(offer, plan, horizon))
        return dict(offer=offer, base=base, delayed=delayed, lot=lot, cash_through=horizon)

    def _offer_cash_minimum(self, offer, plan, horizon):
        movements, _ = self._cash_forecast_receipts()
        terms = self.billing_terms(offer)
        numbers = plan['signed_numbers']
        opening = self.cash + terms['advance'] - plan['buying_cost']
        for day, amount in plan['fees']:
            if day <= self.day:
                opening -= amount
            else:
                movements[day] = movements.get(day, 0.0) - amount
        milestone = plan['milestone_day'] + 2
        final_due = numbers['delivery_day'] + 1
        movements[milestone] = movements.get(milestone, 0.0) + terms['hull']
        movements[final_due] = (
            movements.get(final_due, 0.0) + terms['final'] - numbers['penalty'] + numbers['rush_bonus']
        )
        rows = self._cash_projection_rows(horizon, movements, opening)
        low_balance, low_day = min([(round(opening, 2), self.day), *((row['balance'], row['day']) for row in rows)])
        return dict(low_balance=low_balance, low_day=low_day)

    @staticmethod
    def _signed_projection_profit(numbers):
        expenses = sum(numbers[key] for key in ('materials', 'wages', 'survey', 'penalty'))
        return round(numbers['price'] + numbers['rush_bonus'] - expenses, 2)

    @staticmethod
    def _signed_projection_consistent(numbers, accepted_day):
        if numbers is None:
            return True
        keys = {'price', 'due', 'delivery_day', 'materials', 'wages', 'survey', 'penalty', 'rush_bonus'}
        if not isinstance(numbers, dict) or set(numbers) != keys:
            return False
        due, delivery = numbers['due'], numbers['delivery_day']
        if (
            type(due) is not int
            or type(delivery) is not int
            or not 1 <= due <= 10**9
            or not accepted_day < delivery <= 10**9
        ):
            return False
        costs = (numbers[key] for key in keys - {'due', 'delivery_day'})
        return (
            all(type(amount) in (int, float) and 0.0 <= amount <= 10**12 for amount in costs) and numbers['price'] >= 1
        )

    def _pick_offer_crew(self, offer, phase, pool, count):
        """Choose count workers from pool, the phase's preferred trade first."""
        crew = dict(pool)
        chosen = dict.fromkeys(ROLES, 0)
        preferred = self.preferred_role(offer, phase)
        for _ in range(min(count, sum(crew.values()))):
            role = max(
                (role for role in ROLES if crew[role]),
                key=lambda role: (role == preferred and not chosen[role], crew[role]),
            )
            crew[role] -= 1
            chosen[role] += 1
        return chosen

    @staticmethod
    def _round_robin_places(workers, caps):
        """Automatic crews place one worker per project on each pass, up to its crew target."""
        places = [0] * len(caps)
        while workers > 0:
            placed = False
            for index, cap in enumerate(caps):
                if workers and (cap is None or places[index] < cap):
                    places[index] += 1
                    workers -= 1
                    placed = True
            if not placed:
                break
        return places

    def _automatic_crew_outlook(self, project, start_day):
        """Crew that automatic crews would give a new project on each day of its build.

        Each morning the dispatcher shares the free workers, and the ones it placed itself,
        between the projects that need crew. A project's people move on when its build
        ends. Returns two functions: the new project's crew on (day, phase), and whether a
        workshop has a free station on (day, shop) while the other builds use it.
        """
        pool = self.free_specialists()
        sharing = []
        for job in self.jobs:
            state = self._crew_dispatch_state(job)
            for role, count in state['workers'].items():
                pool[role] += count
            if job['status'] == 'active' and not state['manual_crew']:
                sharing.append(job)
        workers = sum(pool.values())
        new_cap = self.hull_crew_limit(project['type'])
        starts = [self.day + 1] * len(sharing)
        first_design = len(sharing)
        # A signed new build still in design joins the sharing on the day after its design ends.
        for entry in self.designs_in_progress():
            if entry['job']['id'] != project.get('id'):
                kind = entry['job']['type']
                sharing.append(
                    dict(
                        entry['job'],
                        stage=0,
                        progress=0.0,
                        status='active',
                        started=False,
                        workers=0,
                        crew=dict.fromkeys(ROLES, 0),
                        location=self._new_project_location(kind),
                        engine_installed=False,
                        engineer=False,
                        kit={},
                    )
                )
                starts.append(max(self.day, entry['design_until']) + 1)
        # A finished design takes a slipway position only when one is free, the earliest due date first, as
        # _open_designed_projects moves it; a hull frees its position when its hull stage ends.
        on_slipway = [job['location'] == 'slipway' and job['stage'] == 0 for job in sharing]
        free_positions = self.slipways - len(self._occupied_positions('slipway'))
        waiting = [index for index in range(first_design, len(sharing)) if on_slipway[index]]
        ready = {index: starts[index] for index in waiting}
        for index in waiting:
            starts[index] = None
        caps = [self.hull_crew_limit(job['type']) for job in sharing]
        # Project the other builds with the new project sharing from its first working day.
        work = []
        for job in sharing:
            stages = self.project_stages(job)
            work.append(
                [
                    job['stage'],
                    [
                        stages[n]['effort'] - (job['progress'] if n == job['stage'] else 0.0)
                        for n in range(job['stage'], len(stages))
                    ],
                ]
            )
        rates, last_day, stations = {}, [None] * len(sharing), {}
        day = self.day
        while any(remaining for _, remaining in work) and day < self.day + 365:
            day += 1
            for index in waiting:
                if starts[index] is None and day >= ready[index] and free_positions > 0:
                    starts[index] = day
                    free_positions -= 1
            running = [
                index
                for index, (_, remaining) in enumerate(work)
                if remaining and starts[index] is not None and day >= starts[index]
            ]
            places = self._round_robin_places(
                workers, [caps[index] for index in running] + ([new_cap] if day >= start_day else [])
            )
            for index, count in zip(running, places):
                stage, remaining = work[index]
                if shop := self.shop_for(dict(sharing[index], stage=stage)):
                    stations[day, shop] = stations.get((day, shop), 0) + 1
                key = index, stage, count
                if key not in rates:
                    job = sharing[index]
                    crew = self._pick_offer_crew(job, stage, pool, count)
                    rates[key] = self.production_rate(dict(job, stage=stage, crew=crew, workers=sum(crew.values())))
                if rates[key] <= 0:
                    continue
                remaining[0] -= rates[key]
                if remaining[0] <= 1e-6:
                    remaining.pop(0)
                    work[index][0] += 1
                    if on_slipway[index] and work[index][0] == 1:
                        on_slipway[index] = False
                        free_positions += 1
                    if not remaining:
                        last_day[index] = day

        def crew_on(day, phase):
            running = [
                cap
                for cap, start, end in zip(caps, starts, last_day)
                if start is not None and start <= day and (end is None or end >= day)
            ]
            count = self._round_robin_places(workers, running + [new_cap])[-1]
            return self._pick_offer_crew(project, phase, pool, count)

        def station_free(day, shop):
            return stations.get((day, shop), 0) < self.shop_capacity(shop)

        return crew_on, station_free

    def _shared_phase_days(self, project, effort, turn, fraction, crew_on):
        """Working days for a phase whose crew changes as other builds end."""
        need, elapsed, day, available = effort, fraction, turn, 1.0 - fraction
        rates = {}
        while day <= turn + 1000:
            crew = crew_on(day, project['stage'])
            key = tuple(crew.values())
            if key not in rates:
                rates[key] = self.production_rate(dict(project, crew=crew, workers=sum(crew.values())))
            rate = rates[key]
            if rate > 0 and rate * available >= need:
                return elapsed + need / rate
            if rate > 0:
                need -= rate * available
            elapsed += available
            day += 1
            available = 1.0
        return None

    def _project_offer(self, offer, *, pack=None, inventory_details=False, supply_details=False, delayed_lot=None):
        """Forecast the blockers, schedule, delivery day and profit of an offer before it is signed."""
        forecast = self._offer_forecast_draft(offer, pack)
        self._plan_offer_materials(forecast, inventory_details, supply_details, delayed_lot)
        if self.crew_automation_active():
            # Automatic crews share people between projects, so today's idle crew is not the plan.
            project, first_phase = forecast.project, forecast.first_phase
            forecast.crew_on, forecast.station_free = self._automatic_crew_outlook(project, forecast.ready[first_phase])
            project['crew'] = forecast.crew_on(forecast.ready[first_phase], first_phase)
            project['workers'] = sum(project['crew'].values())
        blockers = self._offer_start_blockers(forecast)
        result = self._offer_result_template(forecast, blockers)
        if inventory_details:
            result['inventory_plan'] = forecast.inventory_plan
        if blockers:
            return result
        if not self._schedule_offer_build(forecast, result, blockers):
            return result
        delivered = self._offer_delivery_day(forecast, result, blockers)
        if delivered is None:
            return result
        return self._price_offer_delivery(forecast, result, blockers, delivered, supply_details)

    def _offer_forecast_draft(self, offer, pack):
        """Draft the project an offer would become, with its crew, site, engineering and crane needs."""
        refit = offer.get('refit', False)
        first_phase = 2 if refit else 0
        advanced = self.ADVANCED_ENGINEERING and self._large_new_build(offer)
        crew = self.free_specialists()
        if crew_target := self.hull_crew_limit(offer['type']):
            crew = self._pick_offer_crew(offer, first_phase, crew, crew_target)
        project = dict(
            offer,
            id=self.next_id,
            stage=first_phase,
            status='active',
            crew=crew,
            workers=sum(crew.values()),
            engineer=True,
            location=self._new_project_location(offer['type'], refit=refit),
            progress=0.0,
        )
        specialty_phases = self._project_specialist_phases(project) if self.PROJECT_SPECIALTIES_ENABLED else {}
        mega = project['location'] == 'drydock'
        mega_refit = refit and self.mega_required(offer['type'])
        if reuse := self.series_reuse(offer):
            project['serial_reuse'] = reuse
        survey_days = int(refit and self.PRODUCTION_VARIANCE_ENABLED)
        refit_site = project.get('refit_site', 'dock')
        transfer_days = int(refit_site != 'dock')
        self.prepare_engineering(project)
        if refit:
            self._prepare_refit_propulsion(project)
        elif offer['type'] == 'electric' and isinstance(pack, str) and pack in MARINE_BATTERY_PACKS:
            project['engineering']['pack'] = pack
        crane = self._offer_crane_demand(project)
        return SimpleNamespace(
            offer=offer,
            project=project,
            refit=refit,
            first_phase=first_phase,
            design_days=self.design_days_for(offer['type']) if self.design_phase_applies(offer) else 0,
            advanced=advanced,
            specialty_phases=specialty_phases,
            specialty_wages=0.0,
            mega=mega,
            mega_refit=mega_refit,
            survey_days=survey_days,
            refit_site=refit_site,
            transfer_days=transfer_days,
            crane=crane,
            crew_on=None,
            station_free=None,
            launch_hours=None,
            engine_hours=None,
        )

    def _offer_incoming_lots(self, stages, depot):
        """Inbound lots, shipped or prepaid, that signed projects leave free for the new offer."""
        # Only the remainder after signed projects' allocations belongs to the new offer.
        incoming = {
            key: [
                [quantity, arrival, shipment['cost'] / shipment['quantity'], ('shipment', shipment['id'])]
                for arrival, shipment, quantity in pool
            ]
            for key, pool in depot.items()
        }
        if self.supply_agreements:
            demand = self._project_purchase_demands(stages)
            for key, record in self.supply_agreements.items():
                _, unused = self._prepaid_purchase_coverage(key, demand.get(key, ()))
                if unused:
                    pool = incoming.setdefault(key, [])
                    pool.extend(
                        [quantity, arrival, record['unit_price'], ('prepaid', key, index)]
                        for index, (arrival, quantity) in enumerate(unused)
                    )
                    pool.sort(key=lambda lot: lot[1])
        return incoming

    def _plan_offer_materials(self, forecast, inventory_details, supply_details, delayed_lot):
        """Cover each phase's materials from stock, inbound lots and new orders, and date its start."""
        project, first_phase, advanced = forecast.project, forecast.first_phase, forecast.advanced
        shortages, material_cost, buying_cost, ready = {}, 0.0, 0.0, {}
        stages, stock, depot = self._stage_material_plan()
        inventory_plan = {}
        supplier_lots = []
        incoming = self._offer_incoming_lots(stages, depot)
        for phase in range(first_phase, 4):
            review_days = int(advanced and phase == 0)
            ready[phase] = self.day + 1 + forecast.design_days + review_days
            if phase == 2:
                ready[phase] += forecast.survey_days + forecast.transfer_days
            for key, required in self.stage_materials(project, phase).items():
                on_hand = min(required, stock[key])
                if on_hand:
                    material_cost += self.stock_value[key] * on_hand / self.inventory[key]
                    stock[key] -= on_hand
                missing = required - on_hand
                if inventory_details:
                    line = inventory_plan.setdefault(key, dict(needed=0, stock=0, incoming=0, order=0, arrival=None))
                    line['needed'] += required
                    line['stock'] += on_hand
                for lot in incoming.get(key, ()):
                    if not missing:
                        break
                    pending = min(missing, lot[0])
                    if pending:
                        lot[0] -= pending
                        missing -= pending
                        token = lot[3]
                        arrival = lot[1] + (SUPPLIER_SCENARIO_DELAY if delayed_lot == token else 0)
                        if inventory_details:
                            line['incoming'] += pending
                            line['arrival'] = max(line['arrival'] or 0, arrival)
                        material_cost += lot[2] * pending
                        ready[phase] = max(ready[phase], arrival + review_days)
                        if supply_details:
                            supplier_lots.append((token, key, phase, arrival, arrival + review_days))
                if inventory_details:
                    line['order'] += missing
                if missing:
                    shortages[key] = shortages.get(key, 0) + missing
                    for index, quantity in enumerate(self._material_order_lots(missing)):
                        quote = self.supplier_quote(key, quantity)
                        buying_cost += quote['total']
                        token = ('purchase', phase, key, index)
                        arrival = quote['arrival'] + (SUPPLIER_SCENARIO_DELAY if delayed_lot == token else 0)
                        ready[phase] = max(ready[phase], arrival + review_days)
                        if supply_details:
                            supplier_lots.append((token, key, phase, arrival, arrival + review_days))
        forecast.shortages, forecast.material_cost, forecast.buying_cost = shortages, material_cost, buying_cost
        forecast.ready, forecast.inventory_plan, forecast.supplier_lots = ready, inventory_plan, supplier_lots

    def _offer_start_blockers(self, forecast):
        """Reasons the offer could not start now: closures, capacity, staff and crane limits."""
        offer, project, refit = forecast.offer, forecast.project, forecast.refit
        mega, mega_refit = forecast.mega, forecast.mega_refit
        blockers = []
        if stop := self.operation_stop_reason():
            blockers.append(stop)
        if reason := self.naval_gate(offer['type'], refit=refit):
            blockers.append(reason)
        if capacity := self.capacity_reason(offer['type'], refit=refit):
            blockers.append(capacity)
        # A new build in design needs a place in the design office now and a berth only when its design is done.
        if forecast.design_days and len(self.design_queue) >= self.design_capacity():
            blockers.append(localized_text('contract.design_full').format(count=self.design_capacity()))
        if not capacity and not forecast.design_days and self._offer_start_bay(offer['type'], refit=refit) is None:
            if (mega or mega_refit) and self._mega_admission_hold(offer['type'], refit):
                blockers.append(localized_text('mega.admission_wait'))
            elif mega:
                blockers.append(localized_text('mega.dry_busy'))
            elif mega_refit:
                blockers.append(localized_text('mega.fitout_busy'))
            else:
                blockers.append(
                    localized_text('game.project_offer.append.1')
                    if refit
                    else localized_text('game.project_offer.append.2')
                )
        if not self.free_engineers():
            blockers.append(localized_text('game.project_offer.append.3'))
        if not project['workers']:
            blockers.append(localized_text('game.project_offer.append.4'))
        if not refit:
            forecast.launch_hours = forecast.crane['launch']
            forecast.engine_hours = self.drydock_engine_hours(project) if mega else forecast.crane['engine']
            if max(forecast.launch_hours, forecast.engine_hours) > self.crane_shift_hours():
                blockers.append(localized_text('game.project_offer.append.5'))
        return blockers

    def _offer_result_template(self, forecast, blockers):
        """The offer forecast as reported while the offer is still blocked."""
        return dict(
            shortages=forecast.shortages,
            blockers=blockers,
            crew=forecast.project['workers'],
            specialty_shortages=self.offer_specialty_shortages(forecast.offer),
            profit=None,
            dock_days=None,
            delivery_day=None,
            slack=None,
            capacity_days={},
            profit_per_capacity_day={},
            crane_hours=sum(forecast.crane.values()),
            crane_maintenance=None,
            risk='blocked',
            buying_cost=round(forecast.buying_cost, 2),
        )

    def _schedule_offer_build(self, forecast, result, blockers):
        """Schedule each phase, the launch and the float-out; False when the build cannot be scheduled."""
        project, refit, mega = forecast.project, forecast.refit, forecast.mega
        end = self.day
        forecast.dock_day = self.day + 1 if refit else None
        forecast.shore_start = None
        forecast.phase_starts = {}
        stages = self.project_stages(project)
        launch_prerequisite = self.land_launch_stage(project) - 1
        for phase in range(forecast.first_phase, 4):
            project['stage'] = phase
            rate = self.production_rate(project)
            if rate <= 0:
                blockers.append(localized_text('game.project_offer.append.6'))
                return False
            turn = self._offer_station_turn(forecast, max(end + 1, forecast.ready[phase]))
            if forecast.transfer_days and phase == forecast.first_phase:
                forecast.shore_start = turn - forecast.transfer_days
            slot = self._offer_engine_fitting(forecast, result, blockers, phase, turn)
            if slot is None:
                return False
            turn, fraction = slot
            duration = self._offer_phase_duration(forecast, stages[phase]['effort'], rate, turn, fraction)
            if duration is None:
                blockers.append(localized_text('game.project_offer.append.6'))
                return False
            end = turn + math.ceil(duration) - 1
            forecast.phase_starts[phase] = turn
            if phase == self.billing_stage(project):
                forecast.milestone_day = end
            for role, count in forecast.specialty_phases.get(phase, {}).items():
                forecast.specialty_wages += count * sum(
                    self.project_specialist_wage(role, day=day) for day in range(turn, end + 1)
                )
            if not refit and phase == launch_prerequisite:
                forecast.hull_inspection_requested = end
                inspection = self.next_quality_inspection_day(end + HULL_INSPECTION_DAYS)
                if mega:
                    end = inspection
                    continue
                slot = self._proposal_crane_slot(inspection + 1, forecast.launch_hours, launch=True, job=project)
                if slot is None:
                    blockers.append(localized_text('game.project_offer.append.8'))
                    return False
                forecast.dock_day, _, result['crane_maintenance'] = slot
                end = forecast.dock_day
        if mega:
            forecast.dock_day = self._next_mega_float_day(project, end + 1)
            if forecast.dock_day is None:
                blockers.append(localized_text('mega.tide_wait'))
                return False
            end = forecast.dock_day
        forecast.end = end
        return True

    def _offer_station_turn(self, forecast, turn):
        """Delay a phase's first day until its workshop has a free station."""
        if forecast.station_free is not None and (shop := self.shop_for(forecast.project)):
            # A phase queued behind other builds starts when a work station frees up.
            limit = turn + 365
            while turn < limit and not forecast.station_free(turn, shop):
                turn += 1
        return turn

    def _offer_engine_fitting(self, forecast, result, blockers, phase, turn):
        """Book the engine fitting of phase 1; returns the start day and the share of it used, or None."""
        project, engine_hours = forecast.project, forecast.engine_hours
        fraction = 0.0
        if phase == 1 and forecast.mega:
            slot = next(
                (
                    (day, window)
                    for day in range(turn, turn + 14)
                    if (window := self._drydock_engine_window(project, day))
                ),
                None,
            )
            if slot is None:
                blockers.append(localized_text('dry.engine_wait'))
                return None
            turn, (_, finish) = slot
            fraction = (finish - CRANE_SHIFT_START) / self.crane_shift_hours()
        elif phase == 1 and engine_hours:
            slot = self._proposal_crane_slot(turn, engine_hours)
            if slot is None:
                blockers.append(localized_text('game.project_offer.append.7'))
                return None
            turn, held, day_maintenance = slot
            if day_maintenance:
                result['crane_maintenance'] = result['crane_maintenance'] or day_maintenance
            fraction = (engine_hours + held) / self.crane_shift_hours(turn)
        return turn, fraction

    def _offer_phase_duration(self, forecast, effort, rate, turn, fraction):
        """Working days a phase takes, including any workshop service; None when it never finishes."""
        project = forecast.project
        if forecast.crew_on is None:
            duration = effort / rate + fraction
        else:
            duration = self._shared_phase_days(project, effort, turn, fraction, forecast.crew_on)
            if duration is None:
                return None
        if self.TRACK_FACILITY_MAINTENANCE and self.shop_for(project):
            booking = self.facility_maintenance['workshop']['plan']
            if booking and turn <= booking['day'] < turn + math.ceil(duration):
                duration += WORKSHOP_SERVICE_HOURS / self.crane_shift_hours()
        return duration

    def _offer_delivery_day(self, forecast, result, blockers):
        """Delivery day after the transfer back and the sea trial or acceptance; None when there is none."""
        project = forecast.project
        forecast.shore_finish = forecast.end
        end = forecast.end + forecast.transfer_days
        if forecast.advanced or self.trial_required(project):
            delivered = self.next_sea_trial_day(end + 1, project, assume_hiring=True)
        else:
            delivered = self.acceptance_day(project, end + 1)
        result['trial_crew_missing'] = self.trial_crew_status(project)['missing']
        if delivered is None:
            blockers.append(
                self._acceptance_deadline_message() if self.timed_session else localized_text('eng.trial_window')
            )
        return delivered

    def _offer_fees(self, forecast, delivered):
        """Dated acceptance, inspection, survey, transfer and drawing fees of the offer."""
        project = forecast.project
        fees = [(delivered, self.acceptance_fee(project))]
        if not forecast.refit:
            fees.append((forecast.hull_inspection_requested, self._hull_profile(project)['inspection_cost']))
        if forecast.survey_days:
            fees.append((self.day, self._refit_survey_fee(project)))
        if forecast.transfer_days:
            transfer_fee = self._refit_transfer_fee(project['type'], forecast.refit_site)
            fees.extend(
                ((forecast.shore_start, transfer_fee), (forecast.shore_finish + forecast.transfer_days, transfer_fee))
            )
        if forecast.advanced:
            fees.append((self.day, self._drawing_fee(project, 1)))
        return fees

    def _price_offer_delivery(self, forecast, result, blockers, delivered, supply_details):
        """Complete the forecast with costs, risk, profit and capacity use for the delivery day."""
        offer, project, refit, mega = forecast.offer, forecast.project, forecast.refit, forecast.mega
        slack = offer['due'] - delivered
        # The crew is paid from the first day on the berth; design and procurement come first.
        start = self.day + 1 + forecast.design_days
        wages = self._forecast_job_wages(project, delivered - start + 1, first_day=start) + forecast.specialty_wages
        fees = self._offer_fees(forecast, delivered)
        inspections = sum(cost for _, cost in fees)
        penalty = offer['price'] * min(0.2, 0.01 * max(0, -slack))
        if mega and not self._mega_fitout_available():
            blockers.append(localized_text('mega.fitout_busy'))
        if not (refit or mega) and self._free_position('dock') is None:
            blockers.append(localized_text('game.project_offer.append.9'))
        if forecast.buying_cost > self.cash + self.billing_terms(offer)['advance']:
            blockers.append(localized_text('game.project_offer.append.10'))
        risk = (
            'high'
            if blockers or slack <= 0
            else 'medium'
            if slack <= max(2, math.ceil((delivered - self.day) * 0.15))
            else 'low'
        )
        numbers = dict(
            price=round(offer['price'], 2),
            due=offer['due'],
            delivery_day=delivered,
            materials=round(forecast.material_cost + forecast.buying_cost, 2),
            wages=round(wages, 2),
            survey=round(inspections, 2),
            penalty=round(penalty, 2),
            rush_bonus=self.rush_bonus(offer, delivered),
        )
        # Start with the next operating day. The transfer day counts at the destination.
        # A refit keeps its berth reserved during the separate ashore occupation.
        berth_days = delivered - forecast.dock_day + 1
        if refit:
            capacity_days = {'dock': berth_days}
            if forecast.shore_start is not None:
                capacity_days[forecast.refit_site] = forecast.shore_finish - forecast.shore_start + 1
        else:
            capacity_days = {project['location']: forecast.dock_day - start, 'dock': berth_days}
        profit = self._signed_projection_profit(numbers)
        rates = {site: round(profit / days, 2) for site, days in capacity_days.items() if days > 0}
        if supply_details:
            result.update(
                supplier_lots=forecast.supplier_lots,
                phase_starts=forecast.phase_starts,
                fees=fees,
                milestone_day=forecast.milestone_day,
            )
        return dict(
            result,
            profit=profit,
            signed_numbers=numbers,
            dock_days=berth_days,
            capacity_days=capacity_days,
            profit_per_capacity_day=rates,
            delivery_day=delivered,
            slack=slack,
            risk=risk,
        )
