"""Administration screens and player actions."""

import math
from functools import partial

from yard_sim.catalogs.contracts import ACCOUNTANT_ADVANCE_DAYS
from yard_sim.catalogs.management import (
    ADMIN_ERROR_FACTOR,
    ADMIN_GRADES,
    ADMIN_LEADER_GRADES,
    ADMIN_QUALITY_BONUS,
    ADMIN_ROLES,
    INDUSTRIAL_WORKSHOP_BONUS,
    IT_EFFICIENCY_BONUS,
    IT_SECURITY_LOSS_REDUCTION,
    IT_SECURITY_RISK_REDUCTION,
    LAWYER_ACCIDENT_RECOVERY,
    LAWYER_FINE_REDUCTION,
    PR_REPUTATION_SHIFTS,
    PR_SETTLEMENT_REDUCTION,
    PR_STRIKE_REDUCTION,
)
from yard_sim.catalogs.suppliers import SUPPLY_AUTOMATION_MAX
from yard_sim.resources import localized_text


class AdministrationMenu:
    def administration_panel(self):
        h = self.h
        section = self.section_positions.get('administration', 0)
        panels = (
            (0, None, 0, 96, 'staff'),
            (1, 'operations_manager', 101, 147, 'operations_manager'),
            (1, 'ceo', 253, 68, 'ceo'),
            (2, None, 326, 114, 'advice'),
        )
        for target, role, x, width, key in panels:
            selected = section == target and (role is None or self.authority_pick == role)
            fields = {'authority_pick': role} if role else {}
            h.button(
                x,
                0,
                width,
                32,
                localized_text(f'management.nav.{key}'),
                partial(h.open, 'administration', target, **fields),
                'selected' if selected else 'normal',
            )
            if selected:
                self.active_tab_rule(x, 32, width)
        if section == 1:
            self.admin_delegation_panel()
        elif section == 2:
            self.admin_ceo_panel()
        else:
            self.admin_staff_panel()

    def admin_staff_panel(self):
        g, h = self.g, self.h
        groups = (
            (
                localized_text('admin.category.office'),
                (
                    'accountant',
                    'finance_specialist',
                    'insurance_specialist',
                    'marketing',
                    'public_relations',
                    'purchasing',
                    'hr',
                    'lawyer',
                ),
            ),
            (
                localized_text('admin.category.production'),
                ('industrial_engineer', 'project_manager', 'quality_controller', 'logistics', 'it_specialist'),
            ),
            (localized_text('admin.category.health'), ('nurse', 'doctor', 'psychologist')),
            (localized_text('admin.category.leadership'), ('operations_manager', 'ceo')),
        )
        roles = next(items for _, items in groups if self.admin_pick in items)
        for index, (title, items) in enumerate(groups):
            h.button(
                111 * index,
                45,
                107,
                31,
                title,
                partial(self.select_list_item, 'admin_pick', items[0]),
                'selected' if items == roles else 'normal',
            )
        h.fit_label(
            0,
            83,
            313,
            localized_text('admin.payroll').format(
                count=sum(g.admin_staff.values()),
                total=len(ADMIN_ROLES),
                salary=self.format_euros(g.admin_payroll_daily()),
            ),
            14,
            self.foreground_color,
            True,
        )
        h.button(322, 78, 118, 24, localized_text('labor.nav'), self.open_labor_cases, 'nav')

        compact = len(roles) > 6
        columns = 1 if roles == groups[-1][1] else 2
        card_width = 440 if columns == 1 else 218
        height, pitch = (39, 42) if compact else (50, 54)
        for index, role in enumerate(roles):
            spec = ADMIN_ROLES[role]
            row, column = divmod(index, columns)
            x, y = 222 * column, 106 + pitch * row
            employed = g.admin_employed(role)
            card = h.button(
                x,
                y,
                card_width,
                height,
                '',
                partial(self.select_list_item, 'admin_pick', role),
                'selected' if role == self.admin_pick else 'normal',
            )
            preview_width = 39 if compact else 49
            text_x = x + preview_width + 10
            text_width = card_width - preview_width - 16
            h.art(x + 3, y + 3, preview_width, height - 6, *spec['art'])
            label = h.fit_label(
                text_x,
                y + (4 if compact else 7),
                text_width,
                spec['label'],
                15,
                self.foreground_color,
                True,
                minimum=10,
            )
            status = self.admin_grade_name(role, g.admin_grades[role]) if employed else localized_text('admin.vacant')
            h.fit_label(
                text_x,
                y + (22 if compact else 28),
                text_width,
                status,
                12,
                self.positive_color if employed else self.muted_color,
                minimum=10,
            )
            if label.node().getText() != spec['label']:
                h.explain_button(card, spec['label'])

        role = self.admin_pick
        current = g.admin_grades.get(role)
        pick = self.admin_grade_pick
        grade = pick[1] if pick and pick[0] == role else current or 'specialist'
        self.schedule_rule(273)
        self.display_caption(0, 282, ADMIN_ROLES[role]['label'], 19, bold_font=True)
        for index, key in enumerate(ADMIN_GRADES):
            h.button(
                111 * index,
                312,
                106,
                31,
                self.admin_grade_name(role, key),
                partial(self.select_list_item, 'admin_grade_pick', (role, key)),
                'selected' if grade == key else 'normal',
            )
        wage = g.admin_salary(role, grade)
        upfront = g.admin_salary(role, grade, indexed=False)
        salary = localized_text('admin.salary').format(
            daily=self.format_euros(wage), monthly=self.format_euros(wage * 30)
        )
        effect = localized_text('admin.grade.strength').format(
            factor=self.numeric_text(ADMIN_GRADES[grade]['effect'], 2)
        )
        self.display_caption(0, 347, salary + ' · ' + effect, 14, self.muted_color)
        description, signal, link_text, link = self.admin_role_brief(role, grade)
        h.label(0, 373, description, 14, self.foreground_color, wrap=438)
        h.label(0, 410, signal, 13, self.muted_color, wrap=438)

        change = current is not None and grade != current
        if current is None or change:
            fee = localized_text('employment_ui.admin_fee').format(cost=self.format_euros(upfront))
            h.fit_label(0, 445, 440, fee, 12, self.muted_color)
        action = g.change_admin_grade if change else g.hire_admin
        label = localized_text('employment_ui.admin_change') if change else localized_text('trial_ui.hire')
        open_yard = g._check_open()
        h.button(0, 469, 142, 38, link_text, link)
        buy = h.button(
            149,
            469,
            142,
            38,
            label,
            self.act(action, role, grade),
            'primary',
            open_yard and (current is None or change) and g.cash >= upfront,
        )
        dismiss = h.button(
            298,
            469,
            142,
            38,
            localized_text('employment_ui.dismiss'),
            self.act(g.release_admin, role),
            'danger',
            open_yard and current is not None,
        )
        if open_yard and current is not None and not change:
            h.explain_button(buy, localized_text('employment_ui.occupied'))
        elif open_yard and g.cash < upfront:
            h.explain_button(buy, *h._money_for_button(upfront))
        if open_yard and current is None:
            h.explain_button(dismiss, localized_text('employment_ui.empty'))

    @staticmethod
    def admin_grade_name(role, grade):
        if role == 'ceo':
            return localized_text(f'management.ceo.grade.{grade}')
        if role == 'operations_manager':
            return ADMIN_LEADER_GRADES[grade]
        return ADMIN_GRADES[grade]['label']

    def admin_role_brief(self, role, grade):
        g, h = self.g, self.h
        strength = ADMIN_GRADES[grade]['effect']
        if role == 'insurance_specialist':
            rate = self.numeric_text(100 * g.insurance_advisor_discount(grade), 1)
            return (
                localized_text('insurer.effect'),
                localized_text('insurer.signal').format(rate=rate),
                localized_text('insurance.nav'),
                self.open_project_insurance,
            )
        if role == 'lawyer':
            benefit = localized_text('roles.lawyer.signal').format(
                term=self.numeric_text(100 * g.lawyer_extension_discount(grade), 2),
                accident=self.numeric_text(100 * LAWYER_ACCIDENT_RECOVERY * strength, 1),
                fine=self.numeric_text(100 * LAWYER_FINE_REDUCTION * strength, 1),
            )
            return (
                localized_text('roles.lawyer.effect'),
                benefit,
                localized_text('admin.button.offers'),
                self.browse_offers,
            )
        if role == 'it_specialist':
            benefit = localized_text('roles.it.signal').format(
                pace=self.numeric_text(100 * IT_EFFICIENCY_BONUS * strength, 1),
                risk=self.numeric_text(100 * IT_SECURITY_RISK_REDUCTION * strength, 1),
                loss=self.numeric_text(100 * IT_SECURITY_LOSS_REDUCTION * strength, 1),
            )
            return (
                localized_text('roles.it.effect'),
                benefit,
                localized_text('roles.security.open'),
                partial(h.open, 'impact', 8),
            )
        if role == 'accountant':
            invoices = g.receivables()
            return (
                localized_text('admin.accountant.effect').format(
                    days=math.floor(ACCOUNTANT_ADVANCE_DAYS * strength + 0.5)
                ),
                localized_text('admin.accountant.signal').format(
                    soon=sum(g.day <= row['due'] <= g.day + 7 for row in invoices),
                    late=sum(row['due'] < g.day for row in invoices),
                ),
                localized_text('admin.button.finance'),
                partial(h.open, 'finance', 5),
            )
        if role == 'industrial_engineer':
            report = g.industrial_workshop_report()
            queued = sum(row['waiting'] for row in report['rows'].values())
            return (
                localized_text('admin.industrial.effect').format(
                    pace=self.numeric_text(100 * INDUSTRIAL_WORKSHOP_BONUS * strength, 1)
                ),
                localized_text('admin.industrial.signal').format(queued=queued),
                localized_text('admin.button.workshops'),
                partial(h.open, 'facilities', 4),
            )
        if role == 'marketing':
            return (
                localized_text('admin.marketing.description'),
                localized_text('admin.marketing.signal').format(count=len(g.offers)),
                localized_text('admin.button.offers'),
                self.browse_offers,
            )
        if role == 'public_relations':
            description = localized_text('admin.public_relations.effect').format(
                risk=self.numeric_text(100 * PR_STRIKE_REDUCTION * strength, 2),
                bonus=self.numeric_text(100 * PR_SETTLEMENT_REDUCTION * strength, 2),
                extension=g.public_relations_grace_days(grade),
            )
            signal = localized_text('admin.public_relations.signal').format(
                shifts=PR_REPUTATION_SHIFTS, progress=g.public_relations_shifts
            )
            return description, signal, localized_text('admin.public_relations.open'), partial(h.open, 'impact', 0)
        if role == 'purchasing':
            return (
                localized_text('admin.purchasing.description'),
                localized_text('admin.purchasing.signal').format(count=len(g.stock_alerts())),
                localized_text('admin.button.warehouse'),
                partial(h.open, 'inventory', 4, stock_automation_pick=None),
            )
        if role == 'project_manager':
            return (
                localized_text('admin.pm.effect').format(days=round(6 * strength)),
                localized_text('admin.projects.signal').format(count=sum(row['due'] <= g.day + 5 for row in g.jobs)),
                localized_text('admin.button.projects'),
                partial(h.open, 'today', 0),
            )
        if role == 'hr':
            return (
                localized_text('admin.hr.effect').format(points=self.numeric_text(4 * strength, 1)),
                localized_text('admin.hr.signal').format(
                    count=sum(row['start'] <= g.day + 1 <= row['end'] for row in g.absences)
                ),
                localized_text('admin.button.hr'),
                partial(h.open, 'crew', 4),
            )
        if role == 'quality_controller':
            return (
                localized_text('admin.quality.effect').format(
                    points=self.numeric_text(ADMIN_QUALITY_BONUS * strength, 1),
                    reduction=self.numeric_text((1 - ADMIN_ERROR_FACTOR) * strength * 100, 1),
                ),
                (
                    localized_text('quality.capacity')
                    if g.admin_employed('quality_controller')
                    else localized_text('quality.hiring')
                ),
                localized_text('admin.button.quality'),
                partial(h.open, 'production', 5),
            )
        if role == 'operations_manager':
            mode = self.admin_staff_authority(role)
            return (
                localized_text('admin.operations.description'),
                mode,
                localized_text('management.staff.permissions'),
                partial(h.open, 'administration', 1, authority_pick=role),
            )
        if role == 'finance_specialist':
            quote = g.credit_terms()
            rate = self.numeric_text(100 * (quote.get('rate') or 0), 3)
            return (
                localized_text('admin.finance.effect'),
                localized_text('admin.finance.signal').format(rate=rate),
                localized_text('admin.finance.open'),
                partial(h.open, 'finance', 3, finance_deposit_open=False),
            )
        if role == 'logistics':
            lead = g.supplier_quote('steel', 100)['lead_days']
            return (
                localized_text('admin.logistics.effect'),
                localized_text('admin.logistics.signal').format(days=lead),
                localized_text('admin.button.warehouse'),
                partial(self.change_section, 'inventory', 0),
            )
        if role in ('nurse', 'doctor', 'psychologist'):
            if role == 'nurse':
                description = localized_text('admin.nurse.effect')
            elif role == 'doctor':
                description = localized_text('admin.doctor.effect')
            else:
                description = localized_text('admin.psychologist.effect')
                return (
                    description,
                    localized_text('admin.psychologist.signal').format(count=g.health_program_shifts),
                    (localized_text('admin.health.open')),
                    partial(h.open, 'facilities', 6, support_choice='clinic'),
                )
            effects = g.health_staff_effects()
            coverage = self.numeric_text(effects['clinic_coverage'] * 100)
            return (
                description,
                localized_text('admin.health.signal').format(coverage=coverage, count=g.health_program_shifts),
                (localized_text('admin.health.open')),
                partial(h.open, 'facilities', 6, support_choice='clinic'),
            )
        return (
            localized_text('admin.ceo.description'),
            self.admin_staff_authority('ceo'),
            localized_text('management.staff.permissions'),
            partial(h.open, 'administration', 1, authority_pick='ceo'),
        )

    def admin_staff_authority(self, role):
        if not self.g.admin_employed(role):
            return localized_text('management.vacant')
        mode = self.admin_mode_label(role, self.g.leadership_mode(role))
        return localized_text('management.staff.authority').format(mode=mode)

    @staticmethod
    def admin_mode_label(role, mode):
        tier = 'operations_manager' if role == 'operations_manager' else 'ceo'
        key = f'management.{tier}.limited_label' if mode == 'limited' else f'admin.mode.{mode}'
        return localized_text(key)

    def admin_leadership_card(self, role, title, description):
        g, h = self.g, self.h
        employed = g.admin_employed(role)
        h.rect(0, 44, 440, 81, self.background_color)
        h.art(5, 49, 104, 71, *ADMIN_ROLES[role]['art'])
        h.fit_label(119, 50, 311, title, 19, self.foreground_color, True)
        status = (
            localized_text('management.in_post').format(
                grade=self.admin_grade_name(role, g.admin_grades[role]), wage=self.format_euros(g.admin_salary(role))
            )
            if employed
            else localized_text('management.vacant')
        )
        h.fit_label(119, 75, 311, status, 12, self.positive_color if employed else self.muted_color)
        h.label(119, 93, description, 11, self.muted_color, wrap=312)

    def set_admin_authority(self, key, value):
        settings = dict(self.g.management_delegation)
        settings[key] = value
        ok, message = self.g.set_management_delegation(**settings)
        if ok and key == 'limit':
            message = localized_text('management.operations_manager.budget_saved').format(
                amount=self.format_euros(value)
            )
        elif ok:
            title = localized_text(f'admin.operations.{key}')
            message = localized_text(f'management.operations_manager.toggle.{"on" if value else "off"}').format(
                task=title
            )
        self.h.notice(message, ok)

    def admin_delegation_panel(self):
        g, h = self.g, self.h
        role = self.authority_pick
        key = f'management.{role}'
        self.admin_leadership_card(role, localized_text(f'management.nav.{role}'), localized_text(f'{key}.intro'))
        if not g.admin_employed(role):
            h.label(0, 147, localized_text(f'{key}.vacant'), 15, self.muted_color, wrap=438)
            h.button(
                0,
                211,
                175,
                38,
                localized_text('management.staff.hire'),
                partial(h.open, 'administration', 0, admin_pick=role),
                'primary',
            )
            return

        mode = g.leadership_mode(role)
        self.heading_row(138, localized_text('management.authority'))
        for index, state in enumerate(('manual', 'limited', 'full')):
            h.button(
                index * 149,
                158,
                142,
                32,
                self.admin_mode_label(role, state),
                self.act(g.set_leadership_mode, role, state),
                'selected' if mode == state else 'normal',
                g._check_open(),
            )
        h.label(0, 202, localized_text(f'{key}.{mode}'), 14, self.foreground_color, wrap=438)
        if role == 'ceo':
            self.admin_ceo_authority(mode)
        else:
            self.admin_operations_authority(mode)

    def admin_operations_authority(self, mode):
        g, h = self.g, self.h
        settings = g.management_delegation
        if mode == 'limited':
            for index, key in enumerate(('crew', 'purchases', 'crane')):
                y = 246 + 46 * index
                active = settings[key]
                h.rect(0, y, 440, 43, self.background_color)
                h.label(9, y + 3, localized_text(f'admin.operations.{key}'), 13, self.foreground_color, True)
                h.label(
                    9,
                    y + 19,
                    localized_text(f'management.operations_manager.task.{key}'),
                    11,
                    self.muted_color,
                    wrap=309,
                )
                h.button(
                    330,
                    y + 6,
                    101,
                    30,
                    localized_text('admin.on' if active else 'admin.off'),
                    partial(self.set_admin_authority, key, not active),
                    'selected' if active else 'normal',
                    g._check_open(),
                )
        if mode != 'manual':
            self.admin_budget(
                387 if mode == 'limited' else 252,
                localized_text('management.operations_manager.budget'),
                settings['limit'],
                partial(self.set_admin_authority, 'limit'),
            )
            y = 434 if mode == 'limited' else 299
            if mode == 'limited' and not settings['purchases']:
                note = localized_text('management.operations_manager.budget_idle')
            elif mode == 'full':
                note = localized_text('management.operations_manager.budget_cash')
            else:
                note = localized_text('management.operations_manager.budget_store').format(
                    amount=self.format_euros(g.effective_supply_automation_limit())
                )
            h.label(0, y, note, 11, self.muted_color, wrap=438)
        status = g.management_operations_status()
        shift_line = localized_text('management.operations_manager.shift').format(
            crew=status['crew_changes'], lots=status['lots'], spent=self.format_euros(status['spent'])
        )
        h.fit_label(0, 494, 440, shift_line, 12, self.muted_color)
        self.admin_recent_decision('operations_manager', 453 if mode == 'limited' else 388)
        if mode != 'limited':
            h.button(0, 451, 170, 31, localized_text('admin.ceo.log'), partial(h.open, 'journal', 0))

    def admin_budget(self, y, title, amount, setter):
        g, h = self.g, self.h
        limits = (0, 500, 1500, 5000, 10000, 25000, 50000, SUPPLY_AUTOMATION_MAX)
        lower = max((value for value in limits if value < amount), default=0)
        higher = min((value for value in limits if value > amount), default=SUPPLY_AUTOMATION_MAX)
        h.rect(0, y, 440, 39, self.background_color)
        h.label(9, y + 3, title, 12, self.muted_color, True)
        h.label(
            9,
            y + 19,
            self.format_euros(amount) + ' / ' + localized_text('management.day'),
            14,
            self.foreground_color,
            True,
        )
        for x, symbol, value, enabled in (
            (230, '−', lower, amount > 0),
            (336, '+', higher, amount < SUPPLY_AUTOMATION_MAX),
        ):
            caption = f'{symbol}  {self.format_euros(value)}'
            button = h.button(x, y + 5, 98, 29, caption, partial(setter, value), enabled=enabled and g._check_open())
            h.explain_button(button, localized_text('management.budget.set').format(amount=self.format_euros(value)))

    def admin_ceo_authority(self, mode):
        g, h = self.g, self.h
        self.heading_row(251, localized_text('management.ceo.strategy'))
        for index, strategy in enumerate(('profit', 'safety', 'environment')):
            h.button(
                index * 149,
                271,
                142,
                32,
                localized_text(f'admin.strategy.{strategy}'),
                self.act(g.set_ceo_strategy, strategy),
                'selected' if strategy == g.ceo_strategy else 'normal',
                g._check_open(),
            )
        if mode == 'full':
            h.label(0, 312, localized_text(f'management.ceo.strategy.{g.ceo_strategy}'), 12, self.muted_color, wrap=438)
            self.admin_budget(
                347, localized_text('management.ceo.budget'), g.leadership_budget, self.act(g.set_leadership_budget)
            )
            note = localized_text(
                'management.ceo.budget_active' if g.leadership_budget else 'management.ceo.budget_idle'
            )
            h.label(0, 394, note, 12, self.muted_color, wrap=438)
        self.admin_recent_decision('ceo', 429 if mode == 'full' else 363)
        h.button(0, 469, 172, 38, localized_text('admin.ceo.log'), partial(h.open, 'journal', 0))

    def admin_recent_decision(self, role, y):
        decision = self.g.leadership_latest(role)
        self.heading_row(y, localized_text('management.last_action'))
        caption = (
            localized_text('admin.recent_decision').format(**decision)
            if decision
            else localized_text('management.no_action')
        )
        self.h.label(0, y + 16, caption, 11, self.muted_color, wrap=438)

    def open_admin_destination(self, record):
        h = self.h
        action = record['action']
        if action == 'cash':
            h.open('finance', 0, cash_projection_open=True, cash_projection_motor=None)
        elif action == 'safety':
            h.open_safety()
        elif action == 'environment':
            h.open('impact', 0)
        elif action == 'maintenance':
            h.open('facilities', 2)
        elif action == 'crane':
            self.open_crane_shift()
        elif action == 'project':
            self.open_project_card(record['job_id'])
        elif action == 'terms':
            self.open_offer_details(record['job_id'], negotiate=True)
        else:
            self.open_offer_details()

    def admin_ceo_panel(self):
        g, h = self.g, self.h
        self.admin_leadership_card(
            'ceo', localized_text('management.nav.advice'), localized_text('management.advice.intro')
        )
        if not g.admin_employed('ceo'):
            h.label(0, 147, localized_text('management.advice.vacant'), 15, self.muted_color, wrap=438)
            h.button(
                0,
                211,
                175,
                38,
                localized_text('management.staff.hire'),
                partial(h.open, 'administration', 0, admin_pick='ceo'),
                'primary',
            )
            return
        if g.leadership_mode('ceo') == 'manual':
            h.label(0, 147, localized_text('management.advice.paused'), 15, self.muted_color, wrap=438)
            h.button(
                0,
                211,
                175,
                38,
                localized_text('management.advice.authority'),
                partial(h.open, 'administration', 1, authority_pick='ceo'),
                'primary',
            )
            return
        h.rect(0, 138, 440, 58, self.background_color)
        h.label(9, 143, localized_text('management.advice.alerts'), 13, self.foreground_color, True)
        h.label(9, 163, localized_text('management.advice.alerts_help'), 11, self.muted_color, wrap=303)
        state = g.ceo_confirmation
        h.button(
            330,
            151,
            101,
            31,
            localized_text('admin.on' if state else 'admin.off'),
            self.act(g.set_ceo_confirmation, not state),
            'selected' if state else 'normal',
            g._check_open(),
        )
        self.heading_row(207, localized_text('management.advice.priorities'))
        advice = g.ceo_recommendations()
        if not advice:
            self.display_caption(0, 235, localized_text('admin.ceo.no_alerts'), 16, self.positive_color)
        for index, record in enumerate(advice):
            y = 231 + 91 * index
            h.rect(0, y, 440, 84, self.background_color)
            h.label(9, y + 5, record['message'], 13, self.foreground_color, wrap=416)
            h.button(
                9,
                y + 50,
                180,
                27,
                localized_text(f'management.advice.destination.{record["action"]}'),
                partial(self.open_admin_destination, record),
                'primary',
            )
