"""Exercise save, purchase and contract controls in the offscreen Panda3D interface."""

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

from signing import application_without_design, module_without_design, sign_and_place
from verify import TESTS, load_game


class MenuSession(unittest.TestCase):
    def setUp(self):
        home = TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.enterContext(application_without_design(self.module))
        isolated = patch.object(Path, 'home', return_value=Path(home.name))
        isolated.start()
        self.addCleanup(isolated.stop)
        self.app = self.module.ShipyardApp()
        self.addCleanup(self.app.destroy)
        self.hud = self.app.hud
        draw = self.hud.button

        # The HUD draws captions beside DirectButtons. Keep their labels on the
        # live widgets so the replay can click them through the Panda messenger.
        def label_button(x, y, w, h, text, callback, *args, **kwargs):
            widget = draw(x, y, w, h, text, callback, *args, **kwargs)
            if not text and isinstance(callback, partial) and callback.func == self.hud.open_navigation:
                text = 'nav/' + callback.args[0]
            if isinstance(callback, partial) and callback.func == self.app.select_save:
                text = 'slot/' + callback.args[0].name
            if isinstance(callback, partial) and callback.func == self.hud._open_today_action:
                action = callback.args[0]
                if action['kind'] == 'stock':
                    text = 'stock/' + action['material']
            if isinstance(callback, partial) and callback.func == self.hud.yard_menu.open_boat_materials:
                text = 'vessel/' + callback.args[0]
            widget.setPythonTag('replay-label', text)
            return widget

        self.hud.button = label_button
        self.hud.refresh()

    def start_game(self):
        self.click('Continue ›')
        self.click('Start game')

    def button(self, label):
        matches = [
            w
            for w in self.hud.widgets
            if w['state'] == DGG.NORMAL and str(w.getPythonTag('replay-label')).startswith(label)
        ]
        # 'Next' is the offer pager, not the header's 'Next decision'.
        matches = [w for w in matches if w.getPythonTag('replay-label') == label] or matches
        self.assertEqual(len(matches), 1, (label, self.hud.tab, self.hud.modal))
        return matches[0]

    def click(self, label):
        messenger.send(DGG.B1CLICK + self.button(label).guiId, [None])

    def search_id(self, ident):
        search = self.hud.search
        search.open()
        search.entry.enterText(f'#{ident}')
        search.update()
        self.assertEqual(len(search.choices), 1)
        messenger.send(DGG.B1CLICK + search.rows[0][0].guiId, [None])

    def load_dialog(self):
        self.click('Menu')
        self.click('Load game')
        self.assertEqual(self.hud.modal, 'load-game')
        self.assertEqual(self.app.selected_save, self.app.save_path)

    def test_find_hired_trial_crew_in_harbor(self):
        game = self.module.Game.new_free_game(seed=42)
        self.app._install_session(game, (), '')
        menu = self.hud.yard_menu
        menu.open_trial_crew()
        menu.open_trial_role('diver')
        self.assertFalse(any(w.getPythonTag('replay-label') == 'Locate in harbor' for w in self.hud.widgets))
        for role in ('captain', 'marine_engineer', 'deckhand', 'diver'):
            self.assertTrue(game.hire_trial_crew(role)[0])
            menu.open_trial_crew()
            menu.open_trial_role(role)
            saved = game.to_dict()
            self.click('Locate in harbor')
            self.assertEqual(self.hud.tab, '')
            person = self.app.worker_focus
            self.assertEqual(person.trade, role)
            self.assertIsNotNone(self.app.yard_staff.inspect(person.n, game))
            self.assertEqual(game.to_dict(), saved)

    def test_water_cleanup_and_maintenance_readings(self):
        game = self.module.Game.load(TESTS / 'saves' / 'refit_relaunch.json')
        self.app._install_session(game, (), '')
        self.hud.open('impact', 0)
        with patch.object(self.hud.yard_menu, 'indicator_entry', wraps=self.hud.yard_menu.indicator_entry) as draw:
            self.hud.refresh()
            (score,) = (args[2] for args, _ in draw.call_args_list if args[1] == 'Maintenance')
            self.assertLess(score, game.maintenance)
            self.assertEqual(score, game.maintenance_score)

        game = self.module.Game.new_free_game()
        self.app._install_session(game, (), '')
        self.hud.open('impact', 1)

        def wildlife_caption():
            text = (node.node().getText() for node in self.hud.layer.findAllMatches('**/+TextNode'))
            return next(caption for caption in text if caption.startswith('Channel ') and 'Dolphins' in caption)

        self.assertIn('both readings', wildlife_caption())
        cash = game.cash
        self.click('Zones, current, and cleanup')
        self.click('Channel')
        self.click('Clean site')
        self.click('Clean site')
        self.assertLess(game.zones['channel'], 20)
        self.assertGreater(game.pollution, 20)
        self.hud.open('impact', 1)
        self.assertIn('both readings', wildlife_caption())
        self.click('Zones, current, and cleanup')
        self.click('Berths')
        self.click('Clean site')
        self.click('Workshop')
        self.click('Clean site')
        self.hud.open('impact', 1)
        self.assertIn('Dolphins may visit', wildlife_caption())
        self.assertEqual(cash - game.cash, 2800)

    def test_impact_tree_planting(self):
        # A yard that has planted nothing, opened through the same session entry as Load Game.
        game = self.module.Game(90)
        self.app._install_session(game, (), '')
        harbor, hud = self.app.harbor_scene, self.hud
        groups = harbor.perimeter_planting.groups
        self.click('nav/more')
        self.click(hud.TAB_TITLES['impact'])
        self.click('Tree planting')
        self.assertTrue(all(group.isHidden() for group in groups))
        for tier, price in enumerate((12000, 24000, 36000), 1):
            for later in range(tier + 1, 4):
                (locked,) = [w for w in hud.widgets if w.getPythonTag('replay-label') == f'Plant tier {later}']
                self.assertEqual(locked['state'], DGG.DISABLED)
            cash = game.cash
            self.click(f'Plant tier {tier}')
            harbor.update(0.0, 0.0, game)
            self.assertEqual(game.cash, cash - price)
            self.assertEqual(list(game.planting_days), [game.day] * tier)
            self.assertEqual([not group.isHidden() for group in groups], [i <= tier for i in range(1, 4)])
        self.assertFalse(any(str(w.getPythonTag('replay-label')).startswith('Plant tier') for w in hud.widgets))
        game.air_pollution = 20.0
        self.assertTrue(game.advance_day()[0])
        hud.refresh()
        labels = {n.node().getText() for n in hud.layer.findAllMatches('**/+TextNode')}
        self.assertIn(f'+{game.planting_bonus():.2f} points', labels)
        self.assertIn(f'Up to {game.planting_air_capacity():.2f} units / shift', labels)
        self.click('‹ Impact')
        self.button('Tree planting')
        hud.open('impact', 5)
        air = game.air_day
        self.assertGreater(air['tree_removal'], 0)
        labels = {n.node().getText() for n in hud.layer.findAllMatches('**/+TextNode')}
        self.assertIn(
            f'Filter {air["captured"]:.2f} · Dispersed {air["removed"] - air["tree_removal"]:.2f} '
            f'· Trees {air["tree_removal"]:.2f} units',
            labels,
        )
        self.click('Tree planting')
        hud.back()
        self.assertEqual(hud.yard_menu.section_positions['impact'], 5)

    def test_exit_game_from_menu(self):
        self.start_game()
        self.click('Menu')
        self.click('Exit game')
        self.assertEqual(self.hud.modal, 'exit-game')
        self.click('Cancel')
        self.assertEqual(self.hud.modal, '')
        with patch.object(self.app, 'userExit') as exit_game:
            self.click('Menu')
            self.click('Exit game')
            self.click('Exit game')
            exit_game.assert_called_once_with()

    def test_long_project_picker_caption(self):
        self.start_game()
        game, hud = self.app.game, self.hud
        self.assertTrue(game._new_offer('reef_cat_14', refit=True))
        refit = next(offer for offer in game.offers if offer.get('refit'))
        peer = next(offer for offer in game.offers if offer['type'] == 'patrol')
        for offer in (refit, peer):
            self.search_id(offer['id'])
            self.click('Accept the contract')
        signed = game.to_dict()
        job = game._job(refit['id'])
        worksite = f'{hud.yard_menu.worksite_label(job)}   ·   {job["workers"]} production workers'
        for tab, section, field in (('finance', 2, 'project_ledger_job_id'), ('crew', 1, 'staff_job_id')):
            with self.subTest(tab=tab):
                hud.open(tab, section, **{field: job['id']})
                switch = self.button('1/2   Next')
                labels = hud.layer.findAllMatches('**/+TextNode')
                (title,) = (node for node in labels if node.node().getText().startswith('Maintenance · 14 m'))
                (detail,) = (node for node in labels if node.node().getText() == worksite)
                for label in (title, detail):
                    _, upper = label.getTightBounds(hud.layer)
                    self.assertLess(upper.x, switch.getX() - 3)
                hint = hud._button_help_at((switch.getX() + 10, -switch.getZ() + 12))
                self.assertIsNotNone(hint)
                self.assertIn(job['name'], hint[4])
                self.click('1/2   Next')
                self.assertEqual(getattr(hud.yard_menu, field), peer['id'])
        self.assertEqual(game.to_dict(), signed)

    def test_singular_counts(self):
        from yard_sim.ui.captions import _singular_counts

        cases = {
            'Delivery 1 days later': 'Delivery 1 day later',
            'Difference +1 days': 'Difference +1 day',
            '1 people': '1 person',
            'Recovery time 1 shift(s)': 'Recovery time 1 shift',
            'Recovery time 3 shift(s)': 'Recovery time 3 shifts',
            '21 days · 0.1 days · 11 workers': '21 days · 0.1 days · 11 workers',
        }
        for text, expected in cases.items():
            self.assertEqual(_singular_counts(text), expected)

    def test_shortened_captions_keep_values(self):
        from yard_sim.ui.captions import _shorten_caption
        from yard_sim.ui.style import _button_text_width

        font = self.hud.fonts[0]

        def shorten(text, share=0.8):
            return _shorten_caption(font, text, _button_text_width(font, text) * share)

        # A trailing day, amount or score stays whole; the label before it is shortened.
        self.assertTrue(shorten('Scheduled maintenance · Day 47').endswith('… · Day 47'))
        # A label that would keep less than 40% of itself is left out rather than shown as "Before…".
        self.assertEqual(shorten('Before the shift · Workplace safety 64.9/100', 0.85), 'Workplace safety 64.9/100')
        # A vessel name is not a value even when it starts with its length.
        name = shorten('Maintenance · 14 m Glass-Bottom Reef Catamaran', 0.85)
        self.assertTrue(name.startswith('Maintenance · 14 m') and name.endswith('…'), name)
        # A figure is never cut: every word with a digit or an amount that is shown is whole.
        for text, share in (
            ('Fee €650 · Expected result day 144', 0.8),
            ('Condition 46.0/100 · Maintenance €1,600', 0.85),
            ('Stage materials · 275 kg Marine timber · 7 sets Deck and safety gear · +2 more', 0.45),
            ('123 days left · 17 m university research vessel · Due day 253', 0.6),
            ('Cash after payment −€2,267,658', 0.9),
        ):
            shown = shorten(text, share)
            words = text.replace(' · ', ' ').split()
            for word in shown.replace('…', ' ').replace(' · ', ' ').split():
                if any(ch.isdigit() or ch == '€' for ch in word):
                    self.assertIn(word, words, shown)
        # A part cut to a stub is dropped whole, but a part that holds a figure is only shortened.
        self.assertEqual(
            shorten('61 days left · Required at this stage · 1 × Industrial designer', 0.75),
            '61 days left · 1 × Industrial designer',
        )
        # A part that holds a figure is never left out without an ellipsis.
        for text in ('Stage materials · 2 units Diesel 200 · 90 kWh Battery', 'Crew busy · +3 more'):
            for share in (0.9, 0.8, 0.7, 0.6):
                shown = shorten(text, share)
                missing = [part for part in text.split(' · ') if part not in shown.split(' · ')]
                if any(ch.isdigit() for part in missing for ch in part):
                    self.assertIn('…', shown, (text, share))
        # A message stops at the end of a sentence instead of in the middle of a word.
        self.assertEqual(
            shorten('The workshop is closed due to fire. Repairs will take 3 shifts.', 0.62),
            'The workshop is closed due to fire.',
        )
        # Panda3D returns a stale or uninitialised width for an empty text. An empty caption, such
        # as the search window's heading before its first update, gets the minimum width instead,
        # so it is never shortened to "…". The measurement is repeated without the cache.
        measure = _button_text_width.__wrapped__
        for length in range(1, 40):
            measure(font, 'Workshop ' * length)
            self.assertEqual(measure(font, ''), 0.1)
        heading = self.hud.fit_label(0, 0, 524, '', 13, None, True)
        self.assertEqual((heading.node().getText(), heading.getScale().x), ('', 13))
        heading.removeNode()

    def test_button_and_finance_caption_contrast(self):
        self.start_game()

        def luminance(rgb):
            def linear(channel):
                return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

            return sum(weight * linear(rgb[i]) for i, weight in enumerate((0.2126, 0.7152, 0.0722)))

        def verify_caption(widget, caption, states, minimum):
            (label,) = (
                n.node() for n in self.hud.layer.findAllMatches('**/+TextNode') if n.node().getText() == caption
            )
            foreground = luminance(label.getTextColor())
            frames = [tuple(widget.guiItem.getFrameStyle(i).getColor()) for i in states]
            self.assertEqual(len(set(frames)), len(states))
            for frame in frames:
                dark, bright = sorted((foreground, luminance(frame)))
                self.assertGreaterEqual((bright + 0.05) / (dark + 0.05), minimum)

        hud = self.hud
        for style in ('primary', 'gold', 'normal', 'selected', 'danger', 'nav', 'metric'):
            for enabled in (True, False):
                with self.subTest(style=style, enabled=enabled):
                    caption = f'{style} {enabled}'
                    widget = hud.button(4, 4, 144, 26, caption, lambda: None, style, enabled)
                    # The Panda widget has different frames for rest, pressed, hover and disabled.
                    verify_caption(widget, caption, (0, 1, 2) if enabled else (3,), 4.5 if enabled else 3.0)

        with patch.object(hud, '_cash_status', wraps=hud._cash_status) as draw_cash:
            for condition, days in (('poor', 1), ('fair', 6), ('good', 21)):
                with self.subTest(condition=condition):
                    self.app.game.cash = self.app.game.daily_cost() * days
                    hud.refresh()
                    metric, _, _ = draw_cash.call_args.args
                    label = self.module.localized_text(f'cash.{condition}')
                    verify_caption(metric, label, (0, 1, 2), 4.5)

    def test_leisure_role_and_propulsion_filters(self):
        self.start_game()
        menu = self.hud.yard_menu
        self.hud.open('help', menu.BOAT_CATALOG_SECTION, boat_catalog_pick=None)
        self.assertEqual(len(menu.boat_catalogue_keys()), 72)
        self.click('Leisure & tourism')
        leisure = menu.boat_catalogue_keys()
        self.assertEqual(len(leisure), 24)
        lengths = [self.module.BOAT_TYPES[key]['length'] for key in leisure]
        self.assertEqual(lengths, sorted(lengths))
        menu.set_boat_catalog_offset(self.hud.boat_catalog_scrollbar[-1])
        scroll = menu.boat_catalog_offset
        self.click('vessel/classic_yacht_47')
        self.assertEqual(menu.boat_catalog_pick, 'classic_yacht_47')
        self.click('‹ Back to boat types')
        self.assertEqual(menu.boat_catalog_role, 'leisure')
        self.assertEqual(menu.boat_catalog_offset, scroll)
        self.click('Sail + diesel')
        self.assertEqual(menu.boat_catalogue_keys(), ('sailing_yacht_12', 'sailing_cat_19', 'gulet_31'))
        self.assertEqual(menu.boat_catalog_offset, 0)
        self.click('Naval')
        self.assertEqual(menu.boat_catalogue_keys(), ('navy_training_sail_23',))
        menu.select_boat_catalog_filter('unpowered')
        self.assertEqual(menu.boat_catalogue_keys(), ())
        menu.select_boat_catalog_filter('all')
        naval = menu.boat_catalogue_keys()
        self.assertEqual(len(naval), 24)
        self.assertEqual(naval[-1], 'navy_flagship_50')
        menu.set_boat_catalog_offset(self.hud.boat_catalog_scrollbar[-1])
        self.click('vessel/navy_flagship_50')
        self.assertEqual(menu.boat_catalog_pick, 'navy_flagship_50')
        self.click('‹ Back to boat types')
        self.assertEqual(menu.boat_catalog_role, 'naval')
        self.click('Work & transport')
        self.assertEqual(len(menu.boat_catalogue_keys()), 24)
        self.click('All uses')
        self.assertEqual(len(menu.boat_catalogue_keys()), 72)

    def test_weather_odds_and_tide_guide(self):
        self.start_game()
        menu = self.hud.yard_menu
        menu.open_marine_forecast()
        original = self.app.game.to_dict()
        self.click('Climate guide')
        self.assertEqual(menu.section_positions['calendar'], menu.CLIMATE_GUIDE_SECTION)

        def captions():
            return {n.node().getText() for n in self.hud.layer.findAllMatches('**/+TextNode')}

        self.assertTrue(
            {'Storm · gust 75+ km/h', '0.04%', 'Heavy rain · 20+ mm', 'Winter', 'Summer', 'Morning fog'}.issubset(
                captions()
            )
        )
        self.click('Tide reference')
        self.assertTrue({'3.03 m', '0.89 m', 'High water', 'Low water', '0.95 m', '1.15 m'}.issubset(captions()))
        self.click('‹ Back')
        self.assertEqual(menu.section_positions['calendar'], menu.CLIMATE_GUIDE_SECTION)
        self.click('Tide reference')
        self.click('Weather odds')
        self.click('‹ Forecast')
        self.assertEqual(menu.section_positions['calendar'], menu.WEATHER_FORECAST_SECTION)
        self.assertEqual(self.app.game.to_dict(), original)

    def test_weather_effects_from_probability_rows(self):
        self.start_game()
        hud = self.hud
        menu = hud.yard_menu
        original = self.app.game.to_dict()
        menu.open_marine_forecast()
        self.click('Climate guide')
        conditions = (
            ('Clear sky', 'clear', '2.40 m'),
            ('Partly cloudy', 'partly_cloudy', '2.40 m'),
            ('Overcast', 'overcast', '2.40 m'),
            ('Rain ·', 'light_rain', '1.5%'),
            ('Heavy rain', 'heavy_rain', '2.5%'),
            ('Daily high', 'hot', '30 °C'),
            ('Gust ·', 'strong_winds', 'Engine lifts can continue'),
            ('Storm ·', 'storm', 'Engine lifts also wait'),
            ('Morning fog', 'fog', '08:00 to 10:00'),
            ('Trace snow', 'snow', '2.40 m'),
            ('Moderate snow', 'moderate_snow', 'usual wind'),
            ('Very heavy snow', 'very_heavy_snow', 'Low visibility'),
            ('Waterspout', 'waterspout', '18–24'),
            ('Missed storm forecast', 'miss', '25%'),
        )
        for label, key, effect in conditions:
            with self.subTest(condition=key):
                if key in ('moderate_snow', 'very_heavy_snow'):
                    button = self.button(label)
                    z = button.getZ(hud.layer)
                    bottom = z + button['frameSize'][2]
                    rates = [
                        n.node().getText()
                        for n in hud.layer.findAllMatches('**/+TextNode')
                        if bottom <= n.getZ(hud.layer) <= z and n.node().getText().endswith('%')
                    ]
                    self.assertEqual(rates, ['0.0%'] * 4)
                self.click(label)
                self.assertEqual(menu.section_positions['calendar'], menu.WEATHER_EFFECTS_SECTION)
                self.assertEqual(menu.weather_effect, key)
                texts = {n.node().getText(): n for n in hud.layer.findAllMatches('**/+TextNode')}
                (paragraph,) = [node for caption, node in texts.items() if effect in caption]
                low, high = paragraph.getTightBounds(hud.layer)
                self.assertGreaterEqual(low.x, hud.panel_x)
                self.assertLessEqual(high.x, hud.panel_x + hud.panel_w)
                self.assertLessEqual(-low.z, hud.panel_y + hud.panel_h)
                if key == 'heavy_rain':
                    self.assertTrue({'90% of clear', '×1.35', '420 kWh/day', '25% of load/day'}.issubset(texts))
                self.click('‹ Weather odds' if key == 'heavy_rain' else '‹ Back')
                self.assertEqual(menu.section_positions['calendar'], menu.CLIMATE_GUIDE_SECTION)
        self.assertEqual(self.app.game.to_dict(), original)

    def test_hourly_tide_table(self):
        self.start_game()
        hud, game = self.hud, self.app.game
        menu = hud.yard_menu
        menu.open_marine_forecast()
        self.click('Hourly tide')
        self.assertEqual(menu.section_positions['calendar'], menu.HOURLY_TIDE_SECTION)
        for day in (1, 2):
            self.assertEqual(game.day, day)
            nodes = [
                n
                for n in hud.layer.findAllMatches('**/+TextNode')
                if hud.panel_x <= n.getX(hud.layer) <= hud.panel_x + hud.panel_w
                and hud.panel_y <= -n.getZ(hud.layer) <= hud.panel_y + hud.panel_h
            ]
            self.assertTrue(any(f'Day {day} ·' in n.node().getText() for n in nodes))
            for hour in range(24):
                time = f'{hour:02d}:00'
                (cell,) = [n for n in nodes if n.node().getText() == time]
                # Read only this hour's cells, even when two heights round to the same value.
                cells = sorted(
                    (n for n in nodes if -0.1 <= n.getX() - cell.getX() < 175 and abs(n.getZ() - cell.getZ()) < 4),
                    key=lambda n: n.getX(),
                )
                tide = game.tide_status(hour=hour)
                self.assertEqual(
                    [n.node().getText() for n in cells],
                    [time, f'{tide["height"]:.2f} m', 'Rising' if tide['rising'] else 'Falling'],
                )
                for n in cells:
                    low, high = n.getTightBounds(hud.layer)
                    self.assertLessEqual(high.x, hud.panel_x + hud.panel_w)
                    self.assertLessEqual(-low.z, hud.panel_y + hud.panel_h)
            self.click('Seasonal levels')
            self.assertEqual(menu.section_positions['calendar'], menu.TIDE_GUIDE_SECTION)
            self.click('‹ Back')
            self.assertEqual(menu.section_positions['calendar'], menu.HOURLY_TIDE_SECTION)
            if day == 1:
                self.app.next_day()
                menu.open_hourly_tide()
        self.click('Marine forecast')
        self.assertEqual(menu.section_positions['calendar'], menu.WEATHER_FORECAST_SECTION)
        self.click('‹ Back')
        self.assertEqual(menu.section_positions['calendar'], menu.HOURLY_TIDE_SECTION)

    def test_shift_plan_purchase_then_advance(self):
        game = self.module.Game.new_free_game(seed=42)
        self.app._install_session(game, (), '')
        self.click('nav/today')
        self.click('Prepare next shift')
        self.click('Browse contracts')
        self.assertEqual(self.hud.tab, 'contracts')
        self.click('‹ Back')
        menu = self.hud.yard_menu
        self.assertEqual((self.hud.tab, menu.section_positions['today']), ('today', menu.NEXT_SHIFT_SECTION))

        self.assertTrue(sign_and_place(game, 2)[0])
        self.hud.refresh()
        plan = game.prepare_next_shift()
        self.assertGreater(plan['spending'], 0.0)
        balance = round(game.cash - plan['spending'], 2)

        def captions():
            return {n.node().getText() for n in self.hud.layer.findAllMatches('**/+TextNode')}

        self.assertIn(menu.format_euros(balance, 2), captions())
        old = game.to_dict()
        self.click('Orders on')
        self.assertIn(menu.format_euros(game.cash, 2), captions())
        self.click('Orders off')
        self.assertEqual(game.to_dict(), old)
        day = game.day
        self.click('Approve plan')
        self.assertEqual((game.day, game.cash), (day, balance))
        self.assertEqual(len(game.shipments), plan['lots'])
        self.click(f'Advance to day {day + 1}')
        self.assertEqual(game.day, day + 1)

    def test_shift_plan_shortfall(self):
        game = self.module.Game.new_free_game(seed=42)
        self.assertTrue(sign_and_place(game, 2)[0])
        quoted = game.prepare_next_shift()['spending']
        self.assertGreater(quoted, 1.0)
        game.cash = quoted - 1.0
        self.app._install_session(game, (), '')
        self.click('nav/today')
        self.click('Prepare next shift')
        labels = {n.node().getText() for n in self.hud.layer.findAllMatches('**/+TextNode')}
        self.assertIn(self.hud.yard_menu.format_euros(-1, 2), labels)
        (approve,) = [w for w in self.hud.widgets if w.getPythonTag('replay-label') == 'Approve plan']
        self.assertEqual(approve['state'], DGG.DISABLED)
        before = game.to_dict()
        self.click('Orders on')
        self.assertEqual(game.to_dict(), before)
        self.assertFalse(game.shipments)

    def test_offer_start_and_postponed_shift(self):
        game = self.module.Game.new_free_game(seed=42)
        self.app._install_session(game, (), '')
        self.search_id(1)
        self.click('Check readiness')
        cash, inventory = game.cash, game.inventory.copy()
        self.click('Accept the contract')
        job = game._job(1)
        self.assertEqual((job['bay'], game.cash), (0, cash + game.billing_terms(job)['advance']))
        self.assertEqual((game.inventory, game.shipments), (inventory, []))
        self.search_id(2)
        labels = {n.node().getText() for n in self.hud.layer.findAllMatches('**/+TextNode')}
        self.assertIn('Slipway 2 available · 1/2 free', labels)
        self.click('Accept the contract')
        self.assertEqual(game._job(2)['bay'], 1)
        self.hud.yard_menu.open_project_card(1)
        self.click('Assign naval architect')
        self.click('Calendar')
        self.click('Postpone one shift')
        self.click('Summary')
        self.assertEqual(game.project_blocker(job)['kind'], 'deferred')
        due, day = job['due'], game.day
        self.click('Restore next shift')
        self.assertFalse(game.project_deferred_on(1, day + 1))
        self.assertEqual((game.day, job['due']), (day, due))

    def test_offer_stock_allocated_to_another_project(self):
        game = self.module.Game.new_free_game('normal', 2)
        self.app._install_session(game, (), '')
        skiff = next(o['id'] for o in game.offers if o['type'] == 'fishing_skiff')
        rib = next(o['id'] for o in game.offers if o['type'] == 'harbor_rib')
        self.assertTrue(sign_and_place(game, skiff)[0])
        menu = self.hud.yard_menu

        def captions():
            return {n.node().getText() for n in self.hud.layer.findAllMatches('**/+TextNode')}

        for reserve in (False, True):
            if reserve:
                self.assertTrue(game.reserve_stage_stock(skiff)[0])
            snapshot = game.to_dict()
            menu.open_offer_details(rib)
            self.assertTrue({'Opening stock shortage', '205 kg Composite'} <= captions())
            self.click('Material list')
            self.assertIn('205', captions())
            self.assertEqual(game.offer_readiness(rib)['inventory_plan']['composite']['order'], 205)
            self.assertEqual(game.to_dict(), snapshot)
        self.assertTrue(game.cancel_job(skiff)[0])
        menu.open_offer_details(rib)
        self.assertTrue({'Opening stock shortage', '15 kg Composite'} <= captions())

    def test_project_purchase_at_session_deadline(self):
        game = self.module.Game.load(TESTS / 'saves' / 'drydock.json')
        while game.day < game.timed_session['deadline'] - 1:
            self.assertTrue(game.advance_day()[0])
        jid = next(o['id'] for o in game.offers if o['type'] == 'picnic_launch_5')
        self.assertTrue(sign_and_place(game, jid)[0])
        self.assertTrue(game.assign_engineer(224, False)[0])
        self.assertTrue(game.assign_engineer(jid)[0])
        self.assertTrue(game.assign_workers(jid, 2)[0])
        self.app._install_session(game, (), '')
        menu, job = self.hud.yard_menu, game._job(jid)
        menu.open_project_card(jid)
        before = game.to_dict()
        self.assertFalse(game.buy_stage_materials(jid)[0])
        self.click('Compare suppliers')
        self.assertEqual((self.hud.tab, menu.supplier_project_id), ('inventory', jid))
        self.assertEqual(game.to_dict(), before)
        self.assertTrue(game.set_supplier('fast')[0])
        menu.open_project_card(jid)
        caption = menu.project_quick_action(job, game.project_blocker(job))[0]
        self.click(caption)
        (shipment,) = [s for s in game.shipments if s.get('job_id') == jid]
        self.assertEqual((shipment['quantity'], shipment['arrival']), (220, game.timed_session['deadline']))
        self.assertAlmostEqual(before['cash'] - game.cash, shipment['cost'], places=2)

    def test_return_berth(self):
        game = self.module.Game.load(TESTS / 'saves' / 'refit_relaunch.json')
        self.app._install_session(game, (), '')
        hud = self.hud

        def captions():
            return {node.node().getText() for node in hud.layer.findAllMatches('**/+TextNode')}

        hud.open('', automatic_load=True)
        # A newbuild occupies berth 04 while a second vessel has a reservation to return there.
        self.assertIn('Berths 1/4 · Slipways 0/2', captions())
        hud.open('facilities', 1, selected_berth=3)
        self.assertIn('Occupied', captions())
        self.assertTrue(any(label.startswith('Reserved for return') for label in captions()))
        self.click('Show in yard')
        self.assertEqual(self.app._mega_camera_focus[0], 371)
        self.assertAlmostEqual(self.app.target_point[0], self.app.harbor_scene.MEGA_QUAY[0], delta=2.0)

        self.assertTrue(game.deliver_job(371)[0])
        hud.open('operations', 0)
        # The heading and its right-aligned count are separate labels on the same row.
        labels = list(hud.layer.findAllMatches('**/+TextNode'))
        self.assertTrue(
            any(
                name.getX(hud.layer) < count.getX(hud.layer)
                and abs(name.getZ(hud.layer) - count.getZ(hud.layer)) < count.getSz(hud.layer) * 0.5
                for name in labels
                if name.node().getText() == 'Berths' and not name.isHidden()
                for count in labels
                if count.node().getText() == '1/4' and not count.isHidden()
            )
        )
        self.click('B04')
        self.assertEqual((hud.tab, hud.yard_menu.current_project), ('production', 380))
        hud.open('facilities', 1, selected_berth=3)
        self.assertIn('Reserved', captions())
        self.click('Show in yard')
        self.assertAlmostEqual(self.app.target_point[0], self.app.harbor_scene.MEGA_QUAY[0], delta=0.01)

    def test_load_and_restart(self):
        self.start_game()
        app, hud = self.app, self.hud
        first = app.game
        self.search_id(2)
        self.click('Accept the contract')
        self.assertEqual((hud.tab, hud.yard_menu.current_project), ('production', 2))
        self.search_id(1)
        retired_sign = DGG.B1CLICK + self.button('Accept the contract').guiId
        self.click('nav/inventory')
        retired_order = DGG.B1CLICK + self.button('Order · ').guiId
        self.search_id(2)
        app.place_camera(0.2)
        self.assertGreater(app.port_lens.getFilmOffset().x, 0.0)
        first_state = first.to_dict()
        view = hud._current_menu_view()
        history = list(hud.navigation_history)
        self.assertTrue(history)
        self.assertTrue(hud.yard_menu.search_recent)

        second = self.module.Game.new_free_game('easy', seed=73)
        self.assertTrue(sign_and_place(second, 2)[0])
        second.save(app.save_path)
        saved = app.save_path.read_bytes()
        self.load_dialog()
        # The file becomes unreadable after the preview has enabled Load.
        app.save_path.write_bytes(b'{')
        self.click('Load')
        self.assertIs(app.game, first)
        self.assertEqual(hud.modal, 'load-game')
        self.assertTrue(hud.message and not hud.message_ok)
        self.click('Go back')
        self.assertEqual(hud.modal, 'game-menu')
        self.click('×')
        self.assertEqual(hud._current_menu_view(), view)
        self.assertEqual(hud.navigation_history, history)
        self.assertEqual(first.to_dict(), first_state)

        app.save_path.write_bytes(saved)
        self.load_dialog()
        self.click('Load')
        self.assertEqual(app.game.to_dict(), second.to_dict())
        messenger.send(retired_order, [None])
        messenger.send(retired_sign, [None])
        self.assertEqual(first.to_dict(), first_state)
        self.assertEqual(app.game.to_dict(), second.to_dict())
        self.check_overview('load')
        self.search_id(1)
        self.click('Accept the contract')
        self.assertEqual([job['id'] for job in app.game.jobs], [2, 1])
        self.assertEqual(first.to_dict(), first_state)
        self.search_id(2)
        self.assertEqual((hud.tab, hud.yard_menu.current_project), ('production', 2))
        app.place_camera(0.2)
        self.assertGreater(app.port_lens.getFilmOffset().x, 0.0)
        self.click('Menu')
        self.click('New game')
        self.start_game()
        self.assertFalse(app.game.jobs)
        self.check_overview('restart')

    def test_rewound_picker_history(self):
        app = self.app
        store = self.module.SaveHistory(app.save_history.directory)
        writer = self.module.Game.new_free_game(seed=74)

        def publish_three(ancestors):
            for _ in range(3):
                ok, message = writer.advance_day()
                self.assertTrue(ok, message)
                ancestors = store.record(writer, ancestors)
            return ancestors

        def check_rows(autos):
            self.assertEqual(self.hud.modal, 'load-game')
            self.assertEqual(tuple(row.path for row in app.load_options), (app.save_path, *autos))

        pinned = publish_three(())
        self.assertTrue(writer.set_salary('improved')[0])
        store.save_manual(writer, pinned)
        manual_state = writer.to_dict()
        self.hud.refresh()
        self.click('Load saved game')
        check_rows(pinned)
        self.click('slot/' + pinned[0].name)

        # Another window advances while the first-launch picker is open.
        latest = publish_three(pinned)
        self.assertTrue(pinned[0].is_file())
        waiting = app.game
        self.click('Load')
        self.assertIs(app.game, waiting)
        self.assertTrue(self.hud.message and not self.hud.message_ok)
        check_rows(latest)
        self.assertNotEqual(app.selected_save, pinned[0])

        self.click('slot/' + app.save_path.name)
        self.click('Load')
        self.assertEqual(app.game.to_dict(), manual_state)
        self.load_dialog()
        check_rows(pinned)
        self.click('slot/' + pinned[1].name)
        self.click('Load')
        self.assertEqual(app.game.to_dict(), self.module.Game.load(pinned[1]).to_dict())
        self.load_dialog()
        check_rows(pinned[1:])

        self.click('Go back')
        self.click('New game')
        self.start_game()
        self.load_dialog()
        check_rows(latest)

    def test_price_terms_and_refit_details_fit(self):
        self.start_game()
        self.module.Game.load(TESTS / 'saves/refit_relaunch.json').save(self.app.save_path)
        self.load_dialog()
        self.click('Load')
        hud = self.hud

        def bounds(containing):
            (node,) = [node for node in hud.layer.findAllMatches('**/+TextNode') if containing in node.node().getText()]
            return node.getTightBounds(hud.layer)

        self.click('nav/inventory')
        self.click('Market trend')
        with self.subTest(panel='Market trend'):
            self.assertLess(bounds('Price forecast · Day 509')[1].x + 4, bounds('€625.00')[0].x)
        self.click('Back')
        self.search_id(386)
        self.click('Negotiate')
        with self.subTest(panel='Delivery terms'):
            self.assertLess(bounds('Terms can change up to signing.')[1].x, hud.panel_x + hud.panel_w - 18)
        self.search_id(380)
        self.click('Engineering')
        with self.subTest(panel='Engineering'):
            self.assertLess(bounds('Cruise speed 11.5 kn')[1].x, hud.panel_x + hud.panel_w - 18)
        self.click('Accounts')
        with self.subTest(panel='Accounts'):
            self.assertLess(bounds('Inspection and vessel moves')[1].x + 4, bounds('€8,610.00')[0].x)

    def test_project_workshop_and_incident_text_fits(self):
        self.start_game()
        self.module.Game.load(TESTS / 'saves/drydock.json').save(self.app.save_path)
        self.load_dialog()
        self.click('Load')
        hud = self.hud

        def bounds(text):
            (node,) = [node for node in hud.layer.findAllMatches('**/+TextNode') if text in node.node().getText()]
            return node.getTightBounds(hud.layer)

        with self.subTest(panel='Materials'):
            hud.open('production', 1)
            low, high = bounds('Measuring speed, maneuverability, and fuel use under way')
            self.assertLess(high.x, hud.panel_x + hud.panel_w - 18)
            bars = [
                node for node in hud.layer.findAllMatches('**/rectangle') if node.getSx() == 397 and node.getSz() == 5
            ]
            self.assertLess(-low.z, max(-node.getZ() for node in bars))
        with self.subTest(panel='Workshops'):
            hud.open('facilities', 4)
            self.assertLess(bounds('QUEU')[1].x + 4, bounds('waiting for space')[0].x)
        with self.subTest(panel='Records'):
            hud.open('impact', 3)
            self.assertLess(bounds('hours lost')[1].x + 4, bounds('Cost €9,000')[0].x)

    def test_notice_clears_worker_card_and_project_badge(self):
        self.start_game()
        hud = self.hud

        def rectangle(width, height):
            (node,) = [
                node
                for node in hud.layer.findAllMatches('**/rectangle')
                if (node.getSx(), node.getSz()) == (width, height)
            ]
            return node.getX(), -node.getZ(), width, height

        self.click('nav/crew')
        self.click('Show crew in yard')
        self.click('Menu')
        self.click('Save game')
        _, top, _, height = rectangle(405, 66)
        with self.subTest(view='worker'):
            self.assertLess(top + height, rectangle(448, 185)[1])

        self.module.Game.load(TESTS / 'saves/storm_engine.json').save(self.app.save_path)
        self.load_dialog()
        self.click('Load')
        hud.open('production', 1)
        self.app.reset_camera()
        hud.open('production', 0)
        self.app._set_camera_view(90, 45, 50)
        self.app.place_camera(0, snap_panel_offset=True)
        (badge,) = hud.yard_status_markers.bounds
        self.click('Menu')
        self.click('Save game')
        self.app.place_camera(0, snap_panel_offset=True)
        with self.subTest(view='project'):
            self.assertEqual(hud.yard_status_markers.bounds, [badge])
            _, (left, top, width, height) = badge
            notice = rectangle(405, 66)
            self.assertFalse(hud.yard_status_markers._intersects(notice, (left, top, width, height + 12)))
            self.assertTrue(hud.over_ui(notice[0] + notice[2] / 2, notice[1] + notice[3] / 2))
            sign = self.app.harbor_scene.berth_occupancy_signs['dock', 0][0]
            self.assertTrue(sign.isHidden())
            self.app._set_camera_view(0, 14, 16)
            self.app.place_camera(0, snap_panel_offset=True)
            self.assertFalse(hud.yard_status_markers.bounds)
            self.assertFalse(sign.isHidden())
            self.app._set_camera_view(90, 45, 50)
            self.app.place_camera(0, snap_panel_offset=True)
            self.assertTrue(sign.isHidden())
            hud.toggle_yard_status_markers()
            self.assertFalse(sign.isHidden())

    def check_overview(self, transition):
        hud = self.hud
        self.assertEqual((hud.modal, hud.tab), ('', ''))
        self.assertFalse(hud.navigation_history or hud.interrupted_view or hud.yard_menu.recent_menus)
        self.assertIsNone(hud.yard_menu.current_project)
        with self.subTest(transition=transition, field='search'):
            self.assertFalse(hud.search.query or hud.yard_menu.search_recent)
        with self.subTest(transition=transition, field='camera'):
            self.assertEqual(self.app.port_lens.getFilmOffset().x, 0.0)
        hud.back()
        self.assertEqual(hud.tab, '')

    def test_contracts_and_first_delivery_agree_on_the_starter(self):
        self.start_game()
        game, menu = self.app.game, self.hud.yard_menu
        initial = game.to_dict()
        intake = [o['id'] for o in game.ordered_offers() if o['expires'] >= game.day]
        starter = game.first_delivery_step()['identity']
        self.assertNotEqual(intake[0], starter)
        self.click('nav/contracts')
        self.assertEqual(menu.current_offer, starter)
        self.assertEqual(menu.visual('contracts'), ('vessel', game._live_offer(starter)['type']))
        labels = [p.node().getText() for p in self.hud.layer.findAllMatches('**/+TextNode')]
        self.assertTrue(any(label.startswith('Suggested first build') for label in labels))
        offers, _ = menu.browser_offers()
        self.assertEqual([o['id'] for o in offers], [starter] + [i for i in intake if i != starter])
        self.click('Next')
        self.assertEqual(menu.current_offer, intake[0])
        self.click('Material list')
        self.click('Back to offer')
        self.assertEqual(menu.current_offer, intake[0])
        self.assertEqual(game.to_dict(), initial)
        menu.toggle_guide_pause(True)
        offers, suggested = menu.browser_offers()
        self.assertIsNone(suggested)
        self.assertEqual([o['id'] for o in offers], intake)

    def test_browse_offers_after_contract_subpages(self):
        self.start_game()
        hud = self.hud
        self.search_id(2)
        self.click('Customers')
        self.click('nav/production')
        origin = hud._current_menu_view()
        self.click('View contracts')
        with self.subTest(origin='Production'):
            self.button('Accept the contract')
            self.assertEqual(hud.yard_menu.current_offer, 2)
        self.click('‹ Back')
        self.assertEqual(hud._current_menu_view(), origin)

        self.search_id(2)
        self.click('Calendar ›')
        search = hud.search
        search.open()
        search.entry.enterText('lawyer')
        search.update()
        lawyer = next(i for i, row in enumerate(search.choices) if row[0] == 'admin-lawyer')
        messenger.send(DGG.B1CLICK + search.rows[lawyer][0].guiId, [None])
        origin = hud._current_menu_view()
        self.click('View offers')
        with self.subTest(origin='Lawyer'):
            self.button('Accept the contract')
            self.assertEqual(hud.yard_menu.current_offer, 2)
        self.assertFalse(self.app.game.jobs)
        self.click('‹ Back')
        self.assertEqual(hud._current_menu_view(), origin)

    def test_inventory_order_shortcuts(self):
        self.start_game()
        hud, game = self.hud, self.app.game
        menu = hud.yard_menu
        self.assertTrue(game.set_stock_threshold('steel', 1000)[0])
        menu.toggle_guide_pause(True)

        self.click('nav/inventory')
        self.click('Market trend')
        self.click('nav/today')
        today = hud._current_menu_view()
        self.click('stock/steel')
        self.assertEqual(menu.material, 'steel')
        self.button('Order · ')
        self.click('‹ Back')
        self.assertEqual(hud._current_menu_view(), today)

        menu.change_section('inventory', 0)
        self.click('Market trend')
        hud.open('administration', 0, admin_pick='logistics')
        self.click('View inventory')
        self.button('Order · ')

        self.click('Market trend')
        hud.open('inventory', 4, stock_automation_pick='steel')
        self.click('Change quantity')
        self.assertEqual(menu.order_quantities['steel'], 50)
        self.assertFalse(game.shipments)
        self.click('Order · ')
        self.assertEqual([(lot['key'], lot['quantity']) for lot in game.shipments], [('steel', 50)])
        self.click('nav/today')
        self.click('stock/steel')
        self.assertEqual(menu.section_positions['inventory'], 3)
        self.assertFalse(menu.stock_alert_edit)

    def test_inventory_order_uses_reviewed_quantity_price_and_arrival(self):
        game = self.module.Game.new_free_game(seed=42)
        service = next(offer['id'] for offer in game.offers if offer['type'] == 'service')
        self.assertTrue(sign_and_place(game, service)[0])
        self.assertTrue(game.set_stock_threshold('aluminium', 1000)[0])
        self.app._install_session(game, (), '')
        hud = self.hud
        hud.open('inventory', 4, stock_automation_pick='aluminium')

        def supplier_button(index=0):
            choices = [widget for widget in hud.widgets if widget.getPythonTag('replay-label') == 'Order']
            self.assertEqual(len(choices), 2)
            return choices[index]

        for change in (lambda: game.set_stock_threshold('aluminium', 2400), game.advance_day):
            reviewed = supplier_button()
            self.assertTrue(change()[0])
            before = game.to_dict()
            messenger.send(DGG.B1CLICK + reviewed.guiId, [None])
            self.assertEqual(game.to_dict(), before)
            self.assertFalse(hud.message_ok)
            self.assertIn('Order details changed', hud.message)
            self.assertEqual(hud.yard_menu.stock_automation_pick, 'aluminium')

        (row,) = game.stock_purchase_plan()
        quote = game.supplier_quote('aluminium', row['quantity'], 'fast')
        cash = game.cash
        order = supplier_button(1)
        duplicate = order['command']
        messenger.send(DGG.B1CLICK + order.guiId, [None])
        (lot,) = game.shipments
        self.assertEqual(
            (lot['quantity'], lot['arrival'], lot['cost'], lot['supplier']),
            (row['quantity'], quote['arrival'], quote['total'], 'fast'),
        )
        self.assertAlmostEqual(cash - game.cash, quote['total'], places=2)
        settled = game.to_dict()
        duplicate()
        self.assertEqual(game.to_dict(), settled)

    def test_manual_inventory_quotes_survive_only_while_terms_match(self):
        self.start_game()
        game, hud = self.app.game, self.hud
        self.click('nav/inventory')
        for split, label in ((False, 'Order · '), (True, 'Place split order')):
            with self.subTest(split=split):
                if split:
                    self.click('Split order')
                widget = self.button(label)
                self.assertTrue(game.advance_day()[0])
                unchanged = game.to_dict()
                messenger.send(DGG.B1CLICK + widget.guiId, [None])
                self.assertEqual(
                    (hud.message_ok, game.cash, game.shipments), (False, unchanged['cash'], unchanged['shipments'])
                )
                self.assertIn('Order details changed', hud.message)
                self.assertEqual(game.to_dict(), unchanged)
                balance, index = game.cash, len(game.shipments)
                self.click(label)
                self.assertTrue(hud.message_ok)
                ordered = game.shipments[index:]
                self.assertEqual(len(ordered), 2 if split else 1)
                self.assertAlmostEqual(balance - game.cash, sum(lot['cost'] for lot in ordered), places=2)

    def test_project_kit_matches_the_order_on_screen(self):
        game = self.module.Game.new_free_game('normal', 2)
        jid = next(o['id'] for o in game.offers if o['type'] == 'wood_launch')
        self.assertTrue(sign_and_place(game, jid)[0])
        self.assertTrue(game.assign_engineer(jid)[0])
        self.assertTrue(game.assign_workers(jid, 3)[0])
        start = game.to_dict()
        for label in ('Order · ', 'Order materials · ', 'Order missing · ', 'Apply'):
            with self.subTest(button=label):
                game = self.module.Game.from_dict(start)
                self.app._install_session(game, (), '')
                menu = self.hud.yard_menu
                menu.open_project_card(jid)
                if label == 'Order missing · ':
                    menu.open_project_materials()
                if label == 'Apply':
                    menu.open_project_decision(jid)
                    (reviewed,) = (
                        w
                        for w in self.hud.widgets
                        if w.getPythonTag('replay-label') == label
                        and w['state'] == DGG.NORMAL
                        and w['command'].args[0].args[0] == game.buy_stage_materials
                    )
                else:
                    reviewed = self.button(label)
                self.assertTrue(game.advance_day()[0])
                unchanged = game.to_dict()
                messenger.send(DGG.B1CLICK + reviewed.guiId, [None])
                self.assertIn('Order details changed', self.hud.message)
                self.assertEqual(game.to_dict(), unchanged)

        menu.open_project_card(jid, 1)
        missing, _ = game.stage_supply(game._job(jid))
        order = game.stage_order_terms(missing)
        cash = game.cash
        repeat = self.button('Order missing · ')['command']
        self.click('Order missing · ')
        self.assertAlmostEqual(cash - game.cash, order['total'], places=2)
        self.assertEqual(
            [(lot['key'], lot['quantity'], lot['cost'], lot['arrival']) for lot in game.shipments],
            [(key, qty, row['total'], row['arrival']) for key, qty, row in order['quotes']],
        )
        ordered = game.to_dict()
        repeat()
        self.assertEqual(game.to_dict(), ordered)
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'kit.json'
            game.save(path)
            self.assertEqual(self.module.Game.load(path).to_dict(), ordered)

    def test_split_order_resume(self):
        self.start_game()
        hud, game = self.hud, self.app.game
        self.click('nav/inventory')
        self.click('Split order')
        # A second purchase consumes the cash after this quote is on screen.
        self.assertTrue(game.buy_material('wood', 56700, supplier='fast')[0])
        before = game.to_dict()
        self.click('Place split order')
        self.assertEqual(game.to_dict(), before)
        self.assertTrue(hud.message and not hud.message_ok)
        self.assertEqual(hud.tab, 'inventory')
        self.click('nav/finance')
        self.click('Loans')
        self.click('Borrow · ')
        cash = game.cash
        self.click('nav/inventory')
        self.click('Place split order')
        self.assertEqual(hud.tab, 'finance')
        self.assertEqual(game.cash, cash - 555.50)
        lots = [(s['supplier'], s['quantity'], s['cost']) for s in game.shipments if s['key'] == 'aluminium']
        self.assertEqual(lots, [('fast', 25, 182.0), ('cheap', 75, 373.50)])
        settled = game.to_dict()
        self.click('nav/inventory')
        self.assertIsNone(hud.yard_menu.split_order_draft, 'A submitted split reopened for purchase')
        self.button('Split order')
        self.assertEqual(game.to_dict(), settled)

    def test_civil_focus_on_existing_offer(self):
        self.start_game()
        yard = self.module.Game.new_free_game(seed=30)
        self.assertTrue(yard.install_cameras()[0])
        for facility in ('guardhouse', 'fence'):
            self.assertTrue(yard.order_naval_security(facility)[0])
        self.assertTrue(yard.set_yard_focus('naval')[0])
        while yard.day < 13:
            if yard.day == 5:
                self.assertTrue(yard.order_naval_security('certificate')[0])
            self.assertTrue(yard.advance_day()[0])
        self.assertTrue(yard.naval_security_status()['active'])
        # Keep a single eligible contract on the board when the yard changes focus.
        yard.offers.clear()
        self.assertTrue(yard._new_offer('navy_patrol_16'))
        self.assertTrue(yard.set_yard_focus('civil')[0])
        yard.save(self.app.save_path)
        self.load_dialog()
        self.click('Load')
        game, menu = self.app.game, self.hud.yard_menu
        (offer,) = game.offers
        self.assertTrue(game.hull_fits(offer['type']))
        self.assertEqual(game.first_delivery_step()['kind'], 'market')
        self.assertFalse(sign_and_place(game, offer['id'])[0])

        menu.open_boat_materials(offer['type'])
        catalogue = self.hud._current_menu_view()
        self.click('Shipbuilding focus')
        self.assertTrue(menu.market_focus_open)
        self.click('Back')
        self.assertEqual(self.hud._current_menu_view(), catalogue)
        menu.open_offer_details(offer['id'])
        self.click('Shipbuilding focus')
        self.assertTrue(menu.market_focus_open)
        self.assertTrue(game.set_yard_focus('hybrid')[0])
        self.click('Back')
        self.button('Accept the contract')

        self.assertTrue(game.toggle_cameras()[0])
        self.hud.refresh()
        self.click('Naval certification')
        self.assertEqual(
            (self.hud.tab, menu.section_positions['facilities']), ('facilities', menu.NAVAL_SECURITY_SECTION)
        )

    def test_utility_bill_after_equipment_changes(self):
        self.start_game()
        game = self.app.game
        self.assertTrue(game.install_cameras()[0])
        self.assertTrue(game.set_air_filter(True)[0])
        self.click('nav/finance')
        self.click('Utilities')

        def check_amounts(label, shift, cumulative):
            captions = self.hud.layer.findAllMatches('**/+TextNode')
            fields = [n for n in captions if n.node().getText() == label]
            self.assertEqual(len(fields), 1, label)
            field = fields[0]
            values = sorted(
                (
                    n
                    for n in captions
                    if n.getX() > field.getX()
                    and abs(n.getZ() - field.getZ()) < 4
                    and n.node().getText().lstrip('−+').startswith('€')
                ),
                key=lambda n: n.getX(),
            )
            self.assertEqual([n.node().getText() for n in values], [shift, cumulative], label)

        check_amounts('Other equipment operation', '€34.00', '€0.00')
        check_amounts('Total utility bill', '€74.95', '€0.00')
        self.click('Advance day')
        self.assertTrue(game.toggle_cameras()[0])
        self.assertTrue(game.set_air_filter(False)[0])
        self.hud.refresh()
        check_amounts('Other equipment operation', '€34.00', '€34.00')
        check_amounts('Total utility bill', '€74.95', '€74.95')
        self.click('Menu')
        self.click('Save game')
        self.click('Advance day')
        check_amounts('Other equipment operation', '€0.00', '€34.00')
        check_amounts('Total utility bill', '€32.15', '€107.10')
        self.load_dialog()
        self.click('Load')
        self.click('nav/finance')
        self.click('Utilities')
        check_amounts('Other equipment operation', '€34.00', '€34.00')
        check_amounts('Total utility bill', '€74.95', '€74.95')

    def test_loan_buttons_match_posted_principal(self):
        self.start_game()
        yard = self.module.Game.new_free_game(seed=42)
        for _ in range(3):
            self.assertTrue(yard.take_loan(90)[0])
        for _ in range(30):
            self.assertTrue(yard.advance_day()[0])
        yard.save(self.app.save_path)

        # Replay borrowing and early repayment from the same first instalment.
        for borrow in (True, False):
            with self.subTest(borrow=borrow):
                self.load_dialog()
                self.click('Load')
                self.click('nav/finance')
                self.click('Loans')
                game = self.app.game
                if borrow:
                    before = game.cash
                    self.click('Borrow · €83,333.32')
                    self.assertEqual(round(game.cash - before, 2), 83333.32)
                    self.assertEqual(game.debt, 270000)
                else:
                    self.click('Repay · €100,000.00')
                    before = game.cash
                    self.click('Repay · €86,666.68')
                    self.assertEqual(round(before - game.cash, 2), 86666.68)
                    self.assertEqual(game.debt, 0)

    def test_loan_buttons_recheck_after_scheduled_installment(self):
        for action, existing, reviewed, current, delta in (
            ('Borrow', 2, '70,000.00', '100,000.00', 100000.00),
            ('Repay', 1, '100,000.00', '66,666.67', -66666.67),
        ):
            with self.subTest(action=action):
                yard = self.module.Game.new_free_game(seed=42)
                for _ in range(existing):
                    self.assertTrue(yard.take_loan(90)[0])
                for _ in range(29):
                    self.assertTrue(yard.advance_day()[0])
                yard.save(self.app.save_path)
                game = self.module.Game.load(self.app.save_path)
                self.app._install_session(game, (), '')
                self.hud.open('finance', 3)
                quoted = self.button(f'{action} · €{reviewed}')
                self.assertTrue(game.advance_day()[0])
                after_installment = game.to_dict()
                messenger.send(DGG.B1CLICK + quoted.guiId, [None])
                self.assertFalse(self.hud.message_ok)
                self.assertIn('Loan details changed', self.hud.message)
                self.assertEqual(game.to_dict(), after_installment)
                self.click(f'{action} · €{current}')
                self.assertTrue(self.hud.message_ok)
                self.assertEqual(round(game.cash - after_installment['cash'], 2), delta)
                self.assertEqual(round(game.debt - after_installment['debt'], 2), delta)

    def test_camera_after_cancelling_the_displayed_project(self):
        self.start_game()
        app, menu = self.app, self.hud.yard_menu

        def cancel_offer(ident):
            self.search_id(ident)
            self.click('Accept the contract')
            self.click('Accounts')
            self.click('Cancel contract')
            self.click('Confirm cancellation')
            self.assertIsNone(app.game._job(ident))
            app.place_camera(0, snap_panel_offset=True)

        overview = app.target_point
        cancel_offer(1)
        with self.subTest(remaining=0):
            self.assertIsNone(menu.current_project)
            self.assertEqual(app.target_point, overview)
            self.assertIsNone(app.dry_focus)

        self.module.Game.load(TESTS / 'saves/drydock.json').save(app.save_path)
        self.load_dialog()
        self.click('Load')
        self.search_id(224)
        app.place_camera(0, snap_panel_offset=True)
        flagship_pose = app.target_point, app.view_span
        cancel_offer(285)
        with self.subTest(remaining=1):
            self.assertEqual(self.hud.yard_menu.current_project, 224)
            self.assertEqual((app.target_point, app.view_span), flagship_pose)
            self.assertIsNone(app.dry_focus)

    def test_project_cancellation(self):
        self.start_game()
        game, hud = self.app.game, self.hud
        begin = self.module.localized_text('menus.contract_details.button.4')
        keep = self.module.localized_text('menus.contract_details.button.1')
        confirm = self.module.localized_text('menus.contract_details.button.2')
        self.search_id(2)
        self.click('Accept the contract')
        self.search_id(1)
        self.click('Negotiate')
        self.click('Larger deposit')
        self.click('Extended deadline')
        self.click('Accept the contract')
        self.click('Accounts')
        signed = game.to_dict()
        self.click(begin)
        captions = [n.node().getText() for n in hud.layer.findAllMatches('**/+TextNode')]
        self.assertIn('€109,881.60', captions)
        self.assertIn('€54,940.80', captions)
        self.assertIn('Confirm cancellation charge of €65,928.96?', captions)
        self.click(keep)
        self.click(begin)
        self.click('‹ Back')
        self.assertEqual(game.to_dict(), signed)
        self.click(begin)

        # A purchase after the quote leaves too little cash to settle it.
        charge = 65_928.96
        unit = game.supplier_quote('wood', 1, 'fast')['unit_price']
        quantity = int((game.cash - charge) / unit) + 1
        self.assertTrue(game.buy_material('wood', quantity, supplier='fast')[0])
        blocked = game.to_dict()
        self.click(confirm)
        self.assertFalse(hud.message_ok)
        self.assertIn('€65,928.96', hud.message)
        self.assertEqual(game.to_dict(), blocked)

        self.assertTrue(game.take_loan()[0])
        cash = game.cash
        retired = DGG.B1CLICK + self.button(confirm).guiId
        self.click(confirm)
        self.assertTrue(hud.message_ok)
        self.assertEqual(round(cash - game.cash, 2), charge)
        self.assertEqual(game.to_dict()['jobs'], [signed['jobs'][0]])
        settled = game.to_dict()
        messenger.send(retired, [None])
        self.assertEqual(game.to_dict(), settled)
        accounts = hud._current_menu_view()
        self.click('‹ Back')
        self.assertNotEqual(hud._current_menu_view(), accounts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if sys.platform.startswith('linux'):
        loadPrcFileData('menu replay', 'load-display p3headlessgl')
    loadPrcFileData(
        'menu replay', 'window-type offscreen\nwin-size 1280 800\nnotify-level error\naudio-library-name null'
    )
    # These menus are read on fixed days from signing, so hulls start on their berths at once;
    # check_first_delivery_guide_3d.py signs through the same menus with the design phase on.
    MenuSession.module = module_without_design(load_game(args.game.resolve()))
    tests = unittest.defaultTestLoader.loadTestsFromTestCase(MenuSession)
    raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(tests).wasSuccessful())
