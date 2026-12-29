"""Today card: the actions, alerts and first-delivery guide of the current day."""

from functools import partial

from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.trades import TRIAL_CREW_ROLES
from yard_sim.catalogs.workshops import (
    ENGINEER_RECRUITMENT_COST,
)
from yard_sim.presentation.labels import format_euros, format_number, unit_label
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p
from yard_sim.ui.captions import _PART


class _HudToday:
    """Draw the Today card and run its quick actions."""

    def _today_overview(self, learning):
        g = self.game
        # On a wide screen the card grows to the left so that its rows keep their captions whole.
        width = 308 + max(0.0, min(60.0, (self.w - 1180) * 0.25))
        x, y = self.w - 18 - width, 129 if g.protest_active else 85
        if learning:
            self._first_delivery_overview(x, y, width, g.first_delivery_step())
            return
        actions = self.yard_menu.visible_today_actions()
        resume = g.first_delivery_guide_paused and not g.completed and g._check_open()
        height = 53 + len(actions) * 54 if actions else 79
        if resume:
            height += 38
        self.hot.append((x, y, width, height))
        self.guide_region('today', x, y, width, height)
        self.rect(x + 4, y + 4, width, height, p.SHADOW + '85')
        self.rect(x, y, width, height, p.PANEL + 'F5')
        self.rect(x, y, width, 2, p.ACCENT)
        self.button(
            x + 10,
            y + 9,
            width - 20,
            32,
            localized_text('hud.today_overview.button.1'),
            partial(self.open, 'today', 0),
            'nav',
            enabled=not self.modal,
            icon='today',
        )
        self.fit_label(x + width - 85, y + 18, 54, f'Day {g.day}', 12, p.MUTED)
        self.label(x + width - 32, y + 14, '›', 16, p.MUTED, True)
        for index, action in enumerate(actions):
            self._today_row(x + 10, y + 48 + 54 * index, width - 20, action, compact=True)
        if not actions:
            self.label(x + 15, y + 51, localized_text('hud.today_overview.label.1'), 14, p.MUTED)
        if resume:
            self.button(
                x + 10,
                y + height - 38,
                width - 20,
                29,
                localized_text('tutorial.resume'),
                partial(self.yard_menu.toggle_guide_pause, False),
                'nav',
                not self.modal,
            )

    def _first_delivery_overview(self, x, y, width, step):
        menu = self.yard_menu
        action = next(
            (
                row
                for row in menu.visible_today_actions(limit=None)
                if row['critical'] and menu._today_guided_alert(step, [row]) is None
            ),
            None,
        )
        height = 190 + (54 if action else 0)
        self.hot.append((x, y, width, height))
        self.guide_region('today', x, y, width, height)
        self.rect(x + 4, y + 4, width, height, p.SHADOW + '85')
        self.rect(x, y, width, height, p.PANEL + 'F5')
        self.rect(x, y, width, 2, p.ACCENT)
        self.fit_label(x + 12, y + 11, width - 118, localized_text('guide.harbor_title'), 15, p.ACCENT, True)
        self.button(
            x + width - 99,
            y + 7,
            87,
            26,
            localized_text('tutorial.skip'),
            partial(menu.toggle_guide_pause, True),
            'nav',
            not self.modal,
        )
        self.fit_label(x + 12, y + 36, width - 24, menu.guide_step_progress(step), 12, p.MUTED)
        menu.guide_bar(x + 12, y + 57, width - 24, step['phase'])
        title, _ = menu.guide_step_text(step)
        self.fit_label(x + 12, y + 70, width - 24, title, 19, p.TEXT, True)
        live = self.game.first_delivery_context(step)
        context = menu.guide_step_status(step, live)
        text_x = x + 12
        if step.get('vessel_type'):
            self.art(text_x, y + 98, 70, 39, 'vessel', step['vessel_type'])
            text_x += 80
        available = x + width - 12 - text_x
        if step['name']:
            self.fit_label(text_x, y + 98, available, step['name'], 14, p.TEXT, True)
        if context and context != step['name']:
            self.fit_label(text_x, y + (119 if step['name'] else 105), available, context, 12, p.MUTED, minimum=11)
        caption, callback = menu.guide_step_action(step)
        next_task = self.button(x + 12, y + 145, width - 104, 33, caption, callback, 'primary', not self.modal)
        if context and not self.modal:
            self.explain_button(next_task, context)
        self.button(
            x + width - 84,
            y + 145,
            72,
            33,
            localized_text('guide.open'),
            partial(self.open, 'guide'),
            'nav',
            not self.modal,
        )
        if action:
            self._today_row(x + 10, y + 186, width - 20, action, compact=True)

    def _today_row(self, x, y, width, action, *, compact):
        if not compact:
            self._today_alert_row(x, y, width, action)
            return
        height = 48
        color = p.DANGER if action['critical'] else p.INFO
        quick = self._today_quick_action(action)
        quick_width = 58 if quick else 0
        widget = self.button(
            x,
            y,
            width - quick_width,
            height,
            '',
            partial(self._open_today_action, action),
            'nav',
            enabled=not self.modal,
        )
        self.rect(x, y, 3, height, color)
        icon = action.get('tab')
        self.icon(icon if icon in self.TAB_ICONS else 'today', x + 9, y + 15, color, 18, paper_padding=3)
        # The quick button takes the place of the row's arrow, so the captions run up to it.
        text_width = width - 40 - quick_width if quick else width - 62
        if quick:
            caption, callback, hint = quick
            button = self.button(
                x + width - quick_width + 3, y + 9, quick_width - 3, 30, caption, callback, 'primary', not self.modal
            )
            if not self.modal:
                self.explain_button(button, hint)
        else:
            self.label(x + width - 20, y + 13, '›', 17, color, True)
        title = self._today_action_title(action)
        full = _PART.join(value for value in (action.get('urgency', ''), action['detail']) if value)
        detail = self.with_urgency(action, action['detail'], text_width)
        cut = detail != full
        for value, offset, size, ink, bold in ((title, 5, 15, p.TEXT, True), (detail, 25, 13, p.MUTED, False)):
            node = self.fit_label(x + 34, y + offset, text_width, value, size, ink, bold)
            cut = cut or node.node().getText() != str(value)
        if not self.modal:
            caption = self._today_action_caption(action)
            tip = [value for value in (title, full) if value] if cut else []
            self.explain_button(widget, '\n'.join(tip + [caption]))

    def _today_quick_action(self, action):
        """A one-click answer for the two staffing decisions a new player most often stalls on:
        a project without its naval architect, and a sea trial without its crew. The player still
        takes the decision and pays for it; the row's caption says what it costs."""
        g = self.game
        kind = self._today_action_kind(action)
        job = g._job(action.get('job_id')) if action.get('job_id') is not None else None
        if job is None:
            return None
        # The button appears only when its action can succeed now; otherwise the row opens the card that explains why.
        if kind == 'engineer' and not job['engineer'] and not g.project_staffing_deadline_reason(job):
            if g.free_engineers() > 0:
                hint = localized_text('today.quick.engineer_assign').format(name=job['name'])
                return (
                    localized_text('today.quick.assign'),
                    partial(self.action, g.hire_and_assign_engineer, job['id']),
                    hint,
                )
            if g.engineer_hire_reason(job['id']):
                return None
            hint = localized_text('today.quick.engineer_hire').format(
                cost=format_euros(ENGINEER_RECRUITMENT_COST), name=job['name']
            )
            return localized_text('today.quick.hire'), partial(self.action, g.hire_and_assign_engineer, job['id']), hint
        if kind == 'trial_crew':
            missing, cost = g.missing_trial_crew_cost(job)
            if missing and g.can_hire_missing_trial_crew(job):
                roles = ', '.join(TRIAL_CREW_ROLES[role]['label'] for role in missing)
                hint = localized_text('today.quick.trial_crew').format(
                    roles=roles, cost=format_euros(cost), name=job['name']
                )
                return (
                    localized_text('today.quick.hire'),
                    partial(self.action, g.hire_missing_trial_crew, job['id']),
                    hint,
                )
        return None

    def _today_action_title(self, action):
        pending = localized_text('freight.today_pending')
        return (
            localized_text('today.waiting_materials')
            if action['kind'] == 'supply_wait' and action['title'] == pending
            else action['title']
        )

    def _today_evidence(self, action):
        detail, hint = action['detail'], action['hint']
        if action['kind'] == 'stock' or hint == localized_text('today.safety_review'):
            hint = ''
        if action['kind'] == 'materials':
            job = self.game._job(action['job_id'])
            missing = self.game.stage_supply(job)[0] if job else {}
            if missing:
                lots = ', '.join(
                    f'{format_number(qty)} {unit_label(RESOURCE_INFO[key]["unit"], qty)} {RESOURCE_INFO[key]["label"]}'
                    for key, qty in missing.items()
                )
                hint = localized_text('today.missing_lots').format(lots=lots)
        return detail, hint

    @staticmethod
    def _today_action_kind(action):
        kind = action.get('decision_kind') or action['kind'].removeprefix('project_manager_')
        if kind == 'crisis':
            return 'fire' if action['tab'] == 'impact' else 'strike'
        if kind == 'closed' and action['tab'] == 'security':
            return 'regulator'
        if kind == 'delay' and action['tab'] == 'operations':
            return 'crane_delay'
        return kind

    def _today_action_caption(self, action):
        kind = self._today_action_kind(action)
        specific = {
            'engineer': 'today.architects',
            'project_specialist': 'staff.manage',
            'trial_crew': 'trial_ui.open',
            'survey': 'project.open_tests',
            'rework': 'menus.ready_for_delivery.project_action.10',
            'hull': 'tutorial.view_hull',
            'hull_repair': 'tutorial.view_hull',
            'drawing': 'project.open_drawing',
            'refit_survey': 'project.open_survey',
            'fire': 'today.fire',
            'strike': 'menus.emergencies.button.4',
            'regulator': 'today.inspection',
            'incident': 'today.records',
        }
        if kind in specific:
            return localized_text(specific[kind])
        key = {
            'supply_wait': 'shipping',
            'materials': 'materials',
            'stock': 'stock',
            'crew': 'crew',
            'loan_installment': 'loan',
            'closed': 'finance',
            'safety': 'safety',
            'crane_delay': 'crane',
            'environment': 'impact',
            'cash': 'finance',
            'maintenance': 'maintenance',
            'equipment': 'maintenance',
            'facility_maintenance': 'maintenance',
            'crane_repair': 'maintenance',
            'crane_conflict': 'crane',
            'outsource': 'outsource',
            'mode_result': 'result',
            'quality_audit': 'quality',
            'marine_hold': 'windows',
        }
        default = 'operations' if action.get('tab') == 'operations' else 'project'
        return localized_text('today.action.' + key.get(kind, default))

    def _today_alert_row(self, x, y, width, action):
        height = 64
        tone = p.DANGER if action['critical'] else p.INFO
        widget = self.button(
            x, y, width, height, '', partial(self._open_today_action, action), 'nav', enabled=not self.modal
        )
        self.rect(x, y, 3, height, tone)
        self.label(x + width - 21, y + 24, '›', 16, tone, True)
        title = self._today_action_title(action)
        detail, hint = self._today_evidence(action)
        cut = False
        for offset, value, size, color, bold in (
            (4, title, 17, p.TEXT, True),
            (26, detail, 13, p.MUTED, False),
            (44, hint, 12, p.MUTED, False),
        ):
            if value:
                node = self.fit_label(x + 13, y + offset, width - 43, value, size, color, bold)
                cut = cut or node.node().getText() != value
        if cut and not self.modal:
            self.explain_button(widget, '\n'.join(line for line in (title, detail, hint) if line))

    def _open_today_action(self, action):
        kind = self._today_action_kind(action)
        if kind == 'mode_result':
            self.open_mode_status()
            return
        tab, section = action['tab'], action['section']
        if tab == 'outsourcing':
            self.yard_menu.open_outsource_options(action['job_id'])
        elif kind == 'trial_crew':
            self.yard_menu.open_trial_crew(action['job_id'])
        elif kind == 'project_specialist':
            self.yard_menu.open_project_specialists(action['job_id'])
        elif kind == 'engineer':
            self.yard_menu.open_naval_architects(action['job_id'])
        elif kind == 'crew':
            self.yard_menu.open_yard_staff(action['job_id'])
        elif kind == 'quality_audit':
            self.yard_menu.open_stage_quality(action['job_id'])
        elif kind == 'marine_hold':
            self.yard_menu.open_marine_plan(action['job_id'])
        elif kind == 'loan_installment':
            self.open(
                tab,
                section,
                finance_loan_schedule_open=True,
                finance_deposit_open=False,
                cash_projection_open=False,
                cash_projection_motor=None,
            )
        elif kind == 'supply_wait' and action.get('shipment_id') is not None:
            self.yard_menu.open_today_freight(action['job_id'], action['shipment_id'])
        elif tab == 'production' and kind in ('survey', 'rework'):
            self.yard_menu.open_acceptance_decision(action['job_id'], rework=kind == 'rework')
        elif tab == 'production':
            self.open(
                tab,
                section,
                on_open=partial(self.yard_menu.select_job, action['job_id']),
                project_list_open=False,
                project_decision_id=None,
                show_repair_kit=section == 1,
                show_report=False,
                show_intermediate_inspection=False,
                report_history_offset=0,
            )
        elif kind in ('maintenance', 'equipment', 'facility_maintenance', 'crane_repair'):
            self.yard_menu.open_equipment_maintenance(action.get('maintenance_group', 'crane'))
        elif kind in ('crane_conflict', 'crane_delay'):
            self.yard_menu.open_crane_shift(action.get('job_id'))
        elif kind in ('cash', 'closed') and tab == 'finance':
            self.open_finances()
        elif kind == 'stock':
            self.yard_menu.change_section(
                tab, section, material=action['material'], stock_threshold_draft=None, show_receipts=False
            )
        else:
            self.open(tab, section)

    def toggle_yard_status_markers(self):
        self.yard_status_markers.enabled = not self.yard_status_markers.enabled
        self.refresh()
