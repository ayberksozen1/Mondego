"""Materials definitions used by the shipyard simulation."""

from yard_sim.resources import localized_text

RESOURCE_INFO = {
    'aluminium': {'label': localized_text('resource_info.aluminium.label.1'), 'unit': 'kg', 'base_price': 6},
    'composite': {'label': localized_text('resource_info.composite.label.1'), 'unit': 'kg', 'base_price': 14},
    'engine': {'label': 'Diesel 50', 'unit': localized_text('resource_info.engine.unit.1'), 'base_price': 12000},
    'battery': {'label': localized_text('resource_info.battery.label.1'), 'unit': 'kWh', 'base_price': 310},
    'electronics': {
        'label': localized_text('resource_info.electronics.label.1'),
        'unit': localized_text('resource_info.electronics.unit.1'),
        'base_price': 4500,
    },
    'fittings': {
        'label': localized_text('resource_info.fittings.label.1'),
        'unit': localized_text('resource_info.fittings.unit.1'),
        'base_price': 1500,
    },
    'steel': {'label': localized_text('resource_info.steel.label.1'), 'unit': 'kg', 'base_price': 3.2},
    'wood': {'label': localized_text('resource_info.wood.label.1'), 'unit': 'kg', 'base_price': 6.8},
    'coatings': {'label': localized_text('resource_info.coatings.label.1'), 'unit': 'L', 'base_price': 26},
    'engine_medium': {
        'label': 'Diesel 110',
        'unit': localized_text('resource_info.engine_medium.unit.1'),
        'base_price': 18000,
    },
    'engine_heavy': {
        'label': 'Diesel 200',
        'unit': localized_text('resource_info.engine_heavy.unit.1'),
        'base_price': 31000,
    },
    'engine_electric': {
        'label': 'Electric 150',
        'unit': localized_text('resource_info.engine_electric.unit.1'),
        'base_price': 26000,
    },
    'engine_diesel_350': {
        'label': 'Diesel 350',
        'unit': localized_text('resource_info.engine_diesel_350.unit.1'),
        'base_price': 49000,
    },
    'engine_electric_60': {
        'label': 'Electric 60',
        'unit': localized_text('resource_info.engine_electric_60.unit.1'),
        'base_price': 13900,
    },
    'engine_outboard_40': {
        'label': 'Outboard 40',
        'unit': localized_text('resource_info.engine_outboard_40.unit.1'),
        'base_price': 8200,
    },
    'engine_outboard_115': {
        'label': 'Outboard 115',
        'unit': localized_text('resource_info.engine_outboard_115.unit.1'),
        'base_price': 15800,
    },
}


# The original order book stays fixed in the supply experiments.
EXPERIMENT_REFERENCE_RESOURCES = tuple(RESOURCE_INFO)


RESOURCE_INFO.update(
    engine_diesel_650=dict(
        label='Diesel 650', unit=localized_text('update.engine_diesel_650.unit.1'), base_price=92500
    ),
    engine_diesel_1000=dict(
        label='Diesel 1000', unit=localized_text('update.engine_diesel_1000.unit.1'), base_price=149500
    ),
)


ENGINE_MODELS = {
    'engine': {'power_kw': 50, 'lift_hours': 1, 'fuel': 'diesel'},
    'engine_medium': {'power_kw': 110, 'lift_hours': 1, 'fuel': 'diesel'},
    'engine_heavy': {'power_kw': 200, 'lift_hours': 2, 'fuel': 'diesel'},
    'engine_electric': {'power_kw': 150, 'lift_hours': 2, 'fuel': 'electric'},
    'engine_diesel_350': {'power_kw': 350, 'lift_hours': 2, 'fuel': 'diesel'},
    'engine_electric_60': {'power_kw': 60, 'lift_hours': 1, 'fuel': 'electric'},
    'engine_outboard_40': {'power_kw': 40, 'lift_hours': 1, 'fuel': 'gasoline'},
    'engine_outboard_115': {'power_kw': 115, 'lift_hours': 1, 'fuel': 'gasoline'},
    'engine_diesel_650': {'power_kw': 650, 'lift_hours': 3, 'fuel': 'diesel'},
    'engine_diesel_1000': {'power_kw': 1000, 'lift_hours': 3, 'fuel': 'diesel'},
}


ENGINE_FUEL_LABELS = {
    'diesel': localized_text('engine_fuel_labels.diesel.1'),
    'electric': localized_text('engine_fuel_labels.electric.1'),
    'gasoline': localized_text('engine_fuel_labels.gasoline.1'),
}


GENERATOR_MODELS = {
    'genset_diesel_35': {'power_kw': 35, 'base_price': 14300, 'case_color': '46867B', 'compact': True},
    'genset_diesel_60': {'power_kw': 60, 'base_price': 21800, 'case_color': '43769B', 'compact': False},
    'genset_diesel_99': {'power_kw': 99, 'base_price': 31600, 'case_color': '97A5A4', 'compact': False},
}


RESOURCE_INFO.update(
    {
        key: {
            'label': f'Genset {model["power_kw"]}',
            'base_price': model['base_price'],
            'unit': localized_text('update.unit.1'),
        }
        for key, model in GENERATOR_MODELS.items()
    }
)


CRANE_SPARE = 'crane_spare'


RESOURCE_INFO[CRANE_SPARE] = dict(
    label=localized_text('repair.part'), unit=localized_text('repair.unit'), base_price=1750
)


GENERATOR_INSTALLATIONS = {
    'motor_yacht_22': 'genset_diesel_35',
    'motor_yacht_28': 'genset_diesel_60',
    'motor_yacht_35': 'genset_diesel_99',
    'gulet_31': 'genset_diesel_60',
    'superyacht_42': 'genset_diesel_99',
    'classic_yacht_47': 'genset_diesel_99',
    'superyacht_55': 'genset_diesel_99',
    'navy_hospital_36': 'genset_diesel_99',
    'navy_ocean_research_41': 'genset_diesel_99',
    'navy_fleet_logistics_46': 'genset_diesel_99',
    'navy_flagship_50': 'genset_diesel_99',
    'navy_medical_19': 'genset_diesel_35',
    'navy_survey_cat_29': 'genset_diesel_60',
    'navy_fireboat_32': 'genset_diesel_60',
    'navy_cable_service_35': 'genset_diesel_60',
    'navy_buoy_tender_39': 'genset_diesel_60',
    'navy_relief_43': 'genset_diesel_99',
    'navy_academy_48': 'genset_diesel_99',
}
