"""Safety, security and environmental compliance: safety and environment scores,
training, guards and cameras, theft and cyber risk, naval security clearance,
protests, environmental inspections, fines and grants.
"""

import math
import random

from yard_sim.catalogs.facilities import UPGRADES
from yard_sim.catalogs.management import (
    ADMIN_GRADES,
    LAWYER_CORRECTION_CHANCE,
    LAWYER_CORRECTION_DAYS,
    LAWYER_FINE_REDUCTION,
)
from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.policies import SAFETY_POLICIES
from yard_sim.catalogs.quality import AIR_FILTER_PRICE
from yard_sim.catalogs.safety import (
    CAMERA_PRICE,
    CORRECTION_DAYS,
    ENVIRONMENT_FINES,
    ENVIRONMENT_LIMIT,
    EXPERT_DAILY_COST,
    GUARD_DAILY_COST,
    NAVAL_SECURITY_REQUIREMENTS,
    NAVAL_SECURITY_SPECS,
    PROTEST_THRESHOLD,
    SUPPORT_PROGRAMS,
    TRAINING_PRICE,
    TRAINING_SHIFTS,
    TRAINING_VALIDITY,
)
from yard_sim.catalogs.sustainability import GREEN_INSTALLATIONS
from yard_sim.catalogs.trades import ROLES
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.catalogs.workshops import SHOP_TYPES
from yard_sim.presentation.labels import format_euros, format_number
from yard_sim.resources import localized_text


