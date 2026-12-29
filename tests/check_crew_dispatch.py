"""Replay a one-shift crew booking with a protected crew and two yard closures."""

from pathlib import Path
from tempfile import TemporaryDirectory

from signing import module_without_design, sign_and_place


def _succeed(action):
    ok, message = action
    assert ok, message


def _rosters(game):
    return [
        dict(
            id=job['id'],
            workers=job['workers'],
            engineer=job['engineer'],
            trades={role: n for role, n in job['crew'].items() if n},
        )
        for job in game.jobs
    ]


def _preview(game):
    before = game.to_dict()
    projects = [job['id'] for job in game.jobs]
    plan = game.prepare_next_shift(skip_orders=projects)
    assert game.to_dict() == before, 'Crew recommendation changed the live yard'
    return plan


def _book(game):
    plan = _preview(game)
    projects = [job['id'] for job in game.jobs]
    assert plan['enabled'] and plan['crew_jobs'] == 1 and plan['lots'] == 0
    before = _rosters(game)
    _succeed(game.approve_next_shift(plan['revision'], skip_orders=projects))
    assert game.next_shift_crew == dict(day=game.day + 1, projects=sorted(projects))
    assert _rosters(game) == before
    return plan


def _reopen(module, game, path):
    game.save(path)
    restored = module.Game.load(path)
    assert restored.to_dict() == game.to_dict(), 'Crew state changed on reload'
    return restored


def _closed_shift(game, event):
    roster = _rosters(game)
    _succeed(game.advance_day({event + '_draw': 0}))
    assert game.fire_days_remaining() if event == 'fire' else game.strike
    assert 'next_shift_crew' not in vars(game) and game.shift_recap['crew_changes'] == 0
    assert _rosters(game) == roster
    present = sum(sum(game.present_crew(job).values()) for job in game.jobs)
    assert game.safety_ledger[-1]['lost_hours'] == present * game.crane_shift_hours()
    assert all(row['reason'] == 'halt' and row['work_hours'] == 0 for row in game.shift_recap['jobs'])
    message = 'The approved crew plan could not run because the yard was closed.'
    assert sum(row['day'] == game.day and row['text'] == message for row in game.log) == 1
    return dict(
        day=game.day,
        crew_changes=game.shift_recap['crew_changes'],
        lost_hours=game.safety_ledger[-1]['lost_hours'],
        cash=game.cash,
        fire_days=game.fire_days_remaining(),
        strike=game.strike,
    )


def _check_roster_changes_at_constant_headcount(module):
    game = module.Game.new_free_game('normal', 42)
    offers = {offer['type']: offer['id'] for offer in game.offers}
    canoe, skiff = offers['canoe_3'], offers['fishing_skiff']
    for ident in (canoe, skiff):
        _succeed(sign_and_place(game, ident))
    _succeed(game.hire_engineer())
    for ident in (canoe, skiff):
        _succeed(game.assign_engineer(ident))
    _succeed(game.assign_specialist(canoe, 'mechanical', 2))
    _succeed(game.assign_specialist(skiff, 'carpentry', 1))
    _succeed(game.enable_project_auto_crew(canoe))
    options = dict(skip_crew=(skiff,), skip_orders=(canoe, skiff))
    plan = game.prepare_next_shift(**options)
    row = next(r for r in plan['rows'] if r['id'] == canoe)
    assert row['workers_before'] == row['workers_after'] == 2
    assert dict(row['crew_changes']) == {'Mechanical': -2, 'Composites': 2}
    _succeed(game.approve_next_shift(plan['revision'], **options))
    game = module.Game.from_dict(game.to_dict())
    _succeed(game.advance_day())
    assert game.shift_recap['crew_changes'] == plan['crew_jobs'] == 1
    assert game._job(canoe)['crew']['laminate'] == 2 and game._job(skiff)['crew']['carpentry'] == 1
    _succeed(game.advance_day())
    assert game.shift_recap['crew_changes'] == 0

    game = module.Game.new_free_game('normal', 42)
    workboat = next(offer['id'] for offer in game.offers if offer['type'] == 'steel_workboat')
    _succeed(sign_and_place(game, workboat))
    _succeed(game.assign_engineer(workboat))
    _succeed(game.assign_workers(workboat, 2))
    _succeed(game.hire_project_specialist('industrial_design'))
    _succeed(game.buy_stage_materials(workboat))
    _succeed(game.advance_day())
    plan = game.prepare_next_shift(skip_orders=(workboat,))
    assert plan['rows'][0]['crew_changes'] == (('Industrial designer', 1),)
    _succeed(game.approve_next_shift(plan['revision'], skip_orders=(workboat,)))
    _succeed(game.advance_day())
    assert game._job(workboat)['specialty_staff']['assigned'] == {'industrial_design': 1}
    assert game.shift_recap['crew_changes'] == plan['crew_jobs'] == 1


