"""Verify the weather of the scheduling experiment: the original synthetic draw, unchanged, the
seasonal draw from the CERRA reanalysis days, which starts in a chosen season, and the sequence of
whole historical years, which keeps the persistence of the record."""

import datetime as dt
import json
import tempfile
from collections import Counter
from contextlib import redirect_stdout
from importlib import import_module
from io import StringIO
from pathlib import Path


def check_wave_record(module):
    """A wave hindcast sets each day's offshore sea from the date of its weather day, and a record that
    misses dates, or a scenario without the marine rules, is refused."""
    package = module.Game.__module__.split('.')[0]
    experiments = import_module(package + '.analysis.experiments')
    climate = import_module(package + '.coastal_climate')
    with tempfile.TemporaryDirectory() as folder:
        dates = [date for date, _ in climate._historical_records()]
        waves = Path(folder) / 'waves.csv'
        # A height that encodes the date, so the check can tell which day each sea came from.
        waves.write_text(
            'date,hs_max_m,period_max_s\n'
            + ''.join(f'{date},{1 + int(date[8:10]) / 10:.1f},{8 + int(date[5:7]) / 10:.1f}\n' for date in dates)
        )
        scenario = dict(weather_model='seasonal', metocean_rules=True, wave_record=str(waves))
        c = experiments._read_scenario(scenario)
        _portfolio, productivity, calendar = experiments._experiment_inputs(c, 3)
        yard = experiments.ExperimentalYard(c, 3, productivity, experiment_calendar=calendar)
        for day in range(1, 60):
            weather = calendar[day]['weather']
            sample = yard._calendar_climate(day, weather)
            _, _, wind_hs, _, _, swell_hs, period = yard._wave_sample(day, weather)
            assert abs((wind_hs**2 + swell_hs**2) ** 0.5 - (1 + int(sample.date[8:10]) / 10)) < 1e-9
            assert period == 8 + int(sample.date[5:7]) / 10
        short = Path(folder) / 'short.csv'
        short.write_text('date,hs_max_m,period_max_s\n' + f'{dates[0]},1.0,8.0\n')
        for bad in (dict(scenario, wave_record=str(short)), dict(scenario, metocean_rules=False)):
            try:
                experiments._read_scenario(bad)
            except ValueError:
                continue
            raise AssertionError(f'Accepted an unusable wave record: {bad}')


