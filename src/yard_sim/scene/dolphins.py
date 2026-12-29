"""An occasional pod visits the clear water seaward of the pontoons."""

import math
from typing import NamedTuple

from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.marine_wildlife import clean_dolphin_water
from yard_sim.scene.dolphin_model import build_dolphin, build_surfacing_trace
from yard_sim.scene.harbor_escort import BEAM as TUG_BEAM
from yard_sim.scene.harbor_escort import LENGTH as TUG_LENGTH


class Passage(NamedTuple):
    start: tuple
    end: tuple
    bend: float
    duration: float
    count: int


# Short crossings inside the offshore shipping lanes, beyond the deepest pontoon.
PASSAGES = (
    Passage((-21.0, -44.5), (7.0, -42.3), -2.0, 21.0, 3),
    Passage((8.0, -44.5), (-19.0, -44.0), -1.6, 23.0, 2),
    Passage((-19.0, -46.5), (9.0, -43.1), -2.0, 20.0, 2),
    Passage((10.0, -44.0), (-21.0, -46.0), -2.1, 24.0, 3),
)
FIRST_WAIT = 24.0
REST = (138.0, 112.0, 172.0, 149.0)
ROUGH_WEATHER = {'storm', 'strong_winds', 'heavy_rain', 'very_heavy_snow'}
MAX_SWELL = 2.3


def _intersects_passage(node, frame, length, beam):
    if node is None or node.isEmpty() or node.isHidden():
        return False
    p = node.getPos(frame)
    heading = math.radians(node.getH(frame))
    across, along = abs(math.sin(heading)), abs(math.cos(heading))
    # Compare against all paths, including the outer follower, with a buffer
    # for the vessel's bow, stern and movement between clearance checks.
    rx = 0.53 * (length * across + beam * along) + 2.5
    ry = 0.53 * (length * along + beam * across) + 2.5
    return -27.0 - rx < p.x < 16.0 + rx and -51.0 - ry < p.y < -40.0 + ry


def clear_of_working_vessels(fleet, frame):
    """The static traffic routes miss the pod. Give working boats and tugs priority."""
    if fleet is None or fleet.yard_game is None:
        return True
    for job in fleet.yard_game.jobs:
        record = fleet.visual_jobs.get(job['id'])
        boat = BOAT_TYPES[job['type']]
        if record and _intersects_passage(record['object_node'], frame, boat['length'], boat['beam']):
            return False
    refit = fleet.refit_transfers.active
    if refit:
        boat = BOAT_TYPES[refit['vessel_type']]
        if _intersects_passage(refit['ship'], frame, boat['length'], boat['beam']):
            return False
        if _intersects_passage(refit.get('tug'), frame, TUG_LENGTH, TUG_BEAM):
            return False
    for motion in fleet.refit_transfer_panel.values():
        if _intersects_passage(motion.get('tug'), frame, TUG_LENGTH, TUG_BEAM):
            return False
    for record in fleet.recent_launches:
        boat = BOAT_TYPES[record['vessel_type']]
        if _intersects_passage(record['object_node'], frame, boat['length'], boat['beam']) or _intersects_passage(
            record.get('tug'), frame, TUG_LENGTH, TUG_BEAM
        ):
            return False
    return True


