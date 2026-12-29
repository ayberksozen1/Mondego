"""Ambient vehicles on the public road outside the yard gate."""

from yard_sim.scene.geometry import _HarborMesh
from yard_sim.scene.lighting import _ShiftLighting, night_lamp_gain
from yard_sim.scene.parking_traffic import ParkingVisit
from yard_sim.scene.road_vehicle_models import build_road_vehicle


class RoadTraffic:
    """Keep opposite lanes separated and animate only a few reusable meshes."""

    # Each lane uses one speed so the fixed offsets cannot bunch up or collide.
    ROAD_LIMIT = 177.0
    VEHICLES = (
        ('car', -1, 0.0, 'B75949'),
        ('box_truck', -1, 118.0, 'D7A55D'),
        ('van', -1, 236.0, '568090'),
        ('car', 1, 42.0, '78919A'),
        ('semi', 1, 162.0, '537083'),
        ('car', 1, 282.0, 'C8B89C'),
    )

    def __init__(self, harbor):
        self.harbor = harbor
        self.root = harbor.scene_root_node.attachNewNode('Public road traffic')
        self.vehicles = []
        self.lamp_gain = 0.0
        for kind, direction, offset, paint in self.VEHICLES:
            vehicle = self._build_vehicle(kind, paint)
            self.vehicles.append((vehicle, direction, offset))

        self.parking = ParkingVisit(self)
        self.responders = {
            0: self._build_vehicle('police', 'E5E8DF'),
            2: self._build_vehicle('fire_engine', 'BF4036'),
            4: self._build_vehicle('ambulance', 'F3EEDB'),
        }
        for vehicle in self.responders.values():
            vehicle['node'].hide()

    def _build_vehicle(self, kind, paint):
        vehicle = self.root.attachNewNode('Passing ' + kind)
        if kind in ('box_truck', 'semi', 'police', 'fire_engine', 'ambulance'):
            spec = build_road_vehicle(vehicle, kind, paint, self.harbor)
        else:
            spec = self._passenger_body(vehicle, kind, paint)
        width, front, rear = spec['width'], spec['front'], spec['rear']
        height = spec['lamp_height']
        lamps = _HarborMesh()
        for side in (-1, 1):
            lamps.add_box(side * width * 0.32, front - 0.035, height, 0.27, 0.08, 0.17, 'FFF1C7')
            lamps.add_box(side * width * 0.32, rear + 0.035, height, 0.25, 0.08, 0.17, 'ED554A')
        light_node = lamps.attach_mesh(vehicle, 'Headlights and tail lamps')
        light_node.setLightOff(1)
        light_node.hide()
        pool = _ShiftLighting._pool(vehicle, 0.0, front - 1.42, 0.065, 1.9, 3.25, color=(1.0, 0.87, 0.60))
        result = dict(node=vehicle, lamps=light_node, pool=pool, length=spec['length'], width=width, kind=kind)
        if spec.get('beacon_z') is not None:
            y, z = spec['beacon_y'], spec['beacon_z']
            result['beacons'] = []
            for side in (-1, 1):
                bulb = _HarborMesh()
                bulb.add_box(side * width * 0.26, y, z, width * 0.28, 0.29, 0.17, '81CDFF')
                light = bulb.attach_mesh(vehicle, 'Blue warning lamp')
                light.setLightOff(2)
                result['beacons'].append(light)
        return result

    @staticmethod
    def _passenger_body(vehicle, kind, paint):
        mesh = _HarborMesh()
        if kind == 'car':
            width, length, front, rear = 1.52, 3.68, -1.85, 1.85
            mesh.add_box(0.0, 0.0, 0.35, width, length, 0.46, paint)
            mesh.add_box(0.0, -0.10, 0.79, 1.32, 1.86, 0.51, paint)
            mesh.add_box(0.0, -0.98, 0.93, 1.18, 0.045, 0.35, '8EA9AD')
            for side in (-1, 1):
                mesh.add_box(side * 0.67, -0.10, 0.99, 0.043, 1.62, 0.28, '627E88')
            wheel_positions = (-1.18, 1.15)
        elif kind in ('estate', 'hatchback', 'pickup'):
            length = {'estate': 4.10, 'hatchback': 3.10, 'pickup': 4.25}[kind]
            width, front, rear = 1.53, -length / 2, length / 2
            mesh.add_box(0.0, 0.0, 0.33, width, length, 0.46, paint)
            cab_y, cab_len = (-0.46, 1.55) if kind == 'pickup' else (0.20, length * 0.65)
            mesh.add_box(0.0, cab_y, 0.79, 1.34, cab_len, 0.49, '536A77')
            mesh.add_box(0.0, cab_y + 0.05, 1.28, 1.34, cab_len - 0.12, 0.09, paint)
            for side in (-1, 1):
                mesh.add_box(side * 0.67, cab_y, 0.79, 0.04, 0.12, 0.50, paint)
                if kind == 'pickup':
                    mesh.add_box(side * 0.70, 1.10, 0.79, 0.12, 1.78, 0.35, paint)
                elif kind == 'estate':
                    mesh.add_box(side * 0.49, cab_y, 1.37, 0.06, 1.60, 0.07, '374B53')
            if kind == 'pickup':
                mesh.add_box(0.0, rear - 0.09, 0.79, width, 0.15, 0.35, paint)
            wheel_positions = (front + 0.58, rear - 0.62)
        elif kind == 'van':
            width, length, front, rear = 1.77, 4.42, -2.22, 2.22
            mesh.add_box(0.0, 0.0, 0.43, width, length, 1.22, paint)
            mesh.add_box(0.0, -2.24, 1.18, 1.56, 0.046, 0.54, '7595A0')
            for side in (-1, 1):
                mesh.add_box(side * 0.88, -1.30, 1.24, 0.038, 0.81, 0.48, '5D7E8C')
                mesh.add_box(side * 0.88, 0.8, 1.14, 0.045, 1.65, 0.05, 'E4D9BD')
            wheel_positions = (-1.46, 1.42)
        else:
            raise ValueError(f'Unknown road vehicle {kind!r}')
        for side in (-1, 1):
            for y in wheel_positions:
                mesh.add_tube(
                    (side * (width * 0.49 - 0.13), y, 0.34), (side * (width * 0.49 + 0.13), y, 0.34), 0.34, '293B43', 10
                )
                mesh.add_tube(
                    (side * (width * 0.49 + 0.135), y, 0.34), (side * (width * 0.49 + 0.16), y, 0.34), 0.14, 'AAB3AE', 8
                )
        mesh.attach_mesh(vehicle, 'Body, glazing and wheels')
        return dict(width=width, length=length, front=front, rear=rear, lamp_height=0.88)

    @staticmethod
    def set_lamps(vehicle, gain):
        if gain > 0.05:
            vehicle['lamps'].show()
            vehicle['pool'].show()
            vehicle['pool'].setAlphaScale(gain)
        else:
            vehicle['lamps'].hide()
            vehicle['pool'].hide()

    def update(self, t, sun, game):
        self.lamp_gain = night_lamp_gain(sun)
        span = 2 * self.ROAD_LIMIT
        road_y = self.harbor.PUBLIC_ROAD_Y
        ground = self.harbor.SHORE_GROUND_HEIGHT + 0.012
        for vehicle, direction, offset in self.vehicles:
            speed = 7.7 if direction < 0 else 7.3
            distance = (t * speed + offset) % span
            x = -self.ROAD_LIMIT + distance if direction < 0 else self.ROAD_LIMIT - distance
            vehicle['node'].setPos(x, road_y + direction * 1.34, ground)
            vehicle['node'].setH(90.0 if direction < 0 else -90.0)
            self.set_lamps(vehicle, self.lamp_gain)
        self.parking.update(t, self.lamp_gain, game)
        # Reuse a free westbound lane slot. Select the next vehicle at the
        # road boundary so a pass is continuous across the visible scene.
        lap, distance = divmod(t * 7.3 + 102.0, span)
        for turn, vehicle in self.responders.items():
            node = vehicle['node']
            if int(lap) % 7 != turn:
                node.hide()
                continue
            node.show()
            node.setPos(self.ROAD_LIMIT - distance, road_y + 1.34, ground)
            node.setH(-90.0)
            self.set_lamps(vehicle, self.lamp_gain)
            for index, beacon in enumerate(vehicle['beacons']):
                bright = int(t * 3.0) % 2 == index
                tint = (1.0, 1.0, 1.0, 1.0) if bright else (0.13, 0.24, 0.38, 1.0)
                beacon.setColorScale(*tint)
