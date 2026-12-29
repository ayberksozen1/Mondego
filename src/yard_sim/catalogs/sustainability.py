"""Sustainability definitions used by the shipyard simulation."""

from yard_sim.resources import localized_text

# Labor relations, industrial risks, and energy accounting.
SALARY_LEVELS = {
    'reduced': {'label': localized_text('salary_levels.reduced.label.1'), 'factor': 0.80, 'morale': 32},
    'normal': {'label': localized_text('salary_levels.normal.label.1'), 'factor': 1.0, 'morale': 68},
    'improved': {'label': localized_text('salary_levels.improved.label.1'), 'factor': 1.20, 'morale': 85},
    'premium': {'label': localized_text('salary_levels.premium.label.1'), 'factor': 1.40, 'morale': 96},
}


STRIKE_SATISFACTION_THRESHOLD = 50


UNION_WARNING_SUPPORT = 30


UNION_BARGAINING_SUPPORT = 58


UNION_BARGAINING_DAYS = 4


UNION_MAX_AGREEMENT_DAYS = 35


GREEN_INSTALLATIONS = {
    'treatment': {
        'label': localized_text('green_installations.treatment.label.1'),
        'cost': 85000,
        'days': 4,
        'opex': 65,
        'demand': 80,
        'efficiency': 0.75,
    },
    'wind': {
        'label': localized_text('green_installations.wind.label.1'),
        'cost': 135000,
        'days': 5,
        'opex': 35,
        'demand': 0,
        'generation': (260.0, 420.0, 680.0),
    },
    'waste': {
        'label': localized_text('green_installations.waste.label.1'),
        'cost': 9000,
        'days': 3,
        'demand': 0,
        'capacity': 300.0,
        'unit_cost': 0.055,
        'air_load': 0.04,
        'emissions': 0.82,
    },
}


# Air removal is the mature canopy's daily capacity in local pollution points.
PERIMETER_PLANTING = (
    {'label': 'Perimeter trees', 'cost': 12000, 'days': 20, 'points': 3, 'air_removal': 0.10},
    {'label': 'Extended green belt', 'cost': 24000, 'days': 30, 'points': 4, 'air_removal': 0.15},
    {'label': 'Outer shelterbelt', 'cost': 36000, 'days': 40, 'points': 5, 'air_removal': 0.25},
)


GRID_PRICE = 0.22


WATER_PRICE_PER_M3 = 2.30


WATER_BASE_M3 = 2.5


WATER_PER_WORKER_M3 = 0.18


WASTE_ENERGY_ITEMS = ('waste_generated_kwh', 'waste_used_kwh')


UTILITY_BILL_ITEMS = ('water_m3', 'water_cost', 'treatment_opex', 'wind_opex', 'waste_opex')


GRID_EMISSIONS_KG_PER_KWH = 0.35  # Illustrative grid emissions factor.
