"""Sectional industrial doors, powered by displayed yard work and physical access."""

import math

from panda3d.core import AmbientLight, Point3, TransparencyAttrib

from yard_sim.catalogs.scheduling import CRANE_SHIFT_START
from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.lighting import _ShiftLighting


class SectionalDoor:
    """Each rigid section runs up the jambs and onto tracks below the roof."""

    SECTIONS = 7
    SPEED = 1.22
    HOLD_SECONDS = 1.6

    def __init__(self, parent, position, width, height, paint, rib, label, *, spray_booth):
        self.root = parent.attachNewNode(label + ' sectional door')
        self.root.setPos(*position)
        self.height = height
        self.width = width
        self.radius = min(0.29, height * 0.11)
        self.pitch = height / self.SECTIONS
        self.value = 0.0
        self.hold = 0.0
        self.moving = self.root.attachNewNode('Moving leaves')
        self.leaves = []
        for i in range(self.SECTIONS):
            mesh = _HarborMesh()
            glazed = i == 4 or (spray_booth and i == 3)
            if glazed:
                sill, pane_h = self.pitch * 0.12, self.pitch * 0.76
                mesh.add_box(0.0, 0.0, 0.0, width, 0.061, sill, paint)
                mesh.add_box(0.0, 0.0, sill + pane_h, width, 0.061, sill, paint)
                for side in (-1, 1):
                    mesh.add_box(side * width * 0.455, 0.0, sill, width * 0.09, 0.061, pane_h, paint)
                mesh.add_box(0.0, 0.0, sill, width * 0.04, 0.061, pane_h, '4E5450')
            else:
                mesh.add_box(0.0, 0.0, 0.0, width, 0.061, self.pitch, paint)
            mesh.add_box(0.0, -0.036, 0.007, width - 0.015, 0.020, 0.033, rib)
            if i == 0:
                mesh.add_box(0.0, -0.001, 0.0, width, 0.078, 0.041, '3C3D39')
            leaf = mesh.attach_mesh(self.moving, 'Hinged shutter panel')
            if glazed:
                glass = _HarborMesh()
                for side in (-1, 1):
                    left, right = sorted((side * width * 0.02, side * width * 0.41))
                    glass.face(
                        (
                            (left, 0.0, sill),
                            (right, 0.0, sill),
                            (right, 0.0, sill + pane_h),
                            (left, 0.0, sill + pane_h),
                        ),
                        'A6B6B2',
                    )
                pane = glass.attach_mesh(leaf, 'Inspection glazing')
                pane.setTransparency(TransparencyAttrib.MAlpha)
                pane.setAlphaScale(0.20)
                pane.setDepthWrite(False)
                pane.setTwoSided(True)
            self.leaves.append(leaf)
        # Batch the frame and glass separately at both rest positions.
        self._pose(1.0)
        self.opened = self.moving.copyTo(self.root)
        self.opened.setName('Shutter under roof')
        self.opened.flattenStrong()
        self.opened.hide()
        self._pose(0.0)
        self.closed = self.moving.copyTo(self.root)
        self.closed.setName('Closed shutter')
        self.closed.flattenStrong()
        self.moving.hide()

    def _track(self, travel):
        if travel <= self.height:
            return 0.0, travel
        arc = min(math.pi * 0.5, (travel - self.height) / self.radius)
        run = max(0.0, travel - self.height - math.pi * 0.5 * self.radius)
        return self.radius * (1.0 - math.cos(arc)) + run, self.height + self.radius * math.sin(arc)

    def _pose(self, fraction):
        along = fraction * self.height
        y, z = self._track(along)
        for i, leaf in enumerate(self.leaves, 1):
            end_y, end_z = self._track(along + i * self.pitch)
            dy, dz = end_y - y, end_z - z
            leaf.setPos(0.0, y, z)
            leaf.setP(-math.degrees(math.atan2(dy, dz)))
            leaf.setSz(math.hypot(dy, dz) / self.pitch)
            y, z = end_y, end_z

    def set_fraction(self, value):
        if value == self.value:
            return
        self.value = value
        self.closed.show() if value == 0.0 else self.closed.hide()
        self.opened.show() if value == 1.0 else self.opened.hide()
        if 0.0 < value < 1.0:
            self.moving.show()
            self._pose(value)
        else:
            self.moving.hide()

    def move(self, dt, *, demanded):
        if demanded:
            self.hold = self.HOLD_SECONDS
        else:
            self.hold = max(0.0, self.hold - dt)
        travel = dt * self.SPEED / self.height
        self.set_fraction(min(1.0, self.value + travel) if self.hold else max(0.0, self.value - travel))


