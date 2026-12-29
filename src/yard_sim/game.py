"""Shipyard state and daily shift orchestration."""

import random

from yard_sim.catalogs.campaign import (
    CAMPAIGN_OFFER_TYPES,
    DEVELOPER_CASH_RESERVE,
    DEVELOPER_MODE_ENABLED,
    DIFFICULTY_LEVELS,
    OPENING_OFFER_TYPES,
    RULESETS,
    STARTER_DEADLINE_ALLOWANCE,
    STARTER_QUOTE_FLOORS,
    TIMED_RULES,
)
from yard_sim.catalogs.facilities import (
    BUILDINGS,
    FLAGSHIP_RESEARCH_LEVEL,
    MEGA_YARD,
    UPGRADES,
    YARD_CAPACITY_TIERS,
)
from yard_sim.catalogs.management import ADMIN_ROLES
from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.policies import POLICY_TOTAL_FIELDS
from yard_sim.catalogs.quality import AIR_TRAFFIC_LOAD, CHARGING_AIR_LIMIT
from yard_sim.catalogs.safety import (
    CAMPAIGN_SAFETY_BASELINE,
    NON_CAMPAIGN_SAFETY_BASELINE,
    START_AIR_POLLUTION,
    START_WATER_POLLUTION,
)
from yard_sim.catalogs.scheduling import _planning_counters
from yard_sim.catalogs.trades import REQUIRED_TRIAL_CREW_ROLES, ZONE_NAMES
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.catalogs.workshops import PROJECT_SPECIALIST_ROLES
from yard_sim.presentation.labels import display_weather, format_euros
from yard_sim.resources import localized_text
from yard_sim.simulation.compliance import EnvironmentalCompliance
from yard_sim.simulation.contracts import ContractOperations
from yard_sim.simulation.engineering import NavalEngineering
from yard_sim.simulation.finance import FinanceOperations
from yard_sim.simulation.hull_inspection import HullInspection
from yard_sim.simulation.procurement import Procurement
from yard_sim.simulation.quality import EnvironmentalQuality
from yard_sim.simulation.sustainability import Sustainability
from yard_sim.simulation.workshops import WorkshopOperations
from yard_sim.simulation.yard.assistant import YardAssistantOperations
from yard_sim.simulation.yard.capacity import CapacityOperations
from yard_sim.simulation.yard.contract_sales import ContractSalesOperations
from yard_sim.simulation.yard.crane_schedule import CraneScheduleOperations
from yard_sim.simulation.yard.delivery_forecast import DeliveryForecastOperations
from yard_sim.simulation.yard.dry_dock import DryDockOperations
from yard_sim.simulation.yard.facilities import FacilitiesOperations
from yard_sim.simulation.yard.first_delivery import FirstDeliveryOperations
from yard_sim.simulation.yard.handover import HandoverOperations
from yard_sim.simulation.yard.labor_relations import LaborRelationsOperations
from yard_sim.simulation.yard.maintenance import MaintenanceOperations
from yard_sim.simulation.yard.management import ManagementOperations
from yard_sim.simulation.yard.offer_forecast import OfferForecastOperations
from yard_sim.simulation.yard.operational_risk import OperationalRiskOperations
from yard_sim.simulation.yard.paint_contracts import PaintContractsOperations
from yard_sim.simulation.yard.project_decisions import ProjectDecisionsOperations
from yard_sim.simulation.yard.project_planning import ProjectPlanningOperations
from yard_sim.simulation.yard.quality_calendar import QualityCalendarOperations
from yard_sim.simulation.yard.refit_movement import RefitMovementOperations
from yard_sim.simulation.yard.reports import ReportsOperations
from yard_sim.simulation.yard.research import ResearchOperations
from yard_sim.simulation.yard.sea_conditions import SeaConditionsOperations
from yard_sim.simulation.yard.session import SessionOperations
from yard_sim.simulation.yard.shift_events import ShiftEventOperations
from yard_sim.simulation.yard.shift_opening import ShiftOpeningOperations
from yard_sim.simulation.yard.shift_planner import ShiftPlannerOperations
from yard_sim.simulation.yard.waste_services import WasteServicesOperations
from yard_sim.simulation.yard.workforce import WorkforceOperations
from yard_sim.simulation.yard.workshop_schedule import WorkshopScheduleOperations
from yard_sim.simulation.yard.yard_calendar import YardCalendarOperations
from yard_sim.simulation.yard.yard_economy import YardEconomyOperations
from yard_sim.storage.game_state import PersistenceOperations
from yard_sim.weather import OPENING_WEATHER, WEATHER_FACTORS


