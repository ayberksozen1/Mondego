"""Vessel details rendering for the 3D harbor."""

import math

from yard_sim.catalogs.facilities import NAVAL_SUBMARINE_TYPE
from yard_sim.scene import auxiliary_hulls
from yard_sim.scene.vessel_design import _NavalArchitecture
from yard_sim.scene.vessel_mesh import _VesselMesh


class _NavalAfloatDetails:
    """Per-vessel motion and emissive materials for finished naval display models."""

    WIND = {'strong_winds': 1.65, 'storm': 2.2}

    def __init__(self, parent, kind, identity):
        self.root = parent.attachNewNode('Naval afloat fittings')
        self.root.setScale(_NavalArchitecture.MODEL_PALETTE[kind][0] / 10.0)
        self.offset = 0.39 * (identity % 23)
        anchor = _NavalArchitecture.navy_radar_anchor(kind)
        self.radar = self._make_radar(anchor) if anchor else None
        self.lamps = self._make_lamps(kind)
        self.pennant, self.panels = self._make_pennant(anchor, kind)

    def _make_radar(self, anchor):
        pivot = self.root.attachNewNode('Rotating radar bar')
        pivot.setPos(*anchor)
        mesh = _VesselMesh()
        mesh.add_tube((0.0, 0.0, -0.105), (0.0, 0.0, -0.010), 0.070, '869CAA', 8)
        mesh.add_box(0.0, 0.0, 0.0, 0.68, 0.126, 0.073, 'D2E3E3')
        mesh.add_box(0.0, -0.019, 0.022, 0.54, 0.115, 0.028, '748C9A')
        for side in (-1, 1):
            mesh.add_box(side * 0.318, 0.003, 0.005, 0.050, 0.137, 0.062, 'F0F0DA')
        mesh.attach_vessel_mesh(pivot, 'Radar antenna')
        return pivot

    def _make_lamps(self, kind):
        width, sheer = _NavalArchitecture.hull_waterline(kind, -0.25)
        if kind in auxiliary_hulls.COLORS:
            hull_offset = _NavalArchitecture.TWIN_HULL_TYPES.get(kind, (0.0,))[0]
            x, z = hull_offset + 0.88 * width, 0.759 + sheer
            sx, sy, sz = auxiliary_hulls.stern_staff(_NavalArchitecture, kind)
            stern = (sx, sy, sz - 0.27)
        elif kind == NAVAL_SUBMARINE_TYPE:
            x, z, stern = 0.246, 0.73, (0.0, 4.19, 0.57)
        else:
            x, z, stern = 0.86 * width, 0.79 + sheer, (0.0, 4.19, 0.88)
        corners = (
            (-x, -0.25, z, _NavalArchitecture.sidelight_color(-x)),
            (x, -0.25, z, _NavalArchitecture.sidelight_color(x)),
            (*stern, 'F1E7C4'),
        )
        bases = _VesselMesh()
        lenses = _VesselMesh()
        for x, y, z, shade in corners:
            bases.add_tube((x, y, z - 0.050), (x, y, z + 0.090), 0.041, '566878', 6)
            bases.add_tube((x, y, z + 0.146), (x, y, z + 0.166), 0.036, '768594', 8)
            lenses.add_tube((x, y, z + 0.089), (x, y, z + 0.147), 0.038, shade, 8)
        bases.attach_vessel_mesh(self.root, 'Navigation light sockets')
        lamps = lenses.attach_vessel_mesh(self.root, 'Navigation lights')
        lamps.setLightOff(2)
        return lamps

    def _make_pennant(self, anchor, kind):
        pole = _VesselMesh()
        if anchor:
            x, y, z = anchor
            x, y, z = x + 0.22, y + 0.30, z - 0.31
            pole.add_tube((anchor[0], anchor[1], z - 0.24), (x, y, z - 0.24), 0.029, '8FA5AC', 7)
        elif kind in auxiliary_hulls.COLORS:
            x, y, z = auxiliary_hulls.stern_staff(_NavalArchitecture, kind)
        else:
            x, y, z = 0.12, -0.43, 1.45
        pole.add_tube((x, y, z - 0.31), (x, y, z + 0.34), 0.023, 'A5B8BA', 7)
        pole.attach_vessel_mesh(self.root, 'Pennant staff')
        pennant = self.root.attachNewNode('Pennant in the wind')
        pennant.setPos(x, y, z)
        panels = []
        parent = pennant
        lengths = (0.26, 0.25, 0.22)
        tips = (0.165, 0.133, 0.091, 0.019)
        for index, length in enumerate(lengths):
            hinge = parent.attachNewNode('Pennant seam')
            if index:
                hinge.setY(lengths[index - 1])
            stripe = _VesselMesh()
            for low, high, color in ((-1.0, -0.27, '295679'), (-0.27, 0.08, 'D8E9E6'), (0.08, 1.0, '4F8A9F')):
                left, right = tips[index : index + 2]
                stripe.face(
                    (
                        (0.0, 0.0, left * low),
                        (0.0, length, right * low),
                        (0.0, length, right * high),
                        (0.0, 0.0, left * high),
                    ),
                    color,
                    (1, 0, 0),
                )
            stripe.attach_vessel_mesh(hinge, 'Painted pennant cloth').setTwoSided(True)
            panels.append(hinge)
            parent = hinge
        return pennant, panels

    def update(self, t, weather):
        strength = self.WIND.get(weather, 1.0)
        time = t + self.offset
        if self.radar is not None:
            self.radar.setH((time * 24.0) % 360.0)
        gain = 0.92 + 0.08 * math.sin(time * 2.3)
        self.lamps.setColorScale(gain, gain, gain, 1.0)
        self.pennant.setH(-32.0 + 5.0 * math.sin(time * 0.78))
        flutter = time * (2.45 + 0.27 * strength)
        for index, hinge in enumerate(self.panels):
            bending = flutter - 0.80 * index
            hinge.setH(8.0 * strength * math.sin(bending))
            hinge.setP(3.0 * strength * math.sin(bending + 0.84))
