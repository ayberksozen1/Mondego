"""Pedestrian traffic: launch lanes, shift traffic, collision avoidance with people and vehicles, and recovery from overlaps."""

import math

from yard_sim.scene import shop_floor
from yard_sim.scene.pedestrian_traffic import (
    blocking_disc,
    passing_side,
    shuttle_footprint,
    traffic_blocks,
    truck_footprint,
    warehouse_forklift_footprint,
)
from yard_sim.scene.quayside import QuayOperations


class _StaffPedestrians:
    """Move pedestrians without walking through each other, vehicles or buildings."""

    def launch_lane_clear(self, job_id, bay):
        if self.activity_plan['activity_mode'] != 'normal':
            return True
        center = self._land_plot_center(bay)
        width, depth, _ = self.harbor_scene.GANTRY_DIMENSION_SCALES[
            self.harbor_scene.capacity_level_panel('launch_crane')
        ]
        return not any(
            p.duty_assignment is not None
            and not p.object_node.isHidden()
            and p.duty_assignment[-1] == job_id
            and p.scene_role is None
            and abs(p.x - center) < width * 4.65
            and p.y < 10.0 + 3.55 * depth
            for p in self.crew_panel
        )

    def _update_shift_traffic(self):
        ops = self.harbor_scene.operations_panel
        vehicles = []
        truck = ops.delivery_truck
        if ops.current_freight['truck'] is not None and not truck.isHidden():
            vehicles.extend(truck_footprint(truck.getX(), truck.getY(), truck.getH()))
        warehouse_forklift = ops.delivery_forklift
        if not warehouse_forklift.isHidden():
            pallet = getattr(ops, 'cargo_item', {}).get('forklift')
            loaded = ops.current_freight['forklift'] is not None and (pallet is None or not pallet.isHidden())
            vehicles.extend(
                warehouse_forklift_footprint(
                    warehouse_forklift.getX(),
                    warehouse_forklift.getY(),
                    warehouse_forklift.getH(),
                    QuayOperations.FORKS_REACH,
                    loaded,
                )
            )
        for shuttle in getattr(ops, 'local_forklifts', ()):
            node = shuttle.object_node
            if not node.isHidden():
                vehicles.extend(
                    shuttle_footprint(node.getX(), node.getY(), node.getH(), not shuttle.freight_load.isHidden())
                )
                pallet = shuttle.dropped_load
                if not pallet.isHidden():
                    vehicles.append((pallet.getX(), pallet.getY(), 0.83**2))
        vehicles.extend(self.harbor_scene.maintenance_scene.pedestrian_obstacles())
        vehicle_clearance = tuple(vehicles)
        if (ops.ongoing_lift and ops.ongoing_lift['lift_progress'] > 0.18) or (
            ops.returning_leg and not ops.returning_leg['holding_slings']
        ):
            harbor_root = self.harbor_scene.scene_root_node
            for wheel, _ in ops.wheel_sets:
                x, y, _ = wheel.getPos(harbor_root)
                vehicles.append((x, y, 1.08**2))
        freight_load = ops.current_freight['forklift'] or ops.current_freight['truck']
        return vehicles, vehicle_clearance, freight_load['job_id'] if freight_load else None

    PEDESTRIAN_CLEARANCE = 0.70

    MAX_RECOVERY_STEP = 0.05

    DEADLOCK_SECONDS = 6.0

    # Forward and lateral components for steering around people and vehicles.
    PEDESTRIAN_TURNS = ((0.80, 0.60), (0.60, 0.80), (0.28, 0.96), (0.0, 1.0), (-0.60, 0.80))

    VEHICLE_TURNS = (*PEDESTRIAN_TURNS, (-0.80, 0.60), (-0.96, 0.28))

    def _prepare_pedestrians(self, game):
        self._pedestrian_game = game
        self._pedestrian_cells = {}
        self._pedestrian_positions = {}
        structures = []
        for key, level, (xs, ys, zs) in getattr(self.app, 'structure_volumes', ()):
            if key in game.support_buildings:
                visible = level == game.support_buildings[key]['level']
            elif key in game.shop_levels:
                visible = level <= game.shop_levels[key]
            else:
                visible = level <= game.buildings[key]
            if visible:
                structures.append((xs, ys, zs))
        self._pedestrian_structures = structures
        for person in self.crew_panel:
            if person.duty_assignment is not None and not person.object_node.isHidden():
                x, y = person.x, person.y
                self._pedestrian_place(person, x, y, self._pedestrian_floor(game, x, y))
        for person in self._scripted_pedestrians():
            if not person.object_node.isHidden():
                self._pedestrian_place(person, *person.object_node.getPos(self.scene_root_node))

    def _pedestrian_place(self, person, x, y, z):
        new_cell = math.floor(x), math.floor(y)
        previous = self._pedestrian_positions.get(person)
        if previous is not None and previous[3] != new_cell:
            previous_cell = self._pedestrian_cells[previous[3]]
            previous_cell.remove(person)
            if not previous_cell:
                del self._pedestrian_cells[previous[3]]
        if previous is None or previous[3] != new_cell:
            self._pedestrian_cells.setdefault(new_cell, []).append(person)
        self._pedestrian_positions[person] = (x, y, z, new_cell)

    def _nearby_pedestrians(self, person, x, y, z, radius):
        cells = self._pedestrian_cells
        positions = self._pedestrian_positions
        for cx in range(math.floor(x - radius), math.floor(x + radius) + 1):
            for cy in range(math.floor(y - radius), math.floor(y + radius) + 1):
                for other in cells.get((cx, cy), ()):
                    if other is not person:
                        ox, oy, oz, _ = positions[other]
                        if abs(oz - z) <= 1.14:
                            yield ox, oy

    def _pedestrian_conflicts(self, person, x, y, z):
        radius = self.PEDESTRIAN_CLEARANCE
        return any(
            (ox - x) ** 2 + (oy - y) ** 2 < radius**2 for ox, oy in self._nearby_pedestrians(person, x, y, z, radius)
        )

    def _pedestrian_surface_ok(self, game, x, y, z, nx, ny, nz):
        harbor = self.harbor_scene
        if abs(nz - z) > 0.77:
            return False
        if (y < 31.35 <= ny or ny < 31.35 <= y) and abs(nx - harbor.ENTRANCE_ROAD_X) > 1.79:
            return False
        gate_y = harbor.SECURITY_GATE_Y
        if (y < gate_y <= ny or ny < gate_y <= y) and not harbor.security_perimeter.isHidden():
            crossing = x + (nx - x) * (gate_y - y) / (ny - y)
            pedestrian = abs(crossing - harbor.SECURITY_PEDESTRIAN_X) < 0.64
            vehicle = abs(crossing - harbor.ENTRANCE_ROAD_X) < 1.79
            if not (pedestrian or vehicle):
                return False
        for (left, right), (front, back), (bottom, top) in self._pedestrian_structures:
            if (
                bottom - 0.4 < nz < top
                and left < nx < right
                and front < ny < back
                and not (left < x < right and front < y < back)
            ):
                return False
        if game.dry_dock_ready:
            axis = harbor.DRY_DOCK_X - 7.40
            if abs(nx - axis) <= 0.81 and -34.3 <= ny <= 28.8:
                return True
            if self.DRY_DOCK_ACCESS[0] <= nx <= axis and abs(ny - self.DRY_DOCK_ACCESS[1]) <= 0.88:
                return True
            lateral = abs(nx - harbor.DEEP_PIER_X)
            if lateral <= 0.98 and -53.55 <= ny <= 2.3:
                # Include shoulder clearance around the gantry footings and mooring posts.
                return not (
                    (lateral < 0.78 and any(abs(ny - foot) < 0.68 for foot in harbor.DEEP_PIER_GANTRY_Y))
                    or (lateral < 0.36 and any(abs(ny - post) < 0.36 for post in harbor.DEEP_PIER_BOLLARD_Y))
                )
        if ny >= 33.2:
            return -65.0 <= nx <= 37.9 and ny <= harbor.PUBLIC_ROAD_Y - 2.87
        if ny >= 31.66:
            return abs(nx - harbor.ENTRANCE_ROAD_X) <= 1.79
        if ny >= 2.20 and -33.20 <= nx <= 33.20:
            return True
        if -61.3 <= nx < -33.20:
            front = harbor.PLATFORM_FRONT_EDGES[harbor.capacity_level_panel('slipway')]
            if front + 0.26 <= ny:
                return True
        if ny <= 2.3:
            depth = harbor.capacity_level_panel('dock')
            return harbor.PONTOON_END_DEPTHS[depth] + 0.26 <= ny and any(
                abs(nx - harbor.pontoon_x(berth)) <= 0.40 for berth in range(game.bays)
            )
        return False

    @staticmethod
    def _pedestrian_sweep(vx, vy, neighbors, clearance):
        """Check the whole step; allow someone already too close to move away."""
        length2 = vx * vx + vy * vy
        space2 = clearance * clearance
        for dx, dy in neighbors:
            initial2 = dx * dx + dy * dy
            closest = max(0.0, min(1.0, (dx * vx + dy * vy) / length2))
            if (dx - vx * closest) ** 2 + (dy - vy * closest) ** 2 < min(space2, initial2) - 1e-7:
                return False
        return True

    _traffic_blocks = staticmethod(traffic_blocks)

    def _vehicle_standoff(self, person, goal, traffic, z):
        """Find a reachable spot beside an occupied route marker without moving the worker."""
        x, y = goal
        px, py = person.x, person.y
        approach = math.atan2(py - y, px - x)
        game = self._pedestrian_game
        # Leave space for the standing pose, including when a worker turns to face the job.
        padded = [
            (cx, cy, (math.sqrt(radius2) + 0.25) ** 2)
            for cx, cy, radius2 in traffic
            if abs(cx - x) <= 7.0 and abs(cy - y) <= 7.0
        ]
        for radius in (0.45, 0.85, 1.30, 1.85, 2.45, 3.10):
            for eighths in (0, 1, -1, 2, -2, 3, -3, 4):
                angle = approach + eighths * math.pi / 4.0
                nx, ny = x + radius * math.cos(angle), y + radius * math.sin(angle)
                if traffic_blocks(padded, nx, ny) or traffic_blocks(traffic, nx, ny, origin=(px, py)):
                    continue
                nz = self._pedestrian_floor(game, nx, ny)
                if self._pedestrian_conflicts(person, nx, ny, nz):
                    continue
                # Check the whole short approach, including quay edges, walls and gates.
                steps = max(1, math.ceil(math.hypot(nx - px, ny - py) / 0.32))
                ax, ay, az = px, py, z
                for step in range(1, steps + 1):
                    bx, by = px + (nx - px) * step / steps, py + (ny - py) * step / steps
                    bz = self._pedestrian_floor(game, bx, by)
                    if not self._pedestrian_surface_ok(game, ax, ay, az, bx, by, bz):
                        break
                    ax, ay, az = bx, by, bz
                else:
                    return nx, ny
        return None

    def _pedestrian_step(self, p, dt, motion_speed, shipment_tracking_panel):
        x, y = p.target_point[0]
        dx, dy = x - p.x, y - p.y
        distance = math.hypot(dx, dy)
        if distance <= 0.02:
            p.target_point.pop(0)
            return False
        game = self._pedestrian_game
        z = self._pedestrian_positions[p][2]
        # At a shared corner, clear the turn without chasing the exact same point.
        # Only round it if the beginning of the outgoing leg is on valid ground.
        if len(p.target_point) > 1 and distance <= 0.19:
            out_x, out_y = p.target_point[1]
            out_length = math.hypot(out_x - p.x, out_y - p.y)
            fraction = min(1.0, 0.19 / max(out_length, 0.02))
            nx, ny = p.x + (out_x - p.x) * fraction, p.y + (out_y - p.y) * fraction
            if self._pedestrian_surface_ok(game, p.x, p.y, z, nx, ny, self._pedestrian_floor(game, nx, ny)):
                p.target_point.pop(0)
                x, y = out_x, out_y
                dx, dy = x - p.x, y - p.y
                distance = out_length
                if distance <= 0.02:
                    p.target_point.pop(0)
                    return False
        step_value = min(distance, dt * motion_speed * (1.43 + 0.09 * (p.n % 4)))
        if step_value <= 0.0:
            return False
        here_x, here_y = p.x, p.y
        ux, uy = dx / distance, dy / distance

        straight = (ux * step_value, uy * step_value)
        vehicle_ahead = blocking_disc(shipment_tracking_panel, here_x, here_y, *straight)
        if vehicle_ahead and distance <= 4.5 and traffic_blocks(shipment_tracking_panel, x, y):
            standoff = self._vehicle_standoff(p, (x, y), shipment_tracking_panel, z)
            if standoff is not None:
                # Keep the logical assignment and remaining route. Walk to the new marker next tick.
                # A corner of the route (the ramp foot, a lane's end) stays in the route after it
                # when skipping it would send the walker across whatever the corner avoids.
                if len(p.target_point) > 1 and not self._leg_walkable(game, standoff, p.target_point[1]):
                    p.target_point.insert(0, standoff)
                else:
                    p.target_point[0] = standoff
                return False
        clearance = self.PEDESTRIAN_CLEARANCE
        look = min(distance, max(step_value, 0.86))
        neighbors = [
            (ox - here_x, oy - here_y) for ox, oy in self._nearby_pedestrians(p, here_x, here_y, z, look + clearance)
        ]
        vx, vy = straight
        trial_crew = p.scene_role and p.scene_role[0] == 'trial'
        # Near the water's edge every step is tested: a walker pushed aside on the quay must not
        # then cut diagonally over the water to a pontoon.
        near_pier = here_y < 3.2 or trial_crew
        pier_blocked = near_pier and not self._pedestrian_surface_ok(
            game, here_x, here_y, z, here_x + vx, here_y + vy, self._pedestrian_floor(game, here_x + vx, here_y + vy)
        )
        # A walker pushed aside by others must not then step into a building.
        pier_blocked = pier_blocked or self._wall_ahead(p, here_x, here_y, z, here_x + vx, here_y + vy, (x, y))
        if pier_blocked and y < 2.2 <= here_y and abs(here_x - x) > 0.05:
            # Line up with the pontoon on the quay before stepping onto it.
            p.target_point.insert(0, (x, max(here_y, 2.45)))
            return False
        if (
            pier_blocked
            or vehicle_ahead
            or (neighbors and not self._pedestrian_sweep(ux * look, uy * look, neighbors, clearance))
        ):
            straight_clear = not (pier_blocked or vehicle_ahead) and self._pedestrian_sweep(
                *straight, neighbors, clearance
            )
            if (
                len(p.target_point) == 1
                and distance <= clearance + 0.16
                and any((dx - ax) ** 2 + (dy - ay) ** 2 < clearance**2 for ax, ay in neighbors)
            ):
                p.target_point.pop(0)
                return False
            if vehicle_ahead:
                preferred = passing_side(shipment_tracking_panel, vehicle_ahead, here_x, here_y, ux, uy)
                turns = (
                    (forward, sign * lateral)
                    for sign in (preferred, -preferred)
                    for forward, lateral in self.VEHICLE_TURNS
                )
            else:
                turns = ((forward, sign * lateral) for forward, lateral in self.PEDESTRIAN_TURNS for sign in (1, -1))
            for forward, side in turns:
                if forward < 0 and straight_clear:
                    break
                ax = (forward * ux + side * uy) * step_value
                ay = (forward * uy - side * ux) * step_value
                nz = self._pedestrian_floor(game, here_x + ax, here_y + ay)
                if (
                    self._pedestrian_surface_ok(game, here_x, here_y, z, here_x + ax, here_y + ay, nz)
                    and self._pedestrian_sweep(ax, ay, neighbors, clearance)
                    and blocking_disc(shipment_tracking_panel, here_x, here_y, ax, ay) is None
                ):
                    vx, vy = ax, ay
                    break
            else:
                if not straight_clear:
                    if (
                        len(p.target_point) == 1
                        and p.current_intent
                        and p.current_intent[0] in ('fire', 'incident')
                        and distance <= 1.25
                    ):
                        harbor = self.harbor_scene
                        start, columns = harbor.MUSTER_GROUPS[int(x >= harbor.MUSTER_GROUPS[1][0])]
                        end = start + (columns - 1) * harbor.MUSTER_STEP
                        margin = harbor.MUSTER_STEP / 2
                        front = harbor.MUSTER_FRONT
                        back = front + (harbor.MUSTER_ROWS - 1) * harbor.MUSTER_STEP
                        if start - margin <= here_x <= end + margin and front - margin <= here_y <= back + margin:
                            p.target_point.pop(0)
                            return False
                    p.blocked_seconds = getattr(p, 'blocked_seconds', 0.0) + dt
                    if not (p.blocked_seconds > self.DEADLOCK_SECONDS and not pier_blocked and not vehicle_ahead):
                        p.yielding_to_traffic = True
                        return False
                    # Two walkers facing each other on a pontoon, or one waiting for a person who
                    # stands on the lane, would wait for ever: after a while the step goes ahead.
                    vx, vy = straight
        if (vx, vy) != straight or getattr(p, 'blocked_seconds', 0.0) <= self.DEADLOCK_SECONDS:
            p.blocked_seconds = 0.0
        p.x, p.y = here_x + vx, here_y + vy
        self._pedestrian_place(p, p.x, p.y, self._pedestrian_floor(game, p.x, p.y))
        target = math.degrees(math.atan2(-vx, vy))
        p.current_heading += ((target - p.current_heading + 180.0) % 360.0 - 180.0) * min(1.0, dt * 8.0)
        if (p.x - x) ** 2 + (p.y - y) ** 2 <= 0.02**2:
            p.target_point.pop(0)
        return True

    def _pedestrian_floor(self, g, x, y):
        harbor = self.harbor_scene
        if y >= harbor.ROAD_RAMP_END_Y:
            return harbor.SHORE_GROUND_HEIGHT
        if y >= harbor.ROAD_RAMP_START_Y and abs(x - harbor.ENTRANCE_ROAD_X) <= 1.91:
            return harbor.road_elevation(y)
        axis = harbor.DRY_DOCK_X - 7.40
        if g.dry_dock_ready:
            if abs(x - axis) < 0.92:
                return 2.872
            if self.DRY_DOCK_ACCESS[0] <= x < axis and abs(y - self.DRY_DOCK_ACCESS[1]) < 1.0:
                return 2.862 if x >= 37.92 else 1.736
            if abs(x - harbor.DEEP_PIER_X) < 1.32:
                return 1.716 + (0.816 - 1.716) * harbor._ease_motion(-y, -2.0, 0.0)
        return self._worker_quay_elevation(y)

    def _crew_ground_height(self, p, g):
        ground = self._pedestrian_floor(g, p.x, p.y)
        station = p.workshop_exit or p.workshop_target
        if station and station[0] != 'workshop':
            x, y = self.harbor_scene.workshop_doors.threshold(*station)
            if abs(p.x - x) <= 1.94 and p.y < y + 2.0:
                return ground + 0.204 * max(0.0, min(1.0, (p.y - y + 0.14) / 0.30))
        return ground

    def _door_passage_clear(self, p):
        station = p.workshop_exit or p.workshop_target
        if not station:
            return True
        doors = self.harbor_scene.workshop_doors
        x, y = doors.threshold(*station)
        if abs(p.x - x) < 2.2:
            if p.workshop_exit and p.y <= y - 0.55:
                p.workshop_exit = p.workshop_inside = None
            elif abs(p.y - y) < 1.14:
                return doors.request(*station)
        return True

    def _locate_shop_worker(self, p):
        station = p.workshop_exit or p.workshop_target
        if station:
            x, y = self.harbor_scene.workshop_doors.threshold(*station)
            p.workshop_inside = station if abs(p.x - x) <= 1.91 and y < p.y < y + 2.0 else None

    def _animate_crew_worker(self, p, g, t, dt, shipment_tracking_panel):
        kind, loc, _, _, _ = p.duty_assignment
        action = p.current_intent[0]
        motion_speed = self.SHIFT_WALK_SPEED[self.visual_shift_mode(g)]
        p.is_walking = False
        p.waiting_for_shutter = False
        p.yielding_to_traffic = False
        route_speed = 1.0
        if p.target_point:
            gate_y = self.harbor_scene.ROAD_RAMP_START_Y
            if action == 'fire':
                route_speed = 1.46
            elif action == 'meal_break' or p.y > gate_y:
                route_speed = 1.85
            opening_delay = min(0.14 * (p.n % 6), 0.30 * self._opening_seconds())
            if action != 'shift_start' or t >= self.shift_started + opening_delay:
                if self._door_passage_clear(p):
                    p.is_walking = self._pedestrian_step(p, dt, motion_speed * route_speed, shipment_tracking_panel)
                else:
                    p.waiting_for_shutter = True
                self._locate_shop_worker(p)
        elif action in shop_floor.SHOP_ACTIONS and (
            p.workshop_inside != p.workshop_target or math.dist((p.x, p.y), p.route_destination) > 0.36
        ):
            # A colleague may have occupied the last waypoint during a handover.
            p.wait_time += dt
            if p.wait_time >= 0.6:
                self._route_crew_member(p)
        elif action in shop_floor.SHOP_ACTIONS:
            station = p.workshop_inside
            doors = self.harbor_scene.workshop_doors
            if station != ('painting', 1):
                doors.request(*station)
            _, facing = shop_floor.post(doors, station)
            p.current_heading += ((facing - p.current_heading + 180.0) % 360.0 - 180.0) * min(1.0, 5.0 * dt)
            if action == 'shop_prep':
                p.wait_time += dt
                if p.wait_time >= 9.0 + p.n % 4:
                    p.last_shop_check = g.day, int(self.harbor_scene.harbor_hour()) // 2
        elif action == 'meal_break':
            p.wait_time += dt
            facing = (-71.0, 68.0)[p.n % 2]
            p.current_heading += ((facing - p.current_heading + 180.0) % 360.0 - 180.0) * min(1.0, 3.6 * dt)
        elif action in ('work', 'measure', 'maintenance', 'signal', 'idle'):
            if kind == 'workstation_post' or action in ('maintenance', 'signal'):
                if action == 'signal' and p.current_intent[1] is not None:
                    crane = self.harbor_scene.operations_panel.crane_rig
                    current_heading = math.degrees(math.atan2(p.x - crane.getX(), crane.getY() - p.y))
                else:
                    current_heading = 86 if loc in ('slipway', 'drydock') else -85
                p.current_heading = current_heading + 3 * math.sin(t * 0.34 + p.n)
            if action in ('work', 'idle'):
                p.wait_time += dt
                pause_duration = (10.0 + p.n % 4 if action == 'work' else 6.0 + p.n % 5) / motion_speed
                if p.wait_time >= pause_duration:
                    p.activity_step += 1
                    self._route_crew_member(p)
        visible_task, _, _ = self._crew_activity_pose(p)
        if p.is_walking and visible_task not in ('carried_crate', 'evacuate_pose'):
            visible_task = 'walk_pose'
        p.object_node.setPos(p.x, p.y, self._crew_ground_height(p, g))
        p.object_node.setH(p.current_heading)
        p.visible_activity = visible_task
        height = (
            shop_floor.table_height(p.workshop_inside)
            if action == 'shop_work' and p.workshop_inside and not p.target_point
            else None
        )
        p.use_fitted_bench(height)
        pose_dt = dt * route_speed if p.is_walking else dt
        if action == 'strike':
            pick_up = p.protest_sign.isHidden()
            p.protest_sign.show()
            holding = 0.24 if p.is_walking else 0.62 + 0.18 * math.sin(t * 2.2 + p.n)
            p.pose_with_placard(pose_dt, t, p.is_walking, holding, 0.0, pick_up=pick_up)
        else:
            p.protest_sign.hide()
            p.pose_worker(pose_dt, t, p.is_walking, visible_task)

    def _scripted_pedestrians(self):
        harbor = self.harbor_scene
        yield from harbor.fire_response.people
        if self.theft_scene.actor is not None:
            yield self.theft_scene.actor
        for zone in harbor.maintenance_scene.zones.values():
            if zone['worker'] is not None:
                yield zone['worker']
        yield from self.protection_officers
        yield from self.protest_attendance.visitors.values()
        for person, _, _ in self.environmental_protesters:
            yield person

    def _open_pedestrian_position(self, person, game, origin, routed, vehicles):
        x, y, z = origin
        for distance in (0.24, 0.42, 0.60, 0.78, 1.02, 1.30, 1.65, 2.10, 2.65):
            # Search both sides of a narrow walkway before moving farther down it.
            for index in range(12):
                angle = index * math.tau / 12
                nx = x + distance * math.cos(angle)
                ny = y + distance * math.sin(angle)
                nz = self._pedestrian_floor(game, nx, ny) if routed else z
                if (
                    self._pedestrian_surface_ok(game, x, y, z, nx, ny, nz)
                    and not self._pedestrian_conflicts(person, nx, ny, nz)
                    and not self._traffic_blocks(vehicles, nx, ny)
                ):
                    return nx, ny, nz
        return None

    def _recover_pedestrian_overlaps(self, game, vehicles, vehicle_clearance):
        """Give new arrivals and scripted actors room before the walking updates."""
        harbor = self.harbor_scene.scene_root_node
        groups = ((reversed(self.crew_panel), True), (reversed(self.protection_officers), False))
        for people, routed in groups:
            for person in people:
                if person.object_node.isHidden() or (routed and person.duty_assignment is None):
                    continue
                if routed:
                    x, y = person.x, person.y
                    origin = x, y, self._pedestrian_floor(game, x, y)
                else:
                    origin = tuple(person.object_node.getPos(harbor))
                in_traffic = self._traffic_blocks(vehicle_clearance, *origin[:2])
                if not in_traffic and not self._pedestrian_conflicts(person, *origin):
                    continue
                position = self._open_pedestrian_position(person, game, origin, routed, vehicles)
                if position is None:
                    continue
                if not in_traffic and self._pedestrian_positions.get(person) is not None:
                    # Someone already in view steps aside from another person instead of jumping:
                    # at most 5 cm a frame. A vehicle's path is still cleared at once.
                    step = math.dist(origin[:2], position[:2])
                    if step > self.MAX_RECOVERY_STEP:
                        share = self.MAX_RECOVERY_STEP / step
                        position = tuple(a + (b - a) * share for a, b in zip(origin, position))
                if routed:
                    person.x, person.y = position[:2]
                person.object_node.setPos(harbor, *position)
                self._pedestrian_place(person, *position)

    def _protection_position(self, member, t, game):
        if member == 0 and game.fire_days_remaining():
            return 10.68, 7.05, 1.716, -90.0, False
        if member == 0:
            phase = t % 13.5
            ease = self.harbor_scene._ease_motion
            progress = ease(phase, 3.0, 6.0) - ease(phase, 9.5, 12.5)
            walking = 3.0 < phase < 6.0 or 9.5 < phase < 12.5
            heading = (-90.0 if phase < 6.0 else 90.0) if walking else 160.0
            return -32.12 + 1.84 * progress, 17.45, 1.716, heading, walking
        if member == 1:
            return self.harbor_scene.ENTRANCE_ROAD_X + 3.81, 33.94, self.harbor_scene.SHORE_GROUND_HEIGHT, 172.0, False
        phase = t * 0.13 + 4.0
        return 28.05, 17.4 + 1.25 * math.sin(phase), 1.716, (0.0 if math.cos(phase) > 0 else 180.0), True
