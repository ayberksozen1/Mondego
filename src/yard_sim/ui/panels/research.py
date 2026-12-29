"""Research screens and player actions."""

from functools import partial

from panda3d.core import TextNode

from yard_sim.catalogs.facilities import (
    RESEARCH_TECHNOLOGIES,
    SUBMARINE_RESEARCH,
    SUBMARINE_RESEARCH_LEVEL,
    TECHNOLOGY_SCORE_LIMIT,
)
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p


class ResearchMenu:
    def open_research_building(self):
        self.h.open('facilities', 6, support_choice='research', charging_panel_open=False)

    def open_research_program(self):
        if self.g.RESEARCH_PROGRAM_ENABLED and self.g.research_level:
            self.h.open(
                'facilities',
                6,
                support_choice='research_program',
                charging_panel_open=False,
                research_topic=None,
                research_estimate_open=False,
            )

    def open_research_topic(self, key):
        if self.g.RESEARCH_PROGRAM_ENABLED and self.g.research_level and key in RESEARCH_TECHNOLOGIES:
            self.h.open(
                'facilities',
                6,
                support_choice='research_program',
                charging_panel_open=False,
                research_topic=key,
                research_estimate_open=False,
            )

    def open_submarine_research(self):
        if self.g.research_level < SUBMARINE_RESEARCH_LEVEL:
            self.open_research_building()
        else:
            self.open_research_topic(SUBMARINE_RESEARCH)

    def open_research_computer(self):
        if self.g.RESEARCH_PROGRAM_ENABLED and self.g.research_level:
            self.h.open(
                'facilities',
                6,
                support_choice='research_program',
                charging_panel_open=False,
                research_topic='supercomputer',
                research_estimate_open=False,
            )

    def research_program_panel(self):
        g, h = self.g, self.h
        state = g.research_status()
        if not (g.RESEARCH_PROGRAM_ENABLED and state['centre_level']):
            h.label(0, 25, localized_text('research_ui.inactive'), 16, self.muted_color, wrap=431)
            h.button(0, 468, 136, 38, localized_text('crane.back'), h.back)
            return
        if self.research_topic == 'supercomputer':
            self.research_computer_panel(state)
            return
        topics = state['technologies']
        selected = next((topic for topic in topics if topic['key'] == self.research_topic), None)
        if selected and self.research_estimate_open:
            self.research_estimate_panel(selected)
        elif selected:
            self.research_topic_panel(state, selected)
        else:
            self.research_catalogue(state, topics)

    def research_active_note(self, active, state):
        if not state['assigned']:
            return localized_text('tech.detached')
        if active['paused']:
            return self.g.operation_stop_reason() or localized_text('research_ui.paused')
        return localized_text('research_ui.eta').format(days=active['days_left'], day=active['ready_day'])

    def research_catalogue(self, state, topics):
        h = self.h
        completed = sum(bool(topic['completed_day']) for topic in topics)
        score = self.g.technology_score
        h.rect(0, 0, 440, 67, self.background_color)
        h.rect(0, 0, 3, 67, self.accent_color)
        self.display_caption(14, 6, localized_text('tech.score'), 13, self.muted_color, True)
        self.display_caption(14, 23, f'{score}/{TECHNOLOGY_SCORE_LIMIT}', 28, self.foreground_color, True)
        h.bar(14, 54, 180, 5, score / TECHNOLOGY_SCORE_LIMIT, self.accent_color)
        h.rect(215, 10, 1, 46, self.line_row)
        h.fit_label(
            229,
            10,
            199,
            localized_text('tech.complete_count').format(done=completed, total=len(topics)),
            16,
            self.foreground_color,
            True,
        )
        computer = state['computer']
        title = localized_text('research.computer.label')
        button = h.button(
            229, 32, 198, 28, title, self.open_research_computer, 'selected' if computer['installed_day'] else 'normal'
        )
        h.explain_button(button, f'{title}\n{computer["reason"] or self.format_euros(computer["cost"])}')

        active = state['active']
        if active:
            topic = RESEARCH_TECHNOLOGIES[active['tech']]
            callback = partial(self.open_research_topic, active['tech'])
            button = h.button(0, 78, 292, 55, '', callback, 'selected')
            h.fit_label(10, 84, 272, topic['label'], 16, self.accent_color, True)
            note = self.research_active_note(active, state)
            h.fit_label(10, 105, 272, note, 12, self.muted_color, minimum=11)
            h.bar(10, 125, 272, 3, active['progress'], self.accent_color)
            h.explain_button(button, f'{topic["label"]}\n{note}')
        else:
            self.display_caption(0, 84, localized_text('research_ui.idle'), 16, self.muted_color)
            self.display_caption(
                0, 108, localized_text('tech.centre_level').format(level=state['centre_level']), 13, self.muted_color
            )
        h.button(300, 78, 140, 31, localized_text('tech.staff'), self.open_research_staff)
        h.fit_label(
            300,
            115,
            140,
            localized_text('tech.assigned').format(assigned=state['assigned'], capacity=state['capacity']),
            12,
            self.positive_color if state['assigned'] else self.warning_color,
            minimum=10,
        )

        rows, stride, top = self.RESEARCH_CATALOGUE_ROWS, self.RESEARCH_CATALOGUE_ROW, 143
        pages = max(1, (len(topics) + rows - 1) // rows)
        # Keep the same last page when navigating with arrows or the scrollbar.
        first = min((pages - 1) * rows, max(0, self.research_catalogue_first))
        self.research_catalogue_first = first
        page = first // rows
        self.page_positions['research_catalogue'] = page
        for i, topic in enumerate(topics[first : first + rows]):
            self.research_catalogue_row(top + stride * i, state, topic)
        h.catalogue_scrollbar(
            top,
            rows * stride - 4,
            pages * rows * stride - 4,
            first * stride,
            self.set_research_catalogue_offset,
            self.scroll_research_catalogue,
            stride,
        )
        h.button(0, 468, 136, 38, localized_text('crane.back'), h.back)
        if pages > 1:
            h.button(
                282,
                468,
                45,
                38,
                '‹',
                partial(self.current_page_position, 'research_catalogue', max(0, page - 1)),
                enabled=first > 0,
            )
            visible_end = min(first + rows, len(topics))
            h.centered(327, 480, 66, f'{first + 1}–{visible_end}/{len(topics)}', 12, self.muted_color, True)
            h.button(
                395,
                468,
                45,
                38,
                '›',
                partial(self.current_page_position, 'research_catalogue', page + 1),
                enabled=page + 1 < pages,
            )

    def scroll_research_catalogue(self, amount):
        self.set_research_catalogue_offset(self.research_catalogue_first * self.RESEARCH_CATALOGUE_ROW + amount)

    def set_research_catalogue_offset(self, position):
        scrollbar = self.h.boat_catalog_scrollbar
        if scrollbar is None:
            return
        stride = self.RESEARCH_CATALOGUE_ROW
        first = round(min(scrollbar[-1], max(0, position)) / stride)
        if first != self.research_catalogue_first:
            self.research_catalogue_first = first
            self.h.refresh()

    def research_effect_badge(self, topic):
        scale, template = self.RESEARCH_CARD_EFFECTS[topic['key']]
        value = self.numeric_text(topic['effect'] * scale)
        return template.format(value=value)

    def research_computer_panel(self, state):
        g, h = self.g, self.h
        computer = state['computer']
        title = localized_text('research.computer.label')
        installed = computer['installed_day']
        caption = (
            localized_text('research.computer.active').format(day=installed)
            if installed
            else localized_text('research.computer.available')
        )
        h.fit_label(0, 0, 440, title, 25, self.foreground_color, True)
        self.display_caption(0, 34, caption, 14, self.positive_color if installed else self.muted_color, True)
        detail = h.button(0, 56, 440, 143, '', partial(h.enlarge, 'research_tech', 'supercomputer'))
        h.art(1, 57, 438, 141, 'research_tech', 'supercomputer')
        h.rect(410, 170, 23, 22, self.background_color)
        h.centered(410, 172, 23, '+', 17, self.accent_color, True)
        h.explain_button(detail, localized_text('research.computer.preview'))

        figures = (
            (localized_text('research.computer.bonus'), f'+{computer["boost"]}%'),
            (localized_text('research.computer.cost'), self.format_euros(computer['cost'])),
            (localized_text('research.computer.level'), localized_text('tech.level').format(level=computer['level'])),
        )
        for index, (label, value) in enumerate(figures):
            x = index * 148
            h.rect(x, 211, 144, 60, self.background_color)
            h.fit_label(x + 8, 217, 129, label, 13, self.muted_color, True, minimum=10)
            self.display_caption(
                x + 8, 237, value, 18, self.positive_color if index == 0 else self.foreground_color, True
            )
        description = localized_text('research.computer.description').format(boost=computer['boost'])
        h.label(0, 288, description, 15, self.foreground_color, wrap=430)

        example = 'flow_analysis'
        crew = max(1, state['assigned'])
        before = g.research_duration(example, crew, with_computer=False)
        after = g.research_duration(example, crew, with_computer=True)
        example_text = localized_text('research.computer.example').format(
            topic=RESEARCH_TECHNOLOGIES[example]['label'], staff=crew, before=before, after=after
        )
        h.fit_label(0, 368, 440, example_text, 14, self.muted_color, True, minimum=11)
        h.button(0, 468, 163, 38, localized_text('crane.back'), h.back)
        if not installed:
            buy = h.button(
                217,
                468,
                223,
                38,
                localized_text('research.computer.buy'),
                self.act(g.buy_research_computer),
                'primary',
                computer['can_buy'],
            )
            if computer['reason']:
                h.label(0, 411, computer['reason'], 14, self.warning_color, wrap=435)
                if g.research_level < computer['level']:
                    h.explain_button(buy, computer['reason'], self.open_research_building)
                elif g.cash < computer['cost']:
                    h.explain_button(buy, *h._money_for_button(computer['cost']))

    def research_catalogue_row(self, y, state, topic):
        h = self.h
        key = topic['key']
        if topic['completed_day']:
            status, color = localized_text('tech.done_short'), self.positive_color
        elif topic['active']:
            paused = state['active']['paused']
            status = localized_text('tech.paused') if paused else localized_text('tech.running')
            color = self.warning_color if paused else self.accent_color
        elif topic['level'] > state['centre_level']:
            status = localized_text('tech.locked')
            color = self.warning_color
        elif topic['can_start']:
            status, color = localized_text('tech.ready'), self.positive_color
        elif state['active']:
            status, color = localized_text('tech.waiting'), self.muted_color
        elif not state['assigned']:
            status, color = localized_text('tech.needs_staff'), self.warning_color
        else:
            status, color = localized_text('tech.unavailable'), self.warning_color

        background, accent = self.RESEARCH_LEVEL_COLORS[topic['level']]
        level = localized_text('tech.level').format(level=topic['level'])
        h.rect(0, y, 419, 48, background)
        h.rect(0, y, 3, 48, self.accent_color if topic['active'] else accent)
        h.art(6, y + 3, 82, 42, 'research_tech', key)
        h.fit_label(98, y + 5, 205, topic['label'], 16, self.foreground_color, True, minimum=12)
        benefit = self.research_effect_badge(topic)
        h.fit_label(
            98,
            y + 26,
            203,
            benefit,
            13,
            self.positive_color if topic['completed_day'] else self.muted_color,
            minimum=10,
        )
        h.fit_label(310, y + 2, 101, level, 11, accent, True)
        h.fit_label(310, y + 15, 101, status, 13, color, True, minimum=10)
        if topic['completed_day']:
            duration = topic['result']['duration_days'] if topic['result'] else topic['base_days']
        elif topic['active']:
            duration = state['active']['days_left']
        else:
            duration = topic['estimated_days'] or self.g.research_duration(key)
        cost = self.format_euros(topic['cost'])
        detail = localized_text('tech.card_cost').format(cost=cost, days=duration) if duration is not None else cost
        h.fit_label(310, y + 31, 101, detail, 12, self.muted_color, minimum=10)
        button = h.button(
            0, y, 419, 48, '', partial(self.open_research_topic, key), 'difficulty-card', suppress_mouse=False
        )
        h.explain_button(button, f'{topic["label"]}\n{level} · {status}\n{benefit}')

    def research_topic_panel(self, state, topic):
        g, h = self.g, self.h
        key = topic['key']
        active = state['active'] if topic['active'] else None
        result = topic.get('result')
        note = ''
        if topic['completed_day']:
            status = localized_text('research_ui.done').format(day=topic['completed_day'])
            color = self.positive_color
        elif active:
            status = localized_text('tech.paused') if active['paused'] else localized_text('tech.running')
            color = self.warning_color if active['paused'] else self.accent_color
            note = self.research_active_note(active, state)
        elif topic['can_start']:
            status, color = localized_text('tech.ready'), self.positive_color
        else:
            status, color = localized_text('tech.unavailable'), self.warning_color
            note = topic['reason']
        h.fit_label(0, 0, 440, topic['label'], 24, self.foreground_color, True, minimum=17)
        self.display_caption(0, 33, status, 14, color, True)

        preview = h.button(0, 56, 440, 140, '', partial(h.enlarge, 'research_tech', key))
        h.art(1, 57, 438, 138, 'research_tech', key)
        h.rect(410, 167, 23, 22, self.background_color)
        h.centered(410, 169, 23, '+', 17, self.accent_color, True)
        h.explain_button(preview, localized_text('tech.enlarge'))

        if result:
            days = result['duration_days']
            duration_label = localized_text('tech.actual_duration')
        elif active:
            days = active['days_left']
            duration_label = localized_text('tech.remaining')
        elif topic['estimated_days'] is not None and not topic['completed_day']:
            days = topic['estimated_days']
            duration_label = localized_text('tech.duration')
        else:
            days = topic['base_days'] if topic['completed_day'] else g.research_duration(key)
            duration_label = localized_text('tech.base_duration')
        award = topic['credited_points']
        points = f'+{award}' if award and not topic['completed_day'] else str(award)
        figures = (
            (localized_text('tech.startup'), self.format_euros(topic['cost'])),
            (duration_label, localized_text('tech.days').format(days=days) if days is not None else '—'),
            (localized_text('tech.centre'), localized_text('tech.level').format(level=topic['level'])),
            (localized_text('tech.points'), points),
        )
        for i, (label, value) in enumerate(figures):
            x = 111 * i
            h.rect(x, 205, 107, 57, self.background_color)
            h.fit_label(x + 7, 211, 94, label, 13, self.muted_color, True, minimum=10)
            h.fit_label(
                x + 7, 231, 94, value, 18, self.positive_color if i == 3 else self.foreground_color, True, minimum=12
            )

        if result:
            detail = localized_text('tech.actual_cost').format(
                labor=self.format_euros(result['labor_cost']), total=self.format_euros(result['total'])
            )
            h.fit_label(0, 277, 440, detail, 14, self.foreground_color, True)
        elif not topic['completed_day']:
            crew = localized_text('tech.detail_crew').format(assigned=state['assigned'], capacity=state['capacity'])
            h.fit_label(0, 272, 440, crew, 14, self.foreground_color, True)
            if active:
                payroll, total = active['labor_cost'], active['estimated_total']
                cost_text = localized_text('tech.active_cost')
            else:
                payroll, total = topic['estimated_labor'], topic['estimated_total']
                cost_text = localized_text('tech.estimated_cost')
            if payroll is not None and total is not None:
                detail = cost_text.format(labor=self.format_euros(payroll), total=self.format_euros(total))
            elif active:
                detail = localized_text('tech.accrued_cost').format(labor=self.format_euros(payroll))
            else:
                detail = localized_text('research_ui.wage').format(wage=self.format_euros(state['wage']))
            h.fit_label(0, 292, 440, detail, 13, self.muted_color, minimum=11)

        self.schedule_rule(319)
        effect_title = (
            localized_text('tech.applied_effect') if topic['completed_day'] else localized_text('tech.impact')
        )
        self.heading_row(330, effect_title)
        h.button(
            260,
            322,
            180,
            24,
            localized_text('research.entry').format(days=g.RESEARCH_ESTIMATE_DAYS),
            partial(self.open_research_estimate, key),
        )
        description = topic['description'].format(value=self.numeric_text(100 * topic['effect']))
        h.label(0, 350, description, 14, self.foreground_color, wrap=434)
        if note:
            h.label(0, 411, note, 14, color, wrap=435)
        if active:
            h.bar(0, 451, 440, 5, active['progress'], self.accent_color)
        h.button(0, 468, 124, 38, localized_text('crane.back'), h.back)
        h.button(132, 468, 113, 38, localized_text('tech.staff'), self.open_research_staff)
        if not (active or topic['completed_day']):
            start = h.button(
                253,
                468,
                187,
                38,
                localized_text('research_ui.start'),
                self.act(g.start_research, key),
                'primary',
                topic['can_start'],
            )
            if note:
                shortcut = None
                if note == localized_text('research.funds'):
                    _, shortcut = h._money_for_button(topic['cost'])
                elif not state['assigned'] and topic['level'] <= state['centre_level'] and not state['active']:
                    shortcut = self.open_research_staff
                h.explain_button(start, note, shortcut)

    def open_research_estimate(self, key):
        if key == self.research_topic and self.g.research_level and self.g.RESEARCH_PROGRAM_ENABLED:
            self.h.open(
                'facilities',
                6,
                support_choice='research_program',
                charging_panel_open=False,
                research_topic=key,
                research_estimate_open=True,
            )

    def research_estimate_panel(self, topic):
        g, h = self.g, self.h
        estimate = g.research_benefit_estimate(topic['key'])
        heading = localized_text('research.title').format(days=estimate['window_days'])
        h.fit_label(0, 0, 440, topic['label'], 23, self.foreground_color, True, minimum=17)
        self.heading_row(35, heading)
        status = estimate['status']
        if status == 'estimated':
            self.research_estimate_metrics(estimate)
        else:
            reasons = {
                'unmeasured': localized_text('research.unmeasured'),
                'facility_required': localized_text('research.facility_required'),
                'insufficient': localized_text('research.insufficient').format(
                    observed=estimate['observed_days'], minimum=estimate['minimum_days']
                ),
            }
            h.rect(0, 62, 440, 98, self.background_color)
            h.label(11, 82, reasons[status], 15, self.muted_color, wrap=413)
        cost = estimate['investment_eur']
        if cost is not None:
            labels = {
                'actual': localized_text('research.cost_actual'),
                'assigned': localized_text('research.cost_assigned'),
                'one_engineer': localized_text('research.cost_single'),
            }
            h.fit_label(
                0,
                275,
                440,
                labels[estimate['cost_basis']].format(cost=self.format_euros(cost)),
                15,
                self.foreground_color,
                True,
            )
            h.label(0, 302, localized_text('research.cost_scope'), 13, self.muted_color, wrap=433)
        if estimate['unit'] and status != 'facility_required':
            self.schedule_rule(338)
            self.heading_row(349, localized_text('research.data'))
            observed = estimate['observed_days']
            days = estimate['window_days']
            if observed:
                basis = localized_text('research.data_dates').format(
                    observed=observed, first=estimate['first_day'], last=estimate['last_day']
                )
            else:
                basis = localized_text('research.data_empty')
            h.fit_label(0, 371, 440, basis, 14, self.foreground_color)
            h.bar(0, 393, 440, 5, observed / days, self.accent_color)
            h.label(0, 414, localized_text('research.method'), 13, self.muted_color, wrap=436)
        h.button(0, 468, 168, 38, localized_text('research.back_topic'), h.back)

    def research_estimate_metrics(self, estimate):
        h = self.h
        facts = {
            'energy_management': (localized_text('research.energy'), 'kWh'),
            'water_reuse': (localized_text('research.water'), 'm³'),
            'waste_prevention': (localized_text('research.waste'), 'kg'),
            'advanced_recycling': (localized_text('research.recycling'), 'kg'),
        }
        label, units = facts[estimate['key']]
        saving, payback = estimate['saving_eur'], estimate['payback_days']
        width = 216 if saving is not None else 440
        h.rect(0, 63, width, 80, self.background_color)
        h.fit_label(10, 74, width - 20, label, 14, self.muted_color, True)
        value = f'{self.numeric_text(estimate["amount"], 1)} {units}'
        h.fit_label(10, 102, width - 20, value, 26, self.foreground_color, True)
        if saving is not None:
            h.rect(224, 63, 216, 80, self.background_color)
            self.display_caption(235, 74, localized_text('research.bill'), 14, self.muted_color, True)
            h.fit_label(235, 102, 194, self.format_euros(saving, 2), 26, self.positive_color, True)
        self.heading_row(165, localized_text('research.payback'))
        if payback is not None:
            detail = localized_text('research.payback_after').format(days=self.numeric_text(payback))
        elif saving is None:
            detail = localized_text('research.physical_only')
        elif not saving:
            detail = localized_text('research.no_bill_saving')
        else:
            detail = localized_text('research.cost_unknown')
        h.label(0, 188, detail, 15, self.foreground_color if payback is not None else self.muted_color, wrap=435)
        if estimate['key'] == 'advanced_recycling':
            h.label(0, 233, localized_text('research.recycling_basis'), 13, self.muted_color, wrap=435)
        elif estimate['key'] == 'energy_management':
            h.label(0, 233, localized_text('research.energy_basis'), 13, self.muted_color, wrap=435)

    def research_centre_levels(self, state, levels):
        h = self.h
        self.heading_row(49, localized_text('facilities.research_levels'))
        for level, profile in enumerate(levels, 1):
            y = 75 + (level - 1) * 63
            completed = level <= state['level']
            building = state['ready_day'] and level == state['level'] + 1
            h.rect(0, y, 440, 55, p.SELECTED if completed or building else self.background_color)
            h.art(5, y + 4, 73, 47, 'facility_art', f'research-{level}')
            self.display_caption(88, y + 7, localized_text('facilities.level').format(level=level), 15, bold_font=True)
            if completed:
                caption = localized_text('facilities.active')
            elif building:
                caption = localized_text('campus.pending').format(day=state['ready_day'])
            else:
                caption = localized_text('campus.investment').format(
                    cost=self.format_euros(profile['cost']), days=profile['days']
                )
            h.fit_label(
                428, y + 8, 253, caption, 13, self.positive_color if completed else self.muted_color
            ).node().setAlign(TextNode.ARight)
            h.fit_label(88, y + 29, 341, self.support_profile_text(profile), 13, self.muted_color)
