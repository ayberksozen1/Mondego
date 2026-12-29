"""Finance screens and player actions."""

from functools import partial

from panda3d.core import TextNode

from yard_sim.catalogs.banking import LOAN_MONTH_DAYS, LOAN_TERMS
from yard_sim.catalogs.contracts import TERM_DEPOSIT_DAYS, TERM_DEPOSIT_MIN, WARRANTY_DAYS
from yard_sim.catalogs.materials import ENGINE_MODELS, RESOURCE_INFO
from yard_sim.catalogs.safety import SUPPORT_PROGRAMS
from yard_sim.catalogs.sustainability import GRID_PRICE, WATER_PRICE_PER_M3
from yard_sim.presentation.labels import format_balance
from yard_sim.resources import localized_text


class FinanceMenu:
    def payroll_index_line(self):
        view = self.g.payroll_inflation_view()
        if view['last_rate'] is None:
            growth = localized_text('economy.first_raise').format(day=view['next_day'])
        else:
            growth = localized_text('economy.last_raise').format(rate=self.numeric_text(100 * view['last_rate'], 2))
        return localized_text('economy.index_short').format(
            index=self.numeric_text(100 * view['index'], 2), growth=growth
        )

    def open_project_insurance(self, job_id=None):
        self.h.open('finance', self.INSURANCE_SECTION, insurance_project_id=job_id)

    def project_insurance_panel(self):
        g, h = self.g, self.h
        projects = [job for job in g.jobs if not job.get('refit')]
        projects += [job for job in reversed(g.completed) if 'project_insurance' in job]
        job = self.project_picker(53, 'insurance_project_id', projects, localized_text('insurance.title'))
        h.button(0, 469, 142, 38, localized_text('insurance.back'), h.back)
        h.button(
            224,
            469,
            216,
            38,
            localized_text('insurer.open_staff'),
            partial(h.open, 'administration', 0, admin_pick='insurance_specialist'),
        )
        if job is None:
            h.label(0, 125, localized_text('insurance.empty'), 15, self.muted_color, wrap=437)
            return
        if policy := g.project_insurance_status(job):
            self.project_insurance_card(job, policy, 159, purchased=True)
            if policy['until'] is None:
                period = localized_text('insurance.awaiting')
            else:
                period = localized_text('insurance.until').format(day=policy['until'])
            h.fit_label(0, 270, 438, period, 14, self.muted_color)
            self.display_caption(
                0,
                306,
                localized_text('insurance.warranty_paid').format(
                    amount=self.format_euros(policy['warranty_reimbursed'], 2)
                ),
                15,
                self.muted_color,
            )
            self.display_caption(
                0,
                333,
                localized_text('insurance.marine_paid').format(
                    amount=self.format_euros(policy['marine_reimbursed'], 2)
                ),
                15,
                self.muted_color,
            )
            self.display_caption(
                0,
                367,
                localized_text('insurance.remaining').format(amount=self.format_euros(policy['remaining'], 2)),
                16,
                self.foreground_color,
                True,
            )
            return
        h.label(0, 130, localized_text('insurance.window').format(days=WARRANTY_DAYS), 14, self.muted_color, wrap=438)
        for i, plan in enumerate(g.project_insurance_options(job)):
            self.project_insurance_card(job, plan, 188 + 108 * i)
        h.label(0, 408, localized_text('insurance.terms'), 13, self.muted_color, wrap=435)

    def project_insurance_card(self, job, plan, y, *, purchased=False):
        g, h = self.g, self.h
        h.rect(0, y, 440, 105 if plan['premium_saved'] else 99, self.background_color)
        self.display_caption(9, y + 6, plan['label'], 18, self.foreground_color, True)
        note = (
            localized_text('insurance.coverage.extended')
            if plan['marine']
            else localized_text('insurance.coverage.warranty')
        )
        h.fit_label(9, y + 33, 420, note, 13, self.muted_color)
        if purchased:
            self.display_caption(
                304,
                y + 9,
                localized_text('insurance.purchase_day').format(day=plan['bought_day']),
                12,
                self.muted_color,
            )
        else:
            control = h.button(
                305,
                y + 4,
                126,
                28,
                localized_text('insurance.buy'),
                self.act(g.buy_project_insurance, job['id'], plan['plan']),
                'primary',
                enabled=g._check_open() and g.cash >= plan['premium'],
            )
            if g._check_open() and g.cash < plan['premium']:
                h.explain_button(control, localized_text('insurance.funds'))
        for x, label, key in (
            (9, localized_text('insurance.premium'), 'premium'),
            (152, localized_text('insurance.deductible'), 'deductible'),
            (295, localized_text('insurance.limit'), 'limit'),
        ):
            self.display_caption(x, y + 54, label, 12, self.muted_color)
            h.fit_label(x, y + 71, 134, self.format_euros(plan[key], 2), 15, self.foreground_color, True)
        if plan['premium_saved']:
            discount = g.insurance_advisor_discount(plan['advisor_grade'])
            hint = localized_text('insurer.premium_discount').format(
                rate=self.numeric_text(100 * discount, 1), saved=self.format_euros(plan['premium_saved'], 2)
            )
            h.fit_label(9, y + 89, 422, hint, 12, self.muted_color)

    def finance_overview(self):
        g, h = self.g, self.h
        if self.section_positions.get('finance') == self.INSURANCE_SECTION:
            self.project_insurance_panel()
            return
        sec = self.menu_tabs('finance', self.FINANCE_SECTIONS)
        panels = (
            self.yard_overview_panel,
            self.project_ledger,
            self.loan_amount,
            self.grant_panel,
            self.invoices_panel,
            self.utility_accounts_panel,
            self.weekly_report_panel,
        )
        if 1 <= sec <= len(panels):
            panels[sec - 1]()
            return
        if self.cash_projection_open:
            self.cash_projection_panel()
            return
        developer = getattr(g, 'developer_mode', False)
        if developer:
            h.fit_label(0, 58, 220, localized_text('dev.finance.funding'), 16, self.muted_color)
            h.fit_label(0, 84, 222, localized_text('dev.finance.unlimited'), 23, self.foreground_color, True)
            h.fit_label(0, 118, 440, localized_text('dev.finance.source'), 13, self.muted_color)
        else:
            self.display_caption(0, 58, localized_text('menus.finance.text_line.1'), 16, self.muted_color)
            h.fit_label(
                0, 84, 222, format_balance(g.cash), 28, self.coral if g.cash < 0 else self.foreground_color, True
            )
        result_value = round(g.stats['revenue'] - g.stats['expenses'], 2)
        self.display_caption(235, 58, localized_text('menus.finance.text_line.2'), 15, self.muted_color)
        result_color = (
            self.positive_color if result_value > 0 else self.coral if result_value < 0 else self.foreground_color
        )
        h.fit_label(235, 86, 205, format_balance(result_value), 23, result_color, True)
        self.display_caption(0, 144, localized_text('menus.finance.text_line.3'), 14, self.muted_color)
        self.display_caption(230, 144, localized_text('menus.finance.text_line.4'), 14, self.muted_color)
        for x, key in ((0, 'revenue'), (230, 'expenses')):
            h.fit_label(x, 169, 210, format_balance(g.stats[key]), 19, self.foreground_color, True)
        self.schedule_rule(210)
        self.heading_row(
            229, localized_text('dev.finance.history') if developer else localized_text('menus.finance.heading.1')
        )
        hist = g.history[-30:]
        if hist:
            balances = [round(r['income'] - r['expense'], 2) for r in hist] if developer else [r['cash'] for r in hist]
            base = min(0, *balances)
            high = max(0, *balances)
            scale = 64 / (high - base) if high > base else 0
            zero = 330 + base * scale
            self.h.rect(0, zero, 440, 1, self.line_row)
            if high == base:
                caption = (
                    'No net gain or loss in this period.'
                    if developer
                    else 'The balance was zero throughout this period.'
                )
                h.centered(0, 286, 440, caption, 14, self.muted_color)
            for i, value in enumerate(balances):
                if value:
                    height = max(1, abs(value) * scale)
                    h.rect(
                        2 + i * 14,
                        zero - height if value > 0 else zero,
                        11,
                        height,
                        self.positive_color if value > 0 else self.coral,
                    )
            annotation = (
                localized_text('dev.finance.history_total').format(total=format_balance(sum(balances)))
                if developer
                else f'Peak {format_balance(max(balances))}'
            )
            period = f'Day {hist[0]["day"]}' if len(hist) == 1 else f'Days {hist[0]["day"]}–{hist[-1]["day"]}'
            h.fit_label(0, 342, 440, f'{period} · {annotation}', 14, self.muted_color)
        self.schedule_rule(376)
        h.fit_label(0, 388, 289, f'Bank debt {self.format_euros(g.debt, 2)}', 17, self.foreground_color, True)
        h.button(299, 380, 141, 33, localized_text('insurance.nav'), self.open_project_insurance)
        credit = g.credit_terms()
        self.display_caption(
            0,
            421,
            f'Current limit {self.format_euros(credit["limit"])} · Environment {g.environment_score:.0f}/100',
            14,
            self.muted_color,
        )
        h.fit_label(0, 445, 440, self.payroll_index_line(), 13, self.muted_color)
        h.button(
            0,
            469,
            112,
            38,
            localized_text('menus.finance.button.1'),
            partial(self.change_section, 'finance', 3),
            'primary',
        )
        self.repayment_button(120, 469, 184, 38)
        h.button(
            312,
            469,
            128,
            38,
            localized_text('menus.finance.button.3'),
            partial(h.open, 'finance', 0, cash_projection_open=True, cash_projection_motor=None),
        )

    def choose_cash_projection_engine(self, propulsion_unit):
        self.cash_projection_motor = propulsion_unit
        self.h.refresh()

    def cash_projection_panel(self):
        g, h = self.g, self.h
        developer = getattr(g, 'developer_mode', False)
        propulsion_unit = self.cash_projection_motor
        forecast = g.daily_cash_projection(propulsion_unit)
        heading = (
            localized_text('finance.through').format(day=forecast['through_day'])
            if forecast['limited_by_deadline']
            else localized_text('menus.cash_forecast.heading.1')
        )
        self.heading_row(51, heading)
        base = forecast['rows']
        rows = forecast['motor_rows'] if propulsion_unit is not None else base
        if not rows:
            self.display_caption(0, 94, localized_text('menus.cash_forecast.text_line.1'), 17, self.muted_color)
            h.button(0, 468, 214, 39, localized_text('menus.cash_forecast.button.1'), h.back)
            return
        minimum_day = forecast['motor_low_day'] if propulsion_unit is not None else forecast['low_day']
        if developer:
            self.display_caption(0, 78, localized_text('dev.finance.unlimited'), 17, bold_font=True)
            costs = sum(row['operating'] + row['maintenance'] for row in rows)
            h.fit_label(
                0,
                108,
                440,
                localized_text('dev.finance.forecast_costs').format(amount=self.format_euros(costs, 2)),
                16,
                self.foreground_color,
                True,
            )
            h.fit_label(0, 132, 440, localized_text('dev.finance.forecast_note'), 13, self.muted_color)
        else:
            self.display_caption(
                0,
                78,
                localized_text('menus.cash_forecast.text_line.2') + ' ' + self.format_euros(g.cash, 2),
                17,
                bold_font=True,
            )
            minimum = forecast['motor_low_balance'] if propulsion_unit is not None else forecast['low_balance']
            low_msg = localized_text('menus.cash_forecast.low_msg.1')
            self.display_caption(
                0,
                108,
                f'{low_msg.format(day=minimum_day)} · {self.format_euros(minimum, 2)}',
                16,
                self.coral if minimum < 0 else self.warning_color,
                True,
            )
            if propulsion_unit is not None:
                baseline = self.format_euros(forecast['low_balance'], 2)
                self.display_caption(
                    0, 132, localized_text('menus.cash_forecast.text_line.3') + ' ' + baseline, 13, self.muted_color
                )
            loan_interest = rows[0].get('loan_interest', 0.0)
            if loan_interest and propulsion_unit is None:
                self.display_caption(
                    0,
                    132,
                    localized_text('finance.loan.forecast').format(amount=self.format_euros(loan_interest, 2)),
                    13,
                    self.muted_color,
                )
        headings = (
            localized_text('menus.cash_forecast.headings.1'),
            localized_text('menus.cash_forecast.headings.2'),
            localized_text('menus.cash_forecast.headings.3'),
            localized_text('menus.cash_forecast.headings.4'),
            localized_text('finance.maintenance_short'),
            localized_text('menus.cash_forecast.headings.6'),
        )
        columns = (35, 111, 188, 274, 349, 439)
        has_deposit = any(row.get('deposit_principal') for row in rows)
        has_loan = any(row.get('loan_principal_due') for row in rows)
        has_payment = has_deposit or has_loan
        if has_payment:
            payment_header = localized_text('credit.column') if has_loan else localized_text('finance.deposit.column')
            headings = (
                headings[0],
                localized_text('finance.deposit.receipts_column'),
                localized_text('finance.deposit.payroll_column'),
                headings[3],
                localized_text('finance.maintenance_short'),
                payment_header,
                headings[-1],
            )
            columns = (25, 93, 157, 221, 281, 354, 439)
        if developer:
            headings = (*headings[:-1], localized_text('dev.finance.net_flow'))
        widths = tuple(right - left - 6 for left, right in zip((0, *columns), columns))
        for x, width, label in zip(columns, widths, headings):
            heading = h.fit_label(
                x, 157, width, label, 11 if has_payment or developer else 12, self.muted_color, True, minimum=7
            )
            heading.node().setAlign(TextNode.ARight)
        for i, row in enumerate(rows):
            day = row['day']
            y = 179 + i * 23
            low = not developer and day == minimum_day
            if low:
                h.rect(0, y - 1, 440, 22, self.background_color)
            closing = row['balance']
            if developer:
                closing = round(
                    row['receipts']
                    - row['operating']
                    - row['maintenance']
                    - row.get('hearing_defense', 0.0)
                    + row.get('deposit_principal', 0.0)
                    + row.get('deposit_interest', 0.0)
                    - row.get('loan_principal', 0.0),
                    2,
                )
            values = [
                self.numeric_text(day),
                *(self.format_euros(row[key]) for key in ('receipts', 'payroll', 'other_costs', 'maintenance')),
                self.format_euros(closing),
            ]
            if has_deposit:
                deposit_amount = row.get('deposit_principal', 0.0) + row.get('deposit_interest', 0.0)
                values.insert(-1, self.format_euros(deposit_amount) if deposit_amount else '—')
            elif has_loan:
                value = self.format_euros(row['loan_principal']) if row.get('loan_principal_due') else '—'
                values.insert(-1, value)
            for x, width, value in zip(columns, widths, values):
                coral = x == columns[-1] and closing < 0
                color_value = self.coral if coral else self.warning_color if low else self.foreground_color
                node = h.label(x, y + 1, value, 13, color_value, low)
                node.setScale(min(13, width / max(1, node.node().getWidth())))
                node.node().setAlign(TextNode.ARight)
        self.schedule_rule(346)
        engines = (None, *ENGINE_MODELS)
        index = engines.index(propulsion_unit)
        defense = sum(row.get('hearing_defense', 0.0) for row in rows)
        hint_width = 250 if defense else 439
        hint = ''
        hint_color = self.muted_color
        for x, symbol, target in ((0, '‹', index - 1), (397, '›', index + 1)):
            h.button(
                x, 357, 43, 33, symbol, partial(self.choose_cash_projection_engine, engines[target % len(engines)])
            )
        if propulsion_unit is not None:
            quote = forecast['motor']
            cost = self.format_euros(quote['total'], 2)
            model = RESOURCE_INFO[propulsion_unit]['label']
            text = f'{model} · {cost}'
            if not quote['affordable']:
                hint = localized_text('menus.cash_forecast.hint.1')
            elif not g.arrival_within_session(quote['arrival']):
                hint = localized_text('finance.engine_after_deadline')
            else:
                hint = localized_text('menus.cash_forecast.hint.format.1').format(day=quote['arrival'])
            hint_color = self.warning_color if not quote['affordable'] else self.muted_color
        else:
            text = localized_text('menus.cash_forecast.text.1')
        h.centered(51, 365, 338, text, 15, self.foreground_color, True)
        last_overdue = rows[-1].get('loan_overdue', 0.0)
        if last_overdue and propulsion_unit is None:
            hint = localized_text('credit.forecast_overdue').format(amount=self.format_euros(last_overdue, 2))
            hint_color = self.warning_color
        if hint:
            h.fit_label(0, 397, hint_width, hint, 12, hint_color, minimum=9)
        if defense:
            offset = hint_width + 6 if hint else 0
            note = localized_text('finance.defense_in_other').format(amount=self.format_euros(defense, 2))
            h.fit_label(offset, 397, 439 - offset, note, 12, self.warning_color, minimum=8)
        accountant = g.admin_employed('accountant')
        assumptions = (
            localized_text('accountant.forecast') if accountant else localized_text('menus.cash_forecast.label.1')
        )
        h.label(0, 420, assumptions, 12, self.muted_color, wrap=435)
        if forecast['overdue']:
            self.display_caption(
                0,
                450,
                localized_text('menus.cash_forecast.text_line.4') + ' · ' + self.format_euros(forecast['overdue']),
                12,
                self.warning_color,
            )
        h.button(0, 468, 214, 39, localized_text('menus.cash_forecast.button.2'), h.back)
        if accountant:
            h.button(
                226, 468, 214, 39, localized_text('accountant.invoice_link'), partial(self.change_section, 'finance', 5)
            )

    def change_report_week(self, report_week_number):
        self.report_week = report_week_number
        self.h.refresh()

    def weekly_report_panel(self):
        g, h = self.g, self.h
        report_week_numbers = g.available_report_weeks()
        current = report_week_numbers.stop - 1
        week = current if self.report_week is None else max(report_week_numbers.start, self.report_week)
        week = min(current, week)
        r = g.weekly_report(week)
        first, end_value = (week - 1) * 7 + 1, week * 7
        self.heading_row(50, localized_text('menus.weekly_report.heading.1'))
        period = f'Week {week} · Days {first}–{end_value}'
        h.fit_label(0, 75, 212, period, 17, self.foreground_color, True, minimum=10)
        h.button(
            224,
            63,
            104,
            32,
            localized_text('menus.weekly_report.button.1'),
            partial(self.change_report_week, week - 1),
            enabled=week > report_week_numbers.start,
        )
        h.button(
            336,
            63,
            104,
            32,
            localized_text('menus.weekly_report.button.2'),
            partial(self.change_report_week, None if week + 1 == current else week + 1),
            enabled=week < current,
        )
        n = r['shifts']
        current_state = (
            localized_text('menus.weekly_report.status.1')
            if r['in_progress']
            else localized_text('menus.weekly_report.status.2')
        )
        if not r['in_progress'] and n < 7:
            current_state = (
                localized_text('menus.weekly_report.status.3')
                if r['first_day'] == 1
                else localized_text('menus.weekly_report.status.4')
            )
        start, last = r['first_day'], r['last_day']
        observed_value = f'Measured on day {start}' if start == last else f'Measured on days {start}–{last}'
        self.display_caption(0, 99, observed_value + ' · ' + f'{n} shifts · {current_state}', 13, self.muted_color)
        if not n:
            self.display_caption(0, 121, localized_text('menus.weekly_report.text_line.1'), 14, self.warning_color)
        else:
            warranty_items = g.warranty_claims(start + 1, last)
            if warranty_items:
                price_amount = sum(repair_charge['cost'] for repair_charge in warranty_items)
                annotation_line = (
                    localized_text('menus.weekly_report.annotation.1') + ' · ' + self.format_euros(price_amount, 2)
                )
                self.display_caption(0, 121, annotation_line, 14, self.warning_color)
        self.schedule_rule(146)

        developer = getattr(g, 'developer_mode', False)
        balance = round(r['income'] - r['expense'] if developer else r['cash_end'] - r['cash_start'], 2)
        signal = '+' if balance > 0 else '−' if balance < 0 else ''
        summary = (
            localized_text('dev.finance.weekly_result')
            if developer
            else localized_text('menus.weekly_report.text_line.2')
            + '  '
            + self.format_euros(r['cash_start'])
            + ' → '
            + self.format_euros(r['cash_end'])
        )
        change = h.fit_label(
            440,
            157,
            156,
            signal + self.format_euros(abs(balance)),
            15,
            self.positive_color if balance >= 0 else self.coral,
            True,
            minimum=11,
        )
        change.node().setAlign(TextNode.ARight)
        cash_width = 430 - change.node().getWidth() * change.getSx()
        h.fit_label(0, 157, cash_width, summary, 16, self.foreground_color, True, minimum=11)
        movement = (
            localized_text('menus.weekly_report.movement.1')
            + ' '
            + self.format_euros(r['income'])
            + ' · '
            + localized_text('menus.weekly_report.movement.2')
            + ' '
            + self.format_euros(r['expense'])
        )
        self.display_caption(0, 180, movement, 13, self.muted_color)
        self.schedule_rule(202)

        self.weekly_score_row(
            212, localized_text('menus.weekly_report.weekly_score_line.1'), r['environment_start'], r['environment_end']
        )
        water_reading = (
            localized_text('menus.weekly_report.water.1')
            + ' '
            + self.numeric_text(r['water_start'], 1)
            + ' → '
            + self.numeric_text(r['water_end'], 1)
        )
        air_reading = (
            localized_text('menus.weekly_report.air.1')
            + ' '
            + self.numeric_text(r['air_start'], 1)
            + ' → '
            + self.numeric_text(r['air_end'], 1)
        )
        self.display_caption(0, 235, water_reading + ' · ' + air_reading, 13, self.muted_color)
        loads = r['environmental_loads']
        source_items = {
            'workshop': localized_text('menus.weekly_report.sources.workshop.1'),
            'traffic': localized_text('menus.weekly_report.sources.traffic.1'),
            'fire': localized_text('menus.weekly_report.sources.fire.1'),
            'waste': localized_text('menus.weekly_report.sources.waste.1'),
        }
        greater_value = max(source_items, key=loads.get)
        record_notes = []
        if loads['water_in'] or loads['water_removed']:
            record_notes.append(
                localized_text('menus.weekly_report.append.1')
                + ' +'
                + self.numeric_text(loads['water_in'], 1)
                + ' / −'
                + self.numeric_text(loads['water_removed'], 1)
            )
        if loads['air_removed'] and r['air_end'] > r['air_start']:
            record_notes.append(
                localized_text('menus.weekly_report.append.2') + ' ' + self.numeric_text(loads['air_removed'], 1)
            )
        elif loads[greater_value]:
            record_notes.append(
                localized_text('menus.weekly_report.append.3')
                + ' · '
                + source_items[greater_value]
                + ' '
                + self.numeric_text(loads[greater_value], 1)
            )
        if record_notes:
            h.label(0, 255, '   ·   '.join(record_notes), 12, self.muted_color, wrap=436)
        self.schedule_rule(287)

        self.weekly_score_row(
            298, localized_text('menus.weekly_report.weekly_score_line.2'), r['safety_start'], r['safety_end']
        )
        contributing_factors = sorted(r['safety_changes'].items(), key=lambda item: abs(item[1]), reverse=True)
        names = {
            'equipment': localized_text('menus.weekly_report.display_names.equipment.1'),
            'fatigue': localized_text('menus.weekly_report.display_names.fatigue.1'),
            'policy': localized_text('menus.weekly_report.display_names.policy.1'),
            'shift': localized_text('menus.weekly_report.display_names.shift.1'),
            'training': localized_text('menus.weekly_report.display_names.training.1'),
            'expert': localized_text('menus.weekly_report.display_names.expert.1'),
        }
        highlight_style = [
            names[key] + ' ' + self.weekly_delta(field_value)
            for key, field_value in contributing_factors[:2]
            if field_value
        ]
        if not highlight_style:
            highlight_style = [
                localized_text('menus.weekly_report.highlight.1')
                if n
                else localized_text('menus.weekly_report.highlight.2')
            ]
        summary = ' · '.join(
            highlight_style + [localized_text('menus.weekly_report.summary.join.1') + ' ' + str(r['incidents'])]
        )
        h.label(0, 321, summary, 12, self.muted_color, wrap=436)
        self.schedule_rule(352)
        self.weekly_risk_panel()

    def weekly_delta(self, field_value):
        signal = '+' if field_value > 0 else '−' if field_value < 0 else ''
        return signal + self.numeric_text(abs(field_value), 1)

    def weekly_score_row(self, y, display_name, prior_value, after_value):
        delta = round(after_value - prior_value, 1)
        self.display_caption(
            0,
            y,
            display_name + '  ' + self.numeric_text(prior_value, 1) + ' → ' + self.numeric_text(after_value, 1),
            16,
            bold_font=True,
        )
        self.h.label(
            440,
            y,
            self.weekly_delta(delta) + ' ' + localized_text('weekly_score_line.setalign.node.label.1'),
            14,
            self.positive_color if delta >= 0 else self.coral,
            True,
        ).node().setAlign(TextNode.ARight)

    def weekly_risk_panel(self):
        g, h = self.g, self.h
        risks = g.report_delay_risks()
        self.heading_row(363, localized_text('menus.weekly_risks.heading.1'))
        if not risks:
            self.display_caption(0, 394, localized_text('menus.weekly_risks.text_line.1'), 14, self.muted_color)
            return
        captions = {
            'overdue': localized_text('menus.weekly_risks.captions.overdue.1'),
            'pace': localized_text('menus.weekly_risks.captions.pace.1'),
            'arrival': localized_text('menus.weekly_risks.captions.arrival.1'),
            'engineer': localized_text('menus.weekly_risks.captions.engineer.1'),
            'crew': localized_text('menus.weekly_risks.captions.crew.1'),
            'materials': localized_text('menus.weekly_risks.captions.materials.1'),
            'crane': localized_text('menus.weekly_risks.captions.crane.1'),
            'survey': localized_text('menus.weekly_risks.captions.survey.1'),
            'halt': localized_text('menus.weekly_risks.captions.halt.1'),
        }
        high_limit = (len(risks) - 1) // 2
        self.risk_page = min(self.risk_page, high_limit)
        base = self.risk_page * 2
        for index, row in enumerate(risks[base : base + 2]):
            y = 389 + index * 43
            h.button(0, y, 440, 39, '', partial(self.open_project_card, row['job_id']))
            self.display_caption(10, y + 4, f'#{row["job_id"]} {row["name"]}', 14, bold_font=True)
            detail = captions[row['reason']].format(days=row['days'])
            self.display_caption(
                10,
                y + 22,
                f'Due day {row["due"]} · {detail}',
                11,
                self.coral if row['reason'] == 'overdue' else self.muted_color,
            )
            self.display_caption(420, y + 8, '›', 18, self.accent_color)
        if high_limit:
            self.display_caption(0, 480, f'{self.risk_page + 1}/{high_limit + 1}', 13, self.muted_color)
            h.button(
                224,
                474,
                104,
                30,
                localized_text('menus.weekly_risks.button.1'),
                partial(self.select_list_item, 'risk_page', self.risk_page - 1),
                enabled=self.risk_page > 0,
            )
            h.button(
                336,
                474,
                104,
                30,
                localized_text('menus.weekly_risks.button.2'),
                partial(self.select_list_item, 'risk_page', self.risk_page + 1),
                enabled=self.risk_page < high_limit,
            )

    def utility_accounts_panel(self):
        g, h = self.g, self.h
        was_charged = bool(g.utility_day['day'])

        def bill_column(ledger):
            itemized = ledger['treatment_opex'] + ledger['wind_opex'] + ledger['waste_opex']
            # The aggregate also covers cameras, filtration and other costs that are not itemized.
            return dict(
                ledger,
                other_opex=max(0.0, round(ledger['opex'] - itemized, 2)),
                bill_total=round(ledger['energy_cost'] + ledger['water_cost'] + ledger['opex'], 2),
            )

        last = bill_column(g.utility_day if was_charged else g.utility_projection())
        total = bill_column(g.utility_totals)

        def line_row(y, caption_text, item_key, value_formatter, *, emphasized=False):
            h.fit_label(
                0,
                y,
                215,
                caption_text,
                15,
                self.foreground_color if emphasized else self.muted_color,
                emphasized,
                minimum=11,
            )
            for x, width, value, bold in ((317, 94, last[item_key], False), (440, 115, total[item_key], True)):
                caption = h.fit_label(
                    x, y, width, value_formatter(value), 15, self.foreground_color, bold or emphasized, minimum=10
                )
                caption.node().setAlign(TextNode.ARight)

        self.heading_row(51, localized_text('menus.service_accounts.heading.1'))
        detail = (
            localized_text('menus.service_accounts.detail_text.1') + str(last['day'])
            if was_charged
            else localized_text('menus.service_accounts.detail_text.2')
        )
        self.display_caption(0, 78, detail, 15, self.muted_color)
        column = (
            localized_text('menus.service_accounts.column.1')
            if was_charged
            else localized_text('menus.service_accounts.column.2')
        )
        h.fit_label(317, 107, 94, column, 13, self.foreground_color, True, minimum=10).node().setAlign(TextNode.ARight)
        h.fit_label(
            440,
            107,
            115,
            localized_text('service_accounts.setalign.node.label.1'),
            13,
            self.foreground_color,
            True,
            minimum=10,
        ).node().setAlign(TextNode.ARight)
        costs = (
            (localized_text('menus.service_accounts.cost_items.1'), 'energy_cost'),
            (localized_text('menus.service_accounts.cost_items.2'), 'water_cost'),
            (localized_text('menus.service_accounts.cost_items.3'), 'treatment_opex'),
            (localized_text('menus.service_accounts.cost_items.4'), 'wind_opex'),
            (localized_text('menus.service_accounts.cost_items.5'), 'waste_opex'),
            (localized_text('finance.utilities.other_opex'), 'other_opex'),
        )
        euros = partial(self.format_euros, dec=2)
        for i, (caption_text, item_key) in enumerate(costs):
            line_row(130 + i * 21, caption_text, item_key, euros)
        self.schedule_rule(255)
        line_row(261, localized_text('finance.utilities.bill_total'), 'bill_total', euros, emphasized=True)
        self.heading_row(291, localized_text('menus.service_accounts.heading.2'))
        for i, (caption_text, item_key, unit) in enumerate(
            (
                (localized_text('menus.service_accounts.1'), 'grid_kwh', 'kWh'),
                (localized_text('menus.service_accounts.2'), 'used_kwh', 'kWh'),
                (localized_text('menus.service_accounts.3'), 'waste_used_kwh', 'kWh'),
                (localized_text('menus.service_accounts.4'), 'water_m3', 'm³'),
            )
        ):
            line_row(
                313 + i * 23,
                caption_text,
                item_key,
                lambda field_value, u=unit: self.numeric_text(field_value, 1) + ' ' + u,
            )
        tariff = self.format_euros(GRID_PRICE, 2) + '/kWh · ' + self.format_euros(WATER_PRICE_PER_M3, 2) + '/m³'
        self.display_caption(
            0, 410, localized_text('menus.service_accounts.text_line.1') + tariff, 13, self.muted_color
        )
        if g.utility_billing_since > 2:
            self.display_caption(
                0,
                438,
                localized_text('menus.service_accounts.text_line.2') + str(g.utility_billing_since) + '.',
                12,
                self.warning_color,
            )
        h.button(0, 469, 440, 38, localized_text('menus.service_accounts.button.1'), h.open_green)

    def project_ledger(self):
        g, h = self.g, self.h
        yard_projects = list(g.jobs) + list(reversed(g.completed))
        j = self.project_picker(
            53, 'project_ledger_job_id', yard_projects, localized_text('menus.project_ledger.j.project_picker.1')
        )
        if not j:
            return
        if self.trial_report_job_id == j['id']:
            d = g.engineering_view(j)
            records = j['engineering']['reports']
            if records:
                self.trial_report_panel(j, d, records)
                return
        if self.show_project_billing:
            self.project_billing_panel(j)
            return
        a = g.project_accounts(j)
        final = 'delivered_day' in j
        rows = [
            (localized_text('menus.project_ledger.rows.1'), a['received']),
            (localized_text('menus.project_ledger.rows.2'), a['outstanding']),
            (localized_text('menus.project_ledger.rows.3'), a['materials']),
            (localized_text('menus.project_ledger.rows.4'), a['wages']),
            (localized_text('menus.project_ledger.rows.5'), a['survey']),
            (
                (
                    localized_text('outsource.finance')
                    if 'outsourcing' in a
                    else localized_text('menus.project_ledger.rows.6')
                ),
                a['rework'] + a.get('outsourcing', 0.0),
            ),
            (localized_text('menus.project_ledger.rows.7'), a['penalty']),
            (localized_text('menus.project_ledger.rows.8'), a['profit']),
            (
                localized_text('menus.project_ledger.rows.9')
                if final
                else localized_text('menus.project_ledger.rows.10'),
                a['expected_profit'],
            ),
        ]
        if handling := a.get('refit_handling'):
            rows.insert(6, (localized_text('refit.handling_fees'), handling))
        row_step = min(29, 232 / (len(rows) - 1))
        for i, (name, val) in enumerate(rows):
            y = 146 + i * row_step
            highlight = i >= len(rows) - 3
            self.display_caption(0, y, name, 15, self.muted_color)
            self.display_caption(
                259,
                y,
                self.format_euros(val) if val is not None else localized_text('impact.unknown'),
                15,
                self.positive_color if highlight and val is not None and val >= 0 else self.foreground_color,
                highlight,
            )
        if final:
            self.display_caption(
                0,
                418,
                f'Delivered on day {j["delivered_day"]}. Profit is based on invoiced revenue.',
                14,
                self.muted_color,
            )
        else:
            self.display_caption(0, 418, localized_text('menus.project_ledger.text_line.3'), 14, self.muted_color)
        policy_available = bool(g.project_insurance_options(j) or g.project_insurance_status(j))
        width = 141 if policy_available else 216
        h.button(
            0,
            467,
            width,
            39,
            localized_text('menus.project_ledger.button.1'),
            partial(self.select_list_item, 'show_project_billing', True),
        )
        if not final:
            h.button(
                width + 8,
                467,
                width,
                39,
                localized_text('menus.project_ledger.button.2'),
                partial(self.open_project_card, j['id'], 3),
            )
        elif j.get('engineering', {}).get('reports'):
            h.button(
                width + 8,
                467,
                width,
                39,
                localized_text('menus.project_ledger.button.3'),
                partial(self.open_delivery_archive, j['id']),
            )
        if policy_available:
            h.button(298, 467, 142, 39, localized_text('insurance.nav'), partial(self.open_project_insurance, j['id']))

    def project_billing_panel(self, j):
        g, h = self.g, self.h
        terms = g.billing_terms(j)
        self.heading_row(147, localized_text('menus.project_billing.heading.1'))
        self.display_caption(0, 177, j['customer_name'], 19, bold_font=True)
        self.display_caption(
            0,
            216,
            f'Deposit {self.format_euros(terms["advance"])} · Received on day {j["accepted_day"]}',
            15,
            self.positive_color,
        )
        rows = g.payment_history(j)
        if not rows:
            self.display_caption(0, 263, localized_text('menus.project_billing.text_line.1'), 16, self.muted_color)
        for i, row in enumerate(rows):
            y = 264 + i * 73
            self.display_caption(0, y, row['label'], 16, bold_font=True)
            self.display_caption(242, y, self.format_euros(row['amount']), 16, self.foreground_color, True)
            received_value = row['paid_day']
            current_state = (
                f'Paid on day {received_value}'
                if received_value
                else localized_text('menus.project_billing.status.1')
                if g.day > row['due']
                else localized_text('menus.project_billing.status.2')
            )
            self.display_caption(
                0,
                y + 28,
                f'Issued on day {row["issued"]} · Due on day {row["due"]} · {current_state}',
                14,
                self.positive_color if received_value else self.warning_color,
            )
            self.schedule_rule(y + 57)
        h.button(
            0,
            467,
            440,
            39,
            localized_text('menus.project_billing.button.1'),
            partial(self.select_list_item, 'show_project_billing', False),
        )

    def fixed_term_deposit(self):
        g, h = self.g, self.h
        account = g.bank_deposit
        active = account['active']
        self.heading_row(51, localized_text('finance.deposit.heading'))
        funding = (
            localized_text('dev.finance.unlimited')
            if getattr(g, 'developer_mode', False)
            else localized_text('finance.deposit.cash').format(amount=self.format_euros(g.cash))
        )
        self.display_caption(0, 73, funding, 19, bold_font=True)
        self.display_caption(
            0,
            104,
            localized_text('finance.deposit.total_interest').format(
                amount=self.format_euros(account['interest_total'], 2)
            ),
            15,
            self.positive_color,
        )
        self.schedule_rule(132)
        if active:
            maturity = active['maturity_day']
            main_item, interest = g._term_deposit_payment(maturity)
            rows = [
                (158, localized_text('finance.deposit.principal'), self.format_euros(main_item, 2)),
                (195, localized_text('finance.deposit.maturity_day'), self.numeric_text(maturity)),
            ]
            if not g._check_open():
                note = 'finance.deposit.unmatured_at_end'
            elif not g.arrival_within_session(maturity):
                note = 'finance.deposit.unmatured_by_deadline'
            else:
                note = 'finance.deposit.early_note'
                rows.extend(
                    (
                        (
                            232,
                            localized_text('finance.deposit.daily_rate'),
                            f'{self.numeric_text(active["rate"] * 100, 4)}%',
                        ),
                        (269, localized_text('finance.deposit.maturity_interest'), self.format_euros(interest, 2)),
                        (
                            306,
                            localized_text('finance.deposit.total_return'),
                            self.format_euros(main_item + interest, 2),
                        ),
                    )
                )
            for y, label, value in rows:
                self.display_caption(0, y, label, 15, self.muted_color)
                h.label(439, y, value, 17, self.foreground_color, True).node().setAlign(TextNode.ARight)
            h.label(0, 355, localized_text(note), 14, self.muted_color, wrap=433)
            h.button(
                225,
                467,
                215,
                39,
                localized_text('finance.deposit.early_button'),
                self.act(g.close_term_deposit),
                enabled=g._check_open(),
            )
        else:
            terms = g.term_deposit_quote()
            self.display_caption(
                0,
                154,
                localized_text('finance.deposit.rate_term').format(
                    days=TERM_DEPOSIT_DAYS, rate=self.numeric_text(terms['rate'] * 100, 4)
                ),
                16,
                self.foreground_color,
                True,
            )
            self.display_caption(
                0,
                188,
                localized_text('finance.deposit.reserve').format(amount=self.format_euros(terms['reserve'], 2)),
                15,
                self.muted_color,
            )
            h.label(0, 221, terms['reason'] or localized_text('finance.deposit.info'), 14, self.muted_color, wrap=433)
            if g.arrival_within_session(terms['maturity_day']):
                amounts = list(
                    dict.fromkeys(
                        amount
                        for amount in (50000.0, 150000.0, terms['max_amount'])
                        if TERM_DEPOSIT_MIN <= amount <= terms['max_amount']
                    )
                )
                for i, amount in enumerate(amounts):
                    quote = g.term_deposit_quote(amount)
                    label = localized_text('finance.deposit.open_option').format(
                        amount=self.format_euros(amount, 2 if amount % 1 else 0),
                        interest=self.format_euros(quote['interest'], 2),
                    )
                    h.button(
                        0,
                        269 + 45 * i,
                        440,
                        37,
                        label,
                        self.act(g.open_term_deposit, amount),
                        'primary',
                        quote['eligible'],
                    )
                h.label(0, 414, localized_text('finance.deposit.early_note'), 13, self.muted_color, wrap=435)
        h.button(0, 467, 215, 39, localized_text('finance.deposit.back'), h.back)

    def choose_loan_term(self, days):
        self.finance_loan_days = days
        self.h.refresh()

    def loan_amount(self):
        g, h = self.g, self.h
        if self.finance_deposit_open:
            self.fixed_term_deposit()
            return
        if self.finance_loan_schedule_open:
            self.loan_plan_panel()
            return
        days = self.finance_loan_days
        credit = g.loan_quote(days)
        self.heading_row(51, localized_text('credit.heading'))
        self.display_caption(
            0,
            76,
            localized_text('credit.available').format(amount=self.format_euros(credit['available'], 2)),
            20,
            self.positive_color if credit['eligible'] else self.warning_color,
            True,
        )
        terms_line = localized_text('credit.bank_limits').format(
            limit=self.format_euros(credit['limit']),
            debt=self.format_euros(g.debt, 2),
            score=self.numeric_text(credit['score'], 1),
        )
        h.fit_label(0, 110, 437, terms_line, 14, self.muted_color)
        self.schedule_rule(143)
        self.heading_row(154, localized_text('credit.choose_term'))
        for index, term in enumerate(LOAN_TERMS):
            label = localized_text('credit.term').format(months=term // LOAN_MONTH_DAYS, days=term)
            h.button(
                149 * index,
                176,
                142,
                33,
                label,
                partial(self.choose_loan_term, term),
                'selected' if term == days else 'normal',
            )
        if credit['amount']:
            total = localized_text('credit.total').format(amount=self.format_euros(credit['total'], 2))
            h.fit_label(0, 223, 439, total, 18, self.foreground_color, True)
            interest = localized_text('credit.interest').format(
                rate=self.numeric_text(credit['rate'] * 100, 5), amount=self.format_euros(credit['interest'], 2)
            )
            h.fit_label(0, 251, 438, interest, 13, self.muted_color)
            headings = (
                localized_text('credit.day_header'),
                localized_text('credit.principal_header'),
                localized_text('credit.interest_header'),
            )
            for x, title in zip((0, 219, 346), headings):
                self.display_caption(x, 279, title, 11, self.muted_color, True)
            for index, row in enumerate(credit['payments']):
                y = 298 + index * 21
                self.display_caption(0, y, localized_text('credit.due_day').format(day=row['day']), 13)
                self.display_caption(219, y, self.format_euros(row['principal'], 2), 13)
                self.display_caption(346, y, self.format_euros(row['interest'], 2), 13)
        else:
            self.display_caption(0, 230, localized_text('credit.no_draw'), 15, self.muted_color)
        note = credit['reason'] or localized_text('credit.quote_info')
        h.label(0, 367, note, 13, self.warning_color if credit['reason'] else self.muted_color, wrap=438)
        h.button(
            0,
            421,
            214,
            33,
            localized_text('credit.schedule'),
            partial(h.open, 'finance', 3, finance_loan_schedule_open=True),
            enabled=bool(g.debt),
        )
        h.button(
            225,
            421,
            215,
            33,
            localized_text('finance.deposit.button'),
            partial(h.open, 'finance', 3, finance_deposit_open=True),
        )
        h.button(
            0,
            467,
            214,
            39,
            localized_text('menus.credit.button.1') + self.format_euros(credit['amount'], 2),
            self.act(g.take_loan, days, credit),
            'primary',
            credit['eligible'],
        )
        self.repayment_button()

    def repayment_button(self, x=225, y=467, width=215, height=39):
        g, h = self.g, self.h
        repay, overdue = g.manual_loan_payment()
        prefix = 'credit.pay_overdue' if overdue else 'menus.credit.button.2'
        h.button(
            x,
            y,
            width,
            height,
            localized_text(prefix) + self.format_euros(repay, 2),
            self.act(g.repay_loan, (g.debt, repay, overdue)),
            enabled=g._check_open() and repay > 0 and g.cash >= repay,
        )

    def loan_plan_panel(self):
        g, h = self.g, self.h
        self.heading_row(51, localized_text('credit.current_heading'))
        summary = localized_text('credit.current_debt').format(amount=self.format_euros(g.debt, 2))
        self.display_caption(0, 76, summary, 21, bold_font=True)
        self.display_caption(
            0,
            109,
            localized_text('finance.loan.daily_cost').format(amount=self.format_euros(g.loan_interest_daily(), 2)),
            14,
            self.muted_color,
        )
        overdue = g.loan_principal_due()
        if overdue:
            self.display_caption(
                0,
                137,
                localized_text('credit.current_overdue').format(amount=self.format_euros(overdue, 2)),
                14,
                self.coral,
                True,
            )
        self.schedule_rule(196)
        self.heading_row(208, localized_text('credit.current_principal'))
        rows = g.loan_payment_schedule()
        if not rows:
            h.label(0, 237, localized_text('credit.no_scheduled'), 14, self.muted_color, wrap=438)
        else:
            start = self.draw_pagination('loan_schedule', len(rows), 4, y=421) if len(rows) > 4 else 0
            for index, row in enumerate(rows[start : start + 4]):
                y = 239 + index * 42
                day = localized_text('credit.due_day').format(day=row['day'])
                if row['day'] <= g.day:
                    day += ' · ' + localized_text('credit.overdue_badge')
                color = self.coral if row['day'] <= g.day else self.muted_color
                self.display_caption(0, y, day, 14, color)
                h.label(
                    439,
                    y,
                    self.format_euros(row['principal'], 2),
                    15,
                    self.coral if row['day'] <= g.day else self.foreground_color,
                    True,
                ).node().setAlign(TextNode.ARight)
                self.schedule_rule(y + 27)
        h.button(0, 467, 214, 39, localized_text('credit.back'), h.back)
        self.repayment_button()

    def grant_panel(self):
        g, h = self.g, self.h
        options = list(SUPPORT_PROGRAMS.items())
        self.heading_row(49, localized_text('menus.grants.heading.1'))
        start = self.draw_pagination('grants', len(options), 3, y=473)
        for i, (key, spec) in enumerate(options[start : start + 3]):
            status = g.grant_status(key)
            y = 75 + i * 114
            self.display_caption(0, y, spec['label'], 17, bold_font=True)
            rate = f'{self.numeric_text(100 * spec["rate"])}% of eligible costs'
            self.display_caption(
                0,
                y + 24,
                rate + localized_text('menus.grants.text_line.1') + self.format_euros(spec['cap']),
                14,
                self.muted_color,
            )
            h.label(0, y + 46, status['requirement'], 12, self.muted_color, wrap=435)
            if status['claimed']:
                label = localized_text('menus.grants.label.1')
            elif status['available']:
                label = localized_text('menus.grants.label.2') + self.format_euros(status['amount'], 2)
            else:
                label = (
                    localized_text('menus.grants.label.3')
                    if status['invested']
                    else localized_text('menus.grants.label.4')
                )
            h.button(
                0,
                y + 78,
                440,
                29,
                label,
                self.act(g.claim_grant, key),
                'primary' if status['available'] else 'normal',
                status['available'],
            )
        self.display_caption(
            0,
            429,
            localized_text('menus.grants.text_line.2') + self.format_euros(g.protection_totals['grants'], 2),
            15,
            bold_font=True,
        )
        if g.inspection['deadline']:
            self.display_caption(0, 451, localized_text('menus.grants.text_line.3'), 12, self.warning_color)

    def invoices_panel(self):
        g, h = self.g, self.h
        forecast = g.cash_forecast(7)
        developer = getattr(g, 'developer_mode', False)
        has_future = forecast['through_day'] > g.day
        h.art(0, 50, 98, 78, 'sketch', 'invoice')
        self.display_caption(110, 54, localized_text('menus.invoices.text_line.1'), 20, bold_font=True)
        self.display_caption(110, 84, self.format_euros(forecast['receivables']), 23, self.positive_color, True)
        funding = localized_text('dev.finance.unlimited') if developer else f'Cash {self.format_euros(g.cash)}'
        self.display_caption(
            0, 144, f'Overdue {self.format_euros(forecast["overdue"])}   ·   {funding}', 15, self.muted_color
        )
        if 'deposit_principal' in forecast:
            self.display_caption(
                0,
                166,
                localized_text('finance.deposit.forecast_line').format(
                    principal=self.format_euros(forecast['deposit_principal']),
                    interest=self.format_euros(forecast['deposit_interest'], 2),
                ),
                12,
                self.positive_color,
            )
        if main_item := forecast.get('loan_principal_due'):
            payment = localized_text('finance.principal').format(
                due=self.format_euros(main_item, 2), paid=self.format_euros(forecast['loan_principal'], 2)
            )
            h.fit_label(0, 166, 439, payment, 12, self.warning_color)
        heading = (
            localized_text('finance.through').format(day=forecast['through_day'])
            if forecast['limited_by_deadline']
            else localized_text('menus.invoices.heading.1')
        )
        self.heading_row(186, heading)
        accountant = g.admin_employed('accountant')
        if has_future:
            self.display_caption(0, 212, f'Expected payments {self.format_euros(forecast["due"])}', 15)
            operating = self.format_euros(forecast['operating'])
            booked = forecast['maintenance']
            expenses = (
                localized_text('finance.planned_costs').format(
                    operating=operating, maintenance=self.format_euros(booked)
                )
                if booked
                else f'Operating costs {operating}'
            )
            defense = forecast.get('hearing_defense', 0.0)
            if defense:
                expenses += ' · ' + localized_text('finance.defense_fees').format(amount=self.format_euros(defense, 2))
            h.fit_label(0, 238, 439, expenses, 15, self.foreground_color, minimum=9 if defense else 12)
            projected = forecast['projected']
            if developer:
                projected = round(projected - forecast['cash'], 2)
                summary = localized_text('dev.finance.net_flow_total').format(amount=self.format_euros(projected))
            else:
                summary = f'Projected cash {self.format_euros(projected)}'
            self.display_caption(0, 265, summary, 17, self.positive_color if projected >= 0 else self.coral, True)
            note = (
                localized_text('accountant.invoice_note')
                if accountant
                else localized_text('menus.invoices.text_line.2')
            )
            if defense:
                note = localized_text(
                    'finance.accountant_awards_excluded' if accountant else 'finance.invoice_awards_excluded'
                )
            if loan_overdue := forecast.get('loan_overdue'):
                unpaid = localized_text('credit.forecast_overdue').format(amount=self.format_euros(loan_overdue, 2))
                h.fit_label(0, 289, 439, unpaid, 13, self.warning_color)
                h.fit_label(0, 307, 439, note, 11, self.muted_color, minimum=9)
            else:
                h.label(0, 289 if accountant else 296, note, 13, self.muted_color, wrap=439)
        else:
            self.display_caption(0, 212, localized_text('menus.cash_forecast.text_line.1'), 15, self.muted_color)
        self.schedule_rule(324)
        rows = sorted(g.receivables(), key=lambda f: (f['due'], f['job_id']))
        if not rows:
            self.display_caption(0, 354, localized_text('menus.invoices.text_line.3'), 17, self.muted_color)
            h.button(
                0, 467, 440, 39, localized_text('menus.invoices.button.1'), partial(self.change_section, 'finance', 2)
            )
            return
        expected = (
            {
                (job['id'], g.billing_label(job, key)): day
                for job, key, _, day in g._future_invoice_collections()
                if g.arrival_within_session(day)
            }
            if accountant and has_future
            else {}
        )
        start = self.draw_pagination('invoices', len(rows), 2)
        for i, row in enumerate(rows[start : start + 2]):
            y = 339 + i * 60
            self.display_caption(0, y, f'{row["customer"]} · {row["label"]}', 14, bold_font=True)
            self.display_caption(
                0,
                y + 23,
                f'Due day {row["due"]}   ·   {self.format_euros(row["amount"])}',
                14,
                self.coral if row['due'] < g.day else self.muted_color,
            )
            if day := expected.get((row['job_id'], row['label'])):
                self.display_caption(
                    0, y + 42, localized_text('accountant.expected_day').format(day=day), 11, self.muted_color
                )
            self.schedule_rule(y + 56 if accountant else y + 50)
