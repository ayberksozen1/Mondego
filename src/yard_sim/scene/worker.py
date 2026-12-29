"""Worker rendering for the 3D harbor."""

import math
from functools import lru_cache

from panda3d.core import Mat3, NodePath, Point3, Quat, SwitchNode, TextNode, TransparencyAttrib, Vec3

from yard_sim.resources import localized_text
from yard_sim.scene.geometry import _harbor_color, _HarborMesh
from yard_sim.scene.lighting import _ShiftLighting
from yard_sim.scene.waterfront_tools import heaving_line, wrist_computer
from yard_sim.scene.worker_head import RESPIRATOR_ROLES, hard_hat_band


class _YardWorker:
    TORCH_TIP = (0.0, 0.151, -0.102)
    SAW_TOOTH = (0.0, 0.164, -0.108)
    TASK_TOOL_PROPS = {
        # Hand tool, supported workpiece, and wrist angle.
        'weld_pose': ('welding_torch', 'metal_plate', -100),
        'laminate_pose': ('lamination_roller', 'fabric_sheet', -93),
        'surface_pose': ('finishing_pad', 'paint_sample_board', -76),
        'electrical_pose': ('test_probe', 'electrical_panel', -108),
        'mechanical_pose': ('wrench_mesh', 'motor', -101),
        'saw_pose': ('hand_saw', 'wood_board', -97),
        'paint_pose': ('spray_gun', 'paint_sample_board', -83),
        'repair_pose': ('wrench_mesh', 'maintenance_assembly', -100),
        'signal_pose': ('signal_paddle', None, 20),
        'measure_pose': ('caliper_mesh', None, -61),
    }

    def __init__(self, source_collection, n, environmental_protesters=None, role=None):
        self.n = n
        self.sign_font = source_collection.harbor_scene.sign_font
        self.object_node = source_collection.scene_root_node.attachNewNode(
            'Protester' if environmental_protesters else f'Yard person {n + 1}'
        )
        width, depth, height = (
            (0.92, 0.95, 0.96),
            (1.02, 1.03, 1.04),
            (0.97, 0.96, 1.0),
            (1.07, 1.04, 0.98),
            (1.0, 0.97, 1.02),
        )[n % 5]
        self.object_node.setScale(width, depth, height)
        self.hip_joint = self.object_node.attachNewNode('Hip')
        self.torso_joint = self.hip_joint.attachNewNode('Torso')
        self.torso_joint.setZ(0.025)
        self.head_joint = self.torso_joint.attachNewNode('Head')
        self.head_joint.setZ(0.58)
        visual_style = n % 4
        part_templates = source_collection.part_templates[visual_style]
        if environmental_protesters:
            part_templates = part_templates | source_collection.civilian_templates[visual_style]
        elif role:
            part_templates = part_templates | source_collection._worker_uniform(role, visual_style)
        part_templates['jacket_mesh'].instanceTo(self.torso_joint)
        part_templates['face_mesh'].instanceTo(self.head_joint)
        self.arm_joints, self.leg_joints = [], []
        self.hand_switches = []
        self.hand_grips = (False, False)
        for side in (-1, 1):
            shoulder_joint = self.torso_joint.attachNewNode('Shoulder')
            shoulder_joint.setPos(side * 0.229, 0, 0.485)
            part_templates['sleeve_mesh'].instanceTo(shoulder_joint)
            elbow_joint = shoulder_joint.attachNewNode('Elbow')
            elbow_joint.setZ(-0.287)
            part_templates['forearm'].instanceTo(elbow_joint)
            switch = SwitchNode('Hand shape')
            switch_path = elbow_joint.attachNewNode(switch)
            for hand in part_templates['hands'][len(self.arm_joints)]:
                hand.instanceTo(switch_path)
            switch.setVisibleChild(0)
            self.hand_switches.append(switch)
            self.arm_joints.append((shoulder_joint, elbow_joint))
            thigh_joint = self.hip_joint.attachNewNode('Thigh')
            thigh_joint.setX(side * 0.119)
            part_templates['trousers'].instanceTo(thigh_joint)
            knee_joint = thigh_joint.attachNewNode('Knee')
            knee_joint.setZ(-0.413)
            part_templates['boot_mesh'].instanceTo(knee_joint)
            self.leg_joints.append((thigh_joint, knee_joint))
        self.carried_case = part_templates['carried_crate'].copyTo(self.torso_joint)
        self.check_line = None
        if role == 'diver':
            wrist_computer().instanceTo(self.arm_joints[0][1])
        elif role == 'deckhand':
            # A separate transform per wearer keeps simultaneous line checks independent.
            self.check_line = self.arm_joints[1][1].attachNewNode('Line check grip')
            self.check_line.setZ(-0.246)
            heaving_line().instanceTo(self.check_line)
            self.check_line.hide()
        self.carried_case.setPos(0, 0.37, 0.20)
        self.carried_case.hide()
        self.clipboard_prop = part_templates['clipboard_mesh'].copyTo(self.torso_joint)
        self.clipboard_prop.setP(111.0)
        self.clipboard_prop.hide()
        self.handheld_props = {'clipboard': self.clipboard_prop}
        self.active_handheld = None
        self._carry_wanted = self._carry_shown = self._carry_transition = None
        self._carry_lift = 0.0
        self.workbench_prop = self.object_node.attachNewNode('Tool workpiece support')
        self.portable_table = part_templates['workbench_mesh'].copyTo(self.workbench_prop)
        self.fitted_bench_height = None
        self.workbench_prop.setPos(0.08, 0.57, 0)
        self.workbench_prop.hide()
        self._ground_contact().instanceTo(self.object_node)
        self.part_templates = part_templates
        self.accessory_nodes = {}
        self.active_tool_props = None
        self.safety_visor = part_templates['visor_mesh'].copyTo(self.head_joint)
        self.worker_face_mask = part_templates['paint_mask_mesh'].copyTo(self.head_joint)
        self.welding_sparks = part_templates['weld_arc_mesh'].copyTo(self.object_node)
        self.welding_sparks.setLightOff(10)
        self.safety_visor.hide()
        self.worker_face_mask.hide()
        self.welding_sparks.hide()
        self.protest_sign = self.object_node.attachNewNode(
            'Environmental protest placard' if environmental_protesters else 'Strike placard'
        )
        if environmental_protesters:
            width, card, trim = (
                (1.12, 'E9E1BC', '54876F'),
                (0.96, 'C3DAAA', '4E7863'),
                (1.22, 'EBD3AF', '99774F'),
                (1.04, 'D3DBBF', '697B55'),
            )[n % 4]
            placard = self.make_placard(
                source_collection.harbor_scene, environmental_protesters, width, card, '253D32', trim
            )
        else:
            placard = source_collection.strike_placard
        placard.instanceTo(self.protest_sign)
        self.protest_sign.hide()
        self._current_accessory_nodes = None
        self._welding_arc_active = False
        self.visible_activity = 'walk_pose'
        self.trade = role
        self.scene_role = None
        self.temporary_worker = False
        self.category_pick = ''
        self.uniform_badge = None
        self.route_destination = None
        self.duty_assignment = None
        self.activity_step = 0
        self.target_point = []
        self.wait_time = 0
        self.animation_phase = n * 2.39
        self.current_heading = -90.0
        self.lower_motion = 0.0
        self._arm_stride = self._arm_run = self._arm_inspect = 0.0
        self.x = self.y = 0.0

    @staticmethod
    def make_placard(harbor, message, width, card, ink, trim=None):
        # The pole crosses the local origin, which is positioned at the animated grip.
        root = NodePath('Printed placard')
        sign = _HarborMesh()
        sign.add_tube((0, 0, -0.24), (0, 0, 0.61), 0.024, 'BCA278', 6)
        sign.add_box(0, 0, 0.49, width, 0.045, 0.43, card)
        for side in (-1, 1):
            if trim:
                sign.add_box(0, side * 0.026, 0.51, width, 0.014, 0.055, trim)
            caption = harbor._add_scene_text(
                message, (0, side * 0.034, 0.677), 0.152, ink, hpr=(0 if side < 0 else 180, 0, 0), parent_node=root
            )
            caption.setScale(min(0.152, (width - 0.09) / caption.node().getWidth()))
        sign.attach_mesh(root, 'Handheld placard')
        return root

    @staticmethod
    @lru_cache(maxsize=1)
    def _ground_contact():
        root = NodePath('Shared ground contact')
        # Reuse the feathered light patch geometry with a neutral, dark tint.
        patch = _ShiftLighting._pool(root, 0.016, 0.016, 0.015, 0.35, 0.24)
        patch.setColorScale(0.13, 0.21, 0.24, 0.62)
        patch.show()
        return root

    @staticmethod
    def _walking_legs(phase, running):
        # Each foot swings forward with bent knees and extends on contact.
        stride = 35.0 if running else 27.0
        flex = 62.0 if running else 46.0
        pitches = []
        planted_height = 0.0
        for offset in (0.0, math.pi):
            cycle = phase + offset
            thigh = stride * math.sin(cycle)
            knee = -flex * max(0.0, math.cos(cycle))
            upper = math.radians(thigh)
            lower = math.radians(thigh + knee)
            # Match the low corner of the rotated shoe as the leg bears weight.
            edge_y = 0.09 if lower >= 0.0 else 0.195
            drop = 0.413 * math.cos(upper) + 0.463 * math.cos(lower) + edge_y * abs(math.sin(lower))
            planted_height = max(planted_height, drop)
            pitches.append((thigh, knee))
        return planted_height, pitches

    def linked_target(self, category_pick):
        if category_pick == self.category_pick:
            return
        self.category_pick = category_pick
        if self.uniform_badge:
            self.uniform_badge.removeNode()
            self.uniform_badge = None
        if hasattr(self, 'employment_marker') and not self.employment_marker.isEmpty():
            self.employment_marker.removeNode()
        if not category_pick:
            return
        self.uniform_badge = self.object_node.attachNewNode('Work identification')
        tone = '87BED7' if category_pick == 'temporary_assignment' else 'A9D899'
        band = hard_hat_band(tone).attach_mesh(self.head_joint, 'Hard hat stripe')
        # The label follows the character's head and stays readable as the camera turns.
        self.employment_marker = band
        t = TextNode('Trade')
        t.setFont(self.sign_font)
        t.setText(
            localized_text('yard_worker.employment.settext.1')
            if category_pick == 'temporary_assignment'
            else localized_text('yard_worker.employment.settext.2')
        )
        t.setAlign(TextNode.ACenter)
        t.setTextColor(*_harbor_color(tone), 1)
        display_caption = self.uniform_badge.attachNewNode(t)
        display_caption.setPos(0, 0, 2.03)
        display_caption.setScale(0.16)
        display_caption.setBillboardPointEye()
        display_caption.setLightOff(1)

    TASK_MOTIONS = {
        # Crouch, rhythm, working arm pitch and elbow travel, support-arm reach, head tilt.
        'weld_pose': (0.58, 1.8, 38, 6, 50, 6, 28, 22),
        'laminate_pose': (0.52, 3.1, 38, 13, 48, 10, 35, 16),
        'surface_pose': (0.51, 4.1, 37, 13, 49, 9, 35, 20),
        'electrical_pose': (0.48, 2.2, 39, 7, 56, 8, 37, 22),
        'mechanical_pose': (0.63, 4.2, 35, 10, 54, 13, 30, 21),
        'saw_pose': (0.59, 5.0, 37, 13, 45, 14, 42, 22),
        'paint_pose': (0.37, 2.6, 38, 8, 58, 7, 28, 11),
        'repair_pose': (0.76, 3.7, 35, 9, 52, 15, 34, 24),
        'signal_pose': (0.04, 2.45, 95, 25, 32, 16, 10, -6),
        'measure_pose': (0.19, 2.2, 35, 5, 69, 7, 33, 20),
    }

    def _build_equipment(self, visible_task):
        if visible_task not in self.accessory_nodes:
            hand_tool, piece, hand_grip = self.TASK_TOOL_PROPS[visible_task]
            hand_position = self.part_templates[hand_tool].copyTo(self.arm_joints[1][1])
            hand_position.setZ(-0.251)
            hand_position.setP(hand_grip)
            task_prop_node = [hand_position]
            if piece:
                template = self.part_templates[piece]
                surface_z = self.part_templates['workbench_mesh'].getTightBounds()[1].z
                bottom_z = template.getTightBounds()[0].z
                workpiece = template.copyTo(self.workbench_prop)
                workpiece.setZ(surface_z - bottom_z)
                if visible_task == 'saw_pose':
                    # Let the cut overhang the bench so the teeth have clearance below the board.
                    workpiece.setX(0.149)
                if visible_task in (
                    'saw_pose',
                    'laminate_pose',
                    'surface_pose',
                    'mechanical_pose',
                    'repair_pose',
                    'electrical_pose',
                ):
                    workpiece.setY(-0.076)
                task_prop_node.append(workpiece)
            self.accessory_nodes[visible_task] = tuple(task_prop_node)
        return self.accessory_nodes[visible_task]

    @staticmethod
    def _blend_rotation(previous, target, weight):
        # q and -q represent the same rotation. Stay on the shorter arc.
        rotation = previous * (1.0 - weight) + target * (weight if previous.dot(target) >= 0.0 else -weight)
        rotation.normalize()
        return rotation

    def _arm_pose(self, arm):
        shoulder, elbow = self.arm_joints[arm]
        return shoulder.getQuat(), elbow.getP()

    def _blend_arm_pose(self, arm, pose, weight):
        shoulder, elbow = self.arm_joints[arm]
        rotation, bend = pose
        shoulder.setQuat(self._blend_rotation(rotation, shoulder.getQuat(), weight))
        elbow.setP(bend + (elbow.getP() - bend) * weight)

    def reach_for(self, arm, target, grip, forearm, blend=1.0):
        """Bend an arm toward the grip and report whether it is within reach."""
        shoulder, elbow = self.arm_joints[arm]
        reach = self.torso_joint.getRelativePoint(target, grip) - shoulder.getPos()
        upper = -elbow.getZ()
        distance = reach.length()
        direction = reach / distance if distance > 1e-8 else Vec3(0.0, 0.0, -1.0)
        span = max(abs(upper - forearm), min(distance, upper + forearm))
        along = (span**2 + upper**2 - forearm**2) / (2.0 * max(span, 1e-8))
        height = math.sqrt(max(0.0, upper**2 - along**2))
        # A body-relative pole keeps each elbow on its own side of a shared grip.
        pole = Vec3(1.20 if arm else -1.20, -0.26, -0.50)
        outward = pole - direction * pole.dot(direction)
        if outward.lengthSquared() < 1e-8:
            pole = Vec3(0.0, 1.0, 0.0) if abs(direction.y) < 0.8 else Vec3(0.0, 0.0, 1.0)
            outward = pole - direction * pole.dot(direction)
        outward.normalize()
        z_axis = -(direction * along + outward * height).normalized()
        hinge = outward.cross(direction).normalized()
        rotation = Quat()
        rotation.setFromMatrix(Mat3(*hinge, *z_axis.cross(hinge), *z_axis))
        bend_cos = (span**2 - upper**2 - forearm**2) / (2.0 * upper * forearm)
        bend = math.degrees(math.acos(max(-1.0, min(1.0, bend_cos))))
        if blend < 1.0:
            rotation = self._blend_rotation(shoulder.getQuat(), rotation, blend)
            bend = elbow.getP() + (bend - elbow.getP()) * blend
        shoulder.setQuat(rotation)
        elbow.setP(bend)
        return abs(upper - forearm) <= distance <= upper + forearm

    def _set_grips(self, grips):
        if self.hand_grips != grips:
            for switch, closed in zip(self.hand_switches, grips):
                switch.setVisibleChild(int(closed))
            self.hand_grips = grips

    def _both_arm_poses(self):
        return self._arm_pose(0), self._arm_pose(1)

    def _blend_both_arms(self, poses, weight):
        for arm, pose in enumerate(poses):
            self._blend_arm_pose(arm, pose, weight)

    def _begin_tool_transition(self, mode):
        # A scripted or carried prop takes full control of its grips immediately.
        old = getattr(self, '_tool_mode', None)
        if old != mode:
            self._tool_mode = mode
            self._tool_transition = None
            if old and mode:
                duration = 0.32 if 'signal_pose' in (old, mode) else 0.22
                self._tool_transition = (self._both_arm_poses(), 0.0, duration)
                self._tool_departure = None
                if mode == 'free':
                    self._tool_departure = (
                        self.hip_joint.getZ(),
                        tuple((leg.getP(), knee.getP()) for leg, knee in self.leg_joints),
                    )

    def _ease_tool_transition(self, dt):
        transition = getattr(self, '_tool_transition', None)
        if transition is None:
            return False
        previous, elapsed, duration = transition
        elapsed += dt
        if elapsed >= duration:
            self._tool_transition = None
            return False
        self._blend_both_arms(previous, elapsed / duration)
        self._tool_transition = (previous, elapsed, duration)
        return True

    def use_fitted_bench(self, height):
        """Keep the tool and both hands on the workpiece when using a fixed shop table."""
        if height == self.fitted_bench_height:
            return
        self.fitted_bench_height = height
        if height is None:
            self.portable_table.show()
            self.workbench_prop.setZ(0.0)
        else:
            self.portable_table.hide()
            surface_z = self.part_templates['workbench_mesh'].getTightBounds()[1].z
            self.workbench_prop.setZ(height / self.object_node.getSz() - surface_z)

    def _guide_working_hand(self, stroke, task):
        """Track the point of use while the hand remains on the tool's handle."""
        tool = self.active_tool_props[0]
        bench = len(self.active_tool_props) > 1
        anchor = self.active_tool_props[1] if bench else self.torso_joint
        heading = pitch = roll = 0.0
        support = None
        if task == 'weld_pose':
            tip = Vec3(*self.TORCH_TIP)
            contact = Point3(0.0, -0.012 + 0.063 * stroke, 0.088)
        elif task == 'saw_pose':
            tip = Vec3(*self.SAW_TOOTH)
            contact = Point3(0.146, -0.003 + 0.078 * stroke, 0.042)
            support = Point3(-0.197, -0.077, 0.099)
        elif task == 'surface_pose':
            tip = Vec3(0.0, 0.077, -0.046)
            contact = Point3(0.066 + 0.062 * stroke, -0.034 + 0.022 * stroke, 0.054)
            support = Point3(-0.168, -0.072, 0.070)
        elif task == 'laminate_pose':
            tip = Vec3(0.0, 0.116, -0.054)  # bottom of the roller drum
            contact = Point3(0.075, -0.012 + 0.046 * stroke, 0.053)
            support = Point3(-0.168, -0.072, 0.077)
        elif task in ('mechanical_pose', 'repair_pose'):
            tip = Vec3(0.0, 0.161, 0.055)  # center of the wrench jaws
            motor = task == 'mechanical_pose'
            contact = Point3(0.068, -0.018, 0.180) if motor else Point3(0.135, -0.032, 0.121)
            heading = 20.0 * stroke
            support = Point3(-0.126, -0.075, 0.126) if motor else Point3(-0.151, -0.063, 0.095)
        elif task == 'electrical_pose':
            tip = Vec3(0.011, 0.154, -0.025)
            # Probe the blue terminal, backing off along its normal between readings.
            contact = Point3(0.029, 0.035 - 0.022 * max(0.0, stroke), 0.132)
            support = Point3(-0.146, -0.060, 0.108)
        elif task == 'paint_pose':
            tip = Vec3(0.0, 0.170, 0.014)
            pitch = -60.0
            contact = Point3(0.092 * stroke, -0.085, 0.054 + 0.17 * math.sin(math.radians(60)))
        elif task == 'signal_pose':
            tip = Vec3(0)
            contact = Point3(0.34 + 0.06 * stroke, 0.23, 0.62 + 0.13 * stroke)
            roll = 165.0 + 20.0 * stroke
        else:  # caliper and captured sample, held at chest level
            tip = Vec3(0)
            contact = Point3(0.107, 0.304, 0.267)
            pitch = -4.0 + 5.0 * stroke
        orientation = Quat()
        orientation.setHpr((heading, pitch, roll))
        within_reach = self.reach_for(1, anchor, contact - orientation.xform(tip), -tool.getZ())
        tool.setQuat(anchor, orientation)
        if task == 'measure_pose':
            self.reach_for(0, tool, Point3(-0.203, 0.051, -0.091), 0.246)
        elif support is not None:
            self.reach_for(0, anchor, support, 0.246)
        return within_reach

    def pose_with_placard(self, dt, t, walking, holding, emphasis, *, pick_up=False):
        sign_hand = self.n % 2
        free_hand = 1 - sign_hand
        if pick_up:
            self._placard_pickup = t, self._arm_pose(sign_hand)
            self._placard_pose = t, holding, self._arm_pose(free_hand)
        previous = getattr(self, '_placard_pose', None)
        continues = previous is not None and 0 <= t - previous[0] <= 0.25
        if continues:
            holding += (previous[1] - holding) * math.exp(-7.0 * dt)
        self.pose_worker(
            dt * (0.78 + 0.035 * (self.n % 3)) if walking else dt,
            t,
            walking,
            'walk_pose' if walking else 'pause_state',
            grips=(sign_hand == 0, sign_hand == 1),
        )
        wrist_motion = math.sin((self.animation_phase if walking else t * 2.7) + self.n)
        side = 2 * sign_hand - 1
        # Keep the placard upright and lead with the pole rather than waving a bent wrist.
        self.protest_sign.setPos(
            self.torso_joint,
            Point3(
                side * (0.255 + 0.062 * holding),
                0.265 + 0.012 * wrist_motion,
                0.29 + 0.465 * holding + 0.011 * wrist_motion,
            ),
        )
        self.protest_sign.setHpr(7.0 * wrist_motion, -10.0 * (1.0 - holding) + 3.0 * wrist_motion, side * 4.0 * holding)
        self.reach_for(sign_hand, self.protest_sign, Point3(0.0, 0.0, 0.0), 0.246)
        pickup = getattr(self, '_placard_pickup', None)
        if pickup is not None and 0 <= t - pickup[0] < 0.32:
            progress = (t - pickup[0]) / 0.32
            self._blend_arm_pose(sign_hand, pickup[1], progress * progress * (3.0 - 2.0 * progress))
            palm = self.torso_joint.getRelativePoint(self.arm_joints[sign_hand][1], Point3(0.0, 0.0, -0.246))
            self.protest_sign.setPos(self.torso_joint, palm)
        if not walking and emphasis > 0.01:
            # The free hand moves out to its own side instead of crossing the sign.
            gesture = Point3(-side * (0.29 + 0.10 * emphasis), 0.27 + 0.06 * wrist_motion, 0.38 + 0.29 * emphasis)
            self.reach_for(free_hand, self.torso_joint, gesture, 0.246, blend=emphasis)
        if continues:
            # Always start the free arm from its last displayed pose when changing gait.
            blend = 1.0 - math.exp(-5.0 * dt)
            self._blend_arm_pose(free_hand, previous[2], blend)
        self._placard_pose = t, holding, self._arm_pose(free_hand)

    def pose_mooring(self, dt, t, walking, line):
        task = 'walk_pose' if walking else 'pause_state' if line is None else 'mooring_pose'
        motion = getattr(self, '_mooring_motion', None)
        if motion is None or motion[0] != task:
            # Start a new reach or release from the pose that was visible last frame.
            began = t - 0.32 if motion is None else t
            motion = self._mooring_motion = task, began, self.torso_joint.getP(), (self._arm_pose(0), self._arm_pose(1))
        progress = max(0.0, min(1.0, (t - motion[1]) / 0.32))
        blend = progress * progress * (3.0 - 2.0 * progress)
        gripping = line is not None and progress >= 1.0
        self.pose_worker(dt, t, walking, task, grips=(gripping, gripping))
        if line is not None:
            pull = math.sin(t * 2.3 + 0.28 * self.n)
            grip = Point3(0.032, 0.224 + 0.042 * pull, 0.289 + 0.037 * pull)
            toward_boat = self.torso_joint.getRelativePoint(line, Point3(0.0, 0.0, 0.0)) - grip
            # Keep both hands on the same line, one ahead of the other.
            lead = grip + toward_boat * (0.13 / max(0.30, toward_boat.length()))
            self.reach_for(1, self.torso_joint, grip, 0.246)
            self.reach_for(0, self.torso_joint, lead, 0.246)
        if progress < 1.0:
            self.torso_joint.setP(motion[2] + (self.torso_joint.getP() - motion[2]) * blend)
            for arm, pose in enumerate(motion[3]):
                self._blend_arm_pose(arm, pose, blend)
        if line is None:
            return task, None
        space = line.getParent()
        palm = space.getRelativePoint(self.arm_joints[1][1], Point3(0.0, 0.0, -0.246))
        if not gripping:
            # Take up the slack from the shore end as the arms reach for it.
            end = space.getRelativePoint(line, Point3(0.0, 1.0, 0.0))
            return 'pause_state', end + (palm - end) * blend
        return task, palm

    def _set_handheld(self, handheld):
        if handheld == self.active_handheld:
            return
        if self.active_handheld is not None:
            self.handheld_props[self.active_handheld].hide()
        self.active_handheld = handheld
        if handheld is None:
            return
        if handheld not in self.handheld_props:
            support = self.object_node if handheld == 'document_wallet' else self.torso_joint
            self.handheld_props[handheld] = self.part_templates[handheld].copyTo(support)
        self.handheld_props[handheld].show()

    def _prepare_carry(self, item, interrupted):
        if interrupted:
            self._carry_wanted = self._carry_transition = None
            self._carry_lift = 0.0
        elif item != self._carry_wanted:
            # Snapshot the rendered pose, including any interrupted half-raised item.
            old = self._carry_shown
            self._carry_transition = (
                item or old,
                self._both_arm_poses(),
                self.head_joint.getQuat(),
                self._carry_lift if not item or old == item else 0.0,
                0.0,
            )
            self._carry_wanted = item

    def _pose_carry(self, dt, wave, walking):
        wanted = self._carry_wanted
        change = self._carry_transition
        if change:
            shown, arms, head, start_lift, elapsed = change
            elapsed += max(0.0, dt)
            phase = min(1.0, elapsed / 0.48)
            weight = phase * phase * (3.0 - 2.0 * phase)
            self._carry_lift = start_lift + (bool(wanted) - start_lift) * weight
            self._carry_transition = (shown, arms, head, start_lift, elapsed) if phase < 1.0 else None
            if phase == 1.0:
                shown = wanted
        else:
            shown = wanted
            self._carry_lift = float(bool(wanted))

        if shown != self._carry_shown:
            if self._carry_shown == 'carried_crate':
                self.carried_case.hide()
            if shown == 'carried_crate':
                self.carried_case.show()
            self._set_handheld(None if shown == 'carried_crate' else shown)
            self._carry_shown = shown
        if not shown:
            return

        prop = self.carried_case if shown == 'carried_crate' else self.handheld_props[shown]
        if shown == 'carried_crate':
            prop.setPos(0.0, 0.37, 0.20)
            grips = (Point3(-0.238, -0.025, -0.112), Point3(0.238, -0.025, -0.112))
        elif shown != 'document_wallet':
            prop.setPos(0.0, 0.349, 0.335)
            prop.setHpr(180.0, 48.0 + 2.0 * wave, 0.0)
            half_width = 0.171 if shown == 'clipboard' else 0.181
            grips = (Point3(half_width, 0.005, -0.042), Point3(-half_width, 0.005, -0.025))
        if wanted and shown != 'document_wallet':
            for arm, grip in enumerate(grips):
                self.reach_for(arm, prop, grip, 0.246)
        if change:
            self._blend_both_arms(arms, weight)
            self.head_joint.setQuat(self._blend_rotation(head, self.head_joint.getQuat(), weight))

        if shown == 'document_wallet':
            palm = self.object_node.getRelativePoint(self.arm_joints[1][1], Point3(0.0, 0.0, -0.246))
            prop.setHpr(-90.0, 3.0 * wave if walking else 0.0, 0.0)
            prop.setPos(palm - prop.getQuat().xform(Vec3(0.0, 0.007, 0.063)))
        elif change:
            # The right hand keeps the item while the other hand closes or releases its grip.
            grip = grips[1]
            if shown != 'carried_crate':
                lift = self._carry_lift
                prop.setHpr(270.0 - 90.0 * lift, (48.0 + 2.0 * wave) * lift, 0.0)
                grip = Point3(grip.x, grip.y, 0.102 + (grip.z - 0.102) * lift)
            palm = self.torso_joint.getRelativePoint(self.arm_joints[1][1], Point3(0.0, 0.0, -0.246))
            prop.setPos(prop.getPos() + (palm - self.torso_joint.getRelativePoint(prop, grip)))
        if change:
            # Reveal the item as it clears the hip, and stow it over the last few frames.
            alpha = min(1.0, self._carry_lift * 4.0)
            if shown == 'carried_crate':
                alpha = max(0.0, min(1.0, (self._carry_lift - 0.36) * 3.0))
            if alpha < 1.0:
                prop.setTransparency(TransparencyAttrib.MAlpha)
                prop.setAlphaScale(alpha)
            else:
                prop.clearColorScale()
                prop.clearTransparency()

    def pose_worker(self, dt, t, is_walking, visible_task, *, handheld=None, grips=None):
        # Working and walking remain different poses so an operator puts tools down before moving.
        evacuation_action = is_walking and visible_task == 'evacuate_pose'
        self.animation_phase += dt * (10.2 if evacuation_action else 7.4 if is_walking else 1.2)
        # Ease the swing amplitude when a worker starts, stops or breaks into a run.
        rate = -math.expm1(-10.0 * max(0.0, dt))
        self._arm_stride += (is_walking - self._arm_stride) * rate
        self._arm_run += (evacuation_action - self._arm_run) * rate
        self._arm_inspect += ((visible_task == 'inspect_pose' and not is_walking) - self._arm_inspect) * rate
        wave = math.sin(self.animation_phase)
        motion = self.TASK_MOTIONS.get(visible_task) if not is_walking else None
        if (
            motion
            or visible_task in ('carried_crate', 'evacuate_pose')
            or (is_walking and handheld != 'document_wallet')
        ):
            handheld = None
        carry = 'carried_crate' if visible_task == 'carried_crate' else handheld
        self._prepare_carry(carry, bool(motion) or grips is not None)
        reading = handheld is not None and handheld != 'document_wallet'
        tool_mode = None
        if grips is None and handheld is None:
            if motion or (visible_task in ('dive_gauge_pose', 'line_check_pose') and not is_walking):
                tool_mode = visible_task
            elif visible_task in ('walk_pose', 'pause_state', 'review_pose', 'inspect_pose', 'evacuate_pose'):
                tool_mode = 'free'
        self._begin_tool_transition(tool_mode)
        if grips is None:
            both = reading or visible_task in ('carried_crate', 'mooring_pose') or tool_mode == 'line_check_pose'
            grips = (
                both or (bool(motion) and visible_task == 'measure_pose'),
                both or bool(motion) or handheld == 'document_wallet' or tool_mode == 'dive_gauge_pose',
            )
            if self._carry_transition:
                item = self._carry_transition[0]
                grips = (item != 'document_wallet' and self._carry_lift > 0.62, bool(carry) or self._carry_lift > 0.02)
        self._set_grips(grips)
        crouch = motion[0] if motion else 0.0
        self.lower_motion += (crouch - self.lower_motion) * min(1.0, dt * 6.0)
        q = self.lower_motion
        body_pitch = -q * (18 + 4 * math.sin(3.6 * t + self.n))
        head_turn = 4 * wave if is_walking else 12 * math.sin(t * 0.61 + self.n)
        head_tilt = 0.0
        if motion:
            _, rhythm, shoulder, arm_range, elbow, elbow_range, support, look_down = motion
            head_tilt = -look_down
            stroke = math.sin(t * rhythm + self.n)
            head_turn = 8 * stroke if visible_task == 'laminate_pose' else 4 * stroke
        elif tool_mode in ('dive_gauge_pose', 'line_check_pose'):
            head_tilt = -23.0 + wave * 2.0
            head_turn = 4.0 * wave
        elif reading:
            head_turn = 3.5 * math.sin(t * 0.88 + self.n)
            head_tilt = -23.0 + 2.4 * wave
        elif visible_task == 'inspect_pose':
            head_tilt = -7.0
        elif evacuation_action:
            body_pitch -= 12.0
            head_turn = 2 * wave
        elif visible_task == 'mooring_pose':
            body_pitch = -11.0 + 5.0 * math.sin(t * 2.3)
            head_tilt = -14.0
        elif visible_task == 'pause_state':
            body_pitch += 3.0 + wave
            head_turn = 19 * math.sin(t * 0.55 + self.n)

        if is_walking:
            height, pitches = self._walking_legs(self.animation_phase, evacuation_action)
            if getattr(self, '_tool_transition', None) and self._tool_departure:
                # Rise out of the working crouch as the first walking step begins.
                _, elapsed, duration = self._tool_transition
                weight = min(1.0, (elapsed + dt) / duration)
                start_z, legs = self._tool_departure
                height = start_z + (height - start_z) * weight
                pitches = [
                    (a + (thigh - a) * weight, b + (knee - b) * weight) for (a, b), (thigh, knee) in zip(legs, pitches)
                ]
        else:
            height = 0.867 + 0.009 * wave - q * 0.324
            pitches = ((56 * q + 3, -117 * q), (51 * q, -104 * q))
        self.hip_joint.setZ(height)
        self.torso_joint.setP(body_pitch)
        self.torso_joint.setR((3.0 if is_walking else 1.9) * wave)
        self.head_joint.setH(head_turn)
        self.head_joint.setP(head_tilt)
        for i, (thigh_pitch, knee_pitch) in enumerate(pitches):
            thigh_joint, knee_joint = self.leg_joints[i]
            shoulder_joint, elbow_joint = self.arm_joints[i]
            step_value = (1 - 2 * i) * wave
            thigh_joint.setP(thigh_pitch)
            knee_joint.setP(knee_pitch)
            shoulder_joint.setHpr(0.0, 0.0, (-1 if i else 1) * (5 if motion else 3))
            if reading:
                shoulder_joint.setR(-9.0 if i == 0 else 9.0)
                shoulder_joint.setP(24.0 + 1.1 * wave)
                elbow_joint.setP(66.0 + (2.2 * wave if i else 0.0))
            elif handheld == 'document_wallet' and i:
                shoulder_joint.setP(11.0 + 4.0 * wave)
                elbow_joint.setP(28.0)
            elif visible_task == 'carried_crate':
                shoulder_joint.setP(21 + 1.5 * wave)
                elbow_joint.setP(62)
            elif motion:
                shoulder_joint.setP(shoulder + arm_range * stroke if i else support)
                elbow_joint.setP(elbow + elbow_range * stroke if i else 42 - 3 * stroke)
            else:
                idle = 1.0 - self._arm_stride
                walk = self._arm_stride - self._arm_run
                swing = max(0.0, step_value)
                pitch = idle * (4.0 + 2.0 * step_value) - (walk * 29.0 + self._arm_run * 39.0) * step_value
                bend = idle * 11.0 + walk * (13.0 + 8.0 * swing) + self._arm_run * (52.0 + 19.0 * swing)
                inspect = self._arm_inspect if i else 0.0
                shoulder_joint.setP(pitch + inspect * (14.0 + 3.0 * wave - pitch))
                elbow_joint.setP(bend + inspect * (26.0 + 4.0 * wave - bend))

        accessory_kit = visible_task, bool(motion)
        if accessory_kit != self._current_accessory_nodes:
            self._current_accessory_nodes = accessory_kit
            workbench_prop = bool(motion and self.TASK_TOOL_PROPS[visible_task][1])
            for scene_object, scene_visible in (
                (self.workbench_prop, workbench_prop),
                (self.safety_visor, visible_task == 'weld_pose' and bool(motion)),
                (
                    self.worker_face_mask,
                    visible_task in ('paint_pose', 'surface_pose')
                    and bool(motion)
                    and self.trade not in RESPIRATOR_ROLES,
                ),
            ):
                scene_object.show() if scene_visible else scene_object.hide()
            if self.active_tool_props:
                for scene_object in self.active_tool_props:
                    scene_object.hide()
            self.active_tool_props = self._build_equipment(visible_task) if motion else None
            if self.active_tool_props:
                for scene_object in self.active_tool_props:
                    scene_object.show()
        on_seam = False
        if motion:
            touching = self._guide_working_hand(stroke, visible_task)
            on_seam = visible_task == 'weld_pose' and touching
        elif tool_mode == 'dive_gauge_pose':
            # Bring the left wrist into view, and steady it underneath with the right glove.
            self.reach_for(0, self.torso_joint, Point3(0.050, 0.310, 0.322 + 0.014 * wave), 0.246)
            self.reach_for(1, self.arm_joints[0][1], Point3(0.005, -0.055, -0.165), 0.246)
        elif tool_mode == 'line_check_pose' and self.check_line is not None:
            self.reach_for(1, self.torso_joint, Point3(0.129, 0.286, 0.235 + 0.018 * wave), 0.246)
            self.check_line.setHpr(self.torso_joint, 6.0 * wave, 0.0, 11.0 * wave)
            self.reach_for(0, self.check_line, Point3(-0.226, 0.0, 0.0), 0.246)
        blending = self._ease_tool_transition(dt)
        if self.check_line is not None:
            if tool_mode == 'line_check_pose' and not blending:
                self.check_line.show()
            else:
                self.check_line.hide()
        if blending:
            on_seam = False
        self._pose_carry(dt, wave, is_walking)
        welding_arc = on_seam and int(11 * t + self.n) % 5 < 3
        if welding_arc:
            welding_torch = self.active_tool_props[0]
            self.welding_sparks.setPos(self.object_node.getRelativePoint(welding_torch, Point3(*self.TORCH_TIP)))
            self.welding_sparks.setScale(0.7 + 0.18 * wave)
        if welding_arc != self._welding_arc_active:
            self._welding_arc_active = welding_arc
            self.welding_sparks.show() if welding_arc else self.welding_sparks.hide()
