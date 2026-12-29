"""Occasional coastal overflights, independent of yard work and campaign time."""

from dataclasses import dataclass
from math import cos, radians, sin, tau

from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.lighting import night_lamp_gain


@dataclass(frozen=True)
class Flyby:
    kind: str
    midpoint: float
    seconds: float
    center: tuple
    course: float


# Courses are measured clockwise from world north. The large aircraft stay
# offshore and well above the cranes. The orthographic scene uses compressed scale.
FLYBYS = (
    Flyby('Coastal propeller plane', 53.0, 32.0, (4.0, -7.0, 34.0), 60.0),
    Flyby('Twin-engine airliner', 190.0, 19.0, (23.0, -24.0, 58.0), 252.0),
    Flyby('Four-engine freighter', 350.0, 21.0, (22.0, -28.0, 60.0), 69.0),
)
PERIOD = 487.0
PROP_WEATHER_HOLDS = {'storm', 'strong_winds', 'heavy_rain', 'fog', 'snow', 'moderate_snow', 'very_heavy_snow'}


def _fuselage(mesh, sections, palette, cockpit, cabin=()):
    """Loft transverse ellipses, with glazing and livery on the actual skin."""
    shell, belly, stripe = palette
    glass = '365564'
    count = 24
    rings = []
    for y, width, height, center in sections:
        rings.append([(width * cos(tau * i / count), y, center + height * sin(tau * i / count)) for i in range(count)])
    for segment, (aft, fore) in enumerate(zip(rings, rings[1:])):
        for i in range(count):
            angle = tau * (i + 0.5) / count
            height = sin(angle)
            color = belly if height < -0.25 else stripe if height < 0.05 else shell
            quad = (aft[i], fore[i], fore[(i + 1) % count], aft[(i + 1) % count])
            if segment == cockpit and height > 0.20:
                color = glass
                if i in (count // 4 - 1, count // 4):
                    # Only the inner sliver of each pane forms the windshield post.
                    aft1, fore1, fore2, aft2 = quad
                    fraction = 0.87 if i == count // 4 - 1 else 0.13
                    split_a = tuple(a + (b - a) * fraction for a, b in zip(aft1, aft2))
                    split_f = tuple(a + (b - a) * fraction for a, b in zip(fore1, fore2))
                    mesh.face((aft1, fore1, split_f, split_a), glass if fraction > 0.5 else shell)
                    mesh.face((split_a, split_f, fore2, aft2), shell if fraction > 0.5 else glass)
                    continue
            elif segment in cabin and 0.1 < height < 0.75:
                color = glass
            mesh.face(quad, color)
    mesh.face(rings[0], belly)
    mesh.face(rings[-1][::-1], shell)


def _wing_pair(mesh, sections, base, tip, *, tip_panels=1):
    """Use a thick leading edge and a fine trailing edge on each lifting surface."""
    for side in (-1, 1):
        previous = None
        for station, (x, leading, trailing, z) in enumerate(sections):
            chord = leading - trailing
            thick = min(0.14, chord * 0.065)
            ring = [
                (side * x, leading - u * chord, z + h * thick)
                for u, h in ((0.0, 0.0), (0.12, 0.78), (0.36, 1.0), (1.0, 0.0), (0.22, -0.53))
            ]
            color = tip if station >= len(sections) - tip_panels else base
            if previous:
                for i in range(len(ring)):
                    j = (i + 1) % len(ring)
                    face = (previous[i], ring[i], ring[j], previous[j])
                    mesh.face(face if side < 0 else face[::-1], color)
            previous = ring
        mesh.face(ring if side < 0 else ring[::-1], tip)


def _fin(mesh, sections, colors):
    """Three-dimensional tapered fin; split the tip to carry the fleet colors."""
    prev = None
    for (z, leading, trailing, width), color in zip(sections, colors):
        section = (
            (0.0, leading, z),
            (-width, leading * 0.70 + trailing * 0.30, z),
            (-width * 0.36, trailing, z),
            (width * 0.36, trailing, z),
            (width, leading * 0.70 + trailing * 0.30, z),
        )
        if prev:
            for i in range(len(section)):
                j = (i + 1) % len(section)
                mesh.face((prev[i], prev[j], section[j], section[i]), color)
        prev = section
    mesh.face(prev, colors[-1])


def _small_plane(mesh, node):
    cream, red, gold = 'F4E9CA', 'B74637', 'DEA554'
    sections = (
        (-2.27, 0.065, 0.09, 0.16),
        (-1.88, 0.14, 0.15, 0.13),
        (-0.83, 0.29, 0.26, 0.08),
        (-0.49, 0.37, 0.38, 0.07),
        (-0.12, 0.40, 0.42, 0.06),
        (-0.035, 0.40, 0.42, 0.06),
        (0.52, 0.40, 0.40, 0.06),
        (0.87, 0.355, 0.27, -0.015),
        (1.60, 0.31, 0.25, -0.035),
        (1.90, 0.26, 0.20, -0.03),
        (2.01, 0.19, 0.15, -0.03),
    )
    _fuselage(mesh, sections, (cream, red, gold), cockpit=6, cabin=(3, 5))
    wing = (
        (0.0, 0.62, -0.54, 0.425),
        (2.35, 0.61, -0.48, 0.46),
        (2.79, 0.58, -0.40, 0.48),
        (3.13, 0.53, -0.30, 0.51),
        (3.23, 0.41, -0.19, 0.53),
    )
    _wing_pair(mesh, wing, red, cream)
    _wing_pair(mesh, ((0.0, -1.42, -2.14, 0.20), (0.85, -1.62, -2.14, 0.23), (1.12, -1.81, -2.10, 0.25)), cream, red)
    _fin(
        mesh,
        (
            (0.15, -1.27, -2.18, 0.075),
            (0.66, -1.58, -2.21, 0.045),
            (0.91, -1.71, -2.23, 0.032),
            (1.01, -1.78, -2.21, 0.022),
        ),
        (cream, red, cream, red),
    )
    for side in (-1, 1):
        mesh.add_tube((side * 0.32, 0.12, -0.22), (side * 1.89, 0.16, 0.47), 0.039, cream, 8)
        mesh.add_tube((side * 0.23, -0.02, -0.20), (side * 0.56, -0.11, -0.61), 0.043, '687377', 8)
        mesh.add_tube((side * 0.49, -0.11, -0.62), (side * 0.64, -0.11, -0.62), 0.15, '354148', 12)
    mesh.add_tube((0.0, 1.32, -0.18), (0.0, 1.31, -0.57), 0.043, '667579', 8)
    mesh.add_tube((-0.073, 1.31, -0.57), (0.073, 1.31, -0.57), 0.13, '354148', 12)
    rotor = node.attachNewNode('Turning propeller')
    rotor.setPos(0.0, 2.04, -0.03)
    blades = _HarborMesh()
    for side in (-1, 1):
        blades.add_tube((0.0, 0.0, 0.0), (0.085 * side, 0.0, 0.61 * side), 0.075, '35434B', 8, 0.043)
        blades.add_tube((0.085 * side, 0.0, 0.61 * side), (0.09 * side, 0.0, 0.69 * side), 0.043, gold, 8, 0.029)
    blades.add_tube((0.0, -0.07, 0.0), (0.0, 0.18, 0.0), 0.145, cream, 12, 0.033)
    blades.attach_mesh(rotor, 'Two-blade propeller and spinner')
    return wing[-1], (-2.20, 1.01), rotor


def _passenger_windows(mesh):
    # The cylindrical cabin has a constant section along the two window rows.
    for side in (-1, 1):
        for i in range(18):
            y = -2.31 + i * 0.285
            points = []
            for dy, theta in (
                (0.058, 32.0),
                (-0.058, 32.0),
                (-0.075, 28.0),
                (-0.075, 17.0),
                (-0.056, 13.0),
                (0.056, 13.0),
                (0.075, 17.0),
                (0.075, 28.0),
            ):
                t = radians(theta)
                points.append((side * (0.565 * cos(t) + 0.008), y + dy, 0.055 + 0.57 * sin(t)))
            mesh.face(points if side > 0 else points[::-1], '33525F')


def _engine(mesh, side, station, wing, radius, length, color):
    # Locate the pylon on the airfoil itself even where the wing bends or sweeps.
    for inner, outer in zip(wing, wing[1:]):
        if station <= outer[0]:
            u = (station - inner[0]) / (outer[0] - inner[0])
            leading, trailing, z = (inner[i] + u * (outer[i] - inner[i]) for i in (1, 2, 3))
            break
    x = side * station
    y = leading + (trailing - leading) * 0.18
    axis = z - radius * 1.47
    # Longitudinal nacelle profile. A recessed intake and spinner catch the light.
    front = y + length * 0.62
    back = front - length
    for start, end, r1, r2, tone in (
        (back, back + length * 0.22, 0.58, 0.92, '778997'),
        (back + length * 0.22, front - length * 0.18, 0.92, 1.0, color),
        (front - length * 0.18, front, 1.0, 0.94, 'B6C5CB'),
    ):
        mesh.add_tube((x, start, axis), (x, end, axis), radius * r1, tone, 16, radius * r2)
    mesh.add_tube((x, front, axis), (x, front + 0.009, axis), radius * 0.78, '354855', 16)
    mesh.add_tube((x, front + 0.009, axis), (x, front + 0.043, axis), radius * 0.24, 'A4B3B7', 10, 0.02)
    mesh.add_box(x, y - 0.07, axis + radius * 0.55, 0.14, length * 0.49, z - axis - radius * 0.55 + 0.035, 'A7B3B5')


def _jet(mesh, cargo):
    if cargo:
        shell, belly, paint = 'DBE1DF', '6D7B84', 'BF7139'
        sections = (
            (-5.20, 0.10, 0.12, 0.43),
            (-4.55, 0.25, 0.25, 0.40),
            (-3.52, 0.51, 0.50, 0.30),
            (-2.72, 0.74, 0.72, 0.16),
            (-2.01, 0.77, 0.77, 0.11),
            (2.39, 0.77, 0.77, 0.11),
            (3.24, 0.75, 0.70, 0.09),
            (3.76, 0.66, 0.58, 0.04),
            (4.20, 0.57, 0.41, -0.07),
            (4.63, 0.40, 0.30, -0.13),
            (4.90, 0.19, 0.17, -0.13),
            (4.98, 0.06, 0.065, -0.13),
        )
        _fuselage(mesh, sections, (shell, belly, paint), cockpit=7)
        wing = (
            (0.06, 1.52, -1.66, 0.68),
            (1.88, 1.12, -1.42, 0.70),
            (4.93, -0.62, -1.65, 0.81),
            (5.55, -0.89, -1.63, 0.85),
            (5.76, -1.08, -1.57, 0.87),
        )
        _wing_pair(mesh, wing, 'B0BDC1', paint, tip_panels=2)
        _fin(
            mesh,
            (
                (0.32, -2.63, -4.71, 0.16),
                (1.20, -3.45, -4.83, 0.115),
                (2.05, -4.10, -4.92, 0.075),
                (2.23, -4.29, -4.92, 0.06),
            ),
            (shell, belly, paint, shell),
        )
        _wing_pair(
            mesh, ((0.0, -4.02, -4.92, 1.96), (1.61, -4.47, -5.17, 1.98), (2.06, -4.73, -5.26, 2.01)), shell, paint
        )
        for side in (-1, 1):
            # External main gear fairings run along the freighter's lower sides.
            x = side * 0.63
            mesh.add_tube((x, -1.75, -0.29), (x, -1.13, -0.29), 0.08, belly, 12, 0.25)
            mesh.add_tube((x, -1.13, -0.29), (x, 0.77, -0.29), 0.25, belly, 12)
            mesh.add_tube((x, 0.77, -0.29), (x, 1.34, -0.29), 0.25, belly, 12, 0.055)
            # Crew escape door on the cylindrical forward fuselage.
            for y in (1.66, 2.14):
                points = [
                    (side * 0.77 * cos(radians(a)), y, 0.11 + 0.77 * sin(radians(a))) for a in (-14, 0, 15, 30, 45)
                ]
                for a, b in zip(points, points[1:]):
                    mesh.add_tube(a, b, 0.012, '7B8C92', 6)
            for angle in (-14, 45):
                xx = side * 0.77 * cos(radians(angle))
                zz = 0.11 + 0.77 * sin(radians(angle))
                mesh.add_tube((xx, 1.66, zz), (xx, 2.14, zz), 0.012, '7B8C92', 6)
            for station in (2.04, 3.98):
                _engine(mesh, side, station, wing, 0.30, 1.24, '8E9DA3')
        return wing[-1], (-4.88, 2.23), None
    shell, blue, trim = 'F0F1E9', '315879', '5599AE'
    sections = (
        (-5.12, 0.055, 0.07, 0.29),
        (-4.56, 0.20, 0.21, 0.23),
        (-3.54, 0.41, 0.42, 0.12),
        (-2.68, 0.54, 0.55, 0.06),
        (-2.43, 0.565, 0.57, 0.055),
        (2.70, 0.565, 0.57, 0.055),
        (3.27, 0.54, 0.53, 0.04),
        (3.59, 0.48, 0.46, 0.02),
        (3.97, 0.41, 0.32, -0.07),
        (4.34, 0.31, 0.23, -0.10),
        (4.60, 0.18, 0.15, -0.10),
        (4.74, 0.055, 0.055, -0.09),
    )
    _fuselage(mesh, sections, (shell, blue, trim), cockpit=7)
    _passenger_windows(mesh)
    wing = (
        (0.08, 1.56, -1.33, -0.28),
        (1.56, 0.66, -1.40, -0.18),
        (3.29, -0.45, -1.56, 0.03),
        (4.22, -1.03, -1.68, 0.19),
        (4.47, -1.22, -1.66, 0.26),
        (4.72, -1.53, -1.74, 0.78),
    )
    _wing_pair(mesh, wing, 'CBD4D4', blue)
    _fin(
        mesh,
        (
            (0.13, -2.52, -4.65, 0.13),
            (0.71, -3.13, -4.72, 0.105),
            (1.59, -3.86, -4.85, 0.072),
            (1.76, -4.02, -4.87, 0.05),
            (1.95, -4.20, -4.88, 0.035),
        ),
        (shell, blue, blue, trim, blue),
    )
    _wing_pair(
        mesh, ((0.0, -3.10, -4.58, 0.22), (1.54, -3.85, -4.75, 0.41), (1.91, -4.13, -4.80, 0.49)), 'CED5D2', blue
    )
    for side in (-1, 1):
        _engine(mesh, side, 1.65, wing, 0.33, 1.30, blue)
    return wing[-1], (-4.84, 1.95), None


def _build_aircraft(parent, index):
    node = parent.attachNewNode(FLYBYS[index].kind)
    mesh = _HarborMesh()
    wingtip, tail, rotor = _small_plane(mesh, node) if index == 0 else _jet(mesh, index == 2)
    mesh.attach_mesh(node, 'Fuselage, wings and tail')
    markers = _HarborMesh()
    x, leading, trailing, z = wingtip
    for side, color in ((-1, 'FF655F'), (1, '79EAA5')):
        markers.add_box(side * x, (leading + trailing) / 2, z, 0.08, 0.09, 0.07, color)
    markers.add_box(0.0, tail[0], tail[1], 0.08, 0.08, 0.07, 'FFF6DE')
    lights = markers.attach_mesh(node, 'Aircraft navigation lights')
    lights.setLightOff(2)
    node.hide()
    return node, rotor, lights


class AirTraffic:
    def __init__(self, parent):
        self.aircraft = [_build_aircraft(parent, i) for i in range(len(FLYBYS))]
        self.slot = None
        self.visible = None

    def update(self, t, sun, weather):
        cycle, phase = divmod(t, PERIOD)
        for index, flight in enumerate(FLYBYS):
            offset = phase - flight.midpoint
            if abs(offset) > flight.seconds / 2:
                continue
            node, rotor, lights = self.aircraft[index]
            slot = (cycle, index)
            if slot != self.slot:
                self._hide_active()
                self.slot = slot
                if index or weather not in PROP_WEATHER_HOLDS:
                    self.visible = index
                    node.show()
            if self.visible is not None:
                # The endpoints are beyond the widest overview. No teleport in view.
                track = radians(flight.course)
                distance = 440.0 * offset / flight.seconds
                x, y, z = flight.center
                node.setPos(x + distance * sin(track), y + distance * cos(track), z)
                node.setH(-flight.course)
                if rotor is not None:
                    rotor.setR(t * 1517.0)
                lights.show() if night_lamp_gain(sun) > 0.05 else lights.hide()
            return
        self._hide_active()
        self.slot = None

    def _hide_active(self):
        if self.visible is not None:
            self.aircraft[self.visible][0].hide()
            self.visible = None
