"""Signing a new build starts design and procurement off the berths; the hull takes the first free berth after.

The design phase lasts a share of the quoted period (``catalogs/calibration.py``). This check covers
signing, the design office's capacity, the move to a berth, a hull that waits for a free berth,
cancellation during design, the offer forecast, the first-delivery guide, saving, and loading a
save whose projects carry their own work content.
"""

import argparse
import copy
import json
import random
from pathlib import Path

from verify import TESTS, load_game


def _succeed(action):
    ok, message = action
    assert ok, message


def _offer(yard, kind):
    assert yard._new_offer(kind), kind
    return yard.offers[-1]['id']


def _advance(yard, days=1):
    for _ in range(days):
        _succeed(yard.advance_day())


def check_signing_and_berth(module):
    """A signed new build waits in the design office, then takes a slipway on its design day."""
    yard = module.Game.new_free_game('normal', seed=42)
    yard.offers.clear()
    skiff = _offer(yard, 'fishing_skiff')
    terms = yard.offer_terms(skiff)
    forecast = yard.offer_readiness(skiff)
    design = yard.design_days_for('fishing_skiff')
    assert design == round(0.32 * module.BOAT_TYPES['fishing_skiff']['duration'])
    # The forecast starts the build after design: no phase can start before the design is done.
    assert forecast['delivery_day'] is not None and forecast['delivery_day'] > yard.day + design
    cash, signed_day = yard.cash, yard.day
    ok, message = yard.accept_offer(skiff)
    assert ok and message == module.localized_text('contract.in_design').format(day=signed_day + design), message
    assert yard._job(skiff) is None and not yard.jobs and yard._live_offer(skiff) is None
    (entry,) = yard.design_queue
    assert entry['signed_day'] == signed_day and entry['design_until'] == signed_day + design
    assert yard.cash == round(cash + yard.billing_terms(terms)['advance'], 2)
    assert entry['job']['signed_projection']['delivery_day'] == forecast['delivery_day']
    step = yard.first_delivery_step()
    assert (step['kind'], step['identity'], step['detail']) == ('design', skiff, signed_day + design)

    # Saving keeps the design office; a damaged record is refused.
    state = yard.to_dict()
    assert module.Game.from_dict(copy.deepcopy(state)).to_dict() == state
    for damage in (
        dict(entry, design_until=signed_day),
        dict(entry, mode='overnight'),
        dict(entry, pack='enormous'),
        {key: value for key, value in entry.items() if key != 'pack'},
    ):
        try:
            module.Game.from_dict(dict(copy.deepcopy(state), design_queue=[damage]))
        except ValueError:
            continue
        raise AssertionError(f'A damaged design record loaded: {damage}')

    while yard.day < signed_day + design - 1:
        _advance(yard)
        assert yard._job(skiff) is None
    _advance(yard)
    job = yard._job(skiff)
    assert job is not None and not yard.design_queue
    assert (job['location'], job['accepted_day'], job['keel_day']) == ('slipway', signed_day, yard.day)
    assert job['due'] == terms['due'] and job['signed_projection'] == entry['job']['signed_projection']
    restored = module.Game.from_dict(yard.to_dict())
    assert restored.to_dict() == yard.to_dict()


def check_capacity_and_waiting(module):
    """The design office holds one build per berth; a designed hull waits until a berth is free."""
    yard = module.Game.new_free_game('normal', seed=42)
    yard.offers.clear()
    first, second, third = (_offer(yard, kind) for kind in ('service', 'fishing_skiff', 'canoe_3'))
    assert yard.design_capacity() == yard.slipways == 2
    _succeed(yard.accept_offer(first))
    _succeed(yard.accept_offer(second))
    full = module.localized_text('contract.design_full').format(count=2)
    assert yard.accept_offer(third) == (False, full)
    assert full in yard.offer_readiness(third)['blockers']
    while yard.design_queue:
        _advance(yard)
    assert {job['id'] for job in yard.jobs} == {first, second}

    # Both slipways are busy, so the canoe finishes its design and waits for a berth.
    _succeed(yard.accept_offer(third))
    (entry,) = yard.design_queue
    _advance(yard, entry['design_until'] - yard.day + 1)
    assert yard.design_entry(third) is entry and entry['design_until'] < yard.day
    assert yard._job(third) is None
    _succeed(yard.cancel_job(first))
    _advance(yard)
    job = yard._job(third)
    assert job is not None and job['location'] == 'slipway' and job['keel_day'] == yard.day
    assert not yard.design_queue


