"""Replay a booked short shift, priority freight and the return to regular production."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from signing import module_without_design, sign_and_place


def _succeed(action):
    ok, message = action
    assert ok, message


def _reopen(module, game, path):
    game.save(path)
    restored = module.Game.load(path)
    assert restored.to_dict() == game.to_dict(), f'Reload changed day {game.day}'
    return restored


def _digest(game):
    data = json.dumps(game.to_dict(), sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


def check(module, save_path):
    # The scenario is timed from the signing day, so its hulls start on their berths at once.
    module = module_without_design(module)
    game = module.Game.load(save_path)
    (offer,) = [offer for offer in game.offers if offer['type'] == 'electric_taxi']
    project = offer['id']
    start_day, regular, override = game.day, game.shift, 'economy'
    _succeed(sign_and_place(game, project))
    _succeed(game.hire_engineer(project))
    _succeed(game.assign_engineer(project))
    _succeed(game.assign_workers(project, 3))
    _succeed(game.buy_stage_materials(project))

    before = game.to_dict()
    plan = game.combined_plan_preview(project, override)
    assert game.to_dict() == before, 'Combined shift and freight forecast changed the live yard'
    quote = plan['quote']
    assert quote['priority_day'] == start_day + 1 < quote['wait_day']
    _succeed(game.apply_combined_plan(project, override, quote['shipment'], plan['revision']))
    assert game.day == start_day and game.shift == regular and game.scheduled_shift == override

    days = []
    with TemporaryDirectory(prefix='mondego-shift-') as directory:
        path = Path(directory) / 'campaign.json'
        game = _reopen(module, game, path)
        before = game.to_dict()
        preview = game.shift_preview(regular)
        assert game.to_dict() == before, 'Shift forecast changed the booked yard'
        assert preview['next_day'] == start_day + 1
        assert preview['current']['shift'] == override and preview['candidate']['shift'] == regular
        booked_hours = game.crane_shift_hours(start_day + 1)
        regular_hours = game.crane_shift_hours(start_day + 2)
        assert booked_hours < regular_hours
        job = game._job(project)
        booked_pay = game._forecast_job_wages(job, 1)
        two_shifts_pay = game._forecast_job_wages(job, 2)
        second_shift_pay = game._forecast_job_wages(job, 1, first_day=start_day + 2)
        assert game.to_dict() == before, 'Quoting project wages changed the live booking'

        for offset in range(1, 11):
            job = next(job for job in game.jobs if job['id'] == project)
            wages_before = job['costs']['wages']
            regular_wages = game.job_wages(job, day=game.day + 1)
            _succeed(game.advance_day())
            assert game.day == start_day + offset and game.shift == regular
            assert 'scheduled_shift' not in vars(game), f'Booking survived day {game.day}'
            recap = game.shift_recap
            row = next(row for row in recap['jobs'] if row['id'] == project)
            wages = round(job['costs']['wages'] - wages_before, 2)
            assert recap['day'] == game.day
            if offset == 1:
                assert wages == booked_pay < regular_wages and recap['crane_available'] == booked_hours
                assert row['reason'] == 'production' and row['work_hours'] > 0
                game = _reopen(module, game, path)
            else:
                assert wages == regular_wages and recap['crane_available'] == regular_hours
                if offset == 2:
                    assert wages == second_shift_pay and booked_pay + wages == two_shifts_pay
            days.append(
                dict(
                    day=game.day,
                    cash=game.cash,
                    weather=game.weather,
                    tide=game.current,
                    crane_hours=recap['crane_available'],
                    project_wages=wages,
                    work_hours=row['work_hours'],
                    state_sha256=_digest(game),
                )
            )

    (receipt,) = [row for row in game.supply_receipts if row.get('job_id') == project and row['key'] == quote['key']]
    assert receipt['day'] == quote['priority_day'] and receipt['accepted'] == quote['quantity']
    return dict(
        seed=game.seed,
        start_day=start_day,
        project=project,
        regular_shift=regular,
        booked_shift=override,
        scheduled_arrival=quote['wait_day'],
        freight_fee=quote['fee'],
        receipt=receipt,
        forecast_payroll=dict(booked=preview['current']['yard_payroll'], regular=preview['candidate']['yard_payroll']),
        days=days,
    )
