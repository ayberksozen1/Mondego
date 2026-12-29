"""Reconcile a bid's purchase estimate with timed releases under a paid steel agreement."""

from signing import module_without_design, sign_and_place


def _yard(module, seed, day):
    yard = module.Game.new_free_game('normal', seed)
    assert yard.set_supplier('fast')[0]
    quote = yard.supply_agreement_quote('steel', 1000)
    assert yard.sign_supply_agreement('steel', 1000, quote['day'], quote['supplier'], quote['total'])[0]
    assert yard.set_supplier('cheap')[0]
    while yard.day < day:
        assert yard.advance_day()[0]
    return yard


def _bid(yard, kind):
    # Quote a specific steel bill so the scenario does not depend on the market mix.
    assert yard._new_offer(kind)
    return yard.offers[-1]['id']


def check(module):
    # The prepaid lots are timed against projects on their berths, which buy their own stage materials.
    module = module_without_design(module)
    yard = _yard(module, 1, 27)
    barge = _bid(yard, 'steel_workboat')
    too_late = yard.offer_readiness(barge)['inventory_plan']['steel']
    assert too_late['order'] == 5250 and too_late['incoming'] == 0
    assert yard.advance_day()[0] and yard.advance_day()[0]
    before = yard.to_dict()
    readiness = yard.offer_readiness(barge)
    steel = readiness['inventory_plan']['steel']
    assert steel == dict(needed=6200, stock=950, incoming=3000, order=2250, arrival=32), steel
    assert yard.offer_supplier_scenarios(barge)['base']['buying_cost'] == readiness['buying_cost']
    assert yard.to_dict() == before

    # Dispatching the same prepaid units immediately changes their arrival, but pays no cash again.
    released = module.Game.from_dict(before)
    assert all(released.release_supply_agreement('steel')[0] for _ in range(3))
    physical = released.offer_readiness(barge)
    assert released.cash == yard.cash
    assert physical['inventory_plan']['steel'] == dict(steel, arrival=30)
    assert physical['buying_cost'] == readiness['buying_cost']
    assert physical['signed_numbers']['materials'] == readiness['signed_numbers']['materials']

    assert sign_and_place(yard, barge)[0]
    assert yard.stage_supply(yard._job(barge))[0] == {'steel': 2250}
    assert yard.buy_stage_materials(barge)[0]
    assert yard.advance_day()[0] and yard.advance_day()[0]
    trucks = [lot for lot in yard.shipments if lot['key'] == 'steel' and 'job_id' not in lot]
    assert len(trucks) == 3 and sum(lot['quantity'] for lot in trucks) == steel['incoming']
    assert {lot['arrival'] for lot in trucks} == {steel['arrival']}

    # The larger tug takes the timely lots once it signs, leaving nothing to promise a second buyer.
    yard = _yard(module, 46, 29)
    barge = _bid(yard, 'steel_workboat')
    tug = _bid(yard, 'dock_tug_17')
    assert yard.offer_readiness(barge)['inventory_plan']['steel']['incoming'] == 3000
    assert sign_and_place(yard, tug)[0]
    after = yard.offer_readiness(barge)['inventory_plan']['steel']
    assert after == dict(needed=6200, stock=0, incoming=0, order=6200, arrival=None)