def check_refit_and_cancellation(module):
    """A refit needs no design and starts at a berth; a contract cancelled in design refunds and compensates."""
    yard = module.Game.new_free_game('normal', seed=42)
    yard.offers.clear()
    assert yard._new_offer('service', refit=True)
    refit = yard.offers[-1]['id']
    _succeed(yard.accept_offer(refit))
    assert yard._job(refit) is not None and not yard.design_queue

    launch = _offer(yard, 'wood_launch')
    _succeed(yard.accept_offer(launch))
    (entry,) = yard.design_queue
    charge = yard.cancellation_charge(entry['job'])
    assert charge == round(yard.billing_terms(entry['job'])['advance'] + entry['job']['price'] * 0.10, 2)
    cash, reputation = yard.cash, yard.reputation
    _succeed(yard.cancel_job(launch))
    assert not yard.design_queue and yard.cash == round(cash - charge, 2)
    assert yard.reputation == max(0, reputation - 12)
    assert yard.cancel_job(launch)[0] is False


def check_assistant_orders_at_berth(module):
    """The assistant orders a designed build's materials when its hull reaches the berth."""
    yard = module.Game.new_free_game(seed=1)
    _succeed(yard.start_yard_assistant())
    rib = next(offer['id'] for offer in yard.offers if offer['type'] == 'harbor_rib')
    _succeed(yard.accept_offer(rib))
    ordered = f'Assistant · Ordered materials for the {yard.design_entry(rib)["job"]["name"]}.'
    assert ordered not in [row['text'] for row in yard.log]
    while yard.design_queue:
        _advance(yard)
    assert yard.stage_supply(yard._job(rib))[0] == {}, 'the assistant left stage materials unordered'
    assert ordered in [row['text'] for row in yard.log]


def check_contract_work_content(module):
    """A project that carries its own work content keeps it; without one, the catalogue's applies."""
    raw = json.loads((TESTS / 'saves' / 'handover.json').read_text(encoding='utf-8'))
    assert raw['version'] == module.Game.VERSION and raw['design_queue'] == []
    yard = module.Game.from_dict(raw)
    for job in yard.jobs + yard.completed:
        if job.get('refit'):
            assert 'signed_efforts' not in job
            continue
        plain = dict(job, serial_reuse=0, change_order=None)
        catalogue = [stage['effort'] for stage in module.BOAT_TYPES[job['type']]['stages']]
        assert job['signed_efforts'] != catalogue, 'the fixture repeats the catalogue for this design'
        assert [stage['effort'] for stage in yard.project_stages(plain)] == job['signed_efforts']
        del plain['signed_efforts']
        assert [stage['effort'] for stage in yard.project_stages(plain)] == catalogue
    assert module.Game.from_dict(yard.to_dict()).to_dict() == yard.to_dict()


def check_customer_in_design(module):
    """A customer whose new build is still in design is busy: the market offers them nothing new."""
    yard = module.Game.new_free_game('normal', seed=42)
    yard.offers.clear()
    _succeed(yard.accept_offer(_offer(yard, 'fishing_skiff')))
    (entry,) = yard.design_queue
    assert not yard.jobs and yard.contract_jobs() == [entry['job']]
    busy = entry['job']['customer_id']
    for key in (str(busy), '999999'):
        yard.customer_book[key] = dict(name=f'Buyer {key}', deliveries=1, last_day=1, last_score=100.0)
    rng = random.Random(5)
    returning = {
        choice['customer_id']
        for choice in (yard._choose_customer(10**6 + index, rng) for index in range(400))
        if choice['returning_customer']
    }
    assert returning == {999999}, returning


def check(module):
    check_signing_and_berth(module)
    check_capacity_and_waiting(module)
    check_refit_and_cancellation(module)
    check_assistant_orders_at_berth(module)
    check_contract_work_content(module)
    check_customer_in_design(module)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    check(load_game(parser.parse_args().game.resolve()))
    print('PASS a signed new build goes through design and procurement before its berth')
