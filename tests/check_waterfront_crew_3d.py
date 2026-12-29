"""Replay a flagship trial and two customer refits, inspecting the actual crew on the piers."""

import argparse
import math
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from panda3d.core import loadPrcFileData

from check_intertidal_shore_3d import changed_pixels
from signing import sign_and_place
from verify import TESTS, load_game

ROLES = ('captain', 'marine_engineer', 'deckhand', 'diver')


def succeed(action):
    ok, detail = action
    assert ok, detail


def hires(game, roles):
    for role in roles:
        succeed(game.hire_trial_crew(role))


def visible(staff):
    return [
        person
        for key, person in staff.scene_staff.items()
        if key[0] == 'trial' and person.duty_assignment and not person.object_node.isHidden()
    ]


def visit(app, game):
    app._install_session(game, (), '')
    app._set_harbor_clock(10.0)


def update(app, dt):
    app.elapsed += dt
    for scene in (app.harbor_scene, app.vessel_scene, app.yard_staff):
        scene.update(app.elapsed, dt, app.game)


def check_flagship(app, module):
    game = module.Game.load(TESTS / 'saves' / 'drydock.json')
    (ship,) = game.jobs
    hires(game, game.trial_crew_status(ship)['missing'])
    hires(game, ('diver',))
    succeed(game.assign_trial_diver(ship['id']))
    succeed(game.advance_day())
    assert ship['location'] == 'dock' and game.sea_trial_weather_block() == ''
    succeed(game.paid_survey(ship['id']))
    assert game.trial_crew_requirements(ship) == ROLES[:3]
    # Reload in port after float-out. Ship and people must be in place on the first frame.
    before = game.to_dict()
    restored = module.Game.from_dict(before)
    visit(app, restored)
    harbor, crew = app.harbor_scene, visible(app.yard_staff)
    assert len(crew) == 4 and {p.current_project for p in crew} == {ship['id']}
    assert {p.trade for p in crew} == set(ROLES), ('Uniforms at the booked trial', [p.trade for p in crew])
    assert len({p.scene_assignment['outfit'] for p in crew}) == 4
    for _ in range(24):
        update(app, 0.10)
        for person in crew:
            dx = abs(person.x - harbor.DEEP_PIER_X)
            assert dx < 1.01 and abs(person.y - harbor.MEGA_QUAY[1]) < 13.0, (
                'Away from the flagship/deep pier',
                person.trade,
                person.x,
                person.y,
            )
            assert 0.795 <= person.object_node.getZ() <= 0.84
            assert dx > 0.69 or min(abs(person.y - y) for y in harbor.DEEP_PIER_GANTRY_Y) > 0.58
            assert dx > 0.26 or min(abs(person.y - y) for y in harbor.DEEP_PIER_BOLLARD_Y) > 0.26
        for i, first in enumerate(crew):
            for second in crew[i + 1 :]:
                assert math.dist((first.x, first.y), (second.x, second.y)) > 0.48
    for person in crew:
        app.hud.yard_menu.locate_trial_crew(person.trade)
        app.place_camera(0.0, snap_panel_offset=True)
        assert app.worker_focus is person
        assert changed_pixels(app, person.object_node) > 400, ('The hull hides the tracked crew member', person.trade)
    assert restored.to_dict() == before, 'Watching the crew changed the trial or campaign'
    positions = tuple(tuple(p.object_node.getPos()) for p in crew)
    update(app, 0)
    assert positions == tuple(tuple(p.object_node.getPos()) for p in crew)
    # Tomorrow is a naturally occurring wind closure, not just a changed weather label.
    succeed(restored.advance_day())
    assert restored.weather == 'strong_winds'
    update(app, 0.0)
    for _ in range(650):
        if not any(p.y < 0 for p in visible(app.yard_staff)):
            break
        update(app, 0.10)
    assert not any(p.y < 0 for p in visible(app.yard_staff)), 'Trial staff stayed on the exposed pier'


