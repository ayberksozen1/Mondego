"""Follow three surveyors to the deep-water pier and back to the muster point."""

import argparse
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from panda3d.core import NodePath, TextNode

from signing import sign_and_place
from verify import TESTS, load_game


def check(module):
    game = module.Game.load(TESTS / 'saves/handover.json')
    assert game.deliver_job(263)[0]
    # On day 444 strong winds send the crew to shelter. Schedule the survey on the next clear day.
    for _ in range(56):
        assert game.advance_day()[0]
    assert game.weather == 'clear'
    assert game.request_vessel_service(263)[0]
    job = next(o['id'] for o in game.offers if o.get('vessel_origin_id') == 263)
    assert sign_and_place(game, job)[0] and game.assign_engineer(job)[0] and game.assign_workers(job, 3)[0]
    assert game._job(job)['mega_refit'] and game._job(job)['bay'] == 3

    app = SimpleNamespace(
        game=game,
        elapsed=0.0,
        render=NodePath('Yard'),
        ui_fonts=(None, TextNode.getDefaultFont()),
        win=Mock(),
        setBackgroundColor=Mock(),
        BUILDING_BOUNDS=module.ShipyardApp.BUILDING_BOUNDS,
        _facility_worksites=lambda: (),
    )
    app.win.getGsg.return_value.getSupportsGlsl.return_value = False
    harbor = app.harbor_scene = module.HarborScene(app)
    app.structure_volumes = module.ShipyardApp._collect_structure_volumes(app)
    fleet = app.vessel_scene = module.FleetScene(app, harbor)
    staff = app.yard_staff = module.YardStaffScene(app, harbor)
    dt = 1 / 20
    crew = []
    for frame in range(4000):
        app.elapsed = frame * dt
        if frame == 1320:
            assert len(crew) == 3 and all(not p.target_point for p in crew)
            assert all(p.x > 26.4 and p.y < -26.5 for p in crew), 'Surveyors did not reach the vessel side'
            # Interrupt this shift while the crew is deep on the pier.
            game.fire['repair_until'] = game.day + 2
        if frame == 2600:
            assert all(p.current_intent[0] == 'fire' and p.y > 3.0 and not p.target_point for p in crew), (
                'Survey crew did not return to the muster point',
                [(p.x, p.y, p.target_point) for p in crew],
            )
            game.fire['repair_until'] = game.day
        harbor.update(app.elapsed, dt, game)
        fleet.update(app.elapsed, dt, game)
        staff.update(app.elapsed, dt, game)
        if not crew:
            crew = [
                p
                for p in staff.crew_panel
                if p.duty_assignment and p.duty_assignment[0] == 'workstation_post' and p.duty_assignment[-1] == job
            ]
        for p in crew:
            if p.y >= 1.5:
                continue
            assert 24.7 < p.x < 27.01, ('Left the pier', p.n, p.x, p.y)
            # Survey mesh dimensions with a conservative .17 m body radius.
            lateral = abs(p.x - 25.86)
            assert lateral >= 0.70 or all(abs(p.y - foot) >= 0.595 for foot in (-33.2, -28.4)), (
                'Walked into gantry footing',
                p.n,
                p.x,
                p.y,
            )
            assert lateral >= 0.272 or all(abs(p.y - post) >= 0.272 for post in range(-51, 2, 5)), (
                'Walked into mooring bollard',
                p.n,
                p.x,
                p.y,
            )
    assert all(p.x > 26.4 and p.y < -26.5 and not p.target_point for p in crew), 'Surveyors did not return to work'
    print('PASS three surveyors worked, evacuated and returned to their vessel clear of the deep-pier fittings')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
