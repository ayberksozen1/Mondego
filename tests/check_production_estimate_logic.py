"""An interim repair keeps the project's quality and its stage record in step, and the delivery
estimate of a boat at the paint subcontractor counts the day the paint comes back as a working day."""

import argparse
from pathlib import Path

from signing import place_designs


def campaign(module, seed):
    yard = module.Game.new_free_game('normal', seed=seed)
    yard.start_yard_assistant()
    for offer in list(yard.offers)[:2]:
        assert yard.accept_offer(offer['id'])[0]
    place_designs(yard)
    return yard


def stage_average(job):
    trace = job['quality_trace']
    return sum(row['points'] for row in trace) / sum(row['work'] for row in trace)


def check_interim_repair(module):
    repaired = 0
    for seed in (1, 2):
        yard = campaign(module, seed)
        asked = set()
        for _ in range(120):
            for job in yard.jobs:
                if job['stage'] >= 2 and job['id'] not in asked and yard.request_intermediate_inspection(job['id'])[0]:
                    asked.add(job['id'])
                check = job.get('intermediate_check')
                if check and check['state'] == 'defect' and yard.repair_intermediate_defect(job['id'])[0]:
                    before = yard.job_quality(job)
                    assert yard.advance_day()[0]
                    assert job['intermediate_check']['state'] == 'repaired'
                    # The total and the stages gain the same points: no stage is raised for work not done.
                    assert abs(job['quality_sum'] / job['quality_work'] - stage_average(job)) < 1e-6
                    assert yard.job_quality(job) > before
                    repaired += 1
            if repaired >= 2:
                return
            assert yard.advance_day()[0]
    assert repaired, 'No interim inspection found a defect to repair'


def _paint_estimate_case(module, seed):
    """Book the first paint subcontract of a campaign; return its booking day, estimate and finish day.

    Returns None when no subcontract is offered or the paint comes back with a defect, which no
    estimate can foresee."""
    yard = campaign(module, seed)
    for _ in range(120):
        for job in yard.jobs:
            quotes = yard.paint_outsource_quotes(job)
            if quotes and yard.start_paint_outsource(job['id'], quotes[0]['vendor'])[0]:
                booked, estimate = yard.day, yard.eta(job)
                assert estimate is not None
                reworked = False
                while job['status'] != 'ready' and job in yard.jobs:
                    assert yard.advance_day({'weather_factor': 1.0})[0]
                    reworked = reworked or job['paint_order']['state'] == 'rework'
                    if yard.day > booked + 60:
                        raise AssertionError('The outsourced stage never finished')
                return None if reworked else (booked, estimate, yard.day)
        assert yard.advance_day()[0]
    return None


def check_paint_estimate(module):
    for seed in (2, 3, 4, 5):
        if case := _paint_estimate_case(module, seed):
            booked, estimate, finished = case
            assert finished - booked == estimate, (seed, booked, estimate, finished)
            return
    raise AssertionError('No paint subcontract came back without a defect')


def check(module):
    check_interim_repair(module)
    check_paint_estimate(module)


if __name__ == '__main__':
    from verify import TESTS, load_game

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
    print('PASS interim repair quality and the delivery estimate during outsourced painting')