class EnvironmentalCompliance:
    """`Game` mixin for safety, security and environmental compliance."""

    NAVAL_SECURITY_ENABLED = True
    naval_security = None

    def naval_security_status(self):
        """The readiness of each naval security measure, the measures still missing and whether clearance is active."""
        ordered = self.naval_security or {}
        status = {}
        for key, (_, duration) in NAVAL_SECURITY_SPECS.items():
            ready_day = ordered[key] + duration if key in ordered else 0
            status[key] = dict(ready_day=ready_day, ready=bool(0 < ready_day <= self.day))
        status['camera'] = dict(ready=self.cameras['installed'] and self.cameras['enabled'], ready_day=0)
        status['missing'] = tuple(key for key in NAVAL_SECURITY_REQUIREMENTS if not status[key]['ready'])
        certificate = status['certificate']
        issued = ordered.get('certificate_issued', 0)
        certificate.update(reviewed=certificate['ready'], issued_day=issued, ready=bool(issued))
        status['active'] = self.NAVAL_SECURITY_ENABLED and certificate['ready'] and not status['missing']
        return status

    def naval_gate(self, item_type, *, refit=False):
        """The reason a naval vessel type cannot be accepted, or an empty string when nothing blocks it."""
        if refit or not self.NAVAL_SECURITY_ENABLED or not BOAT_TYPES.get(item_type, {}).get('naval_order'):
            return ''
        if reason := self.naval_focus_blocker(item_type):
            return reason
        status = self.naval_security_status()
        if status['active']:
            return ''
        if status['missing']:
            return localized_text('security.requirements')
        if day := status['certificate']['ready_day']:
            return localized_text('security.certificate_wait').format(day=day)
        return localized_text('security.certificate_required')

    def order_naval_security(self, key):
        """Pay for a naval security measure or the clearance certificate, ready after its lead time."""
        if (
            not self.NAVAL_SECURITY_ENABLED
            or not self._check_open()
            or not isinstance(key, str)
            or key not in NAVAL_SECURITY_SPECS
        ):
            return False, localized_text('security.unavailable')
        status = self.naval_security_status()
        if status[key]['ready_day']:
            return False, localized_text('security.already_ordered')
        if key == 'certificate' and status['missing']:
            return False, localized_text('security.requirements')
        cost, duration = NAVAL_SECURITY_SPECS[key]
        if reason := self.investment_deadline_reason(self.day + duration):
            return False, reason
        if self.cash < cost:
            return False, localized_text('security.funds').format(cost=format_number(cost))
        self._money(-cost)
        self.naval_security = {**(self.naval_security or {}), key: self.day}
        if key == 'certificate':
            self.naval_security['certificate_issued'] = 0
        message = localized_text('security.ordered').format(day=self.day + duration)
        self._log(message)
        return True, message

    def _issue_naval_security_certificate(self):
        records = self.naval_security
        if (
            not self.NAVAL_SECURITY_ENABLED
            or not records
            or 'certificate' not in records
            or records.get('certificate_issued')
            or not self._check_open()
        ):
            return ''
        status = self.naval_security_status()
        if status['missing'] or not status['certificate']['reviewed']:
            return ''
        self.naval_security = dict(records, certificate_issued=self.day)
        message = localized_text('security.certificate_notice')
        self._log(message)
        return message

    def _naval_security_consistent(self):
        if self.naval_security is None:
            return True
        records = self.naval_security
        if (
            not self.NAVAL_SECURITY_ENABLED
            or not isinstance(records, dict)
            or not records
            or set(records) - NAVAL_SECURITY_SPECS.keys() - {'certificate_issued'}
            or any(
                type(day) is not int or not 1 <= day <= self.day
                for key, day in records.items()
                if key != 'certificate_issued'
            )
        ):
            return False
        submitted = records.get('certificate')
        if submitted is None:
            return 'certificate_issued' not in records
        issued = records.get('certificate_issued', 0)
        due = submitted + NAVAL_SECURITY_SPECS['certificate'][1]
        return (
            type(issued) is int
            and (not issued or due <= issued <= self.day)
            and self.cameras['installed']
            and all(
                key in records and records[key] + NAVAL_SECURITY_SPECS[key][1] <= submitted
                for key in NAVAL_SECURITY_REQUIREMENTS
                if key in NAVAL_SECURITY_SPECS
            )
        )

    def _init_protection(self):
        self.safety_expert = False
        self.guard_count = 0
        self.cameras = dict(installed=False, enabled=False)
        self.safety_training = dict(
            trained=dict.fromkeys(ROLES, 0), valid_until=0, enrolled=dict.fromkeys(ROLES, 0), course_until=0
        )
        self.protection_totals = dict(
            training_cost=0.0, training_days=0, thefts=0, theft_loss=0.0, staff_cost=0.0, grants=0.0
        )
        self.last_theft_day = 0
        self.inspection = dict(warned=False, deadline=0, fines=0, total=0.0, closed=False)
        self.claimed_grants = []
        self.loan_rate = 0.0006
        self.protection_events = []

    @property
    def environment_score(self):
        """The environment score out of 100: the worse of water and air, raised by any planting bonus."""
        water_and_air = min(self.water_score, self.air_score)
        if not self.planting_days:
            return water_and_air
        return min(100.0, round(water_and_air + self.planting_bonus(), 2))

    @property
    def protest_active(self):
        """Whether the environment score is low enough for residents to protest."""
        return self.environment_score < PROTEST_THRESHOLD

    def _update_protest(self, was_active):
        if self.protest_active == was_active:
            return
        if self.protest_active:
            represented = self.admin_employed('public_relations')
            self.reputation = max(0, self.reputation - (1 if represented else 2))
            message = localized_text('compliance.update_protest.protection_event.1')
            if represented:
                message += ' The public relations specialist met residents, limiting the reputation loss to one point.'
            self._protection_event('protest', message)
        else:
            self._protection_event('protest', localized_text('compliance.update_protest.protection_event.2'))

    def safety_modifiers(self):
        """The equipment, fatigue, policy, shift, training and expert adjustments to the safety score, in points."""
        return (
            -0.70 * (100.0 - self.maintenance_score),
            -0.30 * self.fatigue,
            -SAFETY_POLICIES[self.safety]['score_penalty'],
            -5 if self.shift == 'intensive' else 0,
            10 * self.training_coverage(),
            8 if self.safety_expert else 0,
        )

    @property
    def safety_score(self):
        """The safety score out of 100: the baseline plus every safety modifier, clamped to 0-100."""
        equipment, fatigue, policy, shift, training, expert = self.safety_modifiers()
        score = self.safety_baseline + equipment + fatigue + policy + shift
        score += training + expert
        return round(max(0.0, min(100.0, score)), 1)

    def _protection_event(self, kind, message, amount=0.0, resource='', quantity=0):
        self.protection_events.append(
            dict(day=self.day, kind=kind, text=message, amount=round(amount, 2), resource=resource, quantity=quantity)
        )
        self.protection_events = self.protection_events[-120:]
        self._log(message)

    def training_coverage(self):
        """The share of the workforce with valid safety training, or 0 once the training has expired."""
        if self.day > self.safety_training['valid_until']:
            return 0.0
        n = sum(min(self.specialists[k], v) for k, v in self.safety_training['trained'].items())
        return n / max(1, self.workers)

    def training_in_progress(self):
        """Whether a safety training course is running today."""
        return bool(self.safety_training['course_until'] and self.day <= self.safety_training['course_until'])

    def training_capacity_factor(self):
        """The production capacity factor while a course runs: lower the more workers are enrolled, 1 otherwise."""
        if not self.training_in_progress():
            return 1.0
        return 1 - 0.5 * min(1.0, sum(self.safety_training['enrolled'].values()) / self.workers)

    def training_cost(self):
        """The price of a safety training course for the whole workforce."""
        return self.workers * TRAINING_PRICE

    def safety_training_blocker(self):
        """The reason a safety training course cannot start now, or an empty string when it can."""
        if not self._check_open():
            return localized_text('compliance.start_safety_training.1')
        if self.operation_stop_reason():
            return localized_text('compliance.start_safety_training.2')
        if self.training_in_progress():
            return localized_text('compliance.start_safety_training.3')
        if reason := self.investment_deadline_reason(self.day + TRAINING_SHIFTS):
            return reason
        if self.cash < self.training_cost():
            return localized_text('compliance.start_safety_training.4')
        return ''

    def start_safety_training(self):
        """Pay for and enrol the current workforce in a safety training course."""
        if reason := self.safety_training_blocker():
            return False, reason
        cost = self.training_cost()
        self._money(-cost)
        self.protection_totals['training_cost'] += cost
        self.safety_training['enrolled'] = dict(self.specialists)
        self.safety_training['course_until'] = self.day + TRAINING_SHIFTS
        self._protection_event(
            'training',
            localized_text('training.enrolled').format(
                cost=format_number(cost, 0), day=self.safety_training['course_until']
            ),
        )
        return True, localized_text('compliance.start_safety_training.5')

    def _complete_training(self):
        if self.safety_training['course_until'] == self.day:
            self.safety_training['trained'] = {
                k: min(v, self.specialists[k]) for k, v in self.safety_training['enrolled'].items()
            }
            self.safety_training['enrolled'] = dict.fromkeys(ROLES, 0)
            self.safety_training['course_until'] = 0
            self.safety_training['valid_until'] = self.day + TRAINING_VALIDITY
            self._protection_event('training', localized_text('compliance.complete_training.protection_event.1'))

    def set_safety_expert(self, enabled):
        """Hire or dismiss the safety expert; a dismissal may lead to a labor dispute."""
        if not self._check_open() or type(enabled) is not bool:
            return False, localized_text('compliance.set_safety_expert.1')
        leaving = self.safety_expert and not enabled
        self.safety_expert = enabled
        text = (
            localized_text('compliance.set_safety_expert.text.1')
            if enabled
            else localized_text('compliance.set_safety_expert.text.2')
        )
        self._protection_event('staff', text)
        if leaving:
            text = self._register_labor_dismissal('expert', 'expert', '', self.inflated_wage(EXPERT_DAILY_COST), text)
        return True, text

    def set_guards(self, count):
        """Set the number of security guards (0 to 2); each guard let go may file a labor dispute."""
        if not self._check_open() or type(count) is not int or not 0 <= count <= 2:
            return False, localized_text('compliance.set_guards.1')
        leaving = self.guard_count - count
        self.guard_count = count
        text = (
            f'{count} security guards. Daily cost is {format_euros(count * self.inflated_wage(GUARD_DAILY_COST), 2)}.'
        )
        self._protection_event('staff', text)
        for _ in range(leaving):
            text = self._register_labor_dismissal('guard', 'guard', '', self.inflated_wage(GUARD_DAILY_COST), text)
        return True, text

    def install_cameras(self):
        """Buy and switch on the security cameras."""
        if not self._check_open() or self.cameras['installed']:
            return False, localized_text('compliance.install_cameras.1')
        if self.cash < CAMERA_PRICE:
            return False, localized_text('compliance.install_cameras.2')
        self._money(-CAMERA_PRICE)
        self.cameras.update(installed=True, enabled=True)
        self._protection_event('staff', localized_text('compliance.install_cameras.protection_event.1'))
        return True, localized_text('compliance.install_cameras.3')

    def toggle_cameras(self):
        """Switch the installed cameras on or off; switching them on may complete the naval security certificate."""
        if not self._check_open() or not self.cameras['installed']:
            return False, localized_text('compliance.toggle_cameras.1')
        self.cameras['enabled'] = not self.cameras['enabled']
        if not self.cameras['enabled']:
            return True, localized_text('compliance.toggle_cameras.3')
        message = localized_text('compliance.toggle_cameras.2')
        if issued := self._issue_naval_security_certificate():
            message = f'{message} {issued}'
        return True, message

    def protection_daily_cost(self):
        """The daily wages of the guards and the safety expert."""
        guards = self.guard_count * self.inflated_wage(GUARD_DAILY_COST)
        expert = self.inflated_wage(EXPERT_DAILY_COST) if self.safety_expert else 0.0
        return round(guards + expert, 2)

    def safety_factor(self, coverage=None):
        """The accident hazard multiplier from training coverage and the safety expert.

        Uses the current training coverage when ``coverage`` is None.
        """
        coverage = self.training_coverage() if coverage is None else coverage
        return (1 - 0.45 * coverage) * (0.75 if self.safety_expert else 1.0)

    def theft_risk(self):
        """The daily chance of a warehouse theft, in percent, after guards, cameras and other protection."""
        value = sum(self.stock_value.values())
        if not self._check_open() or value <= 0:
            return 0.0
        expansion = sum(self.buildings.values())
        exposure = 1 + 0.25 * (self.bays - 2) + 0.08 * expansion
        base = min(7.0, 0.35 + 0.45 * (self.bays - 2) + 0.12 * expansion + value / 500000 * 0.6)
        guarded = 1 - min(0.75, self.guard_count * 0.32 / exposure)
        camera = 0.60 if self.cameras['installed'] and self.cameras['enabled'] else 1.0
        traceability = 1.0 - self.research_effect('warehouse_traceability')
        campus = self.naval_security_status()
        perimeter = 0.78 if campus['fence']['ready'] else 1.0
        staffed = 0.85 if campus['guardhouse']['ready'] and self.guard_count else 1.0
        return round(base * guarded * camera * traceability * perimeter * staffed, 3)

    def _theft_day(self, draw):
        if draw * 100 >= self.theft_risk():
            return
        rng = random.Random(self.seed + self.day * 67867967 + 127)
        keys = [k for k, q in self.inventory.items() if q > 0 and self.stock_value[k] > 0]
        if not keys:
            return
        key = rng.choices(keys, weights=[self.stock_value[k] for k in keys])[0]
        amount = self.inventory[key]
        unit_value = self.stock_value[key] / amount
        quantity = min(
            amount, max(1, round(amount * rng.uniform(0.02, 0.06))), max(1, int(20000 / max(0.01, unit_value)))
        )
        loss = self._write_off_lost_stock(key, quantity)
        self.protection_totals['thefts'] += 1
        self.protection_totals['theft_loss'] = round(self.protection_totals['theft_loss'] + loss, 2)
        self.last_theft_day = self.day
        msg = f'Theft from the warehouse · {quantity} {RESOURCE_INFO[key]["unit"]} of {RESOURCE_INFO[key]["label"]}. Inventory loss was {format_euros(loss)}.'
        self._protection_event('theft', msg, loss, key, quantity)

    @property
    def latest_theft(self):
        """The most recent theft event, or None when there has been none."""
        return next((row for row in reversed(self.protection_events) if row['kind'] == 'theft'), None)

    @property
    def information_security_score(self):
        """The information security score shown for the yard, raised by IT security measures."""
        return round(70 + 60 * self.it_security_effects()['risk_reduction'])

    def cyber_risk(self):
        """Daily percentage for fictional digital incidents, adjusted for IT staffing."""
        if not self.CYBER_INCIDENTS_ENABLED or not self._check_open():
            return 0.0
        exposure = 0.42 + 0.18 * len(self.jobs) + 0.15 * self.buildings['administration'] + 0.05 * len(self.shipments)
        return round(min(2.5, exposure) * (1.0 - self.it_security_effects()['risk_reduction']), 3)

    def _cyber_incident_day(self, forcing):
        if getattr(self, 'PROJECTING_DELIVERY', False):
            return
        probability = self.cyber_risk()
        if not probability or self._event_draw(forcing, 'cyber_draw') * 100 >= probability:
            return
        gross = min(6000.0, 1200.0 + 240.0 * len(self.jobs) + 520.0 * self.buildings['administration'])
        cost = round(gross * (1.0 - self.it_security_effects()['loss_reduction']), 2)
        self._money(-cost)
        detail = localized_text('cyber.event').format(cost=format_number(cost, 0))
        self._log(detail)
        self._event('cyber_incident', resource='digital_records', quantity=cost, detail=detail)

    def environment_notice(self):
        """A sentence describing the environmental inspection state and any correction deadline."""
        s = self.inspection
        if s['closed']:
            return localized_text('compliance.environment_notice.1')
        if s['deadline']:
            if self.environment_score >= ENVIRONMENT_LIMIT:
                return localized_text('environment.awaiting_review').format(limit=ENVIRONMENT_LIMIT, fines=s['fines'])
            if s.get('pr_grace_days'):
                days = s['pr_grace_days']
                unit = 'day' if days == 1 else 'days'
                return (
                    f'Reach {ENVIRONMENT_LIMIT}/100 by day {s["deadline"]}. Public relations arranged '
                    f'{days} extra {unit}. Penalties issued {s["fines"]}/3.'
                )
            return f'The environment score is below 35/100. Improve it by day {s["deadline"]}. Penalties issued {s["fines"]}/3.'
        return f'No correction deadline is active. Penalties issued {s["fines"]}/3.'

    def public_relations_grace_days(self, grade=None):
        """Lengthen only the first correction window of each environmental breach."""
        strength = (
            ADMIN_GRADES[grade]['effect'] if grade is not None else self.admin_experience_factor('public_relations')
        )
        return round(2 * strength)

    def lawyer_correction_chance(self):
        """An active corrective plan can obtain one short extension per breach."""
        state = self.inspection
        if (
            not self.admin_employed('lawyer')
            or not self._check_open()
            or not state['deadline']
            or state.get('legal_appeal_used')
            or not ENVIRONMENT_LIMIT - 10 <= self.environment_score < ENVIRONMENT_LIMIT
        ):
            return 0.0
        treating_water = self.green_ready('treatment') and self.green['treatment']['enabled']
        if self.environment != 'restoration' and not treating_water and not self.air_filter:
            return 0.0
        return LAWYER_CORRECTION_CHANCE * self.admin_experience_factor('lawyer')

    @staticmethod
    def _negotiated_environment_fine(index, grade=None):
        amount = ENVIRONMENT_FINES[index]
        if grade is not None:
            amount = round(amount * (1 - LAWYER_FINE_REDUCTION * ADMIN_GRADES[grade]['effect']), 2)
        return amount

    def environment_fine_amount(self, index):
        """The amount of the environmental fine with the given index, issued or next to be issued."""
        state = self.inspection
        if index < state['fines']:
            grade = next((row['grade'] for row in state.get('legal_fines', []) if row['index'] == index), None)
        else:
            grade = self.admin_grades.get('lawyer')
        return self._negotiated_environment_fine(index, grade)

    def _environment_inspection(self):
        state = self.inspection
        if state['closed']:
            return
        if self.environment_score >= ENVIRONMENT_LIMIT:
            state.pop('legal_appeal_used', None)
            state.pop('pr_grace_days', None)
            if state['deadline']:
                state['deadline'] = 0
                self._protection_event(
                    'compliance', localized_text('compliance.environment_inspection.protection_event.1')
                )
            return
        if not state['deadline']:
            grace = self.public_relations_grace_days()
            state.update(warned=True, deadline=self.day + CORRECTION_DAYS + grace)
            message = f'Environmental warning. Raise the score to at least {ENVIRONMENT_LIMIT}/100 by day {state["deadline"]}.'
            if grace:
                state['pr_grace_days'] = grace
                unit = 'day' if grace == 1 else 'days'
                message += f' Public relations arranged {grace} extra {unit}.'
            self._protection_event('warning', message)
            return
        if self.day < state['deadline']:
            return
        state.pop('pr_grace_days', None)
        chance = self.lawyer_correction_chance()
        if chance:
            state['legal_appeal_used'] = True
            draw = random.Random(f'legal-correction/{self.seed}/{state["deadline"]}/{state["fines"]}').random()
            if draw < chance:
                state['deadline'] = self.day + LAWYER_CORRECTION_DAYS
                self._protection_event('warning', localized_text('legal.extension').format(day=state['deadline']))
                return
        index = state['fines']
        grade = self.admin_grades.get('lawyer')
        amount = self._negotiated_environment_fine(index, grade)
        if grade is not None:
            state.setdefault('legal_fines', []).append(dict(index=index, grade=grade))
        self._money(-amount)
        state['fines'] += 1
        state['total'] = round(state['total'] + amount, 2)
        state['closed'] = state['fines'] == 3
        state['deadline'] = 0 if state['closed'] else self.day + CORRECTION_DAYS
        self.reputation = max(0, self.reputation - 5)
        text = f'Environmental penalty {state["fines"]}/3 · {format_euros(amount)}.'
        text += (
            localized_text('compliance.environment_inspection.1')
            if state['closed']
            else f' The new correction deadline is day {state["deadline"]}.'
        )
        self._protection_event('fine', text, amount)

    def grant_status(self, key):
        """Whether a support grant can be claimed, with its amount, the qualifying investment and its requirement.

        Raises ValueError for an unknown programme.
        """
        if key not in SUPPORT_PROGRAMS:
            raise ValueError(localized_text('compliance.grant_status.1'))
        spec = SUPPORT_PROGRAMS[key]
        if key == 'training':
            invested = self.protection_totals['training_cost']
            eligible = self.training_coverage() >= 0.8
        elif key in GREEN_INSTALLATIONS:
            invested = GREEN_INSTALLATIONS[key]['cost'] if self.green[key]['ordered_day'] else 0.0
            if key == 'treatment':
                evidence = self.utility_totals['treated_points'] >= 1.5 and self.reputation >= 55
            else:
                evidence = self.utility_totals['used_kwh'] >= 1000 and self.reputation >= 60
            eligible = self.green_operating(key) and evidence and self.environment_score >= 65
        elif key == 'air':
            invested = AIR_FILTER_PRICE if self.air_filter_installed else 0.0
            eligible = self.air_filter and self.air_score >= 65 and self.air_totals['captured'] >= 10
        elif key == 'crane':
            invested = sum(int(UPGRADES[key]['base_cost'] * 1.6**level) for level in range(self.upgrades[key]))
            eligible = self.safety_expert and self.maintenance >= 80 and self.safety_score >= 75
        elif key == 'woodshop':
            invested = sum(
                round(SHOP_TYPES['carpentry']['base_cost'] * 1.6**level)
                for level in range(self.shop_levels['carpentry'] - 1)
            )
            eligible = self.safety_score >= 70 and any(j['type'] == 'wood_launch' for j in self.completed)
        else:
            invested = sum(int(UPGRADES['bay']['base_cost'] * 1.6**level) for level in range(self.upgrades['bay']))
            eligible = self.stats['delivered'] >= 3 and self.reputation >= 70 and self.environment_score >= 70
        claimed = key in self.claimed_grants
        amount = round(min(spec['cap'], invested * spec['rate']), 2)
        compliant = self.environment_score >= ENVIRONMENT_LIMIT and not self.inspection['deadline']
        available = bool(self._check_open() and amount > 0 and eligible and not claimed and compliant)
        return dict(
            available=available, claimed=claimed, amount=amount, invested=invested, requirement=spec['requirement']
        )

    def claim_grant(self, key):
        """Receive an available support grant."""
        if key not in SUPPORT_PROGRAMS:
            return False, localized_text('compliance.claim_grant.1')
        status = self.grant_status(key)
        if not status['available']:
            return False, localized_text('compliance.claim_grant.2')
        self.claimed_grants.append(key)
        self._money(status['amount'])
        self.protection_totals['grants'] = round(self.protection_totals['grants'] + status['amount'], 2)
        text = f'{SUPPORT_PROGRAMS[key]["label"]} grant approved. Received {format_euros(status["amount"], 2)}.'
        self._protection_event('grant', text, status['amount'])
        self.check_mode_outcome()
        return True, text

    def _protection_consistent(self):
        def number(v, low=0, high=1.0e15):
            return type(v) in (int, float) and math.isfinite(v) and low <= v <= high

        def integer(v, low=0, high=10**10):
            return type(v) is int and low <= v <= high

        if type(self.safety_expert) is not bool or not integer(self.guard_count, 0, 2):
            return False
        if not isinstance(self.cameras, dict) or set(self.cameras) != {'installed', 'enabled'}:
            return False
        if any(type(v) is not bool for v in self.cameras.values()) or (
            self.cameras['enabled'] and not self.cameras['installed']
        ):
            return False
        t = self.safety_training
        if not isinstance(t, dict) or set(t) != {'trained', 'valid_until', 'enrolled', 'course_until'}:
            return False
        for roster in ('trained', 'enrolled'):
            if not isinstance(t[roster], dict) or set(t[roster]) != set(ROLES):
                return False
            if not all(integer(v, 0, self.specialists[k]) for k, v in t[roster].items()):
                return False
        if not integer(t['valid_until'], 0, self.day + 60) or not integer(t['course_until'], 0, self.day + 2):
            return False
        if bool(t['course_until']) != bool(sum(t['enrolled'].values())):
            return False
        if not integer(self.last_theft_day, 0, self.day) or not number(self.loan_rate, 0, 0.01):
            return False
        fields = {'training_cost', 'training_days', 'thefts', 'theft_loss', 'staff_cost', 'grants'}
        if not isinstance(self.protection_totals, dict) or set(self.protection_totals) != fields:
            return False
        if not all(number(v) for v in self.protection_totals.values()):
            return False
        if not integer(self.protection_totals['thefts']) or not integer(self.protection_totals['training_days']):
            return False
        i = self.inspection
        fields = {'warned', 'deadline', 'fines', 'total', 'closed'}
        if (
            not isinstance(i, dict)
            or not fields <= set(i)
            or set(i) - fields - {'legal_appeal_used', 'legal_fines', 'pr_grace_days'}
        ):
            return False
        if type(i['warned']) is not bool or type(i['closed']) is not bool or not integer(i['fines'], 0, 3):
            return False
        grace = i.get('pr_grace_days', 0)
        if 'pr_grace_days' in i and (not integer(grace, 1, 3) or not i['deadline'] or i.get('legal_appeal_used')):
            return False
        if not integer(i['deadline'], 0, self.day + CORRECTION_DAYS + grace) or i['closed'] != (i['fines'] == 3):
            return False
        if i['deadline'] and (not i['warned'] or i['closed']):
            return False
        if 'legal_appeal_used' in i and i['legal_appeal_used'] is not True:
            return False
        recorded = i.get('legal_fines', [])
        if not isinstance(recorded, list) or len(recorded) > i['fines']:
            return False
        grades = {}
        for record in recorded:
            if not isinstance(record, dict) or set(record) != {'index', 'grade'}:
                return False
            index, grade = record['index'], record['grade']
            if (
                not integer(index, 0, i['fines'] - 1)
                or index in grades
                or not isinstance(grade, str)
                or grade not in ADMIN_GRADES
            ):
                return False
            grades[index] = grade
        total = sum(self._negotiated_environment_fine(index, grades.get(index)) for index in range(i['fines']))
        if i['total'] != round(total, 2):
            return False
        if not isinstance(self.claimed_grants, list) or len(self.claimed_grants) > len(SUPPORT_PROGRAMS):
            return False
        if any(not isinstance(k, str) or k not in SUPPORT_PROGRAMS for k in self.claimed_grants) or len(
            set(self.claimed_grants)
        ) != len(self.claimed_grants):
            return False
        if not isinstance(self.protection_events, list) or len(self.protection_events) > 120:
            return False
        day = 0
        for e in self.protection_events:
            if not isinstance(e, dict) or set(e) != {'day', 'kind', 'text', 'amount', 'resource', 'quantity'}:
                return False
            if not integer(e['day'], day, self.day) or not isinstance(e['text'], str) or len(e['text']) > 500:
                return False
            if e['kind'] not in ('training', 'staff', 'theft', 'warning', 'compliance', 'fine', 'grant', 'protest'):
                return False
            if not number(e['amount']) or not integer(e['quantity']) or e['resource'] not in ('', *RESOURCE_INFO):
                return False
            day = e['day']
        return True
