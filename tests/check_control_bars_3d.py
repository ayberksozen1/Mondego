"""Exercise the shipyard dock, full-width directory rows and header shortcuts on real HUD widgets."""

import argparse
import sys
from itertools import combinations
from pathlib import Path
from unittest.mock import patch

from direct.gui import DirectGuiGlobals as DGG
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import PNMImage, loadPrcFileData

from check_project_navigation_3d import Journey, box, overlap
from verify import TESTS, load_game

DOCK = ('', 'today', 'contracts', 'production', 'inventory', 'crew', 'operations', 'facilities', 'finance', 'more')
DIRECTORY = (
    'calendar',
    'planning',
    'journal',
    'yard-performance',
    'security',
    'waste',
    'impact',
    'technology',
    'help',
    'audio',
)


def contrast(first, second):
    def luminance(rgb):
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in tuple(rgb)[:3]]
        return sum(a * b for a, b in zip(linear, (0.2126, 0.7152, 0.0722)))

    dark, bright = sorted((luminance(first), luminance(second)))
    return (bright + 0.05) / (dark + 0.05)


class Controls(Journey):
    def bar_buttons(self):
        h = self.hud
        return [
            w for w in self.controls() if box(w, h.layer)[1] < h.panel_y - 4 or box(w, h.layer)[1] >= h.navigation_y
        ]

    def target_at(self, x, y):
        hits = []
        for widget in self.controls():
            left, top, right, bottom = box(widget, self.hud.layer)
            if left < x < right and top < y < bottom:
                hits.append(widget)
        assert len(hits) == 1, (self.hud.tab, self.hud.modal, 'Unreachable or overlapping target', x, y, len(hits))
        return hits[0]

    def click_widget(self, widget, x_fraction=0.5):
        left, top, right, bottom = box(widget, self.hud.layer)
        target = self.target_at(left + x_fraction * (right - left), (top + bottom) / 2)
        assert widget == target
        messenger.send(DGG.B1CLICK + target.guiId, [None])

    def label_button(self, label, rect):
        h = self.hud
        x1, y1, x2, y2 = rect
        nodes = []
        aliases = label if isinstance(label, tuple) else (label,)
        for n in h.layer.findAllMatches('**/+TextNode'):
            if n.isHidden() or n.node().getText() not in aliases:
                continue
            lo, hi = n.getTightBounds(h.layer)
            x, y = (lo.x + hi.x) / 2, -(lo.z + hi.z) / 2
            if x1 < x < x2 and y1 < y < y2:
                nodes.append((x, y))
        assert len(nodes) == 1, (label, h.tab, nodes)
        return self.target_at(*nodes[0])

    def dock(self, selected):
        h = self.hud
        buttons = sorted((w for w in self.controls() if w.getZ() < -h.navigation_y), key=lambda w: w.getX())
        assert tuple(w.getPythonTag('replay-label') for w in buttons) == tuple('nav/' + k for k in DOCK)
        self.active_dock(selected)
        for key, w in zip(DOCK, buttons):
            assert self.label_button(h.TAB_TITLES[key], (0, h.navigation_y, h.w, h.h)) == w
        return buttons

    def go(self, key):
        (widget,) = (w for w in self.controls() if w.getPythonTag('replay-label') == 'nav/' + key)
        self.click_widget(widget)

    def check_directory(self):
        h, g = self.hud, self.app.game
        self.go('more')
        self.dock('more')
        assert not h.layer.findAllMatches('**/Illustration panel-more'), 'The More panel shows an illustration'
        panel = h.panel_x, h.panel_y + 55, h.panel_x + h.panel_w, h.panel_y + h.panel_h
        rects = []
        for key in DIRECTORY:
            row = self.label_button(h.TAB_TITLES[key], panel)
            bounds = box(row, h.layer)
            rects.append(bounds)
            assert bounds[2] - bounds[0] > 0.75 * h.panel_w, (key, 'Row only partially clickable')
            left, top, right, bottom = bounds
            for x in (left + 2, right - 2):
                assert self.target_at(x, (top + bottom) / 2) == row
        assert all(not overlap(a, b, 0) for a, b in combinations(rects, 2)), 'Overlapping directory rows'
        self.layout()
        for i, key in enumerate(DIRECTORY):
            self.click_widget(self.label_button(h.TAB_TITLES[key], panel), 0.01 if i % 2 else 0.99)
            expected_tab = 'facilities' if key == 'technology' else key
            assert h.tab == expected_tab and not h.modal, (key, h._current_menu_view(), h.modal)
            if key == 'technology':
                assert h.yard_menu.support_choice == ('research_program' if g.research_level else 'research')
            self.active_dock('facilities' if key == 'technology' and not g.research_level else 'more')
            self.go('more')
            assert h.tab == 'more', (key, 'More did not return to the directory')

    def check_modals(self):
        h = self.hud
        saved = self.app.game.to_dict()
        self.click_widget(self.button('Search'))
        assert h.modal == 'search' and not self.bar_buttons()
        h.search.entry.enterText('PR')
        h.search.update()
        assert h.search.choices[0][0] == 'admin-public_relations'
        self.click_widget(h.search.rows[0][0], 0.9)
        assert h.tab == 'administration' and h.yard_menu.admin_pick == 'public_relations' and not h.modal
        self.active_dock('crew')
        self.click_widget(self.button('Menu'))
        assert h.modal == 'game-menu' and self.bar_buttons() == [h.game_menu_trigger]
        self.click_widget(self.button('Exit game'))
        assert h.modal and not self.bar_buttons()
        self.click_widget(self.button('Cancel'))
        assert not h.modal and h.tab == 'administration' and self.app.game.to_dict() == saved

    def header_tiles(self):
        """Include cash and a plain weather card as controls for the five score colors."""
        h = self.hud
        aliases = (
            ('Cash',),
            ('Weather',),
            ('Environment', 'Env.'),
            ('Morale',),
            ('Safety',),
            ('Maintenance', 'Maint.'),
            ('Technology', 'Tech.'),
        )
        texts = []
        for path in h.layer.findAllMatches('**/+TextNode'):
            if path.isHidden() or not path.node().getText().strip():
                continue
            lo, hi = path.getTightBounds(h.layer)
            if 0 <= -hi.z < h.panel_y - 4:
                texts.append((path.node(), (lo.x + hi.x) / 2, -(lo.z + hi.z) / 2))
        tiles = []
        for names in aliases:
            title, x, y = next((t for t in texts if t[0].getText() in names), (None, 0, 0))
            assert title is not None, ('Missing header card', names, sorted(t[0].getText() for t in texts))
            (widget,) = (
                w
                for w in h.widgets
                if not w.isHidden()
                and w.getX() < x < w.getX() + w['frameSize'][1]
                and -w.getZ() < y < -w.getZ() - w['frameSize'][2]
            )
            left, top, right, bottom = box(widget, h.layer)
            labels = [n for n, tx, ty in texts if left < tx < right and top < ty < bottom]
            assert len(labels) >= 2, ('Missing card value', title.getText())
            if names[0] not in ('Cash', 'Weather'):
                assert any(n.getText().split('/')[0].isdigit() for n in labels), ('Missing score', title.getText())
            tiles.append((widget, title, labels))
        return tiles

    def check_header_colors(self, states, *, alerts=False):
        h = self.hud
        tiles = self.header_tiles()
        minimum = 21.0
        seen = []
        for state in states:
            for widget, _, _ in tiles:
                assert (widget['state'] == DGG.DISABLED) == (state == 3)
                widget.guiItem.setState(state)
            self.app.graphicsEngine.renderFrame()
            shot = PNMImage()
            assert self.app.win.getScreenshot(shot)
            colors = []
            for widget, title, labels in tiles:
                _left, _top, right, bottom = box(widget, h.layer)
                x = int((right - 3) * shot.getXSize() / h.w)
                y = int((bottom - 4) * shot.getYSize() / h.h)
                pixel = tuple(shot.getXel(x, y))
                declared = widget.guiItem.getFrameStyle(state).getColor()
                assert all(abs(a - b) < 0.02 for a, b in zip(pixel, declared)), (title.getText(), state, pixel)
                if title.getText() == 'Safety' and state != 3:
                    assert max(pixel) - min(pixel) <= 0.032, ('Safety card lost its neutral gray', state, pixel)
                colors.append(tuple(round(v * 255) for v in pixel))
                if alerts:
                    marked = any(label.getText() == '!' for label in labels)
                    assert marked == (
                        title.getText() in ('Environment', 'Env.', 'Morale', 'Safety', 'Maintenance', 'Maint.')
                    )
                for label in labels:
                    ratio = contrast(label.getTextColor(), pixel)
                    minimum = min(minimum, ratio)
                    assert ratio >= (3.0 if state == 3 else 4.5), (title.getText(), label.getText(), state, ratio)
            if state != 3:
                assert len(set(colors)) == len(tiles), (
                    'Cash, a score, or the neutral weather card shares a background',
                    state,
                    colors,
                )
            seen.append(colors)
        assert all(len(set(colors)) == len(states) for colors in zip(*seen)), 'Missing button feedback'
        return minimum

    def check_status(self):
        h, g, menu = self.hud, self.app.game, self.hud.yard_menu
        routes = [
            ('Cash', 'finance', 0),
            (('Environment', 'Env.'), 'impact', 0),
            ('Morale', 'crew', 3),
            ('Safety', 'impact', 6),
            (('Maintenance', 'Maint.'), 'facilities', 2),
            ('Weather', 'calendar', menu.WEATHER_FORECAST_SECTION),
            ('Tide', 'calendar', menu.HOURLY_TIDE_SECTION),
            (f'Day {g.day}', 'calendar', 0),
        ]
        if g.research_level:
            routes.append((('Technology', 'Tech.'), 'facilities', 6))
        for label, tab, section in routes:
            self.click_widget(self.label_button(label, (0, 0, h.w, h.panel_y - 4)))
            assert h.tab == tab and menu.section_positions[tab] == section, (label, h._current_menu_view())
        self.go('')

    def cash_conditions(self):
        h = self.hud
        game = self.module.Game.new_free_game(seed=12)
        self.app._install_session(game, (), '')
        for balance in (119.99, -0.25, 1_234_567_890.12):
            with patch.multiple(game, cash=balance, debt=0.25):
                h.refresh()
                screen = (0, 0, h.w, h.panel_y - 4)
                cash = self.label_button('Cash', screen)
                left, top, right, bottom = box(cash, h.layer)
                amount = ('−' if balance < 0 else '') + f'€{abs(balance):,.2f}'
                tip = h._button_help_at(((left + right) / 2, (top + bottom) / 2))[4]
                assert amount in tip and 'Debt €0.25' in tip, (balance, tip)
                assert self.label_button('Debt €0.25', screen) == cash
                if balance < 1000:
                    assert self.label_button(amount, screen) == cash
                self.click_widget(cash)
                assert h.tab == 'finance' and not h.yard_menu.cash_projection_open
                self.layout()
                panel_labels = [
                    n.node().getText()
                    for n in h.layer.findAllMatches('**/+TextNode')
                    if n.getX(h.layer) >= h.panel_x and -n.getZ(h.layer) > h.panel_y
                ]
                assert amount in panel_labels, (balance, panel_labels)
                self.go('')
        developer = self.module.Game.new_free_game(seed=12, mode='developer')
        self.app._install_session(developer, (), '')
        self.click_widget(self.label_button('Developer mode', (0, 0, h.w, h.panel_y - 4)))
        assert h.tab == 'finance'
        self.layout()
        texts = {n.node().getText() for n in h.layer.findAllMatches('**/+TextNode')}
        assert 'Unlimited funding' in texts and 'No net gain or loss in this period.' in texts
        assert any(t.startswith('Day 1 ·') for t in texts) and all('Days 1–1' not in t for t in texts)
        self.go('')

    def run_bars(self):
        h = self.hud
        for game in (
            self.module.Game.new_free_game(seed=12),
            self.module.Game.load(TESTS / 'saves' / 'refit_relaunch.json'),
        ):
            self.app._install_session(game, (), '')
            saved = game.to_dict()
            self.dock('')
            if game.research_level:
                normal = self.check_header_colors((0, 1, 2))
                with patch.multiple(
                    game, air_pollution=98.0, morale=6.0, strike=True, maintenance=15.0, safety_baseline=20.0
                ):
                    h.refresh()
                    warning = self.check_header_colors((0, 1, 2), alerts=True)
                    h.toggle_game_menu()
                    disabled = self.check_header_colors((3,))
                    h.dismiss()
                h.refresh()
                print(
                    f'Minimum header card text contrast: normal {normal:.2f}, alert {warning:.2f}, disabled {disabled:.2f}'
                )
            self.check_status()
            self.check_directory()
            self.check_modals()
            self.go('')
            assert not h.tab and game.to_dict() == saved
            self.app.graphicsEngine.renderFrame()
            assert self.app.win.getScreenshot().hasRamImage()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if sys.platform.startswith('linux'):
        loadPrcFileData('bars', 'load-display p3headlessgl')
    loadPrcFileData('bars', 'window-type offscreen\nnotify-level error\naudio-library-name null')
    game = load_game(args.game.resolve())
    for width, height in ((1024, 640), (1920, 1080), (2880, 1800)):
        loadPrcFileData('bars size', f'win-size {width} {height}')
        run = Controls()
        run.module = game
        run.setUp()
        try:
            assert (run.app.win.getXSize(), run.app.win.getYSize()) == (width, height)
            run.run_bars()
            run.cash_conditions()
            print(f'PASS {width} × {height}: dock, ten directory rows, research gate, search and modal input')
        finally:
            run.app.taskMgr.remove('shipyard-frame')
            run.doCleanups()


if __name__ == '__main__':
    main()
