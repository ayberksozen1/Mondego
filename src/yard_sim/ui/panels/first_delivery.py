"""First delivery screens and player actions."""

from functools import partial

from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p


class FirstDeliveryMenu:
    def guide_out_of_shifts(self, step):
        g = self.g
        if g.last_playable_day != g.day or not g._check_open():
            return False
        kind = step['kind']
        if kind in ('deliver', 'complete'):
            return False
        if kind == 'engineer':
            return bool(g.project_staffing_deadline_reason(g._job(step['identity'])))
        return True

    def guide_step_text(self, step, *, today=False):
        if self.guide_out_of_shifts(step):
            return localized_text('guide.last_day.title'), localized_text('guide.last_day.detail')
        kind = step['kind']
        title, detail = self.GUIDE_STEPS[kind]
        if kind == 'engineer':
            title = 'Assign a naval architect'
            if step['phase'] == 5:
                detail = localized_text('guide.context.effect.handover_architect')
            elif self.g.free_engineers():
                detail = 'The architect oversees construction and authorizes inspections.'
            else:
                detail = 'Hire a naval architect or release one from another project.'
        elif kind == 'crew':
            detail = (
                'The suggested crew can start next shift once the materials are ready.'
                if self.g.free_workers()
                else 'Open the crew list to find workers for this project.'
            )
        elif kind == 'launch':
            detail = 'Advance one day to use the booked crane slot. The hull moves to its berth if conditions allow.'
        elif kind == 'offer' and not today:
            detail = 'Review the quote. Signing books the worksite and adds the advance to yard cash.'
        elif today:
            alternate = {
                'offer': 'today.offer_check',
                'materials': 'today.materials_hint',
                'shipment': 'today.shipment_hint',
            }.get(kind)
            if alternate:
                detail = localized_text(alternate)
        return title, detail

    def _guide_action(self, step):
        g, h = self.g, self.h
        if self.guide_out_of_shifts(step):
            return localized_text('guide.last_day.review'), h.open_mode_status
        kind, jid = step['kind'], step['identity']
        if kind == 'engineer':
            if g.free_engineers() and not g.project_staffing_deadline_reason(g._job(jid)):
                return 'Assign naval architect', self.act(g.assign_engineer, jid)
            return 'Open ' + localized_text('engineer.ship'), self.open_guide_step
        if kind == 'crew':
            count = self.initial_project_crew(g._job(jid))
            if count:
                return f'Assign {count} worker{"s" if count != 1 else ""}', self.act(g.assign_workers, jid, count)
            return 'Manage crew', self.open_guide_step
        if kind in ('hull_check', 'hull_repair'):
            job = g._job(jid)
            caption, action, enabled = self.hull_next_action(job, g.hull_status(job), compact=True)
            if enabled:
                return caption, action
        if kind in self.GUIDE_ADVANCE_STEPS and not g.operation_stop_reason():
            advance = h.app.advance_canoe_guide if h.app.canoe_guide_subject(step) else h.next_day
            return f'Advance to day {g.day + 1}', advance
        return self.GUIDE_BUTTONS.get(kind, localized_text('tutorial.open_step')), self.open_guide_step

    def guide_step_action(self, step):
        caption, _ = self._guide_action(step)
        return caption, partial(
            self._activate_guide_choice, self.g, self.g.day, step['kind'], step['identity'], caption
        )

    def _activate_guide_choice(self, game, day, kind, jid, shown_caption, manual=False):
        # Today, Help and the harbor use this same choice. A queued click must
        # never staff a different contract or advance a newly opened session.
        if (
            self.g is not game
            or game.day != day
            or self.h.modal
            or (game.first_delivery_guide_paused and kind != 'complete')
        ):
            return None
        step = game.first_delivery_step()
        if (step['kind'], step['identity']) != (kind, jid):
            return None
        caption, action = self._guide_action(step)
        if caption == shown_caption:
            return self.open_guide_step() if manual else action()
        return None

    def guide_step_progress(self, step):
        phase = min(step['phase'], len(self.GUIDE_PHASES) - 1)
        name = (
            localized_text('guide.ui.launch_phase')
            if phase == 3 and step.get('vessel_type') == 'canoe_3'
            else self.GUIDE_PHASES[phase]
        )
        return localized_text('guide.progress').format(step=phase + 1, total=len(self.GUIDE_PHASES), name=name)

    def guide_step_status(self, step, context):
        if context['status']:
            return context['status']
        detail = step['detail']
        if type(detail) is int:
            return localized_text('menus.guide.detail_text.format.1').format(day=detail) if detail else ''
        return detail

    def open_guide_step(self):
        g, h = self.g, self.h
        if h.modal:
            return
        step = g.first_delivery_step()
        kind, identity = step['kind'], step['identity']
        if g.first_delivery_guide_paused and kind != 'complete':
            return
        self.guide_return_view = h._current_menu_view()
        self.guide_history_anchor = h.interrupted_view or self.guide_return_view
        if kind in ('offer', 'market'):
            self.open_offer_details(identity)
        elif kind == 'design':
            h.open('contracts')
        elif kind == 'complete':
            self.open_delivery_summary(identity)
        elif kind == 'engineer':
            self.open_naval_architects(identity)
        elif kind == 'crew' and not g.free_workers():
            self.open_yard_staff(identity)
        elif kind == 'trial_crew':
            self.open_trial_crew(identity)
        elif kind == 'project_specialist':
            self.open_project_specialists(identity)
        elif kind == 'outsource_wait':
            self.open_outsource_options(identity)
        elif kind == 'capacity':
            h.open('facilities', self.CAPACITY_SECTION, show_mega_yard=False, capacity_focus=None)
        elif kind == 'dock':
            h.open('facilities', 1)
        elif kind == 'fire':
            h.open_crises()
        elif kind == 'strike':
            self.show_wages()
        elif kind == 'closed':
            h.open_finances()
        elif kind == 'regulator':
            h.open('security', 2)
        elif kind == 'quality_audit':
            self.open_stage_quality(identity)
        elif kind in ('crane_wait', 'engine'):
            self.open_crane_shift(identity)
        elif kind == 'shipment' and (freight := g.stage_freight_bottleneck(g._job(identity))):
            self.open_today_freight(identity, freight['shipment_id'])
        else:
            section = {
                'materials': 1,
                'shipment': 1,
                'drawing': 2,
                'drawing_wait': 2,
                'trial': 2,
                'trial_wait': 2,
                'survey': 2,
                'survey_wait': 2,
                'rework': 2,
                'rework_wait': 2,
                'intermediate_inspection': 5,
                'refit_survey': 6,
                'refit_transfer': 6,
            }.get(kind, 0)
            h.open(
                'production',
                section,
                on_open=partial(self.select_job, identity),
                project_decision_id=None,
                delivery_discussion=None,
                combined_plan_pick=None,
                show_repair_kit=section == 1,
                show_report=kind == 'rework',
                show_intermediate_inspection=kind == 'intermediate_inspection',
            )

    def clear_guide_route(self):
        self.guide_return_view = self.guide_history_anchor = None

    def toggle_guide_pause(self, paused):
        self.g.first_delivery_guide_paused = paused
        self.guide_why_open = False
        self.clear_guide_route()
        self.h.refresh()

    def toggle_guide_why(self):
        self.guide_why_open = not self.guide_why_open
        self.h.refresh()

    def return_to_first_delivery_guide(self):
        h = self.h
        origin = self.guide_return_view
        self.clear_guide_route()
        if origin is None:
            return
        for index in range(len(h.navigation_history) - 1, -1, -1):
            if h.navigation_history[index] == origin:
                del h.navigation_history[index + 1 :]
                h.interrupted_view = None
                h.back()
                return
        tab, section, fields = h._restore_menu(origin)
        h.open(tab, section, returning_to_menu=True, **fields)

    def guide_shortcut(self):
        h = self.h
        if h.modal or self.guide_return_view is None:
            return
        current = (h.tab, self.section_positions.get(h.tab, 0))
        anchor = self.guide_history_anchor
        in_branch = anchor == h.interrupted_view or anchor in h.navigation_history
        if current == self.guide_return_view[:2] or not in_branch:
            self.clear_guide_route()
            return
        step = self.g.first_delivery_step()
        notice_visible = h.message and h.app.elapsed < h.message_until
        x, y, width, height = 18, 157 if notice_visible else 85, 220, 83
        h.hot.append((x, y, width, height))
        h.rect(x, y, width, height, p.BASE + 'F5')
        stage = min(len(self.GUIDE_PHASES), step['phase'] + 1)
        caption = localized_text('tutorial.step_counter').format(step=stage, total=len(self.GUIDE_PHASES))
        h.fit_label(x + 10, y + 7, width - 20, caption, 13, self.accent_color, True)
        title, _ = self.guide_step_text(step)
        h.fit_label(x + 10, y + 30, width - 20, title, 13, self.foreground_color)
        h.button(
            x + 9,
            y + 48,
            width - 18,
            27,
            localized_text('tutorial.back_to_guide'),
            self.return_to_first_delivery_guide,
            'nav',
        )

    def first_delivery_guide(self, *, in_help=False):
        h = self.h
        step = self.g.first_delivery_step()
        kind = step['kind']
        top = 53 if in_help else 12
        if self.g.first_delivery_guide_paused and kind != 'complete':
            self.project_name(top, localized_text('tutorial.paused'), 23)
            h.label(0, top + 45, localized_text('tutorial.paused_detail'), 16, self.muted_color, wrap=430)
            h.button(
                0,
                top + 100,
                254,
                40,
                localized_text('tutorial.resume'),
                partial(self.toggle_guide_pause, False),
                'primary',
            )
            h.label(0, top + 156, localized_text('tutorial.follow_hint'), 13, self.muted_color, wrap=430)
            return

        title, instruction = self.guide_step_text(step)
        context = self.g.first_delivery_context(step)
        status = '' if kind == 'complete' else self.guide_step_status(step, context)
        effect = context['effect'] if context['effect'] != instruction else ''
        if kind in ('offer', 'engineer', 'crew', 'launch') and not self.guide_out_of_shifts(step):
            effect = ''  # These short instructions already include the consequence.
        background = h.rect(0, top, 440, 1, self.background_color)
        stripe = h.rect(0, top, 3, 1, self.accent_color)
        progress = localized_text('menus.guide.heading.3') if kind == 'complete' else self.guide_step_progress(step)
        h.fit_label(14, top + 11, 412, progress, 14, self.accent_color, True)
        self.guide_bar(14, top + 34, 412, step['phase'])
        phase_names = list(self.GUIDE_PHASES)
        if step.get('vessel_type') == 'canoe_3':
            phase_names[3] = localized_text('guide.ui.launch_phase')
        segment = 415 / len(phase_names)
        for index, name in enumerate(phase_names):
            tone = self.foreground_color if index == step['phase'] else self.muted_color
            h.fit_label(14 + segment * index, top + 40, segment - 4, name, 12, tone, index == step['phase'], minimum=11)
        h.fit_label(14, top + 65, 412, title, 23, self.foreground_color, True)
        y = top + 100
        worksite = kind != 'complete' and h.app.canoe_guide_subject(step)
        if step['name']:
            h.fit_label(14, y + 3, 276 if worksite else 412, step['name'], 15, self.foreground_color, True)
            if worksite:
                h.button(
                    300,
                    y - 2,
                    126,
                    29,
                    localized_text('guide.ui.worksite'),
                    h.app.show_canoe_guide_worksite,
                    'nav',
                    not h.modal,
                )
            y += 33 if worksite else 28
        if status:
            tone = self.foreground_color if context['status'] else self.warning_color
            y = self.guide_paragraph(y, status, tone, bold=True)
        if instruction != status:
            y = self.guide_paragraph(y, instruction, self.muted_color)

        y += 7
        caption, callback = self.guide_step_action(step)
        secondary = None
        if kind == 'engineer' and caption == 'Assign naval architect':
            secondary = localized_text('engineer.ship') + ' ›'
        elif kind == 'crew' and not self.guide_out_of_shifts(step) and self.g.free_workers():
            secondary = 'View project'
        elif kind == 'launch' and not self.guide_out_of_shifts(step):
            secondary = 'Launch plan'
        elif kind == 'engine' and not self.guide_out_of_shifts(step):
            secondary = 'Crane plan'
        elif kind in ('hull_check', 'hull_repair') and not self.guide_out_of_shifts(step):
            review_label = self.GUIDE_BUTTONS[kind]
            if caption != review_label:
                secondary = review_label
        h.button(14, y, 246 if secondary else 412, 39, caption, callback, 'primary', not h.modal)
        if secondary:
            review = partial(self._activate_guide_choice, self.g, self.g.day, kind, step['identity'], caption, True)
            h.button(268, y, 158, 39, secondary, review, 'nav', not h.modal)
        card_height = y + 51 - top
        background.setSz(card_height)
        stripe.setSz(card_height)
        bottom = top + card_height + 12
        if kind == 'offer' and not self.guide_out_of_shifts(step):
            bottom = self.first_contract_snapshot(step['identity'], bottom)
        elif kind == 'complete':
            self.first_delivery_snapshot(step['identity'], bottom)
            return
        if effect:
            why = 'guide.ui.hide_why' if self.guide_why_open else 'guide.ui.why'
            h.button(
                0,
                bottom,
                105,
                31,
                localized_text(why),
                self.toggle_guide_why,
                'selected' if self.guide_why_open else 'nav',
                not h.modal,
            )
        h.button(
            325,
            bottom,
            115,
            31,
            localized_text('tutorial.skip'),
            partial(self.toggle_guide_pause, True),
            'nav',
            not h.modal,
        )
        if effect and self.guide_why_open:
            self.guide_paragraph(bottom + 42, effect, self.muted_color)

    def guide_paragraph(self, y, text, color, *, bold=False):
        label = self.h.label(14, y, text, 14, color, bold, wrap=412)
        return y + max(1, label.node().getNumRows()) * label.getSz() * 1.16 + 5

    def first_contract_snapshot(self, offer_id, y):
        g, h = self.g, self.h
        plan = g.offer_readiness(offer_id)
        if plan is None:
            return y
        offer = plan['offer']
        advance = g.billing_terms(offer)['advance']
        y = self.guide_financial_metrics(
            y, ('Estimated project margin', plan['profit']), ('Advance on signing', advance)
        )
        needs = g.stage_materials(offer, 2 if offer.get('refit') else 0)
        shortages = [(key, gap) for key, quantity in needs.items() if (gap := quantity - g.stock_available(key)) > 0]
        if len(shortages) == 1:
            key, quantity = shortages[0]
            material = RESOURCE_INFO[key]
            readiness = f'Short {self.numeric_text(quantity)} {material["unit"]} of {material["label"]}'
        elif shortages:
            readiness = f'{len(shortages)} materials short'
        else:
            readiness = 'Ready' if needs else 'No materials required'
        h.fit_label(
            0,
            y,
            440,
            f'First-stage stock · {readiness}',
            13,
            self.warning_color if shortages else self.positive_color,
            True,
        )
        return y + 20

    def first_delivery_snapshot(self, job_id, y):
        g, h = self.g, self.h
        job = next((job for job in g.completed if job['id'] == job_id), None)
        if job is None:
            return y
        review = g.first_delivery_review(job)
        dates = f'Delivered day {review["delivery"]} · Due day {job["due"]}'
        if plan := job.get('signed_projection'):
            dates = f'Plan day {plan["delivery_day"]} · {dates}'
        h.fit_label(0, y, 440, dates, 14, self.foreground_color, True)
        y = self.guide_financial_metrics(
            y + 23, ('Project margin at delivery', review['margin']), ('Change in yard cash', review['cash_change'])
        )
        invoice = job.get('billing', {}).get('final')
        color = self.muted_color
        if invoice is None:
            payment = 'Final invoice · No archived record'
        elif invoice['paid_day']:
            payment = (
                f'Final invoice · {self.format_euros(0, 2)} outstanding · '
                f'Due day {invoice["due"]} · Paid day {invoice["paid_day"]}'
            )
            color = self.positive_color
        else:
            overdue = invoice['due'] < g.day
            status = 'overdue' if overdue else 'outstanding'
            payment = f'Final invoice · {self.format_euros(invoice["amount"], 2)} {status} · Due day {invoice["due"]}'
            color = self.warning_color if overdue else self.foreground_color
        h.fit_label(0, y, 440, payment, 13, color, True)
        if review['cash_change'] is None:
            note = 'Opening balances unavailable for this delivery.'
        else:
            note = f'Opening cash on days {review["signing"]} and {review["delivery"]} includes yard costs.'
        h.fit_label(0, y + 21, 440, note, 12, self.muted_color)
        if action := self.next_contract_action(browse=True):
            caption, open_plan = action
            h.button(0, y + 42, 440, 36, caption, open_plan, 'primary', not h.modal)
            return y + 78
        return y + 42

    def next_contract_action(self, *, browse=False):
        g = self.g
        if g.contract_signing_blocker():
            return None
        offer = g._live_offer(self.current_offer) or next(
            (row for row in g.ordered_offers() if row['expires'] >= g.day), None
        )
        if offer is not None:
            return localized_text('today.plan_contracts'), partial(self.open_offer_portfolio, offer['id'])
        if browse:
            return localized_text('menus.today.button.1'), self.open_offer_details
        return None

    def guide_financial_metrics(self, y, left, right):
        h = self.h
        for x, (label, amount) in zip((0, 224), (left, right)):
            h.rect(x, y, 216, 40, self.background_color)
            h.fit_label(x + 8, y + 3, 200, label, 12, self.muted_color, True)
            color = self.coral if amount is not None and amount < 0 else self.foreground_color
            h.fit_label(
                x + 8, y + 19, 200, self.format_euros(amount, 2) if amount is not None else '—', 15, color, True
            )
        return y + 46

    def first_delivery_guide_active(self):
        g = self.g
        return not g.first_delivery_guide_paused and not g.completed and g._check_open() and not g.session_finished

    def visible_today_actions(self, step=None, *, limit=3):
        status = self.h.mode_snapshot
        if status['state'] != 'playing':
            return [
                dict(
                    kind='mode_result',
                    title=self.h._mode_result_title(status),
                    detail=self.h._mode_result_detail(status),
                    hint='',
                    critical=status['state'] == 'lost',
                )
            ]
        actions = self.g.today_actions(limit=None if step else limit)
        if step is None:
            return actions
        equivalents = {'deliver': 'delivery', 'hull_check': 'hull', 'shipment': 'supply_wait', 'trial': 'survey'}
        kind = equivalents.get(step['kind'], step['kind'])
        return [
            action
            for action in actions
            if action['critical']
            or action.get('shipment_id')
            or (action['job_id'], action['kind']) != (step['identity'], kind)
        ][:limit]

    def guide_bar(self, x, y, width, phase):
        gap = 3
        segment = (width - (len(self.GUIDE_PHASES) - 1) * gap) / len(self.GUIDE_PHASES)
        for index in range(len(self.GUIDE_PHASES)):
            color = self.positive_color if index < phase else self.accent_color if index == phase else self.line_row
            self.h.rect(x + index * (segment + gap), y, segment, 3, color)

    def today_guide_card(self, step, action, y):
        h = self.h
        kind = step['kind']
        title, description = self.guide_step_text(step, today=True)
        live = self.g.first_delivery_context(step)
        context = self.guide_step_status(step, live) or step['name']
        if not live['status'] and action and kind in ('materials', 'shipment'):
            detail, hint = h._today_evidence(action)
            context = (hint or context) if kind == 'materials' else detail

        urgent = bool(action and action['critical'])
        if urgent and action.get('urgency'):
            context = h.with_urgency(action, context, 302)
        tone = self.warning_color if urgent else self.accent_color
        surface = h.rect(0, y, 440, 1, p.PAPER)
        edge = h.rect(0, y, 3, 1, tone)
        h.fit_label(14, y + 11, 199, 'First delivery', 16, tone, True)
        h.fit_label(244, y + 13, 181, self.guide_step_progress(step), 13, self.muted_color, True)
        self.guide_bar(14, y + 37, 412, step['phase'])
        vessel = step.get('vessel_type')
        if vessel:
            h.art(14, y + 49, 99, 55, 'vessel', vessel)
        else:
            h.icon('today', 42, y + 60, tone, 32)
        h.fit_label(124, y + 51, 302, step['name'] or 'Shipyard', 17, self.foreground_color, True)
        if context and context != step['name']:
            h.fit_label(124, y + 78, 302, context, 13, self.muted_color)
        h.fit_label(14, y + 115, 412, title, 21, self.foreground_color, True)
        actions_y = max(y + 174, self.guide_paragraph(y + 145, description, self.muted_color) + 2)
        caption, callback = self.guide_step_action(step)
        link = h.button(14, actions_y, 238, 33, caption, callback, 'gold' if urgent else 'primary')
        h.button(260, actions_y, 166, 33, localized_text('menus.today_guide.button.1'), partial(h.open, 'guide'), 'nav')
        h.explain_button(link, '\n'.join(part for part in (step['name'], context, live['effect']) if part))
        bottom = actions_y + 45
        surface.setSz(bottom - y)
        edge.setSz(bottom - y)
        return bottom
