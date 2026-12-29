"""Open the screen guide over the harbor view and check that it marks every part of the screen."""

import argparse
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from direct.gui import DirectGuiGlobals as DGG
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import loadPrcFileData

from signing import sign_and_place
from verify import TESTS, load_game

PARTS = ('menu', 'cash', 'scores', 'conditions', 'time', 'yard', 'today', 'project', 'scene', 'camera', 'dock')


class ScreenGuide(unittest.TestCase):
    def setUp(self):
        home = TemporaryDirectory()
        self.addCleanup(home.cleanup)
        isolated = patch.object(Path, 'home', return_value=Path(home.name))
        isolated.start()
        self.addCleanup(isolated.stop)
        self.app = self.module.ShipyardApp()
        self.addCleanup(self.app.destroy)
        self.hud = self.app.hud
        game = self.module.Game.new_free_game('normal', seed=3)
        sign_and_place(game, game.offers[0]['id'])
        self.app._install_session(game, (), '')
        # The first-delivery guide replaces the project card; the harbor view is complete without it.
        self.hud.yard_menu.toggle_guide_pause(True)

    def enabled_buttons(self):
        return [w for w in self.hud.widgets if w['state'] == DGG.NORMAL]

    def overlaps(self, a, b):
        ax, ay, aw, ah = a
        bx, by, bw, bh = b
        return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah

    def test_guide_marks_every_part_at_each_window_size(self):
        for size in ((1024, 640), (1280, 800), (1920, 1080), (2560, 1440)):
            with self.subTest(size=size), patch.object(self.app, 'interface_size', return_value=size):
                self.hud.open_screen_guide()
                hud = self.hud
                self.assertEqual(hud.modal, 'screen-guide')
                parts = hud.guide_parts()
                self.assertEqual([key for _, key, _ in parts], list(PARTS))
                self.assertEqual([number for number, _, _ in parts], list(range(1, len(PARTS) + 1)))
                for _, key, (x, y, width, height) in parts:
                    self.assertTrue(
                        x >= 0 and x + width <= hud.w + 0.5 and y >= 0 and y + height <= hud.h + 0.5,
                        (size, key, (x, y, width, height)),
                    )
                    title, body = hud.guide_text(key)
                    self.assertTrue(title and body and '{' not in body, key)
                # The list of explanations covers none of the parts it explains.
                legend = hud.hot[-1]
                for _, key, region in parts:
                    if key != 'scene':
                        self.assertFalse(self.overlaps(legend, region), (size, key))
                # Only the guide's own button can be pressed while it is open.
                self.assertEqual(len(self.enabled_buttons()), 1, size)
                hud.dismiss()
                self.assertEqual(hud.modal, '')

    def test_keys_and_entry_points(self):
        hud = self.hud
        messenger.send('g')
        self.assertEqual(hud.modal, 'screen-guide')
        messenger.send('g')
        self.assertEqual(hud.modal, '')
        # From a menu, the guide returns to the harbor view it explains.
        hud.open('help', hud.yard_menu.HELP_START_SECTION)
        hud.open_screen_guide()
        self.assertEqual((hud.tab, hud.modal), ('', 'screen-guide'))
        messenger.send('escape')
        self.assertEqual(hud.modal, '')
        # The game menu offers it too, and opening it closes the menu.
        hud.toggle_game_menu()
        self.assertEqual(hud.modal, 'game-menu')
        hud.open_screen_guide()
        self.assertEqual(hud.modal, 'screen-guide')
        hud.dismiss()
        # Without its list, for a figure, the guide still marks every part.
        hud.open_screen_guide(legend=False)
        self.assertEqual(len(hud.guide_parts()), len(PARTS))
        self.assertEqual(self.enabled_buttons(), [])
        hud.dismiss()

    def test_first_delivery_guide_hides_the_project_card(self):
        hud = self.hud
        hud.yard_menu.toggle_guide_pause(False)
        hud.open_screen_guide()
        parts = hud.guide_parts()
        self.assertEqual([key for _, key, _ in parts], [key for key in PARTS if key != 'project'])
        self.assertEqual(parts[-1][0], len(PARTS) - 1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if sys.platform.startswith('linux'):
        loadPrcFileData('screen guide', 'load-display p3headlessgl')
    loadPrcFileData(
        'screen guide', 'window-type offscreen\nwin-size 1280 800\nnotify-level error\naudio-library-name null'
    )
    ScreenGuide.module = load_game(args.game.resolve())
    tests = unittest.defaultTestLoader.loadTestsFromTestCase(ScreenGuide)
    raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(tests).wasSuccessful())
