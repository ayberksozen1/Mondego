"""Small groups of coastal gulls crossing the harbor between quiet intervals."""

from math import atan2, cos, degrees, hypot, pi, sin, tau

from panda3d.core import Point2

from yard_sim.scene.geometry import _HarborMesh

# Times are scene seconds. Each route starts and finishes beyond the wide view.
# Midpoint, duration, direction, offshore Y, altitude, bend, number of gulls.
FLIGHTS = (
    (31.0, 46.0, 1, -24.0, 10.0, -7.0, 2),
    (143.0, 51.0, -1, -34.0, 14.0, 9.0, 3),
    (249.0, 42.0, 1, -20.0, 12.0, -8.0, 1),
)
PERIOD = 338.0
BAD_WEATHER = {'storm', 'strong_winds', 'heavy_rain', 'fog', 'snow', 'moderate_snow', 'very_heavy_snow'}


def _plumage(mesh, sections, grey_back=False):
    """Loft a body/head along the bird's forward (+Y) axis."""
    rings = []
    for y, width, height, z in sections:
        rings.append([(width * cos(tau * i / 12), y, z + height * sin(tau * i / 12)) for i in range(12)])
    for a, b in zip(rings, rings[1:]):
        for i in range(12):
            j = (i + 1) % 12
            upper = sin(tau * (i + 0.5) / 12)
            color = 'A6B0B1' if grey_back and upper > 0.55 else 'F2EFE4' if upper > -0.35 else 'DADDD4'
            mesh.face((a[i], b[i], b[j], a[j]), color)
    mesh.face(rings[0], 'DBDED7')
    mesh.face(rings[-1][::-1], 'F2EFE4')


def _wing(mesh, side, sections):
    """A cambered wing droops past the wrist and tapers into dark primary feathers."""
    rings = []
    for span, front, back, z, color in sections:
        chord = front - back
        ring = [
            (side * span, front, z),
            (side * span, front - chord * 0.32, z + chord * 0.12),
            (side * span, back, z - chord * 0.05),
            (side * span, front - chord * 0.3, z - chord * 0.13),
        ]
        if rings:
            prev = rings[-1]
            for i in range(4):
                j = (i + 1) % 4
                face = (prev[i], ring[i], ring[j], prev[j])
                tone = color if i < 2 else ('444B50' if color == '393F45' else 'D8DCD8')
                mesh.face(face if side < 0 else face[::-1], tone)
        rings.append(ring)
    mesh.face(rings[-1] if side < 0 else rings[-1][::-1], sections[-1][4])


def _bird(parent, wing_templates, body):
    node = parent.attachNewNode('Herring gull')
    body.instanceTo(node)
    wings = []
    for side, (upper_mesh, tip_mesh) in zip((-1, 1), wing_templates):
        upper = node.attachNewNode('Shoulder')
        upper.setPos(side * 0.066, -0.02, 0.055)
        upper_mesh.instanceTo(upper)
        tip = upper.attachNewNode('Wrist')
        tip.setPos(side * 0.39, 0.05, 0.065)
        tip_mesh.instanceTo(tip)
        wings.append((upper, tip))
    node.hide()
    return node, wings


