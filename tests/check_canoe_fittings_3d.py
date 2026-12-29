"""Check canoe fittings, small-craft keel support and release from the slipway."""

import argparse
import math
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from panda3d.core import GeomVertexReader, NodePath, Point3, TextNode

from signing import sign_and_place
from verify import TESTS, load_game


def check_slipway(module):
    game = module.Game.new_free_game('easy', seed=1980)
    jid = game.first_delivery_step()['identity']
    assert sign_and_place(game, jid)[0] and game.assign_engineer(jid)[0] and game.assign_workers(jid, 2)[0]
    assert game.advance_day()[0] and game.advance_day()[0] and game.inspect_hull(jid)[0] and game.advance_day()[0]
    app = SimpleNamespace(
        game=game,
        render=NodePath('Yard'),
        ui_fonts=(None, TextNode.getDefaultFont()),
        win=Mock(),
        setBackgroundColor=Mock(),
        elapsed=0.0,
    )
    app.win.getGsg.return_value.getSupportsGlsl.return_value = False
    harbor = module.HarborScene(app)
    fleet = app.vessel_scene = module.FleetScene(app, harbor)
    ops = harbor.operations_panel

    def frame(t, dt):
        app.elapsed = t
        ops.refresh_scene(t, dt, game)
        fleet.update(t, dt, game)

    frame(0.0, 0.0)
    hull = fleet.visual_jobs[jid]['hull_mesh']
    keel = hull.getTightBounds(app.render)[0].z
    first = ops.hull_cradles[0].find('**/Small-craft padded trestles')
    assert not first.isEmpty(), 'The tutorial canoe floats between the full-size keel blocks'
    assert game.advance_day()[0] and game.service_maintenance_group('site')[0]
    assert game.service_maintenance_group('workshop')[0] and game.advance_day()[0]
    assert game._job(jid)['location'] == 'dock'
    saved = game.to_dict()
    for i in range(55):
        frame(i * 0.25, 0.25)
        if i == 24:
            assert fleet.visual_jobs[jid]['hull_mesh'].getTightBounds(app.render)[0].z > keel + 1.0
            assert ops.hull_cradles[0].find('**/Small-craft padded trestles') == first
    tight_turn = stern_wash = backing = False
    previous = None
    for i in range(55, 2400):
        frame(13.5 + (i - 54) / 60.0, 1 / 60.0)
        motion = fleet.motion_for(jid)
        if not motion:
            break
        if motion['animation_phase'] != 'sailing':
            continue
        tug, wake = motion['tug'], motion['launch_wake']
        pos = tug.getPos()
        if previous is not None:
            move = pos - previous
            a = math.radians(tug.getH())
            headway = 60.0 * (move.x * math.sin(a) - move.y * math.cos(a))
            if headway > 0.4:
                assert not wake.isHidden()
                foam = app.render.getRelativePoint(wake, Point3(0.0, fleet.WAKE_START, 0.0))
                transom = app.render.getRelativePoint(tug, Point3(0.0, 1.96, 0.0))
                assert math.hypot(foam.x - transom.x, foam.y - transom.y) < 0.02, 'Foam detached from tender stern'
                stern_wash = True
            if headway < -0.5:
                assert wake.isHidden(), 'Forward wake showing while tender backs into its berth'
                backing = True
        previous = pos
        pose, approach, connected, _ = fleet._navigate_vessel(motion)
        if connected and approach[3] and abs(pose[3]) > 5.0:
            hull = fleet.visual_jobs[jid]['object_node']
            first, last = motion['tow_cables']
            lead = hull.getRelativePoint(first, Point3(0, 0, 0))
            width, sheer = module._NavalArchitecture.hull_waterline('canoe_3', 2.2)
            assert abs(lead.y - 0.66) < 0.001 and abs(lead.x - 0.3 * width) < 0.025
            assert abs(lead.z - 0.3 * (0.69 + sheer)) < 0.015, 'Line missed the canoe gunwale'
            tug_lead = tug.getRelativePoint(last, Point3(0.0, 1.0, 0.0))
            assert tug_lead.almostEqual(Point3(-0.86, 0.68, 0.87), 0.002), 'Line missed the tender cleat'
            tight_turn = True
    assert tight_turn and stern_wash and backing, 'Missing turn, forward tow or reverse maneuver'
    assert ops.hull_cradles[0].find('**/Small-craft padded trestles').isEmpty()
    assert game.to_dict() == saved

    # Fit the single-keel and twin-hull dinghies to either slipway at each height.
    kinds = [key for key, spec in module._NavalArchitecture.MODEL_PALETTE.items() if spec[0] <= 5.0]
    assert 'pedalo_4' in kinds and 'canoe_3' in kinds
    for level in range(3):
        game.yard_capacity_levels['slipway'] = level
        ops.cancel_lift_animation()
        ops._sync_capacity_upgrades(game)
        for bay in (0, 1):
            for kind in kinds:
                ops.sync_small_craft_stands([dict(location='slipway', bay=bay, type=kind)], set())
                stand = ops.hull_cradles[bay].find('**/Small-craft padded trestles')
                data = stand.node().getGeom(0).getVertexData()
                pos, color = GeomVertexReader(data, 'vertex'), GeomVertexReader(data, 'color')
                top = []
                while not pos.isAtEnd():
                    pt = app.render.getRelativePoint(stand, pos.getData3())
                    if tuple(round(v * 255) for v in tuple(color.getData4())[:3]) == (112, 94, 77):
                        top.append(pt)
                x, y, z = harbor.cradle_position(bay)
                scale = module._NavalArchitecture.MODEL_PALETTE[kind][0] / 10.0
                if level == 0 and kind == 'canoe_3':
                    assert abs(min(p.z for p in top) - keel) < 0.001
                lowest = min(p.z for p in top)
                centers = {round(abs(p.x - x), 3) for p in top if abs(p.z - lowest) < 0.001}
                pontoon = module._NavalArchitecture.TWIN_HULL_TYPES.get(kind, (0.0,))[0] * scale
                assert round(pontoon, 3) in centers, ('Missed keel', kind, bay, level)
                assert abs(min(p.z for p in top) - z - module._NavalArchitecture.keel_height(kind) * scale) < 0.001
                assert min(p.y for p in top) < y < max(p.y for p in top)
                assert (
                    abs(stand.getTightBounds(app.render)[0].z - (1.70 + 0.059 * harbor.BERTH_ELEVATIONS[level])) < 0.001
                )
            ops.sync_small_craft_stands([dict(location='slipway', bay=bay, type='service')], set())
            assert ops.hull_cradles[bay].find('**/Small-craft padded trestles').isEmpty()


