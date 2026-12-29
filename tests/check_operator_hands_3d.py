"""Verify that logistics and yard forklift operators physically hold their cab controls."""

import argparse
import math
from pathlib import Path
from statistics import median
from types import SimpleNamespace
from unittest.mock import Mock

from panda3d.core import GeomVertexReader, NodePath, Point3, TextNode

from signing import sign_and_place
from verify import TESTS, load_game


def mesh_points(node, vehicle):
    data = node.node().getGeom(0).getVertexData()
    reader = GeomVertexReader(data, 'vertex')
    colors = GeomVertexReader(data, 'color')
    samples = {}
    while not reader.isAtEnd():
        point = tuple(vehicle.getRelativePoint(node, reader.getData3()))
        rgb = colors.getData4f()
        linear = [(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in (rgb.x, rgb.y, rgb.z)]
        samples[point] = sum(v * w for v, w in zip(linear, (0.2126, 0.7152, 0.0722)))
    return samples


def check_controls(vehicle, chassis, driver):
    cab = mesh_points(chassis, vehicle)
    person = mesh_points(driver, vehicle)
    head = driver.find('**/Cab operator head')
    assert not head.isEmpty(), (vehicle, 'missing helmeted operator')
    crown = max(p[2] for p in mesh_points(head, vehicle))
    assert 1.64 < crown < 1.72, (vehicle, 'head intersects canopy or sits too low', crown)
    # A tilted steering wheel on the left and a lift lever on the right, facing the mast.
    for angle in range(0, 360, 45):
        a = math.radians(angle)
        rim = (0.044 + 0.149 * math.cos(a), -0.325 - 0.127 * math.sin(a), 1.249 + 0.078 * math.sin(a))
        assert min(math.dist(p, rim) for p in cab) < 0.024, (vehicle, 'wheel rim', angle)
    for label, grip in (('wheel', (0.182, -0.374, 1.279)), ('lift lever', (-0.248, -0.225, 1.238))):
        control = [p for p in cab if math.dist(p, grip) < 0.055]
        hand = [p for p in person if math.dist(p, grip) < 0.065]
        assert control and hand, (vehicle, label, 'missing grip or hand')
        gap = min(math.dist(p, q) for p in control for q in hand)
        assert gap < 0.025, (vehicle, label, gap)
        # Compare the materials on the surfaces at the grip, beyond just testing their geometry.
        contrast = (median(person[p] for p in hand) + 0.05) / (median(cab[p] for p in control) + 0.05)
        assert contrast >= 3.0, (vehicle, label, 'gloves blend into the controls', contrast)


def check(module):
    game = module.Game.new_free_game(seed=42)
    app = SimpleNamespace(
        game=game,
        render=NodePath('Yard'),
        ui_fonts=(None, TextNode.getDefaultFont()),
        win=Mock(),
        setBackgroundColor=Mock(),
    )
    app.win.getGsg.return_value.getSupportsGlsl.return_value = False
    harbor = module.HarborScene(app)
    ops = harbor.operations_panel
    ops.refresh_scene(0.0, 0.0, game)
    assert ops.forklift_operator.isHidden()
    for service in ops.local_forklifts:
        cab = service.object_node
        driver = cab.find('**/Forklift operator')
        assert not driver.isHidden()
        check_controls(cab, cab.find('**/Chassis and mast'), driver)

    project = next(o['id'] for o in game.offers if o['type'] == 'service')
    assert sign_and_place(game, project)[0] and game.assign_engineer(project)[0]
    assert game.assign_workers(project, 3)[0] and game.advance_day()[0]
    saved = game.to_dict()
    assert any(e['kind'] == 'forklift' and e['day'] == game.day for e in game.yard_events)
    start = None
    moved = False
    for tick in range(1, 180):
        ops.refresh_scene(tick * 0.12, 0.12, game)
        if ops.forklift_operator.isHidden():
            if moved:
                break
            continue
        cab = ops.delivery_forklift
        if start is None:
            start = Point3(cab.getPos())
            check_controls(cab, cab, ops.forklift_operator)
        elif not moved and (start - cab.getPos()).length() > 2.0:
            check_controls(cab, cab, ops.forklift_operator)
            moved = True
    assert moved and ops.forklift_operator.isHidden()
    assert game.to_dict() == saved


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
    print('PASS both yard forklift cabs, delivery driver controls and dismount')
