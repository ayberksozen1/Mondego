"""Exercise the model's scheduled flagship float-out from a saved working yard."""

from pathlib import Path
from tempfile import TemporaryDirectory

from signing import module_without_design, sign_and_place


def _check_reopening(module, save_path):
    game = module.Game.load(save_path)
    (flagship,) = game.jobs
    workboat = next(offer['id'] for offer in game.offers if offer['type'] == 'steel_workboat')
    assert sign_and_place(game, workboat)[0] and game.hire_engineer(workboat)[0]
    assert game.assign_engineer(workboat)[0] and game.assign_workers(workboat, 3)[0]
    assert game.apply_project_decision(workboat, 'staff', 'industrial_design')[0]
    assert game.fire_risk() > 0 and game.advance_day({'fire_draw': 0.0})[0]
    assert game.fire_days_remaining() == 3 and flagship['location'] == 'drydock'

    before = game.to_dict()
    reopening = game.fire['repair_until']
    for day in range(game.day, reopening):
        plan = game.mega_float_out_plan(flagship, day=day)
        assert plan['slot'] is None and plan['reason'] == game.operation_stop_reason(day=day)
    available = game.mega_float_out_plan(flagship, day=reopening)
    assert available['slot'] and game.eta(flagship) == reopening - game.day
    deadline = game.last_playable_day
    assert not game.mega_float_out_plan(flagship, day=deadline + 1, weather='clear')['slot']
    assert game.to_dict() == before

    # Keep the weather navigable to isolate closure dates from a forecast miss.
    while game.day < reopening:
        assert game.advance_day({'weather_factor': 1.0, 'fire_draw': 0.999999})[0]
    (move,) = (row for row in game.yard_events if row['job_id'] == flagship['id'] and row['kind'] == 'float_out')
    assert move['day'] == flagship['float_out_day'] == reopening
    assert (move['start_hour'], move['end_hour']) == available['slot']


def check(module, save_path):
    """Advance a normal shift and return the dry-dock transfer as JSON-compatible data."""
    # The scenario is timed from the signing day, so its hulls start on their berths at once.
    module = module_without_design(module)
    _check_reopening(module, save_path)
    game = module.Game.load(save_path)
    job_id = 224

    def project(yard):
        return next(job for job in yard.jobs if job['id'] == job_id)

    def position(yard):
        job = project(yard)
        return dict(
            day=yard.day,
            stage=job['stage'],
            location=job['location'],
            bay=job['bay'],
            float_out_day=job.get('float_out_day'),
        )

    def moves(yard):
        return [
            dict(
                id=row['id'],
                day=row['day'],
                job_id=row['job_id'],
                kind=row['kind'],
                from_bay=row['from_bay'],
                location=row['location'],
                bay=row['bay'],
                start_hour=row['start_hour'],
                end_hour=row['end_hour'],
            )
            for row in yard.yard_events
            if row['kind'] == 'float_out' and row['job_id'] == job_id
        ]

    job = project(game)
    before = position(game)
    assert game.dry_dock_ready and job['mega_build'] and before['location'] == 'drydock'
    assert not moves(game)
    plan = game.mega_float_out_plan(job)
    assert plan['slot'] is not None and not plan['reason']
    expected_day = plan['day']
    window = list(plan['slot'])
    advance, message = game.advance_day()
    assert advance, message
    after = position(game)
    executed = moves(game)
    assert len(executed) == 1
    move = executed[0]
    assert move['day'] == expected_day == after['day'] == after['float_out_day']
    assert move['from_bay'] == before['bay'] and move['bay'] == after['bay']
    assert move['location'] == after['location'] == 'dock'
    assert [move['start_hour'], move['end_hour']] == window

    with TemporaryDirectory() as temp:
        snapshot = Path(temp) / 'after-float-out.json'
        game.save(snapshot)
        restored = module.Game.load(snapshot)
        assert restored.to_dict() == game.to_dict()
        reopened = position(restored)
        assert moves(restored) == executed
        advance, message = restored.advance_day()
        assert advance, message
        assert moves(restored) == executed
        following = position(restored)
        assert following['location'] == reopened['location'] and following['bay'] == reopened['bay']

    return dict(
        seed=game.seed,
        difficulty=game.difficulty,
        job_id=job_id,
        vessel=job['type'],
        dock_ready_day=game.mega_dry_dock['ready_day'],
        before=before,
        planned_day=expected_day,
        planned_hours=window,
        move=move,
        after=after,
        after_reload=reopened,
        following_shift=following,
        move_count=len(executed),
    )
