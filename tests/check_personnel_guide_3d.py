"""Check every recruitable role in the native Help directory and its hiring destinations."""

import argparse
import sys
from collections import Counter
from functools import partial
from pathlib import Path

from panda3d.core import loadPrcFileData

from check_control_bars_3d import Controls
from check_project_navigation_3d import box, visible_text_box
from verify import TESTS, load_game


def check_catalog():
    from yard_sim.catalogs.management import ADMIN_ROLES
    from yard_sim.catalogs.trades import ROLES, TRIAL_CREW_ROLES
    from yard_sim.catalogs.workshops import CAREER_TIERS, PROJECT_SPECIALIST_ROLES
    from yard_sim.ui.personnel_guide import PERSONNEL_GROUPS, PERSONNEL_GUIDE

    groups = {
        'workshop': {*(f'trade_{key}' for key in ROLES), *(f'career_{key}' for key in CAREER_TIERS), 'temporary_cover'},
        'engineering': {
            *(f'project_{key}' for key in PROJECT_SPECIALIST_ROLES),
            'project_naval_engineer',
            'project_research_engineer',
        },
        'office': {*(f'office_{key}' for key in ADMIN_ROLES), 'office_grades'},
        'sea': {f'sea_{key}' for key in TRIAL_CREW_ROLES},
        'security': {'security_guard', 'security_safety'},
    }
    assert set(PERSONNEL_GROUPS) == groups.keys()
    assert PERSONNEL_GUIDE.keys() == set.union(*groups.values())
    for group, expected in groups.items():
        members = {key for key, entry in PERSONNEL_GUIDE.items() if entry.group == group}
        assert members == expected, (group, members ^ expected)
    assert len({entry.label for entry in PERSONNEL_GUIDE.values()}) == len(PERSONNEL_GUIDE)
    for key, entry in PERSONNEL_GUIDE.items():
        assert all(
            isinstance(value, str) and value.strip()
            for value in (entry.label, entry.summary, entry.detail, entry.location)
        ), key
        assert len(entry.art) == 2 and all(entry.art), key
        assert entry.summary != entry.detail, key
    return PERSONNEL_GROUPS, PERSONNEL_GUIDE


