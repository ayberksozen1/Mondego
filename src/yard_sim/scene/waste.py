"""Waste rendering for the 3D harbor."""

import math

from panda3d.core import Point3

from yard_sim.resources import localized_text
from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.vessel_mesh import _VesselMesh


class _WasteTankerScene:
    """One collection journey per model event, on a separate western service berth."""

    BERTH = (-65.5, -15.1)
    LENGTH = 15.2
    PIER = (-62.44, -15.35, 1.34)
    INTAKE = (-2.25, -0.16, 1.55)
    APPROACH = ((-94.0, -79.0), (-75.0, -61.0), (-65.5, -42.0), BERTH)
    DEPARTURE = (BERTH, (-65.5, -41.0), (-74.0, -72.0), (-95.0, -97.0))

    def __init__(self, fleet):
        self.fleet = fleet
        self.harbor_scene = fleet.harbor_scene
        self.game = None
        self.seen = 0
        self.pending = []
        self.phase = None
        self.ship = self.hose = self.wake = self.pier = None
        self.elapsed = 0.0
        self.active = None

    @property
    def watch_position(self):
        if self.phase is not None and self.ship is not None and not self.ship.isHidden():
            return self.ship.getPos(self.fleet.scene_root_node.getParent())
        return None

    def _build(self):
        parent = self.fleet.scene_root_node
        self.ship = parent.attachNewNode('Waste collection tanker')
        m = _VesselMesh()
        keel = [
            (-1.47, 6.8, -0.45),
            (-1.78, -4.8, -0.32),
            (-0.72, -7.1, -0.18),
            (0.72, -7.1, -0.18),
            (1.78, -4.8, -0.32),
            (1.47, 6.8, -0.45),
        ]
        deck = [
            (-1.96, 7.1, 0.79),
            (-2.29, -4.52, 1.10),
            (-0.42, -7.83, 1.30),
            (0.42, -7.83, 1.30),
            (2.29, -4.52, 1.10),
            (1.96, 7.1, 0.79),
        ]
        band = [(x * 0.994, y, z + 0.24) for x, y, z in deck]
        m.add_hull_prism(keel, deck, '294750', '405D69')
        m.add_hull_prism(deck, band, 'A1583C', '9AA4A0')
        for x in (-0.99, 0.99):
            m.add_box(x, -1.04, 1.04, 1.66, 5.22, 0.19, '4E6668')
            m.add_tube((x, -3.81, 2.02), (x, -3.43, 2.02), 0.42, 'B2BDBA', 12, 0.78)
            m.add_tube((x, -3.43, 2.02), (x, 1.38, 2.02), 0.78, 'B7C4BD', 12)
            m.add_tube((x, 1.38, 2.02), (x, 1.81, 2.02), 0.78, '96ABA9', 12, 0.46)
            for y in (-3.02, 0.94):
                m.add_tube((x, y - 0.11, 2.02), (x, y + 0.11, 2.02), 0.812, '657E7F', 12)
            m.add_tube((x, -1.9, 2.82), (x, 1.13, 2.82), 0.075, 'C5794D', 7)
            m.add_tube((x, -1.9, 2.78), (x, -1.9, 3.07), 0.115, 'A15C42', 8)
        m.add_box(0, 4.39, 1.02, 3.15, 3.5, 2.05, 'D5DED0')
        m.add_box(0, 4.39, 3.08, 3.36, 3.64, 0.15, 'B26046')
        for x in (-0.99, 0.0, 0.99):
            m.add_box(x, 2.59, 2.37, 0.82, 0.061, 0.49, '315467')
            m.add_box(x, 6.17, 2.37, 0.82, 0.061, 0.49, '315467')
        m.add_tube((0.72, 5.26, 3.24), (0.72, 5.26, 4.25), 0.19, '536B72', 8)
        m.add_tube((-0.65, 4.33, 3.22), (-0.65, 4.33, 4.6), 0.046, '778886', 5)
        m.add_box(-0.65, 4.33, 4.556, 1.07, 0.15, 0.085, 'AEBEB6')
        m.add_tube((-1.48, -0.16, 1.55), self.INTAKE, 0.13, 'CF8A4E', 8)
        for side in (-1, 1):
            centers = [(side * 2.07, y, 1.10) for y in (-4.5, -2.7, -0.7, 1.3, 3.3, 5.5, 6.75)]
            for x, y, z in centers:
                m.add_tube((x, y, z), (x, y, z + 0.57), 0.036, 'D5DBCC', 5)
            for a, b in zip(centers, centers[1:]):
                m.add_tube((a[0], a[1], a[2] + 0.53), (b[0], b[1], b[2] + 0.53), 0.036, 'D8E0D2', 5)
        m.attach_vessel_mesh(self.ship, 'Tank, piping and bridge')
        self.harbor_scene._add_scene_text(
            localized_text('tanker.vessel'),
            (-1.59, 4.39, 1.89),
            0.35,
            '28434C',
            hpr=(-90.0, 0.0, 0.0),
            parent_node=self.ship,
        )

        base = _HarborMesh()
        base.add_box(-61.5, -7.5, -0.55, 1.65, 15.8, 1.47, '708584')
        base.add_box(-61.5, -7.5, 0.92, 1.85, 15.8, 0.11, 'C8BEA4')
        base.add_box(-62.0, -13.2, -0.50, 1.21, 14.4, 1.44, '557375')
        base.add_box(-62.0, -13.2, 0.94, 1.38, 14.4, 0.09, 'D1BE97')
        for y in (-19.1, -16.1, -13.1, -10.1, -7.1, -4.1, -0.5):
            base.add_box(-62.55, y, -0.42, 0.23, 0.62, 1.39, '384F55')
            base.add_tube((-61.79, y, 1.03), (-61.79, y, 1.30), 0.092, '596765', 7)
        base.add_box(-61.8, -15.35, 1.03, 0.65, 0.88, 0.51, 'AD7050')
        # The shore end of the hose fastens to the pump cabinet's outlet.
        px, py, pz = self.PIER
        base.add_tube((-62.10, py, pz), self.PIER, 0.10, '976542', 10)
        base.add_tube((px + 0.06, py, pz), self.PIER, 0.14, 'D1A272', 10)
        base.add_box(-61.44, -1.11, 1.03, 1.82, 0.20, 1.27, '657E7C')
        self.pier = base.attach_mesh(parent.getParent(), 'West waste collection quay')
        self.harbor_scene._add_scene_text(
            localized_text('tanker.berth'), (-61.47, -1.23, 1.47), 0.21, 'FAE6B9', parent_node=self.pier
        )

        hose = _VesselMesh()
        hose.add_tube((0, 0, 0), (0, 1, 0), 0.081, '9B6B42', 8)
        self.hose = hose.attach_vessel_mesh(parent, 'Waste transfer hose')
        waves = self.fleet.transfer_waves
        self.wake = self.fleet._surface_wake(waves.parent, self.LENGTH)
        waves.attach(self.wake)
        self.ship.hide()
        self.hose.hide()

    def _observe(self, game):
        if game is not self.game:
            self.game, self.seen = game, game.event_serial
            self.pending.clear()
            self.active = self.phase = None
            if self.ship is not None:
                self.ship.hide()
                self.hose.hide()
                self.wake.hide()
        elif game.event_serial != self.seen:
            self.pending.extend(
                event for event in game.yard_events if event['id'] > self.seen and event['kind'] == 'waste_tanker'
            )
            self.seen = game.event_serial
        if game.waste_tanker_order and self.ship is None:
            self._build()
        if self.pier is not None:
            self.pier.show() if game.waste_tanker_order else self.pier.hide()
        if self.active is None and self.pending:
            self.active = self.pending.pop(0)
            self.elapsed = 0.0
            self.ship.show()

    @staticmethod
    def _position(path, ratio):
        elapsed = ratio * (len(path) - 1)
        segment = min(len(path) - 2, int(elapsed))
        fraction = elapsed - segment
        (ax, ay), (bx, by) = path[segment : segment + 2]
        if segment:
            px, py = path[segment - 1]
        else:
            px, py = ax - (bx - ax), ay - (by - ay)
        if segment + 2 < len(path):
            nx, ny = path[segment + 2]
        else:
            nx, ny = bx + (bx - ax), by + (by - ay)
        # A Hermite curve maintains both position and heading through the turn.
        u2, u3 = fraction * fraction, fraction * fraction * fraction

        def axis(a, b, p, n):
            ma, mb = (b - p) * 0.38, (n - a) * 0.38
            value = (2 * u3 - 3 * u2 + 1) * a + (u3 - 2 * u2 + fraction) * ma + (-2 * u3 + 3 * u2) * b + (u3 - u2) * mb
            tangent = (
                (6 * u2 - 6 * fraction) * (a - b) + (3 * u2 - 4 * fraction + 1) * ma + (3 * u2 - 2 * fraction) * mb
            )
            return value, tangent

        x, dx = axis(ax, bx, px, nx)
        y, dy = axis(ay, by, py, ny)
        return x, y, math.degrees(math.atan2(dx, -dy))

    def _connect_hose(self, progress):
        endpoint = self.fleet.scene_root_node.getRelativePoint(self.ship, Point3(*self.INTAKE))
        x, y, z = self.PIER
        start = x, y, z - self.fleet.tide_offset
        point = tuple(a + (b - a) * progress for a, b in zip(start, endpoint))
        self.hose.setPos(*start)
        self.hose.lookAt(*point)
        self.hose.setSy(math.dist(start, point))
        self.hose.show()

    def update(self, game, dt, surface, scene_time):
        self._observe(game)
        if self.active is None:
            return
        self.elapsed += dt
        age = self.elapsed
        smooth = self.harbor_scene._ease_motion
        if age < 8.0:
            self.phase = 'approach'
            x, y, course = self._position(self.APPROACH, smooth(age, 0.0, 8.0))
            heading = course
        elif age < 15.5:
            self.phase = 'collect'
            x, y = self.BERTH
            heading = course = 180.0
        elif age < 24.0:
            self.phase = 'depart'
            x, y, course = self._position(self.DEPARTURE, smooth(age, 15.5, 24.0))
            # Back away from the berth before turning in open water.
            heading = course + 180.0 * (1.0 - smooth(-y, 34.0, 57.0))
        else:
            self.phase = self.active = None
            self.ship.hide()
            self.hose.hide()
            self.wake.hide()
            return
        self.ship.setPos(x, y, 0.12 + 0.047 * math.sin(age * 2.1))
        self.ship.setHpr(heading, 0.0, 0.46 * math.sin(age * 1.84))
        self.fleet._follow_sea(self.ship, self.LENGTH, surface, scene_time)
        strength = 0.80 * (
            smooth(age, 0.0, 1.45) * (1.0 - smooth(age, 6.0, 8.0))
            + smooth(age, 15.5, 17.5) * (1.0 - smooth(age, 22.0, 24.0))
        )
        self.fleet._place_wake(self.wake, self.ship, strength, heading=course)
        connected = smooth(age, 8.2, 9.7) * (1.0 - smooth(age, 13.8, 15.0))
        if self.active['quantity'] > 0 and connected > 0.002:
            self._connect_hose(connected)
        else:
            self.hose.hide()
