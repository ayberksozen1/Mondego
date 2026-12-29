"""Render the dry-dock gate and water surface during ship transfers."""

import math
import random

from panda3d.core import TransparencyAttrib

from yard_sim.scene.dock_transfer import basin_water_level
from yard_sim.scene.fenders import add_rubber_fender
from yard_sim.scene.geometry import _HarborMesh


class DryDockBasin:
    """Keep the gate, navigation lights, inlet foam and water at the same transfer phase."""

    WALL_OFFSET = 7.40
    WALL_WIDTH = 2.02

    def __init__(self, parent, center_x, gate_y, floor_z, sea_level):
        self.floor_z = floor_z
        self.sea_level = sea_level
        self._build_gate(parent, center_x, gate_y, floor_z)
        self._build_fenders(parent, center_x, gate_y)
        self._build_water(parent, center_x, gate_y)
        self.set_state()

    def _build_fenders(self, parent, x, gate_y):
        mesh = _HarborMesh()
        inner_face = self.WALL_OFFSET - self.WALL_WIDTH / 2
        # Leave the gate guides, pump intakes and ladder landings accessible.
        stations = (gate_y + 4.4, -20.3, -13.1, -5.0, 4.7, 9.3, 18.3, 23.2)
        for side, facing in ((-1, 'east'), (1, 'west')):
            for y in stations:
                add_rubber_fender(
                    mesh, x + side * inner_face, y, -1.40, facing=facing, width=0.82, height=3.12, projection=0.25
                )
        mesh.attach_mesh(parent, 'Dry dock rubber fenders')

    def _build_gate(self, root, x, gate_y, floor):
        gate = _HarborMesh()
        gate.add_box(0, 0, floor, 13.06, 0.81, 2.85 - floor, '456977')
        for dx in (-6.0, -4.5, -3.0, -1.5, 0.0, 1.5, 3.0, 4.5, 6.0):
            for side in (-1, 1):
                gate.add_box(dx, side * 0.48, floor + 0.23, 0.164, 0.16, 2.73 - floor, '8AA2A2')
        for strip in (-3.9, -2.4, -0.88, 0.62, 2.08):
            for side in (-1, 1):
                gate.add_box(0, side * 0.54, strip, 12.97, 0.14, 0.096, 'A5ADA0')
        gate.add_box(0, 0, 2.79, 13.0, 1.0, 0.17, 'DBAF61')
        self.gate = gate.attach_mesh(root, 'Dry dock gate')
        self.gate.setPos(x, gate_y, 0.0)
        for side in (-1, 1):
            m = _HarborMesh()
            px = x + side * 6.61
            m.add_box(px, gate_y - 0.09, floor, 0.62, 1.02, 2.88 - floor, '849393')
            m.add_box(px, gate_y - 0.09, 2.84, 0.88, 1.1, 0.37, 'C59D5D')
            m.add_tube((px, gate_y - 0.09, 3.14), (px, gate_y - 0.09, 3.98), 0.107, '465E60', 8)
            m.attach_mesh(root, 'Dry dock gate guide')
        lamps = []
        for color in ('FF584D', '75E9AE'):
            bank = _HarborMesh()
            for side in (-1, 1):
                px = x + side * 6.61
                bank.add_tube((px, gate_y - 0.09, 3.97), (px, gate_y - 0.09, 4.30), 0.138, color, 9, 0.119)
            lamp = bank.attach_mesh(root, 'Gate navigation light')
            lamp.setLightOff(1)
            lamps.append(lamp)
        self.closed_lights, self.open_lights = lamps
        self.open_lights.hide()

    def _build_water(self, root, center, gate_y):
        water = _HarborMesh()
        water.face(
            [
                (center - 6.42, gate_y - 0.17, 0.0),
                (center + 6.42, gate_y - 0.17, 0.0),
                (center + 6.42, 27.37, 0.0),
                (center - 6.42, 27.37, 0.0),
            ],
            '257B92',
        )
        rng = random.Random(7251)
        for _ in range(92):
            x, y = rng.uniform(center - 5.32, center + 5.32), rng.uniform(gate_y + 0.14, 27.28)
            radius = rng.uniform(0.21, 0.95)
            water.face(
                [
                    (x - radius, y, 0.006),
                    (x + 0.1, y - 0.055, 0.006),
                    (x + radius, y + 0.05, 0.006),
                    (x + 0.2, y + 0.10, 0.006),
                ],
                rng.choice(('368D9E', '469DA7', '3D91A0', '308296')),
            )
        self.water = water.attach_mesh(root, 'Rising dock water')
        self.water.setLightOff(1)
        self.water.hide()
        foam = _HarborMesh()
        for side in (-1, 1):
            x = center + side * 5.92
            for y in (-24.0, -11.0, 2.0, 15.0):
                for height, radius in ((0.012, 0.37), (0.015, 0.235), (0.018, 0.12)):
                    foam.add_disc(
                        x - side * radius * 0.48,
                        y + 0.17 * radius,
                        height,
                        0.56 * radius,
                        radius,
                        '73B6B7' if radius > 0.26 else 'A5D3CD',
                        9,
                    )
        self.foam = foam.attach_mesh(self.water, 'Filling channel foam')
        self.foam.setTransparency(TransparencyAttrib.MAlpha)
        self.foam.setDepthWrite(False)

    def set_state(self, flooding=0.0, opening=0.0):
        level = basin_water_level(self.floor_z, self.sea_level, flooding)
        self.water.setZ(level)
        self.water.show() if flooding > 0.0 else self.water.hide()
        self.gate.setZ(-8.06 * opening)
        if opening >= 1.0:
            self.closed_lights.hide()
            self.open_lights.show()
        else:
            self.closed_lights.show()
            self.open_lights.hide()
        if 0.0 < flooding < 1.0:
            self.foam.show()
            self.foam.setColorScale(1.0, 1.0, 1.0, math.sin(math.pi * flooding) ** 0.45)
        else:
            self.foam.hide()
        return level

    def shadow_height(self):
        return self.floor_z + 0.038 if self.water.isHidden() else self.water.getZ() + 0.026
