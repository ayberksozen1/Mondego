"""Compare the slipway queue of the experiment yard with a G/G/c queueing approximation.

The scheduling study's rules act through the admission of waiting orders to the slipway's
positions (paper, Section 7.2), so the slipway is a queue with c servers. This check runs the
reduced experiment model of the study on long portfolios whose orders arrive at random
(exponential gaps) and are served first in, first out, with four berths so that a launched hull
always finds a berth. For every order it records when its design is done and it joins the queue
for a slipway position, when it is admitted and when its hull is launched, which frees the
position. From these it measures the arrival rate to the queue, the variability of the gaps, the
mean and variability of the slipway time, the occupancy of the positions and the mean wait, and
sets the wait against the Allen-Cunneen approximation for the G/G/c queue,

    Wq ~ C(c, a) / (c mu - lambda) * (ca2 + cs2) / 2,

where C(c, a) is the Erlang C probability of waiting with offered load a = lambda / mu, and ca2 and
cs2 are the squared coefficients of variation of the gaps between arrivals and of the slipway
times. The slipway time is measured, not assumed, so the check tests the queue and its
admission, not the production model that sets how long a hull takes. The approximation is
exact for M/M/c and is usually within about 10 to 20 % elsewhere for moderate and high loads.

The two positions are not independent servers: every hull on the slipway draws on the one
workforce, so a hull is built more slowly while the other position is busy. The script therefore
also measures the slipway time of hulls whose other position was mostly free and mostly busy,
and sets the wait against a birth-death queue with those two completion rates (state_dependent),
scaled for variability in the same way.

The first tenth of each run's orders, by queue entry, is left out as a warm-up. Each load runs with several seeds;
every seed draws its own portfolio, productivity and weather. A run that runs out of cash is counted (insolvent_runs)
and left out; --opening-cash replaces the scenario's opening cash.

  python experiments/queue_check.py results/queue_check --seeds 1-10 \\
      --scenario experiments/scenarios/seasonal_scheduling.json
"""

import argparse
import csv
import math
import multiprocessing
import random
import statistics
import sys
from importlib import import_module
from pathlib import Path

from common import DEFAULT_GAME, game_version, load_game, seed_list, write_json
from intervals import t95

# Mean gap between order arrivals, in days at real time, and the number of orders at that gap.
LOADS = ((24, 100), (27, 100), (30, 100), (34, 90), (40, 80), (50, 64))
SERVERS = 2
WARM_UP = 0.1

_STATE = {}


def _experiments(game_path):
    if not _STATE:
        module = load_game(game_path)
        _STATE['experiments'] = import_module(module.Game.__module__.split('.')[0] + '.analysis.experiments')
    return _STATE['experiments']


def portfolio(experiments, seed, gap, count, time_scale, ruleset='game'):
    """Orders with exponential gaps of mean `gap` days, of the study's eleven designs drawn at random.

    Under the simulation ruleset a price carries the design's calibrated factor, as in the experiment's own
    portfolios; the draws are the same under either ruleset.
    """
    boat_types = experiments.BOAT_TYPES
    designs = [k for k in experiments.EXPERIMENT_REFERENCE_BOATS if boat_types[k]['yard_tier'] == 0]
    rng = random.Random(f'queue/{seed}/{gap}')
    orders, day = [], 1.0
    for i in range(count):
        if i:
            day += rng.expovariate(1 / gap)
        kind = rng.choice(designs)
        b = boat_types[kind]
        arrival = round(day)
        orders.append(
            dict(
                id=i + 1,
                vessel_type=kind,
                arrival_day=arrival,
                due_day=arrival + round((b['duration'] + rng.randint(-5, 8)) * time_scale),
                price_eur=round(
                    b['price']
                    * (experiments.SIMULATION_PRICE_FACTORS.get(kind, 1.0) if ruleset == 'simulation' else 1.0)
                    * rng.uniform(0.95, 1.08)
                    / 100
                )
                * 100,
            )
        )
    return orders


def erlang_c(servers, load):
    """Probability that an arrival waits in an M/M/c queue with offered load `load` (< servers)."""
    term, total = 1.0, 1.0
    for k in range(1, servers):
        term *= load / k
        total += term
    last = term * load / servers / (1 - load / servers)
    return last / (total + last)


def allen_cunneen(rate, mean_service, ca2, cs2, servers=SERVERS):
    """Mean wait in a G/G/c queue (Allen-Cunneen); None when the queue is not stable."""
    load = rate * mean_service
    if load >= servers:
        return None
    return erlang_c(servers, load) * mean_service / (servers - load) * (ca2 + cs2) / 2


