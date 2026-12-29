"""Replay a standard-contract flagship handover and verify its actual cash collection."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def completed_project(game, project_id):
    matches = [job for job in game.completed if job['id'] == project_id]
    require(len(matches) == 1, f'Expected one completion for project {project_id}, found {len(matches)}')
    require(all(job['id'] != project_id for job in game.jobs), 'A completed project is still active')
    return matches[0]


def check(module, save_path):
    """Return semantic observations, loading the fixture read-only and writing temporary saves."""
    game = module.Game.load(save_path)
    (project,) = [job for job in game.jobs if job['type'] == module.FLAGSHIP_BUILD_TYPE]
    project_id, day = project['id'], game.day
    require(not game.handover_blocker(project), 'The fixture is not ready for normal handover')
    require(not project.get('payment_terms'), 'Expected a standard contract with deferred final billing')
    require(project['billing']['final'] is None, 'The fixture already has a final invoice')
    require(not any(job['id'] == project_id for job in game.completed), 'Duplicate project in fixture')
    acceptance = project['engineering']['reports'][-1]
    delivery_count, total_completed, cash = game.stats['delivered'], len(game.completed), game.cash
    invoice_count = len(game.payment_history(project))

    ok, message = game.deliver_job(project_id)
    require(ok, message)
    done = completed_project(game, project_id)
    invoice = deepcopy(done['billing']['final'])
    require(
        invoice['issued'] == day and invoice['due'] == day + 1 and invoice['paid_day'] == 0,
        'Handover did not leave a new unpaid final invoice due tomorrow',
    )
    require(game.cash == cash, 'Cash changed at invoice issue')
    amount = invoice['amount']
    require(
        amount > 0 and len(game.payment_history(done)) == invoice_count + 1,
        'Expected exactly one additional, positive invoice',
    )
    require(
        done['delivered_day'] == day
        and game.stats['delivered'] == delivery_count + 1
        and len(game.completed) == total_completed + 1,
        'Unexpected handover count',
    )
    delivered_state = game.to_dict()
    ok, _ = game.deliver_job(project_id)
    require(not ok and game.to_dict() == delivered_state, 'A repeated handover changed game state')

    ledger = []
    planned_payment = invoice['settlement']
    with TemporaryDirectory(prefix='mondego-handover-') as directory:
        checkpoint = Path(directory) / 'campaign.json'
        game.save(checkpoint)
        game = module.Game.load(checkpoint)
        require(game.to_dict() == delivered_state, 'Unpaid invoice state changed on reload')
        # The accountant may collect early. Continue past the original settlement date
        # so a still-queued second collection would be visible in the ordinary cash history.
        while game.day < planned_payment + 1:
            opening = game.cash
            ok, message = game.advance_day()
            require(ok, message)
            entry = game.history[-1]
            done = completed_project(game, project_id)
            bill = done['billing']['final']
            require(
                entry['day'] == game.day and len(game.payment_history(done)) == invoice_count + 1,
                'Daily history date or invoice count changed unexpectedly',
            )
            require(
                bill['issued'] == day and bill['due'] == invoice['due'] and bill['amount'] == amount,
                'Final invoice identifiers or amount changed',
            )
            expected_income = amount if bill['paid_day'] == game.day else 0
            require(entry['income'] == expected_income, f'Unexpected cash income on day {game.day}')
            require(
                round(opening + entry['income'] - entry['expense'], 2) == game.cash == entry['cash'],
                f'Cash does not reconcile on day {game.day}',
            )
            ledger.append(
                {
                    'day': game.day,
                    'income': entry['income'],
                    'expense': entry['expense'],
                    'closing_cash': game.cash,
                    'paid_day': bill['paid_day'],
                }
            )
            if bill['paid_day'] == game.day:
                paid_state = game.to_dict()
                game.save(checkpoint)
                game = module.Game.load(checkpoint)
                require(game.to_dict() == paid_state, 'Paid invoice state changed on reload')

    payments = [entry for entry in ledger if entry['income'] > 0]
    require(len(payments) == 1, 'Expected one actual cash receipt in the replay')
    finished = completed_project(game, project_id)
    paid_day = finished['billing']['final']['paid_day']
    require(paid_day == payments[0]['day'] and paid_day >= invoice['due'], 'Receipt date mismatch')
    require(
        game.stats['delivered'] == delivery_count + 1 and len(game.completed) == total_completed + 1,
        'Completion count changed after collection',
    )
    return {
        'project_id': project_id,
        'vessel_type': project['type'],
        'accepted_day': project['accepted_day'],
        'float_out_day': project['float_out_day'],
        'acceptance_revision': acceptance['revision'],
        'acceptance_day': acceptance['day'],
        'acceptance_passed': acceptance['passed'],
        'delivered_day': day,
        'completed_before': total_completed,
        'completed_after': len(game.completed),
        'second_handover_accepted': False,
        'invoices_before': invoice_count,
        'invoices_after': len(game.payment_history(finished)),
        'cash_at_issue': cash,
        'invoice_at_issue': invoice,
        'cash_receipts': len(payments),
        'paid_day': paid_day,
        'ledger': ledger,
    }
