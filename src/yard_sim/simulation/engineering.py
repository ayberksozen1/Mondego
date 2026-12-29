"""Naval engineering: project stages and stage materials, production drawings,
propulsion, sea trials and their crews, and acceptance.
"""

import math

from yard_sim import sea_trials
from yard_sim.catalogs.engineering import (
    _NAVAL_TRIAL_PROFILES,
    _SERIES_REUSE,
    CIVIL_TRIALS,
    MARINE_BATTERY_PACKS,
    propulsion_flow,
    superyacht_quality_checks,
)
from yard_sim.catalogs.materials import ENGINE_MODELS, RESOURCE_INFO
from yard_sim.catalogs.policies import (
    INSPECTION_COST,
    TRIAL_CREW_LARGE_LENGTH,
    TRIAL_CREW_ROLE_LIMIT,
)
from yard_sim.catalogs.scheduling import CRANE_SHIFT_HOURS, CRANE_SHIFT_START
from yard_sim.catalogs.trades import (
    DIVER_TRIAL_FAULT_REDUCTION,
    REQUIRED_TRIAL_CREW_ROLES,
    TRIAL_CREW_ROLES,
)
from yard_sim.catalogs.vessels import BOAT_TYPES, FLOATING_HOMES, REFIT_PROFILES, SAIL_AUXILIARY_TYPES
from yard_sim.presentation.labels import format_euros, format_number, lowercase
from yard_sim.resources import localized_text
from yard_sim.simulation.contracts import ContractOperations


