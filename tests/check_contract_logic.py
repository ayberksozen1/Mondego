"""Agree on a first launch across the two public calendars, maintenance and the live shift."""

from unittest.mock import patch

from signing import sign_and_place


def _succeed(action):
    ok, message = action
    assert ok, message


def _launch_slot(yard, day, job_id, *, recorded):
    state = yard.to_dict()
    row = next(item for item in yard.yard_calendar(yard.day) if item['day'] == day)
    (project,) = dict(yard.shared_project_calendar(yard.day))[day]
    assert project['id'] == job_id and project['location'] == 'dock'
    assert (project['bay'], job_id, project['name']) in row['docks'], (day, row['docks'], project)
    lifts = [item for item in row['crane'] if item['job_id'] == job_id and item['action'] == 'launch']
    assert len(lifts) == 1, (day, lifts, project)
    lift = lifts[0]
    assert bool(lift.get('actual')) == recorded
    slot = (lift['crane'], lift['start_hour'], lift['end_hour'])
    assert project['crane'] == (slot,)
    assert state == yard.to_dict(), 'Reading a calendar changed the live campaign'
    return slot


def _check_audit_projection(yard, job_id):
    _succeed(yard.hire_admin('quality_controller'))
    _succeed(yard.schedule_quality_audit(job_id))
    due = yard.quality_audit_status(yard.jobs[0])['due']
    row = next(item for item in yard.yard_calendar(yard.day) if item['day'] == due)
    assert any(item['id'] == job_id and item['kind'] == 'phase_audit' for item in row['quality_checks'])
    # Shared-resource rows intentionally omit inspection details. Observe the same
    # read-only forecast copy to verify that the booked check still took place.
    shared_resources = type(yard)._shared_schedule_resources
    projected = {}

    def record_audit(plan):
        projected[plan.day] = plan.quality_audit_status(plan.jobs[0])['state']
        return shared_resources(plan)

    with patch.object(type(yard), '_shared_schedule_resources', record_audit):
        yard.shared_project_calendar(yard.day)
    assert yard.quality_audit_status(yard.jobs[0])['state'] == 'pending'
    _succeed(yard.advance_day())
    actual = yard.quality_audit_status(yard.jobs[0])['state']
    assert yard.day == due and actual in ('clear', 'defect') and projected[due] == actual


def _advance_with_fixed_date(yard, offer):
    """Advance a day while holding the offer's delivery date fixed, as a public tender does.

    An ordinary offer quotes its delivery time from signing, so it slides one day per day."""
    due = offer['due']
    _succeed(yard.advance_day())
    assert offer['due'] == due + 1
    offer['due'] = due


def _check_rush_readiness(module):
    yard = module.Game.new_free_game(seed=42)
    # A pedal boat's two design days leave one day of slack on the rush terms.
    offer = next(offer for offer in yard.offers if offer['type'] == 'pedalo_4')
    offer_id = offer['id']
    rush = yard.offer_readiness(offer_id, mode='rush')
    assert rush['slack'] == 1 and rush['readiness_risk'] != 'blocked'
    for _ in range(2):
        _advance_with_fixed_date(yard, offer)
    state = yard.to_dict()
    rush = yard.offer_readiness(offer_id, mode='rush')
    available = {choice['mode']: choice['available'] for choice in yard.offer_choices(offer_id)}
    assert available == {'standard': True, 'rush': False, 'extended': True}
    ok, refusal = sign_and_place(yard, offer_id, mode='rush')
    assert not ok and rush['slack'] == -1 and rush['readiness_risk'] == 'blocked'
    assert rush['warnings'] == [refusal] and yard.to_dict() == state
    for _ in range(3):
        _advance_with_fixed_date(yard, offer)
    for mode, risk in (('standard', 'late'), ('extended', 'ready')):
        restored = module.Game.from_dict(yard.to_dict())
        assert restored.offer_readiness(offer_id, mode=mode)['readiness_risk'] == risk
        _succeed(sign_and_place(restored, offer_id, mode=mode))
        assert module.Game.from_dict(restored.to_dict()).jobs[0]['id'] == offer_id


def _check_final_shift_series(module):
    yard = module.Game.new_free_game(seed=42, mode='timed', objective='cash')
    yard.timed_session['deadline'] = yard.day + 1
    yard = module.Game.from_dict(yard.to_dict())
    offer = next(offer for offer in yard.offers if offer['type'] == 'canoe_3')
    assert yard.can_request_series(offer, 3)
    _succeed(yard.advance_day())
    assert yard.day == yard.last_playable_day and not yard.session_finished
    state = yard.to_dict()
    for count in (2, 3):
        assert not yard.can_request_series(offer, count)
        assert yard.request_series(offer['id'], count) == (False, yard.contract_signing_blocker())
    assert yard.to_dict() == state


def _check_offer_lead_times(module):
    """A waiting offer's due day moves on by a day per shift; an offer that appeared this shift does not."""
    yard = module.Game.new_free_game('normal', seed=7)
    waiting = yard.offers[0]
    before = waiting['due']
    fresh = dict(waiting, id=10**6, offered_day=yard.day + 1)
    quoted = fresh['due']
    yard.day += 1
    yard.offers.append(fresh)
    yard._keep_offer_lead_times()
    assert waiting['due'] == before + 1, 'A waiting offer lost its quoted delivery time'
    assert fresh['due'] == quoted, 'An offer that appeared this shift gained a day of delivery time'


def check(module):
    _check_rush_readiness(module)
    _check_final_shift_series(module)
    _check_offer_lead_times(module)
    slots = []
    for with_service in (False, True):
        yard = module.Game.new_free_game(seed=42)
        job_id = next(offer['id'] for offer in yard.offers if offer['type'] == 'canoe_3')
        _succeed(sign_and_place(yard, job_id))
        _succeed(yard.assign_engineer(job_id))
        _succeed(yard.assign_workers(job_id, 5))
        _succeed(yard.advance_day())
        _succeed(yard.advance_day())
        assert not any(row['crane'] for row in yard.yard_calendar(yard.day)), 'Unbooked inspection cleared a launch'
        _succeed(yard.inspect_hull(job_id))
        launch_day = yard.day + 2
        if with_service:
            state = yard.to_dict()
            changes = yard.maintenance_schedule_impact(launch_day)
            assert state == yard.to_dict(), 'Comparing maintenance dates changed the live campaign'
            assert len(changes) == 1 and changes[0]['job_id'] == job_id
            assert changes[0]['before'] == (launch_day, 8, 9)
            assert changes[0]['after'] == (launch_day, 10, 11)
            _succeed(yard.plan_maintenance(launch_day))
        forecast = _launch_slot(yard, launch_day, job_id, recorded=False)
        _succeed(yard.advance_day())
        _succeed(yard.advance_day())
        actual = _launch_slot(yard, launch_day, job_id, recorded=True)
        assert forecast == actual == ((1, 10, 11) if with_service else (1, 8, 9))
        slots.append(actual)
        if not with_service:
            _check_audit_projection(yard, job_id)
    return dict(launch_day=launch_day, crane_slots=slots)
