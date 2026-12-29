"""Reconcile the cash estimate with the bill after the planned crew reports for duty."""

from signing import sign_and_place


def check(module):
    for staffing in ('idle', 'manual', 'booked', 'automatic'):
        game = module.Game.new_free_game(seed=42)
        boat = next(row['id'] for row in game.offers if row['type'] == 'service')
        assert sign_and_place(game, boat)[0]
        if staffing == 'booked':
            plan = game.prepare_next_shift(skip_orders=[boat])
            assert game.approve_next_shift(plan['revision'], skip_orders=[boat])[0]
            game = module.Game.from_dict(game.to_dict())
        elif staffing == 'automatic':
            assert game.set_auto_crew(True)[0]
        elif staffing == 'manual':
            assert game.assign_engineer(boat)[0] and game.assign_workers(boat, 3)[0]
        before = game.to_dict()
        short = game.cash_forecast(1)
        comparison = game.daily_cash_projection('engine_outboard_115')
        quote = comparison['motor']
        base, option = comparison['rows'][0], comparison['motor_rows'][0]
        assert option['operating'] == base['operating'] == short['operating']
        assert option['balance'] == round(base['balance'] - quote['total'], 2)
        assert before == game.to_dict(), 'Viewing a forecast changed the roster or account'
        assert game.advance_day()[0]
        expected_crew = {'idle': 0, 'manual': 3, 'booked': 8, 'automatic': 8}[staffing]
        assert game._job(boat)['workers'] == expected_crew
        assert game.utility_day['demand_kwh'] == 120 + 24 * expected_crew
        actual = game.history[-1]['expense']
        assert actual == short['operating'], (staffing, actual, short)
        assert short['projected'] == base['balance'] == game.cash
