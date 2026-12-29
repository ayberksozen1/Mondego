"""Check the real research catalogue, inventory routes and full-size card previews."""

import argparse
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from direct.gui import DirectGuiGlobals as DGG
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import loadPrcFileData

from check_building_cards_3d import check_paper, screenshot
from verify import TESTS, load_game


def buttons_at(hud, x, y):
    hits = []
    for widget in hud.widgets:
        if widget['state'] == DGG.NORMAL and not widget.isHidden():
            left, right, bottom, top = widget['frameSize']
            if left <= x - widget.getX() <= right and bottom <= -y - widget.getZ() <= top:
                hits.append(widget)
    return hits


def click_at(hud, x, y):
    (widget,) = buttons_at(hud, x, y)
    messenger.send(DGG.B1CLICK + widget.guiId, [None])


def click_caption(hud, text):
    labels = [n for n in hud.layer.findAllMatches('**/+TextNode') if n.node().getText() == text]
    assert len(labels) == 1, ('caption not uniquely visible', text, hud.tab, len(labels))
    (label,) = labels
    low, high = label.getTightBounds(hud.layer)
    click_at(hud, (low.x + high.x) / 2, -(low.z + high.z) / 2)


def pick_product(hud, cards, key, full_name, *, use_label):
    """Find the product's thumbnail in a clickable tile and verify the adjoining label fits."""
    for (kind, item), (x, y, w, h) in cards:
        if (kind, item) != ('material', key):
            continue
        image_point = x + w / 2, y + h / 2
        for button in buttons_at(hud, *image_point):
            left, right, bottom, top = button['frameSize']
            left, right = button.getX() + left, button.getX() + right
            lower, upper = button.getZ() + bottom, button.getZ() + top
            for label in hud.layer.findAllMatches('**/+TextNode'):
                low, high = label.getTightBounds(hud.layer)
                if not (left <= low.x and high.x <= right and lower <= low.z and high.z <= upper):
                    continue
                label_point = (low.x + high.x) / 2, -(low.z + high.z) / 2
                caption = ' '.join(label.node().getText().split())
                if caption != full_name:
                    continue
                hint = hud._button_help_at(label_point)
                assert hint and full_name in hint[4], ('product name missing from tooltip', key)
                assert low.x >= x + w - 1, ('label overlaps portrait', key, low, x + w)
                assert buttons_at(hud, *label_point) == [button], ('label is obscured', key)
                click_at(hud, *(label_point if use_label else image_point))
                return
    raise AssertionError(('missing illustrated product choice or full name', key, full_name))


