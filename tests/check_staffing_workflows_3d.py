"""Exercise the hiring desk, role cards, project assignments and saved staffing using real GUI clicks."""

import argparse
import sys
from functools import partial
from pathlib import Path

from direct.gui import DirectGuiGlobals as DGG
from panda3d.core import loadPrcFileData

from check_control_bars_3d import Controls
from signing import place_designs
from verify import TESTS, load_game


class Staffing(Controls):
    def setUp(self):
        super().setUp()
        draw = self.hud.button

        def track(x, y, w, h, text, callback, *args, **kwargs):
            button = draw(x, y, w, h, text, callback, *args, **kwargs)
            if isinstance(callback, partial) and callback.func == self.hud.action:
                button.setPythonTag('staffing-action', callback.args)
            return button

        self.hud.button = track

    def action(self, method, *args, enabled=True):
        widgets = [
            w
            for w in self.hud.widgets
            if not w.isHidden()
            and w.hasPythonTag('staffing-action')
            and w.getPythonTag('staffing-action') == (method, *args)
        ]
        assert len(widgets) == 1, (self.hud.tab, method.__name__, args, len(widgets))
        (widget,) = widgets
        assert (widget['state'] == DGG.NORMAL) == enabled, (method.__name__, args, enabled)
        if enabled:
            self.click_widget(widget)

    def desks(self, g):
        from yard_sim.catalogs.management import ADMIN_ROLES
        from yard_sim.catalogs.trades import ROLES, TRIAL_CREW_ROLES
        from yard_sim.catalogs.workshops import CAREER_TIERS, PROJECT_SPECIALIST_ROLES

        menu = self.hud.yard_menu
        for role in TRIAL_CREW_ROLES:
            menu.open_trial_crew()
            menu.open_trial_role(role)
            before = g.trial_crew.get(role, 0)
            self.action(g.hire_trial_crew, role)
            assert g.trial_crew[role] == before + 1
            self.action(g.dismiss_trial_crew, role)
            assert g.trial_crew.get(role, 0) == before

        for role in ROLES:
            menu.open_personnel_hiring('trade_' + role)
            for grade in CAREER_TIERS:
                before = g.career_counts(role)[grade]
                self.action(g.hire, role, grade)
                assert g.career_counts(role)[grade] == before + 1
                self.action(g.dismiss_worker, role, grade)
                assert g.career_counts(role)[grade] == before
        for role in PROJECT_SPECIALIST_ROLES:
            menu.open_personnel_hiring('project_' + role)
            before = g.project_specialist_roster(role)['total']
            self.action(g.hire_project_specialist, role)
            assert g.project_specialist_roster(role)['total'] == before + 1
            self.action(g.dismiss_project_specialist, role)
            assert g.project_specialist_roster(role)['total'] == before
        menu.open_personnel_hiring('project_naval_engineer')
        before = g.engineers
        self.action(g.hire_engineer)
        assert g.engineers == before + 1
        self.action(g.release_engineer)
        assert g.engineers == before

        for role in ADMIN_ROLES:
            menu.open_personnel_hiring('office_' + role)
            self.action(g.hire_admin, role, 'specialist')
            assert g.admin_grades[role] == 'specialist'
            self.action(g.release_admin, role)
            assert role not in g.admin_grades

        self.go('crew')
        self.press('Protection')
        self.action(g.set_guards, 1)
        assert g.guard_count == 1
        self.action(g.set_guards, 0)
        assert g.guard_count == 0
        self.action(g.set_safety_expert, True)
        assert g.safety_expert
        self.action(g.set_safety_expert, False)
        assert not g.safety_expert

    def research(self, g):
        menu = self.hud.yard_menu
        menu.open_personnel_hiring('project_research_engineer')
        self.action(g.hire_research_engineer, enabled=False)
        assert g.build_support('research')[0]
        while not g.research_level:
            assert g.advance_day()[0]
        self.hud.refresh()
        self.action(g.hire_research_engineer)
        assert g.research_status()['hired'] == 1
        assert g.start_research('energy_management')[0]
        self.hud.refresh()
        self.action(g.dismiss_research_engineer, enabled=False)
        self.action(g.assign_research_engineers, 0)
        self.action(g.dismiss_research_engineer)
        assert g.research_status()['hired'] == 0 and g.research_status()['active']['paused']

    def assignments(self):
        game = self.module.Game.new_free_game('normal', seed=2)
        self.app._install_session(game, (), '')
        jid = next(o['id'] for o in game.offers if o['type'] == 'steel_workboat')
        self.search_id(jid)
        self.click('Accept the contract')
        menu = self.hud.yard_menu
        # The workboat goes through design and procurement before its slipway.
        assert game._job(jid) is None and game.design_entry(jid)
        place_designs(game)
        menu.open_project_card(jid)
        assert menu.current_project == jid
        menu.open_naval_architects(jid)
        self.action(game.assign_engineer, jid)
        assert game._job(jid)['engineer'] and game.free_engineers() == 0
        self.action(game.release_engineer, enabled=False)
        menu.open_yard_staff(jid)
        role = menu.category_pick
        before = game.free_specialists()[role]
        self.action(game.assign_specialist, jid, role, 1)
        assert game._job(jid)['crew'][role] == 1 and game.free_specialists()[role] == before - 1
        menu.open_project_specialists(jid, 'mechanical')
        if not game.free_project_specialists('mechanical'):
            self.action(game.hire_project_specialist, 'mechanical')
        self.action(game.assign_project_specialist, jid, 'mechanical')
        assert game.project_staffing(game._job(jid))['assigned']['mechanical'] == 1
        menu.open_trial_crew(jid)
        self.action(game.hire_trial_crew, 'diver')
        self.action(game.assign_trial_diver, jid, True)
        assert not game.free_trial_divers()
        self.action(game.dismiss_trial_crew, 'diver', enabled=False)
        file = Path.home() / 'staff-check.json'
        game.save(file)
        loaded = self.module.Game.load(file)
        assert loaded.to_dict() == game.to_dict()
        self.app._install_session(loaded, (), '')
        menu.open_trial_crew(jid)
        self.action(loaded.assign_trial_diver, jid, False)
        self.action(loaded.dismiss_trial_crew, 'diver')
        assert not loaded._job(jid).get('trial_diver') and not loaded.trial_crew.get('diver')
        menu.open_project_specialists(jid, 'mechanical')
        self.action(loaded.assign_project_specialist, jid, 'mechanical', -1)
        assert 'mechanical' not in loaded.project_staffing(loaded._job(jid))['assigned']
        menu.open_yard_staff(jid)
        self.action(loaded.assign_specialist, jid, role, -1)
        assert not loaded._job(jid)['workers'] and loaded.free_specialists()[role] == before
        menu.open_naval_architects(jid)
        self.action(loaded.assign_engineer, jid, False)
        assert not loaded._job(jid)['engineer'] and loaded.free_engineers() == 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if sys.platform.startswith('linux'):
        loadPrcFileData('staffing', 'load-display p3headlessgl')
    loadPrcFileData('staffing', 'window-type offscreen\nnotify-level error\naudio-library-name null')
    game = load_game(args.game.resolve())
    for width, height in ((1920, 1080), (2880, 1800)):
        loadPrcFileData('staffing size', f'win-size {width} {height}')
        run = Staffing()
        run.module = game
        run.setUp()
        try:
            assert (run.app.win.getXSize(), run.app.win.getYSize()) == (width, height)
            g = game.Game.new_free_game('normal', seed=5, mode='developer')
            run.app._install_session(g, (), '')
            run.desks(g)
            run.research(g)
            run.assignments()
            print(f'PASS {width} x {height}: hire, dismiss, busy staff, research and saved project assignments')
        finally:
            run.app.taskMgr.remove('shipyard-frame')
            run.doCleanups()


if __name__ == '__main__':
    main()
