"""Scheduling experiments (`--experiment`): replications of a common order portfolio
under each scheduling rule, with CSV and JSON results.
"""

import argparse
import copy
import csv
import gzip
import hashlib
import json
import math
import os
import platform
import random
import shutil
import statistics
import sys
import tempfile
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import yard_sim
from yard_sim.catalogs.calibration import (
    HULL_CREW_PER_METRE,
    RESEARCH_TIME_SCALE,
    SIMULATION_PRICE_FACTORS,
    design_days,
)
from yard_sim.catalogs.campaign import RULESETS
from yard_sim.catalogs.facilities import (
    YARD_CAPACITY_TIERS,
    _capacity_investment,
    _minimum_yard_capacity,
    _portfolio_capacity,
)
from yard_sim.catalogs.materials import CRANE_SPARE, EXPERIMENT_REFERENCE_RESOURCES, RESOURCE_INFO
from yard_sim.catalogs.policies import POLICY_LABELS, SHIFTS
from yard_sim.catalogs.quality import AIR_FILTER_PRICE
from yard_sim.catalogs.safety import CAMERA_PRICE, TRAINING_PRICE
from yard_sim.catalogs.scheduling import CRANE_SHIFT_START
from yard_sim.catalogs.suppliers import SUPPLIERS
from yard_sim.catalogs.sustainability import GREEN_INSTALLATIONS, SALARY_LEVELS
from yard_sim.catalogs.trades import ROLES, ZONE_NAMES
from yard_sim.catalogs.vessels import BOAT_TYPES, EXPERIMENT_REFERENCE_BOATS, REFIT_LABEL, REFIT_PROFILES
from yard_sim.catalogs.workshops import SHOP_TYPES
from yard_sim.coastal_climate import (
    WEATHER_SEQUENCES,
    WIND_GUST_LIMITS_KMH,
    _historical_days,
    _historical_records,
    _historical_years,
    coastal_day,
    reported_climate,
    wave_record_heights,
    wave_record_hours,
    with_wind_limits,
)
from yard_sim.game import Game
from yard_sim.resources import localized_text
from yard_sim.simulation.engineering import NavalEngineering
from yard_sim.simulation.hull_inspection import _schedule_hull_inspections
from yard_sim.tides import UNDER_KEEL_MARGIN, clock_offset, lowest_tide
from yard_sim.weather import (
    SEA_TRIAL_MAX_WAVE_HEIGHT,
    SEASON_ENDS,
    WEATHER_FACTORS,
    marine_wave_sample,
    sea_trial_hold,
    season_date,
)

# Weather for the experiment's days. "synthetic" keeps the original three-state draw (clear, light
# rain, strong winds) with the scenario's weather_probabilities. "seasonal" draws each day from the
# CERRA reanalysis days of its season, as a campaign does, starting on the first day of start_season.
EXPERIMENT_WEATHER_MODELS = ('synthetic', 'seasonal')
# How the seasonal days follow each other: "independent" draws each day on its own, as a campaign
# does; "historical_years" replays one complete year of the record, from 1 March, in each model year,
# which keeps the persistence of windy and calm spells.
# What the weather does in the experiment. "all": it slows work and holds crane lifts, as in a
# campaign. "holds": work goes at full pace on every day and only the holds remain. "pace": the
# weather slows work but holds no lift. "none": neither. The weather states stay the same in all
# four, so accident hazards and the dispersion of air pollution do not change with the option.
EXPERIMENT_WEATHER_EFFECTS = ('all', 'holds', 'pace', 'none')
# The dispatching rules of the experiments: the game's three and shortest processing time.
EXPERIMENT_RULES = ('fifo', 'edd', 'slack', 'spt')
# Days before the first day of each season in the model's 365-day year.
EXPERIMENT_SEASON_STARTS = dict(
    zip((season for season, _ in SEASON_ENDS), (0,) + tuple(last for _, last in SEASON_ENDS[:-1]))
)
# Counters of the marine rules that metocean_rules switches on (zero when they are off).
METOCEAN_METRICS = (
    'sea_trials',
    'trial_weather_wait_days',
    'trial_weather_hold_days',
    'trial_tide_hold_days',
    'launch_tide_closed_job_days',
    'launch_tide_busy_job_days',
)
# Hours alongside with less water than the draught, or than the draught plus the under-keel margin, and the hulls that
# took the ground: reported only for drying berths, where they can be other than zero.
BERTH_LOW_WATER_METRICS = ('hours_aground_alongside', 'hours_below_clearance_alongside', 'hulls_aground')


def default_scenario():
    "Editable assumptions with synthetic defaults."
    return {
        'name': localized_text('default_scenario.name.1'),
        'source': localized_text('default_scenario.source.1'),
        'horizon_days': 180,
        'workers': 18,
        'opening_cash_eur': 2500000,
        'shift': 'normal',
        'wage_policy': 'normal',
        'safety_policy': 'normal',
        'environment_policy': 'normal',
        'green_investments': [],
        'safety_specialist': False,
        'guards': 0,
        'cameras': False,
        'safety_training': False,
        'supplier_lead_days': [2, 5],
        'supplier': 'reliable',
        'extraction_system': False,
        'workshops': dict.fromkeys(SHOP_TYPES, 1),
        'apprentices': {},
        'trade_training': [],
        'weather_model': 'synthetic',
        'start_season': 'spring',
        'weather_sequence': 'independent',
        'weather_effects': 'all',
        # Multiplies each weather state's loss of production, 1 minus its factor, for a stress test of
        # the assumed factors: 1 keeps them, 2 doubles every loss (strong wind then slows work by 30 %).
        'weather_loss_scale': 1,
        # Daily maximum gust (km/h) from which a seasonal day counts as strong wind, which holds a
        # launch, and as a storm, which holds every lift.
        'wind_limits_kmh': list(WIND_GUST_LIMITS_KMH),
        # Another site's daily record, a CSV file in the format of settings/figueira_weather.csv, in place
        # of Figueira da Foz's. Only the daily weather moves; fog, port snow and the tide stay Figueira's.
        'weather_record': None,
        # A daily wave reanalysis record, a CSV file with the columns date, hs_max_m and period_max_s, in place of the
        # game's synthetic offshore sea. Each day takes the wave height recorded on the date of its
        # weather day, so wind, rain and waves come from the same day. Needs the marine rules.
        'wave_record': None,
        # The hours behind that record, a CSV (or .csv.gz) with the columns time_gmt and hs_m. A sea trial then
        # sails only if the offshore significant wave height stays under its limit in every hour of a window of
        # trial_window_hours that starts at its departure, within the shift, instead of comparing the day's
        # highest hour with the limit. Needs wave_record.
        'wave_record_hourly': None,
        'trial_window_hours': 4,
        # An offshore significant wave height (m) from which a sea trial waits, for a sensitivity study of the
        # trial limit, up to TRIAL_WAVE_LIMIT_CEILING_M; None keeps the game's 2.4 m. Needs the marine rules.
        # 'ittc' gives each design its length-scaled limit; a mapping {design: limit in m} that covers every
        # design of the portfolio gives each design the limit named for it.
        'trial_wave_limit_m': None,
        'weather_probabilities': [0.75, 0.18, 0.07],
        'productivity_variation': 0.12,
        'stage_productivity': [1, 1, 1, 1],
        'material_prices': {k: v['base_price'] for k, v in RESOURCE_INFO.items() if k != CRANE_SPARE},
        'order_portfolio': None,
        # The designs of the generated portfolio, each ordered twice; None gives the eleven reference
        # designs of the first berth tier.
        'portfolio_vessels': None,
        # Designs that come in once each as refits: afloat, to an outfitting berth, without design or
        # slipway time. None or an empty list gives a portfolio of new builds only.
        'portfolio_refits': None,
        # Spreads the generated orders that follow the opening five over a longer period (1 = every
        # three days on average). Larger values lower the yard's order load.
        'order_arrival_stretch': 1,
        # Calendar days per day of the catalogue's pace (catalogs/calibration.py). The research experiments run
        # at the calibrated scale, so that their days are calendar days: work content, design time, supplier
        # lead times, quoted periods and the spacing of generated orders are multiplied by it. 1 runs the yard
        # at the game's pace.
        'time_scale': RESEARCH_TIME_SCALE,
        # Slipway positions, where a new build stays until its hull is launched. With the calibrated work content
        # three quarters of a build's work is done there.
        'slipways': 2,
        # The environmental inspectors warn, fine and, at the third fine, close a yard whose
        # environment score stays low. False leaves the score in the results and drops the
        # inspections, so that no run ends before every order is delivered.
        'environmental_inspections': True,
        # A fixed priority list of order ids, served first to last, in place of the rule's own order.
        # It drives the search for the best admission order (experiments/admission_search.py).
        'priority_order': None,
        # Switches on the campaign's marine rules: tide windows for launches and sea trials, sea
        # trials with their weather, sea-state and visibility holds, and storms. Needs seasonal weather.
        'metocean_rules': False,
        # The rules the yard runs under (catalogs/campaign.py, RULESETS). "simulation" limits the crew of one
        # hull to HULL_CREW_PER_METRE workers per metre of its length (catalogs/calibration.py).
        'ruleset': 'game',
        # Workers per metre in place of HULL_CREW_PER_METRE, for a sensitivity study; None keeps it. Needs the
        # simulation ruleset.
        'hull_crew_per_metre': None,
        # Under the simulation ruleset, the crew limit per hull and the work-content factors can be switched off one
        # at a time, to take their effects apart. With the crew limit off the workers are dealt to the projects that
        # can work in turn, as under the game ruleset.
        'crew_limit': True,
        'work_factors': True,
        # The dispatching rules each replication runs, in order. 'spt' (shortest processing time: least work left
        # first) is an exploratory rule of the experiments only; the game does not offer it.
        'rules': ['fifo', 'edd', 'slack'],
        # A hull must stay afloat at its berth at the lowest tide unless the berths are drying berths, on which it
        # takes the ground at low water; then each run counts the hours. dock_level raises the berths' class (0, 1 or
        # 2 for 2.0, 2.7 and 3.4 m) above the one the portfolio needs.
        'drying_berths': False,
        'dock_level': None,
        # An hourly sea-level record (time_gmt, level_m above the model's chart datum) that replaces the model's tide
        # in the experiment yard's launch and trial-departure checks and its count of hours aground.
        'tide_record': None,
        # The water a hull moves through, from the launch basin to the port entrance, is this much shallower (m) than
        # the berths. It enters the tide check of launches and of sea-trial departures; hulls alongside keep the
        # berths' depth. A parametric case, not a port's bathymetry. Needs the marine rules.
        'channel_shoaling_m': 0,
        # A sea trial sails only if there is also enough water when it comes back, trial_window_hours after its
        # departure. Needs wave_record_hourly, which gives the trial its window.
        'trial_return_tide': False,
        # The days on which the yard's clock keeps summer time. 'model_year' counts them from the first day of the
        # run, as the model's tide does, so in a run that starts in summer, autumn or winter the clock changes on
        # other dates than the calendar's. 'calendar' follows the dates of the run's own calendar, in the tide
        # checks and in the hours of the sea-trial window. Runs that start in spring are the same under both.
        'summer_time': 'model_year',
    }


def _usable_weather_record(record):
    """A weather record can stand in for Figueira da Foz's if it reads and covers every season."""
    try:
        days = _historical_days(record)
        return all(days[season] for season in days) and bool(_historical_years(record))
    except (OSError, KeyError, ValueError):
        return False


def _usable_wave_record(path, record):
    """A wave record can be used if it reads and covers every date of the weather record."""
    try:
        heights = wave_record_heights(path)
        dates = [date for date, _ in _historical_records(record)]
        return (
            bool(dates)
            and all(date in heights for date in dates)
            and all(0.0 <= hs <= 30.0 and 0.0 < period <= 40.0 for hs, period in heights.values())
        )
    except (OSError, KeyError, ValueError):
        return False


