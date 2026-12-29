"""Play a selected contract through purchasing and a working shift using the native HUD."""

import argparse
import sys
from itertools import combinations
from pathlib import Path

from direct.gui import DirectGuiGlobals as DGG
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import ScissorEffect, loadPrcFileData

from check_menu_session_3d import MenuSession
from signing import place_designs, sign_and_place
from verify import TESTS, load_game


def box(widget, layer):
    left, right, bottom, top = widget['frameSize']
    x, y = widget.getX(layer), -widget.getZ(layer)
    return x + left, y - top, x + right, y - bottom


def overlap(a, b, tolerance):
    return min(a[2], b[2]) - max(a[0], b[0]) > tolerance and min(a[3], b[3]) - max(a[1], b[1]) > tolerance


def visible_text_box(node, hud):
    """Intersect the glyph bounds with the actual GUI viewport before measuring or clicking."""
    bounds = node.getTightBounds(hud.layer)
    if node.isHidden() or not bounds:
        return None
    low, high = bounds
    left, top, right, bottom = low.x, -high.z, high.x, -low.z
    for path in node.getAncestors():
        clip = path.getEffect(ScissorEffect)
        if clip and not clip.getNumPoints():
            x1, x2, z1, z2 = clip.getFrame()
            left, right = max(left, x1 * hud.w), min(right, x2 * hud.w)
            top, bottom = max(top, (1 - z2) * hud.h), min(bottom, (1 - z1) * hud.h)
    if left < right and top < bottom:
        return left, top, right, bottom
    return None


