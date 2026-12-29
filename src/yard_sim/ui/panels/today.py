"""Today screens and player actions."""

from functools import partial

from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.suppliers import SUPPLIERS
from yard_sim.catalogs.vessels import BOAT_TYPES, REFIT_LABEL
from yard_sim.presentation.labels import unit_label
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p


class TodayMenu:
    def _today_onboarding(self, step, queue, contract_action=None):
        h = self.h
        shared = self._today_guided_alert(step, queue)
        y = 4
        if queue and queue[0]['critical'] and queue[0] is not shared:
            action = queue[0]
            h.fit_label(0, 4, 440, localized_text('today.urgent'), 13, self.warning_color, True)
            h.rect(0, 25, 440, 57, self.background_color)
            h.rect(0, 25, 3, 57, self.warning_color)
            title = h._today_action_title(action)
            detail, hint = h._today_evidence(action)
            h.fit_label(12, 31, 244, title, 15, self.foreground_color, True)
            h.fit_label(12, 53, 244, detail, 13, self.muted_color, minimum=11)
            link = h.button(
                265, 37, 164, 33, h._today_action_caption(action), partial(h._open_today_action, action), 'gold'
            )
            h.explain_button(link, '\n'.join(text for text in (title, detail, hint) if text))
            y = 94
        footer = self.today_guide_card(step, shared, y) + 15
        self.schedule_rule(footer)
        self.heading_row(footer + 12, localized_text('today.plan_shift'))
        if queue:
            caption = localized_text('today.all_alerts').format(count=len(queue))
            h.button(278, footer + 7, 162, 27, caption, partial(h.open, 'today', self.TODAY_ALERT_SECTION))
        self._today_shift_links(footer + 42, contract_action)

    def _today_primary_action(self, action):
        h = self.h
        tone = self.warning_color if action['critical'] else self.accent_color
        h.rect(0, 4, 440, 147, p.PAPER)
        h.rect(0, 4, 3, 147, tone)
        heading = 'urgent' if action['critical'] else 'next_action'
        h.label(14, 12, localized_text('today.' + heading), 13, tone, True)
        job = self.g._job(action.get('job_id'))
        if job:
            h.art(334, 81, 92, 54, 'vessel', job['type'])
        else:
            icon = action.get('tab')
            h.icon(icon if icon in h.TAB_ICONS else 'today', 395, 96, tone, 27, paper_padding=4)
        h.fit_label(14, 34, 412, h._today_action_title(action), 21, self.foreground_color, True)
        link = h.button(
            14,
            109,
            209,
            32,
            h._today_action_caption(action),
            partial(h._open_today_action, action),
            'gold' if action['critical'] else 'primary',
        )
        detail, hint = h._today_evidence(action)
        h.fit_label(14, 65, 412, detail, 14, self.muted_color)
        if hint and hint.rstrip('.').casefold() not in h._today_action_title(action).casefold():
            h.fit_label(14, 86, 306, hint, 13, self.muted_color)
        h.explain_button(link, '\n'.join(line for line in (detail, hint) if line))

    def _today_clear_shift(self, contract_action):
        """Pick one useful destination when the yard has no open alerts."""
        g, h = self.g, self.h
        next_shift = g.has_next_playable_shift()
        look_for_work = (
            not g.jobs and not g.contract_signing_blocker() and any(offer['expires'] >= g.day for offer in g.offers)
        )
        if not next_shift:
            title = 'Review the final day'
            detail = 'Check your objective and the remaining work before closing the scenario.'
            caption, callback = 'View objective', h.open_mode_status
        elif look_for_work:
            title = 'Choose the next contract'
            detail = 'Review the price, delivery day and available worksite before signing.'
            caption, callback = contract_action or (localized_text('menus.today.button.1'), self.browse_offers)
        else:
            count = len(g.jobs)
            title = 'Prepare the next shift'
            detail = (
                f'{count} active project{"s" if count != 1 else ""}. Review crew and materials for day {g.day + 1}.'
                if count
                else f'Review the yard schedule for day {g.day + 1}.'
            )
            caption, callback = 'Prepare next shift', self.open_next_shift
        h.rect(0, 4, 440, 147, p.PAPER)
        h.rect(0, 4, 3, 147, self.positive_color)
        h.label(14, 13, localized_text('menus.today.text_line.1'), 13, self.positive_color, True)
        h.fit_label(14, 36, 412, title, 21, self.foreground_color, True)
        h.label(14, 67, detail, 14, self.muted_color, wrap=412)
        h.button(14, 109, 209, 32, caption, callback, 'primary', not h.modal)
        return look_for_work

    def _today_guided_alert(self, step, actions):
        equivalences = {
            'deliver': 'delivery',
            'hull_check': 'hull',
            'shipment': 'supply_wait',
            'trial': 'survey',
            'refit_transfer': 'refit_survey',
        }
        kind = equivalences.get(step['kind'], step['kind'])
        yard_wide = kind in ('fire', 'strike', 'closed', 'regulator')
        return next(
            (
                action
                for action in actions
                if self.h._today_action_kind(action) == kind and (yard_wide or action.get('job_id') == step['identity'])
            ),
            None,
        )

    def shift_summary_panel(self):
        g, h = self.g, self.h
        if self.shift_review_view == 'production' or g.shift_recap is None:
            self.shift_production_summary()
            return
        records = {row['day']: row for row in g.history if row['day'] >= 2}
        days = sorted(records)
        if not days:
            self.shift_production_summary()
            return
        index = days.index(self.shift_review_day) if self.shift_review_day in days else len(days) - 1
        entry = records[days[index]]
        day, notes = entry['day'], entry.get('shift_notes', [])
        if self.shift_review_view == 'payment':
            self.shift_review_payment(entry, notes)
            return

        self.heading_row(8, localized_text('menus.shift_summary.heading.1'))
        self.display_caption(0, 34, localized_text('shift.title'), 23, bold_font=True)
        closing = localized_text('shift.closing_cash').format(amount=self.format_euros(entry['cash'], 2))
        h.fit_label(0, 72, 440, closing, 15, self.muted_color)

        def step(delta):
            return partial(self.select_shift_review_day, days[max(0, min(len(days) - 1, index + delta))])

        h.button(0, 102, 125, 32, localized_text('shift.previous'), step(-1), enabled=index > 0)
        h.centered(131, 109, 178, localized_text('shift.day').format(day=day), 16, self.foreground_color, True)
        h.button(315, 102, 125, 32, localized_text('shift.next'), step(1), enabled=index < len(days) - 1)
        self.schedule_rule(149)
        if not notes:
            text = localized_text('shift.no_events') if 'shift_notes' in entry else localized_text('shift.no_record')
            h.label(0, 172, text, 15, self.muted_color, wrap=438)
        page_size = self.SHIFT_REVIEW_EVENT_ROWS
        start = (
            self.draw_pagination('shift_review_events', len(notes), page_size, y=420) if len(notes) > page_size else 0
        )
        for offset, event in enumerate(notes[start : start + page_size]):
            self.shift_review_row(event, day, 164 + offset * 49)

        h.button(0, 468, 133, 38, localized_text('shift.today'), partial(h.open, 'today', 0))
        h.button(
            141,
            468,
            147,
            38,
            localized_text('shift.production'),
            partial(h.open, 'today', 1, shift_review_view='production'),
        )
        h.button(
            296,
            468,
            144,
            38,
            localized_text('today.calendar'),
            partial(h.open, 'calendar', 0, calendar_first_day=None, calendar_day_pick=None, calendar_page_pick=0),
        )

    def open_shift_review(self, day=None):
        def reset_page():
            self.page_positions['shift_review_events'] = 0

        self.h.open('today', 1, on_open=reset_page, shift_review_day=day, shift_review_view='events')

    def select_shift_review_day(self, day):
        self.shift_review_day = day
        self.current_page_position('shift_review_events', 0)

    def shift_review_row(self, event, day, y):
        g, h = self.g, self.h
        kind = event['kind']
        job = g._job(event.get('job'))
        delivered = (
            next((row for row in reversed(g.completed) if row['id'] == event.get('job')), None) if not job else None
        )
        vessel = job or delivered
        route = None
        color = self.warning_color
        if kind in ('loan_paid', 'loan_overdue'):
            paid = kind == 'loan_paid'
            title = localized_text('shift.loan_paid') if paid else localized_text('shift.loan_overdue')
            detail = (localized_text('shift.cash_out') if paid else localized_text('shift.loan_remaining')).format(
                amount=self.format_euros(event['amount'], 2)
            )
            route = partial(h.open, 'today', 1, shift_review_day=day, shift_review_view='payment')
            color = self.positive_color if paid else self.warning_color
        elif kind == 'transit_delay':
            title = localized_text('shift.transit_delay').format(resource=RESOURCE_INFO[event['resource']]['label'])
            detail = localized_text('shift.transit_day').format(day=event['next_day'])
            if job:
                route = partial(
                    h.open,
                    'production',
                    1,
                    on_open=partial(self.select_job, job['id']),
                    project_decision_id=None,
                    show_repair_kit=True,
                )
            else:
                route = partial(h.open, 'inventory', 1, show_receipts=False, shipment_pick=None)
        else:
            test = localized_text('shift.sea_trial') if event['trial'] else localized_text('shift.inspection')
            name = vessel['name'] if vessel else f'#{event["job"]}'
            title = f'{name} · {test}'
            if kind == 'test_delay':
                cause = self.SHIFT_DELAY_REASONS[event['reason']]
                next_day = event['next_day']
                if next_day is not None and next_day > day:
                    result = localized_text('shift.rescheduled').format(day=next_day)
                else:
                    result = (
                        self.g._acceptance_deadline_message()
                        if self.g.timed_session
                        else localized_text('shift.awaiting_slot')
                    )
                detail = f'{cause} · {result}'
            else:
                passed = event['passed']
                detail = localized_text('shift.test_pass') if passed else localized_text('shift.test_fail')
                color = self.positive_color if passed else self.coral
                if vessel:
                    recorded = next(
                        (
                            r
                            for r in reversed(vessel['engineering']['reports'])
                            if r['day'] == day and r['passed'] == passed and r['rows']
                        ),
                        None,
                    )
                    if recorded:
                        route = partial(h.app.watch_trial_replay, vessel['id'], recorded['attempt'])
                        detail += ' · ' + localized_text('trial.short_watch')
            if route is None and job:
                route = partial(
                    h.open,
                    'production',
                    2,
                    on_open=partial(self.select_job, job['id']),
                    project_decision_id=None,
                    show_report=False,
                )
            elif route is None and delivered:
                route = partial(self.open_delivery_summary, delivered['id'])
        if route:
            widget = h.button(0, y, 440, 45, '', route, 'nav', not h.modal)
            self.display_caption(420, y + 10, '›', 17, self.accent_color, True)
            if not h.modal:
                h.explain_button(widget, f'{title}\n{detail}')
        else:
            h.rect(0, y, 440, 45, self.background_color)
        h.rect(0, y, 3, 45, color)
        h.fit_label(10, y + 4, 396, title, 15, self.foreground_color, True, minimum=11)
        h.fit_label(10, y + 24, 396, detail, 13, color, minimum=10)

    def shift_review_payment(self, entry, notes):
        h = self.h
        self.heading_row(8, localized_text('shift.payment_record'))
        self.display_caption(0, 38, localized_text('shift.day').format(day=entry['day']), 23, bold_font=True)
        y = 104
        for event in notes:
            if event['kind'] in ('loan_paid', 'loan_overdue'):
                paid = event['kind'] == 'loan_paid'
                heading = localized_text('shift.loan_paid') if paid else localized_text('shift.loan_overdue')
                detail = (localized_text('shift.cash_out') if paid else localized_text('shift.loan_remaining')).format(
                    amount=self.format_euros(event['amount'], 2)
                )
                self.display_caption(0, y, heading, 17, bold_font=True)
                self.display_caption(0, y + 28, detail, 15, self.positive_color if paid else self.warning_color)
                y += 79
        h.label(0, y + 20, localized_text('shift.record_note'), 15, self.muted_color, wrap=437)
        h.button(0, 468, 210, 38, localized_text('crane.back'), h.back)
        h.button(
            222,
            468,
            218,
            38,
            localized_text('shift.current_credit'),
            partial(
                h.open,
                'finance',
                3,
                finance_deposit_open=False,
                cash_projection_open=False,
                finance_loan_schedule_open=bool(self.g.debt),
            ),
        )

    def shift_production_summary(self):
        g, h = self.g, self.h
        recap = g.shift_recap
        self.heading_row(7, localized_text('menus.shift_summary.heading.1'))
        if recap is None:
            h.label(0, 47, localized_text('menus.shift_summary.label.1'), 16, self.muted_color, wrap=435)
            h.button(
                0, 106, 214, 37, localized_text('menus.shift_summary.button.1'), h.next_day, 'primary', g._check_open()
            )
            return

        self.display_caption(
            0, 34, localized_text('menus.shift_summary.text_line.format.1').format(day=recap['day']), 22, bold_font=True
        )
        h.button(246, 7, 194, 28, localized_text('shift.events_button'), self.open_shift_review)
        jobs = recap['jobs']
        work = self.numeric_text(sum(row['work_hours'] for row in jobs), 1)
        crane = sum(row['crane']['end'] - row['crane']['start'] for row in jobs if row['crane'])
        h.label(
            0,
            69,
            localized_text('menus.shift_summary.label.format.1').format(
                work=work, crane=crane, capacity=recap['crane_available']
            ),
            14,
            self.muted_color,
            wrap=436,
        )
        supply = g.supply_automation
        if supply['last_day'] == g.day:
            counted_items, left = len(supply['ordered']), supply['unfilled']
            total = self.format_euros(sum(row['total'] for row in supply['ordered']))
        else:
            counted_items, left, total = 0, 0, self.format_euros(0)
        self.display_caption(0, 108, localized_text('menus.shift_summary.text_line.1'), 13, self.foreground_color, True)
        h.label(
            0,
            130,
            localized_text('menus.shift_summary.label.format.2').format(
                crew=recap['crew_changes'], orders=counted_items, total=total
            ),
            14,
            self.foreground_color,
            wrap=436,
        )
        if left:
            self.display_caption(
                0,
                153,
                localized_text('menus.shift_summary.text_line.format.2').format(count=left),
                13,
                self.warning_color,
            )
        self.schedule_rule(181)
        self.heading_row(196, localized_text('menus.shift_summary.heading.2'))
        if not jobs:
            self.display_caption(0, 231, localized_text('menus.shift_summary.text_line.2'), 15, self.muted_color)
        start = self.draw_pagination('shift_production', len(jobs), 3, y=412) if len(jobs) > 3 else 0
        reasons = {
            'production': localized_text('menus.shift_summary.reasons.production.1'),
            'team': localized_text('menus.shift_summary.reasons.team.1'),
            'materials': localized_text('menus.shift_summary.reasons.materials.1'),
            'crane_wait': localized_text('menus.shift_summary.reasons.crane_wait.1'),
            'crane_work': localized_text('menus.shift_summary.reasons.crane_work.1'),
            'wind': localized_text('menus.shift_summary.reasons.wind.1'),
            'checks': localized_text('menus.shift_summary.reasons.checks.1'),
            'rework': localized_text('menus.shift_summary.reasons.rework.1'),
            'halt': localized_text('menus.shift_summary.reasons.halt.1'),
            'other': localized_text('menus.shift_summary.reasons.other.1'),
        }
        for index, row in enumerate(jobs[start : start + 3]):
            y = 225 + 61 * index
            ship = BOAT_TYPES[row['type']]['name']
            if row['refit']:
                ship = f'{REFIT_LABEL} · {ship}'
            name = f'#{row["id"]} · {ship}'
            job = g._job(row['id'])
            if job:
                h.button(0, y, 440, 54, '', partial(self.open_project_card, row['id']), 'nav')
                self.display_caption(418, y + 13, '›', 16, self.accent_color)
            else:
                h.rect(0, y, 440, 54, self.background_color)
            label = h.label(10, y + 3, name, 15, self.foreground_color, True)
            label.setScale(min(15, 394 / max(1, label.node().getWidth())))
            detail = reasons[row['reason']]
            if row['work_hours']:
                detail += ' · ' + localized_text('menus.shift_summary.format.1').format(
                    work=self.numeric_text(row['work_hours'], 1)
                )
            if row['crane']:
                slot = row['crane']
                detail += ' · ' + self._crane_slot_text(slot.get('crane', 1), slot['start'], slot['end'])
            label = h.label(10, y + 23, detail, 13, self.muted_color)
            label.setScale(min(13, 391 / max(1, label.node().getWidth())))
            if row['progress']:
                self.display_caption(
                    10,
                    y + 39,
                    localized_text('menus.shift_summary.text_line.format.3').format(
                        percent=self.numeric_text(row['progress'], 1)
                    ),
                    10,
                    self.muted_color,
                )
        h.button(0, 464, 214, 39, localized_text('menus.shift_summary.button.2'), partial(h.open, 'journal', 0))
        h.button(226, 464, 214, 39, localized_text('menus.shift_summary.button.3'), self.open_crane_shift)

    def automation_panel(self):
        g, h = self.g, self.h
        self.heading_row(10, localized_text('menus.automation_panel.heading.1'))
        h.label(0, 37, localized_text('automation.intro'), 14, self.muted_color, wrap=435)
        open_yard = g._check_open()
        materials = partial(h.open, 'inventory', 4, stock_automation_pick=None)
        rows = (
            (
                localized_text('menus.automation_panel.1'),
                localized_text('automation.crew'),
                g.auto_crew_enabled,
                self.act(g.set_auto_crew, not g.auto_crew_enabled),
                self.open_crew_dispatch,
            ),
            (
                localized_text('automation.materials_title'),
                localized_text('automation.materials'),
                g.assistant_task_enabled('materials'),
                self.act(g.set_assistant_task, 'materials', not g.assistant_task_enabled('materials')),
                materials,
            ),
            (
                localized_text('automation.checks_title'),
                localized_text('automation.checks'),
                g.assistant_task_enabled('checks'),
                self.act(g.set_assistant_task, 'checks', not g.assistant_task_enabled('checks')),
                None,
            ),
            (
                localized_text('automation.upkeep_title'),
                localized_text('automation.upkeep'),
                g.assistant_task_enabled('upkeep'),
                self.act(g.set_assistant_task, 'upkeep', not g.assistant_task_enabled('upkeep')),
                None,
            ),
            (
                localized_text('menus.automation_panel.9'),
                localized_text('menus.automation_panel.10'),
                None,
                None,
                self.open_crane_shift,
            ),
        )
        for index, (title, description, state, toggle, settings) in enumerate(rows):
            y = 96 + 74 * index
            h.rect(0, y, 440, 68, self.background_color)
            h.fit_label(11, y + 7, 280, title, 17, self.foreground_color, True, minimum=12)
            h.label(11, y + 31, description, 13, self.muted_color, wrap=282)
            if toggle is not None:
                h.button(
                    304,
                    y + 7,
                    125,
                    26,
                    localized_text('admin.on' if state else 'admin.off'),
                    toggle,
                    'selected' if state else 'normal',
                    open_yard,
                )
            if settings is not None:
                h.button(
                    304,
                    y + 36 if toggle is not None else y + 20,
                    125,
                    26,
                    localized_text('menus.automation_panel.button.1'),
                    settings,
                    'normal',
                )
        actions = g.assistant_actions()
        if not actions:
            recent = localized_text('automation.none')
        elif len(actions) == 1:
            recent = localized_text('automation.last_one').format(text=actions[0])
        else:
            recent = localized_text('automation.last_many').format(count=len(actions))
        h.fit_label(0, 470, 440, recent, 13, self.muted_color, minimum=10)

    def open_today_freight(self, job_id, shipment_id=None, *, automatic_load=False):
        self.h.app.auto = False
        self.h.open(
            'today', 3, automatic_load=automatic_load, today_freight_job=job_id, today_freight_shipment=shipment_id
        )

    def _track_freight_vehicle(self):
        self.h.back()
        self.h.notice(localized_text('today.wait_kept'))

    def _today_freight_column(self, x, title, arrival, stage, project, cost, tone):
        h = self.h
        h.rect(x, 139, 215, 194, self.background_color)
        h.rect(x, 139, 215, 3, tone)
        h.fit_label(x + 12, 151, 191, title, 18, self.foreground_color, True)
        values = (
            (localized_text('today.arrival'), arrival),
            (localized_text('today.stage_day'), stage),
            (localized_text('today.project_delivery'), project),
        )
        for index, (caption, day) in enumerate(values):
            y = 181 + index * 40
            self.display_caption(x + 12, y, caption, 12, self.muted_color)
            text = localized_text('today.day').format(day=day) if day is not None else '—'
            after_deadline = day is not None and not self.g.arrival_within_session(day)
            if after_deadline:
                text = localized_text('freight.after_deadline').format(date=text)
            h.fit_label(x + 12, y + 15, 191, text, 16, self.warning_color if after_deadline else tone, True)
        fee = self.format_euros(cost, 2) if cost is not None else '—'
        h.fit_label(x + 12, 304, 191, localized_text('today.fee').format(fee=fee), 14, self.foreground_color, True)

    def today_freight_panel(self):
        g, h = self.g, self.h
        key = ('shipping_options', self.today_freight_job, self.today_freight_shipment)
        view = self._planning_preview(
            self._planning_preview_cache(),
            key,
            partial(g.freight_decision, self.today_freight_job, self.today_freight_shipment),
        )
        self.heading_row(8, localized_text('today.freight'))
        if view is None:
            h.label(0, 47, localized_text('today.freight_gone'), 15, self.muted_color, wrap=437)
            h.button(0, 466, 164, 39, localized_text('crane.back'), h.back, 'primary')
            return

        h.fit_label(0, 28, 313, view['name'], 21, self.foreground_color, True)
        item = RESOURCE_INFO[view['key']]
        supplier = SUPPLIERS.get(view['supplier'])
        h.art(323, 15, 113, 77, 'material', view['key'])
        quantity = f'{self.numeric_text(view["quantity"])} {item["unit"]}'
        if view['depot']:
            quantity = localized_text('supply.depot_share').format(
                stage=self.numeric_text(view['stage_quantity']), load=quantity
            )
        h.fit_label(0, 57, 313, f'{item["label"]} · {quantity}', 15, self.muted_color)
        if supplier:
            h.fit_label(0, 80, 313, supplier['label'], 13, self.muted_color)
        promised = view['promised_day']
        deadline = localized_text('today.deadline').format(day=view['due'])
        if promised is not None and promised < view['wait_day']:
            deadline += ' · ' + localized_text('today.promise').format(day=promised)
        h.fit_label(0, 111, 439, deadline, 14, self.warning_color, True)

        enabled = view['enabled']
        expedite = localized_text('today.accelerate')
        self._today_freight_column(
            0,
            localized_text('today.wait'),
            view['wait_day'],
            view['wait_stage'],
            view['wait_delivery'],
            0,
            self.muted_color,
        )
        priority_tone = self.accent_color if enabled else self.muted_color
        self._today_freight_column(
            224,
            expedite,
            view['priority_day'],
            view['priority_stage'] if enabled else None,
            view['priority_delivery'],
            view['fee'],
            priority_tone,
        )
        project = h.button(
            0, 421, 217, 32, localized_text('today.open_project'), partial(self.open_project_card, view['job_id'])
        )
        h.button(0, 466, 103, 39, localized_text('crane.back'), h.back)
        h.button(112, 466, 141, 39, localized_text('today.wait'), self._track_freight_vehicle)
        rush = h.button(
            263,
            466,
            177,
            39,
            expedite,
            self.act_with_impact(
                expedite, view['job_id'], g.expedite_freight, view['job_id'], view['shipment'], horizon=view['horizon']
            ),
            'primary',
            enabled,
        )
        if not enabled:
            h.label(0, 346, view['reason_text'], 14, self.warning_color, wrap=434)
            h.explain_button(rush, view['reason_text'])
            return

        delta = view['days_saved']
        if delta is None:
            note = (
                localized_text('freight.forecast_through').format(day=view['through_day'])
                if view['deadline_limited']
                else localized_text('freight.horizon').format(days=view['horizon'])
            )
        elif not delta:
            note = localized_text('today.delivery_equal')
        else:
            change = self.impact_change(view['wait_delivery'], view['priority_delivery'])
            note = localized_text('freight.delivery_change').format(change=change)
        tone = self.warning_color if delta is not None and delta < 0 else self.foreground_color
        h.fit_label(0, 346, 437, note, 15, tone)
        summary, details = self.decision_impact_hint(view['job_id'], view['wait_portfolio'], view['priority_portfolio'])
        if summary:
            h.fit_label(0, 378, 437, summary, 14, self.muted_color)
        hint = localized_text('freight.forecast_window').format(day=view['through_day'])
        h.explain_button(rush, '\n'.join(text for text in (hint, details) if text))
        if blocker := view['wait_blocker'] or view['priority_blocker']:
            h.explain_button(project, blocker)

    def open_next_shift(self):
        self.h.app.auto = False
        self.page_positions['next_shift'] = 0
        scheduled = self.g._approved_shift_projects(self.g.day + 1)
        skipped = tuple(sorted(job['id'] for job in self.g.jobs if job['id'] not in scheduled)) if scheduled else ()
        self.h.open('today', self.NEXT_SHIFT_SECTION, next_shift_skip_crew=skipped, next_shift_skip_orders=())

    def toggle_next_shift_choice(self, choice, job_id):
        field = 'next_shift_skip_crew' if choice == 'crew' else 'next_shift_skip_orders'
        excluded = set(getattr(self, field))
        excluded.symmetric_difference_update((job_id,))
        setattr(self, field, tuple(sorted(excluded)))
        self.h.refresh()

    def next_shift_panel(self):
        h, g = self.h, self.g
        choices = self.next_shift_skip_crew, self.next_shift_skip_orders
        cache = self._planning_preview_cache()

        def baseline(job_id, horizon, *, portfolio):
            # The unedited plan is identical across crew and order selections.
            return self._planning_preview(
                cache,
                ('next_shift_baseline', job_id, horizon),
                partial(g._delivery_path_simulation, job_id, horizon, portfolio=portfolio),
            )

        prepare = partial(g.prepare_next_shift, *choices, baseline_forecast=baseline)
        plan = self._planning_preview(cache, ('next_shift', choices), prepare)
        day = plan['day']
        if day is None:
            self.heading_row(8, 'Shift plan')
            h.label(0, 47, plan['reason'], 15, self.muted_color, wrap=435)
            h.button(0, 465, 92, 40, 'Back', h.back)
            return

        self.display_caption(0, 6, f'Shift plan · Day {day}', 22, bold_font=True)
        h.button(321, 3, 119, 30, 'Automation', partial(h.open, 'today', 2), 'nav')
        rows = plan['rows']
        if not rows:
            self.schedule_rule(49)
            self.display_caption(0, 72, 'No active projects', 19, bold_font=True)
            h.label(
                0,
                107,
                plan['reason'] or 'Choose a contract to start planning crew and materials.',
                15,
                self.muted_color,
                wrap=425,
            )
            h.button(0, 163, 209, 39, 'Browse contracts', self.browse_offers, 'primary')
            h.button(222, 163, 218, 39, f'Advance to day {day}', h.next_day)
            return

        if not plan['reason']:
            count = len(rows)
            noun = 'project' if count == 1 else 'projects'
            h.fit_label(0, 32, 436, f'Crew changes on {plan["crew_jobs"]} of {count} {noun}', 13, self.muted_color)
        balance = round(g.cash - plan['spending'], 2)
        metrics = (
            (0, f'Orders now ({plan["lots"]})', plan['spending'], self.foreground_color),
            (224, 'Cash after orders', balance, self.warning_color if balance < 0 else self.foreground_color),
        )
        for x, label, value, tone in metrics:
            h.rect(x, 47, 216, 50, self.background_color)
            h.fit_label(x + 10, 52, 196, label, 13, self.muted_color)
            h.fit_label(x + 10, 70, 196, self.format_euros(value, 2), 18, tone, True)

        if plan['reason']:
            note = plan['reason']
        elif plan['crew_plan_changed'] and not any(row['crew_selected'] for row in rows):
            note = localized_text('shift.crew_cleared')
        elif plan['enabled']:
            note = (
                f'Orders are paid now. Crew changes take effect on day {day}.'
                if plan['lots']
                else f'Approval schedules the crew for day {day}.'
            )
        elif plan['crew_booked']:
            note = localized_text('shift.crew_booked').format(day=day)
        else:
            note = 'No changes to approve. You can advance the day.'
        h.label(0, 104, note, 13, self.warning_color if plan['reason'] else self.muted_color, wrap=438)
        if not plan['reason']:
            if plan['excluded_orders']:
                key = 'shift.excluded_with_arrivals' if plan['assumes_arrivals'] else 'shift.excluded_orders'
                h.fit_label(0, 126, 440, localized_text(key).format(day=g.last_playable_day), 13, self.warning_color)
            elif plan['assumes_arrivals']:
                h.fit_label(0, 126, 440, localized_text('shift.assumes_arrivals'), 13, self.muted_color)
        start = self.draw_pagination('next_shift', len(rows), 3, y=426) if len(rows) > 3 else 0
        for index, row in enumerate(rows[start : start + 3]):
            self.next_shift_row(148 + 92 * index, row, plan['horizon'], forecast_ready=not plan['reason'])

        self.schedule_rule(462)
        advance = 'Advance without edits' if plan['enabled'] or plan['lots'] else f'Advance to day {day}'
        advance_button = h.button(0, 473, 212, 38, advance, h.next_day, 'normal' if plan['enabled'] else 'primary')
        h.explain_button(advance_button, f'Start day {day} using the current orders and approved crew assignments.')
        h.button(
            222,
            473,
            218,
            38,
            'Approve plan',
            self.act(g.approve_next_shift, plan['revision'], *choices),
            'primary',
            plan['enabled'],
            disabled_help=(plan['reason'] or note, None),
        )

    def next_shift_row(self, y, row, horizon, *, forecast_ready):
        h = self.h
        job_id = row['id']
        h.rect(0, y, 440, 88, self.background_color)
        title = h.button(7, y + 5, 230, 25, '', partial(self.open_project_card, job_id), 'nav')
        h.fit_label(13, y + 10, 200, f'#{job_id} · {row["name"]}', 13, self.foreground_color, True)
        h.label(222, y + 8, '›', 15, self.foreground_color, True)
        h.explain_button(title, row['name'])
        crew_on, orders_on = row['crew_selected'], row['orders_selected']
        crew = h.button(
            244,
            y + 5,
            87,
            25,
            'Crew on' if crew_on else 'Crew off',
            partial(self.toggle_next_shift_choice, 'crew', job_id),
            'selected' if crew_on else 'normal',
        )
        changes = ' · '.join(f'{label} {count:+d}' for label, count in row['crew_changes'])
        h.explain_button(crew, changes or 'Manual assignments are preserved.')
        orders = row['orders']
        order_button = ('Orders on' if orders_on else 'Orders off') if orders else 'No orders'
        buy = h.button(
            337,
            y + 5,
            96,
            25,
            order_button,
            partial(self.toggle_next_shift_choice, 'orders', job_id),
            'selected' if orders_on else 'normal',
            bool(orders),
        )
        if orders:
            details = ' · '.join(
                f'{lot["quantity"]:,} {unit_label(RESOURCE_INFO[lot["key"]]["unit"], lot["quantity"])} {RESOURCE_INFO[lot["key"]]["label"]}'
                for lot in orders
            )
            supplier = SUPPLIERS[orders[0]['supplier']]['label']
            h.explain_button(buy, f'{supplier} · {details}')

        workers = f'{row["workers_before"]} → {row["workers_after"]}'
        if forecast_ready:
            crew_text = f'Crew {workers} · Naval architect {"assigned" if row["engineer_after"] else "needed"}'
        else:
            crew_text = f'Current crew {row["workers_before"]} · Review the plan before dispatch'
        h.fit_label(13, y + 33, 416, crew_text, 13, self.foreground_color)
        if orders:
            arrival = max(lot['arrival'] for lot in orders)
            money, count = self.format_euros(row['spending'], 2), len(orders)
            order_text = (
                f'Material lots {count} · {money} · Last arrival day {arrival}' if orders_on else 'Orders excluded'
            )
        elif row['excluded_orders']:
            order_text = localized_text('planning.late_orders')
        else:
            order_text = 'No material orders proposed'
        h.fit_label(13, y + 50, 416, order_text, 13, self.muted_color)
        if 'delivery_before' in row:
            before, after = row['delivery_before'], row['delivery_after']

            def date(value):
                return f'day {value}' if value is not None else 'unknown'

            no_estimate = (
                localized_text('planning.no_estimate').format(day=horizon)
                if self.g.timed_session
                else 'No delivery estimate within 45 days'
            )
            estimate = (
                f'Delivery estimate {date(before)} → {date(after)}'
                if before is not None or after is not None
                else no_estimate
            )
            h.fit_label(13, y + 67, 416, estimate, 13, self.muted_color)

    def today_overview_panel(self):
        g, h = self.g, self.h
        sec = self.section_positions.get('today', 0)
        if sec == self.TODAY_ALERT_SECTION:
            self.today_alert_list()
            return
        if sec == self.NEXT_SHIFT_SECTION:
            self.next_shift_panel()
            return
        if sec == 3:
            self.today_freight_panel()
            return
        if sec == 1:
            self.shift_summary_panel()
            return
        if sec == 2:
            self.automation_panel()
            return

        step = g.first_delivery_step() if self.first_delivery_guide_active() else None
        queue = self.visible_today_actions(limit=None)
        contract_action = self.next_contract_action() if g.jobs or g.completed else None
        if step:
            self._today_onboarding(step, queue, contract_action)
            return
        show_shift_link = True
        if queue:
            self._today_primary_action(queue[0])
            queue = queue[1:]
        else:
            show_shift_link = self._today_clear_shift(contract_action)
            if show_shift_link:
                contract_action = None

        actions = queue[:2]
        shortcuts = 169
        if actions:
            self.heading_row(170, localized_text('today.other_alerts'))
            if len(queue) > len(actions):
                h.button(
                    294,
                    163,
                    146,
                    27,
                    localized_text('today.all_button'),
                    partial(h.open, 'today', self.TODAY_ALERT_SECTION),
                )
            for index, action in enumerate(actions):
                h._today_row(0, 197 + 69 * index, 440, action, compact=False)
            shortcuts = 203 + 69 * len(actions)

        self.schedule_rule(shortcuts)
        guided_shortcut = not step and not g.completed and g._check_open() and h.mode_snapshot['state'] == 'playing'
        if g.growth_goal:
            self.growth_today_banner(shortcuts + 8, guided_shortcut)
            shortcuts += 46
        self.heading_row(shortcuts + 12, localized_text('today.plan_shift'))
        if not g.growth_goal:
            h.button(146, shortcuts + 6, 143, 25, localized_text('growth.open'), self.open_growth_goal)
            if guided_shortcut:
                h.button(297, shortcuts + 6, 143, 25, localized_text('today.guide_button'), partial(h.open, 'guide'))
        self._today_shift_links(shortcuts + 38, contract_action, show_shift_link=show_shift_link)

    def _today_shift_links(self, y, contract_action=None, *, show_shift_link=True):
        h = self.h
        quick = (
            ('Prepare next shift', self.open_next_shift),
            (
                localized_text('today.calendar'),
                partial(h.open, 'calendar', 0, calendar_first_day=None, calendar_day_pick=None, calendar_page_pick=0),
            ),
            (localized_text('today.shift'), self.open_shift_review),
        )
        links = quick if show_shift_link else quick[1:]
        width = 444 / len(links)
        for index, (caption, action) in enumerate(links):
            h.button(width * index, y, width - 4, 37, caption, action)
        if contract_action is not None:
            caption, open_plan = contract_action
            h.button(0, y + 43, 440, 36, caption, open_plan, enabled=not h.modal)

    def today_alert_list(self):
        h = self.h
        actions = self.visible_today_actions(limit=None)
        self.heading_row(8, localized_text('today.all_title'))
        h.button(294, 2, 146, 29, localized_text('today.back'), h.back)
        if not actions:
            self.display_caption(0, 52, localized_text('menus.today.text_line.1'), 18, bold_font=True)
            return
        self.display_caption(0, 29, localized_text('today.open_count').format(count=len(actions)), 13, self.muted_color)
        page_size = 6
        start = self.draw_pagination('today_alerts', len(actions), page_size, y=470) if len(actions) > page_size else 0
        for index, action in enumerate(actions[start : start + page_size]):
            h._today_row(0, 50 + 69 * index, 440, action, compact=False)
