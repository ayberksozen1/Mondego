"""Follow calendar arrivals from an order through receiving and warranty replacement."""


def check(module):
    yard = module.Game.new_free_game(seed=5)
    assert yard.buy_material('aluminium', 600, supplier='fast')[0]

    def week():
        state = yard.to_dict()
        bookings = {day['day']: day['arrivals'] for day in yard.yard_calendar(yard.day)}
        assert yard.to_dict() == state
        return bookings

    (planned,) = week()[2]
    assert planned['quantity'] == 600 and 'receipt_index' not in planned
    assert yard.advance_day()[0]
    days = week()
    assert len(days[2]) == 1, 'Received delivery disappeared from the current day'
    (receipt,) = days[2]
    assert (receipt['key'], receipt['supplier'], receipt['quantity'], receipt['accepted'], receipt['rejected']) == (
        'aluminium',
        'fast',
        600,
        536,
        64,
    )
    assert receipt['receipt_index'] == 0
    (replacement,) = days[3]
    assert replacement['quantity'] == 64 and 'receipt_index' not in replacement

    # An open calendar or a save reload must not duplicate either lot.
    yard = module.Game.from_dict(yard.to_dict())
    assert week() == days
    assert yard.advance_day()[0]
    (cleared,) = week()[3]
    assert (cleared['accepted'], cleared['rejected'], cleared['receipt_index']) == (64, 0, 0)
    assert not yard.shipments
