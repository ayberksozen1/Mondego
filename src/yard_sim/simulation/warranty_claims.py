"""Delivery warranty and marine claims after a vessel is handed over."""

import math
import random

from yard_sim.catalogs.contracts import (
    MARINE_CLOSED_MESSAGES,
    MARINE_EVALUATION_DAYS,
    MARINE_HEARING_DAYS,
    WARRANTY_DAYS,
)
from yard_sim.catalogs.management import ADMIN_GRADES
from yard_sim.catalogs.performance import INTERMEDIATE_REPAIR_COST
from yard_sim.presentation.labels import format_euros, format_number
from yard_sim.resources import localized_text


class WarrantyClaims:
    """Run the warranty of delivered vessels and the marine claims against the yard."""

    def _warranty_risk(self, job, *, forecast=False):
        "Risk of a warranty claim during the coverage window, in percent."
        measured_work = job['quality_work']
        quality = self.job_quality(job) if measured_work or forecast else 76.0
        reports = job.get('hull_test', {}).get('reports', ())
        if reports:
            hull_quality = min(reports[-1]['scores'])
            quality = 0.80 * quality + 0.20 * hull_quality if measured_work else hull_quality
        rushed = min(1.0, job.get('warranty_rushed_work', 0.0) / measured_work) if measured_work else 0.0
        rework_cost = job['costs']['rework']
        if job.get('intermediate_check', {}).get('state') == 'repaired':
            rework_cost -= INTERMEDIATE_REPAIR_COST
        if (audit := job.get('quality_audit', {})).get('state') == 'repaired':
            rework_cost -= self._quality_audit_terms(job, audit['phase'])['repair_fee']
        rework_cost = max(0.0, rework_cost)
        rework = min(8.0, 250.0 * rework_cost / job['price'])
        return round(min(38.0, 2.0 + 0.24 * max(0.0, 92.0 - quality) + 12.0 * rushed + rework), 1)

    def _warranty_plan(self, job):
        risk = self._warranty_risk(job)
        rng = random.Random(f'entrega-garantia/{self.seed}/{job["id"]}')
        notice_day = job['delivered_day'] + rng.randint(3, WARRANTY_DAYS) if rng.random() * 100 < risk else 0
        return risk, notice_day

    def _start_warranty(self, job):
        if not self.WARRANTY_ENABLED:
            job['warranty'] = None
            return
        risk, notice_day = self._warranty_plan(job)
        job['warranty'] = dict(risk=risk, notice_day=notice_day, claim_day=0, cost=0.0, reputation_lost=0)

    @staticmethod
    def _warranty_charge(job, risk):
        return round(max(850.0, 0.027 * job['price'] + 17.0 * risk), 2)

    @staticmethod
    def _warranty_reputation(risk):
        return 3 + int(risk >= 20.0) + int(risk >= 30.0)

    def warranty_status(self, job):
        """A delivered vessel's warranty state with its end day, risk and any claim's day, cost and reputation loss."""
        warranty = job.get('warranty')
        if warranty is None:
            return dict(state='archive', until=0, risk=0.0, claim_day=0, cost=0.0, reputation_lost=0)
        until = job['delivered_day'] + WARRANTY_DAYS
        state = 'repaired' if warranty['claim_day'] else 'expired' if self.day > until else 'covered'
        return dict(
            state=state,
            until=until,
            risk=warranty['risk'],
            claim_day=warranty['claim_day'],
            cost=warranty['cost'],
            reputation_lost=warranty['reputation_lost'],
        )

    def warranty_claims(self, start_day=None, end_day=None):
        """The warranty claims made between two days inclusive (from day 1 to today by default), earliest first."""
        first = 1 if start_day is None else start_day
        last = self.day if end_day is None else end_day
        claims = []
        for job in reversed(self.completed):
            delivered = job['delivered_day']
            if delivered + WARRANTY_DAYS < first:
                break
            if delivered >= last:
                continue
            warranty = job.get('warranty')
            if warranty and warranty['claim_day'] and first <= warranty['claim_day'] <= last:
                claims.append(
                    dict(
                        job_id=job['id'],
                        name=job['name'],
                        day=warranty['claim_day'],
                        cost=warranty['cost'],
                        reputation_lost=warranty['reputation_lost'],
                    )
                )
        return sorted(claims, key=lambda row: (row['day'], row['job_id']))

    @staticmethod
    def warranty_claim_message(name, cost, reputation_lost):
        """The log message of a warranty repair."""
        return f'Warranty repair · {name}. Paid {format_euros(cost, 2)}. Reputation −{reputation_lost}.'

    def _process_delivery_warranty(self):
        if not self.WARRANTY_ENABLED:
            return
        for job in reversed(self.completed):
            if job['delivered_day'] + WARRANTY_DAYS < self.day:
                break
            warranty = job.get('warranty')
            if not warranty or warranty['claim_day'] or warranty['notice_day'] != self.day:
                continue
            cost = self._warranty_charge(job, warranty['risk'])
            loss = min(self.reputation, self._warranty_reputation(warranty['risk']))
            self._money(-cost)
            self.reputation -= loss
            warranty.update(claim_day=self.day, cost=cost, reputation_lost=loss)
            self._log(self.warranty_claim_message(job['name'], cost, loss))
            self._reimburse_project_claim(job, 'warranty', cost)

    def marine_incident_risk(self, job):
        """Fictional probability, in percent, per new delivery and warranty window."""
        if not self.WARRANTY_ENABLED or job.get('refit'):
            return 0.0
        historical = 'delivered_day' in job
        if historical and (not job.get('warranty') or not job.get('quality_work')):
            return 0.0
        risk = job['warranty']['risk'] if historical else self._warranty_risk(job, forecast=True)
        return round(0.08 + 0.16 * risk, 2)

    def _marine_incident_plan(self, job):
        risk = self.marine_incident_risk(job)
        rng = random.Random(f'marine-incident/{self.seed}/{job["id"]}')
        day = job['delivered_day'] + rng.randint(4, WARRANTY_DAYS) if rng.random() * 100 < risk else 0
        return dict(risk=risk, incident_day=day)

    def _marine_evaluation(self, job, opened_day):
        warranty = job['warranty']
        rng = random.Random(f'marine-evaluation/{self.seed}/{job["id"]}')
        defect_chance = min(75.0, 10.0 + 1.4 * warranty['risk'])
        repaired = 0 < warranty['claim_day'] <= opened_day
        if repaired:
            defect_chance *= 0.65
        defect = rng.random() * 100 < defect_chance
        severe = rng.random() < 0.24 + 0.004 * warranty['risk']
        damages = round(max(2200.0, min(220000.0, job['price'] * (0.055 if severe else 0.028))), 2)
        settlement = round(damages * (0.58 if defect else 0.35), 2)
        defense = round(max(450.0, min(6500.0, 0.04 * damages)), 2)
        chance = round((64.0 if defect else 21.0) + 0.4 * warranty['risk'], 2)
        return dict(
            defect=defect,
            repaired=repaired,
            damages=damages,
            settlement=settlement,
            defense=defense,
            base_chance=chance,
        )

    @staticmethod
    def _marine_adverse_chance(evaluation, grade):
        effect = ADMIN_GRADES[grade]['effect'] if grade else 0.0
        return round(evaluation['base_chance'] * (1.0 - 0.28 * effect), 2)

    def _marine_ruling(self, job, evaluation, grade):
        chance = self._marine_adverse_chance(evaluation, grade)
        draw = random.Random(f'marine-ruling/{self.seed}/{job["id"]}').random() * 100
        liable = draw < chance
        cost = round(evaluation['defense'] + (evaluation['damages'] if liable else 0.0), 2)
        return ('liable' if liable else 'dismissed'), cost

    def _scheduled_hearing_defense(self, through_day):
        hearings = [
            (case, case['decision_day'] + MARINE_HEARING_DAYS)
            for case in self.marine_claims
            if case['state'] == 'hearing'
        ]
        hearings = [(case, day) for case, day in hearings if self.day < day <= through_day]
        if not hearings:
            return {}
        delivered = {job['id']: job for job in self.completed}
        by_day = {}
        for case, day in hearings:
            evaluation = self._marine_evaluation(delivered[case['job_id']], case['opened_day'])
            by_day[day] = round(by_day.get(day, 0.0) + evaluation['defense'], 2)
        return by_day

    def _process_marine_claims(self):
        if not self.WARRANTY_ENABLED:
            return
        pending = [case for case in self.marine_claims if case['state'] in ('investigation', 'hearing')]
        by_id = {case['job_id']: case for case in pending}
        for job in reversed(self.completed):
            if self.day > job['delivered_day'] + WARRANTY_DAYS and not by_id:
                break
            exposure = job.get('marine_exposure')
            if not exposure:
                continue
            if exposure['incident_day'] == self.day:
                loss = min(self.reputation, 2)
                self.reputation -= loss
                self.marine_claims.append(
                    dict(
                        job_id=job['id'],
                        opened_day=self.day,
                        decision_day=0,
                        lawyer_grade=None,
                        cost=0.0,
                        incident_reputation_lost=loss,
                        resolution_reputation_lost=0,
                        state='investigation',
                    )
                )
                self._log(localized_text('marine.accident').format(name=job['name']))
            case = by_id.pop(job['id'], None)
            if case is None:
                continue
            if case['state'] == 'investigation' and self.day >= case['opened_day'] + MARINE_EVALUATION_DAYS:
                case['state'] = 'decision'
                self._log(localized_text('marine.evaluation').format(name=job['name']))
            elif case['state'] == 'hearing' and self.day >= case['decision_day'] + MARINE_HEARING_DAYS:
                evaluation = self._marine_evaluation(job, case['opened_day'])
                state, cost = self._marine_ruling(job, evaluation, case['lawyer_grade'])
                self._close_marine_case(job, case, state, cost, 5 if state == 'liable' else 0)

    def _close_marine_case(self, job, case, state, cost, reputation):
        loss = min(self.reputation, reputation)
        self._money(-cost)
        self.reputation -= loss
        case.update(state=state, cost=cost, resolution_reputation_lost=loss)
        self._log(MARINE_CLOSED_MESSAGES[state].format(name=job['name'], cost=format_number(cost, 2), loss=loss))
        self._reimburse_project_claim(job, 'marine', self._marine_compensation(job, case, state, cost))

    def _marine_response_options(self, case):
        """Whether the yard can still settle a case, with the reason when its hearing falls after a timed session ends."""
        state = case['state']
        if state not in ('decision', 'hearing'):
            return False, ''
        hearing = (case['decision_day'] if state == 'hearing' else self.day) + MARINE_HEARING_DAYS
        if not self.arrival_within_session(hearing):
            return True, localized_text('marine.hearing_deadline').format(day=hearing, deadline=self.last_playable_day)
        return state == 'decision', ''

    def _marine_case_view(self, case, job):
        state = case['state']
        until = case['opened_day'] + MARINE_EVALUATION_DAYS
        view = dict(
            case,
            name=job['name'],
            type=job['type'],
            quality=self.job_quality(job),
            accident_risk=job['marine_exposure']['risk'],
            warranty_until=job['delivered_day'] + WARRANTY_DAYS,
            evaluation_day=until,
            hearing_day=0,
        )
        if state != 'investigation':
            evaluation = self._marine_evaluation(job, case['opened_day'])
            grade = self.admin_grades.get('lawyer') if state == 'decision' else case['lawyer_grade']
            view.update(evaluation, lawyer_grade=grade, adverse_chance=self._marine_adverse_chance(evaluation, grade))
        policy = self.project_insurance_status(job)
        view['insurer_paid'] = policy['marine_reimbursed'] if policy else 0.0
        view['can_respond'], view['hearing_blocker'] = self._marine_response_options(case)
        if view['can_respond']:
            view['settlement_reimbursement'] = self.project_insurance_reimbursement(job, 'marine', view['settlement'])
            view['liability_reimbursement'] = self.project_insurance_reimbursement(job, 'marine', view['damages'])
        if state in ('hearing', 'liable', 'dismissed'):
            view['hearing_day'] = case['decision_day'] + MARINE_HEARING_DAYS
        return view

    def marine_cases(self):
        """The view of every marine claim, open decisions first and then the newest."""
        if not self.marine_claims:
            return []
        deliveries = {job['id']: job for job in self.completed}
        rank = {'decision': 0, 'investigation': 1, 'hearing': 2}
        cases = sorted(
            self.marine_claims, key=lambda case: (rank.get(case['state'], 3), -case['opened_day'], -case['job_id'])
        )
        return [self._marine_case_view(case, deliveries[case['job_id']]) for case in cases]

    def marine_case(self, job_id):
        """The view of the marine claim on a delivered vessel, or None when it has none."""
        case = next((case for case in self.marine_claims if case['job_id'] == job_id), None)
        if case:
            job = next(job for job in reversed(self.completed) if job['id'] == job_id)
            return self._marine_case_view(case, job)
        return None

    def marine_case_news(self, day=None):
        """The most important marine claim milestone on a day (today by default) with its message, or None."""
        day = self.day if day is None else day
        milestones = {'evaluation': 0, 'accident': 1, 'ruling': 2}
        news = []
        for case in self.marine_claims:
            if case['opened_day'] + MARINE_EVALUATION_DAYS == day:
                news.append(('evaluation', case))
            elif case['opened_day'] == day:
                news.append(('accident', case))
            elif case['state'] in ('liable', 'dismissed') and case['decision_day'] + MARINE_HEARING_DAYS == day:
                news.append(('ruling', case))
        if not news:
            return None
        kind, case = min(news, key=lambda item: (milestones[item[0]], item[1]['job_id']))
        job = next(job for job in reversed(self.completed) if job['id'] == case['job_id'])
        if kind == 'ruling':
            template = MARINE_CLOSED_MESSAGES[case['state']]
        elif kind == 'accident':
            template = localized_text('marine.accident')
        else:
            template = localized_text('marine.evaluation')
        message = template.format(
            name=job['name'], cost=format_number(case['cost'], 2), loss=case['resolution_reputation_lost']
        )
        return dict(job_id=job['id'], kind=kind, message=message)

    def respond_marine_case(self, job_id, choice):
        """Settle a marine claim now, or take it to a hearing for a ruling."""
        if not self._check_open() or type(job_id) is not int or choice not in ('settle', 'ruling'):
            return False, localized_text('marine.no_choice')
        case = next((case for case in self.marine_claims if case['job_id'] == job_id), None)
        if not case:
            return False, localized_text('marine.no_choice')
        can_respond, hearing_blocker = self._marine_response_options(case)
        if not can_respond:
            return False, localized_text('marine.no_choice')
        if choice == 'ruling' and hearing_blocker:
            return False, hearing_blocker
        job = next(job for job in reversed(self.completed) if job['id'] == job_id)
        evaluation = self._marine_evaluation(job, case['opened_day'])
        grade = self.admin_grades.get('lawyer')
        if choice == 'ruling':
            case.update(state='hearing', decision_day=self.day, lawyer_grade=grade)
            message = localized_text('marine.hearing_set').format(day=self.day + MARINE_HEARING_DAYS)
            self._log(message)
            return True, message
        reimbursement = self.project_insurance_reimbursement(job, 'marine', evaluation['settlement'])
        if self.cash < round(evaluation['settlement'] - reimbursement, 2):
            return False, localized_text('marine.funds')
        case.update(decision_day=self.day, lawyer_grade=None)
        self._close_marine_case(job, case, 'settled', evaluation['settlement'], 1)
        return True, localized_text('marine.settled')

    def _marine_claims_consistent(self):
        if (
            not isinstance(self.marine_claims, list)
            or len(self.marine_claims) > len(self.completed)
            or any('marine_exposure' in job for job in self.offers + self.jobs)
        ):
            return False
        tracked = {}
        for job in self.completed:
            if 'marine_exposure' not in job:
                continue
            record = job['marine_exposure']
            if (
                not self.marine_incident_risk(job)
                or not isinstance(record, dict)
                or type(record.get('incident_day')) is not int
                or type(record.get('risk')) not in (int, float)
                or record != self._marine_incident_plan(job)
            ):
                return False
            if 0 < record['incident_day'] <= self.day:
                tracked[job['id']] = job
        fields = {
            'job_id',
            'opened_day',
            'decision_day',
            'lawyer_grade',
            'cost',
            'incident_reputation_lost',
            'resolution_reputation_lost',
            'state',
        }
        for case in self.marine_claims:
            if not isinstance(case, dict) or set(case) != fields:
                return False
            if any(
                type(case[key]) is not int
                for key in (
                    'job_id',
                    'opened_day',
                    'decision_day',
                    'incident_reputation_lost',
                    'resolution_reputation_lost',
                )
            ):
                return False
            job = tracked.pop(case['job_id'], None)
            if job is None or case['opened_day'] != job['marine_exposure']['incident_day']:
                return False
            if not 0 <= case['incident_reputation_lost'] <= 2:
                return False
            report, decision = case['opened_day'] + MARINE_EVALUATION_DAYS, case['decision_day']
            state, grade, cost = case['state'], case['lawyer_grade'], case['cost']
            if grade is not None and (not isinstance(grade, str) or grade not in ADMIN_GRADES):
                return False
            if type(cost) not in (int, float) or not math.isfinite(cost):
                return False
            expected_cost, max_loss = 0.0, 0
            if state in ('investigation', 'decision'):
                if state != ('decision' if report <= self.day else 'investigation') or decision or grade is not None:
                    return False
            elif not report <= decision <= self.day:
                return False
            elif state == 'settled':
                if grade is not None:
                    return False
                expected_cost, max_loss = self._marine_evaluation(job, case['opened_day'])['settlement'], 1
            elif state == 'hearing':
                if self.day >= decision + MARINE_HEARING_DAYS:
                    return False
            elif state in ('liable', 'dismissed'):
                if self.day < decision + MARINE_HEARING_DAYS:
                    return False
                evaluation = self._marine_evaluation(job, case['opened_day'])
                outcome, expected_cost = self._marine_ruling(job, evaluation, grade)
                if state != outcome:
                    return False
                max_loss = 5 if outcome == 'liable' else 0
            else:
                return False
            if cost != expected_cost or not 0 <= case['resolution_reputation_lost'] <= max_loss:
                return False
        return not tracked

    def _delivery_warranty_consistent(self, job):
        rushed = job.get('warranty_rushed_work', 0.0)
        if (
            type(rushed) not in (int, float)
            or not math.isfinite(rushed)
            or not 0.0 <= rushed <= job['quality_work'] + 0.00001
        ):
            return False
        if 'delivered_day' not in job:
            return 'warranty' not in job
        if 'warranty' not in job:
            return False
        record = job['warranty']
        if record is None:
            return True
        if not isinstance(record, dict) or set(record) != {
            'risk',
            'notice_day',
            'claim_day',
            'cost',
            'reputation_lost',
        }:
            return False
        risk, notice_day = self._warranty_plan(job)
        claim_day = notice_day if 0 < notice_day <= self.day else 0
        if any(type(record[key]) is not int for key in ('notice_day', 'claim_day', 'reputation_lost')):
            return False
        if any(type(record[key]) not in (int, float) for key in ('risk', 'cost')):
            return False
        if record['risk'] != risk or record['notice_day'] != notice_day or record['claim_day'] != claim_day:
            return False
        cost = self._warranty_charge(job, risk) if claim_day else 0.0
        maximum_loss = self._warranty_reputation(risk) if claim_day else 0
        return record['cost'] == cost and 0 <= record['reputation_lost'] <= maximum_loss
