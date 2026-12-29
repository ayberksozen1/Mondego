"""Project decisions: what holds each project, the decisions offered for it,
combined plans, late penalties and delivery extensions.
"""

import copy

from yard_sim.catalogs.contracts import CASH_PROJECTION_DAYS
from yard_sim.catalogs.materials import ENGINE_MODELS, RESOURCE_INFO
from yard_sim.catalogs.policies import SHIFTS
from yard_sim.catalogs.workshops import (
    ENGINEER_LIMIT,
    ENGINEER_RECRUITMENT_COST,
    PROJECT_SPECIALIST_LIMIT,
    PROJECT_SPECIALIST_ROLES,
    SHOP_TYPES,
)
from yard_sim.presentation.labels import format_number
from yard_sim.resources import localized_text


class ProjectDecisionsOperations:
    """`Game` mixin for project blockers and the decisions offered for them."""

    def blocker(self, job):
        """Return what holds a project up, or the label of its current step when nothing does."""
        if self._intermediate_stops(job) and not self._attendance_block(job):
            return localized_text('game.blocker.1')
        if self.operation_stop_reason() and job['status'] == 'active':
            return self.operation_stop_reason()
        if scope := self.refit_scope_decision(job):
            return scope
        if not self.project_engineering_staffed(job):
            return localized_text('game.blocker.2')
        if self.drawing_blocker(job):
            return self.drawing_blocker_text(job)
        if self.paint_outsource_pending(job):
            return self.paint_outsource_status(job)
        if self.mega_float_out_pending(job):
            return self.mega_float_out_text(self.mega_float_out_plan(job))
        if move := self.refit_movement_blocker(job):
            return move
        if job['status'] == 'ready':
            if self.spec_can_deliver(job):
                return localized_text('game.blocker.3')
            eng = job['engineering']
            if eng['survey_due']:
                return f'Technical inspection continues through day {eng["survey_due"]}'
            if eng['rework_until'] > self.day:
                return f'Rework continues through day {eng["rework_until"]}'
            if eng['reports'] and eng['reports'][-1]['revision'] == eng['revision']:
                return localized_text('game.blocker.4')
            return self.trial_crew_blocker(job) or localized_text('game.blocker.5')
        if self.safety_ledger and self.safety_ledger[-1]['day'] == self.day and self.safety_ledger[-1]['incident']:
            return localized_text('game.blocker.6')
        if self.mega_hull_check_pending(job):
            return self.hull_blocker(job)
        action = self._crane_action(job)
        if action == 'launch':
            if not self.hull_clearance(job):
                return self.hull_blocker(job)
            operation = next((entry for entry in self.crane_queue() if entry['job_id'] == job['id']), None)
            if operation and operation['reason']:
                return operation['reason']
            return (
                localized_text('game.blocker.7')
                if self._free_position('dock') is not None
                else localized_text('game.blocker.8')
            )
        if survey := self._refit_survey_step(job):
            return survey[1]
        missing = self.stage_needs(job)
        if missing:
            return localized_text('game.blocker.9') + ', '.join(RESOURCE_INFO[k]['label'] for k in missing)
        staffing = self._attendance_block(job)
        if staffing:
            return staffing
        shop = self.shop_for(job)
        if shop and self.workshop_waits_next_shift(job):
            return f'Waiting for a free work station for {SHOP_TYPES[shop]["label"]}'
        if self.mega_engine_pending(job):
            return localized_text('dry.engine_wait')
        if action == 'engine':
            return localized_text('game.blocker.10')
        return self.process_steps(job)[job['stage']]

    def _refit_survey_step(self, job):
        if not (description := self.refit_survey_blocker(job)):
            return None
        state = job['refit_survey']['state']
        if state != 'decision' and not job['workers']:
            return 'crew', localized_text('project.crew')
        if state == 'inspecting':
            absent = self._crew_attendance_block(job, day=self.day + 1, require_preferred=False)
            if absent:
                return 'attendance', absent
        return 'refit_survey', description

    def _project_material_blocker(self, job, needs):
        missing, arrival = self.stage_supply(job)
        keys = tuple(missing or needs)
        name = (
            localized_text('project.motor')
            if len(keys) == 1 and keys[0] in ENGINE_MODELS
            else RESOURCE_INFO[keys[0]]['label']
            if len(keys) == 1
            else localized_text('project.materials')
        )
        if arrival is not None:
            text = localized_text('project.shipment').format(name=name, day=arrival)
            return dict(kind='shipment', text=text.rstrip('.'), waiting=True, arrival=arrival)
        text = localized_text('project.missing').format(name=name)
        return dict(kind='materials', text=text.rstrip('.'), waiting=True)

    def _automatic_crew_wait(self, job):
        """Name what automatic crews wait for before they staff this project.

        A stage is staffed only once its materials are in stock and its whole specialist
        team can join, so name that need rather than the architect or crew held back.
        """
        if job['status'] != 'active' or not self.crew_automation_active() or self.drawing_blocker(job):
            return None
        state = self._crew_dispatch_state(job)
        if self._crane_action(job) == 'launch':
            return None if state['manual_engineer'] else self._automatic_launch_wait(job)
        if (
            (state['manual_engineer'] and not job['engineer'])
            or (state['manual_crew'] and not job['workers'])
            or self._intermediate_stops(job)
        ):
            return None
        if needs := self.stage_needs(job):
            return self._project_material_blocker(job, needs)
        missing = self._missing_project_specialists(job) if not job['engineer'] else {}
        if any(self.free_project_specialists(role) < count for role, count in missing.items()):
            return dict(
                kind='project_specialist',
                text=self._project_specialist_blocker(job, missing).rstrip('.'),
                waiting=True,
                role=next(iter(missing)),
            )
        if job['engineer'] and not job['workers'] and self.HOURLY_WORKSHOPS:
            if held := self._workshop_queue_holds(self._workshop_queue_candidates()).get(job['id']):
                shop, position = held
                text = localized_text('project.shop').format(name=SHOP_TYPES[shop]['label'], position=position)
                return dict(kind='workshop', text=text.rstrip('.'), waiting=True, workshop=shop)
        return self._crane_shift_wait(job)

    def _crane_shift_wait(self, job):
        """Name a crane operation too long for the shift, for which automatic crews send no one."""
        if not self.crane_job_exceeds_shift(job):
            return None
        text = localized_text('game.crane_queue.reason.8').rstrip('.')
        return dict(
            kind='crane', text=text, waiting=True, detail=localized_text('menus.shift_preview.reason_copy.crane.1')
        )

    def _automatic_shift_row(self, job):
        """This active project's row in the next shift's automatic crew preview, if crews are dispatched."""
        if job['status'] != 'active' or not self.crew_automation_active() or not self.has_next_playable_shift():
            return None
        preview = self.auto_crew_preview()
        row = next((row for row in preview['rows'] if row['job_id'] == job['id']), None)
        return row and dict(row, weather=preview['weather'])

    def _automatic_launch_wait(self, job):
        """Name what holds a launch that automatic crews leave without its architect next shift.

        Crews release the naval architect while the launch cannot go ahead, so the project
        waits for the hull, a berth or the weather rather than for an architect.
        """
        row = self._automatic_shift_row(job)
        if row is None or row['engineer']:
            return None
        if not self.hull_clearance(job):
            return dict(kind='quality', text=self.hull_blocker(job).rstrip('.'), waiting=True)
        if not self._hull_fits_existing_job(job):
            text = self.capacity_reason(job['type']).rstrip('.')
            return dict(kind='capacity', text=text, waiting=True, detail=text)
        if self._free_position('dock') is None:
            return dict(kind='dock', text=localized_text('project.dock').rstrip('.'), waiting=True)
        if hold := self.crane_weather_hold(row['weather'], launch=True):
            reason = localized_text('storm.crane_wait' if hold == 'storm' else 'game.crane_queue.reason.5')
            return dict(
                kind='crane',
                text=localized_text('project.wind').rstrip('.'),
                waiting=True,
                detail=localized_text('project.launch_forecast').format(day=self.day + 1, reason=reason.rstrip('.')),
            )
        return self._crane_shift_wait(job)

    def automatic_staffing_next_shift(self, job):
        """Whether automatic crews give this project its architect, and any workers it needs, next shift."""
        if job['status'] != 'active' or not self.crew_automation_active() or not self.has_next_playable_shift():
            return False
        launch = self._crane_action(job) == 'launch'
        state = self._crew_dispatch_state(job)
        # A launch needs only its architect: the crane team moves the hull.
        if state['manual_engineer'] or (state['manual_crew'] and not launch) or self._automatic_crew_wait(job):
            return False
        row = self._automatic_shift_row(job)
        return bool(row and row['engineer'] and (launch or row['workers']))

    def automatic_specialists_next_shift(self, job):
        """Whether automatic crews bring every missing specialist of this stage next shift."""
        missing = self._missing_project_specialists(job)
        manual = job.get('specialty_staff', {}).get('manual', ())
        if not missing or any(role in manual for role in missing):
            return False
        row = self._automatic_shift_row(job)
        return bool(row and row['engineer'] and not row['missing_specialties'])

    def project_blocker(self, job, crane_queue=None):
        """Return an actionable description for this project's next production step."""

        def status(kind, text, waiting=True, **details):
            return dict(kind=kind, text=text.rstrip('.'), waiting=waiting, **details)

        if self.paint_outsource_pending(job):
            return status('outsource', self.paint_outsource_status(job), arrival=job['paint_order']['return_day'])
        if stop := self.operation_stop_reason():
            # Certification survives a temporary production pause. Handover still needs an architect.
            if not (self._check_open() and job['status'] == 'ready' and self.spec_can_deliver(job)):
                return status('stop', stop)
        if job['status'] == 'active' and self.project_deferred_on(job['id'], self.day + 1):
            return status('deferred', localized_text('project.deferred').format(day=self.day + 1))
        if decision := self.refit_scope_decision(job):
            return status('refit_survey', decision)
        if not self.project_engineering_staffed(job):
            if wait := self._automatic_crew_wait(job):
                return wait
            if self.automatic_staffing_next_shift(job):
                return status('active', localized_text('project.auto_staffing'), False)
            return status('engineer', localized_text('project.engineer'))
        if self.drawing_blocker(job):
            return status('drawing', self.drawing_blocker_text(job))
        if survey := self._refit_survey_step(job):
            return status(*survey)
        if self.mega_float_out_pending(job):
            plan = self.mega_float_out_plan(job)
            return status('dock', self.mega_float_out_text(plan), plan['slot'] is None, drydock=True)
        if move := self.refit_movement_blocker(job):
            return status('refit_survey', move)
        if job['status'] == 'ready':
            engineering = job['engineering']
            if quality_block := self.acceptance_quality_block(job):
                return status('quality_audit', quality_block)
            if self.spec_can_deliver(job):
                return status('delivery', localized_text('project.delivery'), False)
            if engineering['survey_due']:
                if not self.arrival_within_session(engineering['survey_due']):
                    return status('survey', self._acceptance_deadline_message())
                key = (
                    localized_text('eng.trial_wait')
                    if self.trial_required(job)
                    else localized_text('project.survey_date')
                )
                return status('survey', key.format(day=engineering['survey_due']))
            if engineering['rework_until'] > self.day:
                return status('survey', localized_text('project.rework_date').format(day=engineering['rework_until']))
            view = self.engineering_view(job)
            if view['acceptance_block']:
                return status('survey', view['acceptance_block'])
            if view['awaiting_trial_crew']:
                missing = self.trial_crew_blocker(job, view['trial_crew'])
                return status('trial_crew', missing)
            text = (
                localized_text('project.rework')
                if view['can_rework']
                else localized_text('eng.trial_needed')
                if self.trial_required(job)
                else localized_text('project.survey')
            )
            return status('survey', text)
        if self._intermediate_stops(job):
            return status('quality', localized_text('project.intermediate'))
        if self.mega_hull_check_pending(job):
            return status('quality', self.hull_blocker(job))
        if missing := self._missing_project_specialists(job):
            if self.automatic_specialists_next_shift(job):
                return status('active', localized_text('project.auto_staffing'), False)
            return status(
                'project_specialist', self._project_specialist_blocker(job, missing), role=next(iter(missing))
            )
        action = self._crane_action(job)
        if action == 'launch':
            if not self.hull_clearance(job):
                return status('quality', self.hull_blocker(job))
            if not self._hull_fits_existing_job(job):
                return status('capacity', self.capacity_reason(job['type']))
            if self._free_position('dock') is None:
                return status('dock', localized_text('project.dock'))
        else:
            if not job['workers']:
                if wait := self._automatic_crew_wait(job):
                    return wait
                if self.automatic_staffing_next_shift(job):
                    return status('active', localized_text('project.auto_staffing'), False)
                return status('crew', localized_text('project.crew'))
            if needs := self.stage_needs(job):
                return self._project_material_blocker(job, needs)
            if staff := self._attendance_block(job, day=self.day + 1):
                return status('attendance', staff)
        if action:
            queue = self.crane_queue() if crane_queue is None else crane_queue
            for index, row in enumerate(queue):
                if row['job_id'] != job['id']:
                    continue
                if row['start_hour'] is not None:
                    return status(
                        'crane',
                        localized_text('project.crane_slot').format(
                            day=self.day + 1, crane=row['crane'], hour=row['start_hour']
                        ),
                        crane_hour=row['start_hour'],
                    )
                if row.get('repair_kit_needed'):
                    return status('crane_repair', row['reason'])
                if row['wind_blocked']:
                    return status('crane', localized_text('project.wind'))
                if row['reason'] == localized_text('game.crane_queue.reason.6'):
                    return status('dock', localized_text('project.dock_reserved'))
                ahead = sum(item['start_hour'] is not None for item in queue[:index])
                detail = row['reason']
                text = (
                    localized_text('project.crane_queue').format(count=ahead)
                    if ahead and row['ready'] and detail == localized_text('game.crane_queue.reason.8')
                    else detail
                )
                return status('crane', text or localized_text('project.crane'))
            return status('crane', localized_text('project.crane'))
        if self.mega_engine_pending(job):
            return status('dock', localized_text('dry.engine_wait'), drydock=True)
        position = self.shop_position(job)
        if position and self.workshop_waits_next_shift(job, position):
            shop = self.shop_for(job)
            return status(
                'workshop',
                localized_text('project.shop').format(name=SHOP_TYPES[shop]['label'], position=position[0]),
                workshop=shop,
            )
        return status('active', localized_text('project.active'), False)

    def work_decisions(self):
        "Projects that need a decision now, in production order."
        return {job_id: hint for job_id, (_, hint) in self._work_decisions().items()}

    def _project_decision_menu(self, job):
        status = self.project_blocker(job)
        kind = status['kind']
        options = []
        open_yard = self._check_open()
        shift_reason = self.project_work_deadline_reason(self.day + 1)

        def option(key, **data):
            options.append(
                dict(
                    kind=key,
                    fee=0.0,
                    daily=0.0,
                    day=None,
                    enabled=open_yard and not shift_reason,
                    reason=shift_reason,
                    **data,
                )
            )

        staff = None
        if kind == 'engineer':
            staff = ('engineer', 1, job['stage'])
        elif kind == 'project_specialist':
            role = status['role']
            staff = (role, self._missing_project_specialists(job)[role], job['stage'])
        elif kind == 'active':
            assigned = job.get('specialty_staff', {}).get('assigned', {})
            for phase in range(job['stage'] + 1, 4):
                gaps = self._project_specialist_shortfall(self.project_requirements(job, phase), assigned)
                if gap := next(iter(gaps.items()), None):
                    staff = *gap, phase
                    break

        if staff:
            role, count, phase = staff
            if role == 'engineer':
                free, employed = self.free_engineers(), self.engineers
                rate, price, limit = self.engineer_wage(), ENGINEER_RECRUITMENT_COST, ENGINEER_LIMIT
                role_label = localized_text('decision.ship_engineer')
            else:
                free, employed = self.free_project_specialists(role), (self.project_specialists or {}).get(role, 0)
                specialty = PROJECT_SPECIALIST_ROLES[role]
                rate, price, limit = self.project_specialist_wage(role), specialty['hire'], PROJECT_SPECIALIST_LIMIT
                role_label = specialty['label']
            hires = max(0, count - free)
            fee = hires * price
            reason = self.project_staffing_deadline_reason(job, role)
            options.append(
                dict(
                    kind='staff',
                    fee=fee,
                    daily=round(hires * rate, 2),
                    day=self.day if not reason else None,
                    reason=reason,
                    enabled=open_yard and not reason and employed + hires <= limit and (not fee or self.cash >= fee),
                    role=role,
                    role_label=role_label,
                    count=count,
                    hires=hires,
                    phase=phase,
                )
            )
            if phase > job['stage']:
                status = dict(
                    status,
                    text=localized_text('decision.future_staff').format(
                        role=role_label, phase=self.process_steps(job)[phase]
                    ),
                )
        elif kind == 'materials':
            missing, _ = self.stage_supply(job)
            if missing:
                terms = self.stage_order_terms(missing, stage=job['stage'])
                options.append(
                    dict(
                        kind='materials',
                        fee=terms['total'],
                        daily=0.0,
                        day=terms['arrival'],
                        enabled=terms['eligible'],
                        reason=terms['reason'],
                        order=terms['order'],
                    )
                )
        elif kind == 'shipment' and (quote := self._freight_offer(job)):
            options.append(
                dict(
                    kind='freight',
                    fee=quote['fee'] or 0.0,
                    daily=0.0,
                    day=quote['priority_stage'],
                    enabled=quote['enabled'],
                    shipment=quote['shipment'],
                    reason=quote['reason_text'],
                )
            )

        can_speed = job['status'] == 'active' and kind in ('active', 'workshop') and not job.get('refit')
        if can_speed:
            rush = not job['rush']
            quality_now = self.quality_factors(job)['forecast']
            quality_changed = self.quality_factors(dict(job, rush=rush))['forecast']
            option('rush', rush=rush, quality_delta=round(quality_changed - quality_now, 2))
        if job['status'] == 'active' and kind != 'stop':
            deferred = self.project_deferred_on(job['id'], self.day + 1)
            option('resume' if deferred else 'postpone')
            work_day = self.day + (1 if deferred else 2)
            if self.arrival_within_session(work_day):
                options[-1]['day'] = work_day
        option('wait')
        if (arrival := status.get('arrival')) is not None and self.arrival_within_session(arrival):
            options[-1]['day'] = arrival
        return status, options

    def project_decision_card(self, job_id):
        """Compare actionable changes using the same simulation as the critical path."""
        job = self._job(job_id) if type(job_id) is int else None
        if not job:
            return None
        status, options = self._project_decision_menu(job)
        horizon = self._delivery_preview_horizon(job)
        due = job['due']
        for row in options:
            interventions = ('project_decision', row) if row['kind'] != 'wait' else None
            prediction = (
                self._delivery_path_simulation(job_id, horizon, interventions, trace=True, portfolio=True)
                if row['enabled'] or (row['kind'] == 'wait' and self._check_open())
                else {}
            )
            delivery = prediction.get('delivery_day')
            first_step = min(prediction.get('operations', {}).values(), default=None)
            row.update(
                delivery=delivery,
                late_days=max(0, delivery - due) if delivery is not None else None,
                first_step=first_step,
                phase_completion=prediction.get('phase_completion'),
                portfolio=prediction.get('portfolio'),
            )
        wait = options[-1]
        for row in options:
            if row['kind'] != 'rush':
                continue
            row['days_saved'] = (
                wait['delivery'] - row['delivery']
                if wait['delivery'] is not None and row['delivery'] is not None
                else None
            )
            row['phase_days_saved'] = (
                wait['phase_completion'] - row['phase_completion']
                if wait['phase_completion'] is not None and row['phase_completion'] is not None
                else None
            )
        return dict(status=status, due=due, horizon=horizon, options=options)

    def combined_plan_preview(self, job_id, shift):
        "Estimate one-day shift and freight actions separately and together."
        job = self._job(job_id) if type(job_id) is int else None
        if job is None or not isinstance(shift, str) or shift not in SHIFTS:
            return None
        current_shift = self._shift_on(self.day + 1)
        quote = self._freight_offer(job)
        can_expedite = quote is not None and quote['enabled']
        has_next_shift = self.has_next_playable_shift()
        can_change_shift = has_next_shift and shift != current_shift
        delivery_through, delivery_limited = self._finance_forecast_period(self._delivery_preview_horizon(job))
        cash_through, _ = self._finance_forecast_period(CASH_PROJECTION_DAYS)
        horizon = delivery_through - self.day
        cash_days = cash_through - self.day
        rows = {}
        for name, active, freight, override in (
            ('current', True, False, False),
            ('freight', can_expedite, True, False),
            ('shift', can_change_shift, False, True),
            ('both', can_expedite and can_change_shift, True, True),
        ):
            if not active:
                continue
            intervention = ('combined_plan', quote['shipment'] if freight else None, shift if override else None)
            guess = self._delivery_path_simulation(job_id, horizon, intervention, portfolio=True, cash_days=cash_days)
            if (cash := guess.get('cash')) is None:
                continue
            rows[name] = dict(
                delivery=guess['delivery_day'],
                blocker=guess['blocker'],
                portfolio=guess['portfolio'],
                cash_low=cash['minimum'],
                cash_day=cash['last_day'],
                expenditure=round(cash['expenditure'], 2),
            )
        baseline = rows['current']
        for row in rows.values():
            day = row['delivery']
            row['delivery_change'] = (
                day - baseline['delivery'] if day is not None and baseline['delivery'] is not None else None
            )
            row['extra_spend'] = (
                round(row['expenditure'] - baseline['expenditure'], 2)
                if row['cash_day'] == baseline['cash_day']
                else None
            )
        revision = (job_id, shift, quote['shipment'], copy.deepcopy(vars(self))) if 'both' in rows else None
        return dict(
            rows=rows,
            quote=quote,
            shift=shift,
            current_shift=current_shift,
            horizon=horizon,
            cash_through=cash_through,
            revision=revision,
            has_next_shift=has_next_shift,
            delivery_through=delivery_through,
            delivery_limited=delivery_limited,
        )

    def apply_combined_plan(self, job_id, shift, shipment_id, revision):
        "Book the approved reroute and the next shift as one action."
        reason = 'The plan has changed. Review the updated estimates.'
        if not self.has_next_playable_shift():
            return False, (
                self.operation_stop_reason() if not self._check_open() else localized_text('planning.no_next_shift')
            )
        if revision != (job_id, shift, shipment_id, vars(self)):
            return False, reason
        job = self._job(job_id) if type(job_id) is int else None
        current_shift = self._shift_on(self.day + 1)
        if (
            job is None
            or not isinstance(shift, str)
            or shift not in SHIFTS
            or shift == current_shift
            or type(shipment_id) is not int
        ):
            return False, reason
        quote = self._freight_offer(job)
        if quote is None or quote['shipment'] != shipment_id:
            return False, reason
        if not quote['enabled']:
            return False, quote['reason_text'] or reason
        booked, message = self.expedite_freight(job_id, shipment_id)
        if not booked:
            return False, message
        self._schedule_combined_shift(shift)
        schedule_note = f'Next shift: {SHIFTS[shift]["label"]}. The regular schedule resumes afterward.'
        self._log(schedule_note)
        return True, f'{message} {schedule_note}'

    @staticmethod
    def project_late_penalty(job, delivery, *, due=None):
        """Return the late-delivery penalty for a delivery day, or None without one.

        The penalty is 1% of the price per day past the deadline (the contract's unless `due` is given), capped at 20%.
        """
        if delivery is None:
            return None
        deadline = job['due'] if due is None else due
        late = max(0, delivery - deadline)
        return round(min(job['price'] * 0.2, job['price'] * 0.01 * late), 2)

    def delivery_delay_options(self, job_id):
        """Quote one conditional date proposal against the physical work forecast."""
        job = self._job(job_id) if type(job_id) is int else None
        if job is None:
            return None
        due = job['due']
        horizon = self._delivery_preview_horizon(job)
        forecast = self._delivery_path_simulation(job_id, horizon)
        delivery = forecast['delivery_day']
        quote = self._freight_offer(job)
        freight = None
        if quote:
            faster = (
                self._delivery_path_simulation(
                    job_id, horizon, ('freight_priority', quote['shipment'], quote['priority_day'], quote['fee'])
                )
                if quote['enabled']
                else {}
            )
            day = faster.get('delivery_day')
            freight = dict(
                quote, delivery=day, penalty=self.project_late_penalty(job, day), blocker=faster.get('blocker', '')
            )
        proposal, record = None, job.get('delivery_extension')
        if record:
            reason = localized_text('customer.used')
        elif not self._check_open() or self.day >= due:
            reason = localized_text('customer.deadline_passed')
        elif self.refit_survey_blocker(job) or job.get('change_order', {}).get('state') == 'pending':
            reason = localized_text('customer.scope_pending')
        elif delivery is None:
            reason = localized_text('customer.date_missing')
        elif delivery <= due:
            reason = localized_text('customer.no_delay')
        else:
            days = delivery - due
            limit = self._extension_limit(job, self.day, due)
            fee = self._extension_fee(job, days)
            accepted = days <= limit
            can_cover = self.cash >= fee
            reason = (
                localized_text('customer.accept_condition').format(limit=limit)
                if accepted
                else localized_text('customer.reject_condition').format(limit=limit)
            )
            if accepted and not can_cover:
                reason += ' ' + localized_text('customer.funds')
            revised_delivery = delivery
            if accepted and can_cover:
                # A later deadline can move this job back under due-date planning.
                revised = copy.copy(self)
                record_plan = dict(day=self.day, original_due=due, proposed_due=delivery, state='accepted', fee=fee)
                revised.jobs = [
                    dict(row, due=delivery, delivery_extension=record_plan) if row is job else row for row in self.jobs
                ]
                revised.cash = round(self.cash - fee, 2)
                revised_delivery = revised.projected_delivery(job_id, horizon=horizon)
            proposal = dict(
                day=delivery,
                fee=fee,
                limit=limit,
                accepted=accepted,
                enabled=not accepted or can_cover,
                delivery=revised_delivery,
                penalty=self.project_late_penalty(job, revised_delivery, due=delivery if accepted else due),
            )
        return dict(
            due=due,
            delivery=delivery,
            penalty=self.project_late_penalty(job, delivery),
            blocker=forecast['blocker'],
            freight=freight,
            proposal=proposal,
            reason=reason,
            record=record,
        )

    def send_delivery_extension(self, job_id, contract_due, proposed_due, fee):
        """Ask the customer to move a project's delivery deadline, paying the fee if they accept.

        The dates and fee must match the current proposal; otherwise the request is refused as outdated.
        """
        if (
            type(contract_due) is not int
            or type(proposed_due) is not int
            or type(fee) not in (int, float)
            or (view := self.delivery_delay_options(job_id)) is None
        ):
            return False, localized_text('customer.updated')
        proposal = view['proposal']
        if (
            not proposal
            or not proposal['enabled']
            or (contract_due, proposed_due, fee) != (view['due'], proposal['day'], proposal['fee'])
        ):
            return False, localized_text('customer.updated')
        job = self._job(job_id)
        accepted = proposal['accepted']
        paid = proposal['fee'] if accepted else 0
        if accepted:
            self._money(-paid)
            job['due'] = proposed_due
        job['delivery_extension'] = dict(
            day=self.day,
            original_due=contract_due,
            proposed_due=proposed_due,
            state='accepted' if accepted else 'rejected',
            fee=paid,
        )
        message = (
            localized_text('customer.accepted').format(day=proposed_due, fee=format_number(paid, 2))
            if accepted
            else localized_text('customer.rejected').format(day=contract_due)
        )
        self._log(f'{job["name"]} · {message}')
        return True, message

    def apply_project_decision(self, job_id, key, role=None):
        """Recheck choices when clicked so a changed roster or shipment cannot spend stale money."""
        job = self._job(job_id) if type(job_id) is int else None
        if job:
            _, options = self._project_decision_menu(job)
            choice = next(
                (row for row in options if row['kind'] == key and (role is None or role == row.get('role'))), None
            )
            if choice:
                if choice['enabled'] and key != 'wait':
                    return self._apply_project_decision(job_id, choice)
                if reason := choice.get('reason'):
                    return False, reason
        return False, localized_text('decision.unavailable')

    def _apply_project_decision(self, job_id, choice):
        kind = choice['kind']
        if kind in ('postpone', 'resume'):
            return self.postpone_job(job_id)
        if kind == 'materials':
            return self.buy_stage_materials(job_id)
        if kind == 'freight':
            return self.expedite_freight(job_id, choice['shipment'])
        if kind == 'rush':
            return self.set_rush(job_id, choice['rush'])
        role = choice['role']
        if not (job := self._job(job_id)):
            return False, localized_text('decision.unavailable')
        if reason := self.project_staffing_deadline_reason(job, role):
            return False, reason
        # Cash and roster capacity have already been checked for the whole action.
        for _ in range(choice['hires']):
            ok, message = (
                self.hire_engineer(job_id) if role == 'engineer' else self.hire_project_specialist(role, job_id)
            )
            if not ok:
                return ok, message
        for _ in range(choice['count']):
            ok, message = (
                self.assign_engineer(job_id) if role == 'engineer' else self.assign_project_specialist(job_id, role)
            )
            if not ok:
                return ok, message
        return True, localized_text('decision.staff_done').format(role=choice['role_label'])

    def _work_decisions(self):
        if not self._check_open():
            return {}
        next_shift = self.has_next_playable_shift()
        crane = {entry['job_id']: entry for entry in self.crane_queue()} if next_shift else {}
        scope = self._approved_shift_projects(self.day + 1) if next_shift else None
        planned = {}
        if next_shift and (scope or self.crew_automation_active()):
            planned = {
                row['job_id']: row
                for row in self.auto_crew_preview()['rows']
                if scope is None or row['job_id'] in scope
            }
        decisions = {}
        for job in self._ordered_jobs():
            if not next_shift and (job['status'] != 'ready' or not self.spec_can_deliver(job)):
                continue
            if self.paint_outsource_pending(job):
                continue
            job_id = job['id']
            if job['status'] == 'active' and self.project_deferred_on(job_id, self.day + 1):
                continue
            if decision := self.refit_scope_decision(job):
                decisions[job_id] = 'refit_survey', decision
                continue
            if not self.project_engineering_staffed(job):
                if planned.get(job_id, {}).get('engineer'):
                    continue
                if job_id in planned and self._crane_action(job) != 'launch' and self.stage_supply(job)[0]:
                    decisions[job_id] = 'materials', localized_text('game.work_decisions.1')
                    continue
                if job_id in planned and (wait := self._automatic_crew_wait(job)):
                    # Automatic crews hold the architect until the specialist team is complete,
                    # and while a launch waits for its hull check, a berth or calmer weather.
                    if wait['kind'] == 'project_specialist':
                        decisions[job_id] = 'project_specialist', wait['text']
                    elif wait['kind'] == 'dock':
                        decisions[job_id] = 'dock', localized_text('game.work_decisions.9')
                    continue
                # Automatic crews place a free architect; with none free the yard must hire one.
                busy = self.crew_automation_active() and not self.free_engineers()
                decisions[job_id] = (
                    'engineer',
                    localized_text('decision.architect_busy' if busy else 'game.work_decisions.2'),
                )
                continue
            if self.drawing_blocker(job):
                if not job['production_drawing']['review_day']:
                    decisions[job_id] = 'drawing', localized_text('eng.today_hint')
                continue
            if survey := self._refit_survey_step(job):
                if survey[0] == 'crew':
                    if not planned.get(job_id, {}).get('workers'):
                        decisions[job_id] = 'crew', localized_text('game.work_decisions.11')
                elif job['refit_survey']['state'] == 'waiting' and not self.refit_survey_view(job)['deadline_reason']:
                    decisions[job_id] = survey
                continue
            if self._intermediate_stops(job):
                continue
            if self.mega_float_out_pending(job):
                plan = self.mega_float_out_plan(job)
                decisions[job_id] = 'float_out', self.mega_float_out_text(plan)
                continue
            if self.refit_movement_blocker(job):
                continue
            if (
                not self.mega_hull_check_pending(job)
                and (needed := self._project_specialist_blocker(job))
                and planned.get(job_id, {}).get('missing_specialties', True)
            ):
                decisions[job_id] = 'project_specialist', needed
                continue
            if job['status'] == 'ready':
                engineering = job['engineering']
                if quality_block := self.acceptance_quality_block(job):
                    if job['quality_audit']['state'] == 'defect':
                        decisions[job_id] = 'quality_audit', quality_block
                    continue
                if engineering['survey_due'] or engineering['rework_until'] > self.day:
                    continue
                if self.spec_can_deliver(job):
                    decisions[job_id] = 'delivery', localized_text('game.work_decisions.3')
                else:
                    view = self.engineering_view(job)
                    if view['acceptance_block']:
                        continue
                    if view['can_rework']:
                        decisions[job_id] = 'rework', localized_text('game.work_decisions.4')
                        continue
                    if view['awaiting_trial_crew']:
                        decisions[job_id] = 'trial_crew', self.trial_crew_blocker(job, view['trial_crew'])
                        continue
                    hint = (
                        localized_text('acceptance.schedule')
                        if self.trial_required(job)
                        else localized_text('game.work_decisions.5')
                    )
                    decisions[job_id] = 'survey', hint
                continue
            if any(quote['enabled'] for quote in self.paint_outsource_quotes(job)):
                decisions[job_id] = 'outsource', localized_text('outsource.decision')
                continue
            operation = crane.get(job_id)
            mega_hull_check = self.mega_hull_check_pending(job)
            if mega_hull_check or (operation and operation['action'] == 'launch'):
                hull = self.hull_status(job)
                state = hull['state']
                if state in ('ready', 'failed'):
                    if hull['appointment'] is not None:
                        action, text = (
                            ('hull', 'game.work_decisions.6')
                            if state == 'ready'
                            else ('hull_repair', 'game.work_decisions.7')
                        )
                        decisions[job_id] = action, localized_text(text)
                elif not mega_hull_check and state not in ('testing', 'repairing'):
                    if operation['ready']:
                        decisions[job_id] = 'launch', localized_text('game.work_decisions.8')
                    elif self._free_position('dock') is None:
                        decisions[job_id] = 'dock', localized_text('game.work_decisions.9')
                continue
            if planned.get(job_id, {}).get('wait_workshop'):
                decisions[job_id] = 'workshop', localized_text('game.work_decisions.10')
            elif job_id in planned and not job['workers'] and self.stage_needs(job):
                # Automatic crews start the stage once its materials are in stock.
                if self.stage_supply(job)[0]:
                    decisions[job_id] = 'materials', localized_text('game.work_decisions.12')
            elif not job['workers'] and not planned.get(job_id, {}).get('workers'):
                decisions[job_id] = 'crew', localized_text('game.work_decisions.11')
            elif self.stage_supply(job)[0]:
                decisions[job_id] = 'materials', localized_text('game.work_decisions.12')
            elif operation and operation['ready']:
                decisions[job_id] = 'engine', localized_text('game.work_decisions.13')
            elif self.workshop_waits_next_shift(job):
                decisions[job_id] = 'workshop', localized_text('game.work_decisions.14')
        return decisions
