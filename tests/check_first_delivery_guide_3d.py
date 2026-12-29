"""Drive the first-delivery guide through design, staffing, a failed hull check and a booked launch."""

import argparse
from pathlib import Path
from unittest.mock import PropertyMock, patch

from direct.gui import DirectGuiGlobals as DGG
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import loadPrcFileData

from check_menu_session_3d import MenuSession
from signing import sign_and_place
from verify import TESTS, load_game


def click_caption(session, prefix):
    # Some project menus repeat the same action in their overview and details.
    choices = [
        widget
        for widget in session.hud.widgets
        if widget['state'] == DGG.NORMAL and str(widget.getPythonTag('replay-label')).startswith(prefix)
    ]
    assert choices, (prefix, session.hud.tab)
    messenger.send(DGG.B1CLICK + choices[0].guiId, [None])


def check_hull_booking(session, step, job):
    hud, g = session.hud, session.app.game
    guide = hud.yard_menu
    caption, book = guide.guide_step_action(step)
    cost_field = 'repair_cost' if step['kind'] == 'hull_repair' else 'inspection_cost'
    fee = g.hull_status(job)[cost_field]
    cash, day = g.cash, g.day
    assert guide.format_euros(fee) in caption
    click_caption(session, 'Open hull inspection')
    assert hud.tab == 'production' and g.cash == cash
    click_caption(session, '‹ Back to guide')
    # A click queued against yesterday's session, another fee, or unavailable
    # cash must never authorize the booking the player originally saw.
    different_quote = dict(g._hull_profile(job), **{cost_field: fee + 10})
    with patch.object(g, '_hull_profile', return_value=different_quote):
        book()
        assert g.cash == cash and g.first_delivery_step()['kind'] == step['kind']
    with patch.object(g, 'cash', 0):
        book()
        assert g.first_delivery_step()['kind'] == step['kind'] and g.cash == 0
    click_caption(session, caption)
    book()
    assert hud.tab == 'guide' and (g.cash, g.day) == (cash - fee, day)
    assert g.first_delivery_step()['kind'] == 'hull_wait'


def check_booked_engine(session, module):
    app, hud = session.app, session.hud
    yard = module.Game.load(TESTS / 'saves' / 'storm_engine.json')
    app._install_session(yard, (), '')
    hud.open('guide', automatic_load=True)
    click_caption(session, 'Resume guide')
    guide = hud.yard_menu
    (job,) = yard.jobs
    step = yard.first_delivery_step()
    assert step['kind'] == 'engine' and not job['engine_installed']
    assert step['detail'] in yard.first_delivery_context(step)['status']
    day = yard.day
    caption, next_shift = guide.guide_step_action(step)
    assert caption == f'Advance to day {day + 1}'
    click_caption(session, 'Crane plan')
    assert hud.tab == 'operations' and guide.crane_priority_pick == job['id']
    click_caption(session, '‹ Back to guide')
    with patch.object(type(yard), 'last_playable_day', new_callable=PropertyMock, return_value=day):
        next_shift()
        assert yard.day == day
    # A new storm forecast withdraws the booking. An old advance click must
    # leave the day intact; the current button opens the reason in the plan.
    with patch.object(yard, 'seed', 25618):
        blocked = yard.first_delivery_step()
        assert blocked['kind'] == 'crane_wait' and 'storm' in blocked['detail'].lower()
        next_shift()
        assert yard.day == day and not job['engine_installed']
        hud.refresh()
        click_caption(session, guide.guide_step_action(blocked)[0])
        assert hud.tab == 'operations' and guide.crane_priority_pick == job['id']
        click_caption(session, '‹ Back to guide')
    hud.refresh()
    click_caption(session, caption)
    next_shift()
    assert job['engine_installed'] and yard.day == day + 1


