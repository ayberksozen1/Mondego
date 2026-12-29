"""Economy definitions used by the shipyard simulation."""

import math
import random
from functools import lru_cache

from yard_sim.catalogs.materials import CRANE_SPARE, RESOURCE_INFO

ECONOMY_YEAR_DAYS = 365


MATERIAL_MARKET_DAYS = 35


INFLATION_CYCLE_YEARS = 12


_MAX_PAYROLL_LOG = math.log(1_000_000)


_MATERIAL_SLOT = {key: index for index, key in enumerate(RESOURCE_INFO)}


_MATERIAL_MARKET_BANDS = {
    'steel': ('metal', 0.24),
    'aluminium': ('metal', 0.20),
    'wood': ('timber', 0.19),
    'composite': ('chemical', 0.17),
    'coatings': ('chemical', 0.14),
    'battery': ('electrical', 0.21),
    'electronics': ('electrical', 0.17),
    'fittings': ('parts', 0.14),
    CRANE_SPARE: ('parts', 0.12),
}


@lru_cache(maxsize=2048)
def _market_regime(seed, group, period):
    rng = random.Random(f'material-market/{seed}/{group}')
    direction = -1 if rng.randrange(2) else 1
    strength = random.Random(f'material-period/{seed}/{group}/{period}').uniform(0.66, 1.0)
    return strength * direction * (-1 if period % 2 else 1)


@lru_cache(maxsize=128)
def _inflation_cycle(seed):
    rng = random.Random(f'annual-inflation/{seed}')
    rates, prefixes = [], [0.0]
    for _ in range(INFLATION_CYCLE_YEARS):
        trend = rng.uniform(0.027, 0.067)
        monthly_annualized = [trend + rng.uniform(-0.018, 0.018) for _ in range(12)]
        rate = round(sum(monthly_annualized) / 12, 4)
        rates.append(rate)
        prefixes.append(prefixes[-1] + math.log1p(rate))
    return tuple(rates), tuple(prefixes)
