"""Replay a refit relaunch and immediate dry-dock reuse with headless Panda3D nodes."""

import argparse
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from panda3d.core import GeomVertexReader, NodePath, Point3, TextNode

from check_open_powerboats_3d import hits
from signing import sign_and_place
from verify import TESTS, load_game


def _yard_scene(module, game, *, waves=False):
    app = SimpleNamespace(render=NodePath('Test yard'), game=game)
    harbor = module.HarborScene.__new__(module.HarborScene)
    harbor.app = app
    harbor.scene_root_node = app.render
    harbor.operations_panel = Mock(ongoing_engine_lift=None, yard_game=None)
    harbor.previous_berth_state = None
    harbor.marine_surface = module._MarineSurface(game.marine_conditions()) if waves else None
    harbor.shader_water_enabled = waves
    harbor.shift_scene = module._ShiftLighting(harbor)
    harbor.pier_lighting = module.PierLighting(harbor)
    harbor.navigation_lights = Mock()
    harbor.navigation_buoys = []
    harbor.sign_font = TextNode.getDefaultFont()
    harbor._build_drydock_scene()
    return module.FleetScene(app, harbor)


def _worksite(fleet, job_id, *, hidden):
    record = fleet.visual_jobs[job_id]
    for key in ('object_node', 'shadow_mesh', 'work_kit'):
        assert record[key].isHidden() == hidden, f'{key} visibility, job {job_id}'
    assert (fleet.worksite_label_position(job_id) is None) == hidden


def check(module, *, reload_midway):
    game = module.Game.load(TESTS / 'saves' / 'refit_relaunch.json')
    departing, refit, replacement = 371, 380, 391
    fleet = _yard_scene(module, game)
    harbor = fleet.harbor_scene
    fleet.update(0.0, 0.0, game)
    assert game.deliver_job(departing)[0]
    assert game.advance_day()[0] and game.day == 503
    assert sign_and_place(game, replacement)[0]
    assert game._job(refit)['location'] == 'dock' and game._job(replacement)['location'] == 'drydock'
    saved = game.to_dict()

    # The previous delivery is still leaving the shared berth when the refit wants it.
    fleet.update(0.0, 0.0, game)
    transfers = fleet.refit_transfers
    assert fleet.departure_position(departing) is not None
    assert transfers.active is None and transfers.pending[0]['job_id'] == refit
    waiting_hull = fleet.visual_jobs[refit]['object_node']
    assert not waiting_hull.isHidden()
    assert waiting_hull.getPos().almostEqual(harbor.drydock_position(game._job(refit)['type']))
    _worksite(fleet, replacement, hidden=True)

    phases = []
    reloaded = False
    for frame in range(1, 251):
        fleet.update(frame * 0.2, 0.2, game)
        motion = transfers.motion_for(refit)
        if motion is None:
            if not transfers.pending:
                break
            _worksite(fleet, replacement, hidden=True)
            continue
        phase = motion['steps'][0][0]
        if not phases or phase != phases[-1]:
            phases.append(phase)
        assert not motion['ship'].isHidden() and fleet.visual_jobs[refit]['object_node'].isHidden()
        _worksite(fleet, replacement, hidden=(phase == 'dry_relaunch'))
        if phase == 'dock_fairway':
            assert harbor.drydock_water.isHidden()
        if reload_midway and not harbor.drydock_water.isHidden():
            with TemporaryDirectory() as temporary:
                path = Path(temporary) / 'during-relaunch.json'
                game.save(path)
                restored = module.Game.load(path)
            assert restored.to_dict() == saved
            harbor.app.game = restored
            fleet.update(frame * 0.2, 0.0, restored)
            assert motion['ship'].isEmpty() and not transfers.pending and transfers.active is None
            assert harbor.drydock_water.isHidden()
            game = restored
            reloaded = True
            break
    assert reloaded == reload_midway
    if not reload_midway:
        assert phases == ['dry_relaunch', 'dock_fairway']
    assert not transfers.pending and transfers.active is None
    _worksite(fleet, replacement, hidden=False)
    for job_id in (replacement, refit):
        hull = fleet.visual_jobs[job_id]['object_node']
        assert not hull.isHidden() and hull.getPos().almostEqual(harbor.job_position(game._job(job_id)))
    assert game.to_dict() == saved


