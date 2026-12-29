"""Play all six leisure designs through construction and refit with normal shifts."""

from pathlib import Path
from tempfile import TemporaryDirectory

from check_vessel_replay import play_offer, upgraded_yard

DESIGNS = ('picnic_launch_5', 'mahogany_runabout_10', 'reef_cat_14', 'sailing_cat_19', 'gulet_31', 'classic_yacht_47')


def check(module):
    starter = module.Game.new_free_game(seed=42)
    assert [starter.hull_fits(kind) for kind in DESIGNS] == [True] * 3 + [False] * 3
    assert starter.mega_required('classic_yacht_47') and not starter.dry_dock_ready
    for level, kind in ((1, 'sailing_cat_19'), (2, 'gulet_31')):
        assert starter.capacity_shortfalls(kind) == dict.fromkeys(('slipway', 'launch_crane', 'dock'), level)
    with TemporaryDirectory() as temp:
        path = Path(temp)
        starting_yard = path / 'open-yard.json'
        upgraded_yard(module.Game).save(starting_yard)
        for kind in DESIGNS:
            for refit in (False, True):
                yard = module.Game.load(starting_yard)
                assert yard._new_offer(kind, refit=refit)
                play_offer(module.Game, yard, path / 'active-vessel.json', yard.offers[-1]['id'])
