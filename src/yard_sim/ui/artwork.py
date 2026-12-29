"""Atlas regions of the interface artwork: vessel thumbnails, staff portraits and
facility, finance and research illustrations.
"""

from yard_sim.resources import _read_media
from yard_sim.ui.building_portrait_regions import BUILDING_PORTRAIT_REGIONS
from yard_sim.ui.daily_portrait_regions import DAILY_PORTRAIT_REGIONS
from yard_sim.ui.finance_portrait_regions import FINANCE_PORTRAIT_REGIONS
from yard_sim.ui.operations_portrait_regions import OPERATIONS_PORTRAIT_REGIONS
from yard_sim.ui.project_portrait_regions import PROJECT_PORTRAIT_REGIONS
from yard_sim.ui.research_art_regions import RESEARCH_ART_REGIONS
from yard_sim.ui.shore_portrait_regions import SHORE_PORTRAIT_REGIONS
from yard_sim.ui.stock_portrait_regions import STOCK_PORTRAIT_REGIONS
from yard_sim.ui.supply_portrait_regions import SUPPLY_PORTRAIT_REGIONS

_WASTE_ART_ATLAS_INDEX = {'green-waste': (0, 0, 240, 190)}


_WASTE_ART_ATLAS = _read_media('atlas/waste.b85')


