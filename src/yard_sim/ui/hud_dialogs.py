"""Modal dialogs of the HUD: CEO decisions, difficulty, confirmations, decision impact and loading a game."""

import base64
from functools import partial

from direct.gui import DirectGuiGlobals as DGG
from panda3d.core import (
    CardMaker,
    PNMImage,
    Point2,
    StringStream,
    TextNode,
    Texture,
)

from yard_sim.catalogs.campaign import DIFFICULTY_LEVELS
from yard_sim.presentation.labels import format_number
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p
from yard_sim.ui.style import (
    _DIFFICULTY_ATLAS,
    _DIFFICULTY_IMAGE_RECTS,
)


class _HudDialogs:
    """Draw the modal dialogs."""

    def open_ceo_warning(self, warning, commit):
        if self.modal:
            return
        self.app.auto = False
        self.ceo_pending = warning, commit
        self.modal = 'ceo-decision'
        self.refresh()

    def _finish_ceo_decision(self, proceed):
        pending, self.ceo_pending = self.ceo_pending, None
        self.modal = ''
        if not pending:
            self.refresh()
        elif proceed and self.game._check_open():
            pending[1]()
        elif not proceed:
            self.yard_menu.open_admin_destination(pending[0])
        else:
            self.refresh()

    def _ceo_confirmation_dialog(self):
        x, y = (self.w - 498) / 2, (self.h - 207) / 2
        self.rect(x, y, 498, 207, p.FRAME)
        self.rect(x, y, 498, 3, p.WARNING)
        self.label(x + 18, y + 18, localized_text('admin.ceo.confirm_title'), 22, p.TEXT, True)
        self.label(x + 18, y + 58, self.ceo_pending[0]['message'], 15, p.MUTED, wrap=460)
        self.button(x + 18, y + 153, 106, 38, localized_text('admin.ceo.cancel'), self.dismiss)
        self.button(
            x + 132,
            y + 153,
            162,
            38,
            localized_text('admin.ceo.alternative'),
            partial(self._finish_ceo_decision, False),
            'primary',
        )
        self.button(
            x + 302,
            y + 153,
            179,
            38,
            localized_text('admin.ceo.proceed'),
            partial(self._finish_ceo_decision, True),
            'gold',
        )

    _DIFFICULTY_INK = {
        'easy': p.SUCCESS,
        'normal': p.INFO,
        'hard': p.WARNING,
        'expert': p.DANGER,
    }

    def _difficulty_image(self, key, x, y, width, height):
        if not hasattr(self, '_difficulty_texture'):
            image = PNMImage()
            if not image.read(StringStream(base64.b85decode(_DIFFICULTY_ATLAS)), 'difficulty.png'):
                raise RuntimeError(localized_text('yard_gallery.load_image.1'))
            texture = Texture('Difficulty selection harbor views')
            texture.load(image)
            texture.setMinfilter(Texture.FTLinearMipmapLinear)
            texture.setMagfilter(Texture.FTLinear)
            texture.setWrapU(Texture.WMClamp)
            texture.setWrapV(Texture.WMClamp)
            self._difficulty_texture = texture, image.getXSize(), image.getYSize()
        texture, source_w, source_h = self._difficulty_texture
        px, py, iw, ih = _DIFFICULTY_IMAGE_RECTS[key]
        crop_x = max(0.0, (iw - ih * width / height) * 0.5)
        crop_y = max(0.0, (ih - iw * height / width) * 0.5)
        quad = CardMaker('Harbor view')
        quad.setFrame(0, width, -height, 0)
        quad.setUvRange(
            Point2((px + crop_x + 0.5) / source_w, 1.0 - (py + ih - crop_y - 0.5) / source_h),
            Point2((px + iw - crop_x - 0.5) / source_w, 1.0 - (py + crop_y + 0.5) / source_h),
        )
        node = self.layer.attachNewNode(quad.generate())
        node.setTexture(texture)
        node.setLightOff()
        self._place(node, x, y)

    def _difficulty_card(self, key, level, x, y, width, height):
        selected = key == self.app.difficulty_choice
        accent = self._DIFFICULTY_INK[key]
        self.rect(x, y, width, height, p.ACCENT if selected else p.BORDER)
        self.rect(x + 2, y + 2, width - 4, height - 4, p.SELECTED if selected else p.PANEL)
        visual_width = min(207.0, width * 0.438)
        self._difficulty_image(key, x + 5, y + 5, visual_width, height - 10)

        left = x + visual_width + 20
        space = width - visual_width - 37
        self.fit_label(left, y + 12, space - 48 if selected else space, level['label'], 25, p.TEXT, True)
        if selected:
            badge = self.label(x + width - 16, y + 17, localized_text('difficulty.selected'), 12, p.ACCENT, True)
            badge.node().setAlign(TextNode.ARight)
        self.fit_label(
            left,
            y + 50,
            space,
            localized_text('difficulty.cash').format(cash=format_number(level['cash'])),
            16,
            p.TEXT,
            True,
        )
        self.fit_label(
            left,
            y + 73,
            space,
            localized_text('difficulty.maintenance').format(maintenance=format_number(level['maintenance'])),
            15,
            accent,
            True,
        )
        slack, allowance = level['due_delta'], round(100 * level['schedule_allowance'])
        if allowance:
            key = 'difficulty.allowance_days' if slack > 0 else 'difficulty.allowance'
            deadline = localized_text(key).format(percent=allowance, days=slack)
        elif slack > 0:
            deadline = localized_text('start.more_days').format(days=slack)
        elif slack < 0:
            deadline = localized_text('start.fewer_days').format(days=-slack)
        else:
            deadline = localized_text('start.standard_slack')
        self.fit_label(left, y + 96, space, deadline, 14, p.TEXT)
        self.label(left, y + 124, level['description'], 13, p.MUTED, wrap=space)

        # A transparent native hit area covers both the image and the labelled facts.
        self.button(x, y, width, height, level['label'], partial(self.app.select_difficulty, key), 'difficulty-card')

    def _dialog_frame(self, width, height, *, accent=p.ACCENT, shadow=(6, 7)):
        x, y = (self.w - width) / 2, (self.h - height) / 2
        self.rect(x + shadow[0], y + shadow[1], width, height, p.SHADOW + 'C8')
        self.rect(x, y, width, height, p.BASE)
        self.rect(x, y, width, 3, accent)
        return x, y

    def _difficulty_dialog(self):
        first = self.modal == 'difficulty-first'
        width, height = min(1040, self.w - 62), 584
        x, y = self._dialog_frame(width, height)
        pad = 25
        body = width - pad * 2
        self.label(x + pad, y + 24, localized_text('start.title'), 35, p.TEXT, True)
        hint = localized_text('start.hint') if first else localized_text('start.restart_hint')
        self.label(x + pad, y + 73, hint, 16, p.MUTED, wrap=body)
        gap, cell_height = 16, 170
        card_width = (body - gap) * 0.5
        for index, (key, level) in enumerate(DIFFICULTY_LEVELS.items()):
            left = x + pad + (index % 2) * (card_width + gap)
            top = y + 112 + (index // 2) * (cell_height + 14)
            self._difficulty_card(key, level, left, top, card_width, cell_height)
        self.rect(x + pad, y + 483, body, 1, p.BORDER)
        self.button(
            x + width - pad - 229, y + 503, 229, 45, localized_text('mode.continue'), self.app.open_game_mode, 'gold'
        )
        if first:
            save_exists = self.app._available_save() is not None
            self.button(x + pad, y + 503, 221, 45, localized_text('start.load'), self.app.ask_load, enabled=save_exists)
        else:
            self.button(x + pad, y + 503, 155, 45, localized_text('start.cancel'), self.dismiss)
        if self.message and not self.message_ok:
            self.label(x + pad, y + 557, self.message, 13, p.WARNING, wrap=body)

    def _confirmation(self):
        # Rebuilding the panel during a dialog disables the buttons behind it.
        for widget in self.widgets:
            widget['state'] = DGG.DISABLED
        self.rect(0, 0, self.w, self.h, p.SHADOW + 'A8')
        if self.modal.startswith('difficulty-'):
            self._difficulty_dialog()
            return
        if self.modal in ('mode-first', 'mode-restart'):
            self._mode_dialog()
            return
        if self.modal in ('mode-progress', 'mode-result'):
            self._mode_status_dialog()
            return
        if self.modal == 'ceo-decision':
            self._ceo_confirmation_dialog()
            return
        if self.modal == 'exit-game':
            self._exit_game_dialog()
            return
        if self.modal == 'decision-impact':
            self._decision_impact_dialog()
            return
        if self.modal == 'load-game':
            self._load_game_dialog()

    def _decision_impact_dialog(self):
        report = self.decision_impact
        menu = self.yard_menu
        width, height = 734, 290 + 34 * len(report['rows'])
        x, y = self._dialog_frame(width, height, shadow=(5, 6))
        left, space = x + 22, width - 44
        self.fit_label(left, y + 18, space, localized_text('impact.applied'), 23, p.TEXT, True)
        self.fit_label(left, y + 52, space, report['title'], 18, p.TEXT, True)
        self.label(left, y + 81, report['message'], 14, p.TEXT, wrap=space)
        spending = localized_text('impact.paid').format(amount=menu.format_euros(report['paid'], 2))
        if report['payroll']:
            amount = menu.format_euros(abs(report['payroll']), 2)
            signed = ('+' if report['payroll'] > 0 else '−') + amount
            spending += ' · ' + localized_text('impact.payroll').format(amount=signed)
        self.fit_label(left, y + 134, space, spending, 15, p.TEXT, True)
        self.rect(left, y + 159, space, 1, p.BORDER)
        estimate = localized_text('impact.estimate').format(days=report['horizon'])
        self.fit_label(left, y + 170, space, estimate, 16, p.TEXT, True)
        columns = ((10, 295, 'project'), (315, 110, 'before'), (433, 110, 'after'), (554, 124, 'change'))
        for offset, span, key in columns:
            self.fit_label(left + offset, y + 200, span, localized_text(f'impact.column.{key}'), 12, p.MUTED, True)
        project_label = localized_text('project.list_job')
        for index, (ident, name, before, after) in enumerate(report['rows']):
            top = y + 222 + index * 34
            chosen = ident == report['job_id']
            color = p.MUTED
            if before is not None and after is not None and before != after:
                color = p.SUCCESS if after < before else p.WARNING
            elif before != after:
                color = p.SUCCESS if after is not None else p.WARNING
            self.rect(left, top, space, 31, p.SELECTED if chosen else p.SURFACE)
            values = (
                project_label.format(name=name, number=ident),
                menu.impact_date(before),
                menu.impact_date(after),
                menu.impact_change(before, after),
            )
            for (offset, span, _), value in zip(columns, values):
                self.fit_label(
                    left + offset,
                    top + 7,
                    span,
                    value,
                    13,
                    (p.TEXT if chosen else p.MUTED) if offset == 10 else color,
                    chosen,
                )
        self.button(
            x + width - 173, y + height - 51, 151, 35, localized_text('impact.continue'), self.dismiss, 'primary'
        )

    def _load_game_dialog(self):
        app = self.app
        width, height = 568, 161 + 62 * len(app.load_options)
        x, y = self._dialog_frame(width, height, shadow=(5, 6))
        title = (
            localized_text('saves.dev_title') if app.loading_developer else localized_text('hud.confirmation.label.2')
        )
        self.fit_label(x + 20, y + 18, width - 40, title, 22, p.TEXT, True)
        subtitle = (
            localized_text('saves.choose')
            if app.load_return_modal in ('difficulty-first', 'mode-first', 'mode-restart')
            else localized_text('hud.confirmation.label.3')
        )
        self.label(x + 20, y + 53, subtitle, 15, p.MUTED)
        for i, option in enumerate(app.load_options):
            top = y + 79 + 62 * i
            selected = option.path == app.selected_save
            if selected:
                self.rect(x + 19, top - 1, width - 38, 57, p.ACCENT)
            self.button(
                x + 20,
                top,
                width - 40,
                55,
                '',
                partial(app.select_save, option.path),
                'selected' if selected else 'nav',
                enabled=option.readable,
            )
            self.fit_label(x + 32, top + 5, width - 64, option.title, 16, p.TEXT, True)
            self.fit_label(x + 32, top + 29, width - 64, option.detail, 14, p.MUTED if option.readable else p.WARNING)
        bottom = y + height - 63
        self.button(x + 20, bottom, 155, 37, localized_text('hud.confirmation.button.2'), self.dismiss)
        self.button(
            x + width - 169,
            bottom,
            149,
            37,
            localized_text('hud.confirmation.button.4'),
            app.confirm,
            'gold',
            enabled=app.selected_save is not None,
        )
        notice = (
            self.message
            if self.message and not self.message_ok
            else (localized_text('saves.failed') if app.autosave_failed else '')
        )
        if notice:
            self.fit_label(x + 20, y + height - 19, width - 40, notice, 12, p.WARNING, minimum=10)
