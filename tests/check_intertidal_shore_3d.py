"""Render the same intertidal rocks with both graphics paths and replay coastal flybys."""

import argparse
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from panda3d.core import loadPrcFileData

from verify import TESTS, load_game


def changed_pixels(app, node):
    """Attribute visible pixels to one actual scene mesh, leaving the camera and clock fixed."""

    def capture():
        app.graphicsEngine.renderFrame()
        app.graphicsEngine.renderFrame()
        return bytes(app.win.getScreenshot().getRamImageAs('RGB'))

    node.hide()
    background = capture()
    node.show()
    foreground = capture()
    return sum(
        max(abs(a - b) for a, b in zip(background[i : i + 3], foreground[i : i + 3])) > 6
        for i in range(0, len(background), 3)
    )


def point_camera(app, target, heading, pitch, span):
    app.target_point = target
    app._set_camera_view(heading, pitch, span)
    app.place_camera(0.0, snap_panel_offset=True)


def check_shore(app):
    harbor = app.harbor_scene
    toe = harbor.intertidal_lighthouse_toe
    west, east = [harbor.intertidal_shore.find(f'**/{side} intertidal shore') for side in ('West', 'East')]
    nodes = (toe, west, east)
    bounds = [node.getTightBounds(app.render) for node in nodes]
    (left, right), (_, west_edge), (east_edge, _) = bounds
    assert 33.0 < left.x < right.x < harbor.DRY_DOCK_X - 7.0
    assert west_edge.x < -60.0 and east_edge.x > 60.0
    assert toe.getParent() == harbor.inner_breakwater
    point_camera(app, (35.4, -9.4, 0.9), 72.0, 33.0, 15.0)
    readings, exposure = [], []
    # Day one's daytime low water and the high water that follows it, from the model's own tide.
    heights = {h / 20: app.game.tide_status(hour=h / 20)['height'] for h in range(120, 401)}
    low_hour = min(heights, key=heights.get)
    high_hour = max((h for h in heights if h > low_hour), key=heights.get)
    for hour in (low_hour, high_hour):
        app._set_harbor_clock(hour)
        harbor.update(21.0, 0.0, app.game)
        app.vessel_scene.update(21.0, 0.0, app.game)
        fleet = app.vessel_scene.harbor_traffic_scene
        floating = [n for n in harbor.navigation_buoys if not n.isHidden()]
        floating.extend(route['traffic_nodes'][0] for route in fleet.traffic_routes if not route['offscreen_delay'])
        assert len(floating) > 2 and all(not n.isHidden() for n in floating)
        level = harbor.SEA_SURFACE_Z + harbor.waterline_frame.getZ(app.render)
        readings.append((level, {n: n.getZ(app.render) for n in floating}))
        assert [node.getTightBounds(app.render) for node in nodes] == bounds
        exposure.append(changed_pixels(app, toe))
    (low, low_z), (high, high_z) = readings
    assert low < right.z < high and high - low > 1.0
    assert low_z.keys() == high_z.keys()
    for node in low_z:
        assert abs(high_z[node] - low_z[node] - (high - low)) < 1.0e-4, node
    assert exposure[0] > 400 and exposure[1] == 0, exposure
    return exposure


def check_gulls(app):
    harbor, game, audio = app.harbor_scene, app.game, app.yard_audio
    app._set_harbor_clock(12.0)
    point_camera(app, (0.0, -23.0, 10.0), 35.0, 21.0, 23.0)

    def birds(t, playing=True):
        harbor.update(t, 0.0, game, gulls_playing=playing)
        return [node for node, _ in harbor.seabirds.birds if not node.isHidden()]

    assert not birds(0.0)
    first = birds(31.0)
    assert len(first) == 2 and changed_pixels(app, first[0]) > 25
    cue = harbor.gull_call_cue()
    assert cue and 0.0 < cue[1] <= 1.0 and -1.0 <= cue[2] <= 1.0
    before = [bird.getTransform() for bird in first]
    assert birds(31.0, False) == birds(48.0, False) == first
    assert harbor.gull_call_cue() is None
    assert birds(48.0) == first and [bird.getTransform() for bird in first] == before
    assert birds(48.5) == first and all(bird.getTransform() != old for bird, old in zip(first, before))

    # The null test driver has no output device. Observe the actual audio mixer calls.
    sounds = {key: Mock() for key in audio.GULL_CALLS}
    with patch.dict(audio.sounds, sounds):
        audio._gull_random.seed(1)
        audio.update_gulls(True, 48.5, harbor.gull_call_cue)
        (voice,) = [sound for sound in sounds.values() if sound.play.called]
        assert 0.0 < voice.setVolume.call_args.args[0] < 0.35
        audio.update_gulls(True, 49.5, harbor.gull_call_cue)
        assert sum(sound.play.call_count for sound in sounds.values()) == 1
        audio.toggle()
        voice.stop.assert_called_once()
        assert audio.muted
        with patch.object(harbor, 'gull_call_cue') as candidate:
            audio.update_gulls(True, 55.0, candidate)
            audio.toggle()
            audio.step_level('ambience', -100)
            audio.update_gulls(True, 56.0, candidate)
            audio.step_level('ambience', 100)
            audio.update_gulls(False, 57.0, candidate)
            candidate.assert_not_called()

    pause = 17.0
    for phase, count in ((75.0, 0), (143.0, 3), (190.0, 0), (249.0, 1), (300.0, 0)):
        assert len(birds(phase + pause)) == count
    game.weather = 'storm'
    assert not birds(338.0 + 31.0 + pause)
    game.weather = 'clear'
    app._set_harbor_clock(1.0)
    assert not birds(338.0 + 143.0 + pause)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    parser.add_argument('--renderer', choices=('gl', 'baked'))
    args = parser.parse_args()
    if not args.renderer:
        for path in ('gl', 'baked'):
            subprocess.run([sys.executable, __file__, '--game', str(args.game), '--renderer', path], check=True)
        return
    driver = (
        'p3tinydisplay'
        if args.renderer == 'baked'
        else 'p3headlessgl'
        if sys.platform.startswith('linux')
        else 'pandagl'
    )
    loadPrcFileData(
        'coast replay',
        f'load-display {driver}\nwindow-type offscreen\nwin-size 640 400\nnotify-level error\naudio-library-name null',
    )
    module = load_game(args.game.resolve())
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = module.ShipyardApp()
        try:
            app._install_session(module.Game.new_free_game(seed=42), (), '')
            app.hud.base.hide()
            assert app.harbor_scene.shader_water_enabled == (args.renderer == 'gl')
            low, high = check_shore(app)
            check_gulls(app)
            print(
                f'PASS {args.renderer}: exposed rock {low}/{high} pixels at low/high water, '
                'floating hulls and buoys, flyby visibility, pause, weather and ambience'
            )
        finally:
            app.destroy()


if __name__ == '__main__':
    main()