def check_queued_exchange(module):
    game = module.Game.load(TESTS / 'saves' / 'refit_relaunch.json')
    fleet = _yard_scene(module, game)
    fleet.update(0.0, 0.0, game)
    transfers = fleet.refit_transfers
    build, refit = 371, 380
    # The same save contains the original arrival, float-out and matching haul.
    # Replay that backlog and hand over the build before the arrival animation ends.
    arrival = next(e for e in game.yard_events if e['job_id'] == refit and e['kind'] == 'refit_arrival')
    outbound = next(e for e in game.yard_events if e['job_id'] == build and e['kind'] == 'float_out')
    assert fleet.start_float_out(build, game, outbound['from_bay'])
    transfers.seen = arrival['id'] - 1
    fleet.update(0.1, 0.1, game)
    assert transfers.active['event']['kind'] == 'refit_arrival'
    assert transfers.pending[0]['kind'] == 'refit_haul'
    assert game.deliver_job(build)[0]
    saved = game.to_dict()
    phases = []
    checked_unrelated = False
    for frame in range(1, 501):
        if transfers.active is None and transfers.pending:
            # An unrelated float-out owns the gate even when the original build is archived.
            unrelated = {-1: dict(animation_phase='floating_out')}
            with patch.dict(fleet.refit_transfer_panel, unrelated, clear=True):
                transfers.update(game, 0.0)
                assert transfers.active is None and transfers.pending
            checked_unrelated = True
        fleet.update(0.1 + frame * 0.2, 0.2, game)
        motion = transfers.motion_for(refit)
        if motion and motion['event']['kind'] == 'refit_haul':
            phase = motion['steps'][0][0]
            if not phases or phases[-1] != phase:
                phases.append(phase)
        if not motion and not transfers.pending and not fleet.recent_launches:
            break
    assert checked_unrelated and phases == ['clear_berth', 'wait_float_out', 'exchange_approach', 'dry_haul']
    assert not fleet.pending_departures and not fleet.is_launching(build) and not fleet.recent_launches
    assert transfers.active is None and not transfers.pending
    dock = fleet.harbor_scene.drydock_position(game._job(refit)['type'])
    assert fleet.visual_jobs[refit]['object_node'].getPos().almostEqual(dock)
    assert game.to_dict() == saved


def check_keel_blocks(module):
    game = module.Game.load(TESTS / 'saves' / 'handover.json')
    assert game.deliver_job(263)[0]
    assert game.install_cameras()[0]
    for building in ('guardhouse', 'fence'):
        assert game.order_naval_security(building)[0]
    assert game.set_yard_focus('naval')[0]
    while not game.naval_security_status()['active']:
        if game.day == 393:
            assert game.order_naval_security('certificate')[0]
        assert game.advance_day()[0]
    fleet = _yard_scene(module, game)
    fleet.update(0.0, 0.0, game)
    assert game._new_offer('navy_hospital_36')
    identity = game.offers[-1]['id']
    assert sign_and_place(game, identity)[0]
    saved = game.to_dict()
    fleet.update(0.0, 0.0, game)
    job = game._job(identity)
    assert (job['type'], job['location']) == ('navy_hospital_36', 'drydock')
    root = fleet.scene_root_node
    harbor = fleet.harbor_scene
    frame = fleet.visual_jobs[job['id']]['hull_mesh']
    assert frame.getTightBounds(root)[0].z <= harbor.DRY_DOCK_BLOCK_TOP, 'Hull frames hovering above blocks'

    # Check the rendered plating itself against the tops of the keel blocks.
    for kind in module.BOAT_TYPES:
        if game.mega_required(kind):
            plating = fleet.build_vessel_model(kind, module._NavalArchitecture.PRIMER_HULL, root)
            plating.setPos(*harbor.drydock_position(kind))
            keel_z = plating.getTightBounds(root)[0].z
            assert abs(keel_z - harbor.DRY_DOCK_BLOCK_TOP) < 0.0001, (kind, keel_z)
            plating.removeNode()
    assert game.to_dict() == saved