class Journey(MenuSession):
    def controls(self):
        return [w for w in self.hud.widgets if w['state'] == DGG.NORMAL and not w.isHidden()]

    def layout(self):
        h = self.hud
        controls = [
            (w.getPythonTag('replay-label'), box(w, h.layer)) for w in self.controls() if w.hasPythonTag('replay-label')
        ]
        for name, (left, top, right, bottom) in controls:
            assert left >= -0.5 and right <= h.w + 0.5 and top >= -0.5 and bottom <= h.h + 0.5, (h.tab, name)
        for (name, a), (other, b) in combinations(controls, 2):
            assert not overlap(a, b, 2), (h.tab, name, other, a, b)
        if not h.tab or h.modal:
            return
        texts = []
        for node in h.layer.findAllMatches('**/+TextNode'):
            caption = node.node().getText().strip()
            if not caption or node.isHidden():
                continue
            bounds = visible_text_box(node, h)
            if not bounds or bounds[0] < h.panel_x - 2 or not h.panel_y <= bounds[1] < h.navigation_y - 2:
                continue
            assert bounds[2] <= h.panel_x + h.panel_w + 0.5 and bounds[3] <= h.panel_y + h.panel_h + 0.5, (
                h.tab,
                caption,
            )
            texts.append((caption, bounds))
        for (name, a), (other, b) in combinations(texts, 2):
            assert not overlap(a, b, 2.4), (h.tab, name, other, a, b)

    def press(self, caption):
        self.layout()
        needle = caption.casefold()
        options = [w for w in self.controls() if str(w.getPythonTag('replay-label')).casefold().startswith(needle)]
        exact = [w for w in options if str(w.getPythonTag('replay-label')).casefold() == needle]
        options = exact or options
        if not options:
            # Illustrated cards have a separate text label over their full-size DirectButton.
            for node in self.hud.layer.findAllMatches('**/+TextNode'):
                if node.isHidden() or not node.node().getText().casefold().startswith(needle):
                    continue
                bounds = visible_text_box(node, self.hud)
                if not bounds:
                    continue
                x, y = (bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2
                for w in self.controls():
                    left, top, right, bottom = box(w, self.hud.layer)
                    if left < x < right and top < y < bottom:
                        options.append(w)
        assert len(options) == 1, (caption, self.hud.tab, [w.getPythonTag('replay-label') for w in options])
        messenger.send(DGG.B1CLICK + options[0].guiId, [None])

    def press_in_row(self, title, caption):
        """Press the button with this caption on the card row with this title."""
        self.layout()
        (label,) = (
            n for n in self.hud.layer.findAllMatches('**/+TextNode') if not n.isHidden() and n.node().getText() == title
        )
        top = -label.getZ(self.hud.layer)
        (button,) = (
            w
            for w in self.controls()
            if w.getPythonTag('replay-label') == caption and abs(box(w, self.hud.layer)[1] - top) < 24
        )
        messenger.send(DGG.B1CLICK + button.guiId, [None])

    def choose_supplier(self, title):
        self.layout()
        (label,) = (n for n in self.hud.layer.findAllMatches('**/+TextNode') if n.node().getText() == title)
        top = -label.getZ(self.hud.layer)
        choices = [
            w
            for w in self.controls()
            if w.getPythonTag('replay-label') == 'Choose' and abs(box(w, self.hud.layer)[1] - top) < 24
        ]
        (button,) = choices
        messenger.send(DGG.B1CLICK + button.guiId, [None])

    def search_result(self, query, result_id):
        self.press('Search')
        search = self.hud.search
        assert self.hud.modal == 'search'
        search.entry.enterText(query)
        search.update()
        (index,) = [i for i, row in enumerate(search.choices) if row[0] == result_id]
        messenger.send(DGG.B1CLICK + search.rows[index][0].guiId, [None])
        assert not self.hud.modal

    def active_dock(self, selected):
        tabs = {
            w.getPythonTag('replay-label'): w['frameColor'][0]
            for w in self.controls()
            if str(w.getPythonTag('replay-label')).startswith('nav/')
        }
        active = tabs.pop('nav/' + selected)
        assert tabs and all(style != active for style in tabs.values()), (self.hud.tab, selected)

    def advanced_bars(self):
        # Technology and the balance status make the mature yard's header wider than the starter HUD.
        self.app._install_session(self.module.Game.load(TESTS / 'saves' / 'refit_relaunch.json'), (), '')
        self.press('nav/finance')
        h = self.hud
        labels = []
        for n in h.layer.findAllMatches('**/+TextNode'):
            if n.isHidden() or not n.node().getText().strip():
                continue
            lo, hi = n.getTightBounds(h.layer)
            if h.panel_y <= -hi.z < h.navigation_y:
                continue
            assert -0.5 <= lo.x < hi.x <= h.w + 0.5 and -0.5 <= -hi.z < -lo.z <= h.h + 0.5
            labels.append((n.node().getText(), (lo.x, -hi.z, hi.x, -lo.z)))
        for (name, a), (other, b) in combinations(labels, 2):
            assert not overlap(a, b, 1.3), (name, other, a, b)

    def project_team(self):
        game = self.module.Game.new_free_game('normal', 2)
        first, second = [offer['id'] for offer in game.offers[:2]]
        for job_id in first, second:
            assert sign_and_place(game, job_id)[0]
        assert game.assign_engineer(first)[0]
        self.app._install_session(game, (), '')
        menu = self.hud.yard_menu
        menu.open_project_card(second)
        self.press('Team')
        assert menu.section_positions['production'] == menu.PROJECT_TEAM_SECTION
        assert menu.current_project == second
        price = menu.format_euros(6500)
        before = game.cash
        self.press(f'Hire & assign · {price}')
        assert game.cash == before - 6500 and game._job(second)['engineer'] and game._job(first)['engineer']
        self.press('Unassign architect')
        assert not game._job(second)['engineer'] and game._job(first)['engineer'] and game.free_engineers() == 1
        self.press('Assign naval architect')
        self.press('Assign 1 worker')
        assert game._job(second)['workers'] == 1 and not game._job(first)['workers']
        self.press('Production crew')
        assert self.hud.tab == 'crew' and menu.staff_job_id == second
        self.press('‹ Back')
        assert self.hud.tab == 'production' and menu.section_positions['production'] == menu.PROJECT_TEAM_SECTION
        self.press('Manage trial crew')
        assert self.hud.tab == 'crew' and menu.trial_job_id == second
        self.press('‹ Back')
        self.press('Overview')
        assert menu.section_positions['production'] == 0 and menu.current_project == second

        # A new large-yacht contract must expose its full design and trial team.
        game = self.module.Game.load(TESTS / 'saves' / 'handover.json')
        assert game.deliver_job(263)[0]
        yacht = next(o['id'] for o in game.offers if o['type'] == 'superyacht_42' and not o.get('refit'))
        assert sign_and_place(game, yacht)[0]
        self.app._install_session(game, (), '')
        menu = self.hud.yard_menu
        menu.open_project_card(yacht)
        self.press('Team')
        project = game._job(yacht)
        self.press_in_row('Industrial designer', 'Assign one')
        self.press_in_row('Interior designer', 'Assign one')
        assert not game.project_staffing(project)['missing']
        self.press('Industrial designer')
        assert (self.hud.tab, menu.engineering_job_id, menu.project_specialty_pick) == (
            'crew',
            yacht,
            'industrial_design',
        )
        self.press('‹ Back')
        self.layout()

    def project(self):
        game = self.module.Game.new_free_game('normal', 2)
        self.app._install_session(game, (), '')
        self.press('nav/today')
        self.active_dock('today')
        self.press('Review contract')
        assert self.hud.tab == 'contracts'
        self.search_result('#2', 'offer-2')
        menu = self.hud.yard_menu
        ident = menu.current_offer
        assert ident == 2 and game._live_offer(ident)['type'] == 'wood_launch'
        self.press('Material list')
        assert menu.current_offer == ident and not game.jobs
        self.press('Back to offer')
        self.press('Accept the contract')
        # A new build signs into design and procurement, so the contracts screen stays open.
        assert self.hud.tab == 'contracts' and game._job(ident) is None and game.design_entry(ident)
        place_designs(game)
        menu.open_project_card(ident)
        job = game._job(ident)
        assert self.hud.tab == 'production' and menu.current_project == ident and not job['engineer']
        self.active_dock('production')
        self.press('Assign naval architect')
        self.press('Assign crew ·')
        assert job['engineer'] and job['workers'] > 0
        cash = game.cash
        game.cash = 1.0
        self.hud.refresh()
        shortage_view = self.hud._current_menu_view()
        before = game.to_dict()
        self.press('Compare suppliers')
        assert self.hud.tab == 'inventory' and menu.section_positions['inventory'] == 2
        assert menu.supplier_project_id == ident and game.to_dict() == before
        self.press('‹ Back')
        assert self.hud._current_menu_view() == shortage_view
        self.press('Review finances')
        assert self.hud.tab == 'finance' and game.to_dict() == before
        self.press('‹ Back')
        assert self.hud._current_menu_view() == shortage_view
        game.cash = cash
        self.hud.refresh()
        self.press('Materials')
        self.press('Compare suppliers')
        cash = game.cash
        self.choose_supplier('Fast')
        assert game.supplier == 'fast' and game.cash == cash and not game.shipments
        self.press('Review project kit')
        assert self.hud.tab == 'production' and menu.current_project == ident
        self.press('Order missing ·')
        (lot,) = game.shipments
        assert lot['key'] == 'wood' and lot['quantity'] == 530 and lot['job_id'] == ident
        kit_view = self.hud._current_menu_view()
        before = game.to_dict()
        self.press('Track shipment')
        assert self.hud.tab == 'today' and menu.today_freight_job == ident
        assert menu.today_freight_shipment == lot['id'] and game.to_dict() == before
        self.press('‹ Back')
        assert self.hud._current_menu_view() == kit_view
        while game.day < lot['arrival']:
            self.press('Advance day')
        assert (game.supply_receipts[-1]['key'], game.supply_receipts[-1]['accepted']) == ('wood', 530)
        assert job['started'] and (job['stage'] > 0 or job['progress'] > 0.0)
        self.press('nav/more')
        self.active_dock('more')
        self.press('Help')
        assert self.hud.tab == 'help'
        self.active_dock('more')
        self.press('‹ Back')
        assert self.hud.tab == 'more'
        self.press('nav/facilities')
        self.press('Main buildings')
        assert menu.section_positions['facilities'] == menu.FACILITY_BUILDINGS_SECTION
        buildings = self.hud._current_menu_view()
        self.press('nav/crew')
        self.active_dock('crew')
        self.press('Naval')
        crew = self.hud._current_menu_view()
        self.press('nav/facilities')
        assert self.hud._current_menu_view() == buildings
        self.press('‹ Back')
        assert self.hud._current_menu_view() == crew
        self.search_result('#2', 'project-2')
        assert menu.current_project == ident and self.hud.tab == 'production'
        self.active_dock('production')
        origin, cash, incoming = self.hud._current_menu_view(), game.cash, list(game.shipments)
        self.search_result('order steel', 'buy-steel')
        assert self.hud.tab == 'inventory' and menu.material == 'steel'
        assert game.cash == cash and game.shipments == incoming
        self.button('Order ·')
        self.press('‹ Back')
        assert self.hud._current_menu_view() == origin
        self.layout()
        self.app.graphicsEngine.renderFrame()
        assert self.app.win.getScreenshot().hasRamImage()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if sys.platform.startswith('linux'):
        loadPrcFileData('journey', 'load-display p3headlessgl')
    loadPrcFileData('journey', 'window-type offscreen\nnotify-level error\naudio-library-name null')
    game = load_game(args.game.resolve())
    for width, height in ((1920, 1080), (2880, 1800), (1024, 640)):
        loadPrcFileData('journey size', f'win-size {width} {height}')
        session = Journey()
        session.module = game
        session.setUp()
        try:
            assert (session.app.win.getXSize(), session.app.win.getYSize()) == (width, height)
            session.project()
            session.project_team()
            session.advanced_bars()
            print(f'PASS {width} x {height}: selected offer, crew, purchasing, progress, search and navigation')
        finally:
            session.app.taskMgr.remove('shipyard-frame')
            session.doCleanups()


if __name__ == '__main__':
    main()
