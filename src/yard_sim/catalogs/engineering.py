"""Engineering definitions used by the shipyard simulation."""

from yard_sim import sea_trials
from yard_sim.catalogs.materials import ENGINE_MODELS
from yard_sim.catalogs.vessels import _FLEET_DESIGNS
from yard_sim.resources import localized_text

MARINE_BATTERY_PACKS = {
    'leve': {
        'label': localized_text('engineering_packages.light_package.label.1'),
        'capacity': 110,
        'mass_kg': 693,
        'power_kw': 95,
    },
    'normal': {
        'label': localized_text('engineering_packages.normal.label.1'),
        'capacity': 160,
        'mass_kg': 1008,
        'power_kw': 140,
    },
    'longo': {
        'label': localized_text('engineering_packages.extended_package.label.1'),
        'capacity': 215,
        'mass_kg': 1355,
        'power_kw': 145,
    },
}


# Cruise speed in knots, maximum speed, effective power at full load, mass,
# and the usable route reserve. Reserve volumes are in liters except for
# electric drives, where the installed battery sets the usable energy.
_NAVAL_TRIAL_PROFILES = {
    'service': dict(
        cruise=12.0,
        speed=21.2,
        power=104.0,
        mass=2300,
        reserve=188.0,
        turn=42.0,
        accel=3.8,
        limits=(14.0, 10.0, 72.0, 2.5),
        route=((0, 21, 9), (13, 59, 9), (-3, 100, 9)),
        brief=localized_text('sea_trials.service.brief.1'),
    ),
    'fishing': dict(
        cruise=8.0,
        speed=15.6,
        power=146.0,
        mass=6700,
        reserve=650.0,
        turn=36.0,
        accel=2.2,
        limits=(11.0, 11.0, 210.0, 2.9),
        route=((-5, 22, 8), (14, 62, 7), (-8, 101, 8)),
        brief=localized_text('sea_trials.fishing.brief.1'),
    ),
    'electric': dict(
        cruise=10.0,
        speed=17.8,
        power=140.0,
        mass=3950,
        reserve=0.0,
        turn=41.0,
        accel=3.0,
        limits=(14.0, 10.0, 44.0, 3.15),
        route=((2, 20, 8), (17, 60, 7.5), (-4, 102, 8)),
        brief=localized_text('sea_trials.electric.brief.1'),
    ),
    'patrol': dict(
        cruise=13.0,
        speed=22.8,
        power=168.0,
        mass=5600,
        reserve=400.0,
        turn=43.0,
        accel=3.5,
        limits=(18.0, 14.0, 150.0, 2.50),
        route=((-7, 24, 7.5), (14, 59, 7.0), (-8, 106, 7.5)),
        brief=localized_text('sea_trials.patrol.brief.1'),
    ),
    'yacht': dict(
        cruise=11.0,
        speed=19.5,
        power=245.0,
        mass=12300,
        reserve=880.0,
        turn=28.0,
        accel=2.05,
        limits=(14.0, 7.0, 250.0, 3.15),
        route=((3, 23, 10), (16, 65, 10), (-1, 108, 11)),
        brief=localized_text('sea_trials.yacht.brief.1'),
    ),
    'steel_workboat': dict(
        cruise=7.0,
        speed=10.8,
        power=150.0,
        mass=14500,
        reserve=510.0,
        turn=26.0,
        accel=1.4,
        limits=(8.5, 6.0, 130.0, 3.20),
        route=((-2, 22, 10), (10, 62, 10), (-4, 103, 11)),
        brief=localized_text('sea_trials.steel_workboat.brief.1'),
    ),
    'wood_launch': dict(
        cruise=7.0,
        speed=11.7,
        power=44.0,
        mass=2100,
        reserve=115.0,
        turn=36.0,
        accel=2.35,
        limits=(9.0, 9.0, 85.0, 1.55),
        route=((0, 20, 8), (12, 59, 8), (-4, 101, 9)),
        brief=localized_text('sea_trials.wood_launch.brief.1'),
    ),
    'harbor_rib': dict(
        cruise=11.0,
        speed=19.6,
        power=38.0,
        mass=1780.0,
        reserve=72.0,
        turn=48.0,
        accel=3.5,
        limits=(14.0, 12.0, 80.0, 1.3),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('sea_trials.harbor_rib.brief.1'),
    ),
    'day_cruiser': dict(
        cruise=13.0,
        speed=24.1,
        power=100.0,
        mass=3150.0,
        reserve=195.0,
        turn=42.0,
        accel=3.2,
        limits=(17.0, 11.0, 105.0, 1.9),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('sea_trials.day_cruiser.brief.1'),
    ),
    'rescue_launch': dict(
        cruise=16.0,
        speed=27.7,
        power=196.0,
        mass=6600.0,
        reserve=380.0,
        turn=43.0,
        accel=3.5,
        limits=(20.0, 12.0, 140.0, 2.25),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('sea_trials.rescue_launch.brief.1'),
    ),
    'electric_taxi': dict(
        cruise=6.0,
        speed=12.2,
        power=54.0,
        mass=3320.0,
        reserve=0.0,
        turn=39.0,
        accel=2.55,
        limits=(9.0, 8.0, 36.0, 2.2),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('sea_trials.electric_taxi.brief.1'),
    ),
    'coastal_ferry': dict(
        cruise=11.0,
        speed=15.3,
        power=495.0,
        mass=46000.0,
        reserve=1980.0,
        turn=24.0,
        accel=1.25,
        limits=(12.0, 7.0, 260.0, 6.25),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('sea_trials.coastal_ferry.brief.1'),
    ),
    'harbor_tug': dict(
        cruise=7.0,
        speed=12.1,
        power=615.0,
        mass=71000.0,
        reserve=2500.0,
        turn=29.0,
        accel=1.11,
        limits=(9.0, 7.0, 220.0, 7.4),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('sea_trials.harbor_tug.brief.1'),
    ),
    'coastal_freighter': dict(
        cruise=9.0,
        speed=13.6,
        power=655.0,
        mass=116000.0,
        reserve=4600.0,
        turn=22.0,
        accel=0.89,
        limits=(10.0, 6.0, 430.0, 12.0),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('sea_trials.coastal_freighter.brief.1'),
    ),
    'car_ferry': dict(
        cruise=8.5,
        speed=12.5,
        power=640.0,
        mass=141000.0,
        reserve=3900.0,
        turn=24.0,
        accel=0.94,
        limits=(10.0, 6.0, 400.0, 10.0),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('sea_trials.car_ferry.brief.1'),
    ),
    'fishing_skiff': dict(
        cruise=8.0,
        speed=17.9,
        power=36.0,
        mass=780.0,
        reserve=55.0,
        turn=52.0,
        accel=3.7,
        limits=(12.0, 15.0, 58.0, 1.18),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('sea_trials.fishing_skiff.brief.1'),
    ),
    'motor_yacht_22': dict(
        cruise=12.0,
        speed=22.4,
        power=665.0,
        mass=57000.0,
        reserve=4550.0,
        turn=27.0,
        accel=1.68,
        limits=(17.0, 7.5, 405.0, 6.8),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('sea_trials.motor_yacht_22.brief.1'),
    ),
    'motor_yacht_28': dict(
        cruise=12.0,
        speed=19.8,
        power=1250.0,
        mass=93000.0,
        reserve=11800.0,
        turn=24.0,
        accel=1.43,
        limits=(15.0, 6.8, 880.0, 10.8),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('sea_trials.motor_yacht_28.brief.1'),
    ),
    'motor_yacht_35': dict(
        cruise=13.0,
        speed=21.4,
        power=1930.0,
        mass=146000.0,
        reserve=17600.0,
        turn=21.0,
        accel=1.23,
        limits=(17.0, 5.8, 870.0, 14.9),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('sea_trials.motor_yacht_35.brief.1'),
    ),
    'electric_cat_9': dict(
        cruise=8.0,
        speed=15.0,
        power=98.0,
        mass=4850.0,
        reserve=0.0,
        turn=41.0,
        accel=2.55,
        limits=(11.0, 10.0, 31.0, 2.55),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('fleet.electric_cat_9.brief'),
    ),
    'pilot_boat_14': dict(
        cruise=15.0,
        speed=25.5,
        power=515.0,
        mass=13300.0,
        reserve=1150.0,
        turn=41.0,
        accel=3.02,
        limits=(19.0, 11.0, 275.0, 4.5),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('fleet.pilot_boat_14.brief'),
    ),
    'superyacht_42': dict(
        cruise=11.5,
        speed=17.4,
        power=1900.0,
        mass=224000.0,
        reserve=30000.0,
        turn=19.0,
        accel=1.04,
        limits=(14.0, 5.2, 1500.0, 17.0),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('fleet.superyacht_42.brief'),
    ),
    'superyacht_55': dict(
        cruise=12.5,
        speed=18.8,
        power=1990.0,
        mass=365000.0,
        reserve=49000.0,
        turn=16.0,
        accel=0.85,
        limits=(15.5, 4.7, 2300.0, 17.0),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('fleet.superyacht_55.brief'),
    ),
    'canoe_3': dict(
        cruise=2.2,
        speed=3.8,
        power=0.0,
        mass=28.0,
        reserve=0.0,
        turn=50.0,
        accel=1.4,
        limits=(2.5, 16.0, 0.0, 0.0),
        route=((0, 7, 4), (4, 16, 4), (-1, 24, 5)),
        brief=localized_text('boat.canoe.brief'),
    ),
    'pedalo_4': dict(
        cruise=2.0,
        speed=3.1,
        power=0.0,
        mass=82.0,
        reserve=0.0,
        turn=41.0,
        accel=1.2,
        limits=(2.0, 12.0, 0.0, 0.0),
        route=((0, 7, 4), (4, 16, 4), (-1, 24, 5)),
        brief=localized_text('boat.pedalo.brief'),
    ),
    'sailing_yacht_12': dict(
        cruise=5.5,
        speed=7.2,
        power=46.0,
        mass=7900.0,
        reserve=175.0,
        turn=27.0,
        accel=1.3,
        limits=(5.4, 8.0, 90.0, 1.8),
        route=((0, 18, 8), (10, 48, 10), (-3, 79, 10)),
        brief=localized_text('boat.sail.brief'),
    ),
    'crew_cat_18': dict(
        cruise=14.0,
        speed=23.0,
        power=625.0,
        mass=33100.0,
        reserve=1850.0,
        turn=34.0,
        accel=2.1,
        limits=(17.0, 10.0, 290.0, 5.0),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('boat.crew.brief'),
    ),
    'buoy_tender_24': dict(
        cruise=8.3,
        speed=12.7,
        power=627.0,
        mass=76200.0,
        reserve=3350.0,
        turn=26.0,
        accel=1.1,
        limits=(9.5, 7.0, 420.0, 7.8),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('boat.buoy.brief'),
    ),
    'research_vessel_48': dict(
        cruise=10.8,
        speed=15.8,
        power=1760.0,
        mass=292000.0,
        reserve=28500.0,
        turn=19.0,
        accel=0.95,
        limits=(12.4, 5.3, 1400.0, 16.7),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('boat.research.brief'),
    ),
    'floating_home_6': dict(
        cruise=2.5,
        speed=4.1,
        power=0.0,
        mass=3850.0,
        reserve=0.0,
        turn=17.0,
        accel=0.65,
        limits=(2.7, 7.0, 0.0, 0.0),
        route=((0, 8, 4), (3, 16, 5), (0, 24, 5)),
        brief=localized_text('boat.home_small.brief'),
    ),
    'floating_home_11': dict(
        cruise=2.3,
        speed=3.7,
        power=0.0,
        mass=10400.0,
        reserve=0.0,
        turn=14.0,
        accel=0.5,
        limits=(2.5, 5.0, 0.0, 0.0),
        route=((0, 9, 5), (2, 19, 6), (0, 27, 6)),
        brief=localized_text('boat.home_large.brief'),
    ),
    'dive_boat_7': dict(
        cruise=13.0,
        speed=22.0,
        power=106.0,
        mass=2420.0,
        reserve=112.0,
        turn=42.0,
        accel=2.8,
        limits=(16.0, 13.0, 74.0, 1.35),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('boat.dive_small.brief'),
    ),
    'dive_boat_15': dict(
        cruise=12.0,
        speed=18.4,
        power=365.0,
        mass=15300.0,
        reserve=870.0,
        turn=31.0,
        accel=1.65,
        limits=(14.0, 9.0, 220.0, 2.75),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=localized_text('boat.dive_large.brief'),
    ),
    'training_dinghy': dict(
        cruise=2.5,
        speed=4.5,
        power=0.0,
        mass=37.0,
        reserve=0.0,
        turn=53.0,
        accel=1.4,
        limits=(2.9, 16.0, 0.0, 0.0),
        route=((0, 7, 4), (4, 16, 4), (-1, 24, 5)),
        brief=localized_text('boat.training_dinghy.brief'),
    ),
    'racing_dinghy': dict(
        cruise=3.8,
        speed=6.9,
        power=0.0,
        mass=59.0,
        reserve=0.0,
        turn=48.0,
        accel=2.1,
        limits=(4.4, 15.0, 0.0, 0.0),
        route=((0, 9, 4), (4, 19, 5), (-1, 30, 5)),
        brief=localized_text('boat.racing_dinghy.brief'),
    ),
}


