"""Replay a fire over a shift change and a worker absence in a normal campaign."""

from signing import module_without_design, sign_and_place


def check(module):
    # The fire falls on fixed days from the signing day, so the hull starts at once.
    module = module_without_design(module)
    game = module.Game.new_free_game(seed=92)
    job = next(item['id'] for item in game.offers if item['type'] == 'service')
    assert sign_and_place(game, job)[0] and game.assign_engineer(job)[0] and game.assign_workers(job, 3)[0]
    assert game.set_shift('intensive')[0] and game.set_policy('safety', 'reduced')[0]
    for _ in range(4):
        assert game.advance_day()[0]

    for day, shift, present, hours in ((5, 'intensive', 3, 10), (6, 'economy', 2, 6), (7, 'normal', 2, 8)):
        assert game.day == day and game.shift == shift and game.fire_days_remaining()
        available = sum(game.present_crew(game._job(job)).values())
        lost = game.safety_ledger[-1]['lost_hours']
        assert available == present and game.crane_shift_hours() == hours
        assert lost == present * hours, (day, shift, present, hours, lost)
        game = module.Game.from_dict(game.to_dict())
        if day < 7:
            assert game.set_shift('economy' if day == 5 else 'normal')[0] and game.advance_day()[0]
