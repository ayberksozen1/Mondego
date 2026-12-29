"""Vessels definitions used by the shipyard simulation."""

from yard_sim.catalogs.calibration import calibrate_new_builds
from yard_sim.catalogs.materials import GENERATOR_INSTALLATIONS
from yard_sim.catalogs.naval_auxiliaries import AUXILIARY_DESIGNS
from yard_sim.resources import localized_text


def _stage(name, effort, **materials):
    return {'name': name, 'effort': effort, 'materials': materials}


BOAT_TYPES = {
    'service': {
        'name': localized_text('boat_types.service.name.1'),
        'price': 118000,
        'duration': 19,
        'color': (66, 194, 197),
        'length': 7,
        'stages': [
            _stage(localized_text('boat_types.service.stages.1'), 22, aluminium=1800),
            _stage(localized_text('boat_types.service.stages.2'), 15, engine_medium=1),
            _stage(localized_text('boat_types.service.stages.3'), 17, composite=70, electronics=1, fittings=5),
            _stage(localized_text('boat_types.service.stages.4'), 10),
        ],
    },
    'fishing': {
        'name': localized_text('boat_types.fishing.name.1'),
        'price': 215000,
        'duration': 27,
        'color': (237, 164, 78),
        'length': 10,
        'stages': [
            _stage(localized_text('boat_types.fishing.stages.1'), 34, composite=900),
            _stage(localized_text('boat_types.fishing.stages.2'), 22, engine_medium=2),
            _stage(localized_text('boat_types.fishing.stages.3'), 25, electronics=2, fittings=8),
            _stage(localized_text('boat_types.fishing.stages.4'), 15),
        ],
    },
    'electric': {
        'name': localized_text('boat_types.electric.name.1'),
        'price': 260000,
        'duration': 31,
        'color': (137, 201, 99),
        'length': 9,
        'stages': [
            _stage(localized_text('boat_types.electric.stages.1'), 36, composite=750),
            _stage(localized_text('boat_types.electric.stages.2'), 35, engine_electric=1, battery=160),
            _stage(localized_text('boat_types.electric.stages.3'), 29, electronics=3, fittings=6),
            _stage(localized_text('boat_types.electric.stages.4'), 20),
        ],
    },
    'patrol': {
        'name': localized_text('boat_types.patrol.name.1'),
        'price': 335000,
        'duration': 36,
        'color': (113, 154, 222),
        'length': 12,
        'stages': [
            _stage(localized_text('boat_types.patrol.stages.1'), 45, aluminium=4500),
            _stage(localized_text('boat_types.patrol.stages.2'), 38, engine_medium=2, battery=40),
            _stage(localized_text('boat_types.patrol.stages.3'), 39, electronics=5, fittings=10),
            _stage(localized_text('boat_types.patrol.stages.4'), 26),
        ],
    },
    'yacht': {
        'name': localized_text('boat_types.yacht.name.1'),
        'price': 590000,
        'duration': 48,
        'color': (204, 166, 227),
        'length': 16,
        'stages': [
            _stage(localized_text('boat_types.yacht.stages.1'), 70, composite=2600),
            _stage(localized_text('boat_types.yacht.stages.2'), 55, engine_heavy=2, battery=90),
            _stage(localized_text('boat_types.yacht.stages.3'), 75, electronics=6, fittings=24),
            _stage(localized_text('boat_types.yacht.stages.4'), 40),
        ],
    },
    'steel_workboat': {
        'name': localized_text('boat_types.steel_workboat.name.1'),
        'price': 310000,
        'duration': 40,
        'color': (160, 178, 195),
        'length': 14,
        'stages': [
            _stage(localized_text('boat_types.steel_workboat.stages.1'), 64, steel=6200),
            _stage(localized_text('boat_types.steel_workboat.stages.2'), 32, engine_heavy=1),
            _stage(localized_text('boat_types.steel_workboat.stages.3'), 42, electronics=3, fittings=14, coatings=170),
            _stage(localized_text('boat_types.steel_workboat.stages.4'), 23),
        ],
    },
    'wood_launch': {
        'name': localized_text('boat_types.wood_launch.name.1'),
        'price': 145000,
        'duration': 27,
        'color': (222, 152, 101),
        'length': 8,
        'woodwork_stages': (0, 2),
        'stages': [
            _stage(localized_text('boat_types.wood_launch.stages.1'), 31, wood=1050),
            _stage(localized_text('boat_types.wood_launch.stages.2'), 14, engine=1),
            _stage(
                localized_text('boat_types.wood_launch.stages.3'), 24, wood=240, coatings=65, electronics=1, fittings=5
            ),
            _stage(localized_text('boat_types.wood_launch.stages.4'), 13),
        ],
    },
    'harbor_rib': {
        'name': localized_text('boat_types.harbor_rib.name.1'),
        'price': 87500,
        'duration': 19,
        'color': (231, 153, 77),
        'length': 6.0,
        'stages': [
            _stage(localized_text('boat_types.harbor_rib.stages.1'), 17, composite=315),
            _stage(localized_text('boat_types.harbor_rib.stages.2'), 12, engine_outboard_40=1),
            _stage(localized_text('boat_types.harbor_rib.stages.3'), 14, fittings=3, electronics=1),
            _stage(localized_text('boat_types.harbor_rib.stages.4'), 10),
        ],
    },
    'day_cruiser': {
        'name': localized_text('boat_types.day_cruiser.name.1'),
        'price': 159000,
        'duration': 25,
        'color': (77, 170, 163),
        'length': 8.5,
        'stages': [
            _stage(localized_text('boat_types.day_cruiser.stages.1'), 33, composite=700),
            _stage(localized_text('boat_types.day_cruiser.stages.2'), 17, engine_outboard_115=1),
            _stage(localized_text('boat_types.day_cruiser.stages.3'), 22, coatings=65, fittings=6, electronics=2),
            _stage(localized_text('boat_types.day_cruiser.stages.4'), 14),
        ],
    },
    'rescue_launch': {
        'name': localized_text('boat_types.rescue_launch.name.1'),
        'price': 295000,
        'duration': 34,
        'color': (237, 134, 78),
        'length': 10.5,
        'stages': [
            _stage(localized_text('boat_types.rescue_launch.stages.1'), 44, aluminium=3200),
            _stage(localized_text('boat_types.rescue_launch.stages.2'), 32, engine_outboard_115=2),
            _stage(localized_text('boat_types.rescue_launch.stages.3'), 32, fittings=10, electronics=4),
            _stage(localized_text('boat_types.rescue_launch.stages.4'), 22),
        ],
    },
    'electric_taxi': {
        'name': localized_text('boat_types.electric_taxi.name.1'),
        'price': 187000,
        'duration': 28,
        'color': (119, 184, 137),
        'length': 7.5,
        'stages': [
            _stage(localized_text('boat_types.electric_taxi.stages.1'), 30, composite=630),
            _stage(localized_text('boat_types.electric_taxi.stages.2'), 27, engine_electric_60=1, battery=82),
            _stage(localized_text('boat_types.electric_taxi.stages.3'), 23, fittings=5, electronics=2),
            _stage(localized_text('boat_types.electric_taxi.stages.4'), 17),
        ],
    },
    'coastal_ferry': {
        'name': localized_text('boat_types.coastal_ferry.name.1'),
        'price': 920000,
        'duration': 70,
        'color': (108, 164, 190),
        'length': 20.0,
        'stages': [
            _stage(localized_text('boat_types.coastal_ferry.stages.1'), 131, steel=21000),
            _stage(localized_text('boat_types.coastal_ferry.stages.2'), 65, engine_diesel_350=2),
            _stage(localized_text('boat_types.coastal_ferry.stages.3'), 91, fittings=27, electronics=8, coatings=400),
            _stage(localized_text('boat_types.coastal_ferry.stages.4'), 37),
        ],
    },
    'harbor_tug': {
        'name': localized_text('boat_types.harbor_tug.name.1'),
        'price': 1280000,
        'duration': 80,
        'color': (163, 145, 104),
        'length': 22.0,
        'stages': [
            _stage(localized_text('boat_types.harbor_tug.stages.1'), 150, steel=34000),
            _stage(localized_text('boat_types.harbor_tug.stages.2'), 73, engine_diesel_350=2),
            _stage(localized_text('boat_types.harbor_tug.stages.3'), 100, fittings=28, electronics=7, coatings=550),
            _stage(localized_text('boat_types.harbor_tug.stages.4'), 44),
        ],
    },
    'coastal_freighter': {
        'name': localized_text('boat_types.coastal_freighter.name.1'),
        'price': 1830000,
        'duration': 100,
        'color': (91, 140, 169),
        'length': 29.0,
        'stages': [
            _stage(localized_text('boat_types.coastal_freighter.stages.1'), 191, steel=50000),
            _stage(localized_text('boat_types.coastal_freighter.stages.2'), 85, engine_diesel_350=2),
            _stage(
                localized_text('boat_types.coastal_freighter.stages.3'), 125, fittings=38, electronics=10, coatings=760
            ),
            _stage(localized_text('boat_types.coastal_freighter.stages.4'), 54),
        ],
    },
    'car_ferry': {
        'name': localized_text('boat_types.car_ferry.name.1'),
        'price': 2190000,
        'duration': 115,
        'color': (193, 175, 127),
        'length': 32.0,
        'stages': [
            _stage(localized_text('boat_types.car_ferry.stages.1'), 222, steel=62000),
            _stage(localized_text('boat_types.car_ferry.stages.2'), 89, engine_diesel_350=2),
            _stage(localized_text('boat_types.car_ferry.stages.3'), 131, fittings=43, electronics=12, coatings=910),
            _stage(localized_text('boat_types.car_ferry.stages.4'), 61),
        ],
    },
}


