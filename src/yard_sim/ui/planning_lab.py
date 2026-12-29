"""The planning lab: a guided crane-scheduling exercise on a copy of the yard."""

import copy
from queue import Empty, SimpleQueue
from threading import Thread

from yard_sim.analysis.crane_practice import _crane_practice_yard
from yard_sim.analysis.experiments import _process_experiment_acceptance, run_experiment
from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.resources import localized_text
from yard_sim.simulation.hull_inspection import _schedule_hull_inspections


class CraneExercise:
    "Compare two crane reservations in an isolated yard with the same resources."

    EXERCISE_CONDITIONS = dict(
        weather_factor=1.0,
        incident_draw=0.999999,
        fire_draw=0.999999,
        strike_draw=0.999999,
        theft_draw=0.999999,
        market_closed=True,
    )

    def __init__(self):
        shipyard_context = _crane_practice_yard()
        shipyard_context.engineers = 2
        stock = {}
        for kind, lead_time in (('service', 28), ('wood_launch', 32)):
            proposal = next((p for p in shipyard_context.offers if p['type'] == kind), None)
            if proposal is None:
                if not shipyard_context._new_offer(kind):
                    raise RuntimeError(localized_text('cranepractice.take_offer.1'))
                proposal = shipyard_context.offers[-1]
            proposal['due'] = lead_time
            shipyard_context.accept_offer(proposal['id'])
            assigned_job = shipyard_context._job(proposal['id'])
            shipyard_context.assign_engineer(assigned_job['id'])
            shipyard_context.assign_workers(assigned_job['id'], 4)
            for stage in range(4):
                for material, quantity in shipyard_context.stage_materials(assigned_job, stage).items():
                    stock[material] = stock.get(material, 0) + quantity
        for material, quantity in stock.items():
            total = max(quantity, shipyard_context.inventory[material])
            shipyard_context.inventory[material] = total
            shipyard_context.stock_value[material] = total * RESOURCE_INFO[material]['base_price']

        # Prepare both hulls for launch during the same shift.
        for _ in range(30):
            _schedule_hull_inspections(shipyard_context)
            work_queue = shipyard_context.crane_queue()
            if len(work_queue) == 2 and all(
                shipyard_context.hull_clearance(shipyard_context._job(pending_order['job_id']))
                for pending_order in work_queue
            ):
                break
            for pending_order in work_queue:
                shipyard_context.postpone_job(pending_order['job_id'])
            shipyard_context.advance_day(self.EXERCISE_CONDITIONS)
        shipyard_context.deferred_jobs.clear()
        self.work_queue = tuple(
            dict(pending_order, due=shipyard_context._job(pending_order['job_id'])['due'])
            for pending_order in shipyard_context.crane_queue(current_shift=True)
            if pending_order['ready']
        )
        if len(self.work_queue) != 2:
            raise RuntimeError(localized_text('crane_exercise.init.1'))
        self.shipyard_context = shipyard_context
        self.selected_date = shipyard_context.day
        self.forecast_rows = {
            pending_order['job_id']: self.run_simulation(pending_order['job_id']) for pending_order in self.work_queue
        }
        self.result_value = None

    def run_simulation(self, priority_choice):
        shipyard_context = copy.deepcopy(self.shipyard_context)
        pending_order = next(p for p in self.work_queue if p['job_id'] == priority_choice)
        reserved_value, message_text = shipyard_context.reserve_crane(priority_choice, pending_order['action'])
        if not reserved_value:
            raise RuntimeError(message_text)
        for _ in range(60):
            shipyard_context.advance_day(self.EXERCISE_CONDITIONS)
            _process_experiment_acceptance(shipyard_context, True)
            if not shipyard_context.jobs:
                break
        if shipyard_context.jobs:
            raise RuntimeError(localized_text('crane_exercise.run_simulation.1'))
        launch_moves = {
            event_record['job_id']: event_record['day']
            for event_record in shipyard_context.yard_events
            if event_record['kind'] == 'launch'
        }
        deliveries = {
            assigned_job['id']: dict(
                vessel_launch=launch_moves[assigned_job['id']],
                completed_delivery=assigned_job['delivered_day'],
                late_fee_value=assigned_job['penalty'],
            )
            for assigned_job in shipyard_context.completed
        }
        return dict(
            priority_choice=priority_choice,
            delivery_listing=deliveries,
            late_fee_value=sum(assigned_job['penalty'] for assigned_job in shipyard_context.completed),
        )


class PlanningLab:
    "Run the experiment on independent game models and publish results on the render thread."

    def __init__(self, output_directory):
        self.output_directory = output_directory
        self.repeat_count = 3
        self.random_seed_value = 42
        self.berth_count = 2
        self.underway = False
        self.work_progress = (0, 0)
        self.result_value = None
        self.result_parameters = None
        self.error_detail = ''
        self.work_queue = SimpleQueue()
        self.next_poll_at = 0.0

    def start_sequence(self):
        if self.underway:
            return
        repeat_count, random_seed_value = self.repeat_count, self.random_seed_value
        self.underway = True
        self.error_detail = ''
        self.work_progress = (0, repeat_count * 9)

        def run_simulation():
            def work_progress(completed_items, total):
                self.work_queue.put(('progress', (completed_items, total)))

            try:
                result_value = run_experiment(
                    self.output_directory,
                    repeat_count=repeat_count,
                    random_seed_value=random_seed_value,
                    work_progress=work_progress,
                )
                self.work_queue.put(('complete', (result_value, repeat_count, random_seed_value)))
            except Exception as error_detail:  # noqa: BLE001 - the worker thread reports any failure
                # Show the message in the lab while preserving the active campaign.
                self.work_queue.put(('error', str(error_detail)))

        Thread(target=run_simulation, name='shipyard-experiment', daemon=True).start()

    def collect_phase(self, elapsed_time):
        if not self.underway or elapsed_time < self.next_poll_at:
            return False
        self.next_poll_at = elapsed_time + 0.20
        state_changed = False
        while True:
            try:
                kind, data = self.work_queue.get_nowait()
            except Empty:
                return state_changed
            state_changed = True
            if kind == 'progress':
                self.work_progress = data
            elif kind == 'complete':
                self.result_value, repeat_count, random_seed_value = data
                self.result_parameters = repeat_count, random_seed_value
                self.underway = False
            else:
                self.error_detail = data
                self.underway = False
