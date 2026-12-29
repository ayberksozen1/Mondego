"""Replay one real yard's order book in the simulated yard and score it.

Each hull of the yard is built as the catalogue design nearest to it in log length among those of its role and hull
material, with its work content and quoted period scaled so that its one-order prediction is that of validate.py.
Orders arrive on their contract dates and are dispatched by the scheduling study's yard, so that they wait for each
other at its shared slipway, crane, berths and crew. A hull's simulated contract-to-delivery period is the median over
the replications.

  python experiments/calibration/replay_yard.py experiments/data/yard_replay_Y.csv Y1 OUT \
      [--slipways 2] [--rule fifo] [--seeds 1-30] [--workers 4] [--ruleset simulation [--crew-per-metre 0.54]]
      [--in-progress full|remaining|left-out] [--refits REFITS.csv]
      [--workforce-profile OSHA.csv --workforce-measure hours|employees [--production-share SHARE.csv]]
      [--work-week 5 [--keep-work-content]] [--closure 2020-03-21:2020-04-03 [--closure-keep-work]]
      [--workforce-from 2019 [--workforce-from-mode hold|renormalise]]

With --ruleset simulation one hull takes at most its crew limit, worked out from the length of the design it is built
as. --in-progress sets how a hull ordered before the replay's first day enters: with all of its work (full), with the
share still to do on the first day (remaining), or not at all (left-out, a bound). --refits adds the yard's reported
refits as refit orders: afloat at an outfitting berth, as the model's refit of the nearest design of the vessel's
role, with the model's own refit work; they are not scored. --workforce-profile makes the production workforce follow
the yard's yearly labour from its OSHA filings, kept at the study's 18 workers on average over 2017-2025;
--production-share multiplies each year's labour by a production-worker share first. --work-week 5 closes the yard on
Saturdays and Sundays and multiplies the work of every stage of every hull by 5/7, so that the work per week is
unchanged (the time scale and the work content were set on calendar days); --keep-work-content leaves the work as it
is, a check of counting the days without work twice. --closure closes the yard on the days from START to END
inclusive; with --closure-keep-work the worker-days of that year stay those of the profile, spread over the days the
yard is open. --workforce-from uses the labour records from that year on: the years before it take its workforce
(hold), or the profile is also scaled to 18 on average over those years alone (renormalise).
"""

import argparse
import copy
import csv
import datetime as dt
import json
import math
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from compare_open_data import agreement, material_of
from validate import candidates, catalogue, interpolate, role_of

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import DEFAULT_GAME, REPOSITORY, load_game, seed_list

SCENARIO = REPOSITORY / 'experiments' / 'scenarios' / 'seasonal_scheduling.json'
WINDOW_DAYS = 3400  # the replay starts this many days before the yard's latest collected delivery
HORIZON_DAYS = 3650  # the model's longest run
MAX_ORDERS = 100  # the model's largest fixed portfolio
WARM_UP_DAYS = 365  # a scored hull's contract falls at least this long after the start
BERTHS = 3
OPENING_CASH_EUR = 1.0e9  # the yard's finances are not part of the test
RUN_FIELDS = (
    'outcome',
    'delivered',
    'pending',
    'slipway_utilization_pct',
    'berth_utilization_pct',
    'crane_utilization_pct',
    'cash_flow_without_subsidies_eur',
)
TYPE_CODES = {
    'search and rescue': 'sar',
    'research and survey': 'survey_research',
    'buoy tender': 'buoy_tender',
    'crew transfer': 'crew_transfer',
}

_MODULES = {}


def _date(text):
    return dt.date.fromisoformat(text) if text else None


def modules():
    """The loaded game and the catalogue and experiment modules of its package (loaded once per process)."""
    if not _MODULES:
        game = load_game(DEFAULT_GAME)
        package = game.Game.__module__.split('.')[0]
        _MODULES.update(
            game=game,
            vessels=__import__(package + '.catalogs.vessels', fromlist=['x']),
            experiments=__import__(package + '.analysis.experiments', fromlist=['x']),
        )
    return _MODULES


