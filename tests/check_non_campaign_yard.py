"""Play a yard started outside a campaign for a week, saving and reopening it after every shift.

`Game(seed, campaign=False)` is the yard the scheduling experiments build on: it opens with the
non-campaign safety baseline and equipment condition, and without the campaign's project
specialists and additional offers.
"""

from pathlib import Path
from tempfile import TemporaryDirectory


def check(module, save_path=None):
    game = module.Game(90, campaign=False)
    assert game.safety_baseline == module.NON_CAMPAIGN_SAFETY_BASELINE != module.CAMPAIGN_SAFETY_BASELINE
    assert 'project_specialists' not in game.to_dict()
    opening = game.weekly_measurements[0]
    assert opening['day'] == 1 and opening['cash'] == game.history[-1]['cash']
    assert opening['safety_factors'][0] == -0.70 * (100.0 - game.maintenance_score)
    condition = game.maintenance
    opening_offers = [offer['type'] for offer in game.offers]
    shifts = []
    with TemporaryDirectory(prefix='mondego-non-campaign-') as directory:
        path = Path(directory) / 'yard.json'
        for day in range(1, 8):
            if day > 1:
                ok, message = game.advance_day()
                assert ok, message
            state = game.to_dict()
            game.save(path)
            game = module.Game.load(path)
            assert game.day == day and game.to_dict() == state
            shifts.append(dict(day=day, cash=game.cash, safety=game.safety_score, condition=game.maintenance))
    return dict(
        format=game.VERSION,
        opening_offers=opening_offers,
        opening_condition=condition,
        opening_safety=opening['safety'],
        weekly_safety=[row['safety'] for row in game.weekly_measurements],
        shifts=shifts,
    )
