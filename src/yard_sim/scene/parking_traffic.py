"""Staff parking arrivals from a reserved gap in the eastbound road traffic."""

from bisect import bisect_right
from math import atan2, ceil, degrees, dist

from yard_sim.scene.harbor_navigation import route_leg_distances


class ParkingVisit:
    SPEED = 7.7
    DAY = (('car', 'BC765A'), ('estate', '647F91'), ('hatchback', 'B5A363'))
    NIGHT = (('van', '8C9C95'), ('pickup', '6F859C'), ('estate', '926E68'))
    # Start between the public-road vehicles whose distance offsets are 118 and 236.
    ROAD_OFFSET = 169.0

    def __init__(self, traffic):
        self.traffic = traffic
        harbor = traffic.harbor
        self.lot_x, self.lot_y = harbor.SUPPORT_BUILDING_SITES['parking']
        gate = harbor.STAFF_GATE_X
        lane = harbor.PUBLIC_ROAD_Y - 1.34
        access = self.lot_y + 4.65
        self.entry_x, self.exit_x = gate - 3.0, gate + 3.0
        self.turn_time = (self.entry_x + traffic.ROAD_LIMIT - self.ROAD_OFFSET) / self.SPEED
        self.lap = 2 * traffic.ROAD_LIMIT / self.SPEED
        # Road vehicles are one third of a lap apart. Merge into the next
        # empty gap after two such intervals, independent of the 96-second day.
        self.period = self.lap * 5 / 3
        self.duration = self.lap * 2 / 3 + (self.exit_x - self.entry_x) / self.SPEED
        self.paths = {}
        bay = self.lot_x - 3.31
        for row, y in enumerate((self.lot_y - 2.31, self.lot_y + 2.02)):
            arrival = (
                (self.entry_x, lane),
                (gate - 1.0, lane - 0.45),
                (gate, lane - 2.2),
                (gate, access + 2.0),
                (gate - 0.7, access + 0.5),
                (gate - 2.0, access),
                (bay + 2.2, access),
                (bay + 0.7, access - 0.45),
                (bay, access - 1.6),
                (bay, y),
            )
            reverse = (
                (bay, y),
                (bay, access - 1.5),
                (bay - 0.55, access - 0.48),
                (bay - 1.7, access),
                (bay - 2.5, access),
            )
            leaving = (
                (bay - 2.5, access),
                (bay - 1.5, access),
                (gate - 2.0, access),
                (gate - 0.5, access + 0.65),
                (gate, access + 2.0),
                (gate, lane - 2.0),
                (gate + 0.7, lane - 0.55),
                (self.exit_x, lane),
            )
            self.paths[row] = tuple(self.curve(path) for path in (arrival, reverse, leaving))
        self.models = {}
        self.vehicle = None
        self.visit = None
        self.session = None
        self.counts = [0, 0]

    @staticmethod
    def curve(waypoints):
        # Evenly spaced control points keep a long straight from pulling a tight
        # corner backward at either end of the access lane.
        points = [waypoints[0]]
        for start, end in zip(waypoints, waypoints[1:]):
            steps = ceil(dist(start, end) / 2.0)
            for step in range(1, steps + 1):
                points.append(tuple(a + (b - a) * step / steps for a, b in zip(start, end)))
        return route_leg_distances(points)[:2]

    @staticmethod
    def sample(path, distance, reversing=False):
        points, lengths = path
        i = min(len(points) - 2, bisect_right(lengths, distance) - 1)
        x, y = points[i]
        dx, dy = points[i + 1][0] - x, points[i + 1][1] - y
        u = (distance - lengths[i]) / (lengths[i + 1] - lengths[i])
        return x + dx * u, y + dy * u, degrees(atan2(dx, -dy)) + (180 if reversing else 0)

    def update(self, t, gain, game):
        harbor = self.traffic.harbor
        level = game.support_buildings['parking']['level']
        # Change vehicles only when the previous one has left the public road.
        road_start = -self.ROAD_OFFSET / self.SPEED
        cycle, clock = divmod(t - road_start, self.period)
        if self.session is not game or not level:
            if self.vehicle:
                self.vehicle['node'].hide()
            self.session, self.visit = game, None
            self.counts = [0, 0]
            if not level:
                return
        if cycle != self.visit:
            if self.vehicle:
                self.vehicle['node'].hide()
            night = int(gain > 0.05)
            choices = self.NIGHT if night else self.DAY
            key = choices[self.counts[night] % len(choices)]
            self.counts[night] += 1
            if key not in self.models:
                model = self.traffic._build_vehicle(*key)
                model['node'].setScale(0.67)
                model['node'].reparentTo(harbor.parking_site)
                self.models[key] = model
            self.vehicle = self.models[key]
            self.vehicle['node'].show()
            self.row = int(level >= 2 and int(cycle) % 2 == 0)
            self.visit = cycle
        elapsed = clock - (self.turn_time - road_start)
        moving = True
        if elapsed < 0 or elapsed >= self.duration:
            x = (
                -self.traffic.ROAD_LIMIT + clock * self.SPEED
                if elapsed < 0
                else self.exit_x + (elapsed - self.duration) * self.SPEED
            )
            y, heading = harbor.PUBLIC_ROAD_Y - 1.34, 90.0
        else:
            arrival, reverse, leaving = self.paths[self.row]
            reverse_start = self.duration - leaving[1][-1] / 3.5 - reverse[1][-1] / 1.25
            if elapsed < arrival[1][-1] / 3.5:
                x, y, heading = self.sample(arrival, elapsed * 3.5)
            elif elapsed < reverse_start:
                x, y = arrival[0][-1]
                heading, moving = 0.0, False
            elif elapsed < self.duration - leaving[1][-1] / 3.5:
                x, y, heading = self.sample(reverse, (elapsed - reverse_start) * 1.25, True)
            else:
                x, y, heading = self.sample(leaving, max(0.0, leaving[1][-1] - (self.duration - elapsed) * 3.5))
        ramp = min(1.0, max(0.0, self.lot_y + 4.8 - y))
        self.vehicle['node'].setPos(x - self.lot_x, y - self.lot_y, 0.035 + ramp * 0.08)
        self.vehicle['node'].setH(heading)
        self.traffic.set_lamps(self.vehicle, gain if moving else 0.0)
