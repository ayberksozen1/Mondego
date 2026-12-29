"""Mounted work lights on the launch equipment, quay apron and dry dock."""

from panda3d.core import ColorBlendAttrib, TransparencyAttrib

from yard_sim.scene.drydock import DryDockBasin
from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.lighting import _ShiftLighting, night_lamp_gain


class WorkyardLighting:
    def __init__(self, harbor):
        self.harbor = harbor
        self.groups = []
        self.gain = None

    def _night_group(self, parent, name):
        group = parent.attachNewNode(name)
        group.setLightOff(1)
        group.setTransparency(TransparencyAttrib.MAlpha)
        group.hide()
        self.groups.append(group)
        self.gain = None
        return group

    @staticmethod
    def _pool(group, x, y, z, width, length, *, roll=0.0):
        # The sea, hulls, cradles and concrete still occlude these pools via depth.
        pool = _ShiftLighting._pool(group, 0.0, 0.0, 0.0, width, length, color=(0.88, 0.80, 0.62))
        pool.setPos(x, y, z)
        pool.setR(roll)
        pool.setAttrib(
            ColorBlendAttrib.make(ColorBlendAttrib.MAdd, ColorBlendAttrib.OIncomingAlpha, ColorBlendAttrib.OOne)
        )
        pool.show()

    @staticmethod
    def _fixtures(parent, group, sites):
        shells, lenses = _HarborMesh(), _HarborMesh()
        for x, y, z in sites:
            shells.add_box(x, y, z, 0.65, 0.33, 0.16, '46595C')
            shells.add_box(x, y, z - 0.035, 0.60, 0.30, 0.055, 'ADADA2')
            lenses.add_box(x, y - 0.018, z - 0.045, 0.55, 0.28, 0.065, 'FFEBBD')
        shells.attach_mesh(parent, 'Shielded work lamps')
        lenses.attach_mesh(group, 'Work lamp lenses')

    def slipway(self, root, side, bed, land, runway):
        # Use the existing work mast. Each illuminated surface follows its own
        # upgrade transform so the lights do not stray off the extended tracks.
        self.harbor.facility_lighting.source(root, (side * 6.8, 14.5, 6.93), (bed, land))
        mast = self._night_group(root, 'Slipway mast light')
        lens = _HarborMesh()
        lens.add_box(side * 7.1, 14.8 - 0.287, 7.279, 1.01, 0.037, 0.14, 'FFE9BC')
        lens.attach_mesh(mast, 'Work lamp lens')
        apron = self._night_group(bed, 'Slipway apron lights')
        for y in (6.1, 12.5):
            self._pool(apron, side * 0.75, y, 1.795, 2.50, 3.64)
        apron.flattenStrong()
        tracks = self._night_group(land, 'Slipway land rails')
        for sign in (-1, 1):
            self._pool(tracks, sign * 3.92, 12.1, 1.767, 0.64, 8.6)
        tracks.flattenStrong()
        edge = self._night_group(runway, 'Launch rail edge lights')
        studs = _HarborMesh()
        for sign in (-1, 1):
            for y in (-15.55, -5.85):
                studs.add_tube((sign * 4.54, y, 2.15), (sign * 4.54, y, 2.305), 0.109, 'FFE2A4', 8)
                self._pool(edge, sign * 3.92, y + 0.55, 1.762, 0.70, 1.52 if y < -10.0 else 2.80)
        studs.attach_mesh(edge, 'Runway marker lenses')
        edge.flattenStrong()

    def quay_crane(self, base, pivot, x, y):
        # Lamps on the rotating cab illuminate its truss. Apron lighting travels
        # with the rail bogies and stays on the quay when the jib swings out.
        cab = self._night_group(pivot, 'Quay crane work lights')
        self._fixtures(pivot, cab, ((0.62, -1.81, 3.02),))
        self.harbor.facility_lighting.source(pivot, (0.62, -2.13, 2.90), (base,))
        yard = self._night_group(base, 'Quay crane apron')
        self._fixtures(base, yard, ((x - 0.66, y + 0.93, 4.65), (x + 0.66, y + 0.93, 4.65)))
        self._pool(yard, x, y + 0.28, 1.753, 4.3, 2.02)

    def gantry(self, parent, receiver, x, y, z, beam_span, *, mobile):
        # All housings sit on the lower flange, outside the hoist cables.
        group = self._night_group(parent, 'Mobile gantry work lights' if mobile else 'Gantry beam work lights')
        places = tuple((x + side * beam_span, y, z) for side in (-1, 1))
        self._fixtures(parent, group, places)
        for px, py, pz in places:
            self.harbor.facility_lighting.source(parent, (px, py - 0.48, pz - 0.28), (receiver,))
            if not mobile:
                self._pool(group, px, py - 0.20, 1.75, 4.05, 2.54)
        group.flattenStrong()

    def dry_dock(self, root, basin, center_x, floor):
        night = self._night_group(root, 'Dry dock work lights')
        floor_wash = night.attachNewNode('Basin floor wash')
        wall_wash = night.attachNewNode('Basin wall wash')
        coping_wash = night.attachNewNode('Dock coping wash')
        face_offset = DryDockBasin.WALL_OFFSET - 0.5 * DryDockBasin.WALL_WIDTH
        fittings = []
        for side in (-1, 1):
            face = center_x + side * face_offset
            for y in (-27.4, -7.5, 6.7, 21.3):
                # Recessed heads face inward under the coping. Keep every head
                # inside the docking fenders' projection and clear of ladders.
                px = face - side * 0.01
                fittings.append((px, y, 2.26))
                self._pool(wall_wash, face - side * 0.055, y, -0.95, 3.51, 3.19, roll=-side * 90)
                self._pool(floor_wash, center_x + side * 3.55, y, floor + 0.061, 2.71, 4.15)
                self._pool(coping_wash, center_x + side * DryDockBasin.WALL_OFFSET, y, 2.906, 0.98, 3.10)
        # Recess the long dimension along the wall, leaving the basin opening free.
        bodies, lenses = _HarborMesh(), _HarborMesh()
        for px, y, z in fittings:
            side = 1 if px > center_x else -1
            bodies.add_box(px, y, z, 0.18, 0.78, 0.23, '405155')
            lenses.add_box(px - side * 0.101, y, z + 0.035, 0.029, 0.66, 0.14, 'FFE8B4')
        bodies.attach_mesh(root, 'Dock wall luminaires')
        lenses.attach_mesh(night, 'Dock wall lamp lenses')
        for side, y in ((-1, -7.5), (1, 21.3)):
            self.harbor.facility_lighting.source(root, (center_x + side * (face_offset - 0.30), y, 2.16), (basin,))
        for group in (wall_wash, floor_wash, coping_wash):
            group.flattenStrong()

    def update(self, sun):
        gain = round(night_lamp_gain(sun), 3)
        if gain == self.gain:
            return
        self.gain = gain
        for group in self.groups:
            if gain:
                group.setAlphaScale(gain)
                group.show()
            else:
                group.hide()
