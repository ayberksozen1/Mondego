"""Management definitions used by the shipyard simulation."""

from yard_sim.resources import localized_text

ADMIN_QUALITY_BONUS = 4.0


ADMIN_ERROR_FACTOR = 0.72


LAWYER_CONCESSION_REDUCTION = 0.35


LAWYER_ACCIDENT_RECOVERY = 0.25


LAWYER_FINE_REDUCTION = 0.14


LAWYER_CORRECTION_CHANCE = 0.35


LAWYER_CORRECTION_DAYS = 2


IT_EFFICIENCY_BONUS = 0.035


IT_SECURITY_RISK_REDUCTION = 0.30


IT_SECURITY_LOSS_REDUCTION = 0.22

PR_STRIKE_REDUCTION = 0.15
PR_SETTLEMENT_REDUCTION = 0.10
PR_REPUTATION_SHIFTS = 7


LABOR_HEARING_DAYS = 7
# A claim lost at the hearing must be answered within this many days, or the court orders compensation.
LABOR_REMEDY_DAYS = 10


LABOR_CLOSED_HISTORY = 32


LABOR_INJURY_PROFILES = {
    'minor': dict(filing=0.22, defense=0.64, compensation=800, wage_shifts=8),
    'moderate': dict(filing=0.43, defense=0.53, compensation=1600, wage_shifts=16),
    'serious': dict(filing=0.67, defense=0.39, compensation=3200, wage_shifts=32),
}


LABOR_INJURY_POLICY = {'normal': (0.0, 0.0), 'medium': (0.07, -0.065), 'reduced': (0.15, -0.135)}


LABOR_ADMIN_EQUIVALENTS = {
    'accountant': 'finance_specialist',
    'finance_specialist': 'accountant',
    'logistics': 'purchasing',
    'purchasing': 'logistics',
    'project_manager': 'industrial_engineer',
    'industrial_engineer': 'project_manager',
}


ADMIN_GRADES = {
    'graduate': dict(label=localized_text('admin.grade.graduate'), effect=0.65, salary=0.80),
    'specialist': dict(label=localized_text('admin.grade.specialist'), effect=1.0, salary=1.0),
    'senior': dict(label=localized_text('admin.grade.senior'), effect=1.25, salary=1.22),
    'lead': dict(label=localized_text('admin.grade.lead'), effect=1.5, salary=1.55),
}


ADMIN_LEADER_GRADES = {
    'graduate': localized_text('admin.leader_grade.graduate'),
    'specialist': localized_text('admin.leader_grade.specialist'),
    'senior': localized_text('admin.leader_grade.senior'),
    'lead': localized_text('admin.leader_grade.lead'),
}


LEADERSHIP_MODE_LABELS = {
    'manual': localized_text('leadership.mode.manual'),
    'limited': localized_text('leadership.mode.limited'),
    'full': localized_text('leadership.mode.full'),
}


LEADERSHIP_STRATEGY_LABELS = {
    'profit': localized_text('leadership.strategy.profit'),
    'safety': localized_text('leadership.strategy.safety'),
    'environment': localized_text('leadership.strategy.environment'),
}


LEADERSHIP_PREFIXES = {
    'ceo': localized_text('leadership.prefix.ceo'),
    'operations_manager': localized_text('leadership.prefix.operations_manager'),
}


LEADERSHIP_ACTIONS = {
    'contract': localized_text('leadership.action.contract'),
    'maintenance': localized_text('leadership.action.maintenance'),
    'safety': localized_text('leadership.action.safety'),
    'environment': localized_text('leadership.action.environment'),
    'purchase': localized_text('leadership.action.purchase'),
    'crew': localized_text('leadership.action.crew'),
}


LEADERSHIP_MAINTENANCE_LABELS = {
    'crane': localized_text('leadership.maintenance.crane'),
    'workshop': localized_text('leadership.maintenance.workshop'),
    'site': localized_text('leadership.maintenance.site'),
}


ADMIN_ROLES = {
    'accountant': dict(label=localized_text('admin.role.accountant'), salary=110, art=('admin_role', 'accountant')),
    'industrial_engineer': dict(
        label=localized_text('admin.role.industrial'), salary=150, art=('admin_role', 'industrial_engineer')
    ),
    'marketing': dict(label=localized_text('admin.role.marketing'), salary=120, art=('admin_role', 'marketing')),
    'public_relations': dict(
        label=localized_text('admin.role.public_relations'),
        salary=120,
        art=('admin_role', 'public_relations'),
        search_terms='PR communications press community',
    ),
    'purchasing': dict(label=localized_text('admin.role.purchasing'), salary=100, art=('admin_role', 'purchasing')),
    'project_manager': dict(
        label=localized_text('admin.role.projects'), salary=145, art=('admin_role', 'project_manager')
    ),
    'hr': dict(label=localized_text('admin.role.hr'), salary=95, art=('admin_role', 'hr')),
    'quality_controller': dict(
        label=localized_text('admin.role.quality'), salary=125, art=('admin_role', 'quality_controller')
    ),
    'operations_manager': dict(
        label=localized_text('admin.role.operations'), salary=175, art=('admin_role', 'operations_manager')
    ),
    'ceo': dict(label=localized_text('admin.role.ceo'), salary=220, art=('admin_role', 'ceo')),
    'finance_specialist': dict(
        label=localized_text('admin.role.finance'), salary=115, art=('admin_role', 'finance_specialist')
    ),
    'insurance_specialist': dict(
        label=localized_text('insurer.role'), salary=108, art=('admin_role', 'insurance_specialist')
    ),
    'logistics': dict(label=localized_text('admin.role.logistics'), salary=110, art=('admin_role', 'logistics')),
    'nurse': dict(label=localized_text('admin.role.nurse'), salary=90, art=('admin_role', 'nurse')),
    'doctor': dict(label=localized_text('admin.role.doctor'), salary=165, art=('admin_role', 'doctor')),
    'psychologist': dict(
        label=localized_text('admin.role.psychologist'), salary=120, art=('admin_role', 'psychologist')
    ),
    'lawyer': dict(label=localized_text('roles.lawyer'), salary=155, art=('admin_role', 'lawyer')),
    'it_specialist': dict(label=localized_text('roles.it_specialist'), salary=135, art=('admin_role', 'it_specialist')),
}


INDUSTRIAL_WORKSHOP_BONUS = 0.08


YARD_DISRUPTIONS = {
    'workshop_tool_failure': dict(
        zone='workshop',
        amount=3,
        cost=1850,
        label=localized_text('risk.tool.title'),
        message=localized_text('risk.tool.event'),
        tip=localized_text('risk.tool.tip'),
    ),
    'site_voltage_dip': dict(
        zone='workshop',
        amount=2,
        cost=1050,
        label=localized_text('risk.power.title'),
        message=localized_text('risk.power.event'),
        tip=localized_text('risk.power.tip'),
    ),
    'dock_washwater_leak': dict(
        zone='berths',
        amount=10,
        cost=1350,
        label=localized_text('risk.water.title'),
        message=localized_text('risk.water.event'),
        tip=localized_text('risk.water.tip'),
    ),
    'workshop_dust_release': dict(
        zone='workshop',
        amount=12,
        cost=950,
        label=localized_text('risk.dust.title'),
        message=localized_text('risk.dust.event'),
        tip=localized_text('risk.dust.tip'),
    ),
}