def _record_manifest(record):
    if record is None:
        return None
    return {'file': os.path.basename(record), 'sha256': hashlib.sha256(Path(record).read_bytes()).hexdigest()}


def _numeric_text(x, lo, hi, integer_only=False):
    """Whether x is a finite number (an integer if asked) between lo and hi."""
    return type(x) in ((int,) if integer_only else (int, float)) and lo <= x <= hi and math.isfinite(x)


def _require_field(ok, field_name):
    """Reject the scenario, naming the field, when a check fails."""
    if not ok:
        raise ValueError(f'Invalid scenario field · {field_name}.')


def _merge_scenario(entry_value):
    """Load the scenario and lay its fields over the defaults, rejecting unknown fields."""
    if entry_value is None:
        entry_value = {}
    elif isinstance(entry_value, (str, os.PathLike)):
        with open(entry_value, encoding='utf-8-sig') as f:
            entry_value = json.load(f)
    default_profile = default_scenario()
    if not isinstance(entry_value, dict) or set(entry_value) - set(default_profile):
        raise ValueError(localized_text('load_scenario.1'))
    return dict(default_profile, **entry_value), default_profile


def _check_scenario_policies(c):
    """Check the scenario's labels, horizon, workforce, cash, policies and opening measures."""
    for k in ('name', 'source'):
        _require_field(isinstance(c[k], str) and 0 < len(c[k].strip()) <= 500, k)
    _require_field(_numeric_text(c['horizon_days'], 1, 7300, True), localized_text('load_scenario.2'))
    _require_field(_numeric_text(c['workers'], 1, 30, True), localized_text('load_scenario.3'))
    _require_field(_numeric_text(c['opening_cash_eur'], 312000, 1.0e10), localized_text('load_scenario.4'))
    _require_field(isinstance(c['shift'], str) and c['shift'] in SHIFTS, 'shift')
    for key, choices in (
        ('wage_policy', SALARY_LEVELS),
        ('safety_policy', POLICY_LABELS['safety']),
        ('environment_policy', POLICY_LABELS['environment']),
    ):
        _require_field(isinstance(c[key], str) and c[key] in choices, key)
    for key in ('safety_specialist', 'cameras', 'safety_training', 'extraction_system'):
        _require_field(type(c[key]) is bool, key)
    _require_field(type(c['guards']) is int and 0 <= c['guards'] <= 2, 'guards')
    investments = c['green_investments']
    _require_field(
        isinstance(investments, list)
        and all(isinstance(k, str) and k in GREEN_INSTALLATIONS for k in investments)
        and len(set(investments)) == len(investments),
        'green_investments',
    )
    _require_field(isinstance(c['supplier'], str) and c['supplier'] in SUPPLIERS, 'supplier')


def _check_scenario_staffing(c, default_profile):
    """Check workshops, apprentices and trade training, and return the workshop levels as given."""
    workshops = c['workshops']
    _require_field(
        isinstance(workshops, dict)
        and set(workshops) <= set(SHOP_TYPES)
        and all(_numeric_text(n, 1, 3, True) for n in workshops.values()),
        'workshops',
    )
    c['workshops'] = dict(default_profile['workshops'], **workshops)
    apprentice_counts = c['apprentices']
    _require_field(
        isinstance(apprentice_counts, dict)
        and set(apprentice_counts) <= set(ROLES)
        and all(_numeric_text(n, 0, 30, True) for n in apprentice_counts.values()),
        'apprentices',
    )
    project_personnel = c['workers'] + sum(apprentice_counts.values())
    _require_field(project_personnel <= 30, localized_text('load_scenario.5'))
    trades_in_training = c['trade_training']
    _require_field(
        isinstance(trades_in_training, list)
        and all(isinstance(r, str) and r in ROLES for r in trades_in_training)
        and len(set(trades_in_training)) == len(trades_in_training),
        'trade_training',
    )
    core_staff_by_trade = Game._split_staff(c['workers'])
    _require_field(
        all(core_staff_by_trade[r] + apprentice_counts.get(r, 0) > 0 for r in trades_in_training),
        localized_text('load_scenario.6'),
    )
    return workshops


def _scenario_opening_expenditure(c, workshops):
    """The cash the scenario spends before the first shift: berths, investments, training and workshops."""
    apprentice_counts = c['apprentices']
    project_personnel = c['workers'] + sum(apprentice_counts.values())
    workshop_expansion_cost = sum(
        round(SHOP_TYPES[k]['base_cost'] * 1.6**i) for k, n in workshops.items() for i in range(n - 1)
    )
    return (
        312000
        + sum(GREEN_INSTALLATIONS[k]['cost'] for k in c['green_investments'])
        + (CAMERA_PRICE if c['cameras'] else 0)
        + (project_personnel * TRAINING_PRICE if c['safety_training'] else 0)
        + workshop_expansion_cost
        + 400 * sum(apprentice_counts.values())
        + 950 * len(c['trade_training'])
        + (AIR_FILTER_PRICE if c['extraction_system'] else 0)
    )


def _check_scenario_weather(c):
    """Check the supplier lead times and the weather model with its records and wind limits."""
    supplier_lead_range = c['supplier_lead_days']
    _require_field(
        isinstance(supplier_lead_range, list)
        and len(supplier_lead_range) == 2
        and all(_numeric_text(x, 1, 180, True) for x in supplier_lead_range)
        and supplier_lead_range[0] <= supplier_lead_range[1],
        'supplier_lead_days',
    )
    _require_field(
        isinstance(c['weather_model'], str) and c['weather_model'] in EXPERIMENT_WEATHER_MODELS, 'weather_model'
    )
    _require_field(isinstance(c['start_season'], str) and c['start_season'] in EXPERIMENT_SEASON_STARTS, 'start_season')
    _require_field(
        c['summer_time'] == 'model_year' or (c['summer_time'] == 'calendar' and c['weather_model'] == 'seasonal'),
        'summer_time',
    )
    _require_field(
        isinstance(c['weather_sequence'], str)
        and c['weather_sequence'] in WEATHER_SEQUENCES
        and (c['weather_sequence'] == 'independent' or c['weather_model'] == 'seasonal'),
        'weather_sequence',
    )
    _require_field(
        isinstance(c['weather_effects'], str) and c['weather_effects'] in EXPERIMENT_WEATHER_EFFECTS, 'weather_effects'
    )
    record = c['weather_record']
    _require_field(
        record is None
        or (isinstance(record, str) and c['weather_model'] == 'seasonal' and _usable_weather_record(record)),
        'weather_record',
    )
    waves = c['wave_record']
    _require_field(
        waves is None
        or (
            isinstance(waves, str)
            and c['metocean_rules'] is True
            and c['weather_model'] == 'seasonal'
            and _usable_wave_record(waves, record)
        ),
        'wave_record',
    )
    limits = c['wind_limits_kmh']
    _require_field(
        isinstance(limits, list)
        and len(limits) == 2
        and all(_numeric_text(x, 1, 300) for x in limits)
        and limits[0] < limits[1]
        and (limits == list(WIND_GUST_LIMITS_KMH) or c['weather_model'] == 'seasonal'),
        'wind_limits_kmh',
    )
    _require_field(_numeric_text(c['weather_loss_scale'], 0, 3), 'weather_loss_scale')
    wave_limit = c['trial_wave_limit_m']
    _require_field(
        wave_limit is None
        or (
            (
                wave_limit == 'ittc'
                or _numeric_text(wave_limit, 0.1, TRIAL_WAVE_LIMIT_CEILING_M)
                or _limits_by_design(wave_limit, c)
            )
            and c['metocean_rules'] is True
        ),
        'trial_wave_limit_m',
    )
    hourly = c['wave_record_hourly']
    _require_field(
        hourly is None
        or (isinstance(hourly, str) and c['wave_record'] is not None and _usable_hourly_record(hourly, record)),
        'wave_record_hourly',
    )
    window = c['trial_window_hours']
    _require_field(type(window) is int and 1 <= window <= 6, 'trial_window_hours')


def _usable_hourly_record(path, record):
    """An hourly wave record can be used if it reads and has all 24 hours of every date of the weather record."""
    try:
        hours = wave_record_hours(path)
        return all(date in hours for date, _ in _historical_records(record)) and all(
            0.0 <= hs <= 30.0 for day in hours.values() for hs in day
        )
    except (OSError, KeyError, ValueError):
        return False


def _portfolio_designs(c):
    """Every design that the scenario's portfolio can hold."""
    if c['order_portfolio'] is not None:
        return {row['vessel_type'] for row in c['order_portfolio']}
    designs = c['portfolio_vessels'] or [
        kind for kind in EXPERIMENT_REFERENCE_BOATS if BOAT_TYPES[kind]['yard_tier'] == 0
    ]
    return set(designs) | set(c['portfolio_refits'] or ())


# The highest sea-trial wave limit a scenario may set (m). It lies above the game's 2.4 m so that a scenario can
# give larger vessels the limits at which the port's bar was restricted for them (experiments/bar_state.py).
TRIAL_WAVE_LIMIT_CEILING_M = 4.0


def _limits_by_design(limits, c):
    """Whether a mapping of sea-trial wave limits names a usable limit for every design of the portfolio."""
    if not (
        isinstance(limits, dict)
        and all(isinstance(kind, str) and kind in BOAT_TYPES for kind in limits)
        and all(_numeric_text(x, 0.1, TRIAL_WAVE_LIMIT_CEILING_M) for x in limits.values())
    ):
        return False
    try:
        return _portfolio_designs(c) <= set(limits)
    except (AttributeError, KeyError, TypeError):
        return False


def ittc_trial_wave_limit(length_m):
    """The significant wave height (m) up to which speed-trial practice runs a trial of a vessel of this length."""
    return round(2.25 * math.sqrt(length_m / 100.0), 2)


def _slipway_design(kind):
    """Whether a civil design can be built on the slipway, with the yard's capacity tiers raised as needed."""
    hull = BOAT_TYPES.get(kind)
    return (
        hull is not None
        and not hull.get('naval_order')
        and all(_minimum_yard_capacity(kind, key) is not None for key in YARD_CAPACITY_TIERS)
    )


def _generated_capacity_levels(c):
    """The capacity tiers that a generated portfolio needs, or None for the reference portfolio."""
    rows = [{'vessel_type': kind} for kind in c['portfolio_vessels'] or ()]
    rows += [{'vessel_type': kind, 'refit': True} for kind in c['portfolio_refits'] or ()]
    return _portfolio_capacity(rows) if rows else None


def _generated_capacity_investment(c):
    """What the capacity tiers of a generated portfolio cost, before the yard opens."""
    levels = _generated_capacity_levels(c)
    return _capacity_investment(levels) if levels else 0


