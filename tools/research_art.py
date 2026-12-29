"""Render the research artwork as yard installations, in the style of the building portraits.

Each research topic, and the research computer, is drawn as a small yard installation on a
ground plate: a building or shelter with a signboard and the equipment that the topic is
about.  The camera, the flat face shading, the palette and the signboards follow the
commissioned building portraits (``atlas/building-portraits.b85``), so the research panel
reads as part of the same yard.  Geometry is built with the game's own mesh builder.

Usage::

    python tools/research_art.py              # write the atlas and its regions module
    python tools/research_art.py --sheet DIR  # also write a contact sheet and single images
    python tools/research_art.py --only fire_detection --sheet DIR   # preview some scenes

The atlas is written to ``src/assets/atlas/research.b85`` (a PNG in base85 text) and its
regions to ``src/yard_sim/ui/research_art_regions.py``.
"""

import argparse
import base64
import io
import math
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from panda3d.core import (  # noqa: E402
    AntialiasAttrib,
    CardMaker,
    NodePath,
    OrthographicLens,
    PNMImage,
    StringStream,
    Texture,
    TransparencyAttrib,
    loadPrcFileData,
)
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from yard_sim.scene.geometry import (  # noqa: E402
    _harbor_color,
    _harbor_cross,
    _harbor_unit_vector,
    _harbor_vector,
    _HarborMesh,
)

# Camera of the building portraits: the long front edge of a plate falls 15.5 degrees to the
# right and the short edge rises 31.1 degrees, which fixes the heading and the elevation.
_FRONT, _SIDE = math.tan(math.radians(15.5)), math.tan(math.radians(31.1))
ELEVATION = math.degrees(math.asin(math.sqrt(_FRONT * _SIDE)))
HEADING = math.degrees(math.atan(_FRONT / math.sin(math.radians(ELEVATION))))
SS = 4  # supersampling of the raw render
PPM = 20.8  # final pixels per metre: a 12 m by 8 m plate is 300 px wide
MAX_W, MAX_H = 310, 188  # largest final image, as in the building portraits
WIN_W, WIN_H = 1600, 1200  # raw render size
CELL_W, CELL_H, COLUMNS = 328, 204, 6

# Face shading: the roof keeps its colour, the front (-Y) face is lit at 0.90 and the
# right (+X) face at 0.84 of that, the ratios measured on the building portraits.
FRONT_SHADE, SIDE_SHADE = 0.9, 0.9 * 0.84
_AMBIENT = 0.45
_LIGHT = (SIDE_SHADE - _AMBIENT, -(FRONT_SHADE - _AMBIENT), 1.0 - _AMBIENT)
_GAIN = math.sqrt(sum(v * v for v in _LIGHT))
_LIGHT = tuple(v / _GAIN for v in _LIGHT)


def shade(normal):
    return _AMBIENT + _GAIN * max(0.0, sum(n * k for n, k in zip(normal, _LIGHT)))


# Palette of the building portraits (rendered colours divided by the face shade).
GROUND = '#b5bdae'
PAVING = '#a7ada2'
CONCRETE = '#bdbcb3'
ROOF = '#8a8e8b'
WALL = '#aea496'
WALL_LIGHT = '#c3bfb4'
WINDOW = '#6d95a3'
FRAME = '#cfcbc1'
DOOR = '#9c968c'
SIGN = '#373b39'
TEAL_SIGN = '#1e4652'
LAMP = '#2f4a4b'
STEEL = '#9aa1a4'
DARK = '#4a4f52'
YELLOW = '#d6aa45'
WATER = '#6f9fae'
DEEP_WATER = '#4f7f90'
RED = '#b4473b'
GREEN = '#5f8f63'
BLUE = '#45709c'
ORANGE = '#d07b36'
WHITE = '#e6e8e4'
TIMBER = '#b48d5c'
FONT = next(
    (
        p
        for p in (
            '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
            '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf',
        )
        if Path(p).exists()
    ),
    None,
)


class ShadedMesh(_HarborMesh):
    """The game's mesh builder with each face's colour shaded by its direction."""

    def face(self, mesh_points, color_value):
        normal = _harbor_unit_vector(
            _harbor_cross(
                _harbor_vector(mesh_points[0], mesh_points[1]), _harbor_vector(mesh_points[0], mesh_points[2])
            )
        )
        k = shade(normal)
        self.faces.append((mesh_points, tuple(min(1.0, c * k) for c in _harbor_color(color_value))))


def _texture(image):
    buffer = io.BytesIO()
    image.save(buffer, 'PNG')
    pnm = PNMImage()
    assert pnm.read(StringStream(buffer.getvalue()), 'card.png')
    tex = Texture('card')
    tex.load(pnm)
    tex.setMinfilter(Texture.FTLinearMipmapLinear)
    tex.setMagfilter(Texture.FTLinear)
    tex.setAnisotropicDegree(8)
    return tex


def board_image(text, w, h, board, ink='#ffffff', px=220):
    image = Image.new('RGBA', (max(8, round(w * px)), max(8, round(h * px))), board)
    draw = ImageDraw.Draw(image)
    size = round(image.height * 0.56)
    while True:
        font = ImageFont.truetype(FONT, size) if FONT else ImageFont.load_default(size)
        left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
        if right - left <= image.width * 0.86 or size < 6:
            break
        size -= 1
    draw.text(((image.width - right - left) / 2, (image.height - bottom - top) / 2), text, font=font, fill=ink)
    return image