class Directory(Controls):
    def panel_text(self):
        h = self.hud
        labels = set()
        for path in h.layer.findAllMatches('**/+TextNode'):
            if path.isHidden():
                continue
            bounds = visible_text_box(path, h)
            if bounds is None:
                continue
            if bounds[0] >= h.panel_x - 2 and h.panel_y <= bounds[1] < h.panel_y + h.panel_h:
                labels.add(' '.join(path.node().getText().split()))
        return labels

    def go_back(self, *, footer=False):
        buttons = sorted(
            (w for w in self.controls() if w.getPythonTag('replay-label') == '‹ Back'),
            key=lambda w: box(w, self.hud.layer)[1],
        )
        assert buttons, self.hud.tab
        self.click_widget(buttons[-1] if footer else buttons[0])

    def check_scroll(self):
        h, menu = self.hud, self.hud.yard_menu
        x, y, width, height = h.boat_catalog_view
        assert menu.personnel_offset == 0
        assert not h.scroll_boat_catalogue((x - 3, y + 4), 1)
        assert h.scroll_boat_catalogue((x + width / 2, y + height / 2), 1)
        assert menu.personnel_offset > 0
        left, top, width, height, _, _, limit = h.boat_catalog_scrollbar
        assert h.start_boat_catalogue_drag((left + width / 2, top + height - 1))
        assert menu.personnel_offset == limit, (menu.personnel_offset, limit)
        h.move_boat_catalogue_drag((left + width / 2, top))
        h.stop_boat_catalogue_drag()
        assert menu.personnel_offset == 0

    def check_hiring(self, key):
        h, m = self.hud, self.hud.yard_menu
        kind, role = key.split('_', 1)
        section = m.section_positions[h.tab]
        if kind == 'office':
            assert h.tab == 'administration', (key, h.tab)
            if role != 'grades':
                assert m.admin_pick == role, key
        elif kind == 'sea':
            assert (h.tab, section, m.trial_role) == ('crew', m.TRIAL_CREW_SECTION, role), key
            hire_actions = [w['command'].args[0] for w in self.controls() if w.getPythonTag('replay-label') == 'Hire']
            assert any(
                isinstance(c, partial) and c.args == (self.app.game.hire_trial_crew, role) for c in hire_actions
            ), (key, hire_actions)
        elif kind == 'project':
            assert (h.tab, section, m.project_roster_home) == ('crew', m.PROJECT_ROSTER_SECTION, False), key
            if role in ('naval_engineer', 'research_engineer'):
                assert not m.project_specialty_open and m.research_staff_open == (role == 'research_engineer'), key
            else:
                assert m.project_specialty_open and m.project_specialty_pick == role, key
        elif kind == 'security':
            assert (h.tab, section) == ('crew', m.PROTECTION_STAFF_SECTION), key
            action = self.app.game.set_guards if role == 'guard' else self.app.game.set_safety_expert
            assert any(
                w.getPythonTag('replay-label') == 'Hire' and w['command'].args[0].args[0] == action
                for w in self.controls()
            ), key
        else:
            assert h.tab == 'crew', (key, h.tab)
            if key == 'temporary_cover':
                assert section == 4, key
            if kind == 'career':
                assert (section, m.career_preview) == (5, role), key
            if kind == 'trade':
                assert m.category_pick == role, (key, m.category_pick)

    def run_guide(self, groups, guide):
        game = self.module.Game.new_free_game(seed=12)
        self.app._install_session(game, (), '')
        h, menu = self.hud, self.hud.yard_menu
        initial = game.to_dict()
        self.go('more')
        self.press('Help')
        self.press('Personnel guide')
        assert h.tab == 'help' and menu.section_positions['help'] == menu.PERSONNEL_HELP_SECTION
        self.check_scroll()
        seen = Counter()
        for group, caption in groups.items():
            self.press(caption)
            assert menu.personnel_group == group and menu.personnel_offset == 0
            expected = {key for key, entry in guide.items() if entry.group == group}
            while True:
                labels = self.panel_text()
                rows = [key for key, entry in guide.items() if entry.label in labels]
                assert rows and set(rows) <= expected, (group, rows)
                for key in rows:
                    if seen[key]:
                        continue
                    entry = guide[key]
                    offset = menu.personnel_offset
                    self.press(entry.label)
                    assert menu.personnel_role == key, (key, menu.personnel_role)
                    self.layout()
                    detail = self.panel_text()
                    for field in (entry.label, entry.summary, entry.detail, entry.location):
                        assert ' '.join(field.split()) in detail, (key, field, detail)
                    self.press('Open hiring')
                    self.check_hiring(key)
                    self.go_back()
                    assert h.tab == 'help' and menu.personnel_role == key, key
                    self.go_back(footer=len(seen) % 2 == 0)
                    assert not menu.personnel_role and (menu.personnel_group, menu.personnel_offset) == (
                        group,
                        offset,
                    ), key
                    seen[key] += 1
                if expected <= seen.keys():
                    break
                prior = menu.personnel_offset
                self.press('Next')
                assert menu.personnel_offset > prior, (group, expected - seen.keys(), prior)
        assert seen == Counter(guide.keys())
        self.go('')
        self.search_result('personnel guide', 'personnel-guide')
        assert h.tab == 'help' and not menu.personnel_role
        self.search_result('diver guide', 'personnel-guide-sea_diver')
        assert menu.personnel_role == 'sea_diver'
        self.press('Search')
        h.search.entry.enterText('PR')
        h.search.update()
        assert h.search.choices[0][0] == 'admin-public_relations'
        self.click_widget(h.search.rows[0][0])
        assert h.tab == 'administration' and menu.admin_pick == 'public_relations'
        self.search_result('dismiss electrician', 'staff-trade_electrical')
        self.check_hiring('trade_electrical')
        self.search_result('hire diver', 'staff-sea_diver')
        self.check_hiring('sea_diver')
        assert game.to_dict() == initial, 'Reading the personnel guide changed the game'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if sys.platform.startswith('linux'):
        loadPrcFileData('personnel', 'load-display p3headlessgl')
    loadPrcFileData('personnel', 'window-type offscreen\nnotify-level error\naudio-library-name null')
    game = load_game(args.game.resolve())
    groups, guide = check_catalog()
    for width, height in ((1024, 640), (1920, 1080), (2880, 1800)):
        loadPrcFileData('personnel size', f'win-size {width} {height}')
        run = Directory()
        run.module = game
        run.setUp()
        try:
            assert (run.app.win.getXSize(), run.app.win.getYSize()) == (width, height)
            run.run_guide(groups, guide)
            print(
                f'PASS {width} × {height}: {len(guide)} personnel entries, category filters, scrolling, hiring and Back'
            )
        finally:
            run.app.taskMgr.remove('shipyard-frame')
            run.doCleanups()


if __name__ == '__main__':
    main()
