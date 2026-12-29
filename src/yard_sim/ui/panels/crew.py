"""Crew screens and player actions."""

from functools import partial

from panda3d.core import TextNode

from yard_sim.catalogs.facilities import RESEARCH_STAFF_POWER
from yard_sim.catalogs.policies import POLICY_LABELS, SHIFTS
from yard_sim.catalogs.safety import EXPERT_DAILY_COST, GUARD_DAILY_COST
from yard_sim.catalogs.scheduling import CRANE_SHIFT_HOURS, CRANE_SHIFT_START
from yard_sim.catalogs.sustainability import (
    SALARY_LEVELS,
    STRIKE_SATISFACTION_THRESHOLD,
    UNION_BARGAINING_SUPPORT,
)
from yard_sim.catalogs.trades import ROLES, TRIAL_CREW_ROLES
from yard_sim.catalogs.workshops import (
    CAREER_TIERS,
    ENGINEER_RECRUITMENT_COST,
    PROJECT_SPECIALIST_ROLES,
)
from yard_sim.presentation.labels import lowercase
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p


class CrewMenu:
    def open_yard_staff(self, jid):
        self.h.open('crew', 1, staff_job_id=jid, crew_dispatch_open=False)

    def open_crew_trade(self, role):
        self.change_section('crew', 5, category_pick=role)

    def open_project_roster(self, *, returning_to_menu=False):
        inside_roster = self.h.tab == 'crew' and self.section_positions.get('crew') == self.PROJECT_ROSTER_SECTION
        self.h.open(
            'crew',
            self.PROJECT_ROSTER_SECTION,
            returning_to_menu=returning_to_menu,
            project_roster_home=True,
            research_staff_open=False,
            project_specialty_open=False,
            engineering_job_id=self.engineering_job_id if inside_roster else None,
            project_specialty_offer_id=self.project_specialty_offer_id if inside_roster else None,
        )

    def open_naval_architects(self, jid=None):
        self.h.open(
            'crew',
            self.PROJECT_ROSTER_SECTION,
            engineering_job_id=jid,
            research_staff_open=False,
            project_specialty_open=False,
            project_specialty_offer_id=None,
            project_roster_home=False,
        )

    def open_project_specialists(self, jid=None, role=None, *, automatic_load=False, offer_id=None):
        job = self.g._job(jid)
        if role is None and job is not None:
            staffing = self.g.project_staffing(job)
            role = next(iter(staffing['missing']), None) or next(
                (key for key, count in staffing['remaining'].items() if count > staffing['assigned'].get(key, 0)), None
            )
        self.h.open(
            'crew',
            self.PROJECT_ROSTER_SECTION,
            engineering_job_id=jid,
            research_staff_open=False,
            project_specialty_open=True,
            project_roster_home=False,
            project_specialty_pick=role or self.project_specialty_pick,
            automatic_load=automatic_load,
            project_specialty_offer_id=offer_id,
        )

    def open_research_staff(self):
        self.h.open(
            'crew',
            self.PROJECT_ROSTER_SECTION,
            research_staff_open=True,
            project_specialty_open=False,
            project_specialty_offer_id=None,
            project_roster_home=False,
        )

    @staticmethod
    def engineering_role(research):
        return 'research_engineer' if research else 'naval_engineer'

    @staticmethod
    def technical_role_name(role):
        if role == 'research_engineer':
            return localized_text('engineer.research')
        if role == 'naval_engineer':
            return localized_text('engineer.ship')
        if role == 'safety':
            return localized_text('labor.role.expert')
        if role == 'guard':
            return localized_text('labor.role.guard')
        return ROLES[role]['label']

    def engineering_preview(self, x, y, width, height, *, research=False):
        h = self.h
        role = self.engineering_role(research)
        preview = h.button(x, y, width, height, '', partial(h.enlarge, 'technical_role', role))
        h.art(x + 1, y + 1, width - 2, height - 2, 'technical_role', role)
        h.explain_button(preview, self.technical_role_name(role))

    def research_engineers_panel(self):
        g, h = self.g, self.h
        staff = g.research_status()
        hired, assigned, capacity = (staff[key] for key in ('hired', 'assigned', 'capacity'))
        centre = staff['centre_level']
        opening = g.support_buildings['research']['ready_day']
        if centre:
            site = localized_text('staff.site_level').format(level=centre)
        elif opening:
            site = localized_text('staff.site_opening').format(day=opening)
        else:
            site = localized_text('staff.site_inactive')
        self.display_caption(0, 95, site, 17, self.positive_color if centre else self.warning_color, True)
        hire_label = localized_text('research_ui.hire').format(cost=self.format_euros(staff['hire_cost']))
        if not centre:
            self.engineering_preview(289, 91, 151, 105, research=True)
            h.label(0, 130, localized_text('engineer.research_purpose'), 16, self.muted_color, wrap=274)
            hire = h.button(0, 204, 215, 38, hire_label, self.act(g.hire_research_engineer), enabled=False)
            release = h.button(
                225, 204, 215, 38, localized_text('staff.dismiss'), self.act(g.dismiss_research_engineer), enabled=False
            )
            h.explain_button(hire, localized_text('staff.center_required'), self.open_research_building)
            h.explain_button(release, localized_text('employment_ui.empty'))
            h.button(0, 254, 440, 38, localized_text('staff.open_center'), self.open_research_building, 'primary')
            return
        metrics = (
            (localized_text('staff.hired'), f'{hired}/{capacity}'),
            (localized_text('staff.assigned'), self.numeric_text(assigned)),
            (localized_text('staff.idle'), self.numeric_text(staff['idle'])),
        )
        for index, (label, value) in enumerate(metrics):
            x = 149 * index
            h.rect(x, 124, 142, 58, self.background_color)
            caption = h.fit_label(x + 71, 133, 127, label, 13, self.muted_color, True)
            caption.node().setAlign(TextNode.ACenter)
            h.centered(x, 151, 142, value, 23, self.foreground_color, True)
        self.schedule_rule(192)
        self.engineering_preview(289, 198, 151, 51, research=True)
        daily_cost = localized_text('staff.daily_wage').format(wage=self.format_euros(staff['daily_wage'], 2))
        h.fit_label(0, 205, 281, daily_cost, 18, self.foreground_color, True)
        unit_cost = localized_text('staff.unit_wage').format(wage=self.format_euros(staff['wage'], 2))
        h.fit_label(0, 231, 281, unit_cost, 14, self.muted_color)
        hire = h.button(0, 256, 215, 37, hire_label, self.act(g.hire_research_engineer), 'primary', staff['can_hire'])
        release = h.button(
            225,
            256,
            215,
            37,
            localized_text('staff.dismiss'),
            self.act(g.dismiss_research_engineer),
            'danger',
            staff['can_dismiss'],
        )
        if not staff['can_hire'] and g._check_open():
            if hired >= capacity:
                h.explain_button(hire, localized_text('staff.at_capacity').format(count=capacity))
            elif g.cash < staff['hire_cost']:
                h.explain_button(hire, *h._money_for_button(staff['hire_cost']))
        if not hired:
            h.explain_button(release, localized_text('employment_ui.empty'))
        elif staff['active'] and not staff['can_dismiss']:
            h.explain_button(release, localized_text('staff.release_blocked'))
        self.schedule_rule(310)
        h.button(0, 469, 215, 38, localized_text('staff.open_center'), self.open_research_building)
        h.button(225, 469, 215, 38, localized_text('staff.open_program'), self.open_research_program, 'primary')

        self.heading_row(322, localized_text('staff.assignment'))
        h.button(
            0,
            346,
            215,
            36,
            localized_text('staff.assign_more'),
            self.act(g.assign_research_engineers, assigned + 1),
            'primary',
            staff['can_assign'] and assigned < hired,
        )
        h.button(
            225,
            346,
            215,
            36,
            localized_text('staff.assign_less'),
            self.act(g.assign_research_engineers, assigned - 1),
            enabled=staff['can_assign'] and assigned > 0,
        )
        if staff['active'] and not assigned:
            note, color = localized_text('staff.waiting_assignment'), self.warning_color
        else:
            note, color = localized_text('staff.assignment_note'), self.muted_color
        h.label(0, 389, note, 13, color, wrap=436)
        self.research_engineer_duration(staff)

    def research_engineer_duration(self, staff):
        g, h = self.g, self.h
        active = staff['active']
        topics = staff['technologies']
        example = next(topic for topic in topics if topic['key'] == active['tech']) if active else topics[0]
        label = localized_text('staff.remaining') if active else localized_text('staff.example')
        h.fit_label(0, 423, 440, label.format(topic=example['label']), 14, self.foreground_color, True)
        for count in range(1, len(RESEARCH_STAFF_POWER)):
            days = g.research_calendar_days(example['key'], count, remaining=bool(active))
            item = localized_text('staff.duration').format(count=count, days=days)
            left = 149 * (count - 1)
            h.fit_label(
                left, 443, 143, item, 13, self.positive_color if count == staff['assigned'] else self.muted_color, True
            )
            if count > staff['capacity']:
                unlock = localized_text('staff.duration_unlock').format(level=count)
                self.display_caption(left, 457, unlock, 10, self.warning_color)

    def project_roster_groups(self, jid=None, offer_id=None):
        def specialist(role):
            return (
                role,
                PROJECT_SPECIALIST_ROLES[role]['label'],
                self.PROJECT_SPECIALIST_ART[role],
                partial(self.open_project_specialists, jid, role, offer_id=offer_id),
            )

        engineering = (
            (
                'ship',
                localized_text('engineer.ship'),
                ('technical_role', self.engineering_role(False)),
                partial(self.open_naval_architects, jid),
            ),
            specialist('mechanical'),
            (
                'research',
                localized_text('engineer.research'),
                ('technical_role', self.engineering_role(True)),
                self.open_research_staff,
            ),
        )
        design = tuple(specialist(role) for role in ('industrial_design', 'interior'))
        return ((localized_text('staff.engineering'), engineering), (localized_text('staff.design'), design))

    def project_role_availability(self, role, *, compact=False):
        g = self.g
        if role == 'research':
            staff = g.research_status()
            if staff['centre_level']:
                if compact:
                    return f'{staff["hired"]}/{staff["capacity"]} hired', self.muted_color
                return localized_text('engineer.research_availability').format(
                    total=staff['hired'], limit=staff['capacity']
                ), self.muted_color
            ready_day = g.support_buildings['research']['ready_day']
            if ready_day:
                if compact:
                    return f'Opens day {ready_day}', self.warning_color
                return localized_text('engineer.research_opening').format(day=ready_day), self.warning_color
            label = 'Build R&D lab' if compact else localized_text('engineer.research_needs_centre')
            return label, self.warning_color
        if role == 'ship':
            total, idle = g.engineers, g.free_engineers()
        else:
            staff = g.project_specialist_roster(role)
            total, idle = staff['total'], staff['idle']
        if compact:
            return f'{total} hired · {idle} free', self.muted_color
        return localized_text('engineer.ship_availability').format(total=total, idle=idle), self.muted_color

    def project_roster_panel(self):
        groups = self.project_roster_groups(self.engineering_job_id, self.project_specialty_offer_id)
        for top, (heading, members) in zip((49, 286), groups):
            self.heading_row(top, heading)
            for index, (role, label, art, callback) in enumerate(members):
                detail, _ = self.project_role_availability(role)
                self.draw_card(
                    0, top + 22 + index * 70, 440, 64, *art, label, callback, detail_note=detail, artwork_width=108
                )

    def project_role_navigation(self):
        h = self.h
        current = (
            'research'
            if self.research_staff_open
            else self.project_specialty_pick
            if self.project_specialty_open
            else 'ship'
        )
        groups = self.project_roster_groups(self.engineering_job_id, self.project_specialty_offer_id)
        heading, members = groups[1] if current in ('industrial_design', 'interior') else groups[0]
        self.heading_row(38, heading)
        step, width = (225, 215) if len(members) == 2 else (149, 142)
        for index, (role, name, _, callback) in enumerate(members):
            if current in ('industrial_design', 'interior'):
                callback = partial(self.select_list_item, 'project_specialty_pick', role)
            selected = role == current
            x = index * step
            h.button(x, 55, width, 31, name, callback, 'selected' if selected else 'normal')
            if selected:
                self.active_tab_rule(x, 86, width)

    def roster_specialist_routes(self):
        h = self.h
        for top, (heading, members) in zip((89, 163), self.project_roster_groups()):
            self.heading_row(top, heading)
            step, width = (225, 215) if len(members) == 2 else (149, 142)
            for index, (role, name, art, callback) in enumerate(members):
                x, y = index * step, top + 18
                button = h.button(x, y, width, 49, '', callback)
                h.art(x + 3, y + 3, 39, 43, *art)
                detail, color = self.project_role_availability(role, compact=True)
                if width == 142:
                    first, _, last = name.rpartition(' ')
                    h.fit_label(x + 47, y + 3, width - 49, first, 13, self.foreground_color, True)
                    h.fit_label(x + 47, y + 16, width - 49, last, 13, self.foreground_color, True)
                else:
                    h.fit_label(x + 47, y + 9, width - 49, name, 14, self.foreground_color, True)
                h.fit_label(x + 47, y + 32, width - 49, detail, 11, color)
                h.explain_button(button, f'{name}\n{detail}')

    def project_specialists_panel(self):
        g, h = self.g, self.h
        role = self.project_specialty_pick
        staff = g.project_specialist_roster(role)
        label = staff['label']
        notes = {
            'mechanical': localized_text('staff.mechanical_help'),
            'industrial_design': localized_text('staff.industrial_help'),
            'interior': localized_text('staff.interior_help'),
        }
        art = self.PROJECT_SPECIALIST_ART[role]
        preview = h.button(270, 96, 170, 104, '', partial(h.enlarge, *art))
        h.art(271, 97, 168, 102, *art)
        h.explain_button(preview, label)

        idle = staff['idle']
        h.fit_label(0, 110, 261, label, 22, self.foreground_color, True)
        availability = localized_text('engineer.ship_availability').format(total=staff['total'], idle=idle)
        h.fit_label(0, 144, 261, availability, 16, self.positive_color if idle else self.muted_color, True)
        wage = localized_text('staff.wage').format(cost=self.format_euros(staff['wage'], 2))
        h.fit_label(0, 172, 261, wage, 14, self.muted_color)
        hire = h.button(
            0,
            208,
            214,
            33,
            localized_text('staff.hire_role').format(role=label),
            self.act(g.hire_project_specialist, role),
            'primary',
            not staff['hire_blocker'],
        )
        dismiss = h.button(
            225,
            208,
            215,
            33,
            localized_text('staff.dismiss_role').format(role=label),
            self.act(g.dismiss_project_specialist, role),
            'danger',
            not staff['dismiss_blocker'],
        )
        if staff['hire_blocker'] == 'funds':
            h.explain_button(hire, *h._money_for_button(staff['hire_cost']))
        elif staff['at_limit']:
            h.explain_button(hire, 'All positions for this role are filled.')
        elif staff['hire_blocker']:
            h.explain_button(hire, g.project_specialist_hire_reason(role))
        if staff['dismiss_blocker'] == 'funds':
            h.explain_button(dismiss, *h._money_for_button(staff['dismiss_cost']))
        elif not idle:
            h.explain_button(
                dismiss,
                'Remove a specialist from a project first.'
                if staff['total']
                else localized_text('employment_ui.empty'),
            )
        fees = localized_text('staff.fees').format(
            hire=self.format_euros(staff['hire_cost']), dismiss=self.format_euros(staff['dismiss_cost'])
        )
        h.fit_label(0, 248, 440, fees, 13, self.muted_color)
        h.label(0, 269, notes[role], 13, self.muted_color, wrap=436)
        self.schedule_rule(308)
        if self.project_specialty_offer_id is not None:
            offer = g._live_offer(self.project_specialty_offer_id)
            if offer:
                self.heading_row(322, localized_text('staff.offer_title'))
                h.fit_label(0, 345, 440, offer['name'], 19, self.foreground_color, True)
                h.label(0, 376, localized_text('staff.after_signing'), 14, self.muted_color, wrap=438)
            else:
                h.label(0, 336, localized_text('staff.offer_gone'), 15, self.muted_color, wrap=438)
            h.button(
                0,
                469,
                440,
                38,
                localized_text('staff.back_offer_roles'),
                partial(h.back_to_offer_specialists, self.project_specialty_offer_id),
                'primary',
            )
            return
        projects = sorted(g.jobs, key=lambda item: (not g.project_staffing(item)['remaining'].get(role), item['id']))
        job = self.project_picker(
            319, 'engineering_job_id', projects, localized_text('staff.select_project'), remember_default=False
        )
        h.button(0, 469, 212, 38, localized_text('crane.back'), h.back)
        if job is None:
            h.label(0, 378, localized_text('staff.before_project'), 14, self.muted_color, wrap=438)
            return
        staffing = g.project_staffing(job)
        assigned = staffing['assigned'].get(role, 0)
        required = staffing['required'].get(role, 0)
        planned = staffing['remaining'].get(role, 0)
        if not planned and not assigned:
            caption = localized_text('staff.role_not_needed')
        elif not required and planned:
            caption = localized_text('staff.future_assignment').format(assigned=assigned, planned=planned)
        else:
            caption = localized_text('staff.current_assignment').format(assigned=assigned, required=required)
        h.fit_label(0, 391, 438, caption, 14, self.warning_color if assigned < required else self.muted_color)
        assign_blocker = g.project_specialist_assignment_blocker(job, role)
        assign = h.button(
            0,
            418,
            214,
            34,
            localized_text('staff.assign_role').format(role=label),
            self.act(g.assign_project_specialist, job['id'], role),
            'primary',
            not assign_blocker,
        )
        if assign_blocker == 'no_idle':
            h.explain_button(assign, localized_text('staff.hire_first').format(role=label))
        elif assign_blocker == 'deadline':
            h.explain_button(assign, g.project_staffing_deadline_reason(job, role))
        elif assign_blocker == 'not_needed':
            h.explain_button(
                assign,
                'The project already has all the staff it needs for this role.'
                if assigned
                else localized_text('staff.role_not_needed'),
            )
        remove = h.button(
            225,
            418,
            215,
            34,
            localized_text('staff.unassign'),
            self.act(g.assign_project_specialist, job['id'], role, -1),
            enabled=not g.project_specialist_assignment_blocker(job, role, -1),
        )
        if not assigned:
            h.explain_button(remove, localized_text('staff.no_assignment'))
        h.button(
            225, 469, 215, 38, localized_text('menus.engineers.button.6'), partial(self.open_project_card, job['id'])
        )

    def naval_architects_panel(self):
        if self.project_roster_home:
            self.project_roster_panel()
            return
        self.project_role_navigation()
        if self.research_staff_open:
            self.research_engineers_panel()
            return
        if self.project_specialty_open:
            self.project_specialists_panel()
            return
        g, h = self.g, self.h
        available_count = g.free_engineers()
        h.fit_label(0, 95, 278, f'{g.engineers} hired · {available_count} available', 21, self.foreground_color, True)
        h.fit_label(
            0,
            128,
            275,
            f'Daily pay per naval architect {self.format_euros(g.engineer_wage(), 2)}',
            15,
            self.muted_color,
        )
        self.engineering_preview(289, 91, 151, 69)
        hire_reason = g.engineer_hire_reason()
        hire = h.button(
            0,
            173,
            215,
            37,
            localized_text('menus.engineers.button.1') + self.format_euros(ENGINEER_RECRUITMENT_COST),
            self.act(g.hire_engineer),
            'primary',
            not hire_reason,
        )
        if hire_reason:
            h.explain_button(hire, hire_reason, h.open_finances if g.cash < ENGINEER_RECRUITMENT_COST else None)
        dismiss = h.button(
            224,
            173,
            216,
            37,
            localized_text('menus.engineers.button.2') + self.format_euros(3500),
            self.act(g.release_engineer),
            'danger',
            g._check_open() and available_count > 0 and g.cash >= 3500,
        )
        if not available_count:
            h.explain_button(
                dismiss,
                'Remove a naval architect from a project first.'
                if g.engineers
                else localized_text('employment_ui.empty'),
            )
        elif g.cash < 3500:
            h.explain_button(dismiss, *h._money_for_button(3500))
        h.label(0, 223, localized_text('menus.engineers.label.1'), 15, self.muted_color, wrap=434)
        self.schedule_rule(269)
        j = self.project_picker(
            285,
            'engineering_job_id',
            sorted(g.jobs, key=lambda job: job['id']),
            localized_text('menus.engineers.j.project_picker.1'),
            remember_default=False,
        )
        if j is None:
            h.button(0, 360, 218, 36, localized_text('menus.engineers.button.3'), self.browse_offers, 'primary')
            return
        assignment_active = g.project_engineering_staffed(j)
        current_state = (
            localized_text('menus.engineers.status.1')
            if assignment_active
            else localized_text('menus.engineers.status.2')
        )
        self.display_caption(
            0, 367, current_state, 17, self.positive_color if assignment_active else self.muted_color, True
        )
        already_busy = g.engineer_assignment_locked(j)
        if assignment_active:
            h.button(
                0,
                403,
                215,
                37,
                localized_text('menus.engineers.button.4'),
                self.act(g.assign_engineer, j['id'], False),
                enabled=g._check_open() and not already_busy,
            )
            if already_busy:
                self.display_caption(0, 449, localized_text('menus.engineers.text_line.1'), 14, self.muted_color)
        else:
            deadline = g.project_staffing_deadline_reason(j)
            assign = h.button(
                0,
                403,
                215,
                37,
                localized_text('menus.engineers.button.5'),
                self.act(g.assign_engineer, j['id']),
                'primary',
                not deadline and g._check_open() and available_count > 0,
            )
            if deadline:
                h.explain_button(assign, deadline)
            elif not available_count:
                h.explain_button(assign, 'Hire a naval architect or release one from another project.')
        h.button(224, 403, 216, 37, localized_text('menus.engineers.button.6'), partial(h.select_job, j['id']))

    def apply_shift_preview(self, key):
        ok, text = self.g.set_shift(key)
        if ok:
            self.h.back()
        self.h.notice(text, ok)

    def shift_comparison_panel(self, key):
        g, h = self.g, self.h
        self.heading_row(48, localized_text('menus.shift_preview.heading.1'))
        jobs = sorted(g.jobs, key=lambda job: (job['due'], job['id']))
        j = self.project_picker(72, 'shift_job', jobs, localized_text('menus.shift_preview.j.project_picker.1'))
        job_id = j['id'] if j else None
        result = self._planning_preview(
            self._planning_preview_cache(), ('shift_compare', key, job_id), partial(g.shift_preview, key, job_id=job_id)
        )
        current, candidate = result['current'], result['candidate']
        self.schedule_rule(146)
        self.display_caption(0, 157, localized_text('menus.shift_preview.text_line.1'), 11, self.muted_color, True)
        for x, caption, row, tone in (
            (315, 'menus.shift_preview.1', current, self.muted_color),
            (430, 'menus.shift_preview.2', candidate, self.accent_color),
        ):
            # Two short lines stay readable where "Proposed Intensive" on one line shrank below 10 px.
            for y, text, size, ink in (
                (149, localized_text(caption), 10, self.muted_color),
                (162, SHIFTS[row['shift']]['label'], 13, tone),
            ):
                node = h.fit_label(x, y, 106, text, size, ink, True, minimum=10)
                node.node().setAlign(TextNode.ARight)
        measures = (
            (localized_text('menus.shift_preview.measures.1'), 'ready_day', self.numeric_text),
            (localized_text('menus.shift_preview.measures.2'), 'delivery_day', self.numeric_text),
            (localized_text('menus.shift_preview.measures.3'), 'job_wages', self.format_euros),
            (localized_text('menus.shift_preview.measures.4'), 'yard_payroll', self.format_euros),
            (
                localized_text('menus.shift_preview.measures.5'),
                'safety',
                lambda score: self.numeric_text(score, 1) + '/100',
            ),
            (
                localized_text('menus.shift_preview.measures.6'),
                'incident_risk',
                lambda risk: self.numeric_text(risk, 2) + '%',
            ),
        )
        for i, (caption, field, display) in enumerate(measures):
            y = 181 + i * 25
            self.display_caption(0, y, caption, 13, self.foreground_color)
            for x, data, tone in ((315, current, self.muted_color), (430, candidate, self.accent_color)):
                value = data[field]
                h.label(x, y, display(value) if value is not None else '—', 14, tone, True).node().setAlign(
                    TextNode.ARight
                )
        self.schedule_rule(339)
        date_a, date_b = current['delivery_day'], candidate['delivery_day']
        if j and date_a is not None and date_b is not None:
            days = date_b - date_a
            pay = candidate['job_wages'] - current['job_wages']
            pay_delta = ('+' if pay > 0 else '') + self.format_euros(pay, 2)
            summary = f'Delivery change {days:+d} days · Labor cost change {pay_delta}'
            h.label(0, 351, summary, 14, self.foreground_color, True, wrap=436)
        elif j:
            reasons = dict.fromkeys(row['blocker'] for row in (current, candidate) if row['blocker'])
            for i, reason in enumerate(reasons):
                h.fit_label(0, 351 + i * 20, 436, reason, 12, self.warning_color, minimum=10)
        note = localized_text('menus.shift_preview.label.1').format(day=result['through_day'])
        if result['booked_shift'] and result['next_day'] is not None:
            note += ' ' + localized_text('shift.kept_booking').format(day=result['next_day'])
        h.label(0, 404, note, 12, self.muted_color, wrap=435)
        h.button(0, 465, 214, 39, localized_text('menus.shift_preview.button.1'), h.back)
        h.button(
            224,
            465,
            216,
            39,
            localized_text('menus.shift_preview.button.2'),
            partial(self.apply_shift_preview, key),
            'gold',
            result['can_apply'],
        )

    def open_crew_dispatch(self):
        self.h.open('crew', 1, crew_dispatch_open=True)

    def crew_dispatch_panel(self):
        g, h = self.g, self.h
        view = g.auto_crew_preview()
        self.heading_row(51, localized_text('menus.crew_dispatch_panel.heading.1'))
        self.display_caption(
            0,
            78,
            localized_text('menus.crew_dispatch_panel.text_line.format.1').format(
                day=view['day'], hours=view['shift_hours']
            ),
            17,
            bold_font=True,
        )
        h.label(0, 106, localized_text('menus.crew_dispatch_panel.label.1'), 13, self.muted_color, wrap=436)
        h.button(
            0,
            149,
            440,
            35,
            localized_text('menus.crew_dispatch_panel.button.1')
            if g.auto_crew_enabled
            else localized_text('menus.crew_dispatch_panel.button.2'),
            self.act(g.set_auto_crew, not g.auto_crew_enabled),
            'primary',
            g._check_open(),
        )
        rows = view['rows']
        if not rows:
            self.display_caption(0, 208, localized_text('menus.crew_dispatch_panel.text_line.1'), 14, self.muted_color)
        per_page = 5
        start = self.draw_pagination('crew_dispatch', len(rows), per_page, y=416) if len(rows) > per_page else 0
        for i, row in enumerate(rows[start : start + per_page]):
            y = 193 + 42 * i
            h.rect(0, y, 440, 39, self.background_color)
            width = 300 if row['crew_manual'] or row['engineer_manual'] else 419
            h.fit_label(9, y + 3, width, f'#{row["job_id"]} · {row["name"]}', 13, self.foreground_color, True)
            engineer = (
                localized_text('menus.crew_dispatch_panel.engineer.1')
                if row['engineer']
                else localized_text('menus.crew_dispatch_panel.engineer.2')
            )
            detail = localized_text('menus.crew_dispatch_panel.detail.format.1').format(
                workers=row['workers'], engineer=engineer
            )
            if row['duration_hours'] is not None:
                detail += ' · ' + localized_text('menus.crew_dispatch_panel.format.1').format(
                    hours=self.numeric_text(row['duration_hours'], 1)
                )
            elif row['wait_workshop']:
                detail += ' · ' + localized_text('menus.crew_dispatch_panel.1')
            h.fit_label(9, y + 20, width, detail, 11, self.muted_color, minimum=10)
            if row['crew_manual'] or row['engineer_manual']:
                h.button(
                    321,
                    y + 5,
                    111,
                    29,
                    localized_text('menus.crew_dispatch_panel.button.3'),
                    self.act(g.enable_project_auto_crew, row['job_id']),
                    enabled=g._check_open(),
                )
        h.button(0, 469, 215, 38, localized_text('menus.crew_dispatch_panel.button.4'), h.back)
        h.button(
            224,
            469,
            216,
            38,
            localized_text('menus.crew_dispatch_panel.button.5'),
            partial(h.open, 'crew', 1, crew_dispatch_open=False),
        )

    def team_navigation(self, x, y):
        h = self.h
        section = self.section_positions.get('crew', 0)
        current = (
            'administration'
            if h.tab == 'administration'
            else 'sea'
            if section == self.TRIAL_CREW_SECTION
            else 'protection'
            if section == self.PROTECTION_STAFF_SECTION
            else 'technical'
        )
        groups = (
            ('technical', localized_text('team_nav.technical'), partial(self.change_section, 'crew', 0)),
            ('administration', localized_text('team_nav.administration'), partial(h.open, 'administration', 0)),
            ('sea', localized_text('trial_ui.tab'), self.open_trial_crew),
            ('protection', 'Protection', partial(self.change_section, 'crew', self.PROTECTION_STAFF_SECTION)),
        )
        for index, (key, title, destination) in enumerate(groups):
            selected = key == current
            left = x + index * 111
            h.button(left, y, 107, 28, title, destination, 'selected' if selected else 'normal', enabled=not h.modal)
            if selected:
                self.active_tab_rule(left, y + 28, 107)

    def protection_employment_buttons(self, role, x, y, width, height):
        g, h = self.g, self.h
        if role == 'guard':
            count, limit = g.guard_count, 2
            recruit, release = self.act(g.set_guards, count + 1), self.act(g.set_guards, count - 1)
        else:
            count, limit = int(g.safety_expert), 1
            recruit, release = self.act(g.set_safety_expert, True), self.act(g.set_safety_expert, False)
        half = (width - 8) / 2
        hire = h.button(x, y, half, height, 'Hire', recruit, 'primary', g._check_open() and count < limit)
        dismiss = h.button(x + half + 8, y, half, height, 'Dismiss', release, 'danger', g._check_open() and count > 0)
        if count == limit:
            h.explain_button(hire, 'All positions for this role are filled.')
        if not count:
            h.explain_button(dismiss, localized_text('employment_ui.empty'))

    def protection_staff_panel(self):
        g, h = self.g, self.h
        self.heading_row(14, 'Protection staff')
        roles = (
            ('safety', int(g.safety_expert), EXPERT_DAILY_COST, 'Workplace safety', 0),
            ('guard', g.guard_count, GUARD_DAILY_COST, 'Site security', 1),
        )
        for i, (role, count, wage, title, section) in enumerate(roles):
            y = 52 + i * 184
            self.security_staff_portrait(0, y, role)
            h.fit_label(101, y + 6, 335, self.technical_role_name(role), 21, self.foreground_color, True)
            salary = self.format_euros(g.inflated_wage(wage), 2)
            h.fit_label(101, y + 40, 335, f'{count} hired · {salary} per person/day', 15, self.muted_color)
            self.protection_employment_buttons(role, 0, y + 88, 277, 36)
            h.button(285, y + 88, 155, 36, title, partial(h.open, 'security', section), 'nav')
            self.schedule_rule(y + 150)

    def crew_section_tabs(self):
        h = self.h
        selected = self.section_positions.get('crew', 0)
        # Keep all seven destinations one click away, with room for a second
        # line on the longer captions. The roster and its actions start at y=40.
        sections = (
            (60, localized_text('team_nav.roster')),
            (60, localized_text('menus.crew.button.5')),
            (54, localized_text('menus.crew.section.tab_labels.3')),
            (56, localized_text('menus.crew.section.tab_labels.4')),
            (53, localized_text('menus.crew.section.tab_labels.5')),
            (65, localized_text('employment_ui.staff_tab')),
            (68, localized_text('staff.tab')),
        )
        x = 0
        for index, (width, title) in enumerate(sections):
            active = index == selected
            tab = h.button(
                x, 0, width, 36, '', partial(self.change_section, 'crew', index), 'selected' if active else 'normal'
            )
            lines = title.rsplit(' ', 1)
            for row, line in enumerate(lines):
                top = 8 if len(lines) == 1 else 17 * row
                h.centered(
                    x + 2, top, width - 4, line, 14, self.accent_color if active else self.foreground_color, True
                )
            if active:
                self.active_tab_rule(x, 36, width)
            h.explain_button(tab, title)
            x += width + 4
        return selected

    def crew_panel(self):
        g, h = self.g, self.h
        if self.section_positions.get('crew') == self.PROTECTION_STAFF_SECTION:
            self.protection_staff_panel()
            return
        if self.section_positions.get('crew') == self.LABOR_CASE_SECTION:
            self.labor_cases_panel()
            return
        if self.section_positions.get('crew') == self.TRIAL_CREW_SECTION:
            self.shift_choice = None
            if self.trial_role in TRIAL_CREW_ROLES:
                self.trial_role_panel(self.trial_role)
            else:
                self.trial_crew_panel()
            return
        sec = self.crew_section_tabs()
        if sec != 2:
            self.shift_choice = None
        if sec == self.PROJECT_ROSTER_SECTION:
            self.naval_architects_panel()
            return
        if sec == 4:
            self.absence_records()
            return
        if sec == 5:
            self.learning_lab()
            return
        if sec == 3:
            self.wages_panel()
            return
        if sec == 1:
            if self.crew_dispatch_open:
                self.crew_dispatch_panel()
            else:
                self.staff_assignment()
            return
        if sec == 2:
            if self.shift_choice in SHIFTS:
                self.shift_comparison_panel(self.shift_choice)
                return
            self.heading_row(53, localized_text('menus.crew.heading.1'))
            for i, (key, shift) in enumerate(SHIFTS.items()):
                y = 85 + i * 99
                start = CRANE_SHIFT_START
                end_value = start + CRANE_SHIFT_HOURS[key]
                slot_time_text = f'{start:02d}:00–{end_value:02d}:00'
                self.draw_card(
                    0,
                    y,
                    440,
                    86,
                    'v13shift',
                    key,
                    shift['label'],
                    partial(h.open, 'crew', 2, shift_choice=key),
                    g.shift == key,
                    f'{slot_time_text} · {self.numeric_text(100 * shift["factor"])}% output · {self.format_euros(g.inflated_wage(shift["wage"] * SALARY_LEVELS[g.salary_policy]["factor"]), 2)}/person-day',
                    g._check_open(),
                    111,
                )
            self.schedule_rule(390)
            self.display_caption(0, 408, localized_text('menus.crew.text_line.1'), 15, self.muted_color)
            self.display_caption(0, 435, self.format_euros(g.daily_cost(), 2), 28, self.foreground_color, True)
            return
        self.display_caption(0, 48, f'{g.workers} workers', 22, bold_font=True)
        shift = SHIFTS[g.shift]['label']
        daily_pay = self.format_euros(g.wage_per_worker())
        h.fit_label(143, 55, 297, f'{shift} shift · {daily_pay} per worker/day', 13, self.muted_color)
        self.roster_specialist_routes()
        self.heading_row(235, 'Production trades')
        data_columns = (205, 279, 348)
        column_width = 67
        for x, label in zip(data_columns, ('On staff', 'Assigned', 'Available')):
            h.centered(x, 236, column_width, label, 12, self.muted_color, True)
        available_count = g.free_specialists()
        for i, role in enumerate(ROLES):
            y = 254 + 30 * i
            total = g.specialists[role]
            free = available_count[role]
            widget = h.button(0, y, 440, 28, '', partial(self.open_crew_trade, role))
            name = self.crew_trade_panel(role)
            h.art(4, y + 2, 45, 24, 'technical_role', role)
            h.fit_label(57, y + 5, 147, name, 14, self.foreground_color, True)
            for x, value in zip(data_columns, (total, total - free, free)):
                h.centered(x, y + 5, column_width, self.numeric_text(value), 14, self.foreground_color)
            h.explain_button(widget, name)
            self.display_caption(422, y + 3, '›', 16, self.accent_color)
        self.indicator_entry(
            408, localized_text('menus.crew.indicator.1'), g.worker_satisfaction, STRIKE_SATISFACTION_THRESHOLD
        )
        pending = sum(not case['closed'] for case in g.labor_disputes['cases'])
        cases = localized_text('labor.nav')
        h.button(0, 446, 215, 27, localized_text('menus.crew.button.3'), self.open_crew_dispatch)
        h.button(
            225,
            446,
            215,
            27,
            localized_text('menus.crew.button.4'),
            partial(h.open, 'upgrade', selected_upgrade='training'),
        )
        h.button(
            0,
            479,
            215,
            27,
            f'{cases} ({pending})' if pending else cases,
            self.open_labor_cases,
            'gold' if pending else 'normal',
        )
        h.button(225, 479, 215, 27, localized_text('menus.crew.button.7'), h.app.follow_worker)

    def open_labor_cases(self):
        self.h.open('crew', self.LABOR_CASE_SECTION, labor_case_pick=None)

    @staticmethod
    def labor_case_portrait(case):
        group, role = case['group'], case['role']
        if group in ('worker', 'injury'):
            return ('career', (role, case['grade']))
        art = {'admin': 'admin_role', 'trial': 'sea_crew', 'project_specialist': 'project_specialist'}.get(group)
        if art:
            return (art, role)
        role = {'engineering': 'naval_engineer', 'research': 'research_engineer', 'expert': 'safety', 'guard': 'guard'}[
            group
        ]
        return ('technical_role', role)

    @staticmethod
    def labor_case_status(case):
        if case['state'] == 'settled' and case['decided']:
            return localized_text('labor.status.compensated')
        names = {
            'pending': localized_text('labor.status.pending'),
            'remedy': localized_text('labor.status.remedy'),
            'won': localized_text('labor.status.won'),
            'settled': localized_text('labor.status.settled'),
            'reinstated': localized_text('labor.status.reinstated'),
        }
        return names[case['state']]

    def labor_cases_panel(self):
        g, h = self.g, self.h
        self.heading_row(48, localized_text('labor.title'))
        if self.labor_case_pick is not None:
            view = g.labor_case_view(self.labor_case_pick)
            if view is not None:
                self.labor_case_panel(view)
                return
        cases = sorted(g.labor_disputes['cases'], key=lambda case: (bool(case['closed']), -case['closed'], -case['id']))
        active = sum(not case['closed'] for case in cases)
        self.display_caption(
            0, 75, localized_text('labor.summary').format(active=active, total=len(cases)), 17, bold_font=True
        )
        chance = self.numeric_text(100 * g.labor_filing_chance(), 0)
        h.fit_label(228, 77, 212, localized_text('labor.filing').format(chance=chance), 13, self.muted_color)
        if not cases:
            h.label(0, 113, localized_text('labor.empty'), 15, self.muted_color, wrap=438)
        else:
            start = self.draw_pagination('labor_cases', len(cases), 5, y=437) if len(cases) > 5 else 0
            for index, case in enumerate(cases[start : start + 5]):
                y = 106 + index * 62
                open_case = not case['closed']
                target = partial(h.open, 'crew', self.LABOR_CASE_SECTION, labor_case_pick=case['id'])
                widget = h.button(0, y, 440, 53, '', target, 'nav')
                h.art(4, y + 3, 47, 47, *self.labor_case_portrait(case))
                title = f'#{case["id"]} · {g.labor_case_origin(case)}'
                h.fit_label(61, y + 6, 350, title, 15, self.foreground_color, True)
                h.explain_button(widget, title)
                date = case['closed'] or case['hearing']
                line = f'{self.labor_case_status(case)} · Day {date}'
                h.fit_label(61, y + 28, 350, line, 13, self.warning_color if open_case else self.muted_color)
                self.display_caption(419, y + 16, '›', 15, self.accent_color)
        h.button(
            0,
            469,
            215,
            38,
            localized_text('labor.back_team'),
            partial(h.open, 'crew', 0, returning_to_menu=True, labor_case_pick=None),
        )

    def labor_case_panel(self, case):
        g, h = self.g, self.h
        self.project_name(74, f'#{case["id"]} · {case["origin"]}', 21)
        self.display_caption(
            0,
            109,
            self.labor_case_status(case),
            17,
            self.warning_color if not case['closed'] else self.positive_color,
            True,
        )
        dates = localized_text('labor.dates').format(filed=case['filed'], hearing=case['hearing'])
        self.display_caption(0, 139, dates, 13, self.muted_color)
        if case['available'] or case['decided']:
            chance = self.numeric_text(100 * case['chance'], 1)
            self.display_caption(0, 162, localized_text('labor.chance').format(chance=chance), 14, self.muted_color)
        self.schedule_rule(191)
        if case['group'] == 'injury':
            self.injury_case_details(case)
            return
        if case['available']:
            note = (
                localized_text('labor.pending_help')
                if case['state'] == 'pending'
                else localized_text('labor.remedy_help')
            )
            h.label(0, 206, note, 14, self.muted_color, wrap=436)
            choices = case['placements']
            if not choices:
                self.display_caption(0, 269, localized_text('labor.no_position'), 14, self.warning_color)
            start = self.draw_pagination('labor_placements', len(choices), 3, y=411) if len(choices) > 3 else 0
            for index, (key, name) in enumerate(choices[start : start + 3]):
                cost = case['reinstate_cost']
                text = localized_text('labor.return_option').format(job=name, amount=self.format_euros(cost, 2))
                enabled = g.cash >= cost
                button = h.button(
                    0,
                    259 + index * 43,
                    440,
                    35,
                    text,
                    self.act(g.reinstate_labor_case, case['id'], key),
                    'normal',
                    enabled,
                )
                if not enabled:
                    h.explain_button(button, *h._money_for_button(cost))
            cost = case['settle_cost']
            template = (
                localized_text('labor.settle_option')
                if case['state'] == 'pending'
                else localized_text('labor.compensate_option')
            )
            button = h.button(
                225,
                469,
                215,
                38,
                template.format(amount=self.format_euros(cost, 2)),
                self.act(g.settle_labor_case, case['id']),
                'primary',
                g.cash >= cost,
            )
            if g.cash < cost:
                h.explain_button(button, *h._money_for_button(cost))
        elif case['closed']:
            self.display_caption(
                0,
                211,
                localized_text('labor.outcome').format(day=case['closed'], amount=self.format_euros(case['paid'], 2)),
                15,
                self.muted_color,
            )
        back = localized_text('labor.wait') if case['state'] == 'pending' else localized_text('labor.back_cases')
        h.button(0, 469, 215, 38, back, h.back)

    def injury_case_details(self, case):
        g, h = self.g, self.h
        injury = case['injury']
        severity = {
            'minor': localized_text('injury.minor'),
            'moderate': localized_text('injury.moderate'),
            'serious': localized_text('injury.serious'),
        }[injury['severity']]
        details = localized_text('injury.details').format(severity=severity, shifts=injury['recovery_shifts'])
        h.fit_label(0, 206, 440, details, 15, self.foreground_color)
        evidence = localized_text('injury.evidence').format(
            policy=POLICY_LABELS['safety'][injury['safety']], score=self.numeric_text(injury['safety_score'], 1)
        )
        h.fit_label(0, 237, 440, evidence, 14, self.muted_color)
        if case['available']:
            self.display_caption(
                0,
                279,
                localized_text('injury.award').format(amount=self.format_euros(case['award'], 2)),
                17,
                self.warning_color,
                True,
            )
            h.label(0, 311, localized_text('injury.hearing_help'), 14, self.muted_color, wrap=436)
            cost = case['settle_cost']
            settle = h.button(
                225,
                469,
                215,
                38,
                localized_text('labor.settle_option').format(amount=self.format_euros(cost, 2)),
                self.act(g.settle_labor_case, case['id']),
                'primary',
                g.cash >= cost,
            )
            if g.cash < cost:
                h.explain_button(settle, *h._money_for_button(cost))
        elif case['closed']:
            self.display_caption(
                0,
                279,
                localized_text('labor.outcome').format(day=case['closed'], amount=self.format_euros(case['paid'], 2)),
                15,
                self.muted_color,
            )
        h.button(
            0,
            469,
            215,
            38,
            localized_text('labor.back_cases'),
            partial(h.open, 'crew', self.LABOR_CASE_SECTION, returning_to_menu=True, labor_case_pick=None),
        )

    def staff_assignment(self):
        g, h = self.g, self.h
        active_jobs = [j for j in g.jobs if j['status'] == 'active']
        selected = g._job(self.staff_job_id)
        if selected and selected not in active_jobs:
            # Keep the ship the player opened, even if its production phase has just ended.
            active_jobs.insert(0, selected)
        j = self.project_picker(
            53, 'staff_job_id', active_jobs, localized_text('menus.crew_assignment.j.project_picker.1')
        )
        if not j:
            h.button(
                0,
                149,
                222,
                37,
                localized_text('menus.crew_assignment.button.1'),
                partial(h.open, 'contracts'),
                'primary',
            )
            return
        self.heading_row(150, localized_text('menus.crew_assignment.heading.1'))
        self.trade_buttons(180)
        role = self.category_pick
        available_count = g.free_specialists()[role]
        item_count = j['crew'][role]
        h.art(0, 230, 72, 67, 'technical_role', role)
        h.fit_label(
            83, 238, 355, f'{self.crew_trade_panel(role)} · {item_count} on project', 19, self.foreground_color, True
        )
        priority = lowercase(self.crew_trade_panel(g.preferred_role(j)))
        h.fit_label(
            83, 271, 355, f'{available_count} available · This stage prioritizes {priority}.', 15, self.muted_color
        )
        can_assign = j['status'] == 'active' and g._check_open()
        remove = h.button(
            0,
            316,
            212,
            36,
            localized_text('menus.crew_assignment.button.2'),
            self.act(g.assign_specialist, j['id'], role, -1),
            enabled=can_assign and item_count > 0,
        )
        add = h.button(
            220,
            316,
            220,
            36,
            localized_text('menus.crew_assignment.button.3'),
            self.act(g.assign_specialist, j['id'], role, 1),
            'primary',
            can_assign and available_count > 0,
        )
        if j['status'] != 'active':
            for button in (add, remove):
                h.explain_button(button, 'Production staffing is closed for this project.')
        else:
            if not available_count:
                h.explain_button(
                    add, 'Hire a worker or release one from another project.', partial(self.open_crew_trade, role)
                )
            if not item_count:
                h.explain_button(remove, 'No worker in this trade is assigned to this project.')
        reason = g.project_hire_reason(j['id'], 'trade', role)
        hire = h.button(
            0,
            373,
            215,
            37,
            'Hire & assign · ' + self.format_euros(CAREER_TIERS['specialist']['cost']),
            self.act(g.hire_for_project, j['id'], 'trade', role),
            'primary',
            not reason,
        )
        if reason:
            h.explain_button(hire, reason)
        h.button(224, 373, 216, 37, localized_text('employment_ui.staff_menu'), partial(self.open_crew_trade, role))
        h.button(0, 419, 440, 33, localized_text('menus.crew_assignment.button.5'), self.open_crew_dispatch)
        h.button(
            0, 468, 440, 39, localized_text('menus.crew_assignment.button.6'), partial(self.open_harbor_operations, 1)
        )

    @staticmethod
    def crew_trade_panel(role):
        return ROLES[role]['label']

    def trade_buttons(self, y):
        names = [(role, self.crew_trade_panel(role)) for role in ROLES]
        relative_weights = [max(6, len(name)) for _, name in names]
        available_quantity = 440 - 6 * (len(names) - 1)
        sum_total = sum(relative_weights)
        x = 0
        for (role, name), weight in zip(names, relative_weights):
            width = available_quantity * (0.35 / len(names) + 0.65 * weight / sum_total)
            self.h.button(
                x,
                y,
                round(width),
                34,
                name,
                partial(self.select_list_item, 'category_pick', role),
                'selected' if self.category_pick == role else 'normal',
            )
            x += width + 6

    def open_crew_shifts(self):
        self.h.open('crew', 2, shift_choice=None)

    def wages_panel(self):
        g, h = self.g, self.h
        union = g.workers_union
        if union['notice_day']:
            self.union_panel()
            return
        self.heading_row(51, localized_text('menus.wages.heading.1'))
        badges = {
            'reduced': ('#E7CCC8', p.DANGER),
            'normal': (p.RAISED, p.TEXT),
            'improved': ('#CBDCCD', p.SUCCESS),
            'premium': (p.SELECTED, p.ACCENT),
        }
        for index, (key, spec) in enumerate(SALARY_LEVELS.items()):
            y = 78 + index * 48
            amount = g.inflated_wage(SHIFTS[g.shift]['wage'] * spec['factor'])
            h.rect(0, y, 440, 42, self.background_color)
            h.button(
                0,
                y,
                218,
                42,
                spec['label'],
                self.act(g.set_salary, key),
                'selected' if g.salary_policy == key else 'normal',
                g._check_open() and g.salary_agreement_allows(key),
            )
            background, ink = badges[key]
            h.rect(8, y + 6, 32, 30, background)
            h.icon('salary-' + key, 13, y + 10, ink, 22)
            h.fit_label(
                232,
                y + 4,
                203,
                self.format_euros(amount) + localized_text('menus.wages.text_line.1'),
                16,
                self.foreground_color,
                True,
            )
            self.display_caption(
                232, y + 24, f'{self.numeric_text(spec["factor"] * 100)}% of base pay', 12, self.muted_color
            )
        self.schedule_rule(279)
        self.indicator_entry(
            295, localized_text('menus.wages.indicator.1'), g.worker_satisfaction, STRIKE_SATISFACTION_THRESHOLD
        )
        self.display_caption(
            0, 346, f'Strike risk this shift {self.numeric_text(g.strike_risk(), 1)}%', 14, self.warning_color
        )
        payroll = f'Daily payroll {self.format_euros(g.payroll_daily())}'
        if g.admin_payroll_daily():
            payroll += ' · ' + localized_text('admin.payroll.breakdown').format(
                cost=self.format_euros(g.admin_payroll_daily())
            )
        label = h.label(0, 375, payroll, 16, self.foreground_color, True)
        label.setScale(min(16, 437 / max(1, label.node().getWidth())))
        view = g.payroll_inflation_view()
        upcoming = localized_text('economy.next_raise').format(
            day=view['next_day'], rate=self.numeric_text(100 * view['next_rate'], 2)
        )
        h.fit_label(0, 444, 440, upcoming, 12, self.muted_color)
        if g.strike:
            self.display_caption(
                0, 409, f'Strike started on day {g.strike_since}. Production is suspended.', 14, self.coral, True
            )
            h.button(
                0,
                466,
                440,
                39,
                localized_text('menus.wages.button.1') + self.format_euros(g.settlement_cost()),
                self.act(g.settle_strike),
                'primary',
                g._check_open() and g.salary_policy != 'reduced' and g.cash >= g.settlement_cost(),
            )
        else:
            if g.day <= union['deal_until']:
                agreement = SALARY_LEVELS[union['deal_policy']]['label']
                text = localized_text('union.deal_status').format(day=union['deal_until'], policy=agreement)
                h.label(0, 401, text, 14, self.muted_color, wrap=430)
            elif union['cut_day']:
                organization = localized_text('union.cut_status').format(support=self.numeric_text(union['support'], 0))
                self.display_caption(
                    0,
                    402,
                    organization,
                    14,
                    self.warning_color if union['warning_day'] else self.foreground_color,
                    True,
                )
                reminder = localized_text('union.cut_hint').format(score=STRIKE_SATISFACTION_THRESHOLD)
                h.fit_label(0, 423, 440, reminder, 12, self.muted_color)
            else:
                text = localized_text('union.risk_hint').format(score=STRIKE_SATISFACTION_THRESHOLD)
                h.label(0, 402, text, 14, self.muted_color, wrap=430)
            h.button(0, 466, 214, 39, localized_text('menus.wages.button.2'), h.app.follow_worker)
            h.button(
                226,
                466,
                214,
                39,
                localized_text('campus.workers'),
                partial(h.open, 'facilities', 6, support_choice='cafe'),
            )

    def union_panel(self):
        g, h = self.g, self.h
        union = g.workers_union
        self.display_caption(0, 53, localized_text('union.title'), 23, bold_font=True)
        self.indicator_entry(94, localized_text('union.support'), union['support'], UNION_BARGAINING_SUPPORT)
        current = SALARY_LEVELS[g.salary_policy]['label']
        satisfaction = int(g.worker_satisfaction)
        self.display_caption(
            0, 135, localized_text('union.current').format(policy=current, score=satisfaction), 14, self.muted_color
        )
        if g.strike:
            status = localized_text('union.strike_status').format(day=g.strike_since)
        else:
            status = localized_text('union.deadline').format(day=union['deadline'])
        h.label(0, 159, status, 15, self.coral if g.strike else self.warning_color, True, wrap=430)
        for index, option in enumerate(g.union_bargaining_options()):
            y = 212 + index * 106
            direct = option['choice'] == 'full'
            title = localized_text('union.full') if direct else localized_text('union.counter')
            policy = SALARY_LEVELS[option['policy']]['label']
            terms = localized_text('union.terms').format(policy=policy, days=option['duration'])
            payment = localized_text('union.payment').format(
                shifts=option['shifts'], cost=self.format_euros(option['cost'], 2)
            )
            if not option['willing']:
                payment = localized_text('union.counter_rejected')
            h.rect(0, y, 440, 95, self.background_color)
            h.fit_label(10, y + 8, 420, title, 17, self.foreground_color, True)
            h.fit_label(10, y + 33, 420, terms, 14, self.muted_color)
            h.fit_label(
                10, y + 60, 251, payment, 13, self.warning_color if not option['enabled'] else self.foreground_color
            )
            button = localized_text('union.accept') if direct else localized_text('union.submit_counter')
            h.button(
                266,
                y + 53,
                164,
                32,
                button,
                self.act(g.sign_union_agreement, option['choice']),
                'primary' if direct else 'normal',
                option['enabled'],
            )
        help_text = localized_text('union.strike_help') if g.strike else localized_text('union.deadline_help')
        h.label(0, 425, help_text, 13, self.muted_color, wrap=433)
        h.button(0, 466, 214, 39, localized_text('union.finance'), partial(h.open, 'finance', 0))
        h.button(226, 466, 214, 39, localized_text('union.wait'), h.next_day, 'normal', g._check_open())

    def show_wages(self):
        self.h.open('crew', 3)

    def absence_records(self):
        g, h = self.g, self.h
        self.heading_row(49, localized_text('menus.absences.heading.1'))
        self.trade_buttons(77)
        role = self.category_pick
        absent_crew = sorted(
            (a for a in g.absences if a['role'] == role and a['end'] >= g.day), key=lambda a: (a['start'], a['end'])
        )
        temporary_hires = [t for t in g.temporary_staff if t['role'] == role and t['end'] >= g.day]
        h.art(0, 130, 100, 72, 'technical_role', role)
        self.display_caption(114, 135, self.crew_trade_panel(role), 20, bold_font=True)
        self.display_caption(
            114, 166, f'{len(absent_crew)} absent  ·   {len(temporary_hires)} temporary', 14, self.muted_color
        )
        if absent_crew:
            a = absent_crew[0]
            if a['kind'] == 'injury':
                title = localized_text('clinic.absence.name')
            elif a['kind'] == 'leave':
                title = localized_text('menus.absences.title.1')
            else:
                title = localized_text('menus.absences.title.2')
            self.display_caption(0, 219, f'{title} · Days {a["start"]}–{a["end"]}', 15, self.warning_color)
        else:
            self.display_caption(0, 219, localized_text('menus.absences.text_line.1'), 15, self.muted_color)
        if temporary_hires:
            t = min(temporary_hires, key=lambda x: x['end'])
            self.display_caption(
                0, 248, f'Temporary worker hired · Days {t["start"]}–{t["end"]}', 15, self.positive_color
            )
        leave = g.crew_attendance_terms(role)
        cover = g.crew_attendance_terms(role, temporary=True)
        leave_title = localized_text('menus.absences.button.1').format(shifts=leave['shifts'])
        cover_title = localized_text('menus.absences.button.2').format(cost=cover['cost'])
        h.button(
            0,
            284,
            212,
            37,
            leave_title,
            self.act(g.plan_leave, role),
            enabled=not leave['reason'],
            disabled_help=(leave['reason'], None),
        )
        h.button(
            220,
            284,
            220,
            37,
            cover_title,
            self.act(g.hire_temporary, role),
            enabled=not cover['reason'],
            disabled_help=(cover['reason'], None),
        )
        enabled = g.backup_roles[role]
        h.button(
            0,
            337,
            440,
            37,
            localized_text('menus.absences.button.3') if enabled else localized_text('menus.absences.button.4'),
            self.act(g.set_backup, role, not enabled),
            'selected' if enabled else 'normal',
            g._check_open(),
        )
        h.label(0, 391, localized_text('menus.absences.label.1'), 14, self.muted_color, wrap=432)
        h.button(
            0,
            467,
            440,
            39,
            localized_text('menus.absences.button.5'),
            partial(self.open_yard_menu, 'facilities', 4),
            'primary',
        )