def _check_scenario_model_options(c, default_profile):
    """Check the generated portfolio, weather draws, productivity, marine rules, priorities and prices."""
    designs = c['portfolio_vessels']
    _require_field(
        designs is None
        or (
            isinstance(designs, list)
            and 1 <= len(designs) <= 50
            and all(isinstance(kind, str) and _slipway_design(kind) for kind in designs)
            and c['order_portfolio'] is None
        ),
        'portfolio_vessels',
    )
    refits = c['portfolio_refits']
    _require_field(
        refits is None
        or (
            isinstance(refits, list)
            and len(refits) <= 50
            and all(
                isinstance(kind, str)
                and kind in REFIT_PROFILES
                and _minimum_yard_capacity(kind, 'dock') is not None
                and not BOAT_TYPES[kind].get('naval_order')
                for kind in refits
            )
            and c['order_portfolio'] is None
        ),
        'portfolio_refits',
    )
    prob = c['weather_probabilities']
    _require_field(
        isinstance(prob, list)
        and len(prob) == 3
        and all(_numeric_text(x, 0, 1) for x in prob)
        and abs(sum(prob) - 1) < 1.0e-8,
        localized_text('load_scenario.8'),
    )
    _require_field(_numeric_text(c['productivity_variation'], 0, 0.9), 'productivity_variation')
    _require_field(
        type(c['metocean_rules']) is bool and (not c['metocean_rules'] or c['weather_model'] == 'seasonal'),
        'metocean_rules',
    )
    _require_field(isinstance(c['ruleset'], str) and c['ruleset'] in RULESETS, 'ruleset')
    for key in ('crew_limit', 'work_factors'):
        _require_field(type(c[key]) is bool and (c[key] or c['ruleset'] == 'simulation'), key)
    rules = c['rules']
    _require_field(
        isinstance(rules, list)
        and rules
        and all(isinstance(r, str) and r in EXPERIMENT_RULES for r in rules)
        and len(set(rules)) == len(rules),
        'rules',
    )
    _require_field(type(c['drying_berths']) is bool, 'drying_berths')
    _require_field(
        c['tide_record'] is None
        or (
            isinstance(c['tide_record'], str) and Path(c['tide_record']).is_file() and c['weather_model'] == 'seasonal'
        ),
        'tide_record',
    )
    _require_field(
        c['dock_level'] is None
        or (type(c['dock_level']) is int and 0 <= c['dock_level'] < len(YARD_CAPACITY_TIERS['dock'])),
        'dock_level',
    )
    _require_field(
        _numeric_text(c['channel_shoaling_m'], 0, 2) and (c['channel_shoaling_m'] == 0 or c['metocean_rules']),
        'channel_shoaling_m',
    )
    _require_field(
        type(c['trial_return_tide']) is bool and (not c['trial_return_tide'] or c['wave_record_hourly'] is not None),
        'trial_return_tide',
    )
    _require_field(
        c['hull_crew_per_metre'] is None
        or (_numeric_text(c['hull_crew_per_metre'], 0.05, 5) and c['ruleset'] == 'simulation'),
        'hull_crew_per_metre',
    )
    _require_field(type(c['environmental_inspections']) is bool, 'environmental_inspections')
    order = c['priority_order']
    _require_field(
        order is None
        or (
            isinstance(order, list)
            and all(_numeric_text(x, 1, 10000000, True) for x in order)
            and len(set(order)) == len(order)
        ),
        'priority_order',
    )
    _require_field(
        _numeric_text(c['order_arrival_stretch'], 0.25, 5)
        and (c['order_portfolio'] is None or c['order_arrival_stretch'] == 1),
        'order_arrival_stretch',
    )
    # A fixed portfolio gives its arrival and due days as calendar days; the scale still applies to the work.
    _require_field(_numeric_text(c['time_scale'], 1, 10), 'time_scale')
    _require_field(_numeric_text(c['slipways'], 1, 6, True), 'slipways')
    contributing_factors = c['stage_productivity']
    _require_field(
        isinstance(contributing_factors, list)
        and len(contributing_factors) == 4
        and all(_numeric_text(x, 0.05, 20) for x in contributing_factors),
        'stage_productivity',
    )
    material_prices = c['material_prices']
    _require_field(
        isinstance(material_prices, dict)
        and not set(material_prices) - set(RESOURCE_INFO)
        and all(_numeric_text(v, 0.01, 1.0e7) for v in material_prices.values()),
        'material_prices',
    )
    c['material_prices'] = dict(default_profile['material_prices'], **material_prices)


def _check_order_portfolio(c, order_portfolio, opening_expenditure):
    """Check each order of a fixed portfolio and that the opening cash covers the capacity it needs."""
    _require_field(
        isinstance(order_portfolio, list) and 1 <= len(order_portfolio) <= 100, localized_text('load_scenario.9')
    )
    ids = set()
    for j in order_portfolio:
        fields = {'id', 'vessel_type', 'arrival_day', 'due_day', 'price_eur'}
        _require_field(isinstance(j, dict) and set(j) == fields, localized_text('load_scenario.10'))
        _require_field(
            _numeric_text(j['id'], 1, 10000000, True) and j['id'] not in ids, localized_text('load_scenario.11')
        )
        ids.add(j['id'])
        _require_field(
            isinstance(j['vessel_type'], str) and j['vessel_type'] in BOAT_TYPES, localized_text('load_scenario.12')
        )
        _require_field(_numeric_text(j['arrival_day'], 1, 10000, True), 'arrival_day')
        _require_field(_numeric_text(j['due_day'], j['arrival_day'], 20000, True), localized_text('load_scenario.13'))
        _require_field(_numeric_text(j['price_eur'], 1, 1.0e9), 'price_eur')
    levels = _portfolio_capacity(order_portfolio)
    _require_field(
        c['opening_cash_eur'] >= opening_expenditure + _capacity_investment(levels),
        localized_text('load_scenario.14'),
    )
    if max(levels.values()) > 0 and c['shift'] == 'economy':
        raise ValueError(localized_text('load_scenario.15'))


def _read_scenario(entry_value):
    """Load and check an experiment scenario (a path, a dict or None) and fill in the defaults."""
    c, default_profile = _merge_scenario(entry_value)
    _check_scenario_policies(c)
    workshops = _check_scenario_staffing(c, default_profile)
    opening_expenditure = _scenario_opening_expenditure(c, workshops)
    _require_field(c['opening_cash_eur'] >= opening_expenditure, localized_text('load_scenario.7'))
    _check_scenario_weather(c)
    _check_scenario_model_options(c, default_profile)
    order_portfolio = c['order_portfolio']
    if order_portfolio is not None:
        _check_order_portfolio(c, order_portfolio, opening_expenditure)
    else:
        _require_field(
            c['opening_cash_eur'] >= opening_expenditure + _generated_capacity_investment(c),
            localized_text('load_scenario.14'),
        )
        # As for a fixed portfolio: larger tiers cannot be run on the economy shift.
        levels = _generated_capacity_levels(c)
        if levels and max(levels.values()) > 0 and c['shift'] == 'economy':
            raise ValueError(localized_text('load_scenario.15'))
    return c


def _experiment_random_stream(random_seed_value, stream_channel):
    digest = hashlib.sha256(f'estaleiro-v5/{random_seed_value}/{stream_channel}'.encode('ascii')).digest()
    return random.Random(int.from_bytes(digest, 'big'))


def _experiment_inputs(c, random_seed_value):
    order_portfolio = copy.deepcopy(c['order_portfolio'])
    if order_portfolio is None:
        rng = _experiment_random_stream(random_seed_value, 'encomendas')
        # Five projects compete for two initial berths. Later arrivals are staggered.
        new_builds = (
            c['portfolio_vessels']
            or [kind for kind in EXPERIMENT_REFERENCE_BOATS if BOAT_TYPES[kind]['yard_tier'] == 0]
        ) * 2
        # Each design is built twice and each refit design comes in once. Shuffling a list of the
        # same length draws the same permutation, so a portfolio without refits is unchanged.
        types = [(kind, False) for kind in new_builds] + [(kind, True) for kind in c['portfolio_refits'] or ()]
        rng.shuffle(types)
        order_portfolio = []
        for i, (kind, refit) in enumerate(types):
            scale = c['time_scale']
            input_value = (
                1 if i < 5 else round((3 + (i - 5) * 3 + rng.randrange(3)) * c['order_arrival_stretch'] * scale)
            )
            b = REFIT_PROFILES[kind] if refit else BOAT_TYPES[kind]
            lead_time = input_value + round((b['duration'] + rng.randint(-5, 8)) * scale)
            # Under the simulation ruleset a new build's price carries its calibrated factor; the draw is the same, so
            # the rest of the portfolio is unchanged.
            listed = b['price'] * (
                1.0 if refit or c['ruleset'] != 'simulation' else SIMULATION_PRICE_FACTORS.get(kind, 1.0)
            )
            quoted_price = round(listed * rng.uniform(0.95, 1.08) / 100) * 100
            order = dict(id=i + 1, vessel_type=kind, arrival_day=input_value, due_day=lead_time, price_eur=quoted_price)
            if c['portfolio_refits']:
                # Marked on every order of a portfolio with refits, so that its tables keep one set of columns.
                order['refit'] = refit
            order_portfolio.append(order)
    productivity_by_order = {}
    for j in order_portfolio:
        amp = c['productivity_variation']
        rng = _experiment_random_stream(random_seed_value, f'produtividade/{j["id"]}')
        productivity_by_order[j['id']] = round(rng.uniform(1 - amp, 1 + amp), 8)
    forecast_rng = _experiment_random_stream(random_seed_value, 'tempo')
    seasonal = c['weather_model'] == 'seasonal'
    if seasonal:
        weather_seed = _experiment_random_stream(random_seed_value, 'seasonal-weather').getrandbits(48)
        offset = EXPERIMENT_SEASON_STARTS[c['start_season']]
    incident_samples = _experiment_random_stream(random_seed_value, 'incidentes')
    fire_samples = _experiment_random_stream(random_seed_value, 'incendios')
    strike_samples = _experiment_random_stream(random_seed_value, 'greves')
    theft_samples = _experiment_random_stream(random_seed_value, 'furtos')
    required_resources = {
        key
        for row in order_portfolio
        for phase in range(4)
        for key in NavalEngineering.stage_materials(
            {'type': row['vessel_type'], 'refit': row.get('refit', False)}, phase
        )
    }
    resource_keys = [key for key in RESOURCE_INFO if key in EXPERIMENT_REFERENCE_RESOURCES or key in required_resources]
    suppliers_panel = {k: _experiment_random_stream(random_seed_value, 'fornecedor/' + k) for k in resource_keys}
    defects = {k: _experiment_random_stream(random_seed_value, 'defeito/' + k) for k in resource_keys}
    experiment_calendar = {}
    # Day 1 is for decisions. The first production shift ends on day 2.
    for day in range(1, c['horizon_days'] + 2):
        if seasonal:
            # The same sampler as a campaign's seasonal weather, without its scripted first week.
            calendar_day = offset + day
            weather = with_wind_limits(
                coastal_day(
                    weather_seed,
                    calendar_day,
                    season_date(calendar_day)[0],
                    sequence=c['weather_sequence'],
                    record=c['weather_record'],
                ),
                c['wind_limits_kmh'],
            ).weather
            conditions = dict(weather=weather, weather_factor=WEATHER_FACTORS[weather])
        else:
            conditions = dict(
                weather_factor=forecast_rng.choices((1.0, 0.95, 0.85), weights=c['weather_probabilities'])[0]
            )
        experiment_calendar[day] = dict(
            **conditions,
            incident_draw=incident_samples.random(),
            fire_draw=fire_samples.random(),
            strike_draw=strike_samples.random(),
            theft_draw=theft_samples.random(),
            **{'lead_days_' + k: rng.randint(*c['supplier_lead_days']) for k, rng in suppliers_panel.items()},
            **{'defect_draw_' + k: rng.random() for k, rng in defects.items()},
        )
    return (
        sorted(order_portfolio, key=lambda j: (j['arrival_day'], j['id'])),
        productivity_by_order,
        experiment_calendar,
    )


