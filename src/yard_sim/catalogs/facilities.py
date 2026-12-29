"""Facilities definitions used by the shipyard simulation."""

from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.resources import localized_text

YARD_CAPACITY_TIERS = {
    'slipway': (
        {'length': 18, 'beam': 5.7, 'cost': 0},
        {'length': 24, 'beam': 7.6, 'cost': 48000},
        {'length': 35, 'beam': 10.2, 'cost': 100000},
    ),
    'launch_crane': (
        {'beam': 5.7, 'launch_mass_t': 40, 'cost': 0},
        {'beam': 7.6, 'launch_mass_t': 70, 'cost': 72000},
        {'beam': 10.2, 'launch_mass_t': 130, 'cost': 160000},
    ),
    'dock': (
        {'length': 18, 'beam': 5.7, 'draft': 2.0, 'cost': 0},
        {'length': 24, 'beam': 7.6, 'draft': 2.7, 'cost': 65000},
        {'length': 35, 'beam': 10.2, 'draft': 3.4, 'cost': 145000},
    ),
}


MEGA_YARD = dict(
    min_length=32,
    length=55,
    beam=11.8,
    draft=3.65,
    channel_depth=3.55,
    dry_berths=1,
    fitout_berth=3,
    day=120,
    deliveries=10,
    reputation=78,
    dock_level=2,
    cost=2400000,
    build_days=28,
    float_out_hours=3,
)


YARD_GROWTH_GOALS = ('motor_yacht_28', 'drydock', 'motor_yacht_35')


FLAGSHIP_BUILD_TYPE = 'superyacht_55'


NAVAL_FLAGSHIP_BUILD_TYPE = 'navy_flagship_50'


LARGE_NAVAL_SERVICE_TYPES = frozenset(
    (
        'navy_hospital_36',
        'navy_ocean_research_41',
        'navy_fleet_logistics_46',
        NAVAL_FLAGSHIP_BUILD_TYPE,
    )
)


FLAGSHIP_RESEARCH_LEVEL = 2


DRYDOCK_RESEARCH_LEVEL = 1


NAVAL_SUBMARINE_TYPE = 'navy_sub_25'


CIVIL_SUBMERSIBLES = frozenset(('tourist_sub_16', 'bathyscaphe_10'))


SUBMERSIBLES = CIVIL_SUBMERSIBLES | {NAVAL_SUBMARINE_TYPE}


SUBMARINE_RESEARCH = 'underwater_systems_ii'


SUBMARINE_RESEARCH_LEVEL = 2


YARD_CAPACITY_LABELS = {
    'slipway': localized_text('yard_capacity_labels.slipway.1'),
    'launch_crane': localized_text('yard_capacity_labels.launch_crane.1'),
    'dock': localized_text('yard_capacity_labels.dock.1'),
}


def _minimum_yard_capacity(item_type, capacity_element):
    hull = BOAT_TYPES[item_type]
    return next(
        (
            upgrade_level
            for upgrade_level, world_bounds in enumerate(YARD_CAPACITY_TIERS[capacity_element])
            if all(hull.get(k, 0) <= v for k, v in world_bounds.items() if k != 'cost')
        ),
        None,
    )


def _capacity_investment(capacity_levels_by_area):
    return sum(
        sum(tier['cost'] for tier in YARD_CAPACITY_TIERS[key][: upgrade_level + 1])
        for key, upgrade_level in capacity_levels_by_area.items()
    )


def _portfolio_capacity(order_portfolio):
    levels = dict.fromkeys(YARD_CAPACITY_TIERS, 0)
    for customer_order in order_portfolio:
        for key in levels:
            # A refit arrives afloat, so it needs only a berth deep and wide enough for it.
            if customer_order.get('refit') and key != 'dock':
                continue
            level = _minimum_yard_capacity(customer_order['vessel_type'], key)
            if level is None:
                raise ValueError(localized_text('portfolio_capacity.1'))
            levels[key] = max(levels[key], level)
    return levels


UPGRADES = {
    'crane': {
        'name': localized_text('upgrades.crane.name.1'),
        'label': localized_text('upgrades.crane.label.1'),
        'description': localized_text('upgrades.crane.description.1'),
        'base_cost': 65000,
        'max_level': 3,
    },
    'training': {
        'name': localized_text('upgrades.training.name.1'),
        'label': localized_text('upgrades.training.label.1'),
        'description': localized_text('upgrades.training.description.1'),
        'base_cost': 40000,
        'max_level': 3,
    },
    'procurement': {
        'name': localized_text('upgrades.procurement.name.1'),
        'label': localized_text('upgrades.procurement.label.1'),
        'description': localized_text('upgrades.procurement.description.1'),
        'base_cost': 45000,
        'max_level': 3,
    },
    'bay': {
        'name': localized_text('upgrades.bay.name.1'),
        'label': localized_text('upgrades.bay.label.1'),
        'description': localized_text('upgrades.bay.description.1'),
        'base_cost': 120000,
        'max_level': 2,
    },
}


