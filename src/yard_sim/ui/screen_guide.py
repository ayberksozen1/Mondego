"""Screen guide: an overlay that marks each part of the harbor screen and explains it.

The harbor view records the box of every part it draws (``guide_region``). The guide dims the
screen, outlines those boxes, pins a numbered marker beside each one with a short arrow into
it, and lists what each number does. It is drawn from the live layout, so it stays right at
every window size and after the score row gains its research card.
"""

from direct.gui import DirectGuiGlobals as DGG
from panda3d.core import LineSegs, TextNode

from yard_sim.resources import localized_text
from yard_sim.ui import palette as p
from yard_sim.ui.style import CAMERA_RETURN_KEY, _button_text_width, hud_color

# Reading order: the top bar from left to right, the side cards, then the bottom of the screen.
GUIDE_PARTS = ('menu', 'cash', 'scores', 'conditions', 'time', 'yard', 'today', 'project', 'scene', 'camera', 'dock')
# Where each marker sits relative to its part, and so which way its arrow points.
_MARKER_SIDE = {
    'menu': 'below',
    'cash': 'below',
    'scores': 'below',
    'conditions': 'below',
    'time': 'below',
    'yard': 'below',
    'today': 'below',
    'project': 'right',
    'scene': 'inside',
    'camera': 'above',
    'dock': 'above',
}
_MARKER = 22
_ARROW = 17
# Under the top bar the side cards start 17 px lower, so markers there are smaller and closer.
_TOP_MARKER = 20
_TOP_ARROW = 5


