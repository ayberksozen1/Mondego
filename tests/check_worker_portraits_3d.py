"""Check that the worker card frames the complete neutral arms for each uniform."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from panda3d.core import GeomVertexReader, NodePath, Vec4, loadPrcFileData

from verify import TESTS, load_game


def check(module):
    renderer = 'load-display p3headlessgl\n' if sys.platform.startswith('linux') else ''
    loadPrcFileData('portrait-qa', renderer + 'window-type offscreen\nwin-size 960 600\naudio-library-name null')
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        app = module.ShipyardApp()
        try:
            app._install_session(module.Game.new_free_game(seed=42), (), '')
            check_selected_cards(app)
        finally:
            app.destroy()
    print('PASS both complete arms on gloved and bare-handed personnel cards, with stable framing while following')


def check_selected_cards(app):
    empty = NodePath('Omitted for comparison')
    saved = app.game.to_dict()
    for role in ('hull', 'electrical', 'architect', 'visitor'):
        worker = next(person for person in app.yard_staff.crew_panel if person.trade == role and person.duty_assignment)

        def selected_photo(*, redraw=False):
            if redraw:
                app.hud.worker_portraits.clear()
            app.follow_worker(worker.n)
            card = app.hud.layer.find('**/Crew portrait')
            assert app.worker_focus is worker and not card.isEmpty() and not card.isHidden()
            assert tuple(card.getScale()) == (84.0, 1.0, 114.0)
            return card.node()

        photo = selected_photo(redraw=True)
        complete = photo.getGeom(0).getVertexData()
        points = GeomVertexReader(complete, 'vertex')
        while not points.isAtEnd():
            point = points.getData3f()
            assert 0.04 < point.x < 0.96 and -0.96 < point.z < -0.04, ('Portrait outside the card', role, point)
        colors = GeomVertexReader(complete, 'color')
        # A smooth head or sleeve must keep its lighting gradient after projection into the HUD.
        has_gradient = False
        while not colors.isAtEnd():
            a, b, c = (Vec4(colors.getData4f()) for _ in range(3))
            if max((a - b).lengthSquared(), (a - c).lengthSquared()) > 0.0001:
                has_gradient = True
                break
        assert has_gradient, ('Character portrait lost smooth lighting', role)
        hands = worker.part_templates['hands']
        for arm in (0, 1):
            partial = list(hands)
            partial[arm] = (empty, empty)
            with patch.dict(worker.part_templates, hands=partial):
                without_hand = selected_photo(redraw=True).getGeom(0).getVertexData()
                assert complete.getNumRows() - without_hand.getNumRows() >= 30, (role, 'Missing portrait hand', arm)
        with patch.dict(worker.part_templates, forearm=empty):
            without_forearms = selected_photo(redraw=True).getGeom(0).getVertexData()
            assert complete.getNumRows() - without_forearms.getNumRows() >= 30, (role, 'Missing portrait forearms')

        # Following a moving character must keep the same cached identification photo.
        cached = selected_photo(redraw=True)
        worker.pose_worker(0.12, 4.0, True, 'evacuate_pose')
        assert selected_photo() == cached, 'Animation replaced the cached personnel photo'
        refreshed = selected_photo(redraw=True).getGeom(0).getVertexData()
        assert complete.getArray(0).getHandle().getData() == refreshed.getArray(0).getHandle().getData()
    assert app.game.to_dict() == saved


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=TESTS.parent / 'src' / 'mondego.py')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled (omit -O).')
    check(load_game(args.game.resolve()))
