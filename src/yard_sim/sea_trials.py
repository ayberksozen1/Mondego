"""Sea trial scheduling, measurements and contract acceptance rules."""

import math
import random


def propulsion_flow(profile_data, vessel_speed_kn):
    "Instantaneous power or fuel flow equals auxiliary load plus the cubic speed term."
    r = min(1.05, max(0.0, vessel_speed_kn / profile_data['speed_kn']))
    return profile_data['hotel_rate'] + profile_data['drive_rate'] * r**3


def next_trial_day(earliest, available, booked, next_inspection_day, weather_block, *, check_weather=True):
    """Find the first bookable inspection with enough free crew and a sailing window."""
    limit = earliest + 21
    day = next_inspection_day(earliest)
    while day is not None and (not check_weather or day <= limit):
        taken = booked.get(day, {})
        if all(taken.get(role, 0) < count for role, count in available.items()) and (
            not check_weather or not weather_block(day, forecast=True)
        ):
            return day
        day = next_inspection_day(day + 1)
    return None


def trial_fault(seed, job_id, attempts, quality, length, checklist_saving, diver_saving):
    """Use the original per-attempt random stream so reloading preserves the result."""
    complexity = min(0.075, max(0.0, length - 18.0) * 0.002)
    risk = min(0.68, 0.04 + max(0.0, 85.0 - quality) * 0.014 + complexity)
    risk *= 1.0 - checklist_saving
    risk *= 1.0 - diver_saving
    draw = random.Random(f'acceptance/{seed}/{job_id}/{attempts}').random()
    return draw < risk


def trial_performance(job, quality, weather, civil_trial, phase_rows, *, advanced, projection, fault):
    """Calculate sea trial conditions using installation quality and previous rework."""
    engineering = job['engineering']
    audit = job.get('quality_audit', {})
    corrected_outfit = audit.get('state') == 'repaired' and audit['phase'] == 2
    open_defect = job.get('intermediate_check', {}).get('state') == 'defect' and not corrected_outfit
    sea_factor = {'light_rain': 0.985, 'heavy_rain': 0.975}.get(weather, 1.0)
    if advanced:
        if engineering['revision'] or projection:
            # Forecasts assume a compliant assembly until a test exposes a problem.
            quality, open_defect, fault = max(quality, 92.0), False, False
        efficiency = min(1.0, 0.89 + 0.0012 * quality)
        if fault:
            efficiency *= 0.96
        systems_ok = quality >= 66.0 and not fault
    else:
        if engineering['revision']:
            quality, open_defect = max(quality, 84.0), False
        efficiency = 0.86 + 0.0013 * quality
        systems_ok = quality >= 69.0
    scores = []
    if civil_trial:
        for _, phase, _ in civil_trial['checks']:
            measured = phase_rows[phase]['score']
            rating = 0.75 * quality + 0.25 * (quality if measured is None else measured)
            scores.append(round(rating * sea_factor, 2))
    gates = 3 if job['engine_installed'] and not open_defect and systems_ok else 2
    return dict(
        gates=gates,
        efficiency=efficiency,
        sea_factor=sea_factor,
        duration=civil_trial['duration'] if civil_trial else 45.0,
        civil_scores=scores,
    )


def trial_measurements(profile, *, gates=3, efficiency=1.0, sea_factor=1.0, duration=45.0, civil_scores=()):
    """The raw measurements of a sea trial for a vessel's profile, scaled by efficiency and the sea."""
    speed = profile['cruise_kn']
    rate = propulsion_flow(profile, speed) / efficiency
    return dict(
        gates=gates,
        speed_kn=profile['speed_kn'] * 0.975 * efficiency * sea_factor,
        turn_deg_s=profile['turn_deg_s'] * 0.83 * efficiency * sea_factor,
        cruise_speed_kn=speed,
        cruise_rate=rate,
        elapsed=duration,
        distance_nm=speed * duration / 3600,
        used=rate * duration / 3600,
        civil_scores=civil_scores,
    )


def repair_days(job, length, checks, *, advanced):
    """Days of repair after a failed sea trial, from the vessel's type and length and the failed checks."""
    days = 2 if job['type'] == 'electric' and not job.get('refit') else 1
    if advanced:
        days += int(length >= 18.0)
        days += int(length > 32.0)
    reports = job.get('engineering', {}).get('reports', ())
    if checks and reports:
        failed = {row['label'] for row in reports[-1]['rows'] if not row['passed']}
        days += sum(label in failed for label, _, _ in checks)
    return days


