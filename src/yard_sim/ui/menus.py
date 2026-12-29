"""Compose the management screens and route panel navigation."""

from yard_sim.catalogs.banking import LOAN_TERMS
from yard_sim.catalogs.facilities import SUBMARINE_RESEARCH, YARD_GROWTH_GOALS
from yard_sim.catalogs.materials import CRANE_SPARE, ENGINE_MODELS, GENERATOR_MODELS
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.resources import localized_text
from yard_sim.ui import palette as p
from yard_sim.ui.panels.administration import AdministrationMenu
from yard_sim.ui.panels.calendar import CalendarMenu
from yard_sim.ui.panels.capacity import CapacityMenu
from yard_sim.ui.panels.contracts import ContractsMenu
from yard_sim.ui.panels.crew import CrewMenu
from yard_sim.ui.panels.delivery import DeliveryMenu
from yard_sim.ui.panels.environment import EnvironmentMenu
from yard_sim.ui.panels.facilities import FacilitiesMenu
from yard_sim.ui.panels.finance import FinanceMenu
from yard_sim.ui.panels.first_delivery import FirstDeliveryMenu
from yard_sim.ui.panels.help import HelpMenu
from yard_sim.ui.panels.incidents import IncidentsMenu
from yard_sim.ui.panels.inventory import InventoryMenu
from yard_sim.ui.panels.maintenance import MaintenanceMenu
from yard_sim.ui.panels.navigation import NavigationMenu
from yard_sim.ui.panels.operations import OperationsMenu
from yard_sim.ui.panels.performance import PerformanceMenu
from yard_sim.ui.panels.planning import PlanningMenu
from yard_sim.ui.panels.production import ProductionMenu
from yard_sim.ui.panels.project_decisions import ProjectDecisionsMenu
from yard_sim.ui.panels.quality import QualityMenu
from yard_sim.ui.panels.research import ResearchMenu
from yard_sim.ui.panels.settings import SettingsMenu
from yard_sim.ui.panels.suppliers import SuppliersMenu
from yard_sim.ui.panels.today import TodayMenu
from yard_sim.ui.panels.widgets import WidgetsMenu
from yard_sim.ui.sea_trials import SeaTrialMenus


