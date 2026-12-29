"""Replay a normal free game's opening steel workboat through hull production."""

from pathlib import Path
from tempfile import TemporaryDirectory

from signing import sign_and_place


def _succeed(action):
    ok, message = action
    assert ok, message


def _position(game):
    (job,) = game.jobs
    to_order, eta = game.stage_supply(job)
    incoming = sum(
        lot['quantity'] for lot in game.shipments if lot['key'] == 'steel' and lot.get('job_id') == job['id']
    )
    return dict(
        day=game.day,
        cash=game.cash,
        on_hand=game.inventory['steel'],
        stock_value=game.stock_value['steel'],
        reserved=game.stock_reserved('steel', job['id']),
        incoming=incoming,
        short_on_site=game.stage_needs(job).get('steel', 0),
        to_order=to_order.get('steel', 0),
        eta=eta,
        kit=job['kit'].get('steel', 0),
        materials_cost=job['costs']['materials'],
        hull_started=job['started'],
        hull_progress=job['progress'],
    )


def _reopen(module, game, path):
    game.save(path)
    loaded = module.Game.load(path)
    assert loaded.to_dict() == game.to_dict(), 'Steel project changed on reload'
    return loaded


def _reject_duplicate(game, job_id):
    before = game.to_dict()
    ok, message = game.buy_stage_materials(job_id)
    assert not ok, message
    assert game.to_dict() == before, 'Repeat stage purchase changed the yard'


def check(module, save_path=None):
    """Start from the seed and use temporary saves to resume the order and the full kit."""
    game = module.Game.new_free_game(difficulty='normal', seed=42)
    (offer,) = [row for row in game.offers if row['type'] == 'steel_workboat']
    job_id = offer['id']
    _succeed(sign_and_place(game, job_id))
    (job,) = game.jobs
    required = game.stage_materials(job, job['stage'])['steel']
    signed = _position(game)
    _succeed(game.buy_stage_materials(job_id))
    ordered = _position(game)
    (lot,) = game.shipments
    shipment = {
        k: lot[k] for k in ('id', 'job_id', 'stage', 'key', 'quantity', 'supplier', 'ordered_day', 'arrival', 'cost')
    }
    assert shipment['job_id'] == job_id and shipment['quantity'] == signed['short_on_site']
    assert round(signed['cash'] - ordered['cash'], 2) == shipment['cost']
    assert ordered['reserved'] == ordered['on_hand'] == signed['on_hand']
    assert ordered['short_on_site'] == ordered['incoming'] and ordered['to_order'] == 0

    with TemporaryDirectory(prefix='mondego-steel-') as directory:
        path = Path(directory) / 'steel.json'
        game = _reopen(module, game, path)
        _reject_duplicate(game, job_id)
        _succeed(game.advance_day())
        in_transit = _position(game)
        assert not game.supply_receipts and in_transit['kit'] == ordered['reserved']
        assert in_transit['short_on_site'] == shipment['quantity']
        assert in_transit['materials_cost'] == signed['stock_value']
        _succeed(game.advance_day())
        received = _position(game)
        (receipt,) = game.supply_receipts
        assert receipt['job_id'] == job_id and receipt['accepted'] == shipment['quantity']
        assert not game.shipments and received['kit'] == required and received['short_on_site'] == 0
        assert received['materials_cost'] == round(in_transit['materials_cost'] + shipment['cost'], 2)
        # Both unstaffed shifts have the same operating expenses. The receipt debits no extra cash.
        assert round(ordered['cash'] - in_transit['cash'], 2) == round(in_transit['cash'] - received['cash'], 2)
        game = _reopen(module, game, path)
        _reject_duplicate(game, job_id)
        _succeed(game.hire_project_specialist('industrial_design', job_id))
        _succeed(game.assign_project_specialist(job_id, 'industrial_design'))
        _succeed(game.assign_engineer(job_id))
        _succeed(game.assign_workers(job_id, 1))
        _succeed(game.advance_day())
        cutting = _position(game)
        recovery = game.cutting_view('steel')
        assert cutting['hull_started'] and cutting['kit'] == 0 and recovery['drawn'] == required
        assert round(cutting['materials_cost'] + cutting['stock_value'], 2) == received['materials_cost']
        _succeed(game.advance_day())
        following = _position(game)
        assert following['hull_progress'] > cutting['hull_progress']
        assert following['materials_cost'] == cutting['materials_cost'] and game.cutting_view('steel') == recovery

    moves = [
        {k: row[k] for k in ('day', 'kind', 'quantity')}
        for row in game.yard_events
        if row['resource'] == 'steel' and row['job_id'] == job_id
    ]
    return dict(
        seed=game.seed,
        difficulty=game.difficulty,
        vessel=offer['type'],
        job_id=job_id,
        required_kg=required,
        signed=signed,
        ordered=ordered,
        shipment=shipment,
        in_transit=in_transit,
        received=received,
        receipt=receipt,
        moves=moves,
        cutting=cutting,
        recovery=recovery,
        following_shift=following,
    )
