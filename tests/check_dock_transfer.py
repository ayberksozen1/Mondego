"""Replay a recorded flagship float-out and the corresponding refit gate passage."""

from importlib import import_module
from math import dist, isclose

# Reference geometry in the harbor's world coordinates, in metres.
DOCK_X, DOCK_Y = 47.0, -3.0
GATE_Y, GATE_WIDTH, GATE_DEPTH = -34.8, 13.06, 1.22
BLOCK_TOP, FLOOR, SEA = -3.76, -4.95, 0.002
BERTH = (33.0, -35.0, 0.25)


def _check_passage(sample, cycle, dry, hull, joins=()):
    """Follow the full hull through the gate, including bow entry and stern clearance."""
    previous = sample(0.0)
    occupied = False
    crossings = 0
    for step in range(round(cycle.duration * 20) + 1):
        age = step / 20
        frame = sample(age)
        x, y, z, heading = frame.pose
        assert heading == 0.0, (age, frame)
        assert 0.0 <= frame.flooding <= 1.0 and 0.0 <= frame.opening <= 1.0, (age, frame)
        assert not frame.opening or frame.flooding == 1.0, (age, frame)

        # At the blocks the hull floats with the water only after it lifts off.
        # In the fairway it stays at its berth waterline as the basin drains.
        if (x, y) == dry[:2]:
            water = FLOOR + 0.035 + frame.flooding * (SEA - FLOOR - 0.035)
            expected_z = max(dry[2], BERTH[2] + water - SEA)
        else:
            expected_z = BERTH[2]
        assert isclose(z, expected_z, abs_tol=1e-9), (age, z, expected_z)

        overlaps = (
            abs(x - DOCK_X) <= (GATE_WIDTH + hull['beam']) / 2 and abs(y - GATE_Y) <= (GATE_DEPTH + hull['length']) / 2
        )
        if overlaps or occupied:
            assert frame.opening == 1.0, (age, frame)
        if overlaps and not occupied:
            assert previous.opening == 1.0, (age, previous)
            crossings += 1
        previous, occupied = frame, overlaps
    assert crossings == 1 and not occupied, (crossings, occupied)

    # Probe both sides of the gate and route phase joins independently of frame rate.
    for age in (
        0.0,
        cycle.filled_at,
        cycle.open_start,
        cycle.open_end,
        cycle.close_start,
        cycle.close_end,
        cycle.duration,
        *joins,
    ):
        left, right = sample(age - 1e-6), sample(age + 1e-6)
        assert dist(left.pose, right.pose) < 0.0001, (age, left, right)
        assert abs(left.opening - right.opening) < 0.0001, age
        assert abs(left.flooding - right.flooding) < 0.0001, age

    for age, state in (
        (0.0, (0.0, 0.0)),
        (cycle.filled_at / 2, (0.5, 0.0)),
        (cycle.filled_at, (1.0, 0.0)),
        ((cycle.open_start + cycle.open_end) / 2, (1.0, 0.5)),
        (cycle.open_end, (1.0, 1.0)),
        (cycle.close_start, (1.0, 1.0)),
        ((cycle.close_start + cycle.close_end) / 2, (1.0, 0.5)),
        (cycle.close_end, (1.0, 0.0)),
        ((cycle.close_end + cycle.duration) / 2, (0.5, 0.0)),
        (cycle.duration, (0.0, 0.0)),
    ):
        frame = sample(age)
        assert dist((frame.flooding, frame.opening), state) < 1e-9, (age, frame)


def _position(frame):
    return [round(coord, 3) for coord in frame.pose[:3]]


def check(module, save_path):
    game = module.Game.load(save_path)
    job = game._job(224)
    first_day = game.day
    assert first_day == 328 and job['location'] == 'drydock' and job['mega_build']
    from_bay = job['bay']
    plan = game.mega_float_out_plan(job)
    ok, message = game.advance_day()
    assert ok, message
    job = game._job(job['id'])
    (move,) = [row for row in game.yard_events if row['kind'] == 'float_out' and row['job_id'] == job['id']]
    assert move['day'] == game.day == job['float_out_day'] == plan['day'] == 329
    assert (move['start_hour'], move['end_hour']) == plan['slot']
    assert move['from_bay'] == from_bay and move['bay'] == job['bay'] == module.MEGA_YARD['fitout_berth']
    assert move['location'] == job['location'] == 'dock'

    snapshot = game.to_dict()
    package = type(game).__module__.split('.')[0]
    transfer = import_module(f'{package}.scene.dock_transfer')
    hull = module.BOAT_TYPES[job['type']]
    dry = (DOCK_X, DOCK_Y, BLOCK_TOP + 0.063 * hull['length'])
    wet = (DOCK_X, -72.0, BERTH[2], 0.0)
    station = (wet, DOCK_Y, dry[2])

    def outbound(age):
        return transfer.sample_float_out(age, dry, BERTH, FLOOR, SEA)

    def haul(age):
        return transfer.sample_refit_gate('dry_haul', station, age, FLOOR, SEA)

    cycle = transfer.REFIT_CYCLE
    _check_passage(outbound, transfer.FLOAT_OUT_CYCLE, dry, hull, (7.0, 14.0, 17.3))
    _check_passage(haul, cycle, dry, hull)
    for step in range(round(cycle.duration * 20) + 1):
        age = step / 20
        forward = haul(age)
        reverse = transfer.sample_refit_gate('dry_relaunch', station, cycle.duration - age, FLOOR, SEA)
        assert dist(forward.pose, reverse.pose) < 1e-9, (age, forward, reverse)
        assert isclose(forward.opening, reverse.opening, abs_tol=1e-9), age
        assert isclose(forward.flooding, reverse.flooding, abs_tol=1e-9), age
    assert game.to_dict() == snapshot, 'Sampling transfers changed the saved yard'

    return dict(
        event=dict(
            job_id=move['job_id'],
            vessel=job['type'],
            day=move['day'],
            hours=[move['start_hour'], move['end_hour']],
            from_bay=move['from_bay'],
            bay=move['bay'],
        ),
        float_out=dict(
            on_blocks=_position(outbound(0.0)),
            afloat=_position(outbound(4.0)),
            fairway=_position(outbound(14.0)),
            holding=_position(outbound(17.3)),
            berthed=_position(outbound(21.0)),
        ),
        refit_haul=dict(
            outside=_position(haul(0.0)),
            mid_passage=_position(haul(9.5)),
            over_blocks=_position(haul(13.7)),
            on_blocks=_position(haul(19.0)),
        ),
    )
