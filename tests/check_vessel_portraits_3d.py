"""Render every vessel card through the HUD and check its studio field and silhouette."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from panda3d.core import PNMImage, loadPrcFileData

from verify import TESTS, load_game


def check_catalogue_rows(module, app):
    """Sample the label half of actual scrollable rows and material-stage headings."""
    app._install_session(module.Game.new_free_game(), (), '')
    hud, menu = app.hud, app.hud.yard_menu
    hud.modal = ''
    hud.open('help', menu.BOAT_CATALOG_SECTION, boat_catalog_pick=None)

    def verify_view(points, fuel_label):
        app.graphicsEngine.renderFrame()
        app.graphicsEngine.renderFrame()
        shot = PNMImage()
        assert app.win.getScreenshot(shot)
        for x, y in points:
            rgb = shot.getXelVal(int(x * shot.getXSize() / hud.w), int(y * shot.getYSize() / hud.h))
            assert tuple(rgb) == (255, 255, 255), (fuel_label, x, y, tuple(rgb))
        captions = [n.node() for n in hud.layer.findAllMatches('**/+TextNode') if fuel_label in n.node().getText()]
        assert captions, fuel_label
        for caption in captions:
            # Standard 4.5:1 text contrast on white for the propulsion labels.
            rgb = tuple(caption.getTextColor())[:3]
            linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
            assert sum(v * w for v, w in zip(linear, (0.2126, 0.7152, 0.0722))) <= 0.1834, fuel_label

    for fuel in ('gasoline', 'electric'):
        menu.select_boat_catalog_filter(fuel)
        menu.scroll_boat_catalog(menu.BOAT_CATALOG_ROW)
        assert menu.boat_catalog_offset > 0
        key = menu.boat_catalogue_keys()[int(menu.boat_catalog_offset) // menu.BOAT_CATALOG_ROW + 1]
        rects = []
        draw = hud.art

        def locate(x, y, width, height, kind, variant=None):
            if kind == 'vessel_catalogue' and variant == key:
                rects.append((x + hud.ox, y + hud.oy))
            return draw(x, y, width, height, kind, variant)

        category = menu.boat_catalogue_category(fuel)
        with patch.object(hud, 'art', side_effect=locate):
            hud.refresh()
            x, y = rects[-1]
            verify_view([(x + 395, y + 6), (x + 395, y + 62)], category)
            menu.open_boat_materials(key)
            x, y = rects[-1]
            verify_view([(x + 425, y + 5), (x + 425, y + 133), (x + 304, y + 150)], category)
            hud.back()
            assert menu.boat_catalog_pick is None and menu.boat_catalog_filter == fuel
    print('PASS gasoline and electric catalogue rows, readable fuel labels, material headings and Back')


def check(module, app):
    hud = app.hud
    hud.layer.hide()
    hud.layer = hud.base.attachNewNode('Vessel portrait contact sheet')
    hud.ox = hud.oy = 0
    vessels = list(module.BOAT_TYPES)
    images = []
    cols = 9
    for i, key in enumerate(vessels):
        # The catalogue has a different presentation path from offers and active projects.
        for kind in ('vessel_catalogue', 'contracts', 'production', 'boat'):
            assert hud.art_gallery._atlas_variant_key(kind, key)[1] == f'vessel-{key}', (kind, key)
        x, y = 12 + i % cols * 131, 12 + i // cols * 80
        hud.art(x, y, 124, 72, 'vessel_catalogue', key)
        images.append((x, y, key))

    control = (12, 12 + ((len(vessels) + cols - 1) // cols) * 80)
    hud.art(*control, 124, 48, 'route')
    app.graphicsEngine.renderFrame()
    app.graphicsEngine.renderFrame()
    shot = PNMImage()
    assert app.win.getScreenshot(shot)
    sx, sy = shot.getXSize() / hud.w, shot.getYSize() / hud.h

    def pixel(x, y):
        return shot.getXelVal(int(x * sx), int(y * sy))

    for x, y, key in images:
        for i, j in ((2, 2), (121, 2), (2, 69), (121, 69)):
            assert tuple(pixel(x + i, y + j)) == (255, 255, 255), (key, 'backdrop')
        ink = [(i, j) for j in range(1, 72, 2) for i in range(1, 124, 2) if min(pixel(x + i, y + j)) < 195]
        assert len(ink) >= 25, (key, 'silhouette lost against white')
        left, top = map(min, zip(*ink))
        right, bottom = map(max, zip(*ink))
        assert left >= 3 and top >= 3 and right <= 121 and bottom <= 69, (key, 'clipped silhouette')
    assert min(pixel(control[0] + 2, control[1] + 2)) < 200, 'Route map lost its own backdrop'
    print(f'PASS {len(vessels)} vessel portraits, white backdrops, safe margins and route-map control')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    loadPrcFileData(
        '',
        'load-display p3headlessgl\nwindow-type offscreen\nwin-size 1920 1080\n'
        'audio-library-name null\nnotify-level error',
    )
    module = load_game(args.game.resolve())
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = module.ShipyardApp()
        try:
            check_catalogue_rows(module, app)
            check(module, app)
        finally:
            app.destroy()
