"""Heads-up display for the shipyard."""

from functools import partial

from panda3d.core import (
    CardMaker,
)

from yard_sim.catalogs.performance import YARD_PERFORMANCE_TITLE
from yard_sim.resources import localized_text
from yard_sim.ui import icons
from yard_sim.ui import palette as p
from yard_sim.ui.gallery import YardGallery
from yard_sim.ui.hud_dialogs import _HudDialogs
from yard_sim.ui.hud_header import _HudHeader
from yard_sim.ui.hud_modes import _HudModes
from yard_sim.ui.hud_navigation import _HudNavigation
from yard_sim.ui.hud_overview import _HudOverview
from yard_sim.ui.hud_panel_frame import _HudPanelFrame
from yard_sim.ui.hud_today import _HudToday
from yard_sim.ui.hud_trial_replay import _HudTrialReplay
from yard_sim.ui.hud_widgets import _HudWidgets
from yard_sim.ui.menus import YardMenus
from yard_sim.ui.screen_guide import ScreenGuide
from yard_sim.ui.search import MenuSearch
from yard_sim.ui.status import _YardStatusMarkers


class YardHUD(
    _HudWidgets,
    _HudHeader,
    _HudToday,
    _HudOverview,
    _HudPanelFrame,
    _HudDialogs,
    _HudModes,
    _HudTrialReplay,
    _HudNavigation,
    ScreenGuide,
):
    GAME_MENU_TRIGGER = (12, 36, 64, 25)
    GAME_MENU_PANEL = (12, 69, 286, 351)
    PROJECT_CARD_FROM_BOTTOM = 226
    WORKER_CARD_FROM_BOTTOM = 270
    RESUMABLE_TABS = frozenset(
        ('contracts', 'production', 'operations', 'inventory', 'crew', 'facilities', 'technology', 'impact', 'finance')
    )

    # Keep related destinations together as the dock switches between wide and compact layouts.
    DOCK_GROUPS = (
        (
            ('', localized_text('hud.tab_labels.1'), 'Return to the harbor view'),
            ('today', localized_text('hud.other_panels.today.1'), 'See your priorities and plan the next shift'),
        ),
        (
            ('contracts', localized_text('hud.tab_labels.2'), 'Review offers and choose your next project'),
            ('production', localized_text('hud.tab_labels.3'), 'Follow a project from its first drawing to delivery'),
            (
                'inventory',
                localized_text('hud.tab_labels.5'),
                'Order materials, track shipments and set stock minimums',
            ),
        ),
        (
            ('crew', localized_text('hud.tab_labels.6'), 'Hire people and assign them to projects'),
            ('operations', localized_text('hud.tab_labels.4'), 'Manage lifting, berths and work on the waterfront'),
            ('facilities', localized_text('hud.tab_labels.7'), 'Build, expand and maintain the yard'),
        ),
        (
            ('finance', localized_text('hud.tab_labels.9'), 'Review cash, expenses, loans and insurance'),
            ('more', localized_text('hud.tab_labels.10'), 'Open impact, research, planning, records and help'),
        ),
    )
    DOCK_TITLES = {key: title for group in DOCK_GROUPS for key, title, _ in group}
    OTHER_TAB_TITLES = {
        'calendar': localized_text('hud.other_panels.calendar.1'),
        'today': localized_text('hud.other_panels.today.1'),
        'security': localized_text('hud.other_panels.security.1'),
        'planning': localized_text('hud.other_panels.planning.1'),
        'journal': localized_text('hud.other_panels.journal.1'),
        'help': localized_text('hud.other_panels.help.1'),
        'audio': localized_text('hud.other_panels.audio.1'),
        'upgrade': localized_text('hud.other_panels.upgrade.1'),
    }
    OTHER_TAB_TITLES['guide'] = localized_text('hud.2')
    OTHER_TAB_TITLES['outsourcing'] = localized_text('outsource.title')
    OTHER_TAB_TITLES['waste'] = localized_text('waste_ui.title')
    OTHER_TAB_TITLES['administration'] = localized_text('admin.title')
    OTHER_TAB_TITLES['yard-performance'] = YARD_PERFORMANCE_TITLE
    TAB_TITLES = (
        DOCK_TITLES
        | OTHER_TAB_TITLES
        | {
            'impact': localized_text('hud.tab_labels.8'),
            'technology': localized_text('tech.tab'),
        }
    )
    TAB_ICONS = icons.TAB_ICONS
    NAVIGATION_ICONS = icons.NAVIGATION_ICONS
    ILLUSTRATION_TITLES = {
        'finance': {None: 'Cash balance'},
        'finance_art': {'insurance': 'Project insurance', 'loan-schedule': 'Loan payment schedule'},
        'operations_art': {
            'crane': 'Crane operations',
            'crane-shift': 'Crane shift',
            'transfer': 'Crew transfer',
            'logistics': 'Yard logistics',
            'services': 'Yard services',
            'outsourcing': localized_text('outsource.title'),
        },
        'panel_art': {
            'today': 'Today',
            'shift-log': 'Shift review',
            'automation': 'Automation',
            'production': 'Production',
            'engineering': 'Project engineering',
            'project-schedule': 'Project schedule',
            'contracts': 'Contract offers',
            'contract-terms': 'Contract terms',
            'cash-flow': 'Cash forecast',
            'yard-statement': 'Yard statement',
            'project-books': 'Project accounts',
            'bank': 'Bank loans',
            'deposit': 'Term deposit',
            'grants': 'Grants',
            'utility-cost': 'Utility bills',
            'weekly-report': 'Weekly report',
            'stock-warning': 'Stock alerts',
            'stock-auto': 'Auto-buy',
        },
        'sketch': {'invoice': 'Invoices', 'quality': 'Quality inspection', 'loyalty': 'Customers'},
    }

    def __init__(self, app):
        self.app = app
        self.fonts = app.ui_fonts
        self.base = app.pixel2d.attachNewNode('harbor-interface')
        quad = CardMaker('rectangle')
        quad.setFrame(0, 1, -1, 0)
        self._rect_quad = quad.generate()
        self.base.setDepthTest(False)
        self.base.setDepthWrite(False)
        self.widgets = []
        self.art_gallery = YardGallery(self)
        self.yard_status_markers = _YardStatusMarkers(self)
        self.worker_portraits = {}
        self.w = self.h = 0
        self.search = None
        self.reset_session()
        self.refresh()

    def reset_session(self):
        """Release the outgoing yard's menus, selections and pending decisions before drawing."""
        if self.search is not None:
            self.search.detach()
        self.search = MenuSearch(self)
        self.yard_menu = YardMenus(self)
        self.tab = ''
        self.navigation_history = []
        self.interrupted_view = None
        self.worker_card_return = None
        self.modal = ''
        self.ceo_pending = None
        self.decision_impact = None
        self.message = ''
        self.message_until = 0.0
        self.detail_note = None
        self.tip = None
        self.tip_text = ''
        self.boat_catalog_drag = None

    @property
    def game(self):
        return self.app.game

    def refresh(self):
        self._layout()
        self.search.detach()
        for widget in self.widgets:
            widget.destroy()
        self.widgets.clear()
        if hasattr(self, 'layer'):
            self.layer.removeNode()
        self.layer = self.base.attachNewNode('elements')
        self.ox = self.oy = self.order = 0
        self.hot = []
        self.guide_regions = {}
        self.button_hints = []
        self.boat_catalog_view = None
        self.boat_catalog_scrollbar = None
        self.catalogue_scroll_commands = None
        self.tip = None
        self.tip_text = ''
        self.worker_caption = None
        self._tide_readout = None
        self._service_tide_direction = None
        if self.modal == 'trial-replay':
            self.yard_status_markers.rebuild()
            self.stop_boat_catalogue_drag()
            self.draw_trial_replay()
            return
        interactive_status = not self.tab and self.yard_status_markers.enabled
        show_workstations = self.app.launch_focus is None and (
            interactive_status or self.tab in ('operations', 'production')
        )
        self.harbor_queue = self.game.crane_queue()
        self.project_blockers = {job['id']: self.game.project_blocker(job, self.harbor_queue) for job in self.game.jobs}
        project = self._displayed_project()
        berth_sign = self.app.harbor_scene.refresh_occupancy(
            self.game,
            show_workstations,
            self.project_blockers,
            interactive=interactive_status,
            selected_id=project['id'] if project else None,
        )
        self.mode_snapshot = self.game.mode_status()
        self._header()
        self._mode_progress_chip()
        self._navigation()
        if self.tab:
            self._panel()
        else:
            self._overview()
        self.yard_status_markers.rebuild(berth_sign)
        if self.modal or self.boat_catalog_scrollbar is None:
            self.stop_boat_catalogue_drag()
        if self.modal == 'art-detail':
            self._art_detail()
        elif self.modal == 'game-menu':
            self._game_menu_dropdown()
        elif self.modal == 'search':
            self.search.draw()
        elif self.modal == 'screen-guide':
            self._screen_guide()
        elif self.modal:
            self._confirmation()
        if not self.modal and self.message and self.app.elapsed < self.message_until:
            self._toast()
            self.yard_status_markers.place()

    def _toast(self):
        color_value = p.SUCCESS if self.message_ok else p.WARNING
        x, width, height = 18, 405, 66
        if self.tab:
            y = 83
            # Keep the selected vessel's badge and its pin readable when the notice opens.
            markers = self.yard_status_markers
            for _, (left, top, w, h) in markers.bounds:
                if markers._intersects((x, y, width, height), (left, top, w, h + 12)):
                    y = top + h + 12 + 8
        else:
            inset = self.WORKER_CARD_FROM_BOTTOM if self.app.worker_focus else self.PROJECT_CARD_FROM_BOTTOM
            y = self.h - inset - height - 8
        self.hot.append((x, y, width, height))
        self.rect(x, y, width, height, p.PANEL + 'F5')
        self.rect(x, y, 4, height, color_value)
        self.label(x + 14, y + 10, self.message, 15, p.TEXT, wrap=372)

    def notice(self, text, ok=True):
        self.message = str(text)
        self.message_ok = ok
        self.message_until = self.app.elapsed + 4.7
        self.refresh()

    def action(self, fn, *args, impact=None):
        if self.modal:
            return False, localized_text('hud.action.1')
        if self.show_mode_result_if_finished():
            return False, localized_text('mode.finished_action')
        if not self.game._check_open():
            self.notice(self.game.operation_stop_reason(), False)
            return False, self.game.operation_stop_reason()
        warning = self.game.ceo_decision_warning(getattr(fn, '__name__', ''), *args)
        if warning:
            self.open_ceo_warning(warning, partial(self._apply_action, fn, *args, impact=impact))
            return False, warning['message']
        return self._apply_action(fn, *args, impact=impact)

    def _apply_action(self, fn, *args, impact=None):
        before = self._decision_impact_before(impact) if impact is not None else None
        displayed_project = self._displayed_project()
        facilities = self.app._facility_levels()
        ok, msg = fn(*args)
        if ok:
            if displayed_project is not None and self.game._job(displayed_project['id']) is None:
                replacement = self._displayed_project()
                self.yard_menu.current_project = replacement['id'] if replacement else None
                if replacement:
                    self.app.focus_job(replacement['id'])
                else:
                    self.app._reset_camera_pose()
            if fn == self.game.buy_green:
                self.app.focus_green(args[0])
            self.app._queue_completed_facilities(facilities)
        if not self.show_mode_result_if_finished(checkpoint=ok):
            if ok and before is not None:
                self._show_decision_impact(before, msg)
            else:
                self.notice(msg, ok)
        return ok, msg

    def _decision_impact_before(self, impact):
        title, job_id, horizon = impact
        g = self.game
        if (job := g._job(job_id)) is None:
            return None
        horizon = g._delivery_preview_horizon(job) if horizon is None else horizon
        dates = g._delivery_path_simulation(job_id, horizon, portfolio=True)['portfolio']
        return dict(
            title=title, job_id=job_id, horizon=horizon, dates=dates, expense=g._expense, payroll=g.payroll_daily()
        )

    def _show_decision_impact(self, before, message):
        g = self.game
        job_id, horizon = before['job_id'], before['horizon']
        after = g._delivery_path_simulation(job_id, horizon, portfolio=True)['portfolio']
        rows = self.yard_menu.decision_impact_rows(job_id, before['dates'], after)
        self.decision_impact = dict(
            title=before['title'],
            job_id=job_id,
            message=message,
            horizon=horizon,
            rows=rows,
            paid=round(g._expense - before['expense'], 2),
            payroll=round(g.payroll_daily() - before['payroll'], 2),
        )
        self.modal = 'decision-impact'
        self.message = ''
        self.refresh()

    def next_day(self):
        self.app.next_day()

    def save(self):
        self.app.save()

    def load(self):
        self.app.ask_load()

    def restart(self):
        self.app.open_difficulty('difficulty-restart')

    def dismiss(self):
        modal = self.modal
        if modal == 'decision-impact':
            self.decision_impact = None
        if modal == 'difficulty-first':
            return
        if modal == 'load-game':
            self.app.dismiss_load()
            return
        if modal == 'trial-replay':
            self.modal = ''
            self.app.close_trial_replay()
        elif modal in ('mode-first', 'mode-restart'):
            self.modal = 'difficulty-first' if modal == 'mode-first' else 'difficulty-restart'
            self.message = ''
        elif modal == 'difficulty-restart':
            self.modal = self.app.difficulty_return_modal
            self.app.difficulty_return_modal = ''
            self.message = ''
        else:
            self.modal = ''
        self.ceo_pending = None
        self.refresh()

    def over_ui(self, x, y):
        if self.modal or y <= 70 or y >= self.navigation_y - 5:
            return True
        return self.yard_status_markers.at((x, y)) is not None or any(
            xx <= x <= xx + w and yy <= y <= yy + h for xx, yy, w, h in self.hot
        )
