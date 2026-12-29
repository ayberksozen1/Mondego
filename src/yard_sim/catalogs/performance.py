"""Performance definitions used by the shipyard simulation."""

PROJECT_DAY_REASONS = (
    'production',
    'materials',
    'crane_wait',
    'crane_work',
    'rework',
    'checks',
    'team',
    'halt',
    'other',
)


YARD_PERFORMANCE_DAYS = 30


YARD_PERFORMANCE_TITLE = 'Yard Performance'


YARD_WAIT_LABELS = {
    'materials': 'Waiting for materials',
    'crane_wait': 'Waiting for a crane',
    'wind': 'High winds',
    'team': 'Waiting for crew or specialists',
    'checks': 'Inspections and approvals',
    'rework': 'Project rework',
    'halt': 'Yard stoppages',
    'other': 'Other project waits',
}


INTERMEDIATE_CHECK_COST = 500


INTERMEDIATE_REPAIR_COST = 850


INTERMEDIATE_CHECK_LIMIT = 79.0
