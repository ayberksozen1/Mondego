"""Module-level names of the launcher (`mondego.Game` and so on), resolved from the owning
modules on first use. Scripts and tests load a source tree or a single-file build through them."""

from importlib import import_module as _import_module

# Source modules and the names they supply under their original spelling.
_EXPORT_GROUPS = {
    '.analysis.crane_practice': 'CranePractice _crane_practice_yard',
    '.analysis.experiments': (
        'ExperimentalYard _EXPERIMENT_METRICS _EnglishArgumentParser _EnglishHelpFormatter '
        '_assign_experiment_crew _experiment_inputs _experiment_random_stream '
        '_process_experiment_acceptance _read_scenario _simulate_experiment_case '
        '_summarize_experiment _write_experiment_csv _write_experiment_json default_scenario '
        'experiment_cli run_experiment'
    ),
    '.analysis.validation': (
        '_FIELD_OBSERVATION_COLUMNS _PORTFOLIO_COLUMNS _order_identity _read_field_table '
        '_write_field_table compare_field_data field_validation_cli'
    ),
    '.application': 'ShipyardApp',
    '.audio': 'YardAudio _HARBOR_AUDIO_OGG',
    '.catalogs.banking': 'LOAN_MONTH_DAYS LOAN_TERMS',
    '.catalogs.calibration': (
        'DESIGN_SHARE NAVAL_TIME_FACTOR PRELAUNCH_WORK_SHARE RESEARCH_TIME_SCALE calibrate_new_builds design_days'
    ),
    '.catalogs.campaign': (
        'CAMPAIGN_OFFER_TYPES DEVELOPER_CASH_RESERVE DEVELOPER_MODE_ENABLED DIFFICULTY_LEVELS '
        'FREE_GAME_OFFER_TYPES MAX_OPEN_OFFERS MAX_SERIES_ORDER OPENING_OFFER_TYPES '
        'STARTER_DEADLINE_ALLOWANCE STARTER_QUOTE_FLOORS TIMED_RULES'
    ),
    '.catalogs.contracts': (
        'ACCOUNTANT_ADVANCE_DAYS CASH_PROJECTION_DAYS FINANCE_RATE_DISCOUNT '
        'INSURANCE_ADVISOR_DISCOUNT INSURANCE_TERM_FIELDS LEISURE_MARKET_TYPES MARINE_CASE_LABELS '
        'MARINE_CLOSED_MESSAGES MARINE_EVALUATION_DAYS MARINE_HEARING_DAYS MARKETING_LEAD_INTERVAL '
        'MARKET_SEASONS MARKET_TENDERS MARKET_YEAR_DAYS NAVAL_DEMAND_RECOVERY_DAYS '
        'OFFER_ADVANCE_DISCOUNT OFFER_ADVANCE_RATE OFFER_EXTENSION_DAYS OFFER_EXTENSION_DISCOUNT '
        'OFFER_HIGH_ADVANCE_RATE OFFER_MODES OFFER_PAYMENT_MODES OFFER_RUSH_DAYS OFFER_RUSH_RATE '
        'PROJECT_INSURANCE_PLANS SUPPLIER_SCENARIO_CASH_DAYS SUPPLIER_SCENARIO_DELAY '
        'TENDER_OPEN_DAYS TERM_DEPOSIT_BASE_RATE TERM_DEPOSIT_CAP TERM_DEPOSIT_DAYS '
        'TERM_DEPOSIT_MIN TERM_DEPOSIT_RESERVE WARRANTY_DAYS YARD_FOCUS'
    ),
    '.catalogs.economy': (
        'ECONOMY_YEAR_DAYS INFLATION_CYCLE_YEARS MATERIAL_MARKET_DAYS _MATERIAL_MARKET_BANDS '
        '_MATERIAL_SLOT _MAX_PAYROLL_LOG _inflation_cycle _market_regime'
    ),
    '.catalogs.engineering': (
        'CIVIL_TRIALS MARINE_BATTERY_PACKS SUPER_YACHT_QUALITY_LABELS '
        'SUPER_YACHT_QUALITY_TARGETS TRIAL_REPORT_LABELS _NAVAL_TRIAL_PROFILES _SERIES_REUSE '
        '_service_trial_profile propulsion_flow superyacht_quality_checks trial_report_label'
    ),
    '.catalogs.facilities': (
        'BUILDINGS CIVIL_SUBMERSIBLES DRYDOCK_RESEARCH_LEVEL FACILITY_CONSTRUCTION_DAYS '
        'FACILITY_CONSTRUCTION_PHASES FLAGSHIP_BUILD_TYPE FLAGSHIP_RESEARCH_LEVEL '
        'LARGE_NAVAL_SERVICE_TYPES MEGA_YARD NAVAL_FLAGSHIP_BUILD_TYPE NAVAL_SUBMARINE_TYPE '
        'RESEARCH_COMPUTER_BOOST RESEARCH_COMPUTER_COST RESEARCH_COMPUTER_LEVEL '
        'RESEARCH_ENGINEER_DAILY_WAGE RESEARCH_ENGINEER_HIRE_COST RESEARCH_STAFF_POWER '
        'RESEARCH_TECHNOLOGIES SUBMARINE_RESEARCH SUBMARINE_RESEARCH_LEVEL SUBMERSIBLES '
        'SUPPORT_BUILDINGS TECHNOLOGY_SCORE_LIMIT UPGRADES YARD_CAPACITY_LABELS YARD_CAPACITY_TIERS '
        'YARD_GROWTH_GOALS _capacity_investment _minimum_yard_capacity _portfolio_capacity'
    ),
    '.catalogs.hull_tests': 'HULL_INSPECTION_DAYS HULL_TESTS',
    '.catalogs.management': (
        'ADMIN_ERROR_FACTOR ADMIN_GRADES ADMIN_LEADER_GRADES ADMIN_QUALITY_BONUS ADMIN_ROLES '
        'INDUSTRIAL_WORKSHOP_BONUS IT_EFFICIENCY_BONUS IT_SECURITY_LOSS_REDUCTION '
        'IT_SECURITY_RISK_REDUCTION LABOR_ADMIN_EQUIVALENTS LABOR_CLOSED_HISTORY LABOR_HEARING_DAYS '
        'LABOR_INJURY_POLICY LABOR_INJURY_PROFILES LAWYER_ACCIDENT_RECOVERY '
        'LAWYER_CONCESSION_REDUCTION LAWYER_CORRECTION_CHANCE LAWYER_CORRECTION_DAYS '
        'LAWYER_FINE_REDUCTION LEADERSHIP_ACTIONS LEADERSHIP_MAINTENANCE_LABELS '
        'LEADERSHIP_MODE_LABELS LEADERSHIP_PREFIXES LEADERSHIP_STRATEGY_LABELS YARD_DISRUPTIONS'
    ),
    '.catalogs.materials': (
        'CRANE_SPARE ENGINE_FUEL_LABELS ENGINE_MODELS EXPERIMENT_REFERENCE_RESOURCES '
        'GENERATOR_INSTALLATIONS GENERATOR_MODELS RESOURCE_INFO'
    ),
    '.catalogs.performance': (
        'INTERMEDIATE_CHECK_COST INTERMEDIATE_CHECK_LIMIT INTERMEDIATE_REPAIR_COST '
        'PROJECT_DAY_REASONS YARD_PERFORMANCE_DAYS YARD_PERFORMANCE_TITLE YARD_WAIT_LABELS'
    ),
    '.catalogs.policies': (
        'INSPECTION_COST POLICY_LABELS SAFETY_POLICIES SHIFTS TRIAL_CREW_LARGE_LENGTH TRIAL_CREW_ROLE_LIMIT'
    ),
    '.catalogs.quality': (
        'AIR_FILTER_CAPTURE AIR_FILTER_DEMAND AIR_FILTER_OPEX AIR_FILTER_PRICE AIR_TRAFFIC_LOAD '
        'CHARGING_AIR_LIMIT CHARGING_BUILD_DAYS CHARGING_DAILY_KWH CHARGING_STATION_COST '
        'QUALITY_AUDIT_FEE QUALITY_AUDIT_LIMIT QUALITY_AUDIT_REPAIR_COST QUALITY_PHASE_TARGET'
    ),
    '.catalogs.safety': (
        'ACCIDENT_HOURLY_RATES BREAKWATER_LEVELS CAMERA_PRICE CAMPAIGN_INITIAL_MAINTENANCE '
        'CAMPAIGN_SAFETY_BASELINE CORRECTION_DAYS ELECTRIC_DELIVERY_POLLUTION_REDUCTION '
        'ENVIRONMENT_FINES ENVIRONMENT_LIMIT EQUIPMENT_SERVICE_COST EQUIPMENT_SERVICE_RESTORE '
        'EQUIPMENT_WARNING_THRESHOLD EXPERT_DAILY_COST FACILITY_MAINTENANCE FIRE_HOURLY_RATES '
        'GUARD_DAILY_COST MAINTENANCE_PLAN_DAYS NAVAL_SECURITY_REQUIREMENTS NAVAL_SECURITY_SPECS '
        'NON_CAMPAIGN_SAFETY_BASELINE PLANNED_MAINTENANCE_HOURS '
        'PROTEST_THRESHOLD SAFETY_WARNING_THRESHOLD SHIFT_PREVIEW_DAYS START_AIR_POLLUTION '
        'START_WATER_POLLUTION SUPPORT_PROGRAMS TRAINING_PRICE TRAINING_SHIFTS TRAINING_VALIDITY '
        'WATERSPOUT_DAMAGE WATERSPOUT_STORM_CHANCE WEEKLY_ENVIRONMENT_LOADS '
        'WEEKLY_REPORT_WEEKS WEEKLY_SAFETY_FACTORS WORKSHOP_FIRE_MAX_CLOSURE WORKSHOP_SERVICE_HOURS '
        'YARD_CALENDAR_DAYS'
    ),
    '.catalogs.scheduling': ('CRANE_REPAIR_HOURS CRANE_SHIFT_HOURS CRANE_SHIFT_START YARD_CRANES _planning_counters'),
    '.catalogs.suppliers': (
        'CRITICAL_FREIGHT CUTTING_EMPTY CUTTING_RATES CUTTING_RETRIM_RATE '
        'CUTTING_STOCK_VALUE_FACTOR FREIGHT_PRIORITY_DAYS FREIGHT_PRIORITY_MINIMUM '
        'FREIGHT_PRIORITY_RATE LOGISTICS_OVERSIZE_DRIVES LOGISTICS_STANDARD_LOT MATERIAL_ORDER_MAX '
        'OPENING_MATERIAL_QUALITY PURCHASING_BULK_DISCOUNT PURCHASING_BULK_THRESHOLD '
        'STOCK_THRESHOLD_MAX SUPPLIERS SUPPLIER_HISTORY_LIMIT SUPPLIER_TRANSIT_RISK '
        'SUPPLY_AGREEMENT_DAYS SUPPLY_AGREEMENT_LOTS SUPPLY_AGREEMENT_LOT_SIZES '
        'SUPPLY_AGREEMENT_PREMIUM SUPPLY_AUTOMATION_MAX WARRANTY_DISPATCH_DAYS '
        'WARRANTY_DISPATCH_MINIMUM WARRANTY_DISPATCH_RATE'
    ),
    '.catalogs.sustainability': (
        'GREEN_INSTALLATIONS GRID_EMISSIONS_KG_PER_KWH GRID_PRICE SALARY_LEVELS '
        'STRIKE_SATISFACTION_THRESHOLD UNION_BARGAINING_DAYS UNION_BARGAINING_SUPPORT '
        'UNION_MAX_AGREEMENT_DAYS UNION_WARNING_SUPPORT UTILITY_BILL_ITEMS WASTE_ENERGY_ITEMS '
        'WATER_BASE_M3 WATER_PER_WORKER_M3 WATER_PRICE_PER_M3'
    ),
    '.catalogs.trades': (
        'DIVER_REFIT_SPEED_BONUS DIVER_TRIAL_FAULT_REDUCTION INSPECTION_PREMIUM PROCESS '
        'REQUIRED_TRIAL_CREW_ROLES ROLES SCHEDULING_POLICIES STAGE_ROLES TRIAL_CREW_ROLES '
        'ZONE_NAMES'
    ),
    '.catalogs.vessels': (
        'BASE_REFIT_TYPES BOAT_TYPES EXPERIMENT_REFERENCE_BOATS FLOATING_HOMES '
        'MARKET_WEIGHTS MOTORLESS_BOATS NAVAL_CONTRACT_PRICE_PREMIUM REFIT_LABEL '
        'REFIT_OFFER_DELAY REFIT_OFFER_INTERVAL REFIT_PROFILES REFIT_STRUCTURAL_TYPES '
        'REPEAT_CUSTOMER_MIN_SCORE REPEAT_CUSTOMER_ROTATION REPEAT_CUSTOMER_WAIT SAILING_DINGHIES '
        'UNCALIBRATED_NEW_BUILDS VESSEL_SERVICE_INTERVAL _HULL_DIMENSIONS _SERVICE_FLEET _refit_profile '
        '_service_design _stage'
    ),
    '.catalogs.waste': (
        'TANKER_EURO_PER_KG TANKER_LEAD TANKER_MOBILIZATION TANKER_VOLUMES WASTE_FINE_BASE '
        'WASTE_FINE_INTERVAL WASTE_FINE_SURCHARGE WASTE_GRACE_DAYS WASTE_KG_PER_EFFORT '
        'WASTE_MAINTENANCE_KG WASTE_RECYCLING_TIERS WASTE_STATION_TIERS'
    ),
    '.catalogs.workshops': (
        'CAREER_ORDER CAREER_TIERS ENGINEER_DAILY_WAGE ENGINEER_LIMIT ENGINEER_RECRUITMENT_COST '
        'PAINT_CONTRACTORS PROJECT_SPECIALIST_LIMIT PROJECT_SPECIALIST_ROLES SHOP_TYPES '
        'WORKER_DISMISSAL_COST WORKSHOP_STATE_FIELDS YACHT_DESIGN_TEAM_MIN_LENGTH'
    ),
    '.desktop.window': '_mac_visible_screen _window_within_screen',
    '.game': 'Game',
    '.presentation.labels': 'WEATHER_LABELS display_weather format_number lowercase',
    '.presentation.weather': ('SEASON_LABELS SEA_STATE_LABELS SEA_TRIAL_WEATHER_TEXT WEATHER_SEASONS _season_and_date'),
    '.resources': 'ASSET_DIRECTORY TEXT _read_catalog _read_media localized_text',
    '.scene.construction': '_FacilityConstructionScene _yard_ray_box',
    '.scene.fire': '_FireResponseScene',
    '.scene.fleet': 'FleetScene',
    '.scene.geometry': ('_HarborMesh _harbor_color _harbor_cross _harbor_unit_vector _harbor_vector'),
    '.scene.harbor': 'HarborScene',
    '.scene.hull': '_HullConstruction',
    '.scene.lighting': '_STORM_CUE_PERIOD _STORM_LIGHT_TIME _STORM_RUMBLE_DELAY _ShiftLighting',
    '.scene.pier_lighting': 'PierLighting',
    '.scene.project_work': '_ProjectWorkKit _project_visual_phase',
    '.scene.quayside': 'QuayOperations _ForkliftService',
    '.scene.refits': '_RefitTransfers',
    '.scene.sea_trials': '_TrialReplay',
    '.scene.service_yard': '_ServiceYardScene',
    '.scene.settings': 'WINDOW_RESOLUTION',
    '.scene.staff': 'YardStaffScene',
    '.scene.theft': '_TheftScene',
    '.scene.traffic': '_HarborTraffic',
    '.scene.vessel_design': '_NavalArchitecture',
    '.scene.vessel_details': '_NavalAfloatDetails',
    '.scene.vessel_mesh': '_VesselMesh',
    '.scene.wake': '_WaveWake',
    '.scene.waste': '_WasteTankerScene',
    '.scene.water': '_MarineSurface',
    '.scene.worker': '_YardWorker',
    '.simulation.compliance': 'EnvironmentalCompliance',
    '.simulation.contracts': 'ContractOperations',
    '.simulation.engineering': 'NavalEngineering',
    '.simulation.finance': 'FinanceOperations',
    '.simulation.hull_inspection': 'HullInspection _schedule_hull_inspections',
    '.simulation.procurement': 'Procurement',
    '.simulation.quality': 'EnvironmentalQuality',
    '.simulation.sustainability': 'Sustainability',
    '.simulation.workshops': 'WorkshopOperations',
    '.storage.history': 'SaveHistory',
    '.ui.artwork': (
        '_ADMIN_ATLAS_INDEX _ATLAS_ADMIN _ATLAS_CAMPUS _ATLAS_FACILITY '
        '_ATLAS_FINANCE _ATLAS_NAVAL _ATLAS_ROLE _ATLAS_SEA_CREW _ATLAS_TECHNICAL_ROLES '
        '_ATLAS_VESSELS _ATLAS_YARD _CAMPUS_ATLAS_INDEX _CAPACITY_ATLAS '
        '_CAPACITY_ATLAS_INDEX _FACILITY_ATLAS_INDEX _FINANCE_ATLAS_INDEX '
        '_FIRE_STATION_ATLAS _FIRE_STATION_ATLAS_INDEX _GALLERY_ATLASES _GALLERY_REGIONS '
        '_GENERATORS_ATLAS _GENERATORS_ATLAS_INDEX _GREEN_FACILITY_ATLAS_INDEX '
        '_GREEN_INSTALLATIONS_ATLAS _ILLUSTRATION_ATLAS _ILLUSTRATION_ATLAS_REGIONS '
        '_MANAGEMENT_ATLAS _MANAGEMENT_ATLAS_REGIONS _MARINE_MATERIALS_ATLAS '
        '_MARINE_MATERIALS_ATLAS_REGIONS _NAVAL_ATLAS_INDEX _OPERATIONS_ATLAS '
        '_OPERATIONS_ATLAS_REGIONS _OPERATIONS_PANEL_ATLAS _OPERATIONS_PANEL_REGIONS '
        '_PAINTING_WORKSHOP_ATLAS _PAINTING_WORKSHOP_ATLAS_INDEX _PANEL_ART_ATLAS '
        '_PANEL_ART_ATLAS_INDEX _PANELS_THEMES _ROLE_ATLAS_INDEX '
        '_INFRASTRUCTURE_ATLAS _INFRASTRUCTURE_REGIONS _SEA_CREW_ATLAS_INDEX '
        '_STAFF_ATLAS _STAFF_ATLAS_INDEX _SUPPORT_BUILDING_ATLAS _SUPPORT_BUILDING_ATLAS_INDEX '
        '_TECHNICAL_ROLES_ATLAS_INDEX _VESSELS_ATLAS_INDEX _WASTE_ART_ATLAS '
        '_WASTE_ART_ATLAS_INDEX _WORKSHOP_EXPANSION_ATLAS _WORKSHOP_EXPANSION_ATLAS_INDEX '
        '_YARD_ATLAS_INDEX _YARD_THEMES'
    ),
    '.ui.gallery': 'YardGallery',
    '.ui.hud': 'YardHUD',
    '.ui.menus': 'YardMenus',
    '.ui.planning_lab': 'CraneExercise PlanningLab',
    '.ui.portraits': '_mesh_worker_portrait',
    '.ui.sea_trials': 'SeaTrialMenus',
    '.ui.search': 'MenuSearch',
    '.ui.status': '_YardStatusMarkers',
    '.ui.style': (
        'ALERT_ORANGE AQUA_ACCENT BORDER_COLOR CAMERA_RETURN_KEY DARK_NAVY INTERFACE_TEXT_SCALES '
        'MAIN_TEXT_COLOR PANEL_SHADE SECONDARY_TEXT _DIFFICULTY_ATLAS _DIFFICULTY_IMAGE_RECTS '
        '_button_text_width hud_color load_ui_fonts'
    ),
    '.weather': (
        'BASE_WEATHER_FACTORS HARBOUR_WAVE_WEAR MARINE_WIND_WAVES SEASON_ENDS '
        'SEA_TRIAL_MAX_WAVE_HEIGHT SEVERE_WEATHER STORM_DAILY_PROBABILITY '
        'STORM_FORECAST_MISS_PROBABILITY WEATHER_AIR_DISPERSION WEATHER_CLIMATE WEATHER_FACTORS '
        'WEATHER_INCIDENT_FACTORS WEATHER_SEASON_CHOICES WEATHER_STARTER_DAYS WEATHER_YEAR_DAYS '
        'WIND_GENERATION_INDEX WINTER_SNOW_DAILY_PROBABILITY daily_weather forecast_from_weather '
        'sea_trial_hold season_date sheltered_sea wave_wear'
    ),
    'bisect': 'bisect_right',
    'collections': 'Counter deque',
    'datetime': 'datetime timezone',
    'direct.gui.DirectGui': 'DirectButton DirectEntry',
    'direct.showbase.ShowBase': 'ShowBase',
    'functools': 'lru_cache partial',
    'panda3d.core': (
        'AmbientLight AntialiasAttrib BitMask32 CardMaker ClockObject CollisionHandlerQueue '
        'CollisionNode CollisionSegment CollisionTraverser ConfigPageManager DirectionalLight '
        'Filename Fog Geom GeomNode GeomTriangles GeomVertexData GeomVertexFormat GeomVertexWriter '
        'GraphicsWindow LineSegs NodePath OrthographicLens PNMImage Point2 Point3 Shader '
        'StringStream TextNode Texture TransparencyAttrib Vec3 WindowProperties loadPrcFileData'
    ),
    'pathlib': 'Path',
    'queue': 'Empty SimpleQueue',
    'threading': 'Thread',
    'time': 'monotonic',
    'unicodedata': 'combining normalize',
}
_EXPORTS = {name: (module, name) for module, names in _EXPORT_GROUPS.items() for name in names.split()}
# Module objects and imported names exposed under aliases.
_EXPORTS.update(
    {
        'DGG': ('direct.gui.DirectGuiGlobals', None),
        'sea_trials': ('.sea_trials', None),
        '_combined_sea': ('.weather', 'combined_sea'),
        '_marine_wave_sample': ('.weather', 'marine_wave_sample'),
        '_sea_state': ('.weather', 'sea_state'),
        'argparse': ('argparse', None),
        'base64': ('base64', None),
        'copy': ('copy', None),
        'csv': ('csv', None),
        'hashlib': ('hashlib', None),
        'json': ('json', None),
        'math': ('math', None),
        'os': ('os', None),
        'platform': ('platform', None),
        'random': ('random', None),
        'shutil': ('shutil', None),
        'statistics': ('statistics', None),
        'subprocess': ('subprocess', None),
        'sys': ('sys', None),
        'tempfile': ('tempfile', None),
        'textwrap': ('textwrap', None),
        'yard_sim': ('.', None),
    }
)

__all__ = [name for name in sorted(_EXPORTS) if not name.startswith('_')]


def __getattr__(name):
    try:
        module, attribute = _EXPORTS[name]
    except KeyError:
        raise AttributeError(f'module {__name__!r} has no attribute {name!r}') from None
    owner = _import_module(module, __package__)
    value = owner if attribute is None else getattr(owner, attribute)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | _EXPORTS.keys())
