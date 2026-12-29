"""Water rendering for the 3D harbor."""

import math


class _MarineSurface:
    """Transform the shift's sea state into repeatable visual wave parameters."""

    VERTEX_ELEVATION_GLSL = """
        uniform float elapsed_time;
        uniform vec4 wind_wave;
        uniform vec4 swell_wave;

        float sea_elevation(vec2 point) {
            // Keep the navigable basin level up to the outer channel.
            float reach = max(smoothstep(41.,76.,-point.y),
                              smoothstep(56.,86.,abs(point.x))*smoothstep(7.,28.,-point.y));
            float edge = (1.-smoothstep(162.,194.,abs(point.x))) * (1.-smoothstep(161.,190.,-point.y));
            float long_phase = dot(swell_wave.xy, point) - swell_wave.z*elapsed_time
                             + .32*sin(dot(vec2(-swell_wave.y,swell_wave.x),point));
            float short_phase = dot(wind_wave.xy, point) - wind_wave.z*elapsed_time;
            return reach*edge*(min(.82,swell_wave.w*.24)*sin(long_phase)
                              +min(.46,wind_wave.w*.16)*sin(short_phase));
        }
    """

    def __init__(self, conditions):
        self.wind = self._component(conditions['wind_from'], conditions['wind_wave_period'], conditions['wind_wave_hs'])
        self.swell = self._component(
            conditions['swell_from'], conditions['swell_period'], conditions['swell_hs'], swell=True
        )
        self.harbor_height = conditions['harbor_hs']
        self.offshore_height = conditions['offshore_hs']
        self.shelter = min(1.0, self.harbor_height / max(0.01, self.offshore_height))
        self.breaking = conditions['breaker_strength']

    @staticmethod
    def _component(direction, period, height, *, swell=False):
        # Directions are origins, clockwise from north; +Y is north in the scene.
        angle = math.radians(direction)
        # Compress deep-water wavelength to fit the model harbor at camera scale.
        length = 3.6 + 0.84 * period + 0.15 * period**2 if swell else 2.5 + 0.85 * period + 0.085 * period**2
        frequency = math.tau / length
        return -math.sin(angle) * frequency, -math.cos(angle) * frequency, math.tau / period, height

    @staticmethod
    def _smoothstep(low, high, value):
        u = max(0.0, min(1.0, (value - low) / (high - low)))
        return u * u * (3.0 - 2.0 * u)

    def elevation(self, x, y, time):
        """Match the offshore vertex displacement at an animated boat's position."""
        ease = self._smoothstep
        reach = max(ease(41.0, 76.0, -y), ease(56.0, 86.0, abs(x)) * ease(7.0, 28.0, -y))
        edge = (1.0 - ease(162.0, 194.0, abs(x))) * (1.0 - ease(161.0, 190.0, -y))
        if reach * edge == 0.0:
            return 0.0
        dx, dy, speed, height = self.swell
        wind_x, wind_y, wind_speed, wind_height = self.wind
        background = math.sin(dx * x + dy * y - speed * time + 0.32 * math.sin(-dy * x + dx * y))
        local = math.sin(wind_x * x + wind_y * y - wind_speed * time)
        return reach * edge * (min(0.82, height * 0.24) * background + min(0.46, wind_height * 0.16) * local)

    def boat_motion(self, x, y, heading, length, time):
        """Average the sampled sea over the hull's approximate length and beam."""
        turn = math.radians(heading)
        sin_h, cos_h = math.sin(turn), math.cos(turn)
        half_length = min(6.0, length * 0.35)
        half_beam = min(2.0, length * 0.12)
        aft = self.elevation(x - sin_h * half_length, y + cos_h * half_length, time)
        fore = self.elevation(x + sin_h * half_length, y - cos_h * half_length, time)
        starboard = self.elevation(x + cos_h * half_beam, y + sin_h * half_beam, time)
        port = self.elevation(x - cos_h * half_beam, y - sin_h * half_beam, time)
        heave = 0.50 * self.elevation(x, y, time) + 0.125 * (aft + fore + starboard + port)
        pitch = math.degrees(math.atan2(aft - fore, 2.0 * half_length))
        roll = math.degrees(math.atan2(port - starboard, 2.0 * half_beam))
        return heave, max(-5.0, min(5.0, pitch)), max(-9.0, min(9.0, roll))

    def mesh_elevation(self, x, y, time):
        """Interpolate the displaced corners of the visible three-metre sea triangle."""
        left, bottom = 3.0 * math.floor(x / 3.0), 3.0 * math.floor(y / 3.0)
        u, v = (x - left) / 3.0, (y - bottom) / 3.0
        side_x, side_y = (left + 3.0, bottom) if u >= v else (left, bottom + 3.0)
        return (
            (1.0 - max(u, v)) * self.elevation(left, bottom, time)
            + abs(u - v) * self.elevation(side_x, side_y, time)
            + min(u, v) * self.elevation(left + 3.0, bottom + 3.0, time)
        )
