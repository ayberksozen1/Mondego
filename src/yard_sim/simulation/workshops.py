"""Workshops and project staffing: trades and career grades, naval architects and
project specialists, their hiring, assignment and wages.
"""

import random

from yard_sim.catalogs.engineering import superyacht_quality_checks
from yard_sim.catalogs.facilities import CIVIL_SUBMERSIBLES, NAVAL_SUBMARINE_TYPE
from yard_sim.catalogs.management import ADMIN_ERROR_FACTOR
from yard_sim.catalogs.suppliers import SUPPLY_AUTOMATION_MAX
from yard_sim.catalogs.sustainability import SALARY_LEVELS
from yard_sim.catalogs.trades import ROLES
from yard_sim.catalogs.vessels import BOAT_TYPES, FLOATING_HOMES
from yard_sim.catalogs.workshops import (
    CAREER_ORDER,
    CAREER_TIERS,
    ENGINEER_DAILY_WAGE,
    ENGINEER_LIMIT,
    ENGINEER_RECRUITMENT_COST,
    PROJECT_SPECIALIST_LIMIT,
    PROJECT_SPECIALIST_ROLES,
    SHOP_TYPES,
    YACHT_DESIGN_TEAM_MIN_LENGTH,
)
from yard_sim.presentation.labels import format_euros, format_number, lowercase
from yard_sim.resources import localized_text
from yard_sim.simulation.yard.crew_dispatch import CrewDispatchOperations