def check(module):
    check_slipway(module)
    design = module._NavalArchitecture
    on_land = module._HullConstruction('canoe_3', 4)
    design._add_canoe_fittings(on_land.m)
    for boat in (on_land, design('canoe_3', 3), design('canoe_3', 4)):
        seats = {tuple(p) for p, _, color in boat.m.vertices if color == 'DED0A4'}
        assert len(seats) == 16, 'Expected two complete seat planks'
        brace = [p for p, _, color in boat.m.vertices if color == 'DBBD83']
        assert brace and min(p.x for p in brace) < 0 < max(p.x for p in brace)
        # Side checks cover both edges of each tapered seat. The thwart's
        # end cap meets the lining through its center, along its axis.
        tips = list(seats) + [(x, -1.62, 0.745) for x in (min(p.x for p in brace), max(p.x for p in brace))]
        for x, y, _ in tips:
            beam, _ = design.hull_waterline('canoe_3', y)
            # At seat height the lining is at most 94.5% of the section's
            # half-beam. The outside skin is at least 98% on both models.
            assert 0.945 * beam <= abs(x) <= 0.98 * beam, f'Unsupported or exposed canoe fitting at {x=:.3f}, {y=:.3f}'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
    print('PASS canoe fittings and small-craft slipway supports from construction through launch')
