"""Verify that hiring public relations gives one bounded environmental correction window."""


def pollute_all_basins(game):
    game.zones = dict.fromkeys(game.zones, 95.0)
    game.pollution = 95.0


def check(module):
    role = 'public_relations'
    for grade, days in ((None, 0), ('graduate', 1), ('specialist', 2), ('senior', 2), ('lead', 3)):
        game = module.Game.new_free_game()
        if grade:
            assert game.public_relations_grace_days(grade) == days
            assert game.hire_admin(role, grade)[0]
        assert game.public_relations_grace_days() == days
        pollute_all_basins(game)
        assert game.advance_day()[0]
        first_due = game.day + 5 + days
        assert game.inspection['deadline'] == first_due
        assert game.inspection.get('pr_grace_days', 0) == days
        if days:
            assert str(first_due) in game.environment_notice()
            assert f'{days} extra day' in game.protection_events[-1]['text']
            assert game.release_admin(role)[0]
        assert game.hire_admin(role, 'lead')[0]
        saved = game.to_dict()
        game = module.Game.from_dict(saved)
        assert saved == game.to_dict()
        while game.day < first_due - 1:
            assert game.advance_day()[0]
            assert game.inspection['fines'] == 0 and game.inspection['deadline'] == first_due
        for count, cumulative in ((1, 35000), (2, 125000), (3, 350000)):
            while game.day < first_due + (count - 1) * 5:
                assert game.advance_day()[0]
            assert game.inspection['fines'] == count and game.inspection['total'] == cumulative
            assert 'pr_grace_days' not in game.inspection
        assert game.inspection['closed']

    game = module.Game.new_free_game()
    assert game.hire_admin(role)[0]
    pollute_all_basins(game)
    assert game.advance_day()[0]
    for area in game.zones:
        while game.zones[area] > 45:
            assert game.clean_zone(area)[0]
    assert game.advance_day()[0]
    assert game.inspection['deadline'] == 0 and 'pr_grace_days' not in game.inspection
    pollute_all_basins(game)
    assert game.advance_day()[0]
    assert game.inspection['fines'] == 0 and game.inspection['deadline'] == game.day + 7
