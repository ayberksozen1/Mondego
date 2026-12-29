"""Verify shift shutdowns stop project discharges, while standing sources and cleanup continue."""

from pathlib import Path


def check(module):
    fixture = Path(__file__).parent / 'saves' / 'storm_engine.json'
    outcomes = {}
    for case in ('working', 'injury', 'fire'):
        game = module.Game.load(fixture)
        assert game.set_policy('environment', 'reduced')[0]
        job = game.jobs[0]
        assert job['location'] == 'dock' and job['workers'] == 2

        forcing = dict(
            fire_draw=0.0 if case == 'fire' else 0.999999,
            strike_draw=0.999999,
            incident_draw=0.0 if case == 'injury' else 0.999999,
            yard_disruption_draw=0.999999,
        )
        assert game.advance_day(forcing)[0]
        stopped = case != 'working'
        assert (game.shift_recap['jobs'][0]['work_hours'] == 0) == stopped
        assert game.safety_ledger[-1]['incident'] == (case == 'injury')
        assert bool(game.fire_days_remaining()) == (case == 'fire')
        spills = [row for row in game.yard_events if row['kind'] == 'spill' and row['day'] == game.day]
        project_spills = [row['quantity'] for row in spills if row['job_id'] == job['id']]
        runoff = {row['zone']: row['quantity'] for row in spills if not row['job_id']}
        assert project_spills == ([] if stopped else [3.0]), (case, project_spills)
        assert runoff == {'workshop': 3.0, 'berths': 1.0 if stopped else 4.0}, (case, runoff)
        assert (len(set(game.dock_pollution)) == 1) == stopped
        assert (game.air_day['fire'] > 0) == (case == 'fire')
        assert game.to_dict() == module.Game.from_dict(game.to_dict()).to_dict()
        outcomes[case] = game

    work, injury, fire = (outcomes[case] for case in ('working', 'injury', 'fire'))
    for field in ('demand_kwh', 'water_m3'):
        assert 0 < injury.utility_day[field] == fire.utility_day[field] < work.utility_day[field]
    for field in ('energy_kwh', 'water_m3'):
        injured_shift = injury.history[-1]['research_observation'][field]
        assert injured_shift == fire.history[-1]['research_observation'][field] > 0.0
    # A stoppage does not suspend environmental countermeasures.
    assert fire.set_policy('environment', 'restoration')[0]
    assert fire.advance_day(dict(fire_draw=0.999999, incident_draw=0.999999))[0]
    assert fire.fire_days_remaining()
    assert any(e['kind'] == 'cleanup' and e['day'] == fire.day for e in fire.yard_events)

    # Commission a treatment plant through a normal order. A halted shift still
    # runs its pumps and treats the yard's background load of four points.
    treated = module.Game.load(fixture)
    assert treated.buy_green('treatment')[0] and treated.set_policy('environment', 'reduced')[0]
    ready = treated.green['treatment']['ready_day']
    while treated.day < ready:
        draw = 0.0 if treated.day + 1 == ready else 0.999999
        assert treated.advance_day(
            dict(incident_draw=draw, fire_draw=0.999999, strike_draw=0.999999, yard_disruption_draw=0.999999)
        )[0]
    assert treated.safety_ledger[-1]['incident'] and treated.green_operating('treatment')
    assert (
        treated.utility_day['treated_points'],
        treated.utility_day['treatment_opex'],
        treated.utility_day['demand_kwh'],
    ) == (3.0, 65.0, 200.0)
    runoff = [(e['zone'], e['quantity']) for e in treated.yard_events if e['day'] == ready and e['kind'] == 'spill']
    assert dict(runoff) == {'workshop': 0.75, 'berths': 0.25}