class WorkshopDoors:
    def __init__(self, harbor):
        self.harbor = harbor
        self.doors = {}
        self.game = None
        self.station_stamp = None
        self.stations = {}
        light = AmbientLight('Indoor work light')
        light.setColor((0.47, 0.36, 0.23, 1.0))
        self.fill = harbor.scene_root_node.attachNewNode(light)
        self.daylight = None

    def install(self, parent, key, position, width, height, paint, rib, interior, *, floor):
        x, y, z = position
        name = f'{key[0].capitalize()} bay {key[1] + 1}'
        door = SectionalDoor(parent, position, width, height, paint, rib, name, spray_booth=key == ('painting', 1))
        world = self.harbor.scene_root_node.getRelativePoint(parent, Point3(*position))
        door.threshold = (world.x, world.y)
        door.interior = interior
        door.lit = False
        # The fittings are recessed behind the track; their footprints stay on the inside floor.
        fittings = _HarborMesh()
        lamps = _HarborMesh()
        for side in (-1, 1):
            px, py = x + side * width * 0.445, y + 1.40
            fittings.add_box(px, py, z + height - 0.34, 0.14, 0.95, 0.070, '777970')
            lamps.add_box(px, py, z + height - 0.353, 0.094, 0.82, 0.026, 'FFE7B0')
        fittings.attach_mesh(parent, name + ' housings')
        door.glow = lamps.attach_mesh(parent, name + ' work lamps')
        door.glow.setLightOff(1)
        door.glow.hide()
        door.pool = _ShiftLighting._pool(parent, x, y + 1.50, floor + 0.012, width * 0.45, 1.25)
        self.doors[key] = door

    def threshold(self, sector, bay):
        return self.doors[sector, bay].threshold

    def fraction(self, sector, bay):
        return self.doors[sector, bay].value

    def request(self, sector, bay):
        door = self.doors[sector, bay]
        door.hold = door.HOLD_SECONDS
        return door.value * door.height >= 2.0

    def on_shift(self, game):
        hour = self.harbor.harbor_hour()
        return (
            CRANE_SHIFT_START <= hour < CRANE_SHIFT_START + game.crane_shift_hours()
            and game._check_open()
            and not game.operation_stop_reason()
        )

    def active_stations(self, game):
        """Return the project working each installed bay at this civil hour."""
        if not self.on_shift(game):
            return {}
        crewed = {job['id']: job for job in game.jobs if job['status'] == 'active' and any(job['crew'].values())}
        recap = game.shift_recap or {}
        scheduled = set()
        if recap.get('day') == game.day and 'workshops' in recap:
            hour = self.harbor.harbor_hour()
            scheduled = {row['job_id'] for row in recap['workshops']}
            stations = {
                (row['shop'], row['station'] - 1): row['job_id']
                for row in recap['workshops']
                if row['job_id'] in crewed
                and row['station']
                and not row['reason']
                and row['start_hour'] <= hour < row['end_hour']
            }
        else:
            stations = {
                (shop, i): jid for shop, jobs in game.shop_usage.items() for i, jid in enumerate(jobs) if jid in crewed
            }
        booked = set(stations.values())
        for jid, job in crewed.items():
            if jid in booked or (job['location'] == 'slipway' and jid not in scheduled and game.is_working(job)):
                station = (1, 0, 2)[min(job['bay'], 2)]
                stations.setdefault(('workshop', station), jid)
        return stations

    def sample(self, game):
        self.stations = self.active_stations(game)
        self.station_stamp = (game, game.day, self.harbor.harbor_hour())

    def frame_stations(self, game):
        stamp = game, game.day, self.harbor.harbor_hour()
        return self.stations if stamp == self.station_stamp else self.active_stations(game)

    def freight_stations(self):
        active = set()
        ops = self.harbor.operations_panel
        if not self.harbor.fire_response.road_reserved:
            if ops.current_freight['truck']:
                active.add(('warehouse', 2))
            if ops.current_freight['forklift']:
                active.add(('warehouse', 1))
            if ops.received_pallets:
                active.add(('warehouse', 0))
        return active

    def update(self, game, dt):
        if game is not self.game:
            self.game = game
            for door in self.doors.values():
                door.hold = 0.0
                door.set_fraction(0.0)
        active = self.freight_stations()
        active.update(self.frame_stations(game))
        daylight = round(self.harbor.shift_scene.sun.daylight, 2)
        light_changed = daylight != self.daylight
        if light_changed:
            self.daylight = daylight
            power = 0.50 - daylight * 0.29
            self.fill.node().setColor((power, power * 0.83, power * 0.61, 1.0))

        crew = getattr(self.harbor.app, 'yard_staff', None)
        positions = (
            [(p.x, p.y) for p in crew.crew_panel if not p.object_node.isHidden()]
            if (crew is not None and crew.yard_game is game)
            else ()
        )
        for key, door in self.doors.items():
            unlocked = key[0] not in game.shop_levels or key[1] < game.shop_levels[key[0]]
            if not unlocked:
                door.hold = 0.0
                door.set_fraction(0.0)
            else:
                x, y = door.threshold
                occupied = any(abs(px - x) < door.width * 0.5 + 0.14 and abs(py - y) < 0.85 for px, py in positions)
                # A spray booth contains overspray with its shutter down between entries.
                workshop_open = key in active and key != ('painting', 1)
                door.move(dt, demanded=workshop_open or occupied)
            lit = unlocked and (key in active or door.hold > 0.0 or door.value > 0.0)
            if lit != door.lit:
                door.lit = lit
                if lit:
                    door.interior.setLight(self.fill)
                    door.glow.show()
                    door.pool.setAlphaScale(0.83 - 0.56 * daylight)
                    door.pool.show()
                else:
                    door.interior.clearLight(self.fill)
                    door.glow.hide()
                    door.pool.hide()
            if lit and light_changed:
                door.pool.setAlphaScale(0.83 - 0.56 * daylight)