class SeagullFlights:
    def __init__(self, parent):
        body = _HarborMesh()
        _plumage(
            body,
            (
                (-0.37, 0.02, 0.025, 0.008),
                (-0.21, 0.085, 0.075, 0.025),
                (-0.04, 0.125, 0.115, 0.008),
                (0.11, 0.105, 0.10, 0.018),
                (0.22, 0.067, 0.067, 0.07),
            ),
            grey_back=True,
        )
        _plumage(
            body,
            (
                (0.12, 0.044, 0.052, 0.09),
                (0.21, 0.085, 0.087, 0.11),
                (0.27, 0.078, 0.075, 0.12),
                (0.335, 0.046, 0.048, 0.095),
            ),
        )
        body.add_tube((0.0, 0.303, 0.094), (0.0, 0.425, 0.079), 0.035, 'C4994C', 8, 0.017)
        body.add_tube((0.0, 0.425, 0.079), (0.0, 0.439, 0.064), 0.017, 'A57540', 8, 0.006)
        for side in (-1, 1):
            body.add_tube((side * 0.065, 0.269, 0.131), (side * 0.076, 0.269, 0.131), 0.013, '293338', 8)
            # Pale, slightly splayed tail feathers lie flat in flight.
            tail = (
                (0.0, -0.18, 0.02),
                (side * 0.066, -0.19, 0.02),
                (side * 0.112, -0.49, -0.007),
                (0.0, -0.47, -0.012),
            )
            body.face(tail if side < 0 else tail[::-1], 'E6E7DA')
            body.face(tail[::-1] if side < 0 else tail, 'D8DAD1')
        template = body.attach_mesh(parent, 'Head, bill, mantle and fan tail')
        template.detachNode()
        wing_templates = []
        for side in (-1, 1):
            upper = _HarborMesh()
            _wing(
                upper,
                side,
                (
                    (0.0, 0.124, -0.142, 0.0, 'B0BBBA'),
                    (0.20, 0.153, -0.164, 0.036, 'A9B5B5'),
                    (0.39, 0.13, -0.114, 0.065, 'A6B1B1'),
                ),
            )
            arm = upper.attach_mesh(parent, 'Grey coverts')
            arm.detachNode()
            tip = _HarborMesh()
            _wing(
                tip,
                side,
                (
                    (0.0, 0.08, -0.164, 0.0, 'ADB7B7'),
                    (0.18, 0.018, -0.179, -0.014, 'A9B4B5'),
                    (0.31, -0.069, -0.188, -0.040, '818C90'),
                    (0.413, -0.150, -0.192, -0.068, '393F45'),
                    (0.430, -0.171, -0.193, -0.070, 'E2E5DA'),
                ),
            )
            hand = tip.attach_mesh(parent, 'Dark tipped outer wing')
            hand.detachNode()
            wing_templates.append((arm, hand))
        self.birds = [_bird(parent, wing_templates, template) for _ in range(max(f[-1] for f in FLIGHTS))]
        self.slot = None
        self.pass_id = None
        self.pause_start = None
        self.paused_time = 0.0

    def update(self, t, sun, weather, *, playing=True):
        if not playing:
            if self.pause_start is None:
                self.pause_start = t
            return
        if self.pause_start is not None:
            self.paused_time += max(0.0, t - self.pause_start)
            self.pause_start = None
        clock = t - self.paused_time
        cycle, phase = divmod(clock, PERIOD)
        for route, (mid, duration, direction, coast_y, height, bend, count) in enumerate(FLIGHTS):
            u = (phase - mid) / duration
            if abs(u) > 0.5:
                continue
            slot = int(cycle) * len(FLIGHTS) + route
            if slot != self.slot:
                self._hide_active()
                self.slot = slot
                if sun.daylight > 0.13 and weather not in BAD_WEATHER:
                    self.pass_id = slot
                    for i in range(count):
                        self.birds[i][0].show()
            if sun.daylight < 0.035 or weather in BAD_WEATHER:
                self._hide_active()
            if self.pass_id is not None:
                for i in range(count):
                    self._fly(i, u, direction, coast_y, height, bend, clock)
            return
        self._hide_active()
        self.slot = None

    def _hide_active(self):
        if self.pass_id is not None:
            for node, _ in self.birds:
                node.hide()
            self.pass_id = None

    def _fly(self, i, fraction, direction, coast_y, height, bend, clock):
        node, wings = self.birds[i]
        # Followers trail the same arc on opposite sides, with independent wingbeats.
        u = fraction - 0.013 * i
        x = direction * 278.0 * u
        y = coast_y + 12.0 * u + bend * sin(tau * u) + (0.0, 2.45, -1.85)[i]
        z = height + 1.18 * sin(pi * u + i * 0.27) + 0.43 * i
        dx, dy = direction * 278.0, 12.0 + bend * tau * cos(tau * u)
        yaw = degrees(atan2(-dx, dy))
        pitch = degrees(atan2(1.18 * pi * cos(pi * u + i * 0.27), hypot(dx, dy)))
        bank = direction * (bend * 0.96 * sin(tau * u) + 1.9 * sin(clock * 0.69 + i))
        node.setPos(x, y, z)
        node.setHpr(yaw, pitch, bank)
        # A smooth burst of two to four strokes, followed by a longer glide.
        beat_time = clock + i * 0.39
        burst = (beat_time % (5.0 + 0.27 * i)) / 1.68
        effort = sin(pi * burst) ** 2 if burst < 1.0 else 0.0
        beat = beat_time * tau * 2.15
        shoulder = 7.0 + effort * 36.0 * sin(beat)
        wrist = -10.0 + effort * 23.0 * sin(beat - 0.87)
        for side, (upper, tip) in zip((-1, 1), wings):
            upper.setR(-side * shoulder)
            tip.setR(-side * wrist)

    def call_candidate(self, camera, lens):
        """One flock identity and the position of its nearest visible caller."""
        if self.pass_id is None or self.pause_start is not None:
            return None
        strongest = None
        for node, _ in self.birds:
            if node.isHidden():
                continue
            point = Point2()
            if not lens.project(camera.getRelativePoint(node, (0, 0, 0)), point):
                continue
            pan, vertical = point
            if abs(pan) > 0.92 or abs(vertical) > 0.88:
                continue
            # Local calls are audible over the harbor, fading towards the open coast.
            proximity = max(0.0, 1.0 - hypot(node.getX() * 0.9, node.getY() + 14.0) / 55.0)
            if proximity > 0.14 and (strongest is None or proximity > strongest[1]):
                strongest = (self.pass_id, proximity, float(pan))
        return strongest
