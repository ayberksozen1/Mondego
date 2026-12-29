"""Reconcile live shift expenses, project wages and a paid shutdown against the recorded reference."""

from pathlib import Path
from tempfile import TemporaryDirectory

from signing import module_without_design, sign_and_place


def _succeed(action):
    ok, message = action
    assert ok, message


def _advance(game, forcing=None):
    opening = game.cash
    opening_expenses = game.stats['expenses']
    meters = game.utility_totals.copy()
    protection = game.protection_totals.copy()
    wages = {job['id']: job['costs']['wages'] for job in game.jobs}
    _succeed(game.advance_day(forcing))

    bill = game.utility_day
    assert bill['day'] == game.day
    for key, value in bill.items():
        if key != 'day':
            assert game.utility_totals[key] == round(meters[key] + value, 4), (game.day, key)
    payroll = round(game.utility_totals['wages'] - meters['wages'], 2)
    assert payroll == game.payroll_daily()
    direct = {}
    for job in game.jobs:
        direct[job['type']] = round(job['costs']['wages'] - wages[job['id']], 2)
        assert direct[job['type']] == game.job_wages(job)
    assert 0 < sum(direct.values()) < payroll

    staff = round(game.protection_totals['staff_cost'] - protection['staff_cost'], 2)
    assert staff == game.protection_daily_cost()
    operating = game.daily_cost(bill)
    fire_response = round(game.utility_totals['fire_cost'] - meters['fire_cost'], 2)
    debited = round(game.stats['expenses'] - opening_expenses, 2)
    assert debited == round(operating + fire_response, 2) == round(opening - game.cash, 2)
    previous, posted = game.history[-2:]
    assert posted['cash'] == game.cash == round(previous['cash'] + posted['income'] - posted['expense'], 2)
    training = game.protection_totals['training_days'] - protection['training_days']
    return dict(
        day=game.day,
        shift=game.shift,
        opening_cash=opening,
        closing_cash=game.cash,
        operating_cost=operating,
        fire_response=fire_response,
        payroll=payroll,
        project_wages=direct,
        energy_cost=bill['energy_cost'],
        water_cost=bill['water_cost'],
        utility_opex=bill['opex'],
        protection_staff=staff,
        training_days=training,
        work_hours={row['type']: row['work_hours'] for row in game.shift_recap['jobs']},
    )


def check(module, save_path=None):
    # The scenario is timed from the signing day, so its hulls start on their berths at once.
    module = module_without_design(module)
    game = module.Game.new_free_game(difficulty='normal', seed=42)
    for model, workers in (('service', 3), ('fishing_skiff', 1)):
        project = next(offer['id'] for offer in game.offers if offer['type'] == model)
        _succeed(sign_and_place(game, project))
        if model == 'fishing_skiff':
            _succeed(game.hire_engineer())
        _succeed(game.assign_engineer(project))
        _succeed(game.assign_workers(project, workers))
    _succeed(game.set_guards(1))
    _succeed(game.install_cameras())
    _succeed(game.start_safety_training())
    regular = _advance(game)

    _succeed(game.set_shift('intensive'))
    with TemporaryDirectory(prefix='mondego-expenses-') as directory:
        path = Path(directory) / 'campaign.json'
        game.save(path)
        restored = module.Game.load(path)
        assert restored.to_dict() == game.to_dict(), 'Shift expenses changed on reload'
        game = restored
    fire = _advance(game, {'fire_draw': 0})
    assert game.fire_days_remaining() and all(row['reason'] == 'halt' for row in game.shift_recap['jobs'])

    # This stock order leaves less cash than the next shift's payroll.
    _succeed(game.buy_material('engine_outboard_115', 30))
    assert 0 < game.cash < game.payroll_daily()
    overdraft = _advance(game)
    assert game.cash < 0 and not game.bankrupt
    while not game.bankrupt and game.day < 35:
        _succeed(game.advance_day())
    assert game.bankrupt
    before = game.to_dict()
    ok, _ = game.advance_day()
    assert not ok and game.to_dict() == before, 'A rejected shift changed the bankrupt yard'
    return dict(
        seed=game.seed, regular=regular, fire=fire, overdraft=overdraft, bankruptcy=dict(day=game.day, cash=game.cash)
    )