BUILDINGS = {
    'workshop': {
        'name': localized_text('buildings.workshop.name.1'),
        'label': localized_text('buildings.workshop.label.1'),
        'description': localized_text('buildings.workshop.description.1'),
        'base_cost': 36000,
        'max_level': 2,
    },
    'inventory': {
        'name': localized_text('buildings.inventory.name.1'),
        'label': localized_text('buildings.inventory.label.1'),
        'description': localized_text('buildings.inventory.description.1'),
        'base_cost': 27000,
        'max_level': 2,
    },
    'administration': {
        'name': localized_text('buildings.administration.name.1'),
        'label': localized_text('buildings.administration.label.1'),
        'description': localized_text('buildings.administration.description.1'),
        'base_cost': 6500,
        'max_level': 2,
    },
}


# Days for each paid tier, starting at the first expansion of each facility.
FACILITY_CONSTRUCTION_DAYS = {
    'building': {'workshop': (5, 6), 'inventory': (4, 6), 'administration': (4, 5)},
    'shop': {'fabrication': (4, 6), 'painting': (5, 6), 'carpentry': (4, 5)},
    'capacity': {'slipway': (4, 6), 'launch_crane': (4, 6), 'dock': (5, 6)},
    'berth': {'bay': (4, 6)},
}


FACILITY_CONSTRUCTION_PHASES = ('prepare', 'foundation', 'structure', 'finish')


SUPPORT_BUILDINGS = {
    'research': {
        'label': localized_text('support_buildings.research.label.1'),
        'sign': localized_text('support_buildings.research.sign.1'),
        'levels': (
            dict(cost=26000, days=3, production_bonus=0.07, savings=145),
            dict(cost=39000, days=5, production_bonus=0.13, savings=300),
            dict(cost=65000, days=7, production_bonus=0.20, savings=510),
        ),
    },
    'canteen': {
        'label': localized_text('support_buildings.canteen.label.1'),
        'sign': localized_text('support_buildings.canteen.sign.1'),
        'levels': (
            dict(cost=15000, days=2, satisfaction=5, upkeep=65, reputation=2),
            dict(cost=24500, days=3, satisfaction=8, upkeep=110, reputation=2),
        ),
    },
    'parking': {
        'label': localized_text('support_buildings.parking.label.1'),
        'sign': localized_text('support_buildings.parking.sign.1'),
        'levels': (
            dict(cost=9500, days=2, satisfaction=2, upkeep=20, reputation=1),
            dict(cost=18000, days=4, satisfaction=4, upkeep=40, reputation=1),
        ),
    },
    'fire_station': {
        'label': localized_text('support_buildings.fire_station.label.1'),
        'sign': localized_text('support_buildings.fire_station.sign.1'),
        'levels': (
            dict(cost=30000, days=3, risk_factor=0.75, damage_factor=0.70, closure_days=2, upkeep=145),
            dict(cost=47000, days=5, risk_factor=0.55, damage_factor=0.45, closure_days=1, upkeep=225),
        ),
    },
    'cafe': {
        'label': localized_text('support_buildings.cafe.label'),
        'sign': localized_text('support_buildings.cafe.sign'),
        'levels': (dict(cost=12000, days=2, staff_capacity=16, satisfaction=4, upkeep=45),),
    },
    'social_housing': {
        'label': localized_text('support_buildings.social_housing.label'),
        'sign': localized_text('support_buildings.social_housing.sign'),
        'levels': (
            dict(cost=38000, days=4, staff_capacity=6, satisfaction=5, rehabilitation=0.10, upkeep=115),
            dict(cost=62000, days=6, staff_capacity=12, satisfaction=8, rehabilitation=0.18, upkeep=185),
            dict(cost=88000, days=8, staff_capacity=24, satisfaction=12, rehabilitation=0.28, upkeep=310),
        ),
    },
    'clinic': {
        'label': localized_text('clinic.name.first'),
        'sign': localized_text('clinic.sign'),
        'levels': (
            dict(cost=18000, days=2, accident_factor=0.90, rehab_rate=1.40, fire_recovery_shifts=1, upkeep=85),
            dict(cost=31000, days=4, accident_factor=0.78, rehab_rate=2.65, fire_recovery_shifts=1, upkeep=155),
        ),
    },
}


RESEARCH_ENGINEER_HIRE_COST = 800


