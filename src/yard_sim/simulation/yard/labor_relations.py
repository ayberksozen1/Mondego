"""Labor disputes: claims after injuries and dismissals, their chance and cost,
settlement and reinstatement.
"""

import random

from yard_sim.catalogs.facilities import RESEARCH_STAFF_POWER
from yard_sim.catalogs.management import (
    ADMIN_GRADES,
    ADMIN_ROLES,
    LABOR_ADMIN_EQUIVALENTS,
    LABOR_CLOSED_HISTORY,
    LABOR_HEARING_DAYS,
    LABOR_INJURY_POLICY,
    LABOR_INJURY_PROFILES,
    LABOR_REMEDY_DAYS,
)
from yard_sim.catalogs.policies import TRIAL_CREW_ROLE_LIMIT
from yard_sim.catalogs.trades import ROLES, TRIAL_CREW_ROLES
from yard_sim.catalogs.workshops import CAREER_TIERS, ENGINEER_LIMIT, PROJECT_SPECIALIST_LIMIT, PROJECT_SPECIALIST_ROLES
from yard_sim.presentation.labels import format_number
from yard_sim.resources import localized_text


class LaborRelationsOperations:
    """`Game` mixin for labor claims and their settlement."""

    @staticmethod
    def _new_labor_disputes():
        return dict(serial=0, cases=[])

    def labor_filing_chance(self):
        """Return the probability, from 0.08 to 0.45, that a dismissal leads to a labor claim."""
        weakness = max(0.0, 70 - self.worker_satisfaction)
        return min(0.45, max(0.08, 0.22 + 0.003 * weakness - 0.07 * self.admin_experience_factor('hr')))

    def _register_labor_dismissal(self, group, role, grade, wage, message):
        if not self.LABOR_DISPUTES_ENABLED:
            return message
        docket = self.labor_disputes
        docket['serial'] += 1
        serial = docket['serial']
        draw = random.Random(f'labor-filing/{self.seed}/{self.day}/{serial}').random()
        if draw >= self.labor_filing_chance():
            return message
        evidence = self.admin_experience_factor('hr')
        defense = round(0.45 + 0.0015 * self.worker_satisfaction + 0.075 * evidence, 4)
        docket['cases'].append(
            dict(
                id=serial,
                group=group,
                role=role,
                grade=grade,
                filed=self.day,
                hearing=self.day + LABOR_HEARING_DAYS,
                wage=round(wage, 2),
                defense=defense,
                state='pending',
                decided=0,
                closed=0,
                hearing_chance=0.0,
                paid=0.0,
                placement='',
            )
        )
        notice = localized_text('labor.filed').format(id=serial, day=self.day + LABOR_HEARING_DAYS)
        self._log(notice)
        return f'{message} {notice}'

    @staticmethod
    def _labor_injury_odds(injury):
        profile = LABOR_INJURY_PROFILES[injury['severity']]
        filing, defense = LABOR_INJURY_POLICY[injury['safety']]
        gap = 0.003 * (70.0 - injury['safety_score'])
        return (
            round(min(0.91, max(0.10, profile['filing'] + filing + gap)), 4),
            round(min(0.78, max(0.15, profile['defense'] + defense - gap)), 4),
        )

    def workplace_injury_case(self, day=None):
        """Return a copy of the injury case filed on a day, today by default, or None."""
        filed = self.day if day is None else day
        case = next(
            (
                row
                for row in reversed(self.labor_disputes['cases'])
                if row['group'] == 'injury' and row['filed'] == filed
            ),
            None,
        )
        return dict(case, injury=case['injury'].copy()) if case else None

    def _register_labor_injury(self, absence, event_fraction, safety_score):
        if not self.LABOR_DISPUTES_ENABLED or absence is None or self.workplace_injury_case():
            return
        event = self.yard_events[-1] if self.yard_events else None
        if (
            event is None
            or event['kind'] != 'incident'
            or event['day'] != self.day
            or event['resource'] != absence['role']
        ):
            return
        severity = 'serious' if event_fraction < 0.25 else 'moderate' if event_fraction < 0.65 else 'minor'
        incident = dict(
            event_id=event['id'],
            severity=severity,
            safety=self.safety,
            safety_score=safety_score,
            recovery_shifts=absence['end'] - self.day,
        )
        filing, defense = self._labor_injury_odds(incident)
        if random.Random(f'injury-filing/{self.seed}/{self.day}').random() >= filing:
            return
        role = absence['role']
        grade = absence['worker']['grade']
        wage = round(self.wage_per_worker() * CAREER_TIERS[grade]['pay'], 2)
        docket = self.labor_disputes
        docket['serial'] += 1
        serial = docket['serial']
        hearing = self.day + LABOR_HEARING_DAYS
        docket['cases'].append(
            dict(
                id=serial,
                group='injury',
                role=role,
                grade=grade,
                injury=incident,
                filed=self.day,
                hearing=hearing,
                wage=wage,
                defense=defense,
                state='pending',
                decided=0,
                closed=0,
                hearing_chance=0.0,
                paid=0.0,
                placement='',
            )
        )
        self._log(localized_text('injury.filed').format(id=serial, role=ROLES[role]['label'], day=hearing))

    @staticmethod
    def labor_case_origin(case):
        """Return a label for the position a labor case comes from."""
        group, role = case['group'], case['role']
        if group == 'injury':
            return localized_text('injury.origin').format(role=ROLES[role]['label'])
        if group == 'worker':
            return f'{ROLES[role]["label"]} · {CAREER_TIERS[case["grade"]]["label"]}'
        if group == 'admin':
            return f'{ADMIN_ROLES[role]["label"]} · {ADMIN_GRADES[case["grade"]]["label"]}'
        if group == 'trial':
            return TRIAL_CREW_ROLES[role]['label']
        if group == 'project_specialist':
            return PROJECT_SPECIALIST_ROLES[role]['label']
        return {
            'engineering': localized_text('engineer.ship'),
            'research': localized_text('engineer.research'),
            'expert': localized_text('labor.role.expert'),
            'guard': localized_text('labor.role.guard'),
        }[group]

    def _labor_case(self, case_id):
        if type(case_id) is not int:
            return None
        return next((case for case in self.labor_disputes['cases'] if case['id'] == case_id), None)

    def _labor_hearing_chance(self, case):
        return round(min(0.9, case['defense'] + 0.16 * self.admin_experience_factor('lawyer')), 4)

    def _advance_labor_disputes(self):
        if not self.LABOR_DISPUTES_ENABLED:
            return
        for case in self.labor_disputes['cases']:
            if case['state'] == 'remedy' and self.day >= case['decided'] + LABOR_REMEDY_DAYS:
                # The yard did not answer a lost claim in time: the court orders the compensation.
                award = self._labor_cost(case, False)
                self._money(-award)
                case.update(state='settled', paid=award, closed=self.day)
                self._log(localized_text('labor.enforced').format(id=case['id'], amount=format_number(award, 2)))
                continue
            if case['state'] != 'pending' or case['hearing'] != self.day:
                continue
            chance = self._labor_hearing_chance(case)
            draw = random.Random(f'labor-hearing/{self.seed}/{case["id"]}/{case["hearing"]}').random()
            won = draw < chance
            case.update(
                decided=self.day, hearing_chance=chance, state='won' if won else 'remedy', closed=self.day if won else 0
            )
            if case['group'] == 'injury' and not won:
                award = self._labor_cost(case, False)
                self._money(-award)
                case.update(state='settled', paid=award, closed=self.day)
                self._log(localized_text('injury.awarded').format(id=case['id'], amount=format_number(award, 2)))
            else:
                message = localized_text('labor.won') if won else localized_text('labor.remedy')
                self._log(message.format(id=case['id']))
        self._trim_labor_disputes()

    def _trim_labor_disputes(self):
        cases = self.labor_disputes['cases']
        closed = [case for case in cases if case['closed']]
        if len(closed) > LABOR_CLOSED_HISTORY:
            closed.sort(key=lambda case: (case['closed'], case['id']))
            discard = {case['id'] for case in closed[:-LABOR_CLOSED_HISTORY]}
            self.labor_disputes['cases'] = [case for case in cases if case['id'] not in discard]

    def _labor_placements(self, case):
        group, role = case['group'], case['role']
        if group == 'injury':
            return []

        def research_has_room():
            capacity = min(self.research_level, len(RESEARCH_STAFF_POWER) - 1)
            count = self.research_program['engineers'] if self.research_program else 0
            return self.RESEARCH_PROGRAM_ENABLED and count < capacity

        original = {
            'worker': lambda: self.workers < 30,
            'admin': lambda: not self.admin_employed(role),
            'trial': lambda: self.TRIAL_CREW_ENABLED and self.trial_crew.get(role, 0) < TRIAL_CREW_ROLE_LIMIT,
            'engineering': lambda: self.engineers < ENGINEER_LIMIT,
            'project_specialist': lambda: (
                self.PROJECT_SPECIALTIES_ENABLED
                and (self.project_specialists or {}).get(role, 0) < PROJECT_SPECIALIST_LIMIT
            ),
            'research': research_has_room,
            'expert': lambda: not self.safety_expert,
            'guard': lambda: self.guard_count < 2,
        }[group]()
        choices = [('original', localized_text('labor.original'))] if original else []
        if group in ('worker', 'engineering') and original:
            for job in self._ordered_jobs():
                compatible = (
                    self.preferred_role(job) == role
                    if group == 'worker'
                    else not job['engineer'] and not self.project_staffing_deadline_reason(job)
                )
                if job['status'] == 'active' and compatible:
                    choices.append((f'project:{job["id"]}', localized_text('labor.project').format(id=job['id'])))
        if group == 'engineering' and research_has_room():
            choices.append(('research', localized_text('engineer.research')))
        if group == 'research' and self.engineers < ENGINEER_LIMIT:
            choices.append(('engineering', localized_text('engineer.ship')))
        if group == 'admin' and not original:
            alternate = LABOR_ADMIN_EQUIVALENTS.get(role)
            if alternate and not self.admin_employed(alternate):
                choices.append((f'admin:{alternate}', ADMIN_ROLES[alternate]['label']))
        return choices

    @staticmethod
    def _labor_cost(case, reinstatement):
        if case['group'] == 'injury':
            if reinstatement:
                return 0.0
            incident = case['injury']
            profile = LABOR_INJURY_PROFILES[incident['severity']]
            award = profile['compensation'] + (profile['wage_shifts'] + incident['recovery_shifts']) * case['wage']
            return round(award * (1.0 if case['decided'] else 0.72), 2)
        if reinstatement:
            shifts = 6 if case['decided'] else 3
        else:
            shifts = 16 if case['decided'] else 8
        return round(case['wage'] * shifts, 2)

    def labor_case_view(self, case_id):
        """Return a labor case with its origin, hearing chance, placements and remedy costs, or None."""
        case = self._labor_case(case_id)
        if case is None:
            return None
        open_case = self._check_open() and case['state'] in ('pending', 'remedy')
        view = dict(
            case,
            origin=self.labor_case_origin(case),
            chance=case['hearing_chance'] if case['decided'] else self._labor_hearing_chance(case),
            available=open_case,
            placements=self._labor_placements(case) if open_case else [],
            reinstate_cost=self._labor_cost(case, True),
            settle_cost=self._labor_cost(case, False),
        )
        if case['group'] == 'injury':
            view['injury'] = case['injury'].copy()
            view['award'] = self._labor_cost(dict(case, decided=case['hearing']), False)
        return view

    def settle_labor_case(self, case_id):
        """Settle an open labor case by paying compensation."""
        case = self._labor_case(case_id)
        if not self._check_open() or case is None or case['state'] not in ('pending', 'remedy'):
            return False, localized_text('labor.unavailable')
        cost = self._labor_cost(case, False)
        if self.cash < cost:
            return False, localized_text('labor.funds')
        self._money(-cost)
        case.update(state='settled', paid=cost, closed=self.day)
        self._trim_labor_disputes()
        message = localized_text('labor.settled').format(id=case_id, amount=format_number(cost, 2))
        self._log(message)
        return True, message

    def reinstate_labor_case(self, case_id, placement='original'):
        """Close an open labor case by reinstating the employee in a chosen placement and paying the cost."""
        case = self._labor_case(case_id)
        if (
            not self._check_open()
            or case is None
            or case['group'] == 'injury'
            or case['state'] not in ('pending', 'remedy')
        ):
            return False, localized_text('labor.unavailable')
        if not isinstance(placement, str) or placement not in dict(self._labor_placements(case)):
            return False, localized_text('labor.no_position')
        cost = self._labor_cost(case, True)
        if self.cash < cost:
            return False, localized_text('labor.funds')
        group, role, grade = case['group'], case['role'], case['grade']
        target = int(placement.split(':', 1)[1]) if placement.startswith('project:') else None
        if placement in ('research', 'engineering'):
            group = placement
        elif placement.startswith('admin:'):
            role = placement.split(':', 1)[1]
        if group == 'worker':
            self.workers += 1
            self.specialists[role] += 1
            if grade == 'intern':
                self.interns[role] += 1
            elif grade != 'specialist':
                self.career_staff[role][grade] += 1
            if target is not None:
                self.assign_specialist(target, role, 1)
        elif group == 'engineering':
            self.engineers += 1
            if target is not None:
                self.assign_engineer(target)
        elif group == 'project_specialist':
            self._add_project_specialist(role)
        elif group == 'research':
            if self.research_program is None:
                self.research_program = self._new_research_program()
            self.research_program['engineers'] += 1
        elif group == 'admin':
            self.admin_staff[role] = True
            self.admin_grades[role] = grade
        elif group == 'trial':
            self.trial_crew[role] = self.trial_crew.get(role, 0) + 1
        elif group == 'expert':
            self.safety_expert = True
        else:
            self.guard_count += 1
        self._money(-cost)
        case.update(state='reinstated', paid=cost, closed=self.day, placement=placement)
        self._trim_labor_disputes()
        message = localized_text('labor.reinstated').format(id=case_id, amount=format_number(cost, 2))
        self._log(message)
        return True, message

    def _labor_disputes_consistent(self):
        def integer(value, lower, upper):
            return type(value) is int and lower <= value <= upper

        def number(value, lower, upper):
            return type(value) in (int, float) and lower <= value <= upper

        docket = self.labor_disputes
        if not isinstance(docket, dict) or set(docket) != {'serial', 'cases'}:
            return False
        serial, cases = docket['serial'], docket['cases']
        if not integer(serial, 0, 10**9) or not isinstance(cases, list) or len(cases) > serial:
            return False
        departments = dict(
            worker=(ROLES, CAREER_TIERS),
            injury=(ROLES, CAREER_TIERS),
            admin=(ADMIN_ROLES, ADMIN_GRADES),
            trial=(TRIAL_CREW_ROLES, ('',)),
            engineering=(('engineer',), ('',)),
            project_specialist=(PROJECT_SPECIALIST_ROLES, ('',)),
            research=(('research',), ('',)),
            expert=(('expert',), ('',)),
            guard=(('guard',), ('',)),
        )
        previous, closed_count = 0, 0
        fields = {
            'id',
            'group',
            'role',
            'grade',
            'filed',
            'hearing',
            'wage',
            'defense',
            'state',
            'decided',
            'closed',
            'hearing_chance',
            'paid',
            'placement',
        }
        injury_days, injury_events = set(), set()
        for case in cases:
            if not isinstance(case, dict) or not integer(case.get('id'), previous + 1, serial):
                return False
            injury_case = case.get('group') == 'injury'
            if set(case) != (fields | {'injury'} if injury_case else fields):
                return False
            previous = case['id']
            group, role, grade = case['group'], case['role'], case['grade']
            if (
                not all(isinstance(value, str) for value in (group, role, grade, case['state'], case['placement']))
                or group not in departments
                or role not in departments[group][0]
                or grade not in departments[group][1]
                or not integer(case['filed'], 1, self.day)
                or type(case['hearing']) is not int
                or case['hearing'] != case['filed'] + LABOR_HEARING_DAYS
                or not integer(case['decided'], 0, self.day)
                or not integer(case['closed'], 0, self.day)
                or not number(case['wage'], 0.01, 1e9)
                or round(case['wage'], 2) != case['wage']
                or not number(case['defense'], 0.15 if injury_case else 0.45, 0.78 if injury_case else 0.75)
                or not number(case['hearing_chance'], 0, 0.9)
                or not number(case['paid'], 0, 36e9 if injury_case else 16e9)
            ):
                return False
            state = case['state']
            if injury_case:
                injury = case['injury']
                if (
                    not isinstance(injury, dict)
                    or set(injury) != {'event_id', 'severity', 'safety', 'safety_score', 'recovery_shifts'}
                    or not integer(injury['event_id'], 1, self.event_serial)
                    or injury['severity'] not in LABOR_INJURY_PROFILES
                    or injury['safety'] not in LABOR_INJURY_POLICY
                    or not number(injury['safety_score'], 0, 100)
                    or round(injury['safety_score'], 1) != injury['safety_score']
                    or not integer(injury['recovery_shifts'], 1, 3)
                    or case['filed'] < 2
                    or case['filed'] in injury_days
                    or injury['event_id'] in injury_events
                    or state not in ('pending', 'won', 'settled')
                ):
                    return False
                event_id = injury['event_id']
                if self.yard_events and event_id >= self.yard_events[0]['id']:
                    event = next((e for e in self.yard_events if e['id'] == event_id), None)
                    if not event or (event['day'], event['kind'], event['resource']) != (
                        case['filed'],
                        'incident',
                        role,
                    ):
                        return False
                filing, defense = self._labor_injury_odds(injury)
                if (
                    case['defense'] != defense
                    or random.Random(f'injury-filing/{self.seed}/{case["filed"]}').random() >= filing
                    or (case['decided'] and state == 'settled' and case['closed'] != case['decided'])
                ):
                    return False
                injury_days.add(case['filed'])
                injury_events.add(event_id)
            if case['decided']:
                if case['decided'] != case['hearing'] or case['hearing_chance'] < case['defense']:
                    return False
                draw = random.Random(f'labor-hearing/{self.seed}/{case["id"]}/{case["hearing"]}').random()
                if (draw < case['hearing_chance']) != (state == 'won'):
                    return False
            elif case['hearing_chance']:
                return False
            if state == 'pending':
                if case['decided'] or case['closed'] or self.day >= case['hearing']:
                    return False
            elif state == 'remedy':
                if not case['decided'] or case['closed']:
                    return False
            elif state == 'won':
                if not case['decided'] or case['closed'] != case['decided']:
                    return False
            elif state in ('settled', 'reinstated'):
                minimum = case['decided'] or case['filed']
                maximum = self.day if case['decided'] else case['hearing'] - 1
                if not minimum <= case['closed'] <= maximum or case['paid'] != self._labor_cost(
                    case, state == 'reinstated'
                ):
                    return False
            else:
                return False
            if state not in ('settled', 'reinstated') and case['paid']:
                return False
            if state == 'reinstated':
                destination = case['placement']
                valid = destination == 'original' or (group, destination) in (
                    ('engineering', 'research'),
                    ('research', 'engineering'),
                )
                if group in ('worker', 'engineering') and destination.startswith('project:'):
                    value = destination.split(':', 1)[1]
                    valid = value.isascii() and value.isdigit() and len(value) <= 10 and 0 < int(value) < self.next_id
                if group == 'admin' and destination.startswith('admin:'):
                    valid = destination.split(':', 1)[1] == LABOR_ADMIN_EQUIVALENTS.get(role)
                if not valid:
                    return False
            elif case['placement']:
                return False
            closed_count += bool(case['closed'])
        return closed_count <= LABOR_CLOSED_HISTORY and len(injury_days) <= self.policy_totals['incidents']
