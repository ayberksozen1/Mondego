"""A failed crane must name its fix: order a kit, then wait for that kit, then lift again."""

import argparse
from pathlib import Path

from check_vessel_replay import run_shift, succeed
from signing import sign_and_place
from verify import TESTS, load_game


def blocker_under(yard, job, weather):
    """Read the project blocker as if tomorrow's forecast were the given weather."""
    yard.weather_forecast = lambda: weather
    try:
        return yard.project_blocker(job), next(
            (row for row in yard.today_actions(limit=20) if row['kind'] == 'crane_repair'), None
        )
    finally:
        del yard.weather_forecast


def check(game_model):
    from yard_sim.catalogs.materials import CRANE_SPARE

    yard = game_model.Game.new_free_game(seed=1)
    offer = next(row for row in yard.offers if row['type'] == 'service')
    succeed(sign_and_place(yard, offer['id']))
    job = yard._job(offer['id'])
    succeed(yard.assign_engineer(job['id']))
    succeed(yard.assign_workers(job['id'], yard.free_workers()))
    for _ in range(40):
        if yard._crane_action(job) == 'launch' and yard.project_blocker(job)['kind'] == 'crane':
            break
        run_shift(yard, job)
        job = yard._job(offer['id'])
    assert yard._crane_action(job) == 'launch', yard.project_blocker(job)

    # Break the only crane with no kit in stock or on order.
    yard.inventory = dict(yard.inventory, **{CRANE_SPARE: 0})
    yard.shipments = [item for item in yard.shipments if item['key'] != CRANE_SPARE]
    yard._register_crane_faults((1,))
    outlook = yard.crane_repair_outlook()
    assert outlook == dict(cranes=[1], kits_needed=1, repair_day=None), outlook
    for weather in ('clear', 'strong_winds', 'storm'):
        # Weather must not hide the missing kit: the repair never starts without an order.
        blocker, alert = blocker_under(yard, job, weather)
        assert blocker['kind'] == 'crane_repair', (weather, blocker)
        assert alert and alert['critical'] and alert['maintenance_group'] == 'crane_repair', (weather, alert)
        row = next(row for row in yard.crane_queue() if row['job_id'] == job['id'])
        assert row['repair_kit_needed'] and row['start_hour'] is None, row

    # Once a kit is on its way the project waits for its arrival day instead.
    succeed(yard.buy_crane_spare('fast'))
    outlook = yard.crane_repair_outlook()
    assert outlook['kits_needed'] == 0 and outlook['repair_day'] > yard.day, outlook
    blocker, alert = blocker_under(yard, job, 'clear')
    assert blocker['kind'] == 'crane' and str(outlook['repair_day']) in blocker['text'], blocker
    assert alert and not alert['critical'] and str(outlook['repair_day']) in alert['detail'], alert
    assert not any(row.get('repair_kit_needed') for row in yard.crane_queue())

    for _ in range(12):
        succeed(yard.advance_day())
        if yard.crane_repairs['1']['repaired_day']:
            break
    assert yard.crane_repairs['1']['repaired_day'], yard.crane_repairs
    assert yard.crane_repair_outlook() is None
    assert not any(row['kind'] == 'crane_repair' for row in yard.today_actions(limit=20))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    check(load_game(parser.parse_args().game.resolve()))
    print('PASS failed crane asks for a kit, then waits for the ordered kit, then lifts again')