def _service_trial_profile(design):
    cruise, speed, turn, accel, reserve = design['trial']
    boat = design['boat']
    propulsion = boat['stages'][1]['materials']
    propulsion_unit = next(key for key in propulsion if key in ENGINE_MODELS)
    model = ENGINE_MODELS[propulsion_unit]
    power = model['power_kw'] * propulsion[propulsion_unit] * 0.92
    fuel = model['fuel']
    if fuel == 'electric':
        hotel, drive = 2.1, power * 0.98
        usable = propulsion['battery'] * 0.86
    else:
        hotel, coefficient = (1.4, 0.34) if fuel == 'gasoline' else (1.8, 0.273)
        drive, usable = power * coefficient, reserve
    consumption = (hotel + drive * (cruise / speed) ** 3) / cruise
    return dict(
        cruise=cruise,
        speed=speed,
        power=power,
        mass=design['dimensions'][2] * 1120.0,
        reserve=reserve,
        turn=turn,
        accel=accel,
        limits=(0.80 * speed, 0.34 * turn, 0.76 * usable / consumption, 1.26 * consumption),
        route=((0, 24, 10), (10, 62, 10), (-3, 103, 11)),
        brief=design['brief'] or localized_text('service.brief'),
    )


_NAVAL_TRIAL_PROFILES.update((key, _service_trial_profile(design)) for key, design in _FLEET_DESIGNS.items())


