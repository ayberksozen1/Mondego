"""Fire rendering for the 3D harbor."""

import math

from panda3d.core import Point3, TransparencyAttrib, Vec3

from yard_sim.resources import localized_text
from yard_sim.scene.geometry import _HarborMesh, blend_course_heading
from yard_sim.scene.worker import _YardWorker


# Building slipways, a travel lift, logistics, and water quality.
class _FireResponseScene:
    """Animate confirmed workshop fires without changing the repair schedule."""

    PROFILE = ((1.15, 9.0, 2.35, 9.5), (1.05, 7.6, 2.2, 7.8), (0.90, 7.0, 2.15, 6.2))
    PARKING = ((-13.8, 8.40), (-7.15, 8.40))
    PUMP_OUTLET = (-1.10, 1.62, 1.20)
    QUAY_TURNOUTS = ((-6.3, 13.8), (0.2, 11.3))
    QUAY_REVERSE = 1.65
    BAY_PARK_TIME = 4.25
    # Keep the two truck teams outside the bodywork and give each responder
    # a clear line from the staging side to their assignment and back.
    CREW = (
        (0, (-16.65, 9.82), (-17.15, 8.84), (-19.3, 11.7, 7.34)),
        (0, (-14.21, 9.86), (-15.42, 9.84), None),
        (0, (-17.91, 9.70), (-18.75, 8.50), None),
        (1, (-9.86, 9.78), (-10.85, 8.91), (-13.5, 11.2, 7.16)),
    )
    RECOVERY_SECONDS = 13.0

    def __init__(self, port):
        self.port = port
        self.root = port.scene_root_node.attachNewNode('Fire response')
        self.fleet_root = port.scene_root_node.attachNewNode('Fire appliances')
        self.game = None
        self.seen, self.level = 0, 0
        self.age = self.recovery = None
        self.closed = self.road_reserved = False
        self.phase = 'idle'
        self.intensity = 0.0
        self.trucks = []
        self.wheels = {}
        self.fleet_level = self.parked_level = None
        self.routes = ()
        self.people = []
        self.lines = []
        self.flames, self.smoke = self._build_fire()
        self.warning = port._add_scene_text(
            localized_text('yard_scene.visual_emergencies.text_line.1'),
            (-17.0, 9.72, 5.32),
            0.46,
            'FFE3A7',
            parent_node=self.root,
        )
        self.root.hide()

    def _build_fire(self):
        flames, smoke = [], []
        origins = (
            (-23.3, 11.31),
            (-22.75, 12.12),
            (-22.08, 11.67),
            (-21.56, 12.78),
            (-20.71, 11.02),
            (-20.36, 12.22),
            (-19.65, 11.45),
            (-18.68, 12.54),
            (-17.88, 12.15),
            (-17.48, 10.74),
            (-16.6, 11.88),
            (-15.95, 11.23),
            (-15.06, 12.51),
            (-14.05, 11.66),
        )
        for x, y in origins:
            m = _HarborMesh()
            m.add_tube((0.0, 0.0, 0.0), (0.17, 0.0, 2.65), 0.56, 'E55527', 7, 0.025)
            m.add_tube((-0.12, -0.13, 0.0), (-0.27, -0.10, 1.78), 0.42, 'F59738', 7, 0.018)
            m.add_tube((0.02, -0.25, 0.02), (0.12, -0.22, 1.28), 0.28, 'FFE09A', 7, 0.012)
            node = m.attach_mesh(self.root, 'Roof flames')
            node.setPos(x, y, 6.80 + (y - 10.0) * 0.25)
            node.setLightOff(2)
            flames.append(node)
        for _ in range(15):
            m = _HarborMesh()
            for x, y, z, base, top in (
                (0.0, 0.0, 0.0, 0.52, 0.83),
                (0.50, 0.13, 0.18, 0.43, 0.57),
                (-0.47, -0.09, 0.31, 0.36, 0.52),
            ):
                m.add_tube((x, y, z), (x - 0.11, y + 0.15, z + 0.78), base, '525C60', 7, top)
                m.add_tube((x - 0.11, y + 0.15, z + 0.78), (x - 0.06, y + 0.05, z + 1.15), top, '717A7B', 7, top * 0.48)
            node = m.attach_mesh(self.root, 'Workshop smoke')
            node.setTransparency(TransparencyAttrib.MAlpha)
            node.setDepthWrite(False)
            smoke.append(node)
        return flames, smoke

    @staticmethod
    def _wheel(parent, side, axle_y):
        wheel = _HarborMesh()
        wheel.add_tube((-side * 0.10, 0.0, 0.0), (side * 0.10, 0.0, 0.0), 0.405, '303B3F', 12)
        wheel.add_tube((side * 0.10, 0.0, 0.0), (side * 0.119, 0.0, 0.0), 0.193, '778481', 10)
        unit = wheel.attach_mesh(parent, 'Road wheel')
        unit.setPos(side * 0.97, axle_y, 0.411)
        return unit

    @classmethod
    def attach_engine_body(cls, node, paint):
        """Fit the shared pumper body and return its four wheel nodes."""
        m = _HarborMesh()
        m.add_disc(0.0, 0.0, 0.017, 1.14, 2.63, '727D75', 18)
        m.add_box(0.0, 0.0, 0.38, 1.99, 4.92, 0.34, '3C4849')
        m.add_box(0.0, -1.53, 0.72, 1.97, 1.65, 1.58, 'BD3E32')
        m.add_box(0.0, 0.81, 0.69, 2.04, 2.98, 1.50, paint)
        m.add_box(0.0, -2.37, 1.34, 1.62, 0.055, 0.67, '709EAD')
        m.add_box(0.0, -2.405, 1.33, 0.034, 0.023, 0.70, '344B52')
        m.add_box(0.0, -2.383, 0.72, 0.72, 0.046, 0.30, '485B5F')
        for z in (0.77, 0.85, 0.93):
            m.add_box(0.0, -2.413, z, 0.65, 0.023, 0.018, 'A2ACA5')
        m.add_box(0.0, -2.414, 0.39, 1.97, 0.17, 0.23, 'C6CCC2')
        m.add_box(0.0, 2.33, 0.44, 2.01, 0.16, 0.25, 'C6CCC2')
        m.add_box(0.0, 2.32, 0.88, 1.63, 0.072, 1.11, '515C5C')
        for x in (-0.84, 0.84):
            m.add_box(x, -2.49, 0.96, 0.26, 0.08, 0.19, 'F6DC92')
            m.add_box(x, 2.46, 0.82, 0.23, 0.076, 0.17, 'ED886B')
            m.add_tube((x, 0.10, 2.24), (x, 2.18, 2.24), 0.045, 'BAC4BC', 6)
        for y in (0.24, 0.61, 0.98, 1.35, 1.72, 2.09):
            m.add_tube((-0.84, y, 2.24), (0.84, y, 2.24), 0.039, 'C7CEBF', 6)
        for side in (-1, 1):
            m.add_box(side * 0.990, -1.51, 1.44, 0.047, 0.94, 0.58, '6C9DAD')
            m.add_box(side * 1.031, 0.52, 0.91, 0.055, 1.46, 0.93, '8F9E9A')
            for z in (1.05, 1.19, 1.33, 1.47, 1.61):
                m.add_box(side * 1.065, 0.52, z, 0.021, 1.34, 0.026, '697E7C')
            m.add_tube((side * 0.98, -2.14, 1.72), (side * 1.13, -2.19, 1.91), 0.023, '4D5C60', 6)
            m.add_box(side * 1.13, -2.19, 1.81, 0.080, 0.15, 0.22, '44595C')
            m.add_box(side * 1.044, 0.53, 1.82, 0.044, 1.50, 0.10, 'E4E0CD')
            m.add_box(side * 1.042, 1.72, 0.96, 0.056, 0.65, 0.83, '7E8B86')
            m.add_box(side * 1.019, -1.58, 1.15, 0.042, 1.47, 0.16, 'E6B964')
            outlet_x, outlet_y, outlet_z = cls.PUMP_OUTLET
            m.add_tube((side * 0.87, outlet_y, outlet_z), (-side * outlet_x, outlet_y, outlet_z), 0.124, 'CBBA81', 9)
        m.attach_mesh(node, 'Cab, lockers and ladder')
        return [cls._wheel(node, side, y) for y in (-1.62, 1.57) for side in (-1, 1)]

    def _truck(self, index):
        node = self.fleet_root.attachNewNode('Fire engine ' + str(index + 1))
        self.wheels[index] = self.attach_engine_body(node, 'A9352C' if index == 0 else 'C0493C')
        if index == 0:
            heavy = _HarborMesh()
            heavy.add_box(0.0, 2.46, 0.67, 2.03, 0.82, 1.52, 'AB3C31')
            heavy.add_box(0.0, 2.77, 0.87, 1.66, 0.25, 1.09, '647A7B')
            heavy.add_box(0.0, 2.88, 0.41, 2.03, 0.19, 0.22, 'C4CBC3')
            heavy.add_box(0.0, 0.77, 2.15, 1.80, 3.98, 0.14, '96A8A3')
            for side in (-1, 1):
                heavy.add_box(side * 1.025, 2.39, 1.22, 0.046, 0.73, 0.11, 'E8D585')
                for z in (2.40, 2.69):
                    heavy.add_tube((side * 0.40, -1.69, z), (side * 0.40, 2.52, z), 0.041, 'D4DAD0', 7)
                for n in range(8):
                    y = -1.69 + n * 0.52
                    heavy.add_tube((side * 0.40, y, 2.40), (side * 0.40, y + 0.46, 2.69), 0.021, 'ACB9B2', 6)
                heavy.add_box(side * 0.72, 2.924, 0.81, 0.29, 0.05, 0.22, 'E79571')
            for n in range(11):
                y = -1.63 + n * 0.405
                heavy.add_tube((-0.40, y, 2.44), (0.40, y, 2.44), 0.028, 'B9C9C1', 6)
            for y in (-0.81, 1.63):
                heavy.add_box(0.0, y, 2.26, 1.12, 0.19, 0.18, 'AB5443')
            self.heavy_equipment = heavy.attach_mesh(node, 'Tandem axle, rear tank and trussed rescue ladder')
            self.wheels[index].extend(self._wheel(self.heavy_equipment, side, 0.58) for side in (-1, 1))
            self.heavy_equipment.hide()
        self.port._add_scene_text('112', (1.065, 1.12, 1.99), 0.24, 'F4E3C7', hpr=(90.0, 0.0, 0.0), parent_node=node)
        self.port._add_scene_text('112', (-1.065, 1.12, 1.99), 0.24, 'F4E3C7', hpr=(-90.0, 0.0, 0.0), parent_node=node)
        bulbs = []
        for side in (-1, 1):
            beacon = _HarborMesh()
            beacon.add_box(side * 0.48, -1.28, 2.28, 0.44, 0.26, 0.23, '83C8FB')
            lamp = beacon.attach_mesh(node, 'Blue beacon')
            lamp.setLightOff(2)
            bulbs.append(lamp)
        node.hide()
        return node, bulbs

    @staticmethod
    def _segment(parent, radius, color, title):
        mesh = _HarborMesh()
        mesh.add_tube((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), radius, color, 6)
        return mesh.attach_mesh(parent, title)

    def _line(self):
        group = self.root.attachNewNode('Hose and water jet')
        hose = [self._segment(group, 0.052, 'D9B873', 'Hose') for _ in range(4)]
        barrel = _HarborMesh()
        for start, end, radius, color in (
            (0.0, 0.18, 0.064, 'AD996A'),
            (0.18, 0.69, 0.047, '334A51'),
            (0.69, 0.86, 0.059, 'BCC4B7'),
            (0.86, 1.0, 0.069, '394D54'),
        ):
            barrel.add_tube((0.0, start, 0.0), (0.0, end, 0.0), radius, color, 8)
        nozzle = barrel.attach_mesh(group, 'Attack nozzle')
        stream = group.attachNewNode('Water jet')
        stream.setLightOff(1)
        stream.setTransparency(TransparencyAttrib.MAlpha)
        stream.setDepthWrite(False)
        jet = [self._segment(stream, 0.090, 'AFE7F0', 'Water') for _ in range(12)]
        drops = [self._segment(stream, 0.066, 'E2FBF9', 'Spray') for _ in range(13)]
        group.hide()
        return group, hose, nozzle, stream, jet, drops

    def _ensure_crew(self):
        if self.people:
            return
        actors = self.port.app.yard_staff
        for i in range(len(self.CREW)):
            person = _YardWorker(actors, 80 + i, role='fire')
            person.object_node.setName('Firefighter ' + str(i + 1))
            person.object_node.reparentTo(self.root)
            person.object_node.hide()
            self.people.append(person)
        self.lines = [self._line(), self._line()]

    def _origin(self, station, index):
        if not station:
            return 66.0, self.port.SERVICE_ROAD_Y
        sx, sy = self.port.SUPPORT_BUILDING_SITES['fire_station']
        dx, dy = self.port.FIRE_APRON_STALLS[index]
        return sx + dx, sy + dy

    def dispatch_origin(self):
        station = self.level if self.age is not None else (self.fleet_level or 0)
        return self._origin(station, 0)

    def _route(self, station, index):
        x = self.port.ENTRANCE_ROAD_X
        origin = self._origin(station, index)
        if station:
            sx, sy = self.port.SUPPORT_BUILDING_SITES['fire_station']
            bends = tuple((sx + dx, sy + dy) for dx, dy in self.port.FIRE_ACCESS_BENDS)
            entry = (origin, (origin[0], bends[0][1]), *bends, (x, bends[-1][1]))
        else:
            entry = (origin, (x, origin[1]))
        return entry + ((x, 16.0), (x - 0.60, 12.25), (x - 0.90, 8.4), self.PARKING[index])

    @staticmethod
    def _arc(start, angle, sweep, radius):
        """Signed radius follows the steered axle forward or in reverse."""
        end = angle + sweep
        return (
            start[0] + radius * (math.sin(end) - math.sin(angle)),
            start[1] - radius * (math.cos(end) - math.cos(angle)),
            math.degrees(end) + 90.0,
        )

    def _return_route(self, level, index):
        x = self.port.ENTRANCE_ROAD_X
        tx, ty = self.QUAY_TURNOUTS[index]
        py = self.PARKING[index][1]
        reverse = (self.PARKING[index], (tx, py), (tx, ty))
        road = ((tx, ty), (tx, py), (x - 0.90, py), (x - 0.60, 12.25), (x, 16.0))
        home = self._origin(level, index)
        if not level:
            return reverse, road + ((x, home[1]), home), None
        # Pull past the bay at an angle, change gear, then back straight through the door.
        sx, sy = self.port.SUPPORT_BUILDING_SITES['fire_station']
        apron = sy + self.port.FIRE_ACCESS_BENDS[1][1]
        join, lane = self.port.FIRE_ACCESS_BENDS[-1]
        lane += sy
        entry_offset, forward_radius, reverse_radius, steering = (
            (0.0, 3.0, 2.3, 52.0) if index == 0 else (1.53, 3.45, 3.66, 79.0)
        )
        alpha = math.radians(steering)
        start = (
            home[0] + forward_radius * math.sin(alpha) - reverse_radius * (1.0 - math.sin(alpha)),
            apron + entry_offset,
        )
        cusp = self._arc(start, math.pi, alpha, forward_radius)
        straight = self._arc(cusp, math.pi + alpha, math.pi / 2 - alpha, -reverse_radius)
        road += (
            (x, 29.0),
            (x - 0.65, 33.60),
            (x - 0.95, lane),
            (sx + join, lane),
            (start[0] + 7.0, apron),
            (start[0] + 3.0, start[1]),
            start,
        )
        return reverse, road, (start, cusp, straight, alpha, forward_radius, reverse_radius)

    def _return_pose(self, index, elapsed, drive):
        reverse, road, bay = self.returns[index]
        route_pose = self.port.operations_panel._freight_route_pose
        ease = self.port._ease_motion
        if elapsed < self.QUAY_REVERSE:
            x, y, h = route_pose(reverse, ease(elapsed, 0.0, self.QUAY_REVERSE), 'truck')
            return x, y, h + 180.0
        elapsed -= self.QUAY_REVERSE
        if elapsed <= drive or bay is None:
            return route_pose(road, ease(elapsed, 0.0, drive), 'truck')
        elapsed -= drive
        start, cusp, straight, alpha, forward_radius, reverse_radius = bay
        if elapsed < 1.15:
            return self._arc(start, math.pi, alpha * ease(elapsed, 0.0, 1.15), forward_radius)
        if elapsed < 2.05:
            turn = (math.pi / 2 - alpha) * ease(elapsed, 1.15, 2.05)
            return self._arc(cusp, math.pi + alpha, turn, -reverse_radius)
        home = self._origin(self.level, index)
        u = ease(elapsed, 2.05, self.BAY_PARK_TIME)
        return home[0], straight[1] + (home[1] - straight[1]) * u, 0.0

    def _fleet(self, level):
        if self.fleet_level == level:
            return
        self.fleet_level = level
        if not self.trucks:
            self.trucks = [self._truck(0), self._truck(1)]
        heavy = level == 2
        self.heavy_equipment.show() if heavy else self.heavy_equipment.hide()
        self.trucks[0][0].setScale(*((1.075, 1.14, 1.07) if heavy else (1.0, 1.0, 1.0)))
        self.routes = tuple(self._route(level, i) for i in range(len(self.PARKING)))
        self.returns = tuple(self._return_route(level, i) for i in range(len(self.PARKING)))

    def _standby(self, level):
        if self.parked_level == level:
            return
        self.parked_level = level
        if level or self.trucks:
            self._fleet(level)
        for index, (truck, bulbs) in enumerate(self.trucks):
            self._set_garage_door(index, 0.0)
            if index >= level:
                truck.hide()
                continue
            self._ride_pose(index, *self._origin(level, index), 0.0)
            truck.show()
            for light in bulbs:
                light.setColorScale(0.46, 0.61, 0.70, 1.0)

    def _set_garage_door(self, index, opening):
        # A station can finish upgrading while a crew is out. Both shells share bay zero.
        for level in range(index + 1, 3):
            self.port.set_fire_garage_opening(level, index, opening)

    def _ride_pose(self, index, x, y, heading):
        truck = self.trucks[index][0]
        surface = self.port.fire_access_elevation
        angle = math.radians(heading)
        c, s = math.cos(angle), math.sin(angle)
        nose, tail = 1.62 * truck.getSy(), 1.57 * truck.getSy()
        half_track = 0.97 * truck.getSx()
        wheelbase = nose + tail
        heights = [
            surface(x + side * c + fore * s, y + side * s - fore * c)
            for fore in (nose, -tail)
            for side in (-half_track, half_track)
        ]
        fl, fr, bl, br = heights
        front, back = (fl + fr) / 2.0, (bl + br) / 2.0
        z = (front * tail + back * nose) / wheelbase
        pitch = math.atan2(back - front, wheelbase)
        crossfall = ((fr - fl) * tail + (br - bl) * nose) / wheelbase
        roll = -math.atan2(crossfall * math.cos(pitch), 2.0 * half_track)
        truck.setPos(x, y, z + 0.02)
        truck.setHpr(heading, math.degrees(pitch), math.degrees(roll))

        # A rigid chassis cannot sit on every tyre where the level apron meets
        # the banked ramp. Move the wheels on their own suspension over the join.
        tilted = max(heights) - min(heights) > 0.0001
        matrix = truck.getMat(self.fleet_root) if tilted else None
        for wheel in self.wheels[index]:
            if not tilted:
                wheel.setZ(0.411)
                wheel.setR(0.0)
                continue
            edge, axle = wheel.getX(), wheel.getY()
            tire = [matrix.xformPoint(Point3(edge + offset, axle, 0.006)) for offset in (-0.10, 0.10)]
            left, right = [self.port.fire_road_surface(pt.x, pt.y) + 0.008 - pt.z for pt in tire]
            wheel.setR(-math.degrees(math.atan2(right - left, 0.20 * truck.getSx())))
            travel = (left + right) / (2.0 * truck.getSz() * math.cos(pitch) * math.cos(roll))
            wheel.setZ(0.411 + travel)

    def _vehicles(self, age, drive, depart_at):
        ease = self.port._ease_motion
        return_seconds = self.QUAY_REVERSE + drive + (self.BAY_PARK_TIME if self.level else 0.0)
        for index, (truck, bulbs) in enumerate(self.trucks):
            lag = 1.20 * index
            deployed = index == 0 or self.level == 2
            delay_back = 3.4 if self.level == 2 and index == 0 else 0.0
            returning = age - depart_at - delay_back
            active = lag <= age and returning < return_seconds
            if not deployed or not (self.level or active):
                truck.hide()
                continue
            truck.show()
            if returning < 0.0:
                f = ease(age, lag, lag + drive)
                x, y, h = self.port.operations_panel._freight_route_pose(self.routes[index], f, 'truck')
            else:
                x, y, h = self._return_pose(index, returning, drive)
            if self.level:
                on_alarm = ease(self.age, 0.0, 0.60) * (1.0 - ease(age, lag + 2.10, lag + 2.90))
                on_return = ease(returning, drive, drive + 0.70) * (
                    1.0 - ease(returning, return_seconds, return_seconds + 0.72)
                )
                self._set_garage_door(index, max(on_alarm, on_return))
            self._ride_pose(index, x, y, h)
            for side, light in enumerate(bulbs):
                color = (1.4, 1.5, 1.65, 1.0) if active and int(age * 7.0 + side) % 2 else (0.46, 0.61, 0.70, 1.0)
                light.setColorScale(*color)
        return age >= depart_at + return_seconds + (3.4 if self.level == 2 else 0.0) + (0.72 if self.level else 0.0)

    @staticmethod
    def _set_segment(node, start, end):
        node.setPos(*start)
        node.lookAt(*end)
        node.setSy(math.dist(start, end))

    def _spray(self, line, truck, person, target, deployed, reach, intensity, age):
        group, hose, nozzle, stream, jet, drops = line
        group.show() if deployed else group.hide()
        if not reach:
            return
        tx, ty, tz = target
        tx += 0.57 * math.sin(age * 1.3 + truck * 1.7)
        ty += 0.19 * math.cos(age * 1.6)
        arc = 4.0 * 2.08
        grip = self.root.getRelativePoint(person.torso_joint, Point3(0.04, 0.26, 0.23))
        aim = Point3(tx, ty, tz + arc) - grip
        aim.normalize()
        base, tip = grip - aim * 0.09, grip + aim * 0.37
        lateral = self.root.getRelativeVector(person.object_node, Vec3(1.0, 0.0, 0.0))
        lateral -= aim * lateral.dot(aim)
        lateral.normalize()
        person.reach_for(1, self.root, grip + lateral * 0.044, 0.246, reach)
        person.reach_for(0, self.root, grip + aim * 0.18 - lateral * 0.044, 0.246, reach)
        if not deployed:
            return
        self._set_segment(nozzle, base, tip)

        outlet = self.root.getRelativePoint(self.trucks[truck][0], Point3(*self.PUMP_OUTLET))
        x, y = self.PARKING[truck]
        path = (
            outlet,
            (x + 1.60, y + 1.09, 1.76),
            (x - 0.37, y + 1.10, 1.76),
            (base.x + 0.46, base.y - 0.56, 1.76),
            base,
        )
        for segment, a, b in zip(hose, path, path[1:]):
            self._set_segment(segment, a, b)

        def water(u):
            return (tip.x + (tx - tip.x) * u, tip.y + (ty - tip.y) * u, tip.z + (tz - tip.z) * u + arc * u * (1.0 - u))

        stream.show() if intensity > 0.01 else stream.hide()
        if intensity <= 0.01:
            return
        for i, segment in enumerate(jet):
            a, b = i / len(jet), (i + 1) / len(jet)
            self._set_segment(segment, water(a), water(b))
            segment.setColorScale(1.0, 1.0, 1.0, intensity * (0.71 + 0.22 * math.sin(age * 18.0 - i * 0.72)))
        for i, drop in enumerate(drops):
            q = 0.08 + 0.92 * ((age * 2.3 + i / len(drops)) % 1.0)
            px, py, pz = water(q)
            drift = q * q * 0.16 * math.sin(i * 2.39)
            self._set_segment(drop, (px + drift, py, pz), (px + drift + 0.05, py + 0.03, pz + 0.17))
            drop.setColorScale(1.0, 1.0, 1.0, intensity * 0.72)

    def _crew(self, t, dt, age, drive, spray_at, spray_end, intensity):
        line_index = 0
        ease = self.port._ease_motion
        release_at = spray_end + 0.75
        turn_back = ease(age, release_at, release_at + 0.85)
        pack = ease(age, release_at, spray_end + 2.35)
        for i, (person, (truck, origin, destination, target)) in enumerate(zip(self.people, self.CREW)):
            arrived = drive + truck * 1.20 + i * 0.10
            on_site = max(arrived + 0.95, spray_at)
            walk = ease(age, arrived, on_site)
            active = i < (2, 3, 4)[self.level] and age >= arrived and pack < 1.0
            pickup = min(arrived + 0.80, on_site - 0.20)
            holding = target is not None and active and pickup <= age <= release_at
            reach = (
                ease(age, arrived, pickup) * (1.0 - ease(age, release_at, release_at + 0.70))
                if target is not None and active
                else 0.0
            )
            person.object_node.show() if active else person.object_node.hide()
            if active:
                base_x, base_y = origin
                x, y = destination
                progress = walk * (1.0 - pack)
                person.object_node.setPos(base_x + (x - base_x) * progress, base_y + (y - base_y) * progress, 1.705)
                walking = walk < 1.0 or pack > 0.0
                forward = math.degrees(math.atan2(base_x - x, y - base_y))
                facing = math.degrees(math.atan2(x - target[0], target[1] - y)) if target else 45.0
                turn_in = ease(age, on_site - 0.75, on_site)
                heading = blend_course_heading(forward, facing, turn_in)
                person.object_node.setH(blend_course_heading(heading, forward + 180.0, turn_back))
                person.pose_worker(dt, t, walking, 'walk_pose' if walking else 'pause_state', grips=(holding, holding))
                if target:
                    brace = turn_in * (1.0 - turn_back)
                    hip, pitch = person.hip_joint.getZ(), person.torso_joint.getP()
                    person.hip_joint.setZ(hip + (0.82 - hip) * brace)
                    person.torso_joint.setP(pitch + (-9.0 - pitch) * brace)
            if target is not None:
                self._spray(
                    self.lines[line_index],
                    truck,
                    person,
                    target,
                    holding,
                    reach,
                    intensity if walk >= 1.0 else 0.0,
                    age,
                )
                line_index += 1

    def _plume(self, t, game, power):
        self.intensity = power
        for i, flame in enumerate(self.flames):
            if power > 0.025:
                flare = 0.87 + 0.24 * math.sin(t * 7.6 + i * 2.13)
                flame.setScale(
                    (0.36 + 0.64 * power) * flare, 0.52 + 0.48 * power, power * (1.0 + 0.21 * math.sin(t * 8.1 + i))
                )
                flame.setP(7.0 + 9.0 * math.sin(t * 5.2 + i))
                flame.show()
            else:
                flame.hide()
        lingering = 0.34 if self.closed else 0.35 * (1.0 - min(1.0, (self.recovery or 0.0) / self.RECOVERY_SECONDS))
        wind = 1.62 if game.weather in ('storm', 'strong_winds') else 1.0
        for i, puff in enumerate(self.smoke):
            q = (t * 0.22 + i / len(self.smoke)) % 1.0
            grey = 1.02 - power * 0.31
            puff.setPos(-22.6 + (i % 6) * 2.03 + q * 4.9 * wind, 12.1 + q * 4.5 * wind, 7.64 + q * 7.7)
            puff.setScale((0.56 + q * 1.55) * (0.64 + 0.43 * power))
            puff.setH(i * 77.0 + t * 12.0)
            puff.setColorScale(grey, grey, grey, (1.0 - q) * max(lingering, power * 0.69))

    @property
    def watch_button_key(self):
        if self.age is not None:
            return 'fire.watch_response'
        if self.closed or self.phase == 'recovery':
            return 'fire.watch_workshop'
        return None

    def _observe(self, game, dt):
        current = game.fire['started_day']
        closed = bool(game.fire_days_remaining())
        if game is not self.game:
            self.game, self.seen = game, current
            self.age = self.recovery = None
            self.closed = closed
            self.parked_level = None
        elif current != self.seen:
            self.seen, self.level = current, game.fire_protection(current)['level']
            self.age = 0.0 if closed else None
            self.recovery = None
        if self.closed and not closed:
            self.recovery = 0.0
        self.closed = closed
        if self.recovery is not None:
            self.recovery = min(self.RECOVERY_SECONDS, self.recovery + dt)

    def update(self, game, t, dt):
        self._observe(game, dt)
        pending_smoke = self.recovery is not None and self.recovery < self.RECOVERY_SECONDS
        self.road_reserved = self.age is not None
        if self.road_reserved:
            self._fleet(self.level)
            self.parked_level = None
        else:
            self._standby(game.support_buildings['fire_station']['level'])
        if not (self.road_reserved or self.closed or pending_smoke):
            self.root.hide()
            self.phase = 'idle'
            self.intensity = 0.0
            return
        self.root.show()
        self.warning.show() if self.closed else self.warning.hide()
        flame = 0.0
        if self.age is not None:
            self._ensure_crew()
            self.age += dt
            dispatch, drive, prep, suppression = self.PROFILE[self.level]
            age = self.age - dispatch
            attack_at = drive + prep
            attack_end = attack_at + suppression
            leave_at = attack_end + 2.45
            if age < 0.0:
                self.phase = 'alarm'
            elif age < drive:
                self.phase = 'approach'
            elif age < attack_at:
                self.phase = 'deploy'
            elif age < attack_end:
                self.phase = 'suppress'
            else:
                self.phase = 'withdraw'
            if self.closed:
                flame = (0.68 + 0.32 * self.port._ease_motion(age, -dispatch, attack_at)) * (
                    1.0 - self.port._ease_motion(age, attack_at + 0.18, attack_end - 0.60)
                )
            water = self.port._ease_motion(age, attack_at, attack_at + 0.45) * (
                1.0 - self.port._ease_motion(age, attack_end - 0.55, attack_end)
            )
            if not self.closed:
                water *= 1.0 - self.port._ease_motion(self.recovery or 0.0, 0.45, 1.7)
            home = self._vehicles(age, drive, leave_at)
            self._crew(t, dt, age, drive, attack_at, attack_end, water)
            if home:
                self.age = None
                self.road_reserved = False
        else:
            self.phase = 'recovery'
            for person in self.people:
                person.object_node.hide()
            for group, *_ in self.lines:
                group.hide()
        self._plume(t, game, flame)
