"""Navigation screens and player actions."""

from functools import partial

from yard_sim.resources import localized_text
from yard_sim.ui.style import _button_text_width


class NavigationMenu:
    def act(self, fn, *args):
        return partial(self.h.action, fn, *args)

    def act_with_impact(self, title, job_id, fn, *args, horizon=None):
        return partial(self.h.action, fn, *args, impact=(title, job_id, horizon))

    def decision_impact_rows(self, job_id, before, after):
        rows = [(job['id'], job['name'], before.get(job['id']), after.get(job['id'])) for job in self.g.jobs]
        return sorted(rows, key=lambda row: (row[0] != job_id, row[2] == row[3], row[0]))

    @staticmethod
    def impact_date(day):
        return localized_text('impact.day').format(day=day) if day is not None else localized_text('impact.unknown')

    @staticmethod
    def impact_change(before, after):
        if after is None:
            return localized_text('impact.change_unknown' if before is None else 'impact.estimate_lost')
        if before is None:
            return localized_text('impact.new_estimate')
        difference = after - before
        if not difference:
            return localized_text('impact.same_day')
        key = 'earlier' if difference < 0 else 'later'
        if abs(difference) == 1:
            key += '_one'
        return localized_text(f'impact.{key}').format(days=abs(difference))

    def decision_impact_hint(self, job_id, before, after):
        if before is None or after is None:
            return '', ''
        peers = [row for row in self.decision_impact_rows(job_id, before, after) if row[0] != job_id]
        if not peers:
            return localized_text('impact.single_project'), ''
        changed = sum(old != new for _, _, old, new in peers)
        unknown = sum(old is None and new is None for _, _, old, new in peers)
        if unknown == len(peers):
            summary = localized_text('impact.peer_unknown').format(total=unknown)
        elif unknown:
            summary = localized_text('impact.peer_mixed').format(changed=changed, unknown=unknown)
        else:
            summary = localized_text('impact.peer_summary').format(changed=changed, total=len(peers))
        project_label = localized_text('project.list_job')
        lines = []
        for ident, name, old, new in peers:
            dates = (
                localized_text('impact.peer_no_dates')
                if old is None and new is None
                else f'{self.impact_date(old)} → {self.impact_date(new)}'
            )
            lines.append(f'{project_label.format(name=name, number=ident)} · {dates}')
        return summary, '\n'.join(lines)

    def change_section(self, menu_group, field_value, *, returning_to_menu=False, **selection):
        self.cancellation = None
        if menu_group == 'crew' and field_value == self.PROJECT_ROSTER_SECTION:
            self.open_project_roster(returning_to_menu=returning_to_menu)
            return
        if (
            menu_group == 'help'
            and field_value == self.BOAT_CATALOG_SECTION
            and self.h.tab == 'help'
            and self.section_positions.get('help') == self.BOAT_CATALOG_SECTION
            and self.boat_catalog_pick is not None
        ):
            self.h.back()
            return
        resets = {
            'crew': dict(
                crew_dispatch_open=False,
                trial_job_id=None,
                trial_role=None,
                research_staff_open=False,
                project_roster_home=False,
            ),
            'facilities': dict(
                show_mega_yard=False,
                maintenance_group=None,
                maintenance_pick=None,
                capacity_focus=None,
                charging_panel_open=False,
            ),
            'operations': dict(show_crane_shift_details=False, crane_priority_pick=None),
            'production': dict(show_intermediate_inspection=False, project_decision_id=None),
            'inventory': dict(
                shipment_pick=None,
                supplier_history_pick=None,
                supplier_project_id=None,
                split_order_draft=None,
                stock_alert_edit=False,
                stock_automation_pick=None,
                material_market_open=False,
            ),
            'finance': dict(cash_projection_open=False, finance_deposit_open=False, finance_loan_schedule_open=False),
            'help': dict(boat_catalog_pick=None, personnel_role=None),
        }
        fields = resets.get(menu_group, {})
        if menu_group == 'planning' and field_value == 3:
            self.h.app.auto = False
            fields = dict(exercise_return_panel='planning', show_crane_task=False)
        elif menu_group == 'facilities':
            fields['support_choice'] = 'research' if self.support_choice == 'research_program' else self.support_choice
        self.h.open(menu_group, field_value, returning_to_menu=returning_to_menu, **(fields | selection))

    def menu_tabs(self, menu_group, heading_texts, y=0):
        tabs = heading_texts.items() if isinstance(heading_texts, dict) else enumerate(heading_texts)
        sections, heading_texts = zip(*tabs)
        section = self.section_positions.get(menu_group, sections[0])
        chosen_entry = section if section in sections else sections[-1]
        h = self.h
        compact_captions = self.compact_tabs(menu_group) if h.scale < 1.05 or menu_group == 'help' else {}
        visible = [compact_captions.get(title, title) for title in heading_texts]
        weights = [_button_text_width(h.fonts[1], title) for title in visible]
        # Seven or eight tabs share the row with tighter spacing, so that their captions stay readable in a
        # small window.
        crowded = len(heading_texts) >= 7
        gap = 4 if crowded else 5
        padding = 6 if crowded else 12
        if menu_group == 'help':
            gap, padding = 3, 4
        available = 440 - gap * (len(heading_texts) - 1)
        minimum = min(38, available / len(heading_texts))
        # Give wide words the space they actually need, then distribute unused space.
        low, high = 0.0, 14.0
        for _ in range(12):
            size = (low + high) / 2
            if sum(max(minimum, weight * size + padding) for weight in weights) <= available:
                low = size
            else:
                high = size
        widths = [max(minimum, weight * low + padding) for weight in weights]
        extra = (available - sum(widths)) / len(widths)
        row_size = max(low, min(14.0, *((width + extra - padding) / weight for width, weight in zip(widths, weights))))
        x = 0.0
        for i, title, caption, width in zip(sections, heading_texts, visible, widths):
            right = x + width + extra
            active = i == chosen_entry
            # One type size for the whole row: short words do not render larger than long ones.
            widget = h.button(
                round(x),
                y,
                round(right) - round(x),
                32,
                caption,
                partial(self.change_section, menu_group, i),
                'selected' if active else 'normal',
                text_padding=padding,
                text_size=row_size,
            )
            if caption != title:
                h.explain_button(widget, title)
            if active:
                self.active_tab_rule(round(x), y + 32, round(right) - round(x))
            x = right + gap
        return chosen_entry

    @staticmethod
    def compact_tabs(menu_group):
        if menu_group == 'help':
            return {
                localized_text('help.start'): 'Start',
                localized_text('menus.help.section.tab_labels.1'): 'Delivery',
                localized_text('menus.help.section.tab_labels.4'): 'Manage',
                localized_text('menus.help.section.tab_labels.5'): 'Boats',
            }
        if menu_group == 'finance':
            return {
                localized_text('menus.finance.section.tab_labels.3'): localized_text('tabs.project'),
                localized_text('menus.finance.section.tab_labels.5'): localized_text('tabs.grant'),
                localized_text('menus.finance.section.tab_labels.6'): localized_text('tabs.invoice'),
                localized_text('menus.finance.section.tab_labels.7'): localized_text('tabs.bills'),
                localized_text('menus.finance.section.tab_labels.8'): localized_text('tabs.week'),
            }
        if menu_group == 'impact':
            return {
                localized_text('menus.impact.section.tab_labels.4'): localized_text('tabs.record'),
                localized_text('menus.impact.section.tab_labels.7'): localized_text('tabs.safety'),
                localized_text('menus.impact.section.tab_labels.8'): localized_text('tabs.power'),
            }
        if menu_group == 'crew':
            return {
                localized_text('menus.crew.section.tab_labels.4'): localized_text('tabs.pay'),
                localized_text('menus.crew.section.tab_labels.5'): localized_text('tabs.leave'),
            }
        return {}

    def current_page_position(self, item_key, item_index):
        self.page_positions[item_key] = item_index
        if item_key == 'research_catalogue':
            self.research_catalogue_first = item_index * self.RESEARCH_CATALOGUE_ROWS
        self.h.refresh()

    def draw_pagination(self, item_key, total, items_per_page, y=472):
        pages = max(1, (total + items_per_page - 1) // items_per_page)
        current = min(self.page_positions.get(item_key, 0), pages - 1)
        self.page_positions[item_key] = current
        self.display_caption(0, y + 6, f'Page {current + 1}/{pages}', 14, self.muted_color)
        self.h.button(
            228,
            y,
            102,
            32,
            localized_text('menus.pagination.button.1'),
            partial(self.current_page_position, item_key, current - 1),
            enabled=current > 0,
        )
        self.h.button(
            337,
            y,
            103,
            32,
            localized_text('menus.pagination.button.2'),
            partial(self.current_page_position, item_key, current + 1),
            enabled=current + 1 < pages,
        )
        return current * items_per_page

    def select_list_item(self, field_name_entry, field_value):
        self.cancellation = None
        if field_name_entry == 'current_project':
            job = self.g._job(field_value)
            if job is None:
                return
            section = self.section_positions.get('production', 0)
            if section == 6 and not (self.g.change_order_view(job) or self.g.refit_survey_view(job)):
                section = 0
            self.h.open('production', section, on_open=partial(self.select_job, field_value), show_repair_kit=False)
            return
        if field_name_entry in self.SUBPAGES:
            returning_to_menu = not field_value and field_name_entry != 'show_repair_kit'
            self.h.open(self.h.tab, returning_to_menu=returning_to_menu, **{field_name_entry: field_value})
        else:
            setattr(self, field_name_entry, field_value)
            self.h.refresh()

    def choose_from_list(self, in_scope_records, field_name_entry, role_noun, *, caption_width=216):
        # Offers can expire while game time advances.
        if not in_scope_records:
            return None
        current = next((i for i, p in enumerate(in_scope_records) if p['id'] == getattr(self, field_name_entry)), 0)
        item = in_scope_records[current]
        setattr(self, field_name_entry, item['id'])
        self.h.fit_label(
            0, 6, caption_width, f'{role_noun} {current + 1}/{len(in_scope_records)}', 15, self.muted_color, True
        )
        self.h.button(
            224,
            0,
            105,
            32,
            localized_text('menus.choose.button.1'),
            partial(self.select_list_item, field_name_entry, in_scope_records[max(0, current - 1)]['id']),
            enabled=current > 0,
        )
        self.h.button(
            336,
            0,
            104,
            32,
            localized_text('menus.choose.button.2'),
            partial(
                self.select_list_item,
                field_name_entry,
                in_scope_records[min(len(in_scope_records) - 1, current + 1)]['id'],
            ),
            enabled=current + 1 < len(in_scope_records),
        )
        return item

    def select_job(self, job_id):
        self.current_project = job_id
        self.refit_scope_review = None
        self.project_list_open = False
        self.show_intermediate_inspection = False
        self.show_report = False
        self.report_history_offset = 0
        self.cancellation = None
        self.section_positions['production'] = 0

    def directory_group(self, y, title, cards, row_height=60):
        self.heading_row(y, title)
        for index, (art, label, detail, action) in enumerate(cards):
            row, col = divmod(index, 2)
            self.draw_card(
                col * 224,
                y + 23 + row * (row_height + 6),
                216,
                row_height,
                *art,
                label,
                action,
                detail_note=detail,
                artwork_width=52,
            )

    def more_panel(self):
        h = self.h
        research = ()
        if self.g.RESEARCH_PROGRAM_ENABLED:
            research = (
                (
                    'technology',
                    'Research projects' if self.g.research_level else 'Research center',
                    partial(h.open_navigation, 'technology') if self.g.research_level else self.open_research_building,
                ),
            )
        groups = (
            (
                'Planning & reports',
                (
                    (
                        'calendar',
                        'Arrivals and deadlines',
                        partial(
                            h.open, 'calendar', 0, calendar_first_day=None, calendar_day_pick=None, calendar_page_pick=0
                        ),
                    ),
                    ('planning', 'Cranes and shifts', partial(h.open, 'planning')),
                    ('journal', 'Deliveries and incidents', partial(h.open, 'journal')),
                    ('yard-performance', 'Delays and costs', self.open_yard_performance),
                ),
            ),
            (
                'Yard services',
                (
                    ('impact', 'Environment and safety', partial(h.open_navigation, 'impact')),
                    ('waste', 'Collection and recycling', h.open_waste_station),
                    ('security', 'Guards and cameras', partial(h.open, 'security')),
                    *research,
                ),
            ),
            (
                'Help & settings',
                (
                    ('help', 'Controls, boats and personnel', h.open_help),
                    ('audio', 'Music and effects', partial(h.open, 'audio')),
                ),
            ),
        )
        y = 0
        for title, routes in groups:
            self.heading_row(y, title)
            y += 20
            for key, hint, action in routes:
                h.button(0, y, 440, 34, h.TAB_TITLES[key], action, 'nav', icon=key)
                h.fit_label(221, y + 10, 201, hint, 13, self.muted_color)
                y += 36
            y += 10

    def open_yard_menu(self, tab, sec):
        self.change_section(tab, sec)