def check_hourly_waves(module):
    """With the hours of the wave record, a sea trial sails only when its whole window, in the shift and turned from
    the yard's clock into GMT with summer time, stays under the vessel's limit; without them the day's highest hour
    decides. A record without the daily one, or a window outside 1 to 6 hours, is refused."""
    package = module.Game.__module__.split('.')[0]
    experiments = import_module(package + '.analysis.experiments')
    climate = import_module(package + '.coastal_climate')
    tides = import_module(package + '.tides')
    with tempfile.TemporaryDirectory() as folder:
        dates = [date for date, _ in climate._historical_records()]
        daily = Path(folder) / 'waves.csv'
        daily.write_text('date,hs_max_m,period_max_s\n' + ''.join(f'{date},3.0,9.0\n' for date in dates))
        hourly = Path(folder) / 'hours.csv'
        # Every hour is rough except 09:00 to 12:00 GMT, four calm hours.
        hourly.write_text(
            'time_gmt,hs_m,period_s\n'
            + ''.join(
                f'{date}T{hour:02d}:00,{0.3 if 9 <= hour <= 12 else 3.0},9.0\n' for date in dates for hour in range(24)
            )
        )
        base = dict(weather_model='seasonal', metocean_rules=True, wave_record=str(daily), trial_wave_limit_m=0.9)
        c = experiments._read_scenario(dict(base, wave_record_hourly=str(hourly)))
        assert c['trial_window_hours'] == 4
        _portfolio, productivity, calendar = experiments._experiment_inputs(c, 3)
        yard = experiments.ExperimentalYard(c, 3, productivity, experiment_calendar=calendar)
        job = dict(id=1, type='harbor_rib')
        # The day's waves do not hold the trial by themselves; the window does.
        assert yard._sea_trial_hold('clear', 3.0, job) == '' and yard._sea_trial_hold('storm', 0.0, job) == 'storm'
        checked = set()
        for day in range(1, len(calendar)):
            if len(checked) == 2:
                break
            weather = calendar[day]['weather']
            if yard._calendar_climate(day, weather).fog_at(8) or yard.tide_clearance(job, day, 9) < 0:
                continue
            summer = tides.clock_offset(day) == 1.0
            if summer in checked:
                continue
            checked.add(summer)
            # GMT 09:00 is 09:00 on the clock in winter and 10:00 in summer.
            assert yard._hourly_trial_window(job, day, 8, forecast=False, fixed=False) == (10 if summer else 9, '')
            assert yard._hourly_trial_window(job, day, 8, forecast=False, fixed=True) == (None, 'swell')
            yard.experiment_profile = dict(yard.experiment_profile, trial_window_hours=5)
            assert yard._hourly_trial_window(job, day, 8, forecast=False, fixed=False) == (None, 'swell')
            yard.experiment_profile = dict(yard.experiment_profile, trial_window_hours=4)
        assert checked == {False, True}
        # Without the hours, the same day's highest hour, 3.0 m, holds the trial.
        daily_only = experiments.ExperimentalYard(experiments._read_scenario(base), 3, productivity)
        assert daily_only._sea_trial_hold('clear', 3.0, job) == 'swell'
        for bad in (
            dict(base, wave_record=None, wave_record_hourly=str(hourly)),
            dict(base, wave_record_hourly=str(hourly), trial_window_hours=0),
            dict(base, wave_record_hourly=str(daily)),
        ):
            try:
                experiments._read_scenario(bad)
            except ValueError:
                continue
            raise AssertionError(f'Accepted an unusable hourly wave option: {bad}')


