"""Delivery screens and player actions."""

from functools import partial

from panda3d.core import TextNode

from yard_sim.resources import localized_text
from yard_sim.scene.harbor_tow import requires_departure_tug


class DeliveryMenu:
    def deliverable_project_panel(self, j):
        g, h = self.g, self.h
        if move := g.refit_movement_blocker(j):
            self.project_action(
                localized_text('refit.move_title'),
                move,
                localized_text('menus.next_project_action.project_action.25'),
                h.next_day,
                (localized_text('refit.tab'), partial(self.change_section, 'production', 6)),
                g._check_open(),
            )
            return
        if g.mega_float_out_pending(j):
            self.display_caption(0, 250, localized_text('dry.complete_title'), 20, bold_font=True)
            h.label(0, 288, localized_text('dry.complete_help'), 15, self.muted_color, wrap=430)
            plan = g.mega_float_out_plan(j)
            h.label(
                0,
                365,
                g.mega_float_out_text(plan),
                14,
                self.warning_color if not plan['slot'] else self.positive_color,
                wrap=430,
            )
            h.button(0, 469, 215, 38, localized_text('mega.title'), self.open_mega_yard)
            h.button(225, 469, 215, 38, localized_text('dry.next_shift'), h.next_day, 'primary', g._check_open())
            return
        d = g.engineering_view(j)
        self.display_caption(
            0,
            248,
            localized_text('menus.ready_for_delivery.text_line.1')
            if j.get('refit')
            else localized_text('menus.ready_for_delivery.text_line.2'),
            20,
            bold_font=True,
        )
        payment = g.handover_invoice_amounts(j)['payment']
        self.display_caption(0, 284, localized_text('menus.ready_for_delivery.text_line.3'), 15, self.muted_color)
        self.display_caption(0, 310, self.format_euros(payment, 2), 19, self.positive_color, True)
        if not g.project_engineering_staffed(j):
            self.engineer_action(j)
            return
        project_engineering_panel = (
            localized_text('menus.ready_for_delivery.engineering.1'),
            self.open_project_engineering,
        )
        if g.spec_can_deliver(j):
            self.project_action(
                localized_text('menus.ready_for_delivery.project_action.1'),
                localized_text('menus.ready_for_delivery.project_action.2'),
                localized_text('menus.ready_for_delivery.project_action.3'),
                partial(self.hand_over_vessel, j['id']),
                project_engineering_panel,
                not g.handover_blocker(j),
            )
        elif d['quality_block']:
            self.project_action(
                localized_text('quality.audit.title'),
                d['quality_block'],
                localized_text('quality.stage.button'),
                partial(self.open_stage_quality, j['id']),
                project_engineering_panel,
            )
        elif d['acceptance_block']:
            title = localized_text(
                'eng.trial_title' if d['mandatory_trial'] else 'menus.ready_for_delivery.project_action.4'
            )
            self.project_action(
                title,
                d['acceptance_block'],
                localized_text('acceptance.unavailable'),
                None,
                project_engineering_panel,
                False,
            )
        elif j['inspection'] == 'pending':
            day = j['engineering']['survey_due']
            title, detail = (
                (localized_text('eng.trial_title'), localized_text('eng.trial_wait').format(day=day))
                if d['mandatory_trial']
                else (localized_text('menus.ready_for_delivery.project_action.4'), f'Report due on day {day}.')
            )
            self.project_action(
                title,
                detail,
                localized_text('menus.ready_for_delivery.project_action.5'),
                h.next_day,
                project_engineering_panel,
            )
        elif d['rework_until'] > g.day:
            self.project_action(
                localized_text('menus.ready_for_delivery.project_action.6'),
                f'Work ends on day {d["rework_until"]}.',
                localized_text('menus.ready_for_delivery.project_action.7'),
                h.next_day,
                project_engineering_panel,
                speed_up_choice=True,
            )
        elif d['can_rework']:
            detail = self.trial_repair_quote(d)
            self.project_action(
                localized_text('menus.ready_for_delivery.project_action.8'),
                detail,
                localized_text('menus.ready_for_delivery.project_action.10'),
                partial(self.open_project_engineering, True),
                (localized_text('menus.ready_for_delivery.project_action.11'), self.open_project_engineering),
            )
        elif d['awaiting_trial_crew']:
            self.project_action(
                localized_text('trial_ui.heading'),
                g.trial_crew_blocker(j, d['trial_crew']),
                localized_text('trial_ui.open'),
                partial(self.open_trial_crew, j['id']),
                project_engineering_panel,
            )
        elif g.cash < d['acceptance_fee'] and g._check_open():
            self.project_action(
                localized_text('acceptance.insufficient_funds'),
                localized_text('acceptance.fee').format(cost=self.format_euros(d['acceptance_fee'])),
                localized_text('menus.ready_for_delivery.project_action.13'),
                h.open_finances,
                project_engineering_panel,
            )
        elif d['mandatory_trial']:
            self.project_action(
                localized_text('eng.trial_title'),
                self.sea_trial_caption(d),
                localized_text('eng.trial_needed') + ' · ' + self.format_euros(d['acceptance_fee']),
                self.act(g.inspect_job, j['id']),
                project_engineering_panel,
                bool(d['ready_to_test'] and d['trial_day']),
            )
        else:
            self.project_action(
                localized_text('menus.ready_for_delivery.project_action.14'),
                localized_text('menus.ready_for_delivery.project_action.15'),
                localized_text('menus.ready_for_delivery.project_action.16') + self.format_euros(d['acceptance_fee']),
                self.act(g.inspect_job, j['id']),
                project_engineering_panel,
                d['ready_to_test'],
            )

    def hand_over_vessel(self, jid):
        app = self.h.app
        job = self.g._job(jid)
        guided_delivery = self.guide_return_view is not None and self.first_delivery_guide_active()
        first_canoe = job is not None and job['type'] == 'canoe_3' and not self.g.completed
        ok, message_text = self.g.deliver_job(jid)
        if ok:
            app.auto = False
            assisted = requires_departure_tug(job['type']) and not self.g.session_finished
            if not assisted:
                app.reset_camera(preserve_construction=first_canoe)
            if guided_delivery:
                self.clear_guide_route()
                self.h.open('guide', returning_to_menu=True)
            else:
                self.open_delivery_summary(jid)
            if not self.h.show_mode_result_if_finished(checkpoint=True):
                if app.vessel_scene.is_launching(jid):
                    self.h.notice(localized_text('delivery.departure_after_berthing'))
                if first_canoe or assisted:
                    app.watch_delivery_departure(jid, assisted=assisted)
        else:
            self.h.notice(message_text, False)

    def open_delivery_summary(self, jid):
        self.h.open('journal', 1, summary_delivery_id=jid, show_delivery_budget=False, show_delivery_time=False)

    def delivery_summary_panel(self, j):
        g, h = self.g, self.h
        a = g.delivery_summary(j)
        if self.show_delivery_time:
            self.delivery_time_panel(j)
            return
        budget = g.delivery_budget_report(j, a)
        if self.show_delivery_budget:
            self.delivery_variance_panel(j, budget)
            return
        delay = a['late_days']
        current_state = (
            (localized_text('menus.delivery_summary.status.1') if delay == 1 else f'Delivered {delay} days late')
            if delay
            else localized_text('menus.delivery_summary.status.2')
        )
        if not delay and g.delivery_extension_days(j):
            current_state = localized_text('customer.extended_delivery')
        fleet = h.app.vessel_scene
        berthing = fleet.is_launching(j['id']) or j['id'] in fleet.pending_departures
        if berthing:
            current_state = localized_text('delivery.berthing')
        self.display_caption(
            0,
            49,
            current_state,
            13,
            self.warning_color if berthing else self.coral if delay else self.positive_color,
            True,
        )
        self.project_name(71, j['name'], 21)
        self.display_caption(0, 103, j['customer_name'], 14, self.muted_color)
        origin_id = j.get('vessel_origin_id') if j.get('refit') else j['id']
        if origin_id is not None:
            h.button(
                275,
                97,
                165,
                26,
                localized_text('menus.delivery_summary.button.1'),
                partial(self.open_vessel_history, origin_id),
            )
        self.schedule_rule(128)
        dates = f'Due day {j["due"]} · Delivered day {j["delivered_day"]}'
        if g.delivery_extension_days(j):
            dates += ' · ' + localized_text('customer.performance_day').format(day=g.performance_due(j))
        h.fit_label(0, 144, 440, dates, 15, self.foreground_color, True)
        self.display_caption(0, 169, f'{a["duration"]} days since signing', 15, self.muted_color)
        wait_time = a['crane_wait_days']
        detail = localized_text('menus.delivery_summary.detail_text.1') if wait_time is None else f'{wait_time} days'
        if a['crane_wait_from'] is not None:
            detail += f' · Tracking started on day {a["crane_wait_from"]}'
        waiting_text = (
            localized_text('menus.delivery_summary.wait_text.1')
            if j.get('refit')
            else localized_text('menus.delivery_summary.wait_text.2') + detail
        )
        self.display_caption(0, 193, waiting_text, 15, self.muted_color)
        data = g.warranty_status(j)
        text_labels = {
            'archive': localized_text('menus.delivery_summary.display_labels.archive.1'),
            'covered': f'Warranty active · Ends day {data["until"]} · Failure risk {self.numeric_text(data["risk"], 1)}%',
            'expired': f'Warranty expired · Day {data["until"]}',
            'repaired': f'Warranty repair paid · Day {data["claim_day"]}',
        }
        warranty_color = self.warning_color if a['warranty'] else self.muted_color
        if not j.get('refit') and g.marine_case(j['id']):
            h.fit_label(0, 216, 289, text_labels[data['state']], 13, warranty_color)
            h.button(
                300,
                208,
                140,
                28,
                localized_text('delivery.marine_case'),
                partial(h.open, 'journal', 4, marine_case_pick=j['id']),
            )
        else:
            self.display_caption(0, 216, text_labels[data['state']], 13, warranty_color)
        self.schedule_rule(241)

        self.heading_row(250, localized_text('menus.delivery_summary.heading.1'))
        project_finances = [
            (localized_text('menus.delivery_summary.accounts.1'), a['revenue'], self.foreground_color),
            (localized_text('menus.delivery_summary.accounts.2'), a['materials'], self.foreground_color),
            (localized_text('menus.delivery_summary.accounts.3'), a['wages'], self.foreground_color),
            (
                (
                    localized_text('outsource.inspect_and_external')
                    if 'outsourcing' in a
                    else localized_text('menus.delivery_summary.accounts.4')
                ),
                a['survey'] + a['rework'] + a.get('outsourcing', 0.0),
                self.foreground_color,
            ),
            (
                localized_text('menus.delivery_summary.accounts.5'),
                a['outstanding'],
                self.warning_color if a['outstanding'] else self.muted_color,
            ),
        ]
        if handling := a.get('refit_handling'):
            project_finances.insert(4, (localized_text('refit.handling_fees'), handling, self.foreground_color))
        if a['warranty']:
            project_finances.insert(4, (localized_text('menus.delivery_summary.insert.1'), a['warranty'], self.coral))
        if a.get('marine_claim'):
            project_finances.insert(4, (localized_text('delivery.marine_cost'), a['marine_claim'], self.coral))
        if a.get('insurance_premium'):
            project_finances.insert(4, (localized_text('insurance.premium'), a['insurance_premium'], self.coral))
        if a.get('insurance_reimbursement'):
            project_finances.insert(
                4, (localized_text('insurance.refund'), a['insurance_reimbursement'], self.positive_color)
            )
        if a.get('delivery_extension'):
            project_finances.insert(4, (localized_text('customer.compensation'), a['delivery_extension'], self.coral))
        if a['premium']:
            project_finances.insert(
                1, (localized_text('menus.delivery_summary.insert.2'), a['premium'], self.positive_color)
            )
        elif a['penalty']:
            project_finances.insert(1, (localized_text('menus.delivery_summary.insert.3'), a['penalty'], self.coral))
        if j.get('negotiation', {}).get('mode') == 'rush':
            name = (
                localized_text('menus.delivery_summary.name.1')
                if a['rush_bonus']
                else localized_text('menus.delivery_summary.name.2')
            )
            project_finances.insert(
                1, (name, a['rush_bonus'], self.positive_color if a['rush_bonus'] else self.muted_color)
            )
        row_step = min(15.0, 122.0 / len(project_finances))
        size = min(14, int(row_step))
        for i, (name, field_value, color_value) in enumerate(project_finances):
            y = 274 + i * row_step
            self.display_caption(0, y, name, size, self.muted_color)
            h.label(440, y, self.format_euros(field_value, 2), size, color_value, True).node().setAlign(TextNode.ARight)
        if budget['estimate'] is None:
            h.rect(0, 398, 440, 40, self.background_color)
            color_value = self.positive_color if budget['actual'] >= 0 else self.coral
            self.display_caption(10, 410, localized_text('menus.delivery_summary.text_line.2'), 16, bold_font=True)
            h.label(430, 407, self.format_euros(budget['actual'], 2), 20, color_value, True).node().setAlign(
                TextNode.ARight
            )
            missing = (
                localized_text('menus.delivery_summary.missing.1')
                if 'signed_projection' in j
                else localized_text('menus.delivery_summary.missing.2')
            )
            h.fit_label(0, 445, 247, missing, 12, self.muted_color)
        else:
            self.contracted_profit(budget)
        h.button(
            257,
            443,
            183,
            21,
            localized_text('budget.open'),
            partial(h.open, 'journal', 1, summary_delivery_id=j['id'], show_delivery_budget=True),
        )
        h.button(
            0,
            467,
            120,
            39,
            localized_text('menus.delivery_summary.button.2'),
            partial(self.select_list_item, 'summary_delivery_id', None),
        )
        h.button(
            128,
            467,
            135,
            39,
            localized_text('menus.delivery_summary.button.3'),
            partial(h.open, 'journal', 1, summary_delivery_id=j['id'], show_delivery_time=True),
        )
        h.button(
            271,
            467,
            169,
            39,
            localized_text('menus.delivery_summary.button.4'),
            partial(self.open_crane_exercise, 'delivery-review'),
        )

    def _format_euro_variance(self, value):
        sign = '+' if value > 0 else '−' if value < 0 else ''
        return sign + self.format_euros(abs(value), 2)

    def contracted_profit(self, comparison):
        h = self.h
        for x, title, key in (
            (0, localized_text('menus.signed_margin.1'), 'estimate'),
            (224, localized_text('budget.delivery_net'), 'actual'),
        ):
            h.rect(x, 397, 216, 42, self.background_color)
            self.display_caption(x + 9, 399, title, 12, self.muted_color, True)
            value = comparison[key]
            self.display_caption(
                x + 9, 415, self.format_euros(value, 2), 16, self.positive_color if value >= 0 else self.coral, True
            )
        difference = comparison['difference']
        color = self.positive_color if difference > 0 else self.coral if difference < 0 else self.muted_color
        self.display_caption(
            0,
            445,
            localized_text('menus.signed_margin.text_line.1') + ' ' + self._format_euro_variance(difference),
            12,
            color,
            True,
        )

    def delivery_variance_panel(self, job, budget):
        if self.show_delivery_budget == 'details':
            self.delivery_budget_lines(job, budget)
            return
        h = self.h
        self.heading_row(49, localized_text('budget.title'))
        self.project_name(70, job['name'], 21)
        term = localized_text('budget.dates').format(sign=job['accepted_day'], done=job['delivered_day'])
        h.fit_label(0, 103, 440, term, 14, self.muted_color)
        for index, (label, amount) in enumerate(
            (
                (localized_text('menus.signed_margin.1'), budget['estimate']),
                (localized_text('budget.delivery_net'), budget['actual']),
                (localized_text('menus.signed_margin.text_line.1'), budget['difference']),
            )
        ):
            x = 149 * index
            hue = self.muted_color if amount is None else self.positive_color if amount >= 0 else self.coral
            value = (
                '—'
                if amount is None
                else self._format_euro_variance(amount)
                if index == 2
                else self.format_euros(amount, 2)
            )
            h.rect(x, 133, 142, 64, self.background_color)
            h.fit_label(x + 8, 142, 126, label, 13, self.muted_color, True)
            h.fit_label(x + 8, 166, 126, value, 18, hue, True, minimum=11)

        self.heading_row(213, localized_text('budget.duration_title'))
        timeline = budget['duration']
        estimate, actual = timeline['estimated'], timeline['total']
        if estimate is None:
            summary = localized_text('budget.actual_days').format(days=actual)
        else:
            difference = actual - estimate
            summary = localized_text('budget.days').format(
                plan=estimate, actual=actual, change=f'{difference:+d}' if difference else '0'
            )
        h.fit_label(0, 237, 440, summary, 16, self.foreground_color, True)
        if budget['waiting'] is not None:
            wait = localized_text('budget.wait').format(wait=budget['waiting'], measured=timeline['measured'])
            h.fit_label(0, 266, 440, wait, 14, self.muted_color)
        else:
            h.fit_label(0, 266, 440, localized_text('budget.wait_unknown'), 14, self.muted_color)
        self.schedule_rule(290)

        self.heading_row(301, localized_text('budget.drivers'))
        drivers = sorted((row for row in budget['rows'] if row['impact']), key=lambda row: -abs(row['impact']))[:3]
        for index, row in enumerate(drivers):
            y = 325 + index * 32
            h.rect(0, y, 440, 28, self.background_color)
            h.fit_label(8, y + 5, 285, self.BUDGET_LABELS[row['key']], 14, self.foreground_color, True)
            color = self.positive_color if row['impact'] > 0 else self.coral
            h.fit_label(430, y + 5, 120, self._format_euro_variance(row['change']), 14, color, True).node().setAlign(
                TextNode.ARight
            )
        if not drivers:
            note = (
                localized_text('budget.no_estimate') if budget['estimate'] is None else localized_text('budget.no_diff')
            )
            h.label(0, 328, note, 15, self.muted_color, wrap=434)
        h.fit_label(0, 427, 440, localized_text('budget.explained'), 12, self.muted_color)
        if budget['partial_test_costs']:
            h.fit_label(0, 445, 440, localized_text('budget.grouped_test_costs'), 11, self.muted_color, minimum=10)
        h.button(0, 469, 211, 38, localized_text('menus.delivery_variance.button.1'), h.back)
        h.button(
            222,
            469,
            218,
            38,
            localized_text('budget.all_lines'),
            partial(
                h.open,
                'journal',
                1,
                summary_delivery_id=job['id'],
                show_delivery_budget='details',
                page_positions=(('delivery_budget', 0),),
            ),
        )

    def delivery_budget_lines(self, job, budget):
        h = self.h
        self.heading_row(49, localized_text('budget.details_title'))
        self.project_name(70, job['name'], 21)
        for x, label in (
            (228, localized_text('menus.delivery_variance.1')),
            (332, localized_text('menus.delivery_variance.2')),
            (440, localized_text('menus.delivery_variance.3')),
        ):
            h.fit_label(x, 119, 96, label, 13, self.muted_color, True).node().setAlign(TextNode.ARight)
        rows = budget['rows']
        start = self.draw_pagination('delivery_budget', len(rows), 8, y=403) if len(rows) > 8 else 0
        for index, row in enumerate(rows[start : start + 8]):
            y = 151 + index * 30
            if index % 2 == 0:
                h.rect(0, y - 4, 440, 28, self.background_color)
            h.fit_label(5, y, 132, self.BUDGET_LABELS[row['key']], 13, self.foreground_color, True, minimum=10)
            for x, key in ((228, 'planned'), (332, 'actual'), (440, 'change')):
                amount = row[key]
                value = (
                    '—'
                    if amount is None
                    else self._format_euro_variance(amount)
                    if key == 'change'
                    else self.format_euros(amount, 2)
                )
                color = self.muted_color
                if key == 'change' and row['impact']:
                    color = self.positive_color if row['impact'] > 0 else self.coral
                h.fit_label(x, y, 93, value, 13, color, key == 'change', minimum=10).node().setAlign(TextNode.ARight)
        h.fit_label(0, 444, 440, localized_text('budget.explained'), 12, self.muted_color, minimum=10)
        h.button(0, 469, 440, 38, localized_text('budget.back'), h.back)

    def open_delivery_archive(self, selected_project_id):
        self.h.open(
            'finance',
            2,
            project_ledger_job_id=selected_project_id,
            trial_report_job_id=selected_project_id,
            report_history_offset=0,
        )
