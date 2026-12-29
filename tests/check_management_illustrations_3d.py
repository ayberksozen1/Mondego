"""Check management artwork in the menus players use, including clickable previews."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from panda3d.core import loadPrcFileData

from check_building_cards_3d import check_paper, sample, screenshot
from check_research_inventory_cards_3d import buttons_at, click_at, click_caption
from verify import TESTS, load_game


def check(app):
    hud, menu = app.hud, app.hud.yard_menu
    draw, draw_icon = hud.art, hud.icon
    shown, symbols = [], []

    def record(x, y, w, h, kind, variant=None):
        shown.append(((kind, variant), (hud.ox + x, hud.oy + y, w, h)))
        return draw(x, y, w, h, kind, variant)

    def icon(key, x, y, color, size=24, **options):
        if options.get('navigation') or (key == hud.tab and y < hud.panel_y + 60 and x > hud.panel_x):
            symbols.append((key, bool(options.get('navigation')), (hud.ox + x - 1, hud.oy + y - 1, size + 2, size + 2)))
        return draw_icon(key, x, y, color, size, **options)

    def preview(art, rect):
        x, y, w, h = rect
        click_at(hud, x + w / 2, y + h / 2)
        assert hud.modal == 'art-detail' and hud.detail_note == art, ('wrong preview', art)
        enlarged, bounds = shown[-1]
        assert enlarged == art and bounds[2] >= 400 and bounds[3] >= 200
        pixels = check_paper(screenshot(app), hud, bounds, art)
        hud.dismiss()
        return tuple(pixels)

    def inspect(*, enlarge=True, targets=None):
        shown.clear()
        symbols.clear()
        hud.refresh()
        header, header_rect = shown[0]
        assert header == menu.visual(hud.tab), (hud.tab, header)
        frame = screenshot(app)
        assert {k for k, nav, rect in symbols if nav} == set(hud.DOCK_TITLES), 'Dock icon missing'
        assert any(k == hud.tab and not nav for k, nav, rect in symbols), 'Heading icon missing'
        for key, _nav, rect in symbols:
            for u, v in ((0, 0), (0, 0.99), (0.99, 0), (0.99, 0.99)):
                assert min(sample(frame, hud, rect, u, v)) == 255, (key, 'tinted icon tile')
        for index, (art, rect) in enumerate(shown):
            if targets is None or art in targets:
                check_paper(frame, hud, rect, art, header=index == 0, white_floor=254)
        if enlarge:
            return preview(header, header_rect)
        return None

    def preview_activity(art):
        shown.clear()
        hud.refresh()
        assert shown[0][0] != art, ('contextual picture replaced', art)
        (rect,) = [rect for current, rect in shown[1:] if current == art]
        preview(art, rect)

    def unique_views(tab, routes):
        signatures = set()
        for section, state in routes:
            hud.open(tab, section, **state)
            pixels = inspect()
            assert pixels not in signatures, (tab, section, state, 'identical illustration')
            signatures.add(pixels)
        return len(signatures)

    with patch.object(hud, 'art', side_effect=record), patch.object(hud, 'icon', side_effect=icon):
        hud.open('facilities', 0)
        inspect(enlarge=False)
        for label, section in (
            ('Growth goals', menu.GROWTH_SECTION),
            ('Construction', menu.FACILITY_CONSTRUCTION_SECTION),
        ):
            click_caption(hud, label)
            assert menu.section_positions['facilities'] == section
            inspect()
            if section == menu.GROWTH_SECTION:
                preview_activity(('facility_art', 'growth-goals'))
            hud.open('facilities', 0)
        hud.open('inventory', menu.INVENTORY_TOOLS_SECTION)
        inspect(enlarge=False)
        click_caption(hud, 'Agreements ›')
        assert menu.section_positions['inventory'] == menu.SUPPLY_AGREEMENTS_SECTION
        inspect()
        preview_activity(('supply_art', 'agreement'))
        hud.open('help', menu.HELP_START_SECTION)
        shortcuts = {('panel_art', 'today'), ('panel_art', 'contracts')}
        inspect(enlarge=False, targets=shortcuts)
        assert shortcuts <= {art for art, rect in shown}, 'Help shortcut illustrated with a different activity'

        for section in range(4):
            hud.open('today', section)
            inspect()
        hud.open('contracts', 0)
        inspect()
        hud.open('contracts', 0, show_customer_data=True)
        inspect()
        hud.open('production', 0, project_list_open=True)
        inspect()
        operations = unique_views(
            'operations',
            [(i, {'show_crane_shift_details': False}) for i in range(4)] + [(0, {'show_crane_shift_details': True})],
        )
        hud.open('operations', 3)
        percentages = [
            label
            for label in hud.layer.findAllMatches('**/+TextNode')
            if label.node().getText().endswith('%') and label.getX() > hud.panel_x
        ]
        assert len(percentages) == 3 and len({label.getX() for label in percentages}) == 1, 'Uneven percentage column'
        controls = []
        for caption in ('Open maintenance center', 'Choose shift'):
            (label,) = (n for n in hud.layer.findAllMatches('**/+TextNode') if n.node().getText() == caption)
            lo, hi = label.getTightBounds(hud.layer)
            (button,) = buttons_at(hud, (lo.x + hi.x) / 2, -(lo.z + hi.z) / 2)
            controls.append((button.getZ(), button['frameSize']))
        assert controls[0] == controls[1], 'Uneven service actions'
        finance = unique_views(
            'finance',
            [(i, {}) for i in range(8)]
            + [
                (menu.INSURANCE_SECTION, {}),
                (0, {'cash_projection_open': True}),
                (3, {'finance_deposit_open': True}),
                (3, {'finance_deposit_open': False, 'finance_loan_schedule_open': True}),
            ],
        )
        return operations, finance


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    parser.add_argument('--size', default='1920x1080', choices=('1920x1080', '2880x1800'))
    parser.add_argument('--renderer', default='gl', choices=('gl', 'baked'))
    args = parser.parse_args()
    driver = (
        'p3tinydisplay'
        if args.renderer == 'baked'
        else ('p3headlessgl' if sys.platform.startswith('linux') else 'pandagl')
    )
    width, height = args.size.split('x')
    loadPrcFileData(
        'management illustrations',
        f'window-type offscreen\nload-display {driver}\n'
        f'win-size {width} {height}\nnotify-level error\naudio-library-name null',
    )
    game = load_game(args.game.resolve())
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = game.ShipyardApp()
        try:
            app._install_session(game.Game.load(TESTS / 'saves' / 'refit_relaunch.json'), (), '')
            saved = app.game.to_dict()
            operations, finance = check(app)
            assert app.game.to_dict() == saved, 'Reviewing the artwork changed the campaign'
        finally:
            app.destroy()
    print(
        f'PASS {args.renderer} {args.size}: Facilities, agreements, Today, Contracts, Production, '
        f'{operations} distinct Operations and {finance} Finance previews'
    )
