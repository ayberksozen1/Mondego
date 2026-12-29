"""Yard assistant: routine bookings and upkeep that a player can hand over.

The assistant never accepts contracts, hires or dismisses people, changes policies or
delivers a vessel. It books the routine steps a player would otherwise click through
for every project, and keeps the yard clear of the upkeep warnings that can stop work.
"""

from yard_sim.catalogs.management import LEADERSHIP_MAINTENANCE_LABELS
from yard_sim.catalogs.trades import ZONE_NAMES
from yard_sim.catalogs.waste import TANKER_VOLUMES
from yard_sim.resources import localized_text

ASSISTANT_TASKS = ('checks', 'materials', 'upkeep')
# New Easy and Normal campaigns start with the assistant on.
ASSISTANT_DIFFICULTIES = ('easy', 'normal')
# Daily ceiling for routine material orders when the assistant switches them on.
ASSISTANT_MATERIAL_LIMIT = 25000
ASSISTANT_ACTION_LIMIT = 12
# Upkeep acts well before the Today warnings (65) and the regulator (35).
ASSISTANT_WATER_TARGET = 60
ASSISTANT_TANKER_SHARE = 0.6
ASSISTANT_CLEANUP_COST = 700
ASSISTANT_CLEANUP_MINIMUM = 3