EXPERIMENT_REFERENCE_BOATS = tuple(BOAT_TYPES)


BOAT_TYPES.update(
    {
        'fishing_skiff': dict(
            name=localized_text('update.fishing_skiff.name.1'),
            price=49000,
            duration=16,
            color=(79, 170, 184),
            length=5.0,
            stages=[
                _stage(localized_text('update.fishing_skiff.stages.1'), 13, composite=190),
                _stage(localized_text('update.fishing_skiff.stages.2'), 8, engine_outboard_40=1),
                _stage(localized_text('update.fishing_skiff.stages.3'), 10, electronics=1, fittings=2, coatings=18),
                _stage(localized_text('update.fishing_skiff.stages.4'), 7),
            ],
        ),
        'motor_yacht_22': dict(
            name=localized_text('update.motor_yacht_22.name.1'),
            price=1230000,
            duration=75,
            color=(239, 207, 152),
            length=22.0,
            stages=[
                _stage(localized_text('update.motor_yacht_22.stages.1'), 113, composite=6800),
                _stage(localized_text('update.motor_yacht_22.stages.2'), 67, engine_diesel_350=2, battery=110),
                _stage(
                    localized_text('update.motor_yacht_22.stages.3'),
                    120,
                    wood=740,
                    electronics=10,
                    fittings=30,
                    coatings=490,
                ),
                _stage(localized_text('update.motor_yacht_22.stages.4'), 48),
            ],
        ),
        'motor_yacht_28': dict(
            name=localized_text('update.motor_yacht_28.name.1'),
            price=2350000,
            duration=99,
            color=(97, 144, 183),
            length=28.0,
            stages=[
                _stage(localized_text('update.motor_yacht_28.stages.1'), 160, aluminium=20400),
                _stage(localized_text('update.motor_yacht_28.stages.2'), 96, engine_diesel_650=2, battery=180),
                _stage(
                    localized_text('update.motor_yacht_28.stages.3'),
                    149,
                    wood=1250,
                    electronics=13,
                    fittings=41,
                    coatings=690,
                ),
                _stage(localized_text('update.motor_yacht_28.stages.4'), 63),
            ],
        ),
        'motor_yacht_35': dict(
            name=localized_text('update.motor_yacht_35.name.1'),
            price=4180000,
            duration=123,
            color=(199, 232, 234),
            length=35.0,
            stages=[
                _stage(localized_text('update.motor_yacht_35.stages.1'), 221, aluminium=34000),
                _stage(localized_text('update.motor_yacht_35.stages.2'), 118, engine_diesel_1000=2, battery=250),
                _stage(
                    localized_text('update.motor_yacht_35.stages.3'),
                    196,
                    wood=1730,
                    electronics=18,
                    fittings=58,
                    coatings=980,
                ),
                _stage(localized_text('update.motor_yacht_35.stages.4'), 86),
            ],
        ),
    }
)


