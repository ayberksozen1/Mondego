"""Exercise the player-facing bookings, shifts and delivery of a signed contract."""

from pathlib import Path

from signing import sign_and_place


def succeed(action):
    ok, message = action
    assert ok, message


def upgraded_yard(game_model):
    yard = game_model.load(Path(__file__).parent / 'saves' / 'handover.json')
    succeed(yard.deliver_job(yard.jobs[0]['id']))
    for level in (1, 2):
        for facility in ('slipway', 'launch_crane'):
            succeed(yard.buy_yard_capacity(facility))
        while min(yard.yard_capacity_levels.values()) < level:
            succeed(yard.advance_day())
    return yard


def run_shift(yard, job):
    identity = job['id']
    for role, count in yard.project_staffing(job)['missing'].items():
        for _ in range(count):
            if not yard.free_project_specialists(role):
                succeed(yard.hire_project_specialist(role, identity))
            succeed(yard.assign_project_specialist(identity, role))
    if yard.drawing_blocker(job):
        yard.request_drawing_review(identity)
    if job.get('refit'):
        survey = yard.refit_survey_view(job)
        if survey['can_start']:
            succeed(yard.start_refit_survey(identity))
        if survey['state'] == 'decision':
            succeed(yard.respond_refit_survey(identity, True))

    # These are the player-facing bookings. Only perform actions offered today.
    for view, bookings in (
        (yard.hull_status(job), (('can_inspect', yard.inspect_hull), ('can_repair', yard.repair_hull))),
        (
            yard.intermediate_inspection(job),
            (('can_request', yard.request_intermediate_inspection), ('can_repair', yard.repair_intermediate_defect)),
        ),
        (
            yard.quality_audit_status(job),
            (('can_book', yard.schedule_quality_audit), ('can_repair', yard.repair_quality_audit)),
        ),
    ):
        for available, book in bookings:
            if view and view.get(available):
                succeed(book(identity))
    if yard.project_blocker(job)['kind'] == 'materials':
        succeed(yard.buy_stage_materials(identity))
    if job['status'] == 'ready':
        view = yard.engineering_view(job)
        if view['can_rework']:
            succeed(yard.rework_job(identity))
        elif view['ready_to_test'] and view['acceptance_day'] is not None:
            succeed(yard.paid_survey(identity))
    if yard.strike:
        yard.settle_strike()
    succeed(yard.advance_day())


def play_offer(game_model, yard, active_save, identity):
    offer = yard._live_offer(identity)
    kind, refit = offer['type'], bool(offer.get('refit'))
    succeed(sign_and_place(yard, identity))
    job = yard._job(identity)
    if refit:
        assert job['location'] == 'dock' and 'refit_movement' in job
    elif kind == 'classic_yacht_47':
        assert job['location'] == 'drydock' and yard.big_yacht_preflight(job)
        assert yard.project_staffing(job)['missing'] == {'industrial_design': 1, 'interior': 1}
    else:
        expected = 'drydock' if yard.mega_required(kind) else 'slipway'
        assert job['location'] == expected, (kind, job['location'])
    succeed(yard.assign_engineer(identity))
    succeed(yard.assign_workers(identity, yard.free_workers()))
    signed_day = yard.day
    while yard.handover_blocker(job) and yard.day < signed_day + 190:
        run_shift(yard, job)
        if yard.day == signed_day + 3:
            yard.save(active_save)
            restored = game_model.load(active_save)
            assert restored.to_dict() == yard.to_dict(), (kind, refit, 'active save')
            yard, job = restored, restored._job(identity)
    assert not yard.handover_blocker(job), (kind, refit, yard.project_blocker(job))
    assert job['location'] == 'dock' and job['engineering']['reports'][-1]['passed']
    if not refit and yard.mega_required(kind):
        assert job['float_out_day'] > signed_day
    if refit and job['refit_movement']['site'] != 'dock':
        move = job['refit_movement']
        assert signed_day < move['hauled_day'] < move['relaunched_day'] <= yard.day
    succeed(yard.deliver_job(identity))
    (done,) = (row for row in yard.completed if row['id'] == identity)
    assert done['type'] == kind and done['billing']['final']['amount'] > 0
    return yard, done
