"""Yard and quay cranes and the forklift models of the harbor scene."""

import math

from yard_sim import SHIPYARD_NAME
from yard_sim.catalogs.scheduling import CRANE_SHIFT_START
from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.motion_math import ease_motion
from yard_sim.scene.worker_head import worker_head
from yard_sim.scene.worker_shapes import WorkerMesh


class _HarborCranes:
    """Build and pose the cranes and the forklifts."""

    def _build_crane(self, m):
        # The quay crane travels on the existing rails.
        self.crane_boom_reach = self.QUAY_CRANE_REACH[0]
        self.quay_crane_models = {
            1: self._build_quay_crane(-13.3, -31.0, 'DB8850', 'AA623E'),
        }
        self.working_cranes = None
        for dy in (-1.15, 1.15):
            m.add_box(-4.0, 4.15 + dy, 1.718, 62.0, 0.113, 0.09, '7B8988')
        steel_color, ochre_color = '425B65', 'AA623E'

        # Traveling gantry crane with twin beams, a walkway, and trolley over the east slipway.
        m = _HarborMesh()
        x, y = 16.7, 6.55
        half_span = 7.0
        for xx in (-half_span, half_span):
            for yy in (-0.91, 0.91):
                m.add_tube((x + xx, y + yy, 1.78), (x + xx * 0.93, y + yy * 0.6, 7.73), 0.16, 'DFAB56', 6)
                m.add_box(x + xx, y + yy, 1.72, 1.1, 0.45, 0.33, steel_color)
            m.add_tube((x + xx, y - 0.86, 3.60), (x + xx * 0.95, y + 0.76, 5.66), 0.088, ochre_color)
        for yy in (-0.6, 0.6):
            m.add_box(x, y + yy, 7.49, half_span * 2.08, 0.32, 0.77, 'DCA557')
            m.add_box(x, y + yy, 7.41, half_span * 2.10, 0.48, 0.14, ochre_color)
        for i in range(-6, 7):
            m.add_tube((x + i, y - 0.62, 8.22), (x + i + 0.64, y + 0.62, 8.22), 0.058, ochre_color)
        m.add_box(x + 3.1, y, 7.25, 1.45, 1.68, 0.52, '4B6268')
        m.add_tube((x + 3.1, y, 5.12), (x + 3.1, y, 7.35), 0.044, steel_color)
        m.add_box(x + 3.1, y, 4.99, 0.36, 0.30, 0.28, 'DCA557')
        m.add_box(x - 4.1, y - 0.79, 7.53, 4.7, 0.06, 0.62, '355461')
        gantry = m.attach_mesh(self.scene_root_node, 'Gantry beam and legs')
        self.work_lighting.gantry(self.scene_root_node, gantry, x, y - 0.60, 7.38, 4.85, mobile=False)
        self._add_scene_text(SHIPYARD_NAME, (x - 4.1, y - 0.84, 7.65), 0.49, 'F0DFC0')

    def _build_quay_crane(self, x, heading_angle, orange_color, ochre_color):
        y, z = 4.15, 1.70
        steel_color = '425B65'
        base = self.scene_root_node.attachNewNode('Quay crane')
        rolling_base = _HarborMesh()
        rolling_base.add_box(x + 0.36, y + 0.13, z + 0.015, 4.5, 3.3, 0.027, '929D91')
        for dy in (-1.15, 1.15):
            for dx in (-1.57, 1.57):
                rolling_base.add_tube(
                    (x + dx, y + dy - 0.17, z + 0.45), (x + dx, y + dy + 0.17, z + 0.45), 0.38, steel_color, 10
                )
                rolling_base.add_tube(
                    (x + dx, y + dy, z + 0.51), (x + dx * 0.43, y + dy * 0.44, z + 3.10), 0.16, orange_color, 6
                )
        rolling_base.add_box(x, y, z + 2.85, 2.24, 1.89, 0.36, ochre_color)
        rolling_base.add_tube((x, y, z + 3.20), (x, y, z + 3.58), 0.91, steel_color, 12)
        rolling_base.attach_mesh(base, 'Crane bogies and rail-mounted tower')
        pivot = base.attachNewNode('Quay crane pivot')
        pivot.setPos(x, y, z + 3.57)
        g = _HarborMesh()
        g.add_box(0, 0.30, 0, 2.25, 3.52, 1.57, orange_color)
        g.add_box(0, 1.85, 0.07, 2.45, 1.13, 1.15, '57717A')
        g.add_box(0.62, -0.88, 1.45, 1.18, 1.63, 1.63, 'E3C8A3')
        g.add_box(0.62, -1.73, 1.95, 1.0, 0.072, 0.91, '385F70')
        g.add_box(1.24, -0.94, 1.99, 0.06, 1.27, 0.84, '548697')
        g.add_box(0.62, -0.88, 3.04, 1.40, 1.85, 0.16, orange_color)
        g.attach_mesh(pivot, 'Cab and counterweight')
        g = _HarborMesh()

        # Triangular section with alternating braces and support cables.
        def add_hull_cross_section(t):
            yy = -0.30 - 11.3 * t
            zz = 0.91 + 10.73 * t
            width_value = 0.84 - 0.51 * t
            return [(-width_value, yy, zz), (width_value, yy, zz), (0, yy + 0.09, zz + 1.08 - 0.50 * t)]

        for i in range(8):
            a, b = add_hull_cross_section(i / 8), add_hull_cross_section((i + 1) / 8)
            for j in range(3):
                k = (j + 1) % 3
                g.add_tube(a[j], b[j], 0.090, orange_color, 5)
                g.add_tube(a[j], a[k], 0.061, ochre_color, 5)
                g.add_tube(a[j], b[k], 0.053, orange_color, 5)
        top_offset = add_hull_cross_section(1)
        for i in range(3):
            g.add_tube(top_offset[i], top_offset[(i + 1) % 3], 0.078, ochre_color, 6)
        for dx in (-0.75, 0.75):
            g.add_tube((dx, 1.3, 1.22), (dx, 0.82, 4.04), 0.10, orange_color, 6)
            g.add_tube((dx, 0.82, 4.04), (dx * 0.46, -11.6, 11.60), 0.042, steel_color, 5)
        crane_boom = g.attach_mesh(pivot, 'Quay crane boom')
        cable_piece = pivot.attachNewNode('Lifting rig')
        cable_piece.setPos(0, -11.56, 11.56)
        g = _HarborMesh()
        for xx in (-0.10, 0.10):
            g.add_tube((xx, 0, -1), (xx, 0, 0), 0.026, steel_color, 5)
        row = g.attach_mesh(cable_piece, 'Cable pair')
        g = _HarborMesh()
        g.add_box(0, 0, -0.12, 0.37, 0.32, 0.35, 'E5AD4E')
        g.add_tube((0, 0, -0.06), (0, 0, -0.50), 0.061, steel_color, 6)
        g.add_tube((0, 0, -0.50), (0.21, 0, -0.48), 0.063, steel_color, 6)
        g.add_tube((0.21, 0, -0.48), (0.24, 0, -0.32), 0.056, steel_color, 6)
        lifting_hook = g.attach_mesh(cable_piece, 'Load hook')
        self.work_lighting.quay_crane(base, pivot, x, y)
        return dict(
            base=base,
            pivot=pivot,
            crane_boom=crane_boom,
            hoist_rig=cable_piece,
            hoist_line=row,
            load_hook=lifting_hook,
            start_anchor=x,
            pos=x,
            heading_angle=heading_angle,
        )

    @staticmethod
    def _set_crane_pose(crane_rig, x, heading_angle, model_span):
        crane_rig.update(pos=x, heading_angle=heading_angle)
        crane_rig['base'].setX(x - crane_rig['start_anchor'])
        crane_rig['pivot'].setH(heading_angle)
        crane_rig['hoist_line'].setSz(model_span)
        crane_rig['load_hook'].setZ(-model_span)

    @staticmethod
    def quay_crane_stopped(game):
        repair = getattr(game, 'crane_repairs', {}).get('1') if game.CRANE_REPAIRS_ENABLED else None
        return bool(
            (repair and not repair['repaired_day'])
            or game.weather in ('storm', 'strong_winds')
            or game.operation_stop_reason()
        )

    def _sync_quay_cranes(self, game, dt, *, playing=True):
        crane = self.quay_crane_models[1]
        if game is not self.working_cranes:
            self._set_crane_pose(crane, -13.3, -31.0, 6.2)
            self.working_cranes = game
            self.crane_idle_elapsed = 0.0
            return
        ops = self.operations_panel
        vessel_scene = getattr(self.app, 'vessel_scene', None)
        if (
            not playing
            or self.quay_crane_stopped(game)
            or self.fire_response.road_reserved
            or ops.ongoing_engine_lift
            or ops.ongoing_lift
            or (vessel_scene and vessel_scene.worker_or_item_order)
            or (ops.freight_crane and not ops.freight_crane.cleared)
        ):
            return
        if CRANE_SHIFT_START <= self.harbor_hour() < CRANE_SHIFT_START + game.crane_shift_hours() and not any(
            j['location'] == 'dock' and j['bay'] in (0, 1) for j in game.jobs
        ):
            self.crane_idle_elapsed += dt
        # Empty-hook positioning over clear water. Three smooth turns are separated by long holds.
        phase = self.crane_idle_elapsed % 104.0
        target = (
            -31.0
            + 22.0 * ease_motion(phase, 7.0, 15.0)
            - 31.0 * ease_motion(phase, 44.0, 54.0)
            + 9.0 * ease_motion(phase, 80.0, 87.0)
        )
        span = crane['hoist_line'].getSz()
        x, h = crane['pos'], crane['pivot'].getH()
        turn = (target - h + 180.0) % 360.0 - 180.0
        if abs(x + 13.3) + abs(turn) + abs(span - 6.2) < 0.001:
            return

        def step(delta, rate):
            return max(-rate * dt, min(rate * dt, delta))

        # Work bookings may finish with the hook low. Clear it before slewing back over the berth.
        if span < 6.4:
            x += step(-13.3 - x, 2.4)
            h += step(turn, 17.0)
        self._set_crane_pose(crane, x, h, span + step(6.2 - span, 2.4))

    FORKLIFT_WHEEL_HUB = (0.044, -0.325, 1.249)

    FORKLIFT_LEVER_GRIP = (-0.248, -0.225, 1.238)

    @classmethod
    def _forklift_wheel_rim(cls, angle):
        x, y, z = cls.FORKLIFT_WHEEL_HUB
        return (x + 0.149 * math.cos(angle), y - 0.127 * math.sin(angle), z + 0.078 * math.sin(angle))

    @classmethod
    def _build_forklift_model(cls, color_value, roof_surface, engine_bonnet=None):
        # Shared by the delivery forklift and ambient yard vehicles.
        m = _HarborMesh()
        m.add_box(0, 0, 0.32, 1.02, 1.42, 0.51, color_value)
        m.add_box(0, 0.51, 0.80, 0.96, 0.35, 0.34, engine_bonnet or color_value)
        m.add_box(0, 0.06, 0.83, 0.49, 0.46, 0.13, '394E54')
        m.add_box(0, 0.28, 0.90, 0.48, 0.12, 0.40, '43565A')
        # Cab controls belong to the chassis and remain when a driver dismounts.
        hub = cls.FORKLIFT_WHEEL_HUB
        m.add_tube((hub[0], -0.49, 0.81), hub, 0.031, '546469', 7)
        rim = [cls._forklift_wheel_rim(i * math.tau / 16) for i in range(16)]
        for i, point in enumerate(rim):
            m.add_tube(point, rim[(i + 1) % len(rim)], 0.018, '34434B', 7)
        for i in (0, 5, 11):
            m.add_tube(hub, rim[i], 0.011, '65767A', 6)
        gx, gy, gz = cls.FORKLIFT_LEVER_GRIP
        m.add_box(gx, -0.12, 0.82, 0.11, 0.30, 0.15, '526369')
        m.add_tube((gx, -0.15, 0.96), (gx, gy, gz), 0.014, '758483', 6)
        m.add_tube((gx, gy, gz - 0.029), (gx, gy, gz + 0.023), 0.033, '3D494C', 8, 0.030)
        for xx in (-0.43, 0.43):
            for yy in (-0.48, 0.48):
                m.add_tube((xx - 0.11, yy, 0.34), (xx + 0.11, yy, 0.34), 0.30, '36464D', 10)
                m.add_tube((xx - 0.12, yy, 0.34), (xx + 0.12, yy, 0.34), 0.13, '9CA79A', 8)
                m.add_box(xx, yy, 0.79, 0.062, 0.062, 0.96, '39545C')
            m.add_box(xx, -0.79, 0.09, 0.09, 0.14, 1.8, '53666B')
        m.add_box(0, 0, 1.72, 1.09, 1.17, 0.12, roof_surface)
        return m

    @classmethod
    def _attach_forklift_operator(cls, parent):
        crew = WorkerMesh()
        vest, cloth, stripe = 'DBA947', '405965', 'EAE5C4'
        crew.oval((0.0, 0.051, 1.016), (0.165, 0.143, 0.083), cloth)
        crew.profile(
            (
                (1.021, 0.0, 0.059, 0.143, 0.113),
                (1.087, 0.0, 0.079, 0.163, 0.132),
                (1.181, 0.0, 0.088, 0.158, 0.124),
                (1.313, 0.0, 0.073, 0.177, 0.135),
                (1.368, 0.0, 0.066, 0.185, 0.129),
                (1.411, 0.0, 0.057, 0.160, 0.109),
                (1.449, 0.0, 0.045, 0.066, 0.066),
            ),
            vest,
        )
        crew.profile(((1.210, 0.0, 0.085, 0.164, 0.130), (1.252, 0.0, 0.080, 0.171, 0.134)), stripe)
        crew.profile(((1.435, 0.0, 0.046, 0.058, 0.059), (1.480, 0.0, 0.040, 0.059, 0.060)), 'A66E4F')
        leather, fingers = 'D4C1A1', 'E5D4B8'
        for side, grip in ((-1, cls.FORKLIFT_LEVER_GRIP), (1, cls._forklift_wheel_rim(math.pi / 8))):
            # With the mast in front (-Y), the left hand steers and the right works the lift.
            shoulder = (side * 0.173, 0.077, 1.392)
            elbow = (side * 0.234, -0.010, 1.204)
            gx, gy, gz = grip
            wrist = (gx + side * 0.019, gy + 0.060, gz + 0.027)
            crew.oval(shoulder, (0.069, 0.073, 0.065), cloth)
            crew.add_tube(shoulder, elbow, 0.069, cloth, 10, 0.051)
            crew.oval(elbow, (0.051, 0.054, 0.052), cloth)
            crew.add_tube(elbow, wrist, 0.050, cloth, 10, 0.037)
            crew.add_tube(wrist, (gx, gy - 0.005, gz + 0.026), 0.043, leather, 8, 0.039)
            for finger_x in (-0.028, -0.010, 0.010, 0.028):
                knuckle = (gx + finger_x, gy - 0.024, gz + 0.015)
                crew.add_tube((gx + finger_x, gy, gz + 0.029), knuckle, 0.012, fingers, 6)
                crew.add_tube(knuckle, (gx + finger_x, gy - 0.022, gz - 0.013), 0.012, fingers, 6, 0.009)
            crew.add_tube(
                (gx - side * 0.018, gy + 0.028, gz + 0.015),
                (gx - side * 0.031, gy - 0.003, gz - 0.014),
                0.023,
                leather,
                6,
                0.015,
            )
            # The knees project forward from the seat; the shoes rest on the cab floor.
            knee = (side * 0.132, -0.222, 1.006)
            crew.add_tube((side * 0.088, 0.062, 1.024), knee, 0.084, cloth, 10, 0.072)
            crew.oval(knee, (0.071, 0.081, 0.070), cloth)
            crew.add_tube(knee, (side * 0.141, -0.278, 0.887), 0.067, cloth, 10, 0.050)
            crew.oval((side * 0.143, -0.315, 0.858), (0.063, 0.105, 0.042), '3D4746')
        driver = crew.attach_mesh(parent, 'Forklift operator')
        # The same head and hard hat as the yard crew turn towards the mast (-Y).
        head = worker_head(3, False, 'logistics', 'A66E4F', 'EEE5BE', stripe).attach_mesh(driver, 'Cab operator head')
        head.setPos(0.0, 0.040, 1.444)
        head.setH(180.0)
        head.setScale(0.82, 0.82, 0.78)
        return driver

    FORKLIFT_TINE_HEIGHT = 0.075

    @classmethod
    def _build_fork_carriage(cls, parent, length):
        forks = _HarborMesh()
        for x in (-0.28, 0.28):
            forks.add_box(x, -0.78 - length / 2, 0.0, 0.084, length, cls.FORKLIFT_TINE_HEIGHT, '4A6067')
        forks.add_box(0.0, -0.817, 0.0, 0.87, 0.074, 0.17, '4A6067')
        return forks.attach_mesh(parent, 'Liftable forks')
