"""Replay the clock, tide and day rollover through the live harbor HUD."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from direct.gui import DirectGuiGlobals as DGG
from direct.showbase.MessengerGlobal import messenger
from panda3d.core import ClockObject, loadPrcFileData

from verify import TESTS, load_game


def check_clock_in_play(module, app):
    """Run the registered frame task and the same controls used by a player."""
    app._install_session(module.Game.new_free_game(seed=42), (), '')
    clock = app.clock
    clock.setMode(ClockObject.MNonRealTime)
    assert app.taskMgr.hasTaskNamed('shipyard-frame')

    def frames(count, seconds):
        clock.setDt(seconds)
        for _ in range(count):
            app.taskMgr.step()

    def expect(day, time):
        assert app.game.day == day
        day_label, time_label = app.hud._clock_day, app.hud._clock_readout
        assert day_label.node().getText() == f'Day {day}'
        assert time_label.node().getText() == time, (day, time, app.harbor_clock_hour())
        assert abs(day_label.getZ() - time_label.getZ()) < 0.1
        assert day_label.getX() + day_label.getSx() * day_label.node().getWidth() < time_label.getX()

    def displayed_tide():
        height, trend, _ = app.hud._tide_readout
        tide = app.game.tide_status(hour=app.harbor_clock_hour())
        assert height.node().getText() == f'{tide["height"]:.2f} m'
        assert trend.node().getText() == ('Rising' if tide['rising'] else 'Falling')
        assert app.hud._tide_arrow.node().getText() == ('↑' if tide['rising'] else '↓')
        harbor = app.harbor_scene
        assert abs(harbor.waterline_frame.getZ() - (tide['height'] - 2.0) * harbor.TIDE_SCENE_SCALE) < 1.0e-5
        return height.node().getText(), trend.node().getText()

    frames(1, 0.125)  # The first displayed frame establishes the active session.
    expect(1, '08:00')
    frames(8, 0.125)
    expect(1, '08:15')
    messenger.send('2')
    frames(4, 0.125)
    expect(1, '08:30')
    messenger.send('4')
    # One slow display frame must account for the full elapsed quarter-second.
    frames(1, 0.25)
    expect(1, '08:45')
    frames(1, 12.0)  # Returning from a suspended device must not book missed time.
    expect(1, '08:45')
    app.mainWinMinimized = True
    frames(2, 0.25)
    app.mainWinMinimized = False
    frames(1, 0.25)
    expect(1, '08:45')

    app.hud.toggle_game_menu()
    frames(1, 0.25)
    expect(1, '08:45')
    messenger.send('f5')
    frames(1, 0.25)
    expect(1, '08:45')
    frames(1, 0.25)
    expect(1, '09:00')
    messenger.send('f9')
    assert app.hud.modal == 'load-game'
    frames(1, 0.25)
    expect(1, '09:00')
    app.confirm()
    frames(1, 0.125)
    expect(1, '08:45')
    assert app.speed == 1

    # Watch the flood reach high water (14:54 on day one) and turn back down without setting the time.
    observations = [displayed_tide()]
    messenger.send('space')
    for _ in range(9):
        frames(1, 0.125)
        observations.append(displayed_tide())
    messenger.send('space')
    expect(1, '15:30')
    assert observations[0][1] == 'Rising' and observations[-1][1] == 'Falling'
    assert len({height for height, _ in observations}) >= 4

    # Start near midnight and let real frames reach it in each play mode.
    app._set_harbor_clock(23 + 58 / 60)
    frames(3, 0.125)
    expect(1, '23:59')
    assert not app.checkpoint_ancestors
    messenger.send('n')
    expect(2, '00:00')
    assert len(app.checkpoint_ancestors) == 1
    app._set_harbor_clock(23.5)
    messenger.send('space')
    assert app.auto
    frames(1, 0.125)
    expect(3, '00:15')
    assert len(app.checkpoint_ancestors) == 2
    assert module.Game.load(app.checkpoint_ancestors[0]).saved_harbor_minute() == 0
    frames(1, 0.125)
    expect(3, '01:00')
    assert len(app.checkpoint_ancestors) == 2


def check(module, size):
    width, height = size
    loadPrcFileData('tide HUD', f'win-size {width} {height}')
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = module.ShipyardApp()
        try:
            # This yard has two 42 m yachts, one on keel blocks and one afloat,
            # plus the technology metric in the crowded version of the header.
            hud = app.hud
            game = app.game = module.Game.load(TESTS / 'saves' / 'refit_relaunch.json')
            hud.modal = ''
            hud.open('operations', 3)
            height_label, trend_label, button = hud._tide_readout
            observed = set()
            for hour, phase in (
                (0, 'Night'),
                (6, 'Dawn'),
                (8, 'Morning'),
                (12, 'Noon'),
                (16, 'Afternoon'),
                (19, 'Evening'),
                (23, 'Night'),
            ):
                app._set_harbor_clock(float(hour))
                app.harbor_scene.update(app.elapsed, 0.0, game)
                app.vessel_scene.update(app.elapsed, 0.0, game)
                hud.update_tide_readout()
                tide = game.tide_status(hour=hour)
                expected = 'Rising' if tide['rising'] else 'Falling'
                assert hud._clock_readout.node().getText() == f'{hour:02d}:00'
                assert hud._clock_phase.node().getText() == phase
                assert trend_label.node().getText() == expected
                assert hud._service_tide_direction.node().getText() == expected
                assert hud._tide_arrow.node().getText() == ('↑' if tide['rising'] else '↓')
                assert height_label.node().getText() == f'{tide["height"]:.2f} m'
                hint = hud.button_hints[hud._tide_hint][4]
                assert f'{hour:02d}:00' in hint and 'Next' in hint
                harbor = app.harbor_scene
                displacement = (tide['height'] - 2.0) * harbor.TIDE_SCENE_SCALE
                assert abs(harbor.waterline_frame.getZ() - displacement) < 1.0e-5
                slick = harbor.operations_panel.pollution_patches['workshop']
                assert not slick.isHidden() and abs(slick.getZ(app.render) - displacement) < 1.0e-5
                outlet = harbor.operations_panel.source_items['workshop'][0]
                offset = slick.getX(app.render) - outlet
                if abs(harbor.tidal_drift) > 0.001:
                    assert (offset < 0.0) == tide['rising']
                else:
                    assert abs(offset) < 0.005
                fleet = app.vessel_scene
                for job in game.jobs:
                    hull = fleet.visual_jobs[job['id']]['object_node']
                    base_height = harbor.job_position(job)[2]
                    expected_height = base_height + (displacement if job['location'] == 'dock' else 0.0)
                    assert abs(hull.getZ(app.render) - expected_height) < 1.0e-5
                observed.add(expected)
            assert observed == {'Rising', 'Falling'}
            messenger.send(DGG.B1CLICK + button.guiId, [None])
            assert hud.tab == 'calendar'
            assert hud.yard_menu.section_positions['calendar'] == hud.yard_menu.HOURLY_TIDE_SECTION
            # Saving or watching the passing hours does not book an extra work shift.
            app._set_harbor_clock(22 + 37 / 60.0)
            app.save()
            restored = module.Game.load(app.save_path)
            assert restored.saved_harbor_minute() == 22 * 60 + 37
            assert restored.to_dict() == game.to_dict()
            app._install_session(restored, (), '')
            assert app.harbor_clock_minute() == 22 * 60 + 37
            app._advance_harbor_clock(8.0)
            assert app.harbor_clock_minute() == 1439 and app.game.day == game.day
            app.next_day()
            assert app.game.day == game.day + 1 and app.harbor_clock_minute() == 0
            check_clock_in_play(module, app)
        finally:
            # Each viewport starts a new ShowBase in this same Python process.
            app.taskMgr.remove('shipyard-frame')
            app.destroy()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if sys.platform.startswith('linux'):
        loadPrcFileData('tide HUD', 'load-display p3headlessgl')
    loadPrcFileData('tide HUD', 'window-type offscreen\nnotify-level error\naudio-library-name null')
    game = load_game(args.game.resolve())
    for resolution in ((960, 600), (1280, 800), (1920, 1080)):
        check(game, resolution)
        print(
            f'PASS {resolution[0]} x {resolution[1]} live clock at 1x/2x/4x, tide, manual/auto midnight and save/load'
        )
