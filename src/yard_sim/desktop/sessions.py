"""Game sessions: saving, loading, checkpoints, difficulty and game mode."""

import secrets

from yard_sim.catalogs.campaign import DEVELOPER_MODE_ENABLED, DIFFICULTY_LEVELS, RULESETS
from yard_sim.game import Game
from yard_sim.resources import localized_text
from yard_sim.simulation.yard.assistant import ASSISTANT_DIFFICULTIES
from yard_sim.ui.save_picker import save_options


def new_campaign_seed():
    """A fresh seed for every new campaign, so that two campaigns at one level do not repeat each other."""
    return secrets.randbelow(10**9) + 1


class _AppSessions:
    """Save, load and start game sessions."""

    def save(self):
        if self.hud.modal == 'game-menu':
            self.hud.modal = ''
        if self.hud.modal not in ('', 'mode-result'):
            return
        try:
            path, history = self._save_storage()
            history.save_manual(
                self.game, self.checkpoint_ancestors, manual_path=path, harbor_minute=self.harbor_clock_minute()
            )
            message = (
                localized_text('saves.dev_saved')
                if self.game.developer_mode
                else localized_text('yard_app.save.notice.2')
            )
            self.hud.notice(message)
        except (OSError, ValueError) as error:
            self.hud.notice(localized_text('yard_app.save.notice.3') + str(error), False)

    def save_checkpoint(self):
        try:
            manual, history = self._save_storage()
            self.checkpoint_ancestors = history.record(
                self.game, self.checkpoint_ancestors, manual_path=manual, harbor_minute=self.harbor_clock_minute()
            )
        except (OSError, ValueError):
            self.autosave_failed = True
        else:
            self.autosave_failed = False

    def _save_storage(self, *, developer=None):
        developer = self.game.developer_mode if developer is None else developer
        if developer:
            return self.developer_save_path, self.developer_save_history
        return self.save_path, self.save_history

    def _load_checkpoints(self, history):
        paths = self.checkpoint_ancestors if history is self._restored_history else history.read()
        return tuple(path for path in paths if path.is_file())

    def save_paths(self, *, developer=None):
        developer = self.game.developer_mode if developer is None else developer
        if developer and not DEVELOPER_MODE_ENABLED:
            return ()
        manual, history = self._save_storage(developer=developer)
        auto = self._load_checkpoints(history)
        return (manual, *auto) if manual.is_file() else auto

    def _available_save(self, *, developer=None):
        return next(iter(self.save_paths(developer=developer)), None)

    def open_difficulty(self, modal):
        self.auto = False
        self.drag = None
        restarting = modal == 'difficulty-restart'
        self.difficulty_choice = self.game.difficulty if restarting else 'normal'
        mode = self.game.mode_status() if restarting else None
        if restarting and DEVELOPER_MODE_ENABLED and self.game.developer_mode:
            self.game_mode_choice = 'developer'
        else:
            self.game_mode_choice = mode['mode'] if mode else 'free'
        self.game_objective_choice = 'cash' if mode and mode['objective'] == 'cash' else 'dual_flagship'
        # A restart keeps the rules of the campaign it replaces; a first campaign starts with the game's.
        self.ruleset_choice = self.game.ruleset if restarting else 'game'
        self.difficulty_return_modal = 'mode-result' if self.hud.modal == 'mode-result' else ''
        self.hud.modal = modal
        self.hud.message = ''
        self.hud.refresh()

    def select_difficulty(self, key):
        if self.hud.modal.startswith('difficulty-') and key in DIFFICULTY_LEVELS:
            self.difficulty_choice = key
            self.hud.refresh()

    def open_game_mode(self):
        modal = self.hud.modal
        if modal in ('difficulty-first', 'difficulty-restart'):
            self.hud.modal = 'mode-first' if modal == 'difficulty-first' else 'mode-restart'
            self.hud.message = ''
            self.hud.refresh()

    def select_game_mode(self, mode):
        enabled = mode in ('free', 'timed') or (mode == 'developer' and DEVELOPER_MODE_ENABLED)
        if self.hud.modal in ('mode-first', 'mode-restart') and enabled:
            self.game_mode_choice = mode
            self.hud.refresh()

    def select_game_objective(self, objective):
        if (
            self.hud.modal in ('mode-first', 'mode-restart')
            and self.game_mode_choice == 'timed'
            and objective in ('dual_flagship', 'cash')
        ):
            self.game_objective_choice = objective
            self.hud.refresh()

    def select_ruleset(self, ruleset):
        if self.hud.modal in ('mode-first', 'mode-restart') and ruleset in RULESETS:
            self.ruleset_choice = ruleset
            self.hud.refresh()

    def commit_game_mode(self):
        if self.hud.modal in ('mode-first', 'mode-restart'):
            mode = self.game_mode_choice
            objective = self.game_objective_choice if mode == 'timed' else None
            self.confirm(difficulty=self.difficulty_choice, mode=mode, objective=objective, ruleset=self.ruleset_choice)

    def ask_load(self):
        previous = self.hud.modal
        choosing_mode = previous in ('mode-first', 'mode-restart')
        developer = DEVELOPER_MODE_ENABLED and (
            self.game_mode_choice == 'developer'
            if choosing_mode
            else previous != 'difficulty-first' and self.game.developer_mode
        )
        if previous not in ('', 'game-menu', 'difficulty-first', 'mode-first', 'mode-result') and not (
            previous == 'mode-restart' and developer
        ):
            return
        paths = self.save_paths(developer=developer)
        if not paths:
            if previous == 'game-menu':
                self.hud.modal = ''
            self.hud.notice(localized_text('yard_app.ask_load.notice.1'), False)
            return
        manual, _ = self._save_storage(developer=developer)
        self.load_options = save_options(paths, manual, developer)
        self.selected_save = next((option.path for option in self.load_options if option.readable), None)
        self.load_return_modal = previous
        self.loading_developer = developer
        self.auto = False
        self.drag = None
        self.hud.modal = 'load-game'
        self.hud.message = ''
        self.hud.refresh()

    def select_save(self, path):
        if self.hud.modal == 'load-game' and any(entry.path == path and entry.readable for entry in self.load_options):
            self.selected_save = path
            self.hud.message = ''
            self.hud.refresh()

    def dismiss_load(self):
        self.hud.modal = self.load_return_modal
        self.load_options = ()
        self.loading_developer = False
        self.selected_save = None
        self.hud.message = ''
        self.hud.refresh()

    def confirm(self, *, difficulty=None, mode='free', objective=None, ruleset='game'):
        modal = self.hud.modal
        creating = difficulty is not None and modal in ('mode-first', 'mode-restart')
        loading = modal == 'load-game' and self.selected_save is not None
        if not (creating or loading):
            return
        path = self.selected_save if loading else None
        history = ()
        storage = None
        if loading:
            manual, storage = self._save_storage(developer=self.loading_developer)
            selected = next((option for option in self.load_options if option.readable and option.path == path), None)
            if selected is None:
                return
        try:
            if creating:
                new_value = Game.new_free_game(
                    difficulty, seed=new_campaign_seed(), mode=mode, objective=objective, ruleset=ruleset
                )
                # Easier levels hand routine bookings to the assistant from the first day.
                assisted = (
                    difficulty in ASSISTANT_DIFFICULTIES and mode != 'developer' and new_value.start_yard_assistant()[0]
                )
            else:
                history = self._load_checkpoints(storage)
                if path != manual and path not in history:
                    raise FileNotFoundError(path)
                new_value, saved_names = selected.restore(self.loading_developer)
        except (OSError, ValueError) as error:
            if loading:
                paths = self.save_paths(developer=self.loading_developer)
                self.load_options = save_options(paths, manual, self.loading_developer)
                if not any(option.path == path and option.readable for option in self.load_options):
                    self.selected_save = None
            message = localized_text('saves.selection_missing') if isinstance(error, FileNotFoundError) else str(error)
            self.hud.notice(message, False)
            return
        if loading and path == manual:
            ancestors = storage.manual_ancestors(new_value, history, saved_names)
        else:
            ancestors = history[history.index(path) :] if path in history else ()
        if creating:
            text = localized_text('mode.started_timed') if mode == 'timed' else localized_text('start.started')
            message = text.format(level=DIFFICULTY_LEVELS[new_value.difficulty]['label'])
            if assisted:
                message = f'{message} {localized_text("assistant.started")}'
            if new_value.ruleset == 'simulation':
                message = f'{message} {localized_text("ruleset.started")}'
        else:
            message = (
                localized_text('saves.restored') if path in history else localized_text('yard_app.confirm.notice.4')
            )
        self._restored_history = storage
        self._install_session(new_value, ancestors, message)

    def _install_session(self, game, ancestors, message):
        """Switch every live view to the validated yard before the first HUD redraw."""
        self.game = game
        self._clock_was_playing = False
        self._set_harbor_clock(game.saved_harbor_minute() / 60.0)
        self.checkpoint_ancestors = ancestors
        self.autosave_failed = False
        self.load_options = ()
        self.load_return_modal = ''
        self.loading_developer = False
        self.selected_save = None
        self.difficulty_return_modal = ''
        self.auto, self.speed = False, 1
        self.drag = None
        self.keys = dict.fromkeys(self.keys, False)
        self.hud.reset_session()
        self._reset_camera_pose()
        self.harbor_scene.update(self.elapsed, 0.0, game)
        self.vessel_scene.update(self.elapsed, 0.0, game)
        self.yard_staff.update(self.elapsed, 0.0, game)
        self.place_camera(0.0, snap_panel_offset=True)
        if not self.hud.show_mode_result_if_finished():
            self.hud.notice(message)