class ExperimentalYard(Game):
    """The same yard with replication-specific prices and productivity.

    Campaign features that would add noise unrelated to scheduling (labor disputes, the
    seasonal market, hourly workshops and others) are switched off.
    """

    UNION_BARGAINING_ENABLED = False
    LABOR_DISPUTES_ENABLED = False
    # Hours alongside below the draught and below it plus the margin, by order id, with drying berths.
    berth_low_water = None

    def tide_level(self, day, hour):
        """The model's tide, or the hour of the scenario's tide record that falls on this day and clock hour."""
        profile = self.__dict__.get('experiment_profile')
        if profile is None or profile.get('tide_record') is None:
            return super().tide_level(day, hour + self._clock_shift(day))
        levels, dates, starts = _tide_record(profile['tide_record'])
        index = (starts[profile['start_season']] + day - 1) % len(dates)
        offset = 1 if _portuguese_summer_time(dates[index]) else 0
        return levels[(index * 24 + int(hour) - offset) % len(levels)]

    def _clock_ahead(self, day):
        """Hours by which the yard's clock runs ahead of GMT on a day of the run: 1 in summer time, otherwise 0."""
        profile = self.__dict__.get('experiment_profile')
        if profile is not None and profile.get('summer_time') == 'calendar':
            return clock_offset(day + self.calendar_offset)
        return clock_offset(day)

    def _clock_shift(self, day):
        """Hours to add to a clock hour before asking the model's tide, whose own clock counts from the run's first
        day: zero unless the scenario keeps summer time on the calendar's dates."""
        return clock_offset(day) - self._clock_ahead(day)

    def tide_status(self, day=None, hour=None):
        """The model's tide at a clock hour of the run's calendar. The hour of the next turn stays on the model's clock."""
        day = self.day if day is None else day
        hour = CRANE_SHIFT_START if hour is None else hour
        return super().tide_status(day, hour + self._clock_shift(day))

    def tide_clearance(self, job, day=None, hour=CRANE_SHIFT_START, *, channel_depth=None):
        """Depth to spare where the hull moves: that of the berths less the scenario's channel shoaling."""
        profile = self.__dict__.get('experiment_profile')
        shoaling = profile['channel_shoaling_m'] if profile else 0
        return super().tide_clearance(job, day, hour, channel_depth=channel_depth) - shoaling

    def _trial_tide_open(self, job, day, hour):
        """Whether the tide lets a trial leave at this hour and, if the scenario asks, come back after its window."""
        if not self.TIDE_SCHEDULING_ENABLED:
            return True
        if self.tide_clearance(job, day, hour) < 0.0:
            return False
        profile = self.experiment_profile
        return not profile['trial_return_tide'] or (
            self.tide_clearance(job, day, hour + profile['trial_window_hours']) >= 0.0
        )

    def trial_tide_departure(self, job, day=None, earliest=CRANE_SHIFT_START):
        """The first hour of the shift from which the tide lets a trial leave and, if asked, come back."""
        if not self.experiment_profile['trial_return_tide']:
            return super().trial_tide_departure(job, day, earliest)
        day = self.day if day is None else day
        start = max(CRANE_SHIFT_START, math.ceil(earliest))
        end = CRANE_SHIFT_START + self.crane_shift_hours(day)
        return next((hour for hour in range(start, end) if self._trial_tide_open(job, day, hour)), None)

    # The experiments hold each order back until its design is ready instead (see _admit_experiment_orders).
    DESIGN_PHASE_ENABLED = False
    NAVAL_SECURITY_ENABLED = False
    WARRANTY_ENABLED = False
    VESSEL_SERVICES_ENABLED = False
    NAVAL_MARKET_RULES_ENABLED = False
    SEASONAL_MARKET_ENABLED = False
    TRACK_WORK_DAYS = False
    PRODUCTION_VARIANCE_ENABLED = False
    TRACK_CUTTING_RECOVERY = False
    ADVANCED_ENGINEERING = False
    HOURLY_WORKSHOPS = False
    PAINT_OUTSOURCING_ENABLED = False
    TIDE_SCHEDULING_ENABLED = False
    TRACK_MEDICAL_RECOVERY = False
    CRANE_REPAIRS_ENABLED = False
    SIGNED_PROJECTIONS = False
    TRACK_FACILITY_MAINTENANCE = False
    BREAKWATERS_ENABLED = False
    WASTE_TANKER_ENABLED = False
    TRACK_YARD_DISRUPTIONS = False
    TRANSIT_DELAYS_ENABLED = False
    QUALITY_CALENDAR_ENABLED = False
    CHANGE_ORDERS_ENABLED = False
    HIGH_SAFETY_RISK_SLOPE = 0.0
    STORMS_ENABLED = False
    SEASONAL_WEATHER_ENABLED = False
    CYBER_INCIDENTS_ENABLED = False
    ACCEPTANCE_TRIALS_ENABLED = False
    TRIAL_CREW_ENABLED = False
    MEGA_YARD_ENABLED = False
    GROWTH_GATES_ENABLED = False
    REFIT_TRAFFIC_ENABLED = False
    RESEARCH_PROGRAM_ENABLED = False
    PROJECT_SPECIALTIES_ENABLED = False
    ELECTRIC_DELIVERY_BONUS_ENABLED = False
    WASTE_STATION_ENABLED = False
    CHARGING_STATION_ENABLED = False
    ECONOMY_ENABLED = False

    def __init__(self, c, random_seed_value, productivity_by_order, *, experiment_calendar=None):
        super().__init__(random_seed_value, campaign=False, ruleset=c['ruleset'])
        if c['hull_crew_per_metre'] is not None:
            self.hull_crew_per_metre = c['hull_crew_per_metre']
        self.metocean_rules = c['metocean_rules']
        self.metocean_totals = dict.fromkeys(METOCEAN_METRICS, 0)
        if self.metocean_rules:
            # The campaign's marine rules, applied to this yard only. The day's weather, fog, gusts and
            # sea state then all come from the same CERRA day as the experiment calendar.
            self.TIDE_SCHEDULING_ENABLED = self.ACCEPTANCE_TRIALS_ENABLED = True
            self.STORMS_ENABLED = self.SEASONAL_WEATHER_ENABLED = True
            self.experiment_calendar = experiment_calendar or {}
            self.climate_seed = _experiment_random_stream(random_seed_value, 'seasonal-weather').getrandbits(48)
        # The historical experiment starts from the same clean baseline.
        self.pollution = self.air_pollution = 0.0
        self.zones = dict.fromkeys(ZONE_NAMES, 0.0)
        self.dock_pollution = [0.0] * 4
        self.engineers = 0
        self.support_buildings = self._new_support_buildings()
        self.experiment_profile = c
        self.order_factors = productivity_by_order
        # A seasonal experiment's day 1 is the first day of its starting season.
        self.calendar_offset = EXPERIMENT_SEASON_STARTS[c['start_season']] if c['weather_model'] == 'seasonal' else 0
        self.cash = c['opening_cash_eur']
        self.workers = c['workers']
        self.specialists = self._split_staff(self.workers)
        self.shift = c['shift']
        self.set_salary(c['wage_policy'])
        self.safety, self.environment = c['safety_policy'], c['environment_policy']
        self.safety_expert, self.guard_count = c['safety_specialist'], c['guards']
        self.set_supplier(c['supplier'])
        self.inventory = dict.fromkeys(RESOURCE_INFO, 0)
        self.stock_value = dict.fromkeys(RESOURCE_INFO, 0.0)
        self.offers.clear()

    @classmethod
    def from_dict(cls, data):  # noqa: ARG003 - keeps the signature of YardGame.from_dict
        """Refuse to load a save: an experiment is replayed from its scenario and seed."""
        raise ValueError('Campaign saves contain yard state only. Replay an experiment with its scenario and seed.')

    def _calendar_season(self, day):
        return season_date(day + self.calendar_offset)[0]

    def project_engineering_staffed(self, job):  # noqa: ARG002 - overrides the campaign rule
        """Treat every project as staffed with engineers in the reduced model."""
        return True

    @property
    def PLANNING_RATE(self):
        """The nominal work rate per day at the scenario's time scale, for the least-slack rule's remaining days."""
        return Game.PLANNING_RATE / self.experiment_profile['time_scale']

    @property
    def CONGESTION_CREDIT(self):
        """The least-slack rule's allowance for a hull held by a full berth, in days at the scenario's time scale."""
        return Game.CONGESTION_CREDIT * self.experiment_profile['time_scale']

    def production_rate(self, job):
        # Preserve the effects of crew, shift schedule, and weather. The scenario's weather_effects
        # can take away the weather's slowing of the work while the day keeps its weather state.
        """A project's daily progress at the scenario's time scale, with the weather effects the scenario keeps."""
        factor = self.weather_factor
        if self.experiment_profile['weather_effects'] in ('holds', 'none'):
            self.weather_factor = 1.0
        elif self.experiment_profile['weather_loss_scale'] != 1:
            self.weather_factor = max(0.0, 1.0 - self.experiment_profile['weather_loss_scale'] * (1.0 - factor))
        try:
            base = super().production_rate(job)
        finally:
            self.weather_factor = factor
        return (
            base
            * self.experiment_profile['stage_productivity'][min(3, job['stage'])]
            * self.order_factors[job['id']]
            / self.experiment_profile['time_scale']
        )

    def _base_material_price(self, key):
        return round(
            super()._base_material_price(key)
            * self.experiment_profile['material_prices'][key]
            / RESOURCE_INFO[key]['base_price'],
            2,
        )

    def _keep_offer_lead_times(self):
        """The experiment's orders are contracts with fixed due days, measured against those days.

        In a campaign an unsigned offer quotes its delivery time from the day it is signed, so its
        due day moves on while it waits. An order of the experiment waits for a slipway position
        instead, and its due day stays the one in the portfolio, so the rules order the queue by the
        same due days that lateness is measured against.
        """

    def _planning_key(self, project):
        order = self.experiment_profile['priority_order']
        if order is None and getattr(self, 'spt_rule', False):
            # Shortest processing time: the least work left first, ties by arrival and id.
            stages = self.project_stages(project)
            left = sum(s['effort'] for s in stages[project.get('stage', 0) :]) - project.get('progress', 0)
            arrival = project.get('accepted_day', project.get('release_day', project.get('offered_day', 1)))
            return (left, arrival, project['id'])
        if order is None:
            return super()._planning_key(project)
        rank = self.__dict__.setdefault('_priority_rank', {job_id: i for i, job_id in enumerate(order)})
        return (rank.get(project['id'], len(rank)), project['id'])

    def _environment_inspection(self):
        if self.experiment_profile['environmental_inspections']:
            super()._environment_inspection()

    def work_content_factor(self, kind, refit=False):
        """The simulation ruleset's work-content factor, or 1 when the scenario switches it off."""
        profile = self.__dict__.get('experiment_profile')
        if profile is not None and not profile['work_factors']:
            return 1.0
        return super().work_content_factor(kind, refit)

    def hull_crew_limit(self, kind):
        """The crew limit per hull, or the whole workforce when the scenario switches it off."""
        profile = self.__dict__.get('experiment_profile')
        if self.ruleset == 'simulation' and profile is not None and not profile['crew_limit']:
            return self.workers
        return super().hull_crew_limit(kind)

    # Another site's record can bring snow in spring or autumn, as Rotterdam's does in March and November.
    def _snow_possible(self, day):
        return self.experiment_profile['weather_record'] is not None or super()._snow_possible(day)

    # The scenario's trial_wave_limit_m can hold sea trials at a lower offshore wave height than the game's:
    # a fixed height in metres, or 'ittc' for each vessel's limit in speed-trial practice, 2.25 sqrt(L / 100) m
    # for measured waves, with the design's length as L (ITTC Recommended Procedure 7.5-04-01-01.1, 2022).
    def _sea_trial_hold(self, weather, offshore_hs, job=None):
        if job is not None and self._hourly_waves_on():
            # The waves are judged hour by hour in the sailing window (_trial_sailing_window).
            return sea_trial_hold(weather, 0.0, seasonal_weather=self.SEASONAL_WEATHER_ENABLED)
        limit = self.experiment_profile['trial_wave_limit_m']
        if limit == 'ittc' or isinstance(limit, dict):
            limit = self._trial_wave_limit(job) if job is not None else None
        if limit is None:
            return super()._sea_trial_hold(weather, offshore_hs, job)
        reason = sea_trial_hold(weather, 0.0, seasonal_weather=self.SEASONAL_WEATHER_ENABLED)
        if reason or not self.SEASONAL_WEATHER_ENABLED:
            return reason
        return 'swell' if offshore_hs >= limit else ''

    # The scenario's weather_effects can also take away the weather's hold on the crane.
    def crane_weather_hold(self, weather, *, launch):
        """Why the weather holds a crane operation, or '' when the scenario lets the weather only slow the work."""
        if self.experiment_profile['weather_effects'] in ('pace', 'none'):
            return ''
        return super().crane_weather_hold(weather, launch=launch)

    # With metocean_rules, forecasts, trial windows and sea states read the experiment's weather.
    def _weather_on(self, day):
        row = self.experiment_calendar.get(day) if self.metocean_rules else None
        if row is None:
            return super()._weather_on(day)
        return row['weather'], row['weather_factor']

    def _calendar_climate(self, day, weather):
        calendar_day = self.calendar_offset + day
        sample = with_wind_limits(
            coastal_day(
                self.climate_seed,
                calendar_day,
                season_date(calendar_day)[0],
                sequence=self.experiment_profile['weather_sequence'],
                record=self.experiment_profile['weather_record'],
            ),
            self.experiment_profile['wind_limits_kmh'],
        )
        return sample if weather == sample.weather else reported_climate(sample, weather)

    def climate_on(self, day=None, *, forecast=False):
        """The day's climate, read from the experiment's weather when the met-ocean rules are on."""
        if not self.metocean_rules:
            return super().climate_on(day, forecast=forecast)
        day = self.day if day is None else day
        return self._calendar_climate(day, self._marine_air_state(day, forecast))

    def _wave_sample(self, day, weather):
        if not self.metocean_rules:
            return super()._wave_sample(day, weather)
        calendar_day = self.calendar_offset + day
        climate = self._calendar_climate(day, weather)
        sample = marine_wave_sample(
            self.climate_seed, calendar_day, weather, season_date(calendar_day)[0], True, gust_kmh=climate.gust_kmh
        )
        waves = self.experiment_profile['wave_record']
        if waves is None or not climate.date:
            return sample
        # The hindcast sets the offshore sea of the weather day's date. The local wind sea keeps its
        # share of it, and the swell makes up the rest, so wind waves and swell combine to the record.
        wind_speed, wind_from, wind_hs, wind_period, swell_from, _, _ = sample
        hs, period = wave_record_heights(waves)[climate.date]
        wind_hs = min(wind_hs, hs)
        return (
            wind_speed,
            wind_from,
            wind_hs,
            wind_period,
            swell_from,
            math.sqrt(max(0.0, hs * hs - wind_hs * wind_hs)),
            period,
        )

    def _trial_sailing_window(self, job, day, *, forecast=False, hour=None):
        if getattr(self, '_calm_seas', False):
            return (CRANE_SHIFT_START if hour is None else hour), ''
        departure, reason = super()._trial_sailing_window(job, day, forecast=forecast, hour=hour)
        if departure is None or not self._hourly_waves_on():
            return departure, reason
        return self._hourly_trial_window(job, day, departure, forecast=forecast, fixed=hour is not None)

    def _hourly_waves_on(self):
        return self.metocean_rules and self.experiment_profile['wave_record_hourly'] is not None

    def _trial_wave_limit(self, job):
        """The offshore significant wave height (m) from which a trial of this vessel waits."""
        limit = self.experiment_profile['trial_wave_limit_m']
        if limit == 'ittc':
            return ittc_trial_wave_limit(BOAT_TYPES[job['type']]['length'])
        if isinstance(limit, dict):
            return limit[job['type']]
        return SEA_TRIAL_MAX_WAVE_HEIGHT if limit is None else limit

    def _hourly_trial_window(self, job, day, earliest, *, forecast, fixed):
        """The first departure, from `earliest`, whose window of trial_window_hours stays in the shift and under the
        vessel's wave limit in every hour of the weather day's date, or (None, 'swell'). The shift's clock hours are
        turned into GMT with the yard's summer time. A later departure must also find water and no fog."""
        climate = self._calendar_climate(day, self._marine_air_state(day, forecast))
        hours = wave_record_hours(self.experiment_profile['wave_record_hourly'])[climate.date]
        window = self.experiment_profile['trial_window_hours']
        limit = self._trial_wave_limit(job)
        end = CRANE_SHIFT_START + self.crane_shift_hours(day)
        offset = self._clock_ahead(day)
        sailable = False
        for start in [earliest] if fixed else range(earliest, end - window + 1):
            if start + window > end:
                break
            if start != earliest and (climate.fog_at(start) or not self._trial_tide_open(job, day, start)):
                continue
            sailable = True
            if all(hours[int(h - offset) % 24] < limit for h in range(start, start + window)):
                return start, ''
        if sailable or fixed:
            return None, 'swell'
        # No departure left room for the window: the tide closed it unless some hour of the shift had water.
        latest = range(CRANE_SHIFT_START, end - window + 1)
        return None, 'visibility' if any(self._trial_tide_open(job, day, h) for h in latest) else 'tide'

    def paid_survey(self, job_id):
        """Book the acceptance test and count the days that weather, visibility and tide add to a sea trial."""
        job = self._job(job_id)
        calm_day = None
        if self.metocean_rules and job is not None and self.trial_required(job):
            self._calm_seas = True
            try:
                view = self.engineering_view(job)
                calm_day = view['acceptance_day'] if view['ready_to_test'] else None
            finally:
                self._calm_seas = False
        ok, message = super().paid_survey(job_id)
        if ok and calm_day is not None:
            self.metocean_totals['sea_trials'] += 1
            self.metocean_totals['trial_weather_wait_days'] += max(0, job['engineering']['survey_due'] - calm_day)
        return ok, message

    def advance_engineering(self, *, stopped=False, shift_notes=None, stop_reason='operations'):
        """Advance engineering, and record the sea-trial delays the met-ocean rules cause."""
        if not self.metocean_rules or shift_notes is not None:
            return super().advance_engineering(stopped=stopped, shift_notes=shift_notes, stop_reason=stop_reason)
        notes = []
        result = super().advance_engineering(stopped=stopped, shift_notes=notes, stop_reason=stop_reason)
        for note in notes:
            if note['kind'] == 'test_delay' and note['trial']:
                if note['reason'] == 'tide':
                    self.metocean_totals['trial_tide_hold_days'] += 1
                elif note['reason'] in ('storm', 'wind', 'swell', 'visibility'):
                    self.metocean_totals['trial_weather_hold_days'] += 1
        return result

    def _count_planning_day(self, candidates, crane_hours, *, crane_operating):
        if self.metocean_rules and crane_operating:
            closed, busy = localized_text('operations.tide_closed'), localized_text('operations.tide_busy')
            for row in candidates:
                if row['action'] == 'launch' and row['start_hour'] is None:
                    self.metocean_totals['launch_tide_closed_job_days'] += row['reason'] == closed
                    self.metocean_totals['launch_tide_busy_job_days'] += row['reason'] == busy
        return super()._count_planning_day(candidates, crane_hours, crane_operating=crane_operating)


