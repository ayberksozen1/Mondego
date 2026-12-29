"""Compare handover quotes, guide previews and posted invoices on variants of a recorded save."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory


def _positions(reference):
    def project(days_late=0):
        game = deepcopy(reference)
        (job,) = game.jobs
        job['due'] = game.day - days_late
        return game, job

    for days, case in ((0, 'on_deadline'), (1, 'one_day_late'), (20, 'at_penalty_cap'), (21, 'past_penalty_cap')):
        game, job = project(days)
        if days == 1:
            # The 1% penalty has half a cent. The final amount is rounded
            # after subtracting the unrounded penalty.
            job['price'] += 0.50
            job['billing']['hull']['amount'] = game.billing_terms(job)['hull']
        yield case, game

    game, job = project()
    job['negotiation'] = dict(mode='rush', base_price=job['price'], base_due=job['due'] + 3)
    yield 'rush_on_original_deadline', game

    # An agreed scope change adds its fee and preserves the inspection premium
    # on the revised performance deadline. The rush deadline stays at signing.
    game, job = project()
    original_due = job['due'] - 3
    job['negotiation'] = dict(mode='rush', base_price=job['price'], base_due=original_due + 3)
    job['change_order'] = dict(
        state='accepted',
        requested_day=job['accepted_day'] + 10,
        resolved_day=job['accepted_day'] + 11,
        original_due=original_due,
        fee=24000,
        extra_days=3,
    )
    job['production_drawing'].update(revision=2, approved_revision=2)
    yield 'rush_after_scope_change', game

    # A delivery extension alone moves the penalty deadline only.
    game, job = project()
    original_due = job['due'] - 3
    job['negotiation'] = dict(mode='rush', base_price=job['price'], base_due=original_due + 3)
    job['delivery_extension'] = dict(
        state='accepted', day=original_due - 5, original_due=original_due, proposed_due=job['due'], fee=188467.50
    )
    yield 'on_extended_deadline', game

    game, job = project()
    job['engineering']['reports'].pop()
    job['engineering']['attempts'] -= 1
    job['inspection'] = 'none'
    yield 'missing_acceptance', game


def _observe(game):
    (job,) = game.jobs
    before = game.to_dict()
    amounts = game.handover_invoice_amounts(job)
    blocker = game.handover_blocker(job)
    if not blocker:
        # This fixture already has completed projects. Select the guide's deliver
        # step explicitly to preview the active contract.
        step = dict(kind='deliver', identity=job['id'], detail='')
        preview = game.first_delivery_context(step)['status']
        payment = amounts['payment']
        display = f'{payment:,.0f}' if payment == int(payment) else f'{payment:,.2f}'
        assert f'€{display}' in preview, (amounts, preview)
    assert game.to_dict() == before, 'Quoting a handover changed the save'

    ok, message = game.deliver_job(job['id'])
    assert ok == (not blocker), message
    if not ok:
        assert game.to_dict() == before, 'Rejected handover changed the save'
        return dict(quote=amounts, delivered=False)

    (done,) = [row for row in game.completed if row['id'] == job['id']]
    invoice = done['billing']['final']
    assert invoice['amount'] == amounts['payment'], (invoice, amounts)
    assert (done['penalty'], done['premium']) == (amounts['penalty'], amounts['premium'])
    after = game.to_dict()
    ok, _ = game.deliver_job(job['id'])
    assert not ok and game.to_dict() == after, 'Repeated handover changed the save'
    return dict(
        quote=amounts,
        delivered=True,
        due_day=invoice['due'],
        paid_day=invoice['paid_day'],
        cash_at_issue_delta=round(game.cash - before['cash'], 2),
    )


def check(module, save_path):
    baseline = module.Game.load(save_path)
    observations = {}
    with TemporaryDirectory(prefix='mondego-quote-') as directory:
        checkpoint = Path(directory) / 'variant.json'
        for name, game in _positions(baseline):
            game.save(checkpoint)
            observations[name] = _observe(module.Game.load(checkpoint))
    return observations