BOAT_TYPES.update(
    {
        'electric_cat_9': dict(
            name=localized_text('fleet.electric_cat_9.name'),
            price=239000,
            duration=32,
            color=(91, 207, 174),
            length=9.0,
            stages=[
                _stage(localized_text('fleet.electric_cat_9.stage1'), 38, aluminium=1780),
                _stage(localized_text('fleet.electric_cat_9.stage2'), 29, engine_electric_60=2, battery=128),
                _stage(localized_text('fleet.electric_cat_9.stage3'), 27, coatings=44, electronics=4, fittings=8),
                _stage(localized_text('fleet.electric_cat_9.stage4'), 18),
            ],
        ),
        'pilot_boat_14': dict(
            name=localized_text('fleet.pilot_boat_14.name'),
            price=412000,
            duration=45,
            color=(229, 141, 67),
            length=14.0,
            stages=[
                _stage(localized_text('fleet.pilot_boat_14.stage1'), 59, aluminium=4450),
                _stage(localized_text('fleet.pilot_boat_14.stage2'), 38, engine_diesel_350=2),
                _stage(localized_text('fleet.pilot_boat_14.stage3'), 48, electronics=6, fittings=14, coatings=108),
                _stage(localized_text('fleet.pilot_boat_14.stage4'), 32),
            ],
        ),
        'superyacht_42': dict(
            name=localized_text('fleet.superyacht_42.name'),
            price=6920000,
            duration=162,
            color=(48, 105, 107),
            length=42.0,
            stages=[
                _stage(localized_text('fleet.superyacht_42.stage1'), 330, steel=89000),
                _stage(localized_text('fleet.superyacht_42.stage2'), 173, engine_diesel_1000=2, battery=320),
                _stage(
                    localized_text('fleet.superyacht_42.stage3'),
                    268,
                    wood=2820,
                    electronics=24,
                    fittings=76,
                    coatings=1480,
                ),
                _stage(localized_text('fleet.superyacht_42.stage4'), 103),
            ],
        ),
        'superyacht_55': dict(
            name=localized_text('fleet.superyacht_55.name'),
            price=11950000,
            duration=214,
            color=(127, 162, 193),
            length=55.0,
            stages=[
                _stage(localized_text('fleet.superyacht_55.stage1'), 438, steel=134000),
                _stage(localized_text('fleet.superyacht_55.stage2'), 228, engine_diesel_1000=2, battery=420),
                _stage(
                    localized_text('fleet.superyacht_55.stage3'),
                    355,
                    wood=4150,
                    electronics=34,
                    fittings=108,
                    coatings=2250,
                ),
                _stage(localized_text('fleet.superyacht_55.stage4'), 141),
            ],
        ),
    }
)


BOAT_TYPES.update(
    {
        'canoe_3': dict(
            name=localized_text('boat.canoe.name'),
            price=3900,
            duration=5,
            length=3.0,
            color=(219, 113, 51),
            propulsion=localized_text('boat.canoe.propulsion'),
            survey_fee=100,
            crew_target=2,
            stages=[
                _stage(localized_text('boat.canoe.hull'), 1.25, composite=17),
                _stage(localized_text('boat.canoe.paddle'), 0.55, wood=4),
                _stage(localized_text('boat.canoe.seat'), 0.8, wood=3, coatings=2),
                _stage(localized_text('boat.canoe.test'), 0.55),
            ],
        ),
        'pedalo_4': dict(
            name=localized_text('boat.pedalo.name'),
            price=5900,
            duration=7,
            length=4.0,
            color=(92, 186, 189),
            propulsion=localized_text('boat.pedalo.propulsion'),
            survey_fee=170,
            crew_target=3,
            stages=[
                _stage(localized_text('boat.pedalo.hull'), 2.1, composite=47),
                _stage(localized_text('boat.pedalo.pedal'), 1.1, aluminium=8),
                _stage(localized_text('boat.pedalo.seat'), 1.2, composite=5, coatings=3),
                _stage(localized_text('boat.pedalo.test'), 0.65),
            ],
        ),
        'sailing_yacht_12': dict(
            name=localized_text('boat.sail.name'),
            price=285000,
            duration=39,
            length=12.0,
            color=(231, 215, 183),
            stages=[
                _stage(localized_text('boat.sail.hull'), 42, composite=1850),
                _stage(localized_text('boat.sail.engine'), 18, engine=1),
                _stage(localized_text('boat.sail.rig'), 43, aluminium=250, wood=120, electronics=4, fittings=12),
                _stage(localized_text('boat.sail.test'), 18),
            ],
        ),
        'crew_cat_18': dict(
            name=localized_text('boat.crew.name'),
            price=715000,
            duration=62,
            length=18.0,
            color=(221, 149, 75),
            stages=[
                _stage(localized_text('boat.crew.hull'), 92, aluminium=11400),
                _stage(localized_text('boat.crew.engine'), 56, engine_diesel_350=2),
                _stage(localized_text('boat.crew.deck'), 74, coatings=230, electronics=6, fittings=20),
                _stage(localized_text('boat.crew.test'), 35),
            ],
        ),
        'buoy_tender_24': dict(
            name=localized_text('boat.buoy.name'),
            price=1380000,
            duration=85,
            length=24.0,
            color=(220, 174, 83),
            stages=[
                _stage(localized_text('boat.buoy.hull'), 167, steel=38000),
                _stage(localized_text('boat.buoy.engine'), 68, engine_diesel_350=2),
                _stage(localized_text('boat.buoy.deck'), 117, coatings=440, electronics=9, fittings=32),
                _stage(localized_text('boat.buoy.test'), 51),
            ],
        ),
        'research_vessel_48': dict(
            name=localized_text('boat.research.name'),
            price=8100000,
            duration=183,
            length=48.0,
            color=(94, 157, 166),
            stages=[
                _stage(localized_text('boat.research.hull'), 375, steel=97000),
                _stage(localized_text('boat.research.engine'), 178, engine_diesel_1000=2),
                _stage(localized_text('boat.research.deck'), 298, coatings=1520, electronics=31, fittings=77),
                _stage(localized_text('boat.research.test'), 110),
            ],
        ),
    }
)


