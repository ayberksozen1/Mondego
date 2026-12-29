"""Verify the yearly workforce of the single-yard replay (experiments/calibration/replay_yard.py): when a new year's
workforce is lower than the crews in place, the crews are released first, so no shift runs with more workers assigned
than the year's workforce; and the year is that of the shift being staffed, day d + 1, dated start + d."""

import datetime as dt
import sys
from pathlib import Path

CALIBRATION = Path(__file__).resolve().parents[1] / 'experiments' / 'calibration'


class Yard:
    """The part of a game the wrapper uses. Like the game, it refuses to take workers off a hull while fewer workers
    are free than are removed."""

    def __init__(self, workers):
        self.day = 0
        self.workers = workers
        self.specialists = self._split_staff(workers)
        self.jobs = [dict(id=i, status='active', workers=0) for i in (1, 2, 3)]
        self.refused = 0

    @staticmethod
    def _split_staff(workers):
        return {'welder': workers}

    def free_workers(self):
        return self.workers - sum(j['workers'] for j in self.jobs)

    def assign_workers(self, job_id, delta):
        job = next(j for j in self.jobs if j['id'] == job_id)
        if job['workers'] + delta < 0 or delta > self.free_workers():
            self.refused += 1
            return False, 'refused'
        job['workers'] += delta
        return True, ''


def assign_all(g):
    """The experiment's daily rule in short: release every crew, then hand out the workforce one at a time."""
    for j in g.jobs:
        if j['workers']:
            g.assign_workers(j['id'], -j['workers'])
    for i in range(g.workers):
        g.assign_workers(g.jobs[i % len(g.jobs)]['id'], 1)


def check(module):
    sys.path.insert(0, str(CALIBRATION))
    try:
        from replay_yard import _with_workforce
    finally:
        sys.path.remove(str(CALIBRATION))
    start = dt.date(2018, 12, 30)
    schedule = {2018: 24, 2019: 12, 2020: 15}
    wrapped = _with_workforce(assign_all, schedule, start)
    g = Yard(24)
    staffed = {}
    for day in range(4):
        g.day = day
        wrapped(g)
        shift = start + dt.timedelta(days=day)  # the shift of day d + 1
        staffed[shift] = sum(j['workers'] for j in g.jobs)
        assert staffed[shift] <= g.workers, (shift, staffed[shift], g.workers)
    assert g.refused == 0, f'{g.refused} crew changes refused'
    assert staffed == {
        dt.date(2018, 12, 30): 24,
        dt.date(2018, 12, 31): 24,
        dt.date(2019, 1, 1): 12,
        dt.date(2019, 1, 2): 12,
    }, staffed
    # A closure year's spread is read on the same shift date.
    spread = {dt.date(2019, 1, 2): 16}
    g = Yard(24)
    wrapped = _with_workforce(assign_all, schedule, start, spread)
    for day in range(4):
        g.day = day
        wrapped(g)
    assert g.workers == 16 and sum(j['workers'] for j in g.jobs) == 16 and g.refused == 0