def read_records(path, yard):
    with open(path, newline='', encoding='utf-8') as fh:
        rows = [r for r in csv.DictReader(fh) if r['yard'] == yard]
    for r in rows:
        r['type_class'] = TYPE_CODES.get(r['type_class'], r['type_class'])
        r['group'] = 'E'  # role by operator, as for group E (government as group A)
        # A stated date first, otherwise the date the event was first reported.
        r['contract'] = r['contract_date'] or r.get('contract_announced_on', '')
        r['delivery'] = r['delivery_date'] or r.get('delivery_reported_on', '')
        r['announced'] = (r['contract'] and not r['contract_date']) or (r['delivery'] and not r['delivery_date'])
    return rows


def _buildable(design):
    facilities = __import__(
        modules()['game'].Game.__module__.split('.')[0] + '.catalogs.facilities', fromlist=['YARD_CAPACITY_TIERS']
    )
    return all(facilities._minimum_yard_capacity(design, key) is not None for key in facilities.YARD_CAPACITY_TIERS)


def match_design(record, designs, time_scale):
    """The nearest design of the record's pool, the scale factor to its interpolated quoted period, and its
    prediction."""
    role, material, length = role_of(record), material_of(record['hull_material']), float(record['length_m'])
    pool = candidates(designs, role, material)
    quoted = interpolate(pool, length, 'quoted_calibrated')
    # The nearest design that the study yard can build on its slipway.
    buildable = [d for d in pool if _buildable(d['design'])] or [d for d in designs if _buildable(d['design'])]
    nearest = min(buildable, key=lambda d: (abs(math.log(d['length_m']) - math.log(length)), d['length_m']))
    return dict(
        design=nearest['design'],
        smaller_than_hull=nearest['design']
        != min(pool, key=lambda d: (abs(math.log(d['length_m']) - math.log(length)), d['length_m']))['design'],
        factor=quoted / nearest['quoted_calibrated'],
        quoted=quoted,
        predicted_contract_to_delivery=quoted * time_scale,
    )


def scaled_design(base, factor, label):
    """A copy of a catalogue design with its work content, quoted period and price multiplied by factor."""
    boat = copy.deepcopy(base)
    boat['name'] = f'{base["name"]} ({label})'
    boat['duration'] = round(base['duration'] * factor, 2)
    boat['price'] = round(base['price'] * factor, -2)
    for stage in boat['stages']:
        stage['effort'] = round(stage['effort'] * factor, 3)
    return boat


def in_progress_share(order_date, delivery, start):
    """The share of a hull's work still to do on the replay's first day, taken as the share of its period from order
    to delivery that falls on or after that day (progress linear in calendar time)."""
    if not delivery or order_date >= start:
        return 1.0
    period = (delivery - order_date).days
    return min(1.0, max((delivery - start).days, 1) / max(period, 1))


def read_refits(path):
    """The yard's reported refits, as records the role and design matching can read."""
    with open(path, newline='', encoding='utf-8') as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        r.update(record_id=r['refit_id'], group='E', customer='', notes='', contract='', start_date='', delivery='')
        r['announced'] = False
    return rows


def refit_orders(refits, designs, time_scale, start, first_id):
    """Refit orders on the replay's day scale: the model's refit of the nearest design of the vessel's role in log
    length; arrival on the reported arrival, or on the reported redelivery less the model's refit period."""
    profiles = modules()['vessels'].REFIT_PROFILES
    orders = []
    for i, r in enumerate(refits):
        pool = [d for d in candidates(designs, role_of(r), material_of(r['hull_material'])) if d['design'] in profiles]
        length = float(r['length_m'])
        design = min(pool, key=lambda d: (abs(math.log(d['length_m']) - math.log(length)), d['length_m']))['design']
        period = profiles[design]['duration'] * time_scale
        if r['arrival_date']:
            arrival_date = _date(r['arrival_date'])
        else:
            arrival_date = _date(r['redelivery_reported_on']) - dt.timedelta(days=round(period))
        arrival = max(1, (arrival_date - start).days + 1)
        orders.append(
            dict(
                record=r,
                id=first_id + i,
                arrival_day=arrival,
                due_day=arrival + round(period),
                scored=False,
                refit=True,
                design=design,
                vessel_type=design,
                factor=1.0,
                smaller_than_hull=False,
                quoted=period,
                predicted_contract_to_delivery=period,
                in_progress_share=1.0,
            )
        )
    return orders