class WorkshopOperations(CrewDispatchOperations):
    """`Game` mixin for workshops, career staff and project specialists."""

    def _init_workshops(self):
        self.interns = dict.fromkeys(ROLES, 0)
        self.career_staff = {role: dict(graduate=0, senior=0) for role in ROLES}
        self.engineers = 1
        self.auto_crew_enabled = False
        self.experience = dict.fromkeys(ROLES, 62.0)
        self.backup_roles = dict.fromkeys(ROLES, False)
        self.training_day = dict.fromkeys(ROLES, 0)
        self.temporary_staff, self.absences = [], []
        self.attendance_totals = dict(absence_days=0, temporary_cost=0, errors=0, training_cost=0)
        self.shop_levels = dict.fromkeys(SHOP_TYPES, 1)
        self.shop_usage = {key: [] for key in SHOP_TYPES}
        self.shop_waits = dict.fromkeys(SHOP_TYPES, 0)
        self.shop_reservations = dict.fromkeys(SHOP_TYPES, 0)
        self.deferred_jobs, self.shift_errors = {}, []

    def career_counts(self, role):
        """The number of interns, specialists, graduates and seniors employed in a trade."""
        tracked = self.career_staff[role]
        interns = self.interns[role]
        specialists = self.specialists[role] - interns - sum(tracked.values())
        return dict(intern=interns, specialist=specialists, **tracked)

    def role_career_tiers(self, role):
        """The career tier of each worker in a trade, in the order they are assigned to jobs."""
        counts = self.career_counts(role)
        return [tier for tier in CAREER_ORDER for _ in range(counts[tier])]

    def free_career_counts(self, role):
        """The number of unassigned workers of a trade in each career tier."""
        assigned = sum(job['crew'][role] for job in self.jobs)
        # The same ordering assigns the earliest jobs the most experienced staff.
        free = self.role_career_tiers(role)[assigned:]
        return {tier: free.count(tier) for tier in CAREER_TIERS}

    def free_engineers(self):
        """The number of naval architects not assigned to a job."""
        return self.engineers - sum(j['engineer'] for j in self.jobs)

    def engineer_wage(self, *, day=None):
        """The daily wage of a naval architect under the current pay policy, on a day (today by default)."""
        return self.inflated_wage(ENGINEER_DAILY_WAGE * SALARY_LEVELS[self.salary_policy]['factor'], day)

    def project_engineering_staffed(self, job):
        """Whether a naval architect is assigned to the job."""
        return job.get('engineer', False)

    project_specialists = None

    @staticmethod
    def _yacht_project_type(kind):
        return kind in ('yacht', 'sailing_cat_19', 'gulet_31', 'classic_yacht_47') or kind.startswith(
            ('motor_yacht_', 'superyacht_', 'sailing_yacht_')
        )

    def _big_yacht_build(self, job):
        kind = job['type']
        return (
            not job.get('refit')
            and self._yacht_project_type(kind)
            and BOAT_TYPES[kind]['length'] >= YACHT_DESIGN_TEAM_MIN_LENGTH
        )

    def big_yacht_preflight(self, job):
        """Apply the design team from the first hull shift on eligible new contracts."""
        return (
            self.PROJECT_SPECIALTIES_ENABLED
            and self._big_yacht_build(job)
            and ('accepted_day' not in job or job.get('yacht_preflight') is True)
        )

    def _project_specialist_phases(self, job):
        kind = job['type']
        length = BOAT_TYPES[kind]['length']
        yacht = self._yacht_project_type(kind)
        cabin = yacht or kind in FLOATING_HOMES
        powered = bool(self.propulsion_kit(job)[0])
        if job.get('refit'):
            scope = job.get('refit_survey', {})
            mechanics = powered and scope.get('defect') in ('mechanical', 'electrical')
            phase = {}
            if mechanics:
                phase['mechanical'] = 1
            if yacht:
                phase['interior'] = 1
            return {2: phase} if phase else {}
        phases = {}
        if length >= 12 or kind in CIVIL_SUBMERSIBLES or kind == NAVAL_SUBMARINE_TYPE:
            phases[0] = {'industrial_design': 1}
        if self.big_yacht_preflight(job):
            phases[0]['interior'] = 1
        if powered:
            phases[1] = {'mechanical': 2 if length >= 32 else 1}
        if cabin:
            phases[2] = {'interior': 2 if length >= 32 else 1}
        return phases

    def project_requirements(self, job, stage=None):
        """Dedicated staff needed in the selected phase of a new contract."""
        if not self.PROJECT_SPECIALTIES_ENABLED or 'specialty_staff' not in job:
            return {}
        phase = job['stage'] if stage is None else stage
        return self._project_specialist_phases(job).get(phase, {})

    def free_project_specialists(self, role):
        """The number of employed project specialists of a role not assigned to a job."""
        employed = (self.project_specialists or {}).get(role, 0)
        return employed - sum(job.get('specialty_staff', {}).get('assigned', {}).get(role, 0) for job in self.jobs)

    def project_specialist_wage(self, role, *, day=None):
        """The daily wage of a project specialist role under the current pay policy, on a day (today by default)."""
        return self.inflated_wage(
            PROJECT_SPECIALIST_ROLES[role]['wage'] * SALARY_LEVELS[self.salary_policy]['factor'], day
        )

    @staticmethod
    def _project_specialist_shortfall(required, assigned):
        return {
            role: count - assigned.get(role, 0) for role, count in required.items() if assigned.get(role, 0) < count
        }

    def project_staffing(self, job):
        """The specialists a job needs now, over its build and from now on, with those assigned and missing."""
        state = job.get('specialty_staff', {})
        assigned = state.get('assigned', {})
        requirements = self.project_requirements(job)
        phases = self._project_specialist_phases(job) if state else {}
        planned = (
            {
                role: max((phase.get(role, 0) for phase in phases.values()), default=0)
                for role in PROJECT_SPECIALIST_ROLES
            }
            if state
            else {}
        )
        remaining = {
            role: max((needs.get(role, 0) for phase, needs in phases.items() if phase >= job['stage']), default=0)
            for role in planned
        }
        return dict(
            required=requirements,
            planned=planned,
            remaining=remaining,
            assigned=assigned.copy(),
            missing=self._project_specialist_shortfall(requirements, assigned),
        )

    def _missing_project_specialists(self, job):
        if 'specialty_staff' not in job or self._crane_action(job) == 'launch':
            return {}
        assigned = job['specialty_staff']['assigned']
        return self._project_specialist_shortfall(self.project_requirements(job), assigned)

    def _project_specialist_blocker(self, job, missing=None):
        if missing is None:
            missing = self._missing_project_specialists(job)
        if not missing:
            return ''
        details = ', '.join(f'{count} × {PROJECT_SPECIALIST_ROLES[role]["label"]}' for role, count in missing.items())
        if job['stage'] == 0 and self.big_yacht_preflight(job):
            return localized_text('staff.yacht_start_needed').format(roles=details)
        return localized_text('staff.missing').format(roles=details)

    def offer_specialty_shortages(self, offer):
        """The extra project specialists of each role an offer would need beyond those free."""
        if not self.PROJECT_SPECIALTIES_ENABLED:
            return {}
        phases = self._project_specialist_phases(offer)
        return {
            role: count - self.free_project_specialists(role)
            for needs in phases.values()
            for role, count in needs.items()
            if count > self.free_project_specialists(role)
        }

    def project_specialist_roster(self, role):
        """Return current staffing, costs and employment blockers for a role."""
        if type(role) is not str or role not in PROJECT_SPECIALIST_ROLES:
            return None
        spec = PROJECT_SPECIALIST_ROLES[role]
        total = (self.project_specialists or {}).get(role, 0)
        idle = self.free_project_specialists(role)
        at_limit = total >= PROJECT_SPECIALIST_LIMIT
        can_staff = self.PROJECT_SPECIALTIES_ENABLED and self._check_open()
        hire_blocker, dismiss_blocker = '', ''
        if not can_staff:
            hire_blocker = 'unavailable'
        elif at_limit:
            hire_blocker = 'limit'
        elif self.cash < spec['hire']:
            hire_blocker = 'funds'
        if not can_staff or not idle:
            dismiss_blocker = 'unavailable'
        elif self.cash < spec['release']:
            dismiss_blocker = 'funds'
        return dict(
            label=spec['label'],
            total=total,
            idle=idle,
            at_limit=at_limit,
            hire_cost=spec['hire'],
            dismiss_cost=spec['release'],
            wage=self.project_specialist_wage(role),
            hire_blocker=hire_blocker,
            dismiss_blocker=dismiss_blocker,
        )

    def project_specialist_hire_reason(self, role, job_id=None):
        """The reason a project specialist cannot be hired, for a job when ``job_id`` is given, or an empty string."""
        roster = self.project_specialist_roster(role)
        blocker = roster['hire_blocker'] if roster else 'unavailable'
        if job_id is not None:
            job = self._job(job_id) if type(job_id) is int else None
            if not job:
                return localized_text('staff.unavailable')
            if self._check_open() and (reason := self.project_staffing_deadline_reason(job, role)):
                return reason
        if blocker:
            messages = {
                'unavailable': 'staff.unavailable',
                'limit': 'crew_and_workshops.hire_engineer.2',
                'funds': 'game.hire.4',
            }
            return localized_text(messages[blocker])
        return ''

    def hire_project_specialist(self, role, job_id=None):
        """Hire a project specialist of a role, paying the hiring fee."""
        if reason := self.project_specialist_hire_reason(role, job_id):
            return False, reason
        roster = self.project_specialist_roster(role)
        self._money(-roster['hire_cost'])
        self._add_project_specialist(role)
        message = localized_text('staff.joined').format(role=roster['label'])
        self._log(message)
        return True, message

    def _add_project_specialist(self, role):
        if self.project_specialists is None:
            self.project_specialists = dict.fromkeys(PROJECT_SPECIALIST_ROLES, 0)
        self.project_specialists[role] += 1

    def dismiss_project_specialist(self, role):
        """Dismiss an unassigned project specialist, paying severance; the dismissal may lead to a labor dispute."""
        roster = self.project_specialist_roster(role)
        if roster is None or roster['dismiss_blocker'] == 'unavailable':
            return False, localized_text('staff.no_available')
        if roster['dismiss_blocker'] == 'funds':
            return False, localized_text('staff.severance_funds')
        self._money(-roster['dismiss_cost'])
        self.project_specialists[role] -= 1
        message = localized_text('staff.dismissed').format(role=roster['label'])
        self._log(message)
        return True, self._register_labor_dismissal('project_specialist', role, '', roster['wage'], message)

    def project_specialist_assignment_blocker(self, job, role, delta=1):
        """Use the same phase and availability rules in the roster and on assignment."""
        if (
            not self.PROJECT_SPECIALTIES_ENABLED
            or not self._check_open()
            or not job
            or type(role) is not str
            or role not in PROJECT_SPECIALIST_ROLES
            or type(delta) is not int
            or delta not in (-1, 1)
            or 'specialty_staff' not in job
        ):
            return 'unavailable'
        count = job['specialty_staff']['assigned'].get(role, 0)
        if delta > 0:
            if self.project_staffing_deadline_reason(job, role):
                return 'deadline'
            if count >= self.project_staffing(job)['remaining'].get(role, 0):
                return 'not_needed'
            if self.free_project_specialists(role) < 1:
                return 'no_idle'
        elif count == 0:
            return 'unassigned'
        return ''

    def assign_project_specialist(self, job_id, role, delta=1):
        """Assign a free project specialist to a job (``delta`` 1) or withdraw one (``delta`` -1)."""
        job = self._job(job_id) if type(job_id) is int else None
        if blocker := self.project_specialist_assignment_blocker(job, role, delta):
            messages = {
                'unavailable': localized_text('staff.unavailable'),
                'not_needed': localized_text('staff.role_not_needed'),
                'no_idle': localized_text('staff.no_available'),
                'deadline': self.project_staffing_deadline_reason(job, role),
                'unassigned': localized_text('staff.no_assignment'),
            }
            return False, messages[blocker]
        return self._place_project_specialist(job, role, delta)

    def _place_project_specialist(self, job, role, delta):
        state = job['specialty_staff']
        count = state['assigned'].get(role, 0)
        if count + delta:
            state['assigned'][role] = count + delta
        else:
            state['assigned'].pop(role)
        state['automatic'].pop(role, None)
        if role not in state['manual']:
            state['manual'].append(role)
        message = localized_text('staff.project_counts').format(
            role=PROJECT_SPECIALIST_ROLES[role]['label'], count=count + delta
        )
        self._log(f'{job["name"]} · {message}')
        return True, message

    def project_hire_reason(self, job_id, department, role, tier='specialist'):
        """Validate both halves of project recruitment before spending the hiring fee."""
        job = self._job(job_id) if type(job_id) is int else None
        if not job or not isinstance(role, str):
            return localized_text('game.assign_workers.2')
        if department == 'trade':
            if job['status'] != 'active':
                return localized_text('game.assign_workers.2')
            if refusal := self._crew_limit_refusal(job, 1):
                return refusal
            return self.worker_hire_reason(role, tier, job_id)
        if department != 'engineering':
            return localized_text('game.hire.3')
        if role == 'engineer':
            if job['engineer']:
                return 'A naval architect is already assigned to this project.'
            return self.engineer_hire_reason(job_id)
        if reason := self.project_specialist_hire_reason(role, job_id):
            return reason
        blocker = self.project_specialist_assignment_blocker(job, role)
        if blocker == 'not_needed':
            return localized_text('staff.role_not_needed')
        if blocker and blocker != 'no_idle':
            return localized_text('staff.unavailable')
        return ''

    def hire_for_project(self, job_id, department, role, tier='specialist'):
        """Recruit into the requested department and place one person on this project."""
        if reason := self.project_hire_reason(job_id, department, role, tier):
            return False, reason
        job = self._job(job_id)
        if department == 'trade':
            hired, message = self.hire(role, tier, job_id)
            if hired:
                return self._place_trade_worker(job, role, 1)
        elif role == 'engineer':
            hired, message = self.hire_engineer(job_id)
            if hired:
                return self._place_engineer(job, True)
        else:
            hired, message = self.hire_project_specialist(role, job_id)
            if hired:
                return self._place_project_specialist(job, role, 1)
        return False, message

    def _release_phase_specialists(self, job, phase):
        if not (state := job.get('specialty_staff')):
            return
        phases = self._project_specialist_phases(job)
        future = {role for later, roles in phases.items() if later > phase for role in roles}
        for role in phases.get(phase, {}):
            if role in future:
                continue
            state['assigned'].pop(role, None)
            state['automatic'].pop(role, None)
            if role in state['manual']:
                state['manual'].remove(role)

    def _project_specialists_consistent(self):
        def counts(value, cap):
            return (
                isinstance(value, dict)
                and not set(value) - set(PROJECT_SPECIALIST_ROLES)
                and all(type(number) is int and 0 <= number <= cap for number in value.values())
            )

        roster = self.project_specialists
        if roster is not None and (
            not self.PROJECT_SPECIALTIES_ENABLED
            or not counts(roster, PROJECT_SPECIALIST_LIMIT)
            or set(roster) != set(PROJECT_SPECIALIST_ROLES)
        ):
            return False
        if any('specialty_staff' in row or 'yacht_preflight' in row for row in self.offers + self.completed):
            return False
        for job in self.jobs:
            if 'yacht_preflight' in job and (
                job['yacht_preflight'] is not True or not self._big_yacht_build(job) or 'specialty_staff' not in job
            ):
                return False
            if 'specialty_staff' not in job:
                continue
            state = job['specialty_staff']
            if (
                not self.PROJECT_SPECIALTIES_ENABLED
                or not isinstance(state, dict)
                or set(state) != {'assigned', 'automatic', 'manual'}
                or not counts(state['assigned'], 2)
                or not counts(state['automatic'], 2)
            ):
                return False
            manual = state['manual']
            if (
                not isinstance(manual, list)
                or any(type(role) is not str or role not in PROJECT_SPECIALIST_ROLES for role in manual)
                or len(manual) != len(set(manual))
                or set(manual) & state['automatic'].keys()
            ):
                return False
            plan = self.project_staffing(job)['planned']
            if any(not 0 < count <= plan.get(role, 0) for role, count in state['assigned'].items()) or any(
                not 0 < count <= state['assigned'].get(role, 0) for role, count in state['automatic'].items()
            ):
                return False
        return all(self.free_project_specialists(role) >= 0 for role in PROJECT_SPECIALIST_ROLES)

    def engineer_hire_reason(self, job_id=None):
        """The reason a naval architect cannot be hired, for a job when ``job_id`` is given, or an empty string."""
        if not self._check_open():
            return localized_text('crew_and_workshops.hire_engineer.1')
        if job_id is not None:
            job = self._job(job_id) if type(job_id) is int else None
            if not job:
                return localized_text('crew_and_workshops.hire_engineer.1')
            if reason := self.project_staffing_deadline_reason(job):
                return reason
        if self.engineers >= ENGINEER_LIMIT:
            return localized_text('crew_and_workshops.hire_engineer.2')
        if self.cash < ENGINEER_RECRUITMENT_COST:
            return localized_text('crew_and_workshops.hire_engineer.3')
        return ''

    def hire_engineer(self, job_id=None):
        """Hire a naval architect, paying the recruitment cost."""
        if reason := self.engineer_hire_reason(job_id):
            return False, reason
        self._money(-ENGINEER_RECRUITMENT_COST)
        self.engineers += 1
        message = localized_text('crew_and_workshops.hire_engineer.message.1')
        self._log(message)
        return True, message

    def hire_and_assign_engineer(self, job_id):
        """Put a naval architect on a project in one decision: a free one if the yard has one,
        otherwise a new hire. Nothing changes unless the architect ends up assigned."""
        job = self._job(job_id) if type(job_id) is int else None
        if not self._check_open() or not job:
            return False, localized_text('crew_and_workshops.assign_engineer.1')
        if job['engineer']:
            return False, localized_text('crew_and_workshops.assign_engineer.2')
        if reason := self.project_staffing_deadline_reason(job):
            return False, reason
        if self.free_engineers() <= 0:
            ok, message = self.hire_engineer(job_id)
            if not ok:
                return False, message
        return self.assign_engineer(job_id, True)

    def release_engineer(self):
        """Dismiss an unassigned naval architect, paying severance; the dismissal may lead to a labor dispute."""
        if not self._check_open() or not self.free_engineers():
            return False, localized_text('crew_and_workshops.release_engineer.1')
        if self.cash < 3500:
            return False, localized_text('crew_and_workshops.release_engineer.2')
        self._money(-3500)
        self.engineers -= 1
        message = localized_text('crew_and_workshops.release_engineer.message.1')
        self._log(message)
        return True, self._register_labor_dismissal('engineering', 'engineer', '', self.engineer_wage(), message)

    def engineer_assignment_locked(self, job):
        """Whether booked reviews, inspections or rework keep the job's naval architect assigned."""
        hull = job.get('hull_test', {})
        engineering = job['engineering']
        drawing = job.get('production_drawing', {})
        # A booked correction may still be waiting for an architect.
        audit_due = job['engineer'] and job.get('quality_audit', {}).get('due')
        return bool(
            drawing.get('review_day')
            or hull.get('test_due')
            or hull.get('repair_due')
            or audit_due
            or engineering['survey_due']
            or engineering['rework_until'] > self.day
        )

    def assign_engineer(self, job_id, assigned=True):
        """Assign a free naval architect to a job, or withdraw its architect when ``assigned`` is false."""
        job = self._job(job_id) if type(job_id) is int else None
        if not self._check_open() or not job or type(assigned) is not bool:
            return False, localized_text('crew_and_workshops.assign_engineer.1')
        if job['engineer'] == assigned:
            self._preserve_manual_crew(job, engineering=True)
            return True, localized_text('crew_and_workshops.assign_engineer.2')
        if assigned and (reason := self.project_staffing_deadline_reason(job)):
            return False, reason
        if assigned and self.free_engineers() <= 0:
            return False, localized_text('crew_and_workshops.assign_engineer.3')
        if not assigned and self.engineer_assignment_locked(job):
            return False, localized_text('crew_and_workshops.assign_engineer.4')
        return self._place_engineer(job, assigned)

    def _place_engineer(self, job, assigned):
        job['engineer'] = assigned
        self._preserve_manual_crew(job, engineering=True)
        message = (
            localized_text('crew_and_workshops.assign_engineer.message.1')
            if assigned
            else localized_text('crew_and_workshops.assign_engineer.message.2')
        )
        self._log(message)
        return True, message

    def management_delegate_available(self):
        """Whether an operations manager is employed to take delegated decisions."""
        return self.admin_employed('operations_manager')

    def set_management_delegation(self, crew, purchases, limit, *, crane=False):
        """Choose which crew, purchasing and crane decisions the operations manager takes, and the purchasing limit."""
        if not self._check_open():
            return False, self.operation_stop_reason()
        settings = dict(crew=crew, purchases=purchases, crane=crane, limit=limit)
        if not self._management_delegation_consistent(settings):
            return False, localized_text('ops.invalid')
        if any((crew, purchases, crane)) and not self.management_delegate_available():
            return False, localized_text('ops.no_manager')
        self.management_delegation = settings
        message = localized_text('ops.saved')
        self._log(message)
        return True, message

    @staticmethod
    def _management_delegation_consistent(settings):
        return (
            isinstance(settings, dict)
            and set(settings) == {'crew', 'purchases', 'crane', 'limit'}
            and all(type(settings[key]) is bool for key in ('crew', 'purchases', 'crane'))
            and type(settings['limit']) is int
            and 0 <= settings['limit'] <= SUPPLY_AUTOMATION_MAX
        )

    def management_purchase_limit(self):
        """Return purchasing delegated to the manager while operations can run."""
        if self.operation_stop_reason():
            return 0
        mode = self.leadership_mode('operations_manager')
        if mode == 'full' or (mode == 'limited' and self.management_delegation['purchases']):
            return self.management_delegation['limit']
        return 0

    def management_crane_active(self):
        """Whether the operations manager runs the crane schedule."""
        mode = self.leadership_mode('operations_manager')
        return mode == 'full' or (mode == 'limited' and self.management_delegation['crane'])

    def management_operations_status(self):
        """What the operations manager and the HR officer are handling and did on the last shift."""
        recap = self.shift_recap or {}
        purchases = self.supply_automation
        last_orders = purchases['ordered'] if purchases['last_day'] == self.day else ()
        available = self.management_delegate_available()
        return dict(
            available=available,
            crew=self.crew_automation_active(),
            purchases=self.management_purchase_limit(),
            crane=self.management_crane_active(),
            crew_changes=recap.get('crew_changes', 0),
            lots=len(last_orders),
            spent=round(sum(lot['total'] for lot in last_orders), 2),
            hr=self.admin_employed('hr'),
            hr_cover=self.hr_backup_assignments(),
            hr_returns=self.hr_upcoming_returns(),
        )

    def _active_absences(self, day):
        return (row for row in self.absences if row['start'] <= day <= row['end'])

    def _hr_absences(self, day):
        if not self.admin_employed('hr'):
            return ()
        return tuple(row for row in self._active_absences(day) if row['kind'] in ('absence', 'leave'))

    def hr_upcoming_returns(self):
        """The trade and return day of each current or planned absence or leave, soonest first.

        Returns an empty tuple when no HR officer is employed.
        """
        if not self.admin_employed('hr'):
            return ()
        return tuple(
            sorted(
                (
                    (row['role'], row['end'] + 1)
                    for row in self.absences
                    if row['kind'] in ('absence', 'leave') and row['end'] >= self.day
                ),
                key=lambda row: (row[1], row[0]),
            )
        )

    def hr_backup_assignments(self):
        """The trades whose absent worker the HR officer covers with idle staff today."""
        covered = []
        for absence in self._hr_absences(self.day):
            role = absence['role']
            assigned = sorted((job for job in self.jobs if job['crew'][role]), key=lambda job: job['id'])
            if (
                assigned
                and not self.backup_roles[role]
                and not self.project_deferred_on(assigned[0]['id'], self.day)
                and assigned[0]['engineer']
                and self._crew_replacements(role, self._career_slots(role), self.day)[1]
            ):
                covered.append(role)
        return tuple(covered)

    def _log_hr_backups(self):
        for role in self.hr_backup_assignments():
            self._log(localized_text('hr.covered').format(role=ROLES[role]['label']))

    def shop_capacity(self, key):
        """The number of jobs a workshop can serve at once."""
        return self.shop_levels[key]

    def shop_cost(self, key):
        """The price of the next workshop level."""
        return round(SHOP_TYPES[key]['base_cost'] * 1.6 ** (self.shop_levels[key] - 1))

    def upgrade_shop(self, key):
        """Order the next level of a workshop, ready after its construction time."""
        if not self._check_open() or key not in SHOP_TYPES:
            return False, localized_text('crew_and_workshops.upgrade_shop.1')
        if self.shop_levels[key] >= 3:
            return False, localized_text('crew_and_workshops.upgrade_shop.2')
        if pending := self._facility_order('shop', key):
            return False, self._facility_order_pending('shop', key, pending)
        cost = self.shop_cost(key)
        if self.cash < cost:
            return False, f'A new work station costs {format_euros(cost)}.'
        return self._order_facility('shop', key, cost)

    @staticmethod
    def paint_outsource_pending(job):
        """Whether the job's outsourced painting is in transit or being reworked."""
        return job.get('paint_order', {}).get('state') in ('transit', 'rework')

    @staticmethod
    def shop_for(job):
        """The workshop an active job's current stage needs, or None."""
        if job['status'] == 'active' and not job.get('refit') and not WorkshopOperations.paint_outsource_pending(job):
            if job['stage'] in BOAT_TYPES[job['type']].get('woodwork_stages', ()):
                return 'carpentry'
            return {0: 'fabrication', 2: 'painting'}.get(job['stage'])
        return None

    def shop_queue(self, key):
        """The jobs waiting for a workshop in priority order, any reserved job first."""
        jobs = [j for j in self._ordered_jobs() if self.shop_for(j) == key]
        return sorted(jobs, key=lambda j: j['id'] != self.shop_reservations[key])

    def _shop_stage_ready(self, job, day):
        return not (self.stage_needs(job) or self._attendance_block(job, day=day) or self._intermediate_stops(job))

    def shop_position(self, job):
        """The job's place among the jobs ready for its workshop next shift and the workshop's capacity, or None."""
        key = self.shop_for(job)
        if key:
            ready = (candidate for candidate in self.shop_queue(key) if self._shop_stage_ready(candidate, self.day + 1))
            for position, candidate in enumerate(ready, 1):
                if candidate['id'] == job['id']:
                    return position, self.shop_capacity(key)
        return None

    def reserve_shop(self, key, job_id):
        """Reserve a workshop for a job under manual scheduling, or clear the reservation when no job is given."""
        if not self._check_open() or key not in SHOP_TYPES or self.scheduling_policy != 'manual':
            return False, localized_text('crew_and_workshops.reserve_shop.1')
        if job_id:
            job = self._job(job_id)
            if not job or self.shop_for(job) != key:
                return False, localized_text('crew_and_workshops.reserve_shop.2')
        self.shop_reservations[key] = job_id or 0
        return True, localized_text('crew_and_workshops.reserve_shop.3') if job_id else localized_text(
            'crew_and_workshops.reserve_shop.4'
        )

    def _use_shop(self, job):
        key = self.shop_for(job)
        if not key or job['id'] in self.shop_usage[key]:
            return True
        used = self.shop_usage[key]
        free = self.shop_capacity(key) - len(used)
        reserved = self._job(self.shop_reservations[key])
        if free == 1 and reserved and reserved['id'] != job['id']:
            if self.shop_for(reserved) == key and self._shop_stage_ready(reserved, self.day):
                free -= 1
        if free <= 0:
            self.shop_waits[key] += 1
            return False
        used.append(job['id'])
        if self.shop_reservations[key] == job['id']:
            self.shop_reservations[key] = 0
        return True

    def project_deferred_on(self, job_id, day):
        """Whether a postponement holds this project on the requested shift."""
        return self.deferred_jobs.get(str(job_id)) == day

    def postpone_job(self, job_id):
        """Hold an active job on the next shift, or cancel a hold already set."""
        job = self._job(job_id)
        if not self._check_open() or not job or job['status'] != 'active':
            return False, localized_text('crew_and_workshops.postpone_job.1')
        if reason := self.project_work_deadline_reason(self.day + 1):
            return False, reason
        key = str(job_id)
        if self.project_deferred_on(job_id, self.day + 1):
            del self.deferred_jobs[key]
            return True, localized_text('crew_and_workshops.postpone_job.2')
        self.deferred_jobs[key] = self.day + 1
        return True, localized_text('crew_and_workshops.postpone_job.3')

    def _release_work_order(self, job_id):
        self.deferred_jobs.pop(str(job_id), None)
        for key in SHOP_TYPES:
            if self.shop_reservations[key] == job_id:
                self.shop_reservations[key] = 0

    def set_backup(self, role, enabled):
        """Let idle workers of a trade cover absent colleagues on assigned jobs, or stop them."""
        if not self._check_open() or role not in ROLES or type(enabled) is not bool:
            return False, localized_text('crew_and_workshops.set_backup.1')
        self.backup_roles[role] = enabled
        return True, localized_text('crew_and_workshops.set_backup.2') if enabled else localized_text(
            'crew_and_workshops.set_backup.3'
        )

    def crew_attendance_terms(self, role, *, temporary=False):
        """Quote leave or temporary cover against the playable dates."""
        action = 'hire_temporary' if temporary else 'plan_leave'
        shifts, cost, bookings = (3, 780, self.temporary_staff) if temporary else (2, 0, self.absences)
        start, end = self.day + 1, self.day + shifts
        reason = ''
        if not self._check_open():
            reason = self.operation_stop_reason()
        elif not isinstance(role, str) or not self.specialists.get(role):
            reason = localized_text(f'crew_and_workshops.{action}.1')
        elif not self.has_next_playable_shift():
            reason = localized_text('planning.no_next_shift')
        elif temporary and not self.arrival_within_session(end):
            reason = localized_text('crew.attendance_deadline').format(
                shifts=shifts, end=end, deadline=self.last_playable_day
            )
        elif any(booking['role'] == role and booking['end'] >= start for booking in bookings):
            reason = localized_text(f'crew_and_workshops.{action}.2')
        elif temporary and cost > self.cash:
            reason = localized_text('crew_and_workshops.hire_temporary.3').format(cost=cost, shifts=shifts)
        return dict(start=start, end=end, shifts=shifts, cost=cost, reason=reason)

    def plan_leave(self, role):
        """Book two days of leave for one worker of a trade, starting tomorrow."""
        terms = self.crew_attendance_terms(role)
        if terms['reason']:
            return False, terms['reason']
        start, end = terms['start'], terms['end']
        self.absences.append(dict(role=role, kind='leave', start=start, end=end))
        message = f'{ROLES[role]["label"]} · One employee is on leave on days {start} and {end}.'
        self._log(message)
        return True, message

    def hire_temporary(self, role):
        """Hire a temporary worker of a trade for three shifts, starting tomorrow."""
        terms = self.crew_attendance_terms(role, temporary=True)
        if terms['reason']:
            return False, terms['reason']
        start, end, cost = terms['start'], terms['end'], terms['cost']
        self._money(-cost)
        self.attendance_totals['temporary_cost'] += cost
        self.temporary_staff.append(dict(role=role, start=start, end=end))
        message = (
            f'{ROLES[role]["label"]} · Hired a temporary employee for {format_euros(cost)} covering days {start}–{end}.'
        )
        self._log(message)
        return True, message

    def hire_intern(self, role):
        """Hire an intern in a trade."""
        if not isinstance(role, str) or role not in ROLES:
            return False, localized_text('crew_and_workshops.hire_intern.1')
        return self.hire(role, 'intern')

    def staff_training(self, role):
        """Pay for hands-on training that raises a trade's experience, once per day."""
        if not self._check_open() or role not in ROLES or not self.specialists[role]:
            return False, localized_text('crew_and_workshops.staff_training.1')
        if self.training_day[role] == self.day or self.experience[role] >= 100:
            return False, localized_text('crew_and_workshops.staff_training.2')
        if self.cash < 950:
            return False, localized_text('crew_and_workshops.staff_training.3')
        self._money(-950)
        self.attendance_totals['training_cost'] += 950
        self.training_day[role] = self.day
        development = 8 + 4 * self.admin_experience_factor('hr')
        self.experience[role] = min(100.0, self.experience[role] + development)
        msg = f'Hands-on training complete. {ROLES[role]["label"]} experience {format_number(self.experience[role], 1)}/100.'
        self._log(msg)
        return True, msg

    def _attendance_day(self, *, predictive=False):
        self.shop_usage = {key: [] for key in SHOP_TYPES}
        self.shift_errors = []
        hr_returns = self._hr_absences(self.day - 1)
        self.absences = [
            a
            for a in self.absences
            if a['end'] >= self.day and (self.specialists[a['role']] or 'temporary_start' in a.get('worker', {}))
        ]
        self.temporary_staff = [t for t in self.temporary_staff if t['end'] >= self.day]
        self.deferred_jobs = {k: v for k, v in self.deferred_jobs.items() if v >= self.day}
        if not predictive:
            for i, role in enumerate(ROLES):
                if not self.specialists[role] or any(a['role'] == role for a in self.absences):
                    continue
                rng = random.Random(self.seed + self.day * 15485863 + i * 49999)
                if rng.random() < 0.012 + max(0.0, 60 - self.morale) / 2500:
                    self.absences.append(dict(role=role, kind='absence', start=self.day, end=self.day + 1))
                    self._log(
                        f'An absence on the {ROLES[role]["label"]} team affects the shifts on days {self.day} and {self.day + 1}.'
                    )
        self.attendance_totals['absence_days'] += sum(1 for _ in self._active_absences(self.day))
        absent_now = {row['role'] for row in self._hr_absences(self.day)}
        for absence in hr_returns:
            role = absence['role']
            if absence['end'] == self.day - 1 and self.specialists[role] and role not in absent_now:
                self._log(localized_text('hr.returned').format(role=ROLES[role]['label']))

    def _career_slots(self, role):
        counts = self.career_counts(role)
        return [(grade, slot) for grade in CAREER_ORDER for slot in range(1, counts[grade] + 1)]

    @staticmethod
    def _absence_slot(row):
        worker = row['worker']
        return worker['grade'], worker['slot'] if 'slot' in worker else -worker['temporary_start']

    def _crew_replacements(self, role, roster, day):
        active = [row for row in self._active_absences(day) if row['role'] == role]
        if not active:
            return {}, False
        assigned = sum(job['crew'][role] for job in self.jobs)
        unavailable = {self._absence_slot(row) for row in active if 'worker' in row}
        anonymous = next((row for row in active if 'worker' not in row), None)
        anonymous_slot = None
        if anonymous:
            # A leave or absence row names a trade, not a worker.
            anonymous_slot = next((member for member in roster[:assigned] if member not in unavailable), None)
            if anonymous_slot is not None:
                unavailable.add(anonymous_slot)
        idle = [member for member in roster[assigned:] if member not in unavailable]
        temporary = next(
            (
                ('specialist', -row['start'])
                for row in self.temporary_staff
                if row['role'] == role
                and row['start'] <= day <= row['end']
                and ('specialist', -row['start']) not in unavailable
            ),
            None,
        )
        hr_cover = anonymous is not None and anonymous['kind'] in ('absence', 'leave') and self.admin_employed('hr')
        replacements = {}
        hr_assigned = False
        for member in roster[:assigned]:
            if member not in unavailable:
                continue
            if idle and (self.backup_roles[role] or (hr_cover and member == anonymous_slot)):
                cover = idle.pop(0)
                hr_assigned |= hr_cover and member == anonymous_slot
            else:
                cover, temporary = temporary, None
            replacements[member] = cover
        return replacements, hr_assigned

    def _crew_slots(self, job, *, day=None):
        """Use the same grade and slot for duty and incident attribution."""
        day = self.day if day is None else day
        on_shift, assigned = {}, {}
        for role, count in job['crew'].items():
            if not count:
                on_shift[role], assigned[role] = [], []
                continue
            ordered = self._career_slots(role)
            before = sum(j['crew'][role] for j in self.jobs if j['id'] < job['id'])
            slots = ordered[before : before + count]
            # Previewing a transfer may add a worker before removing their original placement.
            slots.extend([('specialist', 0)] * (count - len(slots)))
            replacements, _ = self._crew_replacements(role, ordered, day)
            assigned[role] = slots
            on_shift[role] = [cover for member in slots if (cover := replacements.get(member, member)) is not None]
        return on_shift, assigned

    def _crew_profile(self, job, *, day=None):
        "Create deterministic rosters by trade and career grade."
        working, assigned = self._crew_slots(job, day=day)
        return (
            {role: len(slots) for role, slots in working.items()},
            {role: [grade for grade, _ in slots] for role, slots in working.items()},
            {role: [grade for grade, _ in slots] for role, slots in assigned.items()},
        )

    def present_crew(self, job):
        """The number of workers of each trade present on the job today."""
        return self._crew_profile(job)[0]

    def _attendance_block(self, job, *, day=None):
        if self.paint_outsource_pending(job):
            return self.paint_outsource_status(job)
        day = self.day if day is None else day
        if survey := self.refit_survey_blocker(job):
            return survey
        if move := self.refit_movement_blocker(job, day=day):
            return move
        hold = getattr(self, '_delivery_phase_hold', None)
        if (
            hold is not None
            and (job['id'], job['stage']) == hold[:2]
            and hold[2] <= day < hold[3]
            and not self._crane_action(job)
        ):
            return localized_text('crew_and_workshops.attendance_block.1')
        if self.project_deferred_on(job['id'], day):
            return localized_text('crew_and_workshops.attendance_block.1')
        if not self.project_engineering_staffed(job):
            return localized_text('crew_and_workshops.attendance_block.2')
        if self.drawing_blocker(job):
            return self.drawing_blocker_text(job)
        if self.mega_hull_check_pending(job):
            return self.hull_blocker(job)
        if specialty := self._project_specialist_blocker(job):
            return specialty
        if job.get('float_out_day') == day:
            return localized_text('mega.berth_handover')
        return self._crew_attendance_block(job, day=day)

    def _crew_attendance_block(self, job, *, day=None, require_preferred=True):
        """Check for present crew after leave, backup and temporary cover."""
        present = self._crew_profile(job, day=day)[0]
        if not any(present.values()):
            return (
                localized_text('crew_and_workshops.attendance_block.3')
                if job['workers']
                else localized_text('crew_and_workshops.attendance_block.4')
            )
        if require_preferred:
            role = self.preferred_role(job)
            if job['crew'][role] and not present[role]:
                return f'This operation needs a {lowercase(ROLES[role]["label"])}'
        return ''

    def _labour_units(self, job):
        _, on_shift, _ = self._crew_profile(job)
        effective = {role: sum(CAREER_TIERS[tier]['rate'] for tier in tiers) for role, tiers in on_shift.items()}
        return 0.75 * sum(effective.values()) + 0.65 * effective[self.preferred_role(job)]

    def workshop_pay_units(self):
        """The workshop payroll in base wages, weighted by the career tier of each worker."""
        return sum(CAREER_TIERS[tier]['pay'] for role in ROLES for tier in self.role_career_tiers(role))

    def payroll_daily(self):
        """The daily payroll of all staff: trades, architects, specialists, administration, trial crew and research."""
        wages = self.wage_per_worker() * self.workshop_pay_units() + self.engineers * self.engineer_wage()
        wages += sum(
            count * self.project_specialist_wage(role) for role, count in (self.project_specialists or {}).items()
        )
        return round(
            wages + self.admin_payroll_daily() + self.trial_crew_payroll_daily() + self.research_daily_wage(), 2
        )

    def job_wages(self, job, *, day=None):
        """The daily wages of the staff assigned to a job, on a day (today by default)."""
        _, _, assigned = self._crew_profile(job)
        units = sum(CAREER_TIERS[tier]['pay'] for tiers in assigned.values() for tier in tiers)
        engineering = self.engineer_wage(day=day) if job['engineer'] else 0.0
        engineering += sum(
            count * self.project_specialist_wage(role, day=day)
            for role, count in job.get('specialty_staff', {}).get('assigned', {}).items()
        )
        return round(self.wage_per_worker(day=day) * units + engineering, 2)

    def crew_quality(self, job):
        """The skill of the crew on shift for a job, out of 100, from experience and career tier."""
        present, on_shift, _ = self._crew_profile(job)
        count = sum(present.values())
        if not count:
            return 62.0
        total = sum(
            self.experience[role] + CAREER_TIERS[tier]['quality'] for role, tiers in on_shift.items() for tier in tiers
        )
        return round(max(0.0, min(100.0, total / count)), 2)

    def error_risk(self, job):
        """The chance of a workshop error on a job this shift, in percent."""
        present, on_shift, _ = self._crew_profile(job)
        count = sum(present.values())
        if not count:
            return 0.0
        interns = sum(tiers.count('intern') for tiers in on_shift.values())
        complexity = (1.4, 2.2, 4.1, 2.9)[min(job['stage'], 3)] if superyacht_quality_checks(job) else 0.0
        risk = min(
            35.0,
            0.5
            + (100 - self.crew_quality(job)) * 0.045
            + 19 * interns / count
            + (3 if self.shift == 'intensive' else 0)
            + (3 if job.get('rush') else 0)
            + complexity,
        )
        risk *= 1 - (1 - ADMIN_ERROR_FACTOR) * self.admin_experience_factor('quality_controller')
        return round(risk, 2)

    def _work_error(self, job):
        rng = random.Random(self.seed + self.day * 982451653 + job['id'] * 6700417)
        if rng.random() * 100 >= self.error_risk(job):
            return False
        self.attendance_totals['errors'] += 1
        self.shift_errors.append(job['id'])
        self._phase_quality_row(job, job['stage'])['errors'] += 1
        if superyacht_quality_checks(job):
            phase_cost = (650, 1400, 2250, 1550)[job['stage']]
            cost = round(phase_cost * BOAT_TYPES[job['type']]['length'] / 42)
            message = localized_text('yacht.quality.work_defect').format(
                name=job['name'], phase=self.process_steps(job)[job['stage']], cost=format_number(cost)
            )
        else:
            cost = 120
            message = f'{job["name"]} is undergoing workshop rework. Cost €120 and 30% of a shift.'
        self._charge_project_rework(job, cost)
        self._log(message)
        return True

    def _learn_trade(self, job, effort):
        role = self.preferred_role(job)
        if self.present_crew(job)[role] and effort > 0:
            self.experience[role] = round(
                min(100.0, self.experience[role] + 0.05 * effort / max(1, self.specialists[role])), 4
            )

    def _workshops_consistent(self):
        def integer(x, lo=0, hi=10**12):
            return type(x) is int and lo <= x <= hi

        if not self._project_specialists_consistent():
            return False
        if (
            type(self.auto_crew_enabled) is not bool
            or not all(self._crew_dispatch_consistent(job) for job in self.jobs)
            or any('crew_dispatch_state' in row for row in self.offers + self.completed)
        ):
            return False
        if any(
            not isinstance(m, dict) or set(m) != set(ROLES)
            for m in (self.interns, self.experience, self.backup_roles, self.training_day)
        ):
            return False
        if any(
            not integer(self.interns[r], 0, self.specialists[r])
            or type(self.backup_roles[r]) is not bool
            or type(self.experience[r]) not in (float, int)
            or not 0 <= self.experience[r] <= 100
            or not integer(self.training_day[r], 0, self.day)
            for r in ROLES
        ):
            return False
        if not isinstance(self.career_staff, dict) or set(self.career_staff) != set(ROLES):
            return False
        for role, counts in self.career_staff.items():
            if (
                not isinstance(counts, dict)
                or set(counts) != {'graduate', 'senior'}
                or not all(integer(n, 0, 30) for n in counts.values())
                or sum(counts.values()) > self.specialists[role] - self.interns[role]
            ):
                return False
        if not integer(self.engineers, 0, ENGINEER_LIMIT):
            return False
        if any(type(job['engineer']) is not bool for job in self.jobs + self.completed):
            return False
        if self.free_engineers() < 0 or any(job['engineer'] for job in self.completed):
            return False
        if any(not job['engineer'] and self.engineer_assignment_locked(job) for job in self.jobs):
            return False
        if any(
            not isinstance(m, dict) or set(m) != set(SHOP_TYPES)
            for m in (self.shop_levels, self.shop_usage, self.shop_waits, self.shop_reservations)
        ):
            return False
        for key in SHOP_TYPES:
            used, reserve = self.shop_usage[key], self.shop_reservations[key]
            if not integer(self.shop_levels[key], 1, 3) or not integer(self.shop_waits[key]) or not integer(reserve):
                return False
            if (
                not isinstance(used, list)
                or len(used) > self.shop_levels[key]
                or not all(integer(i, 1, self.next_id - 1) for i in used)
                or len(set(used)) != len(used)
            ):
                return False
            if reserve and (
                self.scheduling_policy != 'manual' or not self._job(reserve) or self.shop_for(self._job(reserve)) != key
            ):
                return False
        attendance_kinds = {'absence': (2, 2), 'leave': (2, 2), 'injury': (1, 3)}
        for rows, tags in (
            (self.absences, {'role', 'start', 'end', 'kind'}),
            (self.temporary_staff, {'role', 'start', 'end'}),
        ):
            # One incident per shift can add a named injury to the three prior recovery dates.
            capacity = len(ROLES) * 2 + (4 if 'kind' in tags else 0)
            if not isinstance(rows, list) or len(rows) > capacity:
                return False
            periods = []
            for row in rows:
                if not isinstance(row, dict) or row.get('role') not in ROLES:
                    return False
                if set(row) != tags and (set(row) != tags | {'worker'} or row.get('kind') != 'injury'):
                    return False
                if 'kind' in tags:
                    limits = attendance_kinds.get(row['kind'])
                    if limits is None:
                        return False
                    minimum, maximum = limits
                else:
                    minimum = maximum = 3
                if (
                    not integer(row['start'], 1, self.day + 1)
                    or not integer(row['end'], self.day, self.day + maximum)
                    or not minimum <= row['end'] - row['start'] + 1 <= maximum
                ):
                    return False
                member = None
                if 'worker' in row:
                    worker = row['worker']
                    if not isinstance(worker, dict) or worker.get('grade') not in CAREER_TIERS:
                        return False
                    if set(worker) == {'grade', 'slot'}:
                        if not integer(worker['slot'], 1, self.career_counts(row['role'])[worker['grade']]):
                            return False
                    elif (
                        set(worker) != {'grade', 'temporary_start'}
                        or worker['grade'] != 'specialist'
                        or not integer(worker['temporary_start'], max(1, row['start'] - 3), row['start'] - 1)
                    ):
                        return False
                    member = self._absence_slot(row)
                if any(
                    r == row['role'] and slot == member and lo <= row['end'] and hi >= row['start']
                    for r, slot, lo, hi in periods
                ):
                    return False
                periods.append((row['role'], member, row['start'], row['end']))
        if not isinstance(self.deferred_jobs, dict) or not all(
            type(k) is str
            and k.isascii()
            and k.isdecimal()
            and len(k) < 12
            and k == str(int(k))
            and self._job(int(k))
            and integer(v, self.day, self.day + 1)
            for k, v in self.deferred_jobs.items()
        ):
            return False
        if (
            not isinstance(self.shift_errors, list)
            or not all(integer(i, 1, self.next_id - 1) for i in self.shift_errors)
            or len(set(self.shift_errors)) != len(self.shift_errors)
        ):
            return False
        return (
            isinstance(self.attendance_totals, dict)
            and set(self.attendance_totals) == {'absence_days', 'temporary_cost', 'errors', 'training_cost'}
            and all(integer(n) for n in self.attendance_totals.values())
        )
