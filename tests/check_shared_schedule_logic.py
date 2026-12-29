"""Delivery dates leave room for shared crews; estimates, dispatch and messages follow automatic crews."""

import argparse
import copy
import math
from pathlib import Path

from check_vessel_replay import succeed
from signing import module_without_design, sign_and_place
from verify import TESTS, load_game


def check_due_dates(game_model):
    from yard_sim.catalogs.campaign import DIFFICULTY_LEVELS
    from yard_sim.catalogs.vessels import BOAT_TYPES

    yard = game_model.Game.new_free_game(seed=3)
    duration = BOAT_TYPES['service']['duration']
    dues = {}
    for level in DIFFICULTY_LEVELS:
        twin = copy.deepcopy(yard)
        twin.difficulty_level = level
        del twin.offers[1:]
        assert twin._new_offer('service')
        dues[level] = twin.offers[-1]['due']
    # One market draw: each level adds its days and its share of the nominal build time.
    expert = DIFFICULTY_LEVELS['expert']
    for level, rules in DIFFICULTY_LEVELS.items():
        extra = rules['due_delta'] + math.ceil(duration * rules['schedule_allowance'])
        assert dues[level] - dues['expert'] == extra - expert['due_delta'], (level, dues)
    assert DIFFICULTY_LEVELS['easy']['schedule_allowance'] > DIFFICULTY_LEVELS['normal']['schedule_allowance'] > 0
    assert DIFFICULTY_LEVELS['hard']['schedule_allowance'] == expert['schedule_allowance'] == 0

    # An open offer quotes its delivery time from signing; a public tender keeps its date.
    offer, tender = yard.offers[0], yard.offers[1]
    tender['tender_program'] = 'public'
    before = offer['due'], tender['due']
    succeed(yard.advance_day())
    assert (offer['due'], tender['due']) == (before[0] + 1, before[1]), (before, offer['due'], tender['due'])
    # The lead time survives a save. (The tender mark above was only for this test.)
    del tender['tender_program']
    restored = game_model.Game.from_dict(yard.to_dict())
    assert restored.offers[0]['due'] == offer['due']


def check_assisted_signing(game_model):
    """Signing needs no staffing or ordering clicks when the assistant and automatic crews are on."""
    from yard_sim.resources import localized_text

    yard = game_model.Game.new_free_game(seed=1)
    succeed(yard.start_yard_assistant())
    auto_staffing = localized_text('project.auto_staffing')

    # The 7 m service boat starts from stock: automatic crews take it at the next shift.
    ok, message = sign_and_place(yard, 1)
    assert ok and message == localized_text('contract.accepted_auto'), message
    service = yard._job(1)
    assert yard.project_blocker(service) == dict(kind='active', text=auto_staffing, waiting=False)
    assert yard.first_delivery_step()['kind'] == 'auto_crew'
    # Without automatic crews the same project still asks for its architect.
    manual = copy.deepcopy(yard)
    succeed(manual.set_auto_crew(False))
    assert manual.project_blocker(manual._job(1))['kind'] == 'engineer'
    assert manual.first_delivery_step()['kind'] == 'engineer'

    # The 6 m RIB lacks composite and an engine: the assistant orders them on signing.
    succeed(sign_and_place(yard, 7))
    rib = yard._job(7)
    assert yard.stage_supply(rib)[0] == {}, 'the assistant left stage materials unordered'
    assert f'Assistant · Ordered materials for the {rib["name"]}.' in [row['text'] for row in yard.log]
    assert yard.project_blocker(rib)['kind'] == 'shipment'
    assert not any(action['critical'] for action in yard.today_actions(limit=None))

    # With one architect busy on the service boat, Today asks for a hire, not an assignment.
    busy = copy.deepcopy(yard)
    for _ in range(2):
        succeed(busy.advance_day())
    rib = busy._job(7)
    assert not rib['engineer'] and not busy.free_engineers()
    assert busy.work_decisions()[7] == localized_text('decision.architect_busy')
    titles = {action['job_id']: action['title'] for action in busy.today_actions(limit=None)}
    assert titles.get(7) == localized_text('today.hire_architect'), titles
    return yard