class Scene:
    """Drawing helpers on a 12 m by 8 m plate; x runs to the right, y away from the viewer."""

    def __init__(self, plate=(12.0, 8.0)):
        self.mesh = ShadedMesh()
        self.cards = []
        if plate:
            self.box(0, 0, -0.3, plate[0], plate[1], 0.3, GROUND)

    # Primitives.
    def box(self, x, y, z, a, b, h, color):
        self.mesh.add_box(x, y, z, a, b, h, color)

    def poly(self, points, color):
        self.mesh.face(points, color)

    def tube(self, a, b, r, color, sides=10, tip=None):
        self.mesh.add_tube(a, b, r, color, tube_sides=sides, tip_radius=tip)

    def cylinder(self, x, y, z, r, h, color, sides=20):
        self.tube((x, y, z), (x, y, z + h), r, color, sides)

    def mark(self, x, y, a, b, color, z=0.0):
        self.box(x, y, z, a, b, 0.02, color)

    def card(self, image, center, w, h, face='front'):
        """A flat picture on a wall: on the front (-Y) or the right (+X) face."""
        maker = CardMaker('card')
        maker.setFrame(-w / 2, w / 2, -h / 2, h / 2)
        self.cards.append((maker, _texture(image), center, face))

    # Parts.
    def house(self, x, y, w, d, h, wall=WALL, roof=ROOF, eave=0.22, slab=0.24):
        self.box(x, y, 0, w, d, h, wall)
        self.box(x, y, h, w + 2 * eave, d + 2 * eave, slab, roof)
        return SimpleNamespace(x=x, y=y, x0=x - w / 2, x1=x + w / 2, y0=y - d / 2, y1=y + d / 2, h=h, top=h + slab)

    def shelter(self, x, y, w, d, h, post=STEEL, roof=ROOF, slab=0.22):
        for px in (x - w / 2 + 0.12, x + w / 2 - 0.12):
            for py in (y - d / 2 + 0.12, y + d / 2 - 0.12):
                self.box(px, py, 0, 0.2, 0.2, h, post)
        self.box(x, y, h, w + 0.3, d + 0.3, slab, roof)
        return SimpleNamespace(x=x, y=y, x0=x - w / 2, x1=x + w / 2, y0=y - d / 2 - 0.15, y1=y + d / 2, h=h)

    def window(self, x, yface, z, w, h, panes=2):
        self.box(x, yface - 0.03, z - 0.07, w + 0.14, 0.06, h + 0.14, FRAME)
        gap = 0.07
        pane = (w - gap * (panes - 1)) / panes
        for i in range(panes):
            self.box(x - w / 2 + pane / 2 + i * (pane + gap), yface - 0.07, z, pane, 0.05, h, WINDOW)

    def side_window(self, xface, y, z, d, h, panes=2):
        self.box(xface + 0.03, y, z - 0.07, 0.06, d + 0.14, h + 0.14, FRAME)
        gap = 0.07
        pane = (d - gap * (panes - 1)) / panes
        for i in range(panes):
            self.box(xface + 0.07, y - d / 2 + pane / 2 + i * (pane + gap), z, 0.05, pane, h, WINDOW)

    def door(self, x, yface, w=1.0, h=2.2, color=DOOR):
        self.box(x, yface - 0.03, 0, w + 0.12, 0.06, h + 0.08, FRAME)
        self.box(x, yface - 0.06, 0, w, 0.05, h, color)

    def roller_door(self, x, yface, w, h, color='#5a5f60'):
        self.box(x, yface - 0.03, 0, w + 0.2, 0.06, h + 0.12, FRAME)
        self.box(x, yface - 0.06, 0, w, 0.05, h, color)
        for k in range(1, 9):
            self.box(x, yface - 0.09, h * k / 9, w, 0.02, 0.03, '#3f4344')

    def sign(self, text, x, yface, z, w, h=0.55, board=SIGN):
        self.box(x, yface - 0.04, z - h / 2, w, 0.08, h, board)
        self.card(board_image(text, w, h, board), (x, yface - 0.085, z), w, h)

    def lamp(self, x, yface, z):
        self.box(x, yface - 0.22, z, 0.42, 0.44, 0.16, LAMP)

    def basin(self, x, y, w, d, h, water=WATER, rim=CONCRETE, t=0.22, level=0.12):
        """An open concrete basin; the water stands ``level`` below the rim."""
        self.box(x, y, 0, w - 2 * t, d - 2 * t, h - level, water)
        self.box(x, y - d / 2 + t / 2, 0, w, t, h, rim)
        self.box(x, y + d / 2 - t / 2, 0, w, t, h, rim)
        self.box(x - w / 2 + t / 2, y, 0, t, d - 2 * t, h, rim)
        self.box(x + w / 2 - t / 2, y, 0, t, d - 2 * t, h, rim)

    def rail(self, points, h=1.0, color=STEEL, r=0.035, spacing=1.6):
        for a, b in zip(points, points[1:]):
            n = max(1, round(math.dist(a, b) / spacing))
            for i in range(n + 1):
                t = i / n
                p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                self.tube((*p, 0), (*p, h), r, color, 6)
            self.tube((*a, h), (*b, h), r, color, 6)
            self.tube((*a, h * 0.5), (*b, h * 0.5), r * 0.8, color, 6)

    def pipe(self, points, r, color, sides=10):
        for a, b in zip(points, points[1:]):
            self.tube(a, b, r, color, sides)
        for p in points[1:-1]:
            self.box(p[0], p[1], p[2] - r * 1.25, r * 2.5, r * 2.5, r * 2.5, color)

    def tilted(self, x, y, z, w, d, rise, color, thick=0.06):
        """A panel sloping up towards the back: solar modules, desks, chutes."""
        x0, x1, y0, y1 = x - w / 2, x + w / 2, y - d / 2, y + d / 2
        self.poly([(x0, y0, z), (x1, y0, z), (x1, y1, z + rise), (x0, y1, z + rise)], color)
        self.poly([(x0, y0, z - thick), (x1, y0, z - thick), (x1, y0, z), (x0, y0, z)], color)
        self.poly([(x1, y0, z - thick), (x1, y1, z + rise - thick), (x1, y1, z + rise), (x1, y0, z)], color)

    def pallet(self, x, y, z=0.0, w=1.2, d=1.0):
        for dy in (-d / 2 + 0.06, 0, d / 2 - 0.06):
            self.box(x, y + dy, z, w, 0.12, 0.1, '#8f7048')
        self.box(x, y, z + 0.1, w, d, 0.05, TIMBER)
        return z + 0.15

    def drum(self, x, y, z, color, r=0.29, h=0.88):
        self.cylinder(x, y, z, r, h, color, 16)
        self.cylinder(x, y, z + h, r * 0.96, 0.03, '#2c3a46', 16)
        for f in (0.3, 0.68):
            self.cylinder(x, y, z + h * f, r * 1.03, 0.04, color, 16)

    def wheel(self, x, y, z, r=0.42, width=0.3):
        self.tube((x, y - width / 2, z), (x, y + width / 2, z), r, '#2d3032', 14)
        self.tube((x, y - width / 2 - 0.01, z), (x, y - width / 2 + 0.02, z), r * 0.5, '#8d9295', 12)

    def bollard(self, x, y):
        self.cylinder(x, y, 0, 0.16, 0.5, '#3d4245', 12)
        self.cylinder(x, y, 0.5, 0.24, 0.08, '#3d4245', 12)

    def prism(self, lower, upper, color, top=None):
        """A convex solid between two loops of points, every face turned outwards."""
        points = list(lower) + list(upper)
        centre = tuple(sum(p[k] for p in points) / len(points) for k in range(3))
        n = len(lower)
        faces = [(list(lower), color), (list(upper), top or color)]
        faces += [([lower[i], lower[(i + 1) % n], upper[(i + 1) % n], upper[i]], color) for i in range(n)]
        for face, face_color in faces:
            face = [p for i, p in enumerate(face) if math.dist(p, face[i - 1]) > 1e-6]
            if len(face) < 3:
                continue
            normal = (0.0, 0.0, 0.0)
            for p, q in zip(face, face[1:] + face[:1]):  # Newell's method
                normal = (
                    normal[0] + (p[1] - q[1]) * (p[2] + q[2]),
                    normal[1] + (p[2] - q[2]) * (p[0] + q[0]),
                    normal[2] + (p[0] - q[0]) * (p[1] + q[1]),
                )
            middle = tuple(sum(p[k] for p in face) / len(face) for k in range(3))
            if sum(a * (b - c) for a, b, c in zip(normal, middle, centre)) < 0:
                face = face[::-1]
            for _ in face:  # start the fan at a corner that is not on a straight run
                if (
                    math.dist(
                        (0, 0, 0), _harbor_cross(_harbor_vector(face[0], face[1]), _harbor_vector(face[0], face[2]))
                    )
                    > 1e-9
                ):
                    break
                face = face[1:] + face[:1]
            self.poly(face, face_color)

    def slab(self, a, b, width, thick, color):
        """A straight sloping slab from ``a`` to ``b``, such as a conveyor belt or a ramp."""
        side = _harbor_unit_vector(_harbor_cross(_harbor_vector(a, b), (0, 0, 1)))
        w = tuple(v * width / 2 for v in side)
        lower = [tuple(p[k] + sign * w[k] for k in range(3)) for p, sign in ((a, -1), (b, -1), (b, 1), (a, 1))]
        self.prism(lower, [(px, py, pz + thick) for px, py, pz in lower], color)

    def hull(self, x, y, z, length, beam, depth, color=WHITE, deck='#d9d4c4', bottom='#7b4a42', boot=BLUE):
        """A small hull pointing to +X: pointed bow, square stern, bottom paint and a boot top."""

        def loop(beam_share, bow_in, stern_in, height):
            half = beam * beam_share / 2
            return [
                (x - length / 2 + stern_in, y - half, z + height),
                (x + length * 0.16, y - half, z + height),
                (x + length / 2 - bow_in, y, z + height),
                (x + length * 0.16, y + half, z + height),
                (x - length / 2 + stern_in, y + half, z + height),
            ]

        keel = loop(0.3, length * 0.14, 0.3, 0.0)
        chine = loop(0.86, length * 0.05, 0.08, depth * 0.38)
        band = loop(0.92, length * 0.035, 0.05, depth * 0.5)
        sheer = loop(1.0, 0.0, 0.0, depth)
        self.prism(keel, chine, bottom)
        self.prism(chine, band, boot)
        self.prism(band, sheer, color, deck)


# Scenes ------------------------------------------------------------------------------------


def energy_management(s):
    h = s.house(-2.3, 1.1, 6.2, 4.4, 3.2)
    s.door(h.x - 1.6, h.y0)
    s.window(h.x + 0.3, h.y0, 1.0, 1.4, 1.2)
    s.window(h.x + 2.0, h.y0, 1.0, 1.2, 1.2)
    s.sign('ENERGY CONTROL', h.x + 0.6, h.y0, 2.75, 3.9)
    s.lamp(h.x0 + 0.35, h.y0, 2.6)
    s.side_window(h.x1, h.y, 1.0, 1.3, 1.2)
    for i in range(4):
        s.tilted(h.x - 2.2 + i * 1.47, h.y + 0.2, h.top + 0.25, 1.32, 2.6, 0.9, '#2f4a68', 0.08)
        s.box(h.x - 2.2 + i * 1.47, h.y + 0.2, h.top, 0.08, 2.2, 0.3, STEEL)
    # Transformer on its pad, behind a low fence.
    s.box(3.5, 1.2, 0, 2.6, 2.4, 0.16, CONCRETE)
    s.box(3.5, 1.2, 0.16, 1.7, 1.3, 1.6, '#7f8d88')
    for k in range(6):
        s.box(2.95 + k * 0.22, 0.5, 0.3, 0.06, 0.14, 1.2, '#73807b')
    s.box(3.5, 1.2, 1.76, 1.8, 1.4, 0.12, '#73807b')
    for k in range(3):
        s.cylinder(3.0 + k * 0.5, 1.3, 1.88, 0.09, 0.55, '#c7b9a4', 10)
        s.cylinder(3.0 + k * 0.5, 1.3, 2.43, 0.12, 0.06, '#6f6a62', 10)
    s.rail([(2.0, -0.25), (5.1, -0.25), (5.1, 2.6)], 1.2, '#8f979a')
    s.pipe([(2.3, 1.2, 0.2), (h.x1 + 0.02, 1.2, 0.2)], 0.09, DARK, 8)
    # LED lamp post.
    s.cylinder(4.9, -2.9, 0, 0.09, 4.1, STEEL, 10)
    s.tube((4.9, -2.9, 4.05), (4.2, -2.9, 4.25), 0.06, STEEL, 8)
    s.box(4.05, -2.9, 4.12, 0.7, 0.32, 0.14, DARK)
    s.box(4.05, -2.9, 4.08, 0.6, 0.24, 0.05, '#f1e4ae')
    s.mark(0.5, -2.6, 9.0, 0.14, '#d9c46a')


