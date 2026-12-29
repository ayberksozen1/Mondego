"""Camera framing of the application: the opening view, construction shots and the fitted opening."""

import math

from yard_sim.catalogs.sustainability import GREEN_INSTALLATIONS


class _AppCamera:
    """Frame the camera on the yard and on construction sites."""

    def _set_camera_view(self, azimuth, pitch, opening, *, preserve_construction=False):
        self._cancel_construction_focus(preserve_queue=preserve_construction)
        self._construction_priority_until = self.elapsed + (1.35 if preserve_construction else 0.0)
        self.heading_angle, self.vertical_elevation, self.view_span = azimuth, pitch, opening
        self._camera_opening = opening

    def _facility_levels(self):
        """Snapshot completed physical assets only, never orders or permits."""
        g = self.game
        levels = {('building', key): level for key, level in g.buildings.items()}
        levels.update({('shop', key): level for key, level in g.shop_levels.items()})
        levels.update({('capacity', key): level for key, level in g.yard_capacity_levels.items()})
        levels.update({('berth', index): 1 for index in range(g.bays)})
        levels.update({('support', key): state['level'] for key, state in g.support_buildings.items()})
        levels.update({('green', key): g.green_ready(key) for key in GREEN_INSTALLATIONS})
        security = g.naval_security_status()
        levels.update({('security', key): security[key]['ready'] for key in ('guardhouse', 'fence')})
        levels.update(
            {
                ('security', 'camera'): g.cameras['installed'],
                ('charging', None): g.charging_station_active,
                ('waste_station', 'station'): g.waste_station_level,
                ('waste_station', 'recycling'): g.waste_recycling_level,
                ('breakwater', None): g.breakwater_level,
                ('dry_dock', None): g.dry_dock_ready,
            }
        )
        return levels

    def _queue_completed_facilities(self, previous):
        for (kind, key), level in self._facility_levels().items():
            if level > previous.get((kind, key), 0):
                self.queue_construction_focus(kind, key)

    def queue_construction_focus(self, kind, key=None):
        site = kind, key
        if site not in self._construction_queue:
            self._construction_queue.append(site)

    def _cancel_construction_focus(self, *, preserve_queue=False):
        self._delivery_departure_view = None
        self._waste_tanker_focus = self._fire_focus = False
        self._construction_site_focus = None
        self._refit_worksite_focus = None
        self._mega_camera_focus = None
        if preserve_queue:
            if self._construction_shot is not None:
                site = self._construction_shot[0]
                if site is not None and site not in self._construction_queue:
                    self._construction_queue.appendleft(site)
        else:
            self._construction_queue.clear()
        self._construction_shot = self._construction_origin = None

    def _camera_film_proportions(self):
        aspect = max(0.01, self.getAspectRatio())
        return aspect, min(max(1.0, aspect / 2.0), aspect / 1.25, 2.6)

    def _camera_max_opening(self, aspect, film_factor):
        # Preserve width in portrait windows within the harbor's vertical view.
        return min(self.CAMERA_MAX_OPENING / min(1.0, film_factor), self.CAMERA_MAX_FILM_HEIGHT * aspect / film_factor)

    def _camera_uncovered_width(self, *, trial_replay=False):
        panel_left = self.hud.trial_replay_panel_left() if trial_replay else self.hud.panel_x
        return panel_left / self.hud.w

    def _camera_fitted_opening(self, width, height, minimum, uncovered, *, vertical_fraction=0.70):
        aspect, lens_factor = self._camera_film_proportions()
        # Leave breathing room around the subject and room for moving machinery.
        return min(
            self._camera_max_opening(aspect, lens_factor),
            max(minimum, width / (uncovered - 0.10) / lens_factor, height * aspect / vertical_fraction / lens_factor),
        )

    def _construction_model_pose(self, node, heading, elevation, minimum):
        lower, upper = node.getTightBounds(self.render)
        return self._construction_bounds_pose(lower, upper, heading, elevation, minimum)

    def _construction_bounds_pose(
        self, lower, upper, heading, elevation, minimum, *, reserve_overview_card=False, uncovered=None
    ):
        x, y, z = ((a + b) * 0.5 for a, b in zip(lower, upper))
        width, depth, height = (b - a for a, b in zip(lower, upper))
        angle, rise = math.radians(heading), math.radians(elevation)
        sine, cosine = abs(math.sin(angle)), abs(math.cos(angle))
        projected_width = cosine * width + sine * depth
        projected_height = (sine * width + cosine * depth) * math.sin(rise) + height * math.cos(rise)
        if uncovered is None:
            uncovered = self._camera_uncovered_width()
        opening = self._camera_fitted_opening(
            projected_width,
            projected_height,
            minimum,
            uncovered,
            vertical_fraction=0.56 if reserve_overview_card else 0.70,
        )
        if reserve_overview_card:
            # Keep the site above the lower-left card if the player closes Construction.
            aspect, lens_factor = self._camera_film_proportions()
            shift = 0.09 * opening * lens_factor / aspect
            x += shift * math.sin(angle) * math.sin(rise)
            y -= shift * math.cos(angle) * math.sin(rise)
            z -= shift * math.cos(rise)
        return (x, y, z), heading, elevation, opening

    def _completed_structure_bounds(self, key, level):
        volumes = [v for k, built_level, v in self.structure_volumes if k == key and built_level <= level]
        lower = tuple(min(v[axis][0] for v in volumes) for axis in range(3))
        upper = tuple(max(v[axis][1] for v in volumes) for axis in range(3))
        return lower, upper

    def _construction_camera_pose(self, kind, key):
        harbor, g = self.harbor_scene, self.game
        if kind == 'support':
            node = harbor.support_level_nodes[key, g.support_buildings[key]['level']]
            return self._construction_model_pose(node, 28.0, 39.0, 24.0)
        if kind == 'green':
            return self._construction_model_pose(harbor.green_facility_models[key], 28.0, 32.0, 30.0)
        if kind == 'charging':
            return self._construction_model_pose(harbor.charging_station_scene, 30.0, 43.0, 20.0)
        if kind == 'waste_station':
            if key == 'recycling':
                node = harbor.waste_recycling_stages[g.waste_recycling_level]
            else:
                node = harbor.waste_station_stages[g.waste_station_level]
            return self._construction_model_pose(node, 26.0, 40.0, 23.0)
        if kind == 'security':
            if key == 'guardhouse':
                return self._construction_model_pose(harbor.guardhouse_upgrade, -22.0, 34.0, 20.0)
            road, ground = harbor.ENTRANCE_ROAD_X, harbor.SHORE_GROUND_HEIGHT
            gate = getattr(harbor, 'SECURITY_GATE_Y', 35.82)
            if key == 'fence':
                return (road - 2.0, gate, ground + 2.5), -28.0, 43.0, 27.0
            camera_y = getattr(harbor, 'CHECKPOINT_CAMERA_Y', 33.2)
            return (road + 2.25, camera_y, ground + 2.5), -29.0, 32.0, 18.0
        if kind == 'breakwater':
            node, _ = harbor.harbour_defences[g.breakwater_level - 1]
            return self._construction_model_pose(node, 37.0, 49.0, 40.0)
        if kind == 'dry_dock':
            x = harbor.DRY_DOCK_X
            return self._construction_bounds_pose(
                (x - 9.0, harbor.DRY_DOCK_GATE_Y - 4.0, harbor.DRY_DOCK_FLOOR), (x + 9.0, 28.0, 9.0), 28.0, 39.0, 70.0
            )
        if kind == 'building':
            bounds = self._completed_structure_bounds(key, g.buildings[key])
            return self._construction_bounds_pose(*bounds, 30.0, 34.0, 24.0)
        if kind == 'shop':
            bounds = self._completed_structure_bounds(key, g.shop_levels[key])
            return self._construction_bounds_pose(*bounds, 28.0, 40.0, 25.0)
        if kind == 'berth':
            level = harbor.capacity_level_panel('dock')
            node = harbor.pontoon_level_models[key][level]
            return self._construction_model_pose(node, 34.0, 30.0, 31.0 + 10.0 * level)
        if kind == 'capacity':
            if key == 'launch_crane':
                return self._construction_model_pose(harbor.operations_panel.crane_superstructure, 28.0, 38.0, 26.0)
            if key == 'slipway':
                x, y, z = harbor.cradle_position(g.slipways // 2)
                return (x, y - 2.0, z), 32.0, 48.0, 51.0 + 10.0 * g.yard_capacity_levels['slipway']
            return (-0.5, harbor.BERTH_CENTER_DEPTHS[g.yard_capacity_levels['dock']], 1.25), 30.0, 43.0, 72.0
        return None

    def _set_construction_shot(self, site, start, end):
        self._construction_shot = [site, start, end, 0.0]

    def _update_construction_camera(self, dt):
        if dt <= 0.0 or not (self._construction_queue or self._construction_shot):
            return
        if (
            not self.normal_view()
            or self.hud.interrupted_view is not None
            or self.hud.yard_menu.in_crane_practice()
            or self.worker_focus is not None
            or self.drag is not None
            or any(self.keys.values())
            or self.launch_focus is not None
            or self._delivery_departure_view is not None
            or self._waste_tanker_focus
            or self._fire_focus
            or self.elapsed < self._construction_priority_until
            or self.vessel_scene.refit_transfer_panel
        ):
            return
        if self._construction_shot is None:
            current = self.target_point, self.heading_angle, self.vertical_elevation, self.view_span
            if self._construction_queue:
                kind, key = self._construction_queue[0]
                if (
                    kind == 'capacity'
                    and self.harbor_scene.capacity_level_panel(key) != self.game.yard_capacity_levels[key]
                ):
                    return
                if kind == 'berth':
                    layout = self.harbor_scene.previous_berth_state
                    if layout is None or key >= layout[0]:
                        return
                site = self._construction_queue.popleft()
                pose = self._construction_camera_pose(*site)
                if pose is None:
                    return
                if self._construction_origin is None:
                    self._construction_origin = current
                self._set_construction_shot(site, current, pose)
            elif self._construction_origin is not None:
                self._set_construction_shot(None, current, self._construction_origin)
        shot = self._construction_shot
        site, start, end, elapsed = shot
        elapsed += dt
        shot[3] = elapsed
        fraction = min(1.0, elapsed / 0.85)
        blend = fraction * fraction * (3.0 - 2.0 * fraction)
        self.target_point = tuple(a + (b - a) * blend for a, b in zip(start[0], end[0]))
        heading_delta = (end[1] - start[1] + 180.0) % 360.0 - 180.0
        self.heading_angle = start[1] + heading_delta * blend
        self.vertical_elevation = start[2] + (end[2] - start[2]) * blend
        self.view_span = start[3] + (end[3] - start[3]) * blend
        if elapsed >= (0.85 if site is None else 2.25):
            self._construction_shot = None
            if site is None:
                self._construction_origin = None
            elif not self._construction_queue:
                pose = self.target_point, self.heading_angle, self.vertical_elevation, self.view_span
                self._set_construction_shot(None, pose, self._construction_origin)

    def _reset_camera_pose(self, *, preserve_construction=False):
        self.bay_focus = self.dry_focus = self.building_focus = None
        self.worker_focus = self.launch_focus = None
        self._set_camera_view(26, 34, 116, preserve_construction=preserve_construction)
        self.target_point = (-9, 5, 2.0)

    def reset_camera(self, *, preserve_construction=False):
        self._reset_camera_pose(preserve_construction=preserve_construction)
        if hasattr(self, 'hud'):
            self.place_camera(0)
            self.hud.refresh()
