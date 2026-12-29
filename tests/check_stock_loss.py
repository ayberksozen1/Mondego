"""Replay a warehouse theft between a receipt and the shift's project dispatch."""

from pathlib import Path
from tempfile import TemporaryDirectory

from signing import sign_and_place, without_design


def _succeed(action):
    ok, message = action
    assert ok, message


def _accept(game, vessel):
    (offer,) = [row for row in game.offers if row['type'] == vessel]
    _succeed(sign_and_place(game, offer['id']))
    return offer['id']


def _position(game, job_id):
    job = next(row for row in game.jobs if row['id'] == job_id)
    lot = job.get('returnable_kit', {}).get('aluminium', {})
    cutting = game.cutting_view('aluminium')
    return dict(
        on_hand=game.inventory['aluminium'],
        stock_value=game.stock_value['aluminium'],
        reserved=game.stock_reserved('aluminium', job_id),
        kit=job['kit'].get('aluminium', 0),
        kit_cost=lot.get('cost', 0.0),
        project_materials=job['costs']['materials'],
        shortage=game.stage_needs(job).get('aluminium', 0),
        offcuts_on_hand=cutting['offcuts'],
        offcuts_in_kit=lot.get('offcuts', 0),
        offcuts_lost=cutting['lost'],
    )


def check(module, save_path=None):
    # The theft must fall between a receipt and the dispatch of a hull already on its berth.
    yard_class = without_design(module.Game)
    game = yard_class.new_free_game(difficulty='normal', seed=16)
    rescue = _accept(game, 'rescue_launch')
    _succeed(game.buy_stage_materials(rescue))
    _succeed(game.assign_engineer(rescue))
    _succeed(game.assign_workers(rescue, 1))
    _succeed(game.advance_day())
    _succeed(game.advance_day())

    service = _accept(game, 'service')
    _succeed(game.reserve_stage_stock(service))
    before = _position(game, service)
    assert before['offcuts_on_hand'] == before['reserved'] == before['on_hand'] > 0
    _succeed(game.buy_material('aluminium', 3, supplier='fast'))
    (shipment,) = game.shipments
    incoming = {k: shipment[k] for k in ('quantity', 'cost', 'arrival')}
    assert incoming['arrival'] == game.day + 1
    assert incoming['cost'] / incoming['quantity'] != before['stock_value'] / before['on_hand']

    # Seed 16 selects aluminium and determines the quantity. Only the shift's theft draw differs.
    control = yard_class.from_dict(game.to_dict())
    _succeed(control.advance_day({'theft_draw': 0.999999}))
    _succeed(game.advance_day({'theft_draw': 0.0}))
    intact = _position(control, service)
    after = _position(game, service)
    (event,) = game.protection_events
    assert event['kind'] == 'theft' and event['resource'] == 'aluminium'
    assert game.last_theft_day == event['day'] == game.day
    quantity, loss = event['quantity'], event['amount']
    units = before['on_hand'] + incoming['quantity']
    value = round(before['stock_value'] + incoming['cost'], 2)
    assert intact['kit'] == units and intact['kit_cost'] == value
    assert incoming['quantity'] < quantity < before['reserved']
    assert loss == round(value / units * quantity, 2)
    assert after['kit'] == units - quantity and after['shortage'] == intact['shortage'] + quantity
    assert after['kit_cost'] == after['project_materials'] == round(value - loss, 2)
    assert after['on_hand'] == after['stock_value'] == after['reserved'] == after['offcuts_on_hand'] == 0
    assert after['offcuts_lost'] == quantity - incoming['quantity']
    assert after['offcuts_in_kit'] == intact['offcuts_in_kit'] - after['offcuts_lost'] == after['kit']
    assert not control.protection_events
    assert game.protection_totals == dict(control.protection_totals, thefts=1, theft_loss=loss)
    assert game.inventory == control.inventory and game.stock_value == control.stock_value
    assert game.stock_quality == control.stock_quality and game.supply_receipts == control.supply_receipts
    assert game.cash == control.cash and game.history[-1] == control.history[-1] and game.stats == control.stats

    # Only the service boat's forklift load differs between the two yards.
    moves = [row.copy() for row in game.yard_events]
    (issue,) = [row for row in moves if row['day'] == game.day and row['kind'] == 'forklift']
    assert (issue['resource'], issue['job_id'], issue['quantity']) == ('aluminium', service, after['kit'])
    issue['quantity'] = intact['kit']
    assert moves == control.yard_events
    cash, shift_expense = game.cash, game.history[-1]['expense']

    with TemporaryDirectory(prefix='mondego-stock-loss-') as directory:
        path = Path(directory) / 'after-theft.json'
        game.save(path)
        resumed = yard_class.load(path)
        assert resumed.to_dict() == game.to_dict()
        _succeed(resumed.advance_day())
        _succeed(control.advance_day())
        assert resumed.protection_events == [event] and resumed.protection_totals == game.protection_totals
        assert _position(resumed, service) == after and resumed.cash == control.cash

    return dict(
        seed=game.seed,
        difficulty=game.difficulty,
        rescue_job=rescue,
        service_job=service,
        before=before,
        incoming=incoming,
        control=intact,
        event=event,
        after=after,
        cash=cash,
        shift_expense=shift_expense,
        following_day=resumed.day,
        following_cash=resumed.cash,
        thefts=resumed.protection_totals['thefts'],
    )
