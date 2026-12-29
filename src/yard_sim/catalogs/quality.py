"""Quality definitions used by the shipyard simulation."""

# Game pollution scores are unitless, distinct from measured concentrations.
AIR_FILTER_PRICE = 18000


AIR_FILTER_DEMAND = 30


AIR_FILTER_OPEX = 22


AIR_FILTER_CAPTURE = 0.70


AIR_TRAFFIC_LOAD = {'truck': 0.85, 'forklift': 0.16, 'launch': 0.55, 'engine': 0.35}


CHARGING_STATION_COST = 18_000


CHARGING_BUILD_DAYS = 2


CHARGING_DAILY_KWH = 16.0


CHARGING_AIR_LIMIT = 0.45


QUALITY_PHASE_TARGET = 85.0


QUALITY_AUDIT_LIMIT = 78.0


QUALITY_AUDIT_FEE = 1_150


QUALITY_AUDIT_REPAIR_COST = 2_750
