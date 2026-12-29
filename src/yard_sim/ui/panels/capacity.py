"""Capacity screens and player actions."""

from functools import partial

from panda3d.core import TextNode

from yard_sim.catalogs.facilities import (
    FLAGSHIP_BUILD_TYPE,
    FLAGSHIP_RESEARCH_LEVEL,
    MEGA_YARD,
    YARD_CAPACITY_LABELS,
    YARD_CAPACITY_TIERS,
    YARD_GROWTH_GOALS,
)
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p


class CapacityMenu:
    def open_berth_expansion(self):
        self.h.open('facilities', self.CAPACITY_SECTION, show_mega_yard=False, capacity_focus='dock')

    def investment_requirements(self, rows, y, *, spacing=32):
        g, h = self.g, self.h
        labels = {
            'crane': localized_text('growth_ui.req_crane'),
            'berths': localized_text('growth_ui.req_berths'),
            'day': localized_text('growth_ui.req_day'),
            'deliveries': localized_text('growth_ui.req_deliveries'),
            'reputation': localized_text('growth_ui.req_reputation'),
            'dock': localized_text('growth_ui.req_dock'),
            'research': localized_text('growth_ui.req_research'),
            'cash': localized_text('growth_ui.req_cash'),
        }
        destinations = {
            'crane': (localized_text('growth_ui.open_crane'), partial(h.open, 'upgrade', selected_upgrade='crane')),
            'berths': (
                localized_text('growth_ui.open_berths'),
                partial(h.open, 'facilities', 1, selected_berth=min(g.bays, 3)),
            ),
            'dock': (localized_text('growth_ui.open_dock'), self.open_berth_expansion),
            'research': (localized_text('growth_ui.open_research'), self.open_research_building),
            'cash': (localized_text('growth_ui.open_finance'), h.open_finances),
        }
        for index, (key, current, required) in enumerate(rows):
            top = y + spacing * index
            done = current >= required
            h.rect(0, top, 440, spacing - 3, self.background_color)
            self.display_caption(
                6, top + 5, '✓' if done else '–', 14, self.positive_color if done else self.warning_color, True
            )
            cash = key == 'cash'
            label_width, value_x, value_width = (74, 101, 195) if cash else (143, 174, 124)
            h.fit_label(24, top + 6, label_width, labels[key], 14, self.foreground_color, True)
            number = self.format_euros if cash else self.numeric_text
            h.fit_label(
                value_x,
                top + 6,
                value_width,
                f'{number(current)} / {number(required)}',
                13,
                self.positive_color if done else self.warning_color,
                minimum=10,
            )
            if not done and key in destinations:
                h.button(304, top + 2, 132, spacing - 7, *destinations[key])

    @staticmethod
    def _crane_slot_text(crane, start, end):
        return localized_text('crane.slot').format(crane=crane, start=start, end=end)

    def open_growth_goal(self, goal=None):
        goal = goal or self.g.growth_goal or self.growth_view
        self.h.open('facilities', self.GROWTH_SECTION, growth_view=goal)

    def growth_requirement_caption(self, key, goal):
        if key == 'dock' and (goal == 'drydock' or self.g.mega_required(goal)):
            return localized_text('growth_ui.req_dock')
        if key in YARD_CAPACITY_LABELS:
            return YARD_CAPACITY_LABELS[key]
        return {
            'day': localized_text('growth_ui.req_day'),
            'deliveries': localized_text('growth_ui.req_deliveries'),
            'reputation': localized_text('growth_ui.req_reputation'),
            'berths': localized_text('growth_ui.req_berths'),
            'research': localized_text('growth_ui.req_research'),
            'cash': localized_text('growth.dry_budget'),
            'drydock': localized_text('growth.drydock'),
            'delivery': localized_text('growth.deliver'),
        }[key]

    def growth_requirement_value(self, key, current, target):
        if key == 'drydock':
            if current:
                return localized_text('mega.ready')
            if self.g.mega_dry_dock:
                return localized_text('growth.opens').format(day=self.g.mega_dry_dock['ready_day'])
            return localized_text('growth.unbuilt')
        if key == 'delivery':
            return localized_text('growth.done') if current else localized_text('growth.delivery_pending')
        amount = self.format_euros if key == 'cash' else self.numeric_text
        return f'{amount(current)} / {amount(target)}'

    def growth_next_action(self, plan):
        g, h = self.g, self.h
        key, goal = plan['next_step'], plan['goal']
        if key in YARD_CAPACITY_TIERS:
            return partial(self.open_capacity_preview, key, g.yard_capacity_levels[key] + 1)
        if key == 'berths':
            return partial(h.open, 'facilities', 1, selected_berth=min(g.bays, 3))
        if key == 'research':
            return self.open_research_building
        if key == 'cash':
            return h.open_finances
        if key == 'drydock':
            return self.open_mega_yard
        if key == 'day':
            return partial(h.open, 'calendar', 0, calendar_first_day=None, calendar_day_pick=None, calendar_page_pick=0)
        if key == 'delivery':
            job = next((job for job in g.jobs if job['type'] == goal and not job.get('refit')), None)
            if job is not None:
                return partial(self.open_project_card, job['id'])
            offer = next(
                (
                    row
                    for row in g.ordered_offers()
                    if row['type'] == goal and not row.get('refit') and row['expires'] >= g.day
                ),
                None,
            )
            return partial(self.open_offer_details, offer['id'] if offer else None)
        if key in ('deliveries', 'reputation'):
            return self.open_offer_details
        return None

    def growth_next_text(self, plan):
        key = plan['next_step']
        if key is None:
            return localized_text('growth.done')
        if key == 'drydock' and self.g.mega_dry_dock:
            return localized_text('growth.opens').format(day=self.g.mega_dry_dock['ready_day'])
        return localized_text('growth.step').format(label=self.growth_requirement_caption(key, plan['goal']))

    def growth_today_banner(self, y, show_guide):
        g, h = self.g, self.h
        plan = g.yard_growth_progress(g.growth_goal)
        h.rect(0, y, 440, 38, self.background_color)
        title = localized_text('growth.today_name').format(goal=plan['name'])
        detail = self.growth_next_text(plan)
        width = 186 if show_guide else 221
        h.fit_label(8, y + 2, width, title, 13, self.foreground_color, True, minimum=10)
        h.fit_label(8, y + 19, width, detail, 12, self.muted_color, minimum=10)
        view_x, next_x = (201, 281) if show_guide else (237, 317)
        view = h.button(view_x, y + 6, 74, 26, localized_text('growth.view'), self.open_growth_goal)
        h.explain_button(view, f'{title} · {detail}')
        if action := self.growth_next_action(plan):
            h.button(next_x, y + 6, 94 if show_guide else 116, 26, localized_text('growth.next'), action)
        else:
            h.fit_label(next_x, y + 11, 89, localized_text('growth.done'), 12, self.positive_color, True)
        if show_guide:
            h.button(381, y + 6, 52, 26, localized_text('growth.guide'), partial(h.open, 'guide'))

    def growth_goal_panel(self):
        g, h = self.g, self.h
        goal = self.growth_view
        plan = g.yard_growth_progress(goal)
        names = (localized_text('growth.yacht28'), localized_text('growth.drydock'), localized_text('growth.yacht35'))
        for index, (choice, caption) in enumerate(zip(YARD_GROWTH_GOALS, names)):
            h.button(
                148 * index,
                46,
                144,
                31,
                caption,
                partial(self.open_growth_goal, choice),
                'selected' if choice == goal else 'normal',
            )
        art = ('facility_art', 'growth-goals')
        preview = h.button(0, 88, 85, 56, '', partial(h.enlarge, *art))
        h.art(1, 89, 83, 54, *art)
        h.explain_button(preview, localized_text('growth.open'))
        h.fit_label(96, 95, 342, plan['name'], 23, self.foreground_color, True)
        count = len(plan['rows'])
        caption = (
            localized_text('growth.done')
            if plan['complete']
            else localized_text('growth.progress').format(done=plan['done'], total=count)
        )
        h.fit_label(96, 128, 223, caption, 14, self.muted_color)
        if g.growth_goal == goal:
            h.fit_label(327, 129, 111, localized_text('growth.pinned'), 12, self.accent_color, True)
        h.bar(0, 152, 440, 5, plan['done'] / count, self.accent_color)
        for index, (key, current, target) in enumerate(plan['rows']):
            top = 175 + index * 30
            done = current >= target
            h.rect(0, top, 440, 27, self.background_color)
            self.display_caption(
                8, top + 5, '✓' if done else '–', 14, self.positive_color if done else self.warning_color, True
            )
            h.fit_label(27, top + 5, 191, self.growth_requirement_caption(key, goal), 14, self.foreground_color)
            value = self.growth_requirement_value(key, current, target)
            h.fit_label(223, top + 5, 209, value, 14, self.positive_color if done else self.warning_color)
        pin_label = localized_text('growth.unpin') if g.growth_goal == goal else localized_text('growth.pin')
        h.button(0, 469, 216, 38, pin_label, self.act(g.set_growth_goal, None if g.growth_goal == goal else goal))
        if action := self.growth_next_action(plan):
            h.button(224, 469, 216, 38, localized_text('growth.next'), action, 'primary')

    def open_capacity_preview(self, key, target):
        self.h.app.auto = False
        self.h.open(
            'facilities',
            self.CAPACITY_PREVIEW_SECTION,
            capacity_preview=(key, target),
            on_open=partial(self.page_positions.pop, 'growth_vessels', None),
        )

    def capacity_preview_panel(self):
        g, h = self.g, self.h
        key, target = self.capacity_preview
        drydock = key == 'drydock'
        kind, site_key = ('dry_dock', None) if drydock else ('capacity', key)
        site = g.facility_construction_site(kind, site_key)
        if site and site['level'] == target:
            title = localized_text('construction.site_level').format(name=site['name'], level=site['level'])
            h.fit_label(0, 59, 440, title, 22, self.foreground_color, True)
            self.facility_construction_progress(site, 0, 103, 440)
            h.button(
                0,
                151,
                214,
                38,
                localized_text('construction.view_site'),
                partial(h.app.focus_construction_site, kind, site_key),
                'primary',
            )
            h.button(
                226,
                151,
                214,
                38,
                localized_text('construction.title'),
                partial(self.open_construction_site, kind, site_key),
            )
            h.button(0, 469, 146, 38, localized_text('crane.back'), h.back)
            return
        plan = g.yard_capacity_investment(key, target)
        if plan is None:
            h.label(0, 60, localized_text('growth.investment_changed'), 16, self.muted_color, wrap=430)
            h.button(0, 469, 146, 38, localized_text('crane.back'), h.back)
            return
        name = localized_text('growth.drydock') if drydock else YARD_CAPACITY_LABELS[key]
        h.fit_label(0, 49, 440, name, 22, self.foreground_color, True)
        for index, (label, level) in enumerate(
            ((localized_text('growth.current'), plan['current']), (localized_text('growth.projected'), target))
        ):
            x = index * 224
            h.rect(x, 85, 216, 65, self.background_color)
            h.fit_label(x + 10, 93, 196, label, 12, self.muted_color, True)
            if drydock:
                value = self.yard_dimensions_text(MEGA_YARD) if index else localized_text('growth.unbuilt')
            else:
                value = self.yard_dimensions_text(YARD_CAPACITY_TIERS[key][level])
            h.fit_label(
                x + 10, 116, 196, value, 15, self.positive_color if index else self.foreground_color, True, minimum=11
            )
        price = self.format_euros(plan['cost'])
        h.fit_label(0, 163, 219, localized_text('growth.cost').format(cash=price), 15, self.foreground_color, True)
        h.fit_label(
            218,
            163,
            222,
            localized_text('growth.after_cash').format(cash=self.format_euros(plan['cash_after'])),
            15,
            self.coral if plan['cash_after'] < 0 else self.positive_color,
            True,
            minimum=11,
        )
        days = (
            localized_text('growth.immediate')
            if not plan['days']
            else localized_text('growth.days').format(days=plan['days'])
        )
        h.fit_label(0, 190, 440, days, 14, self.muted_color)
        if g.growth_goal:
            goal = g.yard_growth_progress(g.growth_goal)
            needed = next(
                (required for name, current, required in goal['rows'] if name == key and current < required), None
            )
            if needed is not None:
                note = localized_text('growth.helps_goal').format(goal=goal['name'])
                h.fit_label(0, 216, 440, note, 13, self.positive_color, True)
        requirements = plan['requirements']
        if requirements:
            description = localized_text('growth.blocked').format(reason=requirements[0])
            if len(requirements) > 1:
                description += localized_text('growth.more_requirements').format(count=len(requirements) - 1)
            h.fit_label(0, 241, 440, description, 13, self.warning_color, True)
        elif plan['cash_after'] < 0:
            h.fit_label(0, 241, 440, self.investment_cash_text(plan['cost']), 13, self.warning_color, True)
        self.heading_row(267, localized_text('growth.boats'))
        boats = plan['boats']
        if boats:
            summary = localized_text('growth.boat_counts').format(
                open=plan['unlocked'], partial=len(boats) - plan['unlocked']
            )
            h.fit_label(0, 288, 440, summary, 13, self.muted_color)
            start = self.draw_pagination('growth_vessels', len(boats), 3, 425) if len(boats) > 3 else 0
            for index, (kind, reason) in enumerate(boats[start : start + 3]):
                top = 309 + index * 37
                h.rect(0, top, 440, 34, self.background_color)
                h.fit_label(8, top + 2, 420, BOAT_TYPES[kind]['name'], 13, self.foreground_color, True)
                text = reason or localized_text('growth.boat_unlocked')
                h.fit_label(
                    8, top + 17, 420, text, 11, self.warning_color if reason else self.positive_color, minimum=9
                )
        else:
            h.fit_label(0, 293, 440, localized_text('growth.no_boats'), 14, self.muted_color)
        h.button(0, 469, 146, 38, localized_text('crane.back'), h.back)
        if not drydock and target > plan['current'] + 1:
            next_level = plan['current'] + 1
            caption = localized_text('growth.inspect_stage').format(stage=next_level)
            h.button(153, 469, 287, 38, caption, partial(self.open_capacity_preview, key, next_level), 'primary')
        else:
            action = self.act(g.order_dry_dock) if drydock else self.act(g.buy_yard_capacity, key)
            h.button(
                153, 469, 287, 38, localized_text('growth.buy').format(cash=price), action, 'primary', plan['can_buy']
            )

    def yard_capacity_panel(self):
        g, h = self.g, self.h
        self.heading_row(51, localized_text('menus.yard_capacity.heading.1'))
        h.button(290, 46, 150, 24, localized_text('growth.open'), self.open_growth_goal)
        h.label(0, 72, localized_text('mega.regular_capacity'), 14, self.muted_color, wrap=440)
        for i, (key, stages) in enumerate(YARD_CAPACITY_TIERS.items()):
            y = 111 + i * 101
            level = g.yard_capacity_levels[key]
            focused = key == self.capacity_focus
            h.rect(0, y, 440, 97, p.SELECTED if focused else self.background_color)
            if focused:
                h.rect(0, y, 3, 97, self.accent_color)
            h.art(7, y + 7, 76, 83, 'facility_art', self.CAPACITY_ART[key])
            size_width = 186 if key == 'dock' else 152
            title_width = 428 - size_width - 100
            h.fit_label(92, y + 9, title_width, YARD_CAPACITY_LABELS[key], 17, self.foreground_color, True)
            h.fit_label(
                428,
                y + 10,
                size_width,
                self.yard_dimensions_text(stages[level]),
                14,
                self.foreground_color,
                True,
                minimum=10,
            ).node().setAlign(TextNode.ARight)
            site = g.facility_construction_site('capacity', key)
            for stage in (1, 2):
                spec = stages[stage]
                yy = y + 30 + (stage - 1) * 34
                already_purchased = stage <= level
                if site and site['level'] == stage:
                    h.fit_label(
                        92,
                        yy + 1,
                        216,
                        f'Stage {stage} · {self.yard_dimensions_text(spec)}',
                        13,
                        self.foreground_color,
                        minimum=10,
                    )
                    h.fit_label(
                        92, yy + 17, 216, self.facility_construction_caption(site), 11, self.positive_color, minimum=9
                    )
                    h.button(
                        318,
                        yy,
                        111,
                        30,
                        localized_text('construction.view_site'),
                        partial(h.app.focus_construction_site, 'capacity', key),
                    )
                    continue
                requirement = ''
                if stage > level + 1:
                    requirement = localized_text('menus.yard_capacity.explain_button.format.1').format(level=level + 1)
                elif not already_purchased and g.cash < spec['cost']:
                    requirement = self.investment_cash_text(spec['cost'])
                h.fit_label(
                    92,
                    yy + (1 if requirement else 6),
                    216,
                    f'Stage {stage} · {self.yard_dimensions_text(spec)}',
                    13,
                    self.muted_color,
                    minimum=10,
                )
                if requirement:
                    h.fit_label(92, yy + 17, 216, requirement, 11, self.warning_color, minimum=10)
                heading_text = (
                    localized_text('menus.yard_capacity.title.1')
                    if already_purchased
                    else self.format_euros(spec['cost'])
                )
                widget = h.button(
                    318,
                    yy,
                    111,
                    30,
                    heading_text,
                    partial(self.open_capacity_preview, key, stage),
                    'primary' if stage == level + 1 else 'normal',
                    not already_purchased,
                )
                if already_purchased:
                    h.explain_button(widget, localized_text('menus.yard_capacity.explain_button.1'))
                else:
                    note = localized_text('growth.inspect')
                    h.explain_button(widget, f'{note} · {requirement}' if requirement else note)

        shortcuts = (
            (
                localized_text('menus.facilities.section.tab_labels.2'),
                partial(self.change_section, 'facilities', 1),
                ('v13dock', self.selected_berth),
            ),
            (
                localized_text('mega.crane'),
                partial(h.open, 'upgrade', selected_upgrade='crane'),
                ('operation', 'crane'),
            ),
            (
                localized_text('breakwater_ui.title'),
                self.open_breakwater,
                self.breakwater_art(max(1, g.breakwater_level)),
            ),
            (localized_text('growth_ui.land_dry_dock'), self.open_mega_yard, ('facility_art', 'drydock')),
        )
        for i, (title, action, art) in enumerate(shortcuts):
            x, y = (224 if i % 2 else 0), (469 if i >= 2 else 422)
            h.button(x, y, 440 - x if x else 215, 38, title, action, 'primary' if i == 3 else 'normal')
            h.art(x + 4, y + 3, 50, 32, *art)

    def open_mega_yard(self):
        self.h.open('facilities', self.CAPACITY_SECTION, show_mega_yard=True)

    def mega_yard_panel(self):
        g, h = self.g, self.h
        spec = MEGA_YARD
        self.heading_row(51, localized_text('mega.title'))
        h.label(
            0,
            77,
            localized_text('mega.description').format(minimum=spec['min_length'], maximum=spec['length']),
            14,
            self.muted_color,
            wrap=254,
        )
        h.art(272, 50, 168, 85, 'facility_art', 'drydock')
        self.schedule_rule(143)
        state = g.mega_dry_dock
        if state is None:
            self.display_caption(
                0,
                155,
                localized_text('mega.cost').format(cost=self.format_euros(spec['cost']), days=spec['build_days']),
                17,
                self.warning_color,
                True,
            )
            requirements = g.mega_requirements()
            heading = 'mega.requirements' if requirements or g.cash < spec['cost'] else 'mega.eligible'
            h.fit_label(0, 197, 165, localized_text(heading), 13, self.foreground_color, True)
            h.fit_label(173, 198, 121, localized_text('growth_ui.current_target'), 12, self.muted_color)
            rows = (*g.mega_requirement_status(), ('cash', g.cash, spec['cost']))
            self.investment_requirements(rows, 220)
            note = localized_text('growth_ui.flagship_note').format(level=FLAGSHIP_RESEARCH_LEVEL)
            h.fit_label(0, 448, 440, note, 13, self.muted_color)
            h.button(
                177,
                469,
                263,
                38,
                localized_text('growth.inspect'),
                partial(self.open_capacity_preview, 'drydock', 1),
                'primary',
            )
        elif g.dry_dock_ready:
            self.display_caption(0, 155, localized_text('mega.ready'), 19, self.positive_color, True)
            self.display_caption(0, 181, localized_text('dry.site_dry'), 13, self.muted_color)
            project = next((job for job in g.jobs if job['location'] == 'drydock'), None)
            if project:
                self.project_name(205, project['name'], 19)
                if g.mega_float_out_pending(project):
                    plan = g.mega_float_out_plan(project)
                    h.label(0, 242, g.mega_float_out_text(plan), 15, self.warning_color, wrap=435)
                h.button(
                    177,
                    469,
                    263,
                    38,
                    localized_text('mega.project'),
                    partial(self.open_project_card, project['id']),
                    'primary',
                )
            else:
                self.display_caption(0, 205, localized_text('mega.open_slot'), 16, self.muted_color)
                h.button(
                    177,
                    469,
                    263,
                    38,
                    localized_text('mega.contracts'),
                    partial(self.change_section, 'contracts', 0),
                    'primary',
                )
            if research := g.flagship_research_requirement(FLAGSHIP_BUILD_TYPE):
                h.label(0, 324, research, 14, self.warning_color, wrap=277)
                h.button(289, 323, 151, 33, localized_text('growth_ui.open_research'), self.open_research_building)
        else:
            remaining = state['ready_day'] - g.day
            progress = 1 - remaining / spec['build_days']
            self.display_caption(0, 155, localized_text('mega.ordered'), 19, self.warning_color, True)
            self.display_caption(
                0,
                205,
                localized_text('mega.build_progress').format(day=state['ready_day'], remaining=remaining),
                15,
                self.muted_color,
            )
            h.bar(0, 241, 440, 8, progress, self.accent_color)
        h.button(0, 469, 168, 38, localized_text('crane.back'), h.back)

    def yard_dimensions_text(self, spec):
        def measure_value(key):
            n = spec[key]
            return self.numeric_text(n, int(n % 1 != 0))

        if 'launch_mass_t' in spec:
            return f'{measure_value("launch_mass_t")} t · {measure_value("beam")} m'
        measurements = f'{measure_value("length")} × {measure_value("beam")} m'
        if 'draft' in spec:
            measurements += f' · {measure_value("draft")} m draft'
        return measurements

    def berth_count(self):
        g, h = self.g, self.h
        self.display_caption(0, 57, f'{g.bays} active berths', 23, bold_font=True)
        self.display_caption(0, 93, self.yard_dimensions_text(g.yard_capacity('dock')), 15, self.muted_color)
        h.button(
            235,
            84,
            205,
            33,
            localized_text('menus.berths.button.1'),
            partial(self.change_section, 'facilities', self.CAPACITY_SECTION),
        )
        grouped_by_berth, reserved = g.berth_assignments()
        next_site = g.facility_construction_site('berth', g.bays)
        for i in range(4):
            x, y = (i % 2) * 224, 133 + (i // 2) * 83
            if i == g.bays and next_site:
                current_state = localized_text('construction.underway')
            elif i in grouped_by_berth:
                current_state = localized_text('menus.berths.status.1')
            elif i in reserved:
                current_state = localized_text('refit.world.reserved')
            else:
                current_state = (
                    localized_text('menus.berths.status.2') if i < g.bays else localized_text('menus.berths.status.3')
                )
            self.draw_card(
                x,
                y,
                216,
                74,
                'v13dock',
                i,
                f'Berth {i + 1:02}',
                partial(self.select_list_item, 'selected_berth', i),
                self.selected_berth == i,
                current_state,
                artwork_width=88,
            )
        i = self.selected_berth
        self.schedule_rule(311)
        self.heading_row(330, f'BERTH {i + 1:02}')
        if i < g.bays:
            j = grouped_by_berth.get(i) or reserved.get(i)
            self.display_caption(
                0, 360, j['name'] if j else localized_text('menus.berths.text_line.1'), 21, bold_font=True
            )
            if i in reserved and i in grouped_by_berth:
                detail = f'Reserved for return · {reserved[i]["name"]}'
            elif i in reserved:
                detail = localized_text('refit.calendar_reserved').format(berth=i + 1)
            elif j:
                detail = f'Due day {j["due"]}   ·   {j["workers"]} workers'
            else:
                detail = localized_text('menus.berths.text_line.2')
            h.fit_label(0, 399, 435, detail, 15, self.muted_color)
            h.button(0, 469, 207, 38, localized_text('menus.berths.button.2'), partial(h.focus, i))
            action = partial(self.open_harbor_operations, 0)
            if j:
                action = partial(self.open_project_card, j['id'])
            h.button(
                215,
                469,
                225,
                38,
                localized_text('menus.berths.button.3') if j else localized_text('menus.berths.button.4'),
                action,
                'primary',
            )
        elif i == g.bays and next_site:
            self.display_caption(0, 360, localized_text('construction.underway'), 21, bold_font=True)
            self.facility_construction_progress(next_site, 0, 399, 440)
            h.button(
                0,
                469,
                207,
                38,
                localized_text('construction.view_site'),
                partial(h.app.focus_construction_site, 'berth', i),
                'primary',
            )
            h.button(
                215,
                469,
                225,
                38,
                localized_text('construction.title'),
                partial(self.open_construction_site, 'berth', i),
            )
        else:
            price_amount = g.upgrade_cost('bay')
            next_step = i == g.bays
            self.display_caption(0, 360, localized_text('menus.berths.text_line.3'), 21, bold_font=True)
            self.display_caption(
                0,
                397,
                localized_text('menus.berths.text_line.4') if next_step else f'Build berth {g.bays + 1:02} first.',
                15,
                self.muted_color,
            )
            caption = localized_text('menus.berths.button.6')
            deadline = ''
            if next_step:
                days = g.facility_construction_duration('berth', i)
                deadline = g.investment_deadline_reason(g.day + days)
                caption = localized_text('construction.berth_quote').format(
                    cost=self.format_euros(price_amount), days=days
                )
            purchase = h.button(
                0,
                469,
                440,
                38,
                caption,
                self.act(g.buy_upgrade, 'bay'),
                'primary',
                next_step and not deadline and g.cash >= price_amount and g._check_open(),
            )
            h.explain_button(purchase, deadline)
