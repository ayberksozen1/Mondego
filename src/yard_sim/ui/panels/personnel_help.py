"""Browse the personnel directory and follow a role to its hiring desk."""

import math
from functools import partial

from yard_sim.ui import palette as p
from yard_sim.ui.personnel_guide import PERSONNEL_GROUPS, PERSONNEL_GUIDE


class PersonnelHelp:
    def open_personnel_guide(self, key=None):
        fields = {'personnel_role': key}
        inside = self.h.tab == 'help' and self.section_positions.get('help') == self.PERSONNEL_HELP_SECTION
        if not inside:
            fields.update(personnel_group=PERSONNEL_GUIDE[key].group if key else 'all', personnel_offset=0)
        self.h.open('help', self.PERSONNEL_HELP_SECTION, **fields)

    def personnel_art(self):
        return PERSONNEL_GUIDE[self.personnel_role].art if self.personnel_role else ('crew_activity', 'hiring')

    def select_personnel_group(self, group):
        if self.personnel_group != group:
            self.h.stop_boat_catalogue_drag()
            self.personnel_group = group
            self.personnel_offset = 0
            self.h.refresh()

    def set_personnel_offset(self, position):
        self.set_catalogue_offset('personnel_offset', position)

    def scroll_personnel(self, amount):
        self.set_personnel_offset(self.personnel_offset + amount)

    def personnel_help_panel(self):
        if self.personnel_role is not None:
            self.personnel_detail(self.personnel_role)
            return
        h = self.h
        h.label(0, 46, 'Personnel guide', 20, self.foreground_color, True)
        groups = {'all': 'All', **PERSONNEL_GROUPS}
        widths = (38, 81, 92, 75, 56, 73)
        x = 0
        for (group, label), width in zip(groups.items(), widths):
            selected = group == self.personnel_group
            h.button(
                x,
                78,
                width,
                29,
                label,
                partial(self.select_personnel_group, group),
                'selected' if selected else 'nav',
                text_padding=6,
            )
            if selected:
                self.active_tab_rule(x, 107, width)
            x += width + 5

        keys = [
            key
            for key, entry in PERSONNEL_GUIDE.items()
            if self.personnel_group == 'all' or entry.group == self.personnel_group
        ]
        top, width, pitch = 118, 419, 64
        height = h.panel_h - 86 - top - 54
        content = max(0, len(keys) * pitch - 4)
        limit = max(0, content - height)
        self.personnel_offset = offset = min(self.personnel_offset, limit)
        first = int(offset // pitch)
        last = min(len(keys), math.ceil((height + offset) / pitch))
        with self.catalogue_viewport(top, width, height):
            for i in range(first, last):
                key = keys[i]
                entry = PERSONNEL_GUIDE[key]
                y = top + i * pitch - offset
                h.rect(0, y, width, pitch - 4, p.PAPER)
                y1, y2 = max(top, y), min(top + height, y + pitch - 4)
                if y2 <= y1:
                    continue
                row = h.button(
                    0,
                    y1,
                    width,
                    y2 - y1,
                    '',
                    partial(self.open_personnel_guide, key),
                    'difficulty-card',
                    suppress_mouse=False,
                )
                h.explain_button(row, f'{entry.label} · {entry.summary}')
                h.art(2, y + 2, 70, pitch - 8, *entry.art)
                h.fit_label(84, y + 8, width - 113, entry.label, 17, self.foreground_color, True)
                h.fit_label(84, y + 34, width - 109, entry.summary, 14, self.muted_color)
                h.label(width - 19, y + 17, '›', 20, self.accent_color, True)
        h.catalogue_scrollbar(top, height, content, offset, self.set_personnel_offset, self.scroll_personnel, pitch)
        y = top + height + 11
        shown = f'{first + 1}–{last} of {len(keys)} entries'
        h.label(0, y + 8, shown, 14, self.muted_color)
        page = max(pitch, height - pitch)
        h.button(209, y, 111, 32, 'Previous', partial(self.scroll_personnel, -page), enabled=offset > 0)
        h.button(329, y, 111, 32, 'Next', partial(self.scroll_personnel, page), enabled=offset < limit)

    def personnel_detail(self, key):
        h = self.h
        entry = PERSONNEL_GUIDE[key]
        h.rect(0, 47, 440, 127, p.PAPER)
        h.art(4, 51, 144, 119, *entry.art)
        h.label(161, 67, PERSONNEL_GROUPS[entry.group], 14, self.muted_color, True)
        h.label(161, 96, entry.label, 22, self.foreground_color, True, wrap=269)
        self.heading_row(199, 'Responsibilities')
        summary = h.label(0, 229, entry.summary, 17, self.foreground_color, True, wrap=434)
        y = 229 + math.ceil(summary.node().getHeight() * 17) + 13
        detail = h.label(0, y, entry.detail, 16, self.foreground_color, wrap=434)
        y += math.ceil(detail.node().getHeight() * 16) + 25
        self.schedule_rule(y)
        self.heading_row(y + 14, 'Where to hire')
        h.label(0, y + 39, entry.location, 16, self.foreground_color, wrap=434)
        bottom = h.panel_h - 86 - 50
        h.button(0, bottom, 144, 36, '‹ Back', h.back, 'nav')
        h.button(152, bottom, 288, 36, 'Open hiring', partial(self.open_personnel_hiring, key), 'primary')

    def open_personnel_hiring(self, key):
        """Open an existing hiring screen without committing a hire or staffing change."""
        if key == 'temporary_cover':
            self.change_section('crew', 4)
        elif key == 'office_grades':
            self.h.open('administration', 0, admin_pick='accountant', admin_grade_pick=None)
        elif key == 'project_naval_engineer':
            self.open_naval_architects()
        elif key == 'project_research_engineer':
            self.open_research_staff()
        else:
            group, role = key.split('_', 1)
            if group == 'trade':
                self.open_crew_trade(role)
            elif group == 'career':
                self.change_section('crew', 5, career_preview=role)
            elif group == 'project':
                self.open_project_specialists(role=role)
            elif group == 'office':
                self.h.open('administration', 0, admin_pick=role, admin_grade_pick=None)
            elif group == 'sea':
                self.open_trial_role(role)
            elif group == 'security':
                self.change_section('crew', self.PROTECTION_STAFF_SECTION)
