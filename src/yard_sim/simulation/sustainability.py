"""Workforce welfare and utilities: wages and satisfaction, unions and strikes, fire
risk and repairs, the clinic, green installations and energy, water and waste.
"""

import math

from yard_sim.catalogs.facilities import SUPPORT_BUILDINGS
from yard_sim.catalogs.management import PR_SETTLEMENT_REDUCTION, PR_STRIKE_REDUCTION
from yard_sim.catalogs.policies import SAFETY_POLICIES, SHIFTS
from yard_sim.catalogs.quality import AIR_FILTER_DEMAND, AIR_FILTER_OPEX, CHARGING_DAILY_KWH
from yard_sim.catalogs.safety import (
    FIRE_HOURLY_RATES,
    SAFETY_WARNING_THRESHOLD,
    WORKSHOP_FIRE_MAX_CLOSURE,
)
from yard_sim.catalogs.sustainability import (
    GREEN_INSTALLATIONS,
    GRID_EMISSIONS_KG_PER_KWH,
    GRID_PRICE,
    PERIMETER_PLANTING,
    SALARY_LEVELS,
    STRIKE_SATISFACTION_THRESHOLD,
    UNION_BARGAINING_DAYS,
    UNION_BARGAINING_SUPPORT,
    UNION_MAX_AGREEMENT_DAYS,
    UNION_WARNING_SUPPORT,
    UTILITY_BILL_ITEMS,
    WASTE_ENERGY_ITEMS,
    WATER_BASE_M3,
    WATER_PER_WORKER_M3,
    WATER_PRICE_PER_M3,
)
from yard_sim.catalogs.trades import ROLES
from yard_sim.presentation.labels import format_euros, format_number, lowercase
from yard_sim.resources import localized_text
from yard_sim.weather import WIND_GENERATION_INDEX

_DAILY_UTILITY_METRICS = (
    'demand_kwh',
    'generated_kwh',
    'used_kwh',
    'grid_kwh',
    'energy_cost',
    'opex',
    'treated_points',
)
_UTILITY_TOTAL_FIELDS = (
    *_DAILY_UTILITY_METRICS,
    'wages',
    'fire_cost',
    'fire_days',
    'fires',
    'strike_days',
    'strikes',
    'bonuses',
    'pollution_point_days',
    *UTILITY_BILL_ITEMS,
    *WASTE_ENERGY_ITEMS,
)
_UTILITY_DAY_FIELDS = ('day', *_DAILY_UTILITY_METRICS, *UTILITY_BILL_ITEMS, *WASTE_ENERGY_ITEMS)


