"""Replay healthy-water dolphin visits in the real harbor on both water renderers."""

import argparse
import random
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from panda3d.core import loadPrcFileData

from check_intertidal_shore_3d import changed_pixels, point_camera
from signing import sign_and_place
from verify import TESTS, load_game


def clean_yard(module):
    game = module.Game.new_free_game(seed=42, mode='developer')
    assert game.set_policy('environment', 'restoration')[0]
    assert game.buy_green('treatment')[0] and game.buy_green('wind')[0]
    while game.day < 20:
        assert game.advance_day()[0]
    assert game.weather == 'clear' and max(game.pollution, game.zones['channel']) == 0.0
    return game


def set_water(game, mean, channel):
    # Model-valid campaign readings with an independently controlled channel and harbor-wide mean.
    other = (3.0 * mean - channel) / 2.0
    game.zones.update(workshop=other, berths=other, channel=channel)
    game.pollution = mean


class Replay:
    def __init__(self, app):
        self.app = app
        self.harbor = app.harbor_scene
        self.pod = self.harbor.dolphins
        self.now = 0.0

    def install(self, game):
        self.app._install_session(game, (), '')
        self.app._set_harbor_clock(12.0)
        self.app.hud.base.hide()

    def step(self, dt=0.15, *, playing=True):
        self.now += dt
        app = self.app
        app.elapsed = self.now
        self.harbor.update(self.now, dt, app.game, playing=playing)
        app.vessel_scene.update(self.now, dt, app.game)

    def frames(self, seconds):
        for _ in range(round(seconds / 0.15)):
            self.step()
            yield self.pod.visit_index

    def active(self):
        return [member for member in self.pod.members if not member[0].isHidden()]

    def surface(self, node):
        p = node.getPos(self.app.render)
        h = self.harbor
        swell = h.marine_surface.mesh_elevation(p.x, p.y, self.now) if h.shader_water_enabled else 0.0
        return h.SEA_SURFACE_Z + h.tide_offset + swell


def check(module, app, save):
    replay = Replay(app)
    game = clean_yard(module)
    game.save(save)
    replay.install(game)
    before = game.to_dict()
    global_random = random.getstate()
    assert replay.pod.visit_index is None and not replay.active()
    # Wait, using ordinary simulation time, while the actual coastal traffic continues to move.
    for _ in replay.frames(80):
        if replay.pod.visit_index is not None:
            break
    else:
        raise AssertionError('No first visit in clean, calm water')
    assert replay.now >= 10.0
    start = replay.now
    pod_sizes, levels = set(), []
    shown = False
    trace_states = set()
    last_positions = {}
    while replay.pod.visit_index is not None:
        replay.step()
        assert replay.now - start < 100.0
        swimmers = replay.active()
        if swimmers:
            pod_sizes.add(len(swimmers))
        for node, _tail, trace in swimmers:
            x, y, _z = node.getPos(app.render)
            # Waters south of even the upgraded pontoons, clear of the deep-water pier.
            assert (
                abs(x) < 70.0
                and y < min(replay.harbor.PONTOON_END_DEPTHS) - 2.0
                and x < replay.harbor.DEEP_PIER_X - 1.0
            )
            high = node.getTightBounds(app.render)[1].z - replay.surface(node)
            levels.append(high)
            trace_states.add(not trace.isHidden())
            if not trace.isHidden():
                assert abs(trace.getZ(app.render) - replay.surface(trace)) < 0.05
            if high < -0.1:
                assert trace.isHidden()
            if node in last_positions:
                assert (node.getPos(app.render) - last_positions[node]).length() < 1.0, 'Dolphin jumped between frames'
            last_positions[node] = node.getPos(app.render)
            if not shown and high > 0.20:
                point_camera(app, (x, y, 0.5), 38.0, 22.0, 14.0)
                assert changed_pixels(app, node) > 30, 'Surfacing dolphin was not visible in the rendered harbor'
                # With the same frame and swell, a body and its water surface move equally at both tides.
                observed = []
                # The day's daytime high and low water, from the model's own tide.
                heights = {h / 4: game.tide_status(hour=h / 4)['height'] for h in range(24, 81)}
                for hour in (max(heights, key=heights.get), min(heights, key=heights.get)):
                    app._set_harbor_clock(hour)
                    replay.harbor.update(replay.now, 0.0, game)
                    observed.append((node.getZ(app.render), replay.surface(node)))
                (z1, water1), (z2, water2) = observed
                assert water1 - water2 > 0.5 and abs((z1 - z2) - (water1 - water2)) < 0.01
                app._set_harbor_clock(12.0)
                replay.harbor.update(replay.now, 0.0, game)
                shown = True
    assert shown and pod_sizes & {2, 3} and max(levels) > 0.20 and min(levels) < 0.0
    assert not replay.active() and trace_states == {False, True}
    assert set(replay.frames(50)) == {None}
    assert any(index is not None for index in replay.frames(180))
    assert {len(replay.active()), *pod_sizes} == {2, 3}
    assert global_random == random.getstate() and game.to_dict() == before
    record = module.Game.load(save)
    assert game.advance_day() == record.advance_day() and game.to_dict() == record.to_dict()
    check_gates(module, app, replay, save)
    check_arriving_vessel(module, replay)


