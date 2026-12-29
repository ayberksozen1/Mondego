"""Yard overview: project card, camera controls and the selected worker card."""

from functools import partial

from panda3d.core import (
    TextNode,
)

from yard_sim.catalogs.facilities import (
    BUILDINGS,
    FLAGSHIP_BUILD_TYPE,
    SUPPORT_BUILDINGS,
)
from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.safety import (
    PROTEST_THRESHOLD,
)
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p
from yard_sim.ui.portraits import _mesh_worker_portrait
from yard_sim.ui.style import (
    CAMERA_RETURN_KEY,
)


class _HudOverview:
    """Draw the overview of the yard when no menu is open."""

    def _overview(self):
        g = self.game
        learning = self.yard_menu.first_delivery_guide_active()
        self._today_overview(learning)
        card_job = None
        if self.navigation_history or self.interrupted_view is not None:
            self.button(281, 85, 80, 31, localized_text('hud.overview.button.1'), self.back, enabled=not self.modal)
            self.hot.append((281, 85, 80, 31))
        toggle_y = 319 if self.harbor_queue else 279
        height = toggle_y + 38 - 85
        self.rect(22, 89, 254, height, p.SHADOW + '85')
        self.rect(18, 85, 254, height, p.PANEL + 'F5')
        self.rect(18, 85, 254, 2, p.ACCENT)
        self.label(31, 96, 'Figueira da Foz', 17, p.TEXT, True)
        person = self.app.worker_focus
        profile = self.app.yard_staff.inspect(person.n, g) if person else None
        if person and not profile:
            self.app.worker_focus = None
        if profile:
            site_name = localized_text('hud.overview.location.1')
        elif self.app.launch_focus is not None:
            site_name = localized_text('hud.overview.location.2')
        elif self.app.dry_focus is not None:
            site_name = f'Slipway {self.app.dry_focus + 1:02d}  ·  Building ashore'
        elif self.app.building_focus:
            k = self.app.building_focus
            if k in SUPPORT_BUILDINGS:
                level = g.support_buildings[k]['level']
                name = self.yard_menu.support_name(k, level)
                site_name = localized_text('campus.focus.level').format(name=name, level=level) if level else name
            elif k in self.app.harbor_scene.WORKSHOP_SITES:
                site_name = f'{self.app.harbor_scene.SHOP_DISPLAY_NAMES[k]}  ·  Level {g.shop_levels[k]}'
            else:
                site_name = f'{BUILDINGS[k]["name"]}  ·  Level {g.buildings[k]}'
        else:
            site_name = (
                localized_text('hud.overview.location.3')
                if self.app.bay_focus is None
                else f'Berth {self.app.bay_focus + 1:02d}'
            )
        self.label(31, 120, site_name, 12, p.MUTED)
        self.rect(30, 141, 229, 1, p.BORDER)
        self.hot.append((18, 85, 254, height))
        self.guide_region('yard', 18, 85, 254, height)
        # The 3D view between the side cards: its marker sits below the guide's list.
        self.guide_region('scene', 300 + (self.w - 642) / 2, self.h - 196, 0, 0)
        quality = [
            (localized_text('hud.overview.quality.1'), g.water_score, self.open_water),
            (localized_text('hud.overview.quality.2'), g.air_score, self.open_air),
        ]
        for i, (display_name, field_value, action) in enumerate(quality):
            y = 148 + 32 * i
            color_value = p.WARNING if field_value < PROTEST_THRESHOLD else p.SUCCESS
            self.button(30, y, 230, 28, '', action, 'nav')
            self.label(38, y + 6, display_name, 12, p.TEXT, True)
            score_board = self.label(244, y + 6, f'{int(field_value)}/100', 12, color_value, True)
            score_board.node().setAlign(TextNode.ARight)
            self.label(248, y + 3, '›', 14, p.MUTED, True)
            self.bar(30, y + 26, 230, 2, field_value / 100, color_value)
        berths = len(g._occupied_positions('dock'))
        work_slips = sum(j['location'] == 'slipway' for j in g.jobs)
        self.button(
            30,
            213,
            230,
            28,
            '',
            partial(self.open, 'facilities', self.yard_menu.CAPACITY_SECTION),
            'nav',
            not self.modal,
        )
        capacity = localized_text('project.overview_capacity').format(
            docks=berths, max_docks=g.bays, slips=work_slips, max_slips=g.slipways
        )
        self.fit_label(38, 219, 203, capacity, 12, p.TEXT, True)
        self.label(248, 216, '›', 14, p.MUTED, True)
        self.button(30, 246, 230, 28, '', self.yard_menu.open_crane_shift, 'nav', not self.modal)
        queue = localized_text('project.queue_summary').format(count=len(self.harbor_queue))
        self.fit_label(38, 252, 203, queue, 12, p.WARNING if self.harbor_queue else p.TEXT, True)
        self.label(248, 249, '›', 14, p.MUTED, True)
        if self.harbor_queue:
            self.label(38, 282, localized_text('hud.overview.label.1'), 11, p.WARNING)
            self.label(38, 297, localized_text('hud.overview.label.2'), 11, p.MUTED)
        status_enabled = self.yard_status_markers.enabled
        label = localized_text('yard.toggle.on') if status_enabled else localized_text('yard.toggle.off')
        toggle = self.button(
            30,
            toggle_y,
            230,
            29,
            label,
            self.toggle_yard_status_markers,
            'selected' if status_enabled else 'nav',
            not self.modal,
        )
        self.explain_button(toggle, localized_text('yard.toggle.help'))
        if g.protest_active:
            x = self.w - 272
            self.button(x, 85, 254, 35, localized_text('hud.overview.button.2'), self.open_protest, 'danger')
            self.hot.append((x, 85, 254, 35))
        kind, variant = 'vessel', 'service'
        progress = None
        if profile:
            self._worker_card(person, profile)
            return
        if learning and all(
            focus is None
            for focus in (self.app.bay_focus, self.app.dry_focus, self.app.building_focus, self.app.launch_focus)
        ):
            self._overview_camera_controls()
            return
        if self.mode_snapshot['state'] != 'playing':
            objective = self.mode_snapshot['objective']
            if objective != 'cash':
                goal = g.mode_goal_delivery(self.mode_snapshot) or g.mode_flagship_project(objective)
                kind, variant = 'vessel', goal['type'] if goal else FLAGSHIP_BUILD_TYPE
            else:
                kind, variant = 'finance', None
            title = self._mode_result_title(self.mode_snapshot)
            row = self._mode_result_detail(self.mode_snapshot)
            control_button, fn = localized_text('mode.progress_button'), self.open_mode_status
        elif not g._check_open():
            kind, variant = 'finance', None
            title, row, control_button, fn = (
                localized_text('hud.overview.4'),
                (localized_text('hud.overview.5') if g.inspection['closed'] else localized_text('hud.overview.6')),
                localized_text('hud.overview.7'),
                self.restart,
            )
        elif g.operation_stop_reason():
            kind, variant = 'safety', 'reduced'
            title = localized_text('hud.overview.title.1') if g.strike else localized_text('hud.overview.title.2')
            row, control_button, fn = g.operation_stop_reason(), localized_text('hud.overview.8'), self.open_crises
        elif self.app.launch_focus is not None:
            j = next((j for j in g.jobs if j['id'] == self.app.launch_focus), None)
            if j:
                variant = j['type']
                title = localized_text('hud.overview.title.4')
                row = f'{j["name"]}  ·  Toward berth {j["bay"] + 1:02d}.'
            else:
                title, row = localized_text('hud.overview.11'), localized_text('hud.overview.12')
            control_button, fn = localized_text('hud.overview.13'), lambda: self.open('operations')
        elif g.jobs:
            ready = next((j for j in g.jobs if j['status'] == 'ready'), None)
            available_sites = (('slipway', self.app.dry_focus), ('dock', self.app.bay_focus))
            focused = next((job for job in g.jobs if (job['location'], job['bay']) in available_sites), None)
            j = focused or g._job(self.yard_menu.current_project) or ready or g.jobs[0]
            title = j['name']
            variant = j['type']
            card_job = j
            progress = g.progress_fraction(j)
            control_button, fn = localized_text('hud.overview.14'), partial(self.select_job, j['id'])
        else:
            kind, variant = 'harbor', None
            title, row = localized_text('hud.overview.15'), f'{len(g.offers)} open offers.'
            control_button, fn = localized_text('hud.overview.16'), self.yard_menu.browse_offers
        y = self.h - self.PROJECT_CARD_FROM_BOTTOM
        # On a wide screen (1440 logical pixels at 1920 × 1080) the card grows so that a project's
        # status line is not cut; the camera controls keep the bottom right corner.
        extra = max(0.0, min(140.0, (self.w - 1180) * 0.55))
        width = 456 + extra
        self.hot.append((18, y, width, 143))
        self.guide_region('project', 18, y, width, 143)
        self.rect(22, y + 4, width, 143, p.SHADOW + '85')
        self.rect(18, y, width, 143, p.PANEL + 'F7')
        self.rect(18, y, width, 3, p.ACCENT)
        self.rect(333 + extra, y + 12, 129, 81, p.SURFACE)
        self.art(334 + extra, y + 13, 127, 79, kind, variant)
        if card_job is None:
            self.label(32, y + 15, title, 17, p.TEXT, True, 291 + extra)
            self.label(32, y + 42, row, 13, p.MUTED, wrap=291 + extra)
        else:
            project_title = self.fit_label(32, y + 15, 291 + extra, title, 17, p.TEXT, True)
            self.yard_menu.project_blocker_panel(32, y + 43, 291 + extra, card_job, two_lines=True)
        if progress is not None:
            self.bar(32, y + 83, 239 + extra, 4, progress)
            self.label(280 + extra, y + 76, f'{progress:.0%}', 11, p.ACCENT, True)
        primary_button = self.button(32, y + 101, 178, 30, control_button, fn, 'primary')
        if card_job is not None and project_title.node().getText() != title:
            self.explain_button(primary_button, title)
        if self.app.launch_focus is not None:
            self.button(
                218,
                y + 101,
                142,
                30,
                localized_text('hud.overview.button.6'),
                lambda: self.select_job(self.app.launch_focus),
            )
        else:
            self.button(218, y + 101, 153, 30, localized_text('hud.overview.button.7'), self.open_status)
        self._overview_camera_controls()

    def _overview_camera_controls(self):
        self.rect(self.w - 393, self.h - 114, 229, 30, p.BASE + 'E8')
        self.label(self.w - 381, self.h - 105, localized_text('camera.pointer'), 11, p.TEXT)
        self.button(
            self.w - 158,
            self.h - 114,
            140,
            30,
            localized_text('camera.caption').format(key=CAMERA_RETURN_KEY.upper()),
            self.app.general_view,
        )
        self.hot.append((self.w - 393, self.h - 114, 375, 30))
        self.guide_region('camera', self.w - 393, self.h - 114, 375, 30)

    def _worker_portrait(self, person, x, y):
        key = person.trade, person.n % 4, tuple(person.object_node.getScale()), person.category_pick
        if key not in self.worker_portraits:
            # Cache model variants, not the current pose or viewport size.
            if len(self.worker_portraits) >= 64:
                del self.worker_portraits[next(iter(self.worker_portraits))]
            self.worker_portraits[key] = _mesh_worker_portrait(person)
        self.rect(x, y, 84, 114, p.ART_PAPER)
        portrait = self.layer.attachNewNode(self.worker_portraits[key])
        portrait.setScale(84, 1, 114)
        portrait.setTwoSided(True)
        portrait.setLightOff(1)
        portrait.setFogOff(1)
        self._place(portrait, x, y)

    def _worker_task(self, profile):
        job_id = profile['job_id']
        job = self.game._job(job_id) if job_id is not None else None
        if job is None:
            return localized_text('hud.overview.button.4'), partial(self.open, 'operations'), profile['blocker']
        status = self.game.project_blocker(job, self.harbor_queue)
        if status['kind'] == 'shipment' and (order := self.game.stage_freight_bottleneck(job)):
            material = RESOURCE_INFO[order['key']]['label']
            detail = f'Waiting for {material} · Expected day {order["arrival"]}'
            return 'Open shipment', partial(self.yard_menu.open_today_freight, job_id, order['shipment_id']), detail
        if status['kind'] in ('materials', 'shipment'):
            return 'Open materials', partial(self.yard_menu.open_project_blocker, job_id, status), status['text']
        detail = status['text'] if status['waiting'] else profile['blocker']
        return 'Open project', partial(self.yard_menu.open_project_card, job_id), detail

    def _open_worker_task(self, index):
        profile = self.app.yard_staff.inspect(index, self.game)
        if profile is None:
            return
        _, action, _ = self._worker_task(profile)
        action()
        if self.tab:
            self.worker_card_return = self.game, index

    def _worker_card(self, person, profile):
        y = self.h - self.WORKER_CARD_FROM_BOTTOM
        self.rect(18, y, 448, 185, p.PANEL + 'F2')
        self.rect(18, y, 448, 3, p.ACCENT)
        self.hot.append((18, y, 448, 185))
        self._worker_portrait(person, 26, y + 15)
        self.fit_label(120, y + 11, 332, profile['name'], 19, p.TEXT, True)
        self.fit_label(120, y + 39, 332, profile['trade'] + '  ·  ' + profile['location'], 13, p.MUTED, True)
        self.fit_label(120, y + 61, 332, profile['project'], 13, p.TEXT)
        self.worker_caption = self.label(120, y + 81, '', 12, p.MUTED)
        self.worker_activity(person)
        caption, _, blocker = self._worker_task(profile)
        if blocker:
            self.fit_label(120, y + 104, 332, blocker, 12, p.WARNING, True)
        self.bar(30, y + 134, 424, 3, profile['progress'])
        self.button(30, y + 149, 118, 28, localized_text('hud.overview.button.3'), self.app.follow_worker)
        action = self.button(155, y + 149, 150, 28, caption, partial(self._open_worker_task, person.n), 'primary')
        if blocker:
            self.explain_button(action, blocker)
        self.button(
            312,
            y + 149,
            142,
            28,
            localized_text('camera.caption').format(key=CAMERA_RETURN_KEY.upper()),
            self.app.general_view,
        )

    def worker_activity(self, p):
        if self.worker_caption is None or self.worker_caption.isEmpty():
            return
        profile = self.app.yard_staff.inspect(p.n, self.game)
        if not profile:
            return
        display_caption = profile['activity']
        if profile.get('progress', 0):
            display_caption += f'  ·  {profile["progress"]:.0%}'
        if self.worker_caption.node().getText() != display_caption:
            self.worker_caption.node().setText(display_caption)
            width = max(1.0, self.worker_caption.node().getWidth())
            self.worker_caption.setScale(min(12, 332.0 / width))
