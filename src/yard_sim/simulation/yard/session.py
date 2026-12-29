"""The campaign session: difficulty, timed-mode goals and outcomes, and the last
playable day.
"""

from yard_sim.catalogs.facilities import FLAGSHIP_BUILD_TYPE, NAVAL_FLAGSHIP_BUILD_TYPE
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.resources import localized_text


class SessionOperations:
    """`Game` mixin for the campaign mode, its goals and its end."""

    @property
    def difficulty(self):
        """Difficulty level of the campaign, 'normal' by default."""
        return getattr(self, 'difficulty_level', 'normal')

    @property
    def _tracks_timed_result(self):
        return self.timed_session is not None and (
            not getattr(self, 'PROJECTING_DELIVERY', False) or getattr(self, '_forecast_timed_result', False)
        )

    @property
    def session_finished(self):
        """Whether a timed campaign has been won or lost."""
        return self._tracks_timed_result and self.timed_session['state'] != 'playing'

    def timed_net_cash(self):
        """Return cash less debt and the payments received on open contracts."""
        received = sum(self._contract_payments(job)['received'] for job in self.jobs)
        return round(self.cash - self.debt - received, 2)

    def mode_status(self):
        """Return the campaign mode, objective, deadline, days left, net cash and outcome."""
        session = self.timed_session
        if session is None:
            return dict(
                mode='free',
                objective=None,
                deadline=None,
                target=None,
                days_left=None,
                net_cash=self.timed_net_cash(),
                state='playing',
                finished_day=None,
                reason=None,
            )
        return dict(
            session, mode='timed', days_left=max(0, session['deadline'] - self.day), net_cash=self.timed_net_cash()
        )

    @staticmethod
    def mode_flagship_models(objective):
        """Return the flagship hull types a timed objective requires."""
        if objective == 'dual_flagship':
            return FLAGSHIP_BUILD_TYPE, NAVAL_FLAGSHIP_BUILD_TYPE
        if objective == 'flagship':
            return (FLAGSHIP_BUILD_TYPE,)
        return ()

    def mode_goal_delivery(self, session):
        """Return the first flagship new build delivered by the session deadline, or None."""
        models = self.mode_flagship_models(session['objective'])
        return min(
            (
                job
                for job in self.completed
                if job['type'] in models and not job.get('refit') and job['delivered_day'] <= session['deadline']
            ),
            key=lambda job: (job['delivered_day'], job['id']),
            default=None,
        )

    def mode_flagship_project(self, objective, *, kind=None):
        """Return the most advanced open flagship new build for an objective, optionally of one type, or None."""
        models = self.mode_flagship_models(objective)
        return max(
            (
                job
                for job in self.jobs
                if job['type'] in models and not job.get('refit') and (kind is None or kind == job['type'])
            ),
            key=lambda job: (self.progress_fraction(job), -job['accepted_day'], -job['id']),
            default=None,
        )

    def mode_result_report(self):
        """Build the terminal explanation from the frozen campaign's own records."""
        status = self.mode_status()
        if status['mode'] != 'timed' or status['state'] == 'playing':
            return None

        delivery_dates = [job['delivered_day'] for job in self.completed]
        income, expense = (self.stats[key] for key in ('revenue', 'expenses'))
        report = dict(
            objective=status['objective'],
            day=status['finished_day'],
            elapsed_days=status['finished_day'] - 1,
            deliveries=len(delivery_dates),
            first_delivery_day=min(delivery_dates, default=None),
            last_delivery_day=max(delivery_dates, default=None),
            cash=self.cash,
            debt=self.debt,
            net_cash=status['net_cash'],
            held_receipts=round(self.cash - self.debt - status['net_cash'], 2),
            recorded_income=income,
            recorded_expense=expense,
            recorded_balance=round(income - expense, 2),
            flagship=None,
            drydock_ready_day=(self.mega_dry_dock['ready_day'] if self.dry_dock_ready else None),
        )
        if not self.mode_flagship_models(status['objective']):
            return report

        job = self.mode_goal_delivery(status) or self.mode_flagship_project(status['objective'])
        if job is None:
            return report

        duration = self.job_duration_report(job)
        counts = duration['days']
        days = None
        if counts:
            days = {key: counts[key] for key in ('production', 'materials', 'checks', 'rework', 'halt')}
            days['other'] = sum(counts[key] for key in ('crane_wait', 'crane_work', 'team', 'other'))
        engineering = job['engineering']
        trials = [row for row in engineering['reports'] if row['source'] == 'sea_trial']
        latest = trials[-1] if trials else None
        certified = (
            latest['day'] if latest and latest['passed'] and latest['revision'] == engineering['revision'] else None
        )
        afloat = job.get('float_out_day')
        report['flagship'] = dict(
            type=job['type'],
            name=BOAT_TYPES[job['type']]['name'],
            accepted_day=job['accepted_day'],
            pre_contract_days=job['accepted_day'] - 1,
            total_days=duration['total'],
            measured_days=duration['measured'],
            days=days,
            float_out_day=afloat,
            delivered_day=job.get('delivered_day'),
            trial_count=len(trials),
            failed_trials=sum(not row['passed'] for row in trials),
            last_trial_day=latest['day'] if latest else None,
            scheduled_trial_day=engineering['survey_due'] or None,
            floating_to_pass_days=(certified - afloat if certified and afloat and afloat <= certified else None),
        )
        return report

    def _mode_goal_met(self, session):
        if session['objective'] == 'cash':
            return self.timed_net_cash() >= session['target']
        return self.mode_goal_delivery(session) is not None

    def check_mode_outcome(self, *, time_up=False):
        """Record a timed campaign as won or lost when its outcome is decided, returning whether it has finished.

        The deadline only counts as missed when `time_up` is set.
        """
        session = self.timed_session
        if not self._tracks_timed_result:
            return False
        if self.session_finished:
            return True
        if self.bankrupt or self.inspection['closed']:
            result, reason = 'lost', 'closure'
        elif self._mode_goal_met(session):
            result, reason = 'won', 'goal'
        elif time_up and self.day >= session['deadline']:
            result, reason = 'lost', 'deadline'
        else:
            return False
        self.timed_session = dict(session, state=result, finished_day=self.day, reason=reason)
        self._log(localized_text('mode.won') if result == 'won' else localized_text('mode.lost'))
        return True

    def _timed_session_consistent(self):
        if 'timed_session' not in self.__dict__:
            return True
        session = self.timed_session
        if not isinstance(session, dict) or set(session) != {
            'objective',
            'deadline',
            'target',
            'state',
            'finished_day',
            'reason',
        }:
            return False
        objective, deadline = session['objective'], session['deadline']
        target, state = session['target'], session['state']
        finished, reason = session['finished_day'], session['reason']
        if (
            objective not in ('flagship', 'dual_flagship', 'cash')
            or type(deadline) is not int
            or not 1 <= self.day <= deadline <= 10000
        ):
            return False
        if (objective == 'cash' and (type(target) is not int or not 1 <= target <= 10**9)) or (
            objective != 'cash' and target is not None
        ):
            return False
        if state == 'playing':
            return finished is None and reason is None
        if type(finished) is not int or finished != self.day:
            return False
        if state == 'won':
            return reason == 'goal' and self._mode_goal_met(session)
        if state == 'lost':
            return (reason == 'deadline' and self.day == deadline and not self._mode_goal_met(session)) or (
                reason == 'closure' and (self.bankrupt or self.inspection['closed'])
            )
        return False

    def _check_open(self):
        return not (self.session_finished or self.bankrupt or self.inspection['closed'])

    @property
    def last_playable_day(self):
        """Deadline of a timed campaign, None in a free game."""
        return self.timed_session['deadline'] if self.timed_session else None

    def playable_through(self, day):
        """Cap a planned date at the last playable day, inclusive."""
        last = self.last_playable_day
        return min(day, last) if last is not None else day

    def arrival_within_session(self, day):
        """Return whether a day falls within the campaign."""
        return self.playable_through(day) == day

    def investment_deadline_reason(self, ready_day):
        """Explain why an investment ready on a day would come after the deadline, or return an empty string."""
        if self.arrival_within_session(ready_day):
            return ''
        return localized_text('investment.after_deadline').format(day=ready_day, deadline=self.last_playable_day)

    def has_next_playable_shift(self):
        """Return whether the campaign is open and has another shift to play."""
        return self._check_open() and self.arrival_within_session(self.day + 1)
