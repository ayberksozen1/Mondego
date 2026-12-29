"""The guided first delivery: the step guide, the starter offer and its material
checks.
"""

from yard_sim.catalogs.contracts import MARKET_TENDERS
from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.presentation.labels import format_number, unit_label
from yard_sim.resources import localized_text


class FirstDeliveryOperations:
    """`Game` mixin for the guided first delivery."""

    def first_delivery_review(self, job):
        """Compare delivery margin with the yard's opening cash balances."""
        signing, delivery = job['accepted_day'], job['delivered_day']
        balances = {row['day']: row['cash'] for row in self.history if row['day'] in (signing, delivery)}
        cash_change = round(balances[delivery] - balances[signing], 2) if len(balances) == 2 else None
        return dict(
            margin=self.delivery_budget_report(job)['actual'],
            cash_change=cash_change,
            signing=signing,
            delivery=delivery,
        )

    def first_delivery_context(self, step=None):
        """Describe the current guide action without reserving money, supplies or staff."""
        step = self.first_delivery_step() if step is None else step
        kind, ident, detail = (step[key] for key in ('kind', 'identity', 'detail'))

        def guide_text(key, **values):
            return localized_text(f'guide.context.{key}').format(**values)

        def context(status='', effect=''):
            return dict(status=status, effect=guide_text(f'effect.{effect}') if effect else '')

        def amount(value):
            return format_number(value, 0 if int(value) == value else 2)

        def material_list(quantities):
            items = list(quantities.items())
            labels = [
                f'{amount(qty)} {unit_label(RESOURCE_INFO[key]["unit"], qty)} {RESOURCE_INFO[key]["label"]}'
                for key, qty in items[:2]
            ]
            if len(items) > 2:
                labels.append(guide_text('more_materials', count=len(items) - 2))
            return ' · '.join(labels)

        if kind == 'offer':
            offer = self._live_offer(ident)
            return (
                context(guide_text('offer', price=amount(offer['price']), day=offer['due']), 'offer')
                if offer
                else context()
            )
        if kind == 'complete':
            job = next((row for row in self.completed if row['id'] == ident), None)
            if job is None:
                return context()
            invoice = job['billing']['final']
            status = (
                guide_text('invoice_due', price=amount(invoice['amount']), day=invoice['due'])
                if invoice and not invoice['paid_day']
                else guide_text('delivered', day=job['delivered_day'])
            )
            return context(status, 'complete')
        if kind in ('fire', 'strike', 'closed', 'regulator'):
            return context(str(detail), 'shutdown')
        job = self._job(ident)
        if job is None:
            return context()
        staffing_handover = kind == 'engineer' and job['status'] == 'ready' and self.spec_can_deliver(job)
        if kind != 'deliver' and not staffing_handover:
            if stopped := self.operation_stop_reason():
                return context(stopped, 'shutdown')
            if not self.arrival_within_session(self.day + 1):
                return context(guide_text('deadline', day=self.last_playable_day), 'deadline')
        if kind == 'engineer':
            effect = 'handover_architect' if staffing_handover else 'architect'
            return context(guide_text('architect', count=self.free_engineers()), effect)
        if kind == 'crew':
            staff = dict(assigned=job['workers'], available=self.free_workers())
            if job['type'] == 'canoe_3' and not job.get('refit'):
                staff['suggested'] = self.hull_crew_limit(job['type'])
            return context(guide_text('canoe_crew' if 'suggested' in staff else 'crew', **staff), 'crew')
        if kind in ('build', 'canoe_paddle', 'canoe_coat', 'outfit'):
            blocker = self.project_blocker(job, crane_queue=())
            if blocker['waiting']:
                reason = blocker['kind']
                effect = reason if reason in ('attendance', 'deferred', 'workshop') else 'production_blocked'
                return context(blocker['text'], effect)
            stages = self.project_stages(job)
            if job['stage'] < len(stages):
                materials = self.stage_materials(job, stages[job['stage']])
                canoe = job['type'] == 'canoe_3'
                status_key = 'canoe_build' if canoe and kind == 'build' else 'stage_materials'
                status = guide_text(status_key, materials=material_list(materials)) if materials else ''
                return context(status, 'canoe_work' if canoe else 'production')
        if kind in ('materials', 'shipment'):
            missing, arrival = self.stage_supply(job)
            if missing:
                return context(guide_text('shortage', materials=material_list(missing)), 'materials')
            if arrival:
                return context(guide_text('shipping', day=arrival), 'shipment')
        if kind in ('hull_check', 'hull_repair', 'survey', 'trial', 'rework', 'drawing'):
            if kind in ('hull_check', 'hull_repair'):
                view = self.hull_status(job)
                fee = view['repair_cost' if kind == 'hull_repair' else 'inspection_cost']
                day, reason = view['appointment'], view['deadline_reason']
            elif kind == 'drawing':
                view = self.drawing_status(job)
                if view is None:
                    return context()
                fee, day, reason = view['fee'], self.day + 1, view['deadline_reason']
            else:
                view = self.engineering_view(job)
                if kind == 'rework':
                    status = guide_text('rework', price=amount(view['rework_cost']), days=view['rework_days'])
                    return context(view['acceptance_block'] or status, kind)
                fee = view['acceptance_fee']
                day, reason = view['acceptance_day'], view['acceptance_block']
            status = (
                guide_text('appointment', price=amount(fee), day=day) if day else guide_text('fee', price=amount(fee))
            )
            return context(reason or status, kind)
        if kind in ('hull_wait', 'survey_wait', 'trial_wait', 'rework_wait', 'drawing_wait') and type(detail) is int:
            return context(guide_text('scheduled', day=detail), 'appointment_wait')
        if kind == 'launch':
            berth = self._free_position('dock')
            status = (
                guide_text('launch', day=self.day + 1, slot=detail, berth=berth + 1)
                if berth is not None
                else str(detail)
            )
            return context(status, 'launch')
        if kind == 'engine':
            return context(guide_text('engine_slot', day=self.day + 1, slot=detail))
        if kind == 'auto_crew':
            return context(localized_text('guide.auto_crew_status').format(day=self.day + 1))
        if kind == 'auto_specialists':
            return context(localized_text('guide.auto_specialists_status').format(day=self.day + 1))
        if kind in ('dock', 'crane_wait', 'trial_crew', 'project_specialist'):
            return context(str(detail), kind)
        if kind == 'deliver':
            payment = self.handover_invoice_amounts(job)['payment']
            return context(guide_text('handover', price=amount(payment)), 'deliver')
        return context()

    @staticmethod
    def _guide_step(kind, phase, contract=None, detail=''):
        return dict(
            kind=kind,
            phase=phase,
            identity=contract['id'] if contract else None,
            name=contract['name'] if contract else '',
            detail=detail,
            vessel_type=contract['type'] if contract else None,
        )

    def starter_offer_step(self):
        "Suggest the easiest open contract that fits an empty yard, or say why none can start."
        step = self._guide_step
        live = [offer for offer in self.offers if offer['expires'] >= self.day]
        eligible = []
        market_access = False
        fits = False
        for offer in live:
            kind, refit = offer['type'], offer.get('refit', False)
            tender = offer.get('tender_program')
            if self.naval_gate(kind, refit=refit) or (
                tender and self.reputation < MARKET_TENDERS[tender]['reputation']
            ):
                continue
            market_access = True
            if self.hull_fits(kind, refit=refit):
                fits = True
                if self._offer_start_bay(kind, refit=refit) is not None:
                    eligible.append(offer)
        if not eligible:
            return step('capacity' if market_access and not fits else 'market', 0)

        def starter_priority(offer):
            refit = offer.get('refit', False)
            boat = BOAT_TYPES[offer['type']]
            # Never suggest a contract that is late even in the best case while another one fits.
            slack = self._project_offer(dict(offer))['slack']
            late = slack is None or slack < 0
            return (
                refit,
                late,
                boat['length'] > 8,
                self.starter_material_shortage(offer),
                boat['duration'],
                offer['price'],
                offer['id'],
            )

        return step('offer', 0, min(eligible, key=starter_priority))

    def starter_material_shortage(self, offer):
        "True when the first construction stage of an offer needs more material than the yard holds."
        material = self.stage_materials(offer, 2 if offer.get('refit', False) else 0)
        return any(self.stock_available(key) < qty for key, qty in material.items())

    def _guide_automatic_staffing(self, job, phase):
        """Under automatic crews, name what the project waits for instead of asking for staff."""
        if job['status'] != 'active' or not self.crew_automation_active():
            return None
        state = self._crew_dispatch_state(job)
        if state['manual_engineer'] or state['manual_crew']:
            return None
        step = self._guide_step
        wait = self._automatic_crew_wait(job)
        if wait and wait['kind'] in ('materials', 'shipment'):
            missing, arrival = self.stage_supply(job)
            if missing:
                return step('materials', phase, job, ', '.join(RESOURCE_INFO[key]['label'] for key in missing))
            return step('shipment', phase, job, arrival or '')
        if wait and wait['kind'] == 'project_specialist':
            return step('project_specialist', phase, job, wait['text'])
        if wait and self._crane_action(job) == 'launch':
            return self._guide_launch_hold(job, phase) or step('crane_wait', phase, job, wait['text'])
        if self.automatic_staffing_next_shift(job):
            return step('auto_crew', phase if phase > 2 else 1, job)
        return None

    def _guide_launch_hold(self, job, phase):
        """The guide step for a launch that waits for its hull check or a free berth, if any."""
        step = self._guide_step
        if not self.hull_clearance(job):
            kind = {
                'ready': 'hull_check',
                'failed': 'hull_repair',
                'testing': 'hull_wait',
                'repairing': 'hull_wait',
            }.get(self.hull_status(job)['state'], 'build')
            painted = (
                localized_text('canoe.guide.painted')
                if kind == 'hull_check' and self.land_launch_stage(job) == 3
                else ''
            )
            return step(kind, phase, job, self.hull_status(job)['due'] or painted)
        if self._free_position('dock') is None:
            return step('dock', phase, job)
        return None

    def first_delivery_step(self):
        "Choose the next guide step from current contracts and yard state."
        step = self._guide_step

        if self.completed:
            first = min(self.completed, key=lambda job: (job['delivered_day'], job['id']))
            return step('complete', 6, first)
        if not self._check_open():
            reason = 'regulator' if self.inspection['closed'] else 'closed'
            return step(reason, 0, detail=self.operation_stop_reason())
        if not self.jobs:
            if designs := self.designs_in_progress():
                # The signed contract is in design and procurement; it takes a berth on its own.
                first = min(designs, key=lambda entry: (entry['design_until'], entry['job']['id']))
                return step('design', 0, first['job'], first['design_until'])
            return self.starter_offer_step()

        # A first handover can happen today even if an older contract is still on the slipway.
        projects = [job for job in self.jobs if not self.handover_blocker(job)]
        if not projects and not self.has_next_playable_shift():
            projects = [job for job in self.jobs if job['status'] == 'ready' and self.spec_can_deliver(job)]
        projects = projects or self.jobs
        job = min(projects, key=lambda item: (item['accepted_day'], item['id']))
        can_deliver = job['status'] == 'ready' and self.spec_can_deliver(job)
        if job['status'] == 'ready':
            phase = 5 if can_deliver else 4
        elif job['location'] == 'slipway' and self.land_launch_stage(job) == 3 and job['stage'] >= 3:
            phase = 3
        elif job['stage'] == 0 or job['location'] in ('slipway', 'drydock'):
            phase = 2
        else:
            phase = 3
        stopped = self.operation_stop_reason()
        if stopped:
            fire = self.fire_days_remaining()
            if job['status'] != 'ready' or (fire and not can_deliver):
                return step('fire' if fire else 'strike', phase, job, stopped)
        if self.paint_outsource_pending(job):
            return step('outsource_wait', phase, job, self.paint_outsource_status(job))
        if decision := self.refit_scope_decision(job):
            return step('refit_survey', phase, job, decision)
        if not self.project_engineering_staffed(job):
            if automatic := self._guide_automatic_staffing(job, phase):
                return automatic
            return step('engineer', phase if phase > 2 else 1, job)
        if self.drawing_blocker(job):
            day = job['production_drawing']['review_day']
            return step('drawing_wait' if day else 'drawing', phase, job, day or '')

        if survey := self.refit_survey_blocker(job):
            if job['refit_survey']['state'] == 'waiting' and not job['workers']:
                return step('crew', 1, job)
            return step('refit_survey', phase, job, survey)
        if movement := self.refit_movement_blocker(job):
            return step('refit_transfer', phase, job, movement)
        if self.mega_float_out_pending(job):
            return step('float_out', 3, job, self.mega_float_out_text(self.mega_float_out_plan(job)))
        if job['status'] == 'ready':
            if quality := self.acceptance_quality_block(job):
                return step('quality_audit', phase, job, quality)
            if can_deliver:
                return step('deliver', phase, job)
            engineering = job['engineering']
            if engineering['survey_due']:
                kind = 'trial_wait' if self.trial_required(job) else 'survey_wait'
                return step(kind, phase, job, engineering['survey_due'])
            if engineering['rework_until'] > self.day:
                return step('rework_wait', phase, job, engineering['rework_until'])
            view = self.engineering_view(job)
            if view['can_rework']:
                return step('rework', phase, job)
            if view['awaiting_trial_crew']:
                return step('trial_crew', phase, job, self.trial_crew_blocker(job, view['trial_crew']))
            return step('trial' if self.trial_required(job) else 'survey', phase, job)

        action = self._crane_action(job)
        if self.mega_hull_check_pending(job):
            hull = self.hull_status(job)
            if hull['state'] != 'passed':
                kind = {
                    'ready': 'hull_check',
                    'failed': 'hull_repair',
                    'testing': 'hull_wait',
                    'repairing': 'hull_wait',
                }.get(hull['state'], 'build')
                return step(kind, phase, job, hull['due'] or '')
            return step('build', phase, job, self.mega_float_out_text(self.mega_float_out_plan(job)))
        if needed := self._project_specialist_blocker(job):
            if self.automatic_specialists_next_shift(job):
                return step('auto_specialists', phase, job)
            return step('project_specialist', phase, job, needed)
        if self._intermediate_stops(job):
            return step('intermediate_inspection', phase, job)
        if action == 'launch':
            if hold := self._guide_launch_hold(job, phase):
                return hold
        elif not job['workers']:
            if automatic := self._guide_automatic_staffing(job, phase):
                return automatic
            return step('crew', phase if phase > 2 else 1, job)
        elif self.stage_needs(job):
            missing, arrival = self.stage_supply(job)
            if missing:
                return step('materials', phase, job, ', '.join(RESOURCE_INFO[key]['label'] for key in missing))
            return step('shipment', phase, job, arrival or '')

        if action:
            crane = next((row for row in self.crane_queue() if row['job_id'] == job['id']), None)
            if crane and crane['start_hour'] is not None:
                return step(action, phase, job, f'{crane["start_hour"]:02d}:00–{crane["end_hour"]:02d}:00')
            return step('crane_wait', phase, job, crane['reason'] if crane else '')
        if job['location'] == 'slipway' and self.land_launch_stage(job) == 3:
            canoe_work = {1: 'canoe_paddle', 2: 'canoe_coat'}.get(job['stage'])
            if canoe_work:
                return step(canoe_work, phase, job)
            return step('build', phase, job, localized_text('canoe.guide.before_launch'))
        return step('build' if phase == 2 else 'outfit', phase, job)