def check_workshop_queue(game_model, yard):
    """A project queued behind a full workshop releases its crew to the project at the station."""
    succeed(yard.hire_engineer())
    for _ in range(2):
        succeed(yard.advance_day())
    service, rib = yard._job(1), yard._job(7)
    assert yard.shop_for(service) == yard.shop_for(rib) == 'fabrication' and yard.shop_capacity('fabrication') == 1
    assert rib['engineer'] and not rib['workers'] and not yard.stage_needs(rib)
    assert service['workers'] == sum(yard.specialists.values()), 'idle crew stayed on the queued project'
    status = yard.project_blocker(rib)
    assert status['kind'] == 'workshop' and 'Queue position 2' in status['text'], status
    assert yard._work_decisions()[7][0] == 'workshop'
    assert next(row for row in yard.auto_crew_preview()['rows'] if row['job_id'] == 7)['wait_workshop']

    # Once the service boat nearly finishes its stage, the queued project gets its crew back.
    service_stage = yard._job(1)['stage']
    for _ in range(40):
        if yard._job(7)['workers'] or yard.automatic_staffing_next_shift(yard._job(7)):
            break
        succeed(yard.advance_day())
    assert yard._job(7)['workers'] or yard.automatic_staffing_next_shift(yard._job(7))
    assert yard._job(1)['stage'] <= service_stage + 1, 'the queued project waited past the next stage'


def check_shared_estimate(game_model):
    """A contract estimate shares the crew the way automatic crews will.

    Today's idle crew is nobody while one project holds every worker, so an estimate from it would report 'No crew
    available' for every offer, or a finish date months away.
    """
    from yard_sim.resources import localized_text

    yard = game_model.Game.new_free_game(seed=1)
    succeed(yard.start_yard_assistant())
    succeed(sign_and_place(yard, 1))
    succeed(yard.hire_engineer())
    for _ in range(2):
        succeed(yard.advance_day())
    workforce = sum(yard.specialists.values())
    assert yard._job(1)['workers'] == workforce and not yard.free_workers()
    estimate = yard.offer_readiness(4)
    assert estimate['delivery_day'] is not None and not estimate['blockers'], estimate['blockers']
    assert 0 < estimate['crew'] < workforce
    assert estimate['slack'] >= 0, 'a Normal contract signed beside one other build should be on time'
    manual = copy.deepcopy(yard)
    succeed(manual.set_auto_crew(False))
    assert localized_text('game.project_offer.append.4') in manual.offer_readiness(4)['blockers']


def check_assisted_forecast(game_model):
    """Delivery forecasts include the stage orders the assistant will place."""
    yard = game_model.Game.new_free_game(seed=1)
    succeed(yard.start_yard_assistant())
    succeed(sign_and_place(yard, 2))  # 8 m traditional launch: its engine is ordered for a later stage
    assisted = yard._delivery_path_simulation(2, 90)
    assert assisted['ready_day'] is not None, assisted['blocker']
    unassisted = copy.deepcopy(yard)
    succeed(unassisted.set_assistant_task('materials', False))
    stalled = unassisted._delivery_path_simulation(2, 90)
    assert stalled['ready_day'] is None and stalled['blocker_kind'] == 'materials', stalled['blocker']


def check_automatic_launch_messages(game_model):
    """Under automatic crews, a held launch and a new stage's specialists are not assignment requests.

    Crews release the naval architect while wind keeps a hull ashore and add a stage's
    specialists at the next shift, so the card said "Awaiting a naval architect" or
    "Assign mechanical engineer" for work that needed no click.
    """
    from yard_sim.resources import localized_text
    from yard_sim.weather import WEATHER_FACTORS

    yard = game_model.Game.new_free_game(seed=1)
    succeed(yard.start_yard_assistant())
    succeed(sign_and_place(yard, 1))

    for _ in range(80):
        if yard._crane_action(yard._job(1)) == 'launch':
            break
        succeed(yard.advance_day())
    else:
        raise AssertionError('The hull never became ready to launch')
    # Windy shifts postpone the launch until the crews release the architect (after the hull inspection).
    # Tomorrow is calm.
    for _ in range(5):
        succeed(yard.advance_day({'weather_factor': WEATHER_FACTORS['strong_winds']}))
        service = yard._job(1)
        if not service['engineer']:
            break
    assert yard._crane_action(service) == 'launch' and not service['engineer']
    yard._forecast_weather_on = lambda day: ('clear', WEATHER_FACTORS['clear'])
    auto_staffing = dict(kind='active', text=localized_text('project.auto_staffing'), waiting=False)
    assert yard.project_blocker(service) == auto_staffing, yard.project_blocker(service)
    assert yard.first_delivery_step()['kind'] == 'auto_crew'
    assert 1 not in yard.work_decisions()

    # With strong winds forecast instead, the card names the wind.
    windy = copy.deepcopy(yard)
    windy._forecast_weather_on = lambda day: ('strong_winds', WEATHER_FACTORS['strong_winds'])
    status = windy.project_blocker(windy._job(1))
    assert status['kind'] == 'crane' and status['text'] == localized_text('project.wind').rstrip('.'), status
    assert windy.first_delivery_step()['kind'] == 'crane_wait'
    assert 1 not in windy.work_decisions()
    # Without automatic crews the launch still needs an architect assigned by hand.
    manual = copy.deepcopy(windy)
    succeed(manual.set_auto_crew(False))
    assert manual.project_blocker(manual._job(1))['kind'] == 'engineer'

    # Next day the hull is afloat and the engine stage needs a mechanical engineer, who joins next shift.
    del yard._forecast_weather_on
    succeed(yard.advance_day({'weather_factor': WEATHER_FACTORS['clear']}))
    service = yard._job(1)
    assert yard._missing_project_specialists(service) and yard.free_project_specialists('mechanical')
    assert yard.project_blocker(service) == auto_staffing, yard.project_blocker(service)
    assert yard.first_delivery_step()['kind'] == 'auto_specialists'
    assert 1 not in yard.work_decisions()
    succeed(yard.advance_day())
    assert not yard._missing_project_specialists(yard._job(1)) and yard._job(1)['engineer']


