"""Local exterior lights on commissioned buildings, service areas and parked vehicles."""

from panda3d.core import Point3, PointLight, TransparencyAttrib

from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.lighting import night_lamp_gain


class FacilityLighting:
    def __init__(self, harbor):
        self.harbor = harbor
        self.lights = []
        self.glass = []
        self.receivers = []
        self.gain = None

    def source(self, parent, position, receivers):
        """Scope a luminaire to nearby surfaces so lights never compete across the yard."""
        light = PointLight('Exterior light')
        light.setAttenuation((0.84, 0.055, 0.050))
        light.setSpecularColor((0, 0, 0, 1))
        lamp = parent.attachNewNode(light)
        lamp.setPos(*position)
        self.lights.append((lamp, receivers))
        if self.gain:
            self._set_output(lamp, self.gain)
            for receiver in receivers:
                receiver.setLight(lamp)
        return lamp

    @staticmethod
    def _set_output(lamp, gain):
        lamp.node().setColor((0.90 * gain, 0.72 * gain, 0.49 * gain, 1.0))

    def _finish_fittings(self, owner, casing, lens):
        casing.attach_mesh(owner, 'Exterior light fittings')
        glass = lens.attach_mesh(owner, 'Exterior lamp glass')
        glass.setLightOff(1)
        glass.setTransparency(TransparencyAttrib.MAlpha)
        if self.gain:
            glass.setAlphaScale(self.gain)
        else:
            glass.hide()
        self.glass.append(glass)

    def receive(self, owner, anchor):
        """Record a representative point for finding street lamps within spill distance."""
        self.receivers.append((owner, anchor))

    def mount(self, owner, *positions):
        """Wall-mounted downlights, attached to the same building or upgrade as the wall."""
        casing, lens = _HarborMesh(), _HarborMesh()
        for x, y, z in positions:
            casing.add_box(x, y - 0.055, z - 0.12, 0.21, 0.19, 0.23, '425558')
            casing.add_box(x, y - 0.29, z + 0.035, 0.105, 0.52, 0.085, '667575')
            casing.add_box(x, y - 0.58, z - 0.075, 0.48, 0.32, 0.15, '465A5D')
            lens.add_box(x, y - 0.58, z - 0.084, 0.41, 0.278, 0.042, 'FFE9C6')
            self.source(owner, (x, y - 0.62, z - 0.11), (owner,))
        self._finish_fittings(owner, casing, lens)
        self.receive(owner, positions[0])

    def parking(self, site):
        """Keep two short masts on the paved kerbs, outside all stalls and their chargers."""
        casing, lens = _HarborMesh(), _HarborMesh()
        for side in (-1, 1):
            x, y = 5.34 * side, -0.78 * side
            end = x - 0.79 * side
            casing.add_box(x, y, 0.107, 0.37, 0.37, 0.22, 'A4AEA6')
            casing.add_tube((x, y, 0.30), (x, y, 3.54), 0.095, '657378', 8, 0.069)
            casing.add_tube((x, y, 3.49), (end, y, 3.73), 0.068, '697B80', 8)
            casing.add_box(end, y, 3.64, 0.70, 0.38, 0.16, '495C61')
            lens.add_box(end, y, 3.63, 0.61, 0.31, 0.035, 'FFEBCC')
            self.source(site, (end, y, 3.60), (site,))
        self._finish_fittings(site, casing, lens)
        self.receive(site, (0.0, 0.0, 0.9))

    def finish(self):
        """Link at most two nearby street lights to each local building after the yard is laid out."""
        root = self.harbor.scene_root_node
        street = self.harbor.shift_scene.street_emitters
        targets = {pos: [] for pos in street}
        for owner, anchor in self.receivers:
            center = root.getRelativePoint(owner, Point3(*anchor))
            close = sorted(((center - Point3(*pos)).lengthSquared(), pos) for pos in street)
            for distance, pos in close[:2]:
                if distance < 13.0 * 13.0:
                    targets[pos].append(owner)
        for pos, receivers in targets.items():
            if receivers:
                self.source(root, pos, tuple(receivers))
        self.receivers.clear()

    def update(self, sun):
        gain = round(night_lamp_gain(sun), 3)
        if gain == self.gain:
            return
        switch = bool(gain) != bool(self.gain)
        for lamp, receivers in self.lights:
            if gain:
                self._set_output(lamp, gain)
            if switch:
                for receiver in receivers:
                    if gain:
                        receiver.setLight(lamp)
                    else:
                        receiver.clearLight(lamp)
        for glass in self.glass:
            if gain:
                glass.setAlphaScale(gain)
                glass.show()
            else:
                glass.hide()
        self.gain = gain
