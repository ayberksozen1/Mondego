"""Panda3D application lifecycle, input and camera control."""

import sys
from collections import deque
from pathlib import Path

from direct.showbase.ShowBase import ShowBase
from panda3d.core import (
    AntialiasAttrib,
    ClockObject,
    GraphicsWindow,
    OrthographicLens,
    TextNode,
    WindowProperties,
)

from yard_sim.audio import YardAudio
from yard_sim.catalogs.scheduling import CRANE_SHIFT_START
from yard_sim.desktop.camera import _AppCamera
from yard_sim.desktop.controls import _AppControls
from yard_sim.desktop.day_flow import _AppDayFlow
from yard_sim.desktop.focus import _AppFocus
from yard_sim.desktop.sessions import _AppSessions
from yard_sim.desktop.window import _mac_visible_screen, _window_within_screen
from yard_sim.game import Game
from yard_sim.scene.fleet import FleetScene
from yard_sim.scene.harbor import HarborScene
from yard_sim.scene.settings import WINDOW_RESOLUTION
from yard_sim.scene.staff import YardStaffScene
from yard_sim.storage.history import SaveHistory
from yard_sim.ui.hud import YardHUD
from yard_sim.ui.planning_lab import PlanningLab
from yard_sim.ui.style import load_ui_fonts


