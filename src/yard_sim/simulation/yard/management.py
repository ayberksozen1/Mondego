"""Office staff and leadership: administrative roles and grades, their wages and
effects, the CEO and the leadership strategy.
"""

import copy
import math

from yard_sim.catalogs.contracts import CASH_PROJECTION_DAYS
from yard_sim.catalogs.facilities import BUILDINGS, SUPPORT_BUILDINGS, UPGRADES, YARD_CAPACITY_TIERS
from yard_sim.catalogs.management import (
    ADMIN_GRADES,
    ADMIN_ROLES,
    IT_EFFICIENCY_BONUS,
    IT_SECURITY_LOSS_REDUCTION,
    IT_SECURITY_RISK_REDUCTION,
    LAWYER_ACCIDENT_RECOVERY,
    LEADERSHIP_ACTIONS,
    LEADERSHIP_MAINTENANCE_LABELS,
    LEADERSHIP_MODE_LABELS,
    LEADERSHIP_PREFIXES,
    LEADERSHIP_STRATEGY_LABELS,
    PR_REPUTATION_SHIFTS,
)
from yard_sim.catalogs.policies import POLICY_LABELS
from yard_sim.catalogs.safety import EQUIPMENT_WARNING_THRESHOLD, SAFETY_WARNING_THRESHOLD
from yard_sim.catalogs.suppliers import SUPPLY_AUTOMATION_MAX
from yard_sim.catalogs.sustainability import GREEN_INSTALLATIONS
from yard_sim.catalogs.workshops import SHOP_TYPES
from yard_sim.presentation.labels import format_euros, format_number
from yard_sim.resources import localized_text


