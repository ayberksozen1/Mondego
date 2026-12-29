"""Verify battery terms across quotation, refit correction and return for service."""

from signing import module_without_design, sign_and_place


def _advance_to(game, day):
    while game.day < day:
        ok, message = game.advance_day()
        assert ok, message


def _sign_and_staff(game, offer_id, **terms):
    assert sign_and_place(game, offer_id, **terms)[0]
    assert game.assign_engineer(offer_id)[0]
    assert game.assign_workers(offer_id, 5)[0]


def _check_pack(game, vessel, requested, fitted, capacity):
    view = game.engineering_view(vessel, requested)
    assert (view['pack'], view['capacity']) == (fitted, capacity), (
        game.day,
        vessel['id'],
        requested,
        view['pack'],
        view['capacity'],
    )


def _interrupted_survey(module, saved, job_id):
    game = module.Game.from_dict(saved)
    job = game._job(job_id)
    fee_paid = job['costs']['survey']
    assert fee_paid > 0 and game.assign_workers(job_id, -job['workers'])[0]
    for _ in range(3):
        assert game.project_blocker(job)['kind'] == 'crew'
        assert game.blocker(job) == game.project_blocker(job)['text']
        assert game._work_decisions()[job_id][0] == 'crew'
        assert not game.start_refit_survey(job_id)[0]
        assert game.advance_day()[0] and job['refit_survey']['state'] == 'inspecting'

    assert game.assign_workers(job_id, 1)[0]
    role = next(role for role, count in job['crew'].items() if count)
    assert game.plan_leave(role)[0]
    assert game.project_blocker(job)['kind'] == 'attendance'
    assert game.advance_day()[0] and job['refit_survey']['state'] == 'inspecting'
    assert game.assign_workers(job_id, 2)[0]
    assert game.project_blocker(job)['kind'] == 'refit_survey'
    assert job_id not in game.work_decisions()
    assert game.advance_day()[0] and job['refit_survey']['state'] == 'decision'
    assert job['costs']['survey'] == fee_paid
    assert game.assign_workers(job_id, -job['workers'])[0]
    assert game.project_blocker(job)['text'] == game.refit_scope_decision(job)
    assert game.respond_refit_survey(job_id, False)[0]


def _book_survey_crew(module, saved, job_id):
    for prepaid in (False, True):
        game = module.Game.from_dict(saved)
        job = game._job(job_id)
        if prepaid:
            assert game.start_refit_survey(job_id)[0]
        assert game.assign_workers(job_id, -job['workers'])[0]
        assert game.enable_project_auto_crew(job_id)[0]
        plan = game.prepare_next_shift(skip_orders=[job_id])
        assert game.approve_next_shift(plan['revision'], skip_orders=[job_id])[0]
        assert not job['workers'] and job_id not in game.work_decisions()
        assert game.advance_day()[0] and job['workers'] == 1
        assert job['refit_survey']['state'] == ('decision' if prepaid else 'waiting')
        assert game._work_decisions()[job_id][0] == 'refit_survey'


def _outside_refit(module):
    # The refit's acceptance trial is timed from the canoe's signing day, so the canoe starts at once.
    module = module_without_design(module)
    game = module.Game.new_free_game('easy', 44)
    canoe = next(o['id'] for o in game.offers if o['type'] == 'canoe_3')
    _sign_and_staff(game, canoe)
    _advance_to(game, 3)
    assert game.inspect_hull(canoe)[0]
    _advance_to(game, 5)
    assert game.paid_survey(canoe)[0]
    _advance_to(game, 6)
    assert game.deliver_job(canoe)[0]
    _advance_to(game, 11)
    # Arrange the customer's battery-powered refit before the next random market offer.
    assert game._new_offer('electric', refit=True)
    offer = game.offers[-1]
    _advance_to(game, 12)
    assert 'vessel_origin_id' not in offer
    job_id = offer['id']
    before = game.to_dict()
    for option in ('leve', 'normal', 'longo'):
        _check_pack(game, offer, option, 'normal', 160)
        assert game.offer_projection(job_id, pack=option) == game.offer_projection(job_id)
    assert game.to_dict() == before

    _sign_and_staff(game, job_id, pack='longo')
    assert not game.configure_battery(job_id, 'longo')[0]
    _book_survey_crew(module, game.to_dict(), job_id)
    assert game.start_refit_survey(job_id)[0]
    _interrupted_survey(module, game.to_dict(), job_id)
    _advance_to(game, 13)
    assert game.respond_refit_survey(job_id, False)[0]
    assert game.apply_project_decision(job_id, 'staff', 'mechanical')[0]
    job = game._job(job_id)
    while job['status'] != 'ready' and game.day < 60:
        assert game.advance_day()[0]
    assert job['status'] == 'ready'
    assert game.hire_trial_crew('captain')[0] and game.paid_survey(job_id)[0]
    for _ in range(7):
        if job['engineering']['reports']:
            break
        due = job['engineering']['survey_due']
        assert due > game.day, 'The refit acceptance trial lost its booking'
        _advance_to(game, due)
    assert job['engineering']['reports'], 'Refit did not receive an acceptance report'
    assert job['engineering']['reports'][-1]['passed'] is False
    assert game.engineering_view(job)['can_rework']
    cash, fee = game.cash, game.engineering_view(job)['rework_cost']
    assert game.rework_job(job_id, 'longo')[0]
    assert game.cash == round(cash - fee, 2)
    _check_pack(game, job, None, 'normal', 160)
    restored = module.Game.from_dict(game.to_dict())
    _check_pack(restored, restored._job(job_id), 'leve', 'normal', 160)


def _returning_vessel(module):
    game = module.Game.new_free_game('easy', 44)
    offer = next(o for o in game.offers if o['type'] == 'electric')
    for option, capacity in (('leve', 110), ('normal', 160), ('longo', 215)):
        _check_pack(game, offer, option, option, capacity)
    origin = offer['id']
    _sign_and_staff(game, origin, pack='longo')
    job = game._job(origin)
    _check_pack(game, job, None, 'longo', 215)
    while job['status'] != 'ready' and game.day < 60:
        blocker = game.project_blocker(job)['kind']
        if blocker == 'materials':
            assert game.apply_project_decision(origin, 'materials')[0]
        elif blocker == 'project_specialist':
            assert game.apply_project_decision(origin, 'staff', 'mechanical')[0]
        elif blocker == 'quality':
            assert game.inspect_hull(origin)[0]
        assert game.advance_day()[0]
    assert game.hire_trial_crew('captain')[0] and game.paid_survey(origin)[0]
    _advance_to(game, game.engineering_view(job)['acceptance_day'])
    assert game.deliver_job(origin)[0]

    while game.day < 130 and game.vessel_service_history(origin)['service']['state'] != 'due':
        assert game.advance_day()[0]
    assert game.request_vessel_service(origin)[0]
    returning = next(o for o in game.offers if o.get('vessel_origin_id') == origin)
    _check_pack(game, returning, 'leve', 'longo', 215)
    assert sign_and_place(game, returning['id'], pack='leve')[0]
    restored = module.Game.from_dict(game.to_dict())
    _check_pack(restored, restored._job(returning['id']), 'leve', 'longo', 215)


def check(module):
    _outside_refit(module)
    _returning_vessel(module)
