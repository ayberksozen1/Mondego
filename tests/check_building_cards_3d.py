"""Render facility cards and their upgrade tiers on the game's normal and software renderers."""

import argparse
import subprocess
import sys
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from direct.gui import DirectGuiGlobals as DGG
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import PNMImage, loadPrcFileData

from verify import TESTS, load_game


def building_groups(menu):
    from yard_sim.catalogs.facilities import BUILDINGS, SUPPORT_BUILDINGS
    from yard_sim.catalogs.safety import BREAKWATER_LEVELS, NAVAL_SECURITY_REQUIREMENTS
    from yard_sim.catalogs.sustainability import GREEN_INSTALLATIONS
    from yard_sim.catalogs.waste import WASTE_RECYCLING_TIERS, WASTE_STATION_TIERS
    from yard_sim.catalogs.workshops import SHOP_TYPES

    for key, spec in BUILDINGS.items():
        yield [('building', (key, level)) for level in range(spec['max_level'] + 1)]
    for key in SHOP_TYPES:
        yield [('workshop_art', (key, level)) for level in (1, 2, 3)]
    for key, spec in SUPPORT_BUILDINGS.items():
        levels = range(1, len(spec['levels']) + 1)
        if key == 'research':
            yield [('facility_art', f'research-{level}') for level in levels]
        else:
            yield [menu.support_art(key, level) for level in levels]
    yield [('facility_art', f'waste-station-{n + 1}') for n in range(len(WASTE_STATION_TIERS))]
    yield [('facility_art', f'recycling-{n}') for n in range(1, len(WASTE_RECYCLING_TIERS))]
    yield [('lighthouse', level) for level in range(4)]
    yield [menu.breakwater_art(level) for level in BREAKWATER_LEVELS]
    yield [('v13dock', index) for index in range(4)]
    yield [('panel_art', 'capacity')]
    yield [('green_installation', key) for key in GREEN_INSTALLATIONS]
    yield [('facility_art', key) for key in (*menu.CAPACITY_ART.values(), 'drydock', 'charging', 'security-campus')]
    yield [('facility_art', key) for key in NAVAL_SECURITY_REQUIREMENTS]


def screenshot(app):
    app.graphicsEngine.renderFrame()
    app.graphicsEngine.renderFrame()
    frame = PNMImage()
    assert app.win.getScreenshot(frame)
    return frame


def sample(frame, hud, rect, u, v):
    x, y, width, height = rect
    sx, sy = frame.getXSize() / hud.w, frame.getYSize() / hud.h
    return tuple(frame.getXelVal(int((x + width * u) * sx), int((y + height * v) * sy)))


def check_paper(frame, hud, rect, art, *, header=False, white_floor=255):
    for u in (0.04, 0.96):
        for v in (0.04, 0.96):
            if header and u > 0.8 and v > 0.5:
                continue  # The preview has an intentional + button in the lower right.
            rgb = sample(frame, hud, rect, u, v)
            assert min(rgb) >= white_floor, (art, 'tinted corner', (u, v), rgb)
    # Detect opaque rectangles inside the outer white margins. Sample all four sides
    # of the composition as well as an area large enough to hold a small building.
    inner_corners = [
        sample(frame, hud, rect, u, v)
        for u in (0.09, 0.91)
        for v in (0.12, 0.88)
        if not (header and u > 0.8 and v > 0.5)
    ]
    # A gantry or long roof may reach one of these interior sample points.
    assert sum(min(rgb) >= 239 for rgb in inner_corners) >= 2, (art, 'backdrop behind model', inner_corners)
    pixels = [sample(frame, hud, rect, (x + 0.5) / 40, (y + 0.5) / 28) for y in range(28) for x in range(40)]
    ink = sum(min(rgb) < 201 for rgb in pixels)
    assert ink >= 38, (art, 'faint or missing silhouette', ink, len(pixels))
    return pixels