BOAT_TYPES.update(
    {
        'floating_home_6': dict(
            name=localized_text('boat.home_small.name'),
            price=74500,
            duration=23,
            length=6.0,
            color=(211, 164, 100),
            propulsion=localized_text('boat.home.tow'),
            survey_fee=420,
            crew_target=4,
            launch_hours=3,
            woodwork_stages=(2,),
            stages=[
                _stage(localized_text('boat.home.hull'), 19, steel=920),
                _stage(localized_text('boat.home.utilities'), 10, aluminium=38, fittings=2),
                _stage(localized_text('boat.home.house'), 20, wood=740, coatings=55, electronics=1, fittings=4),
                _stage(localized_text('boat.home.test'), 8),
            ],
        ),
        'floating_home_11': dict(
            name=localized_text('boat.home_large.name'),
            price=158000,
            duration=39,
            length=11.0,
            color=(108, 165, 151),
            propulsion=localized_text('boat.home.tow'),
            survey_fee=620,
            crew_target=5,
            launch_hours=4,
            woodwork_stages=(2,),
            stages=[
                _stage(localized_text('boat.home.hull'), 38, steel=2650),
                _stage(localized_text('boat.home.utilities'), 18, aluminium=160, electronics=1, fittings=4),
                _stage(localized_text('boat.home.house'), 40, wood=1760, coatings=130, electronics=2, fittings=8),
                _stage(localized_text('boat.home.test'), 14),
            ],
        ),
        'dive_boat_7': dict(
            name=localized_text('boat.dive_small.name'),
            price=146000,
            duration=23,
            length=7.0,
            color=(68, 172, 179),
            stages=[
                _stage(localized_text('boat.dive_small.hull'), 26, composite=550),
                _stage(localized_text('boat.dive_small.engine'), 15, engine_outboard_115=1),
                _stage(localized_text('boat.dive.outfit'), 20, aluminium=60, fittings=7, electronics=2, coatings=25),
                _stage(localized_text('boat.dive.test'), 11),
            ],
        ),
        'dive_boat_15': dict(
            name=localized_text('boat.dive_large.name'),
            price=582000,
            duration=50,
            length=15.0,
            color=(63, 144, 169),
            stages=[
                _stage(localized_text('boat.dive_large.hull'), 68, aluminium=8400),
                _stage(localized_text('boat.dive_large.engine'), 36, engine_heavy=2),
                _stage(localized_text('boat.dive.outfit'), 56, composite=135, fittings=21, electronics=6, coatings=135),
                _stage(localized_text('boat.dive.test'), 29),
            ],
        ),
        'training_dinghy': dict(
            name=localized_text('boat.training_dinghy.name'),
            price=4550,
            duration=6,
            length=2.30,
            color=(234, 166, 54),
            propulsion=localized_text('boat.dinghy.propulsion'),
            survey_fee=105,
            crew_target=2,
            stages=[
                _stage(localized_text('boat.dinghy.hull'), 1.38, composite=23),
                _stage(localized_text('boat.dinghy.foils'), 0.60, wood=4),
                _stage(localized_text('boat.dinghy.rig'), 0.82, aluminium=4, composite=4),
                _stage(localized_text('boat.dinghy.test'), 0.58),
            ],
        ),
        'racing_dinghy': dict(
            name=localized_text('boat.racing_dinghy.name'),
            price=5950,
            duration=7,
            length=4.23,
            color=(89, 154, 201),
            propulsion=localized_text('boat.dinghy.propulsion'),
            survey_fee=135,
            crew_target=2,
            stages=[
                _stage(localized_text('boat.dinghy.hull'), 1.75, composite=39),
                _stage(localized_text('boat.dinghy.foils'), 0.75, composite=6),
                _stage(localized_text('boat.dinghy.rig'), 0.92, aluminium=5, composite=5),
                _stage(localized_text('boat.dinghy.test'), 0.62),
            ],
        ),
    }
)


NAVAL_CONTRACT_PRICE_PREMIUM = 0.28


def _service_design(
    name,
    size,
    *,
    price,
    days,
    color,
    hull,
    engines,
    effort,
    outfit,
    market,
    trial,
    navy=False,
    battery=0,
    brief=None,
    stage_names=None,
    woodwork_stages=(),
):
    material, mass = hull
    propulsion_unit, count = engines
    propulsion = {propulsion_unit: count}
    if battery:
        propulsion['battery'] = battery
    if stage_names is None:
        stage_names = tuple(localized_text(f'service.{phase}') for phase in ('hull', 'engine', 'outfit', 'trial'))
    stage_materials = ({material: mass}, propulsion, outfit, {})
    stages = [_stage(label, work, **materials) for label, work, materials in zip(stage_names, effort, stage_materials)]
    contract = round(price * (1.0 + NAVAL_CONTRACT_PRICE_PREMIUM)) if navy else price
    boat = dict(name=name, price=contract, duration=days, length=size[0], color=color, stages=stages, naval_order=navy)
    if woodwork_stages:
        boat['woodwork_stages'] = woodwork_stages
    return dict(boat=boat, dimensions=size[1:], market=market, trial=trial, brief=brief)