def build_replay(records, designs, time_scale, in_progress='full'):
    """The hulls that enter the replay, with arrival and due days, and the replay's start date."""
    deliveries = [_date(r['delivery']) for r in records if r['delivery']]
    if not deliveries:
        raise ValueError('no delivery dates')
    start = max(deliveries) - dt.timedelta(days=WINDOW_DAYS)
    left_out = []
    while True:
        hulls = []
        for r in records:
            contract, delivery = _date(r['contract']), _date(r['delivery'])
            if not r['length_m']:
                left_out.append((r['record_id'], 'no length'))
                continue
            if delivery and delivery < start:
                continue
            if not contract and not delivery:
                left_out.append((r['record_id'], 'neither a contract nor a delivery date'))
                continue
            m = match_design(r, designs, time_scale)
            if contract:
                arrival_date = contract
            else:
                arrival_date = delivery - dt.timedelta(days=round(m['predicted_contract_to_delivery']))
            share = 1.0
            if in_progress != 'full' and arrival_date < start:
                if in_progress == 'left-out':
                    left_out.append((r['record_id'], 'in the yard when the replay opens (decision 47 bound)'))
                    continue
                share = in_progress_share(arrival_date, delivery, start)
                m['factor'] *= share
            arrival = max(1, (arrival_date - start).days + 1)
            due_date = _date(r.get('contractual_delivery_date', ''))
            due = (
                (due_date - start).days + 1
                if due_date
                else arrival + round(m['predicted_contract_to_delivery'] * share)
            )
            scored = bool(contract and delivery and (contract - start).days >= WARM_UP_DAYS)
            hulls.append(
                dict(
                    record=r,
                    arrival_day=arrival,
                    due_day=max(arrival, due),
                    scored=scored,
                    in_progress_share=share,
                    **m,
                )
            )
        if len(hulls) <= MAX_ORDERS:
            break
        # Too many orders for the model: start later, past the earliest delivery still in the window.
        start = min(d for d in deliveries if d >= start) + dt.timedelta(days=1)
        left_out = []
    hulls.sort(key=lambda h: (h['arrival_day'], h['record']['record_id']))
    for i, h in enumerate(hulls, 1):
        h['id'] = i
    return hulls, start, sorted(set(left_out))


def _register_alias(base, key):
    """Give a new design key every per-design entry that the package's catalogues keep for its base design.

    The catalogues derive tables from BOAT_TYPES when they are imported (process steps, trial profiles, sets of
    designs), so a design added afterwards is copied into each module-level dict and set that holds its base."""
    package = modules()['game'].Game.__module__.split('.')[0]
    package_modules = [m for name, m in list(sys.modules.items()) if name == package or name.startswith(package + '.')]
    seen, replaced = set(), {}
    for module in package_modules:
        for value in list(vars(module).values()):
            if isinstance(value, dict) and base in value and id(value) not in seen and key not in value:
                seen.add(id(value))
                value[key] = copy.deepcopy(value[base])
            elif isinstance(value, set) and base in value:
                value.add(key)
            elif isinstance(value, frozenset) and base in value:
                replaced.setdefault(id(value), (value, value | {key}))
    for module in package_modules:
        for name, value in list(vars(module).items()):
            if isinstance(value, frozenset) and id(value) in replaced and replaced[id(value)][0] is value:
                setattr(module, name, replaced[id(value)][1])


def read_production_share(path):
    """A production-worker share by calendar year."""
    with open(path, newline='', encoding='utf-8') as fh:
        return {int(r['year']): float(r['production_share']) for r in csv.DictReader(fh)}