class ShipyardApp(_AppCamera, _AppFocus, _AppControls, _AppDayFlow, _AppSessions, ShowBase):
    "Coordinate daily yard finances, industrial risks, and the harbor camera."

    DECISION_DAY_LIMIT = 7
    # One second is already a full day at the fastest automatic speed.
    # Treat a longer gap as a suspended game, without charging missed shifts.
    MAX_PLAY_FRAME_SECONDS = 1.0
    CAMERA_DISTANCE = 96.0
    CAMERA_FAR_DEPTH = 650.0
    CAMERA_FOREGROUND_TOP = 26.0
    CAMERA_MAX_OPENING = 148.0
    CAMERA_MAX_FILM_HEIGHT = 222.0
    CAMERA_ZOOM_RATE = 13.0
    # Startup and new games can browse the most recently published checkpoints.
    _restored_history = None

    def openDefaultWindow(self, *args, **kwargs):
        if self.windowType == 'onscreen':
            original = kwargs.get('props') or WindowProperties.getDefault()
            properties = WindowProperties(original)
            if not properties.hasParentWindow():
                if self.pipe is None:
                    self.makeDefaultPipe()
                width, height = self.pipe.getDisplayWidth(), self.pipe.getDisplayHeight()
                display_size = (width, height) if min(width, height) > 0 else WINDOW_RESOLUTION
                properties.setSize(*display_size)
                properties.setFullscreen(True)
                properties.setFixedSize(False)
                kwargs['props'] = properties
        return super().openDefaultWindow(*args, **kwargs)

    def toggle_fullscreen(self):
        if self.win is None:
            return
        current = self.win.getProperties()
        properties = WindowProperties()
        if current.getFullscreen():
            properties.setFullscreen(False)
            area = _mac_visible_screen() if sys.platform == 'darwin' else None
            if area is None:
                width, height = self.pipe.getDisplayWidth(), self.pipe.getDisplayHeight()
                if min(width, height) > 0:
                    area = (0, 0, width, max(1, height - 48))
            if area is None:
                properties.setSize(*WINDOW_RESOLUTION)
            else:
                width, height, x, y = _window_within_screen(WINDOW_RESOLUTION, area)
                properties.setSize(width, height)
                properties.setOrigin(x, y)
        else:
            width, height = self.pipe.getDisplayWidth(), self.pipe.getDisplayHeight()
            display_size = (width, height) if min(width, height) > 0 else WINDOW_RESOLUTION
            properties.setSize(*display_size)
            properties.setFullscreen(True)
        self.win.requestProperties(properties)

    def interface_size(self):
        """Use client coordinates shared by Cocoa's window and mouse events."""
        if isinstance(self.win, GraphicsWindow):
            properties = self.win.getProperties()
            if properties.hasSize() and min(properties.getXSize(), properties.getYSize()) > 0:
                return properties.getXSize(), properties.getYSize()
        return self.getSize()

    def harbor_clock_hour(self):
        """Civil time on the current campaign day, shared by the HUD, sea and sky."""
        if getattr(self, '_harbor_clock_day', None) != (self.game, self.game.day):
            return float(CRANE_SHIFT_START)
        return self._harbor_hour

    def harbor_clock_minute(self):
        return min(1439, int(self.harbor_clock_hour() * 60.0 + 1e-8))

    def _set_harbor_clock(self, hour):
        self._harbor_clock_day = self.game, self.game.day
        self._harbor_hour = hour

    def _advance_harbor_clock(self, dt):
        if not self.normal_view() or not self.game._check_open():
            return
        if self.auto and self.vessel_scene.refit_transfer_panel:
            return

        # A manual campaign waits at midnight for the player's next shift.
        # Auto uses the same clock to close the shift exactly once at midnight.
        seconds_per_day = 4.0 if self.auto else 96.0
        hour = self.harbor_clock_hour() + dt * 24.0 * self.speed / seconds_per_day
        if hour < 24.0:
            self._set_harbor_clock(hour)
            return
        self._set_harbor_clock(24.0 - 1e-8)
        if self.auto:
            previous_day = self.game.day
            self.next_day(muted_state=True)
            if self.auto and self.game.day > previous_day and self.normal_view():
                self._set_harbor_clock(min(hour - 24.0, 24.0 - 1e-8))

    def _clock_window_active(self):
        if self.mainWinMinimized:
            return False
        if isinstance(self.win, GraphicsWindow):
            props = self.win.getProperties()
            return not props.hasForeground() or props.getForeground()
        return True

    def _interface_geometry(self):
        scale = self.pixel2d.getScale()
        return (*self.interface_size(), scale.x, scale.z)

    def __init__(self):
        super().__init__()
        self.disableMouse()
        self.ui_fonts = load_ui_fonts(self)
        TextNode.setDefaultFont(self.ui_fonts[0])
        self.render.setAntialias(AntialiasAttrib.MAuto)
        self.clock = ClockObject.getGlobalClock()
        self._clock_was_playing = False
        self.elapsed = 0.0
        self._tooltip_query = None
        self._tooltip_next_at = 0.0
        self.auto, self.speed = False, 1
        self.game = Game()
        folder_path = Path.home() / 'Mondego'
        self.planning_lab = PlanningLab(folder_path / 'experiments')
        self.save_path = folder_path / 'mondego.json'
        self.save_history = SaveHistory(folder_path / 'autosaves')
        self.developer_save_path = folder_path / 'developer' / 'mondego.json'
        self.developer_save_history = SaveHistory(folder_path / 'developer' / 'autosaves')
        self.checkpoint_ancestors = ()
        self.autosave_failed = False
        self.load_options = ()
        self.load_return_modal = ''
        self.loading_developer = False
        self.selected_save = None
        self.keys = {}
        self.drag = None
        self.bay_focus = None
        self._construction_queue = deque()
        self._construction_shot = self._construction_origin = None
        self._construction_priority_until = 0.0
        self._delivery_departure_view = None
        self.port_lens = OrthographicLens()
        self.port_lens.setNearFar(1.0, self.CAMERA_FAR_DEPTH)
        self.camNode.setLens(self.port_lens)
        self.reset_camera()
        self.slide = 0.0
        self.harbor_scene = HarborScene(self)
        self.structure_volumes = self._collect_structure_volumes()
        self.vessel_scene = FleetScene(self, self.harbor_scene)
        self.trial_replay = None
        self.yard_staff = YardStaffScene(self, self.harbor_scene)
        self.harbor_scene.update(0.0, 0.0, self.game)
        self.vessel_scene.update(0.0, 0.0, self.game)
        self.yard_staff.update(0.0, 0.0, self.game)
        self.yard_audio = YardAudio(self.musicManager, folder_path / 'audio.json')
        self.finalExitCallbacks.append(self.yard_audio.close)
        self.difficulty_choice = 'normal'
        self.ruleset_choice = 'game'
        self.hud = YardHUD(self)
        self.open_difficulty('difficulty-first')
        self._last_interface_geometry = self._interface_geometry()
        self.place_camera(0)
        self.bind_controls()
        self.taskMgr.add(self.frame, 'shipyard-frame')

    def frame(self, task):
        elapsed = max(0.0, self.clock.getDt())
        dt = min(0.15, elapsed)
        self.elapsed += dt
        playing = self.normal_view() and self._clock_window_active()
        if playing and self._clock_was_playing and elapsed <= self.MAX_PLAY_FRAME_SECONDS:
            self._advance_harbor_clock(elapsed)
        self._clock_was_playing = playing
        if self.yard_audio.available:
            sea = self.game.marine_conditions()
            climate = self.game.climate_on()
            self.yard_audio.update_weather(
                self.game.weather,
                dt,
                self.elapsed,
                harbor_wave=sea['harbor_hs'],
                wind_speed=sea['wind_speed'],
                sky=sea['sky'],
                fog=climate.fog_at(self.harbor_clock_hour()),
                snow_kind=climate.snow_kind,
            )
        if self.yard_audio.update() and self.hud.tab == 'audio' and not self.hud.modal:
            self.hud.refresh()
        geometry = self._interface_geometry()
        if geometry != self._last_interface_geometry and all(geometry):
            self._last_interface_geometry = geometry
            self.hud.refresh()
        # Update Panda3D scene nodes on the main thread.
        if self.planning_lab.collect_phase(self.elapsed) and self.hud.tab == 'planning' and not self.hud.modal:
            yard_menu = self.hud.yard_menu
            if (
                self.planning_lab.result_value is not None
                and not self.planning_lab.underway
                and not self.planning_lab.error_detail
                and yard_menu.section_positions.get('planning') == 1
            ):
                self.hud.open('planning', 2, automatic_load=True)
            else:
                self.hud.refresh()
        if self.hud.message and self.elapsed >= self.hud.message_until:
            self.hud.message = ''
            self.hud.refresh()
        if self.normal_view():
            if self.hud.boat_catalog_drag is not None:
                self.hud.move_boat_catalogue_drag(self.mouse_xy())
            keyboard_keys = self.keys
            turn_angle = int(keyboard_keys['right'] or keyboard_keys['d']) - int(
                keyboard_keys['left'] or keyboard_keys['a']
            )
            height = int(keyboard_keys['up'] or keyboard_keys['w']) - int(keyboard_keys['down'] or keyboard_keys['s'])
            self.heading_angle += turn_angle * 50 * dt
            self.vertical_elevation += height * 35 * dt
            if self.drag is not None:
                pos = self.mouse_xy()
                if pos:
                    self.heading_angle -= (pos[0] - self.drag[0]) * 0.27
                    self.vertical_elevation += (pos[1] - self.drag[1]) * 0.20
                self.drag = pos
        watching_fire_panel = self.hud.tab == 'impact' and self.hud.yard_menu.section_positions.get('impact') == 4
        old_fire_button = self.harbor_scene.fire_response.watch_button_key if watching_fire_panel else None
        self.harbor_scene.update(self.elapsed, dt, self.game, playing=playing)
        self.hud.update_tide_readout()
        fire_button_changed = (
            watching_fire_panel and old_fire_button != self.harbor_scene.fire_response.watch_button_key
        )
        shown_delivery = self.hud.yard_menu.summary_delivery_id if self.hud.tab == 'journal' else None
        departure_waiting = shown_delivery in self.vessel_scene.pending_departures
        watching_tanker_panel = self.hud.tab == 'waste' and self.hud.yard_menu.section_positions.get('waste') == 1
        tanker_visible = watching_tanker_panel and self.vessel_scene.waste_tanker.watch_position is not None
        self.vessel_scene.update(self.elapsed, dt, self.game)
        departure_ready = departure_waiting and shown_delivery not in self.vessel_scene.pending_departures
        tanker_changed = watching_tanker_panel and tanker_visible != (
            self.vessel_scene.waste_tanker.watch_position is not None
        )
        if not self.hud.modal and (departure_ready or tanker_changed or fire_button_changed):
            self.hud.refresh()
        self.yard_staff.update(self.elapsed, dt, self.game)
        self.update_trial_replay(dt)
        self.place_camera(dt)
        self.yard_audio.update_gulls(playing, self.elapsed, self.harbor_scene.gull_call_cue)
        self.update_tooltip()
        return task.cont
