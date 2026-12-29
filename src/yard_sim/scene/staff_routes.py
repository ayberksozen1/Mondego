"""Walking routes across the yard that keep clear of walls, water and stock."""

import math


class _StaffRoutes:
    """Plan walking routes on land and along the quay."""

    # Distance kept between a walking lane and a building wall.
    WALL_CLEARANCE = 0.45

    APRON_HALF_WIDTH = 32.9

    def _free_lane(self, x, y0, y1, toward):
        """The x of a north-south lane from y0 to y1 that passes no building, near x and toward.

        Routes reach the quay walkway, and leave it, along north-south legs. Buildings stand in
        the way of some of them (the main workshop, the harbor office and its new wing, the
        carpentry bays), and the walking step itself does not test walls, so the lane is moved
        to the nearest side of whatever stands between the two ends. The sideways step to the
        new lane, at y0, must itself pass no building."""
        low, high = min(y0, y1), max(y0, y1)
        margin = self.WALL_CLEARANCE
        walls = [
            (left, right, front, back)
            for (left, right), (front, back), (bottom, _) in getattr(self, '_pedestrian_structures', ())
            if bottom < 2.5 and front < high and back > low
        ]
        if not any(left < x < right for left, right, _, _ in walls):
            return x
        merged = []
        for left, right in sorted((left - margin, right + margin) for left, right, _, _ in walls):
            if merged and left <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], right)
            else:
                merged.append([left, right])

        def sideways_clear(edge):
            a, b = min(x, edge), max(x, edge)
            return not any(front < y0 < back and left < b and right > a for left, right, front, back in walls)

        # A lane stays on the quay apron, which ends 33.2 m either side of the yard's centre.
        edges = [
            edge
            for interval in merged
            for edge in interval
            if abs(edge) <= self.APRON_HALF_WIDTH and sideways_clear(edge)
        ]
        # The nearest side wins; the destination's side only breaks near-ties.
        return min(edges, key=lambda edge: abs(edge - x) + 0.1 * abs(edge - toward)) if edges else x

    def _leg_walkable(self, game, start, end):
        """Whether a straight walk from start to end stays on the walkways and out of buildings."""
        (ax, ay), (bx, by) = start, end
        steps = max(1, math.ceil(math.hypot(bx - ax, by - ay) / 0.4))
        x, y = ax, ay
        z = self._pedestrian_floor(game, x, y)
        for step in range(1, steps + 1):
            nx, ny = ax + (bx - ax) * step / steps, ay + (by - ay) * step / steps
            nz = self._pedestrian_floor(game, nx, ny)
            if not self._pedestrian_surface_ok(game, x, y, z, nx, ny, nz):
                return False
            x, y, z = nx, ny, nz
        return True

    def _wall_ahead(self, person, x, y, z, nx, ny, target):
        """Whether a step from (x, y) to (nx, ny) walks into a building that the walker is not
        bound for: neither the point it walks to now nor the end of its route lies inside.
        Workshop crews enter their bays through the doors and are left alone."""
        if (
            getattr(person, 'workshop_target', None)
            or getattr(person, 'workshop_exit', None)
            or getattr(person, 'workshop_inside', None)
        ):
            return False
        goals = [target, getattr(person, 'route_destination', None)]
        for (left, right), (front, back), (bottom, top) in self._pedestrian_structures:
            if (
                bottom - 0.4 < z < top
                and left < nx < right
                and front < ny < back
                and not (left < x < right and front < y < back)
                and not any(goal and left < goal[0] < right and front < goal[1] < back for goal in goals)
            ):
                return True
        return False

    def _plan_land_route(self, source_position, route_destination):
        px, py = source_position
        x, y = route_destination
        route = self._plan_open_route(source_position, route_destination)
        # Swing the first and last north-south legs round any building in their way.
        if not route:
            middle = (px + x) / 2
            lane = self._free_lane(middle, py, y, middle) if abs(py - y) > 0.5 else middle
            return [(lane, py), (lane, y)] if lane != middle else route
        first_x, first_y = route[0]
        if abs(first_x - px) < 0.01 and abs(first_y - py) > 0.5:
            lane = self._free_lane(px, py, first_y, x)
            if lane != px:
                route[0:1] = [(lane, py), (lane, first_y)]
        last_x, last_y = route[-1]
        if abs(last_x - x) < 0.01 and abs(last_y - y) > 0.5:
            lane = self._free_lane(x, last_y, y, x)
            if lane != x:
                route[-1:] = [(lane, last_y), (lane, y)]
        return route

    def _plan_open_route(self, source_position, route_destination):
        px, py = source_position
        x, y = route_destination
        route = []
        if abs(px - x) > 0.50:
            # Follow the pedestrian route outside the berths and cross the slipways on the south side.
            if px < -33:
                via_anterior = min((self._land_plot_center(i) for i in (0, 1)), key=lambda a: abs(a - px)) + 4.75
                route.extend([(via_anterior, py), (via_anterior, 3.87)])
            elif abs(py - self.QUAY_WALKWAY_Y) > 0.12:
                merge_x = px
                if 21.0 <= px <= 28.5 and self.QUAY_WALKWAY_Y < py <= 12.2:
                    # Leave the assembly apron diagonally so more walkers can merge.
                    merge_x += math.copysign(min(abs(x - px), 1.35), x - px)
                route.append((merge_x, self.QUAY_WALKWAY_Y))
            if x < -33:
                if px >= -33:
                    route.extend([(-32.0, self.QUAY_WALKWAY_Y), (-32.0, 3.87)])
                via = min((self._land_plot_center(i) for i in (0, 1)), key=lambda a: abs(a - x)) + 4.75
                route.extend([(via, 3.87), (via, y)])
            else:
                if px < -33:
                    route.extend([(-32.0, 3.87), (-32.0, self.QUAY_WALKWAY_Y)])
                route.append((x, self.QUAY_WALKWAY_Y))
        # Workers walk round the main workshop to painting and fabrication via the west corridor.
        if py >= 24 and px < 5:
            start = [(px, 24.0), (-22.9, 24.0), (-22.9, 21.6), (-31.9, 21.6), (-31.9, self.QUAY_WALKWAY_Y)]
        else:
            start = []
        if y >= 24 and x < 5:
            if start:
                route = [(px, 24.0), (x, 24.0)]
            else:
                route = [
                    (px, self.QUAY_WALKWAY_Y),
                    (-31.9, self.QUAY_WALKWAY_Y),
                    (-31.9, 21.6),
                    (-22.9, 21.6),
                    (-22.9, 24.0),
                    (x, 24.0),
                ]
        elif start:
            route = start + [(x, self.QUAY_WALKWAY_Y)]
            if x < -33:
                via = min((self._land_plot_center(i) for i in (0, 1)), key=lambda a: abs(a - x)) + 4.75
                route = start + [(-32, 3.87), (via, 3.87), (via, y)]
        return route