def water_reuse(s):
    h = s.house(-3.4, 1.4, 4.2, 3.8, 3.0)
    s.door(h.x - 0.9, h.y0)
    s.window(h.x + 0.9, h.y0, 1.0, 1.2, 1.1)
    s.sign('WATER REUSE', h.x, h.y0, 2.55, 3.4)
    s.lamp(h.x1 - 0.35, h.y0, 2.45)
    for tx in (1.0, 3.6):
        s.box(tx, 2.0, 0, 2.3, 2.3, 0.15, CONCRETE)
        s.cylinder(tx, 2.0, 0.15, 1.0, 3.3, '#a9b9bd', 24)
        s.cylinder(tx, 2.0, 3.45, 0.7, 0.25, '#9aaaae', 24)
        for k in range(10):
            z = 0.45 + k * 0.3
            s.box(tx + 0.74, 1.3, z, 0.4, 0.05, 0.04, DARK)
        s.tube((tx + 0.6, 1.3, 0.15), (tx + 0.6, 1.3, 3.45), 0.025, DARK, 5)
        s.tube((tx + 0.88, 1.3, 0.15), (tx + 0.88, 1.3, 3.45), 0.025, DARK, 5)
    s.pipe([(1.0, 0.95, 0.6), (1.0, 0.2, 0.6), (3.6, 0.2, 0.6), (3.6, 0.95, 0.6)], 0.1, BLUE)
    s.pipe([(2.3, 0.2, 0.6), (2.3, -0.9, 0.6)], 0.1, BLUE)
    s.box(2.3, -1.3, 0, 1.6, 0.9, 0.18, CONCRETE)
    s.tube((1.8, -1.3, 0.55), (2.55, -1.3, 0.55), 0.28, BLUE, 16)
    s.box(2.85, -1.3, 0.18, 0.5, 0.5, 0.6, '#3c5e83')
    s.basin(-2.4, -2.3, 5.2, 2.4, 0.55)
    s.pipe([(-0.6, -1.3, 0.45), (1.5, -1.3, 0.45)], 0.08, BLUE)
    s.pipe([(h.x1 - 0.1, 1.0, 0.5), (-0.2, 1.0, 0.5), (-0.2, 1.9, 0.5), (0.0, 1.9, 0.5)], 0.08, BLUE)


def preventive_maintenance(s):
    h = s.house(-1.6, 1.3, 7.4, 4.0, 3.6)
    s.box(h.x - 1.2, h.y0 - 0.02, 0, 3.0, 0.06, 2.9, FRAME)
    s.box(h.x - 1.2, h.y0 - 0.04, 0, 2.8, 0.05, 2.8, '#3e4447')
    s.box(h.x - 1.2, h.y0 - 0.05, 0, 1.4, 0.05, 1.0, '#5b6b74')
    s.sign('MAINTENANCE', h.x + 1.9, h.y0, 3.05, 2.9)
    s.window(h.x + 1.9, h.y0, 1.0, 1.4, 1.2)
    s.lamp(h.x - 1.2, h.y0, 3.0)
    # Planning board with ticked tasks on the side wall.
    s.box(h.x1 + 0.04, h.y - 0.3, 1.1, 0.06, 2.2, 1.4, WHITE)
    for row in range(4):
        for col in range(6):
            s.box(
                h.x1 + 0.09,
                h.y - 1.2 + col * 0.36,
                1.25 + row * 0.3,
                0.03,
                0.24,
                0.18,
                GREEN if (row + col) % 3 else ORANGE,
            )
    s.box(-4.8, -1.0, 0, 0.8, 0.6, 1.5, RED)
    for k in range(5):
        s.box(-4.8, -1.32, 0.15 + k * 0.27, 0.66, 0.02, 0.03, '#7d2e26')
    s.box(-4.8, -1.0, 1.5, 0.84, 0.64, 0.05, '#7d2e26')
    z = s.pallet(0.9, -1.9)
    s.tube((0.5, -1.9, z + 0.34), (1.25, -1.9, z + 0.34), 0.34, '#55738a', 16)
    s.box(0.88, -1.9, z, 0.9, 0.5, 0.1, '#4b6578')
    s.box(0.8, -1.9, z + 0.68, 0.35, 0.3, 0.2, '#4b6578')
    s.tube((1.25, -1.9, z + 0.34), (1.5, -1.9, z + 0.34), 0.06, STEEL, 8)
    # Jib crane lifting a gearbox.
    s.cylinder(4.6, 0.2, 0, 0.14, 3.6, YELLOW, 12)
    s.box(4.6, 0.2, 0, 0.6, 0.6, 0.1, '#8f8c80')
    s.box(3.5, 0.2, 3.25, 2.4, 0.16, 0.2, YELLOW)
    s.tube((4.6, 0.2, 3.6), (2.6, 0.2, 3.3), 0.03, DARK, 6)
    s.box(3.0, 0.2, 3.05, 0.3, 0.26, 0.2, DARK)
    s.tube((3.0, 0.2, 3.05), (3.0, 0.2, 1.6), 0.015, DARK, 4)
    s.box(3.0, 0.2, 1.4, 0.1, 0.1, 0.2, DARK)
    s.box(3.0, 0.2, 0.8, 0.7, 0.55, 0.6, '#6d7a80')
    s.cylinder(3.0, -0.1, 0.95, 0.16, 0.3, '#5c686d', 12)
    s.mark(3.0, 0.2, 1.8, 1.8, '#c9b45c')


def quality_methods(s):
    h = s.house(-2.3, 1.4, 6.6, 3.8, 3.3)
    s.door(h.x - 2.0, h.y0)
    s.window(h.x - 0.1, h.y0, 1.0, 1.4, 1.25)
    s.window(h.x + 1.9, h.y0, 1.0, 1.4, 1.25)
    s.sign('QUALITY LAB', h.x + 0.9, h.y0, 2.82, 3.1)
    s.lamp(h.x0 + 0.4, h.y0, 2.7)
    s.side_window(h.x1, h.y, 1.0, 1.4, 1.25)
    # Coordinate measuring machine on a granite table.
    s.box(3.4, 0.6, 0, 2.6, 1.9, 0.7, '#7f8583')
    s.box(3.4, 0.6, 0.7, 2.7, 2.0, 0.28, '#565b5e')
    for px in (2.35, 4.45):
        s.box(px, 0.6, 0.98, 0.2, 0.3, 1.5, WHITE)
    s.box(3.4, 0.6, 2.48, 2.3, 0.34, 0.24, WHITE)
    s.box(3.6, 0.6, 1.55, 0.26, 0.26, 1.0, '#c8ccc8')
    s.tube((3.6, 0.6, 1.55), (3.6, 0.6, 1.25), 0.03, STEEL, 6)
    s.box(3.6, 0.6, 1.17, 0.09, 0.09, 0.09, RED)
    s.box(3.0, 0.55, 0.98, 0.8, 0.6, 0.3, '#8c949a')
    # Welded test plate on trestles, with inspection marks.
    for px in (-2.6, -0.4):
        s.box(px, -2.0, 0, 0.12, 1.1, 0.7, YELLOW)
        s.box(px, -2.0, 0.7, 0.5, 1.2, 0.08, YELLOW)
    s.box(-1.5, -2.0, 0.78, 3.2, 1.4, 0.06, '#a7aeb2')
    s.box(-1.5, -2.0, 0.84, 3.2, 0.06, 0.03, '#5b5f61')
    for px in (-2.5, -1.7, -0.9):
        s.box(px, -2.0, 0.85, 0.14, 0.3, 0.01, '#e2c041')
    s.mark(3.4, -1.6, 2.6, 1.0, PAVING)
    s.box(3.0, -1.6, 0, 0.55, 0.45, 0.75, '#5d7580')
    s.tilted(3.0, -1.65, 0.75, 0.55, 0.35, 0.2, '#2f3b40', 0.04)


def ergonomic_workstations(s):
    c = s.shelter(-1.0, 0.9, 7.6, 4.4, 3.2)
    s.sign('WORKSTATIONS', c.x, c.y0, c.h + 0.11, 3.2, 0.5)
    s.box(c.x, c.y0, c.h - 0.25, 7.9, 0.08, 0.25, ROOF)
    s.box(c.x, c.y, -0.01, 7.4, 4.2, 0.02, PAVING)
    # Height-adjustable benches at two heights, each with a mat.
    for bx, top in ((-3.4, 0.95), (-0.6, 1.15)):
        for dx in (-0.7, 0.7):
            s.box(bx + dx, 1.1, 0, 0.1, 0.5, top - 0.05, STEEL)
            s.box(bx + dx, 1.1, 0, 0.14, 0.7, 0.06, STEEL)
        s.box(bx, 1.1, top - 0.05, 1.9, 0.9, 0.06, '#c9b58e')
        s.box(bx, 0.2, 0, 1.6, 0.7, 0.03, '#3e5a4d')
        s.box(bx + 0.3, 1.2, top + 0.01, 0.5, 0.35, 0.12, '#6d7f88')
    s.box(1.9, 1.4, 0, 0.5, 0.5, 1.6, '#4c6a7f')
    s.box(1.9, 1.15, 1.2, 0.4, 0.02, 0.3, '#89a7b5')
    # Scissor lift table holding a part at working height.
    s.box(3.5, -1.6, 0, 1.4, 1.0, 0.12, '#5a6266')
    for dy in (-0.42, 0.42):
        s.tube((2.9, -1.6 + dy, 0.12), (4.1, -1.6 + dy, 0.8), 0.04, BLUE, 6)
        s.tube((4.1, -1.6 + dy, 0.12), (2.9, -1.6 + dy, 0.8), 0.04, BLUE, 6)
    s.box(3.5, -1.6, 0.8, 1.4, 1.0, 0.08, BLUE)
    s.box(3.5, -1.6, 0.88, 0.9, 0.6, 0.35, '#9aa5a9')
    # Jib balancer over the lift table.
    s.cylinder(5.2, -1.0, 0, 0.12, 3.3, YELLOW, 12)
    s.box(5.2, -1.0, 0, 0.5, 0.5, 0.08, '#8f8c80')
    s.tube((5.2, -1.0, 3.1), (3.3, -1.5, 3.1), 0.08, YELLOW, 8)
    s.box(3.5, -1.55, 2.85, 0.3, 0.3, 0.3, DARK)
    s.tube((3.5, -1.55, 2.85), (3.5, -1.55, 1.25), 0.015, DARK, 4)
    s.box(3.5, -1.55, 1.23, 0.5, 0.3, 0.05, DARK)