# Fictional game acceptance checks scored out of 100.
CIVIL_TRIALS = {
    'tourist_sub_16': dict(
        label=localized_text('trial.tourist.label'),
        brief=localized_text('trial.tourist.brief'),
        route=((0, 16, 7), (3, 33, 7), (-6, 51, 9)),
        duration=55.0,
        checks=(
            (localized_text('trial.tourist.alert'), 2, 69.0),
            (localized_text('trial.tourist.communication'), 3, 68.0),
        ),
    ),
    'bathyscaphe_10': dict(
        label=localized_text('trial.bathyscaphe.label'),
        brief=localized_text('trial.bathyscaphe.brief'),
        route=((0, 17, 8), (-8, 50, 9), (0, 83, 9)),
        duration=75.0,
        checks=(
            (localized_text('trial.bathyscaphe.science'), 1, 70.0),
            (localized_text('trial.bathyscaphe.recovery'), 2, 72.0),
        ),
    ),
}


SUPER_YACHT_QUALITY_TARGETS = {
    'superyacht_42': (77.0, 80.0, 78.0),
    'classic_yacht_47': (78.0, 81.0, 79.0),
    'superyacht_55': (79.0, 82.0, 80.0),
}


SUPER_YACHT_QUALITY_LABELS = (
    localized_text('yacht.quality.machinery'),
    localized_text('yacht.quality.interior'),
    localized_text('yacht.quality.systems'),
)


def superyacht_quality_checks(job):
    """The extra quality checks of a superyacht contract: (label, phase, target) for each phase, or none."""
    targets = SUPER_YACHT_QUALITY_TARGETS.get(job['type']) if job.get('superyacht_quality') is True else None
    if not targets:
        return ()
    return tuple(
        (label, phase, target) for phase, (label, target) in enumerate(zip(SUPER_YACHT_QUALITY_LABELS, targets), 1)
    )


TRIAL_REPORT_LABELS = {
    'external_inspection': 'External technical inspection',
    'sea_trial': 'Sea trial',
}


def trial_report_label(value):
    """The display label of a sea-trial report value, or the value itself when it has none."""
    return TRIAL_REPORT_LABELS.get(value, value)


def propulsion_flow(profile_data, vessel_speed_kn):
    """Fuel or energy use per hour of a vessel's propulsion at a given speed in knots."""
    return sea_trials.propulsion_flow(profile_data, vessel_speed_kn)


# Hull effort saved, outfit setup saved, and phase-one drawing review rate.
_SERIES_REUSE = ((0.0, 0.0, 100), (0.08, 0.03, 70), (0.14, 0.05, 55))
