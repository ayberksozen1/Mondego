"""Verify planting costs, independent growth and persistence through a campaign."""

from pathlib import Path
from tempfile import TemporaryDirectory


def check(module):
    game_type = module.Game
    game = game_type.new_free_game()
    opening = game.to_dict()
    assert 'planting_days' not in opening
    assert not game_type.from_dict(opening).planting_days
    assert not game.plant_perimeter(2)[0] and game.to_dict() == opening
    assert game.plant_perimeter(1)[0]
    assert game.cash == opening['cash'] - 12000
    assert game.plant_perimeter(2)[0] and game.planting_days == [1, 1]
    # A save with two dated plantings and no tree-removal ledger loads as it was written.
    previous = game.to_dict()
    game = game_type.from_dict(previous)
    assert game.to_dict() == previous and game.planting_days == [1, 1]
    assert game.plant_perimeter(3)[0]
    paid = game.to_dict()
    assert paid['_expense'] == opening['_expense'] + 72000
    for invalid in (1, 2, 3, 4, True, '1'):
        assert not game.plant_perimeter(invalid)[0] and game.to_dict() == paid
    for dates in ([True], [0], [2], [1, 1, 1, 1], '1'):
        try:
            game_type.from_dict(dict(paid, planting_days=dates))
        except ValueError:
            pass
        else:
            raise AssertionError(f'Invalid planting dates accepted: {dates}')
    poor = game_type.new_free_game()
    poor.cash = 11999
    before = poor.to_dict()
    assert not poor.plant_perimeter(1)[0] and poor.to_dict() == before

    game = game_type.new_free_game(mode='developer')
    reserve = game.cash
    assert game.plant_perimeter(1)[0] and game.cash == reserve
    for elapsed in range(64):
        if elapsed == 10:
            assert game.plant_perimeter(2)[0]
            assert game.planting_growth(1) == 0.5 and game.planting_growth(2) == 0.0
        if elapsed == 22:
            assert game.plant_perimeter(3)[0]
            assert game.planting_growth(1) == 1 and game.planting_growth(2) == 0.4
        if elapsed in (14, 32, 63):
            with TemporaryDirectory() as directory:
                path = Path(directory) / 'trees.json'
                game.save(path)
                restored = game_type.load(path)
                assert restored.to_dict() == game.to_dict()
                game = restored
        fractions = (min(1.0, elapsed / 20), min(1.0, max(0, elapsed - 10) / 30), min(1.0, max(0, elapsed - 22) / 40))
        growth = sum(f * tier for f, tier in zip(fractions, (3, 4, 5)))
        capacity = sum(f * rate for f, rate in zip(fractions, (0.10, 0.15, 0.25)))
        assert game.planting_bonus() == round(growth, 2)
        assert game.planting_air_capacity() == round(capacity, 4)
        base = min(game.water_score, game.air_score)
        assert game.environment_score == min(100.0, round(base + game.planting_bonus(), 2))
        air_before = game.air_pollution
        assert game.advance_day()[0]
        row = game.air_day
        load = air_before + row['emitted']
        dispersed = round(load * row['dispersion'], 4)
        expected = round(min(max(0.0, load - dispersed), game.planting_air_capacity()), 4)
        assert row['tree_removal'] == expected
        assert row['removed'] == round(dispersed + expected, 4)
        assert game.air_pollution == round(min(100.0, max(0.0, load - row['removed'])), 3)
    assert game.planting_bonus() == 12.0 and game.planting_air_capacity() == 0.5
    game.pollution = game.air_pollution = 0.0
    assert game.environment_score == 100.0
    # An empty atmosphere has nothing for the canopy to capture.
    game.air_day = game._new_air_day()
    game.fire['started_day'] = 0
    game.utility_day['waste_generated_kwh'] = 0.0
    game._advance_air()
    assert game.air_day['emitted'] == game.air_day['tree_removal'] == game.air_pollution == 0.0
