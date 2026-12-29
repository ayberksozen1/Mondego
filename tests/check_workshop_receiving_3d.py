"""Replay staffed workshops and a crane delivery against the actual campaign ledger."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from panda3d.core import Point3, loadPrcFileData

from signing import module_without_design, sign_and_place
from verify import TESTS, load_game


class Replay:
    def __init__(self, app):
        self.app = app
        self.harbor = app.harbor_scene
        self.ops = self.harbor.operations_panel
        self.time = 0.0

    def install(self, game):
        self.app._install_session(game, (), '')
        self.app._set_harbor_clock(12.0)

    def frames(self, seconds):
        # Hold the civil hour while sampling the same scene controllers as the game loop.
        for _ in range(round(10 * seconds)):
            self.time = round(self.time + 0.1, 1)
            self.app.elapsed = self.time
            game = self.app.game
            self.harbor.update(self.time, 0.1, game)
            self.app.vessel_scene.update(self.time, 0.1, game)
            self.app.yard_staff.update(self.time, 0.1, game)
            yield self.time


def succeed(result):
    ok, reason = result
    assert ok, reason


def booked_shift(scene, game, shop, jid):
    (row,) = (r for r in game.shift_recap['workshops'] if r['shop'] == shop and r['job_id'] == jid)
    bay = shop, row['station'] - 1
    doors = scene.harbor.workshop_doors
    scene.app._set_harbor_clock(row['end_hour'] + 0.01)
    assert bay not in doors.active_stations(game)
    scene.app._set_harbor_clock((row['start_hour'] + row['end_hour']) / 2.0)
    assert doors.active_stations(game)[bay] == jid


def check_project(module, scene, save):
    from yard_sim.scene.pedestrian_traffic import traffic_blocks, warehouse_forklift_footprint

    game = module.Game.new_free_game('normal', 2)
    scene.install(game)
    jid = next(o['id'] for o in game.offers if o['type'] == 'service')
    succeed(sign_and_place(game, jid))
    succeed(game.assign_engineer(jid))
    succeed(game.assign_workers(jid, 2))
    steel = game.inventory['steel']
    succeed(game.buy_material('steel', 100, supplier='fast', defect_draw=0.99))
    assert game.inventory['steel'] == steel and game.incoming_stock('steel') == 100
    before_shift = game.to_dict()
    succeed(game.advance_day())
    assert game.shop_usage['fabrication'] == [jid] and game.inventory['steel'] == steel + 100
    booked_shift(scene, game, 'fabrication', jid)
    (event,) = (e for e in game.yard_events if e['kind'] == 'truck' and e['resource'] == 'steel')
    assert event['quantity'] == 100 and game.supply_receipts[-1]['accepted'] == 100
    snapshot = game.to_dict()
    doors, ops = scene.harbor.workshop_doors, scene.ops
    fabricators, aperture = set(), []
    lift = parked = None
    heights = []
    architect_before_vehicle = None
    loaded_moves = 0
    for _ in scene.frames(120):
        architect = scene.app.yard_staff.scene_staff[('architect', 0)]
        if ops.current_freight['forklift'] and not ops.cargo_item['forklift'].isHidden():
            forklift = ops.delivery_forklift
            area = warehouse_forklift_footprint(
                forklift.getX(), forklift.getY(), forklift.getH(), ops.FORKS_REACH, True
            )
            if architect_before_vehicle is not None:
                # The warehouse vehicle moves before pedestrians. A late position
                # correction must not mask a forklift driving into a walking person.
                assert not traffic_blocks(area, *architect_before_vehicle), 'Loaded forklift overtook the architect'
            assert not traffic_blocks(area, architect.x, architect.y), 'Architect walked into the loaded forklift'
            loaded_moves += 1
        architect_before_vehicle = architect.x, architect.y
        aperture.append(doors.fraction('fabrication', 0))
        for person in scene.app.yard_staff.crew_panel:
            if (
                getattr(person, 'workshop_inside', None) == ('fabrication', 0)
                and person.current_intent == ('shop_work', ('fabrication', 0))
                and person.fitted_bench_height
            ):
                assert not person.object_node.isHidden() and person.portable_table.isHidden()
                fabricators.add((person.trade, person.workforce_slot))
        truck = ops.current_freight['truck']
        if truck and truck.get('_crane_lift'):
            lift = ops.freight_crane
            if lift.attached and not truck['_unloaded']:
                assert not lift.pallet.isHidden() and not lift.slings.isHidden()
                hook = scene.app.render.getRelativePoint(lift.rig['load_hook'], Point3(0, 0, -0.45))
                eye = scene.app.render.getRelativePoint(lift.pallet, Point3(0, 0, lift.EYE))
                assert (hook - eye).length() < 0.02
                position = ops.delivery_truck.getPos(scene.app.render)
                parked = parked or position
                assert (position - parked).length() < 0.01
                heights.append(lift.pallet.getZ(scene.app.render))
                if not save.exists():
                    game.save(save)
            if lift.event['_unloaded']:
                node = ops.received_pallets[event['id']][1]
                assert node == lift.pallet and (node.getPos(scene.app.render).xy - lift.LANDING).length() < 0.02
    assert loaded_moves and fabricators and min(aperture) < 0.99 <= max(aperture)
    assert lift and heights and max(heights) - min(heights) > 2.5
    assert ops.current_freight['truck'] is None and ops.delivery_truck.isHidden()
    assert not ops.delivery_forklift.isHidden() and ops.forklift_operator.isHidden()
    assert game.to_dict() == snapshot

    # Replay the receipt and switch sessions while the old scene still owns a suspended pallet.
    game = module.Game.from_dict(before_shift)
    scene.install(game)
    succeed(game.advance_day())
    for _ in scene.frames(14):
        pass
    suspended = ops.freight_crane.pallet
    position = suspended.getPos(scene.app.render)
    opening = doors.fraction('workshop', 1)
    for _ in range(40):
        scene.time += 0.1
        scene.harbor.update(scene.time, 0.1, game, playing=False)
    assert suspended.getPos(scene.app.render).almostEqual(position, 0.001)
    assert abs(opening - doors.fraction('workshop', 1)) < 0.001
    assert ops.freight_crane.attached and not ops.freight_crane.event['_unloaded']
    game = module.Game.load(save)
    assert game.to_dict() == snapshot
    scene.install(game)
    assert suspended.isEmpty() and ops.freight_crane is None
    for _ in scene.frames(2):
        assert not ops.current_freight['truck'] and not ops.transfer_queues['truck']
    assert ops.delivery_truck.isHidden() and not ops.received_pallets
    succeed(game.advance_day())
    assert len(game.supply_receipts) == 1 and game.inventory['steel'] == steel + 100

    # The short guided canoe has a real coating booking on day 3.
    game = module.Game.new_free_game('normal', 2)
    scene.install(game)
    jid = game.first_delivery_step()['identity']
    succeed(sign_and_place(game, jid))
    succeed(game.assign_engineer(jid))
    succeed(game.assign_workers(jid, 2))
    succeed(game.advance_day())
    succeed(game.advance_day())
    booked_shift(scene, game, 'painting', jid)
    snapshot = game.to_dict()
    painting = set()
    for _ in scene.frames(120):
        for person in scene.app.yard_staff.crew_panel:
            if getattr(person, 'workshop_inside', None) == ('painting', 0):
                if person.current_intent == ('shop_work', ('painting', 0)) and person.fitted_bench_height:
                    painting.add((person.trade, person.workforce_slot))
    assert painting and game.to_dict() == snapshot


def check_priority(module, scene):
    game = module.Game.load(TESTS / 'saves' / 'storm_engine.json')
    scene.install(game)
    succeed(game.buy_material('steel', 100, supplier='fast', defect_draw=0.99))
    succeed(game.advance_day())
    assert {'truck', 'engine'} <= {e['kind'] for e in game.yard_events if e['day'] == game.day}
    snapshot, states = game.to_dict(), set()
    for _ in scene.frames(55):
        ops = scene.ops
        if ops.ongoing_engine_lift:
            states.add('engine')
            assert not (ops.current_freight['truck'] or {}).get('_crane_lift')
        if truck := ops.current_freight['truck']:
            states.add('truck')
            if truck.get('_unloaded'):
                states.add('receipt')
    assert states == {'engine', 'truck', 'receipt'} and game.to_dict() == snapshot


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if sys.platform.startswith('linux'):
        loadPrcFileData('receiving', 'load-display p3headlessgl')
    loadPrcFileData('receiving', 'window-type offscreen\nwin-size 640 400\nnotify-level error\naudio-library-name null')
    # This scene is staged on fixed days from signing, so its hulls start on their berths at once.
    module = module_without_design(load_game(args.game.resolve()))
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = module.ShipyardApp()
        try:
            replay = Replay(app)
            check_project(module, replay, Path(home) / 'parked.json')
            check_priority(module, replay)
            print('PASS contract crew, workshop doors, crane loading and landing, engine priority and save/reload')
        finally:
            app.destroy()
