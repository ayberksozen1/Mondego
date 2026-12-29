"""Check invoice aging and collections on a signed canoe contract."""

from pathlib import Path
from tempfile import TemporaryDirectory

from signing import sign_and_place


def check(module):
    yard = module.Game.new_free_game(seed=2)
    canoe = next(offer['id'] for offer in yard.offers if offer['type'] == 'canoe_3')
    assert sign_and_place(yard, canoe)[0] and yard.assign_engineer(canoe)[0]
    assert yard.assign_workers(canoe, 5)[0]
    assert yard.advance_day()[0]
    invoice = yard._job(canoe)['billing']['hull']
    amount, due, settlement = (invoice[key] for key in ('amount', 'due', 'settlement'))
    assert yard.day < due < settlement and amount > 0

    with TemporaryDirectory() as work:
        checkpoint = Path(work) / 'invoice.json'
        yard.save(checkpoint)
        for accountant in (False, True):
            game = module.Game.load(checkpoint)
            if accountant:
                assert game.hire_admin('accountant', 'graduate')[0]
            paid_day = settlement - int(accountant)
            assert paid_day > due + 1
            while game.day <= paid_day:
                before = game.to_dict()
                forecast = game.cash_forecast()
                projection = game.daily_cash_projection()
                unpaid = game.day < paid_day
                overdue = amount if due < game.day < paid_day else 0.0
                assert forecast['receivables'] == amount * unpaid
                assert forecast['overdue'] == projection['overdue'] == overdue, (
                    game.day,
                    due,
                    forecast['overdue'],
                    overdue,
                )
                expected_day = paid_day if accountant else due
                receipts = {row['day']: row['receipts'] for row in projection['rows'] if row['receipts']}
                assert receipts == ({expected_day: amount} if game.day < expected_day else {})
                assert game.to_dict() == before
                if game.day == paid_day:
                    assert game._job(canoe)['billing']['hull']['paid_day'] == paid_day
                    break
                assert game.advance_day()[0]
