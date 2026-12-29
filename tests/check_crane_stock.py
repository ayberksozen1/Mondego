"""Replay two ordinary crane repairs using spares from different suppliers."""

from pathlib import Path
from tempfile import TemporaryDirectory

PART = 'crane_spare'


def _succeed(action):
    ok, message = action
    assert ok, message


def _position(game):
    return dict(
        day=game.day,
        on_hand=game.inventory[PART],
        value=game.stock_value[PART],
        quality=game.stock_quality[PART],
        incoming=game.incoming_stock(PART),
        forecast=game.crane_repair_forecast(game.day, 1),
        available_hours=game.crane_lane_hours(game.day, 1),
    )


def _reopen(module, game, path):
    game.save(path)
    loaded = module.Game.load(path)
    assert loaded.to_dict() == game.to_dict(), 'Crane repair state changed on reload'
    return loaded


def _order(game, supplier):
    cash = game.cash
    _succeed(game.buy_crane_spare(supplier))
    lot = game.shipments[-1]
    assert lot['key'] == PART and lot['quantity'] == 1
    assert round(cash - game.cash, 2) == lot['cost']
    return {k: lot[k] for k in ('ordered_day', 'arrival', 'supplier', 'cost')}


def check(module, save_path=None):
    game = module.Game.new_free_game(difficulty='normal', seed=42)
    _succeed(game.advance_day())
    # Trigger the normal breakdown handler without waiting for a random failure on a lift.
    game._register_crane_faults((1,))
    stranded = _position(game)
    orders = [_order(game, 'reliable')]
    _succeed(game.advance_day())
    orders.append(_order(game, 'fast'))
    waiting = _position(game)
    assert waiting['on_hand'] == 0 and waiting['incoming'] == 2
    assert waiting['forecast']['repair_day'] == orders[0]['arrival'] == orders[1]['arrival']

    with TemporaryDirectory(prefix='mondego-crane-') as directory:
        path = Path(directory) / 'crane.json'
        game = _reopen(module, game, path)
        _succeed(game.advance_day())
        first_repair = _position(game)
        receipts = [row for row in game.supply_receipts if row['key'] == PART]
        assert len(receipts) == 2 and all(row['accepted'] == 1 for row in receipts)
        paid = round(sum(order['cost'] for order in orders), 2)
        assert first_repair['on_hand'] == 1 and first_repair['incoming'] == 0
        assert first_repair['value'] == round(paid - round(paid / 2, 2), 2)
        assert first_repair['quality'] == sum(row['quality'] for row in receipts) / 2

        game = _reopen(module, game, path)
        _succeed(game.advance_day())
        cash = game.cash
        game._register_crane_faults((1,))
        last_repair = _position(game)
        assert game.cash == cash and last_repair['on_hand'] == last_repair['value'] == 0
        assert last_repair['quality'] == first_repair['quality']
        game = _reopen(module, game, path)
        _succeed(game.advance_day())
        following = _position(game)

    events = [
        {k: row[k] for k in ('day', 'kind', 'quantity', 'resource')}
        for row in game.yard_events
        if row['kind'] in ('crane_breakdown', 'crane_repair')
    ]
    assert [e['day'] for e in events if e['kind'] == 'crane_repair'] == [first_repair['day'], last_repair['day']]
    return dict(
        seed=game.seed,
        difficulty=game.difficulty,
        stranded=stranded,
        orders=orders,
        waiting=waiting,
        receipts=receipts,
        first_repair=first_repair,
        last_repair=last_repair,
        following=following,
        events=events,
    )
