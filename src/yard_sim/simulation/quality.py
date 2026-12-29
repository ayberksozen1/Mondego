"""Air and water quality, and the build quality of each project phase."""

import math

from yard_sim.catalogs.engineering import SUPER_YACHT_QUALITY_TARGETS, superyacht_quality_checks
from yard_sim.catalogs.management import ADMIN_QUALITY_BONUS
from yard_sim.catalogs.quality import (
    AIR_FILTER_CAPTURE,
    AIR_FILTER_PRICE,
    CHARGING_AIR_LIMIT,
    QUALITY_PHASE_TARGET,
)
from yard_sim.catalogs.sustainability import GREEN_INSTALLATIONS
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.resources import localized_text
from yard_sim.weather import WEATHER_AIR_DISPERSION


class EnvironmentalQuality:
    """`Game` mixin for air and water quality and the build quality of each project."""

    def _init_quality_environment(self):
        self.air_pollution = 0.0
        self.air_filter_installed = False
        self.air_filter = False
        self.air_day = self._new_air_day()
        self.air_totals = dict(emitted=0.0, removed=0.0, captured=0.0, exposure=0.0)

    def _new_air_day(self):
        row = dict(
            day=self.day,
            process=0.0,
            traffic=0.0,
            fire=0.0,
            waste=0.0,
            emitted=0.0,
            removed=0.0,
            captured=0.0,
            dispersion=0.0,
        )
        if self.CHARGING_STATION_ENABLED:
            row['charging_avoided'] = 0.0
        return row

    @property
    def water_score(self):
        """The water quality score out of 100."""
        return round(100.0 - self.pollution, 1)

    @property
    def air_score(self):
        """The air quality score out of 100."""
        return round(100.0 - self.air_pollution, 1)

    def set_air_filter(self, enabled):
        """Switch the workshop air filter on or off, buying it the first time it is switched on."""
        if not self._check_open() or type(enabled) is not bool:
            return False, localized_text('environmental_quality.set_air_filter.1')
        if enabled and not self.air_filter_installed:
            if self.cash < AIR_FILTER_PRICE:
                return False, localized_text('environmental_quality.set_air_filter.2')
            self._money(-AIR_FILTER_PRICE)
            self.air_filter_installed = True
        self.air_filter = enabled
        message = (
            localized_text('environmental_quality.set_air_filter.message.1')
            if enabled
            else localized_text('environmental_quality.set_air_filter.message.2')
        )
        self._log(message)
        return True, message

    def _advance_air(self):
        row = self.air_day
        if self.environment == 'reduced':
            # Reduced capture of workshop dust and vapors and reduced wastewater treatment.
            row['process'] += 2.8 + max(0.0, self.pollution - 20) * 0.065
        row['fire'] = 15.0 if self.fire['started_day'] == self.day else 0.0
        row['captured'] = round(row['process'] * AIR_FILTER_CAPTURE, 4) if self.air_filter else 0.0
        _, waste_air = self.waste_overflow_load()
        row['waste'] = round(
            self.utility_day['waste_generated_kwh'] * GREEN_INSTALLATIONS['waste']['air_load'] + waste_air, 4
        )
        traffic = row['traffic'] - row.get('charging_avoided', 0.0)
        row['emitted'] = round(row['process'] - row['captured'] + traffic + row['fire'] + row['waste'], 4)
        row['dispersion'] = WEATHER_AIR_DISPERSION[self.weather]
        atmospheric_load = self.air_pollution + row['emitted']
        row['removed'] = round(atmospheric_load * row['dispersion'], 4)
        if self.planting_days:
            # Trees intercept local airborne pollution remaining after weather dispersion.
            residual = max(0.0, atmospheric_load - row['removed'])
            row['tree_removal'] = round(min(residual, self.planting_air_capacity()), 4)
            row['removed'] = round(row['removed'] + row['tree_removal'], 4)
        self.air_pollution = round(min(100.0, max(0.0, atmospheric_load - row['removed'])), 3)
        for key in ('emitted', 'removed', 'captured'):
            self.air_totals[key] = round(self.air_totals[key] + row[key], 4)
        self.air_totals['exposure'] = round(self.air_totals['exposure'] + self.air_pollution, 4)

    @staticmethod
    def prepare_quality_job(job):
        """Reset a job's quality record; new superyachts are marked for their quality checks."""
        job.update(quality_work=0.0, quality_sum=0.0, rush=False)
        if not job.get('refit') and job['type'] in SUPER_YACHT_QUALITY_TARGETS:
            job['superyacht_quality'] = True

    def quality_factors(self, job):
        """The crew, material and environment inputs, bonuses and penalties behind a job's quality forecast."""
        crew = self.crew_quality(job)
        materials = job.get('material_quality', 80.0)
        environment = self.environment_score
        rush = 9.0 if job.get('rush') else 0.0
        overtime = 7.0 if self.shift == 'intensive' else 0.0
        fatigue = max(0.0, self.fatigue - 25.0) * 0.12
        training = 2.0 * self.upgrades['training']
        forecast = 0.45 * crew + 0.35 * materials + 0.20 * environment + training - rush - overtime - fatigue
        if job.get('intermediate_check', {}).get('state') == 'repaired':
            forecast += 3.0
        forecast += ADMIN_QUALITY_BONUS * self.admin_experience_factor('quality_controller')
        forecast += self.research_effect('quality_methods')
        return dict(
            crew=round(crew, 1),
            materials=round(materials, 1),
            environment=environment,
            training_bonus=training,
            rush_penalty=rush,
            overtime_penalty=overtime,
            fatigue_penalty=round(fatigue, 1),
            forecast=round(max(0.0, min(100.0, forecast)), 2),
        )

    def job_quality(self, job):
        """A job's build quality out of 100: the measured average, or the forecast before any work is recorded."""
        if job['quality_work'] > 0:
            return round(job['quality_sum'] / job['quality_work'], 1)
        return self.quality_factors(job)['forecast']

    @staticmethod
    def _phase_quality_row(job, phase):
        if 'quality_trace' not in job:
            job['quality_trace'] = [dict(work=0.0, points=0.0, errors=0) for _ in range(4)]
        return job['quality_trace'][phase]

    def _record_phase_quality(self, job, phase, used, score):
        row = self._phase_quality_row(job, phase)
        row['work'] += used
        points = used * score
        row['points'] += points
        job['quality_work'] += used
        job['quality_sum'] += points

    def _adjust_phase_quality(self, job, phase, *, floor=0.0, bonus=0.0):
        """Return the trace's improvement so each caller can account for the same correction once."""
        trace = job.get('quality_trace')
        if not trace or not trace[phase]['work']:
            return 0.0
        row = trace[phase]
        work, previous = row['work'], row['points']
        row['points'] = min(100.0 * work, max(floor * work, previous + bonus * work))
        return row['points'] - previous

    def phase_quality_report(self, job):
        """Show measured work by stage; work without a stage record stays unallocated."""
        trace = job.get('quality_trace')
        labels = self.process_steps(job)
        rows = []
        targets = {phase: target for _, phase, target in superyacht_quality_checks(job)}
        for phase, label in enumerate(labels):
            row = trace[phase] if trace else dict(work=0.0, points=0.0, errors=0)
            work = row['work']
            score = round(row['points'] / work, 2) if work else None
            goal = targets.get(phase, QUALITY_PHASE_TARGET)
            deficit = max(0.0, goal - score) * work if work and (not targets or phase in targets) else 0.0
            rows.append(
                dict(
                    phase=phase,
                    name=label,
                    score=score,
                    risk_weight=deficit,
                    acceptance_target=targets.get(phase),
                    work=work,
                    errors=row['errors'],
                )
            )
        measured = [row for row in rows if row['score'] is not None]
        weakest = max(measured, key=lambda row: (row['risk_weight'], row['errors'], -row['score']), default=None)
        return dict(
            rows=rows,
            weakest=weakest,
            riskiest=weakest if weakest and weakest['risk_weight'] else None,
            has_unallocated_work=sum(row['work'] for row in rows) < job['quality_work'] - 0.01,
        )

    def record_quality(self, job, used):
        """Record ``used`` units of work at the forecast quality for the job's current stage and its air emissions."""
        if used <= 0:
            return
        forecast = self.quality_factors(job)['forecast']
        self._record_phase_quality(job, job['stage'], used, forecast)
        if job['rush']:
            job['warranty_rushed_work'] = job.get('warranty_rushed_work', 0.0) + used
        # Welding, layup, or carpentry, followed by propulsion, fit-out, and checks.
        intensity = (0.53, 0.22, 0.95, 0.09)[job['stage']]
        if job['stage'] == 0:
            material = BOAT_TYPES[job['type']]['hull_material']
            intensity = {'steel': 0.65, 'wood': 0.45}.get(material, intensity)
        elif job['stage'] == 2:
            intensity *= 1.0 - self.research_effect('low_voc_coatings')
        policy_factor = {'reduced': 1.65, 'normal': 1.0, 'restoration': 0.80}[self.environment]
        self.air_day['process'] = round(self.air_day['process'] + used * intensity * policy_factor, 4)

    def set_rush(self, job_id, enabled):
        """Turn rushed work on or off for an active job: faster production at a quality penalty."""
        job = self._job(job_id)
        if not self._check_open() or not job or job['status'] != 'active' or type(enabled) is not bool:
            return False, localized_text('environmental_quality.set_rush.1')
        if reason := self.project_work_deadline_reason(self.day + 1):
            return False, reason
        job['rush'] = enabled
        message = (
            localized_text('environmental_quality.set_rush.message.1')
            if enabled
            else localized_text('environmental_quality.set_rush.message.2')
        )
        self._log(job['name'] + '. ' + message)
        return True, message

    def _quality_environment_consistent(self):
        def bounded(v, high):
            return type(v) in (int, float) and math.isfinite(v) and 0 <= v <= high

        if (
            not bounded(self.air_pollution, 100)
            or type(self.air_filter) is not bool
            or type(self.air_filter_installed) is not bool
        ):
            return False
        if self.air_filter and not self.air_filter_installed:
            return False
        if (
            not isinstance(self.air_day, dict)
            or self.air_day.keys() - {'tree_removal'} != self._new_air_day().keys()
            or self.air_day['day'] != self.day
        ):
            return False
        if not all(bounded(v, 1e10) for v in self.air_day.values()) or not bounded(self.air_day['dispersion'], 1):
            return False
        if 'tree_removal' in self.air_day and (
            not self.planting_days
            or self.air_day['tree_removal'] > min(self.planting_air_capacity(), self.air_day['removed'])
        ):
            return False
        avoided = self.air_day.get('charging_avoided', 0.0)
        if avoided > min(CHARGING_AIR_LIMIT, self.air_day['traffic']):
            return False
        if not isinstance(self.air_totals, dict) or set(self.air_totals) != {
            'emitted',
            'removed',
            'captured',
            'exposure',
        }:
            return False
        if not all(bounded(v, 1e15) for v in self.air_totals.values()):
            return False
        for job in self.jobs + self.completed:
            if type(job['rush']) is not bool:
                return False
            max_work = sum(s['effort'] for s in self.project_stages(job))
            if not bounded(job['quality_work'], max_work + 0.01) or not bounded(
                job['quality_sum'], 100 * job['quality_work'] + 0.001
            ):
                return False
            if 'quality_trace' in job:
                trace = job['quality_trace']
                if not isinstance(trace, list) or len(trace) != 4:
                    return False
                for phase, row in enumerate(trace):
                    if not isinstance(row, dict) or set(row) != {'work', 'points', 'errors'}:
                        return False
                    if (
                        not bounded(row['work'], self.project_stages(job)[phase]['effort'] + 0.01)
                        or not bounded(row['points'], 100.0 * row['work'] + 0.001)
                        or type(row['errors']) is not int
                        or not 0 <= row['errors'] <= 4 * self.day
                    ):
                        return False
                    if phase > job['stage'] and (row['work'] or row['errors']):
                        return False
                if (
                    sum(row['work'] for row in trace) > job['quality_work'] + 0.01
                    or sum(row['points'] for row in trace) > job['quality_sum'] + 0.01
                ):
                    return False
            if 'superyacht_quality' in job and (
                job['superyacht_quality'] is not True or not superyacht_quality_checks(job) or job.get('refit')
            ):
                return False
            if 'quality_audit' in job and not self._quality_audit_consistent(job):
                return False
        return True
