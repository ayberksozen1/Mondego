"""Frame of a menu panel: breadcrumb, panel box, illustrated heading and enlarged art."""

from direct.gui import DirectGuiGlobals as DGG

from yard_sim.catalogs.facilities import (
    BUILDINGS,
    RESEARCH_TECHNOLOGIES,
    SUPPORT_BUILDINGS,
    YARD_CAPACITY_LABELS,
)
from yard_sim.catalogs.management import ADMIN_ROLES
from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.sustainability import GREEN_INSTALLATIONS
from yard_sim.catalogs.trades import ROLES, TRIAL_CREW_ROLES
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.catalogs.workshops import (
    CAREER_TIERS,
    PROJECT_SPECIALIST_ROLES,
    SHOP_TYPES,
)
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p


class _HudPanelFrame:
    """Draw the frame around a menu panel."""

    def _panel_breadcrumb(self):
        menu = self.yard_menu
        sec = menu.section_positions.get(self.tab, 0)
        title = self.TAB_TITLES[self.tab]
        if self.tab == 'calendar' and sec in (
            menu.WEATHER_FORECAST_SECTION,
            menu.CLIMATE_GUIDE_SECTION,
            menu.TIDE_GUIDE_SECTION,
            menu.WEATHER_EFFECTS_SECTION,
            menu.HOURLY_TIDE_SECTION,
            menu.MARINE_PLAN_SECTION,
            menu.MARINE_RECORD_SECTION,
        ):
            caption = {
                menu.WEATHER_FORECAST_SECTION: localized_text('weather.title'),
                menu.CLIMATE_GUIDE_SECTION: 'Weather odds',
                menu.TIDE_GUIDE_SECTION: 'Tide reference',
                menu.WEATHER_EFFECTS_SECTION: 'Operational effects',
                menu.HOURLY_TIDE_SECTION: 'Hourly tide',
                menu.MARINE_PLAN_SECTION: localized_text('marine_plan.button'),
                menu.MARINE_RECORD_SECTION: localized_text('marine_plan.record_button'),
            }[sec]
            return f'{title} › {caption}'
        if self.tab == 'facilities' and sec:
            if sec == 6 and menu.support_choice == 'research_program':
                topic = menu.research_topic
                base = localized_text('tech.tab')
                if topic == 'supercomputer':
                    return f'{base} › {localized_text("research.computer.label")}'
                if topic in RESEARCH_TECHNOLOGIES:
                    return f'{base} › {RESEARCH_TECHNOLOGIES[topic]["label"]}'
                return ''
            steps = [title, menu.facility_section_title(sec)]
            if sec == menu.CAPACITY_SECTION:
                if menu.show_mega_yard:
                    steps.append(localized_text('growth_ui.land_dry_dock'))
                elif menu.capacity_focus == 'breakwater':
                    steps.append(localized_text('breakwater_ui.title'))
            elif sec == 6 and menu.charging_panel_open:
                steps.append(localized_text('charging.title'))
            return ' › '.join(steps)
        if self.tab == 'finance':
            steps = [
                title,
                localized_text('insurance.title') if sec == menu.INSURANCE_SECTION else menu.FINANCE_SECTIONS[sec],
            ]
            if sec == 0 and menu.cash_projection_open:
                steps.append(localized_text('nav.projection'))
            elif sec == 3 and menu.finance_deposit_open:
                steps.append(localized_text('nav.deposit'))
            elif sec == 3 and menu.finance_loan_schedule_open:
                steps.append(localized_text('nav.loan_schedule'))
            return ' › '.join(steps) if sec or len(steps) > 2 else ''
        if self.tab == 'crew' and sec == menu.PROJECT_ROSTER_SECTION and menu.project_specialty_open:
            role = PROJECT_SPECIALIST_ROLES[menu.project_specialty_pick]['label']
            return f'{localized_text("staff.tab")} › {role}'
        return ''

    def _panel(self):
        x, y, w, h = self.panel_x, self.panel_y, self.panel_w, self.panel_h
        self.hot.append((x, y, w, h))
        self.rect(x + 4, y + 5, w, h, p.SHADOW + '66')
        self.rect(x - 1, y - 1, w + 2, h + 2, p.BORDER)
        self.rect(x, y, w, h, p.PANEL)
        directory = self.tab == 'more'
        heading_height = 52 if directory else 75
        self.rect(x, y, w, heading_height, p.BASE)
        self.rect(x, y, 3, heading_height, p.ACCENT)
        if directory:
            self.icon('more', x + 23, y + 15, p.ACCENT, 23, paper_padding=4)
            self.label(x + 59, y + 15, self.TAB_TITLES['more'], 23, p.TEXT, True)
        else:
            self._illustrated_panel_heading(x, y, w)
        back = self.button(
            x + w - 110, y + 10, 63, 32, localized_text('hud.panel.button.1'), self.back, enabled=not self.modal
        )
        close = self.button(x + w - 43, y + 10, 32, 32, '×', self.close_menu, enabled=not self.modal)
        if not self.modal:
            pending = self.yard_menu.cancellation
            project = self._displayed_project() if pending is not None else None
            if project and project['id'] == pending and not self.game.refit_cancellation_blocker(project):
                hint = localized_text('menu.cancel_hint')
            else:
                self.yard_menu.cancellation = None
                current = self._current_menu_view()
                destination = next(
                    (
                        menu
                        for menu in (self.interrupted_view, *reversed(self.navigation_history))
                        if menu is not None and menu != current
                    ),
                    None,
                )
                title = self.TAB_TITLES[destination[0]] if destination is not None else self.TAB_TITLES['']
                hint = localized_text('menu.back_hint').format(screen=title)
            self.explain_button(back, hint)
            self.explain_button(close, localized_text('menu.close_hint'))
        self.rect(x, y + heading_height, w, 1, p.BORDER)
        self.ox, self.oy = x + 24, y + heading_height + 11
        self.yard_menu.draw(self.tab)
        self.ox = self.oy = 0
        self.yard_menu.guide_shortcut()

    def _illustrated_panel_heading(self, x, y, w):
        personnel = self.tab in ('crew', 'administration')
        size = 32 if personnel else 42
        icon_top = y + (8 if personnel else 17)
        padding = 6 if personnel else 9
        self.icon(self.tab, x + 18 + padding, icon_top + padding, p.ACCENT, size - 2 * padding, paper_padding=padding)
        heading = self.TAB_TITLES[self.tab]
        if (
            self.tab == 'facilities'
            and self.yard_menu.section_positions.get('facilities') == 6
            and self.yard_menu.support_choice == 'research_program'
        ):
            heading = localized_text('tech.tab')
        title_size = 22 if personnel else 25
        breadcrumb = self._panel_breadcrumb()
        art_width, art_height = (92, 35) if personnel else (103, 55)
        art_x, art_y = x + w - 116 - art_width, y + (7 if personnel else 10)
        text_x = x + (62 if personnel else 72)
        text_room = art_x - text_x - 8
        title_y = y + (10 if personnel else (13 if breadcrumb else 25))
        self.fit_label(text_x, title_y, text_room, heading, title_size, p.TEXT, True, minimum=14)
        if breadcrumb:
            self.fit_label(
                text_x,
                y + (32 if personnel else 46),
                text_room,
                breadcrumb.removeprefix(heading + ' › '),
                12,
                p.MUTED,
                minimum=11,
            )
        kind, variant = self.yard_menu.visual(self.tab)
        preview = self.button(art_x, art_y, art_width, art_height, '', self.enlarge, enabled=not self.modal)
        self.art(art_x + 1, art_y + 1, art_width - 2, art_height - 2, kind, variant)
        if personnel and not self.modal:
            self.explain_button(preview, localized_text('team.enlarge'))
        symbol_y = y + (21 if personnel else 44)
        self.rect(x + w - 138, symbol_y, 19, 19, p.PAPER)
        self.centered(x + w - 138, symbol_y, 19, '+', 15, p.ACCENT, True)
        if personnel:
            self.yard_menu.team_navigation(x + 24, y + 44)

    def enlarge(self, kind=None, variant=None):
        self.detail_note = self.yard_menu.visual(self.tab) if kind is None else (kind, variant)
        self.modal = 'art-detail'
        self.refresh()

    def _art_detail(self):
        for widget in self.widgets:
            widget['state'] = DGG.DISABLED
        self.rect(0, 0, self.w, self.h, p.SHADOW + 'C9')
        w, h = 540, 362
        x, y = (self.w - w) / 2, (self.h - h) / 2
        self.rect(x, y, w, h, p.PANEL)
        self.rect(x, y, w, 3, p.ACCENT)
        kind, variant = self.detail_note
        heading_text = self.TAB_TITLES[self.tab]
        if variant is None or isinstance(variant, str):
            heading_text = self.ILLUSTRATION_TITLES.get(kind, {}).get(variant, heading_text)
        if kind == 'material' and variant in RESOURCE_INFO:
            heading_text = RESOURCE_INFO[variant]['label']
        elif kind == 'career':
            role, tier = variant
            heading_text = f'{ROLES[role]["label"]} · {CAREER_TIERS[tier]["label"]}'
        elif kind == 'admin_role':
            heading_text = ADMIN_ROLES[variant]['label']
        elif kind == 'project_specialist' and variant in PROJECT_SPECIALIST_ROLES:
            heading_text = PROJECT_SPECIALIST_ROLES[variant]['label']
        elif kind == 'technical_role':
            heading_text = self.yard_menu.technical_role_name(variant)
        elif kind == 'sea_crew':
            heading_text = TRIAL_CREW_ROLES[variant]['label']
        elif kind == 'crew_activity':
            trade = variant.removeprefix('training-')
            if trade in ROLES:
                heading_text = f'{ROLES[trade]["label"]} training'
            elif variant in ('hiring', 'engineer', 'safety_training', 'wages'):
                heading_text = localized_text(f'art_detail.title.get.{variant}.1')
        elif kind == 'lighthouse':
            heading_text = localized_text('lighthouse.title')
        elif kind == 'facility_art':
            if variant.startswith('breakwater-'):
                title = localized_text('breakwater_ui.title')
                level = localized_text('facilities.level').format(level=variant[-1])
                heading_text = f'{title} · {level}'
            elif variant.startswith(('waste-station-', 'recycling-')):
                name = (
                    'Waste storage station'
                    if variant.startswith('waste-station-')
                    else localized_text('waste_ui.recycle')
                )
                heading_text = f'{name} · Level {variant[-1]}'
            elif variant in ('guardhouse', 'fence', 'camera', 'certificate'):
                heading_text = localized_text(f'security.{variant}')
            elif variant.startswith('research-'):
                title = SUPPORT_BUILDINGS['research']['label']
                level = localized_text('facilities.level').format(level=variant[-1])
                heading_text = f'{title} · {level}'
            else:
                captions = {
                    'growth-goals': localized_text('growth.open'),
                    'construction-site': localized_text('construction.title'),
                    'drydock': localized_text('growth_ui.land_dry_dock'),
                    'charging': localized_text('charging.title'),
                    'security-campus': localized_text('security.menu'),
                }
                if variant in captions:
                    heading_text = captions[variant]
                elif variant == 'slipway':
                    heading_text = YARD_CAPACITY_LABELS['slipway']
                elif variant == 'launch-crane':
                    heading_text = YARD_CAPACITY_LABELS['launch_crane']
                elif variant == 'berth':
                    heading_text = YARD_CAPACITY_LABELS['dock']
        elif kind == 'supply_art':
            if variant in ('maintenance', 'production', 'office'):
                heading_text = localized_text(f'art_detail.title.get.{variant}.1')
            elif variant == 'agreement':
                heading_text = 'Fixed-price agreements'
            elif variant == 'offcuts':
                heading_text = localized_text('cutting.tab')
        elif kind == 'sketch' and variant in ('supplier_economy', 'supplier_fast', 'supplier_reliable'):
            supplier = {'supplier_economy': 'cheap', 'supplier_fast': 'fast', 'supplier_reliable': 'reliable'}[variant]
            heading_text = localized_text(f'suppliers.{supplier}.label.1') + ' supplier'
        elif kind in ('workshop_art', 'painting_workshop'):
            workshop, level = variant if isinstance(variant, (tuple, list)) else (variant, None)
            if kind == 'painting_workshop':
                workshop, level = 'painting', variant
            if workshop in SHOP_TYPES:
                heading_text = SHOP_TYPES[workshop]['label']
                if level is not None:
                    heading_text += ' · ' + localized_text('facilities.level').format(level=level)
        elif kind == 'support_facility':
            key, level = variant if isinstance(variant, (tuple, list)) else (variant, 1)
            if key in SUPPORT_BUILDINGS:
                heading_text = f'{self.yard_menu.support_name(key, level)} · Level {level}'
        elif kind == 'research_tech' and variant in RESEARCH_TECHNOLOGIES:
            heading_text = RESEARCH_TECHNOLOGIES[variant]['label']
        elif kind == 'research_tech' and variant == 'supercomputer':
            heading_text = localized_text('research.computer.label')
        elif kind == 'green_installation' and variant in GREEN_INSTALLATIONS:
            heading_text = GREEN_INSTALLATIONS[variant]['label']
        elif kind in ('vessel', 'vessel_catalogue') and variant in BOAT_TYPES:
            heading_text = BOAT_TYPES[variant]['name']
        elif kind == 'operation':
            heading_text = {
                'crane': localized_text('art_detail.title.get.crane.1'),
                'logistics': localized_text('art_detail.title.get.logistics.1'),
                'truck': localized_text('art_detail.title.get.truck.1'),
            }.get(variant, heading_text)
        elif kind == 'person' and variant in ROLES:
            heading_text = ROLES[variant]['label']
        elif kind == 'building' and isinstance(variant, (list, tuple)) and variant[0] in BUILDINGS:
            heading_text = f'{BUILDINGS[variant[0]]["label"]}  ·  Level {variant[1]}'
        self.label(x + 19, y + 18, heading_text, 21, p.TEXT, True)
        self.button(x + w - 49, y + 13, 34, 32, '×', self.dismiss)
        self.art(x + 18, y + 60, w - 36, h - 80, kind, variant)
