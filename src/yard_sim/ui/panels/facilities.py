"""Facilities screens and player actions."""

import textwrap
from functools import partial

from yard_sim.catalogs.facilities import (
    BUILDINGS,
    DRYDOCK_RESEARCH_LEVEL,
    FLAGSHIP_RESEARCH_LEVEL,
    SUPPORT_BUILDINGS,
    UPGRADES,
)
from yard_sim.catalogs.quality import (
    CHARGING_AIR_LIMIT,
    CHARGING_BUILD_DAYS,
    CHARGING_DAILY_KWH,
    CHARGING_STATION_COST,
)
from yard_sim.catalogs.safety import (
    BREAKWATER_LEVELS,
    CAMERA_PRICE,
    NAVAL_SECURITY_REQUIREMENTS,
    NAVAL_SECURITY_SPECS,
)
from yard_sim.presentation.labels import display_weather
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p


class FacilitiesMenu:
    def select_building(self, key):
        if key in self.g.buildings:
            self.selected_building = key
            self.section_positions['facilities'] = self.FACILITY_BUILDINGS_SECTION

    def facilities_panel(self):
        sec = self.section_positions.get('facilities', 0)
        if sec == 0:
            self.facility_overview()
            return
        if sec == 6 and self.support_choice == 'research_program':
            self.research_program_panel()
            return
        self.facility_navigation(sec)
        if sec == 6:
            self.support_facilities()
        elif sec == self.CAPACITY_SECTION:
            if self.show_mega_yard:
                self.mega_yard_panel()
            elif self.capacity_focus == 'breakwater':
                self.breakwater_panel()
            else:
                self.yard_capacity_panel()
        elif sec == 4:
            self.shared_crane_areas()
        elif sec == 3:
            self.green_facilities_panel()
        elif sec == 1:
            self.berth_count()
        elif sec == 2:
            self.maintenance_panel()
        elif sec == self.FACILITY_BUILDINGS_SECTION:
            self.facility_buildings()
        elif sec == self.NAVAL_SECURITY_SECTION:
            self.yard_security_panel()
        elif sec == self.GROWTH_SECTION:
            self.growth_goal_panel()
        elif sec == self.CAPACITY_PREVIEW_SECTION:
            self.capacity_preview_panel()
        elif sec == self.FACILITY_CONSTRUCTION_SECTION:
            self.facility_construction_panel()
        elif sec == self.LIGHTHOUSE_SECTION:
            self.lighthouse_panel()

    def facility_overview(self):
        g, h = self.g, self.h
        site_count = len(g.facility_construction_sites())
        sites = '1 active site' if site_count == 1 else f'{site_count} active sites'

        def section(index):
            return partial(self.change_section, 'facilities', index)

        groups = (
            (
                'Buildings & maintenance',
                (
                    (
                        ('building', ('workshop', g.buildings['workshop'])),
                        'Main buildings',
                        'Hall, warehouse, offices',
                        section(self.FACILITY_BUILDINGS_SECTION),
                    ),
                    (
                        ('workshop_art', ('fabrication', g.shop_levels['fabrication'])),
                        'Workshops',
                        'Metal, paint & wood',
                        section(4),
                    ),
                    (('supply_art', 'maintenance'), 'Maintenance', 'Inspect & repair', section(2)),
                    (('facility_art', 'construction-site'), 'Construction', sites, self.open_facility_construction),
                ),
            ),
            (
                'Harbor development',
                (
                    (
                        ('panel_art', 'capacity'),
                        'Yard capacity',
                        'Crane, berths & docks',
                        section(self.CAPACITY_SECTION),
                    ),
                    (('facility_art', 'growth-goals'), 'Growth goals', 'Next yard expansion', self.open_growth_goal),
                    (
                        self.breakwater_art(max(1, g.breakwater_level)),
                        'Breakwater',
                        'Shelter from waves',
                        self.open_breakwater,
                    ),
                    (('lighthouse', g.lighthouse_style), 'Lighthouse', 'Tower appearance', self.open_lighthouse),
                ),
            ),
            (
                'Research & services',
                (
                    (
                        ('facility_art', f'research-{max(1, g.research_level)}'),
                        'Research center',
                        'Lab & technology',
                        self.open_research_building,
                    ),
                    (
                        self.support_art('canteen', g.support_buildings['canteen']['level']),
                        'Support facilities',
                        'Dining, health & more',
                        partial(h.open, 'facilities', 6, support_choice='canteen', charging_panel_open=False),
                    ),
                    (('green_installation', 'wind'), 'Energy & water', 'Power & treatment', section(3)),
                    (
                        ('facility_art', 'security-campus'),
                        'Naval certification',
                        'Secure naval contracts',
                        self.open_yard_security,
                    ),
                ),
            ),
        )
        for row, (title, cards) in enumerate(groups):
            self.directory_group(5 + 167 * row, title, cards, 64)

    def facility_section_title(self, sec):
        titles = {
            1: localized_text('menus.facilities.section.tab_labels.2'),
            2: localized_text('menus.facilities.section.tab_labels.3'),
            3: localized_text('menus.facilities.section.tab_labels.4'),
            4: localized_text('menus.facilities.section.tab_labels.5'),
            self.CAPACITY_SECTION: localized_text('menus.facilities.section.tab_labels.6'),
            6: (
                SUPPORT_BUILDINGS['research']['label']
                if self.support_choice == 'research'
                else localized_text('facilities.support')
            ),
            self.FACILITY_BUILDINGS_SECTION: localized_text('menus.facilities.section.tab_labels.1'),
            self.NAVAL_SECURITY_SECTION: localized_text('security.menu'),
            self.GROWTH_SECTION: localized_text('growth.open'),
            self.CAPACITY_PREVIEW_SECTION: localized_text('growth.preview'),
            self.FACILITY_CONSTRUCTION_SECTION: localized_text('construction.title'),
            self.LIGHTHOUSE_SECTION: localized_text('lighthouse.title'),
        }
        return titles[sec]

    def facility_navigation(self, sec):
        h = self.h
        h.button(
            0,
            0,
            115,
            32,
            localized_text('facilities.home'),
            partial(self.change_section, 'facilities', 0, returning_to_menu=True),
        )
        h.fit_label(127, 8, 186 if sec == 4 else 312, self.facility_section_title(sec), 16, self.foreground_color, True)
        if sec == 4:
            h.button(
                321,
                0,
                119,
                32,
                localized_text('menus.facilities.section.tab_labels.1'),
                partial(self.change_section, 'facilities', self.FACILITY_BUILDINGS_SECTION),
            )

    def facility_construction_rows(self):
        return sorted(
            self.g.facility_construction_sites(), key=lambda row: (row['ready_day'], row['name'], row['ordered_day'])
        )

    def open_facility_construction(self):
        self.h.open(
            'facilities',
            self.FACILITY_CONSTRUCTION_SECTION,
            construction_site_pick=None,
            page_positions={'facility_construction': 0},
        )

    def open_construction_site(self, kind, key):
        for index, row in enumerate(self.facility_construction_rows()):
            if (row['kind'], row['key']) == (kind, key):
                page = index // self.FACILITY_CONSTRUCTION_ROWS
                self.h.open(
                    'facilities',
                    self.FACILITY_CONSTRUCTION_SECTION,
                    construction_site_pick=(kind, key),
                    page_positions={'facility_construction': page},
                )
                return True
        return False

    @staticmethod
    def facility_construction_caption(site):
        phase = localized_text(f'construction.phase.{site["phase"]}')
        return localized_text('construction.stage_and_eta').format(
            stage=phase, day=site['ready_day'], percent=int(site['progress'] * 100)
        )

    def facility_construction_progress(self, site, x, y, width):
        h = self.h
        h.fit_label(x, y, width, self.facility_construction_caption(site), 13, self.muted_color, minimum=10)
        h.bar(x, y + 22, width, 4, site['progress'], self.accent_color)

    def facility_construction_panel(self):
        h = self.h
        rows = self.facility_construction_rows()
        if not rows:
            h.fit_label(0, 64, 440, localized_text('construction.empty'), 20, self.foreground_color, True)
            h.label(0, 103, localized_text('construction.empty_hint'), 15, self.muted_color, wrap=423)
            return
        h.fit_label(0, 50, 440, localized_text('construction.dashboard_hint'), 14, self.muted_color)
        start = self.draw_pagination('facility_construction', len(rows), self.FACILITY_CONSTRUCTION_ROWS)
        for index, site in enumerate(rows[start : start + self.FACILITY_CONSTRUCTION_ROWS]):
            y = 79 + index * 64
            kind, key = site['kind'], site['key']
            selected = self.construction_site_pick == (kind, key)
            h.rect(0, y, 440, 60, p.SELECTED if selected else self.background_color)
            if selected:
                h.rect(0, y, 3, 60, self.accent_color)
            title = localized_text('construction.site_level').format(name=site['name'], level=site['level'])
            h.fit_label(9, y + 5, 295, title, 16, self.foreground_color, True, minimum=12)
            self.facility_construction_progress(site, 9, y + 27, 295)
            viewer = partial(h.app.focus_construction_site, kind, key)
            button = h.button(
                320,
                y + 13,
                111,
                32,
                localized_text('construction.view_site'),
                viewer,
                'primary' if selected else 'normal',
            )
            h.explain_button(button, title)

    def facility_buildings(self):
        g, h = self.g, self.h
        for i, (k, detail) in enumerate(BUILDINGS.items()):
            y = 58 + i * 74
            level = g.buildings[k]
            pending = g.facility_construction_site('building', k)
            caption = f'Level {level}/{detail["max_level"]}'
            if pending:
                caption += ' · ' + localized_text('construction.underway')
            self.draw_card(
                0,
                y,
                440,
                66,
                'building',
                (k, level),
                detail['label'],
                partial(self.select_list_item, 'selected_building', k),
                self.selected_building == k,
                caption,
                artwork_width=90,
            )
        k = self.selected_building
        d = BUILDINGS[k]
        level = g.buildings[k]
        self.heading_row(299, localized_text('menus.facilities.heading.1'))
        self.display_caption(0, 329, d['label'], 23, bold_font=True)
        self.draw_paragraph(0, 365, textwrap.wrap(d['description'], width=49), 15)
        if site := g.facility_construction_site('building', k):
            self.facility_construction_progress(site, 0, 421, 440)
            h.button(
                0,
                469,
                176,
                38,
                localized_text('construction.view_site'),
                partial(h.app.focus_construction_site, 'building', k),
                'primary',
            )
            h.button(
                184,
                469,
                256,
                38,
                localized_text('construction.title'),
                partial(self.open_construction_site, 'building', k),
            )
            return
        limit = level >= d['max_level']
        field_value = g.building_cost(k)
        days = g.facility_construction_duration('building', k)
        deadline = g.investment_deadline_reason(g.day + days)
        upgrade_note = (
            localized_text('menus.facilities.text_line.1')
            if limit
            else deadline
            or localized_text('construction.upgrade_quote').format(
                level=level + 1, cost=self.format_euros(field_value), days=days
            )
        )
        tone = self.positive_color if limit else self.warning_color if deadline else self.muted_color
        h.fit_label(0, 422, 440, upgrade_note, 15, tone)
        h.button(0, 469, 176, 38, localized_text('menus.facilities.button.1'), partial(h.focus_building, k))
        upgrade = h.button(
            184,
            469,
            256,
            38,
            localized_text('menus.facilities.button.2')
            if limit
            else localized_text('menus.facilities.button.3') + self.format_euros(field_value),
            self.act(g.upgrade_building, k),
            'primary',
            not limit and not deadline and g.cash >= field_value and g._check_open(),
        )
        if deadline and not limit:
            h.explain_button(upgrade, deadline)
        elif g._check_open() and not limit and g.cash < field_value:
            self.investment_cash_hint(upgrade, field_value, 446)

    def open_breakwater(self):
        self.h.open('facilities', self.CAPACITY_SECTION, show_mega_yard=False, capacity_focus='breakwater')

    def open_lighthouse(self):
        self.h.open('facilities', self.LIGHTHOUSE_SECTION)

    def lighthouse_panel(self):
        g, h = self.g, self.h
        self.heading_row(48, localized_text('lighthouse.heading'))
        h.fit_label(0, 72, 285, localized_text('lighthouse.note'), 13, self.muted_color)
        h.button(300, 64, 140, 29, localized_text('lighthouse.view'), h.app.focus_lighthouse)
        for level in (1, 2, 3):
            y = 105 + (level - 1) * 113
            selected = g.lighthouse_style == level
            button = h.button(
                0, y, 440, 106, '', self.act(g.set_lighthouse_style, level), 'selected' if selected else 'normal'
            )
            h.art(7, y + 10, 85, 84, 'lighthouse', level)
            h.fit_label(104, y + 11, 326, localized_text(f'lighthouse.level{level}'), 18, self.foreground_color, True)
            h.label(104, y + 37, localized_text(f'lighthouse.detail{level}'), 13, self.muted_color, wrap=320)
            h.fit_label(
                104,
                y + 78,
                326,
                localized_text('lighthouse.selected' if selected else 'lighthouse.select'),
                13,
                self.positive_color if selected else self.accent_color,
                True,
            )
            h.explain_button(button, localized_text('lighthouse.note'))
        h.button(0, 469, 151, 38, localized_text('crane.back'), h.back)
        h.button(
            160,
            469,
            280,
            38,
            localized_text('lighthouse.original'),
            self.act(g.set_lighthouse_style, 0),
            'normal',
            g.lighthouse_style != 0,
        )

    def open_yard_security(self):
        self.h.open('facilities', self.NAVAL_SECURITY_SECTION)

    def yard_security_panel(self):
        g, h = self.g, self.h
        state = g.naval_security_status()
        titles = {key: localized_text(f'security.{key}') for key in NAVAL_SECURITY_REQUIREMENTS}
        total = len(titles)
        ready = total - len(state['missing'])
        h.fit_label(0, 43, 440, localized_text('security.instructions'), 14, self.muted_color)
        progress = localized_text('security.progress').format(ready=ready, total=total)
        h.fit_label(0, 66, 440, progress, 17, self.foreground_color, True)
        h.bar(0, 90, 440, 4, ready / total, self.accent_color)
        for index, (key, title) in enumerate(titles.items()):
            self.naval_security_requirement(105 + index * 70, key, title, state[key])

        self.naval_certificate_panel(state, titles)
        h.button(0, 473, 214, 34, localized_text('security.view_checkpoint'), h.app.focus_security)
        if state['active']:
            h.button(226, 473, 214, 34, localized_text('security.view_patrol'), h.app.focus_naval_patrol)

    def naval_security_requirement(self, y, key, title, row):
        g, h = self.g, self.h
        action, caption, detail, cost = None, '', '', 0
        deadline = ''
        if row['ready']:
            status = localized_text('security.inspection_ready')
        elif row['ready_day']:
            status = localized_text('security.building').format(day=row['ready_day'])
        elif key == 'camera':
            if g.cameras['installed']:
                status = localized_text('security.cameras_off')
                caption = localized_text('security.enable_camera')
                action = self.act(g.toggle_cameras)
            else:
                status = localized_text('security.not_installed')
                caption = localized_text('security.install_camera')
                action = self.act(g.install_cameras)
                cost = CAMERA_PRICE
                detail = self.format_euros(cost)
        else:
            status = localized_text('security.not_built')
            caption = localized_text(f'security.build_{key}')
            action = self.act(g.order_naval_security, key)
            cost, days = NAVAL_SECURITY_SPECS[key]
            deadline = g.investment_deadline_reason(g.day + days)
            detail = localized_text('security.cost_days').format(cost=self.format_euros(cost), days=days)

        tone = self.positive_color if row['ready'] else self.warning_color
        h.rect(0, y, 440, 62, self.background_color)
        h.rect(0, y, 3, 62, tone)
        h.art(9, y + 3, 62, 56, 'facility_art', key)
        h.fit_label(80, y + (6 if detail else 10), 205 if action else 345, title, 16, self.foreground_color, True)
        h.fit_label(80, y + (25 if detail else 34), 205 if action else 345, status, 13, tone, True)
        if action is not None:
            affordable = not cost or g.cash >= cost
            button = h.button(
                290, y + 15, 140, 33, caption, action, 'primary', g._check_open() and not deadline and affordable
            )
            if not g._check_open():
                h.explain_button(button, g.operation_stop_reason())
            elif deadline:
                detail = deadline
                h.explain_button(button, deadline)
            elif not affordable:
                detail = self.investment_cash_text(cost)
                h.explain_button(button, *h._money_for_button(cost))
        if detail:
            h.fit_label(80, y + 43, 205, detail, 12, self.muted_color)

    def naval_certificate_panel(self, state, titles):
        g, h = self.g, self.h
        certificate = state['certificate']
        missing = ', '.join(titles[key] for key in state['missing'])
        cost, days = NAVAL_SECURITY_SPECS['certificate']
        deadline = g.investment_deadline_reason(g.day + days)
        enabled = g._check_open() and not missing and not deadline and g.cash >= cost
        if state['active']:
            status = localized_text('security.issued').format(day=certificate['issued_day'])
            note = localized_text('security.eligible')
        elif certificate['ready']:
            status = localized_text('security.certification_suspended')
            note = localized_text('security.restore').format(items=missing)
        elif certificate['reviewed']:
            status = localized_text('security.on_hold')
            note = localized_text('security.restore').format(items=missing)
        elif day := certificate['ready_day']:
            status = localized_text('security.inspection_day').format(day=day)
            note = (
                localized_text('security.restore').format(items=missing)
                if missing
                else localized_text('security.awaiting_inspection')
            )
        else:
            status = localized_text('security.can_apply' if enabled else 'security.blocked')
            if not g._check_open():
                note = g.operation_stop_reason()
            elif missing:
                note = localized_text('security.missing').format(items=missing)
            else:
                note = deadline or localized_text('security.application')

        tone = self.positive_color if state['active'] else self.warning_color
        h.rect(0, 319, 440, 143, self.background_color)
        h.rect(0, 319, 3, 143, tone)
        h.art(9, 327, 62, 53, 'facility_art', 'certificate')
        h.fit_label(80, 328, 345, localized_text('security.certificate'), 18, self.foreground_color, True)
        h.fit_label(80, 353, 345, status, 16, tone, True)
        h.fit_label(12, 390, 416, note, 13, self.muted_color)
        if not certificate['ready_day']:
            caption = localized_text('security.inspection_apply')
            button = h.button(
                260, 418, 168, 33, caption, self.act(g.order_naval_security, 'certificate'), 'primary', enabled
            )
            terms = localized_text('security.cost_days').format(cost=self.format_euros(cost), days=days)
            if not g._check_open():
                h.explain_button(button, g.operation_stop_reason())
            elif missing or deadline:
                h.explain_button(button, note)
            elif g.cash < cost:
                terms = self.investment_cash_text(cost)
                h.explain_button(button, *h._money_for_button(cost))
            h.fit_label(12, 425, 238, terms, 13, self.muted_color)

    @staticmethod
    def breakwater_art(level):
        return ('facility_art', f'breakwater-{level}')

    def breakwater_panel(self):
        g, h = self.g, self.h
        state = g.breakwater_status()
        protection = self.numeric_text(100 * state['protection'])
        self.heading_row(54, localized_text('breakwater_ui.title'))
        self.display_caption(
            0, 81, localized_text('breakwater_ui.level').format(level=state['level']), 23, bold_font=True
        )
        h.label(0, 116, localized_text('breakwater_ui.description'), 14, self.muted_color, wrap=224)
        next_level = state['pending_level'] or state['next_level']
        preview_level = next_level or state['level']
        art = self.breakwater_art(preview_level)
        h.button(236, 52, 204, 95, '', partial(h.enlarge, *art))
        h.art(237, 53, 202, 93, *art)
        self.display_caption(
            244, 151, localized_text('facilities.level').format(level=preview_level), 12, self.muted_color
        )
        self.schedule_rule(173)
        self.heading_row(185, localized_text('breakwater_ui.harbour'))
        today = display_weather(g.weather)
        tomorrow = display_weather(g.weather_forecast())
        weather = localized_text('breakwater_ui.weather').format(today=today, tomorrow=tomorrow)
        h.fit_label(0, 211, 440, weather, 15, self.foreground_color)
        self.display_caption(
            0,
            239,
            localized_text('breakwater_ui.protection').format(percent=protection),
            16,
            self.positive_color if state['level'] else self.muted_color,
        )
        exposure = self.numeric_text(state['wave_exposure'], 2)
        h.label(0, 267, localized_text('breakwater_ui.wear').format(points=exposure), 14, self.muted_color, wrap=435)
        self.schedule_rule(310)
        self.heading_row(325, localized_text('breakwater_ui.investment'))
        h.button(0, 469, 150, 38, localized_text('crane.back'), h.back)
        if next_level:
            benefit = self.numeric_text(100 * BREAKWATER_LEVELS[next_level]['protection'])
            self.display_caption(
                0, 425, localized_text('breakwater_ui.next_benefit').format(percent=benefit), 14, self.positive_color
            )
        if state['pending_level']:
            self.display_caption(
                0,
                354,
                localized_text('breakwater_ui.pending').format(level=state['pending_level']),
                19,
                self.warning_color,
                True,
            )
            remaining = max(0, state['ready_day'] - g.day)
            self.display_caption(
                0,
                391,
                localized_text('breakwater_ui.completion').format(day=state['ready_day'], remaining=remaining),
                15,
                self.muted_color,
            )
        elif next_level:
            price = self.format_euros(state['cost'])
            summary = localized_text('breakwater_ui.offer').format(level=next_level, price=price, days=state['days'])
            self.display_caption(0, 354, summary, 18, self.foreground_color, True)
            if state['reason']:
                h.label(0, 391, state['reason'], 14, self.warning_color, wrap=435)
            command = (
                localized_text('breakwater_ui.upgrade') if state['level'] else localized_text('breakwater_ui.build')
            )
            buy = h.button(
                162,
                469,
                278,
                38,
                command.format(price=price),
                self.act(g.order_breakwater),
                'primary',
                state['can_order'],
            )
            if state['reason']:
                h.explain_button(buy, state['reason'])
        else:
            self.display_caption(0, 354, localized_text('breakwater_ui.completed'), 18, self.positive_color, True)

    def support_name(self, key, level):
        if key == 'clinic':
            return self.g.clinic_level_label(max(1, level))
        return SUPPORT_BUILDINGS[key]['label']

    def support_art(self, key, level):
        return ('support_facility', (key, max(1, level)))

    def open_charging_station(self):
        self.h.open('facilities', 6, support_choice='parking', charging_panel_open=True)

    def charging_station_panel(self):
        g, h = self.g, self.h
        self.heading_row(53, localized_text('charging.category'))
        self.display_caption(0, 80, localized_text('charging.title'), 25, bold_font=True)
        h.label(0, 123, localized_text('charging.description'), 15, self.muted_color, wrap=238)
        h.art(259, 70, 181, 105, 'facility_art', 'charging')
        self.schedule_rule(188)
        investment = localized_text('charging.investment').format(
            cost=self.format_euros(CHARGING_STATION_COST), days=CHARGING_BUILD_DAYS
        )
        impact = localized_text('charging.impact').format(
            kwh=self.numeric_text(CHARGING_DAILY_KWH), reduction=self.numeric_text(CHARGING_AIR_LIMIT, 2)
        )
        self.display_caption(0, 208, investment, 16, self.foreground_color, True)
        h.label(0, 247, impact, 15, self.muted_color, wrap=436)
        self.schedule_rule(294)
        station = g.charging_station
        if g.charging_station_active:
            self.display_caption(0, 313, localized_text('charging.active'), 20, self.positive_color, True)
            avoided = self.numeric_text(g.air_day['charging_avoided'], 2)
            self.display_caption(
                0, 351, localized_text('charging.last_shift').format(avoided=avoided), 15, self.muted_color
            )
        elif station:
            message = localized_text('charging.pending').format(day=station['ready_day'])
            self.display_caption(0, 313, message, 17, self.warning_color, True)
        else:
            blocker = g.charging_station_blocker()
            if blocker:
                h.label(0, 317, blocker, 15, self.warning_color, wrap=436)
            order = h.button(
                224,
                467,
                216,
                38,
                localized_text('charging.build'),
                self.act(g.install_charging_station),
                'primary',
                not blocker,
            )
            if blocker == localized_text('game.build_support.4'):
                h.explain_button(order, *h._money_for_button(CHARGING_STATION_COST))
            else:
                h.explain_button(order, blocker)
        h.button(0, 467, 216, 38, localized_text('crane.back'), h.back)

    def support_facilities(self):
        g, h = self.g, self.h
        selected = self.support_choice
        if selected not in SUPPORT_BUILDINGS:
            selected = 'canteen'
        if selected != 'parking':
            self.charging_panel_open = False
        elif self.charging_panel_open:
            self.charging_station_panel()
            return
        research = selected == 'research'
        worker_area = selected in self.WORKER_FACILITIES
        state = g.support_buildings[selected]
        spec = SUPPORT_BUILDINGS[selected]
        level = state['level']
        if research:
            self.research_centre_levels(state, spec['levels'])
        else:
            self.support_facility_cards(selected)
        complete = level == len(spec['levels'])
        next_profile = spec['levels'][level] if not complete else None
        current_profile = spec['levels'][level - 1] if level else None
        if worker_area:
            if selected == 'cafe':
                hint = localized_text('campus.cafe.hint')
            elif selected == 'social_housing':
                hint = localized_text('campus.housing.hint')
            else:
                hint = localized_text('campus.clinic.hint')
            h.label(0, 238, hint, 14, self.muted_color, wrap=438)

        title_width = 197 if selected == 'parking' else 243 if research else 440
        h.fit_label(0, 285, title_width, self.support_name(selected, level), 22, self.foreground_color, True)
        if selected == 'parking':
            if g.charging_station_active:
                caption = localized_text('charging.short_active')
            elif g.charging_station:
                caption = localized_text('charging.short_pending')
            else:
                caption = localized_text('charging.short_unbuilt')
            h.button(205, 282, 235, 34, caption, self.open_charging_station, 'primary')
        if research:
            path = localized_text('growth_ui.research_path').format(
                drydock=DRYDOCK_RESEARCH_LEVEL, flagship=FLAGSHIP_RESEARCH_LEVEL
            )
            h.fit_label(0, 316, 440, path, 12, self.accent_color, True)
            program = h.button(
                251,
                282,
                189,
                34,
                localized_text('research_ui.entry'),
                self.open_research_program,
                'primary',
                bool(level and g.RESEARCH_PROGRAM_ENABLED),
            )
            if not level or not g.RESEARCH_PROGRAM_ENABLED:
                h.explain_button(program, localized_text('research_ui.inactive'))
        describe = partial(self.worker_support_text, selected) if worker_area else self.support_profile_text
        current = describe(current_profile) if current_profile else localized_text('menus.support_facilities.current.1')
        h.label(0, 336 if research else 321, current, 14, self.muted_color, wrap=438)
        deadline = ''
        if next_profile:
            label = localized_text('menus.support_facilities.heading.1')
            if selected == 'clinic' and level == 1:
                label = localized_text('campus.clinic.next')
            self.heading_row(365, label)
            description = describe(next_profile)
            h.label(0, 386, description, 14, self.foreground_color, wrap=438)
            if state['ready_day']:
                price_line = localized_text('campus.pending').format(day=state['ready_day'])
            else:
                deadline = g.investment_deadline_reason(g.day + next_profile['days'])
                price_line = deadline or localized_text('campus.investment').format(
                    cost=self.format_euros(next_profile['cost']), days=next_profile['days']
                )
                if not deadline and g.cash < next_profile['cost']:
                    price_line += ' · ' + self.investment_cash_text(next_profile['cost'])
            h.fit_label(0, 442, 440, price_line, 14, self.warning_color if deadline else self.muted_color)
        elif complete:
            self.display_caption(
                0, 374, localized_text('menus.support_facilities.text_line.1'), 14, self.positive_color
            )
        if state['ready_day']:
            button = localized_text('menus.support_facilities.button.1')
        elif complete:
            button = localized_text('menus.support_facilities.button.2')
        elif level:
            price = self.format_euros(next_profile['cost'])
            button = (
                localized_text('campus.upgrade').format(cost=price)
                if worker_area
                else localized_text('menus.support_facilities.button.3') + price
            )
        else:
            price = self.format_euros(next_profile['cost'])
            button = (
                localized_text('campus.build').format(cost=price)
                if worker_area
                else localized_text('menus.support_facilities.button.4') + price
            )
        h.button(
            0, 469, 155, 38, localized_text('menus.support_facilities.button.5'), partial(h.focus_building, selected)
        )
        build_button = h.button(
            163,
            469,
            277,
            38,
            button,
            self.act(g.build_support, selected),
            'primary',
            g._check_open()
            and not state['ready_day']
            and bool(next_profile)
            and not deadline
            and g.cash >= next_profile['cost'],
        )
        if state['ready_day']:
            h.explain_button(build_button, localized_text('menus.support_facilities.explain_button.1'))
        elif complete:
            h.explain_button(build_button, localized_text('menus.support_facilities.explain_button.2'))
        elif deadline:
            h.explain_button(build_button, deadline)
        elif g._check_open() and g.cash < next_profile['cost']:
            message, link = h._money_for_button(next_profile['cost'])
            h.explain_button(build_button, message, link)

    def support_facility_cards(self, selected):
        for index, key in enumerate(self.CAMPUS_FACILITIES):
            state = self.g.support_buildings[key]
            total = len(SUPPORT_BUILDINGS[key]['levels'])
            level = state['level']
            if state['ready_day']:
                detail = localized_text('campus.state.construction').format(
                    level=level + 1, total=total, day=state['ready_day']
                )
            elif not level:
                detail = localized_text('campus.state.unbuilt')
            else:
                detail = localized_text('campus.state.level').format(level=level, total=total)
            self.draw_card(
                index % 2 * 224,
                48 + index // 2 * 62,
                216,
                55,
                *self.support_art(key, level),
                self.support_name(key, level),
                partial(self.select_list_item, 'support_choice', key),
                key == selected,
                detail,
                artwork_width=61,
            )

    def worker_support_text(self, key, profile):
        g = self.g
        upkeep = self.format_euros(profile['upkeep'])
        if key == 'clinic':
            risk = self.numeric_text(100 * (1 - profile['accident_factor']))
            return localized_text('campus.clinic.effect').format(
                risk=risk,
                upkeep=upkeep,
                speed=self.numeric_text(profile['rehab_rate'], 2),
                shifts=profile['fire_recovery_shifts'],
            )
        coverage = g._staff_coverage(profile)
        mood = self.numeric_text(profile['satisfaction'] * coverage, 1)
        covered = min(g.workers, profile['staff_capacity'])
        detail = localized_text('campus.coverage').format(
            covered=covered, total=g.workers, capacity=profile['staff_capacity'], mood=mood
        )
        cost = localized_text('campus.upkeep').format(upkeep=upkeep)
        if key == 'social_housing':
            recovery = self.numeric_text(100 * profile['rehabilitation'] * coverage, 1)
            cost = localized_text('campus.housing.recovery').format(recovery=recovery, upkeep=upkeep)
        return detail + '\n' + cost

    def support_profile_text(self, profile):
        if 'risk_factor' in profile:
            benefits = localized_text('menus.support_profile_text.benefits.1')
            costs = localized_text('menus.support_profile_text.costs.1')
            return (
                benefits.format(
                    risk=round((1 - profile['risk_factor']) * 100),
                    damage=round((1 - profile['damage_factor']) * 100),
                    time=self.g.fire_closure_text(profile['closure_days']),
                )
                + '\n'
                + costs.format(cost=self.format_euros(profile['upkeep']))
            )
        if 'production_bonus' in profile:
            percent = round(100 * profile['production_bonus'])
            saving = self.format_euros(profile['savings'])
            return f'Production speed +{percent}% · Daily savings {saving}'
        mood, rep, upkeep = profile['satisfaction'], profile['reputation'], self.format_euros(profile['upkeep'])
        return f'Morale +{mood} · Reputation +{rep} on opening · Upkeep {upkeep}/day'

    def select_support_facility(self, key):
        self.support_choice = key
        self.section_positions['facilities'] = 6

    def upgrade_investment(self):
        g, h = self.g, self.h
        key = self.selected_upgrade
        spec = UPGRADES[key]
        level = g.upgrades[key]
        maximum = spec['max_level']
        cost = g.upgrade_cost(key)
        days = g.facility_construction_duration('berth', g.bays) if key == 'bay' else 0
        deadline = g.investment_deadline_reason(g.day + days)
        h.art(0, 52, 120, 92, *self.upgrade_illustration(key))
        self.display_caption(140, 60, spec['label'], 22, bold_font=True)
        self.display_caption(140, 108, f'Level {level}/{maximum}', 17, self.foreground_color, True)
        h.bar(140, 138, 300, 7, level / maximum)
        self.schedule_rule(174)
        h.label(0, 202, spec['description'], 17, self.muted_color, wrap=434)
        purchase = h.button(
            0,
            272,
            440,
            41,
            localized_text('menus.investment.button.1')
            if level >= maximum
            else localized_text('menus.investment.button.2') + self.format_euros(cost),
            self.act(g.buy_upgrade, key),
            'primary',
            level < maximum and not deadline and g.cash >= cost and g._check_open(),
        )
        if deadline and level < maximum:
            h.explain_button(purchase, deadline)
        elif g._check_open() and level < maximum and g.cash < cost:
            self.investment_cash_hint(purchase, cost, 328)

    def investment_cash_text(self, cost):
        return localized_text('interface.cash_short').format(amount=self.format_euros(cost - self.g.cash))

    def investment_cash_hint(self, button, cost, y):
        self.h.fit_label(0, y, 440, self.investment_cash_text(cost), 13, self.warning_color, True)
        self.h.explain_button(button, *self.h._money_for_button(cost))

    def open_workshop(self, key):
        self.h.open('facilities', 4, workshop_pick=key)

    def view_workshop_in_yard(self, key):
        self.h.app.focus_shop(key)
        self.h.open('')
