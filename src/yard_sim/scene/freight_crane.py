"""Transfer an actual open-flatbed receipt from its deck to the quay apron."""

import math

from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.motion_math import ease_motion


class FreightCraneLift:
    # The western receiving bay and pad are outside the yellow fixed gantry.
    TRUCK_STOP = (1.50, 8.95)
    LANDING = (4.40, 6.35)
    ARRIVE, ATTACH, RAISED, ALIGNED, RELEASE, CLEAR, LEAVE = 7.0, 10.0, 13.0, 17.0, 20.0, 23.0, 29.0
    EYE = 1.65

    @staticmethod
    def make_bridle(parent):
        mesh = _HarborMesh()
        for x in (-0.68, 0.68):
            for y in (-0.46, 0.46):
                mesh.add_tube((x, y, 0.11), (0.0, 0.0, FreightCraneLift.EYE), 0.030, 'E3AE52', 6)
            mesh.add_box(x, 0.0, 0.095, 0.10, 1.07, 0.11, '627071')
        mesh.add_box(0.0, -0.45, 0.086, 1.46, 0.10, 0.086, '56646B')
        mesh.add_box(0.0, 0.45, 0.086, 1.46, 0.10, 0.086, '56646B')
        bridle = mesh.attach_mesh(parent, 'Four-leg lifting bridle and pallet frame')
        bridle.detachNode()
        return bridle

    def __init__(self, ops, event):
        self.ops = ops
        self.event = event
        self.pallet = ops.cargo_item['truck'].getChild(0)
        self.slings = ops.freight_bridle.instanceTo(self.pallet)
        self.slings.hide()
        self.attached = False
        self.cleared = False
        harbor = ops.harbor_scene
        self.rig = harbor.quay_crane_models[1]
        self.start_x = self.rig['pos']
        self.start_h = self.rig['pivot'].getH()
        self.start_span = self.rig['hoist_line'].getSz()
        self.r = harbor.crane_boom_reach
        px, py = self.TRUCK_STOP
        self.deck_z = harbor.road_elevation(py) + ops.cargo_item['truck'].getZ()
        self.ground_z = ops._cargo_quay_height(*self.LANDING) + ops.PALLET_GROUND_OFFSET
        # Truck faces west. Its flatbed's central load sits behind the cab.
        self.pick = self._rail_pose(px + ops.cargo_item['truck'].getY(), py)
        self.drop = self._rail_pose(*self.LANDING)

    def _rail_pose(self, x, y):
        h = math.acos((4.15 - y) / self.r)
        return x - self.r * math.sin(h), math.degrees(h)

    @classmethod
    def truck_progress(cls, seconds):
        # Park throughout attachment, lifting, landing and hook clearance.
        if seconds < cls.ARRIVE:
            return 0.43 * seconds / cls.ARRIVE
        if seconds < cls.CLEAR:
            return 0.45
        return 0.58 + 0.42 * (seconds - cls.CLEAR) / (cls.LEAVE - cls.CLEAR)

    def update(self, seconds, now):
        if self.cleared:
            return

        def blend(start, end, a, b):
            return start + (end - start) * ease_motion(seconds, a, b)

        x = blend(self.start_x, self.pick[0], 0.0, self.ARRIVE)
        turn = (self.pick[1] - self.start_h + 180.0) % 360.0 - 180.0
        h = blend(self.start_h, self.start_h + turn, 0.0, self.ARRIVE)
        x += (self.drop[0] - self.pick[0]) * ease_motion(seconds, self.RAISED, self.ALIGNED)
        h += (self.drop[1] - self.pick[1]) * ease_motion(seconds, self.RAISED, self.ALIGNED)
        # Hook remains high until the truck is stationary and raises before slewing.
        clearance = 6.50
        z = blend(self.deck_z, clearance, self.ATTACH, self.RAISED)
        z += (self.ground_z - clearance) * ease_motion(seconds, self.ALIGNED, self.RELEASE)
        hook_eye_z = z + self.EYE
        hook_eye_z += (16.83 - self.start_span - 0.45 - (self.deck_z + self.EYE)) * (
            1.0 - ease_motion(seconds, self.ARRIVE, self.ATTACH)
        )
        hook_eye_z += (10.45 - self.EYE - self.ground_z) * ease_motion(seconds, self.RELEASE, self.CLEAR)
        self.cleared = seconds >= self.CLEAR
        self.ops.harbor_scene._set_crane_pose(self.rig, x, h, 16.83 - hook_eye_z - 0.45)
        if seconds < self.ATTACH or self.event['_unloaded']:
            return
        if not self.attached:
            self.pallet.reparentTo(self.ops.scene_root_node)
            self.pallet.setH(-90.0)
            self.ops.cargo_item['truck'].hide()
            self.attached = True
        if seconds < self.RELEASE:
            rad = math.radians(h)
            self.pallet.setPos(x + self.r * math.sin(rad), 4.15 - self.r * math.cos(rad), z)
            self.slings.show()
        else:
            self.slings.removeNode()
            self.ops._place_logistics_pallet(self.event, self.LANDING, now, -90.0, pallet=self.pallet)
            self.event['_unloaded'] = True