def waste_prevention(s):
    c = s.shelter(-1.2, 1.2, 7.4, 3.4, 2.8)
    s.sign('WASTE SORTING', c.x, c.y0, c.h + 0.11, 3.4, 0.5)
    s.box(c.x, c.y0, c.h - 0.25, 7.7, 0.08, 0.25, ROOF)
    s.box(c.x, c.y, -0.01, 7.4, 3.6, 0.02, PAVING)
    s.box(c.x, c.y1 - 0.1, 0, 7.4, 0.2, 2.8, WALL)
    for i, color in enumerate(('#3f7b8c', '#c3a13f', '#5b8a5a', '#8b6a4a', '#7a7f82')):
        bx = c.x - 2.9 + i * 1.45
        s.box(bx, 1.4, 0, 1.15, 1.0, 1.2, color)
        s.tilted(bx, 1.4, 1.2, 1.2, 1.05, 0.12, '#3b4043', 0.05)
        s.box(bx, 0.88, 0.65, 0.5, 0.02, 0.3, WHITE)
    # Compactor with its loading chute.
    s.box(4.0, 0.9, 0, 2.2, 1.6, 1.4, '#5f7a8a')
    s.box(4.0, 0.9, 1.4, 1.0, 1.0, 0.5, '#4f6878')
    for k in range(5):
        s.box(3.2 + k * 0.4, 0.08, 0.2, 0.2, 0.02, 0.14, YELLOW if k % 2 else DARK)
    s.box(4.0, -0.5, 0, 0.9, 1.1, 0.7, '#8f969a')
    # Offcuts sorted back into stock.
    z = s.pallet(-3.6, -2.2, w=1.6, d=1.1)
    for k in range(4):
        s.box(-3.6, -2.2, z + k * 0.07, 1.4 - k * 0.2, 0.9, 0.06, '#9aa4a8')
    z = s.pallet(-1.4, -2.2)
    for k in range(3):
        s.cylinder(-1.7 + k * 0.3, -2.2, z, 0.12, 0.8 - k * 0.15, '#8c949a', 10)
    s.mark(1.5, -2.4, 3.4, 0.12, '#d9c46a')


def workflow(s):
    h = s.house(-2.0, 1.3, 6.6, 4.0, 3.4)
    s.door(h.x - 2.2, h.y0)
    s.window(h.x - 0.4, h.y0, 1.0, 1.5, 1.3)
    s.window(h.x + 1.6, h.y0, 1.0, 1.5, 1.3)
    s.sign('PLANNING OFFICE', h.x + 0.7, h.y0, 2.9, 3.9)
    s.lamp(h.x0 + 0.4, h.y0, 2.8)
    s.side_window(h.x1, h.y + 0.6, 1.0, 1.4, 1.3)
    s.cylinder(h.x + 2.2, h.y + 0.8, h.top, 0.05, 1.4, STEEL, 8)
    s.tilted(h.x + 2.2, h.y + 0.65, h.top + 1.0, 0.5, 0.1, 0.5, WHITE, 0.05)
    # Outdoor planning board with a Gantt chart.
    for px in (2.2, 5.0):
        s.box(px, -1.4, 0, 0.1, 0.1, 2.8, STEEL)
        s.box(px, -1.4, 0, 0.1, 0.7, 0.06, STEEL)
    s.box(3.6, -1.4, 0.9, 3.2, 0.08, 1.9, WHITE)
    s.box(3.6, -1.4, 0.9, 3.3, 0.1, 0.06, DARK)
    s.box(3.6, -1.4, 2.8, 3.3, 0.1, 0.06, DARK)
    bars = ((0.0, 0.9, BLUE), (0.6, 1.1, '#3f8b8c'), (1.2, 0.8, ORANGE), (1.5, 1.2, GREEN), (2.2, 0.7, RED))
    for row, (start, length, color) in enumerate(bars):
        s.box(2.2 + 0.2 + start + length / 2, -1.46, 2.42 - row * 0.3, length, 0.03, 0.16, color)
    s.box(3.9, -1.47, 1.0, 0.04, 0.03, 1.7, '#c9473c')
    s.box(3.6, -1.46, 2.62, 3.0, 0.02, 0.04, '#7d8285')
    s.mark(-1.0, -2.6, 6.0, 0.14, '#d9c46a')


def advanced_recycling(s):
    h = s.house(-2.6, 2.0, 6.0, 3.0, 3.4)
    s.roller_door(h.x - 1.0, h.y0, 2.4, 2.6)
    s.sign('RECYCLING', h.x + 1.6, h.y0, 2.9, 2.4)
    s.lamp(h.x + 1.6, h.y0, 2.3)
    # Baler with its press head, fed by a sloping conveyor.
    s.box(2.0, 0.6, 0, 2.4, 1.6, 1.5, '#4f7a6a')
    s.box(2.0, 0.6, 1.5, 1.4, 1.2, 1.4, '#46705f')
    s.box(2.0, 0.6, 2.9, 0.5, 0.5, 0.5, DARK)
    for k in range(4):
        s.box(1.0 + k * 0.65, -0.22, 0.3, 0.3, 0.02, 0.12, YELLOW)
    s.box(2.0, -0.22, 0.25, 0.9, 0.02, 0.8, '#3a4245')
    s.slab((5.5, 0.6, 0.3), (2.9, 0.6, 2.95), 0.9, 0.14, '#3b4043')
    for px in (3.7, 4.7):
        z = 0.3 + (5.5 - px) / 2.6 * 2.65
        for py in (0.2, 1.0):
            s.box(px, py, 0, 0.1, 0.1, z, STEEL)
    for k, px in enumerate((3.4, 4.0, 4.6, 5.1)):
        z = 0.3 + (5.5 - px) / 2.6 * 2.65
        s.box(px, 0.6, z + 0.14, 0.3, 0.3, 0.2, ('#7d8d9c', '#a7845c', '#8b7d6b', '#7d8d9c')[k])
    # Bales: metal and plastic, strapped.
    for bx, by, bz, color in (
        (-3.6, -2.2, 0, '#8b7d6b'),
        (-2.6, -2.2, 0, '#8b7d6b'),
        (-3.1, -2.2, 0.9, '#7d8d9c'),
        (-1.2, -2.4, 0, '#7d8d9c'),
        (0.0, -2.6, 0, '#a7845c'),
    ):
        s.box(bx, by, bz, 0.95, 0.95, 0.9, color)
        for dx in (-0.25, 0.25):
            s.box(bx + dx, by - 0.48, bz, 0.04, 0.01, 0.9, '#d9d9d2')
    s.mark(1.8, -2.6, 2.4, 0.12, '#d9c46a')


def cutting_optimization(s):
    h = s.house(-1.6, 2.3, 8.0, 2.8, 3.7, wall='#9e5a46', roof='#b8b9b2')
    s.roller_door(h.x - 2.0, h.y0, 2.6, 2.8)
    s.sign('CNC CUTTING', h.x + 1.8, h.y0, 3.1, 3.0, 0.55, TEAL_SIGN)
    s.window(h.x + 1.8, h.y0, 1.2, 2.0, 1.0, 3)
    s.box(0.0, -0.6, -0.01, 11.0, 4.6, 0.02, PAVING)
    # Cutting table: slats, a plate with nested parts and the gantry.
    s.box(-0.6, -0.8, 0, 6.4, 2.6, 0.55, '#555c60')
    s.box(-0.6, -0.8, 0.55, 6.0, 2.3, 0.06, '#a8aeb1')
    parts = (
        (-2.6, -1.4, 1.2, 0.6),
        (-1.2, -1.4, 1.2, 0.6),
        (0.2, -1.4, 1.0, 0.6),
        (1.3, -1.5, 0.6, 0.4),
        (-2.7, -0.4, 0.9, 0.8),
        (-1.5, -0.4, 1.1, 0.8),
        (-0.1, -0.3, 0.9, 1.0),
        (1.2, -0.3, 1.0, 0.9),
    )
    for px, py, pw, pd in parts:
        for dx, dy, a, b in (
            (0, -pd / 2, pw, 0.03),
            (0, pd / 2, pw, 0.03),
            (-pw / 2, 0, 0.03, pd),
            (pw / 2, 0, 0.03, pd),
        ):
            s.box(px + dx, py + dy, 0.61, a, b, 0.01, '#4c5254')
    for py in (-2.2, 0.6):
        s.box(0.6, py, 0.55, 0.7, 0.3, 0.75, YELLOW)
    s.box(0.6, -0.8, 1.3, 0.5, 3.4, 0.32, YELLOW)
    s.box(0.6, -1.0, 0.9, 0.3, 0.3, 0.5, DARK)
    s.tube((0.6, -1.0, 0.9), (0.6, -1.0, 0.66), 0.05, '#c7a14a', 8)
    s.box(0.6, -1.0, 0.64, 0.02, 0.02, 0.01, '#ffd27a')
    # Control desk and the offcut rack.
    s.box(4.0, 0.2, 0, 0.8, 0.6, 1.2, '#5d7580')
    s.tilted(4.0, 0.15, 1.2, 0.8, 0.4, 0.25, '#2f3b40', 0.05)
    s.box(4.4, -2.4, 0, 1.6, 0.9, 0.1, DARK)
    for k in range(4):
        s.box(4.4, -2.4, 0.1 + k * 0.1, 1.5 - k * 0.25, 0.8, 0.05, '#9aa4a8')


