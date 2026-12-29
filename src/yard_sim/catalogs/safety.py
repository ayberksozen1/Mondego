"""Safety definitions used by the shipyard simulation."""

from yard_sim.resources import localized_text

# Game parameters for safety, security, inspections, and financing.
TRAINING_PRICE = 180


TRAINING_SHIFTS = 2


TRAINING_VALIDITY = 60


EXPERT_DAILY_COST = 180


GUARD_DAILY_COST = 110


CAMERA_PRICE = 8500


NAVAL_SECURITY_SPECS = {
    'guardhouse': (16_000, 3),
    'fence': (24_000, 4),
    'certificate': (12_500, 5),
}


NAVAL_SECURITY_REQUIREMENTS = ('guardhouse', 'fence', 'camera')


ENVIRONMENT_LIMIT = 35


PROTEST_THRESHOLD = 50


ELECTRIC_DELIVERY_POLLUTION_REDUCTION = 3.0


SAFETY_WARNING_THRESHOLD = 65


# Safety baseline of a yard started outside a campaign, such as the yards of the scheduling experiments.
NON_CAMPAIGN_SAFETY_BASELINE = 100.0


CAMPAIGN_INITIAL_MAINTENANCE = 85.0


# Initial wear and fatigue reduce safety by 12.9 points.
CAMPAIGN_SAFETY_BASELINE = 82.9


WEEKLY_REPORT_WEEKS = 8


WEEKLY_SAFETY_FACTORS = ('equipment', 'fatigue', 'policy', 'shift', 'training', 'expert')


WEEKLY_ENVIRONMENT_LOADS = ('water_in', 'water_removed', 'workshop', 'traffic', 'fire', 'waste', 'air_removed')


EQUIPMENT_SERVICE_COST = 1800


EQUIPMENT_SERVICE_RESTORE = 40.0


WORKSHOP_SERVICE_HOURS = 2


WATERSPOUT_STORM_CHANCE = 0.03


WATERSPOUT_DAMAGE = {'site': 18.0, 'workshop': 12.0}


BREAKWATER_LEVELS = {
    1: dict(cost=48_000, days=5, protection=0.32),
    2: dict(cost=82_000, days=8, protection=0.58),
}


FACILITY_MAINTENANCE = {
    'workshop': dict(
        label=localized_text('maintenance.workshop'),
        cost=2400,
        restore=36,
        threshold=75,
        skill=localized_text('maintenance.workshop_skill'),
    ),
    'site': dict(
        label=localized_text('maintenance.site'),
        cost=1600,
        restore=32,
        threshold=75,
        skill=localized_text('maintenance.site_skill'),
    ),
}


PLANNED_MAINTENANCE_HOURS = 2


MAINTENANCE_PLAN_DAYS = 14


YARD_CALENDAR_DAYS = 7


SHIFT_PREVIEW_DAYS = 90


EQUIPMENT_WARNING_THRESHOLD = 65


# Fictional hourly incident rates can be calibrated against exposure records.
# Fire uses workstation hours. Accidents use person-hours or crane hours.
WORKSHOP_FIRE_MAX_CLOSURE = 3


FIRE_HOURLY_RATES = {'workshop': 0.00004, 'hot_work': 0.00030, 'solvents': 0.00015, 'dust': 0.00010}


ACCIDENT_HOURLY_RATES = {'crew': 0.00014, 'high_risk_crew': 0.00008, 'crane': 0.0015}


CORRECTION_DAYS = 5


ENVIRONMENT_FINES = (35000, 90000, 225000)


SUPPORT_PROGRAMS = {
    'training': {
        'label': localized_text('support_programs.training.label.1'),
        'rate': 0.65,
        'cap': 12000,
        'requirement': localized_text('support_programs.training.requirement.1'),
    },
    'treatment': {
        'label': localized_text('support_programs.treatment.label.1'),
        'rate': 0.6,
        'cap': 48000,
        'requirement': localized_text('support_programs.treatment.requirement.1'),
    },
    'wind': {
        'label': localized_text('support_programs.wind.label.1'),
        'rate': 0.55,
        'cap': 65000,
        'requirement': localized_text('support_programs.wind.requirement.1'),
    },
    'air': {
        'label': localized_text('support_programs.air.label.1'),
        'rate': 0.6,
        'cap': 12000,
        'requirement': localized_text('support_programs.air.requirement.1'),
    },
    'crane': {
        'label': localized_text('support_programs.crane.label.1'),
        'rate': 0.45,
        'cap': 85000,
        'requirement': localized_text('support_programs.crane.requirement.1'),
    },
    'woodshop': {
        'label': localized_text('support_programs.woodshop.label.1'),
        'rate': 0.55,
        'cap': 35000,
        'requirement': localized_text('support_programs.woodshop.requirement.1'),
    },
    'dock': {
        'label': localized_text('support_programs.dock.label.1'),
        'rate': 0.4,
        'cap': 95000,
        'requirement': localized_text('support_programs.dock.requirement.1'),
    },
}


START_WATER_POLLUTION = 35.0


START_AIR_POLLUTION = 20.0
