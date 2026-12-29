"""Widgets screens and player actions."""

from panda3d.core import TextNode

from yard_sim.catalogs.facilities import RESEARCH_TECHNOLOGIES
from yard_sim.catalogs.management import ADMIN_ROLES
from yard_sim.presentation.labels import format_euros as euro_text
from yard_sim.presentation.labels import format_number
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p
from yard_sim.ui.style import _button_text_width


class WidgetsMenu:
    @staticmethod
    def numeric_text(v, dec=0):
        return format_number(v, dec)

    @staticmethod
    def format_euros(v, dec=0):
        return euro_text(v, dec)

    PANEL_CONTENT_WIDTH = 440
    MINIMUM_CAPTION_SIZE = 11

    def display_caption(self, x, y, t, size=15, color_value=None, bold_font=False):
        h, text = self.h, str(t)
        room = self.PANEL_CONTENT_WIDTH - x
        if h.ox and room > 0:
            # Inside the side panel a long dynamic caption shrinks to the panel's content width
            # instead of running over the panel edge.
            width = _button_text_width(h.fonts[bool(bold_font)], text)
            if width * size > room:
                if '\n' not in text and width * self.MINIMUM_CAPTION_SIZE > room:
                    return h.fit_label(
                        x,
                        y,
                        room,
                        text,
                        size,
                        color_value or self.foreground_color,
                        bold_font,
                        minimum=self.MINIMUM_CAPTION_SIZE,
                    )
                size = max(self.MINIMUM_CAPTION_SIZE, room / width)
        return h.label(x, y, text, size=size, color=color_value or self.foreground_color, bold=bold_font)

    def active_tab_rule(self, x, bottom, width):
        self.h.rect(x, bottom - p.TAB_LINE_HEIGHT, width, p.TAB_LINE_HEIGHT, self.accent_color)

    def schedule_rule(self, y):
        self.h.rect(0, y, 440, 1, self.line_row)

    def draw_paragraph(self, x, y, display_lines, size=15, color_value=None, step_value=22):
        for i, row in enumerate(display_lines):
            self.display_caption(x, y + i * step_value, row, size, color_value or self.muted_color)

    def heading_row(self, y, display_caption):
        self.display_caption(0, y, display_caption, 13, self.foreground_color, True)

    def draw_card(
        self,
        x,
        y,
        w,
        h,
        item_type,
        art_variant,
        heading_text,
        action_callback,
        current_active=False,
        detail_note=None,
        control_enabled=True,
        artwork_width=54,
    ):
        # The entire button surface is clickable, including its image.
        widget = self.h.button(
            x, y, w, h, '', action_callback, 'selected' if current_active else 'normal', control_enabled
        )
        self.h.art(x + 3, y + 3, artwork_width, h - 6, item_type, art_variant)
        xt = x + artwork_width + 9
        yt = y + max(3, (h - 16) / 2 if detail_note is None else (h - 36) / 2)
        space = max(14, x + w - xt - 8)
        heading = self.h.fit_label(
            xt, yt, space, heading_text, 15, self.foreground_color if control_enabled else self.muted_color, True
        )
        cut = heading.node().getText() != str(heading_text)
        if detail_note is not None:
            note = self.h.fit_label(
                xt, yt + 20, space, detail_note, 13, self.accent_color if current_active else self.muted_color
            )
            cut = cut or note.node().getText() != str(detail_note)
        if control_enabled and cut:
            self.h.explain_button(
                widget, str(heading_text) if detail_note is None else f'{heading_text}\n{detail_note}'
            )
        if current_active:
            self.active_tab_rule(x, y + h, w)

    def visual(self, tab):
        if tab == 'waste':
            return ('facility_art', f'waste-station-{max(1, self.g.waste_station_level)}')
        if tab == 'outsourcing':
            return ('operations_art', 'outsourcing')
        if tab == 'guide':
            return ('certificate_card', None)
        # Update the illustration for the selected item and tab.
        sec = self.section_positions.get(tab, 0)
        fixed = {
            'more': ('panel_art', 'more'),
            'yard-performance': ('panel_art', 'weekly-report'),
            'audio': ('panel_art', 'sound'),
        }
        if tab in fixed:
            return fixed[tab]
        if tab == 'upgrade':
            return self.upgrade_illustration(self.selected_upgrade)
        if tab == 'security':
            return ('crew_activity', 'safety_training') if sec == 0 else ('safety', 'normal')
        if tab == 'planning':
            return ('panel_art', ('planning-queue', 'experiment', 'comparison', 'crane-practice')[sec])
        if tab == 'contracts':
            return self._contracts_visual()
        tab_visual = {
            'today': self._today_visual,
            'calendar': self._calendar_visual,
            'operations': self._operations_visual,
            'production': self._production_visual,
            'inventory': self._inventory_visual,
            'crew': self._crew_visual,
            'facilities': self._facilities_visual,
            'impact': self._impact_visual,
            'finance': self._finance_visual,
            'journal': self._journal_visual,
            'administration': self._administration_visual,
            'help': self._help_visual,
        }.get(tab)
        return tab_visual(sec) if tab_visual else ('harbor', None)

    def _today_visual(self, sec):
        """Return the illustration for the today tab's section."""
        if sec == 3:
            return ('operation', 'truck')
        if sec == 1 and self.shift_review_view == 'production':
            return ('panel_art', 'production')
        return ('panel_art', {1: 'shift-log', 2: 'automation'}.get(sec, 'today'))

    def _calendar_visual(self, sec):
        """Return the illustration for the calendar tab's section."""
        if sec in (
            self.WEATHER_FORECAST_SECTION,
            self.CLIMATE_GUIDE_SECTION,
            self.TIDE_GUIDE_SECTION,
            self.WEATHER_EFFECTS_SECTION,
        ):
            return ('environment', 'sea')
        return ('panel_art', 'calendar-service' if sec == 1 else 'calendar')

    def _operations_visual(self, sec):
        """Return the illustration for the operations tab's section."""
        if sec == 0 and self.show_crane_shift_details:
            return ('operations_art', 'crane-shift')
        return ('operations_art', ('crane', 'transfer', 'logistics', 'services')[sec])

    def _contracts_visual(self):
        """Return the illustration for the contracts tab."""
        if self.show_customer_data or self.market_calendar_open or self.market_focus_open:
            return ('sketch', 'loyalty')
        offer = self.g._live_offer(self.current_offer)
        if offer is None:
            offers, _ = self.browser_offers()
            offer = offers[0] if offers else None
        return ('vessel', offer['type']) if offer else ('panel_art', 'contracts')

    def _production_visual(self, sec):
        """Return the illustration for the production tab's section."""
        if self.project_list_open:
            return ('panel_art', 'production')
        item = self.g._job(self.current_project) or min(self.g.jobs, key=lambda j: j['bay'], default=None)
        if item is None:
            return ('panel_art', 'production')
        if sec == 1:
            return ('material', next(iter(self.g.stage_needs(item)), 'engine'))
        return {
            2: ('panel_art', 'engineering'),
            3: ('panel_art', 'contract-terms'),
            4: ('panel_art', 'project-schedule'),
            5: ('sketch', 'quality'),
            6: ('material', 'electronics'),
            7: ('material', 'electronics'),
            self.PROJECT_TEAM_SECTION: ('technical_role', 'naval_engineer'),
        }.get(sec, ('vessel', item['type']))

    def _inventory_visual(self, sec):
        """Return the illustration for the inventory tab's section."""
        if sec == self.INVENTORY_TOOLS_SECTION:
            return ('building', ('inventory', self.g.buildings['inventory']))
        if sec == self.SUPPLY_AGREEMENTS_SECTION:
            return ('material', self.agreement_material)
        if sec == 5:
            return ('supply_art', 'offcuts')
        if sec == 2:
            supplier = self.supplier_history_pick or self.g.supplier
            return ('sketch', self.supplier_illustration(supplier))
        if sec in (3, 4):
            return ('panel_art', 'stock-warning' if sec == 3 else 'stock-auto')
        return ('material', self.material) if sec == 0 else ('operation', 'truck')

    def _crew_visual(self, sec):
        """Return the illustration for the crew tab's section."""
        if sec == self.PROTECTION_STAFF_SECTION:
            return ('technical_role', 'safety')
        if sec == self.LABOR_CASE_SECTION:
            case = self.g._labor_case(self.labor_case_pick)
            return self.labor_case_portrait(case) if case else ('admin_role', 'lawyer')
        if sec == self.TRIAL_CREW_SECTION:
            return ('sea_crew', self.trial_role or 'captain')
        if sec == self.PROJECT_ROSTER_SECTION:
            if self.project_roster_home:
                return ('panel_art', 'engineering')
            if self.project_specialty_open:
                return self.PROJECT_SPECIALIST_ART[self.project_specialty_pick]
            return ('technical_role', self.engineering_role(self.research_staff_open))
        if sec == 5:
            return ('career', (self.category_pick, getattr(self, 'career_preview', 'intern')))
        if sec == 4:
            return ('technical_role', self.category_pick)
        if sec == 2:
            return ('v13shift', self.g.shift)
        if sec == 0:
            return ('crew_activity', 'hiring')
        if sec == 3:
            return ('crew_activity', 'wages')
        return ('technical_role', self.category_pick)

    def _facilities_visual(self, sec):
        """Return the illustration for the facilities tab's section."""
        if sec == self.LIGHTHOUSE_SECTION:
            return ('lighthouse', self.g.lighthouse_style)
        if sec == 6:
            return self._support_building_visual()
        if sec == self.GROWTH_SECTION:
            return ('facility_art', 'drydock') if self.growth_view == 'drydock' else ('vessel', self.growth_view)
        if sec == self.CAPACITY_PREVIEW_SECTION:
            key, _ = self.capacity_preview
            return ('facility_art', self.CAPACITY_ART.get(key, 'drydock'))
        if sec == self.CAPACITY_SECTION:
            if self.show_mega_yard:
                return ('facility_art', 'drydock')
            if self.capacity_focus == 'breakwater':
                return self.breakwater_art(max(1, self.g.breakwater_level))
            if self.capacity_focus == 'dock':
                return ('facility_art', 'berth')
            return ('panel_art', 'capacity')
        if sec == 4:
            workshop = self.workshop_pick
            return ('workshop_art', (workshop, self.g.shop_levels[workshop]))
        if sec == 3:
            return ('green_installation', getattr(self, 'green_choice', 'treatment'))
        if sec == self.FACILITY_BUILDINGS_SECTION:
            return ('building', (self.selected_building, self.g.buildings[self.selected_building]))
        if sec == self.FACILITY_CONSTRUCTION_SECTION:
            return ('facility_art', 'construction-site')
        if sec == 0:
            return ('panel_art', 'capacity')
        if sec == 1:
            return ('v13dock', self.selected_berth)
        if sec == self.NAVAL_SECURITY_SECTION:
            return ('facility_art', 'security-campus')
        if self.maintenance_group in ('crane', 'crane_repair'):
            return ('operation', 'crane')
        if self.maintenance_group == 'workshop':
            return ('workshop_art', ('fabrication', self.g.shop_levels['fabrication']))
        return ('supply_art', 'maintenance')

    def _support_building_visual(self):
        """Return the illustration for the selected support building or charging point."""
        if self.charging_panel_open:
            return ('facility_art', 'charging')
        key = self.support_choice
        if key == 'research_program':
            if self.g.research_level and (
                self.research_topic in RESEARCH_TECHNOLOGIES or self.research_topic == 'supercomputer'
            ):
                return ('research_tech', self.research_topic)
            key = 'research'
        level = self.g.support_buildings[key]['level']
        if key == 'research':
            return ('facility_art', f'research-{max(1, level)}')
        return self.support_art(key, level)

    def _impact_visual(self, sec):
        """Return the illustration for the impact tab's section."""
        if sec == self.PLANTING_SECTION:
            return ('sketch', 'tree_planting')
        if sec == 8:
            return ('yard_board', 'risks')
        if sec == 7:
            return ('green_installation', 'wind')
        if sec == 1:
            return ('green_installation', 'treatment')
        if sec == 5:
            return ('sketch', 'air')
        if sec in (3, 4):
            return ('safety', 'reduced')
        if sec == 6:
            return ('safety', self.g.safety)
        if sec == 2:
            return ('environment', 'water')
        return (
            'environment',
            'polluted' if self.g.pollution >= 35 else ('recycling' if self.g.environment == 'restoration' else 'clean'),
        )

    def _finance_visual(self, sec):
        """Return the illustration for the finance tab's section."""
        if sec == self.INSURANCE_SECTION:
            return ('finance_art', 'insurance')
        if sec == 0:
            return ('panel_art', 'cash-flow') if self.cash_projection_open else ('finance', None)
        if sec == 3:
            if self.finance_deposit_open:
                return ('panel_art', 'deposit')
            if self.finance_loan_schedule_open:
                return ('finance_art', 'loan-schedule')
            return ('panel_art', 'bank')
        if sec == 5:
            return ('sketch', 'invoice')
        variant = {1: 'yard-statement', 2: 'project-books', 4: 'grants', 6: 'utility-cost', 7: 'weekly-report'}[sec]
        return ('panel_art', variant)

    def _journal_visual(self, sec):
        """Return the illustration for the journal tab's section."""
        if sec == 4:
            case = self.g.marine_case(self.marine_case_pick)
            return ('vessel', case['type']) if case else ('panel_art', 'dock-log')
        if sec == 3:
            original = next((row for row in self.g.completed if row['id'] == self.vessel_history_id), None)
            return ('vessel', original['type'] if original else 'service')
        if sec == 2:
            return ('panel_art', 'dock-log')
        if sec == 0:
            return ('journal', None)
        latest_entry = self.g.completed[-1] if self.g.completed else None
        delivery = next((j for j in self.g.completed if j['id'] == self.summary_delivery_id), latest_entry)
        return ('vessel', delivery['type'] if delivery else 'service')

    def _administration_visual(self, sec):
        """Return the illustration for the administration tab's section."""
        if sec == 1:
            return ADMIN_ROLES[self.authority_pick]['art']
        if sec == 2:
            return ADMIN_ROLES['ceo']['art']
        return ADMIN_ROLES[self.admin_pick]['art']

    def _help_visual(self, sec):
        """Return the illustration for the help tab's section."""
        if sec == self.HELP_START_SECTION:
            return ('help', None)
        if sec == self.PERSONNEL_HELP_SECTION:
            return self.personnel_art()
        if sec == self.BOAT_CATALOG_SECTION:
            if self.boat_catalog_pick is not None:
                return ('vessel_catalogue', self.boat_catalog_pick)
            keys = self.boat_catalogue_keys()
            if not keys:
                return ('help', None)
            first = min(len(keys) - 1, int(self.boat_catalog_offset) // self.BOAT_CATALOG_ROW)
            return ('vessel_catalogue', keys[first])
        return [('help', None), ('route', None), ('building', ('workshop', 2)), ('sketch', 'quality')][sec]

    @staticmethod
    def upgrade_illustration(k):
        return {
            'crane': ('facility_art', 'launch-crane'),
            'bay': ('facility_art', 'berth'),
            'training': ('crew_activity', 'safety_training'),
            'procurement': ('supply_art', 'office'),
        }[k]

    def indicator_entry(self, y, display_name, field_value, allowed_limit):
        h = self.h
        low = field_value < allowed_limit
        color_value = self.coral if low else self.positive_color
        state = localized_text('interface.score.low') if low else localized_text('interface.score.ok')
        h.fit_label(0, y, 260, display_name, 16, self.foreground_color, True)
        h.fit_label(
            440, y, 174, f'{round(field_value)}/100 · {state}', 16, color_value, True, minimum=11
        ).node().setAlign(TextNode.ARight)
        h.bar(0, y + 25, 440, 6, field_value / 100, color_value)
