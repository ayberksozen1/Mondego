"""Follow a completed large refit and a dry-dock float-out through cast-off."""

import argparse
from pathlib import Path

from check_dock_reuse_3d import _yard_scene
from check_large_tow_departure_3d import check_wake, hardware
from verify import TESTS, load_game


def ready_refit(module):
    game = module.Game.load(TESTS / 'saves/refit_relaunch.json')
    assert game.deliver_job(371)[0] and game.advance_day()[0]
    assert game.paid_survey(380)[0] and game.advance_day()[0]
    job = game._job(380)
    assert game.day == 504 and job['location'] == 'dock' and game.spec_can_deliver(job)
    return game


def tug_length(tug, root):
    low, high = tug.getTightBounds(tug)
    return (high.y - low.y) * tug.getScale(root).y


def check_refit(module):
    game = ready_refit(module)
    fleet = _yard_scene(module, game, waves=True)
    root = fleet.scene_root_node
    clear = hardware(fleet, game)
    fleet.update(0.0, 0.0, game)
    assert game.deliver_job(380)[0]
    event = game.yard_events[-1]
    assert event['kind'] == 'refit_departure' and event['job_id'] == 380
    saved = game.to_dict()
    observed = set()
    wake_seen = set()
    motion = None
    for frame in range(1, 438):
        time = frame / 20
        fleet.update(time, 0.05, game)
        running = fleet.refit_transfers.active
        if running is None:
            break
        motion = running
        assert 'tug' in motion, 'The large refit left without a harbor tug'
        assert motion['departure'] == fleet.harbor_scene.MEGA_QUAY
        ship, tug, lines = motion['ship'], motion['tug'], motion['tow_cables']
        assert not ship.isHidden() and not tug.isHidden()
        assert abs(tug_length(tug, root) - 18.0) < 0.14, 'Refit did not receive the full-size escort'
        ship_lo, ship_hi = ship.getTightBounds(root)
        tug_lo, tug_hi = tug.getTightBounds(root)
        for node, lo, hi in ((ship, ship_lo, ship_hi), (tug, tug_lo, tug_hi)):
            clear(node, (lo.x, hi.x, lo.y, hi.y), ('completed refit', node.getName(), time))
        assert tug_hi.y < ship_lo.y - 0.02, ('Escort overlaps refit vessel', time)
        if time <= 1.4:
            assert all(line.isHidden() for line in lines)
            observed.add('approach')
        elif 3.0 < time < 15.7:
            assert all(not line.isHidden() for line in lines)
            assert lines[0].getPos(root).almostEqual(motion['tow_eye'].getPos(root), 0.001)
            fairlead = tug.find('**/Aft towing fairlead')
            assert not fairlead.isEmpty()
            assert root.getRelativePoint(lines[-1], (0.0, 1.0, 0.0)).almostEqual(fairlead.getPos(root), 0.001)
            if time > 4.9:
                assert check_wake(root, motion['escort_wake'], tug) and motion['wake'].isHidden()
                wake_seen.add('escort wash')
            observed.add('connected')
        elif 16.5 < time <= 20.0:
            assert all(line.isHidden() for line in lines)
            assert not motion['escort_wake'].isEmpty() and not motion['wake'].isEmpty()
            if time > 18.4:
                assert check_wake(root, motion['wake'], ship)
                wake_seen.add('ship wash')
            observed.add('released')
    assert observed == {'approach', 'connected', 'released'} and fleet.refit_transfers.active is None
    assert wake_seen == {'escort wash', 'ship wash'}
    for key in ('ship', 'tug', 'wake', 'escort_wake'):
        assert motion[key].isEmpty(), f'Leaked refit animation node: {key}'
    assert all(line.isEmpty() for line in motion['tow_cables']) and game.to_dict() == saved


def check_float_out(module):
    game = module.Game.load(TESTS / 'saves/drydock.json')
    fleet = _yard_scene(module, game)
    root = fleet.scene_root_node
    fleet.update(0.0, 0.0, game)
    assert game.advance_day()[0] and fleet.start_float_out(224, game)
    saved = game.to_dict()
    motion = fleet.refit_transfer_panel[224]
    lengths = []
    escort = None
    observed = set()
    for frame in range(1, 424):
        time = frame / 20
        fleet.update(time, 0.05, game)
        if 7.1 < time < 9.0:
            tug = motion['tug']
            assert abs(tug_length(tug, root) - 4.081) < 0.02, 'Open-water escort entered the dry dock'
            assert tug.find('**/Aft towing fairlead').isEmpty()
            observed.add('compact tug')
        if 19.2 < time < 21.0:
            tug, cables = motion['tug'], motion['tow_cables']
            if escort is not None:
                assert tug == escort, 'The pilot tug jumped to a replacement at release'
            escort = tug
            bow = fleet.visual_jobs[224]['object_node'].getTightBounds(root)[0].y
            assert tug.getTightBounds(root)[1].y < bow - 0.02
            if 19.55 < time < 20.1:
                lengths.append(sum(cable.getSy() for cable in cables))
            if 20.15 < time < 20.45:
                assert all(cable.isHidden() for cable in cables) and not tug.isHidden()
                observed.add('untied')
            if 20.8 < time < 21.0:
                assert tug.getColorScale().w < 0.6
                observed.add('peeling away')
    assert len(lengths) >= 8 and all(a > b for a, b in zip(lengths, lengths[1:]))
    assert observed == {'compact tug', 'untied', 'peeling away'} and 224 not in fleet.refit_transfer_panel
    assert escort.isEmpty() and all(cable.isEmpty() for cable in motion['tow_cables'])
    assert game.to_dict() == saved


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    module = load_game(args.game.resolve())
    check_refit(module)
    check_float_out(module)
    print('PASS 18 m refit escort, physical tow, wakes, and compact dry-dock tug')
