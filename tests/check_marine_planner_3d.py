"""Open the launch and sea-trial window planner and the marine record in the offscreen interface."""

import argparse
import sys
import unittest
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from direct.gui import DirectGuiGlobals as DGG
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import loadPrcFileData

from signing import module_without_design, sign_and_place
from verify import TESTS, load_game


class MarinePlanner(unittest.TestCase):
    def setUp(self):
        home = TemporaryDirectory()
        self.addCleanup(home.cleanup)
        isolated = patch.object(Path, 'home', return_value=Path(home.name))
        isolated.start()
        self.addCleanup(isolated.stop)
        self.app = self.module.ShipyardApp()
        self.addCleanup(self.app.destroy)
        self.hud = self.app.hud
        draw = self.hud.button

        def label_button(x, y, w, h, text, callback, *args, **kwargs):
            widget = draw(x, y, w, h, text, callback, *args, **kwargs)
            if not text and isinstance(callback, partial) and callback.func == self.hud.open_navigation:
                text = 'nav/' + callback.args[0]
            widget.setPythonTag('replay-label', text)
            return widget

        self.hud.button = label_button
        self.hud.refresh()

    def button(self, label):
        matches = [
            w
            for w in self.hud.widgets
            if w['state'] == DGG.NORMAL and str(w.getPythonTag('replay-label')).startswith(label)
        ]
        matches = [w for w in matches if w.getPythonTag('replay-label') == label] or matches
        self.assertEqual(len(matches), 1, (label, self.hud.tab, self.hud.modal))
        return matches[0]

    def click(self, label):
        messenger.send(DGG.B1CLICK + self.button(label).guiId, [None])

    def panel_texts(self):
        """Captions drawn inside the menu panel, with their nodes, after checking that each fits it."""
        hud = self.hud
        nodes = [
            n
            for n in hud.layer.findAllMatches('**/+TextNode')
            if hud.panel_x <= n.getX(hud.layer) <= hud.panel_x + hud.panel_w
            and hud.panel_y <= -n.getZ(hud.layer) <= hud.panel_y + hud.panel_h
        ]
        for n in nodes:
            low, high = n.getTightBounds(hud.layer)
            self.assertLessEqual(high.x, hud.panel_x + hud.panel_w + 0.5, n.node().getText())
            self.assertLessEqual(-low.z, hud.panel_y + hud.panel_h + 0.5, n.node().getText())
        return [n.node().getText() for n in nodes]

    def campaign(self, offers=1):
        game = self.module.Game.new_free_game(seed=7)
        game.start_yard_assistant()
        for offer in list(game.offers)[:offers]:
            self.assertTrue(sign_and_place(game, offer['id'])[0])
        self.app._install_session(game, (), '')
        return game

    def test_planner_matches_the_model(self):
        game = self.campaign(offers=2)
        menu = self.hud.yard_menu
        original = game.to_dict()
        menu.open_marine_forecast()
        self.click('Window planner')
        self.assertEqual(menu.section_positions['calendar'], menu.MARINE_PLAN_SECTION)
        projects = game.marine_plan_projects()
        self.assertEqual(len(projects), 2)
        for project in projects:
            with self.subTest(project=project['name']):
                plan = game.marine_window_plan(project['id'])
                texts = self.panel_texts()
                self.assertIn(menu.marine_plan_job, [row['id'] for row in projects])
                self.assertEqual(plan['job_id'], menu.marine_plan_job)
                self.assertTrue(any(text.startswith(project['name']) for text in texts), texts)
                self.assertNotIn('Today', texts)
                self.assertEqual(plan['rows'][0]['day'], game.day + 1)
                for row in plan['rows']:
                    self.assertIn(f'Day {row["day"]}', texts)
                    for kind in ('launch', 'trial'):
                        cell = menu._marine_plan_cell(row, row[kind], kind)[0]
                        self.assertIn(cell, texts)
                self.click('›')
        self.assertEqual(menu.marine_plan_job, projects[0]['id'])
        self.click('Marine record')
        self.assertEqual(menu.section_positions['calendar'], menu.MARINE_RECORD_SECTION)
        self.assertIn('The record starts after the first shift.', self.panel_texts())
        self.click('‹ Window planner')
        self.assertEqual(menu.section_positions['calendar'], menu.MARINE_PLAN_SECTION)
        self.click('‹ Marine forecast')
        self.assertEqual(menu.section_positions['calendar'], menu.WEATHER_FORECAST_SECTION)
        self.assertEqual(game.to_dict(), original)

    def test_record_after_some_shifts(self):
        game = self.campaign()
        for _ in range(12):
            self.app.next_day()
        menu = self.hud.yard_menu
        menu.open_marine_record()
        record = game.marine_record()
        texts = self.panel_texts()
        self.assertIn(f'Marine record · {record["days"]} shifts', texts)
        for key in ('storm', 'strong_winds', 'fog', 'trial_blocked'):
            self.assertIn(str(record[key]), texts)
        self.assertIn(str(record['crane_wind_job_days']), texts)

    def test_crane_queue_links_to_the_planner(self):
        """A launch waiting in the crane queue opens its own windows in one click."""
        game = self.campaign()
        menu = self.hud.yard_menu
        for _ in range(60):
            launches = [row for row in game.crane_queue() if row['action'] == 'launch']
            if launches:
                break
            self.app.next_day()
        self.assertTrue(launches, 'No launch reached the crane queue in 60 shifts')
        self.hud.open('operations', 0)
        self.click('Launch windows ›')
        self.assertEqual(self.hud.tab, 'calendar')
        self.assertEqual(menu.section_positions['calendar'], menu.MARINE_PLAN_SECTION)
        self.assertEqual(menu.marine_plan_job, launches[0]['job_id'])
        self.assertEqual(game.marine_window_plan(menu.marine_plan_job)['departure'], 'launch')

    def test_no_project_ahead(self):
        game = self.campaign(offers=0)
        self.assertEqual(game.marine_plan_projects(), [])
        menu = self.hud.yard_menu
        menu.open_marine_plan()
        self.assertIn('No open project has a launch, float-out or sea trial ahead.', self.panel_texts())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if sys.platform.startswith('linux'):
        loadPrcFileData('marine planner', 'load-display p3headlessgl')
    loadPrcFileData(
        'marine planner', 'window-type offscreen\nwin-size 1280 800\nnotify-level error\naudio-library-name null'
    )
    # The screens are read on fixed days from signing, so hulls start on their berths at once.
    MarinePlanner.module = module_without_design(load_game(args.game.resolve()))
    tests = unittest.defaultTestLoader.loadTestsFromTestCase(MarinePlanner)
    raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(tests).wasSuccessful())
