"""Click real harbor and Today alerts, including a failed manager-recommended trial."""

import argparse
import sys
from functools import partial
from pathlib import Path

from direct.gui import DirectGuiGlobals as DGG
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import loadPrcFileData

from check_menu_session_3d import MenuSession
from check_storm_lift import storm_engine_yard
from signing import sign_and_place
from verify import TESTS, load_game


def open_alert(hud, kind, expected_caption, job_id=None):
    rows = []
    for widget in hud.widgets:
        command = widget['command']
        if widget['state'] != DGG.NORMAL or not isinstance(command, partial):
            continue
        if not command.args:
            continue
        callback = command.args[0]
        if isinstance(callback, partial) and callback.func == hud._open_today_action:
            (action,) = callback.args
            if (action['kind'], action.get('job_id')) == (kind, job_id):
                rows.append((widget, action))
    assert len(rows) == 1, (hud.tab, kind, job_id, len(rows))
    widget, action = rows[0]
    assert hud._today_action_caption(action) == expected_caption, (action, hud._today_action_caption(action))
    before = hud.game.to_dict()
    messenger.send(DGG.B1CLICK + widget.guiId, [None])
    assert hud.game.to_dict() == before, 'Reading an alert changed the simulation'
    return action


def click_quick_hire(hud, game, job_id):
    """The harbor's Today card hires and assigns a missing naval architect in one click."""
    hud.close_menu()
    job = game._job(job_id)
    assert not job['engineer']
    buttons = []
    for widget in hud.widgets:
        command = widget['command']
        if widget['state'] == DGG.NORMAL and isinstance(command, partial) and command.args:
            callback = command.args[0]
            if (
                isinstance(callback, partial)
                and callback.func == hud.action
                and callback.args == (game.hire_and_assign_engineer, job_id)
            ):
                buttons.append(widget)
    assert len(buttons) == 1, len(buttons)
    engineers, cash, free = game.engineers, game.cash, game.free_engineers()
    messenger.send(DGG.B1CLICK + buttons[0].guiId, [None])
    assert job['engineer'] and hud.tab == ''
    assert game.engineers == engineers + (free <= 0) and game.cash <= cash


def check_quality_repair_staffing(session):
    game_class = session.module.Game
    app, hud = session.app, session.hud
    game = game_class.load(TESTS / 'saves' / 'drydock.json')
    (job,) = game.jobs
    ident = job['id']
    app._install_session(game, (), '')
    menu = hud.yard_menu
    menu.open_stage_quality(ident)
    session.click('Book inspection')
    assert game.advance_day()[0] and job['quality_audit']['state'] == 'defect'
    assert game.assign_engineer(ident, False)[0]
    hud.refresh()
    before = game.to_dict()
    assert not game.quality_audit_status(job)['can_repair']
    assert not game.repair_quality_audit(ident)[0] and game.to_dict() == before
    session.click('Open naval architects')
    assert menu.engineering_job_id == ident
    session.click('Assign naval architect')
    hud.back()
    view = game.quality_audit_status(job)
    cash, cost = game.cash, job['costs']['rework']
    session.click('Fix defect')
    assert game.cash == round(cash - view['repair_fee'], 2)
    assert not game.assign_engineer(ident, False)[0]
    # A saved repair booking whose architect is unassigned must resume without charging a second fee.
    saved = game.to_dict()
    saved['jobs'][0]['engineer'] = False
    game = game_class.from_dict(saved)
    assert game.advance_day()[0]
    game = game_class.from_dict(game.to_dict())
    job = game._job(ident)
    assert job['quality_audit']['state'] == 'repair'
    app._install_session(game, (), '')
    menu.open_stage_quality(ident)
    session.click('Open naval architects')
    session.click('Assign naval architect')
    hud.back()
    assert game.advance_day()[0]
    hud.refresh()
    audit = job['quality_audit']
    assert audit['state'] == 'repaired' and audit['repaired'] == game.day
    assert job['costs']['rework'] == round(cost + view['repair_fee'], 2)
    score = game.phase_quality_report(job)['rows'][audit['phase']]['score']
    assert score >= view['repair_target'] and audit['score'] < view['audit_limit']
    captions = [n.node().getText() for n in hud.layer.findAllMatches('**/+TextNode')]
    assert any(
        f'Inspected on day {audit["inspected"]}' in text
        and f'Repaired on day {game.day}' in text
        and f'Current stage score {menu.numeric_text(score, 1)}/100' in text
        for text in captions
    )


