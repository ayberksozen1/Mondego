"""Crane allocation practice on a temporary, independent copy of the yard."""

import copy

from yard_sim.analysis.experiments import _process_experiment_acceptance
from yard_sim.catalogs.facilities import _minimum_yard_capacity
from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.trades import REQUIRED_TRIAL_CREW_ROLES
from yard_sim.catalogs.vessels import REFIT_PROFILES
from yard_sim.game import Game
from yard_sim.resources import localized_text
from yard_sim.simulation.hull_inspection import _schedule_hull_inspections
from yard_sim.weather import SEVERE_WEATHER


def _crane_practice_yard():
    # Both exercises control the inputs outside the crane scheduling decision.
    yard = Game(seed=42)
    yard.STORMS_ENABLED = False
    yard.SEASONAL_WEATHER_ENABLED = False
    yard.ECONOMY_ENABLED = False
    yard.BREAKWATERS_ENABLED = False
    yard.RESEARCH_PROGRAM_ENABLED = False
    yard.WASTE_STATION_ENABLED = False
    yard.__dict__.pop('waste_station', None)
    yard.CHANGE_ORDERS_ENABLED = False
    yard.PRODUCTION_VARIANCE_ENABLED = False
    yard.REFIT_TRAFFIC_ENABLED = False
    yard.PROJECT_SPECIALTIES_ENABLED = False
    yard.__dict__.pop('project_specialists', None)
    yard.ADVANCED_ENGINEERING = False
    yard.WARRANTY_ENABLED = False
    yard.SIGNED_PROJECTIONS = False
    yard.TRACK_YARD_DISRUPTIONS = False
    # The exercises start their hulls on the slipway at once.
    yard.DESIGN_PHASE_ENABLED = False
    yard.__dict__.pop('design_queue', None)
    for role in REQUIRED_TRIAL_CREW_ROLES:
        ok, message = yard.hire_trial_crew(role)
        if not ok:
            raise RuntimeError(message)
    return yard


class CranePractice:
    """Practice a real crane allocation in a temporary, independent yard."""

    CONDITIONS = dict(
        weather_factor=1.0,
        incident_draw=0.999999,
        fire_draw=0.999999,
        strike_draw=0.999999,
        theft_draw=0.999999,
        breakdown_draw=0.999999,
        market_closed=True,
    )
    BOATS = ('fishing_skiff', 'motor_yacht_22')

    def __init__(self):
        yard = _crane_practice_yard()
        yard.offers.clear()
        self._require(yard.upgrade_shop('fabrication'))
        yard._advance_facility_orders(ready_through=yard.day + 6)
        for key in yard.yard_capacity_levels:
            level = _minimum_yard_capacity(self.BOATS[1], key)
            for _ in range(level):
                self._require(yard.buy_yard_capacity(key))
                yard._advance_facility_orders(announce=True, ready_through=yard.day + 6)
        for _ in range(2):
            self._require(yard.hire_engineer())
        for _ in range(6):
            self._require(yard.hire())
        boats = [self._take_offer(yard, kind, workers=crew) for kind, crew in zip(self.BOATS, (4, 6))]
        self._stock_for_practice(yard, boats, REFIT_PROFILES['service']['stages'][2]['materials'])
        for _ in range(50):
            _schedule_hull_inspections(yard)
            if all(yard.hull_clearance(boat) for boat in boats):
                break
            for boat in boats:
                # Hold an inspected hull until both launch candidates are ready.
                if yard.hull_clearance(boat):
                    self._require(yard.postpone_job(boat['id']))
            self._progress(yard)
        else:
            raise RuntimeError(localized_text('cranepractice.init.1'))
        while yard.weather_forecast() in SEVERE_WEATHER:
            for boat in boats:
                self._require(yard.postpone_job(boat['id']))
            self._progress(yard)
        yard.deferred_jobs.clear()
        refit = self._take_offer(yard, 'service', workers=4, refit=True)
        self.day = yard.day + 1
        self.hours = yard.crane_shift_hours()
        self.yard = yard
        self.jobs = tuple(
            dict(
                id=job['id'],
                name=job['name'],
                due=job['due'],
                hours=yard.crane_operation_hours(job, 'launch') if not job.get('refit') else None,
            )
            for job in (*boats, refit)
        )
        queue = yard.crane_queue()
        candidates = {row['job_id'] for row in queue if row['ready']}
        if (
            candidates != {row['id'] for row in self.jobs[:2]}
            or sum(row['start_hour'] is not None for row in queue) != 1
        ):
            raise RuntimeError(localized_text('cranepractice.init.2'))
        self.result = None
        self.options = {job['id']: self.simulate(job['id']) for job in self.jobs[:2]}

    @staticmethod
    def _require(result):
        ok, message = result
        if not ok:
            raise RuntimeError(message)

    def _take_offer(self, yard, kind, *, workers, refit=False):
        if not yard._new_offer(kind, refit=refit):
            raise RuntimeError(localized_text('cranepractice.take_offer.1'))
        offer = yard.offers[-1]
        if not refit:
            offer['due'] = {'fishing_skiff': 45, 'motor_yacht_22': 80}[kind]
        self._require(yard.accept_offer(offer['id']))
        self._require(yard.assign_engineer(offer['id']))
        self._require(yard.assign_workers(offer['id'], workers))
        return yard._job(offer['id'])

    @staticmethod
    def _stock_for_practice(yard, boats, refit):
        stock = dict(refit)
        for boat in boats:
            for phase in range(4):
                for key, quantity in yard.stage_materials(boat, phase).items():
                    stock[key] = stock.get(key, 0) + quantity
        for key, quantity in stock.items():
            supplied = max(quantity, yard.inventory[key])
            yard.inventory[key] = supplied
            yard.stock_value[key] = supplied * RESOURCE_INFO[key]['base_price']

    def _progress(self, yard):
        if yard.maintenance < 64:
            self._require(yard.service_equipment())
        self._require(yard.advance_day(self.CONDITIONS))

    def simulate(self, priority):
        """Play the exercise with one of the first two projects given the crane first, and return each project's launch and delivery days."""
        if priority not in (row['id'] for row in self.jobs[:2]):
            raise ValueError(localized_text('cranepractice.simulate.1'))
        yard = copy.deepcopy(self.yard)
        if hasattr(yard, 'set_crane_shift_priority'):
            self._require(yard.set_crane_shift_priority(priority))
        else:
            self._require(yard.reserve_crane(priority, 'launch'))
        launches = {}
        for _ in range(98):
            _process_experiment_acceptance(yard, True)
            if not yard.jobs:
                break
            self._progress(yard)
            for event in yard.yard_events:
                if event['kind'] == 'launch':
                    launches[event['job_id']] = event['day']
        deliveries = {
            job['id']: dict(
                launch=launches.get(job['id']),
                delivery=job['delivered_day'],
                late=max(0, job['delivered_day'] - job['due']),
                penalty=job['penalty'],
            )
            for job in yard.completed
        }
        if set(deliveries) != {job['id'] for job in self.jobs} or launches.get(priority) != self.day:
            raise RuntimeError(localized_text('cranepractice.simulate.2'))
        return dict(
            priority=priority,
            deliveries=deliveries,
            total_penalty=round(sum(row['penalty'] for row in deliveries.values()), 2),
        )
