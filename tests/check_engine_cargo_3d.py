"""Check supplier truck loading and follow the freight model from its pallet to the engine crane."""

import argparse
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from panda3d.core import GeomNode, GeomVertexReader, NodePath, Point3, TextNode

from verify import TESTS, load_game


def engine_vertices(root):
    # Compare visible cargo geometry independently of batching, the timber pallet and the bridle.
    ignored = {(150, 119, 88), (186, 155, 113), (224, 175, 85)}
    parts = root.findAllMatches('**/+GeomNode')
    if isinstance(root.node(), GeomNode):
        parts.addPath(root)
    result = set()
    for part in parts:
        for geom in part.node().getGeoms():
            data = geom.getVertexData()
            color, vertex = GeomVertexReader(data, 'color'), GeomVertexReader(data, 'vertex')
            while not vertex.isAtEnd():
                rgb = tuple(round(v * 255) for v in tuple(color.getData4())[:3])
                xyz = root.getRelativePoint(part, vertex.getData3())
                if rgb not in ignored:
                    result.add((rgb, tuple(round(v, 4) for v in xyz)))
    return result


def check_truck_cargo(ops):
    truck, deck = ops.delivery_truck, ops.cargo_item['truck']
    for supplier in ops.supplier_vehicle_models:
        # Usable bed behind the cab, or the narrower certified carrier's closed box.
        front, back, width = (-1.055, 2.875, 2.02) if supplier == 'reliable' else (-1.34, 3.37, 2.19)
        for key in ops.freight_batches:
            ops._prepare_lift_load('truck', dict(supplier=supplier, resource=key, quantity=1))
            first, second = [lot.getTightBounds(truck) for lot in deck.getChildren()]
            assert front < first[0].y and first[1].y < second[0].y and second[1].y < back, (supplier, key)
            for low, high in (first, second):
                assert -width / 2 < low.x < high.x < width / 2 and abs(low.z - 1.08) < 0.001
                assert supplier != 'reliable' or high.z < 2.49, f'{key} protrudes through the truck roof'


def check(module):
    game = module.Game.load(TESTS / 'saves' / 'storm_engine.json')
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
    check_truck_cargo(ops)
    ops.refresh_scene(0.0, 0.0, game)
    for shift in range(1, 8):
        assert game.advance_day()[0]
        events = [e for e in game.yard_events if e['day'] == game.day and e['kind'] == 'engine']
        if events:
            (event,) = events
            break
        ops.refresh_scene(shift * 0.01, 0.0, game)
    else:
        raise AssertionError('The service boat did not receive its engine within seven shifts')
    assert event['resource'] == 'engine_medium'
    saved = game.to_dict()
    ops.refresh_scene(0.1, 0.0, game)

    # Replay the ordinary service-boat event first, then exercise the other catalog loads.
    for key in (event['resource'], *(k for k in module.ENGINE_MODELS if k != event['resource'])):
        if key != event['resource']:
            pickup = ops._engine_handling_positions(event)['pickup_reference']
            ops._place_logistics_pallet(dict(event, kind='forklift', resource=key), pickup, 0.0, 27.0)
            ops.engine_lift_queue.append(dict(event, resource=key))
            ops._animate_engine_installation(0.1, 0.0)
        lift = ops.ongoing_engine_lift
        assert lift and not ops.suspended_engine.isHidden()
        freight = engine_vertices(ops.freight_batches[key])
        assert freight and freight == engine_vertices(ops.suspended_engine), f'{key} changed model at pickup'
        pallet = lift['pickup_pallet']
        assert not pallet.isHidden() and (ops.suspended_engine.getPos() - pallet.getPos()).length() < 0.001
        assert abs(ops.suspended_engine.getH() - pallet.getH()) < 0.001 and not engine_vertices(pallet)
        assert ops.suspended_engine.getScale() == (1.0, 1.0, 1.0) and ops.engine_lifting_slings.isHidden()

        ops._animate_engine_installation(3.8, 3.7)
        assert not ops.engine_lifting_slings.isHidden()
        crane = harbor.quay_crane_models[lift['crane_number']]
        hook = harbor.scene_root_node.getRelativePoint(crane['load_hook'], Point3(0.0, 0.0, -0.45))
        eye = harbor.scene_root_node.getRelativePoint(
            ops.suspended_engine, Point3(0.0, 0.0, lift['engine_targets']['eye_height'])
        )
        assert (eye - hook).length() < 0.002, f'{key} is detached from its hook'
        assert engine_vertices(ops.suspended_engine) == freight
        ops._animate_engine_installation(8.1, 4.3)
        assert ops.ongoing_engine_lift is None and ops.suspended_engine.isHidden()
    assert game.to_dict() == saved


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
    print('PASS pallet-to-hook continuity, fitted slings and release for all engine models')
