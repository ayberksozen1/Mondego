"""Project decisions screens and player actions."""

from functools import partial

from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.policies import SHIFTS
from yard_sim.presentation.labels import format_number, unit_label
from yard_sim.resources import localized_text


class ProjectDecisionsMenu:
    def open_project_decision(self, jid):
        self.h.app.auto = False
        self.h.open('production', 0, project_decision_id=jid, delivery_discussion=None, combined_plan_pick=None)

    def open_delivery_discussion(self, job_id, confirming=False):
        self.h.app.auto = False
        self.h.open(
            'production',
            0,
            project_decision_id=job_id,
            delivery_discussion=(job_id, confirming),
            combined_plan_pick=None,
        )

    def project_decision_panel(self, job):
        g, h = self.g, self.h
        jid = job['id']
        comparison = self._planning_preview(
            self._planning_preview_cache(), ('decision_card', jid), partial(g.project_decision_card, jid)
        )
        status = comparison['status']
        self.heading_row(155, localized_text('decision.title'))
        if any(g.project_staffing(job)['remaining'].values()):
            h.button(
                253,
                148,
                187,
                26,
                localized_text('staff.active_link'),
                partial(self.open_project_specialists, jid),
                'nav',
            )
        h.fit_label(
            0, 177, 440, status['text'], 18, self.warning_color if status['waiting'] else self.foreground_color, True
        )
        baseline = comparison['options'][-1]
        delivery, due = baseline['delivery'], comparison['due']
        at_risk = delivery > due if delivery is not None else due - g.day <= 7 or status['kind'] == 'shipment'
        current = (
            self.impact_date(delivery)
            if delivery is None
            else localized_text('impact.current_estimate').format(date=self.impact_date(delivery))
        )
        h.fit_label(
            0,
            204,
            227 if job.get('delivery_extension') or at_risk else 440,
            localized_text('decision.due').format(day=due) + ' · ' + current,
            13,
            self.muted_color,
        )
        if job.get('delivery_extension') or at_risk:
            h.button(
                246, 198, 194, 25, localized_text('customer.open'), partial(self.open_delivery_discussion, jid), 'nav'
            )
        titles = {
            'materials': localized_text('decision.materials'),
            'freight': localized_text('decision.freight'),
            'postpone': localized_text('decision.postpone'),
            'resume': localized_text('decision.resume'),
            'wait': localized_text('decision.wait'),
        }
        compact = len(comparison['options']) > 3
        step, height = (55, 51) if compact else (73, 65)
        for index, row in enumerate(comparison['options']):
            y = 226 + index * step
            h.rect(0, y, 440, height, self.background_color)
            kind = row['kind']
            title = titles.get(kind)
            if kind == 'staff':
                template = (
                    localized_text('decision.hire_staff') if row['hires'] else localized_text('decision.assign_staff')
                )
                title = template.format(role=row['role_label'], count=row['count'])
            elif kind == 'rush':
                title = localized_text('decision.speed_up') if row['rush'] else localized_text('decision.speed_normal')
            h.fit_label(9, y + 5, 280, title, 15, self.foreground_color, True, minimum=10)
            cost = localized_text('decision.cost').format(cost=self.format_euros(row['fee'], 2))
            if row['daily']:
                cost += localized_text('decision.payroll').format(cost=self.format_euros(row['daily'], 2))
            elif kind == 'rush':
                delta = row['quality_delta']
                cost = localized_text('decision.speed_quality').format(
                    sign='−' if delta < 0 else '+', points=self.numeric_text(abs(delta), 1)
                )
                if row['days_saved'] is not None:
                    scope, days = localized_text('decision.speed_delivery'), row['days_saved']
                else:
                    scope, days = localized_text('decision.speed_phase'), row['phase_days_saved']
                if days is not None:
                    cost += localized_text('decision.speed_days').format(
                        scope=scope, sign='−' if days > 0 else '+', days=abs(days)
                    )
            h.fit_label(9, y + (20 if compact else 25), 281, cost, 12, self.muted_color, minimum=10)
            estimate = row['delivery']
            if not row['enabled'] and (reason := row.get('reason')):
                delivery = reason
            elif estimate is None:
                earliest = row['first_step'] or row['day']
                delivery = (
                    localized_text('decision.earliest').format(day=earliest)
                    if earliest is not None
                    else localized_text('decision.unknown')
                )
            elif row['late_days']:
                delivery = localized_text('decision.late').format(day=row['delivery'], delay=row['late_days'])
            else:
                delivery = localized_text('decision.on_time').format(day=row['delivery'])
            if kind != 'wait' and estimate is not None:
                delivery += ' · ' + self.impact_change(baseline['delivery'], estimate)
            risk_color = (
                self.coral
                if row['late_days']
                else self.warning_color
                if row['delivery'] is None
                else self.positive_color
            )
            h.fit_label(9, y + (35 if compact else 44), 281, delivery, 12, risk_color, minimum=10)
            if kind == 'wait':
                action = h.next_day
            elif kind == 'staff':
                action = self.act_with_impact(title, jid, g.apply_project_decision, jid, kind, row['role'])
            elif kind == 'freight':
                action = self.act_with_impact(title, jid, g.expedite_freight, jid, row['shipment'])
            elif kind == 'rush':
                action = self.act_with_impact(title, jid, g.set_rush, jid, row['rush'])
            elif kind == 'materials':
                action = self.act_with_impact(title, jid, g.buy_stage_materials, jid, row['order'])
            else:
                action = self.act_with_impact(title, jid, g.postpone_job, jid)
            if kind == 'staff':
                caption = localized_text('staff.hire_assign') if row['hires'] else localized_text('staff.assign_now')
            else:
                caption = localized_text('decision.advance') if kind == 'wait' else localized_text('decision.choose')
            before, after = baseline['portfolio'], row['portfolio']
            changed = (
                sum(before.get(ident) != after.get(ident) for ident in before if ident != jid)
                if kind != 'wait' and before is not None and after is not None
                else 0
            )
            button = h.button(
                301,
                y + (5 if changed else 8 if compact else 13),
                128,
                28 if changed else 35 if compact else 38,
                caption,
                action,
                'normal' if kind == 'wait' else 'primary',
                row['enabled'],
            )
            explanation = row.get('reason') or (localized_text('decision.unavailable') if not row['enabled'] else '')
            if changed:
                short = localized_text('impact.peer_count').format(count=changed)
                h.fit_label(303, y + 35, 124, short, 10, self.muted_color, True)
            if kind != 'wait' and row['enabled']:
                summary, peers = self.decision_impact_hint(jid, before, after)
                explanation = '\n'.join(line for line in (explanation, summary, peers) if line)
            if explanation:
                h.explain_button(button, explanation)
        h.fit_label(0, 449, 440, localized_text('decision.note'), 12, self.muted_color, minimum=10)
        h.button(0, 474, 122, 33, '‹ Back', h.back)
        h.button(131, 474, 150, 33, 'Combined Plan ›', partial(self.open_combined_plan, jid), 'nav')
        if status['kind'] != 'active':
            h.button(
                290, 474, 150, 33, localized_text('decision.details'), partial(self.open_project_blocker, jid, status)
            )

    def open_combined_plan(self, job_id):
        self.h.app.auto = False
        effective = self.g._shift_on(self.g.day + 1)
        choice = 'intensive' if effective != 'intensive' else 'normal'
        self.h.open(
            'production', 0, project_decision_id=job_id, delivery_discussion=None, combined_plan_pick=(job_id, choice)
        )

    def choose_combined_shift(self, job_id, key):
        self.combined_plan_pick = (job_id, key)
        self.h.refresh()

    def combined_plan_panel(self, job, shift):
        g, h = self.g, self.h
        ident = job['id']
        view = g.combined_plan_preview(ident, shift)
        self.heading_row(155, 'COMBINED PLAN')
        if view['has_next_shift']:
            current_name = SHIFTS[view['current_shift']]['label']
            h.fit_label(
                0, 176, 440, f'Temporarily change the next shift · Planned: {current_name}', 14, self.muted_color
            )
            for index, (key, record) in enumerate(SHIFTS.items()):
                if key == view['current_shift']:
                    continue
                h.button(
                    index * 147,
                    200,
                    140,
                    30,
                    record['label'],
                    partial(self.choose_combined_shift, job['id'], key),
                    'primary' if key == shift else 'nav',
                )
        else:
            blocked = g.operation_stop_reason() if not g._check_open() else localized_text('planning.no_next_shift')
            h.fit_label(0, 176, 440, blocked, 14, self.coral, True)
        quote = view['quote']
        if quote and quote['enabled']:
            resource = RESOURCE_INFO[quote['key']]['label']
            wait = (
                f'Day {quote["wait_day"]}'
                if g.arrival_within_session(quote['wait_day'])
                else localized_text('combined.after_deadline')
            )
            detail = f'{resource} · {wait} → Day {quote["priority_day"]} · {self.format_euros(quote["fee"], 2)}'
        else:
            detail = (quote and quote['reason_text']) or 'No shipment required by this stage is eligible for priority.'
        h.fit_label(0, 237, 440, detail, 13, self.muted_color, minimum=10)
        columns = (
            (0, 104, 'Scenario'),
            (105, 94, 'Delivery day'),
            (206, 110, 'Extra spend'),
            (322, 118, 'Lowest cash'),
        )
        for x, width, title in columns:
            h.fit_label(x, 258, width, title, 13, self.muted_color, True, minimum=10)
        names = ('Current plan', 'Freight only', 'Shift only', 'Both actions')
        for index, (name, title) in enumerate(zip(('current', 'freight', 'shift', 'both'), names)):
            y = 278 + index * 29
            row = view['rows'].get(name)
            h.rect(0, y, 440, 26, self.background_color)
            if row:
                date = str(row['delivery']) if row['delivery'] is not None else '—'
                change = row['delivery_change']
                if name != 'current' and change is not None:
                    date += f' ({change:+d})'
                cost = self.format_euros(row['extra_spend'], 2) if row['extra_spend'] is not None else '—'
                low = self.format_euros(row['cash_low'], 2)
                if row['cash_day'] < view['cash_through']:
                    low += '*'
            else:
                date = cost = low = '—'
            color = self.accent_color if name == 'both' and row else self.foreground_color
            for (x, width, _), value in zip(columns, (title, date, cost, low)):
                h.fit_label(x + 5, y + 5, width - 9, value, 13, color, True, minimum=10)
        tooltip = None
        if both := view['rows'].get('both'):
            estimate, tooltip = self.decision_impact_hint(
                ident, view['rows']['current']['portfolio'], both['portfolio']
            )
            h.fit_label(0, 402, 440, estimate, 13, self.foreground_color, True, minimum=10)
        through = view['cash_through']
        cash_note = (
            localized_text('combined.cash_today').format(day=through)
            if through == g.day
            else f'Cash through day {through} includes booked payments and receipts.'
        )
        if any(row['cash_day'] < through for row in view['rows'].values()):
            cash_note += ' * Forecast ended early.'
        h.fit_label(0, 426, 440, cash_note, 13, self.muted_color, minimum=10)
        delivery_note = (
            localized_text('combined.delivery_through').format(day=view['delivery_through'])
            if view['delivery_limited']
            else f'Delivery estimate covers {view["horizon"]} days. Weather, quality and demand can vary.'
        )
        h.fit_label(0, 447, 440, delivery_note, 12, self.muted_color, minimum=10)
        h.button(0, 474, 198, 33, '‹ Back to decisions', h.back)
        commit = self.act_with_impact(
            localized_text('combined.applied'),
            ident,
            g.apply_combined_plan,
            ident,
            shift,
            quote['shipment'] if quote else None,
            view['revision'],
            horizon=view['horizon'],
        )
        control = h.button(236, 474, 204, 33, 'Apply both actions', commit, 'primary', view['revision'] is not None)
        if tooltip:
            h.explain_button(control, tooltip)

    def delivery_discussion_panel(self, job, *, confirming=False):
        g, h = self.g, self.h
        view = g.delivery_delay_options(job['id'])
        if confirming and (proposal := view['proposal']) is not None:
            self.delivery_extension_confirmation(job, view, proposal)
            return
        self.heading_row(155, localized_text('customer.heading'))
        h.fit_label(214, 155, 226, job['customer_name'], 13, self.muted_color)

        def row(y, title, detail, color, action=None):
            h.rect(0, y, 440, 52, self.background_color)
            h.rect(0, y, 3, 52, color)
            h.fit_label(10, y + 6, 294 if action else 419, title, 15, self.foreground_color, True)
            h.fit_label(10, y + 28, 294 if action else 419, detail, 13, color, minimum=10)
            if action:
                caption, callback, enabled, reason = action
                button = h.button(313, y + 10, 118, 32, caption, callback, enabled=enabled)
                if reason:
                    h.explain_button(button, reason)

        current = self.delivery_discussion_detail(view['delivery'], view['penalty'])
        row(181, localized_text('customer.keep'), current, self.warning_color)
        if view['blocker']:
            h.fit_label(0, 238, 440, view['blocker'], 12, self.muted_color)

        freight = view['freight']
        if freight:
            fee = self.format_euros(freight['fee'], 2) if freight['fee'] is not None else '—'
            current = self.delivery_discussion_detail(freight['delivery'], freight['penalty'], freight['fee'])
            row(
                259,
                localized_text('customer.freight'),
                current,
                self.positive_color if freight['enabled'] else self.muted_color,
                (
                    localized_text('customer.expedite').format(fee=fee),
                    self.act_with_impact(
                        localized_text('customer.freight'),
                        job['id'],
                        g.expedite_freight,
                        job['id'],
                        freight['shipment'],
                    ),
                    freight['enabled'],
                    freight['reason_text'] or freight['blocker'],
                ),
            )
            if freight['reason_text']:
                h.fit_label(0, 316, 440, freight['reason_text'], 12, self.muted_color)
        else:
            row(259, localized_text('customer.freight'), localized_text('customer.no_freight'), self.muted_color)

        if proposal := view['proposal']:
            paid = proposal['fee'] if proposal['accepted'] else 0
            summary = self.delivery_discussion_detail(proposal['delivery'], proposal['penalty'], paid)
            row(
                337,
                localized_text('customer.proposal_day').format(day=proposal['day']),
                summary,
                self.positive_color if proposal['accepted'] and proposal['enabled'] else self.warning_color,
            )
        elif record := view['record']:
            outcome = (
                localized_text('customer.accepted').format(
                    day=record['proposed_due'], fee=format_number(record['fee'], 2)
                )
                if record['state'] == 'accepted'
                else localized_text('customer.rejected').format(day=view['due'])
            )
            row(
                337,
                localized_text('customer.reply'),
                outcome,
                self.positive_color if record['state'] == 'accepted' else self.warning_color,
            )
        else:
            row(337, localized_text('customer.proposal'), view['reason'], self.muted_color)
        if proposal:
            h.label(0, 397, view['reason'], 13, self.muted_color, wrap=438)
        h.label(0, 434, localized_text('customer.forecast_note'), 12, self.muted_color, wrap=438)
        h.button(
            0,
            474,
            212,
            33,
            localized_text('decision.back') if view['record'] else localized_text('customer.keep_back'),
            h.back,
        )
        if proposal:
            button = h.button(
                223,
                474,
                217,
                33,
                localized_text('customer.review'),
                partial(self.open_delivery_discussion, job['id'], True),
                'primary',
                proposal['enabled'],
            )
            if not proposal['enabled']:
                h.explain_button(button, view['reason'])

    def delivery_discussion_detail(self, delivery, penalty, fee=None):
        delivery_text = (
            localized_text('customer.delivery_day').format(day=delivery)
            if delivery is not None
            else localized_text('customer.delivery_unknown')
        )
        if fee is not None or delivery is not None:
            delivery_text += ' · ' + localized_text('customer.extra_cost').format(fee=self.format_euros(fee or 0, 2))
        if penalty is not None:
            delivery_text += ' · ' + localized_text('customer.penalty').format(fee=self.format_euros(penalty, 2))
        return delivery_text

    def delivery_extension_confirmation(self, job, view, proposal):
        h = self.h
        self.heading_row(156, localized_text('customer.review_heading'))
        h.fit_label(0, 188, 440, job['customer_name'], 20, self.foreground_color, True)
        h.rect(0, 225, 440, 71, self.background_color)
        h.fit_label(
            10,
            234,
            420,
            localized_text('customer.date_change').format(before=view['due'], after=proposal['day']),
            17,
            self.positive_color if proposal['accepted'] else self.warning_color,
            True,
        )
        fee = self.format_euros(proposal['fee'], 2) if proposal['accepted'] else self.format_euros(0, 2)
        h.fit_label(10, 267, 420, localized_text('customer.extra_cost').format(fee=fee), 14, self.muted_color)
        h.label(0, 311, view['reason'], 14, self.muted_color, wrap=438)
        h.label(0, 360, localized_text('customer.incentives'), 14, self.muted_color, wrap=438)
        h.label(0, 416, localized_text('customer.one_attempt'), 13, self.warning_color, wrap=438)
        h.button(0, 474, 212, 33, localized_text('customer.cancel'), h.back)
        h.button(
            223,
            474,
            217,
            33,
            localized_text('customer.send'),
            self.act(self.g.send_delivery_extension, job['id'], view['due'], proposal['day'], proposal['fee']),
            'primary',
            proposal['enabled'],
        )

    def refit_survey_panel(self, job, survey):
        g, h = self.g, self.h
        state = survey['state']
        if state == 'decision':
            self.refit_scope_panel(job, survey)
            return
        self.heading_row(161, localized_text('refit.title'))
        pending = state in ('waiting', 'inspecting')
        status = h.project_blockers[job['id']] if pending else None
        h.fit_label(
            0,
            194,
            440,
            status['text'] if pending else g.refit_survey_status(state),
            20,
            self.warning_color if state in ('waiting', 'inspecting', 'decision') else self.positive_color,
            True,
        )
        if movement := g.refit_movement_view(job):
            h.fit_label(0, 219, 440, movement['label'], 12, self.muted_color, minimum=10)
        if pending:
            h.label(0, 238, localized_text('refit.description'), 16, self.muted_color, wrap=440)
            fee = self.format_euros(survey['survey_fee'])
            text = f'Survey fee paid · {fee}' if state == 'inspecting' else localized_text('refit.fee').format(fee=fee)
            self.display_caption(0, 315, text, 16)
            self.display_caption(
                0, 349, 'Requires a naval architect and one worker of any trade.', 14, self.muted_color
            )
            reason = survey['deadline_reason']
            if not reason and state == 'waiting' and g.cash < survey['survey_fee']:
                reason = f'Additional cash needed · {self.format_euros(survey["survey_fee"] - g.cash, 2)}'
            if reason:
                h.fit_label(0, 372, 440, reason, 14, self.warning_color)
            if state == 'waiting':
                h.button(
                    0,
                    406,
                    224,
                    38,
                    localized_text('refit.start'),
                    self.act(g.start_refit_survey, job['id']),
                    'primary',
                    survey['can_start'],
                )
            if status['kind'] != 'refit_survey':
                caption, action, enabled, hint, link = self.project_quick_action(job, status)
                button = h.button(232, 406, 208, 38, caption, action, 'nav', enabled)
                if hint:
                    h.explain_button(button, hint, link)
            elif state == 'inspecting' and not reason:
                h.button(0, 406, 224, 38, localized_text('menus.next_project_action.project_action.25'), h.next_day)
            return
        if movement and movement['fee']:
            actual = movement['haul_cost'] + movement['return_cost']
            summary = localized_text('refit.handling_cost').format(
                fee=self.format_euros(movement['fee']), actual=self.format_euros(actual)
            )
            h.fit_label(0, 296 if state == 'clean' else 422, 440, summary, 14, self.foreground_color, minimum=11)
        if state == 'clean':
            h.label(0, 237, localized_text('refit.clean_note'), 16, self.muted_color, wrap=440)
            return
        self.display_caption(0, 230, survey['defect_label'], 18, bold_font=True)
        materials = ', '.join(
            f'{quantity} {unit_label(RESOURCE_INFO[key]["unit"], quantity)} {RESOURCE_INFO[key]["label"]}'
            for key, quantity in survey['materials'].items()
        )
        h.label(0, 266, materials, 15, self.muted_color, wrap=440)
        self.display_caption(0, 316, localized_text('refit.work').format(work=survey['work']), 15, self.muted_color)
        fee = survey['extra_price'] if state == 'renegotiated' else 0
        self.display_caption(
            0,
            352,
            localized_text('refit.result').format(fee=self.format_euros(fee), day=job['due']),
            16,
            self.positive_color,
        )
        self.display_caption(
            0, 389, self.refit_scope_title(survey.get('scope', 'essential')), 15, self.foreground_color, True
        )

    @staticmethod
    def refit_scope_title(scope):
        return localized_text('refit.renewal') if scope == 'renewal' else localized_text('refit.essential')

    def open_refit_scope(self, job_id, scope):
        self.h.app.auto = False
        self.h.open('production', 6, refit_scope_review=(job_id, scope))

    def send_refit_scope(self, job_id, scope, inspected_day):
        ok, message = self.g.submit_refit_scope(job_id, scope, inspected_day)
        self.refit_scope_review = None
        authorized = ok and self.g._job(job_id)['refit_survey']['state'] == 'renegotiated'
        self.h.notice(message, authorized)

    def refit_scope_metrics(self, row):
        delivery = (
            localized_text('refit.delivery').format(day=row['delivery'])
            if row['delivery'] is not None
            else localized_text('refit.no_delivery')
        )
        finance = localized_text('refit.extra_fee').format(fee=self.format_euros(row['fee'], 2))
        if row['profit'] is not None:
            finance += ' · ' + localized_text('refit.profit').format(amount=self.format_euros(row['profit'], 2))
        space = ''
        if row['berth_days'] is not None:
            space = localized_text('refit.berth').format(days=row['berth_days'])
            if row['land_days']:
                site = (
                    localized_text('growth_ui.land_dry_dock')
                    if row['site'] == 'drydock'
                    else localized_text('refit.slipway')
                )
                space += ' · ' + localized_text('refit.land').format(site=site, days=row['land_days'])
        return delivery, finance, space

    def refit_scope_panel(self, job, survey):
        g, h = self.g, self.h
        options = self._planning_preview(
            self._planning_preview_cache(), ('refit_scope', job['id']), partial(g.refit_scope_options, job['id'])
        )
        self.heading_row(157, localized_text('refit.heading'))
        h.fit_label(0, 177, 440, survey['defect_label'], 18, self.foreground_color, True)
        for row in options:
            if self.refit_scope_review == (job['id'], row['scope']):
                self.refit_scope_confirmation(job, row)
                return
        for index, row in enumerate(options):
            y = 210 + index * 97
            h.rect(0, y, 440, 91, self.background_color)
            h.fit_label(10, y + 6, 288, self.refit_scope_title(row['scope']), 17, self.foreground_color, True)
            delivery, finance, space = self.refit_scope_metrics(row)
            terms = localized_text('refit.contract_due').format(day=row['due'])
            h.fit_label(10, y + 29, 416, f'{delivery} · {terms}', 13, self.muted_color)
            h.fit_label(10, y + 48, 416, finance, 13, self.foreground_color)
            if row['refused'] or not row['accepted']:
                reason = (
                    localized_text('refit.refused_status') if row['refused'] else localized_text('refit.limit_exceeded')
                )
                h.fit_label(10, y + 68, 416, f'{space} · {reason}' if space else reason, 12, self.warning_color)
            elif space or row['blocker']:
                h.fit_label(10, y + 68, 416, space or row['blocker'], 12, self.muted_color)
            h.button(
                318,
                y + 5,
                111,
                25,
                localized_text('refit.review'),
                partial(self.open_refit_scope, job['id'], row['scope']),
                'nav',
            )
        h.label(0, 419, localized_text('refit.compare_note'), 13, self.muted_color, wrap=438)
        h.button(0, 470, 214, 35, localized_text('crane.back'), h.back)

    def refit_scope_confirmation(self, job, row):
        h = self.h
        scope = row['scope']
        renewal = scope == 'renewal'
        h.fit_label(0, 210, 440, self.refit_scope_title(scope), 21, self.foreground_color, True)
        description = localized_text('refit.renewal_detail') if renewal else localized_text('refit.essential_detail')
        h.label(0, 240, description, 14, self.muted_color, wrap=436)
        parts = ', '.join(
            f'{qty} {unit_label(RESOURCE_INFO[key]["unit"], qty)} {RESOURCE_INFO[key]["label"]}'
            for key, qty in row['materials'].items()
        )
        h.label(0, 282, parts, 13, self.foreground_color, wrap=436)
        effort = localized_text('refit.work').format(work=row['work'])
        if row['direct_cost'] is not None:
            effort += ' · ' + localized_text('refit.cost').format(amount=self.format_euros(row['direct_cost'], 2))
        h.fit_label(0, 319, 440, effort, 14, self.foreground_color)
        delivery, finance, space = self.refit_scope_metrics(row)
        h.fit_label(0, 345, 440, finance, 14, self.positive_color if row['accepted'] else self.warning_color, True)
        terms = localized_text('refit.contract_due').format(day=row['due'])
        h.fit_label(0, 368, 440, f'{delivery} · {terms}', 13, self.muted_color)
        h.fit_label(0, 390, 440, space or row['blocker'], 12, self.muted_color)
        if renewal:
            limit = localized_text('refit.limit').format(
                budget=self.format_euros(row['budget'], 2), days=row['max_days']
            )
            response = (
                localized_text('refit.refused_status')
                if row['refused']
                else localized_text('refit.within_limit')
                if row['accepted']
                else localized_text('refit.limit_exceeded')
            )
            h.label(
                0,
                414,
                f'{limit}\n{response}',
                12,
                self.warning_color if not row['accepted'] else self.muted_color,
                wrap=438,
            )
        else:
            h.label(0, 416, localized_text('refit.absorb_note'), 13, self.muted_color, wrap=438)
            h.button(
                99,
                470,
                158,
                35,
                localized_text('refit.absorb'),
                self.act(self.g.respond_refit_survey, job['id'], False),
                enabled=self.g._check_open(),
            )
        h.button(0, 470, 89 if not renewal else 213, 35, localized_text('crane.back'), h.back)
        h.button(
            266 if not renewal else 223,
            470,
            174 if not renewal else 217,
            35,
            localized_text('refit.send'),
            partial(self.send_refit_scope, job['id'], scope, row['inspected_day']),
            'primary',
            self.g._check_open() and not row['refused'],
        )

    def _set_change_quote(self, job_id, fee, extra_days):
        self.change_quote = (job_id, fee, extra_days)
        self.h.refresh()

    def change_order_panel(self, job, report_data):
        g, h = self.g, self.h
        state = report_data['state']
        day = report_data['original_due'] + g.delivery_extension_days(job)
        units, effort = report_data['units'], report_data['effort']
        self.heading_row(159, localized_text('menus.change_order.heading.1'))
        self.display_caption(0, 183, localized_text('menus.change_order.text_line.1'), 24, bold_font=True)
        modified_hours = report_data['work_hours']
        delta_text = (
            localized_text('eng.change_hours').format(units=units, hours=format_number(modified_hours, 1))
            if modified_hours is not None
            else localized_text('eng.change_effort').format(units=units, effort=effort)
        )
        h.fit_label(0, 215, 435, delta_text, 14, self.muted_color)
        self.display_caption(0, 239, f'Original delivery day {day}', 14, self.muted_color)
        if state == 'pending' and (proposal := g.project_manager_quote(job)) is not None:
            h.button(
                245,
                233,
                195,
                28,
                localized_text('admin_commercial.pm.prefill'),
                partial(self._set_change_quote, job['id'], *proposal),
            )
        if state != 'pending':
            if state == 'accepted':
                fee, due = self.format_euros(report_data['fee']), job['due']
                self.display_caption(
                    0, 280, localized_text('menus.change_order.text_line.2'), 19, self.positive_color, True
                )
                h.label(0, 318, f'Extra charge {fee} · New delivery day {due}', 15, self.foreground_color, wrap=435)
                drawing = g.drawing_status(job)
                if drawing:
                    text = (
                        localized_text('eng.drawing_approved').format(
                            revision=drawing['revision'], day=drawing['approved_day']
                        )
                        if drawing['approved']
                        else g.drawing_blocker_text(job)
                    )
                    h.label(0, 350, text, 14, self.muted_color, wrap=435)
                    h.button(0, 401, 214, 39, localized_text('eng.drawing_open'), self.open_project_engineering)
                else:
                    h.label(0, 359, localized_text('menus.change_order.label.1'), 14, self.muted_color, wrap=435)
            else:
                message = {
                    'declined': 'Request declined',
                    'rejected': 'Customer declined the offer',
                    'expired': 'Request expired',
                }[state]
                self.display_caption(0, 281, message, 17, self.warning_color, True)
                h.label(0, 322, localized_text('menus.change_order.label.2'), 15, self.muted_color, wrap=435)
            return

        fee, extra_days = report_data['default_fee'], report_data['default_days']
        if self.change_quote is not None and self.change_quote[0] == job['id']:
            _, fee, extra_days = self.change_quote
        new_due = day + extra_days
        limit = self.format_euros(g.change_order_limit(job, extra_days))
        step = report_data['fee_step']
        self.schedule_rule(266)
        self.display_caption(0, 284, localized_text('menus.change_order.text_line.3'), 14, self.muted_color)
        self.display_caption(155, 280, self.format_euros(fee), 19, self.foreground_color, True)
        h.button(
            307,
            277,
            61,
            31,
            '−',
            partial(self._set_change_quote, job['id'], fee - step, extra_days),
            enabled=fee > report_data['min_fee'],
        )
        h.button(
            379,
            277,
            61,
            31,
            '+',
            partial(self._set_change_quote, job['id'], fee + step, extra_days),
            enabled=fee < report_data['max_fee'],
        )
        self.display_caption(0, 327, localized_text('menus.change_order.text_line.4'), 14, self.muted_color)
        self.display_caption(155, 323, str(extra_days), 19, self.foreground_color, True)
        h.button(
            307,
            320,
            61,
            31,
            '−',
            partial(self._set_change_quote, job['id'], fee, extra_days - 1),
            enabled=extra_days > 0,
        )
        h.button(
            379,
            320,
            61,
            31,
            '+',
            partial(self._set_change_quote, job['id'], fee, extra_days + 1),
            enabled=extra_days < report_data['max_days'],
        )
        when = (
            localized_text('eng.change_net').format(day=new_due, cost=self.format_euros(report_data['drawing_fee']))
            if report_data['drawing_fee']
            else f'Proposed delivery day {new_due}'
        )
        h.fit_label(0, 371, 438, when, 16, self.muted_color, True)
        colour = self.warning_color if fee > g.change_order_limit(job, extra_days) else self.muted_color
        self.display_caption(0, 401, f'Customer limit for this extension is {limit}', 14, colour)
        if job.get('negotiation', {}).get('mode') == 'rush':
            self.display_caption(0, 426, f'Early delivery bonus applies by day {day}.', 13, self.muted_color)
        ready = g._check_open() and g._can_change_scope(job) and self.g.day < job['due']
        h.button(
            0,
            469,
            216,
            37,
            localized_text('menus.change_order.button.1'),
            self.act(g.respond_change_order, job['id'], fee, extra_days),
            'primary',
            ready,
        )
        h.button(
            224,
            469,
            216,
            37,
            localized_text('menus.change_order.button.2'),
            self.act(g.respond_change_order, job['id']),
            enabled=ready,
        )