def check_stress_options(module):
    """The two stress-test options change nothing at their defaults, scale the weather's losses of
    production, hold sea trials from a lower wave height, and refuse values outside their ranges."""
    package = module.Game.__module__.split('.')[0]
    experiments = import_module(package + '.analysis.experiments')
    weather = import_module(package + '.weather')
    c = experiments._read_scenario(dict(weather_model='seasonal'))
    assert (c['weather_loss_scale'], c['trial_wave_limit_m']) == (1, None)
    _portfolio, productivity, _calendar = experiments._experiment_inputs(c, 3)
    # Capture the weather factor that the experiment hands to the campaign's production rule.
    seen = []
    parent = experiments.Game.production_rate
    experiments.Game.production_rate = lambda self, job: seen.append(self.weather_factor) or 1.0
    try:
        for scale in (1, 2):
            yard = experiments.ExperimentalYard(dict(c, weather_loss_scale=scale), 3, productivity)
            job = dict(id=next(iter(yard.order_factors)), stage=0)
            for state in ('clear', 'strong_winds', 'storm'):
                yard.weather_factor = weather.WEATHER_FACTORS[state]
                yard.production_rate(job)
                assert yard.weather_factor == weather.WEATHER_FACTORS[state]
    finally:
        experiments.Game.production_rate = parent
    factors = [weather.WEATHER_FACTORS[state] for state in ('clear', 'strong_winds', 'storm')]
    assert seen[:3] == factors
    assert all(abs(got - (1 - 2 * (1 - f))) < 1e-12 for got, f in zip(seen[3:], factors))
    marine = experiments._read_scenario(dict(weather_model='seasonal', metocean_rules=True, trial_wave_limit_m=0.9))
    yard = experiments.ExperimentalYard(marine, 3, productivity)
    assert yard._sea_trial_hold('clear', 1.0) == 'swell' and yard._sea_trial_hold('clear', 0.8) == ''
    assert yard._sea_trial_hold('storm', 0.0) == 'storm'
    # One limit per design: each design waits at the limit named for it.
    designs = sorted(experiments._portfolio_designs(marine))
    by_design = {kind: round(0.5 + 0.05 * i, 2) for i, kind in enumerate(designs)}
    mapped = experiments._read_scenario(dict(marine, trial_wave_limit_m=by_design))
    yard = experiments.ExperimentalYard(mapped, 3, productivity)
    for kind, limit in by_design.items():
        job = dict(id=0, type=kind)
        assert yard._trial_wave_limit(job) == limit
        assert yard._sea_trial_hold('clear', limit, job) == 'swell'
        assert yard._sea_trial_hold('clear', limit - 0.01, job) == ''
    # A limit above the game's 2.4 m is accepted up to the ceiling and lets a trial sail in a sea the game refuses.
    high = experiments.ExperimentalYard(
        experiments._read_scenario(dict(marine, trial_wave_limit_m=2.9)), 3, productivity
    )
    assert high._sea_trial_hold('clear', 2.8, dict(id=0, type=designs[0])) == ''
    assert high._sea_trial_hold('clear', 2.9, dict(id=0, type=designs[0])) == 'swell'
    ittc = experiments.ExperimentalYard(
        experiments._read_scenario(dict(marine, trial_wave_limit_m='ittc')), 3, productivity
    )
    job = dict(id=0, type=designs[0])
    length = experiments.BOAT_TYPES[designs[0]]['length']
    assert ittc._trial_wave_limit(job) == experiments.ittc_trial_wave_limit(length)
    missing = dict(by_design)
    missing.pop(designs[0])
    for bad in (
        dict(weather_model='seasonal', trial_wave_limit_m=0.9),
        dict(weather_model='seasonal', metocean_rules=True, trial_wave_limit_m=4.5),
        dict(weather_model='seasonal', metocean_rules=True, trial_wave_limit_m=missing),
        dict(weather_model='seasonal', metocean_rules=True, trial_wave_limit_m=dict(by_design, **{designs[0]: 4.5})),
        dict(weather_model='seasonal', metocean_rules=True, trial_wave_limit_m=dict(by_design, no_such_design=1.0)),
        dict(weather_model='seasonal', trial_wave_limit_m=by_design),
        dict(weather_model='seasonal', weather_loss_scale=4),
    ):
        try:
            experiments._read_scenario(bad)
        except ValueError:
            continue
        raise AssertionError(f'Accepted an invalid stress option: {bad}')


def check_mixed_portfolio(module):
    """A generated portfolio may hold larger slipway hulls and refits: a refit comes in afloat to a free
    berth on its arrival day, without design or slipway time, while a new build waits for its design;
    a portfolio without refits keeps its orders unchanged, and impossible portfolios are refused."""
    package = module.Game.__module__.split('.')[0]
    experiments = import_module(package + '.analysis.experiments')
    facilities = import_module(package + '.catalogs.facilities')
    plain = experiments._read_scenario(dict(weather_model='seasonal'))
    assert all('refit' not in order for order in experiments._experiment_inputs(plain, 5)[0])
    c = experiments._read_scenario(
        dict(
            weather_model='seasonal',
            portfolio_vessels=['service', 'car_ferry'],
            portfolio_refits=['harbor_tug', 'yacht'],
            opening_cash_eur=6000000,
        )
    )
    portfolio, productivity, calendar = experiments._experiment_inputs(c, 5)
    assert sorted((o['vessel_type'], o['refit']) for o in portfolio) == [
        ('car_ferry', False),
        ('car_ferry', False),
        ('harbor_tug', True),
        ('service', False),
        ('service', False),
        ('yacht', True),
    ]
    # A refit needs a berth deep and wide enough for it, not a larger slipway or crane.
    refits_only = facilities._portfolio_capacity([o for o in portfolio if o['refit']])
    assert refits_only['slipway'] == refits_only['launch_crane'] == 0 and refits_only['dock'] >= 1
    assert facilities._portfolio_capacity(portfolio)['slipway'] == 2
    g, _, _ = experiments._set_up_experiment_yard(c, 5, portfolio, productivity, calendar, 'edd', 2)
    arrivals = [o for o in portfolio if o['arrival_day'] == 1]
    assert any(o['refit'] for o in arrivals) and any(not o['refit'] for o in arrivals)
    outstanding = dict.fromkeys(experiments.RESOURCE_INFO, 0)
    experiments._release_experiment_orders(g, c, arrivals, outstanding)
    experiments._admit_experiment_orders(g)
    admitted = {j['id']: j for j in g.jobs}
    for o in arrivals:
        if o['refit']:
            assert admitted[o['id']]['location'] == 'dock' and admitted[o['id']].get('refit')
        else:
            assert o['id'] not in admitted
    for bad in (
        dict(weather_model='seasonal', portfolio_vessels=['superyacht_55']),
        dict(weather_model='seasonal', portfolio_vessels=['navy_patrol_24']),
        dict(weather_model='seasonal', portfolio_refits=['superyacht_55']),
        dict(weather_model='seasonal', portfolio_vessels=['car_ferry'], opening_cash_eur=100000),
    ):
        try:
            experiments._read_scenario(bad)
        except ValueError:
            continue
        raise AssertionError(f'Accepted an impossible portfolio: {bad}')


