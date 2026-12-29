"""Service yard rendering for the 3D harbor."""

from yard_sim.catalogs.materials import CRANE_SPARE
from yard_sim.catalogs.safety import EQUIPMENT_WARNING_THRESHOLD, FACILITY_MAINTENANCE
from yard_sim.catalogs.scheduling import CRANE_REPAIR_HOURS
from yard_sim.presentation.labels import format_number
from yard_sim.scene.construction import _yard_ray_box
from yard_sim.scene.geometry import _harbor_color, _HarborMesh
from yard_sim.scene.worker import _YardWorker


class _ServiceYardScene:
    """Show actual faults and completed maintenance without adding simulation downtime."""

    LOCATIONS = {
        'crane': (-9.88, 4.34, 1.69),
        'site': (29.42, 4.12, 1.69),
        'workshop': (-27.34, 11.67, 1.69),
    }
    NAMES = {'crane': 'Quay crane', 'site': 'Quay', 'workshop': 'Workshop'}
    TITLES = {'crane': 'CRANE', 'site': 'QUAY', 'workshop': 'WORKSHOP'}
    SIGN_WIDTH = 1.78
    SIGN_BASE = 0.49
    SIGN_HEIGHT = 0.62
    VISUAL_SECONDS = 9.0
    EMPTY_DAMAGE = {}

    def __init__(self, harbor):
        self.harbor = harbor
        self.game = None
        self.zones = {}
        self.service_seen = {}
        self.active = {}

    def _build(self, group):
        node = self.harbor.scene_root_node.attachNewNode(f'{self.NAMES[group]} service zone')
        node.setPos(*self.LOCATIONS[group])
        mesh = _HarborMesh()
        model, amber, steel = '243C44', 'F2AB49', '718286'
        half_width = self.SIGN_WIDTH / 2
        for x in (-0.69, 0.69):
            mesh.add_box(x, 0.0, 0.0, 0.27, 0.30, 0.065, model)
            mesh.add_box(x, 0.0, 0.05, 0.085, 0.10, self.SIGN_BASE + 0.24, steel)
        mesh.add_box(0.0, 0.0, self.SIGN_BASE, self.SIGN_WIDTH, 0.15, self.SIGN_HEIGHT, model)
        for x in (-1.73, -1.17, 1.17, 1.73):
            mesh.add_box(x, 0.03, 0.0, 0.27, 0.40, 0.06, model)
            mesh.add_box(x, 0.03, 0.05, 0.075, 0.105, 0.78, amber)
            mesh.add_box(x, 0.03, 0.46, 0.082, 0.112, 0.105, 'F2E5BA')
        for x in (-1.45, 1.45):
            for z in (0.34, 0.64):
                mesh.add_box(x, 0.03, z, 0.64, 0.08, 0.093, amber)
                for offset in (-0.19, 0.02, 0.23):
                    mesh.add_tube(
                        (x + offset - 0.035, -0.019, z + 0.009),
                        (x + offset + 0.035, -0.019, z + 0.081),
                        0.022,
                        model,
                        4,
                    )
        mesh.attach_mesh(node, 'Maintenance sign and warning barriers')
        caption = []
        for side, heading in ((-1, 0), (1, 180)):
            self.harbor._add_scene_text(
                self.TITLES[group], (0.0, side * 0.081, self.SIGN_BASE + 0.34), 0.193, 'FFF2D0', (heading, 0, 0), node
            )
            caption.append(
                self.harbor._add_scene_text(
                    'SERVICE', (0.0, side * 0.081, self.SIGN_BASE + 0.095), 0.166, 'FFF2D0', (heading, 0, 0), node
                )
            )
        mesh.add_box(0.0, 0.0, self.SIGN_BASE + self.SIGN_HEIGHT - 0.055, self.SIGN_WIDTH, 0.16, 0.056, 'FFFFFF')
        stripe = mesh.attach_mesh(node, 'Service sign status stripe')
        mesh.add_box(1.17, 0.42, 0.0, 0.71, 0.34, 0.25, '3C5258')
        mesh.add_box(1.17, 0.42, 0.25, 0.78, 0.39, 0.06, '8C9A98')
        mesh.add_tube((1.01, 0.42, 0.32), (1.33, 0.42, 0.32), 0.043, 'D7AA62', 6)
        mesh.add_box(1.66, 0.40, 0.0, 0.33, 0.33, 0.12, '3A555D')
        mesh.add_tube((1.66, 0.40, 0.12), (1.66, 0.40, 0.78), 0.13, 'F2AB49', 7, 0.024)
        mesh.add_tube((1.66, 0.40, 0.38), (1.66, 0.40, 0.50), 0.086, 'F7ECD2', 7, 0.063)
        kit = mesh.attach_mesh(node, 'Repair toolbox and work cone')
        if group == 'site':
            # A cracked concrete patch, loose coping, and a bent railing section.
            mesh.face(
                [
                    (-1.02, -0.25, 0.006),
                    (-0.53, -0.34, 0.006),
                    (0.24, -0.29, 0.006),
                    (-0.06, 0.26, 0.006),
                    (-0.78, 0.31, 0.006),
                ],
                '777C75',
            )
            mesh.add_tube((-0.91, 0.08, 0.01), (-0.56, -0.07, 0.01), 0.024, '3C4A49', 4)
            mesh.add_tube((-0.56, -0.07, 0.01), (-0.42, 0.11, 0.01), 0.022, '3C4A49', 4)
            mesh.add_tube((-0.42, 0.11, 0.01), (-0.15, -0.10, 0.01), 0.022, '3C4A49', 4)
            for x in (-0.98, -0.55):
                mesh.add_box(x, -0.38, 0.008, 0.23, 0.12, 0.078, 'C5C0A6')
            for a, b in (
                ((-0.89, -0.39, 0.03), (-0.75, -0.42, 0.48)),
                ((-0.75, -0.42, 0.48), (-0.15, -0.48, 0.28)),
                ((-0.15, -0.48, 0.28), (0.08, -0.38, 0.025)),
            ):
                mesh.add_tube(a, b, 0.037, '6F867F', 5)
        elif group == 'workshop':
            # An isolated access panel and bent metal strips near the apron.
            mesh.add_box(0.89, 0.12, 0.01, 0.54, 0.32, 0.10, '526561')
            mesh.face([(0.63, 0.11, 0.13), (1.15, 0.11, 0.13), (1.21, 0.31, 0.61), (0.69, 0.31, 0.65)], '8B9C94')
            for x in (0.77, 0.92, 1.07):
                mesh.add_tube((x, 0.10, 0.12), (x + 0.07, 0.29, 0.62), 0.019, 'A9B3A3', 4)
            for a, b in (
                ((0.86, 0.02, 0.02), (0.95, -0.28, 0.04)),
                ((0.95, -0.28, 0.04), (1.23, -0.39, 0.02)),
                ((1.42, 0.24, 0.021), (1.55, -0.14, 0.034)),
            ):
                mesh.add_tube(a, b, 0.027, '455856', 4)
        else:
            # Wheel chocks and a power isolation lock identify the faulty crane.
            for x in (-1.61, 1.61):
                mesh.add_box(x, -0.30, 0.01, 0.28, 0.35, 0.12, 'DD823D')
            mesh.add_box(0.94, 0.05, 0.60, 0.25, 0.15, 0.24, '9E4B37')
            mesh.add_tube((0.86, 0.045, 0.84), (1.01, 0.045, 0.84), 0.032, 'C9C4AE', 5)
        defect = mesh.attach_mesh(node, 'Isolated damage and safety equipment')
        # The same sign dimensions drive hit tests at any camera angle.
        x, y, z = self.LOCATIONS[group]
        bounds = (
            (x - half_width, x + half_width),
            (y - 0.10, y + 0.10),
            (z + self.SIGN_BASE, z + self.SIGN_BASE + self.SIGN_HEIGHT),
        )
        barrier = tuple((x + offset, y, 0.49**2) for offset in (-1.68, -0.84, 0.0, 0.84, 1.68))
        zone = dict(
            node=node,
            captions=caption,
            stripe=stripe,
            kit=kit,
            bounds=bounds,
            barrier=barrier,
            toolbox=(x + 1.30, y + 0.44, 0.75**2),
            bench=(x - 0.62, y - 0.82, 0.70**2),
            defect=defect,
            worker=None,
            state=None,
            pose_at=0.0,
        )
        self.zones[group] = zone
        return zone

    def _maintenance_state(self, group, game, repair, damage, t):
        if group == 'crane':
            if repair and not repair['repaired_day']:
                return 'fault'
            condition, threshold = game.maintenance, EQUIPMENT_WARNING_THRESHOLD
            service_day = max(game.service_day, repair['repaired_day'] if repair else 0)
            service = 'repair' if repair and repair['repaired_day'] == game.day else 'service'
        else:
            if not game.TRACK_FACILITY_MAINTENANCE:
                return None
            facility = game.facility_maintenance[group]
            condition, threshold = facility['condition'], FACILITY_MAINTENANCE[group]['threshold']
            service_day, service = facility['service_day'], 'service'
        if service_day == game.day:
            event_day, end = self.service_seen.get((group, service), (0, 0.0))
            if event_day != service_day:
                end = t + self.VISUAL_SECONDS
                self.service_seen[group, service] = service_day, end
            if t < end:
                return service
        if damage.get(group, 0.0):
            return 'storm_damage'
        if condition <= threshold:
            return 'worn'
        if (
            group == 'site'
            and game.weather == 'storm'
            and game.day > 1
            and game.harbour_wave_exposure()
            and service_day != game.day
        ):
            return 'storm'
        return None

    def update(self, t, game):
        if game is not self.game:
            self.game = game
            self.service_seen.clear()
            for zone in self.zones.values():
                zone['pose_at'] = t
        repairs = getattr(game, 'crane_repairs', {})
        repair = repairs.get('1') if game.CRANE_REPAIRS_ENABLED else None
        waterspout = getattr(game, 'waterspout_state', None)
        damage = waterspout['damage'] if waterspout else self.EMPTY_DAMAGE
        for group in self.LOCATIONS:
            mode = self._maintenance_state(group, game, repair, damage, t)
            if mode is None:
                if self.active.pop(group, None):
                    self.zones[group]['node'].hide()
                continue
            if group == 'crane' and (
                self.harbor.operations_panel.ongoing_engine_lift or self.harbor.operations_panel.ongoing_lift
            ):
                # A recorded earlier lift can still be replaying.
                if self.active.pop(group, None):
                    self.zones[group]['node'].hide()
                continue
            zone = self.zones.get(group) or self._build(group)
            if group not in self.active:
                zone['node'].show()
                zone['pose_at'] = t
            self.active[group] = mode
            working = mode in ('repair', 'service')
            if mode != zone['state']:
                zone['state'] = mode
                status = {
                    'fault': 'OUT OF SERVICE',
                    'storm': 'ROUGH SEAS',
                    'storm_damage': 'STORM DAMAGE',
                    'worn': 'SERVICE DUE',
                    'repair': 'REPAIR CREW',
                    'service': 'SERVICE CREW',
                }[mode]
                accent = '5CD3B8' if working else 'F2AB49'
                for caption in zone['captions']:
                    caption.node().setText(status)
                    caption.node().setTextColor(*_harbor_color(accent), 1.0)
                zone['stripe'].setColor(*_harbor_color(accent), 1.0)
                zone['kit'].show() if working else zone['kit'].hide()
                zone['defect'].show() if mode in ('fault', 'storm_damage') else zone['defect'].hide()
            worker = zone['worker']
            if working and (game.weather != 'storm' or group == 'workshop'):
                if worker is None:
                    staff = self.harbor.app.yard_staff
                    worker = zone['worker'] = _YardWorker(
                        staff, 220 + tuple(self.LOCATIONS).index(group), role='mechanical'
                    )
                    worker.object_node.reparentTo(zone['node'])
                    worker.object_node.setPos(-1.21, -0.75, 0.0)
                    worker.object_node.setH(270.0)
                worker.object_node.show()
                if t >= zone['pose_at']:
                    worker.pose_worker(0.065, t, False, 'repair_pose' if group != 'site' else 'inspect_pose')
                    zone['pose_at'] = t + 0.065
            elif worker is not None:
                worker.object_node.hide()

    def pedestrian_obstacles(self):
        for group, mode in self.active.items():
            zone = self.zones[group]
            yield from zone['barrier']
            if mode in ('service', 'repair'):
                yield zone['toolbox']
                worker = zone['worker']
                if worker is not None and not worker.workbench_prop.isHidden():
                    yield zone['bench']

    def route(self, group):
        if self.active.get(group) in ('fault', 'repair'):
            return 'crane_repair'
        return group

    def caption(self, group, game):
        mode = self.active.get(group)
        if mode == 'fault':
            estimate = game.crane_repair_forecast(game.day + 1, 1)['repair_day']
            if estimate is not None:
                status = f'Repair estimate day {estimate} · {CRANE_REPAIR_HOURS}h work'
            elif game.inventory[CRANE_SPARE] or any(item['key'] == CRANE_SPARE for item in game.shipments):
                status = 'Waiting for an open shift'
            else:
                status = 'Missing a repair kit'
        elif mode in ('repair', 'service'):
            status = 'Repair completed today' if mode == 'repair' else 'Maintenance completed today'
        elif mode == 'storm':
            status = 'Storm wave exposure'
        else:
            row = game.maintenance_group_view(group)
            diagnosis = 'Storm damage' if mode == 'storm_damage' else 'Service due'
            status = (
                f'{diagnosis} · Booked day {row["plan"]["day"]}'
                if row['plan']
                else f'{diagnosis} · €{format_number(row["cost"], 0)}'
            )
        return f'{self.NAMES[group]} · {status} ›'

    def hits(self, start, direction):
        for group in self.active:
            distance = _yard_ray_box(start, direction, self.zones[group]['bounds'])
            if distance is not None:
                yield distance, 'service_scene', group