def workforce_by_year(
    path, measure, mean_workers=18, first=2017, last=2025, share=None, records_from=None, from_mode='hold'
):
    """The production workforce of each calendar year, 18 x the year's labour / its 2017-2025 mean, rounded to the
    nearest whole worker (halves to even) and held within the model's 1 to 30; later years keep the last year's value.
    With share each year's labour is first multiplied by that year's share; years after the share's last take its
    last. With records_from the years before it take that year's workforce; with from_mode 'renormalise' the mean is
    also taken over the years from records_from alone."""
    column = 'total_hours_worked' if measure == 'hours' else 'annual_average_employees'
    with open(path, newline='', encoding='utf-8') as fh:
        labour = {int(r['year']): float(r[column]) for r in csv.DictReader(fh)}
    if share:
        labour = {y: v * share[min(max(y, min(share)), max(share))] for y, v in labour.items()}
    scaled_from = records_from if records_from and from_mode == 'renormalise' else first
    years = [y for y in range(scaled_from, last + 1) if y in labour]
    mean = statistics.fmean(labour[y] for y in years)
    schedule = {y: min(30, max(1, round(mean_workers * labour[y] / mean))) for y in years}
    if records_from:
        schedule.update(dict.fromkeys(range(first, records_from), schedule[records_from]))
    return dict(sorted(schedule.items()))


