"""Pedestrian lamps and submerged light fittings on the installed harbor piers."""

import math

from panda3d.core import ColorBlendAttrib, TransparencyAttrib

from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.lighting import _ShiftLighting, night_lamp_gain
from yard_sim.scene.wake import _WaveWake


class PierLighting:
    FIXTURE_Z = -0.87

    def __init__(self, harbor):
        self.harbor = harbor
        self.wave = _WaveWake(harbor.scene_root_node, harbor.shader_water_enabled)
        self.groups = []
        self.previous_state = None

    def install(self, parent, structure, x, tip, half_width, deck_z):
        night = parent.attachNewNode('Pier night lights')
        night.hide()
        night.setLightOff(1)
        night.setTransparency(TransparencyAttrib.MAlpha)
        deck = night.attachNewNode('Walkway pools')
        water = night.attachNewNode('Submerged light on the water')
        glow = _HarborMesh()
        count = max(2, round((-tip - 3.0) / 7.7) + 1)
        for i in range(count):
            y = -1.6 + (tip + 3.2) * i / (count - 1)
            if abs(y + 10.3) < 0.75:
                y -= 0.9  # Keep the rescue ladder clear.
            lx = x - half_width + 0.12
            structure.add_tube((lx, y, deck_z), (lx, y, deck_z + 0.12), 0.155, '556970', 8)
            structure.add_tube((lx, y, deck_z + 0.12), (lx, y, deck_z + 0.88), 0.088, '51636A', 8)
            structure.add_tube((lx, y, deck_z + 0.88), (lx, y, deck_z + 1.12), 0.13, 'A6A697', 8)
            structure.add_tube((lx, y, deck_z + 1.12), (lx, y, deck_z + 1.18), 0.157, '485E68', 8)
            glow.add_tube((lx, y, deck_z + 0.89), (lx, y, deck_z + 1.11), 0.135, 'FFE8AE', 8)
            _ShiftLighting._pool(deck, x, y, deck_z + 0.017, half_width * 0.97, 2.45).show()

            # A sealed fitting is fixed to a steel bracket below low water.
            # Its scattered light is rendered on the opaque sea skin at the actual tide.
            side = 1 if i % 2 == 0 else -1
            wall = x + side * (half_width - 0.04)
            z = self.FIXTURE_Z
            structure.add_tube((wall, y, deck_z - 0.16), (wall, y, z - 0.04), 0.073, '52666C', 7)
            structure.add_tube((wall, y, z), (wall + side * 0.19, y, z), 0.154, '3D555A', 10)
            structure.add_tube((wall + side * 0.19, y, z), (wall + side * 0.213, y, z), 0.116, '66BCB6', 10)
            _ShiftLighting._pool(water, wall + side * 0.89, y, 0.006, 1.95, 1.28, color=(0.10, 0.83, 0.80)).show()
            _ShiftLighting._pool(water, wall + side * 0.42, y, 0.006, 0.79, 0.58, color=(0.42, 0.94, 0.84)).show()

        glow.attach_mesh(night, 'Walkway lamp lenses')
        addition = ColorBlendAttrib.make(ColorBlendAttrib.MAdd, ColorBlendAttrib.OIncomingAlpha, ColorBlendAttrib.OOne)
        for patch in (deck, water):
            patch.setAttrib(addition)
            patch.flattenStrong()
        self.wave.attach(water)
        self.groups.append((night, water))
        self.previous_state = None

    def update(self, t):
        harbor = self.harbor
        gain = night_lamp_gain(harbor.shift_scene.sun)
        if gain:
            self.wave.sync(t, harbor.marine_surface)
        tide = round(harbor.tide_offset, 3) if gain else 0.0
        state = gain, tide
        if state == self.previous_state:
            return
        old_gain = self.previous_state[0] if self.previous_state else None
        self.previous_state = state
        attenuation = math.exp(-0.45 * (harbor.SEA_SURFACE_Z + tide - self.FIXTURE_Z))
        for night, water in self.groups:
            if gain != old_gain:
                night.show() if gain else night.hide()
                night.setAlphaScale(gain)
            if gain:
                water.setZ(tide)
                water.setAlphaScale(attenuation)
