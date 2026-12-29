"""Campaign definitions used by the shipyard simulation."""

from yard_sim.catalogs.safety import CAMPAIGN_INITIAL_MAINTENANCE
from yard_sim.resources import localized_text

# due_delta adds days to every delivery date. schedule_allowance adds a share of the
# nominal build time, so Easy and Normal dates leave room for two projects sharing a crew.
DIFFICULTY_LEVELS = {
    'easy': dict(
        label=localized_text('difficulty.easy.title'),
        description=localized_text('difficulty.easy.description'),
        cash=560000.0,
        maintenance=94.0,
        due_delta=4,
        schedule_allowance=0.4,
    ),
    'normal': dict(
        label=localized_text('difficulty.normal.title'),
        description=localized_text('difficulty.normal.description'),
        cash=450000.0,
        maintenance=CAMPAIGN_INITIAL_MAINTENANCE,
        due_delta=0,
        schedule_allowance=0.25,
    ),
    'hard': dict(
        label=localized_text('difficulty.hard.title'),
        description=localized_text('difficulty.hard.description'),
        cash=340000.0,
        maintenance=76.0,
        due_delta=-2,
        schedule_allowance=0.0,
    ),
    'expert': dict(
        label=localized_text('difficulty.expert.title'),
        description=localized_text('difficulty.expert.description'),
        cash=260000.0,
        maintenance=66.0,
        due_delta=-4,
        schedule_allowance=0.0,
    ),
}


# The rules a yard runs under. "game" keeps the game's rules. "simulation" adds the rules of the research model
# that the game leaves out for play: one hull takes at most a crew in proportion to its length
# (catalogs/calibration.py, HULL_CREW_PER_METRE).
RULESETS = ('game', 'simulation')


# Limits use absolute game days. Calibration used campaigns grown from day one.
TIMED_RULES = {
    'easy': dict(deadline=430, cash_deadline=165, cash=1_000_000),
    'normal': dict(deadline=485, cash_deadline=220, cash=1_350_000),
    'hard': dict(deadline=520, cash_deadline=325, cash=1_650_000),
    'expert': dict(deadline=650, cash_deadline=440, cash=1_900_000),
}


DEVELOPER_MODE_ENABLED = True


DEVELOPER_CASH_RESERVE = 1_000_000_000_000.0


OPENING_OFFER_TYPES = (
    'service',
    'wood_launch',
    'steel_workboat',
    'fishing',
    'electric',
    'patrol',
    'harbor_rib',
    'day_cruiser',
    'rescue_launch',
    'electric_taxi',
)


CAMPAIGN_OFFER_TYPES = ('fishing_skiff',)


# Opening commissions cover the planned crew, materials and two inspections.
STARTER_QUOTE_FLOORS = {'canoe_3': 5100, 'pedalo_4': 7300, 'training_dinghy': 5600, 'racing_dinghy': 6700}


FREE_GAME_OFFER_TYPES = tuple(STARTER_QUOTE_FLOORS)


STARTER_DEADLINE_ALLOWANCE = 6


MAX_SERIES_ORDER = 3


MAX_OPEN_OFFERS = max(
    14, len(OPENING_OFFER_TYPES) + len(CAMPAIGN_OFFER_TYPES) + len(FREE_GAME_OFFER_TYPES) + MAX_SERIES_ORDER - 1
)
