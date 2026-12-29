"""Replay a warehouse reserve warning from a new contract through delivery."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from signing import sign_and_place


def check(module):
    game = module.Game.new_free_game(seed=42)
    service = next(offer['id'] for offer in game.offers if offer['type'] == 'service')
    assert game.set_stock_threshold('aluminium', 1000)[0]
    assert not game.stock_alerts()
    assert sign_and_place(game, service)[0]

    before = game.to_dict()
    (purchase,) = game.stock_purchase_plan()
    assert (purchase['key'], purchase['quantity'], purchase['replenish']) == ('aluminium', 600, 600)
    alerts = game.stock_alerts()
    assert len(alerts) == 1, 'Warehouse declares the stock sufficient despite a 600 kg projected shortage'
    (alert,) = alerts
    assert (alert['state'], alert['available'], alert['expected']) == ('projected', 2200, 400)
    (action,) = [row for row in game.today_actions(limit=30) if row['kind'] == 'stock']
    assert action['title'] == 'Short after projects · Aluminum' and action['section'] == 0
    assert game.to_dict() == before

    # At the threshold exactly, the warehouse forecast and the shopping list agree.
    assert game.set_stock_threshold('aluminium', 400)[0]
    assert not game.stock_alerts() and not game.stock_purchase_plan()
    assert game.set_stock_threshold('aluminium', 1000)[0]
    assert game.reserve_stage_stock(service)[0]
    (alert,) = game.stock_alerts()
    assert (alert['state'], alert['available'], alert['expected']) == ('low', 400, 400)

    assert game.buy_suggested_material('aluminium', 'fast')[0]
    (alert,) = game.stock_alerts()
    assert (alert['state'], alert['available'], alert['expected'], alert['inbound']) == ('inbound', 400, 1000, 600)
    assert not game.stock_purchase_plan()
    assert not game.buy_suggested_material('aluminium', 'fast')[0]
    assert len(game.shipments) == 1
    with TemporaryDirectory() as directory:
        path = Path(directory) / 'pending.json'
        game.save(path)
        resumed = module.Game.load(path)
        assert resumed.stock_alerts() == [alert]
        assert game.advance_day()[0] and resumed.advance_day()[0]
        assert game.to_dict() == resumed.to_dict()
    (row,) = game.stock_threshold_rows()
    assert (row['state'], row['available'], row['expected']) == ('ready', 1000, 1000)
    assert not game.stock_alerts()


if __name__ == '__main__':
    from verify import TESTS, load_game

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
    print('PASS projected warehouse shortage, reserved stock, incoming purchase and receipt')
