"""Theft rendering for the 3D harbor."""

import math

from panda3d.core import Point3, Vec3

from yard_sim.catalogs.materials import ENGINE_MODELS, GENERATOR_MODELS
from yard_sim.resources import localized_text
from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.worker import _YardWorker


class _TheftScene:
    """A short, in-world reconstruction using the recorded inventory event."""

    PICKUP = (4.5, 9.2)
    CARRY_START = 3.35
    # Use the receiving apron rather than crossing the staffed quay walkway.
    PATH = ((0.0, 11.0, 8.57), (2.6, *PICKUP), (3.9, *PICKUP), (6.4, -0.8, 8.77), (8.9, -8.2, 8.69))

    def __init__(self, yard_staff):
        self.yard_staff = yard_staff
        self.actor = self.crate = self.cart = None
        self.game = self.started = None
        self.heavy = False

    @staticmethod
    def _travel_heading(start, end):
        return math.degrees(math.atan2(start[1] - end[1], end[2] - start[2]))

    @classmethod
    def _pickup_position(cls, distance, height):
        heading = math.radians(cls._travel_heading(*cls.PATH[:2]))
        x, y = cls.PICKUP
        return x - distance * math.sin(heading), y + distance * math.cos(heading), height

    def start(self, game, t):
        event = game.latest_theft
        if not event:
            return False
        resource = event['resource']
        self.heavy = resource in ENGINE_MODELS or resource in GENERATOR_MODELS or event['quantity'] >= 35
        if self.actor is None:
            self.actor = _YardWorker(self.yard_staff, 122, role='theft')
            self.actor.object_node.setName('Theft scene')
            self.crate = self.actor.part_templates['carried_crate'].copyTo(self.yard_staff.scene_root_node)
            trolley = _HarborMesh()
            trolley.add_box(0, 0, 0.15, 0.72, 1.0, 0.11, '526B72')
            trolley.add_box(0, 0.07, 0.26, 0.66, 0.71, 0.47, 'CA995E')
            for side in (-1, 1):
                x = side * 0.34
                for y in (-0.31, 0.31):
                    trolley.add_tube((x - 0.055, y, 0.10), (x + 0.055, y, 0.10), 0.10, '364A50', 8)
                trolley.add_tube((x, -0.36, 0.24), (x, -0.55, 0.88), 0.027, '526B72', 6)
            trolley.add_tube((-0.34, -0.55, 0.88), (0.34, -0.55, 0.88), 0.032, '526B72', 6)
            self.cart = trolley.attach_mesh(self.yard_staff.scene_root_node, 'Load cart')
            caption = self.yard_staff.harbor_scene._add_scene_text(
                localized_text('theft.scene'), (0, 0, 2.23), 0.20, 'FFE5A8', parent_node=self.actor.object_node
            )
            caption.setBillboardPointEye()
            caption.setLightOff(1)
        self.game, self.started = game, t
        self.update(t, 0.0, game)
        return True

    def update(self, t, dt, game):
        if self.started is None:
            return
        age = t - self.started
        if self.game is not game or age >= self.PATH[-1][0]:
            self.actor.object_node.hide()
            self.crate.hide()
            self.cart.hide()
            self.game = self.started = None
            return
        # The loop finds the path segment for this age; its ends are used after it.
        for a, b in zip(self.PATH, self.PATH[1:]):  # noqa: B007
            if age < b[0]:
                break
        f = max(0.0, (age - a[0]) / (b[0] - a[0]))
        dx, dy = b[1] - a[1], b[2] - a[2]
        waiting = a[0] == self.PATH[1][0]
        incoming = self._travel_heading(*self.PATH[:2])
        if waiting:
            outgoing = self._travel_heading(*self.PATH[2:4])
            turn = self.yard_staff.harbor_scene._ease_motion(age, self.CARRY_START, b[0])
            heading = incoming + turn * (outgoing - incoming)
        else:
            heading = self._travel_heading(a, b)
        actor = self.actor
        actor.object_node.setPos(a[1] + f * dx, a[2] + f * dy, 1.71)
        actor.object_node.setH(heading)
        actor.object_node.show()
        actor.hip_joint.setY(0.0)
        ease = self.yard_staff.harbor_scene._ease_motion
        grip = ease(age, self.PATH[1][0], self.CARRY_START)
        actor.pose_worker(dt, t, not waiting, 'walk_pose', grips=(grip > 0.5, grip > 0.5))
        if self.heavy:
            self.crate.hide()
            self.cart.show()
            if age < self.CARRY_START:
                self.cart.setPos(*self._pickup_position(0.94, 1.71))
                self.cart.setH(incoming)
            else:
                position = actor.object_node.getPos() + actor.object_node.getQuat().xform(Vec3(0, 0.94, 0))
                self.cart.setPos(position)
                self.cart.setH(heading)
            if grip:
                actor.torso_joint.setP(-28.0 * grip)
                self._grasp(self.cart, 0.22, -0.55, 0.88, grip)
        else:
            self.cart.hide()
            self.crate.show()
            floor = Point3(*self._pickup_position(0.48, 1.815))
            lift = ease(age, self.CARRY_START, self.PATH[2][0])
            carry = self.yard_staff.scene_root_node.getRelativePoint(actor.torso_joint, Point3(0.0, 0.41, 0.15))
            crouch = grip * (1.0 - lift * lift)
            if crouch:
                self._crouch(crouch)
            self.crate.setPos(floor + (carry - floor) * lift)
            self.crate.setH(heading if lift else incoming)
            if grip:
                self._grasp(self.crate, 0.079, 0.0, 0.206, grip)

    def _grasp(self, cargo, half_width, y, z, blend):
        for arm, side in enumerate((-1, 1)):
            self.actor.reach_for(arm, cargo, Point3(side * half_width, y, z), 0.246, blend)

    def _crouch(self, amount):
        actor = self.actor
        thigh_pitch = 94.0 * amount
        knee_pitch = -148.0 * amount
        thigh = math.radians(thigh_pitch)
        shin = math.radians(thigh_pitch + knee_pitch)
        # Settle the pelvis over the feet as the knees and the ankles fold.
        actor.hip_joint.setY(-0.413 * math.sin(thigh) - 0.463 * math.sin(shin))
        actor.hip_joint.setZ(0.413 * math.cos(thigh) + 0.463 * math.cos(shin) - 0.195 * math.sin(shin))
        actor.torso_joint.setP(-58.0 * amount)
        for hip, knee in actor.leg_joints:
            hip.setP(thigh_pitch)
            knee.setP(knee_pitch)