def _queued_for_workshop(g, j):
    """Whether the project waits behind a full workshop in the next shift, in the rule's order."""
    slot = g.shop_position(j)
    return slot is not None and slot[0] > slot[1]


def _assign_experiment_crew(g):
    # The same rule applies across all priority strategies. Recheck the trade for each stage and cycle
    # through the active projects that can work in the next shift, assigning one worker at a time. A project
    # queued behind a full workshop waits without a crew, as automatic crews do in the game; the rule's order
    # decides which project the workshop serves.
    active_jobs = sorted((j for j in g.jobs if j['status'] == 'active'), key=lambda j: j['id'])
    workable = [j for j in active_jobs if not _queued_for_workshop(g, j)] or active_jobs
    for j in active_jobs:
        if j['workers']:
            g.assign_workers(j['id'], -j['workers'])
    if g.ruleset != 'simulation' or not g.experiment_profile['crew_limit']:
        for i in range(g.workers if workable else 0):
            g.assign_workers(workable[i % len(workable)]['id'], 1)
        return
    # Under the simulation rules a hull takes no more than its crew limit; workers left over stay idle.
    room = {j['id']: g.hull_crew_limit(j['type']) for j in workable}
    left = g.workers
    while left and any(room.values()):
        for j in workable:
            if left and room[j['id']]:
                g.assign_workers(j['id'], 1)
                room[j['id']] -= 1
                left -= 1


def _process_experiment_acceptance(g, allow_another_shift):
    if allow_another_shift:
        _schedule_hull_inspections(g)
    for j in list(g.jobs):
        if j['status'] != 'ready':
            continue
        if g.spec_can_deliver(j):
            g.deliver_job(j['id'])
        elif allow_another_shift and g.engineering_view(j)['ready_to_test']:
            g.paid_survey(j['id'])
        elif allow_another_shift and g.engineering_view(j)['can_rework']:
            g.rework_job(j['id'])


def _require_action(result):
    """Stop the run with the game's reason when a set-up action is refused."""
    ok, activity_reason = result
    if not ok:
        raise ValueError(activity_reason)


def _set_up_experiment_yard(
    c, random_seed_value, order_portfolio, productivity_by_order, experiment_calendar, schedule_rule, berth_count
):
    """Build the yard for one case and make the scenario's opening purchases and hires."""
    g = ExperimentalYard(c, random_seed_value, productivity_by_order, experiment_calendar=experiment_calendar)
    g.slipways = c['slipways']
    # SPT is the experiments' own rule: the yard runs it in place of FIFO's order (ExperimentalYard._planning_key).
    g.set_scheduling('fifo' if schedule_rule == 'spt' else schedule_rule)
    g.spt_rule = schedule_rule == 'spt'
    g.next_id = max(g.next_id, max(j['id'] for j in order_portfolio) + 1)
    for _ in range(berth_count - 2):
        _require_action(g.buy_upgrade('bay'))
        g._advance_facility_orders(ready_through=g.day + 6)
    upgrade_investment = c['opening_cash_eur'] - g.cash
    for key in c['green_investments']:
        _require_action(g.buy_green(key))
    green_investment = c['opening_cash_eur'] - g.cash - upgrade_investment
    g.yard_capacity_levels = _portfolio_capacity(order_portfolio)
    if c['dock_level'] is not None:
        g.yard_capacity_levels['dock'] = max(g.yard_capacity_levels['dock'], c['dock_level'])
    _require_field(
        c['drying_berths']
        or all(
            g.berth_bed_depth({'type': p['vessel_type']}) + lowest_tide() >= BOAT_TYPES[p['vessel_type']]['draft']
            for p in order_portfolio
        ),
        'drying_berths',
    )
    g.berth_low_water = {} if c['drying_berths'] else None
    g._money(-_capacity_investment(g.yard_capacity_levels))
    for shop_type, level in c['workshops'].items():
        for _ in range(level - 1):
            _require_action(g.upgrade_shop(shop_type))
            g._advance_facility_orders(ready_through=g.day + 6)
    for role, number in c['apprentices'].items():
        for _ in range(number):
            _require_action(g.hire_intern(role))
    for role in c['trade_training']:
        _require_action(g.staff_training(role))
    if c['extraction_system']:
        _require_action(g.set_air_filter(True))
    if c['cameras'] and not g.install_cameras()[0]:
        raise ValueError(localized_text('simulate_sample.1'))
    if c['safety_training'] and not g.start_safety_training()[0]:
        raise ValueError(localized_text('simulate_sample.2'))
    return g, upgrade_investment, green_investment


