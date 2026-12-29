"""Reconcile cancellation quotes with the live yard's cash and expense postings."""

from pathlib import Path
from tempfile import TemporaryDirectory

from signing import place_designs


def _succeed(action):
    ok, message = action
    assert ok, message


def _sign(game, vessel, **terms):
    (offer,) = [row for row in game.offers if row['type'] == vessel]
    cash = game.cash
    _succeed(game.accept_offer(offer['id'], **terms))
    advance = round(game.cash - cash, 2)
    # The contract is quoted while it is in design and again once its hull is on the slipway.
    (entry,) = game.design_queue
    assert game.cancellation_charge(entry['job']) == round(advance + entry['job']['price'] * 0.10, 2)
    place_designs(game)
    (job,) = game.jobs
    return job, advance


def _quote(game, received, outstanding):
    (job,) = game.jobs
    before = game.to_dict()
    charge = game.cancellation_charge(job)
    accounts = game.project_accounts(job)
    assert (accounts['received'], accounts['outstanding']) == (received, outstanding)
    assert game.timed_net_cash() == round(game.cash - game.debt - received, 2)
    assert game.to_dict() == before, 'Reading the quote changed the yard'
    return charge


def _refuse(game, job_id):
    before = game.to_dict()
    ok, message = game.cancel_job(job_id)
    assert not ok and game.to_dict() == before, 'Rejected cancellation changed the yard'
    return message


def _cancel(game, charge, path):
    (job,) = game.jobs
    cash, expenses, reputation = game.cash, game.stats['expenses'], game.reputation
    workers, engineers = game.free_workers() + job['workers'], game.free_engineers() + int(job['engineer'])
    _succeed(game.cancel_job(job['id']))
    assert round(cash - game.cash, 2) == charge == round(game.stats['expenses'] - expenses, 2)
    assert game.reputation == max(0, reputation - 12) and not game.jobs and not game.completed
    assert (game.free_workers(), game.free_engineers()) == (workers, engineers)
    _refuse(game, job['id'])
    game.save(path)
    restored = type(game).load(path)
    assert restored.to_dict() == game.to_dict(), 'Canceled project changed on reload'
    _refuse(restored, job['id'])
    return restored


def _rounding_case(module, path):
    # This lawyer-negotiated price gives a half-cent in the 10% compensation.
    game = module.Game.new_free_game('normal', 42)
    _succeed(game.hire_admin('lawyer', 'graduate'))
    job, advance = _sign(game, 'rescue_launch', mode='extended')
    charge = _quote(game, advance, 0)
    restored = _cancel(game, charge, path)
    return dict(price=job['price'], advance=advance, charge=charge, closing_cash=restored.cash)


def check(module, save_path=None):
    game = module.Game.new_free_game('normal', 42)
    job, advance = _sign(game, 'service', mode='extended', payment='high_advance')
    job_id = job['id']
    signed_charge = _quote(game, advance, 0)
    _succeed(game.assign_engineer(job_id))
    _succeed(game.assign_workers(job_id, 4))
    while job['billing']['hull'] is None:
        _succeed(game.advance_day())
    invoice = job['billing']['hull']
    assert invoice['issued'] == game.day and not invoice['paid_day']
    milestone = invoice['amount']
    unpaid_charge = _quote(game, advance, milestone)
    assert unpaid_charge == signed_charge

    with TemporaryDirectory(prefix='mondego-cancellation-') as directory:
        path = Path(directory) / 'campaign.json'
        game.save(path)
        unpaid = module.Game.load(path)
        assert unpaid.to_dict() == game.to_dict()
        _succeed(unpaid.reserve_stage_stock(job_id))
        assert unpaid.stock_reserved('engine_medium', job_id) == 1
        available = unpaid.stock_available('engine_medium')
        unpaid = _cancel(unpaid, unpaid_charge, path)
        assert unpaid.stock_available('engine_medium') == available + 1 and not unpaid.receivables()
        while unpaid.day <= invoice['settlement']:
            _succeed(unpaid.advance_day())
            assert unpaid.history[-1]['income'] == 0, 'A voided hull invoice paid after cancellation'

        # Continue the original campaign until the customer actually pays the milestone.
        while game.day < invoice['settlement']:
            _succeed(game.advance_day())
        assert invoice['paid_day'] == game.day and game.history[-1]['income'] == milestone
        paid_charge = _quote(game, round(advance + milestone, 2), 0)
        assert round(paid_charge - signed_charge, 2) == milestone

        # Load the same project with balances on either side of the cent-exact affordability limit.
        short = module.Game.from_dict(dict(game.to_dict(), cash=round(paid_charge - 0.01, 2)))
        assert f'€{paid_charge:,.2f}' in _refuse(short, job_id)
        exact = module.Game.from_dict(dict(game.to_dict(), cash=paid_charge))
        exact = _cancel(exact, paid_charge, path)
        assert exact.cash == 0.0
        rounding = _rounding_case(module, path)

    return dict(
        price=job['price'],
        advance=advance,
        signed_charge=signed_charge,
        hull_invoice=invoice,
        unpaid_charge=unpaid_charge,
        paid_charge=paid_charge,
        refused_cash=short.cash,
        exact_closing_cash=exact.cash,
        unpaid_followup_day=unpaid.day,
        unpaid_followup_cash=unpaid.cash,
        rounding=rounding,
    )