class DolphinVisits:
    def __init__(self, parent):
        self.root = parent.attachNewNode('Visiting dolphin pod')
        self.members = []
        for scale in (1.0, 0.94, 0.84):
            body, tail = build_dolphin(self.root)
            body.setScale(scale)
            trace = build_surfacing_trace(self.root)
            self.members.append((body, tail, trace))
        self.root.hide()
        self.game = None
        self.visit_index = None
        self.age = 0.0
        self.waiting = FIRST_WAIT
        self.interval = FIRST_WAIT
        self.next_visit = 0
        self._traffic_check = 0.0

    def _end_visit(self):
        self.root.hide()
        self.visit_index = None
        self.age = 0.0
        self.waiting = self.interval

    def update(self, game, dt, t, surface, tide, *, playing=True, waves=True, daylight=1.0, fleet=None):
        """Advance only in the active harbor. Tide is the current rendered waterline."""
        if game is not self.game:
            self.game = game
            self.next_visit = 0
            self.interval = FIRST_WAIT
            self._end_visit()
        if not clean_dolphin_water(game) or game.weather in ROUGH_WEATHER or surface.offshore_height > MAX_SWELL:
            if self.visit_index is not None:
                self._end_visit()
            self.waiting = self.interval
            return
        if not playing or dt <= 0.0:
            if self.visit_index is not None:
                # The harbor's tide and rendered swell can still change in a
                # paused view. Keep the frozen pose registered to that water.
                route = PASSAGES[self.visit_index]
                for i in range(route.count):
                    self._swim(i, route, surface, t, tide, waves, daylight)
            return
        if self.visit_index is None:
            self.waiting -= dt
            if self.waiting > 0.0:
                return
            if not clear_of_working_vessels(fleet, self.root.getParent()):
                self.waiting = 3.0
                return
            self.visit_index = self.next_visit % len(PASSAGES)
            self.interval = REST[self.visit_index]
            self.next_visit += 1
            self.age = -self.waiting
            self._traffic_check = self.age + 0.4
            self.root.show()
            route = PASSAGES[self.visit_index]
            for i, (body, _, trace) in enumerate(self.members):
                body.show() if i < route.count else body.hide()
                trace.hide()
        else:
            self.age += dt
        route = PASSAGES[self.visit_index]
        if self.age >= route.duration:
            self._end_visit()
            return
        if self.age >= self._traffic_check:
            self._traffic_check = self.age + 0.4
            if not clear_of_working_vessels(fleet, self.root.getParent()):
                self._end_visit()
                return
        for i in range(route.count):
            self._swim(i, route, surface, t, tide, waves, daylight)

    def _swim(self, i, route, sea, t, tide, waves, daylight):
        age, u = self.age, self.age / route.duration
        x0, y0 = route.start
        dx, dy = route.end[0] - x0, route.end[1] - y0
        y = y0 + dy * u + route.bend * math.sin(math.pi * u)
        tangent_y = dy + math.pi * route.bend * math.cos(math.pi * u)
        magnitude = math.hypot(dx, tangent_y)
        fx, fy = dx / magnitude, tangent_y / magnitude
        across = (0.0, -1.65, 1.68)[i] + 0.21 * math.sin(age * 0.49 + i)
        x = x0 + dx * u - i * 1.95 * fx + across * fy
        y += -i * 1.95 * fy - across * fx
        heading = math.degrees(math.atan2(-fx, fy))
        # Breathe on individual rhythms; descend before either end of the visit.
        period = (5.45, 5.75, 5.18)[i]
        phase = math.tau * (age - 2.65 - 0.48 * i - 0.22 * self.visit_index) / period
        roll = 0.5 + 0.5 * math.cos(phase)
        edge = max(0.0, min(1.0, age / 2.5, (route.duration - age) / 2.7))
        envelope = edge * edge * (3.0 - 2.0 * edge)
        depth = -1.52 + 1.74 * roll * envelope
        local_z = tide + (sea.mesh_elevation(x, y, t) if waves else 0.0)
        body, tail, trace = self.members[i]
        body.setPos(x, y, local_z + depth)
        body.setHpr(heading, -20.0 * math.sin(phase) * envelope, 2.5 * math.sin(age * 0.66 + i))
        tail.setP(12.0 * math.cos(3.35 * age + i * 1.3) - 3.0 * math.sin(phase))
        # Only a surfacing back disturbs the surface. The trace lies on its local slope.
        strength = min(1.0, max(0.0, (depth + 0.49) / 0.64))
        if not strength:
            trace.hide()
            return
        trace.show()
        if waves:
            pitch = math.degrees(math.atan(sea.mesh_elevation(x + fx, y + fy, t) - (local_z - tide)))
            bank = -math.degrees(math.atan(sea.mesh_elevation(x + fy, y - fx, t) - (local_z - tide)))
        else:
            pitch = bank = 0.0
        trace.setPos(x, y, local_z + 0.022)
        trace.setHpr(heading, pitch, bank)
        trace.setScale(0.91 + 0.15 * strength, 0.90 + 0.18 * strength, 1.0)
        tone = 0.29 + 0.71 * daylight
        trace.setColorScale(tone, tone, tone, 0.77 * strength)
