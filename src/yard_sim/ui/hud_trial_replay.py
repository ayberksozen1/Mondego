"""Sea-trial replay panel and its repair notes."""

from functools import partial

from yard_sim.catalogs.engineering import trial_report_label
from yard_sim.catalogs.vessels import BOAT_TYPES, REFIT_LABEL
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p


class _HudTrialReplay:
    """Draw the replay of a sea trial and the repairs it asks for."""

    TRIAL_REPLAY_PANEL_WIDTH = 438

    TRIAL_REPLAY_PANEL_INSET = 22

    def trial_replay_panel_left(self):
        return self.w - self.TRIAL_REPLAY_PANEL_WIDTH - self.TRIAL_REPLAY_PANEL_INSET

    def draw_trial_replay(self):
        replay = self.app.trial_replay
        report = replay.report
        menu = self.yard_menu
        panel_width, height = self.TRIAL_REPLAY_PANEL_WIDTH, 572
        x, y = self.trial_replay_panel_left(), 72
        self.rect(0, 0, self.w, 54, p.BASE + 'F1')
        self.rect(0, 53, self.w, 1, p.BORDER)
        label = localized_text('trial.title_sea') if replay.sea else localized_text('trial.title_check')
        self.fit_label(20, 14, 465, label, 22, p.TEXT, True)
        objective = localized_text('trial.meta').format(day=report['day'], attempt=report['attempt'])
        self.fit_label(self.w - 315, 18, 292, objective, 15, p.MUTED, True)
        self.rect(x + 4, y + 5, panel_width, height, p.SHADOW + '99')
        self.rect(x, y, panel_width, height, p.PANEL + 'F7')
        self.rect(x, y, panel_width, 3, p.ACCENT)
        vessel = BOAT_TYPES[replay.job['type']]['name']
        if replay.job.get('refit'):
            vessel = f'{REFIT_LABEL} · {vessel}'
        self.fit_label(x + 17, y + 16, panel_width - 34, vessel, 22, p.TEXT, True)

        phases = {
            'systems': localized_text('trial.phase.systems'),
            'speed': localized_text('trial.phase.speed'),
            'turn': localized_text('trial.phase.turn'),
            'check': localized_text('trial.phase.check'),
        }
        if replay.complete:
            color = p.SUCCESS if report['passed'] else p.DANGER
            status = localized_text('trial.passed') if report['passed'] else localized_text('trial.failed')
        else:
            color = p.ACCENT
            status = phases[replay.phase]
        self.fit_label(x + 17, y + 57, panel_width - 34, status, 18, color, True)
        self.rect(x + 17, y + 94, panel_width - 34, 4, p.BORDER)
        self.trial_progress_width = panel_width - 34
        self.trial_progress_line = self.rect(
            x + 17, y + 94, max(0.02, self.trial_progress_width * replay.elapsed / replay.duration), 4, color
        )

        self.fit_label(x + 17, y + 117, 172, localized_text('trial.criteria'), 12, p.MUTED, True)
        self.fit_label(x + 204, y + 117, 191, localized_text('trial.target'), 12, p.MUTED, True)
        for i, row in enumerate(report['rows']):
            top = y + 142 + 25 * i
            if not i % 2:
                self.rect(x + 12, top, panel_width - 24, 23, p.SURFACE)
            title = trial_report_label(row['label'])
            self.fit_label(x + 17, top + 3, 176, title, 13, p.TEXT, minimum=10)
            if i < replay.visible_checks:
                unit = trial_report_label(row['unit']).replace('nautical miles', 'NM')
                hinge = '≥' if row['minimum'] else '≤'
                value = f'{menu.numeric_text(row["value"], 2)} / {hinge} {menu.numeric_text(row["target"], 2)} {unit}'
                self.fit_label(x + 204, top + 3, 149, value, 12, p.TEXT, minimum=9)
                result = localized_text('trial.row_pass') if row['passed'] else localized_text('trial.row_fail')
                self.fit_label(x + 358, top + 3, 61, result, 11, p.SUCCESS if row['passed'] else p.DANGER, True)
            else:
                self.label(x + 204, top + 3, '—', 12, p.MUTED)

        repair = self.trial_repair_notes(replay, x, y) if replay.complete and not report['passed'] else False
        source_note = localized_text('trial.note_sea') if replay.sea else localized_text('trial.note_check')
        self.label(x + 17, y + 458, source_note, 13, p.MUTED, wrap=402)
        self.button(x + 17, y + 516, 142, 38, localized_text('trial.back'), self.dismiss)
        if not replay.complete:
            self.button(
                x + 171,
                y + 516,
                panel_width - 188,
                38,
                localized_text('trial.skip'),
                self.app.skip_trial_replay,
                'primary',
            )
        elif repair:
            self.button(
                x + 171,
                y + 516,
                panel_width - 188,
                38,
                localized_text('trial.repair'),
                self.open_trial_repair,
                'primary',
            )
        else:
            self.button(
                x + 171,
                y + 516,
                panel_width - 188,
                38,
                localized_text('trial.restart'),
                self.app.restart_trial_replay,
                'primary',
            )

    def trial_repair_notes(self, replay, x, y):
        game, menu = self.game, self.yard_menu
        job = game._job(replay.job['id'])
        if not job or job['engineering']['reports'][-1] != replay.report:
            return False
        engineering = job['engineering']
        view = game.engineering_view(job)
        if view['acceptance_block']:
            self.label(x + 17, y + 390, view['acceptance_block'], 14, p.WARNING, wrap=402)
            return False
        if engineering['survey_due']:
            day = engineering['survey_due']
            text = localized_text('trial.booked').format(day=day)
            self.fit_label(x + 17, y + 390, 402, text, 15, p.SUCCESS, True)
            return False
        if view['can_rework']:
            text = localized_text('trial.repair_cost').format(
                cost=menu.format_euros(view['rework_cost'], 2), test=menu.format_euros(view['acceptance_fee'], 2)
            )
            earliest = game.day + view['rework_days'] + 1
        elif engineering['rework_until'] > game.day:
            text = localized_text('trial.repair_day').format(day=engineering['rework_until'])
            earliest = engineering['rework_until'] + 1
        else:
            return False
        self.fit_label(x + 17, y + 390, 402, text, 15, p.WARNING, True)
        date = game.acceptance_day(job, earliest)
        if date is None:
            hint = localized_text('trial.retest_unavailable')
        elif view['can_rework']:
            hint = localized_text('trial.retest_estimate').format(day=date)
        else:
            hint = localized_text('trial.retest_pending').format(day=date)
        self.label(x + 17, y + 419, hint, 13, p.MUTED, wrap=402)
        return view['can_rework']

    def open_trial_repair(self):
        job_id = self.app.trial_replay.job['id']
        self.dismiss()
        self.open(
            'production',
            2,
            on_open=partial(self.yard_menu.select_job, job_id),
            project_decision_id=None,
            show_report=True,
        )
