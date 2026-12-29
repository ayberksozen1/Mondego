"""Top-level campaign fields of the save format."""

from yard_sim.catalogs.workshops import WORKSHOP_STATE_FIELDS

REQUIRED_FIELDS = frozenset(
    {
        # Campaign clock, identity, weather and history.
        'seed',
        'serial',
        'next_id',
        'day',
        'weather',
        'weather_factor',
        'current',
        'log',
        'history',
        'weekly_measurements',
        'stats',
        'bankrupt',
        # Finance and contracts. The two private counters include transactions since day close.
        'cash',
        'debt',
        '_income',
        '_expense',
        'bank_deposit',
        'loan_rate',
        'loan_schedule',
        'claimed_grants',
        'reputation',
        'offers',
        'jobs',
        'completed',
        'customer_book',
        'last_refit_offer_day',
        'marine_claims',
        # Workforce and management.
        'workers',
        'specialists',
        'career_staff',
        'engineers',
        'trial_crew',
        'auto_crew_enabled',
        'admin_staff',
        'admin_grades',
        'management_delegation',
        'ceo_confirmation',
        'ceo_strategy',
        'leadership_modes',
        'leadership_budget',
        'salary_policy',
        'morale',
        'discontent',
        'strike',
        'strike_since',
        'labour_cooldown_until',
        'workers_union',
        'labor_disputes',
        'health_program_shifts',
        'public_relations_shifts',
        *WORKSHOP_STATE_FIELDS,
        # Facilities, shift planning and purchasing.
        'bays',
        'buildings',
        'support_buildings',
        'upgrades',
        'yard_capacity_levels',
        'shift',
        'shift_recap',
        'priority_id',
        'crane_reservation',
        'crane_shift_priority',
        'scheduling_policy',
        'planning_totals',
        'yard_events',
        'event_serial',
        'fatigue',
        'maintenance',
        'facility_maintenance',
        'maintenance_plan',
        'service_day',
        'planned_maintenance_day',
        'maintenance_delay_days',
        'supplier',
        'shipments',
        'inventory',
        'stock_value',
        'stock_quality',
        'stock_thresholds',
        'supply_automation',
        'supply_receipts',
        'supplier_order_history',
        'supply_totals',
        # Safety, environment, utilities and protection.
        'safety',
        'safety_baseline',
        'safety_expert',
        'safety_training',
        'safety_ledger',
        'environment',
        'zones',
        'pollution',
        'dock_pollution',
        'policy_totals',
        'fire',
        'green',
        'air_pollution',
        'air_filter_installed',
        'air_filter',
        'air_day',
        'air_totals',
        'utility_totals',
        'utility_day',
        'utility_billing_since',
        'industrial_log',
        'inspection',
        'guard_count',
        'cameras',
        'last_theft_day',
        'protection_events',
        'protection_totals',
    }
)

# These are required only in game configurations that initialize the corresponding system.
FEATURE_FIELDS = {
    'economy_since': 'ECONOMY_ENABLED',
    'charging_station': 'CHARGING_STATION_ENABLED',
    'waste_station': 'WASTE_STATION_ENABLED',
    'design_queue': 'DESIGN_PHASE_ENABLED',
}

# An absent optional field can mean a facility was never built or a booking has expired.
OPTIONAL_FIELDS = frozenset(
    {
        'difficulty_level',
        'ruleset',
        'timed_session',
        'developer_mode',
        'first_delivery_guide_paused',
        'growth_goal',
        'yard_focus',
        'yard_performance_days',
        'project_specialists',
        'naval_security',
        'scheduled_shift',
        'next_shift_crew',
        'crane_repairs',
        'supply_agreements',
        'facility_orders',
        'mega_dry_dock',
        'cutting_recovery',
        'harbour_breakwater',
        'research_program',
        'waste_tanker_order',
        'waterspout_state',
        'lighthouse_style',
        'planting_days',
        'yard_assistant',
    }
)

CAMPAIGN_FIELDS = REQUIRED_FIELDS.union(OPTIONAL_FIELDS, FEATURE_FIELDS)


def campaign_fields(attributes):
    """Select stored instance values in their original order, including explicit nulls."""
    return {name: value for name, value in attributes.items() if name in CAMPAIGN_FIELDS}


def has_save_fields(data, game_class):
    """Check that the data has exactly the fields of the save format before restoring any of them."""
    required = (
        REQUIRED_FIELDS
        | {'version'}
        | {name for name, feature in FEATURE_FIELDS.items() if getattr(game_class, feature)}
    )
    return data.keys() - OPTIONAL_FIELDS == required
