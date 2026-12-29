"""Operational risk: accident exposure, the incident risk of a shift and yard
disruptions.
"""

import copy
import math

from yard_sim.catalogs.management import YARD_DISRUPTIONS
from yard_sim.catalogs.safety import ACCIDENT_HOURLY_RATES, SAFETY_WARNING_THRESHOLD
from yard_sim.catalogs.scheduling import CRANE_SHIFT_START
from yard_sim.catalogs.trades import ROLES
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.catalogs.workshops import SHOP_TYPES
from yard_sim.presentation.labels import format_number
from yard_sim.weather import WEATHER_INCIDENT_FACTORS


class OperationalRiskOperations:
    """`Game` mixin for accident exposure, incident risk and disruptions."""

    def risk_exposure(self, *, current_shift=False, include_workers=False, crew_prepared=False):
        "Estimated hours for the first available stages and today's lifts."
        no_next_shift = not current_shift and not self.has_next_playable_shift()
        if current_shift or no_next_shift:
            plan = self
        elif not self.jobs:
            plan = self._next_shift_conditions()
        else:
            plan, _ = self._forecast_shift_opening()
        exposure = dict.fromkeys(('workshop', 'crew', 'high_risk_crew', 'hot_work', 'solvents', 'dust', 'crane'), 0.0)
        exposure.update(
            training=plan.training_coverage(),
            safety=plan.safety_score,
            weather=plan.weather,
            day=plan.day,
            maintenance=(
                plan.facility_maintenance['workshop']['condition']
                if plan.TRACK_FACILITY_MAINTENANCE
                else plan.maintenance
            ),
        )
        exposure['workshop_roles'] = dict.fromkeys(ROLES, 0.0)
        exposure['accident_roles'] = dict.fromkeys(ROLES, 0.0)
        if include_workers:
            exposure.update(workshop_workers={}, accident_workers={})
        if (
            no_next_shift
            or plan.operation_stop_reason()
            or not any(job['status'] == 'active' or plan._refit_transfer_due(job) for job in plan.jobs)
        ):
            return exposure

        # The future opening is already isolated and includes work returning to the yard.
        if current_shift:
            if self.HOURLY_WORKSHOPS:
                plan = self._copy_shift_workload()
            else:
                plan = copy.copy(self)
                plan._isolate_dispatch_state()
                plan.stats = self.stats.copy()
        if not crew_prepared:
            plan._dispatch_shift_crew(log=False)
        for job in plan._ordered_jobs():
            plan._dispatch(job)
        plan._repair_faulted_cranes()
        crane_queue = plan.crane_queue(current_shift=True)
        crane_hours = plan._run_crane(crane_queue)
        crane_hours.update(plan._run_refit_transfers(crane_queue, crane_hours))
        exposure['crane'] = sum(crane_hours.values())
        if self.TRACK_MEDICAL_RECOVERY or include_workers:
            for job_id, hours in crane_hours.items():
                job = plan._job(job_id)
                self._add_crew_exposure(exposure, plan._crew_slots(job)[0], hours)
        engine_end = {
            row['job_id']: row['end_hour']
            for row in crane_queue
            if row['action'] == 'engine' and row['job_id'] in crane_hours
        }

        if self.HOURLY_WORKSHOPS:
            phases = []
            plan._run_hourly_workshops(engine_end, phase_log=phases)
            for vessel, phase, shop, hours, working in phases:
                self._add_work_exposure(exposure, vessel, phase, shop, hours, working)
            return exposure

        ready = [
            job
            for job in plan._ordered_jobs()
            if job['status'] == 'active'
            and not plan._crane_action(job)
            and not plan.stage_needs(job)
            and not plan._attendance_block(job)
            and not plan._intermediate_stops(job)
        ]
        for shop in SHOP_TYPES:
            queue = [job for job in ready if plan.shop_for(job) == shop]
            queue.sort(key=lambda job: job['id'] != plan.shop_reservations[shop])
            blocked = {job['id'] for job in queue[plan.shop_capacity(shop) :]}
            ready = [job for job in ready if job['id'] not in blocked]
        shift_hours = plan.crane_shift_hours()
        for job in ready:
            rate = plan.production_rate(job)
            if rate <= 0:
                continue
            phase = job['stage']
            effort = plan.project_stages(job)[phase]['effort'] - job['progress']
            start = engine_end.get(job['id'], CRANE_SHIFT_START)
            available_hours = CRANE_SHIFT_START + shift_hours - start
            if plan.shop_for(job):
                available_hours = min(available_hours, shift_hours - plan.workshop_hold_hours(plan.day))
            hours = min(available_hours, shift_hours * effort / rate)
            self._add_work_exposure(exposure, job['type'], phase, plan.shop_for(job), hours, plan._crew_slots(job)[0])
        return exposure

    def _add_crew_exposure(self, exposure, working, hours, *, workshop=False):
        if self.TRACK_MEDICAL_RECOVERY:
            for role, slots in working.items():
                exposure['accident_roles'][role] += hours * len(slots)
                if workshop:
                    exposure['workshop_roles'][role] += hours * len(slots)
        if 'accident_workers' in exposure and hours > 0:
            for role, slots in working.items():
                for grade, slot in slots:
                    if not slot:
                        continue
                    member = role, grade, slot
                    exposure['accident_workers'][member] = exposure['accident_workers'].get(member, 0.0) + hours
                    if workshop:
                        exposure['workshop_workers'][member] = exposure['workshop_workers'].get(member, 0.0) + hours

    def _add_work_exposure(self, exposure, vessel, phase, shop, hours, working):
        worker_hours = hours * sum(len(slots) for slots in working.values())
        self._add_crew_exposure(exposure, working, hours, workshop=True)
        exposure['workshop'] += hours
        exposure['crew'] += worker_hours
        material = BOAT_TYPES[vessel]['hull_material']
        if phase == 0 and material in ('steel', 'aluminium'):
            exposure['hot_work'] += hours
        elif shop == 'carpentry':
            exposure['dust'] += hours
        elif phase == 2 or (phase == 0 and material == 'composite'):
            exposure['solvents'] += hours
        else:
            return
        exposure['high_risk_crew'] += worker_hours

    def yard_disruption_risks(self, *, current_shift=False):
        """Return absolute percentages for the eligible types in one operating shift."""
        risks = dict.fromkeys(YARD_DISRUPTIONS, 0.0)
        if not self.TRACK_YARD_DISRUPTIONS or not self._check_open():
            return risks
        if not current_shift:
            if not self.has_next_playable_shift():
                return risks
            plan, stopped = self._forecast_shift_opening(dispatch_crew=True)
            if stopped:
                return risks
            return plan.yard_disruption_risks(current_shift=True)
        if self.strike or self.fire['repair_until'] > self.day:
            return risks
        day = self.day
        climate = self.climate_on()
        wet = climate.sky in ('light_rain', 'heavy_rain') or climate.snow
        shop_wear = max(0.0, 90 - self.facility_maintenance['workshop']['condition'])
        site_wear = max(0.0, 90 - self.facility_maintenance['site']['condition'])
        jobs = [job for job in self.jobs if job['status'] == 'active' and job['workers']]
        workshop_in_use = any(self.shop_for(job) for job in jobs)
        restoration = 0.65 if self.environment == 'restoration' else 1.0
        treatment = self.green['treatment']
        treated = treatment['ordered_day'] and treatment['ready_day'] <= day and treatment['enabled']
        if workshop_in_use:
            risks['workshop_tool_failure'] = min(9.0, 0.13 * shop_wear)
            dust = 0.045 * max(0.0, 80 - self.air_score) + 0.055 * shop_wear
            risks['workshop_dust_release'] = min(7.0, dust) * restoration * (0.45 if self.air_filter else 1.0)
        if jobs:
            risks['site_voltage_dip'] = min(7.0, 0.09 * site_wear * (1.35 if wet else 1.0))
        runoff = 0.07 * max(0.0, 80 - self.water_score) + 0.065 * site_wear
        washwater = min(8.0, runoff * (1.35 if wet else 1.0))
        risks['dock_washwater_leak'] = washwater * restoration * (0.45 if treated else 1.0)
        cooling = {
            event['resource']
            for event in reversed(self.yard_events)
            if event['day'] >= day - 2 and event['kind'] == 'yard_disruption'
        }
        return {kind: 0.0 if kind in cooling else round(risk, 2) for kind, risk in risks.items()}

    def _sample_yard_disruption(self, forcing):
        risks = self.yard_disruption_risks(current_shift=True)
        if not any(risks.values()):
            return None
        draw = self._event_draw(forcing, 'yard_disruption_draw')
        cutoff = 0
        for kind, risk in risks.items():
            cutoff += round(risk * 100)
            if draw < cutoff / 10000:
                return kind
        return None

    def _apply_yard_disruption(self, kind, ledger, water_sources):
        if kind is None:
            return
        spec = YARD_DISRUPTIONS[kind]
        amount = spec['amount']
        self._money(-spec['cost'])
        if kind == 'dock_washwater_leak':
            zone = spec['zone']
            amount = min(amount, 100 - self.zones[zone])
            self.zones[zone] = round(self.zones[zone] + amount, 3)
            self.pollution = round(sum(self.zones.values()) / len(self.zones), 2)
            self.dock_pollution = [round(min(100.0, value + amount / 4), 2) for value in self.dock_pollution]
            water_sources['yard_disruption'] = amount
            ledger['cleanup_cost'] += spec['cost']
        elif kind == 'workshop_dust_release':
            self.air_day['process'] += amount
            ledger['cleanup_cost'] += spec['cost']
        detail = spec['message'].format(amount=format_number(amount, 1), cost=format_number(spec['cost']))
        self._event('yard_disruption', resource=kind, quantity=amount, zone=spec['zone'], detail=detail)

    def incident_risk(self, exposure=None):
        "Accident probability from person-hours and lifting hours, in percent."
        exposure = self.risk_exposure() if exposure is None else exposure
        wind = WEATHER_INCIDENT_FACTORS[exposure['weather']]
        hazard = sum(exposure[key] * ACCIDENT_HOURLY_RATES[key] for key in ('crew', 'high_risk_crew'))
        hazard += exposure['crane'] * ACCIDENT_HOURLY_RATES['crane'] * wind
        safety = exposure['safety']
        hazard *= (
            1
            + 0.035 * max(0.0, 85 - safety)
            + 0.08 * max(0.0, SAFETY_WARNING_THRESHOLD - safety)
            - self.HIGH_SAFETY_RISK_SLOPE * max(0.0, safety - 85)
        )
        hazard *= self.safety_factor(exposure['training'])
        clinic = self.clinic_profile(exposure.get('day', self.day))
        staff = self.health_staff_effects(exposure.get('day', self.day))
        risk = -100 * math.expm1(-hazard) * clinic['accident_factor'] * staff['accident_factor']
        if exposure['crew'] > 0:
            risk *= 1.0 - self.research_effect('ergonomic_workstations')
        return round(risk, 4)