_SERVICE_FLEET = {
    'coastal_patrol_13': _service_design(
        localized_text('service.coastal_patrol'),
        (13.0, 3.4, 0.9, 18.0, 0),
        price=338_000,
        days=38,
        color=(70, 151, 178),
        hull=('aluminium', 4700),
        engines=('engine_diesel_350', 1),
        effort=(49, 31, 42, 24),
        outfit=dict(electronics=5, fittings=12, coatings=75),
        market=(1.4, 2.5, 3.0),
        trial=(13.0, 21.0, 39.0, 2.8, 620.0),
    ),
    'dock_tug_17': _service_design(
        localized_text('service.dock_tug'),
        (17.0, 5.3, 1.8, 36.0, 0),
        price=562_000,
        days=54,
        color=(216, 157, 83),
        hull=('steel', 13_700),
        engines=('engine_diesel_350', 2),
        effort=(84, 52, 59, 32),
        outfit=dict(electronics=4, fittings=21, coatings=237),
        market=(1.0, 2.6, 3.7),
        trial=(7.5, 12.4, 32.0, 1.3, 1620.0),
    ),
    'fireboat_21': _service_design(
        localized_text('service.fireboat'),
        (21.0, 6.1, 1.6, 56.0, 1),
        price=1_040_000,
        days=79,
        color=(213, 87, 66),
        hull=('steel', 25_600),
        engines=('engine_diesel_350', 2),
        effort=(142, 67, 108, 50),
        outfit=dict(aluminium=470, electronics=9, fittings=31, coatings=415),
        market=(0.6, 1.9, 4.1),
        trial=(9.0, 14.6, 29.0, 1.42, 2630.0),
    ),
    'sea_ambulance_12': _service_design(
        localized_text('service.sea_ambulance'),
        (12.0, 3.5, 0.88, 14.0, 0),
        price=368_000,
        days=41,
        color=(226, 136, 99),
        hull=('aluminium', 4_850),
        engines=('engine_outboard_115', 2),
        effort=(53, 31, 52, 26),
        outfit=dict(composite=140, electronics=7, fittings=16, coatings=100),
        market=(1.0, 2.4, 3.6),
        trial=(13.0, 21.0, 40.0, 2.6, 510.0),
    ),
    'campus_research_17': _service_design(
        localized_text('service.campus_research'),
        (17.0, 4.8, 1.2, 27.0, 0),
        price=585_000,
        days=57,
        color=(127, 176, 154),
        hull=('aluminium', 9_350),
        engines=('engine_diesel_350', 1),
        effort=(79, 45, 75, 35),
        outfit=dict(electronics=12, fittings=22, coatings=196),
        market=(0.8, 2.7, 3.3),
        trial=(8.5, 13.6, 31.0, 1.44, 1520.0),
    ),
    'navy_patrol_16': _service_design(
        localized_text('service.navy_patrol_16'),
        (16.0, 4.2, 1.1, 29.0, 0),
        price=568_000,
        days=52,
        color=(109, 142, 158),
        hull=('aluminium', 8_200),
        engines=('engine_diesel_350', 2),
        effort=(76, 49, 66, 34),
        outfit=dict(electronics=10, fittings=21, coatings=175),
        market=(0.35, 1.55, 3.4),
        trial=(13.0, 21.5, 38.0, 2.45, 1200.0),
        navy=True,
        brief=localized_text('navy.patrol16.brief'),
    ),
    'navy_patrol_24': _service_design(
        localized_text('service.navy_patrol_24'),
        (24.0, 6.2, 1.6, 67.0, 1),
        price=1_530_000,
        days=85,
        color=(111, 136, 152),
        hull=('aluminium', 22_200),
        engines=('engine_diesel_350', 2),
        effort=(160, 69, 122, 56),
        outfit=dict(electronics=13, fittings=35, coatings=488),
        market=(0.19, 1.38, 3.6),
        trial=(11.0, 17.2, 30.0, 1.59, 3340.0),
        navy=True,
        brief=localized_text('navy.patrol24.brief'),
    ),
    'navy_training_26': _service_design(
        localized_text('service.navy_training'),
        (26.0, 6.8, 2.1, 88.0, 2),
        price=1_780_000,
        days=95,
        color=(117, 155, 169),
        hull=('steel', 36_500),
        engines=('engine_diesel_350', 2),
        effort=(178, 78, 133, 61),
        outfit=dict(composite=950, electronics=12, fittings=38, coatings=580),
        market=(0.18, 1.42, 3.8),
        trial=(9.5, 14.5, 27.0, 1.29, 4130.0),
        navy=True,
        brief=localized_text('navy.training.brief'),
    ),
    'navy_logistics_32': _service_design(
        localized_text('service.navy_logistics'),
        (32.0, 8.8, 2.4, 120.0, 2),
        price=2_410_000,
        days=115,
        color=(108, 131, 143),
        hull=('steel', 52_500),
        engines=('engine_diesel_650', 2),
        effort=(220, 104, 146, 68),
        outfit=dict(electronics=15, fittings=47, coatings=830),
        market=(0.12, 1.12, 4.3),
        trial=(10.0, 15.4, 24.0, 1.22, 6590.0),
        navy=True,
        brief=localized_text('navy.logistics.brief'),
    ),
    'navy_survey_29': _service_design(
        localized_text('service.navy_survey'),
        (29.0, 7.4, 2.0, 102.0, 2),
        price=2_090_000,
        days=107,
        color=(105, 154, 154),
        hull=('steel', 44_800),
        engines=('engine_diesel_350', 2),
        effort=(188, 83, 160, 68),
        outfit=dict(electronics=21, fittings=43, coatings=710),
        market=(0.14, 1.2, 4.25),
        trial=(9.0, 14.0, 27.0, 1.30, 5100.0),
        navy=True,
        brief=localized_text('navy.survey.brief'),
    ),
    'navy_rescue_34': _service_design(
        localized_text('service.navy_rescue'),
        (34.0, 9.2, 2.75, 149.0, 2),
        price=3_680_000,
        days=127,
        color=(174, 157, 111),
        hull=('steel', 68_600),
        engines=('engine_diesel_650', 2),
        effort=(248, 112, 190, 82),
        outfit=dict(aluminium=1100, electronics=21, fittings=57, coatings=930),
        market=(0.10, 0.9, 4.0),
        trial=(10.5, 16.7, 25.0, 1.37, 7800.0),
        navy=True,
        brief=localized_text('navy.rescue.brief'),
    ),
    'navy_support_44': _service_design(
        localized_text('service.navy_support'),
        (44.0, 10.5, 3.2, 220.0, 2),
        price=7_250_000,
        days=174,
        color=(125, 145, 160),
        hull=('steel', 88_500),
        engines=('engine_diesel_1000', 2),
        effort=(353, 168, 262, 109),
        outfit=dict(electronics=29, fittings=72, coatings=1340),
        market=(0.07, 0.75, 4.4),
        trial=(11.0, 16.3, 21.0, 1.12, 24_500.0),
        navy=True,
        brief=localized_text('navy.support.brief'),
    ),
    'navy_hospital_36': _service_design(
        localized_text('boat.navy_hospital.name'),
        (36.0, 9.3, 2.74, 154.0, 2),
        price=4_720_000,
        days=145,
        color=(202, 218, 214),
        hull=('steel', 70_100),
        engines=('engine_diesel_650', 2),
        effort=(262, 125, 224, 85),
        outfit=dict(aluminium=1600, electronics=31, fittings=78, coatings=1040),
        market=(0.07, 0.78, 4.3),
        trial=(9.5, 15.1, 23.0, 1.32, 9800.0),
        navy=True,
        brief=localized_text('boat.navy_hospital.brief'),
    ),
    'navy_ocean_research_41': _service_design(
        localized_text('boat.navy_ocean_research.name'),
        (41.0, 9.4, 3.05, 196.0, 2),
        price=6_320_000,
        days=167,
        color=(89, 143, 150),
        hull=('steel', 83_400),
        engines=('engine_diesel_1000', 2),
        effort=(307, 145, 253, 96),
        outfit=dict(aluminium=940, electronics=40, fittings=82, coatings=1200),
        market=(0.06, 0.71, 4.2),
        trial=(10.5, 15.3, 22.0, 1.18, 17_900.0),
        navy=True,
        brief=localized_text('boat.navy_ocean_research.brief'),
    ),
    'navy_fleet_logistics_46': _service_design(
        localized_text('boat.navy_logistics.name'),
        (46.0, 10.9, 3.30, 252.0, 2),
        price=7_950_000,
        days=185,
        color=(101, 129, 144),
        hull=('steel', 105_200),
        engines=('engine_diesel_1000', 2),
        effort=(373, 169, 290, 111),
        outfit=dict(steel=5200, electronics=26, fittings=99, coatings=1570),
        market=(0.055, 0.65, 4.15),
        trial=(10.0, 14.9, 20.0, 1.05, 26_800.0),
        navy=True,
        brief=localized_text('boat.navy_logistics.brief'),
    ),
    'navy_flagship_50': _service_design(
        localized_text('boat.navy_flagship.name'),
        (50.0, 10.75, 3.35, 278.0, 2),
        price=9_820_000,
        days=206,
        color=(90, 123, 150),
        hull=('steel', 120_500),
        engines=('engine_diesel_1000', 2),
        effort=(415, 204, 325, 127),
        outfit=dict(aluminium=1450, electronics=46, fittings=105, coatings=1820),
        market=(0.04, 0.55, 4.0),
        trial=(11.5, 17.7, 19.0, 1.06, 31_500.0),
        navy=True,
        brief=localized_text('boat.navy_flagship.brief'),
    ),
    'navy_sub_25': _service_design(
        localized_text('service.navy_sub'),
        (25.0, 4.8, 3.05, 117.0, 2),
        price=2_580_000,
        days=111,
        color=(105, 126, 143),
        hull=('steel', 44_500),
        engines=('engine_electric', 2),
        effort=(195, 113, 180, 77),
        outfit=dict(electronics=25, fittings=45, coatings=630),
        battery=420,
        market=(0.05, 0.85, 3.5),
        trial=(5.5, 9.4, 26.0, 1.05, 0.0),
        navy=True,
        brief=localized_text('navy.sub.brief'),
    ),
    'tourist_sub_16': _service_design(
        localized_text('boat.tourist_sub.name'),
        (16.0, 3.46, 1.90, 36.0, 0),
        price=1_165_000,
        days=74,
        color=(96, 187, 185),
        hull=('steel', 12_600),
        engines=('engine_electric_60', 2),
        battery=240,
        effort=(97, 60, 99, 42),
        outfit=dict(composite=360, electronics=15, fittings=24, coatings=370),
        market=(0.15, 1.5, 2.8),
        trial=(3.7, 6.8, 34.0, 1.04, 0.0),
        brief=localized_text('boat.tourist_sub.brief'),
    ),
    'bathyscaphe_10': _service_design(
        localized_text('boat.bathyscaphe.name'),
        (10.0, 3.98, 2.75, 74.0, 2),
        price=1_785_000,
        days=98,
        color=(219, 155, 73),
        hull=('steel', 21_500),
        engines=('engine_electric', 2),
        battery=365,
        effort=(138, 76, 127, 55),
        outfit=dict(aluminium=410, electronics=21, fittings=31, coatings=495),
        market=(0.09, 0.70, 2.2),
        trial=(3.2, 5.8, 25.0, 0.80, 0.0),
        brief=localized_text('boat.bathyscaphe.brief'),
    ),
}


