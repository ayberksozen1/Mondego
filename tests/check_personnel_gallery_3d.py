"""Check personnel portraits at their real roster, specialty and gallery entry points."""

import argparse
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from direct.gui import DirectGuiGlobals as DGG
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import PNMImage, loadPrcFileData

from verify import TESTS, load_game


def portrait_choices():
    from yard_sim.catalogs.management import ADMIN_ROLES
    from yard_sim.catalogs.trades import ROLES, TRIAL_CREW_ROLES
    from yard_sim.catalogs.workshops import CAREER_TIERS, PROJECT_SPECIALIST_ROLES

    for role, spec in ADMIN_ROLES.items():
        yield spec['art'], 'admin-role-' + role
    for role in (*ROLES, 'naval_engineer', 'research_engineer', 'safety', 'guard'):
        yield ('technical_role', role), 'technical-role-' + role
    for role in PROJECT_SPECIALIST_ROLES:
        yield ('project_specialist', role), 'project-specialist-' + role
    for role in TRIAL_CREW_ROLES:
        yield ('sea_crew', role), 'sea-crew-' + role
    for role in ROLES:
        for tier in CAREER_TIERS:
            yield ('career', (role, tier)), f'career-{role}-{tier}'
    for variant in ('hiring', 'engineer', 'safety_training', *(f'training-{role}' for role in ROLES)):
        yield ('crew_activity', variant), f'crew-{variant}'


def check_portrait_cells(gallery):
    from yard_sim.ui.artwork import _GALLERY_REGIONS

    decoded, thumbnails = {}, {}
    for art, key in portrait_choices():
        assert gallery._atlas_variant_key(*art) == ('crew_portrait', key), (art, 'Wrong portrait')
        sheet, (left, top, width, height) = _GALLERY_REGIONS[key]
        if sheet not in decoded:
            texture, w, h = gallery._load_scene_art(sheet)
            assert all(n > 0 and (n & (n - 1)) == 0 for n in (w, h)), (sheet, 'Power-of-two texture required')
            image = PNMImage()
            assert texture.store(image) and image.hasAlpha()
            decoded[sheet] = image
        image = decoded[sheet]
        assert 0 <= left < left + width <= image.getXSize() and 0 <= top < top + height <= image.getYSize()
        # Sample each source at a typical hiring-list height. The upper and lower
        # halves must both still contain visible foreground on the transparent card.
        samples = []
        for y in range(32):
            for x in range(32):
                point = left + int((x + 0.5) * width / 32), top + int((y + 0.5) * height / 32)
                rgba = image.getXelA(*point)
                samples.append(bytes(round(255 * c) for c in rgba) if rgba[3] > 0.45 else b'')
        assert all(sum(bool(pixel) for pixel in half) > 30 for half in (samples[:512], samples[512:])), key
        assert samples.count(b'') > 50, (key, 'Lost transparent portrait margins')
        fingerprint = tuple(samples)
        assert fingerprint not in thumbnails, (key, 'Repeated portrait', thumbnails.get(fingerprint))
        thumbnails[fingerprint] = key
    return len(thumbnails)


def check_visible_card(app, card, *, white):
    """Compare just the live card, including its composited paper, at screen resolution."""
    hud = app.hud

    def frame():
        app.graphicsEngine.renderFrame()
        app.graphicsEngine.renderFrame()
        texture = app.win.getScreenshot()
        width, height = texture.getXSize(), texture.getYSize()
        rgb = bytes(texture.getRamImageAs('RGB'))

        def pixel(u, v):
            x = int((card.getX() + u * card.getSx()) * width / hud.w)
            y = int((-card.getZ() + v * card.getSz()) * height / hud.h)
            assert 0 <= x < width and 0 <= y < height, (card.getName(), x, y)
            offset = 3 * ((height - 1 - y) * width + x)
            return rgb[offset : offset + 3]

        corners = [pixel(u, v) for u in (0.05, 0.95) for v in (0.05, 0.71)]
        grid = [pixel((x + 0.5) / 28, (y + 0.5) / 28) for y in range(28) for x in range(28)]
        return corners, grid

    card.hide()
    try:
        paper, blank = frame()
    finally:
        card.show()
    margins, ink = frame()
    if white:
        assert all(color == b'\xff\xff\xff' for color in paper), (
            card.getName(),
            'Tinted paper',
            list(map(tuple, paper)),
        )
        # A pre-painted atlas background can still obscure the white panel.
        assert margins.count(b'\xff\xff\xff') >= 2, (
            card.getName(),
            'Tinted portrait margins',
            list(map(tuple, margins)),
        )
    changed = sum(any(abs(a - b) > 10 for a, b in zip(before, after)) for before, after in zip(blank, ink))
    assert changed >= 10, (card.getName(), 'No visible portrait ink', changed)