def _storm_handover(module):
    game = module.Game.load(TESTS / 'saves' / 'handover.json')
    while game.day < 527:
        assert game.advance_day()[0]
    assert game.advance_day({'weather_factor': module.WEATHER_FACTORS['storm']})[0]
    assert game.weather == 'storm'
    return game


def check_storm_refit(module):
    game = _storm_handover(module)
    fleet = _yard_scene(module, game, waves=True)
    surface = fleet.harbor_scene.marine_surface
    fleet.update(0.0, 0.0, game)
    assert sign_and_place(game, 410)[0]
    saved = game.to_dict()
    fleet.update(4.5, 2.2, game)
    transfers = fleet.refit_transfers
    motion = transfers.active
    assert motion['vessel_type'] == 'coastal_patrol_13'
    phase, route, duration = motion['steps'][0]
    assert phase == 'water'
    x, y, z, h = transfers._water_pose(route, 2.2 / duration)
    hull, tug = motion['ship'], motion['tug']
    for time in (4.5, 8.05):
        fleet.update(time, 0.0, game)
        heave, pitch, roll = surface.boat_motion(x, y, h, 13.0, time)
        assert abs(heave) > 0.4
        assert hull.getPos().almostEqual((x, y, z + heave), 0.0001), 'Refit hull lost contact with the sea'
        assert hull.getHpr().almostEqual((h, pitch, roll), 0.0001)
        heave, pitch, roll = surface.boat_motion(tug.getX(), tug.getY(), tug.getH(), transfers.TUG_WAKE_LENGTH, time)
        assert abs(heave) > 0.5 and abs(tug.getZ() - (0.03 + heave)) < 0.0001
        assert tug.getHpr().almostEqual((h, pitch, roll), 0.0001)
        bow, stern = motion['tow_cables']
        root = fleet.scene_root_node
        assert bow.getPos(root).almostEqual(
            root.getRelativePoint(hull, Point3(0.0, -0.45 * 13.0, 0.075 * 13.0)), 0.0001
        )
        assert root.getRelativePoint(stern, Point3(0.0, 1.0, 0.0)).almostEqual(
            root.getRelativePoint(tug, Point3(0.0, 1.68, 0.97)), 0.0001
        )
        assert motion['shadow'].getShader() == motion['wake'].getShader() and motion['shadow'].getShader()
    assert game.to_dict() == saved

    # A new flagship delivered on the same shift crosses a displaced crest.
    assert game.deliver_job(263)[0]
    saved = game.to_dict()
    fleet.update(38.8, 0.0, game)
    fleet.update(48.4, 9.6, game)
    (departure,) = fleet.recent_launches
    ship = departure['object_node']
    heave, pitch, roll = surface.boat_motion(ship.getX(), ship.getY(), ship.getH(), 55.0, 48.4)
    base_z = departure['departure'][2] + 0.065 * math.sin(9.6 * 2.1)
    assert abs(ship.getZ() - base_z - heave) < 0.0001 and abs(ship.getP() - pitch) < 0.0001
    assert abs(ship.getR() - (1.1 * math.sin(9.6 * 1.8) + roll)) < 0.0001
    assert departure['wake'].getShader() == departure['shadow_mesh'].getShader() and departure['wake'].getShader()
    wake = departure['wake']
    mesh = wake.find('**/+GeomNode').node().getGeom(0)
    points = GeomVertexReader(mesh.getVertexData(), 'vertex')
    vertices = [points.getData3f() * wake.getSx() for _ in range(mesh.getVertexData().getNumRows())]
    triangles = mesh.getPrimitive(0)
    for i in range(0, triangles.getNumVertices(), 3):
        a, b, c = (vertices[triangles.getVertex(i + j)] for j in range(3))
        assert max((a - b).length(), (b - c).length(), (c - a).length()) <= 2.0, 'Unsampled gap across the wake'
    assert game.to_dict() == saved


