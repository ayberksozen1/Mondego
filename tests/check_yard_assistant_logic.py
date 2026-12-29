"""The yard assistant books routine work, orders what each stage needs and never decides for the player."""

import argparse
import copy
from pathlib import Path

from check_vessel_replay import succeed
from signing import sign_and_place
from verify import TESTS, load_game


def assistant_log(yard):
    return [row['text'] for row in yard.log if row['text'].startswith('Assistant · ')]


def check_defaults(game_model):
    from yard_sim.simulation.yard.assistant import ASSISTANT_MATERIAL_LIMIT, ASSISTANT_TASKS

    yard = game_model.Game.new_free_game(seed=2)
    # The simulation API keeps the assistant off; new Easy and Normal games turn it on in the app.
    assert yard.yard_assistant is None and yard.assistant_actions() == []
    assert not any(yard.assistant_task_enabled(task) for task in ASSISTANT_TASKS)
    assert not yard.set_assistant_task('contracts', True)[0]
    assert not yard.set_assistant_task('checks', 1)[0]
    succeed(yard.start_yard_assistant())
    assert yard.auto_crew_enabled and yard.supply_automation['limit'] == ASSISTANT_MATERIAL_LIMIT
    assert all(yard.assistant_task_enabled(task) for task in ASSISTANT_TASKS)
    succeed(yard.set_assistant_task('materials', False))
    assert yard.supply_automation['limit'] == 0 and not yard.assistant_task_enabled('materials')
    succeed(yard.set_assistant_task('materials', True))
    assert yard.supply_automation['limit'] == ASSISTANT_MATERIAL_LIMIT

    # The state survives a save and a malformed state is refused.
    data = yard.to_dict()
    restored = game_model.Game.from_dict(copy.deepcopy(data))
    assert restored.yard_assistant == yard.yard_assistant
    for broken in (
        dict(checks=True),
        dict(yard.yard_assistant, checks='yes'),
        dict(yard.yard_assistant, last_day=yard.day + 1),
    ):
        try:
            game_model.Game.from_dict(dict(copy.deepcopy(data), yard_assistant=broken))
        except ValueError:
            continue
        raise AssertionError(f'a malformed assistant state was accepted: {broken}')


def check_first_delivery(game_model):
    """The guided first contract needs only the signature and the handover."""
    yard = game_model.Game.new_free_game(seed=2)
    succeed(yard.start_yard_assistant())
    offer_id = yard.first_delivery_step()['identity']
    succeed(sign_and_place(yard, offer_id))

    def refuse(job_id):
        raise AssertionError("interim inspections are optional and stay the player's choice")

    yard.request_intermediate_inspection = refuse
    for _ in range(16):
        job = yard._job(offer_id)
        if job['status'] == 'ready' and not yard.handover_blocker(job):
            succeed(yard.deliver_job(offer_id))
            break
        succeed(yard.advance_day())
    assert any(row['id'] == offer_id for row in yard.completed), yard.project_blocker(yard._job(offer_id))
    assert yard.day <= 12, yard.day
    entries = assistant_log(yard)
    assert any('hull inspection' in text for text in entries), entries
    assert any('acceptance test' in text for text in entries), entries
    assert all(len(text) <= 300 for text in yard.assistant_actions())