def check_menus(app):
    from yard_sim.catalogs.management import ADMIN_ROLES
    from yard_sim.catalogs.trades import ROLES, TRIAL_CREW_ROLES
    from yard_sim.catalogs.workshops import CAREER_TIERS, PROJECT_SPECIALIST_ROLES

    h, menu = app.hud, app.hud.yard_menu

    def displayed(key, *, pixels=False, white=True):
        cards = h.layer.findAllMatches('**/Illustration ' + key)
        cards = [path for path in cards if not path.isHidden() and path.hasTexture()]
        assert cards, (h.tab, h.modal, key)
        card = max(cards, key=lambda p: p.getSx() * p.getSz())
        if pixels:
            check_visible_card(app, card, white=white)
        return card

    h.open('crew', 0)
    for role in ROLES:
        displayed('technical-role-' + role, pixels=role == 'hull')
    displayed('crew-hiring', pixels=True)
    for role in ROLES:
        menu.open_crew_trade(role)
        displayed('crew-training-' + role, pixels=role == 'electrical')
        for tier in CAREER_TIERS:
            displayed(f'career-{role}-{tier}', pixels=(role, tier) == ('hull', 'senior'))
    menu.open_crew_trade('electrical')
    h.open('help', 3)
    displayed('technical-role-electrical')
    menu.open_yard_menu('crew', 4)
    displayed('technical-role-electrical')
    menu.open_project_roster()
    displayed('panel-engineering', pixels=True, white=False)
    for role in PROJECT_SPECIALIST_ROLES:
        displayed('project-specialist-' + role, pixels=role == 'mechanical')
    for role in PROJECT_SPECIALIST_ROLES:
        menu.open_project_specialists(role=role)
        displayed('project-specialist-' + role)
    for section, role in enumerate(('safety', 'guard')):
        h.open('security', section)
        displayed('technical-role-' + role, pixels=True)
        if role == 'guard':
            displayed('safety', pixels=True, white=False)
        else:
            displayed('crew-safety_training', pixels=True)
    for role in ADMIN_ROLES:
        h.open('administration', 0, admin_pick=role)
        displayed('admin-role-' + role, pixels=role in ('lawyer', 'ceo', 'public_relations'))
    h.open('administration', 1, authority_pick='operations_manager')
    assert menu.visual('administration') == ('admin_role', 'operations_manager')
    h.open('administration', 2)
    assert menu.visual('administration') == ('admin_role', 'ceo')
    menu.open_trial_crew()
    for role in TRIAL_CREW_ROLES:
        displayed('sea-crew-' + role, pixels=role == 'diver')
    # The art-detail modal draws the selected asset above the still-present list.
    for art, key in (
        (('admin_role', 'nurse'), 'admin-role-nurse'),
        (('project_specialist', 'interior'), 'project-specialist-interior'),
        (('career', ('electrical', 'graduate')), 'career-electrical-graduate'),
        (('sea_crew', 'captain'), 'sea-crew-captain'),
    ):
        h.enlarge(*art)
        displayed(key, pixels=True)
        h.dismiss()
    menu.open_crew_trade('electrical')
    preview = displayed('crew-training-electrical')
    center_x = preview.getX() + preview.getSx() / 2
    center_y = -preview.getZ() + preview.getSz() / 2
    buttons = []
    for widget in h.widgets:
        if widget['state'] == DGG.NORMAL and not widget.isHidden():
            left, right, bottom, top = widget['frameSize']
            dx, dz = center_x - widget.getX(), -center_y - widget.getZ()
            if left <= dx <= right and bottom <= dz <= top:
                buttons.append(widget)
    assert len(buttons) == 1, ('Training preview missing or covered', len(buttons))
    messenger.send(DGG.B1CLICK + buttons[0].guiId, [None])
    assert h.detail_note == ('crew_activity', 'training-electrical')
    displayed('crew-training-electrical', pixels=True)
    title = f'{ROLES["electrical"]["label"]} training'
    assert any(path.node().getText() == title for path in h.layer.findAllMatches('**/+TextNode')), title
    h.dismiss()
    app.follow_worker()
    card = h.layer.find('**/Crew portrait')
    assert not card.isEmpty() and not card.isHidden(), 'Followed worker portrait missing'
    check_visible_card(app, card, white=True)


def check_claimant_portrait(app, module):
    game = module.Game.new_free_game(seed=5)
    assert game.hire_project_specialist('interior')[0]
    assert game.dismiss_project_specialist('interior')[0]
    app._install_session(game, (), '')
    h, menu = app.hud, app.hud.yard_menu
    menu.open_labor_cases()
    assert h.layer.findAllMatches('**/Illustration project-specialist-interior'), (
        'Incorrect portrait in the claims list'
    )
    (case,) = game.labor_disputes['cases']
    h.open('crew', menu.LABOR_CASE_SECTION, labor_case_pick=case['id'])
    assert menu.visual('crew') == ('project_specialist', 'interior'), 'Incorrect portrait in the case file'


def run(module, renderer):
    driver = (
        'p3tinydisplay' if renderer == 'baked' else ('p3headlessgl' if sys.platform.startswith('linux') else 'pandagl')
    )
    loadPrcFileData(
        'personnel',
        f'load-display {driver}\nwindow-type offscreen\nwin-size 1280 800\nnotify-level error\naudio-library-name null',
    )
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = module.ShipyardApp()
        try:
            game = module.Game.new_free_game(seed=12)
            app._install_session(game, (), '')
            saved = game.to_dict()
            count = check_portrait_cells(app.hud.art_gallery)
            check_menus(app)
            assert game.to_dict() == saved, 'Browsing personnel artwork changed the campaign'
            check_claimant_portrait(app, module)
        finally:
            app.destroy()
    print(
        f'PASS {renderer}: {count} distinct personnel and activity illustrations, white paper, follow view and labor cases'
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    parser.add_argument('--renderer', choices=('gl', 'baked'))
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    if args.renderer:
        run(load_game(args.game.resolve()), args.renderer)
    else:
        for renderer in ('gl', 'baked'):
            subprocess.run(
                [sys.executable, '-B', __file__, '--game', str(args.game.resolve()), '--renderer', renderer], check=True
            )