# Each design supplies its production bill, physical dimensions, market demand and powered trial.
# Size is length, beam, draft, launch mass in tonnes, and infrastructure tier.
_LEISURE_SPECS = {
    'picnic_launch_5': dict(
        size=(5.5, 2.12, 0.40, 0.78, 0),
        price=64_000,
        days=17,
        color=(107, 183, 161),
        hull=('composite', 220),
        engines=('engine_electric_60', 1),
        battery=28,
        effort=(14, 9, 13, 6),
        outfit=dict(wood=46, fittings=2, electronics=1, coatings=12),
        market=(3.1, 2.2, 0.8),
        trial=(4.8, 8.5, 46.0, 1.8, 0.0),
    ),
    'mahogany_runabout_10': dict(
        size=(10.0, 2.85, 0.72, 3.75, 0),
        price=222_000,
        days=33,
        color=(158, 83, 50),
        hull=('wood', 1650),
        engines=('engine_heavy', 1),
        woodwork_stages=(0, 2),
        effort=(35, 18, 30, 13),
        outfit=dict(wood=275, fittings=7, electronics=2, coatings=72),
        market=(1.9, 3.1, 2.0),
        trial=(15.0, 26.0, 39.0, 2.7, 350.0),
    ),
    'reef_cat_14': dict(
        size=(14.0, 5.40, 0.85, 10.8, 0),
        price=436_000,
        days=45,
        color=(48, 164, 170),
        hull=('aluminium', 4200),
        engines=('engine_electric_60', 2),
        battery=188,
        effort=(55, 34, 49, 23),
        outfit=dict(composite=180, fittings=15, electronics=5, coatings=95),
        market=(1.2, 3.3, 3.1),
        trial=(6.3, 11.6, 32.0, 1.5, 0.0),
    ),
    'sailing_cat_19': dict(
        size=(19.0, 7.55, 1.42, 24.5, 1),
        price=912_000,
        days=66,
        color=(222, 215, 193),
        hull=('composite', 5740),
        engines=('engine', 2),
        effort=(94, 37, 91, 40),
        outfit=dict(aluminium=720, wood=595, fittings=25, electronics=7, coatings=195),
        market=(0.8, 2.8, 4.1),
        trial=(6.6, 9.2, 28.0, 1.1, 800.0),
    ),
    'gulet_31': dict(
        size=(31.0, 7.30, 2.88, 110.0, 2),
        price=3_180_000,
        days=113,
        color=(134, 87, 56),
        hull=('wood', 37200),
        engines=('engine_heavy', 2),
        woodwork_stages=(0, 2),
        effort=(202, 76, 158, 67),
        outfit=dict(wood=2550, aluminium=380, fittings=53, electronics=12, coatings=740),
        market=(0.28, 1.95, 4.7),
        trial=(8.0, 11.8, 24.0, 1.06, 6150.0),
    ),
    'classic_yacht_47': dict(
        size=(47.0, 8.95, 3.06, 236.0, 2),
        price=8_760_000,
        days=184,
        color=(45, 72, 97),
        hull=('steel', 105800),
        engines=('engine_diesel_1000', 2),
        battery=365,
        effort=(365, 189, 306, 119),
        outfit=dict(wood=3590, aluminium=1800, electronics=29, fittings=87, coatings=1780),
        market=(0.09, 0.85, 6.1),
        trial=(11.5, 17.2, 18.0, 0.96, 35700.0),
    ),
}


_LEISURE_FLEET = {
    kind: _service_design(
        localized_text(f'fleet.{kind}.name'),
        **spec,
        stage_names=tuple(localized_text(f'fleet.{kind}.{phase}') for phase in ('hull', 'drive', 'outfit', 'trial')),
        brief=localized_text(f'fleet.{kind}.brief'),
    )
    for kind, spec in _LEISURE_SPECS.items()
}
_AUXILIARY_FLEET = {
    kind: _service_design(
        localized_text(f'fleet.{kind}.name'),
        **spec,
        navy=True,
        stage_names=(
            localized_text('service.hull'),
            localized_text('service.engine'),
            localized_text(f'fleet.{kind}.outfit'),
            localized_text('service.trial'),
        ),
        brief=localized_text(f'fleet.{kind}.brief'),
    )
    for kind, spec in AUXILIARY_DESIGNS.items()
}
_FLEET_DESIGNS = {**_SERVICE_FLEET, **_LEISURE_FLEET, **_AUXILIARY_FLEET}
BOAT_TYPES.update((key, design['boat']) for key, design in _FLEET_DESIGNS.items())
# Quoted periods and work content calibrated against open build records (catalogs/calibration.py); the
# values before calibration are kept for comparison.
UNCALIBRATED_NEW_BUILDS = calibrate_new_builds(BOAT_TYPES)

