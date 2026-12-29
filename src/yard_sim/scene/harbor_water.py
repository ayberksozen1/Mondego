"""Harbour water surface, baked water, reflections and the tide on the water."""

import random

from panda3d.core import (
    Shader,
)

from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.water import _MarineSurface


class _HarborWater:
    """Build the harbour water and keep it in step with the tide and the weather."""

    @staticmethod
    def _clip_water_polygon(points, axis, boundary, upper):
        """Clip a flat water face at one edge of the dry dock."""
        result = []
        previous = points[-1]
        before = (previous[axis] <= boundary) if upper else (previous[axis] >= boundary)
        for point in points:
            inside = (point[axis] <= boundary) if upper else (point[axis] >= boundary)
            if inside != before:
                d = (boundary - previous[axis]) / (point[axis] - previous[axis])
                crossing = tuple(a + d * (b - a) for a, b in zip(previous, point))
                if not result or result[-1] != crossing:
                    result.append(crossing)
            if inside and (not result or result[-1] != point):
                result.append(point)
            previous, before = point, inside
        if len(result) > 1 and result[0] == result[-1]:
            result.pop()
        return result if len(result) >= 3 else ()

    def _build_harbor_surface(self):
        self.shader_water_enabled = self.app.win.getGsg().getSupportsGlsl()
        self.marine_surface = None
        self._marine_signature = None
        self.drydock_sea = []
        self.water_streaks = []
        self.water_reading = self.waterline_frame.attachNewNode('Harbor water')
        self.water_reading.setLightOff(1)
        mesh = _HarborMesh()
        # Subdivide the visible sea for broad offshore swell. Displacement fades
        # to zero before the grid meets the surrounding flat water.
        level = self.SEA_SURFACE_Z

        def tile(x0, y0, x1, y1):
            mesh.face([(x0, y0, level), (x1, y0, level), (x1, y1, level), (x0, y1, level)], '226682')

        if self.shader_water_enabled:
            x0, x1, y0, y1 = -195, 195, -192, 39
            for x in range(x0, x1, 3):
                for y in range(y0, y1, 3):
                    tile(x, y, x + 3, y + 3)
        else:
            x0, x1, y0, y1 = -120, 120, -144, 64
            self._build_baked_water(mesh, x0, x1, y0, y1)
        # Both graphics paths meet the same level sea at the grid boundary.
        tile(-600.0, -600.0, 600.0, y0)
        tile(-600.0, y0, x0, y1)
        tile(x1, y0, 600.0, y1)
        tile(-600.0, y1, 600.0, 600.0)
        self._split_drydock_water(mesh, self.water_reading, 'Sea surface')

    def _build_baked_water(self, mesh, x0, x1, y0, y1):
        """Keep shallows and moving highlights on the fixed-function path."""
        grid = random.Random(18596)
        level = self.SEA_SURFACE_Z
        for x in range(x0, x1, 8):
            for y in range(y0, y1, 8):
                distance = max(0.0, -62.0 - x, x - 33.5)
                shore = 2.0 + 27.0 * min(1.0, distance / 45.0)
                shallow = max(0.0, min(1.0, (y + 29.0 - shore) / 28.0))
                tint = 0.98 + 0.04 * grid.random()
                color = tuple(
                    channel * tint / 255
                    for channel in (32.0 + 13.0 * shallow, 101.0 + 43.0 * shallow, 129.0 + 23.0 * shallow)
                )
                mesh.face([(x, y, level), (x + 8, y, level), (x + 8, y + 8, level), (x, y + 8, level)], color)
        for layer in range(2):
            glints = _HarborMesh()
            for _ in range(105):
                x, y = grid.uniform(-100, 102), grid.uniform(-89, 36)
                length = grid.uniform(0.36, 1.36)
                z = 0.026 + 0.005 * layer
                color = grid.choice(('499AA8', '529BA7', '60A2AC', '3B899E'))
                glints.face(
                    [
                        (x - length, y, z),
                        (x + 0.18 * length, y - 0.071, z),
                        (x + length, y + 0.12, z),
                        (x + 0.25 * length, y + 0.066, z),
                    ],
                    color,
                )
            node = self.waterline_frame.attachNewNode('Wave reflections')
            self._split_drydock_water(glints, node, 'Sea reflections', padding=0.60)
            node.setLightOff(1)
            self.water_streaks.append(node)

    def _build_water_reflections(self):
        "Animate ripples and reflections on GPUs that support GLSL."
        if not self.shader_water_enabled:
            return
        scene_mesh_vertex = (
            """
            #version 120
            uniform mat4 p3d_ModelViewProjectionMatrix;
            uniform mat4 p3d_ModelViewMatrix;
            attribute vec4 p3d_Vertex;
            varying vec2 sea_position;
            varying float sea_depth;
        """
            + _MarineSurface.VERTEX_ELEVATION_GLSL
            + """
            void main() {
                sea_position = p3d_Vertex.xy;
                vec4 point = p3d_Vertex;
                point.z += sea_elevation(point.xy);
                sea_depth = -(p3d_ModelViewMatrix * point).z;
                gl_Position = p3d_ModelViewProjectionMatrix * point;
            }
        """
        )
        fragment_part = """
            #version 120
            varying vec2 sea_position;
            varying float sea_depth;
            uniform vec3 atmosphere_color;
            uniform vec2 atmosphere_range;
            uniform float elapsed_time;
            uniform float rain;
            uniform float high_wind;
            uniform float storm;
            uniform vec4 wind_wave;
            uniform vec4 swell_wave;
            uniform vec2 sea_shelter;
            uniform float storm_light;
            uniform float dusk;
            uniform float twilight;
            uniform float pollution;
            uniform vec3 pollution_zones;
            uniform vec4 berth_pollution;
            uniform float tidal_flow;
            void main() {
                vec2 side_wind = vec2(-wind_wave.y, wind_wave.x);
                vec2 side_swell = vec2(-swell_wave.y, swell_wave.x);
                float wind_angle = dot(wind_wave.xy, sea_position) - wind_wave.z * elapsed_time;
                float swell_angle = dot(swell_wave.xy, sea_position) - swell_wave.z * elapsed_time;
                float curve = sin(dot(sea_position, side_swell) + elapsed_time*.34);
                float patches = sin(dot(sea_position,vec2(.26,.13)) - elapsed_time*.24)
                               * sin(dot(sea_position,vec2(-.18,.071)) + elapsed_time*.30);
                float basin = smoothstep(-55.,-33.,sea_position.x) * (1.-smoothstep(32.,58.,sea_position.x))
                            * smoothstep(-67.,-35.,sea_position.y);
                float shelter = mix(1., sea_shelter.x, basin);
                float wind_height = wind_wave.w * shelter;
                float swell_height = swell_wave.w * shelter;
                float swell = sin(swell_angle + .32*sin(dot(sea_position,side_swell)));
                float crest = sin(wind_angle + .49*sin(dot(sea_position,side_wind)*.66) + .24*swell + .56*patches);
                float crossing = sin(wind_angle*2.32 + dot(sea_position,side_wind)*.55 + .60*curve + .77*patches);
                float grain = sin(dot(sea_position,side_wind)*1.62 - .83*elapsed_time + 1.18*curve + 1.42*patches);

                float outside_yard = max(0., max(-62.-sea_position.x, sea_position.x-33.5));
                float coastline = 2. + 27.*smoothstep(0.,45.,outside_yard);
                float shallows = smoothstep(-27.,-2.,sea_position.y-coastline+1.8*curve);
                float haze = smoothstep(106.,282.,max(abs(sea_position.x),abs(sea_position.y)));
                vec3 water = mix(vec3(.108,.327,.443), vec3(.184,.541,.570), shallows);
                water = mix(water, vec3(.222,.425,.488), haze*.75);
                // Light and dark faces remain legible even when the camera looks straight down.
                float long_face = -.43*swell + .89*cos(swell_angle+.13*curve);
                float short_face = -.27*crest + .96*cos(wind_angle+.42*grain);
                water *= .99 + min(.19,.031+.061*swell_height)*long_face
                             + min(.22,.022+.076*wind_height)*short_face + .018*crossing;
                vec2 drift=vec2(tidal_flow*(2.2+.9*sin(elapsed_time*.13)),.6*cos(elapsed_time*.23));
                vec2 a=(sea_position-vec2(-46.,-4.)-drift)/vec2(13.,8.);
                vec2 b=(sea_position-vec2(-4.,-5.)-drift)/vec2(18.,8.);
                vec2 c=(sea_position-vec2(17.,-23.)-drift)/vec2(17.,9.);
                float local=max(pollution_zones.x*exp(-dot(a,a)),max(.50*pollution_zones.y*exp(-dot(b,b)),pollution_zones.z*exp(-dot(c,c))));
                vec4 berth_x=(vec4(sea_position.x-drift.x)-vec4(-20.,-7.,6.,19.))/5.1;
                float berth_y=(sea_position.y+5.-drift.y)/4.5;
                vec4 berth_exposure=berth_pollution*exp(-berth_x*berth_x-vec4(berth_y*berth_y));
                local=max(local,max(max(berth_exposure.x,berth_exposure.y),max(berth_exposure.z,berth_exposure.w)));
                float film=.73+.18*sin(sea_position.x*.22+sea_position.y*.20+1.3*curve+elapsed_time*.16);
                float turbidity=clamp(.78*pollution + film*local,0.,1.);
                water = mix(water, water*vec3(1.10,.66,.36)+vec3(.073,.032,0.), turbidity);
                float glint = smoothstep(.77,.997,crossing)
                             * smoothstep(.17,.86,.68*grain+.37*swell)
                             * (.33+.67*smoothstep(-.32,.97,crest)) * (1.-.51*haze);
                float quay = smoothstep(-34.,-32.,sea_position.x)*(1.-smoothstep(32.,34.,sea_position.x));
                float wash = 1.-smoothstep(.14,.86,abs(sea_position.y-1.46+.25*swell+.19*crest));
                float lace = wash*quay*smoothstep(.18,.79,.6*crossing+.4*grain);
                water += vec3(.139,.175,.177)*glint*(1.-rain*.68-high_wind*.22)*(1.-turbidity*.80);
                float finer = sin(dot(sea_position, vec2(1.68, 4.94)) + 1.1*elapsed_time + .6*crossing);
                water += vec3(.036,.061,.066) * smoothstep(.63,.97,finer)
                         * smoothstep(.02,.92,swell) * (1.-haze) * (1.-turbidity) * (1.-rain*.72);
                float backwash = 1.-smoothstep(.10,.66,abs(sea_position.y+.37+.42*swell));
                lace = max(lace, .58*quay*backwash*smoothstep(-.22,.78,grain));
                water = mix(water, vec3(.713,.846,.819), lace*(.13+min(.25,.095*wind_height))*(1.-turbidity*.64));
                if (sea_shelter.y > .03) {
                    float density = sea_shelter.y * (.16 + .84*shelter*shelter);
                    float broken = smoothstep(-.36,.83,.54*grain + .28*crossing + .38*patches);
                    float crest_cap = smoothstep(.78,.99,crest)*(.19+.81*broken);
                    float long_cap = smoothstep(.86,.996,swell)*smoothstep(.04,.90,grain);
                    float churn = smoothstep(.37,.80,crest) * smoothstep(.28,.90,crossing) * broken;
                    float foam = density*max(max(.78*crest_cap,.50*long_cap),.26*churn)*(1.-.37*turbidity);
                    water = mix(water, vec3(.77,.89,.87), foam);
                }
                if (rain > .5) {
                    vec2 droplet_grid = sea_position * (1.10 + .72*storm);
                    vec2 cell_index = floor(droplet_grid);
                    float random_offset = fract(.587 * cell_index.x + .731 * cell_index.y);
                    float phase = fract(elapsed_time * (1.57+1.10*storm) + random_offset);
                    vec2 ring_center = vec2(.26 + .42 * random_offset, .28 + .40 * fract(1.69 * random_offset));
                    float radius = length(fract(droplet_grid) - ring_center);
                    float ring = (1.0 - smoothstep(.012, .035, abs(radius - .34 * phase)))
                               * (1.0 - phase) * smoothstep(.0, .19, phase);
                    water += vec3(.15,.18,.20) * ring * (.87+storm*.23);
                }
                vec3 tone = vec3(1.0) - rain * vec3(.24,.17,.12) - high_wind * vec3(.05,.03,.01);
                vec3 light = mix(vec3(1.), vec3(.69,.77,.84), storm) + storm_light * vec3(.56,.65,.71);
                vec3 evening = mix(vec3(1.), vec3(.25,.36,.53), dusk);
                evening += twilight * vec3(.28,.11,.015);
                vec3 surface = water * tone * (light * evening + storm_light * dusk * .32);
                // Blend the sea into the same atmospheric perspective as the quay and vessels.
                float haze_amount = clamp((sea_depth - atmosphere_range.x)
                                         / (atmosphere_range.y - atmosphere_range.x), 0., 1.);
                gl_FragColor = vec4(mix(surface, atmosphere_color, haze_amount), 1.0);
            }
        """
        self.water_reading.setShader(Shader.make(Shader.SL_GLSL, scene_mesh_vertex.strip(), fragment_part.strip()))
        self.water_reading.setShaderInput('elapsed_time', 0.0)
        self.water_reading.setShaderInput('rain', 0.0)
        self.water_reading.setShaderInput('high_wind', 0.0)
        self.water_reading.setShaderInput('storm', 0.0)
        self.water_reading.setShaderInput('wind_wave', 0.3, 0.7, 1.8, 0.35)
        self.water_reading.setShaderInput('swell_wave', 0.17, 0.18, 0.7, 0.4)
        self.water_reading.setShaderInput('sea_shelter', 0.55, 0.0)
        self.water_reading.setShaderInput('storm_light', 0.0)
        self.water_reading.setShaderInput('dusk', 0.0)
        self.water_reading.setShaderInput('twilight', 0.0)
        self.water_reading.setShaderInput('pollution', 0.0)
        self.water_reading.setShaderInput('pollution_zones', 0.0, 0.0, 0.0)
        self.water_reading.setShaderInput('berth_pollution', 0.0, 0.0, 0.0, 0.0)
        self.water_reading.setShaderInput('tidal_flow', 0.0)
        sky, _, _, near, far = self.HARBOR_LIGHTING['clear']
        self.water_reading.setShaderInput('atmosphere_color', *sky)
        self.water_reading.setShaderInput('atmosphere_range', near, far)

    def _update_harbor_water(self, yard_game, t):
        signature = id(yard_game), yard_game.day, yard_game.weather, yard_game.breakwater_level
        if signature != self._marine_signature:
            self._marine_signature = signature
            self.marine_surface = _MarineSurface(yard_game.marine_conditions())
            if self.shader_water_enabled:
                self.water_reading.setShaderInput('wind_wave', *self.marine_surface.wind)
                self.water_reading.setShaderInput('swell_wave', *self.marine_surface.swell)
                self.water_reading.setShaderInput(
                    'sea_shelter', self.marine_surface.shelter, self.marine_surface.breaking
                )
        if not self.shader_water_enabled:
            self._update_sea_breakers(t, self.marine_surface)
        harbor_districts = tuple(
            max(0.0, min(1.0, yard_game.zones[z] / 100.0)) for z in ('workshop', 'berths', 'channel')
        )
        level = max(0.0, min(1.0, yard_game.pollution / 100.0))
        if self.shader_water_enabled:
            self.water_reading.setShaderInput('tidal_flow', self.tidal_drift)
        berths = tuple(max(0.0, min(1.0, v / 100.0)) for v in yard_game.dock_pollution)
        sun = self.shift_scene.sun
        dusk = round(self.shift_scene.dusk, 3)
        current_state = (
            level,
            harbor_districts,
            berths,
            yard_game.weather,
            yard_game.breakwater_level,
            dusk,
            round(sun.twilight, 3),
        )
        if current_state != self.previous_water_quality:
            if self.shader_water_enabled:
                self.water_reading.setShaderInput('twilight', sun.twilight)
                self.water_reading.setShaderInput('pollution', float(level))
                self.water_reading.setShaderInput('pollution_zones', *harbor_districts)
                self.water_reading.setShaderInput('berth_pollution', *berths)
                self.water_reading.setShaderInput('dusk', dusk)
            else:
                tone = {
                    'light_rain': (0.76, 0.83, 0.88),
                    'heavy_rain': (0.64, 0.73, 0.81),
                    'partly_cloudy': (0.95, 0.98, 1.0),
                    'strong_winds': (0.95, 0.97, 0.99),
                    'storm': (0.54, 0.65, 0.74),
                    'overcast': (0.85, 0.89, 0.93),
                    'fog': (0.86, 0.90, 0.93),
                    'snow': (0.78, 0.85, 0.92),
                    'moderate_snow': (0.74, 0.81, 0.88),
                    'very_heavy_snow': (0.67, 0.74, 0.81),
                }.get(yard_game.weather, (1.0, 1.0, 1.0))
                color_value = tuple(
                    c * (1 + 0.78 * level * (pollution_tint - 1)) * (1.0 - dusk * fade)
                    for c, pollution_tint, fade in zip(tone, (1.40, 0.70, 0.36), (0.49, 0.39, 0.24))
                )
                self.water_reading.setColorScale(*color_value, 1)
            for risk in self.water_streaks:
                risk.setColorScale(
                    (1 - 0.30 * level) * (1.0 - dusk * 0.48),
                    (1 - 0.45 * level) * (1.0 - dusk * 0.37),
                    (1 - 0.52 * level) * (1.0 - dusk * 0.26),
                    1,
                )
            for mark in self.pier_water_marks:
                mark.setColorScale(1.0 - 0.73 * dusk, 1.0 - 0.68 * dusk, 1.0 - 0.58 * dusk, 1.0)
            self.previous_water_quality = current_state
