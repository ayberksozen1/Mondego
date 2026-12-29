"""Wake rendering for the 3D harbor."""

from functools import lru_cache

from panda3d.core import Shader

from yard_sim.scene.water import _MarineSurface


class _WaveWake:
    """Bind the same GPU water surface to every foam mesh in a scene group."""

    def __init__(self, parent, enabled):
        self.parent = parent
        self.surface = None
        self.shader = self._shader() if enabled else None
        if self.shader is not None:
            for wave in ('wind_wave', 'swell_wave'):
                parent.setShaderInput(wave, 0.0, 0.0, 0.0, 0.0)

    def attach(self, wake):
        if self.shader is not None:
            wake.setShader(self.shader)

    def sync(self, t, surface):
        if self.shader is None:
            return
        self.parent.setShaderInput('elapsed_time', t)
        if surface is not self.surface:
            self.parent.setShaderInput('wind_wave', *(surface.wind if surface else (0.0,) * 4))
            self.parent.setShaderInput('swell_wave', *(surface.swell if surface else (0.0,) * 4))
            self.surface = surface

    @staticmethod
    @lru_cache(maxsize=1)
    def _shader():
        vertex_source = (
            """
            #version 120
            uniform mat4 p3d_ModelMatrix;
            uniform mat4 p3d_ModelViewProjectionMatrix;
            uniform vec4 p3d_ColorScale;
            attribute vec4 p3d_Vertex;
            attribute vec4 p3d_Color;
            varying vec4 foam;
        """
            + _MarineSurface.VERTEX_ELEVATION_GLSL
            + """
            void main() {
                vec4 world = p3d_ModelMatrix * p3d_Vertex;
                // Follow the sea's three-meter triangles instead of the vessel's attitude.
                vec2 corner = floor(world.xy / 3.) * 3.;
                vec2 f = (world.xy - corner) / 3.;
                float low = sea_elevation(corner);
                float high = sea_elevation(corner + vec2(3.));
                float side = sea_elevation(corner + (f.x >= f.y ? vec2(3., 0.) : vec2(0., 3.)));
                float height = (1.-max(f.x,f.y))*low + abs(f.x-f.y)*side + min(f.x,f.y)*high;
                vec4 point = p3d_Vertex;
                point.z += height / length(p3d_ModelMatrix[2].xyz);
                foam = p3d_Color * p3d_ColorScale;
                gl_Position = p3d_ModelViewProjectionMatrix * point;
            }
        """
        )
        fragment_source = """
            #version 120
            varying vec4 foam;
            void main() {
                gl_FragColor = foam;
            }
        """
        return Shader.make(Shader.SL_GLSL, vertex_source.strip(), fragment_source.strip())