# The catalogue groups vessels by use. Seasonal demand also covers some
# transport models and is defined separately in the market catalogue.
LEISURE_VESSELS = frozenset(_LEISURE_FLEET).union(
    {
        'training_dinghy',
        'canoe_3',
        'pedalo_4',
        'racing_dinghy',
        'floating_home_6',
        'dive_boat_7',
        'wood_launch',
        'day_cruiser',
        'floating_home_11',
        'sailing_yacht_12',
        'dive_boat_15',
        'tourist_sub_16',
        'yacht',
        'motor_yacht_22',
        'motor_yacht_28',
        'motor_yacht_35',
        'superyacht_42',
        'superyacht_55',
    }
)

SAIL_AUXILIARY_TYPES = frozenset({'sailing_yacht_12', 'sailing_cat_19', 'gulet_31', 'navy_training_sail_23'})


def vessel_role(key):
    """The market group of a vessel type: 'naval', 'leisure' or 'work'."""
    if BOAT_TYPES[key].get('naval_order'):
        return 'naval'
    return 'leisure' if key in LEISURE_VESSELS else 'work'


FLOATING_HOMES = frozenset(('floating_home_6', 'floating_home_11'))


SAILING_DINGHIES = frozenset(('training_dinghy', 'racing_dinghy'))


MOTORLESS_BOATS = frozenset(key for key, boat in BOAT_TYPES.items() if 'propulsion' in boat)


REFIT_LABEL = localized_text('refit_label.1')


REFIT_OFFER_INTERVAL = 16


REFIT_OFFER_DELAY = 4


def _refit_profile(price, duration, work_effort, test_effort, work, **materials):
    # Stages 2 and 3 use the same outfitting and testing workflow. The customer supplies the hull.
    return dict(
        price=price,
        duration=duration,
        work=work,
        stages=(
            _stage('', 0),
            _stage('', 0),
            _stage(localized_text('refit_profile.stages.1'), work_effort, **materials),
            _stage(localized_text('refit_profile.stages.2'), test_effort),
        ),
    )


REFIT_PROFILES = {
    'service': _refit_profile(
        52000, 12, 24, 13, localized_text('refit_profiles.service.1'), coatings=22, fittings=2, electronics=1
    ),
    'fishing': _refit_profile(
        69000, 16, 40, 17, localized_text('refit_profiles.fishing.1'), coatings=55, fittings=3, electronics=1
    ),
    'wood_launch': _refit_profile(
        55000, 15, 34, 15, localized_text('refit_profiles.wood_launch.1'), wood=125, coatings=32, fittings=3
    ),
    'steel_workboat': _refit_profile(
        92000,
        18,
        49,
        19,
        localized_text('refit_profiles.steel_workboat.1'),
        steel=260,
        coatings=92,
        fittings=4,
        electronics=2,
    ),
    'coastal_ferry': _refit_profile(
        146000,
        25,
        72,
        28,
        localized_text('refit_profiles.coastal_ferry.1'),
        steel=680,
        coatings=155,
        fittings=8,
        electronics=3,
    ),
}


BASE_REFIT_TYPES = tuple(REFIT_PROFILES)


REFIT_PROFILES.update(
    {
        'floating_home_6': _refit_profile(
            29000, 16, 19, 7, localized_text('boat.home.refit'), steel=125, coatings=34, fittings=2
        ),
        'floating_home_11': _refit_profile(
            46000, 20, 29, 11, localized_text('boat.home.refit'), steel=215, coatings=57, fittings=3
        ),
        'training_dinghy': _refit_profile(
            3150, 7, 1.1, 0.55, localized_text('boat.dinghy.refit'), composite=4, wood=2, coatings=2
        ),
        'racing_dinghy': _refit_profile(
            3850, 8, 1.45, 0.7, localized_text('boat.dinghy.refit'), composite=8, aluminium=2, coatings=3
        ),
        'picnic_launch_5': _refit_profile(
            19_000, 10, 10, 5, localized_text('fleet.picnic_launch_5.refit'), coatings=10, fittings=1, battery=4
        ),
        'mahogany_runabout_10': _refit_profile(
            70_000, 17, 36, 15, localized_text('fleet.mahogany_runabout_10.refit'), wood=155, coatings=45, fittings=3
        ),
        'reef_cat_14': _refit_profile(
            87_000,
            20,
            45,
            18,
            localized_text('fleet.reef_cat_14.refit'),
            aluminium=82,
            coatings=65,
            fittings=5,
            electronics=1,
        ),
        'sailing_cat_19': _refit_profile(
            119_000,
            23,
            58,
            22,
            localized_text('fleet.sailing_cat_19.refit'),
            composite=90,
            aluminium=76,
            fittings=9,
            coatings=84,
        ),
        'gulet_31': _refit_profile(
            190_000, 30, 91, 35, localized_text('fleet.gulet_31.refit'), wood=620, fittings=13, coatings=174
        ),
        'classic_yacht_47': _refit_profile(
            339_000,
            37,
            148,
            48,
            localized_text('fleet.classic_yacht_47.refit'),
            steel=645,
            wood=270,
            fittings=17,
            coatings=240,
            electronics=4,
        ),
    }
)


VESSEL_SERVICE_INTERVAL = 45


REPEAT_CUSTOMER_MIN_SCORE = 75


REPEAT_CUSTOMER_WAIT = 18


REPEAT_CUSTOMER_ROTATION = 7


for _kind, _boat in BOAT_TYPES.items():
    if _kind not in REFIT_PROFILES:
        _length = _boat['length']
        _hull = next(iter(_boat['stages'][0]['materials']))
        _materials = dict(
            coatings=max(18, round(3.0 * _length)),
            fittings=max(1, round(_length / 5)),
            electronics=1 + int(_length >= 16) + int(_length >= 28),
        )
        if _hull in ('wood', 'steel', 'aluminium') or _kind in AUXILIARY_DESIGNS:
            _materials[_hull] = round(_length * (5 if _hull == 'wood' else 9))
        REFIT_PROFILES[_kind] = _refit_profile(
            round((20000 + 4800 * _length) / 1000) * 1000,
            round(8 + 0.5 * _length),
            round(12 + 2.6 * _length),
            round(7 + 0.8 * _length),
            localized_text(f'fleet.{_kind}.refit' if _kind in AUXILIARY_DESIGNS else 'overview.1'),
            **_materials,
        )