def low_voc_coatings(s):
    h = s.house(-2.0, 1.3, 7.2, 4.0, 3.6)
    s.roller_door(h.x - 1.6, h.y0, 2.6, 2.8)
    s.sign('COATING SHOP', h.x + 1.9, h.y0, 3.05, 3.0, 0.55, TEAL_SIGN)
    s.window(h.x + 1.9, h.y0, 1.2, 1.6, 1.0)
    s.lamp(h.x - 1.6, h.y0, 3.0)
    # Extraction: filter house on the side and stacks on the roof.
    s.box(h.x1 + 0.7, h.y + 0.6, 0, 1.3, 2.0, 2.6, '#8b9599')
    s.box(h.x1 + 0.7, h.y + 0.6, 2.6, 1.0, 1.6, 0.3, '#7b8589')
    s.pipe(
        [
            (h.x1 + 0.7, h.y + 0.6, 2.9),
            (h.x1 + 0.7, h.y + 0.6, 3.3),
            (h.x + 2.6, h.y + 0.6, 3.3),
            (h.x + 2.6, h.y + 0.6, h.top),
        ],
        0.25,
        STEEL,
        12,
    )
    for px in (h.x - 2.0, h.x + 0.2):
        s.cylinder(px, h.y + 0.7, h.top, 0.3, 1.3, STEEL, 14)
        s.cylinder(px, h.y + 0.7, h.top + 1.3, 0.38, 0.1, '#7d8589', 14)
    # Water-based paint: blue drums on a spill pallet and a tote.
    s.box(0.0, -2.3, 0, 2.6, 1.5, 0.25, '#c8a23f')
    for i in range(3):
        for j in range(2):
            s.drum(-0.8 + i * 0.8, -2.6 + j * 0.65, 0.25, BLUE)
    s.box(2.6, -2.2, 0, 1.2, 1.0, 0.15, DARK)
    s.box(2.6, -2.2, 0.15, 1.1, 0.95, 1.05, '#dfe6e7')
    for dx in (-0.55, 0, 0.55):
        s.box(2.6 + dx, -2.7, 0.15, 0.04, 0.03, 1.1, '#9aa1a4')
    for dz in (0.45, 0.85):
        s.box(2.6, -2.7, 0.15 + dz, 1.12, 0.03, 0.04, '#9aa1a4')
    s.box(2.6, -2.2, 1.2, 0.3, 0.3, 0.1, BLUE)


def closed_loop_rinse(s):
    # Wash pad with drain grates and a hull on blocks being rinsed.
    s.box(-1.5, -0.8, 0, 7.4, 5.0, 0.08, CONCRETE)
    for py in (-3.1, 1.5):
        s.box(-1.5, py, 0.08, 7.0, 0.3, 0.01, '#4b5052')
    for px in (-3.4, -1.9, -0.4):
        s.box(px, -0.8, 0.08, 0.3, 1.2, 0.45, YELLOW)
    s.hull(-1.7, -0.8, 0.53, 5.2, 2.0, 1.4, BLUE, '#d9d4c4', '#7b4a42', WHITE)
    s.box(-2.5, -0.8, 1.93, 1.6, 1.1, 0.6, WHITE)
    s.box(-2.5, -1.36, 2.15, 1.4, 0.02, 0.25, '#3d5664')
    # Hose reel with the wash lance.
    s.box(2.0, -2.5, 0, 0.5, 0.4, 1.0, '#5d7580')
    s.tube((2.0, -2.72, 0.7), (2.0, -2.82, 0.7), 0.32, RED, 14)
    s.pipe([(2.0, -2.85, 0.55), (1.5, -2.9, 0.25), (0.9, -2.3, 0.25)], 0.03, '#2d3032', 6)
    s.tube((0.9, -2.3, 0.25), (0.6, -2.0, 1.0), 0.03, '#2d3032', 6)
    # Treatment plant: grates to the filter skid, filtered water to the tank, back to the reel.
    s.box(4.1, -1.0, 0, 2.6, 1.6, 0.15, DARK)
    for px in (3.3, 4.1):
        s.cylinder(px, -1.0, 0.15, 0.35, 1.6, '#a9b9bd', 16)
        s.cylinder(px, -1.0, 1.75, 0.3, 0.12, '#8a9a9e', 16)
    s.tube((4.6, -1.0, 0.5), (5.2, -1.0, 0.5), 0.24, BLUE, 14)
    s.box(4.85, -1.0, 0.15, 0.6, 0.5, 0.2, '#3c5e83')
    s.cylinder(4.2, 2.0, 0, 1.0, 2.6, '#b9c3c4', 22)
    s.cylinder(4.2, 2.0, 2.6, 0.85, 0.15, '#a3adae', 22)
    s.pipe([(2.2, -3.1, 0.1), (3.3, -3.1, 0.1), (3.3, -1.45, 0.1)], 0.08, DARK)
    s.pipe([(4.1, -0.62, 1.2), (4.1, 1.02, 1.2)], 0.07, '#3f8b8c')
    s.pipe([(3.25, 2.0, 0.45), (2.6, 2.0, 0.45), (2.6, -2.5, 0.45), (2.27, -2.5, 0.45)], 0.07, BLUE)
    h = s.house(-4.4, 2.9, 2.4, 1.6, 2.6)
    s.sign('RINSE WATER', h.x + 0.1, h.y0, 2.1, 2.1, 0.45)
    s.door(h.x - 0.6, h.y0, 0.8, 1.7)
    s.window(h.x + 0.6, h.y0, 1.0, 0.6, 0.7, 1)


def warehouse_traceability(s):
    # Pallet racks at the back, a scanning gate on the lane and the control booth.
    for rx in (-4.3, -1.7):
        for dx in (-1.2, 1.2):
            for dy in (-0.5, 0.5):
                s.box(rx + dx, 2.6 + dy, 0, 0.1, 0.1, 3.4, '#3f5f8a')
        for z in (0.2, 1.4, 2.6):
            for dy in (-0.5, 0.5):
                s.box(rx, 2.6 + dy, z, 2.5, 0.08, 0.14, ORANGE)
            for dx in (-0.6, 0.6):
                if (rx, z, dx) != (-1.7, 2.6, 0.6):
                    zp = s.pallet(rx + dx, 2.6, z + 0.14, 1.0, 0.9)
                    s.box(rx + dx, 2.6, zp, 0.9, 0.8, 0.7, '#b8955f')
                    s.box(rx + dx, 2.19, zp + 0.28, 0.3, 0.02, 0.2, WHITE)
    s.box(0.0, -1.4, -0.01, 11.6, 2.4, 0.02, PAVING)
    s.mark(0.0, -2.55, 11.6, 0.1, WHITE)
    s.mark(0.0, -0.25, 11.6, 0.1, WHITE)
    for px in (0.8, 3.2):
        s.box(px, -1.4, 0, 0.25, 0.3, 2.8, DARK)
        s.box(px + (0.16 if px < 2 else -0.16), -1.4, 1.0, 0.08, 0.22, 1.2, '#2c3a46')
    s.box(2.0, -1.4, 2.8, 2.65, 0.35, 0.3, DARK)
    s.box(2.0, -1.59, 2.86, 0.5, 0.02, 0.16, GREEN)
    z = s.pallet(2.0, -1.4, 0, 1.1, 1.0)
    s.box(2.0, -1.4, z, 1.0, 0.9, 0.8, '#b8955f')
    s.box(2.0, -1.86, z + 0.3, 0.32, 0.02, 0.22, WHITE)
    for k in range(6):
        s.box(1.9 + k * 0.04, -1.875, z + 0.34, 0.02, 0.01, 0.14, '#2b2b2b')
    z = s.pallet(-2.4, -1.4, 0, 1.1, 1.0)
    s.box(-2.4, -1.4, z, 1.0, 0.9, 0.6, '#b8955f')
    h = s.house(4.4, 1.6, 2.4, 2.0, 2.7)
    s.window(h.x, h.y0, 1.0, 1.5, 1.0)
    s.sign('STOCK CONTROL', h.x, h.y0, 2.25, 2.3, 0.42)
    s.side_window(h.x1, h.y, 1.0, 1.1, 1.0)