def check_stage_orders(game_model):
    """A stage short of stock names its materials, and the assistant orders them."""
    from yard_sim.simulation.yard.assistant import ASSISTANT_MATERIAL_LIMIT

    yard = game_model.Game.new_free_game(seed=1)
    succeed(yard.start_yard_assistant())
    offer = next(row for row in yard.offers if row['type'] == 'steel_workboat')

    # With material orders left to the player, automatic crews wait for the steel,
    # so the card names the missing material and must not ask for an architect.
    manual = copy.deepcopy(yard)
    succeed(manual.set_assistant_task('materials', False))
    succeed(sign_and_place(manual, offer['id']))
    job = manual._job(offer['id'])
    assert manual.stage_needs(job) and not job['engineer']
    assert manual.project_blocker(job)['kind'] == 'materials', manual.project_blocker(job)
    alert = next(row for row in manual.today_actions(limit=20) if row['job_id'] == job['id'])
    assert alert['kind'] == 'materials' and alert['critical'], alert

    # Without the cash reserve the assistant leaves the order to the player.
    succeed(manual.set_assistant_task('materials', True))
    reserve = manual._assistant_reserve()
    manual.cash, cash = reserve + 100, manual.cash
    assert manual._run_yard_assistant(closing=False) == []
    assert manual.project_blocker(job)['kind'] == 'materials'
    manual.cash = cash
    assert manual._run_yard_assistant(closing=False)
    assert manual.project_blocker(job)['kind'] == 'shipment', manual.project_blocker(job)

    # With the assistant's orders on, signing orders the steel at once.
    succeed(sign_and_place(yard, offer['id']))
    job = yard._job(offer['id'])
    assert yard.stage_needs(job) and not job['engineer'] and yard.stage_supply(job)[0] == {}
    assert yard.project_blocker(job)['kind'] == 'shipment', yard.project_blocker(job)
    assert any(text.startswith('Assistant · Ordered materials') for text in assistant_log(yard))

    # Once the steel is in, the stage waits for a specialist the yard does not employ.
    for _ in range(6):
        succeed(yard.advance_day())
        job = yard._job(offer['id'])
        if not yard.stage_needs(job):
            break
    blocker = yard.project_blocker(job)
    assert blocker['kind'] == 'project_specialist' and not job['engineer'], blocker
    alert = next(row for row in yard.today_actions(limit=20) if row['job_id'] == job['id'])
    assert alert['kind'] == 'project_specialist', alert
    for role, count in yard._missing_project_specialists(job).items():
        for _ in range(count):
            succeed(yard.hire_project_specialist(role, job['id']))

    engine_price = yard.supplier_quote('engine_heavy', 1)['unit_price']
    assert engine_price > ASSISTANT_MATERIAL_LIMIT, engine_price  # The daily top-up cannot buy it.
    engine_ordered = False
    for _ in range(60):
        succeed(yard.advance_day())
        job = yard._job(offer['id'])
        for role, count in yard.project_staffing(job)['missing'].items():
            for _ in range(count):
                if yard.free_project_specialists(role):
                    succeed(yard.assign_project_specialist(job['id'], role))
                else:
                    succeed(yard.hire_project_specialist(role, job['id']))
        if job is None or job['status'] != 'active':
            break
        if 'engine_heavy' in yard._unissued_stage_materials(job):
            # The assistant orders the whole stage, the engine included, on the day it is needed.
            assert 'engine_heavy' not in yard.stage_supply(job)[0], yard.stage_supply(job)
            engine_ordered = True
            break
    assert engine_ordered, yard.project_blocker(job)
    assert any(text.startswith('Assistant · Ordered materials') for text in assistant_log(yard))


def check_today_ranking(game_model):
    """A project waiting on the player outranks a slow meter warning."""
    yard = game_model.Game.new_free_game(seed=1)
    offer = next(row for row in yard.offers if row['type'] == 'service')
    succeed(sign_and_place(yard, offer['id']))
    yard.safety_baseline -= 40
    actions = yard.today_actions(limit=20)
    kinds = [row['kind'] for row in actions]
    assert 'engineer' in kinds and 'safety' in kinds, kinds
    assert kinds.index('engineer') < kinds.index('safety'), kinds
    assert actions[kinds.index('engineer')]['critical']


def check_drawing_review(game_model):
    """A new build with a production drawing starts under the assistant: automatic crews staff the architect for the
    review although the materials, which cannot be ordered before it, are missing."""
    from yard_sim.catalogs.facilities import _minimum_yard_capacity

    kind = 'crew_cat_18'
    yard = game_model.Game.new_free_game('normal', seed=7, mode='developer')
    succeed(yard.start_yard_assistant())
    for key in yard.yard_capacity_levels:
        for _ in range(_minimum_yard_capacity(kind, key)):
            succeed(yard.buy_yard_capacity(key))
            while yard._facility_order('capacity', key):
                yard.advance_day()
    yard.offers.clear()
    assert yard._new_offer(kind)
    identity = yard.offers[0]['id']
    succeed(sign_and_place(yard, identity))
    job = yard._job(identity)
    for role in yard.project_staffing(job).get('missing') or {}:
        succeed(yard.hire_project_specialist(role, identity))
    assert yard.drawing_blocker(job) and yard.stage_needs(job) and yard.crew_automation_active()
    for _ in range(12):
        yard.advance_day()
    assert not yard.drawing_blocker(job), yard.project_blocker(job)
    assert job['stage'] > 0 or job['progress'] > 0 or yard.shipments, yard.project_blocker(job)
    assert any('drawing' in text.lower() for text in assistant_log(yard)), assistant_log(yard)


def check(game_model):
    check_defaults(game_model)
    check_first_delivery(game_model)
    check_stage_orders(game_model)
    check_today_ranking(game_model)
    check_drawing_review(game_model)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    check(load_game(parser.parse_args().game.resolve()))
    print('PASS the assistant books routine work, orders stage materials and leaves decisions to the player')