class Sustainability:
    """`Game` mixin for wages, unions, fire, health care and utilities."""

    UNION_BARGAINING_ENABLED = True
    planting_days = ()

    def _init_sustainability(self):
        self.salary_policy = 'normal'
        self.morale, self.discontent = 68.0, 0.0
        self.strike, self.strike_since, self.labour_cooldown_until = False, 0, 0
        self.workers_union = self._new_workers_union()
        self.fire = dict(started_day=0, repair_until=0, repair_cost=0.0)
        self.green = {k: dict(ordered_day=0, ready_day=0, enabled=True) for k in GREEN_INSTALLATIONS}
        self.utility_totals = dict.fromkeys(_UTILITY_TOTAL_FIELDS, 0.0)
        self.utility_day = dict.fromkeys(_UTILITY_DAY_FIELDS, 0.0)
        self.utility_day['day'] = 0
        self.utility_billing_since = 2
        self.industrial_log = []

    def wage_per_worker(self, *, day=None, policy=None):
        """The daily wage per worker for the current shift under a pay policy, adjusted for inflation on a day.

        Uses the current pay policy and today when ``policy`` and ``day`` are None.
        """
        level = SALARY_LEVELS[self.salary_policy if policy is None else policy]
        return self.inflated_wage(SHIFTS[self.shift]['wage'] * level['factor'], day)

    @staticmethod
    def _new_workers_union():
        return dict(
            support=0.0,
            cut_day=0,
            prior_policy=None,
            warning_day=0,
            recognized_day=0,
            notice_day=0,
            deadline=0,
            deal_until=0,
            deal_policy=None,
        )

    def salary_agreement_allows(self, policy):
        """Whether a union agreement in force permits the given pay policy."""
        union = self.workers_union
        return (
            not union['deal_until']
            or self.day > union['deal_until']
            or SALARY_LEVELS[policy]['factor'] >= SALARY_LEVELS[union['deal_policy']]['factor']
        )

    @property
    def worker_satisfaction(self):
        """Worker satisfaction out of 100: morale plus the support from staff facilities."""
        return min(100.0, self.morale + self.support_effects()['satisfaction'])

    def set_salary(self, policy):
        """Change the pay policy, adjusting morale at once and tracking any pay cut for the union."""
        if not self._check_open() or not isinstance(policy, str) or policy not in SALARY_LEVELS:
            return False, localized_text('sustainability.set_salary.1')
        if self.salary_policy == policy:
            return True, localized_text('sustainability.set_salary.2')
        if not self.salary_agreement_allows(policy):
            return False, localized_text('union.wage_locked').format(day=self.workers_union['deal_until'])
        previous = self.salary_policy
        old = SALARY_LEVELS[self.salary_policy]['factor']
        self.salary_policy = policy
        change = SALARY_LEVELS[policy]['factor'] - old
        # The immediate response supplements the gradual adjustment each shift.
        self.morale = round(max(0, min(100, self.morale + change * 30)), 2)
        self.discontent = round(max(0, min(100, self.discontent - change * 50)), 2)
        union = self.workers_union
        if self.UNION_BARGAINING_ENABLED and not union['notice_day']:
            if change < 0 and not union['cut_day']:
                union.update(cut_day=self.day, prior_policy=previous)
            elif union['cut_day'] and SALARY_LEVELS[policy]['factor'] >= SALARY_LEVELS[union['prior_policy']]['factor']:
                union.update(cut_day=0, prior_policy=None, warning_day=0)
        msg = f'The pay level is {lowercase(SALARY_LEVELS[policy]["label"])}. The base daily wage for the next shift is {format_euros(self.wage_per_worker())}.'
        self._log(msg)
        return True, msg

    def settlement_cost(self):
        """The bonus that would end a strike: the full union offer during bargaining, otherwise two days of payroll."""
        if self.workers_union['notice_day']:
            return self.union_bargaining_options()[0]['cost']
        payroll = self.payroll_daily() - self.admin_salary('public_relations')
        return self._negotiated_bonus(payroll * 2)

    def _negotiated_bonus(self, amount):
        discount = PR_SETTLEMENT_REDUCTION * self.admin_experience_factor('public_relations')
        return round(amount * (1 - discount), 2)

    def settle_strike(self):
        """Pay a settlement bonus to end a strike; during union bargaining, sign the full agreement instead."""
        if not self._check_open() or not self.strike:
            return False, localized_text('sustainability.settle_strike.1')
        if self.workers_union['notice_day']:
            return self.sign_union_agreement('full')
        if self.salary_policy == 'reduced':
            return False, localized_text('sustainability.settle_strike.2')
        amount = self.settlement_cost()
        if self.cash < amount:
            return False, localized_text('sustainability.settle_strike.3')
        self._money(-amount)
        self.utility_totals['bonuses'] += amount
        self.strike, self.strike_since = False, 0
        self.labour_cooldown_until = self.day + 8
        self.morale = max(72.0, self.morale)
        self.discontent = max(0.0, self.discontent - 60)
        self._log(f'Reached a settlement of {format_euros(amount)}. The crew has returned to work.')
        return True, localized_text('sustainability.settle_strike.4')

    def strike_risk(self, *, next_shift=True):
        """The chance of a strike, in percent, for the next shift by default or for today."""
        if self.strike or self.day <= self.labour_cooldown_until:
            return 0.0
        union = self.workers_union
        if union['notice_day']:
            return 100.0 if self.day + int(next_shift) >= union['deadline'] else 0.0
        if union['cut_day'] or not any(j['status'] == 'active' for j in self.jobs):
            return 0.0
        if self.worker_satisfaction >= STRIKE_SATISFACTION_THRESHOLD:
            return 0.0
        shortfall = STRIKE_SATISFACTION_THRESHOLD - self.worker_satisfaction
        risk = min(70.0, 4 + shortfall * 1.2 + max(0.0, self.discontent - 25) * 0.3)
        reduction = PR_STRIKE_REDUCTION * self.admin_experience_factor('public_relations')
        return round(risk * (1 - reduction), 2)

    def union_notice(self):
        """Return the collective bargaining notification for this shift, if any."""
        union = self.workers_union
        if union['notice_day'] and self.strike and self.strike_since == self.day:
            return dict(kind='strike', text=localized_text('union.strike_notice'))
        if union['notice_day'] == self.day:
            return dict(kind='bargaining', text=localized_text('union.bargaining_notice').format(day=union['deadline']))
        if union['warning_day'] == self.day:
            return dict(
                kind='warning', text=localized_text('union.warning_notice').format(score=STRIKE_SATISFACTION_THRESHOLD)
            )
        return None

    def _advance_workers_union(self):
        union = self.workers_union
        if not self.UNION_BARGAINING_ENABLED:
            return False
        if union['notice_day']:
            if self.strike:
                union['support'] = min(100.0, union['support'] + 8.0)
            return not self.strike and self.day >= union['deadline']
        if self.strike or self.day <= max(self.labour_cooldown_until, union['deal_until']):
            return False
        if not union['cut_day'] or self.worker_satisfaction >= STRIKE_SATISFACTION_THRESHOLD:
            union['support'] = max(0.0, round(union['support'] - 5.0, 2))
            return False
        gap = SALARY_LEVELS[union['prior_policy']]['factor'] - SALARY_LEVELS[self.salary_policy]['factor']
        shortfall = STRIKE_SATISFACTION_THRESHOLD - self.worker_satisfaction
        union['support'] = min(100.0, round(union['support'] + 8.0 + shortfall * 0.30 + gap * 14.0, 2))
        if not union['warning_day'] and union['support'] >= UNION_WARNING_SUPPORT:
            union['warning_day'] = self.day
        elif (
            union['warning_day']
            and self.day >= union['warning_day'] + 2
            and union['support'] >= UNION_BARGAINING_SUPPORT
        ):
            union.update(notice_day=self.day, deadline=self.day + UNION_BARGAINING_DAYS)
            union['recognized_day'] = union['recognized_day'] or self.day
        if notice := self.union_notice():
            self._log(notice['text'])
        return False

    def union_bargaining_options(self):
        """The full and counter offers open during union bargaining with their pay floor, bonus and duration.

        Returns an empty tuple when no bargaining is under way.
        """
        union = self.workers_union
        if not union['notice_day']:
            return ()
        full_policy = 'premium' if union['prior_policy'] == 'premium' else 'improved'
        counter_policy = 'improved' if full_policy == 'premium' else 'normal'
        specs = (
            ('full', full_policy, 4 if self.strike else 2, 28 if self.strike else 21),
            ('counter', counter_policy, 7 if self.strike else 4, 35 if self.strike else 28),
        )
        units = self.workshop_pay_units()
        options = []
        for choice, policy, shifts, duration in specs:
            cost = self._negotiated_bonus(self.wage_per_worker(policy=policy) * units * shifts)
            willing = choice == 'full' or union['support'] < 86
            options.append(
                dict(
                    choice=choice,
                    policy=policy,
                    shifts=shifts,
                    duration=duration,
                    cost=cost,
                    willing=willing,
                    enabled=willing and self._check_open() and self.cash >= cost,
                )
            )
        return tuple(options)

    def sign_union_agreement(self, choice):
        """Accept a union bargaining offer: raise pay to its floor, pay its bonus and end any strike."""
        options = self.union_bargaining_options()
        proposal = next((option for option in options if option['choice'] == choice), None)
        if proposal is None or not self._check_open():
            return False, localized_text('union.no_bargaining')
        if not proposal['willing']:
            return False, localized_text('union.counter_rejected')
        if not proposal['enabled']:
            return False, localized_text('sustainability.settle_strike.3')

        minimum = proposal['policy']
        if SALARY_LEVELS[self.salary_policy]['factor'] < SALARY_LEVELS[minimum]['factor']:
            self.set_salary(minimum)
        self._money(-proposal['cost'])
        self.utility_totals['bonuses'] += proposal['cost']
        self.strike, self.strike_since = False, 0
        self.labour_cooldown_until = self.day + 8
        self.morale = max(72.0, self.morale)
        self.discontent = max(0.0, self.discontent - 60)
        day = self.day + proposal['duration']
        self.workers_union.update(
            support=UNION_WARNING_SUPPORT,
            cut_day=0,
            prior_policy=None,
            warning_day=0,
            notice_day=0,
            deadline=0,
            deal_until=day,
            deal_policy=minimum,
        )
        message = localized_text('union.agreed').format(day=day, cost=format_number(proposal['cost'], 2))
        self._log(message)
        return True, message

    def _workers_union_consistent(self):
        union = self.workers_union
        if not isinstance(union, dict) or union.keys() != self._new_workers_union().keys():
            return False
        support = union['support']
        if type(support) not in (float, int) or not 0 <= support <= 100:
            return False
        cut, warning, recognized, notice, deadline, until = (
            union[key] for key in ('cut_day', 'warning_day', 'recognized_day', 'notice_day', 'deadline', 'deal_until')
        )
        if any(type(day) is not int for day in (cut, warning, recognized, notice, deadline, until)):
            return False
        if not all(0 <= day <= self.day for day in (cut, warning, recognized, notice)):
            return False
        prior, deal = union['prior_policy'], union['deal_policy']
        if (
            prior not in (None, 'normal', 'improved', 'premium')
            or bool(cut) != bool(prior)
            or (warning and not 0 < cut <= warning)
        ):
            return False
        if (
            deal not in (None, 'normal', 'improved', 'premium')
            or bool(until) != bool(deal)
            or not 0 <= until <= self.day + UNION_MAX_AGREEMENT_DAYS
            or (until and not recognized)
            or not self.salary_agreement_allows(self.salary_policy)
        ):
            return False
        if not notice:
            return not deadline
        return (
            0 < recognized <= notice
            and 0 < warning <= notice - 2
            and support >= UNION_BARGAINING_SUPPORT
            and deadline == notice + UNION_BARGAINING_DAYS
            and until < self.day
            and (self.strike_since >= deadline if self.strike else self.day < deadline)
        )

    def fire_days_remaining(self):
        """The days until the fire-damaged workshop reopens, or 0."""
        return max(0, self.fire['repair_until'] - self.day)

    def _first_work_day_after_fire(self, earliest):
        # An emergency repair can reopen the yard sooner. Until then use the published reopening day.
        return max(earliest, self.fire['repair_until'])

    def _fire_booking_delay_bound(self):
        # A paid booking retains its date if emergency repairs shorten the closure.
        started = self.fire['started_day']
        return max(0, started + WORKSHOP_FIRE_MAX_CLOSURE - self.day - 1) if started else 0

    def operation_stop_reason(self, *, day=None):
        """The reason yard operations are stopped on a day (today by default), or an empty string."""
        if self.session_finished:
            return localized_text('mode.finished')
        if self.inspection['closed']:
            return localized_text('sustainability.operation_stop_reason.1')
        if self.bankrupt:
            return localized_text('sustainability.operation_stop_reason.2')
        closure = self.fire['repair_until'] - (self.day if day is None else day)
        if closure > 0:
            return f'The workshop is closed due to fire. Repairs will take {self.fire_closure_text(closure)}.'
        if self.strike:
            return localized_text('sustainability.operation_stop_reason.4')
        return ''

    @staticmethod
    def fire_closure_text(days):
        """A number of days of fire closure written out with its unit."""
        unit = (
            localized_text('sustainability.fire_closure_text.unit.1')
            if days == 1
            else localized_text('sustainability.fire_closure_text.unit.2')
        )
        return f'{days} {unit}'

    def fire_protection(self, day=None):
        """Station protection expected in the requested shift."""
        state = self.support_buildings['fire_station']
        day = self.day if day is None else day
        level = state['level'] + int(bool(state['ready_day'] and state['ready_day'] <= day))
        if not level:
            return dict(level=0, risk_factor=1.0, damage_factor=1.0, closure_days=WORKSHOP_FIRE_MAX_CLOSURE)
        profile = SUPPORT_BUILDINGS['fire_station']['levels'][level - 1]
        return dict(
            level=level,
            risk_factor=profile['risk_factor'],
            damage_factor=profile['damage_factor'],
            closure_days=profile['closure_days'],
        )

    @staticmethod
    def clinic_level_label(level):
        """The name of the clinic at a level."""
        if level >= 2:
            return localized_text('clinic.name.second')
        return localized_text('clinic.name.first')

    def clinic_profile(self, day=None):
        """The clinic level on a day (today by default) with its accident, rehabilitation and fire recovery effects."""
        state = self.support_buildings['clinic']
        day = self.day if day is None else day
        level = state['level'] + int(bool(state['ready_day'] and state['ready_day'] <= day))
        if not level:
            return dict(level=0, accident_factor=1.0, rehab_rate=1.0, fire_recovery_shifts=0)
        profile = SUPPORT_BUILDINGS['clinic']['levels'][level - 1]
        return dict(
            level=level,
            accident_factor=profile['accident_factor'],
            rehab_rate=profile['rehab_rate'],
            fire_recovery_shifts=profile['fire_recovery_shifts'],
        )

    HEALTH_PROGRAM_SHIFTS = 6

    def health_staff_effects(self, day=None):
        """Independent care roles share the occupational-risk and rehabilitation caps."""
        clinic_level = self.clinic_profile(day)['level']
        clinic_coverage = (0.75, 1.0, 1.15)[clinic_level]
        nurse = self.admin_experience_factor('nurse') * clinic_coverage if self.admin_employed('nurse') else 0.0
        doctor = self.admin_experience_factor('doctor') * clinic_coverage if self.admin_employed('doctor') else 0.0
        psychologist = self.admin_experience_factor('psychologist') if self.admin_employed('psychologist') else 0.0
        return dict(
            clinic_level=clinic_level,
            clinic_coverage=clinic_coverage,
            nurse_strength=nurse,
            doctor_strength=doctor,
            psychologist_strength=psychologist,
            accident_factor=1 - min(0.24, 0.045 * nurse + 0.10 * doctor + 0.03 * psychologist),
            rehab_bonus=min(0.72, 0.40 * nurse + 0.18 * doctor),
            mood_target=5 * psychologist,
            grievance_relief=psychologist,
            fatigue_relief=0.8 * psychologist,
        )

    def _advance_health_program(self, *, worked, incident):
        staffed = any(self.admin_employed(role) for role in ('nurse', 'doctor', 'psychologist'))
        if not staffed or incident:
            self.health_program_shifts = 0
            return
        if not worked or not self._check_open():
            return
        self.health_program_shifts += 1
        if self.health_program_shifts == self.HEALTH_PROGRAM_SHIFTS:
            self.health_program_shifts = 0
            if self.reputation < 100:
                self.reputation += 1
                self._log(localized_text('health.reputation.earned'))

    def clinic_recovery_days(self, day=None, *, care_load=2.52):
        """Follow-up shifts for an injured employee, excluding the original shutdown."""
        rate = self.clinic_profile(day)['rehab_rate']
        housing_bonus = self.support_effects().get('rehabilitation', 0.0)
        staff_bonus = self.health_staff_effects(day)['rehab_bonus']
        return max(1, math.ceil(care_load / (rate * (1 + housing_bonus) * (1 + staff_bonus))))

    def fire_restart_shifts(self, day=None):
        """Physical response and medical clearance share a minimum one-shift shutdown."""
        fire = self.fire_protection(day)
        clinic = self.clinic_profile(day)
        earlier_response = int(self.research_effect('fire_detection'))
        return max(1, fire['closure_days'] - clinic['fire_recovery_shifts'] - earlier_response)

    def _schedule_medical_recovery(self, event_fraction, exposure):
        if not self.TRACK_MEDICAL_RECOVERY or not exposure:
            return None
        hours_by_role = dict.fromkeys(ROLES, 0.0)
        for (role, _, _), hours in exposure.items():
            hours_by_role[role] += hours
        role = max(hours_by_role, key=hours_by_role.__getitem__)
        _, grade, slot = max((entry for entry in exposure if entry[0] == role), key=exposure.__getitem__)
        # Reuse each incident's deterministic sample. No new random draw affects the yard.
        care_load = 2.52 if event_fraction < 0.25 else 2.30 if event_fraction < 0.65 else 2.12
        end = self.day + self.clinic_recovery_days(care_load=care_load)
        worker = dict(grade=grade, slot=slot) if slot > 0 else dict(grade=grade, temporary_start=-slot)
        absence = dict(role=role, kind='injury', start=self.day + 1, end=end, worker=worker)
        self.absences.append(absence)
        self._log(localized_text('clinic.recovery.started').format(role=ROLES[role]['label'], day=end + 1))
        return absence

    def fire_risk(self, exposure=None):
        "Per-shift event probability from exposure in each process."
        exposure = self.risk_exposure() if exposure is None else exposure
        filtered = 0.65 if self.air_filter else 1.0
        flammables = sum(exposure[key] * FIRE_HOURLY_RATES[key] for key in ('solvents', 'dust'))
        hazard = (
            exposure['workshop'] * FIRE_HOURLY_RATES['workshop']
            + exposure['hot_work'] * FIRE_HOURLY_RATES['hot_work']
            + filtered * flammables
        )
        equipment = (
            self.facility_maintenance['workshop']['condition'] if self.TRACK_FACILITY_MAINTENANCE else self.maintenance
        )
        hazard *= 1 + 1.6 * (100 - exposure.get('maintenance', equipment)) / 100
        hazard *= 1 + 0.5 * self.fatigue / 100
        hazard *= SAFETY_POLICIES[self.safety]['fire_factor']
        hazard *= (1 - 0.20 * exposure['training']) * (0.80 if self.safety_expert else 1.0)
        prevention = self.fire_protection(exposure.get('day', self.day))
        return round(-100 * math.expm1(-hazard) * prevention['risk_factor'], 4)

    def repair_fire(self):
        """Pay for emergency repairs that reopen the fire-damaged workshop today."""
        if not self._check_open() or not self.fire_days_remaining():
            return False, localized_text('sustainability.repair_fire.1')
        amount = self.fire['repair_cost']
        if self.cash < amount:
            return False, localized_text('sustainability.repair_fire.2')
        self._money(-amount)
        self.utility_totals['fire_cost'] += amount
        self.fire['repair_until'], self.fire['repair_cost'] = self.day, 0.0
        if self.TRACK_FACILITY_MAINTENANCE:
            workshop = self.facility_maintenance['workshop']
            before = workshop['condition']
            workshop['condition'] = max(70.0, before)
            self._restore_waterspout_damage('workshop', workshop['condition'] - before)
        else:
            self.maintenance = max(70.0, self.maintenance)
        self._log(f'Emergency workshop repairs were completed for {format_euros(amount)}.')
        return True, localized_text('sustainability.repair_fire.3')

    def _industrial_day(self, fire_draw, strike_draw):
        self._advance_support_buildings()
        if self.charging_station_active and self.charging_station['ready_day'] == self.day:
            self._log(localized_text('charging.opened'))
        if self.fire['started_day'] and self.fire['repair_until'] == self.day:
            self.fire['repair_cost'] = 0.0
            self._log(localized_text('sustainability.industrial_day.log.1'))
        for k, state in self.green.items():
            if state['ready_day'] == self.day:
                self._log(f'{GREEN_INSTALLATIONS[k]["label"]} is now operational.')
        safety = SAFETY_POLICIES[self.safety]
        target = SALARY_LEVELS[self.salary_policy]['morale'] - safety['morale_penalty']
        target -= 8 if self.shift == 'intensive' else 0
        target -= max(0.0, SAFETY_WARNING_THRESHOLD - self.safety_score) * 0.3
        target -= max(0.0, self.fatigue - 45) * 0.15
        health = self.health_staff_effects()
        target += health['mood_target']
        self.morale = round(max(0, min(100, self.morale + max(-3.0, min(3.0, (target - self.morale) * 0.15)))), 2)
        grievance = {'reduced': 6.0, 'normal': -2.0, 'improved': -6.0, 'premium': -9.0}[self.salary_policy]
        grievance += safety['grievance'] + max(0, self.fatigue - 65) * 0.035
        grievance += max(0.0, SAFETY_WARNING_THRESHOLD - self.safety_score) * 0.075
        grievance -= health['grievance_relief']
        self.discontent = round(max(0, min(100, self.discontent + grievance)), 2)
        if self.strike and not self.workers_union['notice_day'] and self.discontent <= 20 and self.morale >= 60:
            self.strike, self.strike_since = False, 0
            self.labour_cooldown_until = self.day + 5
            self._log(localized_text('sustainability.industrial_day.log.2'))
        union_strike = self._advance_workers_union()
        strike_risk = self.strike_risk(next_shift=False)
        if not self.strike and (union_strike or strike_draw * 100 < strike_risk):
            self.strike, self.strike_since = True, self.day
            self.utility_totals['strikes'] += 1
            self.reputation = max(0, self.reputation - 2)
            self._log(
                localized_text('union.strike_notice')
                if union_strike
                else localized_text('sustainability.industrial_day.log.3')
            )
        fire_exposure = self.risk_exposure(current_shift=True, include_workers=True)
        fire_risk = self.fire_risk(fire_exposure)
        if fire_draw * 100 < fire_risk:
            response = self.fire_protection()
            days, factor = self.fire_restart_shifts(), response['damage_factor']
            response_cost = round(2500 * factor, 2)
            self.fire = dict(
                started_day=self.day,
                repair_until=self.day + days,
                repair_cost=round((4500 + 500 * len(self.jobs)) * factor, 2),
            )
            self._money(-response_cost)
            self.utility_totals['fire_cost'] += response_cost
            self.utility_totals['fires'] += 1
            if self.TRACK_FACILITY_MAINTENANCE:
                workshop = self.facility_maintenance['workshop']
                workshop['condition'] = round(max(0.0, workshop['condition'] - 15 * factor), 2)
            else:
                self.maintenance = max(0.0, self.maintenance - 15 * factor)
            self.reputation = max(0, self.reputation - round(4 * factor))
            self.zones['workshop'] = min(100.0, self.zones['workshop'] + 8 * factor)
            self.pollution = round(sum(self.zones.values()) / len(self.zones), 2)
            message = localized_text('sustainability.industrial_day.message.1')
            self._log(message.format(cost=format_number(response_cost, 0), time=self.fire_closure_text(days)))
            self._schedule_medical_recovery(fire_draw * 100 / fire_risk, fire_exposure['workshop_workers'])
        stop = self.operation_stop_reason()
        self.utility_totals['strike_days'] += int(self.strike)
        self.utility_totals['fire_days'] += int(bool(self.fire_days_remaining()))
        self.industrial_log.append(
            dict(
                day=self.day,
                strike=self.strike,
                fire=bool(self.fire_days_remaining()),
                fire_risk=fire_risk,
                strike_risk=strike_risk,
                morale=self.morale,
                discontent=self.discontent,
            )
        )
        self.industrial_log = self.industrial_log[-120:]
        return stop

    def plant_perimeter(self, tier):
        """Pay for the next tier of perimeter planting."""
        if not self._check_open():
            return False, 'Planting is unavailable after the campaign ends.'
        if type(tier) is not int or tier != len(self.planting_days) + 1 or not 1 <= tier <= len(PERIMETER_PLANTING):
            return False, 'Select the next available planting tier.'
        project = PERIMETER_PLANTING[tier - 1]
        if self.cash < project['cost']:
            return False, f'Planting requires €{project["cost"]:,}.'
        self._money(-project['cost'])
        self.planting_days = [*self.planting_days, self.day]
        message = (
            f'{project["label"]} planted for €{project["cost"]:,}. Full canopy on day {self.day + project["days"]}.'
        )
        self._log(message)
        return True, message

    def planting_growth(self, tier):
        """Return the grown fraction of a numbered planting on the current game day."""
        if type(tier) is not int or not 1 <= tier <= len(self.planting_days):
            return 0.0
        elapsed = self.day - self.planting_days[tier - 1]
        return min(1.0, elapsed / PERIMETER_PLANTING[tier - 1]['days'])

    def planting_bonus(self):
        """The environment score points the perimeter planting adds, by its growth so far."""
        return round(
            sum(
                project['points'] * self.planting_growth(tier)
                for tier, project in enumerate(PERIMETER_PLANTING, start=1)
            ),
            2,
        )

    def planting_air_capacity(self):
        """The air pollution the perimeter planting can remove each day, by its growth so far."""
        return round(
            sum(
                project['air_removal'] * self.planting_growth(tier)
                for tier, project in enumerate(PERIMETER_PLANTING, start=1)
            ),
            4,
        )

    def buy_green(self, key):
        """Pay for a green installation, which opens after its construction time."""
        if not self._check_open() or not isinstance(key, str) or key not in GREEN_INSTALLATIONS:
            return False, localized_text('sustainability.buy_green.1')
        if self.green[key]['ordered_day']:
            return False, localized_text('sustainability.buy_green.2')
        spec = GREEN_INSTALLATIONS[key]
        ready_day = self.day + spec['days']
        if reason := self.investment_deadline_reason(ready_day):
            return False, reason
        if self.cash < spec['cost']:
            return False, localized_text('sustainability.buy_green.3')
        self._money(-spec['cost'])
        self.green[key].update(ordered_day=self.day, ready_day=ready_day)
        msg = f'{spec["label"]} is under construction and scheduled to open on day {self.green[key]["ready_day"]}.'
        self._log(msg)
        return True, msg

    def green_ready(self, key):
        """Whether a green installation has been built."""
        s = self.green[key]
        return bool(s['ordered_day'] and s['ready_day'] <= self.day)

    def green_operating(self, key):
        """Whether a green installation has been built and is switched on."""
        return self.green_ready(key) and self.green[key]['enabled']

    def toggle_green(self, key):
        """Switch a built green installation on or off."""
        if (
            not self._check_open()
            or not isinstance(key, str)
            or key not in GREEN_INSTALLATIONS
            or not self.green_ready(key)
        ):
            return False, localized_text('sustainability.toggle_green.1')
        self.green[key]['enabled'] = not self.green[key]['enabled']
        msg = f'{GREEN_INSTALLATIONS[key]["label"]} ' + (
            localized_text('sustainability.toggle_green.msg.1')
            if self.green[key]['enabled']
            else localized_text('sustainability.toggle_green.msg.2')
        )
        self._log(msg)
        return True, msg

    def _operating_worksites(self, *, stopped=False):
        if stopped or self.operation_stop_reason():
            return ()
        return tuple(job for job in self.jobs if job['status'] == 'active' and job['workers'])

    def _raw_water_sources(self, worksites=None):
        sites = self._operating_worksites() if worksites is None else worksites
        land = sum(job['location'] in ('slipway', 'drydock') for job in sites)
        wet = sum(job['location'] == 'dock' for job in sites)
        if self.environment == 'restoration':
            return {zone: -min(value, 5.0) for zone, value in self.zones.items()}
        workshop_factor = 1.0 - self.research_effect('closed_loop_rinse')
        if self.environment == 'reduced':
            raw = dict(workshop=3.0 + 2 * land * workshop_factor, berths=1.0 + 3 * wet, channel=0.0)
        else:
            raw = dict(workshop=0.4 * land * workshop_factor, berths=0.3 * wet, channel=0.0)
        return {k: min(100 - self.zones[k], value) for k, value in raw.items()}

    def _water_sources(self, worksites=None):
        raw = self._raw_water_sources(worksites)
        efficiency = GREEN_INSTALLATIONS['treatment']['efficiency'] if self.green_operating('treatment') else 0.0
        sources = {k: value * (1 - efficiency) if value > 0 else value for k, value in raw.items()}
        spill, _ = self.waste_overflow_load()
        if spill:
            sources['workshop'] = min(100.0 - self.zones['workshop'], sources['workshop'] + spill)
        # Airborne deposition reaches the water without passing through wastewater treatment.
        fallout = max(0.0, self.air_pollution - 30) * 0.035
        for zone, share in (('berths', 1.0), ('channel', 0.5)):
            sources[zone] = min(100.0 - self.zones[zone], sources[zone] + fallout * share)
        return sources

    def utility_projection(self, *, energy_effect=None, water_effect=None, stopped=False):
        """The day's projected energy, water and running costs of the yard's utilities.

        ``energy_effect`` and ``water_effect`` replace the research savings, and ``stopped`` projects a day without
        production work.
        """
        worksites = self._operating_worksites(stopped=stopped)
        workers = sum(job['workers'] for job in worksites)
        # Base utility consumption continues during shutdowns.
        running = {key: spec for key, spec in GREEN_INSTALLATIONS.items() if self.green_operating(key)}
        utility_factor = self.site_condition_factor()
        demand = (120.0 + workers * 24 * SHIFTS[self.shift]['factor']) * utility_factor
        energy_saving = self.research_effect('energy_management') if energy_effect is None else energy_effect
        demand *= 1.0 - energy_saving
        demand += sum(spec['demand'] for spec in running.values())
        if self.charging_station_active:
            demand += CHARGING_DAILY_KWH
        water_saving = self.research_effect('water_reuse') if water_effect is None else water_effect
        water_m3 = round((WATER_BASE_M3 + workers * WATER_PER_WORKER_M3) * utility_factor * (1.0 - water_saving), 3)
        treatment_opex = running.get('treatment', {}).get('opex', 0.0)
        wind_opex = running.get('wind', {}).get('opex', 0.0)
        opex = treatment_opex + wind_opex
        if self.cameras['installed'] and self.cameras['enabled']:
            demand += 10
            opex += 12
        if self.air_filter:
            demand += AIR_FILTER_DEMAND
            opex += AIR_FILTER_OPEX
        generated = 0.0
        if 'wind' in running and self.weather in WIND_GENERATION_INDEX:
            # The turbine stops above its operating wind range.
            generated = running['wind']['generation'][WIND_GENERATION_INDEX[self.weather]]
        used = min(demand, generated)
        waste = running.get('waste', {})
        remaining = max(0.0, demand - used)
        waste_kwh = round(min(remaining, waste.get('capacity', 0.0)), 3)
        waste_opex = round(waste_kwh * waste.get('unit_cost', 0.0), 2)
        opex = round(opex + waste_opex, 2)
        grid = max(0.0, remaining - waste_kwh)
        raw = self._raw_water_sources(worksites)
        treated = sum(max(0, v) for v in raw.values()) * running.get('treatment', {}).get('efficiency', 0.0)
        return dict(
            day=self.day,
            demand_kwh=round(demand, 3),
            generated_kwh=generated,
            used_kwh=round(used, 3),
            grid_kwh=round(grid, 3),
            energy_cost=round(grid * GRID_PRICE, 2),
            opex=opex,
            treated_points=round(treated, 4),
            water_m3=water_m3,
            water_cost=round(water_m3 * WATER_PRICE_PER_M3, 2),
            treatment_opex=treatment_opex,
            wind_opex=wind_opex,
            waste_generated_kwh=waste_kwh,
            waste_used_kwh=waste_kwh,
            waste_opex=waste_opex,
        )

    @staticmethod
    def electricity_emissions(energy):
        "Indirect grid emissions and emissions avoided by using wind power, in kg CO₂e."
        return (energy['grid_kwh'] * GRID_EMISSIONS_KG_PER_KWH, energy['used_kwh'] * GRID_EMISSIONS_KG_PER_KWH)

    @staticmethod
    def waste_emissions(energy):
        "Direct emissions from the power plant, in kg CO₂e."
        return energy['waste_generated_kwh'] * GREEN_INSTALLATIONS['waste']['emissions']

    def _record_utilities(self, utilities):
        self.utility_day = utilities
        for k, v in self.utility_day.items():
            if k != 'day':
                self.utility_totals[k] = round(self.utility_totals[k] + v, 4)
        self.utility_totals['wages'] = round(self.utility_totals['wages'] + self.payroll_daily(), 2)

    def _sustainable_consistent(self):
        def number(v, low=0, high=1.0e15):
            return type(v) in (int, float) and math.isfinite(v) and low <= v <= high

        if self.salary_policy not in SALARY_LEVELS or not all(
            number(v, 0, 100) for v in (self.morale, self.discontent)
        ):
            return False
        if (
            type(self.strike) is not bool
            or type(self.strike_since) is not int
            or not 0 <= self.strike_since <= self.day
        ):
            return False
        if (
            self.strike != bool(self.strike_since)
            or type(self.labour_cooldown_until) is not int
            or self.labour_cooldown_until < 0
        ):
            return False
        if not self._workers_union_consistent():
            return False
        if not isinstance(self.fire, dict) or set(self.fire) != {'started_day', 'repair_until', 'repair_cost'}:
            return False
        if not all(
            type(self.fire[k]) is int and 0 <= self.fire[k] <= self.day + WORKSHOP_FIRE_MAX_CLOSURE
            for k in ('started_day', 'repair_until')
        ):
            return False
        if (
            not self.fire['started_day']
            <= self.fire['repair_until']
            <= self.fire['started_day'] + WORKSHOP_FIRE_MAX_CLOSURE
        ):
            return False
        if not self.fire['started_day'] and (self.fire['repair_until'] or self.fire['repair_cost']):
            return False
        if self.fire_days_remaining() and self.fire['repair_cost'] <= 0:
            return False
        if self.fire['started_day'] > self.day or not number(self.fire['repair_cost']):
            return False
        if not isinstance(self.green, dict) or set(self.green) != set(GREEN_INSTALLATIONS):
            return False
        for key, state in self.green.items():
            if not isinstance(state, dict) or set(state) != {'ordered_day', 'ready_day', 'enabled'}:
                return False
            if type(state['enabled']) is not bool:
                return False
            if not all(type(state[k]) is int and 0 <= state[k] <= self.day + 5 for k in ('ordered_day', 'ready_day')):
                return False
            if state['ordered_day'] > self.day or bool(state['ordered_day']) != bool(state['ready_day']):
                return False
            if state['ordered_day'] and state['ready_day'] != state['ordered_day'] + GREEN_INSTALLATIONS[key]['days']:
                return False
        if not isinstance(self.utility_totals, dict) or set(self.utility_totals) != set(_UTILITY_TOTAL_FIELDS):
            return False
        if not all(number(v) for v in self.utility_totals.values()):
            return False
        if not isinstance(self.utility_day, dict) or set(self.utility_day) != set(_UTILITY_DAY_FIELDS):
            return False
        if not all(number(v) for v in self.utility_day.values()) or not 0 <= self.utility_day['day'] <= self.day:
            return False
        if type(self.utility_day['day']) is not int:
            return False
        if any(
            int(self.utility_totals[k]) != self.utility_totals[k]
            for k in ('fires', 'fire_days', 'strikes', 'strike_days')
        ):
            return False
        u, totals = self.utility_day, self.utility_totals
        for row, tolerance in ((u, 0.002), (totals, 0.01)):
            if abs(row['demand_kwh'] - row['used_kwh'] - row['waste_used_kwh'] - row['grid_kwh']) > tolerance:
                return False
            if row['used_kwh'] > row['generated_kwh'] + 0.001:
                return False
            if row['waste_used_kwh'] != row['waste_generated_kwh']:
                return False
        waste = GREEN_INSTALLATIONS['waste']
        if u['waste_used_kwh'] > waste['capacity'] or u['waste_opex'] != round(
            u['waste_used_kwh'] * waste['unit_cost'], 2
        ):
            return False
        ready = self.green['waste']['ready_day']
        operating_days = max(0, self.day - ready + 1) if ready else 0
        if totals['waste_used_kwh'] > operating_days * waste['capacity'] or (u['waste_used_kwh'] and u['day'] < ready):
            return False
        if type(self.utility_billing_since) is not int or not 2 <= self.utility_billing_since <= self.day + 1:
            return False
        if u['day'] < self.utility_billing_since and any(u[k] for k in UTILITY_BILL_ITEMS):
            return False
        if self.day < self.utility_billing_since and any(totals[k] for k in UTILITY_BILL_ITEMS):
            return False
        if any(u[k] > totals[k] for k in (*UTILITY_BILL_ITEMS, *WASTE_ENERGY_ITEMS)):
            return False
        if u['water_cost'] != round(u['water_m3'] * WATER_PRICE_PER_M3, 2):
            return False
        if any(
            row['treatment_opex'] + row['wind_opex'] + row['waste_opex'] > row['opex'] + 0.001 for row in (u, totals)
        ):
            return False
        if not isinstance(self.industrial_log, list) or len(self.industrial_log) > 120:
            return False
        day = 0
        for row in self.industrial_log:
            if not isinstance(row, dict) or set(row) != {
                'day',
                'strike',
                'fire',
                'fire_risk',
                'strike_risk',
                'morale',
                'discontent',
            }:
                return False
            if type(row['day']) is not int or not day < row['day'] <= self.day:
                return False
            if any(type(row[k]) is not bool for k in ('strike', 'fire')):
                return False
            if any(not number(row[k], 0, 100) for k in ('fire_risk', 'strike_risk', 'morale', 'discontent')):
                return False
            day = row['day']
        return True
