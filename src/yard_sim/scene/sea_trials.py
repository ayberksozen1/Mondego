"""Sea trials rendering for the 3D harbor."""

import math

from panda3d.core import Point3

from yard_sim.catalogs.vessels import BOAT_TYPES, FLOATING_HOMES, MOTORLESS_BOATS, SAILING_DINGHIES
from yard_sim.scene.refits import _RefitTransfers
from yard_sim.scene.wake import _WaveWake


class _TrialReplay:
    """Play an already recorded acceptance result with a presentation-only boat."""

    DURATION = 11.5
    CHECK_DURATION = 5.5
    CAMERA_FIELDS = (
        'target_point',
        'heading_angle',
        'vertical_elevation',
        'view_span',
        '_camera_opening',
        'slide',
        'bay_focus',
        'dry_focus',
        'building_focus',
        'worker_focus',
        'launch_focus',
        '_refit_worksite_focus',
    )

    def __init__(self, app, job, report):
        self.app = app
        self.camera = {name: getattr(app, name) for name in self.CAMERA_FIELDS}
        self.job = job
        self.report = report
        self.kind = job['type']
        self.sea = report['source'] == 'sea_trial'
        self.duration = self.DURATION if self.sea else self.CHECK_DURATION
        self.elapsed = 0.0
        self.length = BOAT_TYPES[self.kind]['length']
        self.fleet = app.vessel_scene
        self.root = self.fleet.scene_root_node.attachNewNode('Acceptance replay')
        self.ship = self.fleet.build_vessel_model(self.kind, 4, self.root, job['engineering']['pack'])
        self.hull_bounds = self.ship.getTightBounds(self.ship)
        if self.sea:
            self.focus_height = max(1.9, self.length * 0.055)
            self.minimum_opening = max(45.0, self.length * 1.60 + 34.0)
        else:
            low, high = self.hull_bounds
            self.focus_height = (low.z + high.z) * 0.5
            self.minimum_opening = max(6.0, self.length * 1.6)
        self.shadow = self.fleet._vessel_shadow_node(self.kind)
        self.tow = {'vessel_type': self.kind} if self.sea and self.kind in FLOATING_HOMES else None
        wake_length = _RefitTransfers.TUG_WAKE_LENGTH if self.tow is not None else self.length
        self.wake = self.fleet._surface_wake(self.root, wake_length, max_length=38.0)
        self.surface_fx = None
        if self.sea and getattr(app.harbor_scene, 'shader_water_enabled', False):
            self.surface_fx = _WaveWake(self.root, True)
            self.shadow.reparentTo(self.root)
            self.surface_fx.attach(self.shadow)
            self.surface_fx.attach(self.wake)
        if self.sea:
            x, _, z = app.harbor_scene.job_position(job)
            self.origin = x, -74.0 - self.length * 0.53, max(0.06, z)
        else:
            # Show an external check along the waterfront, away from occupied berths.
            self.origin = (-46.0, -22.0, 0.10)
        self.reveal_at = (1.1, 4.2, 8.6, 10.1, 10.1) if self.sea else (1.1, 2.8, 4.4)
        self.position()

    @property
    def complete(self):
        return self.elapsed >= self.duration

    @property
    def visible_checks(self):
        extra_time = 10.8 if self.sea else 4.8
        return sum(
            self.elapsed >= (self.reveal_at[i] if i < len(self.reveal_at) else extra_time)
            for i in range(len(self.report['rows']))
        )

    @property
    def phase(self):
        if self.complete:
            return 'result'
        if not self.sea:
            return 'check'
        if self.elapsed < 2.0:
            return 'systems'
        if self.elapsed < 6.0:
            return 'speed'
        return 'turn'

    def position(self):
        x, y, z = self.origin
        t = self.elapsed
        heading = 0.0
        if self.sea:
            line = max(38.0, self.length * 1.43)
            radius = max(16.0, self.length * 0.81)
            # Move clear of shore before the turn, then ease to the final heading.
            run = min(1.0, max(0.0, (t - 1.1) / 4.9))
            y -= line * run * run
            turn = min(1.0, max(0.0, (t - 6.0) / 5.1))
            phi = math.radians(104.0 * turn * (2.0 - turn))
            x += radius * (1.0 - math.cos(phi))
            y -= radius * math.sin(phi)
            heading = math.degrees(phi)
        if self.kind in MOTORLESS_BOATS and self.kind != 'canoe_3':
            z = 0.10 if self.kind in SAILING_DINGHIES else 0.055
        wave = min(0.10, 0.018 + self.length * 0.0008)
        heave = pitch = roll = scene_time = 0.0
        surface = None
        if self.surface_fx is not None:
            scene_time = self.app.elapsed
            surface = self.app.harbor_scene.marine_surface
            self.surface_fx.sync(scene_time, surface)
            if surface is not None:
                heave, pitch, roll = surface.boat_motion(x, y, heading, self.length, scene_time)
        self.ship.setPos(x, y, z + heave + wave * math.sin(t * 3.8))
        self.ship.setHpr(heading, pitch + 0.33 * math.sin(t * 2.6), roll + 0.59 * math.sin(t * 3.1))
        self.fleet._place_mesh_shadow(self.shadow, self.ship)
        wake_strength = min(1.0, max(0.0, (t - 1.2) / 2.0)) * min(1.0, max(0.0, self.duration - t))
        powered = self.ship
        if self.tow is not None:
            bollard = self.root.getRelativePoint(self.ship, Point3(0.0, -0.45 * self.length, 0.075 * self.length))
            self.fleet._tow_visual_pose(
                self.tow, (x, y, z, heading), 1.0, True, hull_bollard=bollard, surface=surface, scene_time=scene_time
            )
            powered = self.tow['tug']
        self.fleet._place_wake(self.wake, powered, 0.82 * wake_strength if self.sea else 0.0)

    def advance(self, dt):
        if not self.complete:
            self.elapsed = min(self.duration, self.elapsed + dt)
            self.position()

    def finish(self):
        self.elapsed = self.duration
        self.position()

    def remove(self):
        self.fleet._release_tow(self.tow)
        self.shadow.removeNode()
        self.wake.removeNode()
        self.root.removeNode()
