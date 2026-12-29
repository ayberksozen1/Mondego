"""Policies definitions used by the shipyard simulation."""

from yard_sim.resources import localized_text

POLICY_TOTAL_FIELDS = (
    'savings',
    'restoration_cost',
    'reputation_lost',
    'reputation_gained',
    'incidents',
    'unsafe_days',
)

POLICY_LABELS = {
    'safety': {
        'normal': localized_text('policy_labels.safety.normal.1'),
        'medium': localized_text('policy_labels.safety.medium.1'),
        'reduced': localized_text('policy_labels.safety.reduced.1'),
    },
    'environment': {
        'normal': localized_text('policy_labels.environment.normal.1'),
        'reduced': localized_text('policy_labels.environment.reduced.1'),
        'restoration': localized_text('policy_labels.environment.restoration.1'),
    },
}


SAFETY_POLICIES = {
    'normal': {'savings': (0, 0), 'score_penalty': 0, 'fire_factor': 1.0, 'morale_penalty': 0, 'grievance': 0.0},
    'medium': {'savings': (60, 20), 'score_penalty': 9, 'fire_factor': 1.3, 'morale_penalty': 5, 'grievance': 1.5},
    'reduced': {'savings': (120, 40), 'score_penalty': 18, 'fire_factor': 1.6, 'morale_penalty': 10, 'grievance': 3.0},
}


SHIFTS = {
    'economy': {'label': localized_text('shifts.economy.label.1'), 'factor': 0.75, 'wage': 100},
    'normal': {'label': 'Normal', 'factor': 1.0, 'wage': 140},
    'intensive': {'label': localized_text('shifts.intensive.label.1'), 'factor': 1.35, 'wage': 225},
}


INSPECTION_COST = 2000


TRIAL_CREW_LARGE_LENGTH = 18.0


TRIAL_CREW_ROLE_LIMIT = 6
