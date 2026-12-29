"""Replay a booked crew's workshop disruption and compare it with the risk preview."""

from signing import module_without_design, sign_and_place


def check(module):
    # The disruption falls on the first shift after signing, so the hull starts at once.
    module = module_without_design(module)
    yard = module.Game.new_free_game(seed=8)
    job = next(item['id'] for item in yard.offers if item['type'] == 'service')
    assert sign_and_place(yard, job)[0]
    idle = yard.yard_disruption_risks()
    assert idle['workshop_dust_release'] == idle['workshop_tool_failure'] == 0.0
    plan = yard.prepare_next_shift(skip_orders=[job])
    assert plan['crew_jobs'] == 1 and yard.approve_next_shift(plan['revision'], skip_orders=[job])[0]

    before = yard.to_dict()
    forecast = yard.yard_disruption_risks()
    assert forecast == {
        'workshop_dust_release': 0.28,
        'workshop_tool_failure': 0.65,
        'site_voltage_dip': 0.45,
        'dock_washwater_leak': 1.38,
    }, forecast
    assert yard.to_dict() == before and not yard._job(job)['workers']
    restored = module.Game.from_dict(before)
    assert restored.yard_disruption_risks() == forecast

    for game in (yard, restored):
        assert game.advance_day()[0]
        events = [row for row in game.yard_events if row['day'] == 2 and row['kind'] == 'yard_disruption']
        assert len(events) == 1 and events[0]['resource'] == 'workshop_dust_release'
        assert game._job(job)['workers'] == 8 and game.safety_ledger[-1]['cleanup_cost'] == 950
        assert game.yard_disruption_risks()['workshop_dust_release'] == 0.0  # Two-day cooldown.
    assert yard.to_dict() == restored.to_dict()
