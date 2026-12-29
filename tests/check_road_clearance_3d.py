"""Replay road passes and parking turns against vehicle-sized footprints."""

import argparse
from itertools import combinations
from math import cos, radians, sin
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from panda3d.core import loadPrcFileData

from verify import TESTS, load_game


def rect(x, y, heading, width, length):
    angle = radians(heading)
    c, s = cos(angle), sin(angle)
    return (x, y), (c, s), (-s, c), width / 2, length / 2


def clearance(a, b):
    # Positive if the two oriented rectangles are separated on any axis.
    def radius(box, nx, ny):
        return box[3] * abs(box[1][0] * nx + box[1][1] * ny) + box[4] * abs(box[2][0] * nx + box[2][1] * ny)

    dx, dy = a[0][0] - b[0][0], a[0][1] - b[0][1]
    return max(abs(dx * nx + dy * ny) - radius(a, nx, ny) - radius(b, nx, ny) for nx, ny in (*a[1:3], *b[1:3]))


def check_yard_stock(harbor):
    # Stacked containers stay on their pads: off the entrance road and off the
    # forklift lane (x = 29.1) and paved branch that lead to the dry dock.
    road_west = harbor.ENTRANCE_ROAD_X - 1.91
    for x, y, _ in harbor.CONTAINER_SITES:
        assert x + 2.75 < road_west - 0.9, ('container on the yard road', x, y)
        branch = abs(y - harbor.DRY_DOCK_ROAD_Y) < 1.25 + 2.1
        assert not branch or x + 2.75 < 28.0, ('container across the dry-dock road', x, y)


def check(app):
    harbor, game = app.harbor_scene, app.game
    root, road = harbor.scene_root_node, harbor.road_traffic
    response = harbor.fire_response
    check_yard_stock(harbor)
    # The municipal engine must have a clear swept area even if an alarm
    # occurs exactly as the largest truck passes the gate.
    highway_min_y = (
        harbor.PUBLIC_ROAD_Y - 1.34 - max(vehicle['width'] / 2 for vehicle, lane, _ in road.vehicles if lane < 0)
    )
    service_max_y = 0.0
    for route in (response._route(0, 0), response._return_route(0, 0)[1]):
        for step in range(1001):
            x, y, h = harbor.operations_panel._freight_route_pose(route, step / 1000.0, 'truck')
            box = rect(x, y, h, 2.32, 5.12)
            service_max_y = max(service_max_y, y + abs(box[1][1]) * box[3] + abs(box[2][1]) * box[4])
    supply_max_y = harbor.SERVICE_ROAD_Y - 1.7 + 3.46
    assert max(service_max_y, supply_max_y) + 0.1 < highway_min_y

    # Bounding the whole service approach protects the parking turn against
    # every possible arrival/withdrawal time, not just this replay's alarms.
    service = rect(harbor.ENTRANCE_ROAD_X + 18.0, 45.0, 0.0, 44.0, 2 * (max(service_max_y, supply_max_y) - 45.0))
    lot_x, lot_y = harbor.SUPPORT_BUILDING_SITES['parking']
    parked = [(1, rect(lot_x + x, lot_y - 2.31, 0.0, 1.25, 2.55)) for x in (-1.12, 3.28)]
    parked.extend((2, rect(lot_x + x, lot_y + 2.02, 0.0, 1.25, 2.55)) for x in (-1.12, 1.08, 3.28))
    posts = [(2, rect(lot_x + x, lot_y + y, 0.0, 0.104, 0.104)) for x in (-4.85, 4.59) for y in (1.46, 2.86)]
    seen = set()
    closest = float('inf')
    for tick in range(18000):
        t = tick / 10
        level = 1 if tick < 9000 else 2
        game.support_buildings['parking']['level'] = level
        if tick % 480 == 0:
            app._set_harbor_clock(12.0 if tick % 960 == 0 else 23.0)
            harbor.shift_scene.update(t, 0.1, game)
        road.update(t, harbor.shift_scene.sun, game)
        boxes = []
        for v in [*(vehicle for vehicle, _, _ in road.vehicles), *road.responders.values(), road.parking.vehicle]:
            node = v['node']
            if node.isHidden():
                continue
            x, y, _ = node.getPos(root)
            scale = node.getSx(root)
            box = rect(x, y, node.getH(root), v['width'] * scale, v['length'] * scale)
            boxes.append((v['kind'], box))
            if v is road.parking.vehicle:
                assert clearance(box, service) > 0.10, ('staff/service', t, v['kind'])
                if abs(x - lot_x) < 10 and abs(y - lot_y) < 10:
                    for minimum_level, obstacle in (*parked, *posts):
                        if level >= minimum_level:
                            assert clearance(box, obstacle) > 0.10, ('parking', t, v['kind'])
            if v in road.responders.values():
                seen.add(v['kind'])
        for (ka, a), (kb, b) in combinations(boxes, 2):
            gap = clearance(a, b)
            assert gap > 0.1, (t, ka, kb, gap)
            closest = min(closest, gap)
    assert seen == {'fire_engine', 'police', 'ambulance'}, seen
    print(
        f'PASS 1,800 scene seconds, two parking levels, day/night, '
        f'3 responder types; minimum sampled traffic clearance {closest:.2f} scene units'
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    loadPrcFileData(
        '',
        'load-display p3headlessgl\nwindow-type offscreen\nwin-size 640 400\n'
        'notify-level error\naudio-library-name null',
    )
    module = load_game(args.game.resolve())
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = module.ShipyardApp()
        try:
            check(app)
        finally:
            app.destroy()
