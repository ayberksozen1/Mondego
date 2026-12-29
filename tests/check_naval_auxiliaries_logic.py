"""Commission the twelve naval auxiliaries through the normal market and production line."""

from pathlib import Path
from tempfile import TemporaryDirectory

from check_vessel_replay import play_offer, succeed, upgraded_yard
from signing import sign_and_place

AUXILIARIES = {
    'navy_liberty_8',
    'navy_dispatch_11',
    'navy_dive_tender_15',
    'navy_medical_19',
    'navy_training_sail_23',
    'navy_harbor_tug_26',
    'navy_survey_cat_29',
    'navy_fireboat_32',
    'navy_cable_service_35',
    'navy_buoy_tender_39',
    'navy_relief_43',
    'navy_academy_48',
}
FLAGSHIPS = ('superyacht_55', 'navy_flagship_50')


def certified_market(module):
    yard = upgraded_yard(module.Game)
    succeed(yard.set_yard_focus('naval'))
    assert all(yard.naval_gate(kind) for kind in AUXILIARIES)
    assert not yard.order_naval_security('certificate')[0]
    succeed(yard.install_cameras())
    for key in ('guardhouse', 'fence'):
        succeed(yard.order_naval_security(key))
    while yard.naval_security_status()['missing']:
        succeed(yard.advance_day())
    assert all(yard.naval_gate(kind) for kind in AUXILIARIES)
    succeed(yard.order_naval_security('certificate'))
    while not yard.naval_security_status()['active']:
        succeed(yard.advance_day())
    assert all(yard.hull_fits(kind) and not yard.naval_gate(kind) for kind in AUXILIARIES)
    succeed(yard.set_yard_focus('civil'))
    assert all(yard.naval_focus_blocker(kind) for kind in AUXILIARIES)
    succeed(yard.set_yard_focus('hybrid'))
    assert all(not yard.naval_gate(kind) for kind in AUXILIARIES)
    succeed(yard.set_yard_focus('naval'))
    return yard


def check(module):
    starter = module.Game.new_free_game(seed=42)
    assert all(module.BOAT_TYPES[kind]['naval_order'] for kind in AUXILIARIES)
    naval_names = [boat['name'].lower().split() for boat in module.BOAT_TYPES.values() if boat.get('naval_order')]
    assert all('launch' not in words and 'dispatch' not in words for words in naval_names)
    assert all(starter.mega_required(kind) == (module.BOAT_TYPES[kind]['length'] > 32) for kind in AUXILIARIES)
    assert starter.mode_flagship_models('dual_flagship') == FLAGSHIPS
    assert max(boat['length'] for boat in module.BOAT_TYPES.values() if boat.get('naval_order')) == 50
    ready = module.Game.load(Path(__file__).parent / 'saves' / 'handover.json')
    for objective in ('flagship', 'dual_flagship'):
        rules = module.Game.new_free_game(mode='timed', objective=objective).timed_session
        campaign = module.Game.from_dict(dict(ready.to_dict(), timed_session=rules))
        assert campaign.mode_status()['state'] == 'playing'
        succeed(campaign.deliver_job(campaign.jobs[0]['id']))
        assert campaign.mode_status()['state'] == 'won'
        assert campaign.mode_result_report()['flagship']['type'] == FLAGSHIPS[0]
    naval = certified_market(module)
    hybrid = module.Game.from_dict(naval.to_dict())
    succeed(hybrid.set_yard_focus('hybrid'))
    # Observe both player strategies in parallel. Sign each offer in a separate
    # loaded yard so its production decisions do not alter the sampled markets.
    outstanding = AUXILIARIES | {FLAGSHIPS[1]}
    stop = naval.day + 365
    with TemporaryDirectory() as temp:
        active_save = Path(temp) / 'commissioning.json'
        while outstanding and naval.day < stop:
            for market in (naval, hybrid):
                if market.strike:
                    succeed(market.settle_strike())
                succeed(market.advance_day())
                for offer in market.offers:
                    kind = offer['type']
                    if kind not in outstanding or offer.get('refit'):
                        continue
                    yard = module.Game.from_dict(market.to_dict())
                    succeed(yard.set_yard_focus('civil'))
                    assert not sign_and_place(yard, offer['id'])[0]
                    succeed(yard.set_yard_focus(market.yard_focus))
                    yard, done = play_offer(module.Game, yard, active_save, offer['id'])
                    assert done['type'] == kind and yard.is_naval_contract(done)
                    outstanding.remove(kind)
                    # Test the objective against this delivery alone.
                    goals = module.Game.new_free_game(seed=1)
                    goals.completed.append(done)
                    window = dict(objective='dual_flagship', deadline=done['delivered_day'])
                    assert (goals.mode_goal_delivery(window) == done) == (kind == FLAGSHIPS[1])
                    assert goals.mode_goal_delivery(dict(window, objective='flagship')) is None
                    assert goals.mode_goal_delivery(dict(window, deadline=done['delivered_day'] - 1)) is None
    assert not outstanding, ('missing offers from the certified naval market', sorted(outstanding))
