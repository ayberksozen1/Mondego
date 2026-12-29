"""Distance and timing for background shipping lanes."""

import math
from bisect import bisect_right

# Waypoints, vessel rotation, optional stopping waypoint, opening waypoint, speed.
TRAFFIC_LANES = (
    (
        ((-142, -50), (-112, -38), (-99, -27), (-93, -10), (-88, 5), (-91, 18), (-105, 25), (-137, 17)),
        ('harbor_rib', 'day_cruiser'),
        4,
        3,
        2.8,
    ),
    (
        ((137, -57), (110, -44), (89, -30), (76, -22), (73, -12), (74, 3), (82, 13), (101, 14), (140, -15)),
        ('pilot', 'rescue_launch', 'electric_taxi'),
        5,
        4,
        3.3,
    ),
    # Cross seaward of the lead tug's final sweep as well as the holding vessel.
    (
        ((-149, -179), (-103, -191), (-62, -202), (-15, -207), (31, -207), (83, -199), (151, -180)),
        ('fishing', 'yacht', 'coastal_ferry'),
        None,
        2,
        4.5,
    ),
    # Occasional smaller traffic crosses the visible offshore water, clear of the berths.
    (
        ((-151, -116), (-106, -122), (-61, -127), (-13, -130), (41, -128), (100, -121), (151, -117)),
        ('campus_research_17', 'motor_yacht_22', 'sea_ambulance_12', 'dock_tug_17', 'coastal_patrol_13'),
        None,
        0,
        6.2,
    ),
    # Pass seaward of the detached arm, deep-water tug holding area and coastal traffic.
    (
        ((-151, -200), (-110, -213), (-57, -222), (-5, -227), (52, -225), (109, -216), (151, -202)),
        ('coastal_freighter', 'car_ferry', 'research_vessel_48', 'motor_yacht_35', 'buoy_tender_24'),
        None,
        0,
        9.5,
    ),
)


def route_leg_distances(waypoints):
    """Sample each cubic leg and record the distance to each sample and waypoint."""
    points = [waypoints[0]]
    distances = [0.0]
    checkpoints = [0.0]
    for index, (start, end) in enumerate(zip(waypoints, waypoints[1:])):
        previous = waypoints[max(0, index - 1)]
        following = waypoints[min(index + 2, len(waypoints) - 1)]
        for step in range(1, 17):
            u = step / 16.0
            u2, u3 = u * u, u * u * u
            point = tuple(
                (2 * u3 - 3 * u2 + 1) * x
                + (u3 - 2 * u2 + u) * 0.38 * (y - before)
                + (-2 * u3 + 3 * u2) * y
                + (u3 - u2) * 0.38 * (after - x)
                for before, x, y, after in zip(previous, start, end, following)
            )
            distances.append(distances[-1] + math.dist(points[-1], point))
            points.append(point)
        checkpoints.append(distances[-1])
    return points, distances, checkpoints


def traffic_route_position(route):
    """Return x, y and heading at the distance travelled on this voyage."""
    distances = route['route_sample_distances']
    points = route['route_points']
    distance = route['route_distance']
    direction = 1 if route['outbound_route'] else -1
    if direction == -1:
        distance = distances[-1] - distance
    i = max(0, min(len(points) - 2, bisect_right(distances, distance) - 1))
    start, end = points[i], points[i + 1]
    u = (distance - distances[i]) / (distances[i + 1] - distances[i])
    previous, following = points[max(0, i - 1)], points[min(i + 2, len(points) - 1)]
    heading = math.degrees(
        math.atan2(direction * (following[0] - previous[0]), -direction * (following[1] - previous[1]))
    )
    return start[0] + u * (end[0] - start[0]), start[1] + u * (end[1] - start[1]), heading


def _begin_voyage(route, rng, distance):
    index = route['voyage_index']
    types = route['vessel_cycle_types']
    outbound = index % 2 == 0
    stop = route['stop_reference']
    if index % 3 == 2:
        stop = None
    elif stop is not None and not outbound:
        stop = route['route_sample_distances'][-1] - stop
    speed = route['velocity_value'] * rng.uniform(0.87, 1.14)
    route.update(
        vessel_type=types[index % len(types)],
        outbound_route=outbound,
        planned_stop=stop,
        berth_reference_used=False,
        pause_state=0.0,
        offscreen_delay=0.0,
        route_distance=distance,
        cruising_speed=speed,
        current_route_speed=speed,
    )


def create_traffic_route(lane_spec, rng):
    waypoints, types, stop, start, speed = lane_spec
    points, distances, checkpoints = route_leg_distances(waypoints)
    route = dict(
        route_points=points,
        route_sample_distances=distances,
        vessel_cycle_types=types,
        velocity_value=speed,
        stop_reference=None if stop is None else checkpoints[stop],
        voyage_index=0,
        animation_phase=rng.uniform(0.0, math.tau),
        start_reference=checkpoints[start],
    )
    _begin_voyage(route, rng, route['start_reference'])
    return route


def advance_traffic_route(route, dt, water_factor, rng):
    """Spend scene seconds moving, waiting at a waypoint, or between voyages."""
    while dt > 0.0:
        if route['offscreen_delay']:
            waited = min(dt, route['offscreen_delay'])
            route['offscreen_delay'] -= waited
            dt -= waited
            if not route['offscreen_delay']:
                _begin_voyage(route, rng, 0.0)
            continue
        if route['pause_state']:
            waited = min(dt, route['pause_state'])
            route['pause_state'] -= waited
            dt -= waited
            continue

        stopping = route['planned_stop'] is not None and not route['berth_reference_used']
        limit = route['planned_stop'] if stopping else route['route_sample_distances'][-1]
        distance_left = limit - route['route_distance']
        target_speed = route['cruising_speed'] / (1.0 + 0.31 * (water_factor - 1.0))
        if stopping:
            target_speed *= min(1.0, 0.28 + 0.17 * distance_left)
        speed = route['current_route_speed']
        speed += (target_speed - speed) * min(1.0, dt * 1.5)
        route['current_route_speed'] = speed
        next_distance = route['route_distance'] + dt * speed
        if next_distance < limit:
            route['route_distance'] = next_distance
            return

        # Only the part of this frame spent underway belongs to the outgoing leg.
        route['route_distance'] = limit
        dt = max(0.0, dt - distance_left / speed)
        if stopping:
            route.update(
                berth_reference_used=True, pause_state=rng.uniform(3.0, 7.0) * water_factor, current_route_speed=0.0
            )
        else:
            route['offscreen_delay'] = rng.uniform(*route.get('idle_range', (3.0, 9.0)))
            route['voyage_index'] += 1