def fire_detection(s):
    h = s.house(-2.0, 1.2, 6.8, 4.2, 3.4)
    s.door(h.x - 2.2, h.y0)
    s.window(h.x + 0.1, h.y0, 1.0, 1.4, 1.2)
    s.sign('FIRE CONTROL', h.x + 0.9, h.y0, 2.9, 3.2)
    s.lamp(h.x0 + 0.4, h.y0, 2.8)
    # Alarm panel and hose cabinet on the front, beacon and detectors on the roof.
    s.box(h.x + 2.3, h.y0 - 0.08, 1.0, 0.9, 0.14, 1.1, RED)
    for k in range(3):
        s.box(h.x + 2.05 + k * 0.25, h.y0 - 0.16, 1.75, 0.12, 0.02, 0.12, ('#f3d36b', '#8fd18f', '#f3d36b')[k])
    s.box(h.x + 2.3, h.y0 - 0.16, 1.2, 0.6, 0.02, 0.35, '#2f3b40')
    s.side_window(h.x1, h.y, 1.0, 1.4, 1.2)
    s.box(h.x1 + 0.1, h.y - 1.3, 0.6, 0.16, 0.9, 1.2, RED)
    s.box(h.x1 + 0.19, h.y - 1.3, 1.0, 0.02, 0.5, 0.5, '#e9ebe6')
    s.cylinder(h.x + 2.4, h.y + 0.8, h.top, 0.14, 0.3, DARK, 10)
    s.cylinder(h.x + 2.4, h.y + 0.8, h.top + 0.3, 0.2, 0.35, '#e5493b', 14)
    for px, py in ((h.x - 2.2, h.y - 1.0), (h.x - 0.6, h.y + 0.6), (h.x + 0.9, h.y - 0.8)):
        s.cylinder(px, py, h.top, 0.22, 0.08, WHITE, 14)
        s.cylinder(px, py, h.top + 0.08, 0.1, 0.05, RED, 10)
    # Camera mast, hydrant and the yard's hose reel.
    s.cylinder(3.8, -1.6, 0, 0.08, 4.2, STEEL, 10)
    s.box(3.6, -1.6, 4.0, 0.5, 0.3, 0.3, WHITE)
    s.tube((3.35, -1.6, 4.15), (3.25, -1.6, 4.15), 0.1, DARK, 10)
    s.cylinder(1.8, -2.6, 0, 0.14, 0.8, RED, 12)
    s.cylinder(1.8, -2.6, 0.8, 0.17, 0.14, RED, 12)
    s.tube((1.55, -2.6, 0.55), (2.05, -2.6, 0.55), 0.07, RED, 8)
    s.box(4.9, 0.8, 0, 0.9, 0.6, 1.4, RED)
    s.tube((4.9, 0.48, 0.9), (4.9, 0.44, 0.9), 0.35, '#a33a30', 14)
    s.mark(-1.0, -2.8, 7.0, 0.14, '#d9c46a')


def flow_analysis(s):
    h = s.house(-2.6, 2.4, 6.8, 2.8, 3.3)
    s.door(h.x - 2.4, h.y0)
    s.window(h.x - 0.4, h.y0, 1.0, 1.6, 1.2)
    s.sign('HYDRO LAB', h.x + 1.8, h.y0, 2.8, 2.4)
    s.lamp(h.x + 1.8, h.y0, 2.2)
    s.side_window(h.x1, h.y, 1.0, 1.2, 1.2)
    # Towing tank: the carriage runs on rails along both walls and tows a hull model.
    s.basin(-0.4, -1.2, 10.8, 2.8, 0.7, WATER)
    for py in (-2.5, 0.1):
        s.box(-0.4, py, 0.7, 10.6, 0.12, 0.06, STEEL)
    for py in (-2.5, 0.1):
        s.box(2.2, py, 0.76, 0.7, 0.26, 0.5, DARK)
    s.box(2.2, -1.2, 1.26, 0.9, 3.0, 0.3, YELLOW)
    s.box(2.2, -1.2, 1.56, 0.8, 1.0, 0.45, '#c9ccc8')
    s.tube((2.2, -1.2, 1.26), (2.2, -1.2, 0.7), 0.04, STEEL, 6)
    s.hull(2.2, -1.2, 0.38, 2.8, 0.62, 0.42, WHITE, '#d9d4c4', RED, RED)
    for k in range(5):
        s.box(0.6 - k * 0.55, -1.2, 0.58, 0.3, 0.7 + k * 0.3, 0.01, '#9fc4cf')
    # Wave maker at the far end.
    s.box(-5.4, -1.2, 0.58, 0.25, 2.2, 0.7, '#6d7a80')
    s.box(-5.6, -1.2, 0.7, 0.5, 1.2, 1.0, DARK)


def underwater_systems_ii(s):
    c = s.house(3.6, 2.2, 3.4, 2.2, 2.6, wall='#3f5868', roof='#2f4450', eave=0.05, slab=0.12)
    s.sign('SUBSEA', c.x - 0.3, c.y0, 1.9, 2.2, 0.5, TEAL_SIGN)
    s.door(c.x + 1.1, c.y0, 0.8, 2.0, '#33495a')
    s.side_window(c.x1, c.y, 1.0, 1.0, 0.9, 1)
    # Deep test pool with an A-frame lowering a submersible.
    s.basin(-2.0, -0.4, 6.4, 4.6, 0.8, DEEP_WATER)
    for k in range(3):
        s.box(-2.0, -0.4 - 0.5 * k, 0.67, 4.0 - k * 1.1, 0.6, 0.01, '#6f9fb0')
    for py in (-1.7, 0.9):
        s.box(1.75, py, 0, 0.5, 0.5, 0.85, DARK)
        s.tube((1.75, py, 0.85), (-0.4, py, 3.9), 0.1, YELLOW, 10)
        s.tube((2.9, py, 0.2), (0.7, py, 2.4), 0.06, '#c9ccc8', 8)
        s.box(2.9, py, 0, 0.4, 0.4, 0.2, DARK)
    s.tube((-0.4, -1.8, 3.9), (-0.4, 1.0, 3.9), 0.12, YELLOW, 10)
    s.box(-0.4, -0.4, 3.65, 0.3, 0.3, 0.25, DARK)
    s.tube((-0.4, -0.4, 3.65), (-0.4, -0.4, 2.05), 0.02, DARK, 4)
    s.tube((-1.5, -0.4, 1.5), (0.7, -0.4, 1.5), 0.5, YELLOW, 18, 0.38)
    s.cylinder(-0.4, -0.4, 1.85, 0.25, 0.25, '#2f4450', 14)
    s.box(-1.3, -0.4, 0.95, 0.12, 0.9, 0.25, '#e5a53a')
    s.tube((0.7, -0.4, 1.5), (0.95, -0.4, 1.5), 0.34, '#86b9c8', 14)
    for py in (-0.75, -0.05):
        s.box(-0.4, py, 0.95, 1.6, 0.08, 0.1, DARK)
    # Umbilical reel on its frame, paying out to the A-frame.
    s.box(4.0, -1.9, 0, 1.5, 1.0, 0.12, DARK)
    s.tube((3.5, -1.9, 0.85), (4.5, -1.9, 0.85), 0.62, '#d8a13c', 22)
    s.tube((3.6, -1.9, 0.85), (4.4, -1.9, 0.85), 0.65, '#2f3b40', 22)
    for px in (3.4, 4.6):
        s.box(px, -1.9, 0.12, 0.1, 0.6, 0.78, STEEL)
    s.tube((3.6, -1.9, 1.5), (-0.25, -0.4, 3.75), 0.025, '#e38a2f', 5)


def logistics(s):
    h = s.house(-1.8, 2.5, 8.0, 2.8, 4.0)
    s.box(-1.8, 0.55, 0, 8.0, 1.1, 1.1, CONCRETE)
    for dx in (-2.2, 1.4):
        s.box(h.x + dx, h.y0 - 0.03, 1.1, 2.6, 0.06, 2.1, FRAME)
        s.box(h.x + dx, h.y0 - 0.06, 1.1, 2.4, 0.05, 2.0, '#5a5f60')
        for k in range(1, 7):
            s.box(h.x + dx, h.y0 - 0.09, 1.1 + 2.0 * k / 7, 2.4, 0.02, 0.03, '#3f4344')
        for bx in (-0.95, 0.95):
            s.box(h.x + dx + bx, -0.03, 0.35, 0.25, 0.06, 0.6, '#2d3032')
    s.sign('SUPPLY DESK', h.x - 0.4, h.y0, 3.62, 3.0, 0.5)
    s.lamp(h.x + 3.1, h.y0, 3.4)
    for k, px in enumerate((-4.6, -3.4)):
        z = s.pallet(px, 0.55, 1.1, 1.0, 0.8)
        s.box(px, 0.55, z, 0.9, 0.7, 0.6 - k * 0.15, '#b8955f')
    # Box truck backed onto the dock.
    tx = h.x + 1.4
    s.box(tx, -1.6, 0.35, 2.1, 3.6, 0.2, DARK)
    s.box(tx, -1.35, 0.55, 2.3, 2.7, 2.1, WHITE)
    s.box(tx + 1.16, -1.35, 1.6, 0.02, 2.4, 0.35, BLUE)
    s.box(tx, -3.25, 0.45, 2.2, 1.0, 1.65, '#c8ced0')
    s.box(tx, -3.76, 1.3, 1.9, 0.02, 0.6, '#5c7e93')
    s.box(tx + 1.11, -3.4, 1.3, 0.02, 0.5, 0.5, '#5c7e93')
    for wy in (-0.7, -3.2):
        for wx in (-1.0, 1.0):
            s.tube((tx + wx - 0.15, wy, 0.42), (tx + wx + 0.15, wy, 0.42), 0.42, '#2d3032', 14)
    s.mark(4.3, -1.2, 2.6, 0.12, '#d9c46a')
    s.mark(4.3, -2.8, 2.6, 0.12, '#d9c46a')
    z = s.pallet(4.4, -2.0)
    s.box(4.4, -2.0, z, 1.0, 0.8, 0.9, '#b8955f')
    s.box(4.4, -2.41, z + 0.4, 0.3, 0.02, 0.2, WHITE)


