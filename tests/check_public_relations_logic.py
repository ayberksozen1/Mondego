"""Replay the effects of hiring a public relations specialist on workers and residents."""

from pathlib import Path
from tempfile import TemporaryDirectory

ROLE = 'public_relations'
GRADES = (('graduate', 0.65), ('specialist', 1.0), ('senior', 1.25), ('lead', 1.5))
QUIET_SHIFT = dict(strike_draw=0.999999, fire_draw=0.999999, incident_draw=0.999999, yard_disruption_draw=0.999999)


def shift(game, **conditions):
    ok, detail = game.advance_day({**QUIET_SHIFT, **conditions})
    assert ok, detail


def labor_cases(Game):
    # This saved shift has an active project. Isolate a spontaneous grievance
    # without triggering the separate, mandatory collective bargaining process.
    control = Game.load(Path(__file__).parent / 'saves' / 'storm_engine.json')
    control.morale, control.discontent = 20.0, 55.0
    base_risk, base_bonus = control.strike_risk(), control.settlement_cost()
    assert base_risk > 0 and base_bonus == 2 * control.payroll_daily()
    for grade, strength in GRADES:
        yard = Game.from_dict(control.to_dict())
        reserve, payroll = yard.cash, yard.payroll_daily()
        assert (yard.hire_admin(ROLE) if grade == 'specialist' else yard.hire_admin(ROLE, grade))[0]
        assert yard.admin_grades[ROLE] == grade and yard.admin_experience_factor(ROLE) == strength
        assert reserve - yard.cash == yard.admin_salary(ROLE, indexed=False)
        assert yard.payroll_daily() == payroll + yard.admin_salary(ROLE)
        assert abs(yard.strike_risk() - base_risk * (1 - 0.15 * strength)) <= 0.0050001
        assert yard.settlement_cost() == round(base_bonus * (1 - 0.10 * strength), 2)

    # Read the risks actually used to resolve this shift. Replay one identical
    # draw between them: only the unrepresented yard should strike.
    yard = Game.from_dict(control.to_dict())
    assert yard.hire_admin(ROLE)[0]
    probes = [Game.from_dict(g.to_dict()) for g in (control, yard)]
    for probe in probes:
        shift(probe)
    normal, mediated = (g.industrial_log[-1]['strike_risk'] for g in probes)
    assert 0 < mediated < normal
    draw = (normal + mediated) / 200
    shift(control, strike_draw=draw)
    shift(yard, strike_draw=draw)
    assert control.strike and not yard.strike
    shift(yard, strike_draw=0.0)
    assert yard.strike and not yard.workers_union['notice_day']
    assert yard.set_salary('reduced')[0] and not yard.settle_strike()[0] and yard.strike
    assert yard.set_salary('normal')[0]
    bonus, reserve, paid = yard.settlement_cost(), yard.cash, yard.utility_totals['bonuses']
    assert yard.settle_strike()[0] and not yard.strike
    assert yard.cash == round(reserve - bonus, 2) and yard.utility_totals['bonuses'] == paid + bonus

    # Start an actual pay cut, let the workers organize, and compare both
    # bargaining offers without altering union support or the notice deadline.
    control = Game.new_free_game(seed=11)
    assert control.set_salary('reduced')[0]
    for _ in range(30):
        shift(control)
        if control.workers_union['notice_day']:
            break
    assert control.workers_union['notice_day']
    expected = control.union_bargaining_options()
    assert len(expected) == 2
    for grade, strength in GRADES:
        yard = Game.from_dict(control.to_dict())
        assert yard.hire_admin(ROLE, grade)[0]
        for base, offer in zip(expected, yard.union_bargaining_options(), strict=True):
            assert offer == dict(base, cost=round(base['cost'] * (1 - 0.10 * strength), 2))
            signed = Game.from_dict(yard.to_dict())
            reserve = signed.cash
            assert signed.sign_union_agreement(offer['choice'])[0]
            assert signed.cash == round(reserve - offer['cost'], 2)
            assert signed.workers_union['deal_policy'] == offer['policy']
            assert signed.workers_union['deal_until'] == signed.day + offer['duration']
            assert not signed.set_salary('reduced')[0]
    deadline = control.workers_union['deadline']
    while yard.day < deadline:
        assert yard.strike_risk() == (100.0 if yard.day + 1 >= deadline else 0.0)
        before = yard.public_relations_shifts
        shift(yard)
        assert yard.strike == (yard.day == deadline)
    assert yard.public_relations_shifts == before
    for _ in range(4):
        shift(yard)
    assert yard.strike and not yard.sign_union_agreement('counter')[0]
    assert yard.settle_strike()[0] and not yard.strike


def community_cases(Game):
    control, represented = (Game.new_free_game(seed=11) for _ in range(2))
    assert represented.hire_admin(ROLE)[0]
    for game in (control, represented):
        assert game.set_policy('environment', 'reduced')[0]
    for _ in range(30):
        reps = control.reputation, represented.reputation
        changes = [g.policy_effects()['reputation'] for g in (control, represented)]
        for game in (control, represented):
            shift(game)
        assert control.environment_score == represented.environment_score
        if control.protest_active:
            break
    assert control.protest_active and represented.protest_active
    assert control.reputation == reps[0] + changes[0] - 2
    assert represented.reputation == reps[1] + changes[1] - 1
    assert sum(e['kind'] == 'protest' for e in represented.protection_events) == 1
    progress = represented.public_relations_shifts
    shift(represented)
    assert represented.protest_active and represented.public_relations_shifts == progress
    assert sum(e['kind'] == 'protest' for e in represented.protection_events) == 1
    assert represented.clean_zone('workshop')[0]
    assert not represented.protest_active and represented.environment_score >= 50
    assert sum(e['kind'] == 'protest' for e in represented.protection_events) == 2


def outreach_and_save(Game):
    yard = Game.from_dict(Game.new_free_game(seed=11).to_dict())
    assert not yard.admin_employed(ROLE) and yard.public_relations_shifts == 0
    start = yard.reputation
    assert yard.hire_admin(ROLE)[0]
    for _ in range(6):
        shift(yard)
    assert (yard.public_relations_shifts, yard.reputation) == (6, start)
    assert yard.release_admin(ROLE)[0]
    shift(yard)
    assert yard.hire_admin(ROLE)[0] and yard.reputation == start
    assert not yard.hire_admin(ROLE)[0]
    assert yard.change_admin_grade(ROLE, 'senior')[0]
    state = yard.to_dict()
    for _ in range(8):
        yard.strike_risk()
        yard.settlement_cost()
        yard.union_bargaining_options()
        yard.policy_effects()
        yard.shift_preview('economy')
    assert yard.to_dict() == state
    with TemporaryDirectory() as directory:
        saved = Path(directory) / 'outreach.json'
        yard.save(saved)
        resumed = Game.load(saved)
        assert resumed.to_dict() == state
    for game in (yard, resumed):
        shift(game)
        assert game.reputation == start + 1 and game.public_relations_shifts == 0
    assert yard.to_dict() == resumed.to_dict()
    yard.reputation = 99
    for _ in range(14):
        shift(yard)
    assert yard.reputation == 100 and yard.public_relations_shifts == 0


def check(module):
    labor_cases(module.Game)
    community_cases(module.Game)
    outreach_and_save(module.Game)


if __name__ == '__main__':
    from verify import TESTS, load_game

    check(load_game(TESTS.parent / 'src' / 'mondego.py'))
    print('PASS public relations payroll, bargaining, protests, outreach and saved progress')