RESEARCH_ENGINEER_DAILY_WAGE = 195


RESEARCH_STAFF_POWER = (0, 100, 160, 210)


RESEARCH_COMPUTER_COST = 72000


RESEARCH_COMPUTER_LEVEL = 2


RESEARCH_COMPUTER_BOOST = 25


TECHNOLOGY_SCORE_LIMIT = 100


RESEARCH_TECHNOLOGIES = {
    'energy_management': dict(
        points=7,
        level=1,
        cost=17500,
        days=6,
        effect=0.08,
        label=localized_text('research.energy.label'),
        description=localized_text('research.energy.description'),
    ),
    'water_reuse': dict(
        points=6,
        level=1,
        cost=16000,
        days=6,
        effect=0.12,
        label=localized_text('research.water.label'),
        description=localized_text('research.water.description'),
    ),
    'preventive_maintenance': dict(
        points=9,
        level=1,
        cost=24000,
        days=8,
        effect=0.12,
        label=localized_text('research.maintenance.label'),
        description=localized_text('research.maintenance.description'),
    ),
    'quality_methods': dict(
        points=9,
        level=1,
        cost=22000,
        days=7,
        effect=3.0,
        label=localized_text('research.quality.label'),
        description=localized_text('research.quality.description'),
    ),
    'ergonomic_workstations': dict(
        points=7,
        level=1,
        cost=19000,
        days=7,
        effect=0.12,
        label=localized_text('research.ergonomics.label'),
        description=localized_text('research.ergonomics.description'),
    ),
    'waste_prevention': dict(
        points=10,
        level=2,
        cost=28000,
        days=9,
        effect=0.20,
        label=localized_text('research.waste.label'),
        description=localized_text('research.waste.description'),
    ),
    'workflow': dict(
        points=12,
        level=2,
        cost=31000,
        days=10,
        effect=0.06,
        label=localized_text('research.workflow.label'),
        description=localized_text('research.workflow.description'),
    ),
    'advanced_recycling': dict(
        points=11,
        level=2,
        cost=38000,
        days=11,
        effect=24.0,
        label=localized_text('research.recycling.label'),
        description=localized_text('research.recycling.description'),
    ),
    'cutting_optimization': dict(
        points=8,
        level=2,
        cost=32000,
        days=10,
        effect=3,
        label=localized_text('tech.cutting.label'),
        description=localized_text('tech.cutting.description'),
    ),
    'low_voc_coatings': dict(
        points=9,
        level=2,
        cost=36000,
        days=11,
        effect=0.20,
        label=localized_text('tech.coatings.label'),
        description=localized_text('tech.coatings.description'),
    ),
    'closed_loop_rinse': dict(
        points=9,
        level=2,
        cost=30000,
        days=10,
        effect=0.20,
        label=localized_text('research.rinse.label'),
        description=localized_text('research.rinse.description'),
    ),
    'warehouse_traceability': dict(
        points=8,
        level=2,
        cost=26000,
        days=9,
        effect=0.20,
        label=localized_text('research.traceability.label'),
        description=localized_text('research.traceability.description'),
    ),
    'fire_detection': dict(
        points=9,
        level=2,
        cost=34000,
        days=10,
        effect=1,
        label=localized_text('research.fire.label'),
        description=localized_text('research.fire.description'),
    ),
    'flow_analysis': dict(
        points=9,
        level=2,
        cost=36000,
        days=12,
        effect=0.08,
        label=localized_text('research.flow.label'),
        description=localized_text('research.flow.description'),
    ),
    SUBMARINE_RESEARCH: dict(
        points=10,
        level=SUBMARINE_RESEARCH_LEVEL,
        cost=56000,
        days=15,
        effect=1,
        label=localized_text('naval.research.title'),
        description=localized_text('naval.research.description'),
    ),
    'logistics': dict(
        points=10,
        level=3,
        cost=42000,
        days=12,
        effect=1.0,
        label=localized_text('research.logistics.label'),
        description=localized_text('research.logistics.description'),
    ),
    'condition_monitoring': dict(
        points=9,
        level=3,
        cost=48000,
        days=14,
        effect=0.18,
        label=localized_text('tech.monitoring.label'),
        description=localized_text('tech.monitoring.description'),
    ),
    'digital_trial_checklists': dict(
        points=10,
        level=3,
        cost=43000,
        days=12,
        effect=0.15,
        label=localized_text('research.trials.label'),
        description=localized_text('research.trials.description'),
    ),
    'structure_analysis': dict(
        points=10,
        level=3,
        cost=47000,
        days=14,
        effect=0.10,
        label=localized_text('research.structure.label'),
        description=localized_text('research.structure.description'),
    ),
}
