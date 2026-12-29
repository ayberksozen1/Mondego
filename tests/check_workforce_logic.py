"""Replay dismissal, settlement and reinstatement for project design staff."""

import argparse
from pathlib import Path

from signing import sign_and_place


def check_project_employment(module):
    yard = module.Game.new_free_game(seed=42)
    jid = next(o['id'] for o in yard.offers if o['type'] == 'steel_workboat')
    assert sign_and_place(yard, jid)[0]
    job = yard._job(jid)
    assert yard.release_engineer()[0]
    cash = yard.cash
    for department, role in (('engineering', 'engineer'), ('engineering', 'mechanical'), ('trade', 'mechanical')):
        assert not yard.project_hire_reason(jid, department, role)
        assert yard.hire_for_project(jid, department, role)[0]
    assert job['engineer'] and yard.free_engineers() == 0
    assert job['specialty_staff']['assigned'] == {'mechanical': 1}
    assert job['crew']['mechanical'] == job['workers'] == 1
    recruitment = (
        module.ENGINEER_RECRUITMENT_COST
        + module.PROJECT_SPECIALIST_ROLES['mechanical']['hire']
        + module.CAREER_TIERS['specialist']['cost']
    )
    assert yard.cash == cash - recruitment
    for department, role in (
        ('engineering', 'engineer'),
        ('engineering', 'mechanical'),
        ('engineering', 'interior'),
        ('engineering', 'hull'),
        ('trade', 'interior'),
    ):
        before = yard.to_dict()
        assert yard.project_hire_reason(jid, department, role) and not yard.hire_for_project(jid, department, role)[0]
        assert yard.to_dict() == before, 'Rejected recruitment changed cash, headcount or assignment'
    assert not yard.release_engineer()[0]
    while yard.free_project_specialists('mechanical'):
        assert yard.dismiss_project_specialist('mechanical')[0]
    assert not yard.dismiss_project_specialist('mechanical')[0]
    restored = module.Game.from_dict(yard.to_dict())
    assert restored.assign_engineer(jid, False)[0] and restored.release_engineer()[0]
    assert (
        restored.assign_project_specialist(jid, 'mechanical', -1)[0]
        and restored.dismiss_project_specialist('mechanical')[0]
    )
    assert (
        restored.assign_specialist(jid, 'mechanical', -1)[0] and restored.dismiss_worker('mechanical', 'specialist')[0]
    )
    restored = module.Game.from_dict(restored.to_dict())
    restored.cash = 0
    for department, role in (('engineering', 'engineer'), ('engineering', 'mechanical'), ('trade', 'mechanical')):
        before = restored.to_dict()
        assert not restored.hire_for_project(jid, department, role)[0] and restored.to_dict() == before


def check_one_click_staffing(module):
    """The day's list can put an architect on a project and staff a sea trial in one decision."""
    yard = module.Game.new_free_game('normal', seed=1)
    yard.start_yard_assistant()
    for offer in list(yard.offers)[:2]:
        assert sign_and_place(yard, offer['id'])[0]
    job = yard.jobs[0]
    job['engineer'] = False
    engineers, cash = yard.engineers, yard.cash
    if yard.free_engineers() <= 0:
        assert yard.hire_and_assign_engineer(job['id'])[0]
        assert yard.engineers == engineers + 1 and yard.cash < cash
    else:
        assert yard.hire_and_assign_engineer(job['id'])[0] and yard.engineers == engineers
    assert job['engineer']
    before = yard.to_dict()
    assert not yard.hire_and_assign_engineer(job['id'])[0] and yard.to_dict() == before

    # A sea trial's missing roles are hired together or not at all, and the check the today card's
    # Hire button asks agrees with the action, so the button never offers a hire the yard refuses.
    missing, cost = yard.missing_trial_crew_cost(job)
    if missing:
        yard.cash = cost - 1
        before = yard.to_dict()
        assert not yard.can_hire_missing_trial_crew(job)
        assert not yard.hire_missing_trial_crew(job['id'])[0] and yard.to_dict() == before
        yard.cash = cost + 1000
        assert yard.can_hire_missing_trial_crew(job)
        assert yard.hire_missing_trial_crew(job['id'])[0]
        assert yard.missing_trial_crew_cost(job) == ((), 0) and yard.cash == 1000
    before = yard.to_dict()
    assert not yard.can_hire_missing_trial_crew(job)
    assert not yard.hire_missing_trial_crew(job['id'])[0] and yard.to_dict() == before
    assert not yard.hire_missing_trial_crew(10**6)[0]
    assert not yard.can_hire_missing_trial_crew(None)