def _release_experiment_orders(g, c, arrivals, outstanding_materials):
    """Offer the orders that arrive today and add their materials to the purchase list."""
    for j in arrivals:
        kind = j['vessel_type']
        refit = j.get('refit', False)
        offer = dict(
            id=j['id'],
            type=kind,
            name=f'{REFIT_LABEL} · {BOAT_TYPES[kind]["name"]}' if refit else BOAT_TYPES[kind]['name'],
            price=j['price_eur'],
            release_day=j['arrival_day'],
            # A refit has no design phase: the vessel comes in as soon as a berth is free.
            design_ready_day=j['arrival_day'] + (0 if refit else design_days(BOAT_TYPES[kind], c['time_scale'])),
            offered_day=g.day,
            due=j['due_day'],
            expires=c['horizon_days'] + 2,
        )
        if refit:
            offer['refit'] = True
        offer.update(g._work_factor_terms(kind, refit))
        g.offers.append(offer)
        for phase in range(4):
            for k, q in g.stage_materials({'type': kind, 'refit': refit}, phase).items():
                outstanding_materials[k] += q


def _buy_outstanding_materials(g, experiment_calendar, outstanding_materials):
    """Buy what the cash allows of each outstanding material, with the day's shared lead time and defect draw."""
    for k, item_count in outstanding_materials.items():
        # Revisit unaffordable purchases the next day.
        if not item_count:
            continue
        q = min(100000, item_count, int(max(0, g.cash) / g.material_price(k)))
        if q and g.buy_material(k, q, defect_draw=experiment_calendar[g.day]['defect_draw_' + k])[0]:
            lead_time = round(
                (
                    experiment_calendar[g.day]['lead_days_' + k]
                    + SUPPLIERS[g.supplier]['lead_days']
                    - SUPPLIERS['reliable']['lead_days']
                )
                * g.experiment_profile['time_scale']
            )
            g.shipments[-1]['arrival'] = g.day + max(1, lead_time)
            outstanding_materials[k] -= q


def _admit_experiment_orders(g):
    """Accept offers in the rule's order: a new build once its design and procurement is done and a slipway
    position is free, a refit once a berth is free."""
    for proposal in g.ordered_offers():
        if proposal.get('design_ready_day', 0) > g.day:
            continue
        if g._free_position('dock' if proposal.get('refit') else 'slipway') is None:
            continue
        ok, activity_reason = g.accept_offer(proposal['id'])
        if not ok:
            raise RuntimeError(activity_reason)


def _advance_experiment_shift(g, experiment_calendar):
    """Run the next shift with the replication's shared weather and hazard draws."""
    workday = experiment_calendar[g.day + 1]
    g.advance_day(
        forcing=dict(
            weather_factor=workday['weather_factor'],
            incident_draw=workday['incident_draw'],
            fire_draw=workday['fire_draw'],
            strike_draw=workday['strike_draw'],
            theft_draw=workday['theft_draw'],
            market_closed=True,
            subsidy=0,
        )
    )


def _run_experiment_days(g, c, order_portfolio, experiment_calendar):
    """Play the case day by day until every order is delivered, the yard closes or the horizon ends."""
    outstanding_materials = dict.fromkeys(RESOURCE_INFO, 0)
    inputs = {}
    for j in order_portfolio:
        inputs.setdefault(j['arrival_day'], []).append(j)
    while True:
        # Reassess after the final shift and deliver on the day of the acceptance inspection.
        if g._check_open():
            _process_experiment_acceptance(g, g.day < 1 + c['horizon_days'])
        if not g._check_open() or len(g.completed) == len(order_portfolio) or g.day >= 1 + c['horizon_days']:
            break
        if g.berth_low_water is not None:
            _count_berth_low_water(g)
        for event in g.protection_events:
            if event['day'] == g.day and event['kind'] == 'theft':
                outstanding_materials[event['resource']] += event['quantity']
        # Release each order and start procurement before admitting it to production.
        _release_experiment_orders(g, c, inputs.get(g.day, ()), outstanding_materials)
        _buy_outstanding_materials(g, experiment_calendar, outstanding_materials)
        _admit_experiment_orders(g)
        _assign_experiment_crew(g)
        if g.maintenance < 70:
            g.service_equipment()
        _advance_experiment_shift(g, experiment_calendar)


@lru_cache(maxsize=2)
def _tide_record(path):
    """The levels of an hourly tide record in order, its dates, and the index of each season's first day in the
    record's first year (1 March, 1 June, 1 September, 1 December)."""
    with gzip.open(path, 'rt') if str(path).endswith('.gz') else open(path) as handle:
        rows = [(r['time_gmt'], float(r['level_m'])) for r in csv.DictReader(handle)]
    dates = sorted({stamp[:10] for stamp, _ in rows})
    first = dates[0][:4]
    starts = {
        season: dates.index(f'{first}-{month:02d}-01')
        for season, month in (('spring', 3), ('summer', 6), ('autumn', 9), ('winter', 12))
    }
    return [level for _, level in rows], [date.fromisoformat(d) for d in dates], starts


def _portuguese_summer_time(day):
    """Whether a date keeps Portuguese summer time: from the last Sunday of March to the day before the last Sunday
    of October, as the model's clock does."""

    def last_sunday(month):
        last = date(day.year, month + 1, 1) - timedelta(days=1)
        return last - timedelta(days=(last.weekday() + 1) % 7)

    return last_sunday(3) <= day < last_sunday(10)


def _count_berth_low_water(g):
    """Count today's hours in which each hull at an outfitting berth has less water than its draught, or than its
    draught plus the under-keel margin (drying berths)."""
    for job in g.jobs:
        if job['location'] != 'dock':
            continue
        bed = g.berth_bed_depth(job)
        draft = BOAT_TYPES[job['type']]['draft']
        hours = g.berth_low_water.setdefault(job['id'], [0, 0])
        for hour in range(24):
            water = bed + g.tide_level(g.day, hour)
            hours[0] += water < draft
            hours[1] += water < draft + UNDER_KEEL_MARGIN


def _invoice_checkpoints(g, j):
    """The hull and final invoices of a job, with its total days of late payment and its late invoices."""
    route_checkpoints = {}
    collection_delay = 0
    late_collections = 0
    for item_key in ('hull', 'final'):
        invoice_entry = j['billing'][item_key] if j else None
        route_checkpoints[f'{item_key}_invoice_eur'] = invoice_entry['amount'] if invoice_entry else None
        route_checkpoints[f'{item_key}_payment_due_day'] = invoice_entry['due'] if invoice_entry else None
        route_checkpoints[f'{item_key}_payment_day'] = (invoice_entry['paid_day'] or None) if invoice_entry else None
        if invoice_entry:
            delay = max(0, (invoice_entry['paid_day'] or g.day) - invoice_entry['due'])
            collection_delay += delay
            late_collections += int(delay > 0)
    return route_checkpoints, collection_delay, late_collections


def _order_observations(g, order_portfolio, random_seed_value, schedule_rule, berth_count):
    """One result row per order of the portfolio, delivered or not."""
    indices = {j['id']: j for j in g.completed + g.jobs}
    observation_records = []
    for p in order_portfolio:
        j = indices.get(p['id'])
        delivery = j.get('delivered_day') if j else None
        project_finances = g.project_accounts(j) if j else None
        route_checkpoints, collection_delay, late_collections = _invoice_checkpoints(g, j)
        current_state = (
            'delivered'
            if delivery
            else 'in_progress'
            if j
            else 'not_arrived'
            if p['arrival_day'] > g.day
            else 'not_admitted'
        )
        observation_records.append(
            dict(
                seed=random_seed_value,
                rule=schedule_rule,
                berths=berth_count,
                id=p['id'],
                vessel_type=p['vessel_type'],
                arrival_day=p['arrival_day'],
                due_day=p['due_day'],
                accepted_day=j['accepted_day'] if j else None,
                delivery_day=delivery,
                status=current_state,
                late_days=max(0, delivery - p['due_day']) if delivery else None,
                direct_margin_eur=project_finances['profit'] if delivery else None,
                delivery_quality=g.job_quality(j) if delivery else None,
                customer_satisfaction=j.get('satisfaction') if delivery else None,
                received_eur=project_finances['received'] if project_finances else None,
                receivables_eur=project_finances['outstanding'] if project_finances else None,
                late_invoices=late_collections,
                invoice_days_late=collection_delay,
                **route_checkpoints,
                **(
                    dict(
                        zip(BERTH_LOW_WATER_METRICS[:2], g.berth_low_water.get(p['id'], [0, 0]), strict=True),
                    )
                    if g.berth_low_water is not None
                    else {}
                ),
            )
        )
    return observation_records


def _experiment_run_row(
    g,
    c,
    random_seed_value,
    schedule_rule,
    berth_count,
    order_portfolio,
    observation_records,
    upgrade_investment,
    green_investment,
):
    """The case's result row: outcome, delays, utilization, finance and yard indicators."""
    completed_order_count = [o for o in observation_records if o['delivery_day'] is not None]
    days = g.day - 1
    t = g.planning_totals
    all_orders_delivered = len(completed_order_count) == len(order_portfolio)
    margin = round(sum(o['direct_margin_eur'] for o in completed_order_count), 2)
    n = len(completed_order_count)
    aggregate_delay = sum(o['late_days'] for o in completed_order_count)
    limit = sum(max(0, (o['delivery_day'] or g.day) - o['due_day']) for o in observation_records)
    open_receivable_rows = g.receivables()
    return dict(
        seed=random_seed_value,
        rule=schedule_rule,
        berths=berth_count,
        outcome='environmental_closure'
        if g.inspection['closed']
        else 'complete'
        if all_orders_delivered
        else 'insolvency'
        if g.bankrupt
        else 'horizon',
        observation_days=days,
        orders=len(order_portfolio),
        delivered=n,
        pending=len(order_portfolio) - n,
        total_duration_days=days if all_orders_delivered else None,
        mean_late_days=aggregate_delay / n if n else None,
        portfolio_min_mean_late_days=limit / len(order_portfolio),
        crane_wait_job_days=t['crane_wait_job_days'],
        crane_busy_days=t['crane_busy_days'],
        crane_wind_wait_job_days=t['crane_wind_wait_job_days'],
        crane_hours_used=t['crane_hours_used'],
        crane_hours_available=t['crane_hours_available'],
        crane_utilization_pct=100 * t['crane_hours_used'] / t['crane_hours_available'],
        berth_utilization_pct=100 * t['dock_occupied_days'] / t['dock_capacity_days'],
        slipway_utilization_pct=100 * t['slipway_occupied_days'] / t['slipway_capacity_days'],
        incidents=g.policy_totals['incidents'],
        berth_investment_eur=round(upgrade_investment, 2),
        project_margin_eur=margin,
        cash_flow_without_subsidies_eur=round(g.cash - c['opening_cash_eur'], 2),
        green_investment_eur=green_investment,
        **_experiment_yard_indicators(g, days, completed_order_count, open_receivable_rows, observation_records),
        **(
            dict(
                zip(
                    BERTH_LOW_WATER_METRICS,
                    (
                        sum(hours[0] for hours in g.berth_low_water.values()),
                        sum(hours[1] for hours in g.berth_low_water.values()),
                        sum(hours[0] > 0 for hours in g.berth_low_water.values()),
                    ),
                    strict=True,
                )
            )
            if g.berth_low_water is not None
            else {}
        ),
    )