def check_refits(app, module):
    overhaul = module.Game.load(TESTS / 'saves' / 'refit_relaunch.json')
    (hauled_out,) = (job for job in overhaul.jobs if job.get('refit'))
    assert hauled_out['location'] == 'drydock'
    hires(overhaul, ('diver',))
    succeed(overhaul.assign_trial_diver(hauled_out['id']))
    visit(app, overhaul)
    (dry_diver,) = (p for p in visible(app.yard_staff) if p.current_project == hauled_out['id'])
    assert dry_diver.trade == 'diver' and abs(dry_diver.x - (app.harbor_scene.DRY_DOCK_X - 7.4)) < 0.83
    assert abs(dry_diver.y - app.harbor_scene.DRY_DOCK_Y) < 10 and abs(dry_diver.object_node.getZ() - 2.872) < 0.02

    game = module.Game.new_free_game('easy', 42)
    for kind in ('service', 'electric'):
        assert game._new_offer(kind, refit=True)
        succeed(sign_and_place(game, game.offers[-1]['id']))
    assert len({j['bay'] for j in game.jobs}) == 2
    visit(app, game)
    assert not visible(app.yard_staff), 'An unhired crew appeared'
    hires(game, ('diver', 'diver', 'captain'))
    for job in game.jobs:
        succeed(game.assign_trial_diver(job['id']))
    # Let the incoming customer vessels complete their arrivals.
    for _ in range(1000):
        update(app, 0.1)
        if all(not app.vessel_scene.is_launching(job['id']) for job in game.jobs):
            assigned = [p for p in visible(app.yard_staff) if p.current_project]
            if len(assigned) == 2 and all(p.y < -0.5 and not p.target_point for p in assigned):
                break
    crew = visible(app.yard_staff)
    divers = {p.current_project: p for p in crew if p.trade == 'diver'}
    assert set(divers) == {j['id'] for j in game.jobs}, 'Each assigned customer needs their own diver'
    assert all(p.current_project is None for p in crew if p.trade == 'captain')
    for job in game.jobs:
        person = divers[job['id']]
        walkway = app.harbor_scene.pontoon_x(job['bay'])
        berth_y = app.harbor_scene.bay_position(job['bay'])[1]
        assert abs(person.x - walkway) <= 0.51 and abs(person.y - berth_y) < 5.0, (
            'Diver missed their own pontoon',
            job['bay'],
            walkway,
            person.x,
            person.y,
        )
    first, other = (j['id'] for j in game.jobs)
    succeed(game.assign_trial_diver(first, False))
    succeed(game.dismiss_trial_crew('diver'))
    update(app, 0.0)
    left = [p for p in visible(app.yard_staff) if p.trade == 'diver']
    assert len(left) == 1 and left[0].current_project == other
    assert not game.can_dismiss_trial_crew('diver'), 'Assigned diver must retain the remaining berth'


def check_small_boats(app, module):
    for kind, expected in (('canoe_3', set()), ('fishing_skiff', {'captain'})):
        game = module.Game.new_free_game('easy', 44)
        jid = next(o['id'] for o in game.offers if o['type'] == kind)
        succeed(sign_and_place(game, jid))
        succeed(game.assign_engineer(jid))
        succeed(game.assign_workers(jid, 5))
        job = game._job(jid)
        while job['status'] != 'ready':
            assert game.day < 25
            blocker = game.project_blocker(job)['kind']
            if blocker == 'quality':
                succeed(game.inspect_hull(jid))
            elif blocker == 'project_specialist':
                succeed(game.apply_project_decision(jid, 'staff', 'mechanical'))
            elif blocker == 'materials':
                succeed(game.apply_project_decision(jid, 'materials'))
            succeed(game.advance_day())
        hires(game, ROLES)
        succeed(game.paid_survey(jid))
        visit(app, game)
        assigned = [p for p in visible(app.yard_staff) if p.current_project == jid]
        assert {p.trade for p in assigned} == expected, ('Unexpected crew at acceptance', kind)
        if assigned:
            (captain,) = assigned
            assert abs(captain.x - app.harbor_scene.pontoon_x(job['bay'])) <= 0.51 and captain.y < -0.5


def check(module):
    renderer = 'load-display p3headlessgl\n' if sys.platform.startswith('linux') else ''
    loadPrcFileData('waterfront-crew', renderer + 'window-type offscreen\nwin-size 960 600\naudio-library-name null')
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = module.ShipyardApp()
        try:
            check_flagship(app, module)
            check_refits(app, module)
            check_small_boats(app, module)
        finally:
            app.destroy()
    print('PASS flagship/deep pier, weather closure, two concurrent refit divers and small-boat inspections')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