class Game(
    YardAssistantOperations,
    SessionOperations,
    SeaConditionsOperations,
    WasteServicesOperations,
    ContractSalesOperations,
    WorkforceOperations,
    ManagementOperations,
    LaborRelationsOperations,
    QualityCalendarOperations,
    WorkshopScheduleOperations,
    PaintContractsOperations,
    MaintenanceOperations,
    YardEconomyOperations,
    RefitMovementOperations,
    CapacityOperations,
    ResearchOperations,
    DryDockOperations,
    CraneScheduleOperations,
    OfferForecastOperations,
    HandoverOperations,
    FacilitiesOperations,
    ReportsOperations,
    PersistenceOperations,
    ProjectPlanningOperations,
    YardCalendarOperations,
    DeliveryForecastOperations,
    ProjectDecisionsOperations,
    FirstDeliveryOperations,
    ShiftEventOperations,
    ShiftOpeningOperations,
    ShiftPlannerOperations,
    OperationalRiskOperations,
    NavalEngineering,
    Sustainability,
    EnvironmentalCompliance,
    Procurement,
    ContractOperations,
    WorkshopOperations,
    EnvironmentalQuality,
    HullInspection,
    FinanceOperations,
):
    """One shipyard campaign: its whole state and every rule of the simulation.

    The rules come from the mixin classes of `yard_sim.simulation`, one per area of the yard.
    `advance_day` runs one shift. `to_dict` and `from_dict` convert a campaign to and from its
    save format. Random draws come from streams keyed by the seed, the day and their purpose,
    so a campaign replayed with the same seed and decisions gives the same results.
    """

    LABOR_DISPUTES_ENABLED = True
    VERSION = 27
    MAX_SAVE_BYTES = 64 * 1024 * 1024
    first_delivery_guide_paused = False
    growth_goal = None
    facility_orders = None
    TRIAL_CREW_ENABLED = True
    HIGH_SAFETY_RISK_SLOPE = 0.02
    STORMS_ENABLED = True
    SEASONAL_WEATHER_ENABLED = True
    CYBER_INCIDENTS_ENABLED = True
    ACCEPTANCE_TRIALS_ENABLED = True
    PLANNING_RATE = 4.0
    TRACK_WORK_DAYS = True
    PRODUCTION_VARIANCE_ENABLED = True
    ADVANCED_ENGINEERING = True
    HOURLY_WORKSHOPS = True
    PAINT_OUTSOURCING_ENABLED = True
    TIDE_SCHEDULING_ENABLED = True
    TRACK_MEDICAL_RECOVERY = True
    CRANE_REPAIRS_ENABLED = True
    SIGNED_PROJECTIONS = True
    TRACK_FACILITY_MAINTENANCE = True
    BREAKWATERS_ENABLED = True
    WASTE_TANKER_ENABLED = True
    waste_tanker_order = None
    harbour_breakwater = None
    TRACK_YARD_DISRUPTIONS = True
    QUALITY_CALENDAR_ENABLED = True
    CONGESTION_CREDIT = 2.0
    slipways = 2
    MEGA_YARD_ENABLED = True
    GROWTH_GATES_ENABLED = True
    REFIT_TRAFFIC_ENABLED = True
    RESEARCH_PROGRAM_ENABLED = True
    PROJECT_SPECIALTIES_ENABLED = True
    research_program = None
    ELECTRIC_DELIVERY_BONUS_ENABLED = True
    WASTE_STATION_ENABLED = True
    waste_station = None
    CHARGING_STATION_ENABLED = True
    ECONOMY_ENABLED = True
    # A signed new build spends a share of its quoted period in design and procurement before it takes a berth.
    DESIGN_PHASE_ENABLED = True
    design_queue = ()
    mega_dry_dock = None
    lighthouse_style = 0
    # The rules the yard runs under (catalogs/campaign.py, RULESETS); stored only when it is not the game's.
    ruleset = 'game'

    def __init__(self, seed=42, *, campaign=True, difficulty='normal', ruleset='game'):
        if not isinstance(difficulty, str) or difficulty not in DIFFICULTY_LEVELS:
            raise ValueError(localized_text('difficulty.invalid'))
        if not isinstance(ruleset, str) or ruleset not in RULESETS:
            raise ValueError(localized_text('ruleset.invalid'))
        if ruleset != 'game':
            self.ruleset = ruleset
        if not campaign and difficulty != 'normal':
            raise ValueError(localized_text('difficulty.invalid'))
        opening = DIFFICULTY_LEVELS[difficulty]
        if difficulty != 'normal':
            self.difficulty_level = difficulty
        self.seed, self.serial, self.next_id = int(seed), 0, 1
        self.admin_staff = dict.fromkeys(ADMIN_ROLES, False)
        self.labor_disputes = self._new_labor_disputes()
        self.trial_crew = dict.fromkeys(REQUIRED_TRIAL_CREW_ROLES, 0)
        self.admin_grades = {}
        self.management_delegation = self._new_admin_delegation()
        self.ceo_confirmation = True
        self.health_program_shifts = 0
        self.public_relations_shifts = 0
        self.bank_deposit = self._new_bank_deposit()
        self.loan_schedule = self._new_loan_schedule()
        self.__dict__.update(self._leadership_defaults())
        self.day, self.cash, self.reputation = 1, opening['cash'], 55
        self.lighthouse_style = 0
        if self.ECONOMY_ENABLED:
            self.economy_since = self.day
        self.workers, self.bays, self.debt = 8, 2, 0.0
        self.shift = 'normal'
        self._init_sustainability()
        self._init_protection()
        if self.WASTE_STATION_ENABLED:
            self.waste_station = self._new_waste_station()
        self.buildings = dict.fromkeys(BUILDINGS, 0)
        self.support_buildings = self._new_support_buildings(default_social=True)
        if self.CHARGING_STATION_ENABLED:
            self.charging_station = None
        self.safety = self.environment = 'normal'
        self.pollution = START_WATER_POLLUTION
        self.policy_totals = dict.fromkeys(POLICY_TOTAL_FIELDS, 0)
        self.inventory = dict.fromkeys(RESOURCE_INFO, 0)
        self.inventory.update(
            aluminium=2200,
            composite=300,
            engine_medium=1,
            battery=40,
            electronics=2,
            fittings=7,
            steel=950,
            wood=520,
            coatings=30,
        )
        self.offers, self.jobs, self.shipments, self.completed = [], [], [], []
        if self.DESIGN_PHASE_ENABLED:
            self.design_queue = []
        self.last_refit_offer_day = 0
        self.specialists = self._split_staff(self.workers)
        self.shift_recap = None
        self.priority_id, self.crane_reservation = 0, None
        self.crane_shift_priority = None
        self.scheduling_policy = 'manual'
        self.planning_totals = _planning_counters()
        self.yard_events, self.safety_ledger = [], []
        self.event_serial = 0
        self.dock_pollution = [self.pollution] * 4
        self.fatigue = 8.0
        self.maintenance = opening['maintenance'] if campaign else 92.0
        self.facility_maintenance = self._new_facility_maintenance(self.maintenance)
        self.safety_baseline = CAMPAIGN_SAFETY_BASELINE if campaign else NON_CAMPAIGN_SAFETY_BASELINE
        self.service_day, self.current = 0, self._opening_tidal_current()
        self.maintenance_plan = None
        self.planned_maintenance_day = self.maintenance_delay_days = 0
        self.zones = dict.fromkeys(ZONE_NAMES, self.pollution)
        self.stock_value = {k: v * RESOURCE_INFO[k]['base_price'] for k, v in self.inventory.items()}
        self.upgrades = dict.fromkeys(UPGRADES, 0)
        self.yard_capacity_levels = dict.fromkeys(YARD_CAPACITY_TIERS, 0)
        self.log, self.history = [], []
        self.stats = {'delivered': 0, 'revenue': 0.0, 'expenses': 0.0, 'late': 0}
        self.bankrupt = False
        self.weather, self.weather_factor = OPENING_WEATHER, WEATHER_FACTORS[OPENING_WEATHER]
        self._income, self._expense = 0.0, 0.0
        self._init_supply()
        self._init_quality_environment()
        self.air_pollution = START_AIR_POLLUTION
        self._init_workshops()
        if campaign and self.PROJECT_SPECIALTIES_ENABLED:
            self.project_specialists = dict.fromkeys(PROJECT_SPECIALIST_ROLES, 0)
            self.project_specialists['mechanical'] = 1
        self._init_commercial()
        for kind in OPENING_OFFER_TYPES:
            self._new_offer(kind, introductory=kind == 'service')
        if campaign:
            for kind in CAMPAIGN_OFFER_TYPES:
                self._new_offer(kind)
        self._log(localized_text('game.init.log.1'))
        self.history.append({'day': 1, 'cash': self.cash, 'income': 0.0, 'expense': 0.0})
        self.weekly_measurements = [self._weekly_measurement()]

    timed_session = None
    developer_mode = False

    @classmethod
    def new_free_game(cls, difficulty='normal', seed=42, mode='free', objective=None, ruleset='game'):
        """Start a campaign at a difficulty, from a seed, in free, timed or developer mode, under a ruleset."""
        if not (
            (mode == 'free' and objective is None)
            or (DEVELOPER_MODE_ENABLED and mode == 'developer' and objective is None)
            or (mode == 'timed' and objective in ('flagship', 'dual_flagship', 'cash'))
        ):
            raise ValueError(localized_text('mode.invalid'))
        game = cls(seed, difficulty=difficulty, ruleset=ruleset)
        if mode == 'developer':
            game.developer_mode = True
            game.cash = DEVELOPER_CASH_RESERVE
            game.history[0]['cash'] = game.cash
        starter_slack = STARTER_DEADLINE_ALLOWANCE + DIFFICULTY_LEVELS[difficulty]['due_delta']
        for kind, minimum_price in STARTER_QUOTE_FLOORS.items():
            if game._new_offer(kind):
                quote = game.offers[-1]
                quote['due'] = max(quote['due'], game.day + BOAT_TYPES[kind]['duration'] + starter_slack)
                quote['price'] = max(quote['price'], minimum_price)
        if mode == 'timed':
            rules = TIMED_RULES[game.difficulty]
            money_goal = objective == 'cash'
            game.timed_session = dict(
                objective=objective,
                deadline=rules['cash_deadline' if money_goal else 'deadline'],
                target=rules['cash'] if money_goal else None,
                state='playing',
                finished_day=None,
                reason=None,
            )
        return game

    def set_lighthouse_style(self, level):
        """Select a cosmetic tower finish without changing campaign resources."""
        if type(level) is not int or not 0 <= level <= 3:
            return False, localized_text('lighthouse.invalid')
        self.lighthouse_style = level
        return True, localized_text('lighthouse.restored' if level == 0 else 'lighthouse.applied')

    def _rng(self):
        self.serial += 1
        return random.Random(self.seed + self.serial * 104729)

    waterspout_state = None

    def _id(self):
        result = self.next_id
        self.next_id += 1
        return result

    def _log(self, text):
        self.log.append({'day': self.day, 'text': text})
        self.log = self.log[-120:]

    # Daily observations store matched simulations with and without the project.
    # They are evidence for a projection, not cash credited to the campaign.
    RESEARCH_ESTIMATE_DAYS = 30
    RESEARCH_ESTIMATE_MIN_DAYS = 7
    RESEARCH_ESTIMATE_FIELDS = {
        'energy_management': ('energy_kwh', 'kwh', 'energy_eur'),
        'water_reuse': ('water_m3', 'm3', 'water_eur'),
        'waste_prevention': ('waste_kg', 'kg', None),
        'advanced_recycling': ('recycling_kg', 'kg', None),
    }

    def advance_day(self, forcing=None):
        """Advance one day. A paired experiment can supply external conditions.

        The numbered steps follow docs/ARCHITECTURE.md, section "One shift".
        """
        # 1. Checks.
        if self.timed_session and self.check_mode_outcome(time_up=True):
            return False, localized_text('mode.finished')
        if not self._check_open():
            return False, localized_text('game.advance_day.2')
        forcing = self._checked_shift_forcing(forcing)
        # 2. The assistant's bookings: routine bookings count as the player's clicks would.
        assistant_actions = self._run_yard_assistant(closing=False)
        protest_was_active = self.protest_active
        projecting = getattr(self, 'PROJECTING_DELIVERY', False)
        regular_shift = self._begin_work_shift(predictive=projecting)
        shift_notes = [] if self.TRACK_WORK_DAYS and not projecting else None
        meter_research = self.RESEARCH_PROGRAM_ENABLED and not projecting
        waste_before = self._research_waste_baseline() if meter_research else (0.0, 0.0)
        research = self.support_buildings['research']
        flagship_unlocked = (
            self.GROWTH_GATES_ENABLED
            and research['level'] == FLAGSHIP_RESEARCH_LEVEL - 1
            and research['ready_day'] == self.day
        )
        # 3. Opening the shift: weather, tide, events and automatic crews.
        rng, industrial_stop = self._open_work_shift(forcing, shift_notes=shift_notes, predictive=projecting)
        automatic_projects, had_crew_plan = self._staff_work_shift(industrial_stop)
        if industrial_stop and self.training_in_progress():
            self.safety_training['course_until'] += 1
        # 4. Incident risk.
        effects = self.policy_effects()
        accident_exposure = self.risk_exposure(current_shift=True, include_workers=True, crew_prepared=had_crew_plan)
        risk = self.incident_risk(accident_exposure)
        incident_draw = forcing['incident_draw'] if 'incident_draw' in forcing else rng.random()
        incident = not industrial_stop and incident_draw * 100 < risk
        count = self.workers - self.free_workers()
        stopped = bool(industrial_stop or incident)
        # 5. Costs.
        utilities = self.utility_projection(stopped=stopped)
        research_observation = (
            self._research_utility_observation(utilities, stopped=stopped) if meter_research else None
        )
        self._post_shift_expenses(utilities)
        self.protection_totals['training_days'] += int(self.training_in_progress() and not industrial_stop)
        ledger = self._daily_ledger()
        ledger['risk'], ledger['incident'] = risk, incident
        disruption = self._sample_yard_disruption(forcing) if not stopped else None
        productive_hours = {} if self.TRACK_WORK_DAYS else None
        workshop_log = (self._closed_workshops() if stopped else []) if self.HOURLY_WORKSHOPS else None
        observations = self._duration_observations(stopped) if self.TRACK_WORK_DAYS else ()
        # 6. Production.
        crane_hours = {}
        if industrial_stop:
            crane_candidates = self.crane_queue(current_shift=True)
            on_duty = sum(sum(self.present_crew(job).values()) for job in self.jobs)
            ledger['lost_hours'] = on_duty * self.crane_shift_hours()
            self._log(industrial_stop)
        elif incident:
            crane_candidates = self.crane_queue(current_shift=True)
            self._record_shift_injury(accident_exposure, incident_draw, risk, ledger, effects)
        else:
            crane_candidates, crane_hours = self._work_production_shift(
                forcing=forcing, productive_hours=productive_hours, disruption=disruption, workshop_log=workshop_log
            )
        # 7. Records.
        self._record_duration_day(
            observations,
            crane_hours,
            stopped,
            productive_hours=productive_hours,
            crane_candidates=crane_candidates,
            automatic_projects=automatic_projects,
            workshop_log=workshop_log,
        )
        self._count_planning_day(crane_candidates, crane_hours, crane_operating=not (industrial_stop or incident))
        if self.crane_shift_priority and self.crane_shift_priority['day'] <= self.day:
            self.crane_shift_priority = None
        # 8. Environment: waste, policies, air, protests and inspections.
        ledger['cleanup_cost'] += effects['restoration_cost']
        self._advance_waste_station()
        if research_observation is not None:
            research_observation.update(self._research_waste_observation(*waste_before))
        water_sources = self._apply_policies(effects)
        self._apply_yard_disruption(disruption, ledger, water_sources)
        self._complete_training()
        self._advance_air()
        self._update_protest(protest_was_active)
        stop_reason = self._shift_stop_reason(incident=incident, stopped=stopped)
        self._advance_quality_inspection_shift(stopped)
        self._environment_inspection()
        self.utility_totals['pollution_point_days'] += self.pollution
        # 9. Engineering, research and wear.
        if self._check_open():
            self.advance_engineering(stopped=stopped, shift_notes=shift_notes, stop_reason=stop_reason)
        self._advance_research(stopped=stopped or not self._check_open())
        self._work_shift_wear(
            count, crane_hours, industrial_stop=industrial_stop, incident=incident, workshop_log=workshop_log
        )
        actually_worked = bool(crane_hours) or bool(productive_hours and any(productive_hours.values()))
        self._advance_health_program(worked=actually_worked, incident=incident)
        self._advance_community_outreach()
        # 10. Market, 11. finance and 12. history.
        self._close_market_day(forcing, stopped=stopped, flagship_unlocked=flagship_unlocked)
        self._close_finance_day(forcing, shift_notes, assistant_actions)
        self._record_history_day(shift_notes, research_observation)
        self._record_weekly_day(water_sources)
        # 13. Designs: a new build whose design is finished takes a free berth for the next shift.
        if self.design_queue:
            self._open_designed_projects()
        self._income, self._expense = 0.0, 0.0
        self._restore_regular_shift(regular_shift)
        if self.timed_session:
            self.check_mode_outcome()
        return True, f'Day {self.day} started. Weather · {display_weather(self.weather)}.'

    def _research_waste_baseline(self):
        """Waste generated and recycled before the shift, for the research programme's observation."""
        if not self.WASTE_STATION_ENABLED:
            return 0.0, 0.0
        waste = self.waste_station
        previous = self.history[-1].get('research_observation') if self.history else None
        generated = previous['waste_generated_total'] if previous else waste['generated']
        return generated, waste['recycled']

    def _duration_observations(self, stopped):
        """Each project's state before the shift works, for the record of work durations."""
        return [
            (
                job,
                job['quality_work'],
                self.progress_fraction(job),
                'halt' if stopped else self._day_duration_cause(job),
            )
            for job in self.jobs
        ]

    def _shift_stop_reason(self, *, incident, stopped):
        """Why production stopped, for the engineering step: an incident, a fire, a strike or operations."""
        if incident:
            return 'incident'
        if stopped and self.fire_days_remaining():
            return 'fire'
        if stopped and self.strike:
            return 'strike'
        return 'operations'

    def _close_market_day(self, forcing, *, stopped, flagship_unlocked):
        """Market step of the shift: expired offers, contract obligations and the new offers."""
        expired = sum(o['expires'] < self.day for o in self.offers)
        self.offers = [o for o in self.offers if o['expires'] >= self.day]
        self._keep_offer_lead_times()
        if expired:
            self._log('1 offer expired.' if expired == 1 else f'{expired} offers expired.')
        if self._check_open():
            self._advance_refit_surveys(stopped=stopped)
        self._advance_change_orders()
        self._process_delivery_warranty()
        self._process_marine_claims()
        self._issue_naval_security_certificate()
        market_open = self._check_open() and not forcing.get('market_closed')
        if market_open:
            self._market_day()
        self._advance_mega_dry_dock(market_open=market_open, flagship_unlocked=flagship_unlocked)

    def _close_finance_day(self, forcing, shift_notes, assistant_actions):
        """Finance step of the shift: outside support, labor disputes, loans, the assistant and bankruptcy."""
        # Experiments may inject outside funding. During a campaign, the player
        # applies for support under each program's eligibility rules.
        if self._check_open() and self.day % 11 == 0 and forcing.get('subsidy', 0):
            self._money(forcing['subsidy'])
            self._log(f'Received {format_euros(forcing["subsidy"])} in exceptional support.')
        self._advance_labor_disputes()
        installment_paid, installment_overdue = self._advance_loan_installments()
        if shift_notes is not None:
            if installment_paid:
                shift_notes.append(dict(kind='loan_paid', amount=installment_paid))
            if installment_overdue:
                shift_notes.append(dict(kind='loan_overdue', amount=installment_overdue))
        self._advance_leadership()
        self._advance_yard_assistant(assistant_actions)
        if self.cash < -50000:
            self.bankrupt = True
            self._log(localized_text('game.advance_day.log.1'))

    def _record_history_day(self, shift_notes, research_observation):
        """Add the day's cash, income and expenses to the history; keep research observations for a window."""
        history_row = dict(
            day=self.day, cash=round(self.cash, 2), income=round(self._income, 2), expense=round(self._expense, 2)
        )
        if shift_notes is not None:
            history_row['shift_notes'] = shift_notes
        if research_observation is not None:
            history_row['research_observation'] = research_observation
        self.history = [*self.history[-179:], history_row]
        window = self.RESEARCH_ESTIMATE_DAYS
        if len(self.history) > window:
            expired = self.history[-window - 1]
            if 'research_observation' in expired:
                self.history[-window - 1] = {
                    key: value for key, value in expired.items() if key != 'research_observation'
                }

    def _job(self, job_id):
        return next((j for j in self.jobs if j['id'] == job_id), None)

    def _free_position(self, location):
        occupied = self._occupied_positions(location)
        if location == 'drydock':
            capacity = MEGA_YARD['dry_berths'] if self.dry_dock_ready else 0
        else:
            capacity = self.slipways if location == 'slipway' else self.bays
        return next((i for i in range(capacity) if i not in occupied), None)

    def _event(self, kind, job=None, resource='', quantity=0, zone='workshop', detail='', from_bay=-1):
        self.event_serial += 1
        if kind in AIR_TRAFFIC_LOAD:
            self.air_day['traffic'] = round(self.air_day['traffic'] + AIR_TRAFFIC_LOAD[kind], 4)
            if kind in ('truck', 'forklift') and self.charging_station_active:
                avoided = self.air_day['charging_avoided'] + AIR_TRAFFIC_LOAD[kind]
                self.air_day['charging_avoided'] = min(CHARGING_AIR_LIMIT, round(avoided, 4))
        self.yard_events.append(
            {
                'id': self.event_serial,
                'day': self.day,
                'kind': kind,
                'job_id': job['id'] if job else 0,
                'bay': job['bay'] if job else -1,
                'from_bay': from_bay,
                'location': job['location'] if job else 'yard',
                'resource': resource,
                'quantity': quantity,
                'zone': zone,
                'detail': detail,
            }
        )
        self.yard_events = self.yard_events[-180:]
