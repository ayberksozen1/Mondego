"""Check real dry-dock fender meshes against flagship and refit hull passages."""

import argparse
from importlib import import_module
from pathlib import Path

from panda3d.core import GeomVertexReader

from check_dock_reuse_3d import _yard_scene
from verify import TESTS, load_game


def check(module, save_path=None):
    game = module.Game.load(save_path or TESTS / 'saves' / 'drydock.json')
    fleet = _yard_scene(module, game)
    harbor = fleet.harbor_scene
    root = fleet.scene_root_node
    dock = harbor.drydock_basin
    x, y = harbor.DRY_DOCK_X, harbor.DRY_DOCK_Y
    gate_y, floor, sea = harbor.DRY_DOCK_GATE_Y, harbor.DRY_DOCK_FLOOR, harbor.DRY_DOCK_SEA_LEVEL
    node = harbor.drydock_scene.find('**/Dry dock rubber fenders')
    assert not node.isEmpty(), 'The operational dry dock has no rubber fenders'
    reader = GeomVertexReader(node.node().getGeom(0).getVertexData(), 'vertex')
    points = []
    while not reader.isAtEnd():
        points.append(root.getRelativePoint(node, reader.getData3f()))

    west = [point for point in points if point.x < x]
    east = [point for point in points if point.x > x]
    left = max(point.x for point in west)
    right = min(point.x for point in east)
    wall_left, wall_right = min(point.x for point in west), max(point.x for point in east)
    assert right - left >= 12.27, (left, right)
    assert abs((x - left) - (right - x)) < 0.0001
    for wall in (west, east):
        stations = sorted({point.y for point in wall})
        assert 1 + sum(b - a > 1.0 for a, b in zip(stations, stations[1:])) == 8
        assert min(stations) > gate_y + 3.9 and max(stations) < 24.0
        assert all(
            abs(local - blocked) > 1.3 for local in stations for blocked in (-24.0, -15.7, -11.0, 2.0, 12.8, 15.0)
        )
        assert min(point.z for point in wall) < -1.3
        assert max(point.z for point in wall) > 1.5

    sampled = {}
    for kind in module.BOAT_TYPES:
        if game.mega_required(kind) and game._dry_dock_design_fits(kind):
            hull = fleet.build_vessel_model(kind, 4, root)
            low, high = hull.getTightBounds(root)
            sampled[kind] = low, high
            hull.removeNode()
    assert 'superyacht_55' in sampled and len(sampled) >= 9
    minimum = min(min(x + low.x - left, right - x - high.x) for low, high in sampled.values())
    assert minimum > 0.60, minimum

    # Check every normal flood, pass and drain phase across the one-metre tidal envelope.
    transfer = import_module('yard_sim.scene.dock_transfer')
    m = node.getMat(root)
    previous = game.to_dict()
    for tide in (-0.55, 0.45):
        afloat_z = harbor.MEGA_QUAY[2] + tide
        berth = (*harbor.MEGA_QUAY[:2], afloat_z)
        wet = (x, -72.0, afloat_z, 0.0)
        for kind, (low, high) in sampled.items():
            dry = harbor.drydock_position(kind)
            station = wet, y, dry[2]
            for step in range(round(transfer.FLOAT_OUT_CYCLE.duration * 10) + 1):
                t = step / 10
                refit_time = min(t, transfer.REFIT_CYCLE.duration)
                frames = (
                    transfer.sample_float_out(t, dry, berth, floor, sea + tide),
                    transfer.sample_refit_gate('dry_haul', station, refit_time, floor, sea + tide),
                    transfer.sample_refit_gate('dry_relaunch', station, refit_time, floor, sea + tide),
                )
                for state in frames:
                    pos_x, pos_y, _, heading = state.pose
                    overlaps_x = wall_left <= pos_x + high.x and pos_x + low.x <= wall_right
                    overlaps_y = stations[0] <= pos_y + high.y and pos_y + low.y <= stations[-1]
                    if overlaps_x and overlaps_y:
                        assert heading == 0.0
                        assert min(pos_x + low.x - left, right - pos_x - high.x) > 0.60, (t, tide, kind)
                    if kind == 'superyacht_55':
                        dock.set_state(state.flooding, state.opening)
                        assert node.getMat(root) == m
    dock.set_state()
    assert game.to_dict() == previous

    # Replay the archived flagship's real day-329 float-out through the fleet renderer.
    fleet.update(0.0, 0.0, game)
    assert game.advance_day()[0] and game._job(224)['location'] == 'dock'
    passages = 0
    geometry = fleet.visual_jobs[224]['object_node']
    after_shift = game.to_dict()
    for frame in range(1, 111):
        fleet.update(frame * 0.2, 0.2, game)
        if geometry.getY() < gate_y and abs(geometry.getX() - x) < 0.02:
            low, high = geometry.getTightBounds(root)
            if low.y < gate_y < high.y:
                assert min(low.x - left, right - high.x) > 0.60
                assert harbor.drydock_gate.getTightBounds(root)[1].z < low.z
                passages += 1
    assert passages > 0 and not fleet.is_launching(224) and game.to_dict() == after_shift
    print(
        f'Dry dock rubber clearance {right - left:.2f} m, minimum hull-side gap {minimum:.2f} m, '
        f'{len(sampled)} hulls at both tide extremes, {passages} flagship gate frames.'
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    check(load_game(args.game.resolve()))
