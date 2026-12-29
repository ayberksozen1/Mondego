"""Check vessel sidelights and the working pier's floodlights."""

import argparse
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from panda3d.core import GeomVertexReader, NodePath, TextNode

from signing import sign_and_place
from verify import TESTS, load_game


def check_berth_floodlights(module):
    game = module.Game.load(TESTS / 'saves/handover.json')
    assert game.deliver_job(263)[0]
    for _ in range(54):
        assert game.advance_day()[0]
    assert game.advance_day({'weather_factor': module.WEATHER_FACTORS['clear']})[0]
    assert game.request_vessel_service(263)[0]
    offer = next(o['id'] for o in game.offers if o.get('vessel_origin_id') == 263)
    assert sign_and_place(game, offer)[0] and game.assign_engineer(offer)[0] and game.assign_workers(offer, 3)[0]
    assert game._job(offer)['bay'] == 3 and game._job(offer)['mega_refit']
    saved = game.to_dict()
    app = SimpleNamespace(
        game=game,
        elapsed=0.0,
        render=NodePath('Yard'),
        ui_fonts=(None, TextNode.getDefaultFont()),
        win=Mock(),
        setBackgroundColor=Mock(),
        BUILDING_BOUNDS=module.ShipyardApp.BUILDING_BOUNDS,
    )
    app.harbor_clock_hour = Mock(return_value=12.0)
    app.win.getGsg.return_value.getSupportsGlsl.return_value = False
    harbor = app.harbor_scene = module.HarborScene(app)
    app.structure_volumes = module.ShipyardApp._collect_structure_volumes(app)
    app.vessel_scene = module.FleetScene(app, harbor)
    app._facility_worksites = lambda: ()
    staff = app.yard_staff = module.YardStaffScene(app, harbor)
    lights = harbor.shift_scene

    def frame(t, dt):
        app.elapsed = t
        harbor.update(t, dt, app.game)
        app.vessel_scene.update(t, dt, app.game)
        staff.update(t, dt, app.game)

    def illuminated(key):
        return [(lens, pool) for lens, pool in lights.lamps.get(key, ()) if not lens.isHidden() and not pool.isHidden()]

    frame(0.0, 0.0)
    frame(0.5, 0.5)
    midday = app.setBackgroundColor.call_args.args[:3]
    midday_sun = harbor.sun_angle.getHpr()
    assert staff.activity_plan['project_activities'][offer][0] == 'refit_survey'
    assert not illuminated(('deep_berth', 3)) and not illuminated(('dock', 3))
    for hour in (7.0, 18.0):
        app.harbor_clock_hour.return_value = hour
        frame(0.75, 0.0)
        horizon = app.setBackgroundColor.call_args.args[:3]
        assert horizon[0] / horizon[2] > midday[0] / midday[2], 'A low sun should warm the horizon'
        assert harbor.sun_angle.getHpr() != midday_sun
    app.harbor_clock_hour.return_value = 22.0
    for t in (40.0, 42.0, 44.0, 46.0):
        frame(t, 2.0)
    assert lights.dusk > 0.95 and not illuminated(('dock', 3)), 'Empty ordinary pier 4 lights up for a mega refit'
    assert illuminated(('access', 0)) and sum(app.setBackgroundColor.call_args.args[:3]) < 0.4 * sum(midday)
    lamps = illuminated(('deep_berth', 3))
    assert len(lamps) == 2 and lights.sectors[1]
    for _, pool in lamps:
        low, high = pool.getTightBounds(harbor.scene_root_node)
        assert 24.545 <= low.x < high.x <= 27.175 and -53.9 <= low.y < high.y < 1.5
        assert 0.815 < low.z < 0.83, 'Task light misses the deep-water pier deck'
    assert game.to_dict() == saved

    # A conventional service boat works on its original pontoon during daylight rain.
    ordinary = app.game = module.Game.load(TESTS / 'saves/storm_engine.json')
    for _ in range(3):
        assert ordinary.advance_day()[0]
    assert ordinary.advance_day({'weather_factor': module.WEATHER_FACTORS['light_rain']})[0]
    assert ordinary.weather == 'light_rain'
    app.harbor_clock_hour.return_value = 12.0
    frame(0.0, 0.0)
    frame(0.5, 0.5)
    assert lights.dusk == 0.0 and illuminated(('dock', 0)) and not illuminated(('deep_berth', 3))


def check(module):
    check_berth_floodlights(module)
    architecture = module._NavalArchitecture
    # In the models the bow points along negative Y. Seen looking forward,
    # green belongs on the negative X side, red on the positive X side.
    red = {'EE5352', 'F66B55', 'E66953', 'D46C53'}
    green = {'63EA88', '53BA88', '66D0A1'}
    civil = naval = 0
    for kind in architecture.MODEL_PALETTE:
        if kind in module.MOTORLESS_BOATS or kind in module.CIVIL_SUBMERSIBLES:
            continue
        afloat = module.BOAT_TYPES.get(kind, {}).get('naval_order', False)
        if afloat:
            naval += 1
            details = module._NavalAfloatDetails(NodePath('Hull'), kind, 1)
            data = details.lamps.node().getGeom(0).getVertexData()
            pos, rgb = (GeomVertexReader(data, key) for key in ('vertex', 'color'))
            vertices = []
            while not pos.isAtEnd():
                color = ''.join(f'{round(c * 255):02X}' for c in tuple(rgb.getData4f())[:3])
                vertices.append((pos.getData3f(), color))
        else:
            civil += 1
            vertices = [(p, color.upper()) for p, _, color in architecture(kind, 4).m.vertices]
        for colors, side in ((red, 1), (green, -1)):
            lens = [p for p, color in vertices if color in colors]
            assert lens and all(side * p.x > 0.0 for p in lens), f'{kind}: light on wrong side'
            if not afloat:
                left, right = min(p.x for p in lens), max(p.x for p in lens)
                front, back = min(p.y for p in lens), max(p.y for p in lens)
                bottom = min(p.z for p in lens)
                assert any(
                    left <= p.x <= right and front <= p.y <= back and abs(p.z - bottom) < 0.001
                    for p, color in vertices
                    if color not in colors
                ), f'{kind}: unsupported sidelight'
    print(f'PASS deep-water and ordinary berth floodlights, plus sidelights on {civil} civil and {naval} naval models')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