def check_drying_berths(module):
    """A hull must stay afloat at its berth at the lowest tide unless the scenario declares drying berths, which then
    count the hours aground; deeper berths keep the deep hulls afloat, and a hull with its draught plus the under-keel
    margin at the lowest tide finds every hour of every day open to the tide."""
    package = module.Game.__module__.split('.')[0]
    experiments = import_module(package + '.analysis.experiments')
    tides = import_module(package + '.tides')
    low = tides.lowest_tide()
    assert 0.5 < low < 0.53 and low <= min(tides.tide_height(day, hour) for day in range(1, 366) for hour in range(24))
    deep = dict(weather_model='seasonal', portfolio_vessels=['service', 'dock_tug_17'], horizon_days=60)
    for extra, accepted in (({}, False), ({'drying_berths': True}, True), ({'dock_level': 1}, True)):
        c = experiments._read_scenario(dict(deep, **extra))
        portfolio, productivity, calendar = experiments._experiment_inputs(c, 2)
        try:
            g, _, _ = experiments._set_up_experiment_yard(c, 2, portfolio, productivity, calendar, 'edd', 2)
        except ValueError:
            assert not accepted
            continue
        assert accepted
        assert (g.berth_low_water is not None) == bool(extra.get('drying_berths'))
        tug = {'type': 'dock_tug_17'}
        bed = g.berth_bed_depth(tug)
        assert abs(bed - (1.6 if extra.get('dock_level') else 0.9)) < 1e-9
        if extra.get('dock_level'):
            # Afloat with the margin at the lowest tide: the tide holds no launch at any hour of the year.
            assert all(g.tide_clearance(tug, day, hour) >= 0 for day in range(1, 366) for hour in range(24))
        else:
            g.jobs.append(dict(id=99, type='dock_tug_17', location='dock'))
            g.day = 1
            experiments._count_berth_low_water(g)
            aground, shallow = g.berth_low_water[99]
            expected = sum(bed + tides.tide_height(1, hour) < 1.8 for hour in range(24))
            assert aground == expected and shallow >= aground
            g.jobs.pop()
    for bad in (dict(deep, dock_level=3), dict(deep, drying_berths='yes')):
        try:
            experiments._read_scenario(bad)
        except ValueError:
            continue
        raise AssertionError(f'Accepted an invalid berth option: {bad}')