def check(session):
    game_class = session.module.Game
    app, hud = session.app, session.hud
    game = game_class.new_free_game('normal', 73)
    assert sign_and_place(game, 1)[0] and sign_and_place(game, 2)[0]
    game.first_delivery_guide_paused = True
    app._install_session(game, (), '')
    menu = hud.yard_menu
    hud.open('', automatic_load=True)
    open_alert(hud, 'engineer', 'Open naval architects', 2)
    assert (hud.tab, menu.engineering_job_id, menu.project_roster_home) == ('crew', 2, False)
    hud.back()
    assert hud.tab == ''
    hud.open('today', menu.TODAY_ALERT_SECTION)
    open_alert(hud, 'engineer', 'Open naval architects', 1)
    assert menu.engineering_job_id == 1 and not menu.research_staff_open
    click_quick_hire(hud, game, 2)

    game = game_class.load(TESTS / 'saves' / 'drydock.json')
    (job,) = game.jobs
    for role in game.trial_crew_status(job)['missing']:
        assert game.hire_trial_crew(role)[0]
    assert game.advance_day({'weather_factor': 1.0})[0]
    app._install_session(game, (), '')
    menu = hud.yard_menu
    hud.open('today', menu.TODAY_ALERT_SECTION)
    open_alert(hud, 'survey', 'Open acceptance test', job['id'])
    assert (menu.current_project, menu.section_positions['production']) == (job['id'], 2)
    assert not menu.show_report
    assert game.hire_admin('project_manager')[0]
    hud.open('today', menu.TODAY_ALERT_SECTION)
    action = open_alert(hud, 'project_manager_survey', 'Open acceptance test', job['id'])
    assert action['decision_kind'] == 'survey' and not menu.show_report
    assert menu.section_positions['production'] == 2

    assert game.paid_survey(job['id'])[0]
    booked_day = job['engineering']['survey_due']
    while game.day < booked_day:
        assert game.advance_day({'weather_factor': 1.0})[0]
    hud.open('today', menu.TODAY_ALERT_SECTION)
    action = open_alert(hud, 'project_manager_survey', 'Plan rework', job['id'])
    assert (menu.current_project, menu.section_positions['production'], menu.show_report) == (job['id'], 2, True)
    assert 'Start correction' in {n.node().getText() for n in hud.layer.findAllMatches('**/+TextNode')}
    step = {'kind': 'rework', 'identity': job['id']}
    assert menu._today_guided_alert(step, [action]) is action
    assert menu._today_guided_alert(dict(step, identity=job['id'] + 1), [action]) is None

    # Returning to the same decision from time controls must expose the payable action.
    hud.open('inventory', 0)
    before = game.to_dict()
    session.click('Next decision')
    assert (hud.tab, menu.current_project, menu.show_report) == ('production', job['id'], True)
    assert game.to_dict() == before
    hud.back()
    assert hud.tab == 'inventory'
    session.click('Next decision')
    fee = game.engineering_view(job)['rework_cost']
    cash, day = game.cash, game.day
    retired = DGG.B1CLICK + session.button('Start correction').guiId
    session.click('Start correction')
    assert (game.cash, game.day) == (round(cash - fee, 2), day)
    assert job['engineering']['rework_until'] > day
    after = game.to_dict()
    messenger.send(retired, [None])
    assert game.to_dict() == after

    game = storm_engine_yard(game_class, TESTS / 'saves' / 'storm_engine.json')
    (job,) = game.jobs
    # Leave enough time for construction so the blocked crane, rather than an
    # impossible contractual deadline, is the manager's actual scheduling risk.
    job['due'] = game.day + game.eta(job) + 1
    assert game.hire_admin('project_manager')[0]
    app._install_session(game, (), '')
    menu = hud.yard_menu
    hud.open('today', menu.TODAY_ALERT_SECTION)
    open_alert(hud, 'project_manager_delay', 'Review crane schedule', job['id'])
    assert (hud.tab, menu.show_crane_shift_details, menu.crane_priority_pick) == ('operations', True, job['id'])

    assert game.advance_day({'fire_draw': 0.0, 'strike_draw': 0.99, 'weather_factor': 1.0})[0]
    assert game.fire_days_remaining()
    app._install_session(game, (), '')
    menu = hud.yard_menu
    hud.open('today', menu.TODAY_ALERT_SECTION)
    action = open_alert(hud, 'crisis', 'Review fire repairs')
    assert (hud.tab, menu.section_positions['impact']) == ('impact', 4)
    assert menu._today_guided_alert(game.first_delivery_step(), [action]) is action
    assert menu._today_guided_alert({'kind': 'strike', 'identity': None}, [action]) is None


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if sys.platform.startswith('linux'):
        loadPrcFileData('Today replay', 'load-display p3headlessgl')
    loadPrcFileData(
        'Today replay', 'window-type offscreen\nwin-size 1280 800\nnotify-level error\naudio-library-name null'
    )
    session = MenuSession()
    session.module = load_game(args.game.resolve())
    try:
        session.setUp()
        check(session)
        check_quality_repair_staffing(session)
    finally:
        session.doCleanups()
    print('PASS: compact and full Today alerts open the indicated project, acceptance control and shutdown')