def condition_monitoring(s):
    h = s.house(-4.0, 2.5, 3.2, 2.0, 2.8)
    s.sign('CRANE SENSORS', h.x, h.y0, 2.25, 2.8, 0.45)
    s.door(h.x - 0.9, h.y0, 0.8, 1.7)
    s.window(h.x + 0.7, h.y0, 1.0, 0.9, 0.8, 1)
    s.side_window(h.x1, h.y, 1.0, 0.9, 0.8, 1)
    # Portal crane on its rails, with sensor boxes on the legs, girders and trolley.
    s.box(1.0, -0.4, -0.01, 9.6, 4.6, 0.02, PAVING)
    for py in (-2.1, 1.3):
        s.box(1.0, py, 0, 9.4, 0.16, 0.08, '#6d7275')
    for py in (-2.1, 1.3):
        for px in (0.6, 2.8):
            s.box(px, py, 0.08, 0.3, 0.3, 3.5, YELLOW)
        s.box(1.7, py, 0.08, 2.8, 0.6, 0.35, '#b89439')
    for px in (0.6, 2.8):
        s.box(px, -0.4, 3.58, 0.4, 4.0, 0.45, YELLOW)
    s.box(1.7, -0.7, 4.03, 2.6, 0.9, 0.4, '#b89439')
    s.tube((1.7, -0.7, 4.03), (1.7, -0.7, 1.8), 0.02, DARK, 4)
    s.box(1.7, -0.7, 1.5, 0.3, 0.3, 0.3, DARK)
    s.box(1.7, -0.7, 0.08, 1.4, 1.0, 0.5, '#7d8d9c')
    for px, py, pz in ((0.6, -2.35, 2.7), (2.8, -2.35, 1.6), (0.6, -2.65, 3.8), (2.2, -1.2, 4.2)):
        s.box(px, py, pz, 0.3, 0.2, 0.3, '#2f6fa8')
        s.box(px, py - 0.11, pz + 0.19, 0.06, 0.02, 0.06, '#8fe39f')
    s.pipe([(2.8, -2.5, 1.6), (2.8, -2.5, 0.2), (4.4, -2.5, 0.2), (4.4, -2.15, 0.2)], 0.03, DARK, 6)
    # Cabinet with a vibration trace on its screen.
    s.box(4.6, -1.8, 0, 1.4, 0.7, 1.9, '#d7dad6')
    s.box(4.6, -1.8, 1.9, 1.5, 0.8, 0.08, '#a9aea9')
    trace = Image.new('RGBA', (360, 220), '#1d2a30')
    draw = ImageDraw.Draw(trace)
    draw.line(
        [
            (10 + k * 6, 110 - 55 * math.sin(k * 0.55) * math.exp(-(((k - 26) / 18) ** 2)) - 8 * math.sin(k * 2.1))
            for k in range(58)
        ],
        fill='#7fe0a0',
        width=9,
    )
    draw.line([(10, 40), (350, 40)], fill='#e0784b', width=5)
    s.card(trace, (4.3, -2.17, 1.3), 0.75, 0.46)
    s.box(5.05, -2.16, 1.15, 0.14, 0.02, 0.14, '#8fd18f')
    s.box(5.05, -2.16, 0.9, 0.14, 0.02, 0.14, '#f3d36b')


def digital_trial_checklists(s):
    # Quay edge with a boat alongside, the trials booth and a checklist kiosk.
    s.box(0.0, 1.25, -0.3, 12.0, 5.5, 0.3, GROUND)
    s.box(0.0, -1.45, -0.95, 12.0, 0.1, 0.65, '#8f8f87')
    s.box(0.0, -2.75, -0.95, 12.0, 2.5, 0.3, DEEP_WATER)
    s.mark(0.0, -1.3, 12.0, 0.14, '#d9c46a')
    for px in (-4.0, 2.8):
        s.bollard(px, -1.15)
    s.hull(-0.8, -2.75, -1.0, 6.0, 2.0, 1.3, WHITE, '#d9d4c4', '#7b4a42', '#3f5f8a')
    s.box(-1.5, -2.75, 0.3, 2.2, 1.3, 0.75, WHITE)
    s.box(-1.5, -3.41, 0.55, 2.0, 0.02, 0.3, '#3d5664')
    s.box(-0.39, -2.75, 0.55, 0.02, 1.1, 0.3, '#3d5664')
    s.box(-1.7, -2.75, 1.05, 1.6, 1.2, 0.07, '#c9ccc8')
    s.cylinder(-1.9, -2.75, 1.12, 0.04, 0.8, STEEL, 6)
    s.tube((-4.0, -1.15, 0.45), (-3.65, -2.0, 0.3), 0.02, '#d7c49a', 4)
    s.tube((2.8, -1.15, 0.45), (1.6, -2.0, 0.3), 0.02, '#d7c49a', 4)
    h = s.house(-3.2, 2.4, 4.6, 2.6, 3.0)
    s.door(h.x - 1.4, h.y0)
    s.window(h.x + 0.6, h.y0, 1.0, 1.6, 1.1)
    s.sign('SEA TRIALS', h.x + 0.3, h.y0, 2.55, 2.8)
    s.lamp(h.x1 - 0.3, h.y0, 2.45)
    s.side_window(h.x1, h.y, 1.0, 1.0, 1.1, 1)
    s.cylinder(h.x + 1.6, h.y + 0.6, h.top, 0.05, 1.4, STEEL, 8)
    s.box(h.x + 1.6, h.y + 0.6, h.top + 1.3, 0.9, 0.12, 0.08, DARK)
    # Kiosk and a board with the checklist.
    s.box(2.4, 1.2, 0, 0.5, 0.4, 1.1, '#5d7580')
    s.tilted(2.4, 1.08, 1.1, 0.9, 0.6, 0.3, '#2f3b40', 0.06)
    board = Image.new('RGBA', (300, 300), '#f0f2ef')
    draw = ImageDraw.Draw(board)
    for k in range(5):
        y = 40 + k * 52
        draw.rectangle([24, y, 58, y + 34], outline='#2f3b40', width=5)
        if k < 3:
            draw.line([(30, y + 18), (40, y + 28), (56, y + 4)], fill='#3c9a55', width=8)
        draw.rectangle([76, y + 10, 270 - k * 18, y + 24], fill='#9aa5aa')
    s.box(4.4, 0.8, 0, 0.12, 0.12, 2.6, STEEL)
    s.box(4.4, 0.8, 1.1, 1.4, 0.08, 1.5, DARK)
    s.card(board, (4.4, 0.75, 1.85), 1.3, 1.4)


digital_trial_checklists.plate = None


def structure_analysis(s):
    h = s.house(-3.4, 2.5, 5.0, 2.6, 3.4)
    s.roller_door(h.x - 1.3, h.y0, 2.0, 2.6)
    s.sign('STRUCTURES LAB', h.x + 0.8, h.y0, 2.9, 2.9)
    s.window(h.x + 1.3, h.y0, 1.0, 1.2, 1.1)
    s.side_window(h.x1, h.y, 1.0, 1.2, 1.1)
    # Reaction frame and actuator pressing a stiffened hull panel.
    fx, fy = 2.7, -1.8
    s.box(fx, fy, 0, 4.6, 2.6, 0.2, '#8f9497')
    for px in (fx - 1.8, fx + 1.8):
        for py in (fy - 0.8, fy + 0.8):
            s.box(px, py, 0.2, 0.32, 0.32, 2.9, '#3f5f8a')
        s.box(px, fy, 2.75, 0.4, 2.0, 0.35, '#3f5f8a')
    for py in (fy - 0.8, fy + 0.8):
        s.box(fx, py, 3.1, 4.0, 0.36, 0.4, '#3f5f8a')
    s.box(fx, fy, 3.1, 0.9, 2.0, 0.4, '#36547c')
    s.cylinder(fx, fy, 2.1, 0.24, 1.0, STEEL, 16)
    s.cylinder(fx, fy, 1.55, 0.13, 0.55, '#c9ccc8', 12)
    s.box(fx, fy, 1.42, 0.8, 0.8, 0.13, DARK)
    for px in (fx - 1.4, fx + 1.4):
        s.box(px, fy, 0.2, 0.35, 1.6, 0.6, DARK)
    # Panel coloured as a stress plot: high at the load, low at the supports.
    colors = (
        '#3b6fb6',
        '#3fa1b3',
        '#69b56b',
        '#d7c64a',
        '#e0883c',
        '#d24b3a',
        '#e0883c',
        '#d7c64a',
        '#69b56b',
        '#3fa1b3',
        '#3b6fb6',
    )
    for k, color in enumerate(colors):
        s.box(fx - 1.65 + k * 0.3 + 0.15, fy, 0.8, 0.3, 1.8, 0.08, color)
    for py in (fy - 0.5, fy, fy + 0.5):
        s.box(fx, py, 0.88, 3.3, 0.05, 0.14, '#8d9295')
    # Data logger on a trolley, wired to the panel.
    s.box(-1.4, -2.3, 0, 1.0, 0.7, 0.9, '#5d7580')
    s.tilted(-1.4, -2.35, 0.9, 1.0, 0.5, 0.25, '#2f3b40', 0.05)
    for wx in (-1.8, -1.0):
        s.cylinder(wx, -2.0, 0, 0.08, 0.08, DARK, 8)
    s.pipe([(-0.9, -2.3, 0.7), (0.4, -2.3, 0.7), (0.4, -1.9, 0.85), (1.05, -1.9, 0.85)], 0.02, '#e38a2f', 5)


