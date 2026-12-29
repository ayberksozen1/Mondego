"""Night navigation signals on harbor towers and floating markers."""

import math

from panda3d.core import (
    ColorBlendAttrib,
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
    PerspectiveLens,
    Point3,
    Spotlight,
    TransparencyAttrib,
)

from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.lighthouse_finishes import build_lighthouse_finishes
from yard_sim.scene.lighting import _ShiftLighting, night_lamp_gain
from yard_sim.scene.wake import _WaveWake


class MarineNavigationLights:
    """Animate small emissive lamps without adding per-frame scene lights."""

    def __init__(self, harbor):
        self.harbor = harbor
        self.towers = []
        self.buoys = []
        self.gain = 0.0
        self.visual_style = None
        self.water_light = harbor.scene_root_node.attachNewNode('Sweeping lighthouse light on water')
        self.water_light.setAttrib(
            ColorBlendAttrib.make(ColorBlendAttrib.MAdd, ColorBlendAttrib.OIncomingAlpha, ColorBlendAttrib.OOne)
        )
        self.wave = _WaveWake(self.water_light, harbor.shader_water_enabled)

    @staticmethod
    def _beam(parent, height):
        """A tapered shaft joins the lens to its visible footprint on the sea."""
        stations = (
            (0.0, 0.04, 0.0, 0.11),
            (8.0, 1.05, -0.22 * height, 0.085),
            (19.0, 2.45, -0.67 * height, 0.055),
            (30.0, 3.9, -height + 0.05, 0.0),
        )
        data = GeomVertexData('Lighthouse beam', GeomVertexFormat.getV3c4(), Geom.UHStatic)
        vertices = GeomVertexWriter(data, 'vertex')
        colors = GeomVertexWriter(data, 'color')
        triangles = GeomTriangles(Geom.UHStatic)
        for x, width, z, alpha in stations:
            for across, strength in ((-1.0, 0.22), (0.0, 1.0), (1.0, 0.22)):
                vertices.addData3f(x, width * across, z)
                colors.addData4f(1.0, 0.91, 0.70, alpha * strength)
        for row in range(len(stations) - 1):
            for column in range(2):
                a = row * 3 + column
                triangles.addVertices(a, a + 3, a + 1)
                triangles.addVertices(a + 1, a + 3, a + 4)
        geom = Geom(data)
        geom.addPrimitive(triangles)
        node = GeomNode('Tapered lighthouse beam')
        node.addGeom(geom)
        beam = parent.attachNewNode(node)
        beam.setTwoSided(True)
        beam.setLightOff(1)
        beam.setTransparency(TransparencyAttrib.MAlpha)
        beam.setDepthWrite(False)
        return beam

    def lighthouse(self, parent, position, *, phase=0.0, receivers=()):
        finishes = build_lighthouse_finishes(parent, position)
        x, y, top = position
        large = top > 6.0
        low, high, radius = (6.40, 7.54, 0.76) if large else (4.29, 4.80, 0.43)
        height = (low + high) / 2.0
        glazing = _HarborMesh()
        glazing.add_tube((x, y, low), (x, y, high), radius, '94B8C0', 16)
        glass = glazing.attach_mesh(parent, 'Transparent lantern glass')
        glass.setTransparency(TransparencyAttrib.MAlpha)
        glass.setAlphaScale(0.13)
        glass.setDepthWrite(False)
        frame = _HarborMesh()
        for z in (low, high):
            frame.add_tube((x, y, z - 0.025), (x, y, z + 0.025), radius + 0.02, '536A72', 16)
        frame.attach_mesh(parent, 'Lantern frame')
        pivot = parent.attachNewNode('Rotating harbor beacon')
        pivot.setPos(x, y, height)
        size = 0.40 if large else 0.19
        reflector = _HarborMesh()
        reflector.add_tube((-0.18, 0.0, 0.0), (0.08, 0.0, 0.0), size * 0.65, 'A59067', 16, size)
        reflector.add_tube((0.0, 0.0, -size), (0.0, 0.0, -size - 0.12), 0.055, '576977', 8)
        reflector.attach_mesh(pivot, 'Rotating reflector and spindle')
        lamp = _HarborMesh()
        lamp.add_tube((0.085, 0.0, 0.0), (0.12, 0.0, 0.0), size * 0.87, 'FFF2C6', 20)
        lamp.add_tube((0.12, 0.0, 0.0), (0.15, 0.0, 0.0), size * 0.45, 'FFFFFF', 16)
        lens = lamp.attach_mesh(pivot, 'Lighthouse lens')
        lens.setLightOff(1)
        halo = _ShiftLighting._pool(pivot, 0.0, 0.0, 0.04, radius * 1.25, radius * 1.25, color=(1.0, 0.89, 0.61))
        beam = self._beam(pivot, height)
        light = Spotlight('Lighthouse shore light')
        light.setLens(PerspectiveLens())
        light.getLens().setFov(28.0)
        light.getLens().setNearFar(0.2, 55.0)
        light.setExponent(10.0)
        light.setAttenuation((1.0, 0.012, 0.0015))
        light.setSpecularColor((0.0, 0.0, 0.0, 1.0))
        shore_light = pivot.attachNewNode(light)
        shore_light.lookAt(pivot, Point3(24.0, 0.0, -height + 0.12))
        # A feathered footprint follows the sea surface and turns with the lens.
        # The two overlapping patches fade with distance instead of drawing a
        # hard triangular decal across the water.
        water = self.water_light.attachNewNode('Moving sea illumination')
        water.setPos(position[0], position[1], 0.0)
        near = _ShiftLighting._pool(water, 18.0, 0.0, 0.025, 8.0, 2.5, color=(1.0, 0.89, 0.64))
        far = _ShiftLighting._pool(water, 27.0, 0.0, 0.027, 12.0, 3.7, color=(0.78, 0.76, 0.64))
        self.wave.attach(near)
        self.wave.attach(far)
        for node in (lens, halo, beam):
            node.hide()
        water.hide()
        self.towers.append(
            dict(
                pivot=pivot,
                lens=lens,
                halo=halo,
                beam=beam,
                water=water,
                near=near,
                far=far,
                source=parent,
                finishes=finishes,
                shore_light=shore_light,
                receivers=receivers,
                shore_active=False,
                phase=phase,
            )
        )

    # Lateral lights flash once every 3.8 s for 0.62 s, starting with the glare at full strength.
    BUOY_PERIOD = 3.8
    BUOY_FLASH = 0.62
    BUOY_LAMP_Z = 1.46

    @staticmethod
    def _glare(parent, z, radius, color):
        """A camera-facing disc, so the flash reads as a point of light from any view."""
        rings = ((0.0, 1.0), (0.14, 0.92), (0.36, 0.52), (0.66, 0.17), (1.0, 0.0))
        sides = 24
        data = GeomVertexData('Buoy glare', GeomVertexFormat.getV3c4(), Geom.UHStatic)
        vertices, colors = GeomVertexWriter(data, 'vertex'), GeomVertexWriter(data, 'color')
        triangles = GeomTriangles(Geom.UHStatic)
        for ring, (fraction, alpha) in enumerate(rings):
            for side in range(sides):
                angle = math.tau * side / sides
                vertices.addData3f(radius * fraction * math.cos(angle), 0.0, radius * fraction * math.sin(angle))
                colors.addData4f(*color, alpha)
                if ring:
                    a, b = (ring - 1) * sides + side, (ring - 1) * sides + (side + 1) % sides
                    triangles.addVertices(a, b, a + sides)
                    triangles.addVertices(b, b + sides, a + sides)
        geom = Geom(data)
        geom.addPrimitive(triangles)
        node = GeomNode('Buoy light glare')
        node.addGeom(geom)
        glare = parent.attachNewNode(node)
        glare.setZ(z)
        glare.setBillboardPointEye()
        glare.setTwoSided(True)
        return glare

    def buoy(self, parent, color):
        red = int(color[:2], 16)
        green = int(color[2:4], 16)
        green_marker = green > red * 1.08
        tint = '8FF3BD' if green_marker else 'FF8C79'
        light = (0.30, 1.0, 0.52) if green_marker else (1.0, 0.24, 0.16)
        lamp = _HarborMesh()
        lamp.add_tube((0.0, 0.0, 1.36), (0.0, 0.0, 1.55), 0.19, tint, 10, 0.13)
        lens = lamp.attach_mesh(parent, 'Flashing navigation light')
        lens.setLightOff(1)
        # The glare and its reflection share one node so they flash together.
        flash = parent.attachNewNode('Navigation light flash')
        flash.setLightOff(1)
        flash.setTransparency(TransparencyAttrib.MAlpha)
        flash.setAttrib(
            ColorBlendAttrib.make(ColorBlendAttrib.MAdd, ColorBlendAttrib.OIncomingAlpha, ColorBlendAttrib.OOne)
        )
        flash.setDepthWrite(False)
        self._glare(flash, self.BUOY_LAMP_Z, 1.5, light)
        # Keep the reflection flat on the sea while the buoy rolls.
        water = _ShiftLighting._pool(flash, 0.0, 0.0, 0.1, 2.6, 2.6, color=light)
        water.show()
        water.setCompass()
        lens.hide()
        flash.hide()
        self.buoys.append((lens, flash, len(self.buoys) * 0.83))

    def update(self, t, sun, style=0):
        self.gain = night_lamp_gain(sun)
        if style != self.visual_style:
            for tower in self.towers:
                for level, finish in enumerate(tower['finishes'], 1):
                    finish.show() if level <= style else finish.hide()
            self.visual_style = style
        night = self.gain > 0.05
        if night:
            self.wave.sync(t, self.harbor.marine_surface)
        for tower in self.towers:
            bearing = (t * 29.0 + tower['phase'] * 75.0) % 360.0
            pivot, water = tower['pivot'], tower['water']
            pivot.setH(bearing)
            root = self.harbor.scene_root_node
            anchor = pivot.getPos(root)
            water.setPos(anchor.x, anchor.y, self.harbor.tide_offset)
            water.setH(pivot.getH(root))
            active = night and not tower['source'].isHidden()
            if active != tower['shore_active']:
                for receiver in tower['receivers']:
                    if active:
                        receiver.setLight(tower['shore_light'])
                    else:
                        receiver.clearLight(tower['shore_light'])
                tower['shore_active'] = active
            if active:
                tower['shore_light'].node().setColor((0.95 * self.gain, 0.78 * self.gain, 0.48 * self.gain, 1.0))
            tower['lens'].show() if active else tower['lens'].hide()
            tower['halo'].show() if active else tower['halo'].hide()
            if active:
                tower['lens'].setColorScale(self.gain, self.gain, self.gain, 1.0)
                tower['halo'].setColorScale(1.0, 1.0, 1.0, self.gain)
            tower['beam'].show() if active else tower['beam'].hide()
            water.show() if active else water.hide()
            if active:
                tower['beam'].setAlphaScale(self.gain)
                tower['near'].setAlphaScale(0.38 * self.gain)
                tower['far'].setAlphaScale(0.23 * self.gain)
                tower['near'].show()
                tower['far'].show()
        for lens, halo, phase in self.buoys:
            since = (t + phase) % self.BUOY_PERIOD
            flash = night and since < self.BUOY_FLASH
            lens.show() if flash else lens.hide()
            halo.show() if flash else halo.hide()
            if flash:
                # A short tail keeps the light from popping off between frames.
                fade = 1.0 - 0.45 * max(0.0, (since - self.BUOY_FLASH * 0.6) / (self.BUOY_FLASH * 0.4))
                halo.setColorScale(1.0, 1.0, 1.0, self.gain * fade)
