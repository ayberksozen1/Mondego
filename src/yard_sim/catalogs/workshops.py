"""Workshops definitions used by the shipyard simulation."""

from yard_sim.resources import localized_text

# Trades, absences, shared resources, and training during production.
PAINT_CONTRACTORS = {
    'regional': dict(
        name=localized_text('outsource.regional'),
        work=3,
        transport=2,
        base=1600,
        tow=115,
        rate=80,
        risk=0.16,
        rework=2,
        quality=86,
        penalty=8,
    ),
    'express': dict(
        name=localized_text('outsource.express'),
        work=2,
        transport=1,
        base=4100,
        tow=160,
        rate=100,
        risk=0.06,
        rework=1,
        quality=91,
        penalty=6,
    ),
}


SHOP_TYPES = {
    'fabrication': {
        'label': localized_text('shop_types.fabrication.label.1'),
        'base_cost': 32000,
        'description': localized_text('shop_types.fabrication.description.1'),
    },
    'painting': {
        'label': localized_text('shop_types.painting.label.1'),
        'base_cost': 38000,
        'description': localized_text('shop_types.painting.description.1'),
    },
    'carpentry': {
        'label': localized_text('shop_types.carpentry.label.1'),
        'base_cost': 24000,
        'description': localized_text('shop_types.carpentry.description.1'),
    },
}


WORKSHOP_STATE_FIELDS = (
    'interns',
    'experience',
    'backup_roles',
    'training_day',
    'temporary_staff',
    'absences',
    'attendance_totals',
    'shop_levels',
    'shop_usage',
    'shop_waits',
    'shop_reservations',
    'deferred_jobs',
    'shift_errors',
)


CAREER_TIERS = {
    'intern': dict(label=localized_text('career_tiers.intern.label.1'), cost=400, pay=0.45, rate=0.65, quality=-23),
    'graduate': dict(
        label=localized_text('career_tiers.graduate.label.1'), cost=1200, pay=0.75, rate=0.85, quality=-11
    ),
    'specialist': dict(
        label=localized_text('career_tiers.specialist.label.1'), cost=2500, pay=1.0, rate=1.0, quality=0
    ),
    'senior': dict(label=localized_text('career_tiers.senior.label.1'), cost=4300, pay=1.32, rate=1.22, quality=12),
}


CAREER_ORDER = ('senior', 'specialist', 'graduate', 'intern')


WORKER_DISMISSAL_COST = 1500


ENGINEER_RECRUITMENT_COST = 6500


ENGINEER_DAILY_WAGE = 260


ENGINEER_LIMIT = 6


PROJECT_SPECIALIST_LIMIT = 6


YACHT_DESIGN_TEAM_MIN_LENGTH = 32.0


PROJECT_SPECIALIST_ROLES = {
    'mechanical': dict(label=localized_text('staff.mechanical'), wage=245, hire=5600, release=2800),
    'industrial_design': dict(label=localized_text('staff.industrial_design'), wage=225, hire=4800, release=2400),
    'interior': dict(label=localized_text('staff.interior'), wage=235, hire=5100, release=2550),
}