def _experiment_yard_indicators(g, days, completed_order_count, open_receivable_rows, observation_records):
    """The utility, safety, sustainability, quality, invoicing, supply and staff results of a case."""
    n = len(completed_order_count)
    return dict(
        fires=g.utility_totals['fires'],
        fire_days=g.utility_totals['fire_days'],
        strikes=g.utility_totals['strikes'],
        strike_days=g.utility_totals['strike_days'],
        mean_water_pollution=g.utility_totals['pollution_point_days'] / max(1, days),
        final_reputation=g.reputation,
        wind_energy_kwh=g.utility_totals['generated_kwh'],
        wind_energy_used_kwh=g.utility_totals['used_kwh'],
        grid_energy_kwh=g.utility_totals['grid_kwh'],
        wages_eur=g.utility_totals['wages'],
        thefts=g.protection_totals['thefts'],
        theft_loss_eur=g.protection_totals['theft_loss'],
        environmental_fines=g.inspection['fines'],
        fines_eur=g.inspection['total'],
        final_environment_score=g.environment_score,
        training_coverage_pct=100 * g.training_coverage(),
        security_staff_eur=g.protection_totals['staff_cost'],
        training_eur=g.protection_totals['training_cost'],
        mean_delivery_quality=statistics.mean(o['delivery_quality'] for o in completed_order_count) if n else None,
        mean_delivery_satisfaction=statistics.mean(o['customer_satisfaction'] for o in completed_order_count)
        if n
        else None,
        receivables_eur=round(sum(f['amount'] for f in open_receivable_rows), 2),
        overdue_receivables_eur=round(sum(f['amount'] for f in open_receivable_rows if f['due'] < g.day), 2),
        late_invoices=sum(o['late_invoices'] for o in observation_records),
        invoice_days_late=sum(o['invoice_days_late'] for o in observation_records),
        lots_received=g.supply_totals['lots'],
        defective_lots=g.supply_totals['affected_lots'],
        absent_person_days=g.attendance_totals['absence_days'],
        work_errors=g.attendance_totals['errors'],
        fabrication_wait_job_days=g.shop_waits['fabrication'],
        painting_wait_job_days=g.shop_waits['painting'],
        mean_air_pollution=g.air_totals['exposure'] / max(1, days),
        final_air_score=g.air_score,
        final_water_score=g.water_score,
        **g.metocean_totals,
    )


def _simulate_experiment_case(
    c, random_seed_value, order_portfolio, productivity_by_order, experiment_calendar, schedule_rule, berth_count
):
    """Simulate one replication under one scheduling rule and berth count; return its run row and order rows."""
    g, upgrade_investment, green_investment = _set_up_experiment_yard(
        c, random_seed_value, order_portfolio, productivity_by_order, experiment_calendar, schedule_rule, berth_count
    )
    _run_experiment_days(g, c, order_portfolio, experiment_calendar)
    observation_records = _order_observations(g, order_portfolio, random_seed_value, schedule_rule, berth_count)
    row = _experiment_run_row(
        g,
        c,
        random_seed_value,
        schedule_rule,
        berth_count,
        order_portfolio,
        observation_records,
        upgrade_investment,
        green_investment,
    )
    return row, observation_records


_EXPERIMENT_METRICS = (
    'delivered',
    'pending',
    'total_duration_days',
    'mean_late_days',
    'portfolio_min_mean_late_days',
    'crane_wait_job_days',
    'crane_busy_days',
    'crane_wind_wait_job_days',
    'crane_hours_used',
    'crane_hours_available',
    'crane_utilization_pct',
    'berth_utilization_pct',
    'slipway_utilization_pct',
    'incidents',
    'berth_investment_eur',
    'project_margin_eur',
    'cash_flow_without_subsidies_eur',
    'green_investment_eur',
    'fires',
    'fire_days',
    'strikes',
    'strike_days',
    'mean_water_pollution',
    'final_reputation',
    'wind_energy_kwh',
    'wind_energy_used_kwh',
    'grid_energy_kwh',
    'wages_eur',
    'thefts',
    'theft_loss_eur',
    'environmental_fines',
    'fines_eur',
    'final_environment_score',
    'training_coverage_pct',
    'security_staff_eur',
    'training_eur',
    'mean_delivery_quality',
    'mean_delivery_satisfaction',
    'receivables_eur',
    'overdue_receivables_eur',
    'late_invoices',
    'invoice_days_late',
    'lots_received',
    'defective_lots',
    'absent_person_days',
    'work_errors',
    'fabrication_wait_job_days',
    'painting_wait_job_days',
    'mean_air_pollution',
    'final_air_score',
    'final_water_score',
) + METOCEAN_METRICS


def _summarize_experiment(display_lines):
    summary, paired_comparisons = [], []
    metrics = _EXPERIMENT_METRICS + tuple(k for k in BERTH_LOW_WATER_METRICS if k in display_lines[0])
    runs_by_configuration = {}
    for x in display_lines:
        runs_by_configuration.setdefault((x['rule'], x['berths']), {})[x['seed']] = x
    for (rule, berths), data in runs_by_configuration.items():
        menu_group = list(data.values())
        row = dict(
            rule=rule,
            berths=berths,
            replications=len(menu_group),
            portfolios_completed=sum(x['outcome'] == 'complete' for x in menu_group),
        )
        for k in metrics:
            obs = [x[k] for x in menu_group if x[k] is not None]
            row[k] = statistics.mean(obs) if obs else None
            row['n_' + k] = len(obs)
            row['stdev_' + k] = statistics.stdev(obs) if len(obs) >= 2 else None
        summary.append(row)
        sample_references = []
        if rule != 'fifo' and ('fifo', berths) in runs_by_configuration:
            sample_references.append(('fifo', berths))
        if berths != 2:
            sample_references.append((rule, 2))
        for r0, d0 in sample_references:
            reference = runs_by_configuration[r0, d0]
            for k in metrics:
                paired_deltas = [
                    x[k] - reference[s][k] for s, x in data.items() if x[k] is not None and reference[s][k] is not None
                ]
                paired_comparisons.append(
                    dict(
                        rule=rule,
                        berths=berths,
                        reference_rule=r0,
                        reference_berths=d0,
                        metric=k,
                        pair_count=len(paired_deltas),
                        mean_difference=statistics.mean(paired_deltas) if paired_deltas else None,
                        difference_stdev=statistics.stdev(paired_deltas) if len(paired_deltas) > 1 else None,
                        standard_error=statistics.stdev(paired_deltas) / math.sqrt(len(paired_deltas))
                        if len(paired_deltas) > 1
                        else None,
                    )
                )
    return summary, paired_comparisons


def _write_experiment_csv(folder_path, display_name, display_lines):
    with (folder_path / display_name).open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(display_lines[0]))
        writer.writeheader()
        writer.writerows(display_lines)


