"""Help screens and player actions."""

import math
from contextlib import contextmanager
from functools import partial

from panda3d.core import TextNode

from yard_sim.catalogs.facilities import SUBMARINE_RESEARCH_LEVEL, SUBMERSIBLES
from yard_sim.catalogs.materials import (
    ENGINE_FUEL_LABELS,
    ENGINE_MODELS,
    GENERATOR_MODELS,
    RESOURCE_INFO,
)
from yard_sim.catalogs.vessels import BOAT_TYPES, SAIL_AUXILIARY_TYPES, vessel_role
from yard_sim.game import Game
from yard_sim.resources import localized_text
from yard_sim.simulation.engineering import NavalEngineering
from yard_sim.ui import palette as p
from yard_sim.ui.panels.personnel_help import PersonnelHelp
from yard_sim.ui.style import CAMERA_RETURN_KEY


class HelpMenu(PersonnelHelp):
    @contextmanager
    def catalogue_viewport(self, top, width, height):
        h = self.h
        layer = h.layer
        viewport = layer.attachNewNode('Catalogue viewport')
        viewport.setScissor(h.ox / h.w, (h.ox + width) / h.w, 1 - (h.oy + top + height) / h.h, 1 - (h.oy + top) / h.h)
        h.layer = viewport
        try:
            yield
        finally:
            h.layer = layer

    def boat_catalogue_keys(self):
        return tuple(
            key
            for key in self.BOAT_CATALOG
            if (self.boat_catalog_role == 'all' or vessel_role(key) == self.boat_catalog_role)
            and (self.boat_catalog_filter == 'all' or self.boat_catalogue_drive(key)[-1] == self.boat_catalog_filter)
        )

    def select_boat_catalog_filter(self, category, *, by_role=False):
        field = 'boat_catalog_role' if by_role else 'boat_catalog_filter'
        if category != getattr(self, field):
            setattr(self, field, category)
            self.boat_catalog_offset = 0
            self.h.stop_boat_catalogue_drag()
            self.h.refresh()

    def boat_catalog_entries(self):
        h = self.h
        keys = self.boat_catalogue_keys()
        step_value = self.BOAT_CATALOG_ROW
        top_offset, width = 96, 419
        height = h.panel_h - 86 - top_offset - 54
        body_content = max(0, len(keys) * step_value - 5)
        limit = max(0, body_content - height)
        self.boat_catalog_offset = offset = min(self.boat_catalog_offset, limit)
        first = int(offset) // step_value
        last = min(len(keys), math.ceil((offset + height) / step_value))
        x = 0
        for role, caption, span in (
            ('all', 'All uses', 71),
            ('leisure', 'Leisure & tourism', 144),
            ('work', 'Work & transport', 135),
            ('naval', 'Naval', 75),
        ):
            h.button(
                x,
                38,
                span,
                24,
                caption,
                partial(self.select_boat_catalog_filter, role, by_role=True),
                'selected' if role == self.boat_catalog_role else 'nav',
            )
            x += span + 5
        x = 0
        for category, span in self.BOAT_CATALOG_FILTERS:
            caption = localized_text('help.boats.all') if category == 'all' else self.boat_catalogue_category(category)
            active = category == self.boat_catalog_filter
            h.button(x, 65, span, 24, caption, partial(self.select_boat_catalog_filter, category), 'catalogue-filter')
            if active:
                h.rect(x + 5, 86, span - 10, 2, p.TEXT)
            x += span + 5
        h.rect(0, top_offset, width, height, p.VESSEL_PAPER)
        if not keys:
            h.fit_label(11, top_offset + 15, width - 22, localized_text('help.boats.empty'), 15, self.muted_color)

        with self.catalogue_viewport(top_offset, width, height):
            for i in range(first, last):
                self.boat_catalogue_panel(keys[i], top_offset + i * step_value - offset, width, top_offset, height)

        current_page_position = max(step_value, height - step_value)
        h.catalogue_scrollbar(
            top_offset, height, body_content, offset, self.set_boat_catalog_offset, self.scroll_boat_catalog, 86
        )
        footer_y = top_offset + height + 11
        shown = f'{first + 1}–{last} / {len(keys)}' if keys else '0 / 0'
        self.display_caption(0, footer_y + 7, shown, 15, self.muted_color)
        h.button(
            205,
            footer_y,
            113,
            32,
            localized_text('menus.boat_catalog.button.1'),
            partial(self.scroll_boat_catalog, -current_page_position),
            enabled=offset > 0,
        )
        h.button(
            327,
            footer_y,
            113,
            32,
            localized_text('menus.boat_catalog.button.2'),
            partial(self.scroll_boat_catalog, current_page_position),
            enabled=offset < limit,
        )

    def scroll_boat_catalog(self, amount):
        self.set_boat_catalog_offset(self.boat_catalog_offset + amount)

    def set_boat_catalog_offset(self, position):
        self.set_catalogue_offset('boat_catalog_offset', position)

    def set_catalogue_offset(self, field, position):
        if self.h.boat_catalog_scrollbar is None:
            return
        limit = self.h.boat_catalog_scrollbar[-1]
        offset = min(limit, max(0, position))
        if offset != getattr(self, field):
            setattr(self, field, offset)
            self.h.refresh()

    @staticmethod
    def boat_catalogue_drive(key):
        drive, count = NavalEngineering.propulsion_kit({'type': key})
        engine = ENGINE_MODELS.get(drive)
        if key in SAIL_AUXILIARY_TYPES:
            category = 'sail_auxiliary'
        else:
            category = engine['fuel'] if engine else 'unpowered'
        return drive, count, engine, category

    @staticmethod
    def boat_catalogue_category(category):
        if category in ('diesel', 'electric'):
            return ENGINE_FUEL_LABELS[category]
        return localized_text(f'help.boats.power.{category}')

    def boat_catalogue_requirement(self, key):
        if link := self.naval_requirement_link(key, catalogue=True):
            return link
        if key in SUBMERSIBLES and (reason := self.g.order_research_requirement(key)):
            label = localized_text('naval.research.catalogue').format(level=SUBMARINE_RESEARCH_LEVEL)
            return label, self.open_submarine_research, reason
        if self.g.mega_required(key) and (reason := self.g.capacity_reason(key)):
            research = self.g.dry_dock_ready and self.g.flagship_research_requirement(key)
            label = localized_text('growth_ui.open_research' if research else 'boat.drydock_catalogue')
            return label, self.open_research_building if research else self.open_mega_yard, reason
        return None

    def open_boat_materials(self, key):
        self.h.open('help', self.BOAT_CATALOG_SECTION, boat_catalog_pick=key)

    def boat_catalogue_panel(self, key, y, width, top, height):
        h = self.h
        boat = BOAT_TYPES[key]
        drive, count, engine, category = self.boat_catalogue_drive(key)
        bottom = y + self.BOAT_CATALOG_ROW - 5
        h.rect(0, bottom, width, 1, p.PANEL)
        first, last = max(top, y), min(top + height, bottom)
        if last > first:
            row = h.button(
                0,
                first,
                width,
                last - first,
                '',
                partial(self.open_boat_materials, key),
                'difficulty-card',
                suppress_mouse=False,
            )
            h.explain_button(row, localized_text('help.boats.row_hint').format(name=boat['name']))
        h.art(0, y, 115, bottom - y, 'vessel_catalogue', key)
        h.fit_label(121, y + 8, width - 128, boat['name'], 17, self.foreground_color, True, minimum=12)
        dimension_text = ' × '.join(
            self.numeric_text(boat[k], 2).rstrip('0').rstrip(',.') for k in ('length', 'beam', 'draft')
        )
        tons = boat['launch_mass_t']
        weight = f'{self.numeric_text(tons * 1000)} kg' if tons < 1 else f'{self.numeric_text(tons, 1)} t'
        self.display_caption(121, y + 32, f'{dimension_text} m  ·  {weight}', 15, self.foreground_color)
        if engine:
            power = self.numeric_text(count * engine['power_kw'])
            drive_label = f'{count} × {RESOURCE_INFO[drive]["label"]}  ·  {power} kW'
        else:
            drive_label = boat['propulsion']
        self.display_caption(121, y + 51, drive_label, 14, self.foreground_color)
        fuel_label = self.boat_catalogue_category(category)
        material = RESOURCE_INFO[boat['hull_material']]['label']
        self.display_caption(121, y + 70, f'{material}  ·  {fuel_label}', 14, self.muted_color)

        if requirement := self.boat_catalogue_requirement(key):
            label, target, reason = requirement
            if top <= y + 86 and y + 110 <= top + height:
                control = h.button(121, y + 86, 171, 24, label, target, suppress_mouse=False)
                h.explain_button(control, reason)
            else:
                h.fit_label(121, y + 89, 171, label, 13, self.warning_color)
        else:
            price = self.format_euros(boat['price'])
            h.fit_label(
                121,
                y + 89,
                171,
                localized_text('help.boats.price_days').format(price=price, days=boat['duration']),
                13,
                self.muted_color,
                minimum=11,
            )
        h.rect(300, y + 86, 110, 23, p.PAPER)
        h.centered(300, y + 89, 110, localized_text('help.boats.materials_action'), 13, self.accent_color, True)

    def boat_materials_panel(self, key):
        h = self.h
        boat = BOAT_TYPES[key]
        _, _, _, category = self.boat_catalogue_drive(key)
        h.rect(0, 44, 440, 418, p.VESSEL_PAPER)
        image = h.button(0, 44, 118, 89, '', partial(h.enlarge, 'vessel_catalogue', key), 'difficulty-card')
        h.explain_button(image, localized_text('help.boats.enlarge'))
        h.art(0, 44, 118, 89, 'vessel_catalogue', key)
        h.fit_label(125, 51, 308, boat['name'], 19, self.foreground_color, True, minimum=14)
        h.fit_label(125, 77, 308, self.boat_catalogue_category(category), 13, self.foreground_color, True)
        h.fit_label(125, 98, 308, localized_text('help.boats.materials_title'), 14, self.muted_color)
        h.fit_label(0, 141, 440, localized_text('help.boats.standard_build'), 13, self.muted_color, minimum=11)

        job = {'type': key}
        y = 164
        for phase in Game.project_stages(job):
            materials = Game.stage_materials(job, phase)
            h.rect(0, y, 440, 1, p.PANEL)
            h.fit_label(7, y + 3, 425, phase['name'], 14, self.foreground_color, True, minimum=11)
            y += 22
            if not materials:
                h.fit_label(8, y + 3, 422, localized_text('help.boats.no_materials'), 13, self.muted_color)
                y += 19
            for resource, amount in materials.items():
                spec = RESOURCE_INFO[resource]
                label = spec['label']
                if resource in GENERATOR_MODELS:
                    label = localized_text('help.boats.generator').format(name=label)
                h.fit_label(8, y + 2, 285, label, 14, self.foreground_color)
                unit = spec['unit']
                if amount == 1:
                    unit = {'units': 'unit', 'sets': 'set'}.get(unit, unit)
                quantity = localized_text('help.boats.quantity').format(
                    amount=self.numeric_text(amount, 0 if float(amount).is_integer() else 2), unit=unit
                )
                value = h.fit_label(432, y + 2, 126, quantity, 14, self.foreground_color, True)
                value.node().setAlign(TextNode.ARight)
                h.rect(7, y + 18, 425, 1, self.line_row)
                y += 19
            y += 5

        h.button(0, 474, 199, 33, localized_text('help.boats.back'), h.back, 'primary')
        if requirement := self.boat_catalogue_requirement(key):
            label, target, reason = requirement
            button = h.button(209, 474, 231, 33, label, target)
            h.explain_button(button, reason)

    def help_start(self):
        h, g = self.h, self.g
        step = g.first_delivery_step()
        if step['kind'] == 'complete':
            guide_note = localized_text('help.first_complete')
        elif g.first_delivery_guide_paused:
            guide_note = localized_text('help.first_paused')
        else:
            guide_note, _ = self.guide_step_text(step)
        self.draw_card(
            0,
            43,
            440,
            72,
            'certificate_card',
            None,
            localized_text('menus.help.section.tab_labels.1'),
            partial(self.change_section, 'help', 0),
            current_active=True,
            detail_note=guide_note,
            artwork_width=82,
        )

        h.button(
            0,
            122,
            440,
            30,
            localized_text('screen_guide.button'),
            h.open_screen_guide,
            'primary',
            icon='help',
            shortcut='G',
        )
        self.draw_card(
            0,
            157,
            440,
            50,
            'crew_activity',
            'hiring',
            localized_text('help.personnel.title'),
            self.open_personnel_guide,
            detail_note=localized_text('help.personnel.detail'),
            artwork_width=82,
        )
        shortcuts = (
            ('blocker', 'panel_art', 'today', partial(h.open, 'today', 0)),
            ('contract', 'panel_art', 'contracts', self.open_offer_details),
            ('assistant', 'panel_art', 'automation', partial(h.open, 'today', 2)),
            ('trial', 'sea_crew', 'captain', self.open_trial_crew),
            (
                'materials',
                'vessel_catalogue',
                'service',
                partial(self.change_section, 'help', self.BOAT_CATALOG_SECTION),
            ),
        )
        for index, (key, art, variant, action) in enumerate(shortcuts):
            self.draw_card(
                0,
                213 + 59 * index,
                440,
                53,
                art,
                variant,
                localized_text(f'help.{key}.title'),
                action,
                artwork_width=82,
                detail_note=localized_text(f'help.{key}.detail'),
            )

    def _help_topic_cards(self, topics):
        for index, ((kind, variant), title, body, action) in enumerate(topics):
            y = 53 + index * 93
            self.h.button(0, y, 440, 85, '', action)
            self.h.art(4, y + 6, 81, 73, kind, variant)
            self.display_caption(97, y + 7, title, 16, bold_font=True)
            self.h.label(97, y + 30, body, 13, self.muted_color, wrap=309)
            self.display_caption(417, y + 7, '›', 18, self.accent_color)

    def usage_text(self):
        h = self.h
        tabs = {self.HELP_START_SECTION: localized_text('help.start'), self.PERSONNEL_HELP_SECTION: 'Personnel'}
        tabs.update((section, localized_text(f'menus.help.section.tab_labels.{section + 1}')) for section in range(5))
        sec = self.menu_tabs('help', tabs)
        if sec == self.PERSONNEL_HELP_SECTION:
            self.personnel_help_panel()
            return
        if sec == self.HELP_START_SECTION:
            self.help_start()
            return
        if sec == self.BOAT_CATALOG_SECTION:
            if self.boat_catalog_pick is None:
                self.boat_catalog_entries()
            else:
                self.boat_materials_panel(self.boat_catalog_pick)
            return
        if sec == 3:
            self._help_topic_cards(
                (
                    (
                        ('sketch', 'supplier_reliable'),
                        localized_text('menus.help.guides.1'),
                        localized_text('menus.help.guides.2'),
                        partial(self.open_yard_menu, 'inventory', 2),
                    ),
                    (
                        ('sketch', 'invoice'),
                        localized_text('menus.help.guides.3'),
                        localized_text('menus.help.guides.4'),
                        partial(self.open_yard_menu, 'finance', 5),
                    ),
                    (
                        ('technical_role', self.category_pick),
                        localized_text('menus.help.guides.5'),
                        localized_text('menus.help.guides.6'),
                        partial(self.open_yard_menu, 'crew', 4),
                    ),
                    (
                        ('sketch', 'air'),
                        localized_text('menus.help.guides.7'),
                        localized_text('menus.help.guides.8'),
                        partial(self.open_yard_menu, 'impact', 5),
                    ),
                )
            )
            h.button(0, 434, 214, 33, localized_text('help.project_staff'), self.open_project_roster)
            h.button(226, 434, 214, 33, localized_text('labor.nav'), self.open_labor_cases)
            h.button(
                0,
                474,
                440,
                33,
                localized_text('help.marine_cases'),
                partial(h.open, 'journal', 4, marine_case_pick=None),
            )
            return
        if sec == 2:
            self._help_topic_cards(
                (
                    (
                        ('panel_art', 'capacity'),
                        localized_text('menus.help.stories.1'),
                        localized_text('menus.help.stories.2'),
                        partial(self.open_yard_menu, 'facilities', self.CAPACITY_SECTION),
                    ),
                    (
                        ('facility_art', f'research-{max(1, self.g.research_level)}'),
                        localized_text('menus.help.stories.3'),
                        localized_text('menus.help.stories.4'),
                        self.open_research_building,
                    ),
                    (
                        ('safety', 'reduced'),
                        localized_text('menus.help.stories.5'),
                        localized_text('menus.help.stories.6'),
                        partial(self.open_yard_menu, 'impact', 6),
                    ),
                    (
                        ('environment', 'polluted'),
                        localized_text('menus.help.stories.7'),
                        localized_text('menus.help.stories.8'),
                        partial(self.open_yard_menu, 'impact', 1),
                    ),
                )
            )
            h.button(0, 466, 214, 38, localized_text('growth.open'), self.open_growth_goal, 'primary')
            h.button(
                224, 466, 216, 38, localized_text('menus.help.button.1'), partial(self.open_yard_menu, 'facilities', 0)
            )
            return
        if sec == 0:
            self.first_delivery_guide(in_help=True)
        else:
            self.help_controls()

    def help_controls(self):
        h = self.h
        camera = (
            (localized_text('menus.help.controls.1'), localized_text('menus.help.controls.2')),
            (localized_text('help.tilt_keys'), localized_text('menus.help.controls.3')),
            (localized_text('menus.help.controls.4'), localized_text('menus.help.controls.5')),
            (localized_text('menus.help.controls.6'), localized_text('menus.help.controls.7')),
            (CAMERA_RETURN_KEY.upper(), localized_text('menus.help.controls.8')),
        )
        game = (
            ('N', localized_text('help.advance')),
            ('Space', localized_text('help.auto')),
            ('1 / 2 / 4', localized_text('help.speed')),
            ('F5 / F9', localized_text('menus.help.controls.11')),
            ('F1', localized_text('menus.help.controls.12')),
            ('F11', localized_text('help.fullscreen')),
            ('Esc / Backspace', localized_text('menus.help.controls.13')),
            ('M', localized_text('menus.help.controls.14')),
        )
        for title, top, rows in (('camera', 51, camera), ('game', 198, game)):
            self.heading_row(top, localized_text(f'help.controls.{title}'))
            for index, (pressed_key, action) in enumerate(rows):
                y = top + 23 + 23 * index
                h.fit_label(0, y, 200, pressed_key, 15, self.accent_color, True, minimum=10)
                h.fit_label(212, y, 228, action, 15, self.foreground_color, minimum=10)
        self.schedule_rule(400)
        h.button(0, 412, 440, 33, h.TAB_TITLES['audio'], partial(h.open, 'audio'))
        h.button(0, 455, 137, 37, localized_text('menus.help.button.5'), h.save)
        h.button(144, 455, 137, 37, localized_text('menus.help.button.6'), h.load)
        h.button(288, 455, 152, 37, localized_text('menus.help.button.7'), h.restart, 'danger')
