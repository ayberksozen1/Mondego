"""Play two first contracts and follow the guide when the later vessel is ready."""

from pathlib import Path
from tempfile import TemporaryDirectory

from signing import sign_and_place


def _succeed(action):
    ok, message = action
    assert ok, message


def check(module, save_path=None):
    yard = module.Game.new_free_game(seed=42)
    opening = {offer['type']: offer['id'] for offer in yard.offers}
    skiff, canoe = opening['fishing_skiff'], opening['canoe_3']
    _succeed(sign_and_place(yard, skiff))
    _succeed(sign_and_place(yard, canoe))
    _succeed(yard.assign_engineer(canoe))
    _succeed(yard.assign_workers(canoe, 5))
    step = yard.first_delivery_step()
    assert (step['kind'], step['identity']) == ('engineer', skiff)
    _succeed(yard.advance_day())
    _succeed(yard.advance_day())
    _succeed(yard.inspect_hull(canoe))
    _succeed(yard.advance_day())
    _succeed(yard.advance_day())
    _succeed(yard.paid_survey(canoe))
    _succeed(yard.advance_day())

    job = yard._job(canoe)
    assert not yard.handover_blocker(job)
    _succeed(yard.set_priority(skiff))
    with TemporaryDirectory(prefix='mondego-first-handover-') as directory:
        path = Path(directory) / 'yard.json'
        yard.save(path)
        restored = module.Game.load(path)
        for campaign in (yard, restored):
            step = campaign.first_delivery_step()
            assert (step['kind'], step['identity']) == ('deliver', canoe), step
            assert campaign.priority_id == skiff, 'Handover advice changed the production priority'
            _succeed(campaign.deliver_job(step['identity']))
            completed = campaign.first_delivery_step()
            assert (completed['kind'], completed['identity']) == ('complete', canoe)
        assert yard.to_dict() == restored.to_dict()
    delivered = yard.completed[0]
    return dict(
        day=yard.day,
        delivered=delivered['type'],
        invoice=delivered['billing']['final']['amount'],
        still_building=[job['type'] for job in yard.jobs],
    )
