"""Menu navigation of the HUD: dock, menu history, opening and closing menus, and focus shortcuts."""

from functools import partial

from yard_sim.ui import palette as p
from yard_sim.ui.style import (
    _button_text_width,
)


class _HudNavigation:
    """Open, close and remember menus, and focus the camera on yard objects."""

    def _current_menu_view(self):
        menu = self.yard_menu
        sec = menu.section_positions.get(self.tab, 0)
        names = menu.MENU_STATE_FIELDS.get(self.tab, ()) + menu.MENU_SCROLL_OFFSETS.get(self.tab, ())
        if self.tab == 'crew' and sec == 5:
            names += ('career_preview',)
        if self.tab == 'calendar' and sec == menu.WEATHER_EFFECTS_SECTION:
            names += ('weather_effect',)
        if self.tab == 'help' and sec == menu.BOAT_CATALOG_SECTION:
            names += ('boat_catalog_role', 'boat_catalog_filter', 'boat_catalog_offset')
        elif self.tab == 'help' and sec == menu.PERSONNEL_HELP_SECTION:
            names += ('personnel_group', 'personnel_offset', 'personnel_role')
        fields = tuple((name, getattr(menu, name)) for name in names)
        pages = menu.MENU_PAGES.get(self.tab)
        if pages:
            fields += (('page_positions', tuple((name, menu.page_positions.get(name, 0)) for name in pages)),)
        return self.tab, sec, fields

    @staticmethod
    def _navigation_group(view):
        tab, section, fields = view
        if tab == 'administration':
            return 'crew'
        if tab == 'facilities' and section == 6 and ('support_choice', 'research_program') in fields:
            return 'technology'
        return tab

    @classmethod
    def _dock_parent(cls, view):
        group = cls._navigation_group(view)
        if group in cls.DOCK_TITLES:
            return group
        return {'outsourcing': 'operations', 'upgrade': 'facilities', 'guide': 'today'}.get(group, 'more')

    def _remember_menu(self, view):
        group = self._navigation_group(view)
        if group in self.RESUMABLE_TABS:
            self.yard_menu.recent_menus[group] = view

    def _restore_menu(self, view, *, resume=False):
        tab, section, snapshot = view
        fields = dict(snapshot)
        if tab == 'contracts':
            for name in (
                'current_offer',
                'show_specs',
                'negotiating_offer',
                'offer_specialty_id',
                'offer_readiness_id',
            ):
                pick = fields.get(name)
                if pick is not None and self.game._live_offer(pick) is None:
                    fields[name] = None
            if resume:
                # Scoped offer routes open only on request from the offer.
                for name in ('offer_specialty_id', 'offer_readiness_id'):
                    if name in fields:
                        fields[name] = None
            if 'offer_readiness_view' in fields and fields.get('offer_readiness_id') is None:
                fields['offer_readiness_view'] = 'summary'
        if tab == 'crew':
            for name in ('staff_job_id', 'engineering_job_id', 'shift_job', 'trial_job_id'):
                if fields[name] is not None and self.game._job(fields[name]) is None:
                    fields[name] = None
            if resume:
                fields['trial_role'] = None
            offer_id = fields['project_specialty_offer_id']
            if offer_id is not None and (resume or self.game._live_offer(offer_id) is None):
                fields.update(
                    project_specialty_offer_id=None,
                    project_roster_home=True,
                    project_specialty_open=False,
                    research_staff_open=False,
                )
        if (
            tab == 'production'
            and fields['current_project'] is not None
            and self.game._job(fields['current_project']) is None
        ):
            section = 0
            fields.update(
                current_project=None,
                project_decision_id=None,
                show_repair_kit=False,
                combined_plan_pick=None,
                show_intermediate_inspection=False,
                show_report=False,
            )
        if tab == 'inventory' and (draft := fields.get('split_order_draft')) is not None and draft.submitted:
            fields['split_order_draft'] = None
        if tab == 'finance' and fields['finance_loan_schedule_open'] and not self.game.debt:
            fields['finance_loan_schedule_open'] = False
        return tab, section, fields

    def _apply_menu_fields(self, fields):
        for name, value in fields.items():
            if name == 'page_positions':
                self.yard_menu.page_positions.update(value)
            else:
                setattr(self.yard_menu, name, value)

    def open_help(self):
        self.open('help', self.yard_menu.HELP_START_SECTION, boat_catalog_pick=None)

    def open_navigation(self, group):
        if self.modal:
            return
        current = self._current_menu_view()
        today_detail = current[0] == 'today' and current[1] != 0
        parent_click = current[0] != group and self._dock_parent(current) == group
        if (
            self.interrupted_view is None
            and self._navigation_group(current) == group
            and not today_detail
            and not parent_click
        ):
            return
        view = None if parent_click else self.yard_menu.recent_menus.get(group)
        if view is not None:
            tab, section, fields = self._restore_menu(view, resume=True)
            self.open(tab, section, **fields)
        elif group == 'technology':
            self.yard_menu.open_research_program()
        elif group == 'facilities':
            self.yard_menu.change_section(group, 0)
        elif group == 'crew':
            self.open(group, 0, crew_dispatch_open=False, trial_job_id=None, trial_role=None, research_staff_open=False)
        elif group == 'contracts':
            self.open(group, offer_specialty_id=None)
        elif group == 'today':
            self.open(group, 0)
        else:
            self.open(group, 0 if parent_click else None)

    def _displayed_project(self):
        if self.tab != 'production' or self.yard_menu.project_list_open:
            return None
        return self.game._job(self.yard_menu.current_project) or min(
            self.game.jobs, key=lambda job: (job['bay'], job['id']), default=None
        )

    def _focus_changed_worksite(self, previous_project):
        project = self._displayed_project()
        if project is not None and project is not previous_project:
            self.app.focus_job(project['id'])

    def _push_menu_history(self, view):
        if not self.navigation_history or self.navigation_history[-1] != view:
            self.navigation_history.append(view)
            del self.navigation_history[:-24]

    def open(self, tab, sec=None, *, automatic_load=False, returning_to_menu=False, on_open=None, **field_names):
        if self.modal:
            return
        if not tab:
            self.worker_card_return = None
        previous_project = self._displayed_project()
        origin = self._current_menu_view()
        source_section = origin[:2]
        if on_open is not None:
            on_open()
        if sec is not None:
            self.yard_menu.section_positions[tab] = sec
        self._apply_menu_fields(field_names)
        if tab == 'production' and sec not in (None, 0):
            # The delivery board is a view of the overview, never a project detail tab.
            self.yard_menu.project_list_open = False
        self.tab = tab
        if not automatic_load:
            self._focus_changed_worksite(previous_project)
        destination = self._current_menu_view()
        if not automatic_load and destination == self.yard_menu.guide_return_view:
            self.yard_menu.clear_guide_route()
        if destination != origin:
            self.yard_menu.cancellation = None
            if automatic_load:
                # Calendar notices can replace each other without adding navigation steps.
                if self.interrupted_view is None:
                    self._remember_menu(origin)
                    self.interrupted_view = origin
            else:
                interrupted, self.interrupted_view = self.interrupted_view, None
                if interrupted is not None:
                    same_group = self._navigation_group(origin) == self._navigation_group(destination)
                    # The next tab within a prompted menu still belongs to the prompt.
                    if not returning_to_menu and same_group and interrupted != destination:
                        self._push_menu_history(interrupted)
                    else:
                        if returning_to_menu and interrupted[:2] != destination[:2]:
                            self._push_menu_history(interrupted)
                        origin = interrupted
                if self._navigation_group(origin) != self._navigation_group(destination):
                    self._remember_menu(origin)
                if returning_to_menu:
                    # A section's Home link returns past its intermediate drilldowns.
                    target = destination[:2]
                    history = self.navigation_history
                    for index in range(len(history) - 1, -1, -1):
                        if history[index][:2] == target:
                            del history[index:]
                            break
                        if source_section == target:
                            break
                elif origin != destination:
                    self._push_menu_history(origin)
        self.message = ''
        self.refresh()

    def back(self):
        if self.modal:
            self.dismiss()
            return
        if self.yard_menu.cancellation is not None:
            self.yard_menu.cancellation = None
            self.refresh()
            return
        previous_project = self._displayed_project()
        current = self._current_menu_view()
        interrupted = self.interrupted_view
        destination, self.interrupted_view = interrupted, None
        while destination is None or destination == current:
            if not self.navigation_history:
                self.close_menu()
                return
            destination = self.navigation_history.pop()
        self.tab, sec, fields = self._restore_menu(destination)
        if destination == self.yard_menu.guide_return_view:
            self.yard_menu.clear_guide_route()
        if interrupted is None and self._navigation_group(current) != self._navigation_group(destination):
            self._remember_menu(current)
        self.yard_menu.section_positions[self.tab] = sec
        self._apply_menu_fields(fields)
        self._focus_changed_worksite(previous_project)
        if not self.tab and self.worker_card_return is not None:
            game, worker_index = self.worker_card_return
            self.worker_card_return = None
            if self.game is game and self.app.yard_staff.inspect(worker_index, game) is not None:
                self.app.follow_worker(worker_index)
                return
        self.message = ''
        self.refresh()

    def back_to_offer_specialists(self, offer_id):
        for index in range(len(self.navigation_history) - 1, -1, -1):
            tab, _, fields = self.navigation_history[index]
            if tab == 'contracts' and ('offer_specialty_id', offer_id) in fields:
                del self.navigation_history[index + 1 :]
                self.interrupted_view = None
                self.back()
                return
        self.open('contracts', 0, current_offer=offer_id, offer_specialty_id=offer_id, returning_to_menu=True)

    def close_menu(self, *, remember=True):
        if self.modal:
            return
        if remember:
            self._remember_menu(self.interrupted_view or self._current_menu_view())
        self.navigation_history.clear()
        self.interrupted_view = None
        self.worker_card_return = None
        self.yard_menu.cancellation = None
        self.yard_menu.clear_guide_route()
        self.tab = ''
        self.message = ''
        self.refresh()

    def open_green(self):
        self.open('facilities', 3)

    def open_crane(self):
        self.open('operations', 0)

    def open_crises(self):
        if self.game.strike and self.game.workers_union['notice_day'] and not self.game.fire_days_remaining():
            self.open('crew', 3)
        else:
            self.open('impact', 4)

    def open_status(self):
        self.open('impact', 0)

    def open_finances(self):
        self.open('finance', 0, cash_projection_open=False)

    def open_safety(self, *, returning_to_menu=False):
        self.open('impact', 6, returning_to_menu=returning_to_menu)

    def open_protest(self):
        self.app.focus_protest()
        self.open('')

    def open_water(self):
        self.open('impact', 1)

    def open_air(self):
        self.open('impact', 5)

    def select_job(self, selected_project_id, *, automatic_load=False):
        self.yard_menu.open_project_card(selected_project_id, automatic_load=automatic_load)

    def focus(self, bay):
        self.app.focus_bay(bay)
        self.open('')

    def focus_dry(self, index):
        self.app.focus_dry(index)
        self.open('')

    def focus_job(self, job_id):
        self.app.focus_job(job_id)
        self.open('')

    def focus_building(self, key):
        self.app.focus_building(key)
        self.open('')

    def _navigation(self):
        y = self.navigation_y
        self.rect(0, y - 1, self.w, 1, p.BORDER)
        self.rect(0, y, self.w, self.h - y, p.SURFACE)
        selected = self._dock_parent(self._current_menu_view())
        # Fixed destinations retain their position after a yard expansion or a tab change.
        # Allocate space using the wider bold captions so selecting a tab never moves its neighbors.
        span = min(1440.0, self.w - 24)
        gap, group_gap = 3, 18
        count = len(self.DOCK_TITLES)
        available = span - (len(self.DOCK_GROUPS) - 1) * group_gap - (count - len(self.DOCK_GROUPS)) * gap
        inline_widths = {
            key: 60 + 15 * _button_text_width(self.fonts[1], title) for key, title in self.DOCK_TITLES.items()
        }
        remaining = available - sum(inline_widths.values())
        inline = remaining >= 0
        x = (self.w - span) / 2
        self.guide_region('dock', x, y + 4, span, 46)
        for index, group in enumerate(self.DOCK_GROUPS):
            if index:
                x += group_gap - gap
                self.rect(x - group_gap / 2, y + 15, 1, 24, p.BORDER)
            for key, name, hint in group:
                width = inline_widths[key] + remaining / count if inline else available / count
                active = key == selected
                style = 'primary' if active else 'nav'
                tile = self.button(x, y + 4, width, 46, '', partial(self.open_navigation, key), style, not self.modal)
                ink = p.BUTTON_STYLES[style][3] if not self.modal else p.DISABLED_FG
                if inline:
                    text_width = 15 * _button_text_width(self.fonts[active], name)
                    start = x + (width - 28 - text_width) / 2
                    self.icon(key, start, y + 16, p.ACCENT, 20, navigation=True, paper_padding=2)
                    self.label(start + 28, y + 19, name, 15, ink, active)
                else:
                    self.icon(key, x + width / 2 - 10, y + 7, p.ACCENT, 20, navigation=True, paper_padding=2)
                    self.centered(x + 3, y + 29, width - 6, name, 13, ink, active)
                if active and not self.modal:
                    self.rect(x + width / 2 - 12, y + 46, 24, 2, ink)
                if not self.modal:
                    self.explain_button(tile, hint)
                x += width + gap