def supercomputer(s):
    # Container data centre with roof fans, dry coolers and a cable tray.
    h = s.house(-1.4, 1.2, 8.6, 3.0, 3.0, wall=WALL_LIGHT, roof='#9a9e9b', eave=0.08, slab=0.16)
    for k in range(1, 6):
        s.box(h.x0 + k * 8.6 / 6, h.y0 - 0.03, 0.1, 0.08, 0.06, 2.8, '#b3afa5')
    s.door(h.x - 3.4, h.y0, 1.0, 2.3, '#7f8a8e')
    s.box(h.x - 0.6, h.y0 - 0.03, 0.3, 1.6, 0.06, 2.1, FRAME)
    s.box(h.x - 0.6, h.y0 - 0.06, 0.35, 1.5, 0.05, 2.0, '#26323a')
    for k in range(3):
        s.box(h.x - 1.1 + k * 0.5, h.y0 - 0.08, 0.45, 0.36, 0.02, 1.8, '#1b2229')
        for j in range(6):
            s.box(
                h.x - 1.05 + k * 0.5,
                h.y0 - 0.09,
                0.6 + j * 0.28,
                0.08,
                0.01,
                0.05,
                '#58c4e0' if (j + k) % 2 else '#7fe0a0',
            )
    s.sign('DATA CENTER', h.x + 2.2, h.y0, 2.35, 3.0)
    for k in range(4):
        px = h.x0 + 1.2 + k * 2.0
        s.box(px, h.y, h.top, 1.6, 1.6, 0.5, '#8b9295')
        s.cylinder(px, h.y, h.top + 0.5, 0.62, 0.04, '#3a4044', 20)
        s.box(px, h.y, h.top + 0.54, 1.24, 0.05, 0.02, '#6f7679')
        s.box(px, h.y, h.top + 0.54, 0.05, 1.24, 0.02, '#6f7679')
    # Dry coolers on a slab and the cable tray into the hall.
    s.box(3.8, -1.6, 0, 3.0, 2.2, 0.15, CONCRETE)
    for px in (3.1, 4.5):
        s.box(px, -1.6, 0.15, 1.2, 1.8, 1.0, '#9ba4a7')
        for py in (-2.05, -1.15):
            s.cylinder(px, py, 1.15, 0.45, 0.04, '#3a4044', 18)
    s.pipe([(3.1, -0.7, 0.9), (3.1, -0.2, 0.9), (h.x1 + 0.02, -0.2, 0.9)], 0.12, STEEL, 10)
    s.box(-1.4, -0.6, 0, 8.6, 0.4, 0.06, '#6d7275')
    s.mark(-1.0, -2.6, 6.0, 0.14, '#d9c46a')
    s.box(-4.4, -2.0, 0, 1.6, 1.0, 1.4, '#c9ccc8')
    s.box(-4.4, -2.51, 0.3, 1.2, 0.02, 0.6, '#3c5e83')


SCENES = {
    f.__name__: f
    for f in (
        energy_management,
        water_reuse,
        preventive_maintenance,
        quality_methods,
        ergonomic_workstations,
        waste_prevention,
        workflow,
        advanced_recycling,
        cutting_optimization,
        low_voc_coatings,
        closed_loop_rinse,
        warehouse_traceability,
        fire_detection,
        flow_analysis,
        underwater_systems_ii,
        logistics,
        condition_monitoring,
        digital_trial_checklists,
        structure_analysis,
        supercomputer,
    )
}


# Rendering ---------------------------------------------------------------------------------


class Renderer:
    def __init__(self):
        loadPrcFileData(
            '',
            f"""
window-type offscreen
win-size {WIN_W} {WIN_H}
framebuffer-alpha 1
framebuffer-multisample 1
multisamples 8
textures-power-2 none
audio-library-name null
sync-video 0
""",
        )
        from direct.showbase.ShowBase import ShowBase

        self.base = ShowBase()
        self.base.disableMouse()
        self.base.setBackgroundColor(0, 0, 0, 0)
        self.base.render.setAntialias(AntialiasAttrib.MMultisample)
        lens = OrthographicLens()
        lens.setFilmSize(WIN_W / (PPM * SS), WIN_H / (PPM * SS))
        lens.setNearFar(1.0, 400.0)
        self.base.cam.node().setLens(lens)
        self.base.camera.setHpr(HEADING, -ELEVATION, 0)
        quat = self.base.camera.getQuat()
        self.right, self.up, self.forward = quat.getRight(), quat.getUp(), quat.getForward()

    def render(self, scene):
        root = NodePath('scene')
        points = [p for face, _ in scene.mesh.faces for p in face]
        scene.mesh.attach_mesh(root, 'scene')
        for maker, tex, (x, y, z), face in scene.cards:
            card = root.attachNewNode(maker.generate())
            card.setPos(x, y, z)
            if face == 'side':
                card.setH(90)
            card.setTexture(tex)
            card.setTransparency(TransparencyAttrib.MNone)
            k = FRONT_SHADE if face == 'front' else SIDE_SHADE
            card.setColorScale(k, k, k, 1)
        xs = [sum(a * b for a, b in zip(p, self.right)) for p in points]
        ys = [sum(a * b for a, b in zip(p, self.up)) for p in points]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        assert max(xs) - min(xs) < WIN_W / (PPM * SS) * 0.98 and max(ys) - min(ys) < WIN_H / (PPM * SS) * 0.98
        center = self.right * cx + self.up * cy
        self.base.camera.setPos(center - self.forward * 200.0)
        root.reparentTo(self.base.render)
        for _ in range(2):
            self.base.graphicsEngine.renderFrame()
        shot = PNMImage()
        self.base.win.getScreenshot(shot)
        root.removeNode()
        stream = StringStream()
        shot.write(stream, 'shot.png')
        raw = Image.open(io.BytesIO(stream.getData())).convert('RGBA')
        # Multisampled edges come out blended with the clear colour, i.e. premultiplied.
        raw = Image.frombytes('RGBa', raw.size, raw.tobytes())
        box = raw.getchannel('a').point(lambda v: 255 if v > 0 else 0).getbbox()
        assert box[0] > SS and box[1] > SS and box[2] < raw.width - SS and box[3] < raw.height - SS, box
        left, top = box[0] // SS * SS, box[1] // SS * SS
        right, bottom = -(-box[2] // SS) * SS, -(-box[3] // SS) * SS
        image = raw.crop((left, top, right, bottom)).reduce(SS)
        scale = min(1.0, MAX_W / image.width, MAX_H / image.height)
        if scale < 1.0:
            image = image.resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS)
        image = image.convert('RGBA')
        bbox = image.getchannel('A').getbbox()
        return image.crop(bbox)


def build_atlas(images):
    rows = -(-len(images) // COLUMNS)
    atlas = Image.new('RGBA', (CELL_W * COLUMNS, CELL_H * rows), (0, 0, 0, 0))
    regions = {}
    for i, (key, image) in enumerate(images.items()):
        col, row = i % COLUMNS, i // COLUMNS
        x = col * CELL_W + (CELL_W - image.width) // 2
        y = row * CELL_H + (CELL_H - image.height) // 2
        atlas.alpha_composite(image, (x, y))
        regions[f'research-topic-{key}'] = (x, y, image.width, image.height)
    return atlas, regions


def write_outputs(atlas, regions):
    buffer = io.BytesIO()
    atlas.save(buffer, 'PNG', optimize=True)
    (ROOT / 'src/assets/atlas/research.b85').write_bytes(base64.b85encode(buffer.getvalue()))
    lines = [
        '"""Illustrations of the research topics and the research computer, drawn as yard installations.',
        '',
        'Generated by tools/research_art.py; regions are (x, y, width, height) in atlas/research.b85.',
        '"""',
        '',
        'RESEARCH_ART_REGIONS = {',
    ]
    lines += [f"    '{key}': {bounds}," for key, bounds in regions.items()]
    lines += ['}', '']
    (ROOT / 'src/yard_sim/ui/research_art_regions.py').write_text('\n'.join(lines))


def contact_sheet(images, path):
    sheet = Image.new('RGB', (CELL_W * 4, (CELL_H + 18) * -(-len(images) // 4)), 'white')
    draw = ImageDraw.Draw(sheet)
    for i, (key, image) in enumerate(images.items()):
        x, y = (i % 4) * CELL_W, (i // 4) * (CELL_H + 18)
        sheet.paste(image, (x + (CELL_W - image.width) // 2, y + (CELL_H - image.height) // 2), image)
        draw.text((x + 6, y + CELL_H), key, fill='#333333')
    sheet.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--only', default='', help='comma-separated scene keys to render (no atlas is written)')
    parser.add_argument('--sheet', type=Path, help='directory for a contact sheet and single images')
    args = parser.parse_args()
    keys = [k for k in args.only.split(',') if k] or list(SCENES)
    renderer = Renderer()
    images = {}
    for key in keys:
        scene = Scene(getattr(SCENES[key], 'plate', (12.0, 8.0)))
        SCENES[key](scene)
        images[key] = renderer.render(scene)
        print(f'{key:28s} {images[key].width:4d} x {images[key].height:3d}')
    if args.sheet:
        args.sheet.mkdir(parents=True, exist_ok=True)
        contact_sheet(images, args.sheet / 'research_art_sheet.png')
        for key, image in images.items():
            image.save(args.sheet / f'{key}.png')
    if not args.only:
        write_outputs(*build_atlas(images))


if __name__ == '__main__':
    main()
