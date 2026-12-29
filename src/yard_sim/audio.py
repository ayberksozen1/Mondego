"""Harbor ambience and interface sounds: gulls, weather, shift cues and menu clicks."""

import base64
import contextlib
import json
import math
import os
import tempfile
from pathlib import Path
from random import Random
from time import monotonic

from panda3d.core import Filename

from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.coastal_climate import PORT_SNOW_TYPES
from yard_sim.resources import _read_media
from yard_sim.scene.lighting import _STORM_CUE_PERIOD, _STORM_LIGHT_TIME, _STORM_RUMBLE_DELAY

# The original music, harbor ambience, weather, and effects are synthesized without third-party samples. CC0 1.0 applies only to the audio.
_HARBOR_AUDIO_OGG = {
    'thunder': _read_media('audio/thunder.b85', binary=True),
    'drizzle': _read_media('audio/drizzle.b85', binary=True),
    'gales': _read_media('audio/gales.b85', binary=True),
    'lighthouse': _read_media('audio/lighthouse.b85', binary=True),
    'coastal-current': _read_media('audio/coastal-current.b85', binary=True),
    'return-voyage': _read_media('audio/return-voyage.b85', binary=True),
    'ambience': _read_media('audio/ambience.b85', binary=True),
    'click': _read_media('audio/click.b85', binary=True),
    'fire': _read_media('audio/fire.b85', binary=True),
    'wood': _read_media('audio/wood.b85', binary=True),
    'weld': _read_media('audio/weld.b85', binary=True),
    'install': _read_media('audio/install.b85', binary=True),
    'paint': _read_media('audio/paint.b85', binary=True),
    'trial': _read_media('audio/trial.b85', binary=True),
    'gull-mew': _read_media('audio/gull-mew.b85', binary=True),
    'gull-answer': _read_media('audio/gull-answer.b85', binary=True),
    'gull-low': _read_media('audio/gull-low.b85', binary=True),
}