def check(module, save_path=None):
    # The scenario is timed from the signing day, so its hulls start on their berths at once.
    module = module_without_design(module)
    _check_roster_changes_at_constant_headcount(module)
    game = module.Game.new_free_game(difficulty='normal', seed=42)
    assert not game.crew_automation_active()
    service, skiff = [next(o['id'] for o in game.offers if o['type'] == kind) for kind in ('service', 'fishing_skiff')]
    _succeed(sign_and_place(game, service))
    _succeed(sign_and_place(game, skiff))
    _succeed(game.hire_engineer())
    _succeed(game.assign_engineer(skiff))
    _succeed(game.assign_specialist(skiff, 'laminate', 1))
    manual = _rosters(game)[1]
    plan = _book(game)
    service_row, skiff_row = plan['rows']
    assert service_row['id'] == service and skiff_row['id'] == skiff
    assert service_row['crew_changes'] and not skiff_row['crew_changes']
    booking = game.next_shift_crew.copy()

    with TemporaryDirectory(prefix='mondego-crew-') as directory:
        campaign = Path(directory) / 'campaign.json'
        game = _reopen(module, game, campaign)
        before = game.to_dict()
        preview = game.auto_crew_preview()
        assert game.to_dict() == before, 'Booked roster forecast changed the live yard'
        assert preview['day'] == booking['day'] and preview['rows'][1]['crew_manual']
        fire = _closed_shift(module.Game.load(campaign), 'fire')
        _succeed(game.advance_day())
        assert game.day == booking['day'] and 'next_shift_crew' not in vars(game)
        worked = _rosters(game)
        assert worked[1] == manual and game.shift_recap['crew_changes'] == 1
        for row, roster in zip(preview['rows'], worked):
            assert (row['job_id'], row['workers'], row['engineer']) == (
                roster['id'],
                roster['workers'],
                roster['engineer'],
            )
        first_shift = dict(
            day=game.day,
            rosters=worked,
            crew_changes=game.shift_recap['crew_changes'],
            work_hours=[row['work_hours'] for row in game.shift_recap['jobs']],
            wages=[job['costs']['wages'] for job in game.jobs],
            cash=game.cash,
        )

        game = _reopen(module, game, campaign)
        _succeed(game.hire('hull'))
        # The planner can place the new hire, but the previous booking has expired.
        proposed = _preview(game)['rows'][0]['workers_after']
        assert proposed == worked[0]['workers'] + 1
        _succeed(game.advance_day())
        assert _rosters(game) == worked and game.shift_recap['crew_changes'] == 0
        following = dict(
            day=game.day,
            proposed_workers=proposed,
            assigned_workers=game.jobs[0]['workers'],
            free_workers=game.free_workers(),
            crew_changes=game.shift_recap['crew_changes'],
        )

        # Start again at the end of day two and build strike eligibility through ordinary shifts.
        game = module.Game.load(campaign)
        _succeed(game.set_policy('safety', 'reduced'))
        _succeed(game.set_shift('intensive'))
        # Each full-shift injury leaves only the baseline €26.40 electricity and €5.75 water bills.
        for _ in range(4):
            _succeed(game.advance_day(dict(incident_draw=0, fire_draw=0.999999, strike_draw=0.999999)))
            assert game.safety_ledger[-1]['incident']
            assert (game.utility_day['energy_cost'], game.utility_day['water_cost']) == (26.40, 5.75)
        assert game.strike_risk() > 0
        _succeed(game.hire('hull'))
        _book(game)
        strike = _closed_shift(game, 'strike')

    return dict(
        seed=game.seed,
        difficulty=game.difficulty,
        booking=booking,
        recommended_changes=[list(change) for change in service_row['crew_changes']],
        first_shift=first_shift,
        following=following,
        fire=fire,
        strike=strike,
    )
