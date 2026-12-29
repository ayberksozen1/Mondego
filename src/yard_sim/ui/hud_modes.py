"""Game-mode dialogs: mode choice, goal progress and the end-of-mode result."""

from functools import partial

from yard_sim.catalogs.campaign import DEVELOPER_MODE_ENABLED, DIFFICULTY_LEVELS, RULESETS, TIMED_RULES
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.presentation.labels import format_euros, format_number
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p

RULES_ROW = 84


class _HudModes:
    """Draw the game-mode choice, progress and result."""

    def _mode_option(self, key, x, y, width, height):
        chosen = self.app.game_mode_choice == key
        if key == 'free':
            caption, description = localized_text('mode.free'), localized_text('mode.free_hint')
            kind, variant = 'harbor', None
        elif key == 'timed':
            caption, description = localized_text('mode.timed'), localized_text('mode.timed_hint')
            kind, variant = 'yard_board', 'project-board'
        else:
            caption, description = localized_text('setup.developer'), localized_text('setup.developer_hint')
            kind, variant = 'panel_art', 'engineering'
        self.rect(x, y, width, height, p.ACCENT if chosen else p.BORDER)
        self.rect(x + 2, y + 2, width - 4, height - 4, p.SELECTED if chosen else p.PANEL)
        self.art(x + 10, y + 10, width - 20, 74, kind, variant)
        if chosen:
            self.rect(x + width - 98, y + 16, 82, 21, p.PAPER)
            self.centered(x + width - 98, y + 18, 82, localized_text('difficulty.selected'), 12, p.ACCENT, True)
        self.fit_label(x + 13, y + 92, width - 26, caption, 22, p.TEXT, True)
        self.label(x + 13, y + 125, description, 14, p.MUTED, wrap=width - 26)
        self.button(x, y, width, height, caption, partial(self.app.select_game_mode, key), 'difficulty-card')

    def _ruleset_choice(self, x, y, width):
        """The game's rules or the simulation's, which limit the crew of one hull; RULES_ROW high."""
        app = self.app
        label_width, gap = 120, 14
        self.fit_label(x, y + 7, label_width - 10, localized_text('ruleset.title'), 17, p.TEXT, True)
        option_width = (width - label_width - gap) / 2
        for i, key in enumerate(RULESETS):
            chosen = app.ruleset_choice == key
            left = x + label_width + i * (option_width + gap)
            caption = localized_text(f'ruleset.{key}')
            self.rect(left, y, option_width, 34, p.ACCENT if chosen else p.BORDER)
            self.rect(left + 2, y + 2, option_width - 4, 30, p.SELECTED if chosen else p.PANEL)
            self.centered(left, y + 8, option_width, caption, 15, p.TEXT, True)
            self.button(left, y, option_width, 34, caption, partial(app.select_ruleset, key), 'difficulty-card')
        self.label(x, y + 42, localized_text(f'ruleset.{app.ruleset_choice}_hint'), 13, p.MUTED, wrap=width)

    def _mode_dialog(self):
        app = self.app
        timed = app.game_mode_choice == 'timed'
        developer = app.game_mode_choice == 'developer'
        width = min(1018, self.w - 62)
        # The rules row sits under the mode cards and moves everything below it down.
        shift = RULES_ROW
        height = (551 if timed else 406 if developer else 370) + shift
        x, y = self._dialog_frame(width, height)
        body = width - 48
        self.fit_label(x + 24, y + 20, body, localized_text('mode.title'), 32, p.TEXT, True)
        level = DIFFICULTY_LEVELS[app.difficulty_choice]['label']
        self.fit_label(x + 24, y + 66, body, localized_text('mode.difficulty').format(level=level), 16, p.MUTED)
        modes = ('free', 'timed', 'developer') if DEVELOPER_MODE_ENABLED else ('free', 'timed')
        gap = 14
        card_width = (body - gap * (len(modes) - 1)) / len(modes)
        for i, key in enumerate(modes):
            self._mode_option(key, x + 24 + i * (card_width + gap), y + 101, card_width, 174)
        self._ruleset_choice(x + 24, y + 287, body)
        if timed:
            rules = TIMED_RULES[app.difficulty_choice]
            self.fit_label(x + 24, y + 286 + shift, body, localized_text('mode.goal_title'), 17, p.TEXT, True)
            goal_width = (body - gap) / 2
            for i, (goal, limit) in enumerate((('dual_flagship', rules['deadline']), ('cash', rules['cash_deadline']))):
                chosen = app.game_objective_choice == goal
                left, top = x + 24 + i * (goal_width + gap), y + 316 + shift
                caption = self._mode_goal_name(goal)
                self.rect(left, top, goal_width, 106, p.ACCENT if chosen else p.BORDER)
                self.rect(left + 2, top + 2, goal_width - 4, 102, p.SELECTED if chosen else p.PANEL)
                self.fit_label(left + 12, top + 8, goal_width - 24, caption, 17, p.TEXT, True)
                if goal == 'cash':
                    deadline = localized_text('mode.cash_and_deadline').format(
                        cash=format_number(rules['cash']), day=limit
                    )
                    detail_y = top + 44
                else:
                    yacht, navy = app.game.mode_flagship_models(goal)
                    self.fit_label(left + 12, top + 35, goal_width - 24, BOAT_TYPES[yacht]['name'], 14, p.TEXT)
                    self.fit_label(
                        left + 12,
                        top + 54,
                        goal_width - 24,
                        localized_text('mode.alternative').format(vessel=BOAT_TYPES[navy]['name']),
                        14,
                        p.TEXT,
                    )
                    deadline = localized_text('mode.deadline').format(day=limit)
                    detail_y = top + 79
                self.fit_label(left + 12, detail_y, goal_width - 24, deadline, 15, p.ACCENT if chosen else p.MUTED)
                self.button(
                    left, top, goal_width, 106, caption, partial(app.select_game_objective, goal), 'difficulty-card'
                )
            note = (
                localized_text('mode.dual_note')
                if app.game_objective_choice == 'dual_flagship'
                else localized_text('mode.cash_note')
            )
            self.label(x + 24, y + 435 + shift, note, 13, p.MUTED, wrap=body)
        elif developer:
            self.fit_label(x + 24, y + 291 + shift, body, localized_text('setup.developer_saves'), 15, p.MUTED)
        bottom = y + height - 65
        self.rect(x + 24, bottom - 12, body, 1, p.BORDER)
        self.button(x + 24, bottom, 174, 41, localized_text('mode.back'), self.dismiss)
        if developer:
            self.button(
                x + 210,
                bottom,
                177,
                41,
                localized_text('setup.load_test'),
                app.ask_load,
                enabled=app._available_save(developer=True) is not None,
            )
        start = localized_text('setup.start_test') if developer else localized_text('mode.start')
        self.button(x + width - 223, bottom, 199, 41, start, app.commit_game_mode, 'gold')
        if self.message and not self.message_ok:
            self.fit_label(x + 24, y + height - 19, body, self.message, 12, p.WARNING, minimum=10)

    @staticmethod
    def _mode_goal_name(objective):
        if objective == 'flagship':
            return localized_text('mode.flagship')
        if objective == 'dual_flagship':
            return localized_text('mode.dual')
        return localized_text('mode.cash')

    def _mode_progress_info(self, status):
        if status['objective'] == 'cash':
            cash, target = status['net_cash'], status['target']
            return (
                localized_text('mode.progress_cash').format(cash=format_euros(cash), target=format_euros(target)),
                cash / target,
            )
        if status['state'] == 'won':
            if status['objective'] == 'flagship':
                return localized_text('mode.delivered'), 1.0
            job = self.game.mode_goal_delivery(status)
            return localized_text('mode.vessel_delivered').format(vessel=BOAT_TYPES[job['type']]['name']), 1.0
        job = self.game.mode_flagship_project(status['objective'])
        if job is None:
            if status['objective'] == 'flagship':
                return localized_text('mode.waiting'), 0.0
            return localized_text('mode.vessel_waiting'), 0.0
        fraction = self.game.progress_fraction(job)
        if fraction >= 1.0:
            return localized_text('mode.awaiting_delivery'), 1.0
        return localized_text('mode.build_progress').format(percent=format_number(fraction * 100)), fraction

    @staticmethod
    def _mode_days(status):
        remaining = status['days_left']
        if not remaining:
            return localized_text('mode.last_day')
        return localized_text('mode.days_left').format(count=remaining)

    def _mode_progress_chip(self):
        status = self.mode_snapshot
        if status['mode'] != 'timed' or self.modal:
            return
        width = min(246, self.panel_x - 448)
        x, y, height = self.panel_x - width - 12, 77, 53
        self.hot.append((x, y, width, height))
        self.rect(x, y, width, height, p.PANEL + 'EF')
        self.rect(x, y, 3, height, p.ACCENT)
        title = localized_text('mode.chip').format(goal=self._mode_goal_name(status['objective']))
        self.fit_label(x + 10, y + 6, width - 38, title, 13, p.ACCENT, True)
        self.label(x + width - 22, y + 5, '›', 17, p.ACCENT, True)
        progress, fraction = self._mode_progress_info(status)
        if status['state'] == 'playing':
            detail = localized_text('mode.chip_details').format(days=self._mode_days(status), progress=progress)
        else:
            detail = self._mode_result_title(status)
        self.fit_label(x + 10, y + 25, width - 19, detail, 13, p.TEXT, minimum=10)
        self.bar(x + 10, y + 43, width - 20, 3, fraction)
        button = self.button(
            x, y, width, height, localized_text('mode.progress_button'), self.open_mode_status, 'difficulty-card'
        )
        self.explain_button(button, detail)

    @staticmethod
    def _mode_result_title(status):
        if status['state'] == 'won':
            return localized_text('mode.result_won')
        return localized_text('mode.result_lost')

    @staticmethod
    def _mode_result_detail(status):
        reason = status['reason']
        if reason == 'goal':
            return localized_text('mode.goal_met')
        if reason == 'closure':
            return localized_text('mode.closure')
        return localized_text('mode.expired')

    def open_mode_status(self):
        status = self.game.mode_status()
        if status['mode'] != 'timed':
            return
        self.app.auto = False
        self.app.drag = None
        self.modal = 'mode-result' if status['state'] != 'playing' else 'mode-progress'
        self.message = ''
        self.refresh()

    def show_mode_result_if_finished(self, *, checkpoint=False):
        self.game.check_mode_outcome()
        if not self.game.session_finished:
            return False
        if checkpoint:
            self.app.save_checkpoint()
        self.open_mode_status()
        return True

    def _mode_finish_breakdown(self, report, x, y, width):
        self.rect(x, y, width, 1, p.BORDER)
        y += 14
        if report['objective'] == 'cash':
            self._mode_cash_breakdown(report, x, y, width)
        else:
            self._mode_flagship_breakdown(report, x, y, width)

    def _mode_cash_breakdown(self, report, x, y, width):
        self.label(x, y, localized_text('results.cash_title'), 17, p.TEXT, True)
        detail = localized_text('results.cash_elapsed').format(days=report['elapsed_days'], count=report['deliveries'])
        if report['last_delivery_day'] is not None:
            detail += ' · ' + localized_text('results.last_delivery').format(day=report['last_delivery_day'])
        self.fit_label(x, y + 25, width, detail, 14, p.MUTED, minimum=11)
        cash_lines = (
            (localized_text('results.cash_on_hand'), report['cash']),
            (localized_text('results.loan_principal'), -report['debt']),
            (localized_text('results.open_receipts'), -report['held_receipts']),
        )
        ledger_lines = (
            (localized_text('results.recorded_income'), report['recorded_income']),
            (localized_text('results.recorded_expense'), report['recorded_expense']),
            (localized_text('results.recorded_balance'), report['recorded_balance']),
        )
        half = (width - 26) / 2
        for column, entries in enumerate((cash_lines, ledger_lines)):
            left = x + column * (half + 26)
            for index, (label, amount) in enumerate(entries):
                top = y + 56 + index * 37
                self.fit_label(left, top, half, label, 13, p.MUTED, minimum=11)
                tone = p.WARNING if amount < 0 else p.TEXT
                self.fit_label(left, top + 16, half, format_euros(amount or 0.0, 2), 16, tone, True, minimum=12)
        self.label(x, y + 174, localized_text('mode.cash_note'), 13, p.MUTED, wrap=width)

    def _mode_flagship_breakdown(self, report, x, y, width):
        ship = report['flagship']
        dual = report['objective'] == 'dual_flagship'
        title = localized_text('results.flagship_title')
        if dual:
            title = (
                localized_text('mode.project_title').format(vessel=ship['name'])
                if ship
                else localized_text('mode.dual')
            )
        self.fit_label(x, y, width, title, 17, p.TEXT, True)
        if ship is None:
            note = localized_text('mode.uncontracted') if dual else localized_text('results.uncontracted')
            self.label(x, y + 26, note, 14, p.MUTED, wrap=width)
            note = localized_text('results.cash_elapsed').format(
                days=report['elapsed_days'], count=report['deliveries']
            )
            if report['drydock_ready_day'] is not None:
                note += ' · ' + localized_text('results.drydock_ready').format(day=report['drydock_ready_day'])
            self.fit_label(x, y + 57, width, note, 14, p.TEXT, minimum=11)
            return

        phases = [localized_text('results.signed_day').format(day=ship['accepted_day'])]
        if ship['float_out_day'] is not None:
            phases.append(localized_text('results.float_out_day').format(day=ship['float_out_day']))
        if ship['delivered_day'] is not None:
            phases.append(localized_text('results.delivered_day').format(day=ship['delivered_day']))
        self.fit_label(x, y + 23, width, ' · '.join(phases), 14, p.TEXT, True, minimum=11)
        span = localized_text('results.flagship_elapsed').format(
            before=ship['pre_contract_days'], total=ship['total_days']
        )
        self.fit_label(x, y + 44, width, span, 14, p.MUTED, minimum=11)

        if ship['days'] is not None:
            half = (width - 26) / 2
            rows = (
                (localized_text('menus.delivery_duration.titles.production.1'), 'production'),
                (localized_text('menus.delivery_duration.titles.materials.1'), 'materials'),
                (localized_text('results.checks'), 'checks'),
                (localized_text('menus.delivery_duration.titles.rework.1'), 'rework'),
                (localized_text('results.halts'), 'halt'),
                (localized_text('results.other'), 'other'),
            )
            for index, (label, key) in enumerate(rows):
                left = x + (index % 2) * (half + 26)
                top = y + 69 + (index // 2) * 23
                row = localized_text('results.day_count').format(label=label, count=ship['days'][key])
                self.fit_label(left, top, half, row, 14, p.TEXT, minimum=11)
            recorded = localized_text('results.measured_days').format(
                measured=ship['measured_days'], total=ship['total_days']
            )
            self.fit_label(x, y + 140, width, recorded, 12, p.MUTED, minimum=10)
        else:
            self.label(x, y + 75, localized_text('results.archived_dates'), 13, p.MUTED, wrap=width)

        if ship['trial_count']:
            trial = localized_text('results.trials').format(
                count=ship['trial_count'], failed=ship['failed_trials'], day=ship['last_trial_day']
            )
        elif ship['scheduled_trial_day'] is not None:
            trial = localized_text('results.trial_booked').format(day=ship['scheduled_trial_day'])
        else:
            trial = localized_text('results.trial_unrecorded')
        self.fit_label(x, y + 166, width, trial, 14, p.TEXT, minimum=11)
        if ship['floating_to_pass_days'] is not None:
            span = localized_text('results.trial_span').format(days=ship['floating_to_pass_days'])
            self.fit_label(x, y + 188, width, span, 13, p.MUTED, minimum=11)
        elif ship['trial_count'] and ship['scheduled_trial_day'] is not None:
            booked = localized_text('results.trial_booked').format(day=ship['scheduled_trial_day'])
            self.fit_label(x, y + 188, width, booked, 13, p.MUTED, minimum=11)

    def _mode_flagship_paths(self, status, x, y, width):
        game = self.game
        for index, kind in enumerate(game.mode_flagship_models(status['objective'])):
            top = y + index * 82
            self.rect(x, top, width, 75, p.SURFACE)
            self.art(x + 6, top + 6, 108, 63, 'vessel', kind)
            left, space = x + 125, width - 135
            self.fit_label(left, top + 8, space, BOAT_TYPES[kind]['name'], 16, p.TEXT, True)
            job = game.mode_flagship_project(status['objective'], kind=kind)
            if job:
                fraction = game.progress_fraction(job)
                detail = (
                    localized_text('mode.awaiting_delivery')
                    if fraction == 1.0
                    else localized_text('mode.build_progress').format(percent=format_number(fraction * 100))
                )
                self.bar(left, top + 61, space, 3, fraction)
            else:
                detail = (
                    game.capacity_reason(kind)
                    or game.naval_gate(kind)
                    or (
                        localized_text('mode.offer_available')
                        if any(offer['type'] == kind and not offer.get('refit') for offer in game.offers)
                        else localized_text('mode.next_offer')
                    )
                )
            self.label(left, top + 31, detail, 13, p.TEXT if job else p.MUTED, wrap=space)

    def _mode_status_dialog(self):
        status = self.mode_snapshot
        terminal = status['state'] != 'playing'
        show_paths = not terminal and status['objective'] == 'dual_flagship'
        width = min(self.w - 62, 606 if terminal or show_paths else 560)
        height = 504 if terminal else 379 if show_paths else 292
        accent = {'lost': p.DANGER, 'won': p.SUCCESS}.get(status['state'], p.ACCENT)
        x, y = self._dialog_frame(width, height, accent=accent)
        title = self._mode_result_title(status) if terminal else localized_text('mode.progress_title')
        self.label(x + 20, y + 22, title, 27, p.TEXT, True)
        self.label(x + 20, y + 64, self._mode_goal_name(status['objective']), 19, accent, True)
        if terminal:
            timeline = localized_text('mode.finished_day').format(
                day=status['finished_day'], deadline=status['deadline']
            )
        else:
            timeline = localized_text('mode.timeline').format(
                current=self.game.day, deadline=status['deadline'], remaining=self._mode_days(status)
            )
        self.label(x + 20, y + 96, timeline, 14, p.MUTED)
        if show_paths:
            self._mode_flagship_paths(status, x + 20, y + 128, width - 40)
        else:
            progress, fraction = self._mode_progress_info(status)
            self.fit_label(x + 20, y + 129, width - 40, progress, 17, p.TEXT, True)
            self.bar(x + 20, y + 160, width - 40, 5, fraction, accent)
        if terminal:
            self.label(x + 20, y + 181, self._mode_result_detail(status), 15, p.TEXT, wrap=width - 40)
            report = self.game.mode_result_report()
            self._mode_finish_breakdown(report, x + 20, y + 215, width - 40)
        elif status['objective'] == 'cash':
            self.label(x + 20, y + 189, localized_text('mode.cash_note'), 13, p.MUTED, wrap=width - 40)
        buttons_y = y + height - 61
        if terminal:
            button_width = (width - 70) / 4
            self.button(x + 20, buttons_y, button_width, 38, localized_text('mode.inspect'), self.dismiss)
            self.button(x + 30 + button_width, buttons_y, button_width, 38, localized_text('mode.save'), self.save)
            self.button(
                x + 40 + 2 * button_width,
                buttons_y,
                button_width,
                38,
                localized_text('game_menu.load'),
                self.app.ask_load,
                enabled=self.app._available_save() is not None,
            )
            self.button(
                x + 50 + 3 * button_width, buttons_y, button_width, 38, localized_text('mode.new'), self.restart, 'gold'
            )
        else:
            self.button(x + 20, buttons_y, 177, 38, localized_text('mode.return'), self.dismiss, 'primary')
        if self.message:
            self.fit_label(
                x + 20,
                y + height - 17,
                width - 40,
                self.message,
                12,
                p.SUCCESS if self.message_ok else p.WARNING,
                minimum=10,
            )
