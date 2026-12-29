"""Top bar of the HUD: cash, scores, conditions, tide readout and the game menu."""

from functools import partial

from direct.gui import DirectGuiGlobals as DGG
from panda3d.core import (
    TextNode,
)

from yard_sim import SHIPYARD_NAME
from yard_sim.catalogs.facilities import (
    TECHNOLOGY_SCORE_LIMIT,
)
from yard_sim.catalogs.safety import (
    EQUIPMENT_WARNING_THRESHOLD,
    SAFETY_WARNING_THRESHOLD,
)
from yard_sim.catalogs.sustainability import STRIKE_SATISFACTION_THRESHOLD
from yard_sim.daylight import day_phase
from yard_sim.presentation.labels import format_balance, format_cash, format_number
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p
from yard_sim.ui.style import (
    _button_text_width,
)


class _HudHeader:
    """Draw the top bar and the game menu."""

    def _header(self):
        g = self.game
        compact = self.w < 1330
        self.rect(0, 0, self.w, 68, p.FRAME)
        self.rect(0, 66, self.w, 2, p.BORDER)
        self.icon('', 13, 7, p.ACCENT, 26)
        self.fit_label(43, 9, 112, SHIPYARD_NAME, 19, p.TEXT, True)
        open_menu = self.modal == 'game-menu'
        self.game_menu_trigger = self.button(
            *self.GAME_MENU_TRIGGER,
            localized_text('game_menu.trigger'),
            self.toggle_game_menu,
            'selected' if open_menu else 'normal',
            not self.modal or open_menu,
            icon='menu',
        )
        search = self.button(79, 36, 76, 25, 'Search', self.search.open, 'normal', not self.modal, icon='search')
        if not self.modal:
            self.explain_button(search, localized_text('search.title'))
        self.guide_region('menu', 8, 4, 151, 60)

        # Place stable playback and harbor conditions at the right. Only the score group flexes
        # when research opens another metric or when the window becomes narrower.
        # Compact windows trade a little of the advance column for the playback column so that
        # every caption keeps at least 12 px (Pause, Speed 2×, Next decision).
        playback_width, advance_width = (74, 118) if compact else (76, 141)
        advance_x = self.w - 12 - advance_width
        playback_x = advance_x - 3 - playback_width
        # The compact calendar keeps three-digit days readable beside the clock (about 11.5 px).
        # With four score cards, the compact weather card takes room from them to keep its season and sea
        # line at 11 px or more. A fifth card (technology) needs that room for its own titles.
        research_card = g.RESEARCH_PROGRAM_ENABLED and g.research_level > 0
        compact_weather = 93 if research_card else 104
        calendar_width, weather_width, tide_width = (120, compact_weather, 79) if compact else (125, 107, 86)
        tide_x = playback_x - 12 - tide_width
        weather_x = tide_x - 1 - weather_width
        calendar_x = weather_x - 1 - calendar_width
        current_x = 167
        levels = [
            (
                'environment',
                'Environment',
                'Env.',
                g.environment_score,
                p.DANGER if g.protest_active else None,
                self.open_status,
            ),
            (
                'morale',
                'Morale',
                'Morale',
                g.worker_satisfaction,
                p.DANGER if g.strike else p.WARNING if g.worker_satisfaction < STRIKE_SATISFACTION_THRESHOLD else None,
                self.yard_menu.show_wages,
            ),
            (
                'safety',
                'Safety',
                'Safety',
                g.safety_score,
                p.WARNING if g.safety_score < SAFETY_WARNING_THRESHOLD else None,
                self.open_safety,
            ),
            (
                'maintenance',
                'Maintenance',
                'Maint.',
                g.maintenance_score,
                p.WARNING if g.maintenance_score < EQUIPMENT_WARNING_THRESHOLD else None,
                partial(self.open, 'facilities', 2, maintenance_group=None),
            ),
        ]
        if research_card:
            levels.append(
                ('technology', 'Technology', 'Tech.', g.technology_score, None, self.yard_menu.open_research_program)
            )
        cash_width = 145 if compact else 158
        self._header_cash(current_x, cash_width)
        self.guide_region('cash', current_x, 7, cash_width, 54)
        current_x += cash_width + 5
        scores_x = current_x
        metric_width = min(115, (calendar_x - 12 - current_x) / len(levels) - 1)
        for icon, title, short, value, alert_color, action in levels:
            style = f'score-{icon}'
            accent = p.BUTTON_STYLES[style][3]
            card = self.button(current_x, 7, metric_width, 54, '', action, style, not self.modal)
            title_width = metric_width - 31
            # Below 10 px the full title is hard to read once the window scales down: use the short one.
            caption = short if _button_text_width(self.fonts[1], title) * 10 > title_width else title
            self.icon(icon, current_x + 7, 11, accent, 15)
            self.fit_label(current_x + 26, 13, title_width, caption, 11, p.TEXT, True, minimum=9)
            self.label(current_x + 8, 29, str(round(value)), 18, alert_color or p.TEXT, True)
            if alert_color:
                self.label(current_x + metric_width - 16, 29, '!', 15, alert_color, True)
            limit = TECHNOLOGY_SCORE_LIMIT if icon == 'technology' else 100
            self.bar(current_x + 8, 54, metric_width - 16, 2, value / limit, alert_color or accent)
            if not self.modal:
                self.explain_button(card, f'{title} · {int(value)}/{limit}')
            current_x += metric_width + 1
        self.guide_region('scores', scores_x, 7, current_x - scores_x - 1, 54)

        self._header_conditions(calendar_x, calendar_width, weather_width, tide_width, compact=compact)
        self.guide_region('conditions', calendar_x, 7, calendar_width + weather_width + tide_width + 2, 54)
        self.guide_region('time', playback_x, 7, playback_width + 3 + advance_width, 54)
        can_advance = g._check_open() and not self.modal and not self.yard_menu.in_crane_practice()
        final_day = g.day == g.last_playable_day
        self.button(
            playback_x,
            7,
            playback_width,
            26,
            localized_text('hud.header.button.1') if self.app.auto else localized_text('hud.header.button.2'),
            self.app.toggle_auto,
            'selected' if self.app.auto else 'normal',
            can_advance and not final_day,
            icon='pause' if self.app.auto else 'play',
        )
        self.button(
            playback_x,
            35,
            playback_width,
            26,
            f'Speed {self.app.speed}×',
            self.app.cycle_speed,
            enabled=not self.modal,
            text_padding=6,
        )
        self.button(
            advance_x,
            7,
            advance_width,
            26,
            'Finish game' if final_day else 'Advance day',
            self.next_day,
            'primary',
            can_advance,
            icon='next-day',
        )
        step = self.button(
            advance_x,
            35,
            advance_width,
            26,
            localized_text('advance.button'),
            self.app.advance_until_decision,
            'normal',
            can_advance,
            icon='decision',
        )
        if can_advance:
            self.explain_button(step, localized_text('advance.hint').format(days=self.app.DECISION_DAY_LIMIT))

    def _header_cash(self, x, width):
        g = self.game
        developer = g.developer_mode
        button = self.button(x, 7, width, 54, '', self.open_finances, 'cash', not self.modal)
        self._cash_status(button, x, width)
        self.icon('cash', x + 7, 10, p.BUTTON_STYLES['cash'][3], 15)
        self.label(x + 27, 12, 'Developer mode' if developer else 'Cash', 11, p.MUTED, True)
        # Whole euros read at a glance; the hint and Finance keep the cents.
        amount = localized_text('dev.finance.unlimited') if developer else format_cash(g.cash)
        ink = p.DANGER if not developer and g.cash < 0 else p.TEXT
        self.fit_label(x + 8, 26, width - 16, amount, 16, ink, True, minimum=9)
        debt = localized_text('cash.debt').format(value=format_cash(g.debt))
        self.fit_label(x + 8, 46, width - 16, debt, 11, p.MUTED, minimum=8)

    def _header_conditions(self, calendar_x, calendar_width, weather_width, tide_width, *, compact=False):
        g = self.game
        weather_x = calendar_x + calendar_width + 1
        tide_x = weather_x + weather_width + 1
        from_marine = self.tab == 'calendar' and self.yard_menu.section_positions.get('calendar', 0) in (
            self.yard_menu.WEATHER_FORECAST_SECTION,
            self.yard_menu.HOURLY_TIDE_SECTION,
            self.yard_menu.MARINE_PLAN_SECTION,
            self.yard_menu.MARINE_RECORD_SECTION,
        )
        calendar = self.button(
            calendar_x,
            7,
            calendar_width,
            54,
            '',
            partial(
                self.open,
                'calendar',
                0,
                calendar_first_day=None,
                calendar_day_pick=None,
                calendar_page_pick=0,
                returning_to_menu=from_marine,
            ),
            'metric',
            not self.modal,
        )
        if not self.modal:
            self.explain_button(
                calendar, 'Open the yard calendar. In manual play, the clock waits at 23:59 until you advance the day.'
            )
        self.icon('clock', calendar_x + 7, 11, p.ACCENT, 15)
        self._clock_phase = self.label(calendar_x + 27, 13, '', 11, p.MUTED, True)
        self._clock_label_width = calendar_width - 32
        clock_size = 15 if compact else 16
        clock_width = _button_text_width(self.fonts[1], '00:00') * clock_size
        clock_x = calendar_x + calendar_width - 7 - clock_width
        day = f'Day {g.day}'
        day_size = min(14, (clock_x - calendar_x - 12) / _button_text_width(self.fonts[1], day))
        self._clock_day = self.label(calendar_x + 7, 43 - 0.78 * day_size, day, day_size, p.TEXT, True)
        self._clock_readout = self.label(clock_x, 43 - 0.78 * clock_size, '', clock_size, p.TEXT, True)

        weather = g.marine_conditions()
        waterspout = self.app.harbor_scene.current_waterspout(g)
        weather_label = localized_text('sea.waterspout') if waterspout else weather['weather_label']
        button = self.button(
            weather_x, 7, weather_width, 54, '', self.yard_menu.open_marine_forecast, 'metric', not self.modal
        )
        self.icon('weather', weather_x + 7, 11, p.ACCENT, 15)
        self.label(weather_x + 26, 13, 'Weather', 11, p.MUTED, True)
        self.fit_label(weather_x + 7, 28, weather_width - 14, weather_label, 14, p.TEXT, True, minimum=9)
        sea_badge = localized_text('weather.header_sea').format(
            season=weather['season_label'], height=format_number(weather['offshore_hs'], 1)
        )
        if not self.caption_fits(sea_badge, weather_width - 14, 11):
            # Beside five score cards the card is narrow: a three-letter season keeps the line readable.
            sea_badge = localized_text('weather.header_sea').format(
                season=weather['season_label'][:3], height=format_number(weather['offshore_hs'], 1)
            )
        self.fit_label(weather_x + 7, 45, weather_width - 14, sea_badge, 11.5, p.MUTED, minimum=8)
        if not self.modal:
            hint = localized_text('weather.header_hint').format(
                sea=weather['sea_label'], harbor=format_number(weather['harbor_hs'], 1)
            )
            self.explain_button(button, f'{hint}  ·  Daily high {weather["temperature_c"]:.0f} °C')
        action = self.button(tide_x, 7, tide_width, 54, '', self.yard_menu.open_hourly_tide, 'metric', not self.modal)
        self.icon('tide', tide_x + 7, 11, p.ACCENT, 15)
        self.label(tide_x + 26, 13, 'Tide', 11, p.MUTED, True)
        height = self.label(tide_x + 7, 28, '', 14, p.TEXT, True)
        self._tide_arrow = self.label(tide_x + 7, 45, '', 12, p.MUTED, True)
        direction = self.label(tide_x + 20, 45, '', 11.5, p.MUTED)
        self._tide_readout = (height, direction, action)
        self._tide_readout_minute = None
        self.update_tide_readout()

    def update_tide_readout(self):
        if not self._tide_readout:
            return
        hour = self.app.harbor_clock_hour()
        minute = self.app.harbor_clock_minute()
        if self._tide_readout_minute == minute:
            return
        self._clock_readout.node().setText(f'{minute // 60:02d}:{minute % 60:02d}')
        self._clock_phase.node().setText(day_phase(hour))
        self._clock_phase.setScale(min(11, self._clock_label_width / self._clock_phase.node().getWidth()))
        height, direction, action = self._tide_readout
        tide = self.game.tide_status(hour=hour)
        height.node().setText(f'{tide["height"]:.2f} m')
        self._tide_arrow.node().setText('↑' if tide['rising'] else '↓')
        trend = 'Rising' if tide['rising'] else 'Falling'
        direction.node().setText(trend)
        if self._service_tide_direction is not None:
            self._service_tide_direction.node().setText(trend)
        if not self.modal:
            if self._tide_readout_minute is None:
                self._tide_hint = len(self.button_hints)
                self.explain_button(action, 'Tide')
            next_minute = round(60 * tide['next_hour']) % (24 * 60)
            next_event = 'high' if tide['next_high'] else 'low'
            day = ' tomorrow' if tide['next_day'] > self.game.day else ''
            hint = (
                f'Harbor tide at {minute // 60:02d}:{minute % 60:02d} · {tide["height"]:.2f} m above chart datum. '
                f'Next {next_event} water{day} at {next_minute // 60:02d}:{next_minute % 60:02d}. Click for hourly levels.'
            )
            item = self.button_hints[self._tide_hint]
            self.button_hints[self._tide_hint] = (*item[:4], hint, *item[5:])
        self._tide_readout_minute = minute

    def _cash_status(self, button, x, width):
        if getattr(self.game, 'developer_mode', False):
            self.rect(x, 7, 2, 54, p.ACCENT)
            if not self.modal:
                self.explain_button(button, localized_text('dev.hud.hint'))
            return
        key, runway = self.game.financial_condition()
        labels = {
            'good': (localized_text('cash.good'), p.SUCCESS),
            'fair': (localized_text('cash.fair'), p.WARNING),
            'poor': (localized_text('cash.poor'), p.DANGER),
        }
        title, color = labels[key]
        self.rect(x, 7, 2, 54, color)
        node = self.label(x + width - 8, 11, title, 11.5, color, True)
        node.node().setAlign(TextNode.ARight)
        if not self.modal:
            self.explain_button(
                button,
                localized_text('cash.hint').format(
                    cash=format_balance(self.game.cash),
                    debt=format_balance(self.game.debt),
                    days=format_number(runway, 1),
                ),
            )

    def toggle_game_menu(self):
        if self.modal == 'game-menu':
            self.dismiss()
        elif not self.modal:
            self.app.auto = False
            self.app.drag = None
            self.modal = 'game-menu'
            self.refresh()

    def game_menu_contains(self, position):
        if position is None:
            return False
        px, py = position
        return any(
            x <= px <= x + width and y <= py <= y + height
            for x, y, width, height in (self.GAME_MENU_TRIGGER, self.GAME_MENU_PANEL)
        )

    def open_waste_station(self):
        self._open_game_destination('waste', 0)

    def _open_game_destination(self, tab, section=None):
        if self.modal == 'game-menu':
            self.modal = ''
        self.open(tab, section)

    def _game_menu_dropdown(self):
        for widget in self.widgets:
            if widget is not self.game_menu_trigger:
                widget['state'] = DGG.DISABLED
        x, y, width, height = self.GAME_MENU_PANEL
        self.rect(0, y, self.w, self.h - y, p.SHADOW + '54')
        self.rect(x + 4, y + 6, width, height, p.SHADOW + 'A0')
        self.rect(x, y, width, height, p.PANEL)
        self.rect(x, y, width, 43, p.BASE)
        self.rect(x, y, 3, 43, p.ACCENT)
        self.icon('menu', x + 12, y + 10, p.ACCENT, 22)
        self.fit_label(x + 43, y + 11, width - 94, localized_text('game_menu.heading'), 19, p.TEXT, True)
        self.button(x + width - 42, y + 10, 30, 28, '×', self.dismiss, 'nav')
        available = self.app._available_save() is not None
        self.button(
            x + 12, y + 52, width - 24, 34, localized_text('game_menu.new'), self.restart, 'primary', icon='new-game'
        )
        self.button(
            x + 12, y + 91, width - 24, 34, localized_text('game_menu.save'), self.save, icon='save-game', shortcut='F5'
        )
        self.button(
            x + 12,
            y + 130,
            width - 24,
            34,
            localized_text('game_menu.load'),
            self.load,
            enabled=available,
            icon='load-game',
            shortcut='F9',
        )
        if self.app.autosave_failed:
            self.fit_label(x + 14, y + 172, width - 28, localized_text('saves.failed'), 12, p.WARNING)
        elif not available:
            self.fit_label(x + 14, y + 172, width - 28, localized_text('game_menu.no_save'), 12, p.MUTED)
        self.rect(x + 12, y + 204, width - 24, 1, p.BORDER)
        half = (width - 32) / 2
        self.button(
            x + 12,
            y + 216,
            half,
            34,
            self.TAB_TITLES['audio'],
            partial(self._open_game_destination, 'audio'),
            'nav',
            icon='audio',
        )
        self.button(
            x + 20 + half,
            y + 216,
            half,
            34,
            self.TAB_TITLES['help'],
            partial(self._open_game_destination, 'help', self.yard_menu.HELP_START_SECTION),
            'nav',
            icon='help',
        )
        self.button(
            x + 12,
            y + 255,
            width - 24,
            34,
            localized_text('screen_guide.button'),
            self.open_screen_guide,
            'nav',
            icon='help',
            shortcut='G',
        )
        self.rect(x + 12, y + 298, width - 24, 1, p.BORDER)
        self.button(x + 12, y + 307, width - 24, 34, 'Exit game', self.confirm_exit, 'normal', icon='exit-game')

    def confirm_exit(self):
        self.app.auto = False
        self.modal = 'exit-game'
        self.refresh()

    def _exit_game_dialog(self):
        width, height = 400, 180
        x, y = (self.w - width) / 2, (self.h - height) / 2
        self.rect(x + 4, y + 5, width, height, p.SHADOW + '85')
        self.rect(x, y, width, height, p.PANEL)
        self.rect(x, y, width, 3, p.ACCENT)
        self.icon('exit-game', x + 18, y + 20, p.ACCENT, 25)
        self.fit_label(x + 54, y + 20, width - 72, f'Exit {SHIPYARD_NAME}?', 22, p.TEXT, True)
        self.fit_label(
            x + 18,
            y + 65,
            width - 36,
            'Save your progress before leaving if you want to continue later.',
            14,
            p.MUTED,
            minimum=12,
        )
        self.button(x + 18, y + 123, 108, 38, 'Cancel', self.dismiss)
        self.button(x + width - 154, y + 123, 136, 38, 'Exit game', self.app.userExit, 'primary', icon='exit-game')