def closure_spread(schedule, closure):
    """Whole workers for each open day of the closure's year, so that the year's worker-days are those of the schedule
    without the closure: the year's workers, plus one on an evenly spaced share of the open days."""
    first, last = closure
    year = first.year
    base = schedule[min(max(year, min(schedule)), max(schedule))]
    days = [
        dt.date(year, 1, 1) + dt.timedelta(days=i) for i in range((dt.date(year + 1, 1, 1) - dt.date(year, 1, 1)).days)
    ]
    open_days = [d for d in days if not first <= d <= last]
    extra = base * (len(days) - len(open_days))
    return {
        d: min(30, base + (k + 1) * extra // len(open_days) - k * extra // len(open_days))
        for k, d in enumerate(open_days)
    }


def _with_workforce(assign, schedule, start, spread=None):
    """Wrap the daily crew assignment so that the workforce of the next shift's calendar year is in place first;
    spread gives the workforce of each shift date that it lists. Crews are assigned on day d for the shift of day d +
    1, dated start + d."""
    last = max(schedule)

    def assign_with_workforce(g):
        shift_date = start + dt.timedelta(days=g.day)
        workers = schedule[min(max(shift_date.year, min(schedule)), last)]
        if spread:
            workers = spread.get(shift_date, workers)
        if g.workers != workers:
            # Release the crews first: the game refuses to take workers off a hull while fewer are free than are
            # removed, which a lower workforce would cause.
            for job in g.jobs:
                if job['status'] == 'active' and job['workers']:
                    ok, reason = g.assign_workers(job['id'], -job['workers'])
                    if not ok:
                        raise RuntimeError(reason)
            g.workers = workers
            g.specialists = g._split_staff(workers)
        return assign(g)

    return assign_with_workforce


WEEKEND_STOP = 'No shift on Saturdays and Sundays (five-day week, decision 51).'
CLOSURE_STOP = 'The yard is closed (decision 52).'


def _with_stop_days(advance_events, start, weekends, closure):
    """Wrap the day's industrial events so that a Saturday or Sunday (with weekends) and each day of closure, a
    (first, last) pair of dates, is a day without a shift. Day d of the replay is the start + d - 1; the game has
    already moved to the new day when it opens the shift."""

    def advance_with_stop_days(g, forcing):
        stop = advance_events(g, forcing)
        if stop:
            return stop
        date = start + dt.timedelta(days=g.day - 1)
        if closure and closure[0] <= date <= closure[1]:
            return CLOSURE_STOP
        if weekends and date.weekday() >= 5:
            return WEEKEND_STOP
        return stop

    return advance_with_stop_days


def _with_week_work(project_stages, share):
    """Wrap a hull's stages so that each stage's work is multiplied by share (5/7 for a five-day week)."""

    def stages_of_week(job):
        return tuple(dict(stage, effort=round(stage['effort'] * share, 2)) for stage in project_stages(job))

    return stages_of_week


def _apply_calendar(start, work_week, keep_work_content, closure):
    """Install the five-day week and the closure in this worker process (each process runs one configuration)."""
    game = modules()['game'].Game
    if not hasattr(game, '_advance_industrial_events_unpatched'):
        game._advance_industrial_events_unpatched = game._advance_industrial_events
        game._advance_industrial_events = _with_stop_days(
            game._advance_industrial_events_unpatched, start, work_week == 5, closure
        )
    if work_week == 5 and not keep_work_content and not hasattr(game, '_project_stages_unpatched'):
        game._project_stages_unpatched = staticmethod(game.project_stages)
        game.project_stages = staticmethod(_with_week_work(game._project_stages_unpatched, 5 / 7))


def _install_designs(hulls):
    vessels = modules()['vessels']
    for h in hulls:
        if h.get('refit'):
            continue
        key = f'replay_{h["id"]}'
        _register_alias(h['design'], key)
        vessels.BOAT_TYPES[key] = scaled_design(vessels.BOAT_TYPES[h['design']], h['factor'], h['record']['record_id'])
        h['vessel_type'] = key


def _scenario(hulls, slipways, yard_workers=None):
    c = json.loads(SCENARIO.read_text(encoding='utf-8'))
    c['name'] = "Replay of one yard's order book"
    c['source'] = 'Contract dates of a real yard (PROTOCOL.md, decision 10); designs scaled from the catalogue'
    c['horizon_days'] = HORIZON_DAYS
    c['slipways'] = slipways
    # One fabrication station per slipway position, as in the study (two) and its variant with three; the model allows
    # at most three stations, so four positions share three.
    c['workshops'] = dict(c['workshops'], fabrication=min(slipways, 3))
    if yard_workers is not None:
        c['workers'] = yard_workers
    c['order_portfolio'] = [
        dict(
            id=h['id'],
            vessel_type=h['vessel_type'],
            arrival_day=h['arrival_day'],
            due_day=h['due_day'],
            price_eur=(modules()['vessels'].REFIT_PROFILES if h.get('refit') else modules()['vessels'].BOAT_TYPES)[
                h['vessel_type']
            ]['price'],
        )
        for h in hulls
    ]
    return c


def _run_seed(task):
    (
        hulls,
        slipways,
        rule,
        seed,
        opening_cash,
        time_scale,
        ruleset,
        crew_per_metre,
        yard_workers,
        schedule,
        start,
        work_week,
        keep_work_content,
        closure,
        spread,
    ) = task
    _install_designs(hulls)
    experiments = modules()['experiments']
    if work_week == 5 or closure:
        _apply_calendar(start, work_week, keep_work_content, closure)
    if schedule:
        # Each worker process runs one configuration, so the patch stays within it.
        if not hasattr(experiments, '_assign_experiment_crew_unpatched'):
            experiments._assign_experiment_crew_unpatched = experiments._assign_experiment_crew
        experiments._assign_experiment_crew = _with_workforce(
            experiments._assign_experiment_crew_unpatched, schedule, start, spread
        )
    c = _scenario(hulls, slipways, yard_workers)
    if opening_cash:
        c['opening_cash_eur'] = opening_cash
    if time_scale:
        c['time_scale'] = time_scale
    c['ruleset'] = ruleset
    c['hull_crew_per_metre'] = crew_per_metre
    c = experiments._read_scenario(c)
    # A fixed portfolio's rows name no refits when they are checked; the refits are marked afterwards.
    refit_ids = {h['id'] for h in hulls if h.get('refit')}
    for row in c['order_portfolio']:
        if row['id'] in refit_ids:
            row['refit'] = True
    portfolio, productivity, calendar = experiments._experiment_inputs(c, seed)
    row, orders = experiments._simulate_experiment_case(c, seed, portfolio, productivity, calendar, rule, BERTHS)
    return dict(
        seed=seed,
        run={k: row.get(k) for k in RUN_FIELDS},
        orders=[dict(id=o['id'], accepted_day=o['accepted_day'], delivery_day=o['delivery_day']) for o in orders],
    )


def _median_absolute_log_ratio(model, observed):
    return statistics.median(abs(math.log(m / o)) for m, o in zip(model, observed))


def score(rows):
    """The agreement measures for the replay and for the one-order prediction on the same scored hulls."""
    result = {}
    subsets = (
        ('all', rows),
        ('without_earlier_collection', [r for r in rows if not r['earlier']]),
        ('stated_dates_only', [r for r in rows if not r['announced']]),
    )
    for label, subset in subsets:
        scored = [r for r in subset if r['scored']]
        if len(scored) < 3:
            result[label] = dict(n=len(scored))
            continue
        observed = [r['observed_contract_to_delivery'] for r in scored]
        entry = {}
        for version, key in (
            ('replay', 'simulated_contract_to_delivery'),
            ('one_order', 'one_order_contract_to_delivery'),
        ):
            model = [r[key] for r in scored]
            m = agreement(model, observed)
            m['median_abs_log_ratio'] = _median_absolute_log_ratio(model, observed)
            m['agreement'] = 0.8 <= m['median_ratio'] <= 1.25 and m['spearman'] >= 0.5
            entry[version] = m
        entry['replay_adds'] = (
            entry['replay']['spearman'] > entry['one_order']['spearman']
            and entry['replay']['median_abs_log_ratio'] < entry['one_order']['median_abs_log_ratio']
        )
        with_start = [r for r in scored if r['observed_start_to_delivery'] and r['simulated_admission_to_delivery']]
        if len(with_start) >= 3:
            entry['start_to_delivery'] = agreement(
                [r['simulated_admission_to_delivery'] for r in with_start],
                [r['observed_start_to_delivery'] for r in with_start],
            )
        entry['not_delivered_in_horizon'] = sum(r['undelivered_runs'] > 0 for r in scored)
        entry['share_with_announcement_date'] = sum(r['announced'] for r in scored) / len(scored)
        result[label] = entry
    return result


def deliveries_per_year(hulls, runs, start):
    """Observed deliveries per calendar year in the window, and the simulated median over the replications
    (new builds only)."""
    observed, simulated = {}, {}
    refit_ids = {h['id'] for h in hulls if h.get('refit')}
    for h in hulls:
        d = _date(h['record']['delivery'])
        if d and d >= start:
            observed[d.year] = observed.get(d.year, 0) + 1
    per_seed = []
    for run in runs:
        counts = {}
        for o in run['orders']:
            if o['delivery_day'] and o['id'] not in refit_ids:
                year = (start + dt.timedelta(days=o['delivery_day'] - 1)).year
                counts[year] = counts.get(year, 0) + 1
        per_seed.append(counts)
    years = sorted(set(observed) | {y for c in per_seed for y in c})
    for y in years:
        simulated[y] = statistics.median(c.get(y, 0) for c in per_seed)
    return [dict(year=y, observed=observed.get(y, 0), simulated_median=simulated[y]) for y in years]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('records', type=Path)
    parser.add_argument('yard')
    parser.add_argument('output', type=Path)
    parser.add_argument('--slipways', type=int, default=2)
    parser.add_argument('--rule', choices=('fifo', 'edd', 'slack'), default='fifo')
    parser.add_argument('--seeds', type=seed_list, default=seed_list('1-30'))
    parser.add_argument('--opening-cash', type=float, default=OPENING_CASH_EUR)
    parser.add_argument(
        '--time-scale',
        type=float,
        default=None,
        help='Exploratory only: calendar days per day of the catalogue pace (default: 4.7).',
    )
    parser.add_argument('--workers', type=int, default=4, help='worker processes')
    parser.add_argument(
        '--yard-workers',
        type=int,
        default=None,
        help="Exploratory only: the yard's production workers in place of the study's 18.",
    )
    parser.add_argument('--ruleset', choices=('game', 'simulation'), default='game')
    parser.add_argument(
        '--workforce-profile',
        type=Path,
        default=None,
        help="The yard's yearly OSHA labour; the workforce follows it, 18 on average over 2017-2025.",
    )
    parser.add_argument('--workforce-measure', choices=('hours', 'employees'), default='hours')
    parser.add_argument(
        '--production-share',
        type=Path,
        default=None,
        help='A production-worker share by year that multiplies the labour of --workforce-profile.',
    )
    parser.add_argument(
        '--work-week',
        type=int,
        choices=(7, 5),
        default=7,
        help='5 closes the yard at weekends and multiplies all work by 5/7 (default: 7, every day).',
    )
    parser.add_argument(
        '--closure',
        type=lambda text: tuple(dt.date.fromisoformat(d) for d in text.split(':')),
        default=None,
        help='FIRST:LAST, ISO dates of a closure of the yard, both included.',
    )
    parser.add_argument(
        '--closure-keep-work',
        action='store_true',
        help="With --closure and --workforce-profile, keep the year's worker-days over its open days.",
    )
    parser.add_argument(
        '--workforce-from',
        type=int,
        default=None,
        help='Use the labour records from this year on; earlier years take its workforce.',
    )
    parser.add_argument('--workforce-from-mode', choices=('hold', 'renormalise'), default='hold')
    parser.add_argument(
        '--keep-work-content',
        action='store_true',
        help='A check only: with --work-week 5, leave the work unchanged.',
    )
    parser.add_argument(
        '--refits',
        type=Path,
        default=None,
        help="A CSV of the yard's reported refits, entered as refit orders that are not scored.",
    )
    parser.add_argument(
        '--in-progress',
        choices=('full', 'remaining', 'left-out'),
        default='full',
        help='How a hull ordered before the first day enters (default: full).',
    )
    parser.add_argument(
        '--crew-per-metre',
        type=float,
        default=None,
        help='Simulation ruleset only: workers per metre of length in the crew limit (default: 0.54).',
    )
    args = parser.parse_args(argv)
    if args.crew_per_metre is not None and args.ruleset != 'simulation':
        parser.error('--crew-per-metre needs --ruleset simulation')
    if args.production_share and not args.workforce_profile:
        parser.error('--production-share needs --workforce-profile')
    if args.keep_work_content and args.work_week != 5:
        parser.error('--keep-work-content needs --work-week 5')
    if args.workforce_from and not args.workforce_profile:
        parser.error('--workforce-from needs --workforce-profile')
    if args.closure_keep_work and not (args.closure and args.workforce_profile):
        parser.error('--closure-keep-work needs --closure and --workforce-profile')

    designs, time_scale, _ = catalogue(modules()['game'])
    records = read_records(args.records, args.yard)
    hulls, start, left_out = build_replay(records, designs, time_scale, args.in_progress)
    share = read_production_share(args.production_share) if args.production_share else None
    schedule = (
        workforce_by_year(
            args.workforce_profile,
            args.workforce_measure,
            share=share,
            records_from=args.workforce_from,
            from_mode=args.workforce_from_mode,
        )
        if args.workforce_profile
        else None
    )
    spread = closure_spread(schedule, args.closure) if args.closure_keep_work else None
    if args.refits:
        hulls += refit_orders(read_refits(args.refits), designs, time_scale, start, len(hulls) + 1)
    tasks = [
        (
            hulls,
            args.slipways,
            args.rule,
            s,
            args.opening_cash,
            args.time_scale,
            args.ruleset,
            args.crew_per_metre,
            args.yard_workers,
            schedule,
            start,
            args.work_week,
            args.keep_work_content,
            args.closure,
            spread,
        )
        for s in args.seeds
    ]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        runs = list(pool.map(_run_seed, tasks))

    rows = []
    for h in hulls:
        r = h['record']
        contract, start_date, delivery = (_date(r[k]) for k in ('contract', 'start_date', 'delivery'))
        results = [next(o for o in run['orders'] if o['id'] == h['id']) for run in runs]
        undelivered = sum(o['delivery_day'] is None for o in results)
        spans = [(o['delivery_day'] or HORIZON_DAYS) - h['arrival_day'] for o in results]
        in_yard = [o['delivery_day'] - o['accepted_day'] for o in results if o['delivery_day'] and o['accepted_day']]
        rows.append(
            dict(
                record_id=r['record_id'],
                order_id=h['id'],
                length_m=float(r['length_m']),
                operator=r['operator'],
                design=h['design'],
                factor=round(h['factor'], 4),
                arrival_day=h['arrival_day'],
                due_day=h['due_day'],
                scored=h['scored'],
                earlier=r.get('in_earlier_collection') == '1',
                announced=bool(r['announced']),
                observed_contract_to_delivery=(delivery - contract).days if contract and delivery else '',
                observed_start_to_delivery=(delivery - start_date).days if start_date and delivery else '',
                one_order_contract_to_delivery=round(h['predicted_contract_to_delivery'], 1),
                simulated_contract_to_delivery=statistics.median(spans),
                simulated_admission_to_delivery=statistics.median(in_yard) if in_yard else '',
                simulated_wait_for_slipway=statistics.median(
                    o['accepted_day'] - h['arrival_day'] for o in results if o['accepted_day']
                )
                if any(o['accepted_day'] for o in results)
                else '',
                undelivered_runs=undelivered,
            )
        )
        if args.in_progress != 'full':
            rows[-1]['in_progress_share'] = round(h['in_progress_share'], 4)
        if args.refits:
            rows[-1]['refit'] = bool(h.get('refit'))

    args.output.mkdir(parents=True, exist_ok=True)
    with open(args.output / 'hulls.csv', 'w', newline='') as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    result = dict(
        yard=args.yard,
        start=start.isoformat(),
        slipways=args.slipways,
        yard_workers=args.yard_workers or 18,
        time_scale=args.time_scale or time_scale,
        rule=args.rule,
        ruleset=args.ruleset,
        hull_crew_per_metre=args.crew_per_metre,
        **({'in_progress': args.in_progress} if args.in_progress != 'full' else {}),
        **({'refits': sum(bool(h.get('refit')) for h in hulls)} if args.refits else {}),
        **({'workforce_by_year': schedule, 'workforce_measure': args.workforce_measure} if schedule else {}),
        **({'production_share': str(args.production_share)} if args.production_share else {}),
        **(
            {'workforce_from': args.workforce_from, 'workforce_from_mode': args.workforce_from_mode}
            if args.workforce_from
            else {}
        ),
        **({'closure': [d.isoformat() for d in args.closure]} if args.closure else {}),
        **({'closure_worker_days': sum(spread.values()), 'closure_open_days': len(spread)} if spread else {}),
        **(
            {'work_week': 5, 'work_content_per_week': 'unchanged' if args.keep_work_content else 'x 5/7'}
            if args.work_week == 5
            else {}
        ),
        berths=BERTHS,
        seeds=[args.seeds[0], args.seeds[-1]],
        hulls_in_replay=len(hulls),
        hulls_built_as_a_smaller_design=sum(h['smaller_than_hull'] for h in hulls),
        scored_hulls=sum(r['scored'] for r in rows),
        left_out=left_out,
        scores=score(rows),
        deliveries_per_year=deliveries_per_year(hulls, runs, start),
        runs={k: statistics.median(r['run'][k] for r in runs) for k in RUN_FIELDS if k != 'outcome'},
        outcomes=sorted({r['run']['outcome'] for r in runs}),
    )
    (args.output / 'score.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: v for k, v in result.items() if k not in ('deliveries_per_year', 'left_out')}, indent=1))


if __name__ == '__main__':
    main()