del _kind, _boat, _length, _hull, _materials


REFIT_STRUCTURAL_TYPES = frozenset(
    (
        'fishing',
        'wood_launch',
        'steel_workboat',
        'coastal_freighter',
        'motor_yacht_35',
        'superyacht_42',
        'superyacht_55',
        'sailing_yacht_12',
        'buoy_tender_24',
        'research_vessel_48',
        'floating_home_6',
        'floating_home_11',
        'mahogany_runabout_10',
        'sailing_cat_19',
        'gulet_31',
        'classic_yacht_47',
        'dock_tug_17',
        'navy_rescue_34',
        'navy_support_44',
        'navy_sub_25',
        'navy_hospital_36',
        'navy_ocean_research_41',
        'navy_fleet_logistics_46',
        'navy_flagship_50',
        'navy_dive_tender_15',
        'navy_training_sail_23',
        'navy_harbor_tug_26',
        'navy_survey_cat_29',
        'navy_cable_service_35',
        'navy_buoy_tender_39',
        'tourist_sub_16',
        'bathyscaphe_10',
    )
)


_HULL_DIMENSIONS = {
    'service': (2.7, 0.65, 2.0, 0),
    'fishing': (3.69, 1.05, 5.4, 0),
    'electric': (3.7, 0.71, 4.3, 0),
    'patrol': (3.62, 0.87, 4.9, 0),
    'yacht': (4.25, 1.25, 11.0, 0),
    'steel_workboat': (4.85, 1.32, 12.4, 0),
    'wood_launch': (2.4, 0.56, 1.7, 0),
    'harbor_rib': (2.25, 0.42, 1.6, 0),
    'day_cruiser': (2.8, 0.62, 3.1, 0),
    'rescue_launch': (3.35, 0.8, 6.2, 0),
    'electric_taxi': (2.44, 0.58, 2.8, 0),
    'coastal_ferry': (6.0, 1.5, 38.0, 1),
    'harbor_tug': (6.8, 2.45, 62.0, 1),
    'coastal_freighter': (8.0, 2.4, 96.0, 2),
    'car_ferry': (9.2, 2.2, 122.0, 2),
    'fishing_skiff': (1.86, 0.34, 0.68, 0),
    'motor_yacht_22': (5.7, 1.62, 46.0, 1),
    'motor_yacht_28': (6.63, 2.21, 77.0, 2),
    'motor_yacht_35': (7.85, 2.42, 125.0, 2),
    'electric_cat_9': (3.8, 0.62, 4.1, 0),
    'pilot_boat_14': (4.25, 1.11, 12.6, 1),
    'superyacht_42': (8.8, 2.92, 185.0, 2),
    'superyacht_55': (10.1, 3.15, 305.0, 2),
    'canoe_3': (0.84, 0.105, 0.028, 0),
    'pedalo_4': (1.67, 0.20, 0.082, 0),
    'sailing_yacht_12': (3.72, 1.78, 7.35, 0),
    'crew_cat_18': (6.28, 1.22, 29.0, 1),
    'buoy_tender_24': (7.35, 2.33, 67.0, 1),
    'research_vessel_48': (9.9, 3.22, 264.0, 2),
    'floating_home_6': (3.14, 0.49, 3.85, 0),
    'floating_home_11': (4.70, 0.69, 10.4, 0),
    'dive_boat_7': (2.65, 0.57, 2.18, 0),
    'dive_boat_15': (4.95, 1.25, 13.8, 0),
    'training_dinghy': (1.13, 0.10, 0.037, 0),
    'racing_dinghy': (1.37, 0.12, 0.059, 0),
    **{key: design['dimensions'] for key, design in _FLEET_DESIGNS.items()},
}


for _key, _boat in BOAT_TYPES.items():
    if _key in GENERATOR_INSTALLATIONS:
        _boat['stages'][2]['materials'][GENERATOR_INSTALLATIONS[_key]] = 1
    _boat['hull_material'] = next(iter(_boat['stages'][0]['materials']))
    _boat['beam'], _boat['draft'], _boat['launch_mass_t'], _boat['yard_tier'] = _HULL_DIMENSIONS[_key]


del _key, _boat


MARKET_WEIGHTS = {
    # Weights for low, regional, and high reputation tiers.
    'service': (7, 4, 2),
    'fishing': (4, 4, 3),
    'electric': (1, 3, 5),
    'patrol': (1, 2, 4),
    'yacht': (0.2, 1, 3),
    'steel_workboat': (1, 2, 3),
    'wood_launch': (3, 3, 2),
    'harbor_rib': (4, 3, 1),
    'day_cruiser': (3, 4, 2),
    'rescue_launch': (1, 3, 4),
    'electric_taxi': (1, 3, 4),
    'coastal_ferry': (2, 3, 5),
    'harbor_tug': (1, 3, 5),
    'coastal_freighter': (1, 3, 6),
    'car_ferry': (1, 3, 6),
    'fishing_skiff': (5, 3, 1),
    'motor_yacht_22': (1, 3, 6),
    'motor_yacht_28': (0.6, 3, 6),
    'motor_yacht_35': (0.3, 2, 7),
    'electric_cat_9': (2, 3, 5),
    'pilot_boat_14': (1, 3, 5),
    'superyacht_42': (0.1, 1, 7),
    'superyacht_55': (0.08, 0.6, 6),
    'canoe_3': (3.6, 1.6, 0.4),
    'pedalo_4': (2.7, 2.0, 0.5),
    'sailing_yacht_12': (2.7, 3.4, 2.1),
    'crew_cat_18': (1.2, 3.3, 5.0),
    'buoy_tender_24': (1.0, 2.8, 4.2),
    'research_vessel_48': (0.1, 1.0, 5.5),
    'floating_home_6': (2.0, 2.7, 0.9),
    'floating_home_11': (0.8, 2.5, 2.2),
    'dive_boat_7': (2.7, 3.5, 1.4),
    'dive_boat_15': (1.1, 3.2, 3.8),
    'training_dinghy': (2.6, 1.4, 0.35),
    'racing_dinghy': (2.3, 1.6, 0.52),
    **{key: design['market'] for key, design in _FLEET_DESIGNS.items()},
}