def check_channel_shoaling(module):
    """A channel shallower than the berths takes its shoaling off the depth a moving hull finds and leaves the berth's
    own depth alone; the return check asks for water at the end of the trial's window as well; a day that the tide
    closes is held for the tide; both options need their rules and default to the model without them."""
    package = module.Game.__module__.split('.')[0]
    experiments = import_module(package + '.analysis.experiments')
    climate = import_module(package + '.coastal_climate')
    with tempfile.TemporaryDirectory() as folder:
        dates = [date for date, _ in climate._historical_records()]
        daily = Path(folder) / 'waves.csv'
        daily.write_text('date,hs_max_m,period_max_s\n' + ''.join(f'{date},0.3,9.0\n' for date in dates))
        hourly = Path(folder) / 'hours.csv'
        hourly.write_text(
            'time_gmt,hs_m,period_s\n'
            + ''.join(f'{date}T{hour:02d}:00,0.3,9.0\n' for date in dates for hour in range(24))
        )
        base = dict(
            weather_model='seasonal',
            metocean_rules=True,
            wave_record=str(daily),
            wave_record_hourly=str(hourly),
            horizon_days=60,
        )
        plain = experiments._read_scenario(dict(base))
        assert plain['channel_shoaling_m'] == 0 and plain['trial_return_tide'] is False
        yards = {}
        for name, extra in (
            ('plain', {}),
            ('shoal', {'channel_shoaling_m': 0.75}),
            ('back', {'channel_shoaling_m': 0.75, 'trial_return_tide': True}),
        ):
            c = experiments._read_scenario(dict(base, **extra))
            portfolio, productivity, calendar = experiments._experiment_inputs(c, 2)
            yards[name], _, _ = experiments._set_up_experiment_yard(c, 2, portfolio, productivity, calendar, 'edd', 2)
        boat = {'id': 1, 'type': 'steel_workboat'}
        plain, shoal, back = yards['plain'], yards['shoal'], yards['back']
        assert plain.berth_bed_depth(boat) == shoal.berth_bed_depth(boat)
        start = experiments.CRANE_SHIFT_START
        closed = 0
        for day in range(1, 60):
            for hour in range(start, start + 8):
                assert abs(plain.tide_clearance(boat, day, hour) - shoal.tide_clearance(boat, day, hour) - 0.75) < 1e-9
                leaves = shoal.tide_clearance(boat, day, hour) >= 0
                returns = shoal.tide_clearance(boat, day, hour + 4) >= 0
                assert shoal._trial_tide_open(boat, day, hour) == leaves
                assert back._trial_tide_open(boat, day, hour) == (leaves and returns)
            shift = range(start, start + back.crane_shift_hours(day))
            hours = [h for h in shift if back._trial_tide_open(boat, day, h)]
            first = back.trial_tide_departure(boat, day)
            assert first == (hours[0] if hours else None)
            # The deeper channel never opens later than the shallower one, and the return check never opens earlier.
            without = shoal.trial_tide_departure(boat, day)
            deepest = plain.trial_tide_departure(boat, day)
            assert deepest is not None and (without is None or deepest <= without)
            assert first is None or (without is not None and without <= first)
            # A day whose tide leaves no room for the window is held for the tide, whatever the waves.
            fits = [h for h in hours if h + 4 <= shift.stop]
            weather = back._marine_air_state(day, False)
            if not fits and not back._sea_trial_hold(weather, 0.3, boat) and not back.climate_on(day).fog_at(start):
                assert back._trial_sailing_window(boat, day) == (None, 'tide')
                closed += 1
        assert closed
    for bad in (
        dict(weather_model='seasonal', channel_shoaling_m=0.5),
        dict(weather_model='seasonal', metocean_rules=True, channel_shoaling_m=2.5),
        dict(weather_model='seasonal', metocean_rules=True, channel_shoaling_m='deep'),
        dict(weather_model='seasonal', metocean_rules=True, trial_return_tide=True),
        dict(weather_model='seasonal', metocean_rules=True, trial_return_tide=1),
    ):
        try:
            experiments._read_scenario(bad)
        except ValueError:
            continue
        raise AssertionError(f'Accepted an invalid channel option: {bad}')


