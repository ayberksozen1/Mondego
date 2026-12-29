"""The workforce: hiring, assignment and dismissal of workers, shift patterns and
safety policies.
"""

import copy

from yard_sim.catalogs.calibration import HULL_CREW_PER_METRE, SIMULATION_PRICE_FACTORS, SIMULATION_WORK_FACTORS
from yard_sim.catalogs.policies import POLICY_LABELS, SAFETY_POLICIES, SHIFTS
from yard_sim.catalogs.safety import SHIFT_PREVIEW_DAYS
from yard_sim.catalogs.sustainability import GREEN_INSTALLATIONS
from yard_sim.catalogs.trades import ROLES, STAGE_ROLES
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.catalogs.workshops import CAREER_TIERS, WORKER_DISMISSAL_COST
from yard_sim.presentation.labels import format_euros, format_number, lowercase
from yard_sim.resources import localized_text


class WorkforceOperations:
    """`Game` mixin for workers, shifts and safety policies."""

    def _next_project_crew_work_day(self, job):
        """Find the next project shift after any known postponement or leave."""
        day = self.day + 1
        if self.project_deferred_on(job['id'], day):
            day += 1
        while (
            job['workers']
            and any(leave['start'] <= day <= leave['end'] for leave in self.absences)
            and self._crew_attendance_block(job, day=day, require_preferred=not job.get('refit'))
        ):
            day += 1
        return day

    def project_work_deadline_reason(self, day):
        """Explain why project work on a day falls after the last playable day, or return an empty string."""
        if self.arrival_within_session(day):
            return ''
        return localized_text('work.after_deadline').format(day=self.last_playable_day)

    def project_staffing_deadline_reason(self, job, role='engineer'):
        """Explain why staffing a project for the next shift is past the deadline, or return an empty string.

        An engineer may still join a finished project that can be handed over today.
        """
        reason = self.project_work_deadline_reason(self.day + 1)
        # Certification persists when an architect is reassigned. Returning one can
        # still enable today's handover, without another production or trial shift.
        if (
            reason
            and role == 'engineer'
            and job
            and job['status'] == 'ready'
            and not self.project_engineering_staffed(job)
            and self.spec_can_deliver(job)
        ):
            return ''
        return reason

    def free_workers(self):
        """Return the number of workers not assigned to any project."""
        return self.workers - sum(job['workers'] for job in self.jobs)

    def set_policy(self, domain, mode):
        """Set the mode of a yard policy domain, taking effect from the next shift."""
        if not self._check_open():
            return False, localized_text('game.set_policy.1')
        if domain not in POLICY_LABELS or mode not in POLICY_LABELS[domain]:
            return False, localized_text('game.set_policy.2')
        label = POLICY_LABELS[domain][mode]
        if getattr(self, domain) == mode:
            return True, f'{label} is already in effect.'
        setattr(self, domain, mode)
        message = f'{label} takes effect next shift.'
        self._log(message)
        return True, message

    def safety_daily_savings(self, mode=None):
        """Return the daily saving of a safety policy, the current one by default, for the present workforce."""
        policy = self.safety if mode is None else mode
        fixed, per_worker = SAFETY_POLICIES[policy]['savings']
        return fixed + per_worker * self.workers

    def _policy_budget(self):
        savings = self.safety_daily_savings() + (240 if self.environment == 'reduced' else 0)
        return savings, 450 if self.environment == 'restoration' else 0

    def policy_effects(self):
        "Project tomorrow's conditions within physical and reputation limits."
        unsafe = self.safety == 'reduced'
        cuts = self.environment == 'reduced'
        restore = self.environment == 'restoration'
        incident = False  # Draw the event when the day advances.
        savings, cost = self._policy_budget()
        projected, _ = self._water_step()
        pollution = round(sum(projected.values()) / len(projected) - self.pollution, 2)
        rep = int(restore and self.pollution > 0) - int(unsafe) - int(cuts)
        rep = max(-self.reputation, min(100 - self.reputation, rep))
        return {
            'savings': savings,
            'restoration_cost': cost,
            'net_savings': savings - cost,
            'reputation': rep,
            'pollution': pollution,
            'incident': incident,
        }

    def _apply_policies(self, effects):
        self.reputation += effects['reputation']
        worksites = self._operating_worksites(stopped=effects['incident'])
        self.zones, sources = self._water_step(worksites)
        self.pollution = round(sum(self.zones.values()) / len(self.zones), 2)
        # Each berth receives load from local work and from the incoming tide.
        for n in range(4):
            dose = self.dock_pollution[n]
            site_name = next((job for job in worksites if job['location'] == 'dock' and job['bay'] == n), None)
            if self.environment == 'reduced' and site_name:
                amount = min(100 - dose, 6 if site_name['stage'] == 2 else 3)
                amount *= 1 - (
                    GREEN_INSTALLATIONS['treatment']['efficiency'] if self.green_operating('treatment') else 0
                )
                dose += amount
                if amount:
                    self._event(
                        'spill',
                        site_name,
                        quantity=amount,
                        zone='berths',
                        detail=localized_text('game.apply_policies.event.detail.1')
                        if site_name['stage'] == 2
                        else localized_text('game.apply_policies.event.detail.2'),
                    )
            if self.environment == 'restoration':
                dose = max(0, dose - 5)
            self.dock_pollution[n] = round(max(0, min(100, dose * 0.88 + self.zones['berths'] * 0.12)), 2)
        for zone, amount in sources.items():
            if amount > 0:
                activity = localized_text('game.apply_policies.activity.1')
                self._event('spill', zone=zone, quantity=amount, detail=activity)
            elif amount < 0:
                self._event(
                    'cleanup', zone=zone, quantity=-amount, detail=localized_text('game.apply_policies.event.detail.3')
                )
        totals = self.policy_totals
        for key in ('savings', 'restoration_cost'):
            totals[key] += effects[key]
        totals['reputation_lost'] += max(0, -effects['reputation'])
        totals['reputation_gained'] += max(0, effects['reputation'])
        totals['unsafe_days'] += int(self.safety == 'reduced')
        if effects['incident']:
            totals['incidents'] += 1
            self._log(localized_text('game.apply_policies.log.1'))
        if effects['savings'] or effects['restoration_cost']:
            self._log(
                f'Difference from the standard budget {format_euros(effects["net_savings"], signed=True)}. Reputation {effects["reputation"]:+d}, pollution {format_number(self.pollution, 0)}/100.'
            )
        return sources

    def set_shift(self, key):
        """Set the regular shift pattern, replacing any temporary shift."""
        if not self._check_open():
            return False, localized_text('game.set_shift.1')
        if key not in SHIFTS:
            return False, localized_text('game.set_shift.2')
        cancelled = self._set_regular_shift(key)
        shift = SHIFTS[key]
        message = f'Shift set to {lowercase(shift["label"])}. Base daily wage {format_euros(self.wage_per_worker())}.'
        if cancelled:
            message += ' The temporary shift was replaced.'
        too_long = [job['name'] for job in self.jobs if self.crane_job_exceeds_shift(job, self.day + 1)]
        if too_long:
            message += ' ' + localized_text('game.set_shift.crane_too_long').format(names=', '.join(too_long))
        self._log(message)
        return True, message

    def shift_preview(self, key, *, job_id=None):
        """Compare the current schedule with applying a permanent shift change."""
        if key not in SHIFTS:
            raise ValueError('Invalid work shift')
        booked = getattr(self, 'scheduled_shift', None)
        current = self._shift_projection(job_id)
        next_day = self.day + 1 if self.has_next_playable_shift() else None
        can_apply = next_day is not None and (key != self.shift or booked is not None)
        if can_apply:
            proposed = copy.copy(self)
            proposed._set_regular_shift(key)
            candidate = proposed._shift_projection(job_id)
        else:
            candidate = current.copy()
        return dict(
            current=current,
            candidate=candidate,
            can_apply=can_apply,
            booked_shift=booked,
            next_day=next_day,
            through_day=self.playable_through(self.day + SHIFT_PREVIEW_DAYS),
        )

    def work_content_factor(self, kind, refit=False):
        """The factor on a new build's work under the simulation ruleset; 1 otherwise."""
        if self.ruleset != 'simulation' or refit:
            return 1.0
        return SIMULATION_WORK_FACTORS.get(kind, 1.0)

    def price_factor(self, kind, refit=False):
        """The factor on a new build's price under the simulation ruleset; 1 otherwise."""
        if self.ruleset != 'simulation' or refit:
            return 1.0
        return SIMULATION_PRICE_FACTORS.get(kind, 1.0)

    def _work_factor_terms(self, kind, refit=False):
        """The work_factor field an offer carries under the simulation ruleset, or none."""
        factor = self.work_content_factor(kind, refit)
        return {} if factor == 1 else {'work_factor': factor}

    def hull_crew_limit(self, kind):
        """The most workers a project of this design takes, or None for no limit.

        Under the game's rules this is the design's own crew target, which automatic crews and forecasts
        respect and the player may exceed. Under the simulation rules every hull takes at most
        HULL_CREW_PER_METRE workers per metre of length overall (at least one), and no more than its crew target;
        the limit then binds the player too.
        """
        boat = BOAT_TYPES[kind]
        target = boat.get('crew_target')
        if self.ruleset != 'simulation':
            return target
        per_metre = getattr(self, 'hull_crew_per_metre', HULL_CREW_PER_METRE)
        limit = max(1, round(per_metre * boat['length']))
        return min(limit, target) if target else limit

    def assign_workers(self, job_id, delta):
        """Add or remove workers on an active project, favoring the trade its current stage needs."""
        if not self._check_open():
            return False, localized_text('game.assign_workers.1')
        job = next((j for j in self.jobs if j['id'] == job_id), None)
        if not job or job['status'] != 'active':
            return False, localized_text('game.assign_workers.2')
        if type(delta) is not int or delta == 0:
            return False, localized_text('game.assign_workers.3')
        if job['workers'] + delta < 0:
            return False, localized_text('game.assign_workers.4')
        if delta > self.free_workers():
            return False, localized_text('game.assign_workers.5')
        if delta > 0 and (refusal := self._crew_limit_refusal(job, delta)):
            return False, refusal
        preferred = self.preferred_role(job)
        for _ in range(abs(delta)):
            available = self.free_specialists() if delta > 0 else job['crew']
            candidates = [role for role, number in available.items() if number]
            role = max(candidates, key=lambda k: ((k == preferred) == (delta > 0), available[k]))
            job['crew'][role] += 1 if delta > 0 else -1
            job['workers'] += 1 if delta > 0 else -1
        self._preserve_manual_crew(job)
        return True, f'Assigned {job["workers"]} employees to production.'

    def worker_hire_reason(self, role, tier, job_id=None):
        """Explain why a worker of a trade and grade cannot be hired, or return an empty string.

        With a project id, the project must exist and its next shift must fall within the campaign.
        """
        if not self._check_open():
            return localized_text('game.hire.1')
        if job_id is not None:
            if type(job_id) is not int or not self._job(job_id):
                return localized_text('game.assign_workers.2')
            if reason := self.project_work_deadline_reason(self.day + 1):
                return reason
        if self.workers >= 30:
            return localized_text('game.hire.2')
        if not isinstance(role, str) or role not in ROLES or not isinstance(tier, str) or tier not in CAREER_TIERS:
            return localized_text('game.hire.3')
        if self.cash < CAREER_TIERS[tier]['cost']:
            return localized_text('game.hire.4')
        return ''

    def hire(self, role=None, tier='specialist', job_id=None):
        """Hire a worker of a trade and grade, paying the signing cost.

        Without a trade, the worker joins the trade with the fewest workers.
        """
        role = min(ROLES, key=self.specialists.get) if role is None else role
        if reason := self.worker_hire_reason(role, tier, job_id):
            return False, reason
        spec = CAREER_TIERS[tier]
        self._money(-spec['cost'])
        self.workers += 1
        self.specialists[role] += 1
        if tier == 'intern':
            self.interns[role] += 1
        elif tier != 'specialist':
            self.career_staff[role][tier] += 1
        message = f'{spec["label"]} · {ROLES[role]["label"]}'
        self._log(message)
        return True, message

    def worker_dismissal_reason(self, role=None, tier=None):
        """Explain why an idle worker cannot be dismissed, or return an empty string.

        A trade, and a grade, narrow the check to idle workers of that trade and grade.
        """
        if not self._check_open():
            return localized_text('game.dismiss_worker.1')
        if self.workers <= 1:
            return localized_text('game.dismiss_worker.2')
        if self.free_workers() < 1:
            return localized_text('game.dismiss_worker.3')
        if role is not None or tier is not None:
            if not isinstance(role, str) or role not in ROLES:
                return localized_text('game.hire.3')
            free = self.free_career_counts(role)
            if tier is None and not any(free.values()):
                return localized_text('employment.no_free_role')
            if tier is not None:
                if not isinstance(tier, str) or tier not in CAREER_TIERS:
                    return localized_text('game.hire.3')
                if not free[tier]:
                    return localized_text('employment.no_free_grade')
        if self.cash < WORKER_DISMISSAL_COST:
            return localized_text('game.dismiss_worker.4')
        return ''

    def dismiss_worker(self, role=None, tier=None):
        """Dismiss an idle worker, paying the dismissal cost.

        Without a trade, the worker leaves the trade with the most idle workers; without a grade, the trade's last
        career grade.
        """
        if reason := self.worker_dismissal_reason(role, tier):
            return False, reason
        targeted = role is not None
        if role is None:
            free = self.free_specialists()
            role = max(free, key=free.get)
        if tier is None:
            tier = self.role_career_tiers(role)[-1]
        self.specialists[role] -= 1
        if tier == 'intern':
            self.interns[role] -= 1
        elif tier != 'specialist':
            self.career_staff[role][tier] -= 1
        # The last idle slot of this grade leaves the roster. Keep other ongoing absences.
        retained_slots = self.career_counts(role)[tier]
        self.absences = [
            row
            for row in self.absences
            if row['role'] != role
            or 'temporary_start' in row.get('worker', {})
            or (
                self.specialists[role]
                and (row.get('worker', {}).get('grade') != tier or row['worker']['slot'] <= retained_slots)
            )
        ]
        for roster in ('trained', 'enrolled'):
            self.safety_training[roster][role] = min(self.safety_training[roster][role], self.specialists[role])
        if not sum(self.safety_training['enrolled'].values()):
            self.safety_training['course_until'] = 0
        self._money(-WORKER_DISMISSAL_COST)
        self.workers -= 1
        if targeted:
            message = localized_text('employment.dismissed').format(
                role=ROLES[role]['label'], grade=CAREER_TIERS[tier]['label']
            )
            self._log(message)
        else:
            message = localized_text('game.dismiss_worker.5')
            self._log(
                localized_text('employment.dismissed').format(
                    role=ROLES[role]['label'], grade=CAREER_TIERS[tier]['label']
                )
            )
        wage = self.wage_per_worker() * CAREER_TIERS[tier]['pay']
        return True, self._register_labor_dismissal('worker', role, tier, wage, message)

    @staticmethod
    def _split_staff(number):
        return {r: number // len(ROLES) + int(i < number % len(ROLES)) for i, r in enumerate(ROLES)}

    @staticmethod
    def preferred_role(job, stage=None):
        """Return the trade a project's stage mainly needs, the current stage by default."""
        phase = job.get('stage', 0) if stage is None else stage
        boat = BOAT_TYPES[job['type']]
        if job.get('refit') and phase == 2:
            return 'carpentry' if boat['hull_material'] == 'wood' else 'mechanical'
        if phase in boat.get('woodwork_stages', ()):
            return 'carpentry'
        if phase == 0 and boat['hull_material'] == 'composite':
            return 'laminate'
        return STAGE_ROLES[min(phase, 3)]

    def _crew_limit_refusal(self, job, added):
        """The refusal when `added` more workers would pass the hull's crew limit of the simulation rules, or None."""
        if self.ruleset != 'simulation':
            return None
        limit = self.hull_crew_limit(job['type'])
        if job['workers'] + added <= limit:
            return None
        return localized_text('game.assign_workers.6').format(limit=limit)

    def free_specialists(self):
        """Return the number of unassigned workers in each trade."""
        return {k: total - sum(j['crew'][k] for j in self.jobs) for k, total in self.specialists.items()}

    def assign_specialist(self, job_id, role, delta):
        """Add or remove workers of one trade on an active project."""
        job = self._job(job_id)
        if (
            not self._check_open()
            or not job
            or job['status'] != 'active'
            or role not in ROLES
            or type(delta) is not int
            or not delta
        ):
            return False, localized_text('game.assign_specialist.1')
        if delta > self.free_specialists()[role] or job['crew'][role] + delta < 0:
            return False, localized_text('game.assign_specialist.2')
        if delta > 0 and (refusal := self._crew_limit_refusal(job, delta)):
            return False, refusal
        return self._place_trade_worker(job, role, delta)

    def _place_trade_worker(self, job, role, delta):
        job['crew'][role] += delta
        job['workers'] += delta
        self._preserve_manual_crew(job)
        return True, f'{ROLES[role]["label"]} · {job["crew"][role]} on the team.'

    def transfer_preview(self, source_id, target_id, role):
        """Forecast both projects' deliveries before and after moving one worker of a trade between them.

        Returns (source now, source after, target now, target after), all None when the transfer is not possible.
        """
        source, target = self._job(source_id), self._job(target_id)
        if not source or not target or source is target or role not in ROLES or not source['crew'][role]:
            return (None, None, None, None)
        if source['status'] != 'active' or target['status'] != 'active':
            return (None, None, None, None)

        def adjusted(j, delta):
            crew = dict(j['crew'])
            crew[role] += delta
            return dict(j, crew=crew, workers=j['workers'] + delta)

        # Career grades and attendance depend on how the whole roster is allocated.
        reassigned = {source_id: adjusted(source, -1), target_id: adjusted(target, 1)}
        plan = copy.copy(self)
        plan.jobs = [reassigned.get(job['id'], job) for job in self.jobs]
        return (self.eta(source), plan.eta(reassigned[source_id]), self.eta(target), plan.eta(reassigned[target_id]))

    def transfer_specialist(self, source_id, target_id, role):
        """Move one worker of a trade from one active project to another."""
        source, target = self._job(source_id), self._job(target_id)
        if not self._check_open() or not source or not target or source is target or role not in ROLES:
            return False, localized_text('game.transfer_specialist.1')
        if source['status'] != 'active' or target['status'] != 'active' or not source['crew'][role]:
            return False, localized_text('game.transfer_specialist.2')
        if refusal := self._crew_limit_refusal(target, 1):
            return False, refusal
        source['crew'][role] -= 1
        source['workers'] -= 1
        target['crew'][role] += 1
        target['workers'] += 1
        self._preserve_manual_crew(source)
        self._preserve_manual_crew(target)
        self._event(
            'transfer',
            target,
            resource=role,
            quantity=1,
            from_bay=source['bay'],
            detail=f'Transferred from {source["name"]}.',
        )
        return True, f'Transferred one specialist from the {ROLES[role]["label"]} team.'