class ScreenGuide:
    """Mixin for the HUD: record the parts of the harbor screen and draw the guide over them."""

    def guide_region(self, key, x, y, width, height):
        self.guide_regions[key] = (x + self.ox, y + self.oy, width, height)

    def open_screen_guide(self, *, legend=True):
        """Return to the harbor view and show the guide. ``legend=False`` keeps only the
        markers and arrows, for a figure whose caption carries the explanations."""
        if self.modal == 'game-menu':
            self.modal = ''
        if self.modal:
            return
        if self.tab:
            self.close_menu()
        self.guide_legend = legend
        self.modal = 'screen-guide'
        self.refresh()

    def guide_text(self, key):
        title = localized_text(f'screen_guide.{key}.title')
        body = localized_text(f'screen_guide.{key}.body')
        return title, body.format(key=CAMERA_RETURN_KEY.upper())

    def guide_parts(self):
        """The parts on screen now, numbered in reading order."""
        return [
            (number, key, self.guide_regions[key])
            for number, key in enumerate((key for key in GUIDE_PARTS if key in self.guide_regions), start=1)
        ]

    def _screen_guide(self):
        for widget in self.widgets:
            widget['state'] = DGG.DISABLED
        self.rect(0, 0, self.w, self.h, p.SHADOW + '8C')
        parts = self.guide_parts()
        for _, key, (x, y, width, height) in parts:
            if key != 'scene':
                self._guide_outline(x - 3, y - 3, width + 6, height + 6)
        # Markers go on top of every outline: the top bar's markers touch the side cards.
        for number, key, (x, y, width, height) in parts:
            self._guide_marker(number, key, x, y, width, height)
        if getattr(self, 'guide_legend', True):
            self._guide_legend(parts)

    def _guide_outline(self, x, y, width, height):
        for box in ((x, y, width, 2), (x, y + height - 2, width, 2), (x, y, 2, height), (x + width - 2, y, 2, height)):
            self.rect(*box, p.PAPER)

    def _guide_marker(self, number, key, x, y, width, height):
        side = _MARKER_SIDE[key]
        top_bar = y + height < 70
        size, arrow = (_TOP_MARKER, _TOP_ARROW) if top_bar else (_MARKER, _ARROW)
        half = size / 2
        if side == 'below':
            tip = (x + width / 2, y + height + 4)
            centre = (tip[0], tip[1] + arrow + half)
        elif side == 'above':
            tip = (x + width / 2, y - 4)
            centre = (tip[0], tip[1] - arrow - half)
        elif side == 'right':
            tip = (x + width + 4, y + min(height / 2, 60))
            centre = (tip[0] + arrow + half, tip[1])
        elif side == 'left':
            tip = (x - 4, y + min(height / 2, 60))
            centre = (tip[0] - arrow - half, tip[1])
        else:
            tip, centre = None, (x + width / 2, y + height / 2)
        if tip is not None:
            self._guide_arrow(centre, tip)
        left, top = centre[0] - half, centre[1] - half
        self.rect(left - 2, top - 2, size + 4, size + 4, p.PAPER)
        self.rect(left, top, size, size, p.ACCENT)
        digits = max(12, size - 8)
        self.centered(left, top + (size - digits) / 2, size, str(number), digits, p.PAPER, True)
        if key == 'scene':
            title, _ = self.guide_text(key)
            self.rect(left + size + 4, top, 11 + 13 * _button_text_width(self.fonts[1], title), size, p.ACCENT)
            self.label(left + size + 9, top + 4, title, 13, p.PAPER, True)

    def _guide_arrow(self, start, tip):
        """A straight arrow from the marker to the edge of its part."""
        (sx, sy), (tx, ty) = start, tip
        dx, dy = tx - sx, ty - sy
        length = max(1e-6, (dx * dx + dy * dy) ** 0.5)
        ux, uy = dx / length, dy / length
        segments = LineSegs('screen guide arrow')
        segments.setThickness(2.5 * self.scale)
        segments.setColor(*hud_color(p.PAPER))
        segments.moveTo(sx, 0, -sy)
        segments.drawTo(tx, 0, -ty)
        for turn in (1, -1):
            # Two short strokes back from the tip, 30 degrees either side of the shaft.
            bx = tx - 8 * (ux * 0.866 - turn * uy * 0.5)
            by = ty - 8 * (uy * 0.866 + turn * ux * 0.5)
            segments.moveTo(tx, 0, -ty)
            segments.drawTo(bx, 0, -by)
        node = self.layer.attachNewNode(segments.create())
        self.order += 1
        node.setBin('fixed', self.order)

    def _guide_legend(self, parts):
        """List the numbered parts in two columns between the side cards."""
        today = self.guide_regions.get('today')
        left_edge, right_edge = 284, min(self.w - 338, today[0] - 30 if today else self.w)
        width = min(660, right_edge - left_edge)
        x = left_edge + (right_edge - left_edge - width) / 2
        column = (width - 34) / 2
        rows = (len(parts) + 1) // 2
        texts = [self.guide_text(key) for _, key, _ in parts]
        size = 11
        # Two lines of explanation per part; a narrow window takes a slightly smaller size.
        while size > 9.5 and any(self._guide_lines(body, column - 29, size) > 2 for _, body in texts):
            size -= 0.5
        row_height = 22 + 2 * size * 1.2 + 6
        height = 70 + rows * row_height + 42
        y = max(96, min(150, (self.h - 226 - height) / 2 + 40))
        self.rect(x + 5, y + 6, width, height, p.SHADOW + '90')
        self.rect(x, y, width, height, p.PANEL)
        self.rect(x, y, width, 3, p.ACCENT)
        self.fit_label(x + 14, y + 13, width - 28, localized_text('screen_guide.title'), 19, p.TEXT, True)
        self.fit_label(x + 14, y + 41, width - 28, localized_text('screen_guide.intro'), 12, p.MUTED, minimum=9)
        for index, ((number, _, _), (title, body)) in enumerate(zip(parts, texts)):
            col, row = divmod(index, rows)
            ex, ey = x + 14 + col * (column + 6), y + 68 + row * row_height
            self.rect(ex, ey + 1, 20, 20, p.ACCENT)
            self.centered(ex, ey + 4, 20, str(number), 12, p.PAPER, True)
            self.fit_label(ex + 27, ey + 2, column - 27, title, 13, p.TEXT, True, minimum=10)
            self.label(ex + 27, ey + 20, body, size, p.MUTED, wrap=column - 29)
        self.button(
            x + width - 166, y + height - 38, 152, 30, localized_text('screen_guide.close'), self.dismiss, 'primary'
        )
        self.hot.append((x, y, width, height))

    def _guide_lines(self, text, width, size):
        """How many lines `text` takes when wrapped to `width` at `size`."""
        measure = TextNode('guide measure')
        measure.setFont(self.fonts[0])
        measure.setWordwrap(width / size)
        measure.setText(text)
        return measure.getNumRows()
