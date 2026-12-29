"""Quality screens and player actions."""

from functools import partial

from panda3d.core import TextNode

from yard_sim.catalogs.engineering import superyacht_quality_checks
from yard_sim.catalogs.management import ADMIN_ERROR_FACTOR, ADMIN_QUALITY_BONUS
from yard_sim.catalogs.performance import INTERMEDIATE_CHECK_COST, INTERMEDIATE_REPAIR_COST
from yard_sim.catalogs.quality import QUALITY_PHASE_TARGET
from yard_sim.resources import localized_text


class QualityMenu:
    def _issue_intermediate_inspection(self):
        self.h.open('production', 5, show_intermediate_inspection=True)

    def open_stage_quality(self, job_id, *, automatic_load=False):
        self.h.open(
            'production',
            5,
            on_open=partial(self.select_job, job_id),
            show_intermediate_inspection='trace',
            automatic_load=automatic_load,
        )

    def project_intermediate_inspection(self, job, check):
        h, g = self.h, self.g
        self.heading_row(156, localized_text('menus.interim_project_inspection.heading.1'))
        state = check['state']
        self.display_caption(
            0,
            184,
            {
                'available': 'Fit-out inspection',
                'inspection': 'Awaiting inspection',
                'clear': 'No defects found',
                'defect': 'Early rework available',
                'repair': 'Awaiting rework',
                'repaired': 'Early rework complete',
            }[state],
            19,
            bold_font=True,
        )
        if state == 'available':
            h.label(0, 220, localized_text('menus.interim_project_inspection.label.1'), 15, self.muted_color, wrap=434)
            h.label(0, 280, localized_text('menus.interim_project_inspection.label.2'), 14, self.muted_color, wrap=434)
        elif state in ('inspection', 'repair'):
            h.label(0, 225, localized_text('menus.interim_project_inspection.label.3'), 15, self.muted_color, wrap=434)
        else:
            score = self.numeric_text(check['score'], 1)
            day = check['inspected_day']
            self.display_caption(0, 230, f'Inspection day {day} · Score {score}/100', 15, self.muted_color)
            if state == 'defect':
                h.label(
                    0, 271, localized_text('menus.interim_project_inspection.label.4'), 14, self.muted_color, wrap=434
                )
                h.label(
                    0, 324, localized_text('menus.interim_project_inspection.label.5'), 14, self.muted_color, wrap=434
                )
            elif state == 'repaired':
                day = check['repaired_day']
                self.display_caption(0, 268, f'Rework day {day}', 15, self.muted_color, True)
        if check['deadline_reason']:
            h.fit_label(0, 393, 440, check['deadline_reason'], 14, self.warning_color)
        h.button(0, 467, 185, 39, localized_text('menus.interim_project_inspection.button.1'), h.back)
        if state == 'available':
            h.button(
                193,
                467,
                247,
                39,
                localized_text('menus.interim_project_inspection.button.2')
                + ' · '
                + self.format_euros(INTERMEDIATE_CHECK_COST),
                self.act(g.request_intermediate_inspection, job['id']),
                'primary',
                check['can_request'],
            )
        elif state == 'defect':
            h.button(
                193,
                467,
                247,
                39,
                localized_text('menus.interim_project_inspection.button.3')
                + ' · '
                + self.format_euros(INTERMEDIATE_REPAIR_COST),
                self.act(g.repair_intermediate_defect, job['id']),
                'primary',
                check['can_repair'],
            )

    def delivery_time_panel(self, job):
        g, h = self.g, self.h
        report = g.job_duration_report(job)
        total, measured, start, estimated = (report[key] for key in ('total', 'measured', 'from_day', 'estimated'))
        self.heading_row(49, localized_text('menus.delivery_duration.heading.1'))
        self.project_name(70, job['name'], 21)
        self.display_caption(0, 103, f'Actual duration {total} days', 16, bold_font=True)
        if estimated is not None:
            delta = total - estimated
            difference = ('+' if delta > 0 else '−' if delta < 0 else '') + str(abs(delta))
            self.display_caption(
                0, 131, f'Estimate at signing {estimated} days · Difference {difference} days', 14, self.muted_color
            )
        if not measured:
            h.label(0, 187, localized_text('menus.delivery_duration.label.1'), 15, self.muted_color, wrap=434)
        else:
            self.display_caption(
                0, 157, f'Tracked {measured}/{total} days · Started on day {start}', 13, self.muted_color
            )
            self.schedule_rule(180)
            titles = {
                'production': localized_text('menus.delivery_duration.titles.production.1'),
                'materials': localized_text('menus.delivery_duration.titles.materials.1'),
                'crane_wait': localized_text('menus.delivery_duration.titles.crane_wait.1'),
                'crane_work': localized_text('menus.delivery_duration.titles.crane_work.1'),
                'rework': localized_text('menus.delivery_duration.titles.rework.1'),
                'checks': localized_text('menus.delivery_duration.titles.checks.1'),
                'team': localized_text('menus.delivery_duration.titles.team.1'),
                'halt': localized_text('menus.delivery_duration.titles.halt.1'),
                'other': localized_text('menus.delivery_duration.titles.other.1'),
            }
            visible = [(key, days) for key, days in report['days'].items() if days]
            for index, (key, days) in enumerate(visible):
                y = 193 + 25 * index
                self.display_caption(0, y, titles[key], 14, self.muted_color)
                h.label(440, y, f'{days} days', 15, self.foreground_color, True).node().setAlign(TextNode.ARight)
                self.schedule_rule(y + 19)
            self.display_caption(0, 431, localized_text('menus.delivery_duration.text_line.1'), 13, self.muted_color)
        h.button(0, 468, 440, 38, localized_text('menus.delivery_duration.button.1'), h.back)

    @staticmethod
    def quality_phase_title(job, phase):
        if job.get('refit') and phase == 2:
            return localized_text('quality.phase.refit')
        return (
            localized_text('quality.phase.hull'),
            localized_text('quality.phase.propulsion'),
            localized_text('quality.phase.outfit'),
            localized_text('quality.phase.checks'),
        )[phase]

    def stage_quality_panel(self, job):
        g, h = self.g, self.h
        report = g.phase_quality_report(job)
        check = g.quality_audit_status(job)
        strict = bool(superyacht_quality_checks(job))
        title = localized_text('yacht.quality.phase_title') if strict else localized_text('quality.stage.title')
        self.heading_row(156, title)
        for row in report['rows']:
            if not row['name']:
                continue
            phase, score = row['phase'], row['score']
            y = 181 + phase * 29
            self.display_caption(0, y, self.quality_phase_title(job, phase), 14, self.foreground_color, True)
            if score is None:
                self.display_caption(231, y, localized_text('quality.stage.no_measure'), 13, self.muted_color)
            else:
                target = row['acceptance_target']
                color = self.warning_color if score < (target or QUALITY_PHASE_TARGET) else self.positive_color
                value = self.numeric_text(score, 1)
                text = f'{value} / {self.numeric_text(target)}' if target else f'{value}/100'
                self.display_caption(231, y, text, 14, color, True)
                errors = localized_text('quality.stage.errors').format(count=row['errors'])
                self.display_caption(322, y, errors, 13, self.muted_color)
        if report['riskiest']:
            shortfall = localized_text('quality.stage.riskiest').format(
                stage=self.quality_phase_title(job, report['riskiest']['phase'])
            )
        else:
            shortfall = localized_text('quality.stage.no_flag')
        h.fit_label(0, 301, 440, shortfall, 14, self.warning_color if report['riskiest'] else self.muted_color, True)
        if report['has_unallocated_work']:
            h.fit_label(0, 322, 440, localized_text('quality.stage.unallocated'), 12, self.muted_color)
        elif strict:
            h.fit_label(0, 322, 440, localized_text('yacht.quality.phase_legend'), 12, self.muted_color)
        self.schedule_rule(341)
        self.heading_row(351, localized_text('quality.audit.title'))
        state = check['state']
        color = self.muted_color
        if state == 'available':
            if check['can_book']:
                row = report['rows'][check['phase']]
                detail = localized_text('quality.audit.preview').format(stage=row['name'], day=check['due'])
            else:
                detail = check['reason']
        elif state == 'repaired':
            current = report['rows'][check['phase']]['score']
            detail = (
                f'Inspected on day {check["inspected"]} · {self.numeric_text(check["score"], 1)}/100\n'
                f'Repaired on day {check["repaired"]} · Current stage score {self.numeric_text(current, 1)}/100'
            )
            color = self.positive_color
        elif state == 'clear':
            detail = (
                f'{localized_text("quality.audit.clear")} '
                f'Day {check["inspected"]} · {self.numeric_text(check["score"], 1)}/100'
            )
            color = self.positive_color
        else:
            detail = check['reason'] or g.acceptance_quality_block(job)
            color = self.warning_color
        h.label(0, 377, detail, 14, color, wrap=435)
        if state == 'defect':
            h.fit_label(
                0,
                415,
                440,
                localized_text('quality.audit.defect_score').format(
                    score=self.numeric_text(check['score'], 1), target=self.numeric_text(check['repair_target'])
                ),
                13,
                self.muted_color,
            )
        h.button(0, 467, 169, 39, localized_text('quality.stage.back'), h.back)
        if state == 'available' and check['can_book']:
            label = localized_text('quality.audit.book').format(fee=self.format_euros(check['audit_fee']))
            h.button(177, 467, 263, 39, label, self.act(g.schedule_quality_audit, job['id']), 'primary')
        elif check.get('needs_architect'):
            h.button(
                177,
                467,
                263,
                39,
                localized_text('today.architects'),
                partial(self.open_naval_architects, job['id']),
                'primary',
                g.has_next_playable_shift(),
            )
        elif state == 'defect':
            label = localized_text('quality.audit.repair').format(fee=self.format_euros(check['repair_fee']))
            h.button(
                177, 467, 263, 39, label, self.act(g.repair_quality_audit, job['id']), 'primary', check['can_repair']
            )
        elif state in ('pending', 'repair'):
            h.button(177, 467, 263, 39, localized_text('quality.audit.advance'), h.next_day, 'primary', g._check_open())

    def project_quality_panel(self, j):
        g = self.g
        if self.show_intermediate_inspection == 'trace':
            self.stage_quality_panel(j)
            return
        check = g.intermediate_inspection(j)
        if self.show_intermediate_inspection and check:
            self.project_intermediate_inspection(j, check)
            return
        quality = g.job_quality(j)
        marine_risk = g.marine_incident_risk(j)
        self._quality_score_header(j, quality)
        hull = g.hull_status(j)
        self._hull_status_line(j, hull)
        if g.awaiting_hull_release(j):
            self._hull_release_view(j, hull)
            return
        if j['status'] != 'active':
            self._inactive_quality_view(j, check, marine_risk)
            return
        self._quality_forecast(j, marine_risk)
        self._quality_actions(j, check)

    def _quality_score_header(self, j, quality):
        """Draw the quality sketch, the overall score and the superyacht note."""
        h = self.h
        h.art(0, 159, 95, 71, 'sketch', 'quality')
        observed_value_entry = j.get('quality_work', 0) > 0
        self.display_caption(
            108,
            161,
            localized_text('menus.project_quality.text_line.1')
            if observed_value_entry
            else localized_text('menus.project_quality.text_line.2'),
            17,
            self.muted_color,
        )
        field_value = (
            f'{self.numeric_text(quality, 1)} / 100'
            if observed_value_entry
            else localized_text('menus.project_quality.value.2')
        )
        self.display_caption(
            108,
            190,
            field_value,
            24 if observed_value_entry else 18,
            self.positive_color if observed_value_entry else self.muted_color,
            True,
        )
        if superyacht_quality_checks(j):
            h.fit_label(
                108, 217, 331, localized_text('yacht.quality.different_gates'), 12, self.warning_color, minimum=10
            )

    def _hull_status_line(self, j, hull):
        """Draw the hull test result once the hull is built."""
        if hull['state'] != 'building' and not j.get('refit'):
            names = {
                'ready': localized_text('menus.project_quality.display_names.ready.1'),
                'testing': localized_text('menus.project_quality.display_names.testing.1'),
                'failed': localized_text('menus.project_quality.display_names.failed.1'),
                'repairing': localized_text('menus.project_quality.display_names.repairing.1'),
                'passed': localized_text('menus.project_quality.display_names.passed.1'),
            }
            color_value = self.coral if hull['state'] in ('failed', 'repairing') else self.positive_color
            field_name = names[hull['state']]
            if hull['score'] is not None:
                field_name += f' · {self.numeric_text(hull["score"], 1)}/100'
            self.display_caption(
                0, 233, localized_text('menus.project_quality.text_line.3') + field_name, 14, color_value, True
            )

    def _hull_release_view(self, j, hull):
        """Draw the hull release criteria and the actions that lead to it."""
        h = self.h
        self.display_caption(0, 272, hull['label'], 19, bold_font=True)
        if hull['checks']:
            self.display_caption(0, 301, f'Minimum per criterion {hull["limit"]}/100', 14, self.muted_color)
            for i, inspection_check in enumerate(hull['checks']):
                y = 330 + i * 24
                self.display_caption(0, y, inspection_check['label'], 15)
                color_value = self.coral if inspection_check['issue'] else self.positive_color
                self.display_caption(
                    348, y, f'{self.numeric_text(inspection_check["score"], 1)}/100', 15, color_value, True
                )
            if hull['issue']:
                h.label(0, 390, hull['issue'], 14, self.muted_color, wrap=438)
        else:
            self.display_caption(0, 307, localized_text('menus.project_quality.text_line.4'), 14, self.muted_color)
        h.button(
            0,
            467,
            214,
            39,
            localized_text('menus.project_quality.button.1'),
            partial(self.change_section, 'production', 0, returning_to_menu=True),
            'primary',
        )
        h.button(222, 467, 218, 39, localized_text('quality.stage.button'), partial(self.open_stage_quality, j['id']))

    def _inactive_quality_view(self, j, check, marine_risk):
        """Draw the quality notes and actions for a project that is not in active work."""
        h = self.h
        if check:
            h.button(
                222,
                423,
                218,
                36,
                localized_text('menus.project_quality.button.2'),
                self._issue_intermediate_inspection,
            )
        h.button(
            0,
            423,
            214 if check else 440,
            36,
            localized_text('quality.stage.button'),
            partial(self.open_stage_quality, j['id']),
            'primary',
        )
        self.display_caption(
            0,
            255,
            localized_text('menus.project_quality.text_line.5')
            if j.get('refit')
            else localized_text('menus.project_quality.text_line.6'),
            19,
            bold_font=True,
        )
        h.label(0, 294, localized_text('menus.project_quality.label.1'), 15, self.muted_color, wrap=432)
        if marine_risk:
            self.display_caption(
                0,
                349,
                localized_text('quality.marine_forecast').format(risk=self.numeric_text(marine_risk, 2)),
                14,
                self.warning_color,
            )
        h.button(
            0,
            467,
            440,
            39,
            localized_text('menus.project_quality.button.3'),
            partial(self.change_section, 'production', 3),
        )

    def _quality_forecast(self, j, marine_risk):
        """Draw the next stage forecast, its penalties and the quality staff effect."""
        g, h = self.g, self.h
        f = g.quality_factors(j)
        self.display_caption(0, 252, f'Next stage {self.numeric_text(f["forecast"], 1)}/100', 17, bold_font=True)
        self.display_caption(
            0,
            282,
            f'Crew {self.numeric_text(f["crew"], 0)}   ·   Materials {self.numeric_text(f["materials"], 0)}   ·   Environment {self.numeric_text(f["environment"], 0)}',
            15,
            self.muted_color,
        )
        self.display_caption(0, 313, localized_text('menus.project_quality.text_line.7'), 14, self.muted_color, True)
        self.display_caption(
            0,
            340,
            f'Rush {self.numeric_text(abs(f["rush_penalty"]), 1)}   ·   Shift {self.numeric_text(abs(f["overtime_penalty"]), 1)}   ·   Fatigue {self.numeric_text(abs(f["fatigue_penalty"]), 1)}',
            15,
            self.warning_color,
        )
        if weakest := g.phase_quality_report(j)['riskiest']:
            warning = localized_text('quality.stage.riskiest').format(
                stage=self.quality_phase_title(j, weakest['phase'])
            )
            h.fit_label(0, 357, 440, warning, 12, self.warning_color)
        self.display_caption(
            0, 374, f'Crew error risk this shift {self.numeric_text(g.error_risk(j), 1)}%', 15, self.muted_color
        )
        if marine_risk:
            self.display_caption(
                0,
                394,
                localized_text('quality.marine_forecast').format(risk=self.numeric_text(marine_risk, 2)),
                13,
                self.warning_color,
            )
        strength = g.admin_experience_factor('quality_controller')
        quality_note = (
            localized_text('admin.quality.effect').format(
                points=self.numeric_text(ADMIN_QUALITY_BONUS * strength, 1),
                reduction=self.numeric_text((1 - ADMIN_ERROR_FACTOR) * strength * 100, 1),
            )
            if strength
            else localized_text('menus.project_quality.text_line.8')
        )
        self.display_caption(0, 410, quality_note, 13, self.muted_color)

    def _quality_actions(self, j, check):
        """Draw the inspection, stage quality, rush and training buttons."""
        g, h = self.g, self.h
        if check:
            h.button(
                222, 430, 218, 31, localized_text('menus.project_quality.button.4'), self._issue_intermediate_inspection
            )
        h.button(
            0,
            430,
            214 if check else 440,
            31,
            localized_text('quality.stage.button'),
            partial(self.open_stage_quality, j['id']),
        )
        deadline = g.project_work_deadline_reason(g.day + 1)
        caption = localized_text(
            'menus.project_quality.button.5' if j.get('rush') else 'menus.project_quality.button.6'
        )
        rush = h.button(
            0,
            467,
            214,
            39,
            caption,
            self.act(g.set_rush, j['id'], not j.get('rush')),
            'primary',
            g._check_open() and not deadline,
        )
        if deadline:
            h.explain_button(rush, deadline)
        h.button(
            222, 467, 218, 39, localized_text('menus.project_quality.button.7'), partial(self.open_yard_menu, 'crew', 5)
        )