def check(module):
    session = MenuSession()
    session.module = module
    session.setUp()
    try:
        g = module.Game.new_free_game('normal', 2)
        app, hud = session.app, session.hud
        app._install_session(g, (), '')
        hud.open('guide', automatic_load=True)
        guide = hud.yard_menu
        jid = g.first_delivery_step()['identity']
        assert g._live_offer(jid)['type'] == 'canoe_3'
        click_caption(session, guide.guide_step_action(g.first_delivery_step())[0])
        assert hud.tab == 'contracts' and not g.jobs
        click_caption(session, 'Accept the contract')
        click_caption(session, '‹ Back to guide')
        # The canoe spends its design and procurement days off the slipway; the guide advances them.
        design_until = g.design_entry(jid)['design_until']
        while (step := g.first_delivery_step())['kind'] == 'design':
            assert step['detail'] == design_until and g._job(jid) is None
            click_caption(session, guide.guide_step_action(step)[0])
        assert g.day == design_until and g._job(jid)['keel_day'] == design_until
        old_yard_action = guide.guide_step_action(g.first_delivery_step())[1]
        cash, day = g.cash, g.day
        click_caption(session, 'Naval Architect ›')
        assert hud.tab == 'crew' and not g._job(jid)['engineer']
        click_caption(session, '‹ Back to guide')
        click_caption(session, 'Assign naval architect')
        assert hud.tab == 'guide' and g._job(jid)['engineer']
        click_caption(session, 'View project')
        assert hud.tab == 'production' and not g._job(jid)['workers']
        click_caption(session, '‹ Back to guide')
        click_caption(session, 'Assign 2 workers')
        assert hud.tab == 'guide' and g._job(jid)['workers'] == 2 and (g.cash, g.day) == (cash, day)
        previous_shift = guide.guide_step_action(g.first_delivery_step())[1]
        click_caption(session, f'Advance to day {day + 1}')
        previous_shift()
        assert g.day == day + 1
        seen = set()
        for _ in range(24):
            step = g.first_delivery_step()
            kind = step['kind']
            seen.add(kind)
            if kind == 'complete':
                break
            assert hud.tab == 'guide' and not hud.modal
            job = g._job(jid)
            if kind in ('hull_check', 'hull_repair'):
                check_hull_booking(session, step, job)
                continue
            click_caption(session, guide.guide_step_action(step)[0])
            if kind == 'launch':
                assert app.launch_focus == jid and job['location'] == 'dock'
            elif kind == 'survey':
                click_caption(session, 'Technical review')
                click_caption(session, '‹ Back to guide')
            elif kind == 'deliver':
                click_caption(session, 'Deliver the boat')
        assert {'hull_repair', 'launch', 'survey', 'complete'} <= seen
        delivered = (g.completed[0]['delivered_day'], g.completed[0]['due'])
        # Two design days come first, and the guided canoe is still delivered a day early.
        assert delivered == (11, 12), delivered

        # A callback captured before reload may point at exactly the same id,
        # day and task in the next yard. It must not reassign any employee.
        other = module.Game.new_free_game('normal', 2)
        assert sign_and_place(other, jid)[0]
        app._install_session(other, (), '')
        hud.open('guide', automatic_load=True)
        old_yard_action()
        assert not other._job(jid)['engineer']
        second = next(o['id'] for o in other.offers if o['type'] == 'pedalo_4')
        assert sign_and_place(other, second)[0] and other.assign_engineer(second)[0]
        hud.refresh()
        click_caption(session, 'Open Naval Architect')
        assert hud.tab == 'crew' and other.free_engineers() == 0
        assert other.assign_engineer(second, False)[0] and other.assign_engineer(jid)[0]
        assert other.assign_workers(second, other.free_workers())[0]
        hud.open('guide', automatic_load=True)
        click_caption(session, 'Manage crew')
        assert hud.tab == 'crew' and not other._job(jid)['workers']
        check_booked_engine(session, module)
    finally:
        session.doCleanups()
    print(
        'PASS guided canoe through design, delivered day 11, quoted hull bookings, engine lift, manual review and stale callbacks'
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    loadPrcFileData(
        'guide',
        'load-display p3headlessgl\nwindow-type offscreen\nwin-size 1280 800\n'
        'notify-level error\naudio-library-name null\nsync-video false',
    )
    check(load_game(args.game.resolve()))
