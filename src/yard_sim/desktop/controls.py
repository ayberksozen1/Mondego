"""Keyboard and mouse controls, picking objects in the scene, tooltips and camera placement."""

import math
from functools import partial

from panda3d.core import (
    Point3,
)

from yard_sim.catalogs.facilities import BUILDINGS, SUPPORT_BUILDINGS
from yard_sim.catalogs.sustainability import GREEN_INSTALLATIONS
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.resources import localized_text
from yard_sim.scene.construction import _yard_ray_box
from yard_sim.scene.harbor import HarborScene
from yard_sim.ui.style import CAMERA_RETURN_KEY


class _AppControls:
    """Bind the controls and turn pointer input into actions."""

    def bind_controls(self):
        self.accept('f11', self.toggle_fullscreen)
        for key in ('left', 'right', 'up', 'down', 'a', 'd', 'w', 's'):
            self.keys[key] = False
            event_record = 'arrow_' + key if key in ('left', 'right', 'up', 'down') else key
            self.accept(event_record, self.key_state, [key, True])
            self.accept(event_record + '-up', self.key_state, [key, False])
        self.accept('mouse3', self.start_drag)
        self.accept('mouse3-up', self.stop_drag)
        self.accept('mouse1', self.pick)
        self.accept('mouse1-up', self.hud.stop_boat_catalogue_drag)
        self.accept('wheel_up', self.zoom, [0.90])
        self.accept('wheel_down', self.zoom, [1 / 0.90])
        self.accept('n', self.next_day)
        self.accept('space', self.toggle_auto)
        self.accept(CAMERA_RETURN_KEY, self.general_view)
        self.accept('f5', self.save)
        self.accept('f9', self.ask_load)
        self.accept('escape', self.escape)
        self.accept('backspace', self.menu_backspace)
        self.accept('f1', self.toggle_help)
        self.accept('g', self.toggle_screen_guide)
        self.accept('m', self.toggle_harbor_audio)
        for s in (1, 2, 4):
            self.accept(str(s), self.set_speed, [s])

    def toggle_harbor_audio(self):
        if self.hud.modal != 'search' and self.yard_audio.toggle():
            self.hud.refresh()

    def menu_backspace(self):
        if self.hud.modal != 'search':
            self.hud.back()

    def key_state(self, key, down):
        if not down or self.hud.modal != 'search':
            if down and self.normal_view():
                self._cancel_construction_focus()
            self.keys[key] = down

    def normal_view(self):
        return not self.hud.modal

    def general_view(self):
        if self.normal_view():
            self.reset_camera()

    def toggle_help(self):
        if self.normal_view():
            if self.hud.tab == 'help':
                self.hud.back()
            else:
                self.hud.open_help()

    def toggle_screen_guide(self):
        if self.hud.modal == 'screen-guide':
            self.hud.dismiss()
        elif self.normal_view() and self.hud.modal in ('', 'game-menu'):
            self.hud.open_screen_guide()

    def escape(self):
        h = self.hud
        if h.modal or h.tab or h.navigation_history or h.interrupted_view is not None:
            h.back()
        else:
            h.open_help()

    def mouse_xy(self):
        if self.mouseWatcherNode and self.mouseWatcherNode.hasMouse():
            p = self.mouseWatcherNode.getMouse()
            return ((p.x + 1) * self.hud.w / 2, (1 - p.y) * self.hud.h / 2)
        return None

    def start_drag(self):
        pos = self.mouse_xy()
        if self.normal_view() and pos and not self.hud.over_ui(*pos):
            self._cancel_construction_focus()
            self.drag = pos

    def stop_drag(self):
        self.drag = None

    def zoom(self, factor):
        if not self.normal_view():
            return
        pos = self.mouse_xy()
        if pos is None or self.hud.scroll_boat_catalogue(pos, -1 if factor < 1 else 1):
            return
        if not self.hud.over_ui(*pos):
            self._cancel_construction_focus()
            aspect, lens_factor = self._camera_film_proportions()
            minimum = min(self.view_span, 12.0 if self.worker_focus else 16.0)
            maximum = max(self.view_span, self._camera_max_opening(aspect, lens_factor))
            self.view_span = max(minimum, min(maximum, self.view_span * factor))

    def pointed_object(self):
        "Intersect the mouse ray with building facades and the dock plane."
        pos = self.mouse_xy()
        if not pos or not self.normal_view() or self.drag is not None or self.hud.over_ui(*pos):
            return None
        near_clip, far_clip = Point3(), Point3()
        if not self.port_lens.extrude(self.mouseWatcherNode.getMouse(), near_clip, far_clip):
            return None
        a = self.render.getRelativePoint(self.cam, near_clip)
        b = self.render.getRelativePoint(self.cam, far_clip)
        direction_vector = b - a
        target_points = []
        for key, upgrade_level, world_bounds in self.structure_volumes:
            if key in SUPPORT_BUILDINGS:
                if upgrade_level != self.game.support_buildings[key]['level']:
                    continue
                kind = 'support_station'
            elif key in self.harbor_scene.WORKSHOP_SITES:
                if upgrade_level > self.game.shop_levels[key]:
                    continue
                kind = 'setor'
            else:
                if upgrade_level > self.game.buildings[key]:
                    continue
                kind = 'building'
            distance = _yard_ray_box(a, direction_vector, world_bounds)
            if distance is not None:
                target_points.append((distance, kind, key))
        target_points.extend(self.harbor_scene.maintenance_scene.hits(a, direction_vector))
        target_points.extend(self.harbor_scene.green_facility_hits(a, direction_vector, self.game))
        if hit := self.harbor_scene.facility_construction_scene.surface_hit(a, direction_vector, self.render):
            target_points.append(hit)
        for identity, site in self._facility_worksites():
            if bounds := site.get('pick_bounds'):
                distance = _yard_ray_box(a, direction_vector, bounds)
                if distance is not None:
                    target_points.append((distance, 'facility_construction', identity))
        if abs(direction_vector.z) > 1e-6:
            for kind, count, locate, level in (
                ('dock', self.game.bays, self.harbor_scene.bay_position, 0.70),
                ('slipway', self.game.slipways, self.harbor_scene.cradle_position, 3.15),
            ):
                dist = (level - a.z) / direction_vector.z
                p = a + direction_vector * dist
                for i in range(count):
                    x, y, _ = locate(i)
                    capacity_element = 'dock' if kind == 'dock' else 'slipway'
                    spec = self.game.yard_capacity(capacity_element)
                    left = max(5.15, spec['beam'] / 2 + 1.30)
                    right = max(4.50, spec['beam'] / 2 + 0.55)
                    usable_range = 8.75 if not self.game.yard_capacity_levels[capacity_element] else spec['length'] / 2
                    if x - left <= p.x <= x + right and abs(p.y - y) <= usable_range:
                        target_points.append((dist, kind, i))
            for project in self.game.jobs:
                if project['location'] == 'drydock':
                    kind = 'drydock'
                elif project['location'] == 'dock' and HarborScene.berth_site(project, project['bay']) == 'deep_berth':
                    kind = 'deep_berth'
                else:
                    continue
                x, y, z = self.harbor_scene.job_position(project)
                distance = (z + 1.35 - a.z) / direction_vector.z
                hit = a + direction_vector * distance
                vessel = BOAT_TYPES[project['type']]
                if (
                    0 <= distance <= 1
                    and abs(hit.x - x) <= vessel['beam'] * 0.55 + 0.65
                    and abs(hit.y - y) <= vessel['length'] * 0.5 + 1.0
                ):
                    target_points.append((distance, kind, project['id']))
        closest = min(target_points) if target_points else None
        person = self.yard_staff.pick(self.mouseWatcherNode.getMouse())
        if person is not None:
            worker = self.yard_staff.crew_panel[person]
            anchor_point = worker.object_node.getPos(self.render)
            if closest and closest[1] in ('service_scene', 'facility_construction'):
                # The crew's screen-space pick halo must not hide a physical sign.
                x, y, z = anchor_point
                worker_hit = _yard_ray_box(
                    a, direction_vector, ((x - 0.33, x + 0.33), (y - 0.27, y + 0.27), (z, z + 1.87))
                )
                if worker_hit is None or worker_hit >= closest[0]:
                    return closest[1:]
            anchor_point.z += 0.85
            t = (anchor_point - a).dot(direction_vector) / direction_vector.lengthSquared()
            # Solid buildings and service signs hide people standing behind them.
            if not any(
                kind
                in ('setor', 'building', 'support_station', 'service_scene', 'green_facility', 'facility_construction')
                and d < t - 0.002
                for d, kind, key in target_points
            ):
                return 'person', person
        return closest[1:] if closest else None

    def job_at(self, kind, index):
        if kind in ('drydock', 'deep_berth'):
            return self.game._job(index)
        return next(
            (
                job
                for job in self.game.jobs
                if job['location'] == kind
                and job['bay'] == index
                and (kind != 'dock' or HarborScene.berth_site(job, index) == 'dock')
            ),
            None,
        )

    def pick(self):
        position = self.mouse_xy()
        if self.hud.modal == 'game-menu':
            if position is not None and not self.hud.game_menu_contains(position):
                self.hud.dismiss()
            return
        if self.hud.start_boat_catalogue_drag(position) or self.hud.follow_button_help(position):
            return
        if self.hud.yard_status_markers.activate(position):
            return
        hit = self.pointed_object()
        if hit is None:
            return
        kind, key = hit
        if kind == 'service_scene':
            self.hud.yard_menu.open_equipment_maintenance(self.harbor_scene.maintenance_scene.route(key))
        elif kind == 'green_facility':
            self.hud.open('facilities', 3, green_choice=key)
        elif kind == 'facility_construction':
            self.hud.yard_menu.open_construction_site(*key)
        elif kind == 'person':
            self.follow_worker(key)
        elif kind == 'setor':
            self.hud.yard_menu.open_workshop(key)
        elif kind == 'support_station':
            on_open = partial(self.hud.yard_menu.select_support_facility, key)
            self.hud.open('facilities', on_open=on_open)
        elif kind == 'building':
            on_open = partial(self.hud.yard_menu.select_building, key)
            self.hud.open('facilities', on_open=on_open)
        else:
            job = self.job_at(kind, key)
            if job:
                self.hud.select_job(job['id'])
            elif kind == 'slipway':
                self.hud.yard_menu.browse_offers()
            else:
                self.hud.open('operations')

    def update_tooltip(self):
        position = self.mouse_xy()
        # A moving worker can enter a stationary pointer between frame updates.
        query = position, self.hud.layer
        if query == self._tooltip_query and self.elapsed < self._tooltip_next_at:
            return
        self._tooltip_query = query
        self._tooltip_next_at = self.elapsed + 0.05
        if hint := self.hud._button_help_at(position):
            self.hud.hover_tip(position, hint[4])
            return
        if text := self.hud.yard_status_markers.tooltip(position):
            self.hud.hover_tip(position, text)
            return
        hit = self.pointed_object()
        if not hit:
            self.hud.hover_tip(None, '')
            return
        kind, key = hit
        if kind == 'service_scene':
            display_caption = self.harbor_scene.maintenance_scene.caption(key, self.game)
        elif kind == 'facility_construction':
            site = self.harbor_scene.facility_construction_view(*key)
            phase = localized_text(f'construction.phase.{site["phase"]}')
            display_caption = localized_text('site.tooltip').format(
                name=site['name'], phase=phase, day=site['ready_day']
            )
        elif kind == 'green_facility':
            status = self.hud.yard_menu.facility_status(key)
            display_caption = f'{GREEN_INSTALLATIONS[key]["label"]} · {status} ›'
        elif kind == 'person':
            profile = self.yard_staff.inspect(key, self.game)
            display_caption = f'{profile["name"]}  ·  {profile["trade"]}  ›'
        elif kind == 'setor':
            display_caption = f'{self.harbor_scene.SHOP_DISPLAY_NAMES[key]}  ·  Level {self.game.shop_levels[key]}  ›'
        elif kind == 'support_station':
            display_caption = f'{SUPPORT_BUILDINGS[key]["label"]} · Level {self.game.support_buildings[key]["level"]} ›'
        elif kind == 'building':
            display_caption = f'{BUILDINGS[key]["name"]}  ·  Level {self.game.buildings[key]}  ›'
        else:
            job = self.job_at(kind, key)
            if kind == 'drydock':
                place = 'Dry dock'
            elif kind == 'deep_berth':
                place = 'Deep-water berth'
            else:
                label = (
                    localized_text('yard_app.update_tooltip.location.1')
                    if kind == 'slipway'
                    else localized_text('yard_app.update_tooltip.location.2')
                )
                place = f'{label} {key + 1:02d}'
            if job:
                status = job['name']
            elif kind == 'dock' and key in self.game._occupied_positions('dock'):
                status = localized_text('refit.world.reserved')
            else:
                status = localized_text('yard_scene.update_occupancy.2')
            display_caption = f'{place}  ·  {status}  ›'
        self.hud.hover_tip(position, display_caption)

    def place_camera(self, dt, *, snap_panel_offset=False):
        # The orthographic camera preserves the diorama's proportions at every zoom level.
        motion = self.vessel_scene.motion_for(self.launch_focus)
        if motion is not None:
            pos = self.vessel_scene.world_position(self.launch_focus)
            if pos is not None:
                focus_ahead = 0.0
                if motion['animation_phase'] == 'floating_out':
                    length = BOAT_TYPES[motion['vessel_type']]['length']
                    focus_ahead = (
                        0.31 * length * (1.0 - self.harbor_scene._ease_motion(motion['animation_time'], 7.0, 13.5))
                    )
                elif motion['animation_phase'] == 'sailing':
                    focus_ahead = 2.0
                self.target_point = (pos[0] + 1.4, pos[1] + 0.65 - focus_ahead, pos[2] + 2.1)
        elif self.launch_focus is not None:
            job_id, self.launch_focus = self.launch_focus, None
            self.focus_job(job_id, preserve_construction=True)
            self.hud.refresh()
        self._update_refit_worksite_camera()
        snap_panel_offset = self._fit_mega_worksite_camera() or snap_panel_offset
        if self.worker_focus is not None:
            p = self.worker_focus
            if p.duty_assignment is not None and not p.object_node.isEmpty() and not p.object_node.isHidden():
                self.target_point = (p.x + 1.1, p.y + 0.15, p.object_node.getZ() + 1.25)
                self.hud.worker_activity(p)
            elif self.normal_view() and self.drag is None and not any(self.keys.values()):
                self.reset_camera(preserve_construction=True)
            else:
                self.worker_focus = None
                self.hud.refresh()
        if self.trial_replay is not None:
            replay = self.trial_replay
            x, y, z = replay.ship.getPos()
            target_height = replay.focus_height
            self.target_point = (x, y, z + target_height)
            snap_panel_offset = self._fit_trial_camera(replay, target_height) or snap_panel_offset
        snap_panel_offset = self._follow_delivery_departure() or snap_panel_offset
        self._follow_waste_tanker()
        self._follow_fire_response()
        snap_panel_offset = self._reframe_construction_site() or snap_panel_offset
        self._update_construction_camera(dt)
        self.vertical_elevation = max(14.0, min(72.0, self.vertical_elevation))
        self.heading_angle %= 360.0
        a, e = math.radians(self.heading_angle), math.radians(self.vertical_elevation)
        x, y, z = self.target_point
        # Stand in the service aisle for a close view through a doorway. Back
        # away smoothly when the player zooms out or pans across the yard.
        apron_view = 0.0
        anchor = None
        fire = self.harbor_scene.fire_response
        if self.building_focus == 'fire_station' or (self._fire_focus and fire.level):
            anchor = self.harbor_scene.SUPPORT_BUILDING_SITES['fire_station']
        elif self.building_focus in self.harbor_scene.WORKSHOP_SITES:
            anchor = self.harbor_scene.WORKSHOP_SITES[self.building_focus]
        if anchor is not None:
            apron_view = (1.0 - self.harbor_scene._ease_motion(math.dist((x, y), anchor), 7.0, 18.0)) * (
                1.0 - self.harbor_scene._ease_motion(self.view_span, 21.0, 32.0)
            )
        r = self.CAMERA_DISTANCE + (5.8 - self.CAMERA_DISTANCE) * apron_view
        sine, cosine = math.sin(e), math.cos(e)
        self.camera.setPos(x + r * math.sin(a) * cosine, y - r * math.cos(a) * cosine, z + r * sine)
        self.camera.lookAt(x, y, z)
        aspect, lens_factor = self._camera_film_proportions()
        max_opening = self._camera_max_opening(aspect, lens_factor)
        self.view_span = min(self.view_span, max_opening)
        self._camera_opening = min(self._camera_opening, max_opening)
        remaining = self.view_span - self._camera_opening
        if dt <= 0.0 or abs(remaining) < 0.015:
            self._camera_opening = self.view_span
        else:
            blend = 1.0 - math.exp(-self.CAMERA_ZOOM_RATE * dt)
            self._camera_opening += remaining * blend
        width = self._camera_opening * lens_factor
        height = width / aspect
        self.port_lens.setFilmSize(width, height)
        self.harbor_scene.fit_status_signs(self._camera_opening)
        # Bottom orthographic rays may meet the sea behind the eye at shallow tilt.
        # Extend the near depth instead of moving the eye or changing the water geometry.
        foreground = r + (z - self.CAMERA_FOREGROUND_TOP - height * 0.5 * cosine) / sine
        near = min(1.0, math.floor(foreground - 2.0))
        near += (0.08 - near) * apron_view
        if self.port_lens.getNear() != near:
            self.port_lens.setNearFar(near, self.CAMERA_FAR_DEPTH)
        trial_replay = self.trial_replay is not None
        if self.hud.tab or trial_replay:
            uncovered = self._camera_uncovered_width(trial_replay=trial_replay)
            row_offset = (1.0 - uncovered) * width * 0.5
        else:
            row_offset = 0.0
        offset_blend = 1.0 if snap_panel_offset else min(1.0, dt * 6)
        self.slide += (row_offset - self.slide) * offset_blend
        self.port_lens.setFilmOffset(self.slide, 0)
        self.hud.yard_status_markers.place()
