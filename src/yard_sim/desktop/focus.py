"""Camera shortcuts that focus on a berth, a project, a building or an event, and follow it."""

import math
from itertools import product

from panda3d.core import (
    Point3,
)

from yard_sim.catalogs.facilities import SUPPORT_BUILDINGS
from yard_sim.scene.harbor import HarborScene
from yard_sim.scene.sea_trials import _TrialReplay


class _AppFocus:
    """Focus and follow the camera on yard objects and events."""

    def focus_bay(self, item_index, *, preserve_construction=False):
        if not 0 <= item_index < self.game.bays:
            return
        self.worker_focus = self.dry_focus = self.launch_focus = self.building_focus = None
        self.bay_focus = item_index
        afloat, reserved = self.game.berth_assignments()
        owner = afloat.get(item_index) or reserved.get(item_index)
        if owner and self.harbor_scene.berth_site(owner, item_index) == 'deep_berth':
            x, y, z = self.harbor_scene.MEGA_QUAY
            self.target_point = (x, y, z + 2.6)
            self._set_camera_view(35, 26, 81.0, preserve_construction=preserve_construction)
            if item_index in afloat:
                self._mega_camera_focus = owner['id'], None
            return
        x, y, z = self.harbor_scene.bay_position(item_index)
        self.target_point = (x, y + 1, z + 1.5)
        self._set_camera_view(
            34,
            25,
            32 + 10 * self.harbor_scene.capacity_level_panel('dock'),
            preserve_construction=preserve_construction,
        )

    def focus_dry(self, item_index, *, preserve_construction=False):
        if not 0 <= item_index < self.game.slipways:
            return
        self.worker_focus = self.bay_focus = self.launch_focus = self.building_focus = None
        self.dry_focus = item_index
        x, y, z = self.harbor_scene.cradle_position(item_index)
        self.target_point = (x, y, z + 1)
        self._set_camera_view(
            32,
            26,
            39 + 6 * self.harbor_scene.capacity_level_panel('slipway'),
            preserve_construction=preserve_construction,
        )

    def focus_job(self, job_id, *, preserve_construction=False):
        job = self.game._job(job_id)
        if job is None:
            return
        if self.vessel_scene.motion_for(job_id):
            self.watch_launch(job_id, preserve_construction=preserve_construction)
        elif job['location'] == 'slipway':
            self.focus_dry(job['bay'], preserve_construction=preserve_construction)
        elif job['location'] == 'drydock' or job.get('mega_build') or job.get('mega_refit'):
            self.worker_focus = self.bay_focus = self.dry_focus = self.launch_focus = self.building_focus = None
            x, y, z = self.harbor_scene.job_position(job)
            self.target_point = (x, y, z + 2.6)
            self._set_camera_view(35, 26, 81.0, preserve_construction=preserve_construction)
            self._mega_camera_focus = job_id, None
        else:
            self.focus_bay(job['bay'], preserve_construction=preserve_construction)
        if job.get('refit') and self.launch_focus is None:
            self._refit_worksite_focus = job_id, job['location'], job['bay']

    def _fit_mega_worksite_camera(self):
        """Fit the displayed hull between the window edge and the project's panel."""
        tracking = self._mega_camera_focus
        if tracking is None or self.trial_replay is not None or self._construction_origin is not None:
            return False
        job_id, previous = tracking
        record = self.vessel_scene.visual_jobs.get(job_id)
        if record is None or record['hull_mesh'] is None or record['object_node'].isHidden():
            return False
        uncovered = self._camera_uncovered_width() if self.hud.tab else 1.0
        stamp = (self.getAspectRatio(), uncovered, record['hull_mesh'], record['location'], record['bay'])
        if stamp == previous:
            return False
        bounds = record['hull_mesh'].getTightBounds(self.render)
        if bounds is None:
            return False
        self.target_point, _, _, opening = self._construction_bounds_pose(
            *bounds, self.heading_angle, self.vertical_elevation, 81.0, uncovered=uncovered
        )
        self.view_span = self._camera_opening = opening
        self._mega_camera_focus = job_id, stamp
        return True

    def _update_refit_worksite_camera(self):
        if self._refit_worksite_focus is None or not self.normal_view():
            return
        job_id, location, bay = self._refit_worksite_focus
        job = self.game._job(job_id)
        if job is None:
            self._refit_worksite_focus = None
            return
        if (job['location'], job['bay']) == (location, bay) or self._construction_shot is not None:
            return
        transfers = self.vessel_scene.refit_transfers
        if transfers.owns(job_id) or any(
            event['id'] > transfers.seen and event['job_id'] == job_id and event['kind'] in transfers.WORK_MOVEMENTS
            for event in self.game.yard_events
        ):
            return
        self.focus_job(job_id, preserve_construction=True)
        self.hud.refresh()

    def canoe_guide_subject(self, step):
        """The first canoe's land worksite, while the player is following its guide."""
        if not self.normal_view() or not self.hud.yard_menu.first_delivery_guide_active():
            return None
        if step['kind'] in ('fire', 'strike', 'outsource_wait'):
            return None
        job = self.game._job(step['identity'])
        if job and job['type'] == 'canoe_3' and job['location'] == 'slipway' and not job.get('refit'):
            return job
        return None

    def _canoe_guide_camera_available(self):
        return (
            self.normal_view()
            and self.drag is None
            and not any(self.keys.values())
            and self.launch_focus is None
            and self.trial_replay is None
            and not self._fire_focus
            and self._delivery_departure_view is None
            and not self.vessel_scene.refit_transfer_panel
            and not self.vessel_scene.refit_transfers.active
        )

    def show_canoe_guide_worksite(self):
        if not self._canoe_guide_camera_available():
            return False
        job = self.canoe_guide_subject(self.game.first_delivery_step())
        if job is None:
            return False
        self.worker_focus = self.bay_focus = self.building_focus = None
        self.dry_focus = job['bay']
        x, y, z = self.harbor_scene.job_position(job)
        stage = job['stage']
        heading, elevation = ((34.0, 47.0), (27.0, 49.0), (31.0, 60.0), (34.0, 46.0))[min(stage, 3)]
        if stage == 1:
            # Frame the blank and shaped blade beside the hull on the installation shift.
            side = -1 if job['bay'] == 0 else 1
            x, y, z = x + side * 2.45, y + 1.9 + job['bay'], z - 0.42
            width, height, minimum = 7.8, 5.5, 12.8
        else:
            z += 0.22
            width, height, minimum = 4.6, 3.8, 8.4
        uncovered = self._camera_uncovered_width() if self.hud.tab else 1.0
        opening = self._camera_fitted_opening(width, height, minimum, max(0.25, uncovered))
        self.target_point = x, y, z
        self._set_camera_view(heading, elevation, opening, preserve_construction=True)
        self.place_camera(0.0, snap_panel_offset=True)
        return True

    def advance_canoe_guide(self):
        """Advance the chosen guide step and frame a changed worksite once."""
        g, h = self.game, self.hud
        job = self.canoe_guide_subject(g.first_delivery_step())
        if job is None:
            return False
        day, stage, ident = g.day, job['stage'], job['id']
        view = h.tab, h.yard_menu.section_positions.get(h.tab)
        guide_camera = (
            self._canoe_guide_camera_available()
            and self.worker_focus is None
            and self._construction_shot is None
            and not self._waste_tanker_focus
            and not self.auto
        )
        result = self.next_day()
        if (
            not guide_camera
            or g.day == day
            or not self.normal_view()
            or h.interrupted_view is not None
            or view != (h.tab, h.yard_menu.section_positions.get(h.tab))
        ):
            return result
        if self.vessel_scene.motion_for(ident):
            if self.launch_focus is None:
                self.watch_launch(ident, preserve_construction=True)
                self.place_camera(0.0, snap_panel_offset=True)
        elif job['stage'] != stage:
            self.show_canoe_guide_worksite()
        return result

    def _facility_worksites(self):
        harbor = self.harbor_scene
        yield from harbor.facility_construction_scene.active.items()
        for kind in ('breakwater', 'dry_dock'):
            if site := harbor.facility_construction_view(kind):
                yield (kind, None), site

    def _construction_site_pose(self, site):
        lower, upper = zip(*site['bounds'])
        return self._construction_bounds_pose(
            lower, upper, 29.0, 43.0, 16.0, reserve_overview_card=site['kind'] == 'breakwater'
        )

    def _scene_frame_stamp(self):
        return self.game.day, self.getAspectRatio(), self.hud.w

    def _reframe_construction_site(self):
        tracking = self._construction_site_focus
        stamp = self._scene_frame_stamp()
        if (
            tracking is None
            or tracking[2] == stamp
            or self._construction_origin is not None
            or not self.normal_view()
            or self.hud.interrupted_view is not None
        ):
            return False
        kind, key, _ = tracking
        site = self.harbor_scene.facility_construction_view(kind, key)
        if site is None:
            self._construction_site_focus = None
            return False
        self.target_point, self.heading_angle, self.vertical_elevation, self.view_span = self._construction_site_pose(
            site
        )
        self._camera_opening = self.view_span
        self._construction_site_focus = kind, key, stamp
        return True

    def focus_construction_site(self, kind, key=None):
        if not self.normal_view():
            return
        site = self.harbor_scene.facility_construction_view(kind, key)
        if site is None:
            return
        self.auto = False
        self.worker_focus = self.bay_focus = self.dry_focus = self.launch_focus = self.building_focus = None
        self.target_point, heading, elevation, opening = self._construction_site_pose(site)
        self._set_camera_view(heading, elevation, opening)
        self._construction_site_focus = kind, key, self._scene_frame_stamp()
        self.place_camera(0.0, snap_panel_offset=True)
        self.hud.refresh()

    def focus_waste_tanker(self):
        tanker = self.vessel_scene.waste_tanker
        if not self.normal_view() or tanker.watch_position is None:
            return
        self.worker_focus = self.bay_focus = self.dry_focus = self.launch_focus = self.building_focus = None
        self._set_camera_view(-33.0, 34.0, 42.0, preserve_construction=True)
        self._waste_tanker_focus = True
        self.hud.open('', automatic_load=True)
        self.place_camera(0.0)

    def _follow_waste_tanker(self):
        if not self._waste_tanker_focus or not self.normal_view():
            return
        tanker = self.vessel_scene.waste_tanker
        position = tanker.watch_position
        if position is None:
            self._waste_tanker_focus = False
            x, y = tanker.BERTH
        else:
            x, y, _ = position
        self.target_point = (x + 1.2, y, 2.0)

    def focus_security(self):
        gate_y = self.harbor_scene.SECURITY_GATE_Y
        self._focus_security_zone((30.15, gate_y - 3.3, 3.45), -24.0, 33.0, 29.0)

    def focus_lighthouse(self):
        if self.game.dry_dock_ready:
            self._focus_security_zone((62.7, -90.0, 4.8), 29.0, 39.0, 46.0)
        else:
            self._focus_security_zone((33.5, -13.0, 3.2), 29.0, 39.0, 36.0)

    def focus_naval_patrol(self):
        if self.game.naval_security_status()['active']:
            self._focus_security_zone((22.55, 6.0, 2.5), 30.0, 33.0, 14.0)

    def _focus_security_zone(self, target, heading, elevation, opening):
        if not self.normal_view():
            return
        self.worker_focus = self.bay_focus = self.dry_focus = self.launch_focus = self.building_focus = None
        self.target_point = target
        self._set_camera_view(heading, elevation, opening)
        self.place_camera(0.0)
        self.hud.refresh()

    def focus_sea_weather(self, *, preserve_construction=False):
        if not self.normal_view():
            return
        self.worker_focus = self.bay_focus = self.dry_focus = self.launch_focus = self.building_focus = None
        event = self.harbor_scene.current_waterspout(self.game)
        if event:
            x, y, _ = self.harbor_scene.waterspout_position(event, self.elapsed)
            self.target_point = (x - 2.5, y + 1.5, 13.3)
            self._set_camera_view(25.0, 24.0, 77.0, preserve_construction=preserve_construction)
        else:
            self.target_point = (-9.0, -32.0, 1.5)
            self._set_camera_view(26.0, 37.0, 110.0, preserve_construction=preserve_construction)
        self.place_camera(0.0)
        if self.hud.tab:
            self.hud.open('', automatic_load=True)
        else:
            self.hud.refresh()

    def watch_theft(self, *, preserve_construction=False):
        if not self.normal_view() or not self.yard_staff.theft_scene.start(self.game, self.elapsed):
            return
        self.auto = False
        self.worker_focus = self.bay_focus = self.dry_focus = self.launch_focus = self.building_focus = None
        self.target_point = (1.7, 8.6, 2.9)
        self._set_camera_view(14, 43, 31, preserve_construction=preserve_construction)
        self.place_camera(0)

    def watch_fire(self, *, preserve_construction=False):
        if not self.normal_view():
            return
        response = self.harbor_scene.fire_response
        # A player can select the response on the same tick that advances the shift.
        if response.seen != self.game.fire['started_day']:
            response.update(self.game, self.elapsed, 0.0)
        if response.watch_button_key is None:
            return
        self.worker_focus = self.bay_focus = self.dry_focus = self.launch_focus = self.building_focus = None
        self._set_camera_view(-46.0, 47.0, 34.0, preserve_construction=preserve_construction)
        self._fire_focus = response.age is not None
        self.target_point = (-15.4, 10.2, 4.1)
        self.hud.open('', automatic_load=True)
        self.place_camera(0.0)

    def _follow_fire_response(self):
        if not self._fire_focus:
            return
        response = self.harbor_scene.fire_response
        workshop = (-15.4, 10.2, 4.1)
        follow_truck = response.phase in ('alarm', 'approach') or (response.level and response.phase == 'withdraw')
        if follow_truck:
            if response.phase == 'alarm':
                x, y = response.dispatch_origin()
                z = self.harbor_scene.road_elevation(y)
            else:
                x, y, z = response.trucks[0][0].getPos(self.render)
            distance = math.dist((x, y), response.PARKING[0])
            follow = self.harbor_scene._ease_motion(distance, 1.0, 13.0)
            self.target_point = tuple(a + (b - a) * follow for a, b in zip(workshop, (x, y, z + 1.6)))
            if response.level:
                # Look into the bays when the engine crosses the doors in either direction.
                away = self.harbor_scene._ease_motion(math.dist((x, y), response.dispatch_origin()), 6.0, 23.0)
                self.heading_angle = 10.0 - 56.0 * away
                self.vertical_elevation = 22.0 + 25.0 * away
                self.view_span = 16.0 + 18.0 * away
        else:
            self.target_point = workshop
        if response.age is None:
            self._fire_focus = False
            if response.level:
                self.building_focus = 'fire_station'

    def watch_launch(self, job_id, *, preserve_construction=False):
        self.worker_focus = self.bay_focus = self.dry_focus = self.building_focus = None
        self.launch_focus = job_id
        job = next((job for job in self.game.jobs if job['id'] == job_id), None)
        large = job and (job.get('mega_build') or job.get('mega_refit'))
        opening = 83.0 if large else 31 + 8 * self.harbor_scene.capacity_level_panel('slipway')
        elevation = 35 if large else 25
        self._set_camera_view(31, elevation, opening, preserve_construction=preserve_construction)

    def watch_delivery_departure(self, job_id, *, assisted=False):
        previous = self.target_point, self.heading_angle, self.vertical_elevation, self.view_span
        opening = self._camera_opening
        self.worker_focus = self.bay_focus = self.dry_focus = self.launch_focus = self.building_focus = None
        camera = previous[1:] if assisted else (34.0, 27.0, 18.0)
        self._set_camera_view(*camera, preserve_construction=True)
        self._camera_opening = opening
        self._delivery_departure_view = job_id, previous, {} if assisted else None

    def _follow_delivery_departure(self):
        if self._delivery_departure_view is None or not self.normal_view():
            return False
        job_id, previous, boxes = self._delivery_departure_view
        fleet = self.vessel_scene
        if boxes is None:
            position = fleet.departure_position(job_id) or fleet.world_position(job_id)
            if position is not None:
                x, y, z = position
                self.target_point = x, y - 0.82, z + 0.92
                return False
        else:
            transfer = fleet.refit_transfers
            refit = transfer.motion_for(job_id)
            if refit and refit['event']['kind'] == 'refit_departure':
                ship, tug = refit['ship'], refit.get('tug')
            elif record := next((row for row in fleet.recent_launches if row['id'] == job_id), None):
                ship, tug = record['object_node'], record.get('tug')
            else:
                ship = tug = None
            points = []
            for node in (ship, tug):
                if node is None or node.isEmpty() or node.isHidden():
                    continue
                if node not in boxes:
                    bounds = node.getTightBounds(node)
                    if bounds is None:
                        continue
                    lo, hi = bounds
                    boxes[node] = tuple(Point3(*corner) for corner in product(*zip(lo, hi)))
                points.extend(self.render.getRelativePoint(node, corner) for corner in boxes[node])
            if points:
                lower = tuple(min(axis) for axis in zip(*points))
                upper = tuple(max(axis) for axis in zip(*points))
                uncovered = self._camera_uncovered_width() if self.hud.tab else 1.0
                pose = self._construction_bounds_pose(lower, upper, 35.0, 30.0, 44.0, uncovered=uncovered)
                self.target_point, self.heading_angle, self.vertical_elevation, self.view_span = pose
                self._camera_opening = self.view_span
                return True
            # A queued refit or pending berth move must first acquire its own
            # animated hull. Keep the original camera while another boat moves.
            if (
                job_id in fleet.visual_jobs
                or job_id in fleet.pending_departures
                or transfer.owns(job_id)
                or any(
                    event['id'] > transfer.seen and event['job_id'] == job_id and event['kind'] == 'refit_departure'
                    for event in self.game.yard_events
                )
            ):
                return False
        self._delivery_departure_view = None
        current = self.target_point, self.heading_angle, self.vertical_elevation, self.view_span
        self._construction_priority_until = self.elapsed
        self._set_construction_shot(None, current, previous)
        return False

    def _fit_trial_camera(self, replay, target_height):
        stamp = self._scene_frame_stamp()
        if self._trial_replay_frame_stamp == stamp:
            return False
        lower, upper = replay.hull_bounds
        radius_x = max(abs(lower.x), abs(upper.x))
        radius_y = max(abs(lower.y), abs(upper.y))
        radius_z = max(abs(lower.z - target_height), abs(upper.z - target_height))
        # Include the full turn and the slight change in footprint from pitch and roll.
        diameter = 2.0 * math.hypot(radius_x, radius_y) + 0.06 * radius_z
        rise = math.radians(self.vertical_elevation)
        height = diameter * math.sin(rise) + 2.0 * radius_z * math.cos(rise)
        self.view_span = self._camera_opening = self._camera_fitted_opening(
            diameter, height, replay.minimum_opening, self._camera_uncovered_width(trial_replay=True)
        )
        self._trial_replay_frame_stamp = stamp
        return True

    def watch_trial_replay(self, job_id, attempt):
        if not self.normal_view():
            return
        job = self.game._job(job_id) or next(
            (row for row in reversed(self.game.completed) if row['id'] == job_id), None
        )
        if job is None:
            return
        report = next(
            (
                row
                for row in job['engineering']['reports']
                if row['attempt'] == attempt and row['rows'] and row['source'] in ('sea_trial', 'external_inspection')
            ),
            None,
        )
        if report is None:
            return
        self.trial_replay = _TrialReplay(self, job, report)
        self.auto, self.drag = False, None
        self.worker_focus = self.bay_focus = self.dry_focus = self.launch_focus = self.building_focus = None
        self._refit_worksite_focus = None
        # A replay borrows the camera while yard tracking is paused by the modal.
        self.heading_angle, self.vertical_elevation = 29.0, 25.0
        self._trial_replay_frame_stamp = None
        self.hud.modal = 'trial-replay'
        self.hud.message = ''
        self.hud.refresh()
        self.place_camera(0.0)

    def update_trial_replay(self, dt):
        replay = self.trial_replay
        if replay is None:
            return
        if replay.complete:
            if replay.surface_fx is not None:
                replay.position()
            return
        stage = replay.phase, replay.visible_checks
        replay.advance(dt)
        if stage != (replay.phase, replay.visible_checks):
            self.hud.refresh()
        else:
            self.hud.trial_progress_line.setSx(
                max(0.02, self.hud.trial_progress_width * replay.elapsed / replay.duration)
            )

    def skip_trial_replay(self):
        self.trial_replay.finish()
        self.hud.refresh()
        self.place_camera(0.0)

    def restart_trial_replay(self):
        self.trial_replay.elapsed = 0.0
        self.trial_replay.position()
        self.hud.refresh()
        self.place_camera(0.0)

    def close_trial_replay(self):
        replay, self.trial_replay = self.trial_replay, None
        replay.remove()
        for field, value in replay.camera.items():
            setattr(self, field, value)
        self.place_camera(0.0)

    BUILDING_BOUNDS = HarborScene.BUILDING_BOUNDS

    def _collect_structure_volumes(self):
        volumes = []
        for k, ((x, y), (rx, ry), h) in self.BUILDING_BOUNDS.items():
            volumes.append((k, 0, ((x - rx, x + rx), (y - ry, y + ry), (1.7, h))))
        # Extend the hit area to cover each building's new wing.
        for (k, level), object_node in self.harbor_scene.expansion_nodes.items():
            p, q = object_node.getTightBounds(self.render)
            volumes.append((k, level, tuple((p[i] - 0.09, q[i] + 0.09) for i in range(3))))
        # Light pools extend over the apron, so pick and route against the bay shell.
        for (k, level), geometry in self.harbor_scene.shop_module_geometry.items():
            p, q = geometry.getTightBounds(self.render)
            volumes.append((k, level, tuple((p[i], q[i]) for i in range(3))))
        for (k, level), node in self.harbor_scene.support_level_nodes.items():
            p, q = node.getTightBounds(self.render)
            volumes.append((k, level, tuple((p[i], q[i]) for i in range(3))))
        return volumes

    def focus_shop(self, key):
        if key not in self.harbor_scene.WORKSHOP_SITES:
            return
        self.worker_focus = self.bay_focus = self.dry_focus = self.launch_focus = None
        self.building_focus = key
        bounds = self._completed_structure_bounds(key, self.game.shop_levels[key])
        # Look through the south-facing doors, including the shallow carpentry bay.
        self.target_point, heading, elevation, opening = self._construction_bounds_pose(
            *bounds, 7.0, 16.0, 12.0, uncovered=1.0
        )
        self._set_camera_view(heading, elevation, opening)

    def focus_building(self, key):
        self.bay_focus = self.dry_focus = self.launch_focus = self.worker_focus = None
        self.building_focus = key
        if key in SUPPORT_BUILDINGS:
            x, y = self.harbor_scene.SUPPORT_BUILDING_SITES[key]
            self.target_point = (x, y, 3.1)
            if key == 'social_housing':
                self._set_camera_view(28, 51, 31)
            elif key == 'fire_station':
                level = max(1, self.game.support_buildings[key]['level'])
                node = self.harbor_scene.support_level_nodes[key, level]
                bounds = node.getTightBounds(self.render)
                self.target_point, azimuth, elevation, opening = self._construction_bounds_pose(
                    *bounds, 10.0, 22.0, 17.0, uncovered=1.0
                )
                self._set_camera_view(azimuth, elevation, opening)
            else:
                self._set_camera_view(28, 37, 24)
            return
        bounds = self._completed_structure_bounds(key, self.game.buildings[key])
        view = (-9.0, 18.0, 27.0) if key in ('workshop', 'inventory') else (30.0, 26.0, 43.0)
        self.target_point, heading, elevation, opening = self._construction_bounds_pose(*bounds, *view, uncovered=1.0)
        self._set_camera_view(heading, elevation, opening)

    def focus_green(self, key):
        if not self.game.green_ready(key) and ('green', key) in self.harbor_scene.facility_construction_scene.active:
            self.focus_construction_site('green', key)
            return
        self.worker_focus = self.bay_focus = self.dry_focus = self.building_focus = self.launch_focus = None
        x, y, z = self.harbor_scene.GREEN_FACILITY_SITES[key]
        if not self.game.green_ready(key):
            height, opening, elevation = 0.8, 32.0, 40.0
        else:
            height, opening, elevation = {
                'treatment': (1.25, 32.0, 37.0),
                'wind': (10.4, 51.0, 28.0),
                'waste': (2.55, 35.0, 39.0),
            }[key]
        self.target_point = (x, y, z + height)
        self._set_camera_view(28, elevation, opening)

    def focus_protest(self):
        self.worker_focus = self.bay_focus = self.dry_focus = self.building_focus = self.launch_focus = None
        self.target_point = self.yard_staff.PROTEST_VIEW_POINT
        self._set_camera_view(161, 29, 22)

    def follow_worker(self, index=None):
        crew_panel = [
            p for p in self.yard_staff.crew_panel if p.duty_assignment is not None and not p.object_node.isHidden()
        ]
        if not crew_panel:
            return
        if index is not None:
            person = next((p for p in crew_panel if p.n == index), None)
            if person is None:
                return
            self.worker_focus = person
        elif self.worker_focus in crew_panel:
            i = (crew_panel.index(self.worker_focus) + 1) % len(crew_panel)
            self.worker_focus = crew_panel[i]
        else:
            self.worker_focus = next(
                (p for p in crew_panel if p.duty_assignment[0] == 'workstation_post'), crew_panel[0]
            )
        self.building_focus = self.bay_focus = self.dry_focus = self.launch_focus = None
        person = self.worker_focus
        job = self.yard_staff.yard_projects.get(person.current_project)
        if person.scene_role and person.scene_role[0] == 'trial' and job:
            # View the crew from the walkway side. At the deep pier the default
            # angle puts the whole superyacht between the camera and its crew.
            post_x = person.scene_assignment['stops'][0][0]
            hull_x = self.harbor_scene.job_position(job)[0]
            self._set_camera_view(-55 if post_x < hull_x else 55, 29, 11)
        else:
            self._set_camera_view(26, 19, 17)
        self.hud.open('')