def check_crane_shift_reason(game_model):
    """A crane job longer than the shift is named as such, not as a missing architect, and the shift change warns."""
    localized_text = game_model.localized_text
    too_long = localized_text('game.crane_queue.reason.8').rstrip('.')
    yard = game_model.Game.new_free_game(seed=1)
    succeed(yard.start_yard_assistant())
    succeed(sign_and_place(yard, 1))
    job = yard._job(1)
    assert not yard.crane_job_exceeds_shift(job), 'a new build has no crane operation yet'
    yard.crane_job_exceeds_shift = lambda project, day=None: project['id'] == 1
    wait = yard._crane_shift_wait(job)
    assert wait['kind'] == 'crane' and wait['text'] == too_long, wait
    ok, message = yard.set_shift('economy')
    assert ok and job['name'] in message and 'too long for this shift' in message, message
    queue = copy.deepcopy(yard)
    queue.crane_operation_hours = lambda project, action: queue.crane_shift_hours() + 1
    reason, hold = queue._crane_hold_reason(job, 'launch', queue.day + 1, queue.weather, '', [1])
    assert reason.rstrip('.') == too_long and not hold, reason


def check_forecast_horizon(game_model):
    """A forecast that runs out of days while the project still moves reports its horizon, not a later step."""
    yard = game_model.Game.new_free_game(seed=1)
    succeed(yard.start_yard_assistant())
    succeed(sign_and_place(yard, 1))
    # The first short horizon that ends with the project waiting names the horizon, not the step it reached.
    for horizon in range(3, 20):
        short = yard._delivery_path_simulation(1, horizon)
        if short['blocker']:
            break
    assert short['delivery_day'] is None and short['blocker_kind'] == 'horizon', short['blocker']
    assert short['blocker'] == game_model.localized_text('menus.shift_preview.reason_copy.horizon.1').rstrip('.')


def check_wind_released_launch(game_model):
    """When automatic crews release a launch's architect for the wind, the crane queue names the wind."""
    yard = game_model.Game.new_free_game(seed=1)
    succeed(yard.start_yard_assistant())
    for _ in range(12):
        for offer in list(yard.ordered_offers()):
            sign_and_place(yard, offer['id'])
        succeed(yard.advance_day())
        ready = [
            job
            for job in yard.jobs
            if yard._crane_action(job) == 'launch' and job['engineer'] and yard.hull_clearance(job)
        ]
        if ready and yard.weather not in ('storm', 'strong_winds'):
            break
    else:
        raise AssertionError('no launch became ready')
    windy = copy.deepcopy(yard)
    windy.weather, windy.weather_factor = 'strong_winds', game_model.WEATHER_FACTORS['strong_winds']
    windy._dispatch_auto_crew(log=False)
    job = windy._job(ready[0]['id'])
    assert not job['engineer'], 'automatic crews kept the architect on a wind-held launch'
    row = next(row for row in windy.crane_queue(current_shift=True) if row['job_id'] == job['id'])
    assert row['wind_blocked'] and row['reason'] != game_model.localized_text('game.crane_queue.reason.2'), row


def check(game_model):
    check_due_dates(game_model)
    # These scenarios name the shifts after signing (day 7: wind holds the launch), so hulls start at once;
    # check_design_phase_logic.py covers signing into design under the assistant.
    game_model = module_without_design(game_model)
    yard = check_assisted_signing(game_model)
    check_workshop_queue(game_model, yard)
    check_shared_estimate(game_model)
    check_assisted_forecast(game_model)
    check_automatic_launch_messages(game_model)
    check_crane_shift_reason(game_model)
    check_forecast_horizon(game_model)
    check_wind_released_launch(game_model)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    check(load_game(parser.parse_args().game.resolve()))
    print('PASS delivery dates, estimates and staffing follow shared automatic crews')