def check_sheet(app):
    h = app.hud
    groups = list(building_groups(h.yard_menu))
    all_cards = [item for group in groups for item in group]
    references = [
        ('admin_role', 'public_relations'),
        ('vessel_catalogue', 'service'),
        ('panel_art', 'cash-flow'),
        ('panel_art', 'production'),
    ]
    controls = [('route', None), ('facility_art', 'certificate')]
    art_choices = all_cards + references + controls
    fingerprints = []
    previous_layer, (ox, oy) = h.layer, (h.ox, h.oy)
    previous_layer.hide()
    h.layer = h.base.attachNewNode('Facility card test')
    h.ox = h.oy = 0
    try:
        # Draw contact sheets at the size and aspect used by two-column directory cards.
        for start in range(0, len(art_choices), 24):
            h.layer.getChildren().detach()
            chunk = art_choices[start : start + 24]
            rects = [(24 + (i % 6) * 150, 25 + (i // 6) * 104, 130, 84) for i in range(len(chunk))]
            for art, rect in zip(chunk, rects):
                h.art(*rect, *art)
            frame = screenshot(app)
            for art, rect in zip(chunk, rects):
                if art in controls:
                    color = sample(frame, h, rect, 0.02, 0.02)
                    assert max(color) < 200, (art, 'unrelated artwork recolored', color)
                elif art in references:
                    # These menus share the white surface used for facility illustrations.
                    for u in (0.04, 0.96):
                        assert sample(frame, h, rect, u, 0.04) == (255, 255, 255), (art, 'reference paper')
                else:
                    fingerprints.append(check_paper(frame, h, rect, art))
        first = 0
        for group in groups:
            samples = fingerprints[first : first + len(group)]
            for i, j in combinations(range(len(group)), 2):
                change = sum(max(abs(x - y) for x, y in zip(a, b)) > 18 for a, b in zip(samples[i], samples[j]))
                assert change >= 12, ('visually indistinguishable cards', group[i], group[j], change)
            first += len(group)
    finally:
        h.layer.removeNode()
        h.layer, h.ox, h.oy = previous_layer, ox, oy
        h.layer.show()
        h.refresh()
    return len(all_cards)


def check_real_menus(app):
    h, menu = app.hud, app.hud.yard_menu
    draw = h.art
    rects = {}

    def record(x, y, w, height, kind, variant=None):
        art = (kind, variant)
        rects.setdefault(art, []).append((x + h.ox, y + h.oy, w, height))
        return draw(x, y, w, height, kind, variant)

    def verify_selected(art):
        assert menu.visual(h.tab) == art and art in rects, (h.tab, art, rects.keys())
        header = rects[art][0]
        check_paper(screenshot(app), h, header, art, header=True)
        x, y, w, height = header
        buttons = []
        for widget in h.widgets:
            if widget['state'] == DGG.NORMAL and not widget.isHidden():
                left, right, bottom, top = widget['frameSize']
                dx, dz = x + w / 2 - widget.getX(), -y - height / 2 - widget.getZ()
                if left <= dx <= right and bottom <= dz <= top:
                    buttons.append(widget)
        assert len(buttons) == 1, (art, 'covered preview')
        rects.clear()
        messenger.send(DGG.B1CLICK + buttons[0].guiId, [None])
        assert h.modal == 'art-detail' and h.detail_note == art
        preview = max(rects[art], key=lambda rect: rect[2] * rect[3])
        assert preview[2] >= 400 and preview[3] >= 200
        check_paper(screenshot(app), h, preview, art)
        h.dismiss()
        rects.clear()

    with patch.object(h, 'art', side_effect=record):
        selection = 'workshop'
        h.open('facilities', menu.FACILITY_BUILDINGS_SECTION, selected_building=selection)
        verify_selected(('building', (selection, app.game.buildings[selection])))
        menu.open_workshop('painting')
        verify_selected(('workshop_art', ('painting', app.game.shop_levels['painting'])))
        h.open('facilities', 6, support_choice='clinic', charging_panel_open=False)
        verify_selected(menu.support_art('clinic', 1))
        h.open('facilities', 3, green_choice='wind')
        verify_selected(('green_installation', 'wind'))
        menu.open_yard_security()
        verify_selected(('facility_art', 'security-campus'))
        menu.open_lighthouse()
        verify_selected(('lighthouse', app.game.lighthouse_style))
        h.open('help', 2)
        research = ('facility_art', f'research-{max(1, app.game.research_level)}')
        check_paper(screenshot(app), h, rects[research][0], research)
        h.open_waste_station()
        station = ('facility_art', f'waste-station-{app.game.waste_station_level}')
        recycling = ('facility_art', f'recycling-{max(1, app.game.waste_recycling_level)}')
        frame = screenshot(app)
        for art in (station, recycling):
            check_paper(frame, h, rects[art][-1], art)
        verify_selected(station)


def run(module, renderer):
    driver = (
        'p3tinydisplay' if renderer == 'baked' else ('p3headlessgl' if sys.platform.startswith('linux') else 'pandagl')
    )
    loadPrcFileData(
        'building cards',
        f'load-display {driver}\nwindow-type offscreen\nwin-size 1920 1080\n'
        'notify-level error\naudio-library-name null',
    )
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = module.ShipyardApp()
        try:
            app._install_session(module.Game.new_free_game(seed=12), (), '')
            saved = app.game.to_dict()
            check_real_menus(app)
            count = check_sheet(app)
            assert app.game.to_dict() == saved, 'Opening a building picture changed the campaign'
        finally:
            app.destroy()
    print(
        f'PASS {renderer}: {count} facility variants, white thumbnails and enlarged previews, distinct upgrades and nonbuilding controls'
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    parser.add_argument('--renderer', choices=('gl', 'baked'))
    args = parser.parse_args()
    if args.renderer:
        run(load_game(args.game.resolve()), args.renderer)
    else:
        for renderer in ('gl', 'baked'):
            subprocess.run(
                [sys.executable, '-B', __file__, '--game', str(args.game.resolve()), '--renderer', renderer], check=True
            )