# Stable sheet order, shared by Help, the contract board and their enlarged views.
# The PNG sheets are rendered offline from the finished in-game vessel models.
def _vessel_regions(keys):
    return {f'vessel-{key}': (4 + 512 * (i % 4), 4 + 292 * (i // 4), 504, 284) for i, key in enumerate(keys.split())}


_VESSELS_ATLAS_INDEX = _vessel_regions("""
    training_dinghy canoe_3 pedalo_4 racing_dinghy
    fishing_skiff harbor_rib floating_home_6 service
    dive_boat_7 electric_taxi wood_launch day_cruiser
    electric electric_cat_9 fishing bathyscaphe_10
    rescue_launch floating_home_11 patrol sailing_yacht_12
    sea_ambulance_12 coastal_patrol_13 steel_workboat pilot_boat_14
    dive_boat_15 yacht tourist_sub_16 dock_tug_17
""")
_NAVAL_ATLAS_INDEX = _vessel_regions("""
    campus_research_17 crew_cat_18 coastal_ferry fireboat_21
    harbor_tug motor_yacht_22 buoy_tender_24 motor_yacht_28
    coastal_freighter car_ferry motor_yacht_35 superyacht_42
    research_vessel_48 superyacht_55 navy_patrol_16 navy_patrol_24
    navy_sub_25 navy_training_26 navy_survey_29 navy_logistics_32
    navy_rescue_34 navy_hospital_36 navy_ocean_research_41 navy_support_44
    navy_fleet_logistics_46 navy_flagship_50
""")
_ATLAS_VESSELS = _read_media('atlas/boat-models.b85')
_ATLAS_NAVAL = _read_media('atlas/naval-vessels.b85')


# Project, risk and welcome art.
_YARD_THEMES = {
    'project-board': 'journal',
    'risks': 'safety',
    'welcome': 'harbor',
    'workshop_tool_failure': 'operation',
    'site_voltage_dip': 'finance',
    'dock_washwater_leak': 'environment',
    'workshop_dust_release': 'material',
}


_YARD_ATLAS_INDEX = {
    'yard-board-project-board': (4, 4, 224, 140),
    'yard-board-risks': (236, 4, 224, 140),
    'yard-board-welcome': (700, 4, 224, 140),
    'yard-board-workshop_tool_failure': (4, 152, 128, 128),
    'yard-board-site_voltage_dip': (140, 152, 128, 128),
    'yard-board-dock_washwater_leak': (276, 152, 128, 128),
    'yard-board-workshop_dust_release': (412, 152, 128, 128),
}


_ATLAS_YARD = _read_media('atlas/yard-controls.b85', binary=True)


# Management panel thumbnails.
_ATLAS_FINANCE = _read_media('atlas/finance.b85')


_FINANCE_ATLAS_INDEX = {
    'finance': (0, 0, 224, 140),
    'panel-cash-flow': (228, 0, 224, 140),
    'panel-yard-statement': (456, 0, 224, 140),
    'panel-project-books': (684, 0, 224, 140),
    'panel-bank': (0, 144, 224, 140),
    'panel-deposit': (228, 144, 224, 140),
    'finance-books-loan-schedule': (456, 144, 224, 140),
    'panel-grants': (684, 144, 224, 140),
    'sketch-invoice': (0, 288, 224, 140),
    'panel-utility-cost': (228, 288, 224, 140),
    'panel-weekly-report': (456, 288, 224, 140),
    'finance-books-insurance': (684, 288, 224, 140),
}


_PANELS_THEMES = {
    'today': 'journal',
    'contracts': 'certificate_card',
    'shift-log': 'journal',
    'automation': 'operation',
    'calendar': 'route',
    'calendar-service': 'route',
    'planning-queue': 'operation',
    'experiment': 'route',
    'comparison': 'finance',
    'crane-practice': 'operation',
    'cash-flow': 'finance',
    'yard-statement': 'finance',
    'project-books': 'finance',
    'bank': 'finance',
    'deposit': 'finance',
    'grants': 'finance',
    'utility-cost': 'finance',
    'weekly-report': 'finance',
    'production': 'building',
    'engineering': 'vessel',
    'contract-terms': 'certificate_card',
    'project-schedule': 'route',
    'transfer': 'operation',
    'service': 'operation',
    'capacity': 'building',
    'crane-shift': 'operation',
    'dock-log': 'journal',
    'stock-warning': 'material',
    'stock-auto': 'material',
    'sound': 'route',
    'more': 'harbor',
}


_PANEL_ART_ATLAS_INDEX = {
    'panel-today': (4, 4, 224, 140),
    'panel-shift-log': (236, 4, 224, 140),
    'panel-automation': (468, 4, 224, 140),
    'panel-calendar': (700, 4, 224, 140),
    'panel-calendar-service': (932, 4, 224, 140),
    'panel-planning-queue': (236, 152, 224, 140),
    'panel-experiment': (468, 152, 224, 140),
    'panel-comparison': (700, 152, 224, 140),
    'panel-crane-practice': (932, 152, 224, 140),
    'panel-cash-flow': (4, 300, 224, 140),
    'panel-yard-statement': (236, 300, 224, 140),
    'panel-project-books': (468, 300, 224, 140),
    'panel-bank': (700, 300, 224, 140),
    'panel-deposit': (932, 300, 224, 140),
    'panel-grants': (4, 448, 224, 140),
    'panel-utility-cost': (236, 448, 224, 140),
    'panel-weekly-report': (468, 448, 224, 140),
    'panel-production': (700, 448, 224, 140),
    'panel-engineering': (932, 448, 224, 140),
    'panel-contract-terms': (4, 596, 224, 140),
    'panel-project-schedule': (236, 596, 224, 140),
    'panel-transfer': (468, 596, 224, 140),
    'panel-service': (700, 596, 224, 140),
    'panel-capacity': (932, 596, 224, 140),
    'panel-crane-shift': (4, 744, 224, 140),
    'panel-dock-log': (236, 744, 224, 140),
    'panel-stock-warning': (468, 744, 224, 140),
    'panel-stock-auto': (700, 744, 224, 140),
    'panel-sound': (932, 744, 224, 140),
    'panel-more': (4, 892, 224, 140),
}


_PANEL_ART_ATLAS = _read_media('atlas/panels.b85', binary=True)


# Thumbnails rendered from the game's 3D models.
_GENERATORS_ATLAS_INDEX = {
    'material-genset_diesel_35': (26, 16, 207, 131),
    'material-genset_diesel_60': (31, 168, 198, 156),
    'material-genset_diesel_99': (27, 332, 205, 156),
}


_GENERATORS_ATLAS = _read_media('atlas/generators.b85', binary=True)


_STAFF_ATLAS_INDEX = {
    'career-hull-intern': (3, 3, 190, 177),
    'career-hull-graduate': (231, 3, 190, 177),
    'career-hull-specialist': (459, 3, 190, 177),
    'career-hull-senior': (687, 3, 190, 177),
    'career-laminate-intern': (915, 3, 190, 177),
    'career-laminate-graduate': (3, 186, 190, 177),
    'career-laminate-specialist': (231, 186, 190, 177),
    'career-laminate-senior': (459, 186, 190, 177),
    'career-mechanical-intern': (687, 186, 190, 177),
    'career-mechanical-graduate': (915, 186, 190, 177),
    'career-mechanical-specialist': (3, 369, 190, 177),
    'career-mechanical-senior': (231, 369, 190, 177),
    'career-electrical-intern': (459, 369, 190, 177),
    'career-electrical-graduate': (687, 369, 190, 177),
    'career-electrical-specialist': (915, 369, 190, 177),
    'career-electrical-senior': (3, 552, 190, 177),
    'career-carpentry-intern': (231, 552, 190, 177),
    'career-carpentry-graduate': (459, 552, 190, 177),
    'career-carpentry-specialist': (687, 552, 190, 177),
    'career-carpentry-senior': (915, 552, 190, 177),
    'crew-hiring': (3, 735, 222, 167),
    'crew-engineer': (231, 735, 222, 162),
    'crew-safety_training': (459, 735, 222, 169),
    'crew-wages': (687, 735, 222, 99),
    'crew-training-hull': (915, 735, 222, 173),
    'crew-training-laminate': (3, 918, 222, 173),
    'crew-training-mechanical': (231, 918, 222, 173),
    'crew-training-electrical': (459, 918, 222, 173),
    'crew-training-carpentry': (687, 918, 222, 173),
    'supply-maintenance': (915, 918, 222, 109),
    'supply-production': (3, 1101, 222, 138),
    'supply-office': (231, 1101, 222, 109),
    'workshop-fabrication': (459, 1101, 204, 177),
    'workshop-carpentry': (687, 1101, 204, 177),
}


_STAFF_ATLAS = _read_media('atlas/crew.b85')


_SEA_CREW_ATLAS_INDEX = {
    'sea-crew-captain': (4, 4, 450, 420),
    'sea-crew-marine_engineer': (462, 4, 450, 420),
    'sea-crew-deckhand': (4, 432, 450, 420),
    'sea-crew-diver': (462, 432, 450, 420),
}


_ATLAS_SEA_CREW = _read_media('atlas/trial-crew.b85', binary=True)


def _portrait_regions(keys, columns, width, height):
    """Keep the rendered tiles in sheet order with a four-pixel sampling gutter."""
    return {
        key: (4 + (i % columns) * (width + 8), 4 + (i // columns) * (height + 8), width, height)
        for i, key in enumerate(keys)
    }


_OFFICE_PORTRAITS = _portrait_regions(
    (
        'admin-role-' + role
        for role in (
            'accountant',
            'industrial_engineer',
            'marketing',
            'purchasing',
            'project_manager',
            'hr',
            'quality_controller',
            'operations_manager',
            'ceo',
            'finance_specialist',
            'insurance_specialist',
            'logistics',
            'nurse',
            'doctor',
            'psychologist',
            'lawyer',
            'it_specialist',
            'public_relations',
        )
    ),
    5,
    390,
    364,
)
_TECHNICAL_PORTRAITS = _portrait_regions(
    [
        'technical-role-hull',
        'technical-role-laminate',
        'technical-role-mechanical',
        'technical-role-electrical',
        'technical-role-carpentry',
        'technical-role-naval_engineer',
        'technical-role-research_engineer',
        'project-specialist-mechanical',
        'project-specialist-industrial_design',
        'project-specialist-interior',
        'technical-role-safety',
        'technical-role-guard',
    ],
    4,
    450,
    420,
)
_CAREER_PORTRAITS = _portrait_regions(
    (
        f'career-{trade}-{tier}'
        for trade in ('hull', 'laminate', 'mechanical', 'electrical', 'carpentry')
        for tier in ('intern', 'graduate', 'specialist', 'senior')
    ),
    4,
    420,
    392,
)
_CREW_ACTIVITIES = _portrait_regions(
    [
        'crew-hiring',
        'crew-engineer',
        'crew-safety_training',
        'crew-training-hull',
        'crew-training-laminate',
        'crew-training-mechanical',
        'crew-training-electrical',
        'crew-training-carpentry',
    ],
    4,
    450,
    420,
)


# Office and project specialist illustrations.
_ROLE_ATLAS_INDEX = {
    'admin-role-lawyer': (4, 16, 172, 116),
    'admin-role-insurance_specialist': (184, 22, 172, 104),
    'admin-role-it_specialist': (364, 9, 172, 130),
    'project-specialist-industrial_design': (4, 180, 172, 83),
    'project-specialist-interior': (184, 156, 172, 132),
}


_ATLAS_ROLE = _read_media('atlas/admin-roles.b85', binary=True)


_ADMIN_ATLAS_INDEX = {
    'admin-role-accountant': (4, 32, 172, 83),
    'admin-role-industrial_engineer': (184, 22, 172, 103),
    'admin-role-marketing': (364, 26, 172, 96),
    'admin-role-purchasing': (544, 4, 172, 140),
    'admin-role-project_manager': (4, 153, 172, 137),
    'admin-role-hr': (184, 156, 172, 132),
    'admin-role-quality_controller': (364, 180, 172, 83),
    'admin-role-operations_manager': (544, 156, 172, 131),
    'admin-role-ceo': (4, 312, 172, 115),
    'admin-role-finance_specialist': (184, 308, 172, 124),
    'admin-role-logistics': (364, 307, 172, 125),
    'admin-role-nurse': (544, 317, 172, 105),
    'admin-role-doctor': (4, 452, 172, 131),
    'admin-role-psychologist': (184, 457, 172, 121),
}


_ATLAS_ADMIN = _read_media('atlas/office.b85', binary=True)


# Isometric facility investment illustrations.
_FACILITY_ATLAS_INDEX = {
    'breakwater-1': (17, 47, 197, 87),
    'breakwater-2': (245, 47, 197, 87),
    'slipway': (473, 47, 197, 87),
    'launch-crane': (17, 172, 197, 106),
    'berth': (245, 191, 197, 87),
    'drydock': (473, 190, 197, 90),
    'security-campus': (28, 328, 174, 89),
    'guardhouse': (256, 328, 174, 89),
    'fence': (484, 325, 174, 92),
    'camera': (28, 447, 174, 114),
    'certificate': (288, 447, 138, 117),
    'charging': (484, 473, 174, 88),
    'research-1': (28, 606, 174, 99),
    'research-2': (256, 600, 174, 105),
    'research-3': (484, 593, 174, 112),
}


_ATLAS_FACILITY = _read_media('atlas/facilities.b85')


_CAPACITY_ATLAS_INDEX = {'panel-wide-capacity': (0, 0, 432, 240)}


_CAPACITY_ATLAS = _read_media('atlas/capacity.b85')


_TECHNICAL_ROLES_ATLAS_INDEX = {
    'technical-role-hull': (4, 16, 180, 97),
    'technical-role-laminate': (192, 23, 180, 82),
    'technical-role-mechanical': (380, 10, 180, 108),
    'technical-role-electrical': (8, 133, 172, 121),
    'technical-role-carpentry': (192, 153, 180, 81),
    'technical-role-naval_engineer': (384, 133, 171, 121),
    'technical-role-research_engineer': (4, 263, 180, 118),
}


_ATLAS_TECHNICAL_ROLES = _read_media('atlas/technical-roles.b85', binary=True)


_CAMPUS_ATLAS_INDEX = {
    'campus-cafe-1': (4, 4, 211, 159),
    'campus-clinic-1': (224, 12, 212, 143),
    'campus-clinic-2': (444, 12, 212, 143),
    'campus-social_housing-1': (4, 189, 212, 123),
    'campus-social_housing-2': (224, 189, 212, 123),
    'campus-social_housing-3': (444, 190, 212, 121),
}


_ATLAS_CAMPUS = _read_media('atlas/campus.b85', binary=True)


_FIRE_STATION_ATLAS_INDEX = {'support-fire_station': (0, 0, 260, 173)}


_FIRE_STATION_ATLAS = _read_media('atlas/fire-station.b85', binary=True)


_SUPPORT_BUILDING_ATLAS_INDEX = {
    'support-research': (3, 3, 262, 199),
    'support-canteen': (281, 3, 272, 191),
    'support-parking': (559, 3, 272, 162),
}


_SUPPORT_BUILDING_ATLAS = _read_media('atlas/services.b85')


_GREEN_FACILITY_ATLAS_INDEX = {
    'green-treatment': (3, 3, 282, 162),
    'green-wind': (291, 3, 143, 276),
    'green-wind-preview': (440, 3, 143, 137),
}


_GREEN_INSTALLATIONS_ATLAS = _read_media('atlas/environment.b85')


# Catalog thumbnails rendered from 3D models.
# Thumbnails of the new fleet's 3D models.
_MARINE_MATERIALS_ATLAS_REGIONS = {
    'material-engine_diesel_650': (3, 3, 276, 180),
    'material-engine_diesel_1000': (285, 3, 276, 180),
    'material-aluminium': (567, 3, 264, 176),
    'material-steel': (849, 3, 264, 176),
    'material-wood': (3, 189, 264, 176),
    'material-coatings': (285, 189, 264, 176),
    'material-engine': (567, 189, 264, 176),
    'material-engine_medium': (849, 189, 264, 176),
    'material-engine_heavy': (3, 375, 264, 176),
    'material-engine_electric': (285, 375, 264, 176),
    'material-engine_diesel_350': (567, 375, 276, 180),
    'material-engine_electric_60': (849, 375, 276, 180),
    'material-engine_outboard_40': (3, 561, 178, 180),
    'material-engine_outboard_115': (285, 561, 178, 180),
}


_MARINE_MATERIALS_ATLAS = _read_media('atlas/materials.b85')


_INFRASTRUCTURE_REGIONS = {
    'infra-dock-0': (12, 20, 232, 152),
    'infra-dock-1': (268, 20, 232, 152),
    'infra-dock-2': (524, 20, 232, 152),
    'infra-dock-3': (780, 20, 232, 152),
    'infra-shift-economy': (12, 212, 146, 149),
    'infra-shift-normal': (268, 212, 146, 149),
    'infra-shift-intensive': (524, 212, 146, 149),
}


_INFRASTRUCTURE_ATLAS = _read_media('atlas/infrastructure.b85', binary=True)


# Catalog thumbnails rendered from 3D models.
_ILLUSTRATION_ATLAS_REGIONS = {
    'vessel-service': (2, 3, 252, 144),
    'vessel-fishing': (258, 3, 252, 143),
    'vessel-electric': (514, 3, 252, 135),
    'vessel-patrol': (770, 3, 252, 124),
    'vessel-yacht': (1026, 3, 252, 151),
    'material-aluminium': (1282, 3, 252, 167),
    'material-composite': (1538, 3, 252, 189),
    'material-engine': (2, 203, 209, 194),
    'material-battery': (258, 203, 238, 194),
    'material-electronics': (514, 203, 252, 138),
    'material-fittings': (770, 203, 252, 142),
    'person-workers': (1026, 203, 141, 194),
    'person-engineer': (1282, 203, 141, 194),
    'person-safety': (1538, 203, 141, 194),
    'person-foreman': (2, 403, 141, 194),
    'person-welder': (258, 403, 142, 194),
    'building-workshop0': (514, 403, 252, 172),
    'building-workshop1': (770, 403, 252, 172),
    'building-workshop2': (1026, 403, 252, 175),
    'building-inventory0': (1282, 403, 252, 172),
    'building-inventory1': (1538, 403, 252, 172),
    'building-inventory2': (2, 603, 252, 175),
    'building-administration0': (258, 603, 252, 179),
    'building-administration1': (514, 603, 251, 194),
    'building-administration2': (770, 603, 235, 194),
    'building-dock0': (1026, 603, 252, 124),
    'building-dock1': (1282, 603, 252, 124),
    'building-dock2': (1538, 603, 252, 124),
    'building-crane0': (2, 803, 201, 194),
    'environment-clean': (258, 803, 252, 181),
    'environment-polluted': (514, 803, 252, 140),
    'environment-recycling': (770, 803, 252, 181),
    'environment-energy': (1026, 803, 230, 194),
    'environment-sea': (1282, 803, 221, 194),
    'finance': (1538, 803, 252, 168),
    'safety': (2, 1003, 252, 145),
    'risk': (258, 1003, 252, 171),
    'journal': (514, 1003, 252, 157),
    'help': (770, 1003, 252, 157),
    'certificate_card': (1026, 1003, 252, 157),
    'route': (1282, 1003, 252, 157),
    'harbor': (1538, 1003, 198, 194),
}


_ILLUSTRATION_ATLAS = _read_media('atlas/illustrations.b85', binary=True)


# Equipment and specialist thumbnails use the in-game geometry.
_OPERATIONS_ATLAS_REGIONS = {
    'operation-crane': (3, 3, 192, 194),
    'operation-logistics': (259, 3, 216, 194),
    'operation-truck': (515, 3, 250, 132),
    'person-hull': (771, 3, 111, 194),
    'person-laminate': (1027, 3, 114, 194),
    'person-mechanical': (1283, 3, 113, 194),
    'person-electrical': (1539, 3, 98, 194),
}


_OPERATIONS_ATLAS = _read_media('atlas/operations.b85', binary=True)


# Operations panel dioramas rendered from the in-game yard and vessel meshes.
_OPERATIONS_PANEL_REGIONS = {
    'operation-panel-crane': (4, 4, 276, 164),
    'operation-panel-crane-shift': (288, 4, 276, 164),
    'operation-panel-transfer': (572, 4, 276, 164),
    'operation-panel-logistics': (4, 176, 276, 164),
    'operation-panel-services': (288, 176, 276, 164),
    'operation-panel-outsourcing': (572, 176, 276, 164),
}


_OPERATIONS_PANEL_ATLAS = _read_media('atlas/operations-panels.b85', binary=True)


# Thumbnails for suppliers, contracts, crews, yard zones, and air monitoring.
_MANAGEMENT_ATLAS_REGIONS = {
    'sketch-supplier_economy': (3, 3, 238, 104),
    'sketch-supplier_fast': (247, 3, 238, 102),
    'sketch-supplier_reliable': (491, 3, 238, 135),
    'sketch-invoice': (735, 3, 179, 164),
    'sketch-loyalty': (3, 173, 169, 164),
    'sketch-quality': (247, 173, 238, 143),
    'sketch-leave': (491, 173, 238, 156),
    'sketch-intern': (735, 173, 238, 131),
    'sketch-paint': (3, 343, 207, 164),
    'sketch-workshop': (247, 343, 206, 164),
    'sketch-air': (491, 343, 142, 164),
    'sketch-tree_planting': (735, 343, 238, 164),
}


_MANAGEMENT_ATLAS = _read_media('atlas/management.b85', binary=True)


# Commissioned painting bays, rendered from the same production meshes as the yard.
_PAINTING_WORKSHOP_ATLAS_INDEX = {
    f'painting-workshop-{level}': (4 + 296 * (level - 1), 4, 288, 180) for level in (1, 2, 3)
}


_PAINTING_WORKSHOP_ATLAS = _read_media('atlas/painting-workshops.b85', binary=True)


_WORKSHOP_EXPANSION_ATLAS_INDEX = {
    f'{workshop}-workshop-{level}': (4 + 296 * (level - 1), 4 + 188 * row, 288, 180)
    for row, workshop in enumerate(('fabrication', 'carpentry'))
    for level in (1, 2, 3)
}


_WORKSHOP_EXPANSION_ATLAS = _read_media('atlas/workshop-expansions.b85', binary=True)


# Later entries supply the artwork when atlas keys overlap.
_GALLERY_ATLASES = {
    'base': (_ILLUSTRATION_ATLAS, _ILLUSTRATION_ATLAS_REGIONS),
    'operations': (_OPERATIONS_ATLAS, _OPERATIONS_ATLAS_REGIONS),
    'operations_panels': (_OPERATIONS_PANEL_ATLAS, _OPERATIONS_PANEL_REGIONS),
    'infra': (_INFRASTRUCTURE_ATLAS, _INFRASTRUCTURE_REGIONS),
    'waste': (_WASTE_ART_ATLAS, _WASTE_ART_ATLAS_INDEX),
    'generators20': (_GENERATORS_ATLAS, _GENERATORS_ATLAS_INDEX),
    'green_installations': (_GREEN_INSTALLATIONS_ATLAS, _GREEN_FACILITY_ATLAS_INDEX),
    'support_buildings': (_SUPPORT_BUILDING_ATLAS, _SUPPORT_BUILDING_ATLAS_INDEX),
    'fire_station': (_FIRE_STATION_ATLAS, _FIRE_STATION_ATLAS_INDEX),
    'campus': (_ATLAS_CAMPUS, _CAMPUS_ATLAS_INDEX),
    'technical_roles': (_ATLAS_TECHNICAL_ROLES, _TECHNICAL_ROLES_ATLAS_INDEX),
    'admin29': (_ATLAS_ADMIN, _ADMIN_ATLAS_INDEX),
    'role52': (_ATLAS_ROLE, _ROLE_ATLAS_INDEX),
    'sea_crew38': (_ATLAS_SEA_CREW, _SEA_CREW_ATLAS_INDEX),
    'management': (_MANAGEMENT_ATLAS, _MANAGEMENT_ATLAS_REGIONS),
    'panels29': (_PANEL_ART_ATLAS, _PANEL_ART_ATLAS_INDEX),
    'finance_books': (_ATLAS_FINANCE, _FINANCE_ATLAS_INDEX),
    'capacity39': (_CAPACITY_ATLAS, _CAPACITY_ATLAS_INDEX),
    'facility52': (_ATLAS_FACILITY, _FACILITY_ATLAS_INDEX),
    'yard_board': (_ATLAS_YARD, _YARD_ATLAS_INDEX),
    'staff17': (_STAFF_ATLAS, _STAFF_ATLAS_INDEX),
    'painting_workshops': (_PAINTING_WORKSHOP_ATLAS, _PAINTING_WORKSHOP_ATLAS_INDEX),
    'workshop_expansions': (_WORKSHOP_EXPANSION_ATLAS, _WORKSHOP_EXPANSION_ATLAS_INDEX),
    'marine_materials': (_MARINE_MATERIALS_ATLAS, _MARINE_MATERIALS_ATLAS_REGIONS),
    'vessels44': (_ATLAS_VESSELS, _VESSELS_ATLAS_INDEX),
    'vessels50': (_ATLAS_NAVAL, _NAVAL_ATLAS_INDEX),
    'leisure_vessels': (
        _read_media('atlas/leisure-vessels.b85'),
        _vessel_regions("""
        picnic_launch_5 mahogany_runabout_10 reef_cat_14 sailing_cat_19
        gulet_31 classic_yacht_47
    """),
    ),
    'naval_auxiliaries': (
        _read_media('atlas/naval-auxiliaries.b85'),
        _vessel_regions("""
        navy_liberty_8 navy_dispatch_11 navy_dive_tender_15 navy_medical_19
        navy_training_sail_23 navy_harbor_tug_26 navy_survey_cat_29 navy_fireboat_32
        navy_cable_service_35 navy_buoy_tender_39 navy_relief_43 navy_academy_48
        superyacht_55 navy_flagship_50
    """),
    ),
    'building_portraits': (_read_media('atlas/building-portraits.b85', binary=True), BUILDING_PORTRAIT_REGIONS),
    'research_art': (_read_media('atlas/research.b85', binary=True), RESEARCH_ART_REGIONS),
    'shore_portraits': (_read_media('atlas/shore-portraits.b85', binary=True), SHORE_PORTRAIT_REGIONS),
    'stock_portraits': (_read_media('atlas/stock-portraits.b85', binary=True), STOCK_PORTRAIT_REGIONS),
    'supply_portraits': (_read_media('atlas/supply-portraits.b85', binary=True), SUPPLY_PORTRAIT_REGIONS),
    'daily_portraits': (_read_media('atlas/daily-portraits.b85', binary=True), DAILY_PORTRAIT_REGIONS),
    'finance_portraits': (_read_media('atlas/finance-portraits.b85', binary=True), FINANCE_PORTRAIT_REGIONS),
    'operations_portraits': (_read_media('atlas/operations-portraits.b85', binary=True), OPERATIONS_PORTRAIT_REGIONS),
    'project_portraits': (_read_media('atlas/project-portraits.b85', binary=True), PROJECT_PORTRAIT_REGIONS),
    # These sheets come last, so their portrait wins for a role ID that a mixed-use sheet also carries.
    'personnel_office': (_read_media('atlas/personnel-office.b85', binary=True), _OFFICE_PORTRAITS),
    'personnel_technical': (_read_media('atlas/personnel-technical.b85', binary=True), _TECHNICAL_PORTRAITS),
    'personnel_careers': (_read_media('atlas/personnel-careers.b85', binary=True), _CAREER_PORTRAITS),
    'personnel_activities': (_read_media('atlas/personnel-activities.b85', binary=True), _CREW_ACTIVITIES),
}


_GALLERY_REGIONS = {
    key: (atlas, bounds) for atlas, (_, regions) in _GALLERY_ATLASES.items() for key, bounds in regions.items()
}
