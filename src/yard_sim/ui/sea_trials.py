"""Acceptance actions, trial reports, and trial crew screens."""

from functools import partial

from yard_sim.catalogs.engineering import trial_report_label
from yard_sim.catalogs.policies import TRIAL_CREW_LARGE_LENGTH, TRIAL_CREW_ROLE_LIMIT
from yard_sim.catalogs.trades import DIVER_REFIT_SPEED_BONUS, DIVER_TRIAL_FAULT_REDUCTION, TRIAL_CREW_ROLES
from yard_sim.resources import localized_text


class SeaTrialMenus:
    """Present trial decisions and reports from the shipyard model."""

    def open_acceptance_decision(self, job_id, *, rework=False, automatic_load=False):
        self.h.open(
            'production',
            2,
            automatic_load=automatic_load,
            on_open=partial(self.select_job, job_id),
            project_decision_id=None,
            show_repair_kit=False,
            show_report=rework,
        )

    def open_trial_crew(self, job_id=None):
        self.h.open('crew', self.TRIAL_CREW_SECTION, trial_job_id=job_id, trial_role=None)

    def open_trial_role(self, role):
        if role in TRIAL_CREW_ROLES:
            self.h.open('crew', self.TRIAL_CREW_SECTION, trial_role=role)

    def select_trial_project(self, job_id):
        self.trial_job_id = job_id
        self.h.refresh()

    def trial_employment_buttons(self, role, x, y, width, height):
        g, h = self.g, self.h
        half = (width - 7) / 2
        count = g.trial_crew.get(role, 0)
        cost = TRIAL_CREW_ROLES[role]['wage']
        hire = h.button(
            x,
            y,
            half,
            height,
            localized_text('trial_ui.hire'),
            self.act(g.hire_trial_crew, role),
            'primary',
            g.can_hire_trial_crew(role),
        )
        can_dismiss = g.can_dismiss_trial_crew(role)
        dismiss = h.button(
            x + half + 7,
            y,
            half,
            height,
            localized_text('employment_ui.dismiss'),
            self.act(g.dismiss_trial_crew, role),
            'danger',
            can_dismiss,
        )
        if count == TRIAL_CREW_ROLE_LIMIT:
            h.explain_button(hire, 'All positions for this role are filled.')
        elif g.cash < cost:
            h.explain_button(hire, *h._money_for_button(cost))
        else:
            h.explain_button(hire, localized_text('trial_ui.hire_cost').format(cost=self.format_euros(cost)))
        if not count:
            h.explain_button(dismiss, localized_text('employment_ui.empty'))
        elif not can_dismiss:
            hint = 'diver.dismiss_assigned' if role == 'diver' else 'trial_ui.reserved'
            h.explain_button(dismiss, localized_text(hint))

    def locate_trial_crew(self, role):
        app = self.h.app
        # A player can hire someone and open their card before the next scene tick.
        app.yard_staff.update(app.elapsed, 0.0, self.g)
        on_duty = (
            person
            for key, person in app.yard_staff.scene_staff.items()
            if key[0] == 'trial'
            and person.trade == role
            and person.duty_assignment
            and not person.object_node.isHidden()
        )

        def priority(person):
            assigned = person.current_project
            return (assigned is None, assigned != self.trial_job_id, person.n)

        person = min(on_duty, key=priority, default=None)
        if person is None:
            self.h.notice('No one in this role is on the waterfront right now.')
            return
        app.follow_worker(person.n)

    def trial_crew_panel(self):
        g, h = self.g, self.h
        self.heading_row(15, localized_text('trial_ui.heading'))
        requirement = localized_text('trial_ui.requirement').format(length=self.numeric_text(TRIAL_CREW_LARGE_LENGTH))
        h.label(0, 40, requirement, 14, self.muted_color, wrap=437)
        free_divers = g.free_trial_divers()
        for index, (role, row) in enumerate(TRIAL_CREW_ROLES.items()):
            y = 85 + 63 * index
            h.rect(0, y, 440, 58, self.background_color)
            benefits = h.button(4, y + 4, 241, 50, '', partial(self.open_trial_role, role), 'nav')
            h.art(5, y + 5, 74, 48, 'sea_crew', role)
            h.explain_button(benefits, localized_text('trial_crew.view_benefits').format(role=row['label']))
            count = g.trial_crew.get(role, 0)
            title = localized_text('diver.optional') if role == 'diver' else row['label']
            h.fit_label(90, y + 4, 135, title, 16, self.foreground_color, True)
            self.display_caption(230, y + 8, '›', 15, self.accent_color, True)
            wage = localized_text('trial_ui.wage').format(wage=self.format_euros(g.inflated_wage(row['wage']), 2))
            h.fit_label(90, y + 24, 150, wage, 13, self.muted_color)
            staff = (
                localized_text('diver.available').format(count=count, free=free_divers)
                if role == 'diver'
                else localized_text('trial_ui.employed').format(count=count)
            )
            h.fit_label(90, y + 41, 150, staff, 12, self.positive_color if count else self.muted_color, True)
            self.trial_employment_buttons(role, 253, y + 12, 179, 32)

        self.schedule_rule(338)
        total = localized_text('trial_ui.total').format(cost=self.format_euros(g.trial_crew_payroll_daily()))
        h.fit_label(0, 346, 440, total, 16, self.foreground_color, True)
        h.fit_label(0, 370, 440, localized_text('trial_crew.select_role'), 13, self.muted_color)
        jobs = sorted((job for job in g.jobs if g.trial_diver_eligible(job)), key=lambda job: (job['bay'], job['id']))
        job = g._job(self.trial_job_id) or (jobs[0] if jobs else None)
        if job is None:
            h.fit_label(0, 413, 440, localized_text('diver.no_project'), 14, self.muted_color)
            return
        if job not in jobs:
            jobs.insert(0, job)
        index = jobs.index(job)
        name = localized_text('diver.project').format(name=job['name'])
        h.fit_label(0, 398, 300 if len(jobs) > 1 else 440, name, 15, self.foreground_color, True)
        if len(jobs) > 1:
            h.button(
                306,
                391,
                78,
                30,
                localized_text('menus.choose.button.1'),
                partial(self.select_trial_project, jobs[max(0, index - 1)]['id']),
                enabled=index > 0,
            )
            h.button(
                390,
                391,
                50,
                30,
                localized_text('menus.choose.button.2'),
                partial(self.select_trial_project, jobs[min(index + 1, len(jobs) - 1)]['id']),
                enabled=index + 1 < len(jobs),
            )
        crew = g.trial_crew_status(job)
        if crew['booked_day'] and g.trial_required(job):
            message = localized_text('trial_ui.booked').format(day=crew['booked_day'])
        elif g.spec_can_deliver(job):
            message = localized_text('project.delivery')
        elif g.trial_required(job):
            message = g.trial_crew_blocker(job, crew) or localized_text('trial_ui.ready')
        else:
            message = localized_text('diver.refit_eligible' if g.trial_diver_eligible(job) else 'diver.ineligible')
        h.fit_label(0, 424, 440, message, 13, self.warning_color if crew['missing'] else self.positive_color)
        h.button(
            0,
            467,
            212,
            38,
            localized_text('trial_ui.return_project'),
            partial(h.open, 'production', 2, on_open=partial(self.select_job, job['id']), returning_to_menu=True),
            'nav',
        )
        if g.trial_diver_eligible(job):
            assigned = g.trial_diver_assigned(job)
            caption = localized_text('diver.release' if assigned else 'diver.assign')
            button = h.button(
                220,
                467,
                220,
                38,
                caption,
                self.act(g.assign_trial_diver, job['id'], not assigned),
                'nav' if assigned else 'primary',
                g._check_open() and (assigned or free_divers > 0),
            )
            if not assigned and not free_divers:
                h.explain_button(button, localized_text('diver.unavailable'))

    def trial_role_panel(self, role):
        g, h = self.g, self.h
        member = TRIAL_CREW_ROLES[role]
        self.heading_row(15, localized_text('trial_ui.heading'))
        h.fit_label(0, 47, 237, member['label'], 25, self.foreground_color, True)
        count = g.trial_crew.get(role, 0)
        staff = (
            localized_text('diver.available').format(count=count, free=g.free_trial_divers())
            if role == 'diver'
            else localized_text('trial_ui.employed').format(count=count)
        )
        h.fit_label(0, 82, 237, staff, 16, self.positive_color if count else self.muted_color, True)
        hire = localized_text('trial_crew.hiring_cost').format(cost=self.format_euros(member['wage'], 2))
        wage = localized_text('trial_crew.daily_wage').format(
            cost=self.format_euros(g.inflated_wage(member['wage']), 2)
        )
        h.fit_label(0, 110, 237, hire, 14, self.muted_color)
        h.fit_label(0, 135, 237, wage, 14, self.muted_color)
        portrait = h.button(249, 40, 191, 116, '', partial(h.enlarge, 'sea_crew', role), 'nav')
        h.art(250, 41, 189, 114, 'sea_crew', role)
        h.explain_button(portrait, localized_text('trial_crew.enlarge').format(role=member['label']))

        self.trial_employment_buttons(role, 0, 166, 440, 33)
        self.schedule_rule(207)
        self.heading_row(217, localized_text('trial_crew.benefits'))
        if role == 'diver':
            rate = localized_text('trial_crew.diver_refit').format(percent=round(100 * DIVER_REFIT_SPEED_BONUS))
            risk = localized_text('trial_crew.diver_fault').format(percent=round(100 * DIVER_TRIAL_FAULT_REDUCTION))
            h.fit_label(0, 248, 440, rate, 18, self.positive_color, True)
            h.label(0, 276, localized_text('trial_crew.diver_refit_detail'), 14, self.muted_color, wrap=430)
            h.fit_label(0, 323, 440, risk, 18, self.positive_color, True)
            h.label(0, 351, localized_text('trial_crew.diver_fault_detail'), 14, self.muted_color, wrap=430)
            h.label(0, 410, localized_text('trial_crew.diver_assignment'), 14, self.muted_color, wrap=430)
        else:
            requirement = localized_text(f'trial_crew.benefit.{role}').format(
                length=self.numeric_text(TRIAL_CREW_LARGE_LENGTH)
            )
            h.label(0, 248, requirement, 17, self.foreground_color, True, wrap=430)
            h.label(0, 324, localized_text('trial_crew.booking'), 15, self.muted_color, wrap=430)
        h.button(0, 467, 214, 38, localized_text('trial_crew.back'), h.back, 'nav')
        if count:
            h.button(222, 467, 218, 38, 'Locate in harbor', partial(self.locate_trial_crew, role), 'nav')

    @staticmethod
    def marine_trial_status(row):
        return localized_text('weather.trial_hold' if row['trial_blocked'] else 'weather.trial_ok')

    @staticmethod
    def marine_trial_reason(row):
        return localized_text(f'weather.risk.{row["trial_reason"]}') if row['trial_reason'] else ''

    @staticmethod
    def sea_trial_caption(view):
        day = view['trial_day']
        date = localized_text('eng.trial_day').format(day=day) if day else localized_text('eng.trial_window')
        if day and view.get('trial_hour') is not None:
            date += f' · {view["trial_hour"]:02d}:00 departure'
        civil_trial = view.get('civil_trial')
        return f'{date} · {civil_trial["label"]}' if civil_trial else date

    def _superyacht_quality_table(self, rows):
        h = self.h
        self.heading_row(269, localized_text('yacht.quality.requirements'))
        for index, row in enumerate(rows):
            y = 294 + 27 * index
            score = row['score']
            self.display_caption(0, y, row['label'], 15)
            value = self.numeric_text(score, 1) if score is not None else '—'
            self.display_caption(
                269,
                y,
                f'{value} / {self.numeric_text(row["target"])}',
                15,
                self.warning_color if score is None or score < row['target'] else self.positive_color,
                True,
            )
        h.fit_label(0, 391, 440, localized_text('yacht.quality.prevention'), 13, self.muted_color)

    def trial_repair_quote(self, view):
        return localized_text('acceptance.repair_pricing').format(
            repair=self.format_euros(view['rework_cost']),
            test=self.format_euros(view['acceptance_fee']),
            days=view['rework_days'],
        )

    def trial_handover_button(self, job):
        self.h.button(
            0,
            467,
            440,
            39,
            localized_text('menus.report.button.6'),
            partial(self.hand_over_vessel, job['id']),
            'primary',
            enabled=not self.g.handover_blocker(job),
        )

    def ready_trial_panel(self, j, d):
        h, g = self.h, self.g
        if g.spec_can_deliver(j):
            h.label(0, 411, localized_text('project.delivery'), 14, self.positive_color, wrap=437)
            self.trial_handover_button(j)
            return
        if d['quality_block']:
            text = d['quality_block']
        elif d['acceptance_block']:
            text = d['acceptance_block']
        elif j['inspection'] == 'pending' and d['mandatory_trial']:
            text = localized_text('eng.trial_wait').format(day=d['trial_day'])
        elif d['rework_until'] > g.day:
            text = localized_text('project.rework_date').format(day=d['rework_until'])
        elif d['awaiting_trial_crew']:
            text = g.trial_crew_blocker(j, d['trial_crew'])
        else:
            text = (
                self.sea_trial_caption(d) if d['mandatory_trial'] else localized_text('menus.engineering.text_line.1')
            )
        h.label(0, 411, text, 14, self.muted_color, wrap=437)
        self.trial_buttons(j, d, 467)

    def trial_buttons(self, j, d, y):
        h, g = self.h, self.g
        if not g.project_engineering_staffed(j):
            available_count = g.free_engineers()
            caption_text = (
                localized_text('menus.trial_buttons.display_label.1')
                if available_count
                else localized_text('menus.trial_buttons.display_label.2')
            )
            action = (
                self.act(g.assign_engineer, j['id'])
                if available_count
                else partial(self.open_naval_architects, j['id'])
            )
            deadline = g.project_staffing_deadline_reason(j)
            assign = h.button(0, y, 440, 39, caption_text, action, 'primary', g._check_open() and not deadline)
            if deadline:
                h.explain_button(assign, deadline)
        elif d['quality_block']:
            h.button(
                0,
                y,
                440,
                39,
                localized_text('quality.stage.button'),
                partial(self.open_stage_quality, j['id']),
                'primary',
            )
        elif d['acceptance_block']:
            h.button(0, y, 440, 39, localized_text('acceptance.unavailable'), None, 'primary', enabled=False)
        elif d['awaiting_trial_crew']:
            h.button(
                0,
                y,
                440,
                39,
                localized_text('trial_ui.open'),
                partial(self.open_trial_crew, j['id']),
                'primary',
                g._check_open(),
            )
        elif d['ready_to_test']:
            caption = (
                localized_text('eng.trial_needed') + ' · '
                if d['mandatory_trial']
                else localized_text('menus.trial_buttons.button.1')
            )
            enabled = g.cash >= d['acceptance_fee'] and g._check_open() and d['acceptance_day']
            h.button(
                0,
                y,
                440,
                39,
                caption + self.format_euros(d['acceptance_fee']),
                self.act(g.inspect_job, j['id']),
                'primary',
                enabled=bool(enabled),
            )
        else:
            display_caption = (
                localized_text('menus.trial_buttons.text_line.1')
                if j['inspection'] == 'pending'
                else localized_text('menus.trial_buttons.text_line.2')
            )
            h.button(0, y, 440, 39, display_caption, h.next_day, 'primary', g._check_open())

    def trial_report_panel(self, j, d, log_entries):
        h, g = self.h, self.g
        setback = min(self.report_history_offset, len(log_entries) - 1)
        r = log_entries[-1 - setback]
        civil_trial = d.get('civil_trial') if len(r['rows']) > 5 else None
        yacht_quality = bool(d['superyacht_quality_rows']) and len(r['rows']) == 8
        if yacht_quality:
            source = localized_text('yacht.quality.title')
        else:
            source = civil_trial['label'] if civil_trial else trial_report_label(r['source'])
        replay_available = bool(r['rows']) and r['source'] in ('sea_trial', 'external_inspection')
        report_width = 283 if replay_available else 440
        time = '' if r.get('departure_hour') is None else f' {r["departure_hour"]:02d}:00'
        h.fit_label(
            0,
            162,
            report_width,
            f'REPORT {r["attempt"]:02} · DAY {r["day"]}{time} · {source}',
            14,
            self.muted_color,
            True,
        )
        if replay_available:
            caption = (
                localized_text('trial.watch_sea') if r['source'] == 'sea_trial' else localized_text('trial.watch_check')
            )
            h.button(291, 154, 149, 24, caption, partial(h.app.watch_trial_replay, j['id'], r['attempt']), 'nav')
        self.display_caption(
            0,
            191,
            localized_text('menus.report.text_line.1') if r['passed'] else localized_text('menus.report.text_line.2'),
            21,
            self.positive_color if r['passed'] else self.coral,
            True,
        )
        h.button(
            231,
            185,
            100,
            30,
            localized_text('menus.report.button.1'),
            partial(self.select_list_item, 'report_history_offset', setback + 1),
            enabled=setback + 1 < len(log_entries),
        )
        h.button(
            337,
            185,
            103,
            30,
            localized_text('menus.report.button.2'),
            partial(self.select_list_item, 'report_history_offset', setback - 1),
            enabled=setback > 0,
        )
        columns = ((0, 204), (212, 97), (317, 123))
        for index, (x, width) in enumerate(columns, start=3):
            h.fit_label(x, 234, width, localized_text(f'menus.report.text_line.{index}'), 13, self.muted_color, True)
        (metric_x, metric_width), (measured_x, measured_width), (limit_x, limit_width) = columns
        spacing = 18 if yacht_quality else 20 if civil_trial else 27
        for i, row in enumerate(r['rows']):
            y = (253 if yacht_quality else 258) + spacing * i
            check_rule = trial_report_label(row['label'])
            screen_caption = {
                'Cruise range': 'Estimated range',
                'Cruise consumption': 'Estimated cruise consumption',
            }.get(check_rule, check_rule)
            unit = trial_report_label(row['unit']).replace('nautical miles', 'NM')
            extra = (civil_trial or yacht_quality) and i >= 5
            color = (self.positive_color if row['passed'] else self.coral) if extra else self.foreground_color
            h.fit_label(metric_x, y, metric_width, screen_caption, 14, color)
            value = f'{self.numeric_text(row["value"], 2)} {unit}'
            limit = f'{"≥" if row["minimum"] else "≤"}{self.numeric_text(row["target"], 2)} {unit}'
            h.fit_label(
                measured_x,
                y,
                measured_width,
                value,
                14,
                self.positive_color if row['passed'] else self.coral,
                True,
                minimum=10,
            )
            h.fit_label(limit_x, y, limit_width, limit, 13, self.muted_color, minimum=10)
        if r['rows']:
            unit = 'kWh' if d['fuel'] == 'electric' else 'L'
            consumption = f'  ·  {self.numeric_text(r["used"], 3)} {unit}' if d['drive'] else ''
            h.fit_label(
                0,
                402,
                440,
                f'Route {self.numeric_text(r["distance_nm"], 3)} NM{consumption}  ·  {self.numeric_text(r["elapsed"], 1)} s',
                14,
                self.muted_color,
            )
        if 'delivered_day' in j:
            h.button(
                0,
                467,
                440,
                39,
                localized_text('menus.report.button.3'),
                partial(self.select_list_item, 'trial_report_job_id', None),
            )
        elif setback:
            h.button(
                0,
                467,
                440,
                39,
                localized_text('menus.report.button.4'),
                partial(self.select_list_item, 'report_history_offset', 0),
            )
        elif d['can_rework']:
            detail = self.trial_repair_quote(d)
            h.fit_label(0, 427, 440, detail, 14, self.warning_color)
            h.button(
                0,
                467,
                440,
                39,
                localized_text('menus.report.button.5'),
                partial(self.select_list_item, 'show_report', True),
                'primary',
            )
        elif not g.project_engineering_staffed(j):
            self.trial_buttons(j, d, 467)
        elif r['passed'] and g.spec_can_deliver(j):
            self.trial_handover_button(j)
        else:
            if d['rework_until'] > g.day:
                self.display_caption(0, 427, f'Rework ends on day {d["rework_until"]}.', 15, self.warning_color)
            elif d['acceptance_block']:
                h.fit_label(0, 427, 440, d['acceptance_block'], 14, self.warning_color)
            elif j['inspection'] == 'pending':
                self.display_caption(0, 427, localized_text('menus.report.text_line.8'), 15, self.muted_color)
            elif d['awaiting_trial_crew']:
                h.fit_label(0, 427, 440, g.trial_crew_blocker(j, d['trial_crew']), 14, self.warning_color)
            else:
                self.display_caption(0, 427, localized_text('menus.report.text_line.9'), 15, self.muted_color)
            self.trial_buttons(j, d, 467)
