"""Operations screens and player actions."""

from functools import partial

from panda3d.core import TextNode

from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.trades import SCHEDULING_POLICIES
from yard_sim.catalogs.workshops import PAINT_CONTRACTORS, SHOP_TYPES
from yard_sim.presentation.labels import display_weather, format_number
from yard_sim.resources import localized_text


class OperationsMenu:
    def open_harbor_operations(self, current_page_position):
        self.h.open('operations', current_page_position)

    def open_outsource_options(self, job_id):
        self.h.open('outsourcing', 0, on_open=partial(self.select_job, job_id))

    def _paint_delivery_label(self, day):
        return (
            localized_text('outsource.day').format(day=day) if day is not None else localized_text('outsource.unknown')
        )

    def outsource_panel(self):
        g, h = self.g, self.h
        job = g._job(self.current_project)
        if not job:
            h.label(0, 52, localized_text('outsource.unavailable'), 16, self.muted_color, wrap=435)
            return
        name = localized_text('project.list_job').format(name=job['name'], number=job['id'])
        h.fit_label(0, 4, 440, name, 21, self.foreground_color, True)
        order = job.get('paint_order')
        if order:
            self.heading_row(54, localized_text('outsource.title_menu'))
            self.display_caption(0, 85, g.paint_outsource_status(job), 19, self.foreground_color, True)
            vendor = PAINT_CONTRACTORS[order['vendor']]['name']
            self.display_caption(0, 117, vendor, 16, self.muted_color)
            money = localized_text('outsource.cost_paid').format(cost=self.format_euros(order['cost']))
            self.display_caption(0, 145, money, 16, self.muted_color)
            if 'dispatch_day' in order:
                dates = localized_text('operations.paint_dates').format(
                    dispatch=order['dispatch_day'],
                    work=order['work_day'],
                    finish=order['finish_day'],
                    returned=order['return_day'],
                )
                h.fit_label(0, 171, 435, dates, 14, self.muted_color)
            if g.paint_outsource_pending(job):
                h.label(0, 197, localized_text('outsource.watching'), 15, self.muted_color, wrap=435)
                h.label(0, 241, localized_text('outsource.cancel'), 14, self.muted_color, wrap=435)
            h.button(
                0, 320, 212, 40, localized_text('outsource.open_project'), partial(self.open_project_card, job['id'])
            )
            return

        quotes = g.paint_outsource_quotes(job)
        if not quotes:
            h.label(0, 52, localized_text('outsource.unavailable'), 16, self.muted_color, wrap=435)
            h.button(
                0, 124, 212, 40, localized_text('outsource.open_project'), partial(self.open_project_card, job['id'])
            )
            return
        h.label(0, 36, localized_text('outsource.description'), 15, self.muted_color, wrap=437)
        previews = self._planning_preview_cache()
        job_id = job['id']
        current = self._planning_preview(previews, ('paint', job_id), partial(g.paint_delivery_forecast, job_id))
        h.rect(0, 92, 440, 146, self.background_color)
        self.display_caption(11, 100, localized_text('outsource.location'), 16, self.foreground_color, True)
        h.fit_label(
            429, 100, 150, self._paint_delivery_label(current), 15, self.foreground_color, True
        ).node().setAlign(TextNode.ARight)
        self.display_caption(11, 125, localized_text('outsource.no_investment'), 13, self.muted_color)
        self.schedule_rule(151)
        can_expand = g._check_open() and g.shop_capacity('painting') < 3 and g.cash >= g.shop_cost('painting')
        self.display_caption(11, 158, localized_text('outsource.expand'), 15, self.foreground_color, True)
        expanded = (
            self._planning_preview(previews, ('paint_expand', job_id), partial(g.paint_expansion_delivery, job_id))
            if can_expand
            else None
        )
        h.fit_label(
            429, 158, 150, self._paint_delivery_label(expanded), 15, self.foreground_color, True
        ).node().setAlign(TextNode.ARight)
        if g.shop_capacity('painting') >= 3:
            option = localized_text('outsource.expansion_full')
        else:
            option = localized_text('outsource.expansion').format(
                cost=self.format_euros(g.shop_cost('painting')), count=g.shop_capacity('painting') + 1
            )
        h.fit_label(11, 193, 244, option, 13, self.muted_color)
        widget = h.button(
            280,
            185,
            148,
            32,
            localized_text('outsource.expand_button'),
            partial(self.open_workshop, 'painting'),
            enabled=g.shop_capacity('painting') < 3,
        )
        if not can_expand:
            h.explain_button(widget, localized_text('outsource.expansion_unavailable'))
        for index, quote in enumerate(quotes):
            y = 251 + 93 * index
            h.rect(0, y, 440, 84, self.background_color)
            self.display_caption(11, y + 7, quote['name'], 16, self.foreground_color, True)
            self.display_caption(302, y + 7, self.format_euros(quote['cost']), 16, self.foreground_color, True)
            terms = localized_text('operations.paint_terms').format(
                day=quote['return_day'], wait=quote['wait_days'], risk=format_number(100 * quote['risk'])
            )
            h.fit_label(11, y + 34, 418, terms, 13, self.muted_color)
            projected = (
                self._planning_preview(
                    previews,
                    ('paint_vendor', job_id, quote['vendor']),
                    partial(g.paint_vendor_delivery, job_id, quote['vendor']),
                )
                if quote['enabled']
                else None
            )
            h.fit_label(11, y + 57, 253, self._paint_delivery_label(projected), 14, self.foreground_color, True)
            action = self.act(g.start_paint_outsource, job['id'], quote['vendor'])
            booking = h.button(
                280, y + 52, 148, 25, localized_text('outsource.book'), action, 'primary', quote['enabled']
            )
            dates = localized_text('operations.paint_dates').format(
                dispatch=quote['dispatch_day'],
                work=quote['work_day'],
                finish=quote['finish_day'],
                returned=quote['return_day'],
            )
            h.explain_button(booking, quote['reason'] or dates)
        h.label(0, 446, localized_text('outsource.forecast'), 13, self.muted_color, wrap=435)
        h.button(0, 474, 214, 31, localized_text('outsource.open_project'), partial(self.open_project_card, job['id']))

    def open_project_card(self, jid, sec=0, *, automatic_load=False):
        self.h.open(
            'production',
            sec,
            on_open=partial(self.select_job, jid),
            automatic_load=automatic_load,
            project_decision_id=None,
        )

    def operations_panel(self):
        sec = self.menu_tabs(
            'operations',
            [
                localized_text('menus.operations.section.tab_labels.1'),
                localized_text('menus.operations.section.tab_labels.2'),
                localized_text('menus.operations.section.tab_labels.3'),
                localized_text('menus.operations.section.tab_labels.4'),
            ],
        )
        if sec == 0 and self.show_crane_shift_details:
            self.crane_shift_panel()
            return
        (self.movement_panel, self.refit_transfer_panel, self.logistics_panel, self.yard_service_panel)[sec]()

    def project_picker(self, y, item_key, yard_projects, heading_text, *, remember_default=True):
        "Browse up to six projects while keeping the selection by project ID."
        h = self.h
        self.heading_row(y, heading_text)
        if not yard_projects:
            self.display_caption(0, y + 26, localized_text('menus.project_picker.text_line.1'), 16, self.muted_color)
            return None
        previous = getattr(self, item_key)
        i = next((n for n, j in enumerate(yard_projects) if j['id'] == previous), 0)
        j = yard_projects[i]
        if remember_default:
            setattr(self, item_key, j['id'])
        name = j['name']
        worksite = f'{self.worksite_label(j)}   ·   {j["workers"]} production workers'
        next_x = 319
        title = h.fit_label(0, y + 25, next_x - 12, name, 16, self.foreground_color, True)
        detail = h.fit_label(0, y + 48, next_x - 12, worksite, 14, self.muted_color)
        other_entry = yard_projects[(i + 1) % len(yard_projects)]
        next_button = h.button(
            next_x,
            y + 22,
            440 - next_x,
            32,
            f'{i + 1}/{len(yard_projects)}   Next',
            partial(self.select_list_item, item_key, other_entry['id']),
            enabled=len(yard_projects) > 1,
        )
        if title.node().getText() != name or detail.node().getText() != worksite:
            h.explain_button(next_button, '\n'.join((name, worksite)))
        return j

    def open_crane_shift(self, job_id=None):
        self.h.open('operations', 0, show_crane_shift_details=True, crane_priority_pick=job_id)

    def choose_crane_shift(self, job_id):
        self.crane_priority_pick = job_id
        self.h.refresh()

    @staticmethod
    def crane_shift_hour(hour, crane):
        if hour is None:
            return localized_text('menus.crane_shift_hour.1')
        return localized_text('crane.slot_start').format(crane=crane, start=hour)

    def crane_shift_panel(self):
        g, h = self.g, self.h
        plan = g.crane_shift_plan()

        def fit(y, text, size, color, width=438):
            label = h.label(0, y, text, size, color, True)
            label.setScale(min(size, width / max(1, label.node().getWidth())))

        self.heading_row(51, localized_text('menus.crane_shift.heading.1'))
        if plan['day'] is None:
            h.label(0, 94, plan['stopped'], 16, self.warning_color, wrap=435)
            h.button(225, 474, 215, 34, localized_text('menus.crane_shift.button.5'), h.back)
            return
        self.display_caption(
            0,
            78,
            localized_text('crane.shift_summary').format(
                day=plan['day'],
                cranes=plan['cranes'],
                hours=plan['available'],
                weather=display_weather(plan['weather']),
            ),
            16,
            bold_font=True,
        )
        if plan['stopped']:
            h.label(0, 112, plan['stopped'], 16, self.warning_color, wrap=435)
        elif plan['maintenance']:
            self.display_caption(0, 105, localized_text('crane.maintenance'), 14, self.muted_color)
        elif plan['conflict']:
            self.display_caption(0, 105, localized_text('menus.crane_shift.text_line.2'), 14, self.warning_color)
        else:
            self.display_caption(
                0,
                105,
                localized_text('menus.crane_shift.text_line.format.1').format(
                    policy=SCHEDULING_POLICIES[g.scheduling_policy]
                ),
                14,
                self.muted_color,
            )

        queue = plan['queue']
        choices, pinned = plan['choices'], plan['selected']
        names = {row['job_id']: f'#{row["job_id"]} · {row["name"]}' for row in queue}
        pick = self.crane_priority_pick
        if pick not in choices:
            pick = (
                pinned
                if pinned in choices
                else next(
                    (
                        row['job_id']
                        for row in plan['automatic']
                        if row['start_hour'] is None and row['job_id'] in choices
                    ),
                    next(iter(choices), None),
                )
            )
        if not queue:
            self.display_caption(0, 162, localized_text('menus.crane_shift.text_line.3'), 16, self.muted_color)
        elif not plan['stopped']:
            start = self.draw_pagination('crane_shift', len(queue), 2, y=264) if len(queue) > 2 else 0
            for index, row in enumerate(queue[start : start + 2]):
                y = 137 + index * 61
                job_id, hour = row['job_id'], row['start_hour']
                action = (
                    localized_text('menus.crane_shift.action.1')
                    if row['action'] == 'launch'
                    else localized_text('menus.crane_shift.action.2')
                )
                fit(y, names[job_id], 15, self.foreground_color, width=314)
                shift = row['reason'] if hour is None else self._crane_slot_text(row['crane'], hour, row['end_hour'])
                window = row.get('tide_window')
                operation = f'{action} · {row["hours"]} hr · {shift}'
                color = self.warning_color if hour is None else self.muted_color
                if window:
                    h.fit_label(0, y + 23, 313, operation, 13, color)
                    caption = localized_text('operations.tide_window').format(start=window[0], end=window[1])
                    h.fit_label(0, y + 41, 314, caption, 12, self.muted_color)
                else:
                    h.label(0, y + 23, operation, 13, color, wrap=313)
                if job_id in choices:
                    h.button(
                        327,
                        y + 1,
                        113,
                        30,
                        localized_text('menus.crane_shift.button.1'),
                        partial(self.choose_crane_shift, job_id),
                        'selected' if pick == job_id else 'normal',
                    )
                else:
                    h.button(
                        327,
                        y + 1,
                        113,
                        30,
                        localized_text('menus.crane_shift.button.2'),
                        partial(self.open_project_card, job_id),
                    )

        if pick in choices:
            fit(306, localized_text('menus.crane_shift.format.1').format(name=names[pick]), 14, self.accent_color)
            outcomes = g.crane_shift_outcomes(plan, pick)
            if not outcomes:
                self.display_caption(0, 336, localized_text('menus.crane_shift.text_line.4'), 14, self.muted_color)
            for index, result in enumerate(outcomes):
                y = 331 + index * 48
                before, after = (
                    self.crane_shift_hour(result[key], result[key + '_crane']) for key in ('before', 'after')
                )
                fit(
                    y,
                    localized_text('menus.crane_shift.format.2').format(
                        name=names[result['job_id']], before=before, after=after
                    ),
                    13,
                    self.foreground_color,
                )
                earlier, later = (result[key] for key in ('before_delivery', 'after_delivery'))
                if earlier is not None and later is not None:
                    text = localized_text('menus.crane_shift.text.format.1').format(
                        before=earlier, after=later, due=result['due']
                    )
                    color = self.warning_color if later > result['due'] else self.muted_color
                else:
                    text = localized_text('menus.crane_shift.text.format.2').format(due=result['due'])
                    color = self.muted_color
                self.display_caption(0, y + 19, text, 12, color)
            h.label(0, 425, localized_text('menus.crane_shift.label.1'), 12, self.muted_color, wrap=432)
        if pinned is not None:
            fit(450, localized_text('menus.crane_shift.format.3').format(name=names[pinned]), 13, self.accent_color)
        elif plan['manager_selected'] is not None:
            fit(450, localized_text('ops.crane_plan').format(id=plan['manager_selected']), 13, self.accent_color)
        if pick in choices:
            h.button(
                0,
                474,
                215,
                34,
                localized_text('menus.crane_shift.button.3'),
                self.act(g.set_crane_shift_priority, pick),
                'primary',
                enabled=pick != pinned,
            )
        if pinned is not None:
            h.button(
                225,
                474,
                215,
                34,
                localized_text('menus.crane_shift.button.4'),
                self.act(g.set_crane_shift_priority, None),
            )
        else:
            h.button(225, 474, 215, 34, localized_text('menus.crane_shift.button.5'), h.back)

    def movement_panel(self):
        g, h = self.g, self.h
        self.heading_row(51, localized_text('menus.movement.heading.1'))
        berthed, reservations = g.berth_assignments()
        for col, (loc, n, title) in enumerate(
            [
                ('slipway', g.slipways, localized_text('menus.movement.1')),
                ('dock', g.bays, localized_text('menus.movement.2')),
            ]
        ):
            x = col * 224
            active_jobs = berthed if loc == 'dock' else {j['bay']: j for j in g.jobs if j['location'] == loc}
            reserved = reservations if loc == 'dock' else {}
            h.rect(x, 75, 216, 32, self.background_color)
            h.fit_label(x + 8, 82, 137, title, 18, self.foreground_color, True)
            count = f'{len(active_jobs.keys() | reserved.keys())}/{n}'
            h.label(x + 208, 83, count, 16, self.foreground_color, True).node().setAlign(TextNode.ARight)
            for i in range(n):
                job = active_jobs.get(i) or reserved.get(i)
                prefix = (
                    localized_text('menus.movement.prefix.1')
                    if loc == 'slipway'
                    else localized_text('menus.movement.prefix.2')
                )
                action = (
                    partial(self.open_project_card, job['id'])
                    if job
                    else (partial(h.focus_dry, i) if loc == 'slipway' else partial(h.focus, i))
                )
                width = (215 - 4 * (n - 1)) / n
                style = 'selected' if i in active_jobs else 'gold' if job else 'normal'
                button = h.button(x + i * (width + 4), 114, width, 35, f'{prefix}{i + 1:02}', action, style)
                if i in reserved:
                    h.explain_button(button, f'Reserved for return · {reserved[i]["name"]}')
        if g.dry_dock_ready:
            project = next((job for job in g.jobs if job['location'] == 'drydock'), None)
            label = localized_text('mega.ops_full') if project else localized_text('mega.ops_free')
            self.display_caption(0, 164, label, 15, self.muted_color)
            h.button(230, 158, 210, 29, localized_text('mega.title'), self.open_mega_yard)
        else:
            self.display_caption(0, 164, localized_text('menus.movement.text_line.1'), 14, self.muted_color)
        self.schedule_rule(193)
        plan = g.crane_shift_plan()
        if plan['day'] is None:
            self.heading_row(206, localized_text('menus.crane_shift.heading.1'))
            h.label(0, 250, plan['stopped'], 16, self.warning_color, wrap=435)
            return
        work_queue = plan['queue']
        maintenance_hours, hour_count = plan['maintenance'], plan['available']
        self.heading_row(
            206, localized_text('crane.ops_summary').format(day=plan['day'], cranes=plan['cranes'], hours=hour_count)
        )
        forecast_label = localized_text('weather.ops_link').format(weather=display_weather(g.weather_forecast()))
        h.button(0, 225, 216, 29, forecast_label, self.open_marine_forecast, 'nav')
        h.button(
            224,
            225,
            216,
            29,
            localized_text('menus.movement.button.2'),
            self.open_crane_shift,
            'primary' if plan['conflict'] else 'normal',
        )
        if maintenance_hours:
            h.button(
                224,
                258,
                216,
                23,
                localized_text('crane.maintenance'),
                partial(self.open_equipment_maintenance, 'crane'),
            )
        queue_policy = localized_text('menus.movement.label.format.1').format(
            policy=SCHEDULING_POLICIES[g.scheduling_policy]
        )
        h.fit_label(0, 263, 216 if maintenance_hours else 440, queue_policy, 13, self.muted_color)
        reservation_record = g.crane_reservation
        if not work_queue:
            self.draw_paragraph(
                0,
                289,
                [
                    localized_text('menus.movement.paragraph.1'),
                    localized_text('menus.movement.paragraph.2'),
                    localized_text('menus.movement.paragraph.3'),
                ],
                15,
            )
            h.button(0, 467, 440, 38, localized_text('menus.movement.button.3'), h.next_day, 'primary', g._check_open())
            return
        start = self.draw_pagination('crane_queue', len(work_queue), 2)
        for i, e in enumerate(work_queue[start : start + 2]):
            y = 281 + i * 91
            caption_text = (
                localized_text('menus.movement.display_label.1')
                if e['action'] == 'launch'
                else localized_text('menus.movement.display_label.2')
            )
            self.display_caption(0, y, f'{caption_text}  ·  {e["hours"]} hr', 17, bold_font=True)
            h.fit_label(0, y + 25, 298, e['name'], 14, self.muted_color)
            booked_day_value = e['start_hour'] is not None
            msg = self._crane_slot_text(e['crane'], e['start_hour'], e['end_hour']) if booked_day_value else e['reason']
            self.h.label(0, y + 48, msg, 13, self.positive_color if booked_day_value else self.warning_color, wrap=298)
            is_scheduled = bool(
                reservation_record
                and reservation_record['job_id'] == e['job_id']
                and reservation_record['action'] == e['action']
            )
            if e.get('repair_kit_needed'):
                h.button(
                    309,
                    y + 13,
                    131,
                    36,
                    localized_text('repair.order_button'),
                    partial(self.open_equipment_maintenance, 'crane_repair'),
                )
            elif not e['ready']:
                h.button(
                    309,
                    y + 13,
                    131,
                    36,
                    localized_text('menus.movement.button.4'),
                    partial(self.open_project_card, e['job_id']),
                )
            elif g.scheduling_policy == 'manual':
                h.button(
                    309,
                    y + 13,
                    131,
                    36,
                    localized_text('menus.movement.button.5')
                    if is_scheduled
                    else localized_text('menus.movement.button.6'),
                    self.act(g.reserve_crane, e['job_id'], e['action']),
                    'selected' if is_scheduled else 'normal',
                    g._check_open(),
                )
            else:
                h.button(
                    309,
                    y + 13,
                    131,
                    36,
                    localized_text('menus.movement.button.7'),
                    partial(self.open_crane_shift, e['job_id']),
                )
            if e['action'] == 'launch':
                # One click from the waiting launch to its weather and tide windows over the next shifts.
                h.button(
                    309,
                    y + 53,
                    131,
                    24,
                    localized_text('marine_plan.windows_link'),
                    partial(self.open_marine_plan, e['job_id']),
                    'nav',
                )
            self.schedule_rule(y + 81)

    @staticmethod
    def estimate_panel(field_value):
        return localized_text('menus.estimate.1') if field_value is None else f'{field_value} days'

    def refit_transfer_panel(self):
        g, h = self.g, self.h
        active_jobs = [j for j in g.jobs if j['status'] == 'active']
        if len(active_jobs) < 2:
            h.fit_label(0, 51, 440, localized_text('menus.transfers.text_line.1'), 20, self.foreground_color, True)
            h.label(0, 90, localized_text('menus.transfers.paragraph.1'), 16, self.foreground_color, wrap=440)
            assignment_help = ' '.join(localized_text(f'menus.transfers.paragraph.{n}') for n in (2, 3))
            h.label(0, 121, assignment_help, 15, self.muted_color, wrap=440)
            h.button(
                0,
                467,
                440,
                38,
                localized_text('menus.transfers.button.1'),
                partial(self.open_yard_staff, active_jobs[0]['id'] if active_jobs else None),
                'primary',
            )
            return
        origin = self.project_picker(
            52, 'source_position', active_jobs, localized_text('menus.transfers.origin.project_picker.1')
        )
        destinations = [j for j in active_jobs if j['id'] != origin['id']]
        destination = self.project_picker(
            139, 'route_destination', destinations, localized_text('menus.transfers.destination.project_picker.1')
        )
        self.trade_buttons(229)
        role = self.category_pick
        assigned_count = origin['crew'][role]
        self.display_caption(
            0, 283, f'{self.crew_trade_panel(role)} · {assigned_count} on source project', 16, self.muted_color
        )
        self.heading_row(325, localized_text('menus.transfers.heading.1'))
        first_prior_value, first_later_value, second_prior_value, second_later_value = g.transfer_preview(
            origin['id'], destination['id'], role
        )
        for i, (caption_text, a, b) in enumerate(
            [
                (localized_text('menus.transfers.1'), first_prior_value, first_later_value),
                (localized_text('menus.transfers.2'), second_prior_value, second_later_value),
            ]
        ):
            y = 358 + i * 35
            h.fit_label(0, y, 72, caption_text, 16, self.foreground_color, True)
            h.fit_label(82, y, 200, f'{self.estimate_panel(a)}  →  {self.estimate_panel(b)}', 15, self.muted_color)
            if a is not None and b is not None:
                delta = b - a
                evaluated_effect = (
                    f'+{delta} days of delay'
                    if delta > 0
                    else (f'{-delta} days saved' if delta < 0 else localized_text('menus.transfers.effect.1'))
                )
                ink = self.coral if delta > 0 else self.positive_color
                h.fit_label(440, y, 148, evaluated_effect, 14, ink).node().setAlign(TextNode.ARight)
        h.button(
            0,
            467,
            440,
            38,
            localized_text('menus.transfers.button.2'),
            self.act(g.transfer_specialist, origin['id'], destination['id'], role),
            'primary',
            assigned_count > 0 and g._check_open(),
        )

    def logistics_panel(self):
        g, h = self.g, self.h
        active_jobs = [j for j in g.jobs if j['status'] == 'active']
        self.heading_row(51, localized_text('menus.logistics.heading.1'))
        self.display_caption(0, 77, f'{len(g.shipments)} shipments en route to Inventory', 19, bold_font=True)
        h.button(
            0, 116, 142, 34, localized_text('menus.logistics.button.1'), partial(self.change_section, 'inventory', 0)
        )
        h.button(149, 116, 142, 34, localized_text('menus.logistics.button.2'), self.view_shipment_list)
        h.button(298, 116, 142, 34, localized_text('menus.logistics.button.3'), self.open_dock_log)
        self.schedule_rule(173)
        j = self.project_picker(
            192, 'logistics_project_id', active_jobs, localized_text('menus.logistics.j.project_picker.1')
        )
        if j:
            chosen_entry = g.priority_id == j['id']
            missing_count = g.stage_needs(j)
            self.display_caption(0, 282, localized_text('menus.logistics.text_line.1'), 16, bold_font=True)
            display_caption = ', '.join(
                f'{RESOURCE_INFO[k]["label"]} {self.numeric_text(v)} {RESOURCE_INFO[k]["unit"]}'
                for k, v in missing_count.items()
            )
            h.label(
                0,
                310,
                display_caption or localized_text('menus.logistics.label.1'),
                15,
                self.warning_color if missing_count else self.positive_color,
                wrap=433,
            )
            h.button(
                0, 467, 216, 38, localized_text('menus.logistics.button.4'), partial(self.open_project_card, j['id'], 1)
            )
            if g.scheduling_policy == 'manual':
                priority_rules = '\n'.join(
                    (localized_text('menus.logistics.paragraph.1'), localized_text('menus.logistics.paragraph.2'))
                )
                h.label(0, 376, priority_rules, 14, self.muted_color, wrap=433)
                h.button(
                    224,
                    467,
                    216,
                    38,
                    localized_text('menus.logistics.button.5')
                    if chosen_entry
                    else localized_text('menus.logistics.button.6'),
                    self.act(g.set_priority, j['id']),
                    'selected' if chosen_entry else 'primary',
                    g._check_open(),
                )
            else:
                self.display_caption(
                    0,
                    379,
                    localized_text('menus.logistics.text_line.2') + SCHEDULING_POLICIES[g.scheduling_policy],
                    15,
                    self.foreground_color,
                )
                h.button(224, 467, 216, 38, localized_text('menus.logistics.button.7'), self.open_planning_menu)
        else:
            self.display_caption(0, 290, localized_text('menus.logistics.text_line.3'), 15, self.muted_color)

    def open_dock_log(self):
        self.h.open('journal', 2)

    def view_shipment_list(self):
        self.h.open('inventory', 1, show_receipts=False, shipment_pick=None)

    def yard_service_panel(self):
        g, h = self.g, self.h
        self.heading_row(51, localized_text('menus.services.heading.1'))
        for i, (name, v, color_value) in enumerate(
            [
                (localized_text('menus.services.1'), g.fatigue, self.warning_color),
                (localized_text('menus.services.2'), g.maintenance_score, self.positive_color),
                (localized_text('menus.services.3'), g.incident_risk(), self.coral),
            ]
        ):
            y = 85 + i * 39
            h.fit_label(0, y, 216, name, 16, self.foreground_color, True)
            h.label(294, y, f'{self.numeric_text(v, 1)}%', 15, color_value).node().setAlign(TextNode.ARight)
            h.bar(306, y + 7, 134, 6, v / 100, color_value)
        h.button(
            0, 217, 216, 35, localized_text('maintenance.open_center'), partial(self.open_equipment_maintenance, None)
        )
        h.button(224, 217, 216, 35, localized_text('menus.services.button.2'), self.open_crew_shifts)
        self.schedule_rule(271)
        self.heading_row(288, localized_text('menus.services.heading.2'))
        names = {
            'workshop': localized_text('menus.services.display_names.workshop.1'),
            'berths': localized_text('menus.services.display_names.berths.1'),
            'channel': localized_text('menus.services.display_names.channel.1'),
        }
        for i, k in enumerate(names):
            h.button(
                i * 149,
                320,
                142,
                35,
                names[k],
                partial(self.select_list_item, 'area_name', k),
                'selected' if self.area_name == k else 'normal',
            )
        level = g.zones[self.area_name]
        self.display_caption(
            0, 377, f'{names[self.area_name]}   ·   Pollution {self.numeric_text(level, 1)}/100', 16, bold_font=True
        )
        self.display_caption(0, 407, 'Tide now', 14, self.muted_color)
        trend = h._tide_readout[1].node().getText()
        h._service_tide_direction = h.label(79, 407, trend, 14, self.foreground_color, True)
        self.display_caption(0, 432, 'Cleanup reduces pollution by up to 14 points.', 14, self.muted_color)
        h.button(
            0,
            467,
            440,
            38,
            localized_text('menus.services.button.3'),
            self.act(g.clean_zone, self.area_name),
            'primary',
            level > 0 and g.cash >= 700 and g._check_open(),
        )

    def shared_crane_areas(self):
        g, h = self.g, self.h
        key = self.workshop_pick
        for i, k in enumerate(SHOP_TYPES):
            h.button(
                i * 149,
                51,
                142,
                36,
                SHOP_TYPES[k]['label'],
                partial(self.select_list_item, 'workshop_pick', k),
                'selected' if k == key else 'normal',
            )
        increase_amount = 5 * (g.shop_levels[key] - 1)
        self.display_caption(0, 107, f'Level {g.shop_levels[key]} / 3', 14, self.muted_color)
        industrial = g.industrial_workshop_report() if g.admin_employed('industrial_engineer') else None
        if industrial:
            label = localized_text('industrial.workshop_bonus').format(percent=industrial['bonus_percent'])
            h.label(438, 107, label, 13, self.foreground_color, True).node().setAlign(TextNode.ARight)
        self.display_caption(
            0, 141, f'{g.shop_capacity(key)} workstations   ·   Speed bonus +{increase_amount}%', 19, bold_font=True
        )
        h.label(0, 175, SHOP_TYPES[key]['description'], 14, self.muted_color, wrap=434)
        work_queue = g.shop_queue(key)
        self.display_caption(
            0,
            210,
            f'Last shift {len(g.shop_usage[key])}/{g.shop_capacity(key)} stations used  ·  Wait {g.shop_waits[key]} project-days',
            13,
            self.muted_color,
        )
        h.fit_label(
            0, 234, 220 if industrial else 440, f'PROJECTS QUEUED · {len(work_queue)}', 13, self.muted_color, True
        )
        if industrial:
            queue = industrial['rows'][key]
            diagnosis = (
                localized_text('industrial.workshop_closed')
                if industrial['stopped']
                else localized_text('industrial.workshop_queue').format(**queue)
            )
            ink = self.warning_color if queue['waiting'] or industrial['stopped'] else self.muted_color
            h.fit_label(438, 234, 210, diagnosis, 12, ink, minimum=10).node().setAlign(TextNode.ARight)
        if work_queue:
            n = next((i for i, j in enumerate(work_queue) if j['id'] == self.workshop_project), 0)
            j = work_queue[n]
            self.workshop_project = j['id']
            self.display_caption(0, 257, j['name'], 17, bold_font=True)
            label_marker = localized_text('menus.shared_spaces.mark.1') if g.shop_reservations[key] == j['id'] else ''
            self.display_caption(0, 283, f'Position {n + 1} / {len(work_queue)}{label_marker}', 14, self.muted_color)
            h.button(
                349,
                251,
                91,
                33,
                localized_text('menus.shared_spaces.button.1'),
                partial(self.select_list_item, 'workshop_project', work_queue[(n + 1) % len(work_queue)]['id']),
                enabled=len(work_queue) > 1,
            )
            reserved_item = g.shop_reservations[key] == j['id']
            manual = g.scheduling_policy == 'manual'
            h.button(
                0,
                319,
                215,
                36,
                localized_text('menus.shared_spaces.button.2')
                if reserved_item
                else localized_text('menus.shared_spaces.button.3'),
                self.act(g.reserve_shop, key, 0 if reserved_item else j['id']),
                'normal',
                manual and g._check_open(),
            )
            delayed_item = g.project_deferred_on(j['id'], g.day + 1)
            deadline = g.project_work_deadline_reason(g.day + 1)
            caption = localized_text('menus.shared_spaces.button.4' if delayed_item else 'menus.shared_spaces.button.5')
            postpone = h.button(
                223,
                319,
                217,
                36,
                caption,
                self.act(g.postpone_job, j['id']),
                'normal',
                g._check_open() and not deadline,
            )
            if deadline:
                h.explain_button(postpone, deadline)
            if not manual:
                self.display_caption(0, 367, localized_text('menus.shared_spaces.text_line.1'), 13, self.warning_color)
        else:
            self.display_caption(0, 269, localized_text('menus.shared_spaces.text_line.2'), 17, self.muted_color)
        price_amount = g.shop_cost(key)
        maximum_value = g.shop_levels[key] >= 3
        self.schedule_rule(394)
        h.button(220, 414, 220, 33, localized_text('menus.shared_spaces.button.7'), self.open_planning_menu)
        if site := g.facility_construction_site('shop', key):
            h.button(
                0,
                414,
                212,
                33,
                localized_text('construction.view_site'),
                partial(h.app.focus_construction_site, 'shop', key),
                'primary',
            )
            self.facility_construction_progress(site, 0, 473, 440)
            return
        h.button(
            0, 414, 212, 33, localized_text('menus.shared_spaces.button.6'), partial(self.view_workshop_in_yard, key)
        )
        days = g.facility_construction_duration('shop', key)
        deadline = g.investment_deadline_reason(g.day + days)
        caption = (
            localized_text('menus.shared_spaces.button.8')
            if maximum_value
            else localized_text('construction.shop_quote').format(cost=self.format_euros(price_amount), days=days)
        )
        purchase = h.button(
            0,
            467,
            440,
            39,
            caption,
            self.act(g.upgrade_shop, key),
            'primary',
            not maximum_value and not deadline and g._check_open() and g.cash >= price_amount,
        )
        h.explain_button(purchase, deadline)