def state_dependent(rate, mean_alone, mean_shared, ca2, cs2, cap=20000):
    """Mean wait and probability of waiting when the two positions share one workforce.

    A birth-death queue in which one hull on the slipway is finished at rate 1 / mean_alone and two
    hulls together at rate 2 / mean_shared, the rates measured when the other position was free and
    when it was busy. The exponential model's wait is scaled by (ca2 + cs2) / 2, as in Allen-Cunneen,
    for the measured variability of the gaps and of the slipway times. None when it is not stable.
    """
    up, one, two = rate, 1 / mean_alone, 2 / mean_shared
    if up >= two:
        return None, None
    p = [1.0]
    for n in range(1, cap):
        p.append(p[-1] * up / (one if n == 1 else two))
        if p[-1] < 1e-15:
            break
    total = sum(p)
    queue = sum((n - 2) * x for n, x in enumerate(p) if n > 2) / total
    waiting = sum(x for n, x in enumerate(p) if n >= 2) / total
    return queue / up * (ca2 + cs2) / 2, waiting


def _run(task):
    game_path, base, seed, gap, count = task
    experiments = _experiments(game_path)
    orders = portfolio(experiments, seed, gap, count, base['time_scale'], base['ruleset'])
    scenario = dict(base, order_portfolio=orders, horizon_days=min(3650, orders[-1]['arrival_day'] + 1200))
    c = experiments._read_scenario(scenario)
    order_portfolio, productivity, calendar = experiments._experiment_inputs(c, seed)
    g, _, _ = experiments._set_up_experiment_yard(c, seed, order_portfolio, productivity, calendar, 'fifo', 4)
    # A launch moves a hull from its slipway position to a berth: record the day it happens by watching the
    # jobs after every shift, which leaves the model's own records and its forecasts untouched.
    launches = {}
    advance = experiments._advance_experiment_shift

    def advance_and_watch(game, calendar_days):
        before = {j['id']: j['location'] for j in game.jobs}
        advance(game, calendar_days)
        for j in game.jobs + game.completed:
            if j['id'] not in launches and before.get(j['id'], 'dock') != 'dock' and j['location'] == 'dock':
                launches[j['id']] = game.day

    experiments._advance_experiment_shift = advance_and_watch
    try:
        experiments._run_experiment_days(g, c, order_portfolio, calendar)
    finally:
        experiments._advance_experiment_shift = advance
    jobs = {j['id']: j for j in g.completed + g.jobs}
    rows = []
    for o in order_portfolio:
        j = jobs.get(o['id'])
        if not j or o['id'] not in launches:
            continue
        rows.append(
            dict(
                entry=j['design_ready_day'],
                admitted=j['accepted_day'],
                launched=launches[o['id']],
            )
        )
    return dict(
        seed=seed,
        gap=gap,
        orders=count,
        delivered=len(g.completed),
        launched=len(rows),
        insolvent=bool(g.bankrupt),
        rows=rows,
    )


def measure(result):
    """Arrival rate, variabilities, slipway time, occupancy and wait of one run after its warm-up.

    Also returns the kept orders with the share of each one's slipway time during which the other
    position was occupied, to show whether a hull is built more slowly when both positions are busy.
    """
    rows = sorted(result['rows'], key=lambda r: r['entry'])
    skip = math.ceil(WARM_UP * len(rows))
    kept = rows[skip:]
    for r in kept:
        days = max(1, r['launched'] - r['admitted'])
        busy = set()
        for other in rows:
            if other is not r:
                busy.update(range(max(r['admitted'], other['admitted']), min(r['launched'], other['launched'])))
        r['shared_share'] = len(busy) / days
        r['service'] = r['launched'] - r['admitted']
        r['wait'] = max(0, r['admitted'] - r['entry'])
    entries = [r['entry'] for r in kept]
    gaps = [b - a for a, b in zip(entries, entries[1:])]
    service = [r['service'] for r in kept]
    waits = [r['wait'] for r in kept]
    mean_gap = statistics.fmean(gaps)
    mean_service = statistics.fmean(service)
    ca2 = statistics.pvariance(gaps) / mean_gap**2
    cs2 = statistics.pvariance(service) / mean_service**2
    span = max(r['launched'] for r in kept) - min(r['admitted'] for r in kept)
    rate = 1 / mean_gap
    predicted = allen_cunneen(rate, mean_service, ca2, cs2)
    row = dict(
        seed=result['seed'],
        gap=result['gap'],
        orders=result['orders'],
        delivered=result['delivered'],
        measured_orders=len(kept),
        mean_gap=round(mean_gap, 3),
        ca2=round(ca2, 4),
        mean_slipway_days=round(mean_service, 3),
        cs2=round(cs2, 4),
        utilisation=round(rate * mean_service / SERVERS, 4),
        occupancy=round(sum(service) / (SERVERS * span), 4),
        share_waiting=round(sum(w > 0 for w in waits) / len(waits), 4),
        erlang_c=round(erlang_c(SERVERS, rate * mean_service), 4) if rate * mean_service < SERVERS else None,
        mean_wait=round(statistics.fmean(waits), 3),
        predicted_wait=round(predicted, 3) if predicted is not None else None,
    )
    return row, kept