def check_tide_record(module):
    """Without a tide record the experiment yard uses the model's tide; with one, each day and clock hour reads the
    record's hour of the same date, in GMT with Portuguese summer time, from the starting season's first day of the
    record's first year."""
    package = module.Game.__module__.split('.')[0]
    experiments = import_module(package + '.analysis.experiments')
    tides = import_module(package + '.tides')
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'tide.csv'
        rows = ['time_gmt,level_m,filled']
        for day in range(365 * 2):
            for hour in range(24):
                stamp = dt.datetime(2001, 1, 1) + dt.timedelta(days=day, hours=hour)
                rows.append(f'{stamp.strftime("%Y-%m-%dT%H:%M")},{day * 100 + hour},0')
        path.write_text('\n'.join(rows) + '\n')
        plain = experiments._read_scenario(dict(weather_model='seasonal'))
        _p, productivity, _c = experiments._experiment_inputs(plain, 3)
        yard = experiments.ExperimentalYard(plain, 3, productivity)
        assert yard.tide_level(40, 9) == tides.tide_height(40, 9)
        for season, first_day_of_record in (('spring', 59), ('summer', 151), ('winter', 334)):
            c = experiments._read_scenario(dict(weather_model='seasonal', tide_record=str(path), start_season=season))
            yard = experiments.ExperimentalYard(c, 3, productivity)
            # Day 1 at 10:00 on the clock: GMT 09:00 in summer time (from late March), else 10:00.
            summer = season == 'summer'
            assert yard.tide_level(1, 10) == first_day_of_record * 100 + (9 if summer else 10)
            assert yard.tide_level(3, 14) == (first_day_of_record + 2) * 100 + (13 if summer else 14)
    try:
        experiments._read_scenario(dict(weather_model='seasonal', tide_record='no/such/file.csv'))
    except ValueError:
        return
    raise AssertionError('Accepted a missing tide record')


def check_summer_time(module):
    """The yard's clock keeps summer time on days counted from the run's first day, or, with summer_time set to
    'calendar', on the dates of the run's own calendar. A run that starts in spring is the same under both; one that
    starts in summer begins inside summer time only on the calendar's clock, and the tide is then read an hour
    earlier. The option needs seasonal weather."""
    package = module.Game.__module__.split('.')[0]
    experiments = import_module(package + '.analysis.experiments')
    tides = import_module(package + '.tides')

    def yard(**options):
        c = experiments._read_scenario(dict(weather_model='seasonal', metocean_rules=True, **options))
        _portfolio, productivity, calendar = experiments._experiment_inputs(c, 3)
        return experiments.ExperimentalYard(c, 3, productivity, experiment_calendar=calendar)

    model, calendar = yard(start_season='summer'), yard(start_season='summer', summer_time='calendar')
    assert tides.clock_offset(1) == 0.0 and model._clock_ahead(1) == 0.0 and calendar._clock_ahead(1) == 1.0
    assert model.tide_level(1, 9) == tides.tide_height(1, 9)
    assert calendar.tide_level(1, 9) == tides.tide_height(1, 8) != tides.tide_height(1, 9)
    days = range(1, 731)
    assert sum(calendar._clock_ahead(day) for day in days) == sum(model._clock_ahead(day) for day in days)
    spring, spring_calendar = yard(), yard(summer_time='calendar')
    assert all(
        spring._clock_ahead(day) == spring_calendar._clock_ahead(day)
        and spring.tide_level(day, 11) == spring_calendar.tide_level(day, 11)
        for day in days
    )
    for bad in (dict(summer_time='calendar'), dict(weather_model='seasonal', summer_time='civil')):
        try:
            experiments._read_scenario(bad)
        except ValueError:
            continue
        raise AssertionError(f'Accepted an unusable summer_time option: {bad}')


