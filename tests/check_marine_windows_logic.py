"""The launch and sea-trial window planner and the marine record agree with the game's own rules.

The planner may only report what the rules that hold a launch, a float-out or a sea trial would
decide on each day: the crane's weather hold, the tide slot for the lift in the day's shift, and
the trial's sailing window. It is a view, so looking at it must not change the campaign.
"""

from pathlib import Path

from signing import place_designs
from yard_sim.catalogs.scheduling import CRANE_SHIFT_START, MARINE_PLAN_DAYS

SAVES = Path(__file__).resolve().parent / 'saves'


def _open_hours(game, job, day, hours, depth):
    """Release hours that leave the lift time to finish within the shift, by the clearance alone."""
    closing = CRANE_SHIFT_START + game.crane_shift_hours(day)
    return [
        hour
        for hour in range(CRANE_SHIFT_START + hours, closing + 1)
        if game.tide_clearance(job, day, hour, channel_depth=depth) >= 0
    ]


def _check_plan(game, plan):
    job = next(row for row in game.jobs if row['id'] == plan['job_id'])
    # The plan starts with the next shift: the shift of game.day has already been worked.
    assert [row['day'] for row in plan['rows']] == list(range(game.day + 1, game.day + 1 + MARINE_PLAN_DAYS))
    assert plan['rows'][0]['weather'] == game.weather_forecast()
    for row in plan['rows']:
        day, forecast = row['day'], True
        assert row['forecast'] is True
        assert row['weather'] == game._forecast_weather_on(day)[0]
        launch = row['launch']
        if plan['departure'] is None:
            assert launch is None
        elif row['weather'] in ('storm', 'strong_winds'):
            assert launch == dict(state=row['weather']), (day, launch)
        elif plan['lift_hours'] > game.crane_shift_hours(day):
            assert launch == dict(state='shift')
        else:
            hours = _open_hours(game, job, day, plan['lift_hours'], plan['depth'])
            if not hours:
                assert launch == dict(state='tide'), (day, launch)
            else:
                assert launch['state'] == 'open' and launch['end'] - launch['start'] == plan['lift_hours']
                assert launch['start'] >= CRANE_SHIFT_START and launch['end'] in range(hours[0], hours[-1] + 1)
        if plan['trial']:
            hour, reason = game._trial_sailing_window(job, day, forecast=forecast)
            assert row['trial'] == (
                dict(state='open', hour=hour) if hour is not None else dict(state=reason, hour=None)
            ), (day, row['trial'])
        else:
            assert row['trial'] is None


def _tide_closures(game):
    """A hull that nearly fills its berth finds days with no water; the planner must say so."""
    job = game.jobs[0]
    draught = game.marine_window_plan(job['id'])['draught']
    states = []
    for day in range(game.day, game.day + 60):
        window = game._marine_launch_window(job, day, 'clear', 8, draught)
        hours = _open_hours(game, job, day, 8, draught)
        assert (window['state'] == 'tide') == (not hours), (day, window, hours)
        states.append(window['state'])
    assert 'tide' in states and 'open' in states, states


def _check_record(game):
    record = game.marine_record()
    # The shifts worked so far are those of days 2 to game.day; day 1 is for decisions.
    worked = range(2, game.day + 1)
    weathers = [game._marine_air_state(day, False) for day in worked]
    assert record['days'] == game.day - 1 == len(weathers) == game.planning_totals['days']
    assert weathers[-1] == game.weather
    assert record['storm'] == weathers.count('storm')
    assert record['strong_winds'] == weathers.count('strong_winds')
    assert record['trial_blocked'] == sum(bool(game.sea_trial_weather_block(day)) for day in worked)
    assert record['crane_wind_job_days'] == game.planning_totals['crane_wind_wait_job_days']


def _check_hold_notice(module):
    """A launch that only the forecast or the tide holds appears under Today, with a link to the planner."""
    seen = set()
    for seed in (1, 12):
        game = module.Game.new_free_game('normal', seed=seed)
        game.start_yard_assistant()
        for _ in range(150):
            # Contracts in design and procurement count towards the two the yard keeps.
            if len(game.jobs) + len(game.design_queue) < 2 and game.offers:
                game.accept_offer(game.offers[0]['id'])
            for job in list(game.jobs):
                if game.spec_can_deliver(job):
                    game.deliver_job(job['id'])
            queue = {row['job_id']: row for row in game.crane_queue() if row['action'] == 'launch'}
            notices = {row['job_id']: row for row in game.today_actions(limit=None) if row['kind'] == 'marine_hold'}
            assert set(notices) <= set(queue), 'A notice for a project that has no launch in the crane queue'
            for job_id, row in queue.items():
                plan = game.marine_window_plan(job_id)
                state = plan['rows'][0]['launch']['state']
                if job_id in notices:
                    notice = notices[job_id]
                    assert state in ('storm', 'strong_winds', 'tide'), (seed, game.day, state)
                    assert not row['ready'] and not notice['critical']
                    assert (notice['tab'], notice['section']) == ('calendar', 10)
                    seen.add('tide' if state == 'tide' else 'weather')
                elif row['ready']:
                    assert state == 'open', (seed, game.day, state)
            if not game.advance_day()[0]:
                break
    assert 'weather' in seen, 'No launch was held by the forecast in the two campaigns'


def check(module):
    _check_hold_notice(module)
    game = module.Game.new_free_game('normal', seed=7)
    game.start_yard_assistant()
    for offer in list(game.offers)[:2]:
        ok, message = game.accept_offer(offer['id'])
        assert ok, message
    place_designs(game)
    projects = game.marine_plan_projects()
    assert [row['id'] for row in projects] == [row['id'] for row in game.jobs]
    for project in projects:
        plan = game.marine_window_plan(project['id'])
        assert plan['departure'] == 'launch' and plan['depth'] == game.yard_capacity('dock')['draft']
        _check_plan(game, plan)
    _tide_closures(game)

    # A view: looking at the planner and the record changes nothing, now or later.
    twin = module.Game.from_dict(game.to_dict())
    for _ in range(30):
        before = game.to_dict()
        game.marine_window_plan()
        game.marine_record()
        assert game.to_dict() == before, f'The planner changed the campaign on day {game.day}'
        game.advance_day()
        twin.advance_day()
    assert game.to_dict() == twin.to_dict()
    _check_record(game)
    for project in game.marine_plan_projects():
        _check_plan(game, game.marine_window_plan(project['id']))

    # A finished superyacht waiting in the dry dock floats out through the deeper channel.
    drydock = module.Game.load(SAVES / 'drydock.json')
    plan = drydock.marine_window_plan()
    assert plan['departure'] == 'float_out' and plan['depth'] == 3.55 and plan['lift_hours'] == 3
    _check_plan(drydock, plan)
    _check_record(drydock)

    # With nothing ahead, the planner says so.
    empty = module.Game.new_free_game('normal', seed=7)
    assert empty.marine_plan_projects() == [] and empty.marine_window_plan()['job_id'] is None
