"""Replay the three coastal routes in both directions without a renderer."""

from importlib import import_module
from math import dist, isclose
from random import Random


def _check_waits(navigation, route):
    remaining = 1 / 32
    wait = 2 * remaining
    stop = route['planned_stop']
    stopped = dict(route, berth_reference_used=True, route_distance=stop, current_route_speed=0.0, pause_state=wait)
    navigation.advance_traffic_route(stopped, wait + remaining, 1.0, Random(42))
    expected_speed = route['cruising_speed'] * 1.5 * remaining
    assert isclose(stopped['route_distance'], stop + remaining * expected_speed, abs_tol=1e-10)

    waiting = dict(route, offscreen_delay=wait, route_distance=route['route_sample_distances'][-1], voyage_index=1)
    navigation.advance_traffic_route(waiting, wait + remaining, 1.0, Random(42))
    assert waiting['vessel_type'] == route['vessel_cycle_types'][1]
    assert isclose(waiting['route_distance'], remaining * waiting['cruising_speed'], abs_tol=1e-10)


def check(module, save_path):
    package = module.Game.__module__.split('.')[0]
    navigation = import_module(f'{package}.scene.harbor_navigation')
    rng = Random(4229)
    observed = {}
    for lane in navigation.TRAFFIC_LANES:
        waypoints, vessels, _, first_waypoint, _ = lane
        route = navigation.create_traffic_route(lane, rng)
        points, distances, stops = navigation.route_leg_distances(waypoints)
        total = distances[-1]

        def pose(distance, outbound):
            route.update(outbound_route=outbound, route_distance=distance)
            return navigation.traffic_route_position(route)

        assert route['vessel_type'] == vessels[0] and route['outbound_route']
        assert route['route_distance'] == stops[first_waypoint]
        if route['planned_stop'] is not None:
            _check_waits(navigation, route)
        assert len(stops) == len(waypoints) and len(points) == len(distances)
        for waypoint, at in zip(waypoints, stops):
            assert dist(pose(at, True)[:2], waypoint) < 1e-8
        for start, end in zip(distances, distances[1:]):
            assert end > start
            at = (start + end) / 2
            forward = pose(at, True)
            reverse = pose(total - at, False)
            assert dist(forward[:2], reverse[:2]) < 1e-8
            assert isclose((reverse[2] - forward[2]) % 360, 180.0, abs_tol=1e-8)
        halfway = pose(total / 2, True)
        observed[vessels[0]] = dict(
            start=list(waypoints[first_waypoint]),
            length=round(total, 3),
            halfway=[round(value, 3) for value in halfway],
        )
    return observed
