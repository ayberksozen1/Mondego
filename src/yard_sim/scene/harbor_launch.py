"""Launch timing and poses of a hull lowered from the slipway into the water."""

from yard_sim.scene.motion_math import ease_motion


class _HarborLaunch:
    """Phases, poses and state of a vessel launch."""

    launch_duration = 12.0

    LAUNCH_POSITIONED = 0.22

    LAUNCH_SLINGS_DOWN = 0.31

    LAUNCH_LIFT = 0.35

    LAUNCH_TRAVEL = 0.48

    LAUNCH_LOWER = 0.71

    LAUNCH_AFLOAT = 0.90

    LAUNCH_RELEASE = 0.92

    LAUNCH_SLACK = 0.55

    SLIPWAY_POSITIONS_X = (-42.0, -54.0)

    def cradle_position(self, item_index):
        return (
            self.SLIPWAY_POSITIONS_X[item_index],
            9.2,
            self.CRADLE_CENTER_HEIGHTS[self.capacity_level_panel('slipway')],
        )

    _ease_motion = staticmethod(ease_motion)

    def launch_pose(self, item_index, work_progress, afloat_z=0.25):
        x, y, z = self.cradle_position(item_index)
        lifting = self._ease_motion(work_progress, self.LAUNCH_LIFT, self.LAUNCH_TRAVEL)
        travel = self._ease_motion(work_progress, self.LAUNCH_TRAVEL, self.LAUNCH_LOWER)
        lowering = self._ease_motion(work_progress, self.LAUNCH_LOWER, self.LAUNCH_AFLOAT)
        level = self.capacity_level_panel('slipway')
        destination = self.LAUNCH_WATER_DEPTHS[level]
        rise = (1.33, 1.6, 1.9)[level]
        return (
            x,
            y + (destination - y) * travel,
            z + rise * lifting - (z + rise - afloat_z - self.tide_offset) * lowering,
            0.0,
        )

    def haul_pose(self, item_index, progress, afloat_z=0.25):
        lift = max(0.0, min(1.0, (progress - self.LAUNCH_LIFT) / (self.LAUNCH_AFLOAT - self.LAUNCH_LIFT)))
        phase = self.LAUNCH_AFLOAT + (self.LAUNCH_LIFT - self.LAUNCH_AFLOAT) * lift
        return self.launch_pose(item_index, phase, afloat_z)

    def start_launch(self, item_index, item_type='service', *, haul=False, afloat_z=0.25, job_id=None):
        return self.operations_panel.start_lift_animation(
            item_index, item_type, haul=haul, afloat_z=afloat_z, job_id=job_id
        )

    def cancel_launch(self):
        self.operations_panel.cancel_lift_animation()

    def launch_progress(self, item_index):
        active = self.operations_panel.ongoing_lift
        return active['lift_progress'] if active and active['berth_reference_used'] == item_index else None
