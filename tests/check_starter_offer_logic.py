"""The suggested first build is a contract the yard can finish on time whenever one exists."""

import argparse
from pathlib import Path

from check_vessel_replay import succeed
from verify import TESTS, load_game


def check(game_model):
    yard = game_model.Game.new_free_game(seed=1)
    step = yard.first_delivery_step()
    assert step['kind'] == 'offer' and yard._live_offer(step['identity'])['type'] == 'canoe_3', step
    for _ in range(22):
        succeed(yard.advance_day())
    # Open offers keep their lead time, so make the day-23 suggestion late with a fixed date,
    # as a public tender's. The guide must then suggest a contract it can finish on time.
    first = yard.first_delivery_step()
    assert first['kind'] == 'offer', first
    late = yard._live_offer(first['identity'])
    late['due'] = yard.offer_readiness(late['id'])['delivery_day'] - 1
    assert yard.offer_readiness(late['id'])['slack'] < 0
    step = yard.first_delivery_step()
    assert step['kind'] == 'offer' and step['identity'] != late['id'], step
    suggestion = yard.offer_readiness(step['identity'])
    assert suggestion['slack'] is not None and suggestion['slack'] >= 0, (step, suggestion['slack'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    check(load_game(parser.parse_args().game.resolve()))
    print('PASS the suggested first build can be finished on time')
