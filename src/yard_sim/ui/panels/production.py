"""Production screens and player actions."""

import math
from functools import partial

from panda3d.core import TextNode

from yard_sim.catalogs.contracts import MARKET_TENDERS
from yard_sim.catalogs.engineering import MARINE_BATTERY_PACKS
from yard_sim.catalogs.facilities import SUBMERSIBLES
from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.workshops import (
    CAREER_TIERS,
    ENGINEER_LIMIT,
    ENGINEER_RECRUITMENT_COST,
    PROJECT_SPECIALIST_ROLES,
)
from yard_sim.presentation.labels import countdown_text
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p


class ProductionMenu:
    PROJECT_TEAM_SECTION = 8

    def project_name(self, y, display_name, item_size):
        caption_text = self.h.label(0, y, display_name, item_size, self.foreground_color, True)
        caption_text.setScale(min(item_size, 438 / max(0.1, caption_text.node().getWidth())))

    def recruitment_button(self, available_offer, start_bay):
        g, h = self.g, self.h
        refit = available_offer.get('refit', False)
        data = None
        mega = g.mega_required(available_offer['type'])
        if reason := g.contract_signing_blocker():
            label = localized_text('menus.hire_button.name.1')
            widget = h.button(215, 471, 225, 40, label, None, 'primary', enabled=False)
            h.explain_button(widget, reason)
        elif link := self.naval_requirement_link(available_offer['type'], refit=refit):
            label, action, reason = link
            widget = h.button(215, 471, 225, 40, label, action, 'primary')
            h.explain_button(widget, reason)
        elif not g.hull_fits(available_offer['type'], refit=refit):
            research = g.order_research_requirement(available_offer['type'], refit=refit)
            reason = g.capacity_reason(available_offer['type'], refit=refit)
            if research and available_offer['type'] in SUBMERSIBLES:
                label = localized_text('growth_ui.open_research')
                target = self.open_submarine_research
            elif research and g.dry_dock_ready:
                label = localized_text('growth_ui.open_research')
                target = self.open_research_building
            elif mega:
                label = localized_text('mega.title')
                target = self.open_mega_yard
            else:
                label = localized_text('menus.hire_button.widget.button.1')
                target = partial(self.open_yard_menu, 'facilities', self.CAPACITY_SECTION)
            if research and research not in reason:
                reason = f'{reason}\n{research}'
            widget = h.button(215, 471, 225, 40, label, target, 'primary')
            h.explain_button(widget, reason)
        else:
            name = localized_text('menus.hire_button.name.1')
            designing = g.design_phase_applies(available_offer)
            if designing:
                # A new build needs a place in the design office to sign, not a free berth.
                start_bay = 0 if len(g.design_queue) < g.design_capacity() else None
            active = start_bay is not None
            score = MARKET_TENDERS.get(available_offer.get('tender_program'), {}).get('reputation', 0)
            if score > g.reputation:
                label = localized_text('market.tender.reputation').format(score=score)
                widget = h.button(
                    215, 471, 225, 40, label, partial(self.sign_offer, available_offer['id']), 'normal', False
                )
                h.explain_button(widget, label)
                return
            waiting_on_transfer = (
                not designing and start_bay is None and mega and g._mega_admission_hold(available_offer['type'], refit)
            )
            if waiting_on_transfer:
                name = 'Waiting for transfer'
            elif designing and start_bay is None:
                name = localized_text('contract.design_full_short')
            elif start_bay is None and mega and not refit:
                name = localized_text('mega.slot_busy')
            elif start_bay is None:
                name = (
                    localized_text('menus.hire_button.name.2') if refit else localized_text('menus.hire_button.name.3')
                )
            elif active and available_offer.get('negotiation', {}).get('mode') == 'rush':
                data = g.offer_projection(
                    available_offer['id'],
                    mode='rush',
                    pack=self.offer_package(available_offer['id']),
                    payment=self.offer_payment_terms(available_offer['id']),
                )
                active = g._rush_feasible(data)
                if not active:
                    name = localized_text('menus.hire_button.name.4')
            widget = h.button(
                215, 471, 225, 40, name, partial(self.sign_offer, available_offer['id']), 'primary', active
            )
            if not active:
                if designing and start_bay is None:
                    message = localized_text('contract.design_full').format(count=g.design_capacity())
                    link = None
                elif start_bay is None and mega:
                    if waiting_on_transfer:
                        message = localized_text('mega.admission_wait')
                    else:
                        message = 'Berth 4 is unavailable.' if refit else localized_text('mega.dry_busy')
                    link = self.open_mega_yard
                elif start_bay is None:
                    message = localized_text('game.accept_offer.3') if refit else localized_text('game.accept_offer.4')
                    link = partial(self.open_yard_menu, 'facilities', 1) if refit else h.open_crane
                else:
                    message = (
                        data['blockers'][0]
                        if data and data['blockers']
                        else localized_text('menus.hire_button.message.3')
                    )
                    link = partial(h.open, 'contracts', negotiating_offer=available_offer['id'])
                h.explain_button(widget, message, link)

    def open_project_blocker(self, job_id, status):
        kind = status['kind']
        if kind == 'engineer':
            self.open_naval_architects(job_id)
        elif kind == 'crew':
            self.open_yard_staff(job_id)
        elif kind == 'attendance':
            self.h.open('crew', 4)
        elif kind in ('materials', 'shipment'):
            if kind == 'shipment' and (job := self.g._job(job_id)):
                freight = self.g.stage_freight_bottleneck(job)
                if freight:
                    self.open_today_freight(job_id, freight['shipment_id'])
                    return
            # A prepaid release can cover the kit before a shipment exists to inspect.
            self.h.open('production', 1, on_open=partial(self.select_job, job_id), show_repair_kit=True)
        elif kind == 'quality':
            if (job := self.g._job(job_id)) and self.g._intermediate_stops(job):
                self.h.open(
                    'production', 5, on_open=partial(self.select_job, job_id), show_intermediate_inspection=True
                )
            else:
                self.open_project_card(job_id, 5)
        elif kind == 'quality_audit':
            self.open_stage_quality(job_id)
        elif kind == 'refit_survey':
            self.open_project_card(job_id, 6)
        elif kind == 'trial_crew':
            self.open_trial_crew(job_id)
        elif kind == 'project_specialist':
            self.open_project_specialists(job_id, status.get('role'))
        elif kind in ('survey', 'drawing'):
            self.h.open('production', 2, on_open=partial(self.select_job, job_id), show_report=True)
        elif kind == 'deferred':
            self.open_project_card(job_id, 4)
        elif kind == 'dock':
            if status.get('drydock'):
                self.open_mega_yard()
            else:
                self.h.open('facilities', 1)
        elif kind == 'capacity':
            self.h.open('facilities', self.CAPACITY_SECTION)
        elif kind == 'crane':
            self.open_crane_shift(job_id)
        elif kind == 'crane_repair':
            self.open_equipment_maintenance('crane_repair')
        elif kind == 'outsource':
            self.open_outsource_options(job_id)
        elif kind == 'workshop':
            self.open_workshop(status['workshop'])
        elif kind == 'stop':
            self.h.open_crises()
        else:
            self.open_project_card(job_id)

    def project_blocker_panel(self, x, y, w, job, color=None, *, two_lines=False):
        """The project's status as a link to its next step; with `two_lines`, a long status wraps instead of being cut."""
        h = self.h
        status = h.project_blockers[job['id']]
        text = status['text']
        color = color or (self.warning_color if status['waiting'] else self.positive_color)
        wrap = two_lines and not h.caption_fits(text, w - 35, 12, True)
        height = 30 if wrap else 26
        if status['kind'] == 'active':
            h.rect(x, y, w, height, self.background_color)
        else:
            go = partial(self.open_project_blocker, job['id'], status)
            widget = h.button(x, y, w, height, '', go, 'nav', not h.modal)
            h.label(x + w - 20, y + height / 2 - 11, '›', 16, color, True)
        right = 20 if status['kind'] == 'active' else 35
        if wrap:
            h.fit_paragraph(x + 10, y + 1, text, 12.5, color, wrap=w - right, max_lines=2, minimum=10.5, bold=True)
            return
        title = h.fit_label(x + 10, y + 4, w - right, text, 14, color, True)
        if status['kind'] != 'active' and title.node().getText() != text and not h.modal:
            h.explain_button(widget, text)

    def project_stage_label(self, job):
        g = self.g
        if job['status'] == 'ready':
            if g.mega_float_out_pending(job):
                return localized_text('project.stage_launch')
            if g.spec_can_deliver(job):
                return localized_text('project.stage_delivery')
            return localized_text('project.stage_acceptance')
        if g._crane_action(job) == 'launch':
            return localized_text('project.stage_launch')
        if job.get('refit') and g.refit_survey_blocker(job):
            return localized_text('project.stage_survey')
        return g.project_stages(job)[job['stage']]['name']

    def initial_project_crew(self, job):
        if job.get('refit_survey', {}).get('state') in ('waiting', 'inspecting'):
            return min(1, self.g.free_workers())
        waiting = sum(job['status'] == 'active' and not job['workers'] for job in self.g.jobs)
        share = math.ceil(self.g.free_workers() / max(1, waiting))
        limit = self.g.hull_crew_limit(job['type'])
        return min(share, limit) if limit else share

    def project_quick_staff(self, job_id, role):
        g, h = self.g, self.h
        job = g._job(job_id)
        deadline = g.project_staffing_deadline_reason(job, role)
        if role == 'engineer':
            label = localized_text('decision.ship_engineer')
            free, at_limit = g.free_engineers(), g.engineers >= ENGINEER_LIMIT
            cost, wage = ENGINEER_RECRUITMENT_COST, g.engineer_wage()
            can_assign = g._check_open()
            assign = self.act(g.assign_engineer, job_id)
            roster = partial(self.open_naval_architects, job_id)
        else:
            staff = g.project_specialist_roster(role)
            label, free, at_limit = staff['label'], staff['idle'], staff['at_limit']
            cost, wage = staff['hire_cost'], staff['wage']
            can_assign = not g.project_specialist_assignment_blocker(job, role)
            assign = self.act(g.assign_project_specialist, job_id, role)
            roster = partial(self.open_project_specialists, job_id, role)
        if free > 0:
            caption = localized_text('project.assign_role').format(role=label.lower())
            return caption, assign, can_assign and not deadline, deadline, None
        caption = f'Hire & assign · {self.format_euros(cost)}'
        hire = self.act(g.hire_for_project, job_id, 'engineering', role)
        if deadline:
            return caption, hire, False, deadline, None
        if at_limit:
            return (
                localized_text('project.open_roster'),
                roster,
                True,
                localized_text('crew_and_workshops.hire_engineer.2'),
                None,
            )
        reason = g.project_hire_reason(job_id, 'engineering', role)
        if reason:
            link = h._money_for_button(cost)[1] if g.cash < cost else None
            return caption, hire, False, reason, link
        hint = f'{label} assigned on hire · Daily pay {self.format_euros(wage, 2)}'
        return caption, hire, True, hint, None

    def project_quick_action(self, job, status):
        g, h = self.g, self.h
        jid, kind = job['id'], status['kind']
        if kind in ('engineer', 'project_specialist'):
            return self.project_quick_staff(jid, status.get('role', 'engineer'))
        if kind == 'crew' and (count := self.initial_project_crew(job)):
            caption = 'Assign 1 worker' if count == 1 else localized_text('project.assign_crew').format(count=count)
            return caption, self.act(g.assign_workers, jid, count), g._check_open(), '', None
        if kind == 'materials':
            missing, _ = g.stage_supply(job)
            terms = g.stage_order_terms(missing, stage=job['stage'])
            if terms['blocker'] in ('deadline', 'funds'):
                compare = partial(self.change_section, 'inventory', 2, supplier_project_id=jid)
                return 'Compare suppliers', compare, True, terms['reason'], None
            caption = localized_text('project.order').format(cost=self.format_euros(terms['total'], 2))
            hint, link = h.material_order_help(terms)
            return caption, self.act(g.buy_stage_materials, jid, terms['order']), terms['eligible'], hint, link
        if kind == 'quality' and g.awaiting_hull_release(job):
            hull = g.hull_status(job)
            if hull['state'] in ('ready', 'failed'):
                caption, action, enabled = self.hull_next_action(job, hull, compact=True)
                return caption, action, enabled, '', None
        if kind == 'delivery':
            blocker = g.handover_blocker(job)
            return 'Hand over vessel', partial(self.hand_over_vessel, jid), not blocker, blocker, None
        if kind == 'active':
            return localized_text('project.advance'), h.app.advance_until_decision, g._check_open(), '', None
        labels = {
            'attendance': localized_text('menus.next_project_action.absences.1'),
            'capacity': localized_text('menus.facilities.section.tab_labels.6'),
            'crane': localized_text('menus.next_project_action.crane.1'),
            'crane_repair': localized_text('repair.order_button'),
            'crew': localized_text('menus.next_project_action.project_action.10'),
            'deferred': localized_text('project.open_plan'),
            'dock': (
                localized_text('growth_ui.land_dry_dock')
                if status.get('drydock')
                else localized_text('menus.facilities.section.tab_labels.2')
            ),
            'drawing': localized_text('project.open_drawing'),
            'outsource': localized_text('outsource.title'),
            'quality': localized_text('project.open_quality'),
            'quality_audit': localized_text('project.open_quality'),
            'refit_survey': localized_text('project.open_survey'),
            'shipment': localized_text('project.open_shipment'),
            'stop': localized_text('menus.next_project_action.project_action.4'),
            'survey': localized_text('project.open_tests'),
            'trial_crew': localized_text('trial_ui.open'),
            'workshop': localized_text('menus.next_project_action.support.1'),
        }
        return labels[kind], partial(self.open_project_blocker, jid, status), True, '', None

    def project_card_status(self, y, job, *, detail=False):
        h = self.h
        status = h.project_blockers[job['id']]
        text = status['text']
        if status['kind'] == 'engineer':
            text = 'Naval architect needed'
        elif status['kind'] == 'project_specialist':
            role = status['role']
            count = self.g.project_staffing(job)['missing'][role]
            text = localized_text('project.staff_missing').format(
                role=PROJECT_SPECIALIST_ROLES[role]['label'], count=count
            )
        color = self.warning_color if status['waiting'] else self.positive_color
        label_y, height = (y + 13, 30) if detail else (y + 5, 27)
        action_x = 268
        h.rect(0, y, action_x - 6, height, self.background_color)
        h.rect(0, y, 3, height, color)
        if detail:
            h.label(9, y + 2, localized_text('menus.project_action.text_line.1'), 10, self.muted_color, True)
        label = h.fit_label(9, label_y, action_x - 24, text, 13 if detail else 14, color, True, minimum=11)
        caption, action, enabled, hint, link = self.project_quick_action(job, status)
        style = 'primary' if detail or status['waiting'] else 'nav'
        button = h.button(action_x, y, 440 - action_x, height, caption, action, style, enabled and not h.modal)
        if hint or (enabled and (status['text'] != text or label.node().getText() != text)):
            h.explain_button(button, '\n'.join(filter(None, (hint, status['text']))), link)

    def open_delivery_board(self):
        self.h.open('production', 0, project_list_open=True)

    def set_delivery_board_filter(self, choice):
        self.delivery_board_filter = choice
        self.page_positions['project_priority'] = 0
        self.h.refresh()

    def _delivery_board_rows(self, jobs, dates):
        day = self.g.day
        rows = []
        for job in jobs:
            estimate = dates.get(job['id'])
            blocked = self.h.project_blockers[job['id']]['waiting']
            risk = None
            if job['due'] < day:
                risk = 'overdue'
            elif estimate is not None and estimate > job['due']:
                risk = 'late'
            elif estimate is None and blocked and job['due'] <= day + 3:
                risk = 'due_soon'
            rows.append(dict(job=job, estimate=estimate, waiting=blocked, risk=risk))
        rows.sort(key=lambda row: (row['risk'] is None, row['job']['due'], row['job']['id']))
        return rows

    def _delivery_board_card(self, y, row):
        h = self.h
        job, estimate, risk = row['job'], row['estimate'], row['risk']
        title = localized_text('project.list_job').format(name=job['name'], number=job['id'])
        forecast = (
            localized_text('board.estimate').format(day=estimate)
            if estimate is not None
            else localized_text('board.unknown')
        )
        dates = localized_text('board.dates').format(due=job['due'], estimate=forecast)
        color = self.muted_color
        if risk:
            dates += ' · ' + localized_text(f'board.risk.{risk}')
            color = self.warning_color if risk == 'due_soon' else self.coral
        place = self.worksite_label(job)
        h.rect(0, y, 440, 80, self.background_color)
        card = h.button(0, y, 440, 28, '', partial(self.open_project_card, job['id']), 'nav', not h.modal)
        h.fit_label(9, y + 6, 293, title, 15, self.foreground_color, True)
        h.fit_label(308, y + 6, 103, place, 13, self.muted_color)
        h.label(423, y + 4, '›', 16, self.accent_color, True)
        h.fit_label(9, y + 32, 421, dates, 13, color, True)
        if not h.modal:
            h.explain_button(card, '\n'.join((title, self.project_stage_label(job), place, dates)))
        self.project_card_status(y + 53, job)

    def project_list_panel(self, jobs):
        g, h = self.g, self.h
        h.fit_label(0, 6, 282, localized_text('board.title'), 21, self.foreground_color, True)
        h.button(305, 0, 135, 32, localized_text('board.calendar'), self.open_project_calendar)
        if not jobs:
            h.label(0, 63, localized_text('board.no_projects'), 16, self.muted_color, wrap=435)
            h.button(0, 109, 200, 38, localized_text('menus.production.button.1'), self.browse_offers, 'primary')
            return
        horizon, dates = self._planning_preview(
            self._planning_preview_cache(), ('delivery_board',), g.delivery_board_forecast
        )
        all_rows = self._delivery_board_rows(jobs, dates)
        choices = {
            'all': all_rows,
            'waiting': [row for row in all_rows if row['waiting']],
            'risk': [row for row in all_rows if row['risk']],
        }
        for column, (key, rows) in enumerate(choices.items()):
            label = localized_text(f'board.filter.{key}').format(count=len(rows))
            button = h.button(
                column * 148,
                42,
                144,
                33,
                label,
                partial(self.set_delivery_board_filter, key),
                'selected' if self.delivery_board_filter == key else 'nav',
            )
            if key == 'risk' and not h.modal:
                h.explain_button(button, localized_text('board.risk_help'))
        visible = choices[self.delivery_board_filter]
        if not visible:
            h.label(0, 105, localized_text('board.no_matches'), 16, self.muted_color, wrap=435)
        else:
            h.fit_label(9, 82, 246, localized_text('board.contract'), 12, self.muted_color, True)
            h.fit_label(268, 82, 171, localized_text('menus.project_action.text_line.1'), 12, self.muted_color, True)
            first = self.draw_pagination('project_priority', len(visible), 4, y=473) if len(visible) > 4 else 0
            for index, row in enumerate(visible[first : first + 4]):
                self._delivery_board_card(105 + index * 85, row)
        note = localized_text('board.assumptions').format(days=horizon)
        h.fit_label(0, 454, 440, note, 12, self.muted_color)

    def production_empty_state(self):
        """Point an empty yard at the contract it can start now, or say why none can start."""
        g, h = self.g, self.h
        offer = None
        if not g._check_open():
            title = self.GUIDE_STEPS['regulator' if g.inspection['closed'] else 'closed'][0]
            text = g.operation_stop_reason()
        elif g.design_queue:
            title, text = self.GUIDE_STEPS['design']
        else:
            step = g.starter_offer_step()
            if step['kind'] == 'offer':
                offer = next(row for row in g.offers if row['id'] == step['identity'])
                stock = localized_text(
                    'production.empty_order' if g.starter_material_shortage(offer) else 'production.empty_stock'
                )
                title = localized_text('menus.production.text_line.1')
                text = f'{localized_text("production.empty_offer").format(name=offer["name"])} {stock}'
            else:
                title, text = self.GUIDE_STEPS[step['kind']]
        self.display_caption(0, 8, title, 25, bold_font=True)
        h.label(0, 55, text, 15, self.muted_color, wrap=435)
        # Browsing keeps an offer the player already picked; with none it opens the suggested one.
        h.button(0, 153, 260, 42, localized_text('menus.production.button.1'), self.browse_offers, 'primary')
        self.design_queue_lines(212)

    def production_panel(self):
        g, h = self.g, self.h
        jobs = sorted(g.jobs, key=lambda j: (j['bay'], j['id']))
        if self.project_list_open:
            self.project_list_panel(jobs)
            return
        project = self.choose_from_list(
            jobs, 'current_project', localized_text('menus.production.selected_project.choose.1'), caption_width=94
        )
        if not project:
            self.production_empty_state()
            return
        j = project
        h.button(102, 0, 114, 32, localized_text('board.title'), self.open_delivery_board)
        team_open = self.section_positions.get('production') == self.PROJECT_TEAM_SECTION
        h.fit_label(0, 42, 223, j['name'], 22, self.foreground_color, True)
        h.button(
            231,
            39,
            74,
            26,
            'Overview' if team_open else 'Team',
            partial(self.open_project_card, j['id'], 0 if team_open else self.PROJECT_TEAM_SECTION),
            'nav',
        )
        h.button(
            311, 39, 129, 26, localized_text('decision.button'), partial(self.open_project_decision, j['id']), 'nav'
        )
        days = j['due'] - g.day
        remaining = countdown_text(days)
        planned = localized_text('project.due').format(day=j['due'])
        h.fit_label(
            0,
            65,
            300,
            localized_text('project.places').format(place=self.project_stage_label(j), due=planned),
            13,
            self.muted_color,
            True,
        )
        note = h.fit_label(
            439,
            64,
            130,
            remaining,
            14,
            self.coral if days < 0 else self.warning_color if days <= 2 else self.muted_color,
            True,
        )
        note.node().setAlign(TextNode.ARight)
        if team_open:
            self.project_team_panel(j)
            return
        self.project_card_status(81, j, detail=True)
        tabs = [
            localized_text('menus.production.tabs.1'),
            localized_text('menus.production.tabs.2'),
            localized_text('menus.production.tabs.3'),
            localized_text('menus.production.tabs.4'),
            localized_text('menus.production.tabs.5'),
            localized_text('menus.production.tabs.6'),
        ]
        change_order = g.change_order_view(j)
        refit_survey = g.refit_survey_view(j)
        if change_order:
            tabs.append(localized_text('menus.production.append.1'))
        if refit_survey:
            tabs.append(localized_text('refit.tab'))
        sec = self.menu_tabs('production', tabs, 113)
        if sec == 0 and self.project_decision_id == j['id']:
            if self.combined_plan_pick and self.combined_plan_pick[0] == j['id']:
                self.combined_plan_panel(j, self.combined_plan_pick[1])
            elif self.delivery_discussion and self.delivery_discussion[0] == j['id']:
                self.delivery_discussion_panel(j, confirming=self.delivery_discussion[1])
            else:
                self.project_decision_panel(j)
        elif sec == 1:
            self.materials_plan_panel(j)
        elif sec == 2:
            self.project_engineering_panel(j)
        elif sec == 3:
            self.contract_details(j)
        elif sec == 4:
            self.project_deadlines()
        elif sec == 5:
            self.project_quality_panel(j)
        elif sec == 6 and refit_survey:
            self.refit_survey_panel(j, refit_survey)
        elif sec == 6 and change_order:
            self.change_order_panel(j, change_order)
        else:
            self.project_overview_panel(j)

    def project_team_panel(self, job):
        g, h = self.g, self.h
        jid = job['id']
        self.heading_row(93, 'PROJECT TEAM')
        h.fit_label(0, 118, 440, 'Select a role to manage its staff and assignments.', 14, self.muted_color)
        y = 148

        def row(art, name, detail, manage, caption, action, enabled=True, hint='', link=None):
            nonlocal y
            self.draw_card(0, y, 270, 46, *art, name, manage, detail_note=detail, artwork_width=48)
            btn = h.button(277, y + 6, 163, 34, caption, action, 'nav', enabled)
            if hint:
                h.explain_button(btn, hint, link)
            y += 52

        assigned = g.project_engineering_staffed(job)
        if assigned:
            locked = g.engineer_assignment_locked(job)
            quick = (
                'Unassign architect',
                self.act(g.assign_engineer, jid, False),
                g._check_open() and not locked,
                localized_text('menus.engineers.text_line.1') if locked else '',
            )
        else:
            quick = self.project_quick_staff(jid, 'engineer')
        row(
            ('technical_role', 'naval_engineer'),
            'Naval architect',
            f'{int(assigned)} assigned · {g.free_engineers()} free',
            partial(self.open_naval_architects, jid),
            *quick,
        )

        if job['status'] == 'active':
            free = g.free_workers()
            if free:
                action = ('Assign 1 worker', self.act(g.assign_workers, jid, 1), g._check_open())
            else:
                role = g.preferred_role(job)
                reason = g.project_hire_reason(jid, 'trade', role)
                cost = self.format_euros(CAREER_TIERS['specialist']['cost'])
                action = (
                    f'Hire & assign · {cost}',
                    self.act(g.hire_for_project, jid, 'trade', role),
                    not reason,
                    reason or f'Hire one {self.crew_trade_panel(role).lower()} specialist for this project.',
                )
            row(
                ('technical_role', 'hull'),
                'Production crew',
                f'{job["workers"]} assigned · {free} free',
                partial(self.open_yard_staff, jid),
                *action,
            )

        staffing = g.project_staffing(job)
        for role, needed in staffing['remaining'].items():
            count = staffing['assigned'].get(role, 0)
            if not (needed or count):
                continue
            if count >= needed:
                quick = (
                    'Unassign one',
                    self.act(g.assign_project_specialist, jid, role, -1),
                    not g.project_specialist_assignment_blocker(job, role, -1),
                )
            else:
                quick = self.project_quick_staff(jid, role)
                if g.free_project_specialists(role) > 0:
                    # The row already names the role; "Assign mechanical engineer" shrank below 10 px.
                    quick = (localized_text('project.assign_one'), *quick[1:])
            stage = staffing['required'].get(role, 0)
            period = 'this stage' if stage else 'later'
            detail = f'{count}/{stage or needed} {period} · {g.free_project_specialists(role)} free'
            row(
                self.PROJECT_SPECIALIST_ART[role],
                PROJECT_SPECIALIST_ROLES[role]['label'],
                detail,
                partial(self.open_project_specialists, jid, role),
                *quick,
            )

        if g.trial_required(job) or g.trial_diver_eligible(job):
            status = g.trial_crew_status(job)
            day = status['booked_day']
            detail = (
                f'Booked for day {day}'
                if day
                else f'{len(status["missing"])} required roles to hire'
                if status['missing']
                else 'Hire complete · Book at inspection'
                if status['required']
                else 'Optional refit diver'
            )
            open_crew = partial(self.open_trial_crew, jid)
            row(('sea_crew', 'captain'), 'Sea trial crew', detail, open_crew, 'Manage trial crew', open_crew)

    def project_overview_panel(self, j):
        g, h = self.g, self.h
        outcome_fraction = g.progress_fraction(j)
        awaiting_launch = g._crane_action(j) == 'launch'
        refit = j.get('refit', False)
        if j.get('vessel_origin_id'):
            h.button(
                260,
                152,
                118,
                23,
                localized_text('menus.project_summary.button.1'),
                partial(self.open_vessel_history, j['vessel_origin_id']),
            )
        elif g.can_offer_paint_outsource(j) or j.get('paint_order'):
            h.button(
                245, 150, 151, 26, localized_text('outsource.title'), partial(self.open_outsource_options, j['id'])
            )
        self.heading_row(
            159,
            localized_text('menus.project_summary.heading.1')
            if refit
            else localized_text('menus.project_summary.heading.2'),
        )
        h.label(440, 157, f'{int(outcome_fraction * 100)}%', 16, self.foreground_color, True).node().setAlign(
            TextNode.ARight
        )
        if reuse := g.series_reuse(j):
            h.fit_label(
                223,
                172,
                168,
                localized_text('series.savings').format(percent=g.series_percent(reuse)),
                11,
                self.positive_color,
                True,
            )
        build_phases = g.project_stages(j)
        start = 2 if refit else 0
        if refit:
            titles = [phase['name'] for phase in build_phases[2:]]
        elif g.land_launch_stage(j) == 3:
            titles = tuple(
                localized_text(key)
                for key in (
                    'menus.project_summary.tab_titles.1',
                    'canoe.project.paddle',
                    'canoe.project.coat',
                    'canoe.project.tests',
                )
            )
        else:
            titles = (
                localized_text('menus.project_summary.tab_titles.1'),
                localized_text('menus.project_summary.tab_titles.2'),
                localized_text('menus.project_summary.tab_titles.3'),
                localized_text('menus.project_summary.tab_titles.4'),
            )
        width = 216 if refit else 104
        for i, title in enumerate(titles, start):
            x = (i - start) * (width + 8)
            is_completed = i < j['stage']
            current = i == j['stage']
            h.rect(x, 187, width, 49, p.SELECTED if current else self.background_color)
            h.centered(
                x,
                193,
                width,
                title,
                13,
                self.accent_color if current else self.positive_color if is_completed else self.muted_color,
                current,
            )
            current_state = (
                localized_text('menus.project_summary.status.1')
                if is_completed
                else localized_text('menus.project_summary.status.2')
                if current
                else localized_text('menus.project_summary.status.3')
            )
            if current and awaiting_launch:
                current_state = localized_text('menus.project_summary.status.4')
            h.centered(x, 212, width, current_state, 11, self.muted_color)
            progress = 1 if is_completed else j['progress'] / build_phases[i]['effort'] if current else 0
            h.bar(x, 232, width, 4, progress, self.accent_color)
        if j['status'] == 'ready':
            self.deliverable_project_panel(j)
            return

        staff_present = sum(g.present_crew(j).values())
        available_count = g.free_workers()
        operation = g.process_steps(j)[j['stage']]
        if g.refit_survey_blocker(j):
            operation = localized_text('project.stage_survey')
        elif awaiting_launch:
            operation = (
                localized_text('menus.project_summary.operation.1')
                if g.hull_clearance(j)
                else localized_text('menus.project_summary.operation.2')
            )
        status = h.project_blockers[j['id']]['kind']
        if status in ('engineer', 'crew', 'project_specialist'):
            h.fit_label(0, 247, 440, operation, 17, self.foreground_color, True)
            self.project_start_team(j, staff_present, available_count, status)
            return
        if not g.refit_survey_blocker(j) and any(g.project_staffing(j)['remaining'].values()):
            h.fit_label(0, 248, 260, operation, 17, self.foreground_color, True)
            h.button(
                270,
                242,
                170,
                30,
                localized_text('staff.active_link'),
                partial(self.open_project_specialists, j['id']),
                'nav',
            )
        else:
            h.fit_label(0, 248, 440, operation, 17, self.foreground_color, True)
        assigned_architect = g.project_engineering_staffed(j)
        crew = localized_text('project.crew_summary').format(
            assigned=j['workers'], present=staff_present, free=available_count
        )
        h.fit_label(0, 280, 275, crew, 14, self.muted_color)
        engineer, tone = localized_text('project.engineer_yes'), self.positive_color
        if not assigned_architect:
            wait, starts = self.automatic_staffing(j)
            # Automatic crews bring the architect when the work can start: nothing to fix by hand.
            engineer = localized_text('project.architect_next_shift' if starts else 'project.engineer_no')
            tone = self.muted_color if wait or starts else self.warning_color
        label = h.fit_label(439, 280, 155, engineer, 13, tone, True)
        label.node().setAlign(TextNode.ARight)
        h.button(
            0,
            304,
            96,
            32,
            localized_text('menus.project_summary.button.2'),
            self.act(g.assign_workers, j['id'], -1),
            enabled=g._check_open() and j['workers'] > 0,
        )
        h.button(
            103,
            304,
            100,
            32,
            localized_text('menus.project_summary.button.3'),
            self.act(g.assign_workers, j['id'], 1),
            enabled=g._check_open() and available_count > 0,
        )
        h.button(
            210,
            304,
            104,
            32,
            localized_text('menus.project_summary.button.4'),
            self.act(g.assign_workers, j['id'], available_count),
            enabled=g._check_open() and available_count > 0,
        )
        h.button(
            321, 304, 119, 32, localized_text('menus.project_summary.button.5'), partial(self.open_yard_staff, j['id'])
        )
        self.next_project_action(j, available_count)

    def project_start_team(self, job, present, free_workers, blocker):
        g, h = self.g, self.h
        jid = job['id']
        self.heading_row(278, 'PROJECT TEAM')

        def row(y, art, name, detail, action_text, callback, tone):
            h.rect(0, y, 440, 46, self.background_color)
            h.art(3, y + 3, 56, 40, *art)
            h.fit_label(68, y + 5, 200, name, 15, self.foreground_color, True)
            h.fit_label(68, y + 25, 201, detail, 13, tone)
            h.button(276, y + 7, 157, 32, action_text, callback)

        assigned = g.project_engineering_staffed(job)
        architect = 'Assigned to this project' if assigned else f'{g.free_engineers()} available for assignment'
        role_name = localized_text('engineer.ship')
        row(
            302,
            ('technical_role', 'naval_engineer'),
            role_name,
            architect,
            f'{role_name} ›',
            partial(self.open_naval_architects, jid),
            self.positive_color if assigned else self.muted_color,
        )
        count = self.initial_project_crew(job)
        # Under automatic crews a one-click assignment would pin the crew to this project.
        if blocker != 'crew' and not job['workers'] and count and g._check_open() and not g.crew_automation_active():
            label = 'Assign 1 worker' if count == 1 else localized_text('project.assign_crew').format(count=count)
            crew_link = (label, self.act(g.assign_workers, jid, count))
        else:
            crew_link = ('Manage crew', partial(self.open_yard_staff, jid))
        crew = f'{job["workers"]} assigned · {present} on shift · {free_workers} free'
        row(353, ('technical_role', 'hull'), 'Production crew', crew, *crew_link, self.muted_color)
        staff = g.project_staffing(job)
        if not g.refit_survey_blocker(job) and any(staff['remaining'].values()):
            role = next(iter(staff['missing']), None) or next(k for k, v in staff['remaining'].items() if v)
            required = sum(staff['missing'].values())
            detail = (
                f'{required} still needed this stage'
                if required
                else 'Covered for this stage'
                if any(staff['required'].values())
                else 'Needed in a later stage'
            )
            row(
                404,
                self.PROJECT_SPECIALIST_ART[role],
                'Specialists',
                detail,
                'Manage specialists',
                partial(self.open_project_specialists, jid, role),
                self.warning_color if required else self.positive_color,
            )
        self.schedule_rule(462)
        for x, w, label, number, active in (
            (0, 130, 'Remove 1 worker', -1, job['workers'] > 0),
            (137, 118, 'Add 1 worker', 1, free_workers > 0),
            (262, 178, 'Add available workers', free_workers, free_workers > 0),
        ):
            h.button(
                x,
                472,
                w,
                38,
                label,
                self.act(g.assign_workers, jid, number),
                enabled=g._check_open() and active and not h.modal,
            )

    def automatic_staffing(self, job):
        """What automatic crews wait for before staffing this project, and whether they staff it next shift."""
        wait = self.g._automatic_crew_wait(job)
        return wait, wait is None and self.g.automatic_staffing_next_shift(job)

    def project_action(
        self,
        heading_text,
        detail_note,
        control_button,
        action_callback,
        secondary_action,
        control_enabled=True,
        speed_up_choice=False,
    ):
        h = self.h
        h.rect(0, 353, 440, 154, self.background_color)
        h.rect(0, 353, 3, 154, self.accent_color)
        self.display_caption(15, 364, localized_text('production.action_details'), 12, self.foreground_color, True)
        h.fit_label(15, 386, 410, heading_text, 18, self.foreground_color, True)
        h.label(15, 412, detail_note, 14, self.muted_color, wrap=410)
        active = control_enabled and self.g._check_open()
        if speed_up_choice:
            h.button(15, 454, 114, 40, control_button, action_callback, 'primary', active)
            h.button(
                136,
                454,
                164,
                40,
                localized_text('menus.project_action.button.1'),
                h.app.advance_until_decision,
                enabled=active,
            )
            h.button(307, 454, 118, 40, *secondary_action)
        else:
            h.button(15, 454, 248, 40, control_button, action_callback, 'primary', active)
            h.button(272, 454, 153, 40, *secondary_action)

    def automatic_start_action(self, view_link):
        self.project_action(
            localized_text('guide.auto_crew_title'),
            localized_text('guide.auto_crew_detail'),
            localized_text('menus.next_project_action.project_action.25'),
            self.h.next_day,
            view_link,
            speed_up_choice=True,
        )

    def engineer_action(self, j):
        g = self.g
        yard_menu = (localized_text('menus.engineer_action.management.1'), partial(self.open_naval_architects, j['id']))
        deadline = g.project_staffing_deadline_reason(j)
        if g.free_engineers():
            detail_key = (
                'menus.engineer_action.project_action.2' if j.get('refit') else 'menus.engineer_action.project_action.3'
            )
            self.project_action(
                localized_text('menus.engineer_action.project_action.1'),
                deadline or localized_text(detail_key),
                localized_text('menus.engineer_action.project_action.4'),
                self.act(g.assign_engineer, j['id']),
                yard_menu,
                not deadline,
            )
        else:
            self.project_action(
                localized_text('menus.engineer_action.project_action.5'),
                deadline or localized_text('menus.engineer_action.project_action.6'),
                localized_text('menus.engineer_action.project_action.7'),
                yard_menu[1],
                (localized_text('menus.engineer_action.project_action.8'), partial(self.h.focus_job, j['id'])),
            )

    def next_project_action(self, j, available_count):
        g, h = self.g, self.h
        status = h.project_blockers[j['id']]
        if self._postponed_project_action(j, status) or self._refit_move_action(j):
            return
        view_link = (localized_text('menus.next_project_action.view.1'), partial(h.focus_job, j['id']))
        crane = (localized_text('menus.next_project_action.crane.1'), partial(self.open_harbor_operations, 0))
        material_list = (localized_text('menus.next_project_action.materials.1'), self.open_project_materials)
        if (
            self._yard_stopped_action(view_link)
            or self._refit_survey_action(j, status, view_link)
            or self._safety_incident_action()
            or self._paint_outsource_action(j, view_link)
        ):
            return
        # Automatic crews staff a project once its work can start and hold back crew that a
        # full workshop cannot use, so ask for an architect or crew only when they will not.
        automatic_wait, automatic_start = self.automatic_staffing(j)
        if (
            self._project_engineering_action(j, automatic_wait, automatic_start, view_link, crane)
            or self._drawing_or_hull_action(j, view_link)
            or self._project_specialist_action(j, automatic_wait, view_link)
        ):
            return
        work_queue = g.crane_queue()
        operation = next((entry_value for entry_value in work_queue if entry_value['job_id'] == j['id']), None)
        vessel_launch = bool(operation and operation['action'] == 'launch')
        if (
            self._launch_berth_action(vessel_launch, crane)
            or self._first_crew_action(j, available_count, vessel_launch, automatic_wait, automatic_start, view_link)
            or self._stage_materials_action(j, vessel_launch, view_link, material_list)
        ):
            return
        if operation:
            self.crane_action(j, operation, crane)
            return
        if self._absence_action(j) or self._drydock_engine_action(j, view_link):
            return
        workshop = g.shop_for(j)
        if self._workshop_queue_action(j, workshop):
            return
        self._continue_work_action(j, workshop, view_link)

    def _postponed_project_action(self, j, status):
        """Offer to restore a project taken off the next shift's schedule."""
        g = self.g
        if status['kind'] != 'deferred':
            return False
        next_shift = g.day + 1
        self.project_action(
            'Shift postponed',
            f'This project is off the Day {next_shift} schedule. The delivery date stays the same.',
            'Restore next shift',
            self.act(g.postpone_job, j['id']),
            ('Calendar', partial(self.open_project_card, j['id'], 4)),
            not g.project_work_deadline_reason(next_shift),
        )
        return True

    def _refit_move_action(self, j):
        """Explain a refit vessel that is waiting to be moved."""
        g, h = self.g, self.h
        if not (move := g.refit_movement_blocker(j)):
            return False
        self.project_action(
            localized_text('refit.move_title'),
            move,
            localized_text('menus.next_project_action.project_action.25'),
            h.next_day,
            (localized_text('refit.tab'), partial(self.change_section, 'production', 6)),
            g._check_open(),
        )
        return True

    def _yard_stopped_action(self, view_link):
        """Explain a closed yard or a stoppage that halts all work."""
        g, h = self.g, self.h
        if not g._check_open():
            self.project_action(
                localized_text('menus.next_project_action.project_action.1'),
                g.operation_stop_reason(),
                localized_text('menus.next_project_action.project_action.2'),
                h.next_day,
                view_link,
            )
            return True
        if g.operation_stop_reason():
            resolve_callback = h.open_crises if g.fire_days_remaining() else self.show_wages
            self.project_action(
                localized_text('menus.next_project_action.project_action.3'),
                g.operation_stop_reason(),
                localized_text('menus.next_project_action.project_action.4'),
                resolve_callback,
                view_link,
            )
            return True
        return False

    def _refit_survey_action(self, j, status, view_link):
        """Guide a refit through its survey: staffing it, waiting for results or agreeing the repairs."""
        g = self.g
        if not g.refit_survey_blocker(j):
            return False
        survey = g.refit_survey_view(j)
        open_survey = (localized_text('project.open_survey'), partial(self.open_project_card, j['id'], 6))
        if status['kind'] == 'attendance':
            self.project_action(
                status['text'],
                survey['deadline_reason']
                or 'One worker of any trade can help the naval architect complete the survey.',
                localized_text('menus.next_project_action.absences.1'),
                partial(self.open_project_blocker, j['id'], status),
                open_survey,
            )
        elif survey['state'] == 'inspecting' and not survey['deadline_reason']:
            self.project_action(
                status['text'],
                'The survey is paid for. Results arrive after the next staffed shift.',
                localized_text('menus.next_project_action.project_action.25'),
                self.h.next_day,
                open_survey,
            )
        else:
            detail = (
                'Review the defect and agree the repairs before assigning repair specialists.'
                if survey['state'] == 'decision'
                else localized_text('refit.description')
            )
            self.project_action(status['text'], survey['deadline_reason'] or detail, *open_survey, view_link)
        return True

    def _safety_incident_action(self):
        """Point to the safety record after an incident today."""
        g = self.g
        if not (g.safety_ledger and g.safety_ledger[-1]['day'] == g.day and g.safety_ledger[-1]['incident']):
            return False
        record = (localized_text('menus.next_project_action.record.1'), partial(self.open_yard_menu, 'impact', 3))
        self.project_action(
            localized_text('menus.next_project_action.project_action.5'),
            localized_text('menus.next_project_action.project_action.6'),
            localized_text('menus.next_project_action.project_action.7'),
            self.h.next_day,
            record,
        )
        return True

    def _paint_outsource_action(self, j, view_link):
        """Show the status of paint work sent to an outside contractor."""
        g = self.g
        if not g.paint_outsource_pending(j):
            return False
        self.project_action(
            g.paint_outsource_status(j),
            localized_text('outsource.watching'),
            localized_text('outsource.title'),
            partial(self.open_outsource_options, j['id']),
            view_link,
        )
        return True

    def _project_engineering_action(self, j, automatic_wait, automatic_start, view_link, crane):
        """Ask for a naval architect, unless automatic crews will assign one or are holding the launch."""
        if self.g.project_engineering_staffed(j):
            return False
        if automatic_start:
            self.automatic_start_action(view_link)
            return True
        if not automatic_wait:
            self.engineer_action(j)
            return True
        if automatic_wait.get('detail'):
            # Automatic crews keep the architect free while the weather or berth size holds the launch.
            self.project_action(
                localized_text('menus.crane_action.title.1'),
                automatic_wait['detail'] + '.',
                localized_text('menus.crane_action.project_action.2'),
                self.h.next_day,
                crane,
                speed_up_choice=automatic_wait['kind'] == 'crane',
            )
            return True
        return False

    def _drawing_or_hull_action(self, j, view_link):
        """Send the player to unfinished drawings or to the hull inspection that holds the release."""
        g = self.g
        if g.drawing_blocker(j):
            reason = g.drawing_status(j)['deadline_reason'] or localized_text('eng.drawing_scope')
            self.project_action(
                g.drawing_blocker_text(j),
                reason,
                localized_text('eng.drawing_open'),
                self.open_project_engineering,
                view_link,
            )
            return True
        if g.awaiting_hull_release(j) and not g.hull_clearance(j):
            self.hull_inspection_action(j)
            return True
        return False

    def _project_specialist_action(self, j, automatic_wait, view_link):
        """Ask for the first missing project specialist, unless automatic crews assign them next shift."""
        g = self.g
        if automatic_wait or not (missing := g._missing_project_specialists(j)):
            return False
        if g.automatic_specialists_next_shift(j):
            self.project_action(
                localized_text('project.auto_specialists_title'),
                localized_text('project.auto_specialists_detail'),
                localized_text('menus.next_project_action.project_action.25'),
                self.h.next_day,
                view_link,
                speed_up_choice=True,
            )
            return True
        role = next(iter(missing))
        team = partial(self.open_project_specialists, j['id'], role)
        can_assign = not g.project_specialist_assignment_blocker(j, role)
        action = self.act(g.assign_project_specialist, j['id'], role) if can_assign else team
        label = localized_text('staff.assign') if can_assign else localized_text('staff.manage')
        self.project_action(
            localized_text('staff.assign_title'),
            g._project_specialist_blocker(j, missing),
            label,
            action,
            (localized_text('staff.manage'), team) if can_assign else view_link,
        )
        return True

    def _launch_berth_action(self, vessel_launch, crane):
        """Explain a launch that waits because every berth is occupied."""
        g = self.g
        if not (vessel_launch and g._free_position('dock') is None):
            return False
        berths = partial(self.open_yard_menu, 'facilities', 1)
        self.project_action(
            'Waiting for a launch berth',
            f'All {g.bays} berths are occupied. Deliver a vessel or expand capacity.',
            'View berths',
            berths,
            crane,
        )
        return True

    def _first_crew_action(self, j, available_count, vessel_launch, automatic_wait, automatic_start, view_link):
        """Get a first crew onto a project with no workers, by automatic staffing or by assigning one."""
        g = self.g
        if not vessel_launch and not j['workers'] and automatic_start:
            self.automatic_start_action(view_link)
            return True
        if not vessel_launch and not j['workers'] and automatic_wait and automatic_wait['kind'] == 'workshop':
            self.project_action(
                localized_text('menus.next_project_action.project_action.20'),
                f'{automatic_wait["text"]}. {localized_text("project.workshop_hold")}',
                localized_text('menus.next_project_action.project_action.21'),
                partial(self.open_workshop, automatic_wait['workshop']),
                (localized_text('menus.next_project_action.project_action.22'), self.h.next_day),
            )
            return True
        if not vessel_launch and not j['workers'] and not automatic_wait:
            project_personnel = partial(self.open_yard_staff, j['id'])
            if not available_count:
                self.project_action(
                    localized_text('menus.next_project_action.project_action.8'),
                    localized_text('menus.next_project_action.project_action.9'),
                    localized_text('menus.next_project_action.project_action.10'),
                    project_personnel,
                    view_link,
                )
                return True
            count = self.initial_project_crew(j)
            self.project_action(
                localized_text('menus.next_project_action.project_action.11'),
                f'Assign {count} workers to start. Adjust the crew above if needed.',
                f'Assign first crew ({count})',
                self.act(g.assign_workers, j['id'], count),
                view_link,
            )
            return True
        return False

    def _stage_materials_action(self, j, vessel_launch, view_link, material_list):
        """Order the stage's missing materials, or wait for those already on their way."""
        g = self.g
        if vessel_launch or not g.stage_needs(j):
            return False
        shortages, arrival = g.stage_supply(j)
        if shortages:
            self._material_shortage_action(j, shortages, view_link, material_list)
        else:
            names = ', '.join(RESOURCE_INFO[k]['label'] for k in g.stage_needs(j))
            self.project_action(
                localized_text('menus.next_project_action.project_action.16'),
                f'{names}. Estimated arrival on day {arrival}.',
                localized_text('menus.next_project_action.project_action.17'),
                self.h.next_day,
                material_list,
                speed_up_choice=True,
            )
        return True

    def _material_shortage_action(self, j, shortages, view_link, material_list):
        """Offer to buy the stage's missing materials, or explain the deadline or funds that prevent it."""
        g, h = self.g, self.h
        terms = g.stage_order_terms(shortages, stage=j['stage'])
        total = terms['total']
        if terms['blocker'] == 'deadline':
            self.project_action(
                'Delivery after session end',
                f'The current supplier delivers on day {terms["arrival"]}. The session ends on day {g.timed_session["deadline"]}.',
                'View material kit',
                self.open_project_materials,
                view_link,
            )
            return
        names = ', '.join(RESOURCE_INFO[k]['label'] for k in shortages)
        if terms['blocker'] == 'funds':
            shortfall = self.format_euros(total - g.cash, 2)
            self.project_action(
                localized_text('menus.next_project_action.project_action.12'),
                f'This kit costs {self.format_euros(total, 2)}. You need {shortfall} more at the current price.',
                'Review finances',
                h.open_finances,
                material_list,
            )
        else:
            self.project_action(
                localized_text('menus.next_project_action.project_action.14'),
                f'This stage requires {names}.',
                localized_text('menus.next_project_action.project_action.15') + self.format_euros(total, 2),
                self.act(g.buy_stage_materials, j['id'], terms['order']),
                material_list,
            )

    def _absence_action(self, j):
        """Explain a project that waits for absent workers to return."""
        g = self.g
        next_shift = g.day + 1
        missing_count = g._attendance_block(j, day=next_shift)
        if not missing_count:
            return False
        absence_records = (
            localized_text('menus.next_project_action.absences.1'),
            partial(self.open_yard_menu, 'crew', 4),
        )
        wait_time = missing_count + localized_text('menus.next_project_action.wait.1')
        if g.project_deferred_on(j['id'], next_shift):
            wait_time = f'{missing_count}. Earliest return is on day {next_shift + 1}.'
        self.project_action(
            localized_text('menus.next_project_action.project_action.18'),
            wait_time,
            localized_text('menus.next_project_action.project_action.19'),
            self.h.next_day,
            absence_records,
            speed_up_choice=True,
        )
        return True

    def _drydock_engine_action(self, j, view_link):
        """Explain an engine installation waiting in the dry dock."""
        g = self.g
        if not g.mega_engine_pending(j):
            return False
        text = localized_text('dry.engine_help')
        if g._drydock_engine_window(j, g.day + 1) is None:
            text = localized_text('dry.engine_wait')
        self.project_action(
            localized_text('dry.engine_title'), text, localized_text('dry.next_shift'), self.h.next_day, view_link
        )
        return True

    def _workshop_queue_action(self, j, workshop):
        """Explain a project queued for a full workshop, offering paint outsourcing where it applies."""
        g = self.g
        position_slot = g.shop_position(j)
        if not (position_slot and g.workshop_waits_next_shift(j, position_slot)):
            return False
        self.project_action(
            localized_text('menus.next_project_action.project_action.20'),
            f'Project is number {position_slot[0]} in the queue. Capacity is {position_slot[1]} stations.',
            (
                localized_text('outsource.title')
                if g.can_offer_paint_outsource(j)
                else localized_text('menus.next_project_action.project_action.21')
            ),
            (
                partial(self.open_outsource_options, j['id'])
                if g.can_offer_paint_outsource(j)
                else partial(self.open_workshop, workshop)
            ),
            (localized_text('menus.next_project_action.project_action.22'), self.h.next_day),
        )
        return True

    def _continue_work_action(self, j, workshop, view_link):
        """Show that work continues on the next shift, with a link to the project's workshop."""
        support_item = (
            (localized_text('menus.next_project_action.support.1'), partial(self.open_workshop, workshop))
            if workshop
            else view_link
        )
        detail = (
            localized_text('menus.next_project_action.detail_text.1')
            if workshop
            else localized_text('menus.next_project_action.detail_text.2')
        )
        self.project_action(
            localized_text('menus.next_project_action.project_action.23')
            if j.get('refit')
            else localized_text('menus.next_project_action.project_action.24'),
            detail,
            localized_text('menus.next_project_action.project_action.25'),
            self.h.next_day,
            support_item,
            speed_up_choice=True,
        )

    def hull_next_action(self, job, hull, *, compact=False):
        if hull['deadline_reason']:
            return localized_text('acceptance.unavailable'), None, False
        if hull['state'] == 'ready':
            label = 'production.inspect_hull' if compact else 'menus.hull_action.project_action.3'
            return (
                localized_text(label) + self.format_euros(hull['inspection_cost']),
                self.act(self.g.inspect_hull, job['id']),
                hull['can_inspect'],
            )
        return (
            localized_text('menus.hull_action.project_action.5') + self.format_euros(hull['repair_cost']),
            self.act(self.g.repair_hull, job['id']),
            hull['can_repair'],
        )

    def hull_inspection_action(self, j):
        g, h = self.g, self.h
        control_caption = g.hull_status(j)
        current_state = control_caption['state']
        quality = (localized_text('menus.hull_action.quality.1'), partial(self.change_section, 'production', 5))
        if current_state == 'ready':
            caption, action, enabled = self.hull_next_action(j, control_caption)
            self.project_action(
                localized_text('menus.hull_action.project_action.1'),
                control_caption['deadline_reason']
                or (control_caption['label'] + localized_text('menus.hull_action.project_action.2')),
                caption,
                action,
                quality,
                enabled,
            )
        elif current_state == 'failed':
            caption, action, enabled = self.hull_next_action(j, control_caption)
            self.project_action(
                localized_text('menus.hull_action.project_action.4'),
                control_caption['deadline_reason']
                or f'{control_caption["issue"]} Repair takes {control_caption["repair_days"]} days.',
                caption,
                action,
                quality,
                enabled,
            )
        else:
            title = (
                localized_text('menus.hull_action.title.1')
                if current_state == 'repairing'
                else localized_text('menus.hull_action.title.2')
            )
            self.project_action(
                title,
                f'Results are due on day {control_caption["due"]}.',
                localized_text('menus.hull_action.project_action.6'),
                h.next_day,
                quality,
                speed_up_choice=True,
            )

    def crane_action(self, j, op, shortcut_link):
        g, h = self.g, self.h
        is_launch = op['action'] == 'launch'
        title = (
            localized_text('menus.crane_action.title.1') if is_launch else localized_text('menus.crane_action.title.2')
        )
        if op.get('repair_kit_needed'):
            # The repair waits for a kit, so send the player to the order screen rather than the queue.
            detail = f'Requires {op["hours"]} hours of crane time. {localized_text("repair.today_detail")}.'
            self.project_action(
                localized_text('repair.today_title'),
                detail,
                localized_text('repair.order_button'),
                partial(self.open_equipment_maintenance, 'crane_repair'),
                shortcut_link,
            )
        elif op['wind_blocked']:
            self.project_action(
                title,
                f'Day {g.day + 1} forecast · {op["reason"]}',
                localized_text('menus.crane_action.project_action.2'),
                h.next_day,
                shortcut_link,
                speed_up_choice=True,
            )
        elif not op['ready']:
            self.project_action(
                title,
                op['reason'].rstrip('.') + '.',
                localized_text('menus.crane_action.project_action.3'),
                h.next_day,
                shortcut_link,
            )
        elif op['start_hour'] is not None:
            control_button = (
                localized_text('menus.crane_action.control.1')
                if is_launch
                else localized_text('menus.crane_action.control.2')
            )
            slot_time_text = self._crane_slot_text(op['crane'], op['start_hour'], op['end_hour'])
            self.project_action(
                title,
                f'Day {g.day + 1} · {slot_time_text} · {op["hours"]} hours of crane time booked.',
                control_button,
                h.next_day,
                shortcut_link,
            )
        else:
            detail = f'Requires {op["hours"]} hours of crane time. {op["reason"]}'
            self.project_action(
                localized_text('menus.crane_action.project_action.4'),
                detail,
                localized_text('menus.crane_action.project_action.5'),
                partial(self.open_crane_shift, j['id']),
                shortcut_link,
            )

    def open_project_engineering(self, open_correction_report=False):
        self.h.open('production', 2, show_report=open_correction_report, report_history_offset=0)

    def project_deadlines(self):
        g, h = self.g, self.h
        self.heading_row(165, localized_text('menus.deadlines.heading.1'))
        # A shared timeline puts planned work and deadlines on the same scale.
        forecast_rows = []
        for j in sorted(g.jobs, key=lambda item: item['bay']):
            days = g.eta(j)
            if j['status'] == 'ready' and not g.mega_float_out_pending(j):
                eng = j['engineering']
                days = max(0, eng['survey_due'] - g.day, eng['rework_until'] - g.day)
            forecast_rows.append((j, days, j['due'] - g.day))
        forecast_horizon = max([10] + [max(days or 0, lead_time) for _, days, lead_time in forecast_rows])
        for i, (j, days, lead_time) in enumerate(forecast_rows):
            y = 198 + i * 41
            h.fit_label(0, y, 116, self.worksite_label(j), 15, self.foreground_color, True, minimum=10)
            if days is None:
                detail = localized_text('menus.deadlines.detail_text.1')
            elif days:
                detail = f'Estimated finish day {g.day + days}'
            else:
                detail = (
                    localized_text('menus.deadlines.detail_text.2')
                    if g.spec_can_deliver(j)
                    else localized_text('menus.deadlines.detail_text.3')
                    if g.engineering_view(j)['can_rework']
                    else localized_text('menus.deadlines.detail_text.4')
                )
            h.fit_label(123, y + 1, 202, detail, 14, self.muted_color, minimum=11)
            h.fit_label(332, y + 1, 108, f'Due day {j["due"]}', 14, self.warning_color, minimum=11)
            self.h.rect(0, y + 31, 439, 5, self.line_row)
            if days:
                self.h.rect(
                    0,
                    y + 30,
                    max(2, days / forecast_horizon * 438),
                    7,
                    self.coral if days > lead_time else self.positive_color,
                )
            indicator_marker = max(0, min(437, lead_time / forecast_horizon * 438))
            self.h.rect(indicator_marker, y + 26, 3, 15, self.warning_color)
        self.schedule_rule(453)
        j = next((job for job in g.jobs if job['id'] == self.current_project), None)
        h.fit_label(0, 472, 195, localized_text('menus.deadlines.text_line.1'), 13, self.muted_color, minimum=10)
        if j and j['status'] == 'active':
            delayed_item = g.project_deferred_on(j['id'], g.day + 1)
            deadline = g.project_work_deadline_reason(g.day + 1)
            caption = localized_text('menus.deadlines.button.1' if delayed_item else 'menus.deadlines.button.2')
            postpone = h.button(
                205,
                462,
                235,
                39,
                caption,
                self.act(g.postpone_job, j['id']),
                'normal',
                g._check_open() and not deadline,
            )
            if deadline:
                h.explain_button(postpone, deadline)

    def drawing_panel(self, job, status):
        h, g = self.h, self.g
        self.heading_row(163, localized_text('eng.drawing_title'))
        self.display_caption(0, 197, g.drawing_blocker_text(job), 21, self.foreground_color, True)
        h.label(0, 241, localized_text('eng.drawing_scope'), 15, self.muted_color, wrap=437)
        if status['deadline_reason']:
            h.fit_label(0, 354, 440, status['deadline_reason'], 14, self.warning_color)
        if status['review_day'] and not status['deadline_reason']:
            h.button(
                0,
                464,
                440,
                42,
                localized_text('menus.next_project_action.project_action.25'),
                h.next_day,
                'primary',
                g._check_open(),
            )
        elif not g.project_engineering_staffed(job):
            h.button(
                0,
                464,
                440,
                42,
                localized_text('menus.engineer_action.management.1'),
                partial(self.open_naval_architects, job['id']),
                'primary',
                g._check_open(),
            )
        else:
            cost = self.format_euros(status['fee'])
            self.display_caption(
                0,
                316,
                localized_text('eng.drawing_cost').format(revision=status['revision'], cost=cost),
                15,
                self.warning_color if g.cash < status['fee'] else self.positive_color,
                True,
            )
            h.button(
                0,
                464,
                440,
                42,
                localized_text('eng.drawing_order'),
                self.act(g.request_drawing_review, job['id']),
                'primary',
                status['can_review'],
            )

    def project_engineering_panel(self, j):
        g, h = self.g, self.h
        if g.mega_float_out_pending(j):
            self.deliverable_project_panel(j)
            return
        self.prepare_configuration(j)
        already_installed = g.engineering_view(j)
        drawing = already_installed['drawing']
        if drawing and not drawing['approved']:
            self.drawing_panel(j, drawing)
            return
        r = already_installed['report']
        can_edit = already_installed['can_configure'] or already_installed['can_rework']
        electric_drive = j['type'] == 'electric' and not j.get('refit')
        pack = self.configured_terms if electric_drive and can_edit else already_installed['pack']
        d = g.engineering_view(j, pack)
        # Keep the report available after rework and reinspection.
        records = j.get('engineering', {}).get('reports', [])
        if r and (not d['can_rework'] or not self.show_report):
            self.trial_report_panel(j, d, records)
            return
        if r and d['can_rework'] and self.show_report:
            self.heading_row(163, localized_text('menus.engineering.heading.1'))
        elif civil_trial := d.get('civil_trial'):
            self.heading_row(163, civil_trial['label'])
        elif d['superyacht_quality_rows']:
            self.heading_row(163, localized_text('yacht.quality.title'))
        else:
            self.heading_row(163, localized_text('menus.engineering.heading.2'))
        self.display_caption(0, 249, self.engine_description(d), 13, self.foreground_color, True)
        if electric_drive and can_edit:
            self.battery_buttons(188)
            self.display_caption(
                0,
                224,
                f'{d["capacity"]} kWh  ·  Battery {self.numeric_text(d["pack_mass_kg"])} kg  ·  {self.format_euros(d["battery_cost"])}',
                15,
                self.foreground_color,
                True,
            )
        elif d['drive'] is None:
            speed_kind = localized_text('boat.home.speed') if d['towed'] else 'Cruise speed'
            self.display_caption(
                0,
                194,
                f'{self.numeric_text(d["mass_kg"])} kg   ·   {speed_kind} {d["cruise_kn"]:g} kn',
                17,
                bold_font=True,
            )
        else:
            performance = (
                f'{self.numeric_text(d["mass_kg"])} kg · {self.numeric_text(d["power_kw"])} kW'
                f' · Cruise speed {d["cruise_kn"]:g} kn'
            )
            h.fit_label(0, 194, 440, performance, 17, self.foreground_color, True)
            self.display_caption(
                0, 229, f'Estimated endurance {self.numeric_text(d["endurance_h"], 1)} hr', 15, self.muted_color
            )
        if d['superyacht_quality_rows']:
            self._superyacht_quality_table(d['superyacht_quality_rows'])
        else:
            self.yard_objectives_panel(d, 269)
        if d.get('civil_trial'):
            h.fit_label(0, 394, 440, d['civil_trial']['brief'], 13, self.muted_color)
        if r and d['can_rework']:
            detail = self.trial_repair_quote(d)
            h.fit_label(0, 412, 440, detail, 16, self.warning_color)
            h.button(
                0,
                467,
                207,
                39,
                localized_text('menus.engineering.button.1'),
                partial(self.select_list_item, 'show_report', False),
            )
            h.button(
                215,
                467,
                225,
                39,
                localized_text('menus.engineering.button.2'),
                self.act(g.rework_job, j['id'], pack if electric_drive else None),
                'primary',
                g.cash >= d['rework_cost'] and g._check_open(),
            )
        elif j['status'] == 'ready':
            self.ready_trial_panel(j, d)
        elif electric_drive and d['can_configure']:
            self.display_caption(
                0,
                409,
                f'{MARINE_BATTERY_PACKS[already_installed["pack"]]["label"]} battery · Taken from stock during installation.',
                14,
                self.muted_color,
            )
            h.button(
                0,
                467,
                440,
                39,
                localized_text('menus.engineering.button.3') + str(d['capacity']) + ' kWh',
                self.act(g.configure_battery, j['id'], pack),
                'primary',
                pack != already_installed['pack'] and g._check_open(),
            )
        else:
            text = (
                localized_text('eng.drawing_approved').format(revision=drawing['revision'], day=drawing['approved_day'])
                if drawing
                else localized_text('menus.engineering.text_line.2')
            )
            h.fit_label(0, 414, 440, text, 14, self.muted_color)
            h.button(
                0,
                467,
                440,
                39,
                localized_text('menus.engineering.button.4'),
                partial(self.change_section, 'production', 0, returning_to_menu=True),
            )
