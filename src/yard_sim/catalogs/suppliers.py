"""Suppliers definitions used by the shipyard simulation."""

from yard_sim.catalogs.materials import ENGINE_MODELS, GENERATOR_MODELS
from yard_sim.resources import localized_text

# Fictional supplier profiles. Apply the risk to each shipment lot.
SUPPLIERS = {
    'cheap': {
        'label': localized_text('suppliers.cheap.label.1'),
        'price_factor': 0.82,
        'lead_days': 4,
        'defect_rate': 0.22,
        'quality': 74,
    },
    'fast': {
        'label': localized_text('suppliers.fast.label.1'),
        'price_factor': 1.20,
        'lead_days': 1,
        'defect_rate': 0.09,
        'quality': 86,
    },
    'reliable': {
        'label': localized_text('suppliers.reliable.label.1'),
        'price_factor': 1.0,
        'lead_days': 2,
        'defect_rate': 0.015,
        'quality': 96,
    },
}


OPENING_MATERIAL_QUALITY = 85.0


MATERIAL_ORDER_MAX = 100000


STOCK_THRESHOLD_MAX = 100000


SUPPLY_AUTOMATION_MAX = 100000


PURCHASING_BULK_THRESHOLD = dict(aluminium=250, steel=250, wood=250, composite=250, coatings=100)


PURCHASING_BULK_DISCOUNT = 0.06


LOGISTICS_STANDARD_LOT = dict(
    aluminium=2500,
    steel=2000,
    wood=1800,
    composite=1500,
    coatings=250,
    battery=250,
    electronics=15,
    fittings=20,
    **{key: 2 if model['power_kw'] <= 350 else 1 for key, model in ENGINE_MODELS.items()},
    **dict.fromkeys(GENERATOR_MODELS, 2),
)


LOGISTICS_OVERSIZE_DRIVES = frozenset(key for key, model in ENGINE_MODELS.items() if model['power_kw'] > 350)


WARRANTY_DISPATCH_DAYS = 1


WARRANTY_DISPATCH_RATE = 0.18


WARRANTY_DISPATCH_MINIMUM = 150.0


FREIGHT_PRIORITY_DAYS = 1


FREIGHT_PRIORITY_RATE = 0.12


FREIGHT_PRIORITY_MINIMUM = 350.0


SUPPLIER_HISTORY_LIMIT = 5


CRITICAL_FREIGHT = frozenset(('steel', *ENGINE_MODELS))


SUPPLY_AGREEMENT_LOT_SIZES = {'steel': (250, 1000), **dict.fromkeys(ENGINE_MODELS, (1, 2))}


SUPPLY_AGREEMENT_LOTS = 3


SUPPLY_AGREEMENT_DAYS = 30


SUPPLY_AGREEMENT_PREMIUM = 0.02


SUPPLIER_TRANSIT_RISK = {'cheap': (0.26, 3), 'fast': (0.08, 2), 'reliable': (0.05, 2)}


# Reusable %, unusable %, recycler EUR/kg for uncut gross material.
CUTTING_RATES = {'steel': (12, 7, 0.32), 'aluminium': (15, 8, 0.85), 'wood': (12, 13, 0.16)}


CUTTING_STOCK_VALUE_FACTOR = 0.65


CUTTING_RETRIM_RATE = 5


CUTTING_EMPTY = dict(drawn=0, used=0, recovered=0, reused=0, offcuts=0, waste=0, sold=0, lost=0)
