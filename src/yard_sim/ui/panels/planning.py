"""Planning screens and player actions."""

import os
import subprocess
import sys
from functools import partial
from pathlib import Path

from yard_sim.analysis.crane_practice import CranePractice
from yard_sim.catalogs.trades import SCHEDULING_POLICIES
from yard_sim.catalogs.workshops import CAREER_TIERS, WORKER_DISMISSAL_COST
from yard_sim.resources import localized_text
from yard_sim.ui.planning_lab import CraneExercise


class PlanningMenu:
    def planning_panel(self):
        sec = self.menu_tabs(
            'planning',
            [
                localized_text('menus.planning.section.tab_labels.1'),
                localized_text('menus.planning.section.tab_labels.2'),
                localized_text('menus.planning.section.tab_labels.3'),
                localized_text('menus.planning.section.tab_labels.4'),
            ],
        )
        (self.campaign_plan_panel, self.experiment_plan_panel, self.planning_results_panel, self.crane_exercise_panel)[
            sec
        ]()

    def open_crane_exercise(self, return_view='planning'):
        self.h.app.auto = False
        self.h.open('planning', 3, exercise_return_panel=return_view, show_crane_task=False)

    def return_to_crane_exercise(self):
        tab, sec = ('journal', 1) if self.exercise_return_panel == 'delivery-review' else ('planning', 0)
        self.h.open(tab, sec, returning_to_menu=True)

    def choose_exercise_crane(self, priority_choice):
        exercise_view = self.crane_practice_state
        exercise_view.result_value = exercise_view.forecast_rows.get(priority_choice)
        self.h.refresh()

    def in_crane_practice(self):
        return self.h.tab == 'planning' and self.section_positions.get('planning', 0) == 3

    def open_crane_task(self):
        self.h.app.auto = False
        if self.crane_operation_view is None:
            try:
                self.crane_operation_view = CranePractice()
            except (ValueError, RuntimeError):
                self.h.notice(localized_text('menus.open_crane_operation.notice.1'), False)
                return
        self.crane_operation_view.result = None
        self.h.open('planning', 3, show_crane_task=True)

    def choose_crane_task(self, priority):
        practice = self.crane_operation_view
        practice.result = practice.options.get(priority)
        self.h.refresh()

    def crane_task_plan_panel(self):
        h = self.h
        practice = self.crane_operation_view
        result = practice.result
        self.heading_row(51, localized_text('menus.crane_operation_plan.heading.1'))
        h.button(0, 469, 216, 37, localized_text('menus.crane_operation_plan.button.1'), h.back)
        if result is not None:
            self.crane_task_result(practice)
            h.button(
                225,
                469,
                215,
                37,
                localized_text('menus.crane_operation_plan.button.2'),
                partial(self.choose_crane_task, None),
                'primary',
            )
            return
        h.label(
            0,
            78,
            localized_text('menus.crane_operation_plan.label.format.1').format(day=practice.day, hours=practice.hours),
            16,
            self.foreground_color,
            wrap=432,
        )
        for i, job in enumerate(practice.jobs[:2]):
            y = 153 + i * 120
            h.rect(0, y, 440, 112, self.background_color)
            h.label(10, y + 8, job['name'], 16, self.foreground_color, True, 420)
            self.display_caption(
                10,
                y + 33,
                localized_text('menus.crane_operation_plan.text_line.format.1').format(
                    due=job['due'], hours=job['hours']
                ),
                14,
                self.warning_color,
            )
            deliveries = practice.options[job['id']]['deliveries']
            first, second = (deliveries[row['id']]['delivery'] for row in practice.jobs[:2])
            self.display_caption(
                10,
                y + 56,
                localized_text('menus.crane_operation_plan.text_line.format.2').format(fishing=first, yacht=second),
                13,
                self.muted_color,
            )
            h.button(
                10,
                y + 77,
                252,
                27,
                localized_text('menus.crane_operation_plan.button.3'),
                partial(self.choose_crane_task, job['id']),
                'primary',
            )
        h.label(0, 398, localized_text('menus.crane_operation_plan.label.1'), 13, self.muted_color, wrap=432)

    def crane_task_result(self, practice):
        h = self.h
        result = practice.result
        priority = next(row['name'] for row in practice.jobs if row['id'] == result['priority'])
        h.label(
            0, 76, localized_text('menus.crane_operation_result.label.1') + priority, 17, self.accent_color, True, 435
        )
        for i, job in enumerate(practice.jobs):
            row = result['deliveries'][job['id']]
            y = 116 + i * 99
            h.rect(0, y, 440, 89, self.background_color)
            h.label(10, y + 6, job['name'], 16, self.foreground_color, True, 418)
            operation = (
                localized_text('menus.crane_operation_result.operation.format.1').format(day=row['launch'])
                if row['launch'] is not None
                else localized_text('menus.crane_operation_result.operation.1')
            )
            self.display_caption(10, y + 32, operation, 13, self.muted_color)
            timing = localized_text('menus.crane_operation_result.timing.format.1').format(
                due=job['due'], delivery=row['delivery']
            )
            state = (
                localized_text('menus.crane_operation_result.state.format.1').format(days=row['late'])
                if row['late']
                else localized_text('menus.crane_operation_result.state.1')
            )
            self.display_caption(
                10, y + 58, timing + ' · ' + state, 14, self.coral if row['late'] else self.positive_color
            )
        self.display_caption(
            0,
            428,
            localized_text('menus.crane_operation_result.text_line.1') + self.format_euros(result['total_penalty']),
            16,
            bold_font=True,
        )

    def crane_exercise_panel(self):
        h = self.h
        h.app.auto = False
        if self.show_crane_task:
            self.crane_task_plan_panel()
            return
        h.button(
            225, 438, 215, 26, localized_text('menus.crane_exercise_plan.button.1'), self.open_crane_task, 'primary'
        )
        self.display_caption(0, 48, localized_text('menus.crane_exercise_plan.text_line.1'), 22, bold_font=True)
        if not self.g.completed:
            h.label(0, 83, localized_text('menus.crane_exercise_plan.label.1'), 15, self.muted_color, wrap=436)
            h.button(
                0,
                148,
                440,
                39,
                localized_text('menus.crane_exercise_plan.button.2'),
                partial(h.open, 'production'),
                'primary',
            )
            return
        go_back = (
            localized_text('menus.crane_exercise_plan.back.1')
            if self.exercise_return_panel == 'delivery-review'
            else localized_text('menus.crane_exercise_plan.back.2')
        )
        h.button(0, 469, 218, 38, go_back, self.return_to_crane_exercise)
        if self.crane_practice_state is None:
            try:
                self.crane_practice_state = CraneExercise()
            except (ValueError, RuntimeError):
                h.label(0, 83, localized_text('menus.open_crane_operation.notice.1'), 15, self.coral, wrap=436)
                return
        exercise_view = self.crane_practice_state

        if exercise_view.result_value:
            self.crane_exercise_result(exercise_view)
            return
        h.label(
            0,
            82,
            localized_text('crane_training.intro').format(hours=exercise_view.shipyard_context.crane_shift_hours()),
            15,
            self.muted_color,
            wrap=436,
        )
        for i, pending_order in enumerate(exercise_view.work_queue):
            y = 141 + 127 * i
            h.rect(0, y, 440, 115, self.background_color)
            self.display_caption(12, y + 8, pending_order['name'], 17, bold_font=True)
            self.display_caption(
                12,
                y + 35,
                f'Due day {pending_order["due"]}  ·  {pending_order["hours"]} hours to launch',
                15,
                self.warning_color,
            )
            forecast = exercise_view.forecast_rows[pending_order['job_id']]
            decision_dates = [
                str(forecast['delivery_listing'][p['job_id']]['completed_delivery']) for p in exercise_view.work_queue
            ]
            self.display_caption(
                12,
                y + 59,
                f'Estimated delivery · Service boat day {decision_dates[0]} · Wooden boat day {decision_dates[1]}',
                14,
                self.muted_color,
            )
            h.button(
                12,
                y + 82,
                289,
                27,
                localized_text('menus.crane_exercise_plan.button.3'),
                partial(self.choose_exercise_crane, pending_order['job_id']),
                'primary',
            )
        h.label(0, 392, localized_text('menus.crane_exercise_plan.label.2'), 14, self.muted_color, wrap=436)

    def crane_exercise_result(self, exercise_view):
        h, result_value = self.h, exercise_view.result_value
        choice = next(p for p in exercise_view.work_queue if p['job_id'] == result_value['priority_choice'])
        self.display_caption(
            0,
            86,
            localized_text('menus.crane_exercise_result.text_line.1') + choice['name'],
            17,
            self.accent_color,
            True,
        )
        for i, pending_order in enumerate(exercise_view.work_queue):
            y = 122 + 120 * i
            assigned_job = result_value['delivery_listing'][pending_order['job_id']]
            h.rect(0, y, 440, 106, self.background_color)
            self.display_caption(12, y + 8, pending_order['name'], 17, bold_font=True)
            self.display_caption(
                12,
                y + 38,
                f'Launch {assigned_job["vessel_launch"]}  ·  Due {pending_order["due"]}  ·  Delivery {assigned_job["completed_delivery"]}',
                15,
                self.muted_color,
            )
            delay = max(0, assigned_job['completed_delivery'] - pending_order['due'])
            status = (
                f'{delay} days late · Penalty {self.format_euros(assigned_job["late_fee_value"])}'
                if delay
                else localized_text('menus.crane_exercise_result.status_line.1')
            )
            self.display_caption(12, y + 68, status, 15, self.coral if delay else self.positive_color, True)
        self.display_caption(
            0,
            370,
            localized_text('menus.crane_exercise_result.text_line.2')
            + self.format_euros(result_value['late_fee_value']),
            16,
            bold_font=True,
        )
        h.label(0, 398, localized_text('menus.crane_exercise_result.label.1'), 14, self.muted_color, wrap=436)
        h.button(
            226,
            469,
            214,
            38,
            localized_text('menus.crane_exercise_result.button.1'),
            partial(self.choose_exercise_crane, None),
            'primary',
        )

    def open_planning_menu(self, sec=0):
        self.h.open('planning', sec)

    def choose_scheduling_rule(self, schedule_rule):
        ok, message_text = self.g.set_scheduling(schedule_rule)
        if ok:
            self.current_offer = None
        self.h.notice(message_text, ok)

    def campaign_plan_panel(self):
        h, g = self.h, self.g
        rule = g.scheduling_policy
        self.heading_row(54, localized_text('menus.campaign_plan.heading.1'))
        for i, (key, title) in enumerate(
            (
                ('manual', localized_text('menus.campaign_plan.1')),
                ('fifo', 'FIFO'),
                ('edd', 'EDD'),
                ('slack', localized_text('menus.campaign_plan.2')),
            )
        ):
            h.button(
                i * 112,
                81,
                104,
                34,
                title,
                partial(self.choose_scheduling_rule, key),
                'selected' if rule == key else 'normal',
                g._check_open(),
            )
        detail_labels = {
            'manual': (
                'Book the crane and select a priority project in Operations. '
                'Switching to automatic scheduling clears manual bookings.'
            ),
            'fifo': ('Offers, shipments, and available crane jobs are scheduled in the order they arrive.'),
            'edd': ('Prioritize offers and projects with the nearest deadlines. Earlier arrivals break ties.'),
            'slack': (
                'Prioritize projects with the least time to spare after allowing for remaining work. '
                'Projects that can free up space receive extra priority.'
            ),
        }
        self.display_caption(0, 132, SCHEDULING_POLICIES[rule], 21, bold_font=True)
        h.label(0, 164, detail_labels[rule], 14, self.muted_color, wrap=433)
        self.schedule_rule(223)
        t = g.planning_totals
        days = t['days']
        self.heading_row(241, f'TOTAL UTILIZATION   ·    {days}-DAY PERIOD')
        active_jobs = [
            (
                localized_text('menus.campaign_plan.active_items.1'),
                t['crane_hours_used'],
                t['crane_hours_available'],
                self.warning_color,
            ),
            (
                localized_text('menus.campaign_plan.active_items.2'),
                t['slipway_occupied_days'],
                t['slipway_capacity_days'],
                self.positive_color,
            ),
            (
                localized_text('menus.campaign_plan.active_items.3'),
                t['dock_occupied_days'],
                t['dock_capacity_days'],
                self.positive_color,
            ),
        ]
        for i, (name, applied_count, available_items, color_value) in enumerate(active_jobs):
            y = 275 + i * 43
            outcome_fraction = applied_count / available_items if available_items else 0
            self.display_caption(0, y, name, 15, bold_font=True)
            self.display_caption(
                201, y, self.numeric_text(100 * outcome_fraction, 1) + '%' if available_items else '—', 15, color_value
            )
            h.bar(269, y + 6, 171, 6, outcome_fraction, color_value)
        self.schedule_rule(402)
        wait_time = t['crane_wait_job_days']
        self.display_caption(0, 417, f'Crane wait time · {wait_time} project-days', 15, self.muted_color)
        wind = t['crane_wind_wait_job_days']
        self.display_caption(0, 439, f'Strong winds delayed launches by {wind} project-days.', 13, self.muted_color)
        h.button(
            0, 474, 209, 36, localized_text('menus.campaign_plan.button.1'), partial(self.open_harbor_operations, 0)
        )
        h.button(
            217,
            474,
            223,
            36,
            localized_text('menus.campaign_plan.button.2'),
            partial(self.open_planning_menu, 1),
            'primary',
        )

    def configure_experiment(self, item_key, field_value):
        lab = self.h.app.planning_lab
        if not lab.underway:
            setattr(lab, item_key, field_value)
            self.h.refresh()

    def start_experiment(self):
        self.h.app.planning_lab.start_sequence()
        self.h.refresh()

    def experiment_plan_panel(self):
        h, lab = self.h, self.h.app.planning_lab
        self.display_caption(0, 47, localized_text('menus.experiment_plan.text_line.1'), 20, bold_font=True)
        h.label(0, 78, localized_text('menus.experiment_plan.label.1'), 14, self.muted_color, wrap=436)
        h.rect(0, 137, 440, 54, self.background_color)
        self.display_caption(
            11, 146, localized_text('menus.experiment_plan.text_line.2'), 16, self.foreground_color, True
        )
        self.display_caption(11, 169, localized_text('menus.experiment_plan.text_line.3'), 13, self.muted_color)
        h.rect(219, 146, 1, 34, self.line_row)
        self.display_caption(232, 146, 'FIFO · EDD · Slack', 14, self.warning_color, True)
        self.display_caption(232, 169, localized_text('menus.experiment_plan.text_line.4'), 13, self.muted_color)
        self.heading_row(208, localized_text('menus.experiment_plan.heading.1'))
        for i, n in enumerate((3, 10, 30)):
            h.button(
                i * 149,
                233,
                142,
                32,
                str(n),
                partial(self.configure_experiment, 'repeat_count', n),
                'selected' if n == lab.repeat_count else 'normal',
                not lab.underway,
            )
        self.heading_row(280, localized_text('menus.experiment_plan.heading.2'))
        for i, seed in enumerate((42, 120, 2026)):
            h.button(
                i * 149,
                305,
                142,
                32,
                str(seed),
                partial(self.configure_experiment, 'random_seed_value', seed),
                'selected' if seed == lab.random_seed_value else 'normal',
                not lab.underway,
            )
        self.schedule_rule(355)
        if lab.underway:
            completed_items, total = lab.work_progress
            self.display_caption(
                0, 373, f'{completed_items} / {total} simulations complete', 16, self.foreground_color, True
            )
            h.bar(0, 405, 440, 6, completed_items / max(1, total), self.accent_color)
        elif lab.error_detail:
            self.display_caption(0, 370, localized_text('menus.experiment_plan.text_line.5'), 16, self.coral, True)
            h.label(0, 394, lab.error_detail[:140], 13, self.muted_color, wrap=435)
        else:
            self.display_caption(0, 371, f'{9 * lab.repeat_count} independent simulations', 16, bold_font=True)
            self.display_caption(0, 402, localized_text('menus.experiment_plan.text_line.6'), 13, self.muted_color)
            self.display_caption(0, 425, localized_text('menus.experiment_plan.text_line.7'), 13, self.muted_color)
        h.button(
            0,
            474,
            440,
            36,
            localized_text('menus.experiment_plan.button.1')
            if lab.underway
            else localized_text('menus.experiment_plan.button.2'),
            self.start_experiment,
            'primary',
            not lab.underway,
        )

    def open_experiment_folder(self):
        folder_path = self.h.app.planning_lab.result_value['directory']
        try:
            if not Path(folder_path).is_dir():
                raise OSError(localized_text('menus.open_experiment_folder.1'))
            if sys.platform == 'win32':
                os.startfile(str(folder_path))
            else:
                command_arg = 'open' if sys.platform == 'darwin' else 'xdg-open'
                subprocess.Popen([command_arg, str(folder_path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as error_detail:
            self.h.notice(localized_text('menus.open_experiment_folder.notice.1') + str(error_detail), False)

    def planning_results_panel(self):
        h, lab = self.h, self.h.app.planning_lab
        if lab.result_value is None:
            self.heading_row(55, localized_text('menus.plan_results.heading.1'))
            if lab.underway:
                completed_items, total = lab.work_progress
                self.display_caption(0, 88, f'Simulation · {completed_items} / {total} runs', 20, bold_font=True)
                h.bar(0, 135, 440, 7, completed_items / max(1, total), self.accent_color)
                h.button(
                    0, 185, 220, 37, localized_text('menus.plan_results.button.1'), partial(self.open_planning_menu, 1)
                )
            else:
                self.display_caption(0, 87, localized_text('menus.plan_results.text_line.1'), 22, bold_font=True)
                h.label(0, 127, localized_text('menus.plan_results.label.1'), 15, self.muted_color, wrap=425)
                h.button(
                    0,
                    211,
                    228,
                    38,
                    localized_text('menus.plan_results.button.2'),
                    partial(self.open_planning_menu, 1),
                    'primary',
                )
            return
        repeat_count, random_seed_value = lab.result_parameters
        self.heading_row(49, f'AVERAGE · {repeat_count} RUNS   ·   SEED {random_seed_value}')
        for i, n in enumerate((2, 3, 4)):
            h.button(
                i * 149,
                78,
                142,
                32,
                f'{n} berths',
                partial(self.change_results_berths, n),
                'selected' if n == lab.berth_count else 'normal',
            )
        summary = {r['rule']: r for r in lab.result_value['summary'] if r['berths'] == lab.berth_count}
        for i, title in enumerate(('FIFO', 'EDD', localized_text('menus.plan_results.1'))):
            h.centered(155 + 95 * i, 133, 95, title, 14, self.foreground_color, True)
        rows = [
            (localized_text('menus.plan_results.rows.1'), 'delivered', 1),
            (localized_text('menus.plan_results.rows.2'), 'pending', 1),
            (localized_text('menus.plan_results.rows.3'), 'mean_late_days', 1),
            (localized_text('menus.plan_results.rows.4'), 'crane_utilization_pct', 1),
            (localized_text('menus.plan_results.rows.5'), 'project_margin_eur', 1),
            (localized_text('menus.plan_results.rows.6'), 'cash_flow_without_subsidies_eur', 1),
        ]
        for i, (title, key, dec) in enumerate(rows):
            y = 155 + 27 * i
            if i % 2 == 0:
                h.rect(0, y, 440, 26, self.background_color)
            self.display_caption(7, y + 6, title, 14, bold_font=True)
            for k, rule in enumerate(('fifo', 'edd', 'slack')):
                field_value = summary[rule][key]
                if field_value is not None and key.endswith('_eur'):
                    field_value /= 1000
                h.centered(
                    155 + 95 * k,
                    y + 6,
                    95,
                    '—' if field_value is None else self.numeric_text(field_value, dec),
                    14,
                    self.foreground_color,
                )
        self.schedule_rule(322)
        h.label(0, 338, localized_text('menus.plan_results.label.2'), 14, self.muted_color, wrap=431)
        folder_path = Path(lab.result_value['directory'])
        self.heading_row(410, localized_text('menus.plan_results.heading.2'))
        self.display_caption(0, 435, folder_path.name, 14, self.muted_color)
        h.button(0, 474, 214, 36, localized_text('menus.plan_results.button.3'), partial(self.open_planning_menu, 1))
        h.button(
            222, 474, 218, 36, localized_text('menus.plan_results.button.4'), self.open_experiment_folder, 'primary'
        )

    def change_results_berths(self, berth_count):
        self.h.app.planning_lab.berth_count = berth_count
        self.h.refresh()

    def learning_lab(self):
        g, h = self.g, self.h
        self.trade_buttons(50)
        role = self.category_pick
        counts = g.career_counts(role)
        free = g.free_career_counts(role)
        selected = getattr(self, 'career_preview', 'intern')
        self.display_caption(
            0,
            96,
            f'{self.crew_trade_panel(role)} · Crew experience {self.numeric_text(g.experience[role], 1)}/100',
            17,
            bold_font=True,
        )
        h.bar(0, 122, 440, 5, g.experience[role] / 100, self.accent_color)
        for i, (tier, spec) in enumerate(CAREER_TIERS.items()):
            y = 138 + i * 68
            wage = g.wage_per_worker() * spec['pay']
            pace = round(100 * spec['rate'])
            h.rect(0, y, 440, 64, self.background_color)
            card = h.button(
                0,
                y,
                235,
                64,
                '',
                partial(self.select_list_item, 'career_preview', tier),
                'selected' if tier == selected else 'normal',
            )
            h.art(3, y + 3, 85, 58, 'career', (role, tier))
            h.fit_label(97, y + 7, 132, spec['label'], 16, self.foreground_color, True)
            headcount = localized_text('employment_ui.headcount').format(count=counts[tier], free=free[tier])
            h.fit_label(97, y + 26, 132, headcount, 12, self.positive_color if free[tier] else self.muted_color)
            pay = localized_text('employment_ui.wage').format(wage=self.format_euros(wage), pace=pace)
            pay_label = h.fit_label(97, y + 43, 132, pay, 11, self.muted_color, minimum=9)
            if pay_label.node().getText() != pay:
                h.explain_button(card, pay)

            reason = g.worker_hire_reason(role, tier)
            hire = h.button(
                242, y + 9, 86, 29, localized_text('trial_ui.hire'), self.act(g.hire, role, tier), 'primary', not reason
            )
            if reason:
                h.explain_button(hire, reason, h.open_finances if g.cash < spec['cost'] else None)
            h.centered(242, y + 43, 86, self.format_euros(spec['cost']), 11, self.muted_color)

            blocker = g.worker_dismissal_reason(role, tier)
            dismiss = h.button(
                335,
                y + 9,
                98,
                29,
                localized_text('employment_ui.dismiss'),
                self.act(g.dismiss_worker, role, tier),
                'danger',
                not blocker,
            )
            h.centered(335, y + 43, 98, self.format_euros(WORKER_DISMISSAL_COST), 11, self.muted_color)
            if blocker and not h.modal:
                h.explain_button(dismiss, blocker)
        h.rect(0, 415, 440, 92, self.background_color)
        art = ('crew_activity', 'training-' + role)
        preview = h.button(4, 420, 89, 82, '', partial(h.enlarge, *art))
        h.art(5, 421, 87, 80, *art)
        h.explain_button(preview, localized_text('team.enlarge'))
        h.label(101, 421, localized_text('menus.learning.label.1'), 14, self.muted_color, wrap=329)
        h.button(
            101,
            467,
            331,
            39,
            localized_text('menus.learning.button.2'),
            self.act(g.staff_training, role),
            'primary',
            g._check_open()
            and g.cash >= 950
            and g.specialists[role] > 0
            and g.experience[role] < 100
            and g.training_day[role] != g.day,
        )