def check_views(app):
    from yard_sim.catalogs.facilities import RESEARCH_TECHNOLOGIES
    from yard_sim.catalogs.materials import ENGINE_MODELS, GENERATOR_MODELS, RESOURCE_INFO
    from yard_sim.catalogs.suppliers import SUPPLY_AGREEMENT_LOT_SIZES

    h, menu = app.hud, app.hud.yard_menu
    draw = h.art
    cards = []
    signatures = {}

    def record(x, y, width, height, kind, variant=None):
        cards.append(((kind, variant), (h.ox + x, h.oy + y, width, height)))
        return draw(x, y, width, height, kind, variant)

    def verify_view(expected=None, *, preview=False, selected_only=False):
        cards.clear()
        h.refresh()
        art = menu.visual(h.tab)
        assert cards and cards[0][0] == art, ('missing header', h.tab, art, cards)
        if expected is not None:
            assert art == expected, ('selection ignored', expected, art)
        frame = screenshot(app)
        for i, (key, rect) in enumerate(cards):
            if selected_only and key != art:
                continue
            plus_badge = i == 0 or (key[0] == 'research_tech' and rect[2] == 438)
            # Tiny filtered silhouettes can meet a corner sample by a single gray level.
            check_paper(frame, h, rect, key, header=plus_badge, white_floor=254)
        if preview:
            header_rect = cards[0][1]
            cards.clear()
            x, y, w, height = header_rect
            click_at(h, x + w / 2, y + height / 2)
            assert h.modal == 'art-detail' and h.detail_note == art, ('preview button', art)
            key, rect = cards[-1]
            assert key == art and rect[2] >= 400 and rect[3] >= 200, ('small preview', key, rect)
            signature = tuple(check_paper(screenshot(app), h, rect, art))
            if art[0] in ('material', 'research_tech'):
                assert signature not in signatures or signatures[signature] == art, (
                    'identical illustration',
                    art,
                    signatures.get(signature),
                )
                signatures[signature] = art
            h.dismiss()
        return art

    with patch.object(h, 'art', side_effect=record):
        menu.open_research_program()
        seen = set()
        for start in range(0, len(RESEARCH_TECHNOLOGIES), menu.RESEARCH_CATALOGUE_ROWS):
            menu.set_research_catalogue_offset(start * menu.RESEARCH_CATALOGUE_ROW)
            verify_view()
            seen.update(key for (kind, key), rect in cards if kind == 'research_tech')
        assert seen == set(RESEARCH_TECHNOLOGIES), ('technology catalogue pages', seen)
        for topic in (*RESEARCH_TECHNOLOGIES, 'supercomputer'):
            if topic == 'supercomputer':
                menu.open_research_computer()
            else:
                menu.open_research_topic(topic)
            verify_view(('research_tech', topic), preview=True)
        menu.open_research_topic('flow_analysis')
        menu.open_research_estimate('flow_analysis')
        verify_view(('research_tech', 'flow_analysis'))

        h.open('inventory', 0)
        groups = {
            'Materials': sorted(set(RESOURCE_INFO) - ENGINE_MODELS.keys() - GENERATOR_MODELS.keys()),
            'Generators': GENERATOR_MODELS,
        }
        for fuel in ('diesel', 'electric', 'gasoline'):
            groups[fuel.capitalize()] = [key for key, model in ENGINE_MODELS.items() if model['fuel'] == fuel]
        for label, keys in groups.items():
            if label == 'Diesel':
                click_caption(h, 'Engines')
            click_caption(h, label)
            for i, resource in enumerate(keys):
                cards.clear()
                h.refresh()
                pick_product(h, cards, resource, RESOURCE_INFO[resource]['label'], use_label=i % 2 == 1)
                verify_view(('material', resource), preview=True)
                quote = app.game.supplier_quote(resource, menu.order_quantities[resource])
                price = 'Order · ' + menu.format_euros(quote['total'], 2)
                assert any(n.node().getText() == price for n in h.layer.findAllMatches('**/+TextNode')), resource
        for section in (1, 2, 3, 4, 5, menu.INVENTORY_TOOLS_SECTION, menu.SUPPLY_AGREEMENTS_SECTION):
            h.open('inventory', section)
            verify_view(preview=True)
            if section in (1, 3):
                assert any(key[0] == 'material' for key, rect in cards), ('missing stock row', section)
        h.open('inventory', 1, show_receipts=True)
        verify_view()
        assert any(key[0] == 'material' for key, rect in cards), 'missing receipt row'
        h.open('inventory', 2, supplier_history_pick='fast')
        verify_view()
        h.open('inventory', menu.SUPPLY_AGREEMENTS_SECTION)
        for i, resource in enumerate(SUPPLY_AGREEMENT_LOT_SIZES):
            cards.clear()
            h.refresh()
            pick_product(h, cards, resource, RESOURCE_INFO[resource]['label'], use_label=i % 2 == 1)
            assert menu.agreement_material == resource
        menu.open_stock_alert('aluminium')
        verify_view()
        pick_product(h, cards, 'fittings', RESOURCE_INFO['fittings']['label'], use_label=True)
        assert menu.stock_alert_edit and menu.material == 'fittings'
        h.open('inventory', 0, material='steel', material_market_open=True)
        verify_view()
        menu.open_split_order('steel', 12)
        verify_view()
        h.open('upgrade', selected_upgrade='procurement')
        verify_view(preview=True, selected_only=True)
    return len(RESEARCH_TECHNOLOGIES), len(RESOURCE_INFO)


def run(args):
    driver = (
        'p3tinydisplay'
        if args.renderer == 'baked'
        else ('p3headlessgl' if sys.platform.startswith('linux') else 'pandagl')
    )
    width, height = args.size.split('x')
    loadPrcFileData(
        'research and inventory cards',
        f'window-type offscreen\nload-display {driver}\n'
        f'win-size {width} {height}\nnotify-level error\naudio-library-name null',
    )
    game = load_game(args.game.resolve())
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = game.ShipyardApp()
        try:
            campaign = game.Game.load(TESTS / 'saves' / 'refit_relaunch.json')
            assert campaign.buy_material('wood', 4, supplier='fast')[0]
            assert campaign.set_stock_threshold('steel', 100000)[0]
            app._install_session(campaign, (), '')
            saved = app.game.to_dict()
            topics, items = check_views(app)
            assert app.game.to_dict() == saved, 'Reviewing the catalogue changed the campaign'
            hud, menu = app.hud, app.hud.yard_menu
            hud.open('inventory', 0, material='steel', split_order_draft=None, material_market_open=False)
            qty = menu.order_quantities['steel']
            quote = campaign.supplier_quote('steel', qty)
            balance, lots = campaign.cash, len(campaign.shipments)
            click_caption(hud, 'Order · ' + menu.format_euros(quote['total'], 2))
            assert len(campaign.shipments) == lots + 1 and campaign.shipments[-1]['key'] == 'steel'
            assert campaign.shipments[-1]['quantity'] == qty and round(balance - campaign.cash, 2) == quote['total']
        finally:
            app.destroy()
    print(
        f'PASS {args.renderer} {args.size}: {topics} research topics, supercomputer, {items} resources, '
        'suppliers, inventory tools, catalogue pages and enlarged previews'
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    parser.add_argument('--size', default='1920x1080', choices=('1920x1080', '2880x1800'))
    parser.add_argument('--renderer', choices=('gl', 'baked'))
    args = parser.parse_args()
    if args.renderer:
        run(args)
    else:
        for renderer in ('gl', 'baked'):
            subprocess.run(
                [
                    sys.executable,
                    '-B',
                    __file__,
                    '--game',
                    str(args.game.resolve()),
                    '--size',
                    args.size,
                    '--renderer',
                    renderer,
                ],
                check=True,
            )