def add_hall_workstation(mesh, x, front, floor, span, stores, bay):
    """Keep the incoming lane clear while the stored goods or frames can be seen from outside."""
    deep = front + 2.56
    mesh.add_box(x, front + 2.03, floor - 0.105, span + 0.18, 4.12, 0.105, '908D80')
    for s in (-1, 1):
        mesh.add_box(x + s * span * 0.41, front + 1.32, floor + 0.002, 0.055, 2.75, 0.012, 'CEAD6A')
    if stores:
        # Open steel shelving with a pallet at the back and an unobstructed center aisle.
        for dx in (-span * 0.30, span * 0.30):
            for dy in (0.0, 0.80):
                mesh.add_box(x + dx, deep + dy, floor, 0.085, 0.09, 2.26, '5A625C')
        for level in (0.28, 1.24):
            mesh.add_box(x, deep + 0.40, floor + level, span * 0.68, 1.01, 0.11, 'AC794C')
            for i, tint in enumerate(('BA946B', 'C5AB83', '99785C')):
                px = x + (i - 1) * span * 0.20
                base = floor + level + 0.11
                if bay == 1 and level < 1.0:
                    mesh.add_tube(
                        (px - 0.18, deep + 0.42, base + 0.24), (px + 0.18, deep + 0.42, base + 0.24), 0.21, '6C7572', 12
                    )
                    for side in (-1, 1):
                        dx = px + side * 0.20
                        mesh.add_tube(
                            (dx - 0.022, deep + 0.42, base + 0.24),
                            (dx + 0.022, deep + 0.42, base + 0.24),
                            0.24,
                            'A8885C',
                            12,
                        )
                else:
                    height = 0.54 + 0.045 * ((i + bay) % 3)
                    mesh.add_box(px, deep + 0.42, base, span * 0.18, 0.77, height, tint)
                    mesh.add_box(px, deep + 0.026, base + height * 0.45, span * 0.18, 0.02, 0.052, 'D7BD8A')
    else:
        for dx in (-span * 0.30, span * 0.30):
            for dy in (0.0, 0.8):
                mesh.add_box(x + dx, deep + dy, floor, 0.13, 0.13, 0.77, '575850')
        mesh.add_box(x, deep + 0.42, floor + 0.77, span * 0.83, 1.29, 0.15, '95988F')
        if bay == 0:
            # Feed stock beside the west cutting bed.
            for i, tint in enumerate(('555D5D', '858883', '676F6D', '93958D')):
                mesh.add_box(
                    x - 0.06 + i * 0.035,
                    deep + 0.42,
                    floor + 0.92 + 0.085 * i,
                    span * (0.72 - 0.04 * i),
                    0.89,
                    0.085,
                    tint,
                )
            return
        if bay == 2:
            # Pipe spools waiting on the fitting table.
            for i, tint in enumerate(('858781', '6D7470', 'A3A39A')):
                yy = deep + 0.03 + 0.39 * i
                mesh.add_tube((x - span * 0.29, yy, floor + 1.07), (x + span * 0.19, yy, floor + 1.07), 0.135, tint, 12)
                mesh.add_tube(
                    (x + span * 0.16, yy, floor + 1.07), (x + span * 0.24, yy, floor + 1.07), 0.18, '676B64', 12
                )
            return
        # Open transverse hull frames held in a jig on the central forming bench.
        for dy in (0.06, 0.48, 0.90):
            y = deep + dy
            for side in (-1, 1):
                mesh.add_tube((x, y, floor + 0.97), (x + side * span * 0.25, y, floor + 1.22), 0.055, '626D6D', 6)
                mesh.add_tube(
                    (x + side * span * 0.25, y, floor + 1.22),
                    (x + side * span * 0.34, y, floor + 1.66),
                    0.055,
                    '747C77',
                    6,
                )
