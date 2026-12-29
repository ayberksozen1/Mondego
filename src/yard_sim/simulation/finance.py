"""Finance: cash accounting, invoices and receivables, loans, term deposits and cash
forecasts.
"""

import copy
import math
import random

from yard_sim.catalogs.banking import LOAN_MONTH_DAYS, LOAN_TERMS
from yard_sim.catalogs.campaign import DEVELOPER_CASH_RESERVE
from yard_sim.catalogs.contracts import (
    ACCOUNTANT_ADVANCE_DAYS,
    CASH_PROJECTION_DAYS,
    FINANCE_RATE_DISCOUNT,
    TERM_DEPOSIT_BASE_RATE,
    TERM_DEPOSIT_CAP,
    TERM_DEPOSIT_DAYS,
    TERM_DEPOSIT_MIN,
    TERM_DEPOSIT_RESERVE,
)
from yard_sim.catalogs.materials import ENGINE_MODELS
from yard_sim.catalogs.trades import INSPECTION_PREMIUM
from yard_sim.presentation.labels import format_euros, format_number
from yard_sim.resources import localized_text
from yard_sim.simulation.contracts import ContractOperations


class FinanceOperations:
    """Cash accounting, scheduled payments and finance forecasts."""

    def _money(self, amount, *, record=True):
        amount = round(float(amount), 2)
        self.cash = round(self.cash + amount, 2)
        if self.developer_mode:
            self.cash = max(self.cash, DEVELOPER_CASH_RESERVE)
        if not record:
            return
        if amount >= 0:
            self.stats['revenue'] += amount
            self._income += amount
        else:
            self.stats['expenses'] -= amount
            self._expense -= amount

    def financial_condition(self):
        """The financial condition ('good', 'fair' or 'poor') and the cash runway in days of current costs."""
        runway = max(0.0, self.cash) / max(1.0, self.daily_cost())
        if self.bankrupt or runway < 3:
            return 'poor', runway
        if runway < 10:
            return 'fair', runway
        return 'good', runway

    def _yard_fixed_cost(self):
        support = self.support_effects()
        return (
            800
            + 180 * self.upgrades['bay']
            - 100 * self.buildings['administration']
            + support['upkeep']
            - support['savings']
        )

    def daily_cost(self, utilities=None):
        """Quote a shift's recurring costs using the applicable utility meter readings."""
        wages = self.payroll_daily()
        fixed = self._yard_fixed_cost()
        utilities = self.utility_projection() if utilities is None else utilities
        savings, cleanup = self._policy_budget()
        return round(
            wages
            + fixed
            + self.loan_interest_daily()
            - (savings - cleanup)
            + utilities['energy_cost']
            + utilities['water_cost']
            + utilities['opex']
            + self.protection_daily_cost(),
            2,
        )

    def _post_shift_expenses(self, utilities):
        self._money(-self.daily_cost(utilities))
        self._record_utilities(utilities)
        self.protection_totals['staff_cost'] += self.protection_daily_cost()
        # Assigned wages are the project's share of the payroll already charged above.
        for job in self.jobs:
            job['costs']['wages'] += self.job_wages(job)

    def handover_invoice_amounts(self, job):
        """Quote today's final invoice for both the delivery screens and handover."""
        price = job['price']
        days_late = max(0, self.day - job['due'])
        penalty = min(price * 0.2, price * 0.01 * days_late)
        # An extension can delay the penalty while retaining the original premium deadline.
        premium = 0
        if self.day <= self.performance_due(job) and self.spec_can_deliver(job):
            premium = round(price * INSPECTION_PREMIUM, 2)
        rush_bonus = self.rush_bonus(job, self.day)
        payment = round(self.billing_terms(job)['final'] - penalty + premium + rush_bonus, 2)
        return dict(payment=payment, penalty=round(penalty, 2), premium=premium, rush_bonus=rush_bonus)

    def _contract_payments(self, job):
        """Return billed and received amounts, both including the advance at signing."""
        advance = self.billing_terms(job)['advance']
        bills = self.payment_history(job)
        return dict(
            billed=advance + sum(bill['amount'] for bill in bills),
            received=advance + sum(bill['amount'] for bill in bills if bill['paid_day']),
        )

    def cancellation_charge(self, job):
        """Quote the refund of receipts plus 10% of the contract price."""
        received = self._contract_payments(job)['received']
        return round(received + job['price'] * 0.10, 2)

    def _invoice(self, job, key, amount):
        billing = job['billing']
        if billing[key] is not None:
            return
        due = self.day + (2 if key == 'hull' else 1)
        rng = random.Random(self.seed * 32452843 + job['id'] * 49999 + (179 if key == 'hull' else 523))
        extra = rng.randint(2, 6) if rng.random() < 0.35 else 0
        invoice = dict(amount=round(amount, 2), issued=self.day, due=due, settlement=due + extra, paid_day=0)
        billing[key] = invoice
        label = self.billing_label(job, key)
        self._log(f'{job["customer_name"]} · {label} {format_euros(amount)}. Due on day {due}.')
        if due + extra == self.day:
            self._settle_invoice(job, key, invoice)

    def _settle_invoice(self, job, key, invoice):
        if invoice['paid_day']:
            return
        self._money(invoice['amount'])
        invoice['paid_day'] = self.day
        late = self.day - invoice['due']
        detail = f' · {late} days late' if late > 0 else ''
        label = self.billing_label(job, key)
        self._log(f'{job["customer_name"]} · {label} received{detail} ({format_euros(invoice["amount"])}).')

    def _open_invoices(self):
        for job in self.jobs + self.completed:
            for key in ('hull', 'final'):
                invoice = job['billing'][key]
                if invoice and not invoice['paid_day']:
                    yield job, key, invoice

    def _accountant_invoice_followups(self, first_day):
        """Plan one follow-up per day, with priority for the oldest eligible invoice."""
        if not self.admin_employed('accountant'):
            return {}
        days_saved = math.floor(ACCOUNTANT_ADVANCE_DAYS * self.admin_experience_factor('accountant') + 0.5)
        queue = sorted(self._open_invoices(), key=lambda row: (row[2]['due'], row[0]['id'], row[1]))
        followups, occupied = {}, set()
        for job, key, invoice in queue:
            original = invoice['settlement']
            day = max(first_day, invoice['due'] + 1, original - days_saved)
            while day < original and day in occupied:
                day += 1
            if day < original:
                followups[job['id'], key] = day
                occupied.add(day)
        return followups

    def _invoice_collection_schedule(self, first_day):
        followups = self._accountant_invoice_followups(first_day)
        for job, key, invoice in self._open_invoices():
            day = followups.get((job['id'], key), invoice['settlement'])
            yield job, key, invoice, max(first_day, day)

    def _future_invoice_collections(self):
        return self._invoice_collection_schedule(self.day + 1)

    def _collect_invoices(self):
        for job, key, invoice, day in self._invoice_collection_schedule(self.day):
            if day == self.day:
                saved_days = invoice['settlement'] - day
                if saved_days > 0:
                    invoice['settlement'] = day
                self._settle_invoice(job, key, invoice)
                if saved_days > 0:
                    interval = '1 day' if saved_days == 1 else f'{saved_days} days'
                    message = localized_text('accountant.collection').format(
                        customer=job['customer_name'], days=interval
                    )
                    self._log(message)
            elif invoice['due'] + 1 == self.day:
                cash = format_euros(invoice['amount'])
                self._log(f'{job["customer_name"]} · {cash} in overdue receivables.')

    @staticmethod
    def payment_history(job):
        """The issued hull and final invoices of a job with their amount and issue, due and payment days."""
        rows = []
        for key in ('hull', 'final'):
            label = ContractOperations.billing_label(job, key)
            inv = job['billing'][key]
            if inv:
                rows.append(dict(label=label, **{k: inv[k] for k in ('amount', 'issued', 'due', 'paid_day')}))
        return rows

    def receivables(self):
        """The unpaid invoices of every open and delivered job, earliest due first."""
        rows = []
        for job in self.jobs + self.completed:
            for inv in self.payment_history(job):
                if not inv['paid_day']:
                    rows.append(dict(job_id=job['id'], name=job['name'], customer=job['customer_name'], **inv))
        return sorted(rows, key=lambda r: (r['due'], r['job_id']))

    def _scheduled_invoice_amounts(self):
        payments = {}
        for _, _, invoice, day in self._future_invoice_collections():
            payments[day] = payments.get(day, 0.0) + invoice['amount']
        return payments

    @staticmethod
    def _new_bank_deposit():
        return dict(active=None, interest_total=0.0)

    @staticmethod
    def _deposit_yield(main_item, rate):
        return round(main_item * rate * TERM_DEPOSIT_DAYS, 2)

    def term_deposit_quote(self, amount=None):
        """The terms of a term deposit of the given amount and whether it can be opened now.

        Quotes the largest allowed amount when ``amount`` is None.
        """
        factor = self.admin_experience_factor('finance_specialist')
        rate = round(TERM_DEPOSIT_BASE_RATE * factor, 7)
        reserve = round(max(TERM_DEPOSIT_RESERVE, self.daily_cost() * TERM_DEPOSIT_DAYS), 2)
        maximum = round(max(0.0, min(TERM_DEPOSIT_CAP, self.cash - reserve)), 2)
        if amount is None:
            amount = maximum
        numeric = type(amount) in (int, float) and -TERM_DEPOSIT_CAP <= amount <= TERM_DEPOSIT_CAP
        main_item = round(amount, 2) if numeric else 0.0
        maturity_day = self.day + TERM_DEPOSIT_DAYS
        reason = ''
        if not self._check_open():
            reason = localized_text('finance.deposit.closed')
        elif not self.arrival_within_session(maturity_day):
            reason = localized_text('finance.deposit.deadline').format(
                maturity=maturity_day, deadline=self.last_playable_day
            )
        elif not factor:
            reason = localized_text('finance.deposit.need_specialist')
        elif self.bank_deposit['active']:
            reason = localized_text('finance.deposit.existing')
        elif self.debt:
            reason = localized_text('finance.deposit.debt')
        elif not numeric or not TERM_DEPOSIT_MIN <= main_item <= maximum:
            reason = localized_text('finance.deposit.amount_error').format(
                minimum=format_number(TERM_DEPOSIT_MIN), reserve=format_number(reserve)
            )
        return dict(
            amount=main_item,
            reserve=reserve,
            max_amount=maximum,
            rate=rate,
            interest=self._deposit_yield(max(0.0, main_item), rate),
            maturity_day=maturity_day,
            eligible=not reason,
            reason=reason,
        )

    def open_term_deposit(self, amount):
        """Place cash in a term deposit that returns it with interest at maturity."""
        if amount is None:
            return False, localized_text('finance.deposit.choose_amount')
        terms = self.term_deposit_quote(amount)
        if not terms['eligible']:
            return False, terms['reason']
        main_item, day = terms['amount'], terms['maturity_day']
        self._money(-main_item, record=False)
        self.bank_deposit['active'] = dict(
            principal=main_item, opened_day=self.day, maturity_day=day, rate=terms['rate']
        )
        message = localized_text('finance.deposit.opened').format(amount=format_number(main_item, 2), day=day)
        self._log(message)
        return True, message

    def close_term_deposit(self):
        """Close the active term deposit early, returning its principal without interest."""
        active = self.bank_deposit['active']
        if not active or not self._check_open():
            return False, localized_text('finance.deposit.close_unavailable')
        main_item = active['principal']
        self._money(main_item, record=False)
        self.bank_deposit['active'] = None
        message = localized_text('finance.deposit.closed_early').format(amount=format_number(main_item, 2))
        self._log(message)
        self.check_mode_outcome()
        return True, message

    def _term_deposit_payment(self, day):
        active = self.bank_deposit['active']
        if active is None or day != active['maturity_day']:
            return 0.0, 0.0
        return active['principal'], self._deposit_yield(active['principal'], active['rate'])

    def _advance_term_deposit(self):
        main_item, interest = self._term_deposit_payment(self.day)
        if not main_item:
            return
        self._money(main_item, record=False)
        self._money(interest)
        self.bank_deposit['interest_total'] = round(self.bank_deposit['interest_total'] + interest, 2)
        self.bank_deposit['active'] = None
        self._log(
            localized_text('finance.deposit.matured').format(
                principal=format_number(main_item, 2), interest=format_number(interest, 2)
            )
        )

    def _scheduled_liquid_inflows(self):
        payments = self._scheduled_invoice_amounts()
        active = self.bank_deposit['active']
        if active:
            day = active['maturity_day']
            main_item, interest = self._term_deposit_payment(day)
            payments[day] = payments.get(day, 0.0) + main_item + interest
        return payments

    def _cash_after_scheduled_inflows(self, day):
        return round(self.cash + self._scheduled_liquid_inflows().get(day, 0.0), 2)

    def _settle_opening_cash(self):
        self._collect_invoices()
        self._advance_term_deposit()

    def _bank_deposit_consistent(self):
        def valid_amount(value, low, high):
            return type(value) in (int, float) and low <= value <= high and round(value, 2) == value

        account = self.bank_deposit
        if (
            not isinstance(account, dict)
            or set(account) != {'active', 'interest_total'}
            or not valid_amount(account['interest_total'], 0, round(self.stats['revenue'], 2))
        ):
            return False
        active = account['active']
        if active is None:
            return True
        if (
            self.debt
            or not isinstance(active, dict)
            or set(active) != {'principal', 'opened_day', 'maturity_day', 'rate'}
        ):
            return False
        opened, maturity, rate = active['opened_day'], active['maturity_day'], active['rate']
        return (
            valid_amount(active['principal'], TERM_DEPOSIT_MIN, TERM_DEPOSIT_CAP)
            and type(opened) is int
            and type(maturity) is int
            and 1 <= opened <= self.day < maturity == opened + TERM_DEPOSIT_DAYS
            and type(rate) in (int, float)
            and rate in tuple(round(TERM_DEPOSIT_BASE_RATE * factor, 7) for factor in (0.65, 1.0, 1.25, 1.5))
        )

    def credit_terms(self):
        """The credit limit, daily interest rate and available amount of a loan, and whether one can be taken now."""
        score = 0.55 * self.reputation + 0.45 * self.environment_score
        limit = (
            round(
                (100000 + 2000 * self.reputation + 1000 * self.environment_score - 40000 * self.inspection['fines'])
                / 10000
            )
            * 10000
        )
        limit = max(50000, min(400000, limit))
        market_rate = round(
            0.0009
            - 0.000004 * self.reputation
            - 0.000002 * self.environment_score
            + 0.00008 * self.inspection['fines'],
            7,
        )
        discount = self.admin_experience_factor('finance_specialist') * FINANCE_RATE_DISCOUNT
        rate = round(market_rate * (1 - discount), 7)
        reason = ''
        if not self._check_open():
            reason = localized_text('compliance.credit_terms.reason.1')
        elif self.bank_deposit['active']:
            reason = localized_text('finance.loan.deposit_blocked')
        elif self.loan_principal_due():
            reason = localized_text('credit.overdue_block')
        elif self.reputation < 35:
            reason = localized_text('compliance.credit_terms.reason.2')
        elif self.environment_score < 45:
            reason = localized_text('compliance.credit_terms.reason.3')
        elif self.inspection['deadline']:
            reason = localized_text('compliance.credit_terms.reason.4')
        remaining = max(0, round(limit - self.debt, 2))
        if not reason and remaining < 1:
            reason = localized_text('compliance.credit_terms.reason.5')
        terms = dict(
            score=round(score, 1),
            limit=limit,
            rate=rate,
            available=remaining,
            amount=min(100000, remaining),
            eligible=not reason,
            reason=reason,
        )
        if discount:
            terms['market_rate'] = market_rate
        return terms

    @staticmethod
    def _new_loan_schedule():
        return dict(tranches=[])

    @staticmethod
    def _loan_principal_cents(loan, day):
        """Total principal that should have been paid through the specified day."""
        months = loan['days'] // LOAN_MONTH_DAYS
        elapsed = min(months, max(0, (day - loan['opened']) // LOAN_MONTH_DAYS))
        if elapsed == months:
            return loan['principal']
        return (loan['principal'] // months) * elapsed

    @staticmethod
    def _loan_balance_cents(loan):
        return loan['principal'] - loan['paid']

    def loan_interest_daily(self):
        """Interest uses the opening principal, before the day's installment."""
        tranches = self.loan_schedule['tranches']
        return sum(round(self._loan_balance_cents(loan) * loan['rate']) for loan in tranches) / 100

    def loan_principal_due(self, day=None):
        """The loan principal due and unpaid by a day (today by default), in euros."""
        day = self.day if day is None else day
        return (
            sum(max(0, self._loan_principal_cents(loan, day) - loan['paid']) for loan in self.loan_schedule['tranches'])
            / 100
        )

    def loan_payment_schedule(self):
        """Outstanding principal grouped by its original installment dates."""
        by_day = {}
        for loan in self.loan_schedule['tranches']:
            previous = 0
            for day in range(loan['opened'] + LOAN_MONTH_DAYS, loan['opened'] + loan['days'] + 1, LOAN_MONTH_DAYS):
                unpaid = max(0, self._loan_principal_cents(loan, day) - loan['paid'])
                if unpaid > previous:
                    by_day[day] = by_day.get(day, 0) + unpaid - previous
                previous = unpaid
        return [dict(day=day, principal=cents / 100) for day, cents in sorted(by_day.items())]

    def loan_quote(self, days=30):
        """The terms, monthly payments and total interest of a loan over the given number of days.

        Raises ValueError for a term that is not offered.
        """
        if type(days) is not int or days not in LOAN_TERMS:
            raise ValueError(localized_text('credit.invalid_term'))
        terms = self.credit_terms()
        cents = round(terms['amount'] * 100)
        loan = dict(opened=self.day, days=days, principal=cents, rate=terms['rate'], paid=0)
        payments = []
        previous = 0
        for day in range(self.day + LOAN_MONTH_DAYS, self.day + days + 1, LOAN_MONTH_DAYS):
            cumulative = self._loan_principal_cents(loan, day)
            main_item = (cumulative - previous) / 100
            interest = round((cents - previous) * loan['rate']) * LOAN_MONTH_DAYS / 100
            payments.append(dict(day=day, principal=main_item, interest=interest))
            previous = cumulative
        interest = round(sum(payment['interest'] for payment in payments), 2)
        return dict(
            terms,
            days=days,
            payments=payments,
            interest=interest,
            total=round(terms['amount'] + interest, 2),
            maturity=self.day + days,
        )

    def _refresh_loan_balances(self):
        state = self.loan_schedule
        state['tranches'] = [loan for loan in state['tranches'] if self._loan_balance_cents(loan)]
        tranches = state['tranches']
        total = sum(self._loan_balance_cents(loan) for loan in tranches)
        self.debt = total / 100
        if tranches:
            rate_sum = sum(self._loan_balance_cents(loan) * loan['rate'] for loan in tranches)
            self.loan_rate = rate_sum / total
        else:
            self.loan_rate = 0.0006

    def take_loan(self, days=30, expected_quote=None):
        """Borrow the quoted loan amount; refused when ``expected_quote`` no longer matches the current quote."""
        try:
            terms = self.loan_quote(days)
        except ValueError as exc:
            return False, str(exc)
        if not terms['eligible']:
            return False, terms['reason']
        if expected_quote is not None and terms != expected_quote:
            return False, localized_text('finance.loan.terms_changed')
        amount = terms['amount']
        self.loan_schedule['tranches'].append(
            dict(opened=self.day, days=days, principal=round(amount * 100), rate=terms['rate'], paid=0)
        )
        self._refresh_loan_balances()
        self._money(amount, record=False)
        message = localized_text('credit.signed').format(
            amount=format_number(amount, 2), days=days, maturity=terms['maturity']
        )
        self._log(message)
        return True, message

    def _next_loan_due_day(self, loan):
        for day in range(loan['opened'] + LOAN_MONTH_DAYS, loan['opened'] + loan['days'] + 1, LOAN_MONTH_DAYS):
            if self._loan_principal_cents(loan, day) > loan['paid']:
                return day
        return loan['opened'] + loan['days']

    def _pay_loan_principal(self, cents, *, due_only=False):
        remaining = cents
        for loan in sorted(self.loan_schedule['tranches'], key=self._next_loan_due_day):
            payable = (
                max(0, self._loan_principal_cents(loan, self.day) - loan['paid'])
                if due_only
                else self._loan_balance_cents(loan)
            )
            payment = min(remaining, payable)
            loan['paid'] += payment
            remaining -= payment
            if not remaining:
                break
        self._refresh_loan_balances()
        paid = (cents - remaining) / 100
        self._money(-paid, record=False)
        return paid

    def _advance_loan_installments(self, *, report=True):
        due = self.loan_principal_due()
        if not due:
            return 0.0, 0.0
        available = min(round(due * 100), max(0, round(self.cash * 100)))
        new_due = any(row['day'] == self.day for row in self.loan_payment_schedule()) if report else False
        paid = self._pay_loan_principal(available, due_only=True) if available else 0.0
        overdue = round(due - paid, 2)
        if report and paid:
            self._log(localized_text('credit.installment_paid').format(amount=format_number(paid, 2)))
        if report and overdue and (paid or new_due):
            self._log(localized_text('credit.installment_overdue').format(amount=format_number(overdue, 2)))
        return paid, overdue

    def manual_loan_payment(self):
        """Quote overdue installments first, then the regular early repayment."""
        overdue = self.loan_principal_due()
        if overdue:
            amount = min(self.cash, overdue) if self.cash > 0 else overdue
            return amount, True
        return min(100000, self.debt), False

    def repay_loan(self, expected_payment=None):
        """Pay the overdue loan installments, or repay principal early when none is overdue.

        Refused when ``expected_payment`` no longer matches the current debt and payment.
        """
        if not self._check_open():
            return False, localized_text('game.repay_loan.1')
        amount, overdue = self.manual_loan_payment()
        if amount <= 0:
            return False, localized_text('game.repay_loan.2')
        if expected_payment is not None and expected_payment != (self.debt, amount, overdue):
            return False, localized_text('finance.loan.terms_changed')
        if self.cash < amount:
            return False, localized_text('game.repay_loan.3')
        self._pay_loan_principal(round(amount * 100), due_only=overdue)
        message = 'credit.installment_paid' if overdue else 'credit.early_paid'
        self._log(localized_text(message).format(amount=format_number(amount, 2)))
        return True, localized_text('game.repay_loan.4')

    def _loan_schedule_consistent(self):
        def rate_valid(value):
            return type(value) in (int, float) and 0 <= value <= 0.01

        state = self.loan_schedule
        if not isinstance(state, dict) or set(state) != {'tranches'}:
            return False
        tranches = state['tranches']
        if not isinstance(tranches, list):
            return False
        previous = 0
        for loan in tranches:
            if not isinstance(loan, dict) or set(loan) != {'opened', 'days', 'principal', 'rate', 'paid'}:
                return False
            opened, days, main_item, rate, paid = (loan[key] for key in ('opened', 'days', 'principal', 'rate', 'paid'))
            if (
                type(opened) is not int
                or not 1 <= opened <= self.day
                or opened < previous
                or type(days) is not int
                or days not in LOAN_TERMS
                or type(main_item) is not int
                or not 100 <= main_item <= 10000000
                or not rate_valid(rate)
                or type(paid) is not int
                or not 0 <= paid < main_item
            ):
                return False
            previous = opened
        balance = sum(self._loan_balance_cents(loan) for loan in tranches)
        if round(self.debt * 100) != balance:
            return False
        if tranches:
            expected = sum(self._loan_balance_cents(loan) * loan['rate'] for loan in tranches) / balance
            return math.isclose(self.loan_rate, expected, rel_tol=1e-12, abs_tol=1e-15)
        return True

    def _finance_forecast_period(self, days):
        requested = self.day + max(0, days)
        if not self._check_open():
            return self.day, self.day == self.last_playable_day
        through = self.playable_through(requested)
        return through, through < requested

    def cash_forecast(self, days=7):
        """The cash, receivables and projected balance over the next days, limited to the session deadline."""
        invoices = self.receivables()
        end, limited = self._finance_forecast_period(days)
        incoming, overdue = self._cash_forecast_receipts(invoices)
        rows = self._cash_projection_rows(end, incoming, self.cash)
        result = dict(
            cash=self.cash,
            receivables=round(sum(row['amount'] for row in invoices), 2),
            overdue=round(overdue, 2),
            due=round(sum(row['receipts'] for row in rows), 2),
            operating=round(sum(row['operating'] for row in rows), 2),
            maintenance=round(sum(row['maintenance'] for row in rows), 2),
            projected=rows[-1]['balance'] if rows else self.cash,
            through_day=end,
            limited_by_deadline=limited,
        )
        defense = round(sum(row.get('hearing_defense', 0.0) for row in rows), 2)
        if defense:
            result['hearing_defense'] = defense
        for row in rows:
            if 'deposit_principal' in row:
                result.update(deposit_principal=row['deposit_principal'], deposit_interest=row['deposit_interest'])
                break
        principal_due = self.loan_principal_due(end) if rows else 0.0
        if principal_due:
            paid = round(sum(row.get('loan_principal', 0.0) for row in rows), 2)
            result.update(
                loan_principal_due=principal_due, loan_principal=paid, loan_overdue=rows[-1].get('loan_overdue', 0.0)
            )
        return result

    def _cash_forecast_receipts(self, invoices=None):
        """Use due dates for invoices the player has no collection estimate for."""
        if invoices is None:
            invoices = self.receivables()
        incoming = {}
        overdue = 0.0
        for invoice in invoices:
            due = invoice['due']
            if due < self.day:
                overdue += invoice['amount']
            elif due > self.day:
                incoming[due] = incoming.get(due, 0.0) + invoice['amount']
        if self.admin_employed('accountant'):
            incoming = self._scheduled_invoice_amounts()
        return incoming, overdue

    def daily_cash_projection(self, propulsion_unit=None):
        """Project seven closing balances using today's workload and booked changes."""
        if propulsion_unit is not None and (
            not isinstance(propulsion_unit, str) or propulsion_unit not in ENGINE_MODELS
        ):
            raise ValueError('Invalid engine model for the cash projection')
        incoming, overdue = self._cash_forecast_receipts()
        end, limited = self._finance_forecast_period(CASH_PROJECTION_DAYS)
        workload = self._cash_forecast_workload(end)
        rows = self._cash_projection_rows(end, incoming, self.cash, workload)
        low = min(rows, key=lambda row: row['balance'], default=None)
        comparison, quote, motor_low = [], None, None
        if propulsion_unit is not None:
            quote = dict(self.supplier_quote(propulsion_unit, 1), key=propulsion_unit)
            quote['affordable'] = self._check_open() and self.cash >= quote['total']
            comparison = self._cash_projection_rows(end, incoming, self.cash - quote['total'], workload)
            motor_low = min(comparison, key=lambda row: row['balance'], default=None)
        return dict(
            rows=rows,
            low_day=low['day'] if low else None,
            low_balance=low['balance'] if low else None,
            overdue=round(overdue, 2),
            motor=quote,
            motor_rows=comparison,
            through_day=end,
            limited_by_deadline=limited,
            motor_low_day=motor_low['day'] if motor_low else None,
            motor_low_balance=motor_low['balance'] if motor_low else None,
        )

    def _cash_forecast_workload(self, end):
        """Hold the upcoming shift's assigned workload constant for the cash estimate."""
        if (
            end > self.day
            and self.jobs
            and (self.crew_automation_active() or self._approved_shift_projects(self.day + 1))
        ):
            plan, _ = self._forecast_shift_opening(dispatch_crew=True)
            return plan.jobs
        return self.jobs

    def _cash_projection_rows(self, end, incoming, opening, workload=None):
        projected = copy.copy(self)
        # Project the cost of the plan before applying any future test funding.
        projected.developer_mode = False
        projected.maintenance_plan = copy.deepcopy(self.maintenance_plan)
        projected.facility_maintenance = copy.deepcopy(self.facility_maintenance)
        projected.support_buildings = copy.deepcopy(self.support_buildings)
        projected.loan_schedule = copy.deepcopy(self.loan_schedule)
        projected.stats, projected.log, projected.yard_events = self.stats.copy(), [], []
        projected.jobs = self._cash_forecast_workload(end) if workload is None else workload
        projected.cash = round(opening, 2)
        hearing_costs = self._scheduled_hearing_defense(end)
        rows = []
        for day in range(self.day + 1, end + 1):
            self._prepare_forecast_day(projected, day)
            receipts = round(incoming.get(day, 0.0), 2)
            main_item, interest = self._term_deposit_payment(day)
            projected.cash = round(projected.cash + receipts + main_item + interest, 2)
            before_service = projected.cash
            projected._advance_planned_maintenance()
            maintenance = round(before_service - projected.cash, 2)
            projected._advance_support_buildings()
            opening_debt = projected.debt
            daily_interest = projected.loan_interest_daily()
            utilities = projected.utility_projection()
            operating_today = projected.daily_cost(utilities)
            payroll_today = projected.payroll_daily()
            defense = hearing_costs.get(day, 0.0)
            # Hearings charge after operating costs and before loan installments.
            projected.cash = round(projected.cash - operating_today - defense, 2)
            principal_due = projected.loan_principal_due()
            loan_principal, loan_overdue = projected._advance_loan_installments(report=False)
            row = dict(
                day=day,
                receipts=receipts,
                operating=operating_today,
                payroll=payroll_today,
                other_costs=round(operating_today - payroll_today + defense, 2),
                maintenance=maintenance,
                balance=projected.cash,
            )
            if defense:
                row['hearing_defense'] = defense
            if opening_debt:
                row['loan_interest'] = round(daily_interest, 2)
            if principal_due:
                row.update(loan_principal_due=principal_due, loan_principal=loan_principal, loan_overdue=loan_overdue)
            if main_item:
                row.update(deposit_principal=main_item, deposit_interest=interest)
            rows.append(row)
            if projected.TRACK_FACILITY_MAINTENANCE:
                projected._apply_site_shift_wear(utilities)
        return rows
