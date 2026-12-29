"""Replay explicit menu returns and Back across an interrupted project decision."""

import argparse
import sys
import unittest
from functools import partial
from pathlib import Path

from direct.gui import DirectGuiGlobals as DGG
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import loadPrcFileData

from check_menu_session_3d import MenuSession
from signing import module_without_design, sign_and_place
from verify import TESTS, load_game


class MenuNavigation(MenuSession):
    def setUp(self):
        super().setUp()
        draw_button = self.hud.button

        def capture(x, y, w, h, text, callback, *args, **kwargs):
            widget = draw_button(x, y, w, h, text, callback, *args, **kwargs)
            widget.setPythonTag('navigation-callback', callback)
            widget.setPythonTag('navigation-position', (x, y))
            return widget

        self.hud.button = capture
        self.hud.refresh()

    def click_action(self, action, *arguments):
        def matches(widget):
            callback = widget.getPythonTag('navigation-callback')
            if widget['state'] != DGG.NORMAL:
                return False
            if isinstance(callback, partial):
                return callback.func == action and callback.args == arguments
            return callback == action and not arguments

        widgets = [widget for widget in self.hud.widgets if matches(widget)]
        self.assertEqual(len(widgets), 1, (action, arguments))
        messenger.send(DGG.B1CLICK + widgets[0].guiId, [None])

    def click_header_back(self):
        x = self.hud.panel_x + self.hud.panel_w - 110
        y = self.hud.panel_y + 10
        widgets = [
            widget
            for widget in self.hud.widgets
            if widget['state'] == DGG.NORMAL
            and widget.getPythonTag('replay-label') == '‹ Back'
            and widget.getPythonTag('navigation-callback') == self.hud.back
            and widget.getPythonTag('navigation-position') == (x, y)
        ]
        self.assertEqual(len(widgets), 1, 'Visible header Back button')
        messenger.send(DGG.B1CLICK + widgets[0].guiId, [None])

    def test_rules_are_chosen_with_the_game_mode(self):
        app = self.app
        self.click('Continue ›')
        self.assertEqual(app.ruleset_choice, 'game')
        # Every control of the taller dialog stays on a 1280 x 800 screen.
        for widget in self.hud.widgets:
            if widget['state'] == DGG.NORMAL:
                x, y = widget.getPythonTag('navigation-position')
                self.assertTrue(0 <= x < self.hud.w and 0 <= y <= self.hud.h - 34, widget.getPythonTag('replay-label'))
        self.click('Simulation rules')
        self.assertEqual(app.ruleset_choice, 'simulation')
        self.click('Start game')
        self.assertEqual((self.hud.modal, app.game.ruleset), ('', 'simulation'))
        # A restart offers the rules of the campaign it replaces.
        app.open_difficulty('difficulty-restart')
        self.click('Continue ›')
        self.assertEqual(app.ruleset_choice, 'simulation')
        self.click('Game rules')
        self.click('Start game')
        self.assertEqual((self.hud.modal, app.game.ruleset), ('', 'game'))
        self.assertNotIn('ruleset', app.game.to_dict())

    def test_auto_leaves_the_final_day_open_for_flagship_handover(self):
        app, hud = self.app, self.hud
        game = self.module.Game.load(TESTS / 'saves' / 'handover.json')
        # Put the timed deadline one shift beyond the certified flagship in this save.
        game.timed_session = dict(
            objective='dual_flagship',
            deadline=game.day + 1,
            target=None,
            state='playing',
            finished_day=None,
            reason=None,
        )
        game = self.module.Game.from_dict(game.to_dict())
        job = next(j for j in game.jobs if j['type'] == self.module.FLAGSHIP_BUILD_TYPE)
        app._install_session(game, (), '')
        self.click_action(app.toggle_auto)
        app._set_harbor_clock(23.99)
        app._advance_harbor_clock(0.1)
        self.assertEqual((game.day, game.session_finished, app.auto), (game.last_playable_day, False, False))
        app._set_harbor_clock(23.99)
        app._advance_harbor_clock(0.1)
        self.click('Next decision')
        self.assertEqual(hud.yard_menu.current_project, job['id'])
        self.click('Deliver the boat')
        self.assertEqual(game.mode_status()['state'], 'won')

    def test_final_cash_day_requires_an_explicit_finish(self):
        game = self.module.Game.new_free_game(mode='timed', objective='cash')
        game.timed_session['deadline'] = game.day
        self.app._install_session(game, (), '')
        self.click('Next decision')
        self.assertFalse(game.session_finished)
        self.assertIn('Finish game', self.hud.message)
        self.app.toggle_auto()
        self.assertFalse(self.app.auto)
        self.click('Finish game')
        self.assertEqual((game.mode_status()['state'], game.mode_status()['reason']), ('lost', 'deadline'))

    def test_return_from_facilities_children(self):
        self.start_game()
        self.click('nav/finance')
        self.click('nav/facilities')
        menu = self.hud.yard_menu
        self.click_action(menu.change_section, 'facilities', 4)
        self.click('Buildings')
        self.assertEqual(menu.section_positions['facilities'], menu.FACILITY_BUILDINGS_SECTION)
        self.click('‹ Facilities')
        self.assertEqual(menu.section_positions['facilities'], 0)
        self.click_header_back()
        self.assertEqual(self.hud.tab, 'finance')
        # A maintenance notice can open Facilities without a prior Facilities page.
        prior = self.hud._current_menu_view()
        self.hud.open('facilities', 2, automatic_load=True)
        self.click('‹ Facilities')
        self.assertEqual(menu.section_positions['facilities'], 0)
        self.click_header_back()
        self.assertEqual(self.hud._current_menu_view(), prior)

    def test_back_through_project_prompt(self):
        self.start_game()
        game, menu = self.app.game, self.hud.yard_menu
        # New Normal games staff projects automatically; staff by hand to get the architect prompt.
        ok, message = game.set_auto_crew(False)
        self.assertTrue(ok, message)
        offer = next(offer for offer in game.offers if offer['type'] == 'fishing_skiff')
        ok, message = sign_and_place(game, offer['id'])
        self.assertTrue(ok, message)
        self.click('nav/inventory')
        origin = self.hud._current_menu_view()
        self.click('Next decision')
        self.assertEqual(self.hud.tab, 'production')
        self.assertEqual(menu.project_decision_id, offer['id'])
        self.assertEqual(self.hud.interrupted_view, origin)
        self.click('Materials')
        self.assertEqual(menu.section_positions['production'], 1)
        self.click_header_back()
        self.assertEqual(self.hud.tab, 'production')
        self.assertEqual(menu.section_positions['production'], 0)
        self.assertEqual(menu.project_decision_id, offer['id'])
        self.click_header_back()
        self.assertEqual(self.hud._current_menu_view(), origin)

    def test_change_request_stops_calendar(self):
        self.start_game()
        app, hud = self.app, self.hud
        game = self.module.Game.new_free_game(seed=29)
        canoe = next(offer['id'] for offer in game.offers if offer['type'] == 'canoe_3')
        self.assertTrue(sign_and_place(game, canoe)[0])
        self.assertTrue(game.assign_engineer(canoe)[0])
        self.assertTrue(game.assign_workers(canoe, 5)[0])
        self.assertTrue(game.advance_day()[0])
        app._install_session(game, (), '')

        self.click('Next decision')
        self.assertEqual((game.day, game._job(canoe)['change_order']['state']), (3, 'pending'))
        menu = hud.yard_menu
        self.assertEqual(
            (hud.tab, menu.section_positions['production'], menu.current_project), ('production', 6, canoe)
        )

        loaded = self.module.Game.from_dict(game.to_dict())
        app._install_session(loaded, (), '')
        app.auto = True
        app._advance_harbor_clock(5.0)
        self.assertEqual((loaded.day, app.auto, hud.tab, menu.current_project), (3, False, 'production', canoe))
        self.click('Decline request')
        self.assertEqual(loaded._job(canoe)['change_order']['state'], 'declined')
        self.click('nav/inventory')
        self.click('Next decision')
        self.assertGreater(loaded.day, 3)

    def test_pending_requests_share_one_shift(self):
        self.start_game()
        app, hud = self.app, self.hud
        game = self.module.Game.new_free_game(seed=3)
        for boat in ('pedalo_4', 'training_dinghy'):
            job_id = next(offer['id'] for offer in game.offers if offer['type'] == boat)
            self.assertTrue(sign_and_place(game, job_id)[0])
            if boat == 'training_dinghy':
                self.assertTrue(game.hire_engineer()[0])
            self.assertTrue(game.assign_engineer(job_id)[0])
            self.assertTrue(game.assign_workers(job_id, 3)[0])
        game.advance_day()
        app._install_session(game, (), '')
        app.auto = True
        app._advance_harbor_clock(5.0)
        self.assertEqual((game.day, app.auto), (3, False))
        ids = [job['id'] for job in game._ordered_jobs()]
        self.assertTrue(all(job['change_order']['state'] == 'pending' for job in game.jobs))
        self.assertEqual((hud.tab, hud.yard_menu.current_project), ('production', ids[0]))
        self.click('Send terms')
        self.assertEqual(game._job(ids[0])['change_order']['state'], 'accepted')
        self.click('nav/inventory')
        self.click('Next decision')
        self.assertEqual((game.day, hud.tab, hud.yard_menu.current_project), (3, 'production', ids[1]))
        self.click('Decline request')
        self.assertTrue(all(job['change_order']['resolved_day'] == 3 for job in game.jobs))

    def test_growth_cards_show_their_facilities(self):
        self.start_game()
        hud, menu = self.hud, self.hud.yard_menu

        def has_illustration(name):
            self.assertFalse(hud.layer.find('**/Illustration ' + name).isEmpty(), (hud.tab, name))

        with self.subTest(facility='capacity'):
            hud.open('help', 2)
            has_illustration('panel-wide-capacity')
            self.click_action(menu.open_yard_menu, 'facilities', menu.CAPACITY_SECTION)
            self.assertEqual((hud.tab, menu.section_positions['facilities']), ('facilities', menu.CAPACITY_SECTION))
            has_illustration('panel-wide-capacity')

        for level in range(4):
            with self.subTest(research_level=level):
                self.app.game.support_buildings['research']['level'] = level
                hud.open('help', 2)
                name = f'research-{max(1, level)}'
                has_illustration(name)
                self.click_action(menu.open_research_building)
                self.assertEqual((hud.tab, menu.support_choice), ('facilities', 'research'))
                has_illustration(name)

    def test_readable_technical_sections(self):
        self.start_game()
        self.click('nav/crew')
        hud, menu = self.hud, self.hud.yard_menu

        def find_tabs():
            tabs = {}
            for widget in hud.widgets:
                callback = widget.getPythonTag('navigation-callback')
                if (
                    isinstance(callback, partial)
                    and callback.func == menu.change_section
                    and callback.args[0] == 'crew'
                    and abs(widget.getZ() + hud.panel_y + 86) < 0.1
                ):
                    tabs[callback.args[1]] = widget
            self.assertEqual(set(tabs), set(range(7)))
            return tabs

        for index, widget in find_tabs().items():
            with self.subTest(section=index):
                x, y = widget.getX(), -widget.getZ()
                _, width, bottom, _ = widget['frameSize']
                captions = []
                for node in hud.layer.findAllMatches('**/+TextNode'):
                    if not (x < node.getX() < x + width and y < -node.getZ() < y - bottom):
                        continue
                    low, high = node.getTightBounds(hud.layer)
                    self.assertGreaterEqual(node.getSx(), 11.5)
                    self.assertGreaterEqual(low.x, x - 0.5)
                    self.assertLessEqual(high.x, x + width + 0.5)
                    self.assertGreaterEqual(-high.z, y - 0.5)
                    self.assertLessEqual(-low.z, y - bottom + 0.5)
                    captions.append((-high.z, -low.z))
                self.assertIn(len(captions), (1, 2))
                if len(captions) == 2:
                    first, second = sorted(captions)
                    self.assertLessEqual(first[1], second[0] + 0.5)

        for index in range(1, 7):
            widget = find_tabs()[index]
            messenger.send(DGG.B1CLICK + widget.guiId, [None])
            self.assertEqual((hud.tab, menu.section_positions['crew']), ('crew', index))
            self.click('‹ Back')
            self.assertEqual((hud.tab, menu.section_positions['crew']), ('crew', 0))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if sys.platform.startswith('linux'):
        loadPrcFileData('navigation replay', 'load-display p3headlessgl')
    loadPrcFileData(
        'navigation replay', 'window-type offscreen\nwin-size 1280 800\nnotify-level error\naudio-library-name null'
    )
    # The screens are read on fixed days from signing, so hulls start on their berths at once.
    MenuNavigation.module = module_without_design(load_game(args.game.resolve()))
    suite = unittest.TestSuite(
        MenuNavigation(name)
        for name in (
            'test_rules_are_chosen_with_the_game_mode',
            'test_auto_leaves_the_final_day_open_for_flagship_handover',
            'test_final_cash_day_requires_an_explicit_finish',
            'test_return_from_facilities_children',
            'test_back_through_project_prompt',
            'test_change_request_stops_calendar',
            'test_pending_requests_share_one_shift',
            'test_readable_technical_sections',
            'test_growth_cards_show_their_facilities',
        )
    )
    raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