def check_lost_claim_enforced(module):
    """A dismissal claim the yard loses and leaves unanswered is settled by court order."""
    for seed in range(1, 40):
        yard = module.Game.new_free_game('normal', seed=seed)
        for _ in range(3):
            yard.dismiss_worker()
        for _ in range(12):
            assert yard.advance_day()[0]
        lost = [case for case in yard.labor_disputes['cases'] if case['state'] == 'remedy']
        if lost:
            break
    else:
        raise AssertionError('No claim was lost in 39 campaigns')
    from yard_sim.catalogs.management import LABOR_REMEDY_DAYS

    case = lost[0]
    cost = yard._labor_cost(case, False)
    while yard.day < case['decided'] + LABOR_REMEDY_DAYS - 1:
        assert yard.advance_day()[0] and case['state'] == 'remedy'
    assert yard.advance_day()[0]
    assert (case['state'], case['paid'], case['closed']) == ('settled', cost, yard.day)
    assert any(f'#{case["id"]}' in row['text'] for row in yard.log[-12:])
    assert module.Game.from_dict(yard.to_dict()).to_dict() == yard.to_dict()


def check(module):
    check_project_employment(module)
    check_lost_claim_enforced(module)
    check_one_click_staffing(module)
    for role, spec in module.PROJECT_SPECIALIST_ROLES.items():
        yard = module.Game.new_free_game(seed=5)
        assert yard.hire_project_specialist(role)[0]
        payroll, wage = yard.payroll_daily(), yard.project_specialist_wage(role)
        assert yard.dismiss_project_specialist(role)[0]
        assert yard.payroll_daily() == payroll - wage
        case = yard.labor_case_view(1)
        assert case and case['origin'] == spec['label'] and case['wage'] == wage, f'No dismissal case for {role}'
        assert case['state'] == 'pending' and 'original' in dict(case['placements'])
        restored = module.Game.from_dict(yard.to_dict())
        cash = restored.cash
        assert restored.reinstate_labor_case(1)[0]
        assert restored.cash == cash - case['reinstate_cost'] and restored.payroll_daily() == payroll
        assert not restored.reinstate_labor_case(1)[0]
        assert module.Game.from_dict(restored.to_dict()).labor_case_view(1)['state'] == 'reinstated'

        while yard.project_specialist_roster(role)['total'] < module.PROJECT_SPECIALIST_LIMIT:
            assert yard.hire_project_specialist(role)[0]
        before = yard.to_dict()
        assert not yard.labor_case_view(1)['placements'] and not yard.reinstate_labor_case(1)[0]
        assert yard.to_dict() == before
        assert yard.settle_labor_case(1)[0]
        assert module.Game.from_dict(yard.to_dict()).labor_case_view(1)['state'] == 'settled'

    yard = module.Game.new_free_game(seed=0)  # The same action can also end without a claim.
    assert yard.hire_project_specialist('interior')[0] and yard.dismiss_project_specialist('interior')[0]
    assert yard.labor_disputes == {'serial': 1, 'cases': []}


if __name__ == '__main__':
    from verify import TESTS, load_game

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
    print(
        'PASS project recruitment, one-click staffing, assignment, dismissal, reinstatement, payroll, headcount limits and save/load'
    )
