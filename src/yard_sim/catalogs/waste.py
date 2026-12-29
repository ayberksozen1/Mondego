"""Waste definitions used by the shipyard simulation."""

WASTE_STATION_TIERS = (
    dict(capacity=450, cost=0, days=0),
    dict(capacity=900, cost=18000, days=2),
    dict(capacity=1700, cost=34000, days=4),
)


WASTE_RECYCLING_TIERS = (
    dict(rate=0, cost=0, days=0),
    dict(rate=28, cost=14000, days=2),
    dict(rate=60, cost=28000, days=3),
)


WASTE_KG_PER_EFFORT = (3.8, 1.7, 3.0, 0.75)


WASTE_MAINTENANCE_KG = {'workshop': 34.0, 'site': 24.0}


WASTE_GRACE_DAYS = 3


WASTE_FINE_INTERVAL = 5


WASTE_FINE_BASE = 2400


WASTE_FINE_SURCHARGE = 20000


TANKER_VOLUMES = (200, 500, 1000)


TANKER_LEAD = dict(zip(TANKER_VOLUMES, (2, 3, 4)))


TANKER_MOBILIZATION = 540


TANKER_EURO_PER_KG = 3.20