class YardMenus(
    WidgetsMenu,
    NavigationMenu,
    FirstDeliveryMenu,
    TodayMenu,
    PerformanceMenu,
    EnvironmentMenu,
    SettingsMenu,
    ContractsMenu,
    ProductionMenu,
    ProjectDecisionsMenu,
    InventoryMenu,
    DeliveryMenu,
    FinanceMenu,
    SuppliersMenu,
    IncidentsMenu,
    HelpMenu,
    FacilitiesMenu,
    CrewMenu,
    AdministrationMenu,
    ResearchMenu,
    CapacityMenu,
    MaintenanceMenu,
    CalendarMenu,
    OperationsMenu,
    PlanningMenu,
    QualityMenu,
    SeaTrialMenus,
):
    WEATHER_FORECAST_SECTION = 5
    CLIMATE_GUIDE_SECTION = 6
    TIDE_GUIDE_SECTION = 7
    WEATHER_EFFECTS_SECTION = 8
    SHIFT_REVIEW_EVENT_ROWS = 5
    TODAY_ALERT_SECTION = 4
    NEXT_SHIFT_SECTION = 5
    PROJECT_ROSTER_SECTION = 6
    TRIAL_CREW_SECTION = 7
    LABOR_CASE_SECTION = 8
    PROTECTION_STAFF_SECTION = 9
    BOAT_CATALOG_SECTION = 4
    HELP_START_SECTION = 5
    PERSONNEL_HELP_SECTION = 6
    INSURANCE_SECTION = 8
    SUPPLY_AGREEMENTS_SECTION = 6
    INVENTORY_TOOLS_SECTION = 7
    BOAT_CATALOG_ROW = 117
    BOAT_CATALOG = tuple(sorted(BOAT_TYPES, key=lambda key: BOAT_TYPES[key]['length']))
    BOAT_CATALOG_FILTERS = (
        ('all', 44),
        ('electric', 69),
        ('diesel', 58),
        ('gasoline', 75),
        ('unpowered', 76),
        ('sail_auxiliary', 93),
    )
    RESEARCH_CATALOGUE_ROWS = 6
    RESEARCH_CATALOGUE_ROW = 52
    RESEARCH_LEVEL_COLORS = {
        1: ('#D0DBE2', '#3F5669'),
        2: ('#E1D2BB', '#6F5029'),
        3: ('#DED0D9', '#6B425B'),
    }
    PROJECT_SPECIALIST_ART = {
        'mechanical': ('project_specialist', 'mechanical'),
        'industrial_design': ('project_specialist', 'industrial_design'),
        'interior': ('project_specialist', 'interior'),
    }
    CAPACITY_SECTION = 5
    FACILITY_BUILDINGS_SECTION = 7
    NAVAL_SECURITY_SECTION = 8
    GROWTH_SECTION = 9
    CAPACITY_PREVIEW_SECTION = 10
    FACILITY_CONSTRUCTION_SECTION = 11
    LIGHTHOUSE_SECTION = 12
    FACILITY_CONSTRUCTION_ROWS = 6
    FINANCE_SECTIONS = (
        localized_text('menus.finance.section.tab_labels.1'),
        localized_text('menus.finance.section.tab_labels.2'),
        localized_text('menus.finance.section.tab_labels.3'),
        localized_text('menus.finance.section.tab_labels.4'),
        localized_text('menus.finance.section.tab_labels.5'),
        localized_text('menus.finance.section.tab_labels.6'),
        localized_text('menus.finance.section.tab_labels.7'),
        localized_text('menus.finance.section.tab_labels.8'),
    )
    RESEARCH_CARD_EFFECTS = {
        'energy_management': (100, localized_text('tech.effect.energy_management')),
        'water_reuse': (100, localized_text('tech.effect.water_reuse')),
        'preventive_maintenance': (100, localized_text('tech.effect.preventive_maintenance')),
        'quality_methods': (1, localized_text('tech.effect.quality_methods')),
        'waste_prevention': (100, localized_text('tech.effect.waste_prevention')),
        'workflow': (100, localized_text('tech.effect.workflow')),
        'advanced_recycling': (1, localized_text('tech.effect.advanced_recycling')),
        'logistics': (1, localized_text('tech.effect.logistics')),
        'cutting_optimization': (1, localized_text('tech.effect.cutting_optimization')),
        'low_voc_coatings': (100, localized_text('tech.effect.low_voc_coatings')),
        'condition_monitoring': (100, localized_text('tech.effect.condition_monitoring')),
        'ergonomic_workstations': (100, localized_text('research.ergonomics.effect')),
        'closed_loop_rinse': (100, localized_text('research.rinse.effect')),
        'warehouse_traceability': (100, localized_text('research.traceability.effect')),
        'fire_detection': (1, localized_text('research.fire.effect')),
        'digital_trial_checklists': (100, localized_text('research.trials.effect')),
        'flow_analysis': (100, localized_text('research.flow.effect')),
        SUBMARINE_RESEARCH: (1, localized_text('naval.research.effect')),
        'structure_analysis': (100, localized_text('research.structure.effect')),
    }
    MENU_STATE_FIELDS = {
        'operations': (
            'show_crane_shift_details',
            'crane_priority_pick',
            'category_pick',
            'source_position',
            'route_destination',
        ),
        'administration': ('admin_pick', 'admin_grade_pick', 'authority_pick'),
        'outsourcing': ('current_project',),
        'calendar': (
            'calendar_first_day',
            'calendar_day_pick',
            'calendar_page_pick',
            'agenda_filter',
            'calendar_service_day',
            'critical_job',
            'shared_priority_job',
            'marine_plan_job',
        ),
        'today': (
            'today_freight_job',
            'today_freight_shipment',
            'shift_review_day',
            'shift_review_view',
            'next_shift_skip_crew',
            'next_shift_skip_orders',
        ),
        'contracts': (
            'current_offer',
            'show_specs',
            'show_customer_data',
            'offer_comparison_choice',
            'negotiating_offer',
            'market_calendar_open',
            'market_focus_open',
            'offer_specialty_id',
            'offer_readiness_id',
            'offer_readiness_view',
        ),
        'production': (
            'current_project',
            'show_repair_kit',
            'show_report',
            'report_history_offset',
            'show_intermediate_inspection',
            'project_list_open',
            'delivery_board_filter',
            'project_decision_id',
            'delivery_discussion',
            'refit_scope_review',
            'combined_plan_pick',
        ),
        'inventory': (
            'material',
            'show_receipts',
            'shipment_pick',
            'supplier_history_pick',
            'supplier_project_id',
            'stock_threshold_draft',
            'stock_alert_edit',
            'split_order_draft',
            'stock_automation_pick',
            'material_market_open',
            'agreement_material',
            'agreement_size_index',
            'agreement_project_index',
        ),
        'upgrade': ('selected_upgrade',),
        'crew': (
            'staff_job_id',
            'category_pick',
            'engineering_job_id',
            'shift_choice',
            'shift_job',
            'crew_dispatch_open',
            'trial_job_id',
            'trial_role',
            'research_staff_open',
            'project_specialty_open',
            'project_specialty_pick',
            'project_specialty_offer_id',
            'project_roster_home',
            'labor_case_pick',
        ),
        'facilities': (
            'selected_building',
            'selected_berth',
            'selected_upgrade',
            'workshop_pick',
            'green_choice',
            'maintenance_pick',
            'support_choice',
            'show_mega_yard',
            'maintenance_group',
            'capacity_focus',
            'charging_panel_open',
            'research_topic',
            'research_estimate_open',
            'capacity_preview',
            'growth_view',
            'construction_site_pick',
        ),
        'finance': (
            'project_ledger_job_id',
            'show_project_billing',
            'trial_report_job_id',
            'report_history_offset',
            'report_week',
            'risk_page',
            'cash_projection_open',
            'cash_projection_motor',
            'finance_deposit_open',
            'finance_loan_days',
            'finance_loan_schedule_open',
            'insurance_project_id',
        ),
        'journal': (
            'summary_delivery_id',
            'show_delivery_budget',
            'show_delivery_time',
            'vessel_history_id',
            'vessel_history_page',
            'marine_case_pick',
        ),
        'yard-performance': ('yard_report_cause',),
        'planning': ('exercise_return_panel', 'show_crane_task'),
        'help': ('boat_catalog_pick',),
    }
    MENU_PAGES = {
        'today': ('shift_production', 'shift_review_events', 'next_shift'),
        'yard-performance': ('yard_report_projects',),
        'contracts': ('customer_ratings', 'offer_portfolio'),
        'production': ('project_priority',),
        'operations': ('crane_queue', 'crane_shift'),
        'inventory': ('stock_receipts', 'shipments', 'stock_alerts', 'automatic_purchasing'),
        'crew': ('labor_cases', 'labor_placements', 'crew_dispatch'),
        'facilities': ('research_catalogue', 'growth_vessels', 'facility_construction'),
        'impact': ('safety_incidents', 'berth_activity'),
        'finance': ('loan_schedule', 'grants', 'invoices'),
        'journal': ('delivery_records', 'journal', 'marine_claims', 'delivery_budget'),
        'security': ('protection',),
    }
    MENU_SCROLL_OFFSETS = {
        'facilities': ('research_catalogue_first',),
    }
    SUBPAGES = {
        'show_specs',
        'show_customer_data',
        'show_repair_kit',
        'show_report',
        'show_project_billing',
        'trial_report_job_id',
        'summary_delivery_id',
    }
    foreground_color = p.TEXT
    muted_color = p.MUTED
    accent_color = p.ACCENT
    positive_color = p.SUCCESS
    warning_color = p.WARNING
    coral = p.DANGER
    background_color = p.SURFACE
    line_row = p.BORDER
    material_list = {
        'aluminium': (100, 500, 1800, 5000),
        'composite': (50, 250, 900, 3000),
        'steel': (250, 1000, 5000, 12000),
        'wood': (100, 500, 1500, 5000),
        'coatings': (10, 50, 150, 500),
        **dict.fromkeys(ENGINE_MODELS, (1, 2, 5, 10)),
        **dict.fromkeys(GENERATOR_MODELS, (1, 2, 3, 5)),
        'battery': (25, 100, 160, 500),
        'electronics': (1, 3, 10, 25),
        'fittings': (1, 5, 15, 50),
        CRANE_SPARE: (1, 2, 5, 10),
    }

    def __init__(self, hud):
        self.h = hud
        self.section_positions = {}
        self.recent_menus = {}
        self.search_recent = []
        self.show_crane_shift_details = False
        self.crane_priority_pick = None
        self.admin_pick = 'accountant'
        self.admin_grade_pick = None
        self.authority_pick = 'operations_manager'
        self.page_positions = {}
        self.report_week = None
        self.cash_projection_open = False
        self.finance_deposit_open = False
        self.finance_loan_days = LOAN_TERMS[0]
        self.finance_loan_schedule_open = False
        self.cash_projection_motor = None
        self.insurance_project_id = None
        self.calendar_first_day = self.calendar_day_pick = self.calendar_service_day = None
        self.agenda_filter = 'all'
        self.weather_effect = 'clear'
        self.critical_job = None
        self.marine_plan_job = None
        self.shared_priority_job = None
        self._planning_game = self._planning_state = None
        self._planning_previews = {}
        self.next_shift_skip_crew = self.next_shift_skip_orders = ()
        self.calendar_page_pick = 0
        self.maintenance_pick = None
        self.maintenance_group = None
        self.show_mega_yard = False
        self.capacity_focus = None
        self.construction_site_pick = None
        self.capacity_preview = None
        self.growth_view = YARD_GROWTH_GOALS[0]
        self.charging_panel_open = False
        self.shift_choice = self.shift_job = None
        self.crew_dispatch_open = False
        self.trial_job_id = None
        self.trial_role = None
        self.labor_case_pick = None
        self.risk_page = 0
        self.boat_catalog_role = 'all'
        self.boat_catalog_filter = 'all'
        self.boat_catalog_offset = 0
        self.boat_catalog_pick = None
        self.personnel_group = 'all'
        self.personnel_offset = 0
        self.personnel_role = None
        self.research_catalogue_first = 0
        self.current_offer = None
        self.offer_specialty_id = None
        self.offer_readiness_id = None
        self.offer_readiness_view = 'summary'
        self.negotiating_offer = None
        self.offer_schedule_modes = {}
        self.offer_payment_choices = {}
        self.offer_comparison_choice = None
        self.battery_offer = {}
        self.change_quote = None
        self.current_project = None
        self.project_list_open = False
        self.delivery_board_filter = 'all'
        self.project_decision_id = None
        self.combined_plan_pick = None
        self.delivery_discussion = None
        self.refit_scope_review = None
        self.source_position = None
        self.route_destination = None
        self.category_pick = 'hull'
        self.career_preview = 'intern'
        self.logistics_project_id = None
        self.configured_terms = None
        self.guide_return_view = None
        self.guide_history_anchor = None
        self.guide_why_open = False
        self.project_configuration = None
        self.show_repair_kit = False
        self.area_name = 'workshop'
        self.project_ledger_job_id = None
        self.summary_delivery_id = None
        self.vessel_history_id = None
        self.vessel_history_page = 0
        self.marine_case_pick = None
        self.yard_report_cause = None
        self.show_delivery_budget = False
        self.show_delivery_time = False
        self.show_intermediate_inspection = False
        self.report_history_offset = 0
        self.trial_report_job_id = None
        self.show_specs = None
        self.show_report = False

        self.material = 'aluminium'
        self.split_order_draft = None
        self.stock_threshold_draft = None
        self.stock_alert_edit = False
        self.stock_automation_pick = None
        self.material_market_open = False
        self.agreement_material = 'steel'
        self.agreement_size_index = 0
        self.agreement_project_index = 0
        self.order_quantities = {k: order_lots[0] for k, order_lots in self.material_list.items()}
        self.selected_building = 'workshop'
        self.green_choice = 'treatment'
        self.support_choice = 'research'
        self.research_topic = None
        self.today_freight_job = None
        self.today_freight_shipment = None
        self.shift_review_day = None
        self.shift_review_view = 'events'
        self.research_estimate_open = False
        self.selected_berth = 0
        self.selected_upgrade = 'crane'
        self.hiring_batch = 'um'
        self.staff_job_id = None
        self.engineering_job_id = None
        self.research_staff_open = False
        self.project_specialty_open = False
        self.project_specialty_pick = 'mechanical'
        self.project_specialty_offer_id = None
        self.project_roster_home = False
        self.show_project_billing = False
        self.show_receipts = False
        self.shipment_pick = None
        self.supplier_history_pick = None
        self.supplier_project_id = None
        self.show_customer_data = False
        self.market_calendar_open = False
        self.market_focus_open = False
        self.workshop_pick = 'painting'
        self.workshop_project = None
        self.cancellation = None
        self.crane_practice_state = None
        self.crane_operation_view = None
        self.show_crane_task = False
        self.exercise_return_panel = 'planning'

    @property
    def g(self):
        return self.h.game

    GUIDE_PHASES = (
        localized_text('menus.guide_phases.1'),
        localized_text('menus.guide_phases.2'),
        localized_text('menus.guide_phases.3'),
        localized_text('menus.guide_phases.4'),
        localized_text('menus.guide_phases.5'),
        localized_text('menus.guide_phases.6'),
    )
    GUIDE_STEPS = {
        'refit_survey': (localized_text('refit.title'), localized_text('refit.description')),
        'refit_transfer': (localized_text('refit.move_title'), localized_text('tutorial.transfer_tip')),
        'float_out': (localized_text('dry.complete_title'), localized_text('dry.complete_help')),
        'quality_audit': (localized_text('quality.audit.title'), localized_text('tutorial.quality_tip')),
        'intermediate_inspection': (localized_text('guide.interim_wait'), localized_text('guide.interim_wait_desc')),
        'project_specialist': (localized_text('staff.assign_title'), localized_text('staff.guide')),
        'outsource_wait': (localized_text('outsource.wait_title'), localized_text('outsource.watching')),
        'offer': (localized_text('menus.guide_steps.offer.1'), localized_text('menus.guide_steps.offer.2')),
        'market': (localized_text('menus.guide_steps.market.1'), localized_text('menus.guide_steps.market.2')),
        'capacity': (localized_text('menus.guide_steps.capacity.1'), localized_text('menus.guide_steps.capacity.2')),
        'engineer': (localized_text('menus.guide_steps.engineer.1'), localized_text('menus.guide_steps.engineer.2')),
        'auto_crew': (localized_text('guide.auto_crew_title'), localized_text('guide.auto_crew_detail')),
        'auto_specialists': (
            localized_text('project.auto_specialists_title'),
            localized_text('project.auto_specialists_detail'),
        ),
        'drawing': (localized_text('eng.drawing_order'), localized_text('eng.drawing_scope')),
        'drawing_wait': (localized_text('eng.guide_review_wait'), localized_text('eng.guide_review_wait_desc')),
        'design': (localized_text('guide.design_title'), localized_text('guide.design_detail')),
        'trial_crew': (localized_text('trial_ui.heading'), localized_text('trial_ui.guide')),
        'trial': (localized_text('eng.trial_needed'), localized_text('acceptance.guide')),
        'trial_wait': (localized_text('eng.guide_trial_wait'), localized_text('eng.guide_trial_wait_desc')),
        'crew': (localized_text('menus.guide_steps.crew.1'), localized_text('menus.guide_steps.crew.2')),
        'build': (localized_text('menus.guide_steps.build.1'), localized_text('menus.guide_steps.build.2')),
        'canoe_paddle': (localized_text('canoe.guide.paddle'), localized_text('canoe.guide.paddle_note')),
        'canoe_coat': (localized_text('canoe.guide.coat'), localized_text('canoe.guide.coat_note')),
        'materials': (localized_text('menus.guide_steps.materials.1'), localized_text('menus.guide_steps.materials.2')),
        'shipment': (localized_text('menus.guide_steps.shipment.1'), localized_text('menus.guide_steps.shipment.2')),
        'hull_check': (
            localized_text('menus.guide_steps.hull_check.1'),
            localized_text('menus.guide_steps.hull_check.2'),
        ),
        'hull_wait': (localized_text('menus.guide_steps.hull_wait.1'), localized_text('menus.guide_steps.hull_wait.2')),
        'hull_repair': (
            localized_text('menus.guide_steps.hull_repair.1'),
            localized_text('menus.guide_steps.hull_repair.2'),
        ),
        'launch': (localized_text('menus.guide_steps.launch.1'), localized_text('menus.guide_steps.launch.2')),
        'engine': (localized_text('menus.guide_steps.engine.1'), localized_text('menus.guide_steps.engine.2')),
        'crane_wait': (
            localized_text('menus.guide_steps.crane_wait.1'),
            localized_text('menus.guide_steps.crane_wait.2'),
        ),
        'dock': (localized_text('menus.guide_steps.dock.1'), localized_text('menus.guide_steps.dock.2')),
        'outfit': (localized_text('menus.guide_steps.outfit.1'), localized_text('menus.guide_steps.outfit.2')),
        'survey': (localized_text('menus.guide_steps.survey.1'), localized_text('menus.guide_steps.survey.2')),
        'survey_wait': (
            localized_text('menus.guide_steps.survey_wait.1'),
            localized_text('menus.guide_steps.survey_wait.2'),
        ),
        'rework': (localized_text('menus.guide_steps.rework.1'), localized_text('menus.guide_steps.rework.2')),
        'rework_wait': (
            localized_text('menus.guide_steps.rework_wait.1'),
            localized_text('menus.guide_steps.rework_wait.2'),
        ),
        'deliver': (localized_text('menus.guide_steps.deliver.1'), localized_text('menus.guide_steps.deliver.2')),
        'complete': (localized_text('menus.guide_steps.complete.1'), localized_text('menus.guide_steps.complete.2')),
        'fire': (localized_text('menus.guide_steps.fire.1'), localized_text('menus.guide_steps.fire.2')),
        'strike': (localized_text('menus.guide_steps.strike.1'), localized_text('menus.guide_steps.strike.2')),
        'closed': (localized_text('menus.guide_steps.closed.1'), localized_text('menus.guide_steps.closed.2')),
        'regulator': (localized_text('menus.guide_steps.regulator.1'), localized_text('menus.guide_steps.regulator.2')),
    }

    GUIDE_BUTTONS = {
        'offer': localized_text('today.review_contract'),
        'market': localized_text('menus.help.button.4'),
        'capacity': localized_text('tutorial.view_capacity'),
        'engineer': localized_text('tutorial.assign_engineer'),
        'crew': localized_text('tutorial.assign_crew'),
        'materials': localized_text('tutorial.order_materials'),
        'shipment': localized_text('tutorial.track_materials'),
        'drawing': localized_text('eng.drawing_order'),
        'trial_crew': localized_text('trial_ui.open'),
        'project_specialist': localized_text('staff.assign_title'),
        'hull_check': localized_text('tutorial.view_hull'),
        'hull_repair': localized_text('tutorial.view_hull'),
        'launch': localized_text('tutorial.view_launch'),
        'crane_wait': localized_text('guide.crane'),
        'dock': localized_text('guide.berths'),
        'trial': localized_text('tutorial.view_acceptance'),
        'survey': localized_text('tutorial.view_acceptance'),
        'rework': localized_text('guide.test_report'),
        'deliver': localized_text('tutorial.deliver'),
        'complete': localized_text('menus.guide.button.2'),
        'quality_audit': localized_text('quality.stage.button'),
        'refit_survey': localized_text('refit.tab'),
    }
    GUIDE_ADVANCE_STEPS = frozenset(
        (
            'build',
            'canoe_paddle',
            'canoe_coat',
            'outfit',
            'launch',
            'engine',
            'drawing_wait',
            'design',
            'hull_wait',
            'survey_wait',
            'trial_wait',
            'rework_wait',
            'intermediate_inspection',
            'auto_crew',
            'auto_specialists',
        )
    )

    SHIFT_DELAY_REASONS = {
        'tide': 'Low tide · insufficient channel depth',
        'storm': localized_text('shift.reason.storm'),
        'wind': localized_text('shift.reason.wind'),
        'swell': localized_text('marine.delay.swell'),
        'visibility': localized_text('marine.delay.visibility'),
        'fire': localized_text('shift.reason.fire'),
        'strike': localized_text('shift.reason.strike'),
        'incident': localized_text('shift.reason.incident'),
        'operations': localized_text('shift.reason.operations'),
        'engineer': localized_text('shift.reason.engineer'),
        'crew': localized_text('shift.reason.crew'),
    }

    def draw(self, tab):
        pages = {
            'guide': self.first_delivery_guide,
            'outsourcing': self.outsource_panel,
            'waste': self.waste_panel,
            'calendar': self.yard_calendar_panel,
            'today': self.today_overview_panel,
            'contracts': self.contracts_panel,
            'production': self.production_panel,
            'operations': self.operations_panel,
            'inventory': self.inventory_panel,
            'crew': self.crew_panel,
            'administration': self.administration_panel,
            'facilities': self.facilities_panel,
            'impact': self.impact_panel,
            'finance': self.finance_overview,
            'security': self.security_view,
            'planning': self.planning_panel,
            'journal': self.diary_panel,
            'help': self.usage_text,
            'more': self.more_panel,
            'yard-performance': self.yard_performance_panel,
            'audio': self.audio_settings,
            'upgrade': self.upgrade_investment,
        }
        if tab != 'production':
            self.cancellation = None
        if tab in pages:
            pages[tab]()

    OFFER_CAPACITY_LABELS = {
        'dock': localized_text('offer.berth'),
        'slipway': localized_text('offer.slip'),
        'drydock': localized_text('offer.drydock'),
    }

    BUDGET_LABELS = {
        'contract': localized_text('menus.delivery_variance.titles.contract.1'),
        'scope': localized_text('menus.delivery_variance.titles.scope.1'),
        'materials': localized_text('menus.delivery_variance.titles.materials.1'),
        'wages': localized_text('menus.delivery_variance.titles.wages.1'),
        'delay': localized_text('menus.delivery_variance.titles.delay.1'),
        'inspections': localized_text('budget.controls'),
        'retests': localized_text('budget.retests'),
        'acceptance_repairs': localized_text('budget.acceptance_repairs'),
        'other_repairs': localized_text('budget.repairs'),
        'bonuses': localized_text('menus.delivery_variance.titles.bonuses.1'),
        'insurance_premium': localized_text('insurance.premium'),
        'delivery_extension': localized_text('customer.compensation'),
    }

    CAPACITY_ART = {'slipway': 'slipway', 'launch_crane': 'launch-crane', 'dock': 'berth'}

    WORKER_FACILITIES = ('cafe', 'social_housing', 'clinic')
    CAMPUS_FACILITIES = ('canteen', 'parking', 'fire_station', *WORKER_FACILITIES)
