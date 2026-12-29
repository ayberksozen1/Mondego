"""Public observers and the yard's duty guard at an environmental demonstration."""

import math

from panda3d.core import Point3

from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.pedestrian_traffic import truck_footprint
from yard_sim.scene.worker import _YardWorker


class ProtestAttendance:
    # Public arrivals use the east sidewalk. The residents approach from the west.
    POSTS = {
        'reporter': ((36.15, 50.50), (27.13, 50.51), 3.2),
        'camera_operator': ((37.35, 51.08), (28.86, 51.08), 3.7),
        'community_police': ((37.32, 49.08), (28.52, 49.08), 5.4),
        'guard': (None, (26.88, 49.12), 1.1),
    }
    INTERVIEW = (26.19, 50.53)

    def __init__(self, yard):
        self.yard = yard
        self.visitors = {}
        self.gear = {}
        self.guard_badge = None
        self.responding = {}
        self.elapsed = 0.0

    def reset(self):
        for person in self.visitors.values():
            person.object_node.hide()
        self.responding.clear()
        if self.guard_badge is not None:
            self.guard_badge.hide()
        self.elapsed = 0.0

    def interview_target(self):
        reporter = self.visitors.get('reporter')
        if self.responding.get('reporter') and reporter.attention > 0.75:
            return reporter.x, reporter.y
        return None

    def _visitor(self, role):
        if role not in self.visitors:
            p = _YardWorker(self.yard, 130 + tuple(self.POSTS).index(role), role=role)
            p.object_node.setName(role.replace('_', ' ').title())
            p.object_node.hide()
            self.visitors[role] = p
            if role in ('reporter', 'camera_operator'):
                self.gear[role] = self._press_equipment(p, role)
            self._identify(p, 'POLICE' if role == 'community_police' else 'PRESS')
        return self.visitors[role]

    def _identify(self, person, word):
        patch = person.torso_joint.attachNewNode(word + ' identification')
        badge = _HarborMesh()
        badge.add_box(0.0, -0.224, 0.265, 0.301, 0.027, 0.112, '273845')
        badge.add_box(0.0, 0.222, 0.290, 0.245, 0.027, 0.101, '273845')
        badge.attach_mesh(patch, word + ' patches')
        width = 0.77 if word == 'SECURITY' else 1.0
        for pos, angle, scale in (((0.0, -0.244, 0.282), 0, 0.068), ((0.0, 0.241, 0.306), 180, 0.055)):
            self.yard.harbor_scene._add_scene_text(word, pos, scale * width, 'FFEBB8', (angle, 0, 0), patch)
        return patch

    @staticmethod
    def _press_equipment(person, role):
        mesh = _HarborMesh()
        if role == 'reporter':
            mesh.add_tube((0.0, -0.059, -0.031), (0.0, 0.112, 0.081), 0.025, '313E44', 10)
            mesh.add_box(0.0, 0.087, 0.054, 0.081, 0.079, 0.062, 'F5E9CE')
            mesh.add_tube((0.0, 0.114, 0.079), (0.0, 0.185, 0.129), 0.056, 'C66549', 10, 0.052)
            mesh.add_box(0.0, 0.129, 0.069, 0.056, 0.005, 0.020, 'B9533D')
            return mesh.attach_mesh(person.torso_joint, 'Interview microphone')
        mesh.add_box(0.0, -0.018, 0.008, 0.238, 0.287, 0.153, '2C373D')
        mesh.add_box(0.105, -0.021, 0.034, 0.062, 0.159, 0.086, '546469')
        mesh.add_tube((0.0, 0.120, 0.090), (0.0, 0.275, 0.090), 0.087, '333D41', 12, 0.103)
        mesh.add_tube((0.0, 0.273, 0.090), (0.0, 0.284, 0.090), 0.077, '43899D', 14)
        mesh.add_tube((0.054, -0.168, 0.143), (0.054, -0.231, 0.143), 0.045, '39454B', 8)
        mesh.add_box(-0.164, -0.044, 0.073, 0.099, 0.032, 0.089, '546469')
        mesh.add_box(-0.164, -0.062, 0.081, 0.083, 0.007, 0.071, '70A9A7')
        for y in (-0.10, 0.055):
            mesh.add_box(0.0, y, 0.155, 0.041, 0.028, 0.063, '405057')
        mesh.add_box(0.0, -0.020, 0.210, 0.042, 0.184, 0.033, '526269')
        return mesh.attach_mesh(person.torso_joint, 'Shoulder video camera')

    def _home(self, role, t, game):
        if role == 'guard':
            return self.yard._protection_position(1, t, game)[:2]
        return self.POSTS[role][0]

    def _route(self, role, person, destination, arriving):
        path = []
        if role == 'guard':
            gate = self.yard.harbor_scene
            x, y = gate.SECURITY_PEDESTRIAN_X, gate.SECURITY_GATE_Y
            # Cross the fence only through its pedestrian arch, in either direction.
            if arriving:
                if person.y < y:
                    if person.y < y - 1.2:
                        path.append((x, min(person.y + 1.0, y - 1.2)))
                    path.extend(((x, y - 0.69), (x, y + 0.69)))
            elif person.y > y - 0.69:
                if person.y >= y:
                    path.append((x, y + 0.69))
                path.extend(((x, y - 0.69), (x, destination[1] + 1.0)))
        self.yard._set_worker_route(person, [*path, destination], destination)

    def prepare(self, game, t, dt):
        """Register new arrivals before the yard rebuilds its shared pedestrian grid."""
        active = game.protest_active
        self.elapsed = self.elapsed + dt if active else 0.0
        if not active and not self.responding:
            return
        for role, (_, post, delay) in self.POSTS.items():
            wanted = active and self.elapsed >= delay
            if self.responding.get(role, False) == wanted:
                continue
            # The regular guard covers the gate. If none are on payroll, the same
            # post represents an on-call site officer for this event only.
            person = self.yard.protection_officers[1] if role == 'guard' else self._visitor(role)
            if role == 'guard':
                if self.guard_badge is None:
                    self.guard_badge = self._identify(person, 'SECURITY')
                self.guard_badge.show()
            if role not in self.responding:
                home = self._home(role, t, game)
                person.x, person.y = home
                person.current_heading = 90.0 if role != 'guard' else 0.0
                person.current_intent = None
                person.attention = 0.0
                person.object_node.setPos(*home, self.yard.harbor_scene.SHORE_GROUND_HEIGHT)
                person.object_node.setH(person.current_heading)
                person.object_node.show()
            destination = post if wanted else self._home(role, t, game)
            self._route(role, person, destination, wanted)
            self.responding[role] = wanted

    def update(self, game, t, dt, traffic):
        if not self.responding:
            return
        # The public approach crosses the driveway used by municipal fire engines.
        fire = self.yard.harbor_scene.fire_response
        if fire.road_reserved:
            traffic = list(traffic)
            for truck, _ in fire.trucks:
                if not truck.isHidden() and truck.getY() > 28.0:
                    traffic.extend(truck_footprint(truck.getX(), truck.getY(), truck.getH()))
        for role, attending in tuple(self.responding.items()):
            p = self.yard.protection_officers[1] if role == 'guard' else self.visitors[role]
            p.x, p.y, _ = p.object_node.getPos(self.yard.scene_root_node)
            p.yielding_to_traffic = False
            moving = bool(p.target_point) and self.yard._pedestrian_step(p, dt, 1.0, traffic)
            if not attending and not p.target_point:
                del self.responding[role]
                if role == 'guard':
                    self.guard_badge.hide()
                if role != 'guard' or not game.guard_count or not game._check_open():
                    p.object_node.hide()
                continue
            stationed = attending and not p.target_point
            p.attention += (float(stationed) - p.attention) * min(1.0, dt * 4.0)
            if stationed:
                target = self.INTERVIEW if role in self.gear else (26.10, 50.10)
                facing = math.degrees(math.atan2(p.x - target[0], target[1] - p.y))
                p.current_heading += ((facing - p.current_heading + 180.0) % 360.0 - 180.0) * min(1.0, dt * 5.0)
            p.object_node.setPos(p.x, p.y, self.yard.harbor_scene.SHORE_GROUND_HEIGHT)
            p.object_node.setH(p.current_heading)
            p.pose_worker(
                dt,
                t,
                moving,
                'walk_pose' if moving else 'review_pose',
                grips=(role == 'camera_operator', role in self.gear),
            )
            self._gesture(role, p, t)

    def _gesture(self, role, person, t):
        a = person.attention
        beat = math.sin(1.7 * t + person.n)
        if role == 'reporter':
            mic = self.gear[role]
            mic.setPos(0.21 - 0.09 * a, 0.11 + (0.28 + 0.035 * beat) * a, 0.075 + 0.335 * a)
            mic.setP(9.0 - 10.0 * a)
            person.reach_for(1, mic, Point3(0), 0.246)
        elif role == 'camera_operator':
            camera = self.gear[role]
            camera.setPos(0.10, 0.195 - 0.034 * a, 0.125 + 0.410 * a)
            camera.setP(3.0 - 3.0 * a)
            person.reach_for(0, camera, Point3(-0.085, 0.087, 0.006), 0.246)
            person.reach_for(1, camera, Point3(0.120, -0.023, 0.074), 0.246)
        elif a > 0.005:
            # At the gate, listen and occasionally indicate the open pedestrian passage.
            gesture = a * (0.42 + 0.24 * beat)
            person.reach_for(1, person.torso_joint, Point3(0.29, 0.20, 0.216 + 0.042 * beat), 0.246, blend=gesture)
