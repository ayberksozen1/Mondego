"""Menu search: match a query such as "hire diver" to the screen that handles it."""

from functools import lru_cache, partial
from unicodedata import combining, normalize

from direct.gui import DirectGuiGlobals as DGG
from direct.gui.DirectGui import DirectEntry

from yard_sim.catalogs.facilities import SUPPORT_BUILDINGS
from yard_sim.catalogs.management import ADMIN_ROLES
from yard_sim.catalogs.materials import ENGINE_MODELS, GENERATOR_MODELS, RESOURCE_INFO
from yard_sim.catalogs.performance import YARD_PERFORMANCE_TITLE
from yard_sim.catalogs.workshops import PROJECT_SPECIALIST_ROLES
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p
from yard_sim.ui.personnel_guide import PERSONNEL_GUIDE
from yard_sim.ui.style import _button_text_width, hud_color


class MenuSearch:
    """Live navigation results in the port's search dialog."""

    RESULT_COUNT = 6
    SUGGESTED = ('today', 'contracts', 'assign-crew', 'buy-materials', 'maintenance', 'help')
    TRADE_SEARCH_TERMS = {
        'trade_hull': 'welder',
        'trade_laminate': 'laminator composites technician',
        'trade_mechanical': 'mechanic',
        'trade_electrical': 'electrician',
        'trade_carpentry': 'carpenter',
    }

    def __init__(self, hud):
        self.hud = hud
        self.entry = None
        self.query = ''
        self.caret = 0
        self.items = ()
        self.choices = []
        self.match_count = 0
        self.rows = []

    @staticmethod
    @lru_cache(maxsize=256)
    def normalize(text):
        plain = normalize('NFKD', text.casefold().replace('ı', 'i'))
        return ' '.join(''.join(c if c.isalnum() else ' ' for c in plain if not combining(c)).split())

    def destinations(self):
        titles = self.hud.TAB_TITLES
        roster = f'{titles["crew"]} › {localized_text("staff.tab")}'
        employment = 'hire recruit employ dismiss fire remove staff'
        return [
            *self._help_destinations(titles),
            *self._facility_building_destinations(titles),
            *self._facility_service_destinations(titles),
            *self._finance_destinations(titles),
            *self._impact_destinations(titles),
            *self._calendar_destinations(titles),
            *self._operations_destinations(titles),
            *self._crew_and_stock_destinations(titles, employment),
            *self._team_destinations(titles, roster, employment),
            *self._material_destinations(titles),
            *self._staff_role_destinations(titles, roster, employment),
            *self._navigation_destinations(titles),
        ]

    def _help_destinations(self, titles):
        """Return the start, help and guide destinations."""
        h, menu = self.hud, self.hud.yard_menu
        return [
            ('today', titles['today'], titles[''], localized_text('search.alias.today'), partial(h.open, 'today', 0)),
            ('help', titles['help'], '', localized_text('help.search.start'), h.open_help),
            (
                'delivery',
                localized_text('menus.help.section.tab_labels.1'),
                titles['help'],
                localized_text('search.alias.delivery'),
                partial(h.open, 'help', 0, boat_catalog_pick=None),
            ),
            (
                'help-controls',
                localized_text('menus.help.section.tab_labels.2'),
                titles['help'],
                localized_text('help.search.controls'),
                partial(h.open, 'help', 1, boat_catalog_pick=None),
            ),
            (
                'personnel-guide',
                'Personnel guide',
                titles['help'],
                'staff directory roles employees duties',
                menu.open_personnel_guide,
            ),
            (
                'boat-catalogue',
                localized_text('menus.help.section.tab_labels.5'),
                titles['help'],
                localized_text('help.search.catalogue'),
                partial(h.open, 'help', menu.BOAT_CATALOG_SECTION, boat_catalog_pick=None),
            ),
        ]

    def _facility_building_destinations(self, titles):
        """Return the yard building and expansion destinations of the facilities menu."""
        h, menu = self.hud, self.hud.yard_menu
        facilities = titles['facilities']
        return [
            (
                'main-buildings',
                'Main buildings',
                facilities,
                'shipbuilding hall warehouse administration offices',
                partial(menu.change_section, 'facilities', menu.FACILITY_BUILDINGS_SECTION),
            ),
            (
                'workshops',
                'Workshops',
                facilities,
                'metal fabrication paint carpentry woodworking',
                partial(menu.change_section, 'facilities', 4),
            ),
            ('lighthouse', 'Lighthouse', facilities, 'tower finish beacon appearance', menu.open_lighthouse),
            (
                'yard-security',
                titles['security'],
                titles['more'],
                'guards cameras theft patrol',
                partial(h.open, 'security'),
            ),
            (
                'breakwater',
                localized_text('breakwater_ui.title'),
                facilities,
                localized_text('search.alias.breakwater'),
                menu.open_breakwater,
            ),
            (
                'capacity',
                localized_text('menus.facilities.section.tab_labels.6'),
                facilities,
                '',
                partial(menu.change_section, 'facilities', menu.CAPACITY_SECTION),
            ),
            (
                'growth-goals',
                localized_text('growth.open'),
                facilities,
                localized_text('growth.search'),
                menu.open_growth_goal,
            ),
            (
                'drydock',
                localized_text('growth_ui.land_dry_dock'),
                facilities,
                localized_text('mega.title'),
                menu.open_mega_yard,
            ),
        ]

    def _facility_service_destinations(self, titles):
        """Return the maintenance, equipment and research destinations of the facilities menu."""
        h, g, menu = self.hud, self.hud.game, self.hud.yard_menu
        facilities = titles['facilities']
        return [
            (
                'maintenance',
                localized_text('menus.facilities.section.tab_labels.3'),
                facilities,
                localized_text('search.alias.maintenance'),
                partial(h.open, 'facilities', 2, maintenance_group=None, maintenance_pick=None),
            ),
            ('construction', localized_text('construction.title'), facilities, '', menu.open_facility_construction),
            (
                'crane',
                localized_text('maintenance.crane'),
                facilities,
                localized_text('search.alias.crane'),
                partial(menu.open_equipment_maintenance, 'crane'),
            ),
            (
                'berths',
                localized_text('menus.facilities.section.tab_labels.2'),
                facilities,
                '',
                partial(menu.change_section, 'facilities', 1),
            ),
            (
                'security',
                localized_text('security.menu'),
                facilities,
                localized_text('search.alias.security'),
                menu.open_yard_security,
            ),
            (
                'charging',
                localized_text('charging.title'),
                facilities,
                localized_text('search.alias.charging'),
                menu.open_charging_station,
            ),
            (
                'research',
                SUPPORT_BUILDINGS['research']['label'],
                facilities,
                localized_text('search.alias.research'),
                menu.open_research_building,
            ),
            (
                'technology',
                localized_text('tech.tab'),
                facilities,
                localized_text('search.alias.technology'),
                menu.open_research_program
                if g.RESEARCH_PROGRAM_ENABLED and g.research_level
                else menu.open_research_building,
            ),
        ]

    def _finance_destinations(self, titles):
        """Return the credit, cash and insurance destinations of the finance menu."""
        h, menu = self.hud, self.hud.yard_menu
        finance = titles['finance']
        cash_flags = dict(cash_projection_open=False, finance_deposit_open=False, finance_loan_schedule_open=False)
        return [
            (
                'credit',
                localized_text('menus.finance.section.tab_labels.4'),
                finance,
                localized_text('search.alias.credit'),
                partial(h.open, 'finance', 3, **cash_flags),
            ),
            (
                'loan-plan',
                localized_text('credit.schedule'),
                finance,
                localized_text('search.alias.loan'),
                partial(h.open, 'finance', 3, **dict(cash_flags, finance_loan_schedule_open=True)),
            ),
            (
                'cash',
                localized_text('search.cash'),
                finance,
                localized_text('menus.finance.button.3'),
                partial(h.open, 'finance', 0, cash_projection_open=True, cash_projection_motor=None),
            ),
            ('insurance', localized_text('insurance.nav').rstrip(' ›'), finance, '', menu.open_project_insurance),
        ]

    def _impact_destinations(self, titles):
        """Return the safety, planting and waste destinations."""
        h, menu = self.hud, self.hud.yard_menu
        return [
            (
                'safety',
                localized_text('menus.impact.indicator.1'),
                titles['impact'],
                localized_text('search.alias.safety'),
                h.open_safety,
            ),
            (
                'tree-planting',
                'Perimeter tree planting',
                titles['impact'],
                'trees environment green belt landscaping',
                partial(h.open, 'impact', menu.PLANTING_SECTION),
            ),
            (
                'waste',
                localized_text('waste_ui.title'),
                titles[''],
                localized_text('search.alias.waste'),
                h.open_waste_station,
            ),
        ]

    def _calendar_destinations(self, titles):
        """Return the calendar, weather and project schedule destinations."""
        h, menu = self.hud, self.hud.yard_menu
        return [
            (
                'calendar',
                titles['calendar'],
                titles[''],
                '',
                partial(h.open, 'calendar', 0, calendar_first_day=None, calendar_day_pick=None, calendar_page_pick=0),
            ),
            (
                'weather',
                localized_text('weather.title'),
                titles['calendar'],
                'forecast wind waves swell',
                menu.open_marine_forecast,
            ),
            ('project-calendar', localized_text('schedule.open'), titles['calendar'], '', menu.open_project_calendar),
        ]

    def _operations_destinations(self, titles):
        """Return the delivery board, supply, performance and shift review destinations."""
        menu = self.hud.yard_menu
        return [
            (
                'delivery-board',
                localized_text('board.title'),
                titles['production'],
                localized_text('board.search'),
                menu.open_delivery_board,
            ),
            (
                'supply-agreements',
                'Supply agreements',
                titles['inventory'],
                'prepaid fixed price steel engine procurement',
                menu.open_supply_agreements,
            ),
            (
                'yard-performance',
                YARD_PERFORMANCE_TITLE,
                titles['more'],
                'crane waiting berth occupancy delay penalties rework',
                menu.open_yard_performance,
            ),
            (
                'shift-review',
                localized_text('today.shift'),
                titles['today'],
                localized_text('shift.title'),
                menu.open_shift_review,
            ),
        ]

    def _crew_and_stock_destinations(self, titles, employment):
        """Return the crew assignment, hiring and stock destinations."""
        menu = self.hud.yard_menu
        team = titles['crew']
        return [
            (
                'assign-crew',
                'Assign staff',
                team,
                'assign unassign release workers crew project allocation',
                partial(menu.change_section, 'crew', 1),
            ),
            (
                'hire-workers',
                'Hire or dismiss workers',
                team,
                f'{employment} trades employees hiring',
                partial(menu.change_section, 'crew', 5),
            ),
            (
                'buy-materials',
                'Buy materials',
                titles['inventory'],
                'order supplies purchase stock',
                partial(menu.change_section, 'inventory', 0),
            ),
            (
                'shipments',
                'Track shipments',
                titles['inventory'],
                'deliveries arrivals orders freight shipping',
                partial(menu.change_section, 'inventory', 1),
            ),
            (
                'stock-alerts',
                'Stock alerts',
                titles['inventory'],
                'shortage minimum reorder',
                partial(menu.change_section, 'inventory', 3),
            ),
        ]

    def _team_destinations(self, titles, roster, employment):
        """Return the architect, researcher, shift, wage, trial crew and audio destinations."""
        h, menu = self.hud, self.hud.yard_menu
        team = titles['crew']
        return [
            (
                'engineer',
                localized_text('decision.ship_engineer'),
                roster,
                f'{employment} assign ship engineer naval architect',
                menu.open_naval_architects,
            ),
            (
                'researcher',
                localized_text('search.researcher'),
                roster,
                f'{employment} assign research engineer research and development',
                menu.open_research_staff,
            ),
            ('shift', localized_text('search.shift'), team, '', partial(menu.change_section, 'crew', 2)),
            ('wages', localized_text('search.wages'), team, '', menu.show_wages),
            (
                'trials',
                localized_text('search.trial_crew'),
                team,
                localized_text('search.alias.trials'),
                menu.open_trial_crew,
            ),
            ('audio', titles['audio'], titles['more'], '', partial(h.open, 'audio')),
        ]

    def _material_destinations(self, titles):
        """Return an order destination for every material, engine and generator."""
        menu = self.hud.yard_menu
        rows = []
        for key, spec in RESOURCE_INFO.items():
            kind = (
                'engine ' + ENGINE_MODELS[key]['fuel']
                if key in ENGINE_MODELS
                else 'diesel generator'
                if key in GENERATOR_MODELS
                else 'material'
            )
            rows.append(
                (
                    f'buy-{key}',
                    f'Order {spec["label"]}',
                    titles['inventory'],
                    f'purchase buy {kind} {key}',
                    partial(menu.change_section, 'inventory', 0, material=key),
                )
            )
        return rows

    def _staff_role_destinations(self, titles, roster, employment):
        """Return the specialist, office and personnel guide destinations for every staff role."""
        h, menu = self.hud, self.hud.yard_menu
        team = titles['crew']
        rows = [
            (
                role,
                spec['label'],
                roster,
                f'{employment} assign project specialist',
                partial(menu.open_project_specialists, role=role),
            )
            for role, spec in PROJECT_SPECIALIST_ROLES.items()
        ]
        office = titles['administration']
        for role, spec in ADMIN_ROLES.items():
            aliases = f'{employment} office ' + spec.get('search_terms', '')
            rows.append(
                (
                    f'admin-{role}',
                    spec['label'],
                    f'{team} › {office}',
                    aliases,
                    partial(h.open, 'administration', 0, admin_pick=role, admin_grade_pick=None),
                )
            )
        for key, entry in PERSONNEL_GUIDE.items():
            if key.startswith(('trade_', 'sea_', 'security_')):
                aliases = f'{employment} {self.TRADE_SEARCH_TERMS.get(key, "")}'
                rows.append(
                    (f'staff-{key}', entry.label, entry.location, aliases, partial(menu.open_personnel_hiring, key))
                )
            office_role = ADMIN_ROLES.get(key.removeprefix('office_'), {})
            aliases = 'staff role duties ' + office_role.get('search_terms', '')
            rows.append(
                (
                    f'personnel-guide-{key}',
                    f'{entry.label} guide',
                    f'{titles["help"]} › Personnel',
                    aliases,
                    partial(menu.open_personnel_guide, key),
                )
            )
        return rows

    def _navigation_destinations(self, titles):
        """Return the main tabs, the contracts screen and every project and live offer."""
        h, g, menu = self.hud, self.hud.game, self.hud.yard_menu
        rows = [
            (f'tab-{tab}', titles[tab], '', '', partial(h.open_navigation, tab))
            for tab in ('crew', 'facilities', 'production', 'inventory', 'finance', 'operations', 'impact')
        ]
        rows.append(('contracts', titles['contracts'], '', '', menu.open_offer_details))
        rows.extend(
            (
                f'project-{job["id"]}',
                job['name'],
                f'{titles["production"]} · #{job["id"]}',
                '',
                partial(menu.open_project_card, job['id']),
            )
            for job in g.jobs
        )
        rows.extend(
            (
                f'offer-{offer["id"]}',
                offer['name'],
                f'{titles["contracts"]} · #{offer["id"]}',
                '',
                partial(menu.open_offer_details, offer['id']),
            )
            for offer in g.ordered_offers()
            if offer['expires'] >= g.day
        )
        return rows

    def open(self):
        h = self.hud
        if h.modal:
            return
        self.query, self.caret = '', 0
        h.modal = 'search'
        h.app.auto = False
        h.app.drag = None
        h.app.keys = dict.fromkeys(h.app.keys, False)
        h.refresh()

    def detach(self):
        if self.entry is not None:
            if self.hud.modal == 'search':
                self.query = self.entry.get(plain=True)
                self.caret = self.entry.getCursorPosition()
            self.entry.destroy()
            self.entry = None
        self.rows.clear()
        self.choices.clear()
        self.items = ()

    def results(self, query):
        self.match_count = 0
        query = query.strip()
        if query.startswith('#') and query[1:].isdecimal():
            ident = query[1:].lstrip('0')
            keys = (f'project-{ident}', f'offer-{ident}')
            return [row for row in self.items if row[0] in keys]
        query = self.normalize(query)
        if not query:
            by_id = {row[0]: row for row in self.items}
            keys = dict.fromkeys((*self.hud.yard_menu.search_recent, *self.SUGGESTED))
            return [by_id[key] for key in keys if key in by_id][: self.RESULT_COUNT]
        words, ranked = query.split(), []
        for index, row in enumerate(self.items):
            _, name, path, aliases, _ = row
            title = self.normalize(name)
            field = self.normalize(' '.join((name, path, aliases)))
            if not all(
                word in field if len(word) >= 3 else any(part.startswith(word) for part in field.split())
                for word in words
            ):
                continue
            # An exact abbreviation such as PR or HR should beat a longer word with the same prefix.
            short_prefix = len(query) <= 2 and query not in field.split()
            score = (
                title != query,
                short_prefix,
                not title.startswith(query),
                query not in title,
                query not in field,
                index,
            )
            ranked.append((score, row))
        self.match_count = len(ranked)
        return [row for _, row in sorted(ranked)[: self.RESULT_COUNT]]

    def _text(self, node, value, size, width, *, bold=False):
        node.node().setText(value)
        h = self.hud
        measured = _button_text_width(h.fonts[bold], value)
        node.setScale(min(size, width / measured))

    def update(self, event=None):  # noqa: ARG002 - Panda3D passes the key event
        if self.entry is None or self.hud.modal != 'search':
            return
        self.query = self.entry.get(plain=True)
        searching = bool(self.normalize(self.query))
        recent = self.hud.yard_menu.search_recent
        self.choices = self.results(self.query)
        if searching and self.match_count > len(self.choices):
            heading = localized_text('search.results_more').format(shown=len(self.choices), total=self.match_count)
        elif searching:
            heading = localized_text('search.results')
        else:
            heading = localized_text('search.recent') if recent else localized_text('search.suggestions')
        self.heading.node().setText(heading)
        self.empty.show() if not self.choices else self.empty.hide()
        for index, (button, title, route, arrow) in enumerate(self.rows):
            visible = index < len(self.choices)
            button['state'] = DGG.NORMAL if visible else DGG.DISABLED
            for node in (button, title, route, arrow):
                node.show() if visible else node.hide()
            if visible:
                _, name, path, _, _ = self.choices[index]
                self._text(title, name, 16, 460, bold=True)
                self._text(route, path, 12, 460)

    def choose(self, index):
        if self.hud.modal != 'search' or not 0 <= index < len(self.choices):
            return
        key, _, _, _, action = self.choices[index]
        h = self.hud
        recent = h.yard_menu.search_recent
        recent[:] = [key, *(item for item in recent if item != key)][: self.RESULT_COUNT]
        h.modal = ''
        action()
        if self.entry is not None:
            h.refresh()

    def submit(self, text):
        if self.normalize(text) and self.choices:
            self.hud._activate_button(partial(self.choose, 0))

    def draw(self):
        h = self.hud
        for widget in h.widgets:
            widget['state'] = DGG.DISABLED
        w, height = 560, 484
        x, y = (h.w - w) / 2, (h.h - height) / 2
        h.rect(0, 0, h.w, h.h, p.SHADOW + 'B9')
        h.rect(x + 6, y + 7, w, height, p.SHADOW + '91')
        h.rect(x, y, w, height, p.PANEL)
        h.rect(x, y, w, 3, p.ACCENT)
        h.icon('search', x + 18, y + 19, p.ACCENT, 23)
        h.fit_label(x + 51, y + 15, w - 108, localized_text('search.title'), 24, p.TEXT, True)
        h.button(x + w - 49, y + 11, 32, 32, '×', h.dismiss)
        h.fit_label(x + 18, y + 53, w - 36, localized_text('search.prompt'), 13, p.MUTED)
        h.rect(x + 18, y + 76, w - 36, 40, p.PAPER)
        h.rect(x + 18, y + 114, w - 36, 2, p.ACCENT)
        size = 17
        width = (w - 60) / size
        self.entry = DirectEntry(
            parent=h.layer,
            entryFont=h.fonts[0],
            scale=size,
            width=width,
            relief=None,
            frameSize=(-0.5, width + 0.6, -0.7, 1.3),
            overflow=1,
            focus=1,
            text_fg=hud_color(p.TEXT),
            initialText=self.query,
            command=self.submit,
            rolloverSound=None,
            clickSound=None,
        )
        h._place(self.entry, x + 30, y + 103)
        self.entry.setCursorPosition(min(len(self.query), self.caret))
        self.entry.bind(DGG.TYPE, self.update)
        self.entry.bind(DGG.ERASE, self.update)
        self.heading = h.fit_label(x + 18, y + 132, w - 36, '', 13, p.MUTED, True)
        self.empty = h.fit_label(x + 18, y + 180, w - 36, localized_text('search.empty'), 17, p.MUTED)
        for index in range(self.RESULT_COUNT):
            top = y + 157 + 51 * index
            button = h.button(x + 18, top, w - 36, 46, '', partial(self.choose, index), 'nav')
            title = h.label(x + 30, top + 5, '', 16, p.TEXT, True)
            route = h.label(x + 30, top + 27, '', 12, p.MUTED)
            arrow = h.label(x + w - 47, top + 11, '›', 18, p.ACCENT, True)
            self.rows.append((button, title, route, arrow))
        self.items = self.destinations()
        self.update()