REWORK_CHARGES = {
    'service': 1800,
    'fishing': 2600,
    'electric': 2400,
    'patrol': 3200,
    'yacht': 4200,
    'steel_workboat': 3800,
    'wood_launch': 2100,
    'harbor_rib': 1500,
    'day_cruiser': 2200,
    'rescue_launch': 3100,
    'electric_taxi': 2400,
    'coastal_ferry': 6500,
    'harbor_tug': 7500,
    'coastal_freighter': 9200,
    'car_ferry': 11000,
    'fishing_skiff': 1100,
    'motor_yacht_22': 8400,
    'motor_yacht_28': 12200,
    'motor_yacht_35': 17500,
    'electric_cat_9': 2700,
    'pilot_boat_14': 4200,
    'superyacht_42': 24700,
    'superyacht_55': 38000,
    'canoe_3': 160,
    'pedalo_4': 280,
    'sailing_yacht_12': 2800,
    'crew_cat_18': 5000,
    'buoy_tender_24': 8500,
    'research_vessel_48': 27000,
    'floating_home_6': 1250,
    'floating_home_11': 2850,
    'dive_boat_7': 1850,
    'dive_boat_15': 5100,
    'training_dinghy': 180,
    'racing_dinghy': 230,
}


def rework_base_charge(vessel_type, vessel):
    """The base charge for reworking a vessel after a failed sea trial."""
    if vessel_type in REWORK_CHARGES:
        return REWORK_CHARGES[vessel_type]
    return round(220 * vessel['length'] + 51 * vessel['launch_mass_t'])


def evaluate_trial_rows(profile, measurements, yacht_rows, labels):
    """Apply the contract limits to raw measurements before rounding display values."""
    targets = profile['targets']
    cruise_speed = measurements['cruise_speed_kn']
    covered_distance = cruise_speed >= profile['cruise_kn'] * 0.30 and measurements['cruise_rate'] > 0
    if covered_distance:
        ratio = (profile['cruise_kn'] / cruise_speed) ** 3
        rate = profile['hotel_rate'] + max(0.0, measurements['cruise_rate'] - profile['hotel_rate']) * ratio
        consumption = max(profile['consumption'], rate / profile['cruise_kn'])
        usable_range = min(profile['range_nm'], profile['reserve'] / consumption)
    else:
        consumption, usable_range = 0.0, 0.0
    criteria = [
        (labels['systems'], min(3, measurements['gates']), 3, '/3', True),
        (
            labels['speed'],
            min(measurements['speed_kn'], profile['speed_kn']),
            targets['speed_kn'],
            labels['knots'],
            True,
        ),
        (labels['turn'], min(measurements['turn_deg_s'], profile['turn_deg_s']), targets['turn_deg_s'], '°/s', True),
    ]
    if profile['drive'] is not None:
        criteria.extend(
            (
                (labels['consumption'], consumption, targets['consumption'], profile['unit'], False),
                (labels['range'], usable_range, targets['range_nm'], labels['miles'], True),
            )
        )
    if profile.get('civil_trial') and measurements.get('civil_scores'):
        criteria.extend(
            (label, measured, target, '/100', True)
            for (label, _, target), measured in zip(profile['civil_trial']['checks'], measurements['civil_scores'])
        )
    criteria.extend(
        (row['label'], row['score'] if row['score'] is not None else 0.0, row['target'], '/100', True)
        for row in yacht_rows
    )
    rows = []
    for label, value, target, unit, minimum in criteria:
        passed = value >= target if minimum else covered_distance and value <= target
        rows.append(
            dict(label=label, value=round(value, 2), target=target, unit=unit, passed=bool(passed), minimum=minimum)
        )
    return rows


def measurement_error(measurements):
    """The name of the first malformed field of a set of trial measurements, or None when all are valid."""
    if (
        not isinstance(measurements, dict)
        or type(measurements.get('gates')) is not int
        or not 0 <= measurements['gates'] <= 3
    ):
        return 'gates'
    fields = ('speed_kn', 'turn_deg_s', 'cruise_speed_kn', 'cruise_rate', 'elapsed', 'distance_nm', 'used')
    if any(
        type(measurements.get(field)) not in (int, float)
        or not math.isfinite(measurements[field])
        or not 0 <= measurements[field] <= 1.0e6
        for field in fields
    ):
        return 'measurement'
    return ''