def pooled(runs, kept):
    """One load's measures pooled over its seeds, and the G/G/c prediction from the pooled inputs."""
    mean_gap = statistics.fmean(r['mean_gap'] for r in runs)
    ca2 = statistics.fmean(r['ca2'] for r in runs)
    service = [k['service'] for k in kept]
    mean_service = statistics.fmean(service)
    cs2 = statistics.pvariance(service) / mean_service**2
    predicted = allen_cunneen(1 / mean_gap, mean_service, ca2, cs2)
    alone = [k['service'] for k in kept if k['shared_share'] < 0.5]
    shared = [k['service'] for k in kept if k['shared_share'] >= 0.5]
    run_waits = [r['mean_wait'] for r in runs]
    shared_wait, shared_p = (
        state_dependent(1 / mean_gap, statistics.fmean(alone), statistics.fmean(shared), ca2, cs2)
        if alone and shared
        else (None, None)
    )
    return dict(
        runs=len(runs),
        orders=len(kept),
        utilisation=round(mean_service / mean_gap / SERVERS, 3),
        occupancy=round(statistics.fmean(r['occupancy'] for r in runs), 3),
        ca2=round(ca2, 3),
        cs2=round(cs2, 3),
        mean_slipway_days=round(mean_service, 2),
        slipway_days_other_position_free=round(statistics.fmean(alone), 2) if alone else None,
        slipway_days_other_position_busy=round(statistics.fmean(shared), 2) if shared else None,
        share_waiting=round(sum(k['wait'] > 0 for k in kept) / len(kept), 3),
        simulated_wait=round(statistics.fmean(k['wait'] for k in kept), 2),
        simulated_wait_ci=round(half_width(run_waits), 2),
        predicted_wait=round(predicted, 2) if predicted is not None else None,
        ratio=round(statistics.fmean(k['wait'] for k in kept) / predicted, 3) if predicted else None,
        shared_workforce_wait=round(shared_wait, 2) if shared_wait is not None else None,
        shared_workforce_share_waiting=round(shared_p, 3) if shared_p is not None else None,
    )


def half_width(values):
    """Half-width of the 95 % t interval of the mean."""
    n = len(values)
    return t95(n) * statistics.stdev(values) / math.sqrt(n) if n > 1 else 0.0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('out', type=Path, help='directory for runs.csv and summary.json')
    parser.add_argument('--seeds', type=seed_list, default=list(range(1, 11)), help='seeds, e.g. 1-10')
    parser.add_argument('--scenario', type=Path, required=True, help='scenario JSON, as for --experiment')
    parser.add_argument(
        '--gaps',
        default=None,
        help='mean gaps in days, e.g. 24,30,40 or 46,56,70 (default: the loads of the game ruleset)',
    )
    parser.add_argument('--jobs', type=int, default=multiprocessing.cpu_count(), help='worker processes')
    parser.add_argument(
        '--opening-cash',
        type=float,
        default=None,
        help="opening cash in euros in place of the scenario's, e.g. 1000000000",
    )
    parser.add_argument('--game', default=str(DEFAULT_GAME), help='game launcher or single-file release')
    args = parser.parse_args(argv)
    module = load_game(args.game)
    experiments = import_module(module.Game.__module__.split('.')[0] + '.analysis.experiments')
    import json

    raw = json.loads(args.scenario.read_text(encoding='utf-8-sig'))
    if args.opening_cash is not None:
        raw['opening_cash_eur'] = args.opening_cash
    base = experiments._read_scenario(raw)
    # A gap outside LOADS gets as many orders as fill about 3,200 days, as the longer loads do; the simulation
    # ruleset's longer slipway times need longer gaps for the same utilisations.
    loads = (
        LOADS
        if args.gaps is None
        else [
            (g, dict(LOADS).get(g, min(100, round(3200 / g)))) for g in sorted({int(x) for x in args.gaps.split(',')})
        ]
    )
    tasks = [(args.game, base, seed, gap, count) for gap, count in loads for seed in args.seeds]
    with multiprocessing.Pool(args.jobs) as pool:
        results = pool.map(_run, tasks)
    # A run that ran out of cash stopped admitting and launching hulls, so its queue is not the one modelled: it is
    # counted and left out (--opening-cash gives runs with ample cash).
    insolvent = [r for r in results if r['insolvent']]
    measured = [measure(r) for r in results if not r['insolvent']]
    runs = [row for row, _ in measured]
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / 'runs.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(runs[0]))
        writer.writeheader()
        writer.writerows(runs)
    summary = []
    for gap, _ in loads:
        mine = [(row, kept) for row, kept in measured if row['gap'] == gap]
        lost = sum(r['gap'] == gap for r in insolvent)
        summary.append(
            dict(
                gap=gap, insolvent_runs=lost, **pooled([row for row, _ in mine], [k for _, kept in mine for k in kept])
            )
            if mine
            else dict(gap=gap, insolvent_runs=lost, runs=0)
        )
    write_json(
        args.out / 'summary.json',
        dict(
            version=game_version(module),
            scenario=args.scenario.name,
            opening_cash_eur=base['opening_cash_eur'],
            seeds=args.seeds,
            servers=SERVERS,
            rule='fifo',
            berths=4,
            warm_up=WARM_UP,
            unstable_runs=sum(r['predicted_wait'] is None for r in runs),
            insolvent_runs=len(insolvent),
            loads=summary,
        ),
    )
    for row in summary:
        print(row)
    return 0


if __name__ == '__main__':
    sys.exit(main())