class NavalEngineering:
    "Size the vessel before assembly and base acceptance on measured results."

    @staticmethod
    def prepare_engineering(job):
        """Add the engineering record to a job that has none."""
        if 'engineering' in job:
            return
        job['engineering'] = dict(pack='normal', revision=0, survey_due=0, rework_until=0, attempts=0, reports=[])

    @staticmethod
    def propulsion_kit(job):
        """The propulsion item a job installs and how many, or (None, 0) for a vessel without an engine."""
        materials = BOAT_TYPES[job['type']]['stages'][1]['materials']
        return next(((key, count) for key, count in materials.items() if key in ENGINE_MODELS), (None, 0))

    @staticmethod
    def project_stages(job):
        """A job's four project stages, adjusted for series reuse, refit survey repairs and an accepted change order."""
        profiles = REFIT_PROFILES if job.get('refit') else BOAT_TYPES
        stages = profiles[job['type']]['stages']
        if not job.get('refit') and (signed := job.get('signed_efforts')):
            # A contract that carries its own work content keeps it in place of the catalogue's.
            stages = tuple(dict(stage, effort=effort) for stage, effort in zip(stages, signed, strict=True))
        if not job.get('refit') and (factor := job.get('work_factor')):
            # A new build offered under the simulation ruleset carries its work-content factor.
            stages = tuple(dict(stage, effort=round(stage['effort'] * factor, 2)) for stage in stages)
        reuse = job.get('serial_reuse')
        if not job.get('refit') and type(reuse) is int and reuse in (1, 2):
            hull, machinery, outfit, tests = stages
            hull_saved, outfit_saved, _ = _SERIES_REUSE[reuse]
            hull = dict(hull, effort=round(hull['effort'] * (1 - hull_saved), 2))
            outfit = dict(outfit, effort=round(outfit['effort'] * (1 - outfit_saved), 2))
            stages = hull, machinery, outfit, tests
        survey = job.get('refit_survey')
        if (
            job.get('refit')
            and isinstance(survey, dict)
            and survey.get('defect') in ('mechanical', 'electrical', 'hull')
        ):
            additions, effort, _, _ = ContractOperations._refit_change_spec(job, survey['defect'])
            outfit = stages[2]
            materials = outfit['materials'].copy()
            for key, quantity in additions.items():
                materials[key] = materials.get(key, 0) + quantity
            stages = (*stages[:2], dict(outfit, materials=materials, effort=outfit['effort'] + effort), stages[3])
        order = job.get('change_order')
        if not isinstance(order, dict) or order.get('state') != 'accepted':
            return stages
        units, effort = ContractOperations._change_order_spec(job)
        outfit = stages[2]
        materials = outfit['materials'].copy()
        materials['electronics'] = materials.get('electronics', 0) + units
        return (*stages[:2], dict(outfit, materials=materials, effort=outfit['effort'] + effort), stages[3])

    @staticmethod
    def stage_materials(job, stage):
        """The materials a project stage needs, with the job's battery pack substituted.

        ``stage`` is either a stage index or a stage record.
        """
        if isinstance(stage, int):
            stage = NavalEngineering.project_stages(job)[stage]
        result = dict(stage.get('materials', {}))
        if job['type'] == 'electric' and 'battery' in result:
            key = job.get('engineering', {}).get('pack', 'normal')
            result['battery'] = MARINE_BATTERY_PACKS[key]['capacity']
        return result

    @staticmethod
    def _naval_performance_profile(job, pack=None, *, drive_saving=0.0):
        kind = job['type']
        e = job.get('engineering', {})
        if job.get('refit'):
            pack = None  # The vessel arrives with its battery already installed.
        pack = pack or e.get('pack', 'normal')
        spec = _NAVAL_TRIAL_PROFILES[kind]
        drive, count = NavalEngineering.propulsion_kit(job)
        engine = ENGINE_MODELS.get(drive)
        rated_kw = None if engine is None else count * engine['power_kw']
        if engine is None:
            drive_label = BOAT_TYPES[kind]['propulsion']
        else:
            drive_label = RESOURCE_INFO[drive]['label']
        engine_fuel_type = 'human' if engine is None else ('electric' if kind == 'electric' else engine['fuel'])
        adjustment = 1 + 0.025 * min(2, e.get('revision', 0))
        if engine is None:
            mass, vmax = spec['mass'], spec['speed']
            power = hotel = propulsion_rate = visual_capacity = reservation_record = 0.0
            unit = ''
        elif kind == 'electric':
            module = MARINE_BATTERY_PACKS[pack]
            mass = spec['mass'] + module['mass_kg']
            power = min(module['power_kw'], rated_kw)
            mass_ratio_effect = ((spec['mass'] + MARINE_BATTERY_PACKS['normal']['mass_kg']) / mass) ** (2 / 9)
            vmax = spec['speed'] * (power / spec['power']) ** (1 / 3) * mass_ratio_effect * adjustment ** (1 / 3)
            hotel, propulsion_rate = 2.1, power * 0.98
            visual_capacity = module['capacity']
            reservation_record = visual_capacity * 0.86
            unit = localized_text('naval_engineering.engineering_profile.unit.1')
        elif engine_fuel_type == 'electric':
            mass = spec['mass']
            power = min(spec['power'], rated_kw)
            vmax = spec['speed'] * (adjustment * power / spec['power']) ** (1 / 3)
            hotel, propulsion_rate = 2.1, power * 0.98
            visual_capacity = BOAT_TYPES[kind]['stages'][1]['materials']['battery']
            reservation_record = visual_capacity * 0.86
            unit = localized_text('naval_engineering.engineering_profile.unit.2')
        else:
            mass = spec['mass']
            power = min(spec['power'], rated_kw)
            vmax = spec['speed'] * (adjustment * power / spec['power']) ** (1 / 3)
            # Simplified fuel consumption in L/h. The optimized hull needs less
            # power at the same speed and uses the same fuel tank.
            hotel, consumption_coefficient = (1.4, 0.34) if engine_fuel_type == 'gasoline' else (1.8, 0.273)
            propulsion_rate = consumption_coefficient * power
            visual_capacity = spec['reserve'] / 0.85
            reservation_record = spec['reserve']
            unit = localized_text('naval_engineering.engineering_profile.unit.3')
        profile = dict(
            pack=pack,
            capacity=visual_capacity,
            mass_kg=mass,
            power_kw=power,
            speed_kn=vmax,
            turn_deg_s=spec['turn'] * min(1.08, adjustment),
            reserve=reservation_record,
            hotel_rate=hotel,
            drive_rate=propulsion_rate,
            cruise_kn=spec['cruise'],
            unit=unit,
            accel=spec['accel'] * min(1.08, adjustment),
            targets=dict(zip(('speed_kn', 'turn_deg_s', 'range_nm', 'consumption'), spec['limits'])),
            brief=spec['brief'],
            route=spec['route'],
            drive=drive,
            drive_label=drive_label,
            drive_quantity=count,
            drive_rated_kw=rated_kw,
            fuel=engine_fuel_type,
            towed=kind in FLOATING_HOMES,
        )
        if (civil_trial := CIVIL_TRIALS.get(kind)) and not job.get('refit'):
            profile.update(route=civil_trial['route'], civil_trial=civil_trial)
        if drive and kind not in SAIL_AUXILIARY_TYPES and not job.get('refit'):
            profile['drive_rate'] *= 1.0 - drive_saving
        rate = propulsion_flow(profile, spec['cruise'])
        profile['consumption'] = rate / spec['cruise']
        profile['endurance_h'] = reservation_record / rate if rate else 0.0
        profile['range_nm'] = profile['endurance_h'] * spec['cruise']
        return profile

    @staticmethod
    def _large_new_build(job):
        return not job.get('refit') and BOAT_TYPES[job['type']]['length'] >= 18

    def _new_production_drawing(self, job):
        if self.ADVANCED_ENGINEERING and self._large_new_build(job):
            job['production_drawing'] = dict(revision=1, approved_revision=0, review_day=0, approved_day=0)

    @staticmethod
    def drawing_blocker(job):
        """Whether an unapproved production drawing holds an active job at its current stage."""
        state = job.get('production_drawing')
        if state is None or job['status'] != 'active':
            return False
        hold_phase = 0 if state['revision'] == 1 else 2
        return job['stage'] == hold_phase and state['approved_revision'] != state['revision']

    @staticmethod
    def _drawing_fee(job, revision):
        length = BOAT_TYPES[job['type']]['length']
        reuse = job.get('serial_reuse', 0)
        rate = _SERIES_REUSE[reuse][2] if revision == 1 else 60
        return round(length * rate)

    def drawing_status(self, job):
        """The job's production drawing with its review fee, approval state and whether a review can be ordered now.

        Returns None when the job has no production drawing.
        """
        state = job.get('production_drawing')
        if state is None:
            return None
        fee = self._drawing_fee(job, state['revision'])
        approved = state['approved_revision'] == state['revision']
        review_day = state['review_day'] or self.day + 1
        deadline_reason = self.project_work_deadline_reason(review_day) if not approved else ''
        return dict(
            state,
            fee=fee,
            approved=approved,
            blocked=self.drawing_blocker(job),
            deadline_reason=deadline_reason,
            can_review=(
                not approved
                and not state['review_day']
                and job['status'] == 'active'
                and self._check_open()
                and self.project_engineering_staffed(job)
                and not self.operation_stop_reason()
                and not deadline_reason
                and self.cash >= fee
            ),
        )

    def drawing_blocker_text(self, job):
        """A sentence explaining why the production drawing holds the job."""
        state = job['production_drawing']
        if reason := self.project_work_deadline_reason(state['review_day'] or self.day + 1):
            return reason
        if state['review_day']:
            return localized_text('eng.review_on').format(day=state['review_day'])
        return localized_text('eng.review_needed').format(revision=state['revision'])

    def request_drawing_review(self, job_id):
        """Pay for a review of the job's production drawing, which completes on the next day."""
        job = self._job(job_id)
        status = self.drawing_status(job) if job else None
        if not status:
            return False, localized_text('eng.review_unavailable')
        if not status['can_review']:
            return False, status['deadline_reason'] or localized_text('eng.review_unavailable')
        self._money(-status['fee'])
        job['costs']['survey'] += status['fee']
        day = self.day + 1
        job['production_drawing']['review_day'] = day
        message = localized_text('eng.review_ordered').format(revision=status['revision'], day=day)
        self._log(f'{job["name"]} · {message}')
        return True, message

    def _advance_drawing_review(self, job, stopped):
        state = job.get('production_drawing')
        if not state or not state['review_day'] or state['review_day'] > self.day:
            return
        if stopped or not self.project_engineering_staffed(job):
            retry_day = self.day + 1
            if reason := self.project_work_deadline_reason(retry_day):
                state['review_day'] = 0
                self._log(f'{job["name"]} · {reason}')
            else:
                state['review_day'] = retry_day
            return
        state.update(approved_revision=state['revision'], approved_day=self.day, review_day=0)
        message = localized_text('eng.review_complete').format(revision=state['revision'])
        self._log(f'{job["name"]} · {message}')

    def _drawing_consistent(self, job):
        if 'production_drawing' not in job:
            return True
        state = job['production_drawing']
        if (
            not self._large_new_build(job)
            or not isinstance(state, dict)
            or set(state) != {'revision', 'approved_revision', 'review_day', 'approved_day'}
            or any(type(value) is not int for value in state.values())
        ):
            return False
        revision, approved, review, released = (
            state['revision'],
            state['approved_revision'],
            state['review_day'],
            state['approved_day'],
        )
        last_day = job.get('delivered_day', self.day)
        if revision != 1 + (job.get('change_order', {}).get('state') == 'accepted') or approved not in (
            revision - 1,
            revision,
        ):
            return False
        if (approved == 0) != (released == 0) or (released and not job['accepted_day'] < released <= last_day):
            return False
        if review and (
            not job['accepted_day'] < review <= self.day + 1
            or approved == revision
            or job['status'] != 'active'
            or not self.project_engineering_staffed(job)
            or (self._check_open() and review != self.day + 1)
        ):
            return False
        phase = 0 if revision == 1 else 2
        return approved == revision or job['stage'] < phase or (job['stage'] == phase and not job['started'])

    def trial_required(self, job):
        """Whether a job's acceptance requires a sea trial."""
        return 'propulsion' not in BOAT_TYPES[job['type']] and (
            self.ACCEPTANCE_TRIALS_ENABLED or 'production_drawing' in job
        )

    @staticmethod
    def acceptance_fee(job):
        """The acceptance survey fee of a job's vessel type."""
        return BOAT_TYPES[job['type']].get('survey_fee', INSPECTION_COST)

    def trial_crew_requirements(self, job):
        """The trial crew roles a job's sea trial needs, or an empty tuple when it needs none."""
        if not self.TRIAL_CREW_ENABLED or not self.trial_required(job):
            return ()
        if BOAT_TYPES[job['type']]['length'] >= TRIAL_CREW_LARGE_LENGTH:
            return REQUIRED_TRIAL_CREW_ROLES
        return ('captain',)

    def _trial_crew_reservations(self, *, excluding=None):
        days = {}
        for job in self.jobs:
            if job['id'] == excluding:
                continue
            day = job['engineering']['survey_due']
            if not day:
                continue
            booked = days.setdefault(day, dict.fromkeys(REQUIRED_TRIAL_CREW_ROLES, 0))
            for role in self.trial_crew_requirements(job):
                booked[role] += 1
        return days

    def trial_crew_status(self, job):
        """The trial crew roles a job needs, those missing, its booked day and the crew still free on that day."""
        required = self.trial_crew_requirements(job)
        day = job.get('engineering', {}).get('survey_due', 0)
        missing = tuple(role for role in required if not self.trial_crew[role])
        bookings = self._trial_crew_reservations(excluding=job.get('id'))
        taken = bookings.get(day or self.day + 1, {})
        return dict(
            required=required,
            missing=missing,
            booked_day=day,
            available={role: self.trial_crew[role] - taken.get(role, 0) for role in REQUIRED_TRIAL_CREW_ROLES},
        )

    def trial_diver_eligible(self, job):
        """Whether a diver can be assigned to a job's sea trial."""
        return self.TRIAL_CREW_ENABLED and (bool(job.get('refit')) or self.trial_required(job))

    def free_trial_divers(self):
        """The number of employed trial divers not assigned to a job."""
        return self.trial_crew.get('diver', 0) - sum(job.get('trial_diver') is True for job in self.jobs)

    def trial_diver_assigned(self, job):
        """Whether a diver is assigned to the job and can serve on its sea trial."""
        return job.get('trial_diver') is True and self.trial_crew.get('diver', 0) > 0 and self.trial_diver_eligible(job)

    def assign_trial_diver(self, job_id, assign=True):
        """Assign a free trial diver to a job, or release its diver when ``assign`` is false."""
        job = self._job(job_id)
        if not self._check_open() or job is None or not self.trial_diver_eligible(job):
            return False, localized_text('diver.ineligible')
        if assign:
            if job.get('trial_diver') or self.free_trial_divers() < 1:
                return False, localized_text('diver.unavailable')
            job['trial_diver'] = True
            message = localized_text('diver.assigned_log')
        else:
            if not job.pop('trial_diver', False):
                return False, localized_text('diver.unavailable')
            message = localized_text('diver.released_log')
        message = message.format(name=job['name'])
        self._log(message)
        return True, message

    def trial_crew_blocker(self, job, status=None):
        """A sentence naming the trial crew roles a job lacks, or an empty string when none is missing."""
        if status is None:
            status = self.trial_crew_status(job)
        if not status['missing']:
            return ''
        names = ', '.join(TRIAL_CREW_ROLES[role]['label'] for role in status['missing'])
        return localized_text('trial_crew.missing').format(roles=names)

    def trial_crew_payroll_daily(self):
        """The daily wages of the employed trial crew."""
        return sum(
            self.trial_crew.get(role, 0) * self.inflated_wage(spec['wage']) for role, spec in TRIAL_CREW_ROLES.items()
        )

    def can_hire_trial_crew(self, role):
        """Whether another member of a trial crew role can be hired now."""
        return (
            isinstance(role, str)
            and role in TRIAL_CREW_ROLES
            and self.TRIAL_CREW_ENABLED
            and self._check_open()
            and self.trial_crew.get(role, 0) < TRIAL_CREW_ROLE_LIMIT
            and self.cash >= TRIAL_CREW_ROLES[role]['wage']
        )

    def hire_trial_crew(self, role):
        """Hire one member of a trial crew role, paying their first wage."""
        if not self.can_hire_trial_crew(role):
            return False, localized_text('trial_crew.hire_unavailable')
        member = TRIAL_CREW_ROLES[role]
        self._money(-member['wage'])
        self.trial_crew[role] = self.trial_crew.get(role, 0) + 1
        message = localized_text('trial_crew.hired').format(role=member['label'])
        self._log(message)
        return True, message

    def missing_trial_crew_cost(self, job):
        """The roles a project's sea trial still lacks, and what hiring one of each costs."""
        missing = self.trial_crew_status(job)['missing'] if self.TRIAL_CREW_ENABLED else ()
        return missing, sum(TRIAL_CREW_ROLES[role]['wage'] for role in missing)

    def can_hire_missing_trial_crew(self, job):
        """Whether one of each role that a project's sea trial lacks can be hired now, all of them together."""
        if job is None or not self.TRIAL_CREW_ENABLED or not self._check_open():
            return False
        missing, cost = self.missing_trial_crew_cost(job)
        return bool(missing) and self.cash >= cost and all(self.can_hire_trial_crew(role) for role in missing)

    def hire_missing_trial_crew(self, job_id):
        """Hire one of each role that a project's sea trial lacks, all of them or none."""
        job = self._job(job_id)
        if job is None or not self.TRIAL_CREW_ENABLED or not self._check_open():
            return False, localized_text('trial_crew.hire_unavailable')
        missing, _ = self.missing_trial_crew_cost(job)
        if not missing:
            return False, localized_text('trial_crew.none_missing')
        if not self.can_hire_missing_trial_crew(job):
            return False, localized_text('trial_crew.hire_unavailable')
        for role in missing:
            self.hire_trial_crew(role)
        names = ', '.join(TRIAL_CREW_ROLES[role]['label'] for role in missing)
        return True, localized_text('trial_crew.hired_all').format(roles=names)

    def can_dismiss_trial_crew(self, role):
        """Whether a member of a trial crew role can be dismissed without leaving a booked trial or diver short."""
        if not (
            isinstance(role, str)
            and role in TRIAL_CREW_ROLES
            and self.TRIAL_CREW_ENABLED
            and self._check_open()
            and self.trial_crew.get(role, 0)
        ):
            return False
        if role == 'diver':
            return self.free_trial_divers() > 0
        bookings = self._trial_crew_reservations()
        return all(taken[role] < self.trial_crew[role] for taken in bookings.values())

    def dismiss_trial_crew(self, role):
        """Dismiss one member of a trial crew role; the dismissal may lead to a labor dispute."""
        if not self.can_dismiss_trial_crew(role):
            return False, localized_text('trial_crew.dismiss_unavailable')
        self.trial_crew[role] -= 1
        if role == 'diver' and not self.trial_crew[role]:
            del self.trial_crew[role]
        message = localized_text('trial_crew.dismissed').format(role=TRIAL_CREW_ROLES[role]['label'])
        self._log(message)
        wage = self.inflated_wage(TRIAL_CREW_ROLES[role]['wage'])
        return True, self._register_labor_dismissal('trial', role, '', wage, message)

    def _trial_booking_staffed(self, job):
        if not self.TRIAL_CREW_ENABLED:
            return True
        status = self.trial_crew_status(job)
        return all(status['available'][role] > 0 for role in status['required'])

    def _trial_crew_consistent(self):
        staff = self.trial_crew
        if (
            not isinstance(staff, dict)
            or staff.keys() - {'diver'} != set(REQUIRED_TRIAL_CREW_ROLES)
            or any(type(count) is not int or not 0 <= count <= TRIAL_CREW_ROLE_LIMIT for count in staff.values())
        ):
            return False
        if self.free_trial_divers() < 0:
            return False
        if any('trial_diver' in job for job in self.offers + self.completed):
            return False
        for job in self.jobs:
            if 'trial_diver' in job and not self.trial_diver_assigned(job):
                return False
        return all(
            taken[role] <= staff[role]
            for taken in self._trial_crew_reservations().values()
            for role in REQUIRED_TRIAL_CREW_ROLES
        )

    def acceptance_day(self, job, earliest, *, assume_hiring=False, assume_emergency_repair=False):
        """The first day on or after ``earliest`` that a job's sea trial or inspection can take place, or None."""
        trial = self.trial_required(job)
        if not assume_emergency_repair and (trial or self.QUALITY_CALENDAR_ENABLED):
            earliest = self._first_work_day_after_fire(earliest)
        if trial:
            return self.next_sea_trial_day(earliest, job, assume_hiring=assume_hiring)
        return self.next_playable_quality_inspection_day(earliest)

    def _acceptance_deadline_message(self):
        return localized_text('acceptance.deadline').format(day=self.last_playable_day)

    def _trial_sailing_window(self, job, day, *, forecast=False, hour=None):
        """Return the safe departure or the single reason a departure is held."""
        if reason := self.sea_trial_weather_block(day, forecast=forecast, job=job):
            return None, reason
        climate = self.climate_on(day, forecast=forecast)
        if hour is not None:
            if type(hour) is not int or not CRANE_SHIFT_START <= hour < CRANE_SHIFT_START + self.crane_shift_hours(day):
                return None, 'shift'
            if climate.fog_at(hour):
                return None, 'visibility'
            if self.TIDE_SCHEDULING_ENABLED and self.tide_clearance(job, day, hour) < 0.0:
                return None, 'tide'
            return hour, ''
        opening = CRANE_SHIFT_START
        while opening < CRANE_SHIFT_START + self.crane_shift_hours(day) and climate.fog_at(opening):
            opening += 1
        if opening == CRANE_SHIFT_START + self.crane_shift_hours(day):
            return None, 'visibility'
        departure = self.trial_tide_departure(job, day, opening)
        return departure, 'tide' if departure is None else ''

    def _trial_hold_message(self, reason):
        if reason == 'tide':
            return 'Low tide: insufficient channel depth for this vessel and its under-keel clearance.'
        if reason == 'shift':
            return 'The trial crew can depart only during the working shift.'
        if reason == 'visibility':
            return 'Sea trial on hold until visibility improves.'
        return self.marine_conditions()['trial_message']

    def next_sea_trial_day(self, earliest, job=None, *, assume_hiring=False, check_weather=True):
        """Find a date with inspection capacity, a sailing window and an available crew."""
        roles = self.trial_crew_requirements(job) if job is not None else ()
        available = {role: max(int(assume_hiring), self.trial_crew[role]) for role in roles}
        if roles and not all(available.values()):
            return None
        booked = self._trial_crew_reservations(excluding=job.get('id')) if roles else {}

        def sailing_block(day, *, forecast):
            if job is not None and self.trial_required(job):
                return self._trial_sailing_window(job, day, forecast=forecast)[1]
            return self.sea_trial_weather_block(day, forecast=forecast)

        return sea_trials.next_trial_day(
            earliest,
            available,
            booked,
            self.next_playable_quality_inspection_day,
            sailing_block,
            check_weather=check_weather,
        )

    def _forecast_booked_acceptance_day(self, job):
        day = max(self.day + 1, job['engineering']['survey_due'])
        trial = self.trial_required(job)
        if trial or self.QUALITY_CALENDAR_ENABLED:
            reopening = self._first_work_day_after_fire(day)
            if reopening > day:
                return self.acceptance_day(job, reopening)
        if not self.arrival_within_session(day):
            return None
        if trial and self._trial_sailing_window(job, day, forecast=True)[1]:
            return self.acceptance_day(job, day + 1)
        return day

    def _run_model_trial(self, job, *, hour=None):
        departure, reason = self._trial_sailing_window(job, self.day, hour=hour)
        if reason:
            return False, self._trial_hold_message(reason)
        if self.TRIAL_CREW_ENABLED:
            booked_today = job['inspection'] == 'pending' and 0 < job['engineering']['survey_due'] <= self.day
            if not booked_today or job.get('location') == 'drydock' or not self._trial_booking_staffed(job):
                return False, localized_text('trial_crew.test_staff_unavailable')
        profile = self._naval_performance_profile(job, drive_saving=self.research_effect('flow_analysis'))
        engineering = job['engineering']
        quality = self.job_quality(job)
        projection = getattr(self, 'PROJECTING_DELIVERY', False)
        advanced = self.ACCEPTANCE_TRIALS_ENABLED
        fault = False
        if advanced and not engineering['revision'] and not projection:
            fault = sea_trials.trial_fault(
                self.seed,
                job['id'],
                engineering['attempts'],
                quality,
                BOAT_TYPES[job['type']]['length'],
                self.research_effect('digital_trial_checklists'),
                DIVER_TRIAL_FAULT_REDUCTION if self.trial_diver_assigned(job) else 0.0,
            )
        civil_trial = profile.get('civil_trial')
        phases = self.phase_quality_report(job)['rows'] if civil_trial else ()
        run = sea_trials.trial_performance(
            job, quality, self.weather, civil_trial, phases, advanced=advanced, projection=projection, fault=fault
        )
        result = self._measure_acceptance(job, profile, 'sea_trial', **run)
        engineering['reports'][-1]['departure_hour'] = departure
        return result

    def _measure_acceptance(
        self, job, profile, source, *, gates=3, efficiency=1.0, sea_factor=1.0, duration=45.0, civil_scores=()
    ):
        measurements = sea_trials.trial_measurements(
            profile,
            gates=gates,
            efficiency=efficiency,
            sea_factor=sea_factor,
            duration=duration,
            civil_scores=civil_scores,
        )
        return self._evaluate_trial(job, measurements, source, profile=profile)

    def superyacht_quality_rows(self, job):
        """The superyacht quality checks of a job with the measured score of each phase, or an empty tuple."""
        checks = superyacht_quality_checks(job)
        if not checks:
            return ()
        measured = self.phase_quality_report(job)['rows']
        return tuple(
            dict(label=label, phase=phase, target=target, score=measured[phase]['score'])
            for label, phase, target in checks
        )

    def _repair_superyacht_acceptance(self, job):
        checks = superyacht_quality_checks(job)
        reports = job['engineering']['reports']
        if not checks or not reports:
            return
        last = reports[-1]
        failed = {row['label'] for row in last['rows'] if not row['passed']}
        gain = sum(
            self._adjust_phase_quality(job, phase, floor=target + 1.0)
            for label, phase, target in checks
            if label in failed
        )
        if gain:
            job['quality_sum'] = min(100 * job['quality_work'], job['quality_sum'] + gain)
            self._log(localized_text('yacht.quality.repair_done').format(name=job['name']))

    def acceptance_repair_days(self, job):
        """The number of days a rework after a failed acceptance takes."""
        return sea_trials.repair_days(
            job,
            BOAT_TYPES[job['type']]['length'],
            superyacht_quality_checks(job),
            advanced=self.ACCEPTANCE_TRIALS_ENABLED,
        )

    def engineering_view(self, job, pack=None):
        """The performance profile of a job with its acceptance booking, trial crew, rework and battery options.

        ``pack`` previews a different battery pack. The job is left unchanged.
        """
        if job.get('vessel_origin_id') and 'engineering' not in job:
            job = dict(job)
            self.prepare_engineering(job)
            self._prepare_refit_propulsion(job)
        performance_view = self._naval_performance_profile(
            job, pack, drive_saving=self.research_effect('flow_analysis')
        )
        e = job.get('engineering', {})
        report = e.get('reports', [])[-1] if e.get('reports') else None
        rev = e.get('revision', 0)
        quality_block = self.acceptance_quality_block(job)
        deliverable_project_panel = (
            not quality_block
            and job.get('status') == 'ready'
            and job.get('location') != 'drydock'
            and not self.refit_movement_blocker(job)
            and self._check_open()
            and self.project_engineering_staffed(job)
            and job.get('inspection', 'none') == 'none'
            and not e.get('survey_due', 0)
            and self.day >= e.get('rework_until', 0)
            and (not report or report['revision'] < rev)
        )
        assembly_stage = job.get('stage', 0)
        prior_value = assembly_stage < 1 or (
            assembly_stage == 1
            and not job.get('started', False)
            and not job.get('kit')
            and not job.get('stock_reserve')
            and not self._stage_shipments(job)
        )
        prior_value = prior_value and not job.get('engine_installed', False)
        base_charge = sea_trials.rework_base_charge(job['type'], BOAT_TYPES[job['type']])
        battery_enabled = job['type'] == 'electric' and not job.get('refit')
        battery_pack_cost = 0.0
        if battery_enabled:
            installed_battery_capacity = MARINE_BATTERY_PACKS[e.get('pack', 'normal')]['capacity']
            # Reuse installed modules and charge only for the extra capacity.
            value_difference = max(0, performance_view['capacity'] - installed_battery_capacity)
            battery_pack_cost = round(value_difference * self.material_price('battery'), 2)
        mandatory_trial = self.trial_required(job)
        trial_crew = self.trial_crew_status(job)
        awaiting_crew = bool(deliverable_project_panel and trial_crew['missing'])
        deliverable_project_panel = deliverable_project_panel and not awaiting_crew
        booked_day = e.get('survey_due', 0)
        booking_stop = self._inspection_booking_stop_reason()
        acceptance_block = booking_stop if deliverable_project_panel or awaiting_crew else ''
        appointment = booked_day or (
            self.acceptance_day(job, self.day + 1) if deliverable_project_panel and not acceptance_block else None
        )
        if (
            not acceptance_block
            and self.timed_session
            and (
                (booked_day and not self.arrival_within_session(booked_day))
                or (deliverable_project_panel and appointment is None)
                or (awaiting_crew and not self.arrival_within_session(self._first_work_day_after_fire(self.day + 1)))
            )
        ):
            acceptance_block = self._acceptance_deadline_message()
        if acceptance_block:
            appointment = None
            deliverable_project_panel = awaiting_crew = False
        if self.ACCEPTANCE_TRIALS_ENABLED and report and not report['passed'] and report['revision'] == rev:
            failed_checks = sum(not row['passed'] for row in report['rows'])
            base_charge *= 1.0 + 0.12 * max(0, failed_checks - 1)
        rework_days = self.acceptance_repair_days(job)
        can_rework = bool(
            job.get('status') == 'ready'
            and report
            and not report['passed']
            and report['revision'] == rev
            and self.day >= e.get('rework_until', 0)
            and not quality_block
            and not booked_day
            and self._check_open()
            and self.project_engineering_staffed(job)
        )
        if can_rework and booking_stop:
            can_rework = False
            acceptance_block = booking_stop
        elif can_rework and self.timed_session:
            first_rework_day = self.day + 1
            if self.ACCEPTANCE_TRIALS_ENABLED:
                first_rework_day = self._first_work_day_after_fire(first_rework_day)
            earliest_retest = first_rework_day + rework_days
            retest = self.acceptance_day(job, earliest_retest, assume_hiring=True)
            if retest is None:
                can_rework = False
                acceptance_block = self._acceptance_deadline_message()
        trial_hour = (
            self._trial_sailing_window(job, appointment, forecast=appointment != self.day)[0]
            if mandatory_trial and appointment
            else None
        )
        performance_view.update(
            trial_hour=trial_hour,
            drawing=self.drawing_status(job),
            acceptance_fee=self.acceptance_fee(job),
            mandatory_trial=mandatory_trial,
            trial_day=appointment if mandatory_trial else None,
            acceptance_day=appointment,
            acceptance_block=acceptance_block,
            trial_crew=trial_crew,
            awaiting_trial_crew=awaiting_crew,
            quality_block=quality_block,
            superyacht_quality_rows=self.superyacht_quality_rows(job),
        )
        performance_view.update(
            battery_cost=round(performance_view['capacity'] * self.material_price('battery'), 2)
            if battery_enabled
            else 0.0,
            pack_mass_kg=MARINE_BATTERY_PACKS[performance_view['pack']]['mass_kg'] if battery_enabled else 0,
            report=report,
            rework_until=e.get('rework_until', 0),
            ready_to_test=deliverable_project_panel,
            can_configure=battery_enabled and prior_value and job.get('status', 'active') == 'active',
            rework_cost=round(base_charge + battery_pack_cost, 2),
            rework_days=rework_days,
            can_rework=can_rework,
        )
        return performance_view

    def configure_battery(self, job_id, pack):
        """Choose the battery pack of an electric vessel before its propulsion stage starts."""
        job = self._job(job_id)
        if not self._check_open() or not job or pack not in MARINE_BATTERY_PACKS or job['type'] != 'electric':
            return False, localized_text('naval_engineering.configure_battery.1')
        if not self.engineering_view(job)['can_configure']:
            return False, localized_text('naval_engineering.configure_battery.2')
        if job['engineering']['pack'] == pack:
            return False, localized_text('naval_engineering.configure_battery.3')
        job['engineering']['pack'] = pack
        c = MARINE_BATTERY_PACKS[pack]['capacity']
        msg = f'Selected a {c} kWh battery. The propulsion stage will reserve {c} kWh of battery capacity from stock.'
        self._log(msg)
        return True, msg

    @staticmethod
    def acceptance_quality_block(job):
        """The reason an open quality audit blocks acceptance, or an empty string when none does."""
        check = job.get('quality_audit')
        if not check:
            return ''
        state = check['state']
        if state == 'pending':
            return localized_text('quality.audit.pending').format(day=check['due'])
        if state == 'defect':
            return localized_text('quality.audit.defect')
        if state == 'repair':
            return localized_text('quality.audit.repair_wait').format(day=check['due'])
        return ''

    @staticmethod
    def spec_can_deliver(job):
        """Whether a job passed acceptance on its current revision and is free to be delivered."""
        if NavalEngineering.acceptance_quality_block(job):
            return False
        if job.get('location') == 'drydock' or ('refit_movement' in job and job.get('location') != 'dock'):
            return False
        e = job.get('engineering', {})
        if not e.get('reports'):
            return False
        last = e['reports'][-1]
        return last['passed'] and last['revision'] == e['revision'] and job.get('inspection') == 'passed'

    def _evaluate_trial(self, job, m, source, *, profile=None):
        p = (
            profile
            if profile is not None
            else self._naval_performance_profile(job, drive_saving=self.research_effect('flow_analysis'))
        )
        e = job['engineering']
        labels = dict(
            systems=localized_text(
                'acceptance.systems'
                if self.ACCEPTANCE_TRIALS_ENABLED
                else 'naval_engineering.evaluate_trial.criteria.1'
            ),
            speed=localized_text('boat.home.speed' if p['towed'] else 'naval_engineering.evaluate_trial.criteria.2'),
            knots=localized_text('naval_engineering.evaluate_trial.criteria.3'),
            turn=localized_text('naval_engineering.evaluate_trial.criteria.4'),
            consumption=localized_text('naval_engineering.evaluate_trial.criteria.5'),
            range=localized_text('naval_engineering.evaluate_trial.criteria.6'),
            miles=localized_text('naval_engineering.evaluate_trial.criteria.7'),
        )
        rows = sea_trials.evaluate_trial_rows(p, m, self.superyacht_quality_rows(job), labels)
        approval_passed = all(line_row['passed'] for line_row in rows)
        e['attempts'] += 1
        rel = dict(
            source=source,
            day=self.day,
            revision=e['revision'],
            attempt=e['attempts'],
            passed=approval_passed,
            rows=rows,
            elapsed=round(m['elapsed'], 2),
            distance_nm=round(m['distance_nm'], 4),
            used=round(m['used'], 4),
        )
        e['reports'] = (e['reports'] + [rel])[-12:]
        e['survey_due'] = 0
        job['inspection'] = 'passed' if approval_passed else 'none'
        trial_failures = ', '.join(lowercase(line_row['label']) for line_row in rows if not line_row['passed'])
        msg = (
            f'{job["name"]} passed acceptance testing and is ready for delivery.'
            if approval_passed
            else f'Failed measurements · {trial_failures}. Review the report and schedule rework.'
        )
        self._log(msg)
        return approval_passed, msg

    def paid_survey(self, job_id):
        """Pay for and book a job's sea trial or technical inspection on the first available day."""
        job = self._job(job_id)
        if job and not self.project_engineering_staffed(job):
            return False, localized_text('naval_engineering.paid_survey.1')
        if job and (blocked := self.acceptance_quality_block(job)):
            return False, blocked
        view = self.engineering_view(job) if job else None
        if view is not None and view['awaiting_trial_crew']:
            return False, self.trial_crew_blocker(job, view['trial_crew'])
        if view and view['acceptance_block']:
            return False, view['acceptance_block']
        if view is None or not view['ready_to_test']:
            return False, localized_text('naval_engineering.paid_survey.2')
        day = view['acceptance_day']
        if day is None or (view['mandatory_trial'] and not job['engine_installed']):
            return False, localized_text('eng.trial_window')
        fee = view['acceptance_fee']
        if self.cash < fee:
            return False, localized_text('naval_engineering.paid_survey.3')
        self._money(-fee)
        job['costs']['survey'] += fee
        if job['engineering']['attempts']:
            self._track_acceptance_cost(job, 'retests', fee)
        job['inspection'] = 'pending'
        job['engineering']['survey_due'] = day
        msg = (
            localized_text('eng.trial_booked').format(day=day, cost=format_number(fee))
            if view['mandatory_trial']
            else f'Technical inspection requested for {format_euros(fee)}. The report is due on day {day}.'
        )
        if view.get('trial_hour') is not None:
            msg += f' Departure at {view["trial_hour"]:02d}:00.'
        self._log(msg)
        return True, msg

    def advance_engineering(self, *, stopped=False, shift_notes=None, stop_reason='operations'):
        """Advance drawing reviews, reworks and booked acceptance tests for the day.

        Tests that cannot take place are postponed; notes on delays and results are appended to ``shift_notes`` when it
        is given.
        """
        for job in self.jobs:
            self._advance_drawing_review(job, stopped)
            e = job['engineering']
            if e['rework_until']:
                if self.ACCEPTANCE_TRIALS_ENABLED and (stopped or not self.project_engineering_staffed(job)):
                    e['rework_until'] += 1
                elif self.day >= e['rework_until']:
                    e['rework_until'] = 0
                    self._repair_superyacht_acceptance(job)
                    self._log(f'Rework completed for {job["name"]}. Repeat acceptance testing.')
            if job['inspection'] != 'pending' or self.day < e['survey_due']:
                continue
            trial = self.trial_required(job)
            delay_reason = stop_reason if stopped and (trial or self.QUALITY_CALENDAR_ENABLED) else None
            if trial and not delay_reason:
                if reason := self._trial_sailing_window(job, self.day)[1]:
                    delay_reason = reason
                elif not self.project_engineering_staffed(job):
                    delay_reason = 'engineer'
                elif not self._trial_booking_staffed(job):
                    delay_reason = 'crew'
            if delay_reason:
                previous_day = e['survey_due']
                day = self._postpone_inspection_booking(job, e, 'survey_due', self.day + 1)
                if day is not None:
                    if delay_reason in ('swell', 'visibility', 'tide'):
                        reason = self._trial_hold_message(delay_reason)
                        text = localized_text('marine.trial_rescheduled').format(day=day, reason=reason)
                    else:
                        if trial:
                            key = 'storm.trial_delayed' if delay_reason == 'storm' else 'eng.trial_delayed'
                        else:
                            key = 'acceptance.inspection_rescheduled'
                        text = localized_text(key).format(day=day)
                    self._log(text)
                if shift_notes is not None:
                    shift_notes.append(
                        dict(
                            kind='test_delay',
                            job=job['id'],
                            trial=trial,
                            reason=delay_reason,
                            previous_day=previous_day,
                            next_day=day,
                        )
                    )
                continue
            if trial:
                passed, _ = self._run_model_trial(job)
            else:
                # External inspections use the same criteria in controlled conditions.
                profile = self._naval_performance_profile(job, drive_saving=self.research_effect('flow_analysis'))
                passed, _ = self._measure_acceptance(job, profile, 'external_inspection')
            if shift_notes is not None and job['inspection'] != 'pending':
                shift_notes.append(dict(kind='test_result', job=job['id'], trial=trial, passed=passed))

    def record_sea_trial(self, job_id, measurements):
        """Evaluate measurements from a trial sailed by the player for a job that needs no booked sea trial."""
        job = self._job(job_id)
        if not job or not self.engineering_view(job)['ready_to_test']:
            return False, localized_text('naval_engineering.record_sea_trial.1')
        if self.trial_required(job):
            return False, localized_text('eng.trial_only')
        issue = sea_trials.measurement_error(measurements)
        if issue:
            key = 'naval_engineering.record_sea_trial.2' if issue == 'gates' else 'naval_engineering.record_sea_trial.3'
            return False, localized_text(key)
        departure, reason = self._trial_sailing_window(job, self.day)
        if reason:
            return False, self._trial_hold_message(reason)
        result = self._evaluate_trial(job, measurements, 'sea_trial')
        job['engineering']['reports'][-1]['departure_hour'] = departure
        return result

    def rework_job(self, job_id, pack=None):
        """Pay for a rework after a failed acceptance, optionally changing the battery pack, and reserve the berth."""
        job = self._job(job_id)
        if not job or (pack is not None and (job['type'] != 'electric' or pack not in MARINE_BATTERY_PACKS)):
            return False, localized_text('naval_engineering.rework_job.1')
        p = self.engineering_view(job, pack)
        if not p['can_rework']:
            return False, p['acceptance_block'] or localized_text('naval_engineering.rework_job.2')
        if self.cash < p['rework_cost']:
            return False, localized_text('naval_engineering.rework_job.3')
        e = job['engineering']
        self._charge_project_rework(job, p['rework_cost'])
        self._track_acceptance_cost(job, 'corrections', p['rework_cost'])
        e['pack'] = p['pack']
        e['revision'] += 1
        e['rework_until'] = self.day + p['rework_days']
        msg = f'Rework has started. The berth is reserved through day {e["rework_until"]}.'
        self._log(msg)
        return True, msg

    def _track_acceptance_cost(self, job, key, amount):
        if not getattr(self, 'PROJECTING_DELIVERY', False):
            tracked = job.setdefault('acceptance_spend', dict(from_day=self.day, retests=0.0, corrections=0.0))
            tracked[key] = round(tracked[key] + amount, 2)

    @staticmethod
    def validate_engineering(job):
        """Whether a job's saved engineering record and test reports are consistent."""

        def integer_only(v, lo, hi):
            return type(v) is int and lo <= v <= hi

        def numeric_text(v):
            return type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 1.0e9

        e = job.get('engineering')
        if not isinstance(e, dict) or set(e) != {
            'pack',
            'revision',
            'survey_due',
            'rework_until',
            'attempts',
            'reports',
        }:
            return False
        if e['pack'] not in MARINE_BATTERY_PACKS or (job['type'] != 'electric' and e['pack'] != 'normal'):
            return False
        if not all(integer_only(e[k], 0, 10**8) for k in ('revision', 'survey_due', 'rework_until', 'attempts')):
            return False
        if not isinstance(e['reports'], list) or len(e['reports']) != min(12, e['attempts']):
            return False
        if e['revision'] > e['attempts'] or bool(e['survey_due']) != (job.get('inspection') == 'pending'):
            return False
        if e['rework_until'] and (job.get('status') != 'ready' or job.get('inspection') != 'none'):
            return False
        for n, rel in enumerate(e['reports'], e['attempts'] - len(e['reports']) + 1):
            if not isinstance(rel, dict) or (rel.keys() - {'departure_hour'}) != {
                'source',
                'day',
                'revision',
                'attempt',
                'passed',
                'rows',
                'elapsed',
                'distance_nm',
                'used',
            }:
                return False
            if 'departure_hour' in rel and (
                rel['source'] != 'sea_trial'
                or not integer_only(
                    rel['departure_hour'], CRANE_SHIFT_START, CRANE_SHIFT_START + max(CRANE_SHIFT_HOURS.values()) - 1
                )
            ):
                return False
            if (
                rel['source'] not in ('external_inspection', 'sea_trial')
                or not integer_only(rel['attempt'], n, n)
                or not integer_only(rel['day'], 1, 10**8)
                or not integer_only(rel['revision'], 0, e['revision'])
                or type(rel['passed']) is not bool
                or not isinstance(rel['rows'], list)
                or not all(numeric_text(rel[k]) for k in ('elapsed', 'distance_nm', 'used'))
            ):
                return False
            checks = 3 if 'propulsion' in BOAT_TYPES[job['type']] else 5
            extra_checks = superyacht_quality_checks(job)
            civil_trial = CIVIL_TRIALS.get(job['type']) if not job.get('refit') else None
            if not extra_checks and len(rel['rows']) != checks and civil_trial and rel['source'] == 'sea_trial':
                extra_checks = civil_trial['checks']
            if len(rel['rows']) != checks + len(extra_checks):
                return False
            for row, (label, _, target) in zip(rel['rows'][checks:], extra_checks):
                saved_label = row.get('label') if isinstance(row, dict) else None
                if (
                    not isinstance(saved_label, str)
                    or saved_label != label
                    or row.get('target') != target
                    or row.get('unit') != '/100'
                    or row.get('minimum') is not True
                    or not numeric_text(row.get('value'))
                    or row['value'] > 100
                    or row.get('passed') is not (row['value'] >= target)
                ):
                    return False
            for line_row in rel['rows']:
                if not isinstance(line_row, dict) or set(line_row) != {
                    'label',
                    'value',
                    'target',
                    'unit',
                    'passed',
                    'minimum',
                }:
                    return False
                if any(not isinstance(line_row[k], str) or len(line_row[k]) > 80 for k in ('label', 'unit')):
                    return False
                if not all(numeric_text(line_row[k]) for k in ('value', 'target')) or any(
                    type(line_row[k]) is not bool for k in ('passed', 'minimum')
                ):
                    return False
            if rel['passed'] != all(line_row['passed'] for line_row in rel['rows']):
                return False
        value_is_valid = bool(
            e['reports'] and e['reports'][-1]['passed'] and e['reports'][-1]['revision'] == e['revision']
        )
        return (job.get('inspection') == 'passed') == value_is_valid
