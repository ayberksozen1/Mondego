"""Billing stages of a contract and the insurance of a project."""

from yard_sim.catalogs.contracts import (
    INSURANCE_ADVISOR_DISCOUNT,
    INSURANCE_TERM_FIELDS,
    MARINE_HEARING_DAYS,
    PROJECT_INSURANCE_PLANS,
    WARRANTY_DAYS,
)
from yard_sim.catalogs.facilities import SUBMERSIBLES
from yard_sim.catalogs.management import ADMIN_GRADES
from yard_sim.presentation.labels import format_number
from yard_sim.resources import localized_text
from yard_sim.simulation.change_orders import ChangeOrders
from yard_sim.simulation.contract_terms import ContractTerms


class ProjectInsurance:
    """Bill a project in stages and insure it against marine losses."""

    @staticmethod
    def billing_label(job, key):
        """The display label of a job's intermediate or final invoice."""
        if key == 'final':
            return localized_text('commercial.billing_label.1')
        return (
            localized_text('commercial.billing_label.2')
            if job.get('refit')
            else localized_text('commercial.billing_label.3')
        )

    @staticmethod
    def billing_stage(job):
        """The project stage whose completion issues the intermediate invoice."""
        return 2 if job.get('refit') else 0

    @staticmethod
    def billing_terms(job):
        """The advance, intermediate and final amounts a job is billed, the final one including any change-order fee."""
        price = job['price']
        advance = round(price * ContractTerms.contract_advance_rate(job), 2)
        hull = round(price * 0.25, 2)
        final = price - advance - hull + ChangeOrders.change_order_fee(job)
        return dict(advance=advance, hull=hull, final=round(final, 2))

    @staticmethod
    def _start_billing(job):
        job['billing'] = dict(hull=None, final=None)
        job['satisfaction'] = None
        job['delivery_environment'] = None

    def _credit_delivery(self, job, late):
        environment = self.environment_score
        punctuality = max(0, 100 - 8 * late)
        score = 0.42 * punctuality + 0.20 * environment
        score += 0.38 * self.job_quality(job)
        if job.get('refit_survey', {}).get('state') == 'renegotiated':
            score = max(0.0, score - 5)
        satisfaction = round(score, 1)
        job['satisfaction'], job['delivery_environment'] = satisfaction, environment
        key = str(job['customer_id'])
        buyer = self.customer_book.setdefault(
            key, dict(name=job['customer_name'], deliveries=0, last_day=0, last_score=0.0)
        )
        buyer.update(deliveries=buyer['deliveries'] + 1, last_day=self.day, last_score=satisfaction)
        change = (3 if not late else -min(10, late)) + (2 if satisfaction >= 80 else -2 if satisfaction < 55 else 0)
        self.reputation = max(0, min(100, self.reputation + change))
        if (
            job.get('marketing_lead')
            and self.admin_employed('marketing')
            and not late
            and satisfaction >= 80
            and self.reputation < 100
        ):
            self.reputation += 1
            job['marketing_reference'] = True
            self._log(localized_text('admin_commercial.marketing.reference').format(name=job['name']))

    @staticmethod
    def insurance_advisor_discount(grade):
        """The premium discount an insurance specialist of the given grade obtains, as a fraction."""
        return round(INSURANCE_ADVISOR_DISCOUNT * ADMIN_GRADES.get(grade, {}).get('effect', 0.0), 4)

    @classmethod
    def _insurance_quote(cls, job, plan, advisor_grade=None):
        spec = PROJECT_INSURANCE_PLANS[plan]
        price = job['price']
        rate = spec['premium_rate'] * (1.20 if job['type'] in SUBMERSIBLES else 1.0)
        standard = round(max(spec['premium_min'], price * rate), 2)
        premium = round(standard * (1.0 - cls.insurance_advisor_discount(advisor_grade)), 2)
        return dict(
            plan=plan,
            label=spec['label'],
            marine=spec['marine'],
            standard_premium=standard,
            premium=premium,
            advisor_grade=advisor_grade,
            deductible=round(max(spec['deductible_min'], price * spec['deductible_rate']), 2),
            limit=round(max(spec['limit_min'], price * spec['limit_rate']), 2),
            premium_saved=round(standard - premium, 2),
        )

    def _project_policy_terms(self, job):
        policy = job['project_insurance']
        locked = policy.get('terms')
        if locked is None:
            return self._insurance_quote(job, policy['plan'])
        spec = PROJECT_INSURANCE_PLANS[policy['plan']]
        return dict(
            locked,
            plan=policy['plan'],
            label=spec['label'],
            marine=spec['marine'],
            premium_saved=round(locked['standard_premium'] - locked['premium'], 2),
        )

    def project_insurance_options(self, job):
        """Read-only quotes for offers and signed new builds before delivery."""
        if (
            not self.WARRANTY_ENABLED
            or not job
            or job.get('refit')
            or 'delivered_day' in job
            or 'project_insurance' in job
        ):
            return ()
        grade = self.admin_grades.get('insurance_specialist')
        return tuple(self._insurance_quote(job, plan, grade) for plan in PROJECT_INSURANCE_PLANS)

    def project_insurance_status(self, job):
        """The terms of the job's insurance policy with its period and reimbursements so far, or None when uninsured."""
        policy = job.get('project_insurance')
        if not policy:
            return None
        terms = self._project_policy_terms(job)
        payments = policy['reimbursements']
        total = round(sum(payments.values()), 2)
        end = job['delivered_day'] + WARRANTY_DAYS if 'delivered_day' in job else None
        return dict(
            terms,
            bought_day=policy['bought_day'],
            until=end,
            paid=total,
            remaining=round(terms['limit'] - total, 2),
            warranty_reimbursed=payments.get('warranty', 0.0),
            marine_reimbursed=payments.get('marine', 0.0),
        )

    def buy_project_insurance(self, job_id, plan):
        """Pay the premium of an insurance plan for an offer or a new build before delivery."""
        job = self._job(job_id) if type(job_id) is int else None
        if not self._check_open() or not isinstance(plan, str):
            return False, localized_text('insurance.not_available')
        terms = next((row for row in self.project_insurance_options(job) if row['plan'] == plan), None)
        if terms is None:
            return False, localized_text('insurance.not_available')
        if self.cash < terms['premium']:
            return False, localized_text('insurance.funds')
        self._money(-terms['premium'])
        job['project_insurance'] = dict(
            plan=plan, bought_day=self.day, reimbursements={}, terms={key: terms[key] for key in INSURANCE_TERM_FIELDS}
        )
        message = localized_text('insurance.bought').format(
            name=job['name'], plan=terms['label'], premium=format_number(terms['premium'], 2)
        )
        self._log(message)
        return True, message

    @staticmethod
    def _insurance_amount(terms, reimbursements, covered_cost):
        available = terms['limit'] - sum(reimbursements.values())
        return round(max(0.0, min(available, covered_cost - terms['deductible'])), 2)

    def project_insurance_reimbursement(self, job, source, covered_cost):
        """Preview the payment on a specific eligible expense without booking it."""
        policy = job.get('project_insurance')
        if not policy or not covered_cost or source not in ('warranty', 'marine'):
            return 0.0
        payments = policy['reimbursements']
        terms = self._project_policy_terms(job)
        if source in payments or (source == 'marine' and not terms['marine']):
            return 0.0
        return self._insurance_amount(terms, payments, covered_cost)

    def _reimburse_project_claim(self, job, source, covered_cost):
        policy = job.get('project_insurance')
        if not policy or not covered_cost or source in policy['reimbursements']:
            return
        if source == 'marine' and not PROJECT_INSURANCE_PLANS[policy['plan']]['marine']:
            return
        payment = self.project_insurance_reimbursement(job, source, covered_cost)
        policy['reimbursements'][source] = payment
        if payment:
            self._money(payment)
            self._log(localized_text('insurance.reimbursed').format(name=job['name'], amount=format_number(payment, 2)))

    def _marine_compensation(self, job, case, state, cost):
        if state == 'settled':
            return cost
        if state == 'liable':
            return self._marine_evaluation(job, case['opened_day'])['damages']
        return 0.0

    def _project_policies_consistent(self):
        if any('project_insurance' in offer for offer in self.offers):
            return False
        cases = {case['job_id']: case for case in self.marine_claims}
        for job in self.jobs + self.completed:
            if 'project_insurance' not in job:
                continue
            policy = job['project_insurance']
            end = job.get('delivered_day', self.day)
            if (
                job.get('refit')
                or not isinstance(policy, dict)
                or set(policy) - {'terms'} != {'plan', 'bought_day', 'reimbursements'}
                or not isinstance(policy['plan'], str)
                or policy['plan'] not in PROJECT_INSURANCE_PLANS
                or type(policy['bought_day']) is not int
                or not job['accepted_day'] <= policy['bought_day'] <= end
            ):
                return False
            payments = policy['reimbursements']
            if not isinstance(payments, dict) or any(type(val) not in (int, float) for val in payments.values()):
                return False
            if 'terms' in policy:
                locked = policy['terms']
                if not isinstance(locked, dict) or set(locked) != set(INSURANCE_TERM_FIELDS):
                    return False
                grade = locked['advisor_grade']
                if grade is not None and (not isinstance(grade, str) or grade not in ADMIN_GRADES):
                    return False
                quoted = self._insurance_quote(job, policy['plan'], grade)
                if any(
                    type(locked[key]) not in (int, float) or locked[key] != quoted[key]
                    for key in INSURANCE_TERM_FIELDS
                    if key != 'advisor_grade'
                ):
                    return False
            terms = self._project_policy_terms(job)
            warranty = job.get('warranty')
            expenses = []
            if warranty and warranty['claim_day']:
                expenses.append((warranty['claim_day'], 'warranty', warranty['cost']))
            case = cases.get(job['id'])
            if terms['marine'] and case and case['state'] in ('settled', 'liable'):
                day = case['decision_day'] + (MARINE_HEARING_DAYS if case['state'] == 'liable' else 0)
                expenses.append((day, 'marine', self._marine_compensation(job, case, case['state'], case['cost'])))
            expected = {}
            # Warranty runs before marine rulings in a shift; same-day manual settlements are later too.
            for _day, source, expense in sorted(expenses, key=lambda item: (item[0], item[1] != 'warranty')):
                expected[source] = self._insurance_amount(terms, expected, expense)
            if payments != expected:
                return False
        return True
