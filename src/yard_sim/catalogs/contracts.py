"""Contracts definitions used by the shipyard simulation."""

from yard_sim.catalogs.vessels import _LEISURE_FLEET, REFIT_OFFER_INTERVAL
from yard_sim.resources import localized_text

# Customers, milestone billing, collections, and warranties.
WARRANTY_DAYS = 30


MARINE_EVALUATION_DAYS = 2


MARINE_HEARING_DAYS = 5


INSURANCE_ADVISOR_DISCOUNT = 0.14


INSURANCE_TERM_FIELDS = ('standard_premium', 'premium', 'deductible', 'limit', 'advisor_grade')


PROJECT_INSURANCE_PLANS = {
    'warranty': dict(
        label=localized_text('insurance.plan.warranty'),
        marine=False,
        premium_rate=0.0036,
        premium_min=50.0,
        deductible_rate=0.0045,
        deductible_min=150.0,
        limit_rate=0.030,
        limit_min=1200.0,
    ),
    'extended': dict(
        label=localized_text('insurance.plan.extended'),
        marine=True,
        premium_rate=0.0061,
        premium_min=90.0,
        deductible_rate=0.003,
        deductible_min=110.0,
        limit_rate=0.070,
        limit_min=2200.0,
    ),
}


MARINE_CLOSED_MESSAGES = {
    'settled': localized_text('marine.closed.settled'),
    'liable': localized_text('marine.closed.liable'),
    'dismissed': localized_text('marine.closed.dismissed'),
}


MARINE_CASE_LABELS = {
    'investigation': localized_text('marine.state.investigation'),
    'decision': localized_text('marine.state.decision'),
    'hearing': localized_text('marine.state.hearing'),
    'settled': localized_text('marine.state.settled'),
    'liable': localized_text('marine.state.liable'),
    'dismissed': localized_text('marine.state.dismissed'),
}


OFFER_RUSH_DAYS = 3


OFFER_RUSH_RATE = 0.07


OFFER_EXTENSION_DAYS = 5


OFFER_EXTENSION_DISCOUNT = 0.04


OFFER_MODES = ('standard', 'rush', 'extended')


OFFER_PAYMENT_MODES = ('standard', 'high_advance')


OFFER_ADVANCE_RATE = 0.30


OFFER_HIGH_ADVANCE_RATE = 0.50


OFFER_ADVANCE_DISCOUNT = 0.03


CASH_PROJECTION_DAYS = 7


SUPPLIER_SCENARIO_DELAY = 3


SUPPLIER_SCENARIO_CASH_DAYS = 365


MARKETING_LEAD_INTERVAL = 6


MARKET_YEAR_DAYS = 365


MARKET_SEASONS = (
    ('presummer', 61, 1.85, 20, localized_text('market.presummer')),
    ('summer', 153, 1.15, 18, localized_text('market.summer')),
    ('service', 214, 0.80, 8, localized_text('market.service')),
    ('winter', MARKET_YEAR_DAYS, 0.85, REFIT_OFFER_INTERVAL, localized_text('market.winter')),
)


LEISURE_MARKET_TYPES = frozenset(
    (
        'canoe_3',
        'pedalo_4',
        'training_dinghy',
        'racing_dinghy',
        'harbor_rib',
        'day_cruiser',
        'electric_cat_9',
        'sailing_yacht_12',
        'yacht',
        'motor_yacht_22',
        'motor_yacht_28',
        'motor_yacht_35',
        'superyacht_42',
        'superyacht_55',
        'dive_boat_7',
        'dive_boat_15',
        'tourist_sub_16',
        *_LEISURE_FLEET,
    )
)


YARD_FOCUS = {
    'civil': dict(
        label=localized_text('focus.civil'),
        detail=localized_text('focus.civil.detail'),
        leisure=1.45,
        naval_weight=0.0,
        navy_interval=0,
    ),
    'hybrid': dict(
        label=localized_text('focus.hybrid'),
        detail=localized_text('focus.hybrid.detail'),
        leisure=1.0,
        naval_weight=1.15,
        navy_interval=16,
    ),
    'naval': dict(
        label=localized_text('focus.naval'),
        detail=localized_text('focus.naval.detail'),
        leisure=0.70,
        naval_weight=3.0,
        navy_interval=8,
    ),
}


NAVAL_DEMAND_RECOVERY_DAYS = 60


TENDER_OPEN_DAYS = 9


MARKET_TENDERS = {
    'public': dict(
        first_day=14,
        interval=32,
        reputation=42,
        label=localized_text('market.tender.public'),
        models=('coastal_patrol_13', 'sea_ambulance_12', 'fireboat_21', 'dock_tug_17', 'buoy_tender_24'),
    ),
    'research': dict(
        first_day=22,
        interval=48,
        reputation=52,
        label=localized_text('market.tender.research'),
        models=('campus_research_17', 'bathyscaphe_10', 'research_vessel_48'),
    ),
}


ACCOUNTANT_ADVANCE_DAYS = 2


FINANCE_RATE_DISCOUNT = 0.22


TERM_DEPOSIT_BASE_RATE = 0.00042


TERM_DEPOSIT_DAYS = 7


TERM_DEPOSIT_MIN = 25_000


TERM_DEPOSIT_CAP = 350_000


TERM_DEPOSIT_RESERVE = 45_000
