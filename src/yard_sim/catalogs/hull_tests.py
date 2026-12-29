"""Hull tests definitions used by the shipyard simulation."""

from yard_sim.resources import localized_text

HULL_INSPECTION_DAYS = 1


HULL_TESTS = {
    'aluminium': {
        'label': localized_text('hull_tests.aluminium.label.1'),
        'inspection_cost': 650,
        'repair_cost': 1800,
        'repair_days': 1,
        'limit': 67,
        'checks': (
            (localized_text('hull_tests.aluminium.checks.1'), 0, localized_text('hull_tests.aluminium.checks.2')),
            (localized_text('hull_tests.aluminium.checks.3'), 2, localized_text('hull_tests.aluminium.checks.4')),
        ),
    },
    'steel': {
        'label': localized_text('hull_tests.steel.label.1'),
        'inspection_cost': 950,
        'repair_cost': 3600,
        'repair_days': 2,
        'limit': 70,
        'checks': (
            (localized_text('hull_tests.steel.checks.1'), 0, localized_text('hull_tests.steel.checks.2')),
            (localized_text('hull_tests.steel.checks.3'), 1, localized_text('hull_tests.steel.checks.4')),
        ),
    },
    'wood': {
        'label': localized_text('hull_tests.wood.label.1'),
        'inspection_cost': 700,
        'repair_cost': 2400,
        'repair_days': 2,
        'limit': 67,
        'checks': (
            (localized_text('hull_tests.wood.checks.1'), 1, localized_text('hull_tests.wood.checks.2')),
            (localized_text('hull_tests.wood.checks.3'), 0, localized_text('hull_tests.wood.checks.4')),
        ),
    },
    'composite': {
        'label': localized_text('hull_tests.composite.label.1'),
        'inspection_cost': 850,
        'repair_cost': 3200,
        'repair_days': 3,
        'limit': 69,
        'checks': (
            (localized_text('hull_tests.composite.checks.1'), 0, localized_text('hull_tests.composite.checks.2')),
            (localized_text('hull_tests.composite.checks.3'), 1, localized_text('hull_tests.composite.checks.4')),
        ),
    },
}
