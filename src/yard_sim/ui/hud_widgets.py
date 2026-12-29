"""Drawing primitives of the HUD: layout, labels, buttons, icons, bars, hover tips and the catalogue scrollbar."""

from functools import partial

from direct.gui import DirectGuiGlobals as DGG
from direct.gui.DirectGui import DirectButton
from panda3d.core import (
    TextNode,
    TransparencyAttrib,
)

from yard_sim.catalogs.safety import (
    EQUIPMENT_SERVICE_COST,
)
from yard_sim.resources import localized_text
from yard_sim.ui import icons
from yard_sim.ui import palette as p
from yard_sim.ui.captions import _PART, _shorten_caption, _singular_counts
from yard_sim.ui.style import (
    _button_text_width,
    hud_color,
)


class _HudWidgets:
    """Draw the HUD in logical coordinates and explain disabled buttons."""

    def _layout(self):
        width, height = (max(1, value) for value in self.app.interface_size())
        # Keep menus compact on high-density displays while preserving their
        # logical widths, which are shared by all menu content and hit areas.
        desktop_scale = max(1.0, min(width / 1440, height / 810, 1.75))
        self.scale = min(width / 1180, height / 741, desktop_scale)
        self.w, self.h = width / self.scale, height / self.scale
        # Match normalized input and remain independent of Retina backing pixels.
        parent_scale = self.app.pixel2d.getScale()
        self.base.setScale(2 / (self.w * parent_scale.x), 1, 2 / (self.h * parent_scale.z))
        self.navigation_y = self.h - 54
        self.panel_w = 488
        self.panel_x, self.panel_y = self.w - self.panel_w - 18, 73
        panel_height = 522 if self.tab == 'more' else 609
        self.panel_h = min(panel_height, self.navigation_y - self.panel_y - 5)

    def _place(self, node, x, y):
        node.setPos(x + self.ox, 0, -y - self.oy)
        self.order += 1
        node.setBin('fixed', self.order)
        return node

    def rect(self, x, y, w, h, color):
        n = self.layer.attachNewNode(self._rect_quad.makeCopy())
        n.setScale(w, 1, h)
        rgba = hud_color(color)
        n.setColor(*rgba)
        if rgba[3] < 1:
            n.setTransparency(TransparencyAttrib.MAlpha)
        return self._place(n, x, y)

    def label(self, x, y, text, size=15, color=None, bold=False, wrap=None):
        tn = TextNode('caption')
        tn.setFont(self.fonts[bool(bold)])
        tn.setText(_singular_counts(str(text)))
        tn.setTextColor(*hud_color(color or p.TEXT))
        if wrap:
            tn.setWordwrap(wrap / size)
        n = self.layer.attachNewNode(tn)
        n.setScale(size)
        self._place(n, x, y + size * 0.78)
        return n

    def fit_paragraph(self, x, y, text, size, color=None, *, wrap, max_lines=2, minimum=11, bold=False):
        """A wrapped label whose size shrinks, down to `minimum`, until it fits in `max_lines` lines."""
        tn = TextNode('caption')
        tn.setFont(self.fonts[bool(bold)])
        tn.setText(str(text))
        fitted = size
        while fitted > minimum:
            tn.setWordwrap(wrap / fitted)
            if tn.getNumRows() <= max_lines:
                break
            fitted = max(minimum, fitted - 0.5)
        return self.label(x, y, text, fitted, color, bold, wrap=wrap)

    def button(
        self,
        x,
        y,
        w,
        h,
        text,
        callback,
        style='normal',
        enabled=True,
        *,
        suppress_mouse=True,
        disabled_help=None,
        text_padding=12,
        icon=None,
        shortcut=None,
        text_size=None,
    ):
        background_color, press, hover, fg = p.BUTTON_STYLES.get(style, p.BUTTON_STYLES['normal'])
        if enabled and self.mode_snapshot['state'] != 'playing':
            game_action = isinstance(callback, partial) and callback.func == self.action
            time_control = callback in (
                self.next_day,
                self.app.toggle_auto,
                self.app.cycle_speed,
                self.app.advance_until_decision,
                self.app.advance_canoe_guide,
            )
            enabled = not (game_action or time_control)
        colors = tuple(hud_color(c) for c in (background_color, press, hover, p.DISABLED_BG))
        # Scrollable cards still click normally but must let wheel events reach
        # the catalogue handler. The panel's hit region keeps them off the 3D view.
        widget = DirectButton(
            parent=self.layer,
            relief=DGG.FLAT,
            frameSize=(0, w, -h, 0),
            frameColor=colors,
            borderWidth=(0, 0),
            pressEffect=False,
            state=DGG.NORMAL if enabled else DGG.DISABLED,
            command=partial(self._activate_button, callback) if enabled else None,
            rolloverSound=None,
            clickSound=None,
            suppressMouse=suppress_mouse,
        )
        self._place(widget, x, y)
        self.widgets.append(widget)
        if style == 'difficulty-card':
            widget.setTransparency(TransparencyAttrib.MAlpha)
        if text and style != 'difficulty-card':
            fg = fg if enabled else p.DISABLED_FG
            width = _button_text_width(self.fonts[1], str(text))
            base = text_size or (14 if h < 42 else 15)
            if icon:
                inset, icon_size = (4, 12) if h < 28 else (10, 19)
                self.icon(icon, x + inset, y + (h - icon_size) / 2, fg, icon_size)
                left = inset + icon_size + (3 if h < 28 else 8)
                right = 42 if shortcut else inset
                display_size = min(base, (w - left - right) / width)
                text_x = x + left
                if shortcut:
                    self.label(x + w - right + 8, y + (h - 11) / 2, shortcut, 11, fg)
            else:
                display_size = min(base, (w - text_padding) / width)
                text_x = x + (w - width * display_size) / 2
            self.label(text_x, y + (h - display_size) / 2, text, display_size, fg, True)
        if not enabled:
            reason, shortcut = disabled_help or self._disabled_action_help(text, callback)
            self.explain_button(widget, reason, shortcut)
        return widget

    def fit_label(self, x, y, width, text, size, color, bold=False, *, minimum=12):
        """Keep one-line captions readable and let callers retain the full text in a tip."""
        text = _singular_counts(str(text))
        font = self.fonts[bool(bold)]
        minimum = min(size, minimum)
        if _button_text_width(font, text) * minimum > width:
            text = _shorten_caption(font, text, width / minimum)
        fitted = min(size, width / _button_text_width(font, text))
        return self.label(x, y, text, fitted, color, bold)

    def caption_fits(self, text, width, size=12, bold=False):
        return _button_text_width(self.fonts[bool(bold)], str(text)) * size <= width

    def with_urgency(self, action, text, width, *, size=12):
        """Put a decision's urgency before `text` on one line. When the line is too long, a date the
        countdown already gives ("Due day 180") is left out, and an urgency that is not a countdown,
        such as "Handle today", is dropped: the row's colour already marks it."""
        urgency = action.get('urgency', '')
        line = _PART.join(value for value in (urgency, text) if value)
        if not urgency or not text or self.caption_fits(line, width, size):
            return line
        day = action.get('countdown_day')
        if day is None:
            return text
        dates = (f'Due day {day}', localized_text('offer.day').format(day=day))
        return _PART.join([urgency] + [part for part in text.split(_PART) if part not in dates])

    def explain_button(self, widget, message, shortcut=None):
        if not message:
            return
        left, right, bottom, top = widget['frameSize']
        x, y = widget.getX(), -widget.getZ()
        disabled = widget['state'] == DGG.DISABLED
        link = shortcut if disabled else None
        if link:
            message += '\n' + localized_text('hud.explain_button.1')
        self.button_hints.append((x + left, y - top, right - left, top - bottom, message, disabled, link))

    def _button_help_at(self, position):
        if self.modal or position is None:
            return None
        x, y = position
        return next(
            (
                item
                for item in reversed(self.button_hints)
                if item[0] <= x <= item[0] + item[2] and item[1] <= y <= item[1] + item[3]
            ),
            None,
        )

    def follow_button_help(self, position):
        hint = self._button_help_at(position)
        if hint is None or not hint[5]:
            return False
        if hint[6]:
            self._activate_button(hint[6])
        else:
            self.hover_tip(position, hint[4])
        return True

    def _disabled_action_help(self, text, callback):
        game = self.game
        if not game._check_open():
            return game.operation_stop_reason() or localized_text('hud.disabled_action_help.2'), None

        if isinstance(callback, partial):
            if callback.func == self.action and callback.args:
                action, *args = callback.args
                result = self._blocked_game_action(action, args)
                if result:
                    return result
            elif getattr(callback.func, '__name__', '') == 'open_split_order':
                return localized_text('hud.disabled_action_help.3'), None

        label = str(text).strip().casefold()
        if label.startswith(('previous', '‹ previous', '‹', '↑')):
            return localized_text('hud.disabled_action_help.4'), None
        if label.startswith(('next', '›', '↓')):
            return localized_text('hud.disabled_action_help.5'), None
        if label in ('+', '−', '-') or (len(label) > 1 and label[0] in '+−-' and label[1:].isdigit()):
            return localized_text('hud.disabled_action_help.6'), None
        return localized_text('hud.disabled_action_help.7'), None

    def _blocked_game_action(self, action, args):
        game = self.game
        name = getattr(action, '__name__', '')
        if name == 'assign_workers':
            ident, delta = args
            job = game._job(ident)
            message = (
                localized_text('hud.blocked_game_action.message.1')
                if delta < 0
                else localized_text('hud.blocked_game_action.message.2')
                if not game.free_workers()
                else localized_text('hud.blocked_game_action.message.3')
            )
            return message, partial(self.yard_menu.open_yard_staff, ident) if job else None
        if name == 'assign_engineer':
            return localized_text('hud.blocked_game_action.1'), partial(self.yard_menu.open_naval_architects, args[0])
        if name == 'service_maintenance_group':
            row = game.maintenance_group_view(args[0])
            if row['service_day'] == game.day or row['condition'] >= 100:
                key = (
                    localized_text('hud.blocked_game_action.2')
                    if row['service_day'] == game.day
                    else localized_text('hud.blocked_game_action.3')
                )
                return key, None
            return self._money_for_button(row['cost'])
        if name == 'plan_maintenance_group':
            row = game.maintenance_group_view(args[0])
            if row['plan'] and row['plan']['day'] == args[1]:
                return localized_text('hud.blocked_game_action.4'), None
        if name == 'service_equipment':
            if game.service_day == game.day:
                return localized_text('hud.blocked_game_action.2'), None
            if game.maintenance >= 100:
                return localized_text('hud.blocked_game_action.3'), None
            return self._money_for_button(EQUIPMENT_SERVICE_COST)
        if name == 'plan_maintenance' and game.maintenance_plan and game.maintenance_plan['day'] == args[0]:
            return localized_text('hud.blocked_game_action.4'), None
        if name in ('buy_stage_materials', 'inspect_job', 'paid_survey', 'inspect_hull', 'repair_hull'):
            job = game._job(args[0])
            if not job:
                return None
            if not game.project_engineering_staffed(job):
                return localized_text('hud.blocked_game_action.5'), partial(
                    self.yard_menu.open_naval_architects, job['id']
                )
            if name in ('inspect_hull', 'repair_hull'):
                status = game.hull_status(job)
                cost = status['inspection_cost' if name == 'inspect_hull' else 'repair_cost']
                return (
                    self._money_for_button(cost)
                    if cost > game.cash
                    else (localized_text('hud.blocked_game_action.6'), None)
                )
            if name in ('inspect_job', 'paid_survey'):
                fee = game.acceptance_fee(job)
                return (
                    self._money_for_button(fee)
                    if game.cash < fee
                    else (localized_text('hud.blocked_game_action.7'), None)
                )
            missing, _ = game.stage_supply(job)
            total = sum(quote['total'] for _, _, quote in game.material_lot_quotes(missing))
            return (
                self._money_for_button(total)
                if total > game.cash
                else (localized_text('hud.blocked_game_action.8'), None)
            )
        return None

    def material_order_help(self, terms):
        if terms['blocker'] == 'funds':
            return self._money_for_button(terms['total'])
        return terms['reason'], None

    def _money_for_button(self, cost):
        return localized_text('hud.money_for_button.format.1').format(
            amount=self.yard_menu.format_euros(cost, 2)
        ), self.open_finances

    def _activate_button(self, callback):
        self.app.yard_audio.play_effect('click')
        callback()

    def art(self, x, y, w, h, kind, variant=None):
        return self.art_gallery.draw(x, y, w, h, kind, variant)

    def icon(self, key, x, y, color, size=24, *, navigation=False, paper_padding=0):
        if paper_padding:
            side = size + 2 * paper_padding
            self.rect(x - paper_padding, y - paper_padding, side, side, p.ART_PAPER)
        symbols = self.NAVIGATION_ICONS if navigation else self.TAB_ICONS
        n = icons.icon_card(key, symbols[key]).copyTo(self.layer)
        n.setColor(*hud_color(color))
        n.setScale(size)
        return self._place(n, x, y)

    def bar(self, x, y, w, h, fraction, color=None):
        self.rect(x, y, w, h, p.BORDER)
        q = max(0, min(1, fraction))
        if q:
            self.rect(x, y, w * q, h, color or p.ACCENT)

    def catalogue_scrollbar(self, top, height, content, offset, setter, wheel, step):
        """Register the visible catalogue with the shared pointer controls."""
        self.boat_catalog_view = (self.ox, self.oy + top, 440, height)
        self.catalogue_scroll_commands = setter, wheel, step
        limit = max(0, content - height)
        if not limit:
            return
        thumb = max(24, min(height, height * height / content))
        thumb_top = top + (height - thumb) * offset / limit
        self.rect(423, top, 17, height, p.BASE)
        self.rect(428, top, 9, height, self.yard_menu.line_row)
        self.rect(428, thumb_top, 9, thumb, p.ACCENT)
        self.boat_catalog_scrollbar = (self.ox + 421, self.oy + top, 19, height, self.oy + thumb_top, thumb, limit)

    def start_boat_catalogue_drag(self, position):
        if self.modal or self.boat_catalog_scrollbar is None or position is None:
            return False
        x, y = position
        left, top, width, height, thumb_top, thumb_height, limit = self.boat_catalog_scrollbar
        if not limit or not (left <= x <= left + width and top <= y <= top + height):
            return False
        grab = y - thumb_top if thumb_top <= y <= thumb_top + thumb_height else thumb_height / 2
        self.boat_catalog_drag = self.catalogue_scroll_commands[0], grab
        self.move_boat_catalogue_drag(position)
        return True

    def move_boat_catalogue_drag(self, position):
        if self.modal or self.boat_catalog_drag is None or self.boat_catalog_scrollbar is None or position is None:
            return
        setter, grab = self.boat_catalog_drag
        if setter != self.catalogue_scroll_commands[0]:
            self.stop_boat_catalogue_drag()
            return
        _, top, _, height, _, thumb_height, limit = self.boat_catalog_scrollbar
        travel = height - thumb_height
        if travel > 0:
            target = (position[1] - top - grab) * limit / travel
            setter(round(target))

    def stop_boat_catalogue_drag(self):
        self.boat_catalog_drag = None

    def scroll_boat_catalogue(self, position, direction):
        if self.modal or self.boat_catalog_view is None or position is None:
            return False
        x, y = position
        px, py, pw, ph = self.boat_catalog_view
        if not (px <= x <= px + pw and py <= y <= py + ph):
            return False
        _, wheel, step = self.catalogue_scroll_commands
        wheel(step * direction)
        return True

    def centered(self, x, y, width, text, size, color, bold=False):
        size = min(size, width / _button_text_width(self.fonts[bool(bold)], str(text)))
        label = self.label(x + width / 2, y, text, size, color, bold)
        label.node().setAlign(TextNode.ACenter)
        return label

    def hover_tip(self, pos, text):
        # Rebuild the text only when the hovered object changes.
        if pos is None:
            if self.tip is not None:
                self.tip.hide()
            return
        if self.tip is None:
            tn = TextNode(localized_text('hud.hover_tip.tn.1'))
            tn.setFont(self.fonts[1])
            tn.setTextColor(*hud_color(p.TEXT))
            tn.setCardColor(*hud_color(p.FRAME))
            tn.setCardAsMargin(0.65, 0.65, 0.42, 0.32)
            tn.setWordwrap(28)
            tn.setCardDecal(True)
            self.tip = self.layer.attachNewNode(tn)
            self.tip.setScale(13)
            self.tip.setBin('fixed', 950)
        if text != self.tip_text:
            self.tip.node().setText(text)
            self.tip_text = text
        size = 13
        self.tip.setScale(size)
        w = self.tip.node().getWidth() * size
        height = self.tip.node().getHeight() * size
        y = min(self.navigation_y - height - 12, pos[1] + 26)
        self.tip.setPos(max(12, min(self.w - w - 14, pos[0] + 16)), 0, -y)
        self.tip.show()