def check_gates(module, app, replay, save):
    # Crossing either water threshold alone must block the visit; poor air alone is independent.
    for mean, channel, eligible in ((20.01, 20.0, False), (20.0, 20.01, False), (20.0, 20.0, True)):
        game = module.Game.load(save)
        set_water(game, mean, channel)
        if eligible:
            game.air_pollution = 82.0
            assert game.environment_score < 25.0
        replay.install(game)
        seen = any(i is not None for i in replay.frames(65))
        assert seen == eligible, (mean, channel, seen)
        if not eligible:
            assert not replay.active()
    age = replay.pod.age
    xy = [(n.getX(app.render), n.getY(app.render)) for n, _, _ in replay.pod.members]
    for _ in range(40):
        replay.step(playing=False)
    assert replay.pod.age == age and [(n.getX(app.render), n.getY(app.render)) for n, _, _ in replay.pod.members] == xy
    replay.step()
    assert replay.pod.age > age
    # After an active visit, a storm blocks surfacing, and loading an unrelated polluted yard clears the old pod.
    game.weather = 'storm'
    for _ in replay.frames(6):
        pass
    assert replay.pod.visit_index is None and not replay.active()
    polluted = module.Game.new_free_game(seed=42)
    assert polluted.pollution > 20.0
    replay.install(polluted)
    assert all(v is None for v in replay.frames(60))
    assert not replay.active()
    rough = module.Game.load(save)
    while rough.day < 221:
        assert rough.advance_day()[0]
    assert rough.weather == 'clear' and rough.marine_conditions()['offshore_hs'] > 2.3
    replay.install(rough)
    assert all(v is None for v in replay.frames(60))


def check_arriving_vessel(module, replay):
    # The saved yard receives a 13 m vessel for refit on the clean, clear channel.
    game = module.Game.load(TESTS / 'saves' / 'handover.json')
    while game.day < 524:
        assert game.advance_day()[0]
    replay.install(game)
    for _ in replay.frames(28.0):
        pass
    assert replay.pod.visit_index is not None
    assert sign_and_place(game, 410)[0]
    state = game.to_dict()
    crossing = False
    for _ in replay.frames(16.0):
        transfer = replay.app.vessel_scene.refit_transfers.active
        if not transfer:
            continue
        x, y = transfer['ship'].getPos(replay.app.render).xy
        if -22.0 < x < 12.0 and -51.0 < y < -42.0:
            crossing = True
            assert replay.pod.visit_index is None and not replay.active()
    assert crossing and game.to_dict() == state


def check_renderer(game_path, renderer):
    driver = (
        'p3tinydisplay' if renderer == 'baked' else 'p3headlessgl' if sys.platform.startswith('linux') else 'pandagl'
    )
    loadPrcFileData(
        'wildlife replay',
        f'load-display {driver}\nwindow-type offscreen\nwin-size 640 400\nnotify-level error\naudio-library-name null',
    )
    module = load_game(game_path.resolve())
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = module.ShipyardApp()
        try:
            assert app.harbor_scene.shader_water_enabled == (renderer == 'gl')
            check(module, app, Path(home) / 'visitors.json')
            print(
                f'PASS {renderer}: water thresholds, visible pod/trace, tides, waves, pause, vessel priority and save replay'
            )
        finally:
            app.destroy()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    parser.add_argument('--renderer', choices=('gl', 'baked'))
    args = parser.parse_args()
    if args.renderer:
        check_renderer(args.game, args.renderer)
    else:
        for path in ('gl', 'baked'):
            subprocess.run([sys.executable, __file__, '--game', str(args.game), '--renderer', path], check=True)
