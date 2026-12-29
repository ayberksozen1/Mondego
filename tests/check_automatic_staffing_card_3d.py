"""Under automatic crews, the project card names what the crews wait for instead of asking for a manual assignment."""

import argparse
import copy
import sys
from pathlib import Path

from panda3d.core import loadPrcFileData

from check_project_navigation_3d import Journey
from signing import module_without_design, sign_and_place
from verify import TESTS, load_game


def succeed(result):
    ok, message = result
    assert ok, message


class AutomaticStaffingCard(Journey):
    def show(self, game, job_id):
        """Open the project card and return its visible texts and control labels."""
        self.app._install_session(game, (), '')
        self.hud.yard_menu.open_project_card(job_id)
        self.layout()
        texts = [
            n.node().getText().strip()
            for n in self.hud.layer.findAllMatches('**/+TextNode')
            if not n.isHidden() and n.node().getText().strip()
        ]
        labels = [str(w.getPythonTag('replay-label')) for w in self.controls() if w.hasPythonTag('replay-label')]
        return texts, labels

    def run(self):
        from yard_sim.resources import localized_text as text

        manual_prompt = text('menus.engineer_action.project_action.1')
        game = self.module.Game.new_free_game('normal', 1)
        succeed(game.start_yard_assistant())
        succeed(sign_and_place(game, 1))

        # Signed this morning: automatic crews staff the service boat at the next shift.
        assign_architect = text('menus.engineer_action.project_action.4')
        texts, labels = self.show(game, 1)
        assert text('guide.auto_crew_title') in texts and text('project.architect_next_shift') in texts, texts
        assert manual_prompt not in texts and assign_architect not in labels, labels
        assert not any(label.startswith('Assign first crew') for label in labels), labels
        # With manual crews the same card still asks for the architect.
        manual = copy.deepcopy(game)
        succeed(manual.set_auto_crew(False))
        texts, labels = self.show(manual, 1)
        assert assign_architect in labels and text('guide.auto_crew_title') not in texts, labels

        # The RIB's composite is on its way: the card follows the shipment, not the missing architect.
        succeed(sign_and_place(game, 7))
        texts, labels = self.show(game, 7)
        assert text('menus.next_project_action.project_action.16') in texts, texts
        assert manual_prompt not in texts and text('guide.auto_crew_title') not in texts

        # Two days later both hulls need the single fabrication station and the RIB waits in its queue.
        succeed(game.hire_engineer())
        for _ in range(2):
            succeed(game.advance_day())
        assert game.project_blocker(game._job(7))['kind'] == 'workshop'
        texts, labels = self.show(game, 7)
        assert text('menus.next_project_action.project_action.20') in texts, texts
        assert any(text('project.workshop_hold') in caption for caption in texts), texts
        assert not any(label.startswith('Assign first crew') for label in labels), labels

        # Wind keeps the service boat ashore until the crews release its architect. With a calm day
        # forecast, the card says the architect joins for tomorrow's launch instead of asking for one.
        from yard_sim.weather import WEATHER_FACTORS

        game = self.module.Game.new_free_game('normal', 1)
        succeed(game.start_yard_assistant())
        succeed(sign_and_place(game, 1))
        while game._crane_action(game._job(1)) != 'launch':
            succeed(game.advance_day())
        for _ in range(5):
            succeed(game.advance_day({'weather_factor': WEATHER_FACTORS['strong_winds']}))
            if not game._job(1)['engineer']:
                break
        assert game._crane_action(game._job(1)) == 'launch' and not game._job(1)['engineer']
        game._forecast_weather_on = lambda day: ('clear', WEATHER_FACTORS['clear'])
        texts, labels = self.show(game, 1)
        assert text('guide.auto_crew_title') in texts and text('project.architect_next_shift') in texts, texts
        assert assign_architect not in labels and manual_prompt not in texts, labels
        # With strong winds forecast, the card shows the launch held by the wind.
        windy = copy.deepcopy(game)
        windy._forecast_weather_on = lambda day: ('strong_winds', WEATHER_FACTORS['strong_winds'])
        texts, labels = self.show(windy, 1)
        held = text('project.launch_forecast').format(
            day=game.day + 1, reason=text('game.crane_queue.reason.5').rstrip('.')
        )
        assert text('menus.crane_action.title.1') in texts and held + '.' in texts, texts
        assert assign_architect not in labels and text('game.crane_queue.reason.2') not in texts, labels
        # Next day the engine stage needs a mechanical engineer; the crews add one next shift.
        del game._forecast_weather_on
        succeed(game.advance_day({'weather_factor': WEATHER_FACTORS['clear']}))
        assert game._missing_project_specialists(game._job(1))
        texts, labels = self.show(game, 1)
        assert text('project.auto_specialists_title') in texts, texts
        assert text('staff.assign') not in labels and text('staff.assign_title') not in texts, labels

        # A steel workboat whose stage needs a specialist the yard does not employ: the team panel
        # offers to manage the crew, not to pin the free workers to the project in one click.
        game = self.module.Game.new_free_game('normal', 1)
        succeed(game.start_yard_assistant())
        boat = next(offer['id'] for offer in game.offers if offer['type'] == 'steel_workboat')
        succeed(sign_and_place(game, boat))
        for _ in range(8):
            if game.project_blocker(game._job(boat))['kind'] == 'project_specialist':
                break
            succeed(game.advance_day())
        assert game.project_blocker(game._job(boat))['kind'] == 'project_specialist' and game.free_workers()
        texts, labels = self.show(game, boat)
        assert 'Manage crew' in labels and not any(
            label.startswith('Assign') and 'worker' in label for label in labels
        ), labels


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if sys.platform.startswith('linux'):
        loadPrcFileData('automatic staffing', 'load-display p3headlessgl')
    loadPrcFileData('automatic staffing', 'window-type offscreen\nnotify-level error\naudio-library-name null')
    # The cards are read on fixed days after signing (day 7: wind holds the launch), so hulls start at once.
    game = module_without_design(load_game(args.game.resolve()))
    for width, height in ((1920, 1080), (1024, 640)):
        loadPrcFileData('automatic staffing size', f'win-size {width} {height}')
        session = AutomaticStaffingCard()
        session.module = game
        session.setUp()
        try:
            assert (session.app.win.getXSize(), session.app.win.getYSize()) == (width, height)
            session.run()
            print(f'PASS {width} x {height}: project cards follow automatic crews')
        finally:
            session.app.taskMgr.remove('shipyard-frame')
            session.doCleanups()


if __name__ == '__main__':
    main()
