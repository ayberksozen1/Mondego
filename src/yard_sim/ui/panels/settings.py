"""Settings screens and player actions."""

from functools import partial

from panda3d.core import TextNode

from yard_sim.resources import localized_text


class SettingsMenu:
    def sound_toggle_button(self, x, y, width_value):
        app = self.h.app
        caption_text = (
            localized_text('menus.sound_button.display_label.1')
            if app.yard_audio.muted
            else localized_text('menus.sound_button.display_label.2')
        )
        self.h.button(x, y, width_value, 39, caption_text, app.toggle_harbor_audio)

    def audio_settings(self):
        h = self.h
        audio = h.app.yard_audio
        soundtrack_titles = {
            'lighthouse': localized_text('menus.audio_settings.clues.lighthouse.1'),
            'coastal-current': localized_text('menus.audio_settings.clues.current.1'),
            'return-voyage': localized_text('menus.audio_settings.clues.return_trip.1'),
        }
        if audio.track_id is not None:
            h.label(
                0,
                22,
                localized_text('menus.audio_settings.label.1') + soundtrack_titles[audio.track_id],
                17,
                self.foreground_color,
                True,
                435,
            )
        elif not audio.available:
            h.label(0, 22, localized_text('menus.audio_settings.label.2'), 15, self.muted_color, wrap=435)
        for i, (channel, label) in enumerate(
            (
                ('music', localized_text('menus.audio_settings.1')),
                ('ambience', localized_text('menus.audio_settings.2')),
                ('effects', localized_text('menus.audio_settings.3')),
            )
        ):
            y = 105 + 94 * i
            level = audio.levels[channel]
            self.display_caption(0, y, label, 17, bold_font=True)
            h.label(317, y, f'{level}%', 15, self.foreground_color, True).node().setAlign(TextNode.ARight)
            h.bar(0, y + 43, 317, 8, level / 100.0, self.accent_color)
            h.button(335, y + 31, 47, 32, '−', partial(self.adjust_sound, channel, -10), enabled=level > 0)
            h.button(393, y + 31, 47, 32, '+', partial(self.adjust_sound, channel, 10), enabled=level < 100)
            self.schedule_rule(y + 77)
        self.display_caption(0, 389, localized_text('audio.menu_clicks'), 16, bold_font=True)
        state = localized_text('audio.menu_clicks.on') if audio.menu_clicks else localized_text('audio.menu_clicks.off')
        h.button(
            297, 380, 143, 34, state, self.toggle_click_sound_setting, 'selected' if audio.menu_clicks else 'normal'
        )
        if audio.save_failed:
            self.display_caption(0, 427, localized_text('menus.audio_settings.text_line.1'), 13, self.warning_color)
        else:
            self.display_caption(0, 427, localized_text('menus.audio_settings.text_line.2'), 13, self.muted_color)
        self.sound_toggle_button(0, 459, 440)

    def toggle_click_sound_setting(self):
        audio = self.h.app.yard_audio
        if audio.toggle_menu_clicks():
            audio.play_effect('click')
        self.h.refresh()

    def adjust_sound(self, channel, step):
        self.h.app.yard_audio.step_level(channel, step)
        self.h.refresh()
