"""Incidents screens and player actions."""

from functools import partial

from yard_sim.catalogs.contracts import MARINE_CASE_LABELS, MARINE_HEARING_DAYS, WARRANTY_DAYS
from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.safety import CAMERA_PRICE, EXPERT_DAILY_COST, GUARD_DAILY_COST
from yard_sim.catalogs.trades import ZONE_NAMES
from yard_sim.resources import localized_text


class IncidentsMenu:
    def marine_incident_panel(self):
        g, h = self.g, self.h
        case = g.marine_case(self.marine_case_pick)
        if case:
            self.marine_incident_file(case)
            return
        self.display_caption(0, 57, localized_text('marine.menu'), 23, bold_font=True)
        intro = localized_text('marine.intro').format(days=WARRANTY_DAYS)
        h.label(0, 88, intro, 14, self.muted_color, wrap=438)
        cases = g.marine_cases()
        if not cases:
            self.display_caption(0, 152, localized_text('marine.empty'), 16, self.positive_color, True)
            return
        offset = self.draw_pagination('marine_claims', len(cases), 5)
        for index, case in enumerate(cases[offset : offset + 5]):
            y = 141 + index * 61
            label = MARINE_CASE_LABELS[case['state']]
            detail = localized_text('marine.registered').format(day=case['opened_day'], state=label)
            self.draw_card(
                0,
                y,
                440,
                54,
                'vessel',
                case['type'],
                case['name'],
                partial(h.open, 'journal', 4, marine_case_pick=case['job_id']),
                case['can_respond'],
                detail_note=detail,
            )

    def marine_incident_file(self, case):
        h = self.h
        state = case['state']
        h.button(
            0,
            50,
            136,
            31,
            localized_text('marine.list'),
            partial(h.open, 'journal', 4, marine_case_pick=None, returning_to_menu=True),
        )
        h.fit_label(0, 96, 438, case['name'], 23, self.foreground_color, True, minimum=14)
        self.display_caption(0, 131, MARINE_CASE_LABELS[state], 15, self.foreground_color, True)
        h.fit_label(
            0,
            156,
            439,
            localized_text('marine.cause_data').format(
                day=case['opened_day'],
                quality=self.numeric_text(case['quality'], 1),
                risk=self.numeric_text(case['accident_risk'], 2),
            ),
            13,
            self.muted_color,
        )
        self.schedule_rule(184)
        if state == 'investigation':
            h.label(
                0,
                202,
                localized_text('marine.investigating').format(day=case['evaluation_day']),
                15,
                self.muted_color,
                wrap=430,
            )
            return
        finding = localized_text('marine.finding.defect') if case['defect'] else localized_text('marine.finding.clear')
        h.label(0, 199, finding, 16, self.foreground_color, wrap=434)
        self.display_caption(
            0,
            249,
            localized_text('marine.incident_rep').format(loss=case['incident_reputation_lost']),
            13,
            self.muted_color,
        )
        if case['can_respond']:
            self._marine_options(case)
            return
        if state == 'hearing':
            h.label(
                0,
                288,
                localized_text('marine.hearing_detail').format(
                    day=case['hearing_day'], risk=self.numeric_text(case['adverse_chance'], 2)
                ),
                15,
                self.muted_color,
                wrap=432,
            )
        else:
            h.label(
                0,
                288,
                localized_text('marine.result').format(
                    cost=self.format_euros(case['cost'], 2), loss=case['resolution_reputation_lost']
                ),
                16,
                self.foreground_color,
                wrap=436,
            )
        if case['insurer_paid']:
            self.display_caption(
                0,
                330,
                localized_text('insurance.paid_net').format(
                    reimbursement=self.format_euros(case['insurer_paid'], 2),
                    net=self.format_euros(case['cost'] - case['insurer_paid'], 2),
                ),
                13,
                self.positive_color,
            )
        h.button(
            0, 411, 180, 35, localized_text('marine.delivery'), partial(self.open_delivery_summary, case['job_id'])
        )

    def _marine_options(self, case):
        g, h = self.g, self.h
        cost = round(case['settlement'] - case['settlement_reimbursement'], 2)
        h.fit_label(
            0,
            277,
            440,
            localized_text('marine.ruling_preview').format(
                risk=self.numeric_text(case['adverse_chance'], 2), defense=self.format_euros(case['defense'], 2)
            ),
            14,
            self.warning_color,
            True,
        )
        total = case['damages'] + case['defense'] - case['liability_reimbursement']
        liable_text = (
            localized_text('insurance.ruling_net')
            if case['liability_reimbursement']
            else localized_text('marine.ruling_if_liable')
        )
        h.fit_label(0, 304, 440, liable_text.format(total=self.format_euros(total, 2)), 13, self.muted_color)
        if case['lawyer_grade']:
            h.fit_label(
                0,
                330,
                440,
                localized_text('marine.lawyer_effect').format(base=self.numeric_text(case['base_chance'], 2)),
                13,
                self.muted_color,
            )
        else:
            h.button(
                0,
                326,
                171,
                30,
                localized_text('marine.lawyer'),
                partial(h.open, 'administration', 0, admin_pick='lawyer'),
            )
        cash = g.cash >= cost
        settle = h.button(
            0,
            370,
            217,
            41,
            localized_text('marine.settlement').format(cost=self.format_euros(cost)),
            self.act(g.respond_marine_case, case['job_id'], 'settle'),
            'primary',
            enabled=g._check_open() and cash,
        )
        if not cash and g._check_open():
            h.explain_button(settle, localized_text('marine.funds'))
        blocker = case['hearing_blocker']
        ruling = h.button(
            223,
            370,
            217,
            41,
            localized_text('marine.wait_ruling'),
            self.act(g.respond_marine_case, case['job_id'], 'ruling'),
            enabled=g._check_open() and not blocker,
        )
        if blocker:
            h.explain_button(ruling, blocker)
        detail = blocker or localized_text('marine.decision_explanation').format(days=MARINE_HEARING_DAYS)
        h.label(0, 428, detail, 13, self.warning_color if blocker else self.muted_color, wrap=432)
        if case['settlement_reimbursement']:
            h.fit_label(
                0,
                470,
                438,
                localized_text('insurance.settlement_discount').format(
                    reimbursement=self.format_euros(case['settlement_reimbursement'], 2)
                ),
                13,
                self.positive_color,
            )

    def occurrence_rows(self):
        g = self.g
        days = list(reversed(g.safety_ledger))
        self.heading_row(50, localized_text('menus.incident_log.heading.1'))
        hours = self.numeric_text(sum(d['lost_hours'] for d in days), 1)
        self.h.fit_label(0, 79, 208, f'{hours} hours lost', 20, self.foreground_color, True)
        price_amount = sum(d['incident_cost'] + d['cleanup_cost'] for d in days)
        self.h.fit_label(
            218,
            82,
            222,
            localized_text('menus.incident_log.text_line.1') + self.format_euros(price_amount),
            16,
            self.warning_color,
            True,
        )
        self.display_caption(0, 122, localized_text('menus.incident_log.text_line.2'), 14, self.muted_color, True)
        self.display_caption(68, 122, localized_text('menus.incident_log.text_line.3'), 14, self.muted_color, True)
        self.display_caption(142, 122, localized_text('menus.incident_log.text_line.4'), 14, self.muted_color, True)
        self.display_caption(222, 122, localized_text('menus.incident_log.text_line.5'), 14, self.muted_color, True)
        self.display_caption(340, 122, localized_text('menus.incident_log.text_line.6'), 14, self.muted_color, True)
        start = self.draw_pagination('safety_incidents', len(days), 7)
        for i, d in enumerate(days[start : start + 7]):
            y = 158 + i * 39
            self.display_caption(0, y, self.numeric_text(d['day']), 15)
            self.display_caption(68, y, self.numeric_text(d['risk'], 1) + '%', 14)
            self.display_caption(142, y, self.numeric_text(d['lost_hours'], 1), 14)
            self.display_caption(
                222, y, self.format_euros(d['incident_cost']), 14, self.coral if d['incident'] else self.muted_color
            )
            self.display_caption(340, y, self.format_euros(d['cleanup_cost']), 14)
        if not days:
            self.display_caption(0, 169, localized_text('menus.incident_log.text_line.7'), 15, self.muted_color)

    def yard_journal(self):
        g = self.g
        records = list(reversed(g.yard_events))
        start = self.draw_pagination('berth_activity', len(records), 4)
        for i, e in enumerate(records[start : start + 4]):
            y = 56 + i * 99
            self.display_caption(0, y, f'DAY {e["day"]:03}', 13, self.muted_color, True)
            detail = e['detail'] or {
                'launch': localized_text('dock_log.detail_text.get.launch.1'),
                'engine': localized_text('dock_log.detail_text.get.engine.1'),
                'forklift': localized_text('dock_log.detail_text.get.forklift.1'),
            }.get(e['kind'], localized_text('menus.dock_log.detail_text.get.1'))
            self.h.label(0, y + 23, detail, 15, self.foreground_color, wrap=427)
            k = e.get('resource')
            if k in RESOURCE_INFO:
                area_name = (
                    localized_text('menus.dock_log.zone.1')
                    if e['kind'] == 'truck'
                    else (
                        localized_text('menus.dock_log.zone.2')
                        if e['location'] == 'dock'
                        else localized_text('menus.dock_log.zone.3')
                    )
                )
                name = RESOURCE_INFO[k]['label']
                unit = RESOURCE_INFO[k]['unit']
                display_caption = f'{name} · {self.numeric_text(e["quantity"])} {unit} · {area_name}'
                if e['kind'] == 'forklift':
                    display_caption += f' {e["bay"] + 1:02} · Project {e["job_id"]}'
            elif e['kind'] == 'float_out':
                display_caption = localized_text('mega.event_route').format(berth=e['bay'] + 1, job=e['job_id'])
            elif e['kind'] == 'launch':
                display_caption = f'Slipway {e["from_bay"] + 1:02} → Berth {e["bay"] + 1:02} · Project {e["job_id"]}'
            elif e['kind'] == 'cyber_incident':
                display_caption = localized_text('cyber.log')
            elif e['job_id']:
                display_caption = f'Project {e["job_id"]}  ·  {ZONE_NAMES[e["zone"]]}'
            else:
                display_caption = ZONE_NAMES[e['zone']]
            self.display_caption(0, y + 55, display_caption, 13, self.muted_color)
            self.schedule_rule(y + 84)
        if not records:
            self.draw_paragraph(
                0, 66, [localized_text('menus.dock_log.paragraph.1'), localized_text('menus.dock_log.paragraph.2')]
            )

    def emergency_labels(self):
        g, h = self.g, self.h
        fire_days = g.fire_days_remaining()
        fire_scene = h.app.harbor_scene.fire_response
        e = g.risk_exposure()
        self.heading_row(51, localized_text('menus.emergencies.heading.1'))
        self.display_caption(
            0,
            80,
            localized_text('menus.emergencies.text_line.1')
            if fire_days
            else localized_text('menus.emergencies.text_line.2'),
            23,
            self.coral if fire_days else self.positive_color,
            True,
        )
        h.label(
            0,
            119,
            g.operation_stop_reason() or localized_text('menus.emergencies.label.1'),
            14,
            self.muted_color,
            wrap=429,
        )
        self.display_caption(
            0, 165, f'Estimated fire risk this shift {self.numeric_text(g.fire_risk(e), 2)}%', 16, bold_font=True
        )
        self.display_caption(
            0,
            192,
            f'Welding {self.numeric_text(e["hot_work"], 1)} hr · Resin and paint {self.numeric_text(e["solvents"], 1)} hr'
            f' · Wood dust {self.numeric_text(e["dust"], 1)} hr',
            14,
            self.muted_color,
        )
        self.display_caption(
            0,
            221,
            f'Fires {int(g.utility_totals["fires"])}   ·   Days closed {int(g.utility_totals["fire_days"])}',
            14,
            self.muted_color,
        )
        view_fire = fire_scene.watch_button_key
        h.button(
            0,
            250,
            242 if view_fire else 440,
            37,
            localized_text('menus.emergencies.button.1') + self.format_euros(g.fire['repair_cost'])
            if fire_days
            else localized_text('menus.emergencies.button.2'),
            self.act(g.repair_fire),
            'primary',
            bool(fire_days and g._check_open() and g.cash >= g.fire['repair_cost']),
        )
        if view_fire:
            h.button(250, 250, 190, 37, localized_text(view_fire), h.app.watch_fire)
        duration = g.fire_closure_text(g.fire_restart_shifts(e['day']))
        self.display_caption(
            0, 300, localized_text('menus.emergencies.text_line.format.1').format(time=duration), 13, self.muted_color
        )
        h.button(
            224,
            291,
            216,
            32,
            localized_text('menus.emergencies.button.3'),
            partial(h.open, 'facilities', 6, support_choice='fire_station'),
        )
        self.schedule_rule(336)
        self.heading_row(353, localized_text('menus.emergencies.heading.2'))
        self.display_caption(
            0,
            377,
            localized_text('menus.emergencies.text_line.3')
            if g.strike
            else localized_text('menus.emergencies.text_line.4'),
            21,
            self.coral if g.strike else self.positive_color,
            True,
        )
        self.display_caption(
            0,
            414,
            f'Morale {self.numeric_text(g.worker_satisfaction, 0)}/100   ·   Strike days {int(g.utility_totals["strike_days"])}',
            15,
            self.muted_color,
        )
        h.button(0, 436, 440, 27, localized_text('risk.link'), partial(h.open, 'impact', 8))
        h.button(0, 468, 214, 39, localized_text('menus.emergencies.button.4'), self.show_wages, 'primary')
        h.button(
            222,
            468,
            218,
            39,
            localized_text('menus.emergencies.button.5'),
            partial(self.open_yard_menu, 'facilities', 2),
        )

    def security_view(self):
        sec = self.menu_tabs(
            'security',
            [
                localized_text('menus.security.section.tab_labels.1'),
                localized_text('menus.security.section.tab_labels.2'),
                localized_text('menus.security.section.tab_labels.3'),
                localized_text('menus.security.section.tab_labels.4'),
            ],
        )
        (self.prevention_panel, self.security_coverage, self.environmental_inspection_panel, self.protection_log_panel)[
            sec
        ]()

    def security_staff_portrait(self, x, y, role):
        art = ('technical_role', role)
        button = self.h.button(x, y, 88, 75, '', partial(self.h.enlarge, *art), 'nav')
        self.h.art(x + 1, y + 1, 86, 73, *art)
        self.h.explain_button(button, localized_text('trial_crew.enlarge').format(role=self.technical_role_name(role)))

    def prevention_panel(self):
        g, h = self.g, self.h
        self.heading_row(51, localized_text('menus.prevention.heading.1'))
        h.button(
            236,
            43,
            204,
            32,
            localized_text('menus.prevention.button.1'),
            partial(h.open_safety, returning_to_menu=True),
        )
        self.display_caption(
            0, 81, f'Current training coverage · {self.numeric_text(g.training_coverage() * 100)}%', 22, bold_font=True
        )
        h.bar(0, 118, 440, 7, g.training_coverage(), self.accent_color)
        training = g.safety_training
        if g.training_in_progress():
            text = f'Training ends on day {training["course_until"]}.'
        elif g.training_coverage():
            text = f'Certification expires on day {training["valid_until"]}.'
        else:
            text = localized_text('menus.prevention.text.1')
        self.display_caption(0, 141, text, 15, self.muted_color)
        self.display_caption(0, 170, localized_text('menus.prevention.text_line.1'), 14, self.muted_color)
        blocker = g.safety_training_blocker()
        button = h.button(
            0,
            200,
            440,
            38,
            localized_text('menus.prevention.button.2') + self.format_euros(g.training_cost()),
            self.act(g.start_safety_training),
            'primary',
            enabled=not blocker,
        )
        h.explain_button(button, blocker)
        if blocker and not g.training_in_progress():
            h.fit_label(0, 244, 440, blocker, 13, self.warning_color)
        self.schedule_rule(262)
        self.heading_row(280, localized_text('menus.prevention.heading.2'))
        self.security_staff_portrait(0, 304, 'safety')
        h.fit_label(
            99,
            305,
            340,
            localized_text('menus.prevention.text_line.2')
            if g.safety_expert
            else localized_text('menus.prevention.text_line.3'),
            20,
            self.positive_color if g.safety_expert else self.foreground_color,
            True,
        )
        h.label(99, 337, localized_text('menus.prevention.label.1'), 14, self.muted_color, wrap=336)
        expert_wage = localized_text('economy.expert_wage').format(
            wage=self.format_euros(g.inflated_wage(EXPERT_DAILY_COST), 2)
        )
        h.fit_label(0, 391, 440, expert_wage, 13, self.muted_color)
        self.display_caption(
            0,
            417,
            f'Estimated accident risk this shift {self.numeric_text(g.incident_risk(), 2)}%',
            14,
            self.warning_color,
        )
        self.protection_employment_buttons('safety', 0, 467, 440, 39)

    def security_coverage(self):
        g, h = self.g, self.h
        self.heading_row(51, localized_text('menus.surveillance.heading.1'))
        h.button(274, 43, 166, 27, localized_text('security.short'), self.open_yard_security)
        self.display_caption(
            0, 80, f'Theft risk this shift {self.numeric_text(g.theft_risk(), 2)}%', 23, bold_font=True
        )
        self.display_caption(
            0, 119, f'Inventory value {self.format_euros(sum(g.stock_value.values()))}', 16, self.muted_color
        )
        self.display_caption(
            0, 149, f'{g.bays} berths · {sum(g.buildings.values())} building upgrades', 14, self.muted_color
        )
        self.heading_row(188, localized_text('menus.surveillance.heading.2'))
        self.security_staff_portrait(0, 211, 'guard')
        self.protection_employment_buttons('guard', 99, 217, 341, 35)
        h.fit_label(
            99,
            266,
            337,
            f'{g.guard_count}/2 hired · Payroll {self.format_euros(g.guard_count * g.inflated_wage(GUARD_DAILY_COST), 2)}/day',
            15,
            self.muted_color,
        )
        self.schedule_rule(308)
        self.heading_row(325, localized_text('menus.surveillance.heading.3'))
        self.display_caption(
            0,
            354,
            (
                localized_text('menus.surveillance.text_line.1')
                if g.cameras['enabled']
                else localized_text('menus.surveillance.text_line.2')
            )
            if g.cameras['installed']
            else localized_text('menus.surveillance.text_line.3'),
            20,
            bold_font=True,
        )
        self.display_caption(0, 389, localized_text('menus.surveillance.text_line.4'), 13, self.muted_color)
        loss = f'Inventory lost to theft {self.format_euros(g.protection_totals["theft_loss"])}'
        if g.latest_theft:
            h.fit_label(0, 420, 258, loss, 15, self.warning_color)
            h.button(268, 413, 172, 33, localized_text('theft.watch'), h.app.watch_theft)
        else:
            self.display_caption(0, 420, loss, 15, self.warning_color)
        if g.cameras['installed']:
            h.button(
                0,
                467,
                440,
                39,
                localized_text('menus.surveillance.button.1')
                if g.cameras['enabled']
                else localized_text('menus.surveillance.button.2'),
                self.act(g.toggle_cameras),
                'normal',
                g._check_open(),
            )
        else:
            h.button(
                0,
                467,
                440,
                39,
                localized_text('menus.surveillance.button.3'),
                self.act(g.install_cameras),
                'primary',
                g._check_open() and g.cash >= CAMERA_PRICE,
            )

    def protection_log_panel(self):
        events = list(reversed(self.g.protection_events))
        start = self.draw_pagination('protection', len(events), 4)
        if not events:
            self.display_caption(0, 75, localized_text('menus.security_records.text_line.1'), 23, bold_font=True)
            self.h.label(0, 117, localized_text('menus.security_records.label.1'), 15, self.muted_color, wrap=428)
        for i, e in enumerate(events[start : start + 4]):
            y = 55 + i * 99
            self.display_caption(0, y, f'DAY {e["day"]:03d}', 13, self.muted_color, True)
            self.h.label(0, y + 23, e['text'], 14, self.foreground_color, wrap=430)
            self.schedule_rule(y + 86)