def _write_experiment_json(folder_path, display_name, report_data):
    (folder_path / display_name).write_text(
        json.dumps(report_data, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8'
    )


def _run_experiment_cases(c, random_seed_value, repeat_count, rules, berth_capacities, work_progress):
    """Simulate every rule and berth count for each replication and collect the result rows."""
    experiment_runs, portfolio_export_rows, calendar_export_rows, observation_records = [], [], [], []
    for s in range(random_seed_value, random_seed_value + repeat_count):
        order_portfolio, productivity_by_order, experiment_calendar = _experiment_inputs(c, s)
        portfolio_export_rows.extend(
            dict(seed=s, **p, productivity_factor=productivity_by_order[p['id']]) for p in order_portfolio
        )
        calendar_export_rows.extend(dict(seed=s, day=d, **x) for d, x in experiment_calendar.items())
        for berths in berth_capacities:
            for rule in rules:
                row, yard_projects = _simulate_experiment_case(
                    c, s, order_portfolio, productivity_by_order, experiment_calendar, rule, berths
                )
                experiment_runs.append(row)
                observation_records.extend(yard_projects)
                if work_progress is not None:
                    work_progress(len(experiment_runs), len(berth_capacities) * len(rules) * repeat_count)
    return experiment_runs, portfolio_export_rows, calendar_export_rows, observation_records


def _experiment_protocol(c):
    """The protocol notes of the manifest, worded for the scenario's weather model and marine rules."""
    return [
        localized_text('run_experiment.run_manifest.protocol.1'),
        localized_text('run_experiment.run_manifest.protocol.2'),
        'All nine runs in each replication use the same order portfolio and external conditions. The dynamic '
        'market is disabled so scheduling rules can be compared on identical orders.',
        (
            'The productivity factors for clear skies, light rain, and strong winds are 1, 0.95, and 0.85 '
            'respectively. Daily accident probability depends on scheduled working hours, crane use, and safety '
            'conditions.'
        )
        if c['weather_model'] == 'synthetic'
        else (
            (
                f"Each day's weather is drawn from the CERRA reanalysis days (1991–2020) of its season at Figueira "
                f'da Foz, as in a campaign, and day 1 is the first day of {c["start_season"]}. '
                if c['weather_sequence'] == 'independent'
                else f'Each model year replays one complete year of the CERRA reanalysis (1991–2020) at Figueira da '
                f'Foz, drawn at random and read from 1 March, so consecutive days keep their observed '
                f'persistence; day 1 is the first day of {c["start_season"]}. '
            )
            + 'The productivity '
            'factor of the eleven weather states ranges from 0.60 to 1, and daily accident probability also '
            'depends on the weather, scheduled working hours, crane use, and safety conditions. '
            + (
                'Tide windows for launches and sea trials, sea trials with their weather, sea-state and '
                'visibility holds, and storms are switched on (metocean_rules).'
                if c['metocean_rules']
                else 'Tide windows and sea trials are not modelled in the experiment.'
            )
        ),
        (
            'Crane shifts last 6, 8, or 10 hours. Launches take 5 or 6 hours and are postponed in strong winds. '
            'Propulsion installation takes 2 to 4 hours. Crane utilization is measured against total shift hours.'
        )
        if c['weather_model'] == 'synthetic'
        else (
            'Crane shifts last 6, 8, or 10 hours. Launches take 5 or 6 hours and are postponed in strong winds '
            'or storms; engine lifts are postponed in storms. Propulsion installation takes 2 to 4 hours. Crane '
            'utilization is measured against total shift hours.'
        ),
        localized_text('run_experiment.run_manifest.protocol.3'),
        'The experiment starts without inventory. Materials are purchased on the day the order arrives, '
        "regardless of its acceptance date. The daily baseline lead time is adjusted by the chosen supplier's "
        'difference from the standard supplier, with a minimum of one day. For each material and day, a shared '
        "random draw is compared with the supplier's defect probability. Rejected items are replaced under "
        'warranty. Insufficient funds delay purchases.',
        'Employees are assigned in job ID order, with priority given to the skills required for each stage. '
        'Equipment is serviced when its condition drops below 70. Delivery follows successful hull and acceptance '
        'inspections. Workshop levels, apprentices, and skills training are set at the start. Staff absences '
        'receive no automatic cover.',
        'The scenario sets wages, safety measures, and environmental investment. Improved working conditions can '
        'end a strike. Early payments for strike settlements and emergency repairs require a decision.',
        'Fire, strike, and theft use shared daily random draws across conditions within each replication. Stolen '
        "items are reordered on the next decision day. Energy comes from the game's electricity balance.",
        'The scenario sets training, the safety specialist, security guards, and cameras. The experiment ends if '
        'environmental violations close the yard. Grant and loan applications require a decision.',
        'Payment follows the contract milestones. Payment delays depend on the random seed, order, and milestone. '
        'The hull payment may arrive before delivery. Receivables are reported separately from cash at final '
        'delivery, when the time limit is reached, or when the yard closes.',
    ]


def _experiment_metric_notes():
    """The manifest's definitions of the reported metrics."""
    return {
        'sustainability': 'mean_water_pollution and mean_air_pollution measure average end-of-shift water and air '
        'pollution out of 100. final_water_score and final_air_score are water and air quality scores, '
        'where higher is better. The environment score uses the lower of the two plus any '
        'maturing perimeter planting contribution, up to 100. Fire and '
        'strike days are counted separately and can overlap.',
        'energy': localized_text('run_experiment.run_manifest.indicators.energy.1'),
        'wages_eur': localized_text('run_experiment.run_manifest.indicators.wages_eur.1'),
        'mean_late_days': localized_text('run_experiment.run_manifest.indicators.mean_delay_days.1'),
        'portfolio_min_mean_late_days': 'The average of max(0, delivery day or last observation day − deadline) '
        'across all orders. For unfinished jobs, this is a lower bound on the '
        'final delay.',
        'total_duration_days': localized_text('run_experiment.run_manifest.indicators.total_duration_days.1'),
        'crane_wait_job_days': 'Total job-days for jobs ready but waiting for crane service and launches '
        'postponed by wind. Excludes jobs awaiting a berth, supplies, or crew.',
        'utilization': 'Crane utilization is hours used divided by total crane shift hours. Berth and slipway '
        'utilization is occupied positions at shift end divided by total position-days. Both are '
        'reported as percentages.',
        'project_margin_eur': 'For delivered jobs, the contract price plus bonuses minus late penalties, '
        'materials, labor, inspections, and rework. Excludes overhead and capital '
        'investment.',
        'cash_flow_without_subsidies_eur': 'Change in the cash balance from actual payments, purchases, investments, '
        'and overhead. The daily subsidy is disabled.',
        'invoicing': 'receivables_eur includes hull and final invoices unpaid on the last day. '
        'overdue_receivables_eur is the overdue balance. late_invoices and '
        'invoice_days_late count late invoices and total days overdue up to payment or the last '
        'observation day.',
        'quality_and_satisfaction': 'Average quality and satisfaction scores out of 100 for delivered jobs. The '
        'fields are blank when no jobs were delivered. Individual job results appear in '
        'orders.csv.',
        'procurement': 'lots_received counts original lots purchased, and defective_lots counts lots with '
        'rejected items. Warranty replacements are excluded from purchase counts.',
        'staff_and_workshops': 'absent_person_days counts person-days absent, and work_errors counts '
        'execution errors. Waits for fabrication or painting capacity are summed in days '
        'per job.',
        'paired_results': 'Each result is paired with a reference from the same random seed. The reference is FIFO at the '
        'same capacity or two berths under the same rule. Matching requires both results. At least two '
        'pairs are needed for the sample standard deviation and standard error.',
        'summary': localized_text('run_experiment.run_manifest.indicators.summary.1'),
    }


def _experiment_manifest(c, random_seed_value, repeat_count, rules, berth_capacities):
    """The manifest describing the model, the scenario's weather and the experiment's protocol."""
    return {
        'model': 'Game.advance_day',
        'version': yard_sim.__version__,
        'save_format': Game.VERSION,
        'python': platform.python_version(),
        'source': c['source'],
        'utc_timestamp': datetime.now(UTC).isoformat(),
        'first_seed': random_seed_value,
        'replications': repeat_count,
        'cases_per_replication': len(berth_capacities) * len(rules),
        'slipways': c['slipways'],
        'cranes': 1,
        'berths': berth_capacities,
        'rules': rules,
        'weather_model': c['weather_model'],
        **(
            {
                'start_season': c['start_season'],
                'weather_sequence': c['weather_sequence'],
                'wind_limits_kmh': c['wind_limits_kmh'],
                'weather_record': _record_manifest(c['weather_record']),
                'wave_record': _record_manifest(c['wave_record']),
                **(
                    {
                        'wave_record_hourly': _record_manifest(c['wave_record_hourly']),
                        'trial_window_hours': c['trial_window_hours'],
                    }
                    if c['wave_record_hourly'] is not None
                    else {}
                ),
            }
            if c['weather_model'] == 'seasonal'
            else {}
        ),
        'time_scale': c['time_scale'],
        'weather_effects': c['weather_effects'],
        **({'weather_loss_scale': c['weather_loss_scale']} if c['weather_loss_scale'] != 1 else {}),
        **({'trial_wave_limit_m': c['trial_wave_limit_m']} if c['trial_wave_limit_m'] is not None else {}),
        **({'crew_limit': False} if not c['crew_limit'] else {}),
        **({'work_factors': False} if not c['work_factors'] else {}),
        **({'rules': c['rules']} if c['rules'] != ['fifo', 'edd', 'slack'] else {}),
        **({'drying_berths': True} if c['drying_berths'] else {}),
        **({'dock_level': c['dock_level']} if c['dock_level'] is not None else {}),
        **({'tide_record': _record_manifest(c['tide_record'])} if c['tide_record'] is not None else {}),
        **({'channel_shoaling_m': c['channel_shoaling_m']} if c['channel_shoaling_m'] else {}),
        **({'trial_return_tide': True} if c['trial_return_tide'] else {}),
        **({'summer_time': c['summer_time']} if c['summer_time'] != 'model_year' else {}),
        'protocol': _experiment_protocol(c),
        'metrics': _experiment_metric_notes(),
        'validation': localized_text('run_experiment.run_manifest.validation.1'),
    }


def _add_source_hashes(experiment_manifest):
    """Record the hashes of the model's source files in the manifest, when they are on disk."""
    package_root = Path(yard_sim.__file__).parent
    distribution = package_root.parent
    model_source = distribution / 'mondego.py' if package_root.is_dir() else distribution
    experiment_manifest['source_sha256'] = None
    if isinstance(model_source, (str, os.PathLike)):
        try:
            experiment_manifest['source_sha256'] = hashlib.sha256(Path(model_source).read_bytes()).hexdigest()
            # In a source checkout the simulation rules live outside the launcher.
            # The standalone hash already covers the bundled package.
            if package_root.is_dir():
                experiment_manifest['source_modules_sha256'] = {
                    path.relative_to(package_root.parent).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in sorted(package_root.rglob('*.py'))
                }
        except OSError:
            # Interactive sessions may have no source file on disk.
            pass


def _write_experiment_results(folder_path, c, tables, random_seed_value, repeat_count, rules, berth_capacities):
    """Write the result tables, the scenario and, last, the manifest with the hashes of every file."""
    for display_name, display_lines in tables:
        _write_experiment_csv(folder_path, display_name, display_lines)
    _write_experiment_json(folder_path, 'scenario.json', c)
    experiment_manifest = _experiment_manifest(c, random_seed_value, repeat_count, rules, berth_capacities)
    _add_source_hashes(experiment_manifest)
    experiment_manifest['sha256'] = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder_path.iterdir())
    }
    _write_experiment_json(folder_path, 'manifest.json', experiment_manifest)


def run_experiment(
    route_destination, *, repeat_count=10, random_seed_value=42, experiment_scenario=None, work_progress=None
):
    "Run the complete paired experiment. The progress callback receives the completed and total runs."
    if type(repeat_count) is not int or not 1 <= repeat_count <= 500:
        raise ValueError(localized_text('run_experiment.1'))
    if type(random_seed_value) is not int or not -(10**12) <= random_seed_value <= 10**12:
        raise ValueError(localized_text('run_experiment.2'))
    c = _read_scenario(experiment_scenario)
    rules = tuple(c['rules'])
    berth_capacities = (2, 3, 4)
    experiment_runs, portfolio_export_rows, calendar_export_rows, observation_records = _run_experiment_cases(
        c, random_seed_value, repeat_count, rules, berth_capacities, work_progress
    )
    summary, paired_comparisons = _summarize_experiment(experiment_runs)
    scene_root_node = Path(route_destination).expanduser().resolve()
    scene_root_node.mkdir(parents=True, exist_ok=True)
    # Give each run a unique name, including simultaneous runs.
    folder_path = Path(tempfile.mkdtemp(prefix='experiment_' + str(random_seed_value) + '_', dir=scene_root_node))
    try:
        tables = (
            ('runs.csv', experiment_runs),
            ('orders.csv', observation_records),
            ('summary.csv', summary),
            ('pairs.csv', paired_comparisons),
            ('portfolio.csv', portfolio_export_rows),
            ('calendar.csv', calendar_export_rows),
        )
        _write_experiment_results(folder_path, c, tables, random_seed_value, repeat_count, rules, berth_capacities)
    except BaseException:
        shutil.rmtree(folder_path, ignore_errors=True)
        raise
    return dict(directory=str(folder_path), runs=experiment_runs, summary=summary, paired_results=paired_comparisons)


class _EnglishHelpFormatter(argparse.HelpFormatter):
    """Help formatter that titles the usage line "Usage:"."""

    def add_usage(self, usage, actions, groups, prefix=None):
        super().add_usage(usage, actions, groups, prefix if prefix is not None else 'Usage: ')


class _EnglishArgumentParser(argparse.ArgumentParser):
    """Argument parser for an analysis command, with English section titles."""

    def __init__(self, mode, description):
        super().__init__(
            prog=f'{Path(sys.argv[0]).name} {mode}',
            description=description,
            formatter_class=_EnglishHelpFormatter,
            add_help=False,
        )
        self._positionals.title = 'Positional arguments'
        self._optionals.title = 'Options'
        self.add_argument('-h', '--help', action='help', help='Show this help and exit.')

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, f'{self.prog} · Error · {message}\n')


def experiment_cli(argv):
    """Run the --experiment command: parse its options, run the experiment and write the results."""
    parser = _EnglishArgumentParser('--experiment', 'Compare shipyard scheduling rules on the same set of orders.')
    parser.add_argument(
        '--runs', type=int, default=10, metavar='NUMBER', help='Number of experiment replications. Default: 10.'
    )
    parser.add_argument('--seed', type=int, default=42, metavar='NUMBER', help='First random seed. Default: 42.')
    parser.add_argument(
        '--scenario', metavar='JSON', help='Scenario file. You can reuse scenario.json from a previous experiment.'
    )
    parser.add_argument(
        '--output', default='experiments', metavar='DIRECTORY', help='Directory for experiment results.'
    )
    parser.add_argument(
        '--weather',
        choices=EXPERIMENT_WEATHER_MODELS,
        help='Daily weather: "synthetic" (clear, light rain or strong winds, the default) or '
        '"seasonal" (CERRA reanalysis days by season, as in a campaign). Overrides the scenario.',
    )
    parser.add_argument(
        '--start-season',
        choices=tuple(EXPERIMENT_SEASON_STARTS),
        metavar='SEASON',
        help='Season of day 1 with seasonal weather: spring, summer, autumn or winter. Overrides the scenario.',
    )
    parser.add_argument(
        '--ruleset',
        choices=RULESETS,
        help='"game" (the default: a hull alone takes the whole crew) or "simulation" (one hull takes at most '
        'its crew limit, about one worker for every two metres of length). Overrides the scenario.',
    )
    parser.add_argument(
        '--crew-per-metre',
        type=float,
        metavar='NUMBER',
        help="Simulation rules only: workers per metre of length in a hull's crew limit. Default: "
        f'{HULL_CREW_PER_METRE}. Overrides the scenario.',
    )
    parser.add_argument(
        '--opening-cash',
        type=float,
        metavar='EUR',
        help='Cash at the start of every run, in euros. Overrides the scenario.',
    )
    args = parser.parse_args(argv)
    try:
        scenario = args.scenario
        overrides = {
            key: value
            for key, value in (
                ('weather_model', args.weather),
                ('start_season', args.start_season),
                ('ruleset', args.ruleset),
                ('hull_crew_per_metre', args.crew_per_metre),
                ('opening_cash_eur', args.opening_cash),
            )
            if value is not None
        }
        if overrides:
            if scenario is None:
                scenario = {}
            else:
                with open(scenario, encoding='utf-8-sig') as f:
                    scenario = json.load(f)
                if not isinstance(scenario, dict):
                    raise ValueError(localized_text('load_scenario.1'))
            scenario = dict(scenario, **overrides)
        result_value = run_experiment(
            args.output, repeat_count=args.runs, random_seed_value=args.seed, experiment_scenario=scenario
        )
    except (OSError, ValueError) as error_detail:
        parser.error(str(error_detail))
    print(f'Completed {len(result_value["runs"])} experiment runs. Results directory: {result_value["directory"]}')
    return 0