class ManagementOperations:
    """`Game` mixin for office staff and leadership."""

    @staticmethod
    def _new_admin_delegation():
        return dict(crew=False, purchases=False, crane=False, limit=0)

    def admin_employed(self, role):
        """Return whether an administrative position is filled."""
        return isinstance(role, str) and self.admin_staff.get(role, False)

    def admin_experience_factor(self, role):
        """Return the grade effect of an administrative position, 0.0 when it is vacant."""
        if not self.admin_employed(role):
            return 0.0
        return ADMIN_GRADES[self.admin_grades.get(role, 'specialist')]['effect']

    def lawyer_accident_cost(self):
        """Return the legal cost of an accident after the lawyer's reduction."""
        reduction = LAWYER_ACCIDENT_RECOVERY * self.admin_experience_factor('lawyer')
        return round(1500 * (1 - reduction), 2) if reduction else 1500

    def it_security_effects(self):
        """Return the cyber risk and loss reductions the IT specialist provides."""
        strength = self.admin_experience_factor('it_specialist')
        return dict(
            risk_reduction=IT_SECURITY_RISK_REDUCTION * strength, loss_reduction=IT_SECURITY_LOSS_REDUCTION * strength
        )

    def it_efficiency_bonus(self):
        """Return the production bonus the IT specialist provides."""
        return IT_EFFICIENCY_BONUS * self.admin_experience_factor('it_specialist')

    def _advance_community_outreach(self):
        if not self.admin_employed('public_relations') or self.strike or self.protest_active or not self._check_open():
            return
        self.public_relations_shifts += 1
        if self.public_relations_shifts == PR_REPUTATION_SHIFTS:
            self.public_relations_shifts = 0
            if self.reputation < 100:
                self.reputation += 1
                self._log('The public relations specialist completed a week of community outreach. Reputation +1.')

    def admin_salary(self, role, grade=None, *, indexed=True):
        """Return the daily salary of an administrative position, at its current grade by default.

        Returns 0 for an unknown role or grade, or a vacant position without a grade; `indexed` applies payroll
        inflation.
        """
        if not isinstance(role, str) or role not in ADMIN_ROLES:
            return 0
        if grade is None:
            if not self.admin_employed(role):
                return 0
            grade = self.admin_grades.get(role, 'specialist')
        if not isinstance(grade, str) or grade not in ADMIN_GRADES:
            return 0
        base = round(ADMIN_ROLES[role]['salary'] * ADMIN_GRADES[grade]['salary'])
        return self.inflated_wage(base) if indexed else base

    def admin_payroll_daily(self):
        """Return the daily payroll of the administrative staff."""
        return sum(self.admin_salary(role) for role in self.admin_staff)

    def hire_admin(self, role, grade='specialist'):
        """Fill a vacant administrative position at a grade, paying one day's salary up front."""
        if not self._check_open():
            return False, localized_text('admin.hire.closed')
        if not isinstance(role, str) or role not in ADMIN_ROLES:
            return False, localized_text('admin.role.invalid')
        if not isinstance(grade, str) or grade not in ADMIN_GRADES:
            return False, localized_text('admin.grade.invalid')
        if self.admin_employed(role):
            return False, localized_text('admin.hire.occupied')
        salary = self.admin_salary(role, grade, indexed=False)
        if self.cash < salary:
            return False, localized_text('admin.hire.funds')
        self._money(-salary)
        self.admin_staff[role] = True
        self.admin_grades[role] = grade
        message = localized_text('admin.hire.success').format(role=ADMIN_ROLES[role]['label'])
        self._log(message)
        return True, message

    def change_admin_grade(self, role, grade):
        """Replace an administrator with one of another grade, paying one day's salary up front."""
        if not self._check_open():
            return False, localized_text('admin.hire.closed')
        if not self.admin_employed(role):
            return False, localized_text('admin.release.empty')
        if not isinstance(grade, str) or grade not in ADMIN_GRADES:
            return False, localized_text('admin.grade.invalid')
        if self.admin_grades[role] == grade:
            return False, localized_text('admin.grade.same')
        salary = self.admin_salary(role, grade, indexed=False)
        if self.cash < salary:
            return False, localized_text('admin.hire.funds')
        self._money(-salary)
        self.admin_grades[role] = grade
        message = localized_text('admin.grade.replaced').format(
            role=ADMIN_ROLES[role]['label'], grade=ADMIN_GRADES[grade]['label']
        )
        self._log(message)
        return True, message

    def release_admin(self, role):
        """Release an administrator, returning their delegated duties to manual control."""
        if not self._check_open():
            return False, localized_text('admin.hire.closed')
        if not self.admin_employed(role):
            return False, localized_text('admin.release.empty')
        grade, wage = self.admin_grades[role], self.admin_salary(role)
        self.admin_staff[role] = False
        if role in self.leadership_modes:
            self.leadership_modes[role] = 'limited'
        if role == 'ceo':
            self.leadership_budget = 0
        self.admin_grades.pop(role, None)
        if role == 'operations_manager':
            self.management_delegation = self._new_admin_delegation()
        message = localized_text('admin.release.success').format(role=ADMIN_ROLES[role]['label'])
        self._log(message)
        if role == 'quality_controller':
            self._rebook_overflow_inspections()
        return True, self._register_labor_dismissal('admin', role, grade, wage, message)

    def set_ceo_confirmation(self, enabled):
        """Switch the CEO's alerts on risky decisions on or off."""
        if type(enabled) is not bool or not self.admin_employed('ceo') or not self._check_open():
            return False, localized_text('admin.ceo.unavailable')
        self.ceo_confirmation = enabled
        return True, localized_text('admin.ceo.guard_on') if enabled else localized_text('admin.ceo.guard_off')

    def _admin_consistent(self):
        if (
            type(self.public_relations_shifts) is not int
            or not 0 <= self.public_relations_shifts < PR_REPUTATION_SHIFTS
        ):
            return False
        if (
            type(self.health_program_shifts) is not int
            or not 0 <= self.health_program_shifts < self.HEALTH_PROGRAM_SHIFTS
        ):
            return False
        return (
            isinstance(self.admin_staff, dict)
            and set(self.admin_staff) == set(ADMIN_ROLES)
            and all(type(active) is bool for active in self.admin_staff.values())
            and isinstance(self.admin_grades, dict)
            and set(self.admin_grades) == {role for role, active in self.admin_staff.items() if active}
            and all(isinstance(grade, str) and grade in ADMIN_GRADES for grade in self.admin_grades.values())
            and type(self.ceo_confirmation) is bool
        )

    @staticmethod
    def _leadership_defaults():
        return dict(
            leadership_modes={'ceo': 'limited', 'operations_manager': 'limited'},
            ceo_strategy='profit',
            leadership_budget=0,
        )

    def leadership_mode(self, role):
        """Return a leader's delegation mode, 'manual' when the position is vacant."""
        return self.leadership_modes.get(role, 'manual') if self.admin_employed(role) else 'manual'

    def set_leadership_mode(self, role, mode):
        """Set how much a leader decides alone: 'manual', 'limited' or 'full'."""
        if (
            not self._check_open()
            or not isinstance(role, str)
            or role not in self.leadership_modes
            or not self.admin_employed(role)
            or mode not in ('manual', 'limited', 'full')
        ):
            return False, localized_text('leadership.invalid')
        self.leadership_modes[role] = mode
        message = localized_text('leadership.saved').format(
            role=ADMIN_ROLES[role]['label'], mode=LEADERSHIP_MODE_LABELS[mode]
        )
        self._log(message)
        return True, message

    def set_ceo_strategy(self, strategy):
        """Set the CEO's strategy: profit, safety or environment."""
        if (
            not self.admin_employed('ceo')
            or not self._check_open()
            or strategy not in ('profit', 'safety', 'environment')
        ):
            return False, localized_text('leadership.invalid')
        self.ceo_strategy = strategy
        message = localized_text('leadership.strategy_saved').format(strategy=LEADERSHIP_STRATEGY_LABELS[strategy])
        self._log(message)
        return True, message

    def set_leadership_budget(self, limit):
        """Set the CEO's daily spending limit in euros."""
        if not self.admin_employed('ceo') or not self._check_open():
            return False, localized_text('leadership.invalid')
        if type(limit) is not int or not 0 <= limit <= SUPPLY_AUTOMATION_MAX:
            return False, localized_text('leadership.invalid_budget')
        self.leadership_budget = limit
        return True, localized_text('leadership.budget_saved').format(limit=format_number(limit))

    def _leadership_consistent(self):
        return (
            isinstance(self.leadership_modes, dict)
            and set(self.leadership_modes) == {'ceo', 'operations_manager'}
            and all(mode in ('manual', 'limited', 'full') for mode in self.leadership_modes.values())
            and self.ceo_strategy in ('profit', 'safety', 'environment')
            and type(self.leadership_budget) is int
            and 0 <= self.leadership_budget <= SUPPLY_AUTOMATION_MAX
        )

    def leadership_latest(self, role):
        """Return a copy of the latest log entry by the CEO or operations manager, or None."""
        if role not in ('ceo', 'operations_manager'):
            return None
        prefix = LEADERSHIP_PREFIXES[role] + ' · '
        return next((row.copy() for row in reversed(self.log) if row['text'].startswith(prefix)), None)

    def _leadership_log(self, role, action, **values):
        name = LEADERSHIP_PREFIXES[role]
        detail = LEADERSHIP_ACTIONS[action].format(**values)
        self._log(f'{name} · {detail}')

    def _leadership_cash_headroom(self):
        projected, reserve = self._ceo_reserve()
        return max(0.0, round(min(self.cash, projected) - reserve, 2))

    def _leadership_maintenance(self, role, limit):
        if not self.has_next_playable_shift():
            return 0
        experience = self.admin_experience_factor('operations_manager') if role == 'operations_manager' else 1.0
        margin = max(0, round(10 * (experience - 1)))
        for candidate in self.maintenance_group_candidates(margin=margin):
            cost = candidate['cost']
            if cost > limit:
                continue
            group, day = candidate['group'], candidate['day']
            ok, _ = self.plan_maintenance_group(group, day)
            if ok:
                label = LEADERSHIP_MAINTENANCE_LABELS[group]
                self._leadership_log(role, 'maintenance', asset=label, day=day, cost=format_number(cost))
                return cost
        return 0

    def _leadership_adopt_policy(self, domain, mode, limit):
        if getattr(self, domain) == mode:
            return False
        candidate = copy.copy(self)
        setattr(candidate, domain, mode)
        extra_daily = max(0.0, candidate.daily_cost() - self.daily_cost())
        cost = round(extra_daily * CASH_PROJECTION_DAYS, 2)
        if cost > limit or candidate._leadership_cash_headroom() <= 0:
            return False
        ok, _ = self.set_policy(domain, mode)
        if ok:
            self._leadership_log('ceo', domain, policy=POLICY_LABELS[domain][mode])
        return ok

    def _leadership_profit_contract(self, limit):
        # The quotation for one new order does not schedule several active projects against each other.
        if (
            not self.has_next_playable_shift()
            or self.jobs
            or not self.offers
            or self.safety == 'reduced'
            or (self.safety_ledger and self.safety_ledger[-1]['day'] == self.day and self.safety_ledger[-1]['incident'])
        ):
            return False
        factor = self.admin_experience_factor('ceo')
        if factor <= 0:
            return False
        min_slack = max(2, math.ceil(4 / factor))
        choices = []
        purchase_limit = self.effective_supply_automation_limit()
        for offer in self.offers:
            projection = self.offer_projection(offer['id'])
            if (
                not projection
                or projection['blockers']
                or projection['risk'] != 'low'
                or projection['slack'] < min_slack
                or projection['profit'] < 0.10 * offer['price']
            ):
                continue
            delivery = projection['delivery_day']
            if self.timed_session and (delivery is None or not self.arrival_within_session(delivery)):
                continue
            procurement = sum(quote['total'] for _, _, quote in self.material_lot_quotes(projection['shortages']))
            survey = projection['signed_numbers']['survey']
            if procurement > purchase_limit or round(procurement + survey, 2) > limit:
                continue
            choices.append((projection['profit'], projection['slack'], -offer['id'], offer))
        if not choices:
            return False
        profit, _, _, offer = max(choices)
        ok, _ = self.accept_offer(offer['id'])
        if ok:
            self._leadership_log('ceo', 'contract', id=offer['id'], name=offer['name'], profit=format_euros(profit))
        return ok

    def _advance_leadership(self):
        # End-of-shift commitments use the realised balance after payroll and events.
        manager_full = self.leadership_mode('operations_manager') == 'full'
        if self.operation_stop_reason():
            # Independent warehouse automation keeps its existing scope during a pause.
            self._advance_supply_automation()
            return
        manager_budget = self.management_purchase_limit()
        maintenance_spent = 0
        if (manager_full and manager_budget) or (self.leadership_mode('ceo') == 'full' and self.leadership_budget):
            for group in ('crane', 'workshop', 'site'):
                maintenance = self.maintenance_group_view(group)
                if maintenance['service_day'] == self.day:
                    maintenance_spent += maintenance['cost']
        planned_by_ceo = 0
        if self.leadership_mode('ceo') == 'full' and self.leadership_budget:
            allowance = min(max(0, self.leadership_budget - maintenance_spent), self._leadership_cash_headroom())
            if self.ceo_strategy == 'safety':
                if not self._leadership_adopt_policy('safety', 'normal', allowance):
                    planned_by_ceo = self._leadership_maintenance('ceo', allowance)
            elif self.ceo_strategy == 'environment':
                if self.environment == 'reduced' or self.environment_score < 70:
                    self._leadership_adopt_policy('environment', 'restoration', allowance)
            else:
                self._leadership_profit_contract(allowance)

        if not manager_full or not manager_budget:
            self._advance_supply_automation()
            return
        allowance = min(max(0, manager_budget - maintenance_spent), self._leadership_cash_headroom())
        planned_by_manager = 0 if planned_by_ceo else self._leadership_maintenance('operations_manager', allowance)
        # Commit maintenance when it is booked, although the game charges on the effective date.
        # The cash forecast also includes booked work, so the cash reserve is checked again.
        remaining = min(allowance - planned_by_manager, self._leadership_cash_headroom())
        self._advance_supply_automation(limit_override=max(0, math.floor(remaining)))
        status = self.supply_automation
        if status['last_day'] == self.day and status['ordered']:
            spent = sum(row['total'] for row in status['ordered'])
            self._leadership_log(
                'operations_manager', 'purchase', count=len(status['ordered']), cost=format_number(spent, 2)
            )

    def _ceo_reserve(self):
        forecast = self.daily_cash_projection()
        balances = [self.cash, *(row['balance'] for row in forecast['rows'])]
        return min(balances), round(self.daily_cost() * 3, 2)

    def ceo_recommendations(self):
        """Calendar and financing advice is derived without making transactions."""
        if self.leadership_mode('ceo') == 'manual' or not self._check_open():
            return []
        advice = []
        balance, reserve = self._ceo_reserve()
        if balance < reserve:
            advice.append(
                dict(
                    message=localized_text('admin.ceo.cash_advice').format(
                        balance=format_euros(balance), reserve=format_euros(reserve)
                    ),
                    action='cash',
                )
            )
        if self.safety_score < SAFETY_WARNING_THRESHOLD or self.safety == 'reduced':
            advice.append(
                dict(
                    message=localized_text('admin.ceo.safety_advice').format(score=format_number(self.safety_score)),
                    action='safety',
                )
            )
        if self.maintenance < EQUIPMENT_WARNING_THRESHOLD and not self.maintenance_plan:
            advice.append(
                dict(
                    message=localized_text('admin.ceo.maintenance_advice').format(
                        condition=format_number(self.maintenance)
                    ),
                    action='maintenance',
                )
            )
        if self.crane_shift_conflict():
            advice.append(dict(message=localized_text('admin.ceo.crane_advice'), action='crane'))
        if due := next(
            (
                job
                for job in sorted(self.jobs, key=lambda row: (row['due'], row['id']))
                if job['due'] <= self.day + 2 and not self.spec_can_deliver(job)
            ),
            None,
        ):
            advice.append(
                dict(
                    message=localized_text('admin.ceo.due_advice').format(job=due['name'], day=due['due']),
                    action='project',
                    job_id=due['id'],
                )
            )
        if not self.jobs and self.offers:
            advice.append(dict(message=localized_text('admin.ceo.market_advice'), action='offers'))
        if self.ceo_strategy == 'environment' and (self.environment_score < 70 or self.environment == 'reduced'):
            advice.insert(
                0,
                dict(
                    message=localized_text('leadership.environment_advice').format(
                        score=format_number(self.environment_score)
                    ),
                    action='environment',
                ),
            )
        elif self.ceo_strategy == 'safety':
            advice.sort(key=lambda row: row['action'] not in ('safety', 'maintenance'))
        return advice[:3]

    def _ceo_investment_cost(self, action, args):
        key = args[0] if args else None
        if not isinstance(key, str):
            return 0
        if action == 'buy_yard_capacity' and key in YARD_CAPACITY_TIERS and not self._facility_order('capacity', key):
            tier = self.yard_capacity_levels[key] + 1
            options = YARD_CAPACITY_TIERS[key]
            return options[tier]['cost'] if tier < len(options) else 0
        if action == 'build_support' and key in SUPPORT_BUILDINGS:
            state, levels = self.support_buildings[key], SUPPORT_BUILDINGS[key]['levels']
            return levels[state['level']]['cost'] if not state['ready_day'] and state['level'] < len(levels) else 0
        if action == 'buy_green' and key in GREEN_INSTALLATIONS and not self.green[key]['ordered_day']:
            return GREEN_INSTALLATIONS[key]['cost']
        if (
            action == 'upgrade_building'
            and key in BUILDINGS
            and self.buildings[key] < BUILDINGS[key]['max_level']
            and not self._facility_order('building', key)
        ):
            return self.building_cost(key)
        if (
            action == 'upgrade_shop'
            and key in SHOP_TYPES
            and self.shop_levels[key] < 3
            and not self._facility_order('shop', key)
        ):
            return self.shop_cost(key)
        if (
            action == 'buy_upgrade'
            and key in UPGRADES
            and self.upgrades[key] < UPGRADES[key]['max_level']
            and not (key == 'bay' and self._facility_order('berth', key))
        ):
            return self.upgrade_cost(key)
        return 0

    def ceo_decision_warning(self, action, *args, **kwargs):
        """Return the CEO's warning about a player action, or None when there is nothing to warn about.

        The CEO warns about reduced safety, loss-making or late contracts and investments that leave cash below the
        reserve.
        """
        if self.leadership_mode('ceo') == 'manual' or not self.ceo_confirmation or not self._check_open():
            return None
        if action == 'set_policy' and args == ('safety', 'reduced') and self.safety != 'reduced':
            return dict(message=localized_text('admin.ceo.warn_safety'), action='safety')
        if action == 'accept_offer' and args:
            offer_id = args[0]
            offer = self._live_offer(offer_id)
            if offer is None:
                return None
            refit = bool(offer.get('refit'))
            if (
                not self.hull_fits(offer['type'], refit=refit)
                or self._offer_start_bay(offer['type'], refit=refit) is None
            ):
                return None
            projection = self.offer_projection(offer_id, **kwargs)
            if not projection:
                return None
            profit, slack = projection['profit'], projection['slack']
            if profit is not None and profit < 0:
                warning = localized_text('admin.ceo.warn_margin').format(loss=format_number(-profit))
            elif slack is not None and slack < 0:
                warning = localized_text('admin.ceo.warn_delivery').format(delay=-slack)
            elif projection['blockers']:
                warning = localized_text('admin.ceo.warn_blocker').format(reason=projection['blockers'][0])
            else:
                return None
            return dict(message=warning, action='terms', job_id=offer_id)
        price = self._ceo_investment_cost(action, args)
        if price < 15000 or price > self.cash:
            return None
        balance, reserve = self._ceo_reserve()
        if balance - price >= reserve:
            return None
        return dict(
            message=localized_text('admin.ceo.warn_cash').format(
                balance=format_euros(balance - price), reserve=format_euros(reserve)
            ),
            action='cash',
        )