class YardAudio:
    "Manage music, harbor ambience, and work sounds."

    TRACKS = ('lighthouse', 'coastal-current', 'return-voyage')
    EFFECTS = ('click', 'fire', 'wood', 'weld', 'install', 'paint', 'trial')
    GULL_CALLS = ('gull-mew', 'gull-answer', 'gull-low')
    DEFAULT_LEVELS = dict(music=50, ambience=50, effects=60)
    MENU_CLICK_GAIN = 0.45
    CROSSFADE = 1.2
    WEATHER_MIX = {
        'clear': (1.00, 0.0, 0.0),
        'partly_cloudy': (0.96, 0.0, 0.02),
        'overcast': (0.91, 0.0, 0.035),
        'light_rain': (0.61, 0.58, 0.0),
        'heavy_rain': (0.46, 0.96, 0.08),
        'fog': (0.50, 0.0, 0.028),
        'snow': (0.56, 0.0, 0.11),
        'moderate_snow': (0.44, 0.0, 0.16),
        'very_heavy_snow': (0.28, 0.0, 0.25),
        'strong_winds': (0.66, 0.0, 0.91),
        'storm': (0.34, 0.85, 0.78),
    }

    def __init__(self, manager, preferences):
        self.levels = dict(self.DEFAULT_LEVELS)
        self.muted = False
        self.menu_clicks = True
        self.save_failed = False
        self.preferences = preferences
        self.sounds = {}
        self.playlist = ()
        self.track_index = 0
        self.next_index = None
        self.fade = 0.0
        self._manager = manager
        self._media = None
        self._filenames = []
        self._last_click = self._last_work = float('-inf')
        self._work_effect = None
        self._last_cue = None
        self._thunder_cycle = None
        self._gull_random = Random()
        self._last_gull_pass = None
        self._last_gull_voice = None
        self._gull_voice = None
        self._gull_gain = 0.0
        self._next_gull_check = 0.0
        self._next_gull_call = 0.0
        self._ambience_mix = dict(ambience=1.0, drizzle=0.0, gales=0.0)
        self._load_preferences()
        if not manager or not manager.isValid():
            return
        # Two music tracks, three harbour loops, thunder, a gull and two effects.
        manager.setConcurrentSoundLimit(9)
        try:
            self._media = tempfile.TemporaryDirectory(prefix='mondego_audio_')
            for key, encoded in _HARBOR_AUDIO_OGG.items():
                path = Path(self._media.name) / (key + '.ogg')
                path.write_bytes(base64.b85decode(encoded))
                filename = Filename.fromOsSpecific(str(path))
                self._filenames.append(filename)
                sound = manager.getSound(filename, key in self.GULL_CALLS, manager.SM_sample)
                if sound and sound.length() > 0.0:
                    self.sounds[key] = sound
            self.playlist = tuple(key for key in self.TRACKS if key in self.sounds)
            self._apply_levels()
            for key, weight in self._ambience_mix.items():
                if sound := self.sounds.get(key):
                    sound.setLoop(True)
                    if weight:
                        sound.play()
            if self.sound is not None:
                self.sound.setLoop(len(self.playlist) == 1)
                self.sound.play()
        except (OSError, ValueError, RuntimeError):
            self.close()

    @property
    def available(self):
        return bool(self.sounds)

    @property
    def track_id(self):
        return self.playlist[self.track_index] if self.playlist else None

    @property
    def sound(self):
        return self.sounds.get(self.track_id)

    def _load_preferences(self):
        try:
            if self.preferences.stat().st_size > 4096:
                return
            data = json.loads(self.preferences.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return
        if not isinstance(data, dict) or type(data.get('version')) is not int or data['version'] != 1:
            return
        for channel in self.levels:
            value = data.get(channel)
            if type(value) is int and 0 <= value <= 100:
                self.levels[channel] = value
        if type(data.get('muted')) is bool:
            self.muted = data['muted']
        click_setting = data.get('menu_clicks')
        self.menu_clicks = click_setting if type(click_setting) is bool else self.levels['effects'] > 0

    def _save_preferences(self):
        temporary = None
        try:
            self.preferences.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode='w', encoding='utf-8', dir=self.preferences.parent, prefix='audio_', suffix='.tmp', delete=False
            ) as handle:
                temporary = Path(handle.name)
                json.dump(
                    dict(version=1, muted=self.muted, menu_clicks=self.menu_clicks, **self.levels), handle, indent=2
                )
            os.replace(temporary, self.preferences)
            self.save_failed = False
        except OSError:
            self.save_failed = True
        finally:
            if temporary is not None and temporary.exists():
                with contextlib.suppress(OSError):
                    temporary.unlink()

    def _gain(self, channel):
        return 0.0 if self.muted else self.levels[channel] / 100.0

    def _effect_gain(self, key):
        if key == 'click':
            return self.MENU_CLICK_GAIN if self.menu_clicks and not self.muted else 0.0
        return self._gain('effects')

    def _apply_music_levels(self):
        volume_value = self._gain('music')
        if self.sound is not None:
            self.sound.setVolume(volume_value * (1.0 - self.fade))
        if self.next_index is not None:
            self.sounds[self.playlist[self.next_index]].setVolume(volume_value * self.fade)

    def _apply_ambience_levels(self):
        volume_value = self._gain('ambience')
        for key, weight in self._ambience_mix.items():
            if sound := self.sounds.get(key):
                sound.setVolume(volume_value * weight)

        if thunder := self.sounds.get('thunder'):
            thunder.setVolume(volume_value * 0.76)
        if self._gull_voice is not None:
            if volume_value:
                self._gull_voice.setVolume(volume_value * self._gull_gain)
            else:
                self._gull_voice.stop()
                self._gull_voice = None

    def update_gulls(self, playing, elapsed, cue_at_camera):
        """Give a visible, nearby flyby one chance at a distant call."""
        if not playing or not self._gain('ambience') or not self.available:
            if self._gull_voice is not None:
                self._gull_voice.stop()
                self._gull_voice = None
            return
        if elapsed < self._next_gull_check:
            return
        self._next_gull_check = elapsed + 0.3
        cue = cue_at_camera()
        if cue is None:
            return
        flyby, proximity, pan = cue
        if flyby == self._last_gull_pass:
            return
        self._last_gull_pass = flyby
        if elapsed < self._next_gull_call or self._gull_random.random() >= 0.35:
            return
        voices = [key for key in self.GULL_CALLS if key in self.sounds]
        if not voices:
            return
        if len(voices) > 1 and self._last_gull_voice in voices:
            voices.remove(self._last_gull_voice)
        self._last_gull_voice = self._gull_random.choice(voices)
        self._gull_voice = self.sounds[self._last_gull_voice]
        self._gull_gain = 0.33 + 0.29 * max(0.0, min(1.0, proximity))
        # A mono emitter on a unit semicircle pans even on OpenAL backends
        # without stereo balance controls. Distance is already in the gain.
        sideways = 0.6 * max(-1.0, min(1.0, pan))
        self._gull_voice.set3dAttributes(sideways, math.sqrt(1.0 - sideways * sideways), 0.0, 0.0, 0.0, 0.0)
        self._gull_voice.setVolume(self._gain('ambience') * self._gull_gain)
        self._gull_voice.setTime(0.0)
        self._gull_voice.play()
        self._next_gull_call = elapsed + 50.0

    def _distant_thunder(self, weather, elapsed):
        thunder = self.sounds.get('thunder')
        if thunder is None:
            return
        if weather != 'storm':
            if self._thunder_cycle is not None:
                thunder.stop()
                self._thunder_cycle = None
            return
        cycle, phase = divmod(elapsed, _STORM_CUE_PERIOD)
        start = _STORM_LIGHT_TIME + _STORM_RUMBLE_DELAY
        if start <= phase < start + 0.45 and cycle != self._thunder_cycle:
            self._thunder_cycle = cycle
            if self._gain('ambience'):
                thunder.setTime(0.0)
                thunder.play()

    def update_weather(
        self, weather, dt, elapsed=None, *, harbor_wave=None, wind_speed=None, sky=None, fog=False, snow_kind=''
    ):
        if not self.available or dt <= 0.0:
            return
        flakes_only = snow_kind in PORT_SNOW_TYPES
        if elapsed is not None:
            thunder = not flakes_only and weather == 'storm' and (sky is None or sky in ('light_rain', 'heavy_rain'))
            self._distant_thunder('storm' if thunder else '', elapsed)
        surf, rain, gale = self.WEATHER_MIX.get(weather, self.WEATHER_MIX['clear'])
        if flakes_only:
            snow_surf, rain, snow_gale = self.WEATHER_MIX[snow_kind]
            surf, gale = min(surf, snow_surf), max(gale, snow_gale)
        elif sky is not None:
            rain = self.WEATHER_MIX[sky][1]
        if fog:
            surf *= 0.76
        if harbor_wave is not None:
            surf = min(1.0, surf * (0.92 + 0.23 * min(1.0, harbor_wave / 1.2)))
        if wind_speed is not None:
            gale = max(gale, 0.42 * min(1.0, max(0.0, (wind_speed - 4.1) / 9.3)))
        targets = surf, rain, gale
        step = dt / 0.8
        changed = False
        for key, target in zip(self._ambience_mix, targets):
            previous = self._ambience_mix[key]
            if previous == target:
                continue
            delta = target - previous
            weight = target if abs(delta) <= step else previous + math.copysign(step, delta)
            self._ambience_mix[key] = weight
            changed = True
            sound = self.sounds.get(key)
            if sound is None:
                continue
            if not previous and weight:
                sound.setTime(0.0)
                sound.setVolume(0.0)
                sound.play()
            elif not weight:
                sound.stop()
        if changed:
            self._apply_ambience_levels()

    def _apply_levels(self):
        self._apply_music_levels()
        self._apply_ambience_levels()
        for key in self.EFFECTS:
            if sound := self.sounds.get(key):
                sound.setVolume(self._effect_gain(key))

    def step_level(self, channel, step):
        value = min(100, max(0, self.levels[channel] + step))
        if value != self.levels[channel]:
            self.levels[channel] = value
            self._apply_levels()
            self._save_preferences()

    def toggle_menu_clicks(self):
        self.menu_clicks = not self.menu_clicks
        if sound := self.sounds.get('click'):
            if not self.menu_clicks:
                sound.stop()
            sound.setVolume(self._effect_gain('click'))
        self._save_preferences()
        return self.menu_clicks

    def toggle(self):
        self.muted = not self.muted
        if self.muted:
            for key in self.EFFECTS:
                if sound := self.sounds.get(key):
                    sound.stop()
            self._work_effect = None
        self._apply_levels()
        self._save_preferences()
        return True

    def update(self):
        if len(self.playlist) < 2:
            return False
        current = self.sound
        if self.next_index is None:
            remaining = current.length() - current.getTime()
            if current.status() == current.PLAYING and remaining > self.CROSSFADE:
                return False
            self.next_index = (self.track_index + 1) % len(self.playlist)
            incoming = self.sounds[self.playlist[self.next_index]]
            incoming.setTime(0.0)
            incoming.setVolume(0.0)
            incoming.play()
        else:
            incoming = self.sounds[self.playlist[self.next_index]]
        self.fade = min(1.0, incoming.getTime() / self.CROSSFADE)
        if self.fade < 1.0 and current.status() == current.PLAYING:
            self._apply_music_levels()
            return False
        current.stop()
        self.track_index = self.next_index
        self.next_index = None
        self.fade = 0.0
        self._apply_music_levels()
        return True

    def play_effect(self, key):
        sound = self.sounds.get(key)
        if sound is None or not self._effect_gain(key):
            return False
        now = monotonic()
        if key == 'click':
            if now - self._last_click < 0.10:
                return False
            self._last_click = now
        else:
            if key != 'fire' and (
                now - self._last_work < 1.25
                or (self._work_effect is not None and self._work_effect.status() == sound.PLAYING)
            ):
                return False
            if self._work_effect is not None:
                self._work_effect.stop()
            self._last_work = now
            self._work_effect = sound
        sound.setTime(0.0)
        sound.play()
        return True

    def before_day(self, game):
        if not self.available or not self._gain('effects'):
            return None
        return (
            game.utility_totals['fires'],
            game.event_serial,
            {job['id']: (job['stage'], job['progress'], job['engineering']['attempts']) for job in game.jobs},
        )

    @staticmethod
    def work_cue(kind, stage):
        boat = BOAT_TYPES[kind]
        if stage in boat.get('woodwork_stages', ()):
            return 'wood'
        if stage == 0:
            return 'weld' if boat['hull_material'] in ('steel', 'aluminium') else 'paint'
        return ('install', 'install', 'paint', 'trial')[stage]

    def after_day(self, game, previous):
        if previous is None:
            return
        marker = (id(game), game.day)
        if self._last_cue == marker:
            return
        self._last_cue = marker
        fires, serial, progress = previous
        if game.utility_totals['fires'] > fires:
            self.play_effect('fire')
            return
        if any(event['id'] > serial and event['kind'] == 'engine' for event in game.yard_events):
            self.play_effect('install')
            return
        strongest = (0.00001, '')
        for job in game.jobs:
            if job['id'] not in progress:
                continue
            stage, done, attempts = progress[job['id']]
            if job['engineering']['attempts'] > attempts:
                self.play_effect('trial')
                return
            stages = game.project_stages(job)
            for phase in range(stage, min(job['stage'] + 1, len(stages))):
                start = done if phase == stage else 0.0
                end = job['progress'] if phase == job['stage'] else stages[phase]['effort']
                if end - start > strongest[0]:
                    strongest = (end - start, self.work_cue(job['type'], phase))
        if strongest[1]:
            self.play_effect(strongest[1])

    def close(self):
        for sound in self.sounds.values():
            sound.stop()
        self.sounds.clear()
        self.playlist = ()
        self.next_index = None
        self._work_effect = None
        self._gull_voice = None
        for filename in self._filenames:
            self._manager.uncacheSound(filename)
        self._filenames.clear()
        if self._media is not None:
            with contextlib.suppress(OSError):
                self._media.cleanup()
            self._media = None