def check_christening(module):
    game = module.Game.load(TESTS / 'saves' / 'drydock.json')
    fleet = _yard_scene(module, game)
    fleet.update(0.0, 0.0, game)
    assert game.advance_day()[0]
    saved = game.to_dict()
    touched = sprayed = False
    for frame in range(1, 481):
        fleet.update(frame / 60.0, 1 / 60.0, game)
        motion = fleet.motion_for(224)
        fx = motion.get('christening') if motion else None
        if not fx:
            continue
        ship = fleet.visual_jobs[224]['object_node']
        point = ship.getRelativePoint(fx['root'], Point3(0, 0, 0))
        bottle = fx['bottle']
        if not bottle.isHidden():
            base = ship.getRelativePoint(bottle, Point3(0, 0, 0))
            neck = ship.getRelativePoint(bottle, Point3(0, 0, 0.91))
            assert neck.x > base.x, 'Bottle neck passed through the bow before the base struck'
            if abs(fx['age'] - 0.5) < 0.001:
                # Check the contact against the visible bow of this hull form.
                plating = fleet.visual_jobs[224]['hull_mesh']
                strike = plating.getRelativePoint(ship, point)
                length = module.BOAT_TYPES['superyacht_55']['length']
                assert -0.46 * length < strike.y < -0.38 * length and strike.z > 0
                bow = hits(plating, (length, strike.y, strike.z), (-1.0, 0.0, 0.0))
                assert bow and abs(strike.x - max(p.x for p in bow)) < 0.008
                assert (base - point).length() < 0.001
                cork = ship.getRelativePoint(bottle, Point3(0, 0, 0.94))
                assert 0.45 < (cork - base).length() < 0.47, 'Bottle scaled up with the ship'
                touched = True
        else:
            assert touched and not fx['burst'].isHidden()
            sprayed = True
    assert touched and sprayed and fleet.motion_for(224)['christened']
    assert game.to_dict() == saved

    canoe = fleet.build_vessel_model('canoe_3', 4, fleet.scene_root_node)
    swing = {'vessel_type': 'canoe_3'}
    for _ in range(4):
        fleet._christen(swing, canoe, 0.13)
    fx = swing['christening']
    assert not fx['bottle'].isHidden() and fx['bottle'].getPos(fx['root']).length() < 0.001
    fleet._christen(swing, canoe, 0.13)
    assert fx['bottle'].isHidden() and not fx['burst'].isHidden()
    fleet._release_tow(swing)
    canoe.removeNode()

    # Check conventional, twin and submerged hull shapes in both fitting stages.
    for kind in module._NavalArchitecture.MODEL_PALETTE:
        for stage in (2, 4):
            hull = fleet.build_vessel_model(kind, stage, fleet.scene_root_node)
            contact = fleet._bow_contact(hull, kind)
            assert contact is not None, (kind, stage)
            bow, normal = contact
            assert bow.x > 0 and bow.y < 0 and normal.x > 0 and abs(normal.length() - 1.0) < 0.001
            assert hull.find('**/+CollisionNode').isEmpty()
            hull.removeNode()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    module = load_game(args.game.resolve())
    check(module, reload_midway=False)
    check(module, reload_midway=True)
    check_queued_exchange(module)
    check_keel_blocks(module)
    check_storm_refit(module)
    check_christening(module)
    print('PASS dry-dock reuse, mid-transfer reload, keel blocks, early handover, storm refit tow and flagship wake')