class YardAssistantOperations:
    """`Game` mixin that runs the yard assistant's routine bookings around each shift."""

    yard_assistant = None

    @staticmethod
    def _new_yard_assistant(enabled):
        return dict(checks=enabled, materials=enabled, upkeep=enabled, last_day=0, actions=[])

    def assistant_task_enabled(self, task):
        """Return whether the yard assistant handles a routine task."""
        state = self.yard_assistant
        return bool(state and state.get(task))

    def assistant_actions(self):
        """Return what the assistant did when the latest shift was advanced."""
        state = self.yard_assistant
        if not state or state['last_day'] != self.day:
            return []
        return list(state['actions'])

    def start_yard_assistant(self):
        """Hand routine work to the assistant, as a new Easy or Normal campaign does."""
        if not self._check_open():
            return False, self.operation_stop_reason() or localized_text('assistant.closed')
        self.yard_assistant = self._new_yard_assistant(True)
        self.auto_crew_enabled = True
        if not self.supply_automation['limit']:
            self.supply_automation['limit'] = ASSISTANT_MATERIAL_LIMIT
        return True, localized_text('assistant.started')

    def set_assistant_task(self, task, enabled):
        """Hand a routine task to the yard assistant or take it back.

        The materials task also switches automatic stock top-ups, keeping a limit the player chose.
        """
        if task not in ASSISTANT_TASKS or type(enabled) is not bool:
            return False, localized_text('assistant.invalid')
        if not self._check_open():
            return False, self.operation_stop_reason() or localized_text('assistant.closed')
        state = self.yard_assistant or self._new_yard_assistant(False)
        self.yard_assistant = dict(state, **{task: enabled})
        if task == 'materials':
            # Stock top-ups follow the same switch; a limit the player chose is kept.
            if not enabled:
                self.supply_automation['limit'] = 0
            elif not self.supply_automation['limit']:
                self.supply_automation['limit'] = ASSISTANT_MATERIAL_LIMIT
        message = localized_text(f'assistant.{task}_{"on" if enabled else "off"}')
        self._log(message)
        return True, message

    def _assistant_reserve(self):
        # Keep three days of running costs in hand, as the CEO's cash check does.
        return round(3 * self.daily_cost(), 2)

    def _run_yard_assistant(self, *, closing):
        """Book routine work. The opening pass covers changes made since the morning.

        A delivery forecast runs the same passes, because the assistant will make them:
        its upkeep books crane and workshop hours and keeps the yard clear of inspectors'
        fines, so leaving it out would make the forecast too early, or close the copied yard.
        """
        state = self.yard_assistant
        if not state or not self._check_open() or self.operation_stop_reason() or not self.has_next_playable_shift():
            return []
        projecting = getattr(self, 'PROJECTING_DELIVERY', False)
        done = []
        if state['materials']:
            done += self._assistant_orders()
        if state['checks']:
            done += self._assistant_checks()
        if closing and state['upkeep']:
            done += self._assistant_upkeep()
        if not projecting:
            for text in done:
                self._log(localized_text('assistant.log').format(text=text))
        return done

    def _assistant_new_contract(self, job):
        """Book a newly signed contract's first steps at once instead of at the next shift."""
        state = self.yard_assistant
        if not state or not self._check_open() or self.operation_stop_reason():
            return []
        done = []
        if state['checks']:
            done += self._assistant_checks(jobs=[job])
        if state['materials']:
            done += self._assistant_orders(jobs=[job])
        for text in done:
            self._log(localized_text('assistant.log').format(text=text))
        return done

    def _advance_yard_assistant(self, opening_actions):
        if not self.yard_assistant:
            return
        if getattr(self, 'PROJECTING_DELIVERY', False):
            self._run_yard_assistant(closing=True)
            return
        done = opening_actions + self._run_yard_assistant(closing=True)
        self.yard_assistant = dict(self.yard_assistant, last_day=self.day, actions=done[-ASSISTANT_ACTION_LIMIT:])

    def _assistant_orders(self, jobs=None):
        """Order what each project's current stage still lacks, keeping the cash reserve.

        The daily stock top-up cannot buy a unit dearer than its limit, such as a large
        diesel engine, so the stage order covers the whole stage in one purchase.
        """
        done = []
        for job in self._ordered_jobs() if jobs is None else jobs:
            if job['status'] != 'active' or self.drawing_blocker(job) or not self.stage_needs(job):
                continue
            missing, _ = self.stage_supply(job)
            if not missing:
                continue  # Everything the stage lacks is already on its way.
            terms = self.stage_order_terms(missing, stage=job['stage'])
            if not terms['eligible'] or terms['total'] > self.cash - self._assistant_reserve():
                continue
            ok, _ = self.buy_stage_materials(job['id'], expected_order=terms['order'])
            if ok:
                done.append(localized_text('assistant.materials').format(name=job['name']))
        return done

    def _assistant_checks(self, jobs=None):
        # Interim inspections are optional and cost a shift, so they stay the player's choice.
        done = []
        for job in self._ordered_jobs() if jobs is None else jobs:
            job_id, name = job['id'], job['name']

            def book(action, key, job_id=job_id, name=name):
                ok, _ = action(job_id)
                if ok:
                    done.append(localized_text(f'assistant.{key}').format(name=name))
                return ok

            if self.drawing_blocker(job) and not job['production_drawing']['review_day']:
                book(self.request_drawing_review, 'drawing')
            if job.get('refit') and self.refit_survey_view(job).get('can_start'):
                book(self.start_refit_survey, 'refit_survey')
            hull = self.hull_status(job) or {}
            if hull.get('can_inspect'):
                book(self.inspect_hull, 'hull_inspect')
            elif hull.get('can_repair'):
                book(self.repair_hull, 'hull_repair')
            audit = self.quality_audit_status(job) or {}
            if audit.get('can_book'):
                book(self.schedule_quality_audit, 'audit')
            elif audit.get('can_repair'):
                book(self.repair_quality_audit, 'audit_repair')
            if job['status'] == 'ready' and not self.spec_can_deliver(job):
                view = self.engineering_view(job) or {}
                if view.get('can_rework'):
                    book(self.rework_job, 'rework')
                elif view.get('ready_to_test') and view.get('acceptance_day') is not None:
                    book(self.paid_survey, 'acceptance')
        return done

    def _assistant_upkeep(self):
        done = []
        reserve = self._assistant_reserve()
        outlook = self.crane_repair_outlook() if self.CRANE_REPAIRS_ENABLED else None
        if outlook and outlook['kits_needed']:
            ok, _ = self.buy_crane_spare()
            if ok:
                done.append(localized_text('assistant.crane_kit'))
        # One maintenance booking a day, like the operations manager.
        for candidate in self.maintenance_group_candidates():
            if candidate['cost'] > self.cash - reserve:
                continue
            ok, _ = self.plan_maintenance_group(candidate['group'], candidate['day'])
            if ok:
                done.append(
                    localized_text('assistant.maintenance').format(
                        asset=LEADERSHIP_MAINTENANCE_LABELS[candidate['group']], day=candidate['day']
                    )
                )
                break
        waste = self.waste_station_view()
        if waste['enabled'] and waste['capacity'] and waste['storage'] >= ASSISTANT_TANKER_SHARE * waste['capacity']:
            volume = next((size for size in TANKER_VOLUMES if size >= waste['storage']), TANKER_VOLUMES[-1])
            quote = self.waste_tanker_quote(volume)
            if quote['enabled'] and quote['cost'] <= self.cash - reserve:
                ok, _ = self.order_waste_tanker(volume)
                if ok:
                    done.append(localized_text('assistant.tanker').format(volume=volume))
        # Clean the dirtiest water zone before the score nears the regulator's limit.
        # A correction deadline gets as many cleanups as the yard can afford today.
        rounds = 3 if self.inspection['deadline'] else 1
        for _ in range(rounds):
            if self.water_score >= ASSISTANT_WATER_TARGET or self.cash - reserve < ASSISTANT_CLEANUP_COST:
                break
            zone = max(self.zones, key=lambda key: (self.zones[key], key))
            if self.zones[zone] < ASSISTANT_CLEANUP_MINIMUM:
                break
            ok, _ = self.clean_zone(zone)
            if not ok:
                break
            done.append(localized_text('assistant.cleanup').format(zone=ZONE_NAMES[zone].lower()))
        return done

    def _yard_assistant_consistent(self):
        state = self.yard_assistant
        if state is None:
            return True
        if not isinstance(state, dict) or set(state) != {*ASSISTANT_TASKS, 'last_day', 'actions'}:
            return False
        if any(type(state[task]) is not bool for task in ASSISTANT_TASKS):
            return False
        if type(state['last_day']) is not int or not 0 <= state['last_day'] <= self.day:
            return False
        actions = state['actions']
        return (
            isinstance(actions, list)
            and len(actions) <= ASSISTANT_ACTION_LIMIT
            and all(isinstance(text, str) and len(text) <= 300 for text in actions)
        )
