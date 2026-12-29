"""Replay a crew plan scoped to one project while the other keeps its hand-assigned roster and uses leave cover."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from signing import module_without_design, sign_and_place


def _succeed(action):
    ok, message = action
    assert ok, message


def _setup(module):
    game = module.Game.new_free_game('normal', 42)
    offers = {offer['type']: offer['id'] for offer in game.offers}
    canoe, pedal = offers['canoe_3'], offers['pedalo_4']
    _succeed(sign_and_place(game, canoe))
    _succeed(sign_and_place(game, pedal))
    _succeed(game.hire_engineer())
    _succeed(game.assign_engineer(canoe))
    _succeed(game.assign_specialist(canoe, 'laminate', 1))
    _succeed(game.plan_leave('laminate'))
    _succeed(game.set_backup('laminate', True))
    return game, canoe, pedal


def _replay(module, path, canoe, pedal):
    saved = json.loads(path.read_text(encoding='utf-8'))
    old = next(job for job in saved['jobs'] if job['id'] == canoe)
    game = module.Game.load(path)
    before = game.to_dict()
    assert before == saved
    plan = game.prepare_next_shift(skip_crew=(canoe,))
    assert game.to_dict() == before and plan['enabled']
    rows = {row['id']: row for row in plan['rows']}
    assert not rows[canoe]['crew_selected'] and not rows[canoe]['crew_changes']
    assert rows[pedal]['crew_selected'] and rows[pedal]['crew_changes']
    _succeed(game.approve_next_shift(plan['revision'], skip_crew=(canoe,)))
    assert game.day == 1 and game.next_shift_crew == dict(day=2, projects=[pedal])
    game.save(path)
    game = module.Game.load(path)
    booked = game.to_dict()
    roster = game.auto_crew_preview()
    assert game.to_dict() == booked
    _succeed(game.advance_day())
    assert game.day == 2 and 'next_shift_crew' not in game.to_dict()
    jobs = {j['id']: j for j in game.jobs}
    unchecked = jobs[canoe]
    for key in ('crew', 'workers', 'engineer', 'crew_dispatch_state'):
        assert (key in unchecked, unchecked.get(key)) == (key in old, old.get(key)), key
    assert game.present_crew(unchecked)['laminate'] == 1
    game.save(path)
    assert module.Game.load(path).to_dict() == game.to_dict()
    return dict(
        day=game.day,
        scoped_projects=booked['next_shift_crew']['projects'],
        forecast=[dict(id=r['job_id'], workers=r['workers'], engineer=r['engineer']) for r in roster['rows']],
        selected_crew=jobs[pedal]['crew'],
        leave=game.absences,
        unchecked_present=game.present_crew(unchecked),
        crew_changes=game.shift_recap['crew_changes'],
        production=[dict(id=r['id'], work_hours=r['work_hours'], reason=r['reason']) for r in game.shift_recap['jobs']],
    )


def check(module, save_path=None):
    # The scenario is timed from the signing day, so its hulls start on their berths at once.
    module = module_without_design(module)
    game, canoe, pedal = _setup(module)
    data = game.to_dict()
    # A project saved without a dispatch record carries its hand-made assignments in the roster alone.
    unchecked = next(job for job in data['jobs'] if job['id'] == canoe)
    del unchecked['crew_dispatch_state']
    with TemporaryDirectory(prefix='mondego-roster-') as directory:
        path = Path(directory) / 'yard.json'
        path.write_text(json.dumps(data), encoding='utf-8')
        return _replay(module, path, canoe, pedal)