def check(module):
    check_wave_record(module)
    check_hourly_waves(module)
    check_summer_time(module)
    check_stress_options(module)
    check_mixed_portfolio(module)
    check_drying_berths(module)
    check_channel_shoaling(module)
    check_tide_record(module)
    package = module.Game.__module__.split('.')[0]
    experiments = import_module(package + '.analysis.experiments')
    weather = import_module(package + '.weather')
    factors = weather.WEATHER_FACTORS

    # The default scenario keeps the original three-state weather stream, day for day.
    synthetic = experiments._read_scenario(None)
    assert (synthetic['weather_model'], synthetic['start_season']) == ('synthetic', 'spring')
    portfolio, productivity, calendar = experiments._experiment_inputs(synthetic, 7)
    stream = experiments._experiment_random_stream(7, 'tempo')
    for day in range(1, synthetic['horizon_days'] + 2):
        expected = stream.choices((1.0, 0.95, 0.85), weights=synthetic['weather_probabilities'])[0]
        assert calendar[day]['weather_factor'] == expected and 'weather' not in calendar[day]

    # Seasonal weather changes only the weather: orders, productivity and every other draw are shared,
    # so a comparison between weather models or seasons stays paired.
    shared = None
    shares = {}
    for season in ('spring', 'summer', 'autumn', 'winter'):
        c = experiments._read_scenario(dict(weather_model='seasonal', start_season=season))
        p, q, cal = experiments._experiment_inputs(c, 7)
        assert (p, q) == (portfolio, productivity)
        assert cal == experiments._experiment_inputs(c, 7)[2]
        for day, row in cal.items():
            assert row['weather'] in factors and row['weather_factor'] == factors[row['weather']]
            assert {k: v for k, v in row.items() if not k.startswith('weather')} == {
                k: v for k, v in calendar[day].items() if k != 'weather_factor'
            }
        days = tuple(row['weather'] for row in cal.values())
        assert days != shared
        shared = days
        # Day 1 is the first day of the starting season, for the yard's snow rule as for the weather.
        yard = experiments.ExperimentalYard(c, 7, q)
        assert yard._calendar_season(1) == season
        snow = dict(weather_factor=factors['snow'])
        if season == 'winter':
            yard._checked_shift_forcing(snow)
        else:
            try:
                yard._checked_shift_forcing(snow)
            except ValueError:
                pass
            else:
                raise AssertionError('snow accepted outside winter')
        # Over many replications, the first season's windy days follow the CERRA days of that season.
        counts = Counter()
        for seed in range(150):
            first = experiments._experiment_inputs(dict(c, horizon_days=89), seed)[2]
            counts.update(row['weather'] for day, row in first.items() if day <= 90)
        shares[season] = (counts['strong_winds'] + counts['storm']) / sum(counts.values())
    climate = import_module(package + '.coastal_climate')._historical_days()
    for season, share in shares.items():
        observed = sum(day.wind != '' for day in climate[season]) / len(climate[season])
        assert abs(share - observed) < 0.025, (season, share, observed)
    assert shares['winter'] > 2 * shares['summer']

    # A sequence of whole historical years: each model year replays one complete year of the record
    # from 1 March, so every day keeps its season and consecutive days stay consecutive.
    coastal = import_module(package + '.coastal_climate')
    record = coastal._historical_records()
    dates = [day for day, _ in record]
    years = coastal._historical_years()
    assert len(years) == 28 and {len(year) for year in years} == {365}
    starts = [dates.index(f'{year}-03-01') for year in range(1991, 2020) if year != 2009]
    for year, start in zip(years, starts):
        run = [sample for day, sample in record[start : start + 366] if not day.endswith('-02-29')][:365]
        assert tuple(run) == year
    first = starts[0]
    for index in range(365):
        month = int(list(dates[first : first + 365])[index][5:7])
        assert weather.season_date(index + 1)[0] == coastal.MONTH_SEASON[month - 1]
    for seed in (3, 11):
        for day in (8, 150, 300, 420):
            season = weather.season_date(day)[0]
            assert coastal.coastal_day(seed, day, season) == coastal.coastal_day(seed, day, season, True, 'independent')
        gusts = tuple(
            coastal.coastal_day(seed, day, weather.season_date(day)[0], True, 'historical_years').gust_kmh
            for day in range(1, 731)
        )
        whole = {tuple(sample.gust_kmh for sample in year) for year in years}
        assert gusts[:365] in whole and gusts[365:] in whole
    # Held days follow each other as in the record, and far more often than independent days do.
    follow = {}
    for sequence in coastal.WEATHER_SEQUENCES:
        after = held_after = 0
        for seed in range(120):
            held = [bool(coastal.coastal_day(seed, day, 'winter', True, sequence).wind) for day in range(276, 366)]
            after += sum(held[:-1])
            held_after += sum(a and b for a, b in zip(held, held[1:]))
        follow[sequence] = held_after / after
    assert follow['historical_years'] > 2 * follow['independent'] and 0.45 < follow['historical_years'] < 0.62, follow
    # In the experiment the sequence changes only the weather, and it needs the seasonal model.
    c = experiments._read_scenario(dict(weather_model='seasonal', start_season='winter'))
    assert c['weather_sequence'] == 'independent'
    years_c = experiments._read_scenario(dict(c, weather_sequence='historical_years'))
    p, q, cal = experiments._experiment_inputs(c, 7)
    p_years, q_years, cal_years = experiments._experiment_inputs(years_c, 7)
    assert (p_years, q_years) == (p, q)
    assert [row['weather'] for row in cal_years.values()] != [row['weather'] for row in cal.values()]
    assert all(
        {k: v for k, v in row.items() if not k.startswith('weather')}
        == {k: v for k, v in cal[day].items() if not k.startswith('weather')}
        for day, row in cal_years.items()
    )
    yard = experiments.ExperimentalYard(dict(years_c, metocean_rules=True), 7, q_years, experiment_calendar=cal_years)
    assert all(yard._calendar_climate(day, row['weather']).weather == row['weather'] for day, row in cal_years.items())
    for scenario in (
        dict(weather_sequence='historical_years'),
        dict(weather_model='seasonal', weather_sequence='years'),
    ):
        try:
            experiments._read_scenario(scenario)
        except ValueError:
            pass
        else:
            raise AssertionError(scenario)

    # A short seasonal case runs, and an unknown weather model or season is refused.
    c = experiments._read_scenario(dict(weather_model='seasonal', start_season='winter', horizon_days=25))
    inputs = experiments._experiment_inputs(c, 3)
    row, _ = experiments._simulate_experiment_case(c, 3, *inputs, 'edd', 3)
    assert row['observation_days'] >= 1 and row['crane_wind_wait_job_days'] >= 0
    for field, value in (('weather_model', 'cerra'), ('start_season', 'monsoon'), ('start_season', 3)):
        try:
            experiments._read_scenario({field: value})
        except ValueError:
            pass
        else:
            raise AssertionError((field, value))

    # The command-line options override a scenario file and are recorded with the results.
    with tempfile.TemporaryDirectory() as folder:
        scenario = Path(folder) / 'scenario.json'
        scenario.write_text(
            json.dumps({'horizon_days': 12, 'weather_model': 'synthetic', 'weather_sequence': 'independent'}),
            encoding='utf-8',
        )
        with redirect_stdout(StringIO()):
            assert (
                experiments.experiment_cli(
                    [
                        '--runs',
                        '1',
                        '--seed',
                        '5',
                        '--scenario',
                        str(scenario),
                        '--weather',
                        'seasonal',
                        '--start-season',
                        'autumn',
                        '--output',
                        folder,
                    ]
                )
                == 0
            )
        (result,) = Path(folder).glob('experiment_5_*')
        saved = json.loads((result / 'scenario.json').read_text(encoding='utf-8'))
        manifest = json.loads((result / 'manifest.json').read_text(encoding='utf-8'))
        assert (saved['horizon_days'], saved['weather_model'], saved['start_season']) == (12, 'seasonal', 'autumn')
        assert (manifest['weather_model'], manifest['start_season'], manifest['weather_sequence']) == (
            'seasonal',
            'autumn',
            'independent',
        )
