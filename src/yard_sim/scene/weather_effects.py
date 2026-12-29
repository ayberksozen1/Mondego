"""Animated rain, wind gusts, snowfall and waterspouts over the shipyard."""

import math
import random

from panda3d.core import (
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
    Shader,
    TransparencyAttrib,
)

from yard_sim.coastal_climate import PORT_SNOW_TYPES
from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.motion_math import ease_motion
from yard_sim.scene.wake import _WaveWake

# Flake layers, settled cover, and falling speed. Extra layers are built on first use.
_SNOW_VISUALS = {
    '': (0, 0.0, 1.0),
    'snow': (9, 0.07, 1.0),
    'moderate_snow': (16, 0.43, 1.35),
    'very_heavy_snow': (27, 0.92, 1.85),
}


class HarborWeatherEffects:
    """Own the weather meshes and their frame-to-frame visual state."""

    def __init__(self, scene_root, water_shader_node, shore_ground_height, waterline=None):
        self.scene_root_node = scene_root
        self.waterline = scene_root if waterline is None else waterline
        self.water_shader_node = water_shader_node
        self.previous_weather = None
        self._build_rain()
        self._build_snow(shore_ground_height)

    def update(self, game, t, dt, surface=None):
        """Apply the current weather and advance visible effects once per frame."""
        climate = game.climate_on()
        storm = game.weather == 'storm'
        flakes_only = climate.snow_kind in PORT_SNOW_TYPES
        heavy = climate.sky == 'heavy_rain' and not flakes_only
        raining = climate.sky in ('light_rain', 'heavy_rain') and not flakes_only
        windy = storm or game.weather == 'strong_winds'
        self._update_waterspout(game, t, surface)
        state = (raining, heavy, windy, storm)
        if self.previous_weather != state:
            self.rain_effect.show() if raining else self.rain_effect.hide()
            self.wet_quay.show() if raining else self.wet_quay.hide()
            self.wet_quay.setColorScale(1.0, 1.0, 1.0, 0.75 if heavy else 0.48)
            if self.water_shader_node is None:
                self.rain_effect.setColorScale(1.0, 1.0, 1.0, 1.0 if heavy else 0.60)
            self.wind_gust_effect.show() if windy else self.wind_gust_effect.hide()
            if self.water_shader_node is not None:
                self.water_shader_node.setShaderInput('rain', float(raining))
                self.water_shader_node.setShaderInput('high_wind', float(windy))
                self.water_shader_node.setShaderInput('storm', float(storm))
                self.rain_effect.setShaderInput('storm', float(windy))
                self.rain_effect.setShaderInput('heavy_rain', float(heavy))
                self.wind_gust_effect.setShaderInput('storm', float(storm))
            self.previous_weather = state
        if self.water_shader_node is not None:
            if raining:
                self.rain_effect.setShaderInput('elapsed_time', t)
            if windy:
                self.wind_gust_effect.setShaderInput('elapsed_time', t)
        else:
            if raining:
                stride = 3.1 if storm else 1.9
                self.rain_effect.setPos((t * stride) % 2.5, 0.0, -(t * 7.0) % 2.1)
            if windy:
                self.wind_gust_effect.setX((t * (13.0 if storm else 8.6)) % 8.2 - 4.1)
        self._update_snow(game, t, dt, climate.snow_kind)

    def _build_rain(self):
        "The shader moves particles in two static batches without creating scene nodes each frame."
        self.wet_quay = self._wet_quay_patches()
        self.rain_effect = self._build_weather_particles(True)
        self.wind_gust_effect = self._build_weather_particles(False)
        if self.water_shader_node is not None:
            shader = Shader.make(
                Shader.SL_GLSL,
                """
                #version 120
                uniform mat4 p3d_ModelViewProjectionMatrix;
                uniform float elapsed_time;
                uniform float rain_enabled;
                uniform float storm;
                uniform float heavy_rain;
                attribute vec4 p3d_Vertex;
                attribute vec4 p3d_Color;
                attribute vec2 p3d_MultiTexCoord0;
                varying vec4 particle_color;
                void main() {
                    vec4 position = p3d_Vertex;
                    float initial_offset = p3d_MultiTexCoord0.x;
                    float variation = p3d_MultiTexCoord0.y;
                    float alpha;
                    if (rain_enabled > .5) {
                        float height = mod(initial_offset - elapsed_time * (17.0 + variation * 7.0 + 12.0*storm), 42.0);
                        float fall_offset = height - initial_offset;
                        position.z += fall_offset;
                        float drift = .16 + .42*storm;
                        position.x -= fall_offset * drift;
                        position.x -= (p3d_Vertex.z - initial_offset) * (drift - .20);
                        position.y += fall_offset * .045;
                        alpha = smoothstep(.15, 2.10, height) * (1.0 - smoothstep(37.5, 42.0, height));
                        alpha *= 1.0 - (1.0 - heavy_rain) * step(.39, variation);
                    } else {
                        float x = mod(initial_offset + 91.0 + elapsed_time * (13.0 + variation * 12.0 + storm*9.), 182.0) - 91.0;
                        position.x += x - initial_offset;
                        position.y += .34 * sin(elapsed_time * 2.2 + variation * 9.1);
                        position.z += (.09 + .16 * storm) * sin(elapsed_time * 2.8 + variation * 18.0);
                        float gust = sin(elapsed_time * 2.1 + variation * 13.9);
                        alpha = .35 + .65 * gust * gust;
                        alpha *= smoothstep(-91.0, -74.0, x) * (1.0 - smoothstep(74.0, 91.0, x));
                    }
                    particle_color = vec4(p3d_Color.rgb, p3d_Color.a * min(1., alpha * (1.+.62*storm)));
                    gl_Position = p3d_ModelViewProjectionMatrix * position;
                }
                """.strip(),
                """
                #version 120
                varying vec4 particle_color;
                void main() {
                    gl_FragColor = particle_color;
                }
                """.strip(),
            )
            for node, rain in ((self.rain_effect, 1.0), (self.wind_gust_effect, 0.0)):
                node.setShader(shader)
                node.setShaderInput('elapsed_time', 0.0)
                node.setShaderInput('rain_enabled', rain)
                node.setShaderInput('storm', 0.0)
                node.setShaderInput('heavy_rain', 0.0)

    def _build_snow(self, ground):
        """Sparse maritime flakes and thin cover on existing roofs and verges."""
        self.snowfall = self.scene_root_node.attachNewNode('Coastal snowfall')
        self.snowfall.hide()
        self.snow_flakes = []
        self._snow_rng = random.Random(30823)
        self._ensure_snow_layers(_SNOW_VISUALS['snow'][0])
        grass, roof = _HarborMesh(), _HarborMesh()
        verges = (
            (-48.5, 59.5, 5.5, 1.78),
            (-29.6, 58.8, 5.2, 1.25),
            (-11.3, 60.5, 6.1, 2.14),
            (8.4, 59.7, 4.6, 2.12),
            (32.1, 61.5, 4.3, 1.84),
            (53.0, 58.9, 6.8, 1.41),
            (65.2, 63.0, 7.4, 2.21),
            (-63.0, 65.0, 4.4, 2.42),
            (-59.0, 35.9, 1.68, 1.52),
            (-44.1, 35.8, 1.75, 1.13),
            (18.08, 36.95, 1.21, 0.73),
            (24.09, 46.84, 1.17, 0.38),
        )
        for patch, (x, y, w, d) in enumerate(verges):
            self._snow_patch(grass, x, y, w, d, lambda _y: ground + 0.035, patch)

        # Use the original workshop roof slopes. The new layer follows the
        # existing meshes and stays clear of vents, gutters and the working deck.
        for x, y, depth, height, strips in (
            (
                -17.0,
                15.0,
                10.0,
                5.0,
                (
                    (-5.45, -1.50, 1.55, 0.71),
                    (-5.77, 1.70, 1.96, 0.57),
                    (5.16, -2.13, 1.65, 0.83),
                    (5.62, 1.95, 1.46, 0.59),
                ),
            ),
            (
                4.0,
                19.1,
                9.5,
                5.4,
                (
                    (-5.95, -2.46, 1.03, 0.76),
                    (-6.15, 1.94, 1.07, 0.65),
                    (4.84, -2.44, 2.13, 0.99),
                    (4.87, 2.39, 2.0, 0.79),
                ),
            ),
        ):

            def elevation(yy):
                return 1.67 + height + 0.05 + 1.31 * (1.0 - abs(yy - y) / (depth * 0.5 + 0.30)) + 0.027

            for n, (dx, dy, w, d) in enumerate(strips):
                self._snow_patch(roof, x + dx, y + dy, w, d, elevation, n + 3)
        self.snow_ground = grass.attach_mesh(self.scene_root_node, 'Thin snow on the sheltered grass')
        self.snow_roofs = roof.attach_mesh(self.scene_root_node, 'Settling snow on workshop roofs')
        for patch in (self.snow_ground, self.snow_roofs):
            patch.setTransparency(TransparencyAttrib.MAlpha)
            patch.setDepthWrite(False)
            patch.hide()
        self.snow_cover_amount = 0.0
        self.snow_cover_game = None
        self.visible_snow_cover = 0.0
        self.snowfall_kind = ''

    def _ensure_snow_layers(self, count):
        rng = self._snow_rng
        for layer in range(len(self.snow_flakes), count):
            # Keep fine trace snow; larger clusters in dense snowfall read at the full-yard zoom.
            flake_scale = 1.0 if layer < 9 else 1.45 if layer < 16 else 1.8
            mesh = _HarborMesh()
            for _ in range(76):
                x, y, z = rng.uniform(-77.0, 81.0), rng.uniform(-32.0, 72.0), rng.uniform(-0.84, 0.89)
                radius = rng.uniform(0.045, 0.095) * flake_scale
                color = rng.choice(('ECF1E8', 'DCE9E6', 'F2F1E3'))
                mesh.face(((x - radius, y, z), (x, y, z - radius), (x + radius, y, z), (x, y, z + radius)), color)
                mesh.face(((x, y - radius, z), (x, y, z - radius), (x, y + radius, z), (x, y, z + radius)), color)
            batch = mesh.attach_mesh(self.snowfall, 'Drifting coastal snowflakes')
            batch.setTwoSided(True)
            batch.setLightOff(1)
            batch.setTransparency(TransparencyAttrib.MAlpha)
            batch.setDepthWrite(False)
            self.snow_flakes.append(batch)

    @staticmethod
    def _snow_patch(mesh, x, y, width, depth, elevation, seed):
        for level, (size, shade) in enumerate(((1.0, 'B9CEC7'), (0.83, 'D9E5DE'), (0.61, 'E6EEE6'))):
            border = []
            for mark in range(13):
                angle = math.tau * mark / 13.0
                uneven = 1.0 + 0.13 * math.sin(3.0 * angle + seed) + 0.08 * math.cos(5.0 * angle + seed * 0.7)
                xx = x + math.cos(angle) * width * size * uneven
                yy = y + math.sin(angle) * depth * size * uneven
                border.append((xx, yy, elevation(yy) + level * 0.003))
            mesh.face(border, shade)

    def _update_snow(self, game, t, dt, kind):
        if game is not self.snow_cover_game:
            self.snow_cover_game = game
            self.snow_cover_amount = 0.0
        # The seasonal records hold only a trace of snow; a yard without seasonal weather shows a full cover.
        layers, target, fall_speed = _SNOW_VISUALS[kind]
        if kind == 'snow' and not game.SEASONAL_WEATHER_ENABLED:
            target = 1.0
        rate = 0.145 * fall_speed if kind else 0.25 if game.weather in ('light_rain', 'heavy_rain') else 0.08
        if abs(self.snow_cover_amount - target) > 0.002:
            self.snow_cover_amount += (target - self.snow_cover_amount) * (-math.expm1(-dt * rate))
        else:
            self.snow_cover_amount = target
        snow = round(self.snow_cover_amount, 3)
        if snow != self.visible_snow_cover:
            self.visible_snow_cover = snow
            for node, opacity in ((self.snow_ground, snow * 0.88), (self.snow_roofs, snow * 0.98)):
                if opacity > 0.024:
                    node.show()
                    node.setAlphaScale(opacity)
                else:
                    node.hide()
        if kind != self.snowfall_kind:
            self.snowfall_kind = kind
            self._ensure_snow_layers(layers)
            self.snowfall.show() if kind else self.snowfall.hide()
            for i, batch in enumerate(self.snow_flakes):
                batch.show() if i < layers else batch.hide()
        if kind:
            for i in range(layers):
                batch = self.snow_flakes[i]
                depth = (i * 3.39 - t * fall_speed * (1.07 + 0.113 * (i % 4))) % 31.0
                drift = t * (0.49 + 0.032 * (i % 3)) + i * 1.64
                batch.setPos(
                    0.48 * math.sin(drift) + 0.18 * math.sin(drift * 2.7),
                    0.37 * math.cos(drift * 0.72 + i),
                    2.31 + depth,
                )
                batch.setAlphaScale(0.83 * ease_motion(depth, 0.0, 2.4) * (1.0 - ease_motion(depth, 27.0, 31.0)))

    def _wet_quay_patches(self):
        mesh = _HarborMesh()
        shapes = (
            (-27.3, 4.4, 2.5, 0.76),
            (-12.0, 5.8, 2.6, 1.04),
            (2.1, 4.1, 2.36, 0.62),
            (13.6, 5.5, 2.9, 0.66),
            (25.5, 4.7, 2.7, 0.73),
            (28.2, 13.1, 1.9, 1.08),
            (-30.0, 18.8, 1.42, 0.80),
            (27.8, 26.8, 2.18, 0.81),
        )
        for index, (cx, cy, width, depth) in enumerate(shapes):
            edge = []
            for i in range(13):
                u = math.tau * i / 13
                radius = 1.0 + 0.17 * math.sin(4 * u + index) + 0.09 * math.cos(7 * u)
                edge.append((cx + math.cos(u) * width * radius, cy + math.sin(u) * depth * radius, 1.687))
            mesh.face(edge, '4E7080')
            # Narrow diffuse highlights along the water film, below the painted traffic lanes.
            for fraction, width_scale, color in ((-0.17, 0.77, '708C95'), (0.38, 0.55, '91A8AF')):
                half = width * width_scale
                y = cy + fraction * depth
                mesh.face(
                    [
                        (cx - half, y - 0.027, 1.690),
                        (cx + half * 0.84, y - 0.029, 1.690),
                        (cx + half, y + 0.027, 1.690),
                        (cx - half * 0.62, y + 0.038, 1.690),
                    ],
                    color,
                )
        node = mesh.attach_mesh(self.scene_root_node, 'Wet quay')
        node.setLightOff(1)
        node.setTransparency(TransparencyAttrib.MAlpha)
        node.setDepthWrite(False)
        node.hide()
        return node

    def _build_weather_particles(self, rain_effect):
        name = 'Rain over the shipyard' if rain_effect else 'Gusts and sea spray'
        data = GeomVertexData(name, GeomVertexFormat.getV3c4t2(), Geom.UHStatic)
        vertex = GeomVertexWriter(data, 'vertex')
        color_value = GeomVertexWriter(data, 'color')
        origin = GeomVertexWriter(data, 'texcoord')
        mesh_triangles = GeomTriangles(Geom.UHStatic)
        rng = random.Random(5087 if rain_effect else 4528)
        quantity = 1320 if rain_effect else 224
        for i in range(quantity):
            phase = rng.random()
            if rain_effect:
                x, y, z = rng.uniform(-79, 77), rng.uniform(-68, 54), rng.uniform(0, 42)
                width, height = rng.uniform(0.045, 0.102), rng.uniform(0.55, 1.62)
                top_x_coordinate, top_y_coordinate = x - height * 0.20, y + height * 0.045
                points = (
                    (x - width, y, z),
                    (x + width * 0.5, y, z),
                    (top_x_coordinate + width * 0.34, top_y_coordinate, z + height),
                    (top_x_coordinate - width * 0.22, top_y_coordinate, z + height),
                )
                light = phase < 0.39
                rgb = (0.81, 0.91, 0.96) if light else (0.75, 0.87, 0.96)
                layer_opacity = (0.50, 0.41, 0.13, 0.08)
                if self.water_shader_node is None and not light:
                    # Fixed pipeline still gets visibly distinct rain without animating hundreds of nodes.
                    layer_opacity = tuple(alpha * 0.27 for alpha in layer_opacity)
                origin_axis = z
            else:
                x = rng.uniform(-91, 91)
                if i % 5 == 0:
                    y, z = rng.uniform(-6.5, 15.0), rng.uniform(1.78, 3.2)
                else:
                    y, z = rng.uniform(-76, -1.6), rng.uniform(0.15, 0.87)
                width, long_variant = rng.uniform(0.062, 0.18), rng.uniform(0.72, 2.85)
                points = (
                    (x - long_variant, y, z),
                    (x, y - width, z - 0.08),
                    (x + long_variant * 0.74, y + width * 0.12, z - 0.13),
                    (x, y + width, z + 0.08),
                )
                rgb, layer_opacity, origin_axis = (0.83, 0.96, 0.96), (0.015, 0.42, 0.27, 0.39), x
            for anchor_point, alpha_channel in zip(points, layer_opacity):
                vertex.addData3(*anchor_point)
                color_value.addData4(*rgb, alpha_channel)
                origin.addData2(origin_axis, phase)
            start = i * 4
            mesh_triangles.addVertices(start, start + 1, start + 2)
            mesh_triangles.addVertices(start, start + 2, start + 3)
        geom = Geom(data)
        geom.addPrimitive(mesh_triangles)
        node = GeomNode(name)
        node.addGeom(geom)
        evaluated_effect = self.scene_root_node.attachNewNode(node)
        evaluated_effect.setLightOff(1)
        evaluated_effect.setTwoSided(True)
        evaluated_effect.setTransparency(TransparencyAttrib.MAlpha)
        evaluated_effect.setDepthWrite(False)
        evaluated_effect.hide()
        return evaluated_effect

    def _build_waterspout(self):
        root = self.waterline.attachNewNode('Waterspout')
        self.waterspout = root
        self.waterspout_column = root.attachNewNode('Leaning column')

        def rim(u, angle, stretch=1.0):
            drift = math.sin(1.3 * math.pi * u) * math.sin(math.pi * u)
            radius = stretch * (0.50 + 0.48 * u**0.45 + 5.0 * u**2.12)
            radius *= 1.0 + 0.12 * math.sin(3 * angle + 6 * u) + 0.07 * math.sin(5 * angle - 8 * u)
            return (
                radius * math.cos(angle) + 0.86 * u * u - 0.52 * drift,
                radius * math.sin(angle) - 0.52 * u * u + 0.15 * drift,
                0.12 + 28.6 * u,
            )

        volume_value = _HarborMesh()
        colors = ('647A85', '788E98', '8AA0A8', '6B828D', '9EAFB6')
        for layer in range(21):
            a, b = layer / 21, (layer + 1) / 21
            for k in range(26):
                p, q = k * math.tau / 26, (k + 1) * math.tau / 26
                volume_value.face((rim(a, p), rim(a, q), rim(b, q), rim(b, p)), colors[(k + layer // 3) % len(colors)])
        core = volume_value.attach_mesh(self.waterspout_column, 'Waterspout funnel')
        core.setLightOff(1)
        core.setTransparency(TransparencyAttrib.MAlpha)
        core.setDepthWrite(False)
        core.setColorScale(1.0, 1.0, 1.0, 0.66)
        self.waterspout_core = core

        curves = []
        for group, color in enumerate(('AFCAD0', 'D7E1E2')):
            mesh = _HarborMesh()
            for spiral in range(3):
                for segment in range(58):
                    a, b = segment / 58, (segment + 1) / 58
                    phase = spiral / 3 + group * 0.15
                    p, q = math.tau * (2.7 * a + phase), math.tau * (2.7 * b + phase)
                    width = (0.78 + 0.32 * math.sin(13 * a + spiral)) * (1.0 + 0.30 * a)
                    stretch = 1.10 + group * 0.075
                    if (10 * segment + 7 * spiral + group) % 43 != 0:
                        mesh.face(
                            (
                                rim(a, p, stretch),
                                rim(b, q, stretch),
                                rim(b, q + width, stretch),
                                rim(a, p + width, stretch),
                            ),
                            color,
                        )
            band = mesh.attach_mesh(self.waterspout_column, 'Rotating spray and mist')
            band.setTwoSided(True)
            band.setLightOff(1)
            band.setTransparency(TransparencyAttrib.MAlpha)
            band.setDepthWrite(False)
            band.setColorScale(1.0, 1.0, 1.0, 0.57 if group == 0 else 0.43)
            curves.append(band)

        foam, plume = _HarborMesh(), _HarborMesh()
        rng = random.Random(21087)
        for ring in range(6):
            radius = 0.91 + ring * 0.91
            for step in range(28):
                if rng.random() < ring * 0.085 + 0.08:
                    continue
                a, b = step * math.tau / 28, (step + 1) * math.tau / 28
                air_reading = radius + 0.27 * math.sin(step * 1.65 + ring)
                br = radius + 0.27 * math.sin((step + 1) * 1.65 + ring)
                width = rng.uniform(0.22, 0.56)
                foam.face(
                    (
                        (air_reading * math.cos(a), air_reading * math.sin(a), 0.09),
                        ((air_reading + width) * math.cos(a), (air_reading + width) * math.sin(a), 0.13),
                        ((br + width) * math.cos(b), (br + width) * math.sin(b), 0.13),
                        (br * math.cos(b), br * math.sin(b), 0.09),
                    ),
                    'DAEBE7' if ring < 3 else '8FBEC3',
                )
        for _ in range(112):
            angle = rng.uniform(0.0, math.tau)
            z = rng.uniform(0.22, 7.8) ** 1.1
            distance = rng.uniform(0.1, 1.0) * (5.2 - 0.37 * z)
            x, y = math.cos(angle) * distance, math.sin(angle) * distance
            drift = rng.uniform(0.16, 0.80)
            length = rng.uniform(0.30, 1.05)
            plume.face(
                (
                    (x - 0.14, y - 0.10, z),
                    (x + 0.20, y + 0.06, z + 0.05),
                    (x + drift, y - 0.45 * drift, z + length),
                    (x + drift - 0.07, y - 0.57 * drift, z + length),
                ),
                rng.choice(('C4E0E0', 'E1EEEB', '9CC8CD')),
            )
        self.waterspout_spray = foam.attach_mesh(root, 'Waterspout foam')
        self.waterspout_spray.setLightOff(1)
        self.waterspout_spray.setTwoSided(True)
        self.foam_waves = _WaveWake(root, self.water_shader_node is not None)
        self.foam_waves.attach(self.waterspout_spray)
        self.waterspout_mist = plume.attach_mesh(self.waterspout_column, 'Airborne spray')
        self.waterspout_mist.setLightOff(1)
        self.waterspout_mist.setTwoSided(True)
        self.waterspout_mist.setTransparency(TransparencyAttrib.MAlpha)
        self.waterspout_mist.setDepthWrite(False)
        self.waterspout_mist.setColorScale(1.0, 1.0, 1.0, 0.70)
        self.waterspout_bands = tuple(curves)

    def current_waterspout(self, game):
        state = game.waterspout_state
        if game.weather != 'storm' or not state or state['last_day'] != game.day:
            return None
        key = id(game), state['last_day'], game.event_serial
        if key != getattr(self, '_waterspout_day', None):
            self._waterspout_day = key
            self._waterspout_event = next(
                (row for row in reversed(game.yard_events) if row['day'] == game.day and row['kind'] == 'waterspout'),
                None,
            )
        return self._waterspout_event

    @staticmethod
    def waterspout_position(event, t):
        return (13.0 + (event['id'] % 7) * 0.7 + 1.7 * math.sin(t * 0.22), -42.0 + 1.26 * math.cos(t * 0.18), 0.0)

    def _update_waterspout(self, game, t, surface):
        event = self.current_waterspout(game)
        if event is None:
            if hasattr(self, 'waterspout'):
                self.waterspout.hide()
            return
        if not hasattr(self, 'waterspout'):
            self._build_waterspout()
        self.waterspout.show()
        self.waterspout.setPos(*self.waterspout_position(event, t))
        # Wind leans the airborne column. Foam stays on the animated sea below it.
        self.waterspout_column.setR(6.0 + 3.2 * math.sin(t * 0.58))
        self.waterspout_column.setP(3.0 + 2.6 * math.sin(t * 0.51))
        self.foam_waves.sync(t, surface)
        self.waterspout_core.setH((t * 38.0) % 360.0)
        for i, band in enumerate(self.waterspout_bands):
            band.setH((t * (65.0 + i * 15.0) + i * 22.0) % 360.0)
        self.waterspout_spray.setH((t * 104.0) % 360.0)
        radius = 1.0 + 0.14 * math.sin(t * 2.8)
        self.waterspout_spray.setScale(radius, radius, 1.0)
        self.waterspout_mist.setH((t * 121.0) % 360.0)
        self.waterspout_mist.setSz(0.88 + 0.20 * math.sin(t * 4.8))
