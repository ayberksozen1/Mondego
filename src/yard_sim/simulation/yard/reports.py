"""Reports: weekly reports, delay risks, yard performance and job durations."""

import math

from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.catalogs.performance import (
    PROJECT_DAY_REASONS,
    YARD_PERFORMANCE_DAYS,
    YARD_WAIT_LABELS,
)
from yard_sim.catalogs.safety import (
    WEEKLY_ENVIRONMENT_LOADS,
    WEEKLY_REPORT_WEEKS,
    WEEKLY_SAFETY_FACTORS,
)
from yard_sim.catalogs.scheduling import (
    CRANE_SHIFT_HOURS,
    CRANE_SHIFT_START,
    YARD_CRANES,
)
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.resources import localized_text


class ReportsOperations:
    """`Game` mixin for weekly and performance reports."""

    def _weekly_measurement(self, water_sources=None):
        if water_sources is None:
            loads = dict.fromkeys(WEEKLY_ENVIRONMENT_LOADS, 0.0)
        else:
            air = self.air_day
            loads = dict(
                water_in=sum(max(0.0, load) for load in water_sources.values()),
                water_removed=sum(max(0.0, -load) for load in water_sources.values()),
                workshop=max(0.0, air['process'] - air['captured']),
                traffic=air['traffic'],
                fire=air['fire'],
                waste=air['waste'],
                air_removed=air['removed'],
            )
        last = self.history[-1] if self.history else None
        cash = last['cash'] if last and last['day'] == self.day else self.cash - self._income + self._expense
        return dict(
            day=self.day,
            cash=round(cash, 2),
            water=self.water_score,
            air=self.air_score,
            safety=self.safety_score,
            safety_factors=list(self.safety_modifiers()),
            loads=loads,
        )

    def _record_weekly_day(self, water_sources):
        self.weekly_measurements.append(self._weekly_measurement(water_sources))
        week = (self.day - 1) // 7
        first_baseline = max(1, (week - WEEKLY_REPORT_WEEKS + 1) * 7)
        expired = first_baseline - self.weekly_measurements[0]['day']
        if expired > 0:
            del self.weekly_measurements[:expired]

    def available_report_weeks(self):
        """Return the range of week numbers that have a weekly report, up to the current week."""
        first_observation = self.weekly_measurements[0]['day']
        current = (self.day - 1) // 7 + 1
        first = (first_observation - 1) // 7 + 1
        first = max(first, current - WEEKLY_REPORT_WEEKS + 1)
        return range(first, current + 1)

    def weekly_report(self, week):
        "Summarize completed shifts using the latest available observation as a baseline."
        if week not in self.available_report_weeks():
            raise ValueError('The selected week is outside the available records.')
        baseline = max((week - 1) * 7, self.weekly_measurements[0]['day'])
        closing = min(week * 7, self.day)
        rows = [row for row in self.weekly_measurements if baseline <= row['day'] <= closing]
        first, last = rows[0], rows[-1]
        shifts = rows[1:]
        changes = {
            factor: round(b - a, 1)
            for factor, a, b in zip(WEEKLY_SAFETY_FACTORS, first['safety_factors'], last['safety_factors'])
        }
        cash_flows = [row for row in self.history if baseline < row['day'] <= closing]
        return dict(
            week=week,
            first_day=first['day'],
            last_day=last['day'],
            shifts=len(shifts),
            in_progress=closing < week * 7,
            cash_start=first['cash'],
            cash_end=last['cash'],
            income=round(sum(row['income'] for row in cash_flows), 2),
            expense=round(sum(row['expense'] for row in cash_flows), 2),
            environment_start=min(first['water'], first['air']),
            environment_end=min(last['water'], last['air']),
            water_start=first['water'],
            water_end=last['water'],
            air_start=first['air'],
            air_end=last['air'],
            environmental_loads={
                key: round(sum(row['loads'][key] for row in shifts), 2) for key in WEEKLY_ENVIRONMENT_LOADS
            },
            safety_start=first['safety'],
            safety_end=last['safety'],
            safety_changes=changes,
            incidents=sum(row['incident'] for row in self.safety_ledger if baseline < row['day'] <= closing),
        )

    def report_delay_risks(self):
        "Show current schedule risks where delivery estimates are available."
        crane = {row['job_id']: row for row in self.crane_queue()}
        risks = []
        for job in sorted(self.jobs, key=lambda job: (job['due'], job['id'])):
            margin = job['due'] - self.day
            if margin < 0:
                reason, days = 'overdue', -margin
            else:
                reason, days = self._report_delay_signal(job, margin, crane.get(job['id']))
            if reason:
                risks.append(dict(job_id=job['id'], name=job['name'], due=job['due'], reason=reason, days=days))
        return risks

    def _report_delay_signal(self, job, margin, crane):
        if not self._check_open():
            return 'halt', 0
        if not self.project_engineering_staffed(job):
            return ('engineer', 0) if margin <= 3 else ('', 0)
        if self.mega_float_out_pending(job):
            days = self.eta(job)
            if days is None:
                return ('pace', 0) if margin <= 3 else ('', 0)
            review = self.acceptance_day(job, self.day + days + 1)
            return ('survey', review - job['due']) if review is not None and review > job['due'] else ('', 0)
        if job['status'] == 'ready':
            if self.spec_can_deliver(job):
                return '', 0
            engineering = job['engineering']
            earliest = max(self.day, engineering['rework_until']) + 1
            report = engineering['reports'][-1] if engineering['reports'] else None
            if (
                self.ACCEPTANCE_TRIALS_ENABLED
                and report
                and not report['passed']
                and report['revision'] == engineering['revision']
            ):
                earliest += self.acceptance_repair_days(job)
            review = (
                self._forecast_booked_acceptance_day(job)
                if engineering['survey_due']
                else self.acceptance_day(job, earliest)
            )
            if review is None:
                return 'survey', 0
            if review > job['due'] or (not engineering['survey_due'] and margin <= 1):
                return 'survey', max(0, review - job['due'])
            return '', 0
        if not job['workers']:
            return ('crew', 0) if margin <= 3 else ('', 0)
        pace = self.eta(job)
        purchase, arrival = ({}, None) if self._crane_action(job) == 'launch' else self.stage_supply(job)
        if pace is not None:
            # Final inspection starts at least a day after construction ends.
            slack = margin - pace - 1
            wait = max(0, arrival - self.day - 1) if arrival is not None else 0
            if wait and wait > slack:
                return 'arrival', arrival
            if slack < 0:
                return 'pace', -slack
        else:
            slack = margin
        if slack > 3:
            return '', 0
        if self.operation_stop_reason():
            return 'halt', 0
        if purchase:
            return 'materials', 0
        if crane and crane['start_hour'] is None:
            return 'crane', 0
        if self._attendance_block(job):
            return 'crew', 0
        return '', 0

    def _weekly_consistent(self):
        rows = self.weekly_measurements
        if not isinstance(rows, list) or not 1 <= len(rows) <= WEEKLY_REPORT_WEEKS * 7 + 1:
            return False

        def number(value, low, high):
            return type(value) in (int, float) and math.isfinite(value) and low <= value <= high

        first = self.day - len(rows) + 1
        if first < 1:
            return False
        for expected, row in enumerate(rows, first):
            if not isinstance(row, dict) or set(row) != {
                'day',
                'cash',
                'water',
                'air',
                'safety',
                'safety_factors',
                'loads',
            }:
                return False
            if type(row['day']) is not int or row['day'] != expected or not number(row['cash'], -1e15, 1e15):
                return False
            if not all(number(row[key], 0, 100) for key in ('water', 'air', 'safety')):
                return False
            factors = row['safety_factors']
            if (
                not isinstance(factors, list)
                or len(factors) != len(WEEKLY_SAFETY_FACTORS)
                or not all(number(value, -100, 100) for value in factors)
            ):
                return False
            loads = row['loads']
            if (
                not isinstance(loads, dict)
                or set(loads) != set(WEEKLY_ENVIRONMENT_LOADS)
                or not all(number(value, 0, 1e10) for value in loads.values())
            ):
                return False
        return True

    def _count_planning_day(self, candidates, crane_hours, *, crane_operating):
        "Record crane hours used and the ready requests still waiting."
        wind_wait = {row['job_id'] for row in candidates if crane_operating and row['wind_blocked']}
        waiting = {row['job_id'] for row in candidates if row['ready'] and row['job_id'] not in crane_hours}
        waiting.update(wind_wait)
        totals = self.planning_totals
        totals['days'] += 1
        totals['crane_busy_days'] += bool(crane_hours)
        totals['crane_wait_job_days'] += len(waiting)
        totals['crane_wind_wait_job_days'] += len(wind_wait)
        totals['crane_hours_used'] += sum(crane_hours.values())
        totals['crane_hours_available'] += self.crane_available_hours(self.day)
        if wind_wait and self.weather == 'storm':
            held = [
                f'{"launch" if row["action"] == "launch" else "engine installation"} on {row["name"]}'
                for row in candidates
                if row['job_id'] in wind_wait
            ]
            self._log(f'The storm postponed {" and ".join(held)}.')
        elif wind_wait:
            operations_panel = (
                localized_text('game.count_planning_day.operations.1')
                if len(wind_wait) == 1
                else f'{len(wind_wait)} launches'
            )
            self._log(f'Strong winds postponed {operations_panel}.')
        for job in self.jobs:
            if job['id'] in waiting:
                job['crane_wait']['days'] += 1
        dock_occupied = sum(job['location'] == 'dock' for job in self.jobs)
        totals['dock_occupied_days'] += dock_occupied
        totals['dock_capacity_days'] += self.bays
        totals['slipway_occupied_days'] += sum(job['location'] == 'slipway' for job in self.jobs)
        totals['slipway_capacity_days'] += self.slipways
        recap = self.shift_recap
        if self._recording_yard_performance() and recap and recap['day'] == self.day:
            names = {job['id']: job['name'] for job in self.jobs}
            waits = [
                dict(id=row['id'], name=names[row['id']], cause=row['reason'])
                for row in recap['jobs']
                if row['reason'] in YARD_WAIT_LABELS
            ]
            self._update_yard_performance(berths=[dock_occupied, self.bays], crane_wait=len(waiting), waits=waits)

    def _recording_yard_performance(self):
        return self.TRACK_WORK_DAYS and not getattr(self, 'PROJECTING_DELIVERY', False)

    def _charge_project_rework(self, job, cost):
        self._money(-cost)
        job['costs']['rework'] = round(job['costs']['rework'] + cost, 2)
        if self._recording_yard_performance():
            rows = getattr(self, 'yard_performance_days', ())
            previous = rows[-1]['rework'] if rows and rows[-1]['day'] == self.day else 0.0
            self._update_yard_performance(rework=round(previous + cost, 2))

    def _update_yard_performance(self, **changes):
        first = self.day - YARD_PERFORMANCE_DAYS + 1
        rows = [row for row in getattr(self, 'yard_performance_days', ()) if row['day'] >= first]
        if rows and rows[-1]['day'] == self.day:
            rows[-1] = dict(rows[-1], **changes)
        else:
            row = dict(day=self.day, berths=None, crane_wait=0, waits=[], rework=0.0)
            row.update(changes)
            rows.append(row)
        self.yard_performance_days = rows

    def _yard_performance_consistent(self):
        if 'yard_performance_days' not in self.__dict__:
            return True
        rows = self.yard_performance_days
        if not isinstance(rows, list) or len(rows) > YARD_PERFORMANCE_DAYS:
            return False
        previous = max(0, self.day - YARD_PERFORMANCE_DAYS)
        for row in rows:
            if not isinstance(row, dict) or set(row) != {'day', 'berths', 'crane_wait', 'waits', 'rework'}:
                return False
            day, berths, crane_wait, waits, rework = (
                row[field] for field in ('day', 'berths', 'crane_wait', 'waits', 'rework')
            )
            if type(day) is not int or not previous < day <= self.day:
                return False
            previous = day
            if berths is not None and (
                not isinstance(berths, list)
                or len(berths) != 2
                or any(type(count) is not int for count in berths)
                or not 2 <= berths[1] <= self.bays
                or not 0 <= berths[0] <= berths[1]
                or day < 2
            ):
                return False
            if (
                type(crane_wait) is not int
                or not 0 <= crane_wait <= 7
                or type(rework) not in (int, float)
                or not 0 <= rework <= 10**15
                or not isinstance(waits, list)
                or len(waits) > 7
                or (berths is None and (crane_wait or waits))
            ):
                return False
            identifiers = set()
            for wait in waits:
                if not isinstance(wait, dict) or set(wait) != {'id', 'name', 'cause'}:
                    return False
                ident, name, cause = wait['id'], wait['name'], wait['cause']
                if (
                    type(ident) is not int
                    or not 1 <= ident < self.next_id
                    or ident in identifiers
                    or not isinstance(name, str)
                    or len(name) > 120
                    or not isinstance(cause, str)
                    or cause not in YARD_WAIT_LABELS
                ):
                    return False
                identifiers.add(ident)
        return True

    def yard_performance_report(self):
        "Summarize the last 30 completed shifts and dated charges in that window."
        first_day = max(2, self.day - YARD_PERFORMANCE_DAYS + 1)
        rows = [row for row in getattr(self, 'yard_performance_days', ()) if row['day'] >= first_day]
        measured = [row for row in rows if row['berths'] is not None]
        occupied = sum(row['berths'][0] for row in measured)
        capacity = sum(row['berths'][1] for row in measured)
        wait_projects = {}
        active_ids = {job['id'] for job in self.jobs}
        delivered_ids = {job['id'] for job in self.completed}
        for row in measured:
            for wait in row['waits']:
                projects = wait_projects.setdefault(wait['cause'], {})
                ident = wait['id']
                if ident not in projects:
                    state = 'active' if ident in active_ids else 'delivered' if ident in delivered_ids else 'closed'
                    projects[ident] = dict(id=ident, name=wait['name'], days=0, state=state)
                projects[ident]['days'] += 1
        causes = []
        for cause, projects in wait_projects.items():
            affected = sorted(projects.values(), key=lambda project: (-project['days'], project['id']))
            causes.append(dict(cause=cause, days=sum(row['days'] for row in affected), projects=affected))
        causes.sort(key=lambda row: (-row['days'], row['cause']))
        return dict(
            first_day=first_day,
            last_day=self.day,
            shifts=max(0, self.day - first_day + 1),
            measured=len(measured),
            berth_used=occupied,
            berth_capacity=capacity,
            crane_wait=sum(row['crane_wait'] for row in measured),
            delay_penalties=round(
                sum(job['penalty'] for job in self.completed if job['delivered_day'] >= first_day), 2
            ),
            rework=round(sum(row['rework'] for row in rows), 2),
            causes=causes,
        )

    def _day_duration_cause(self, job):
        if self.paint_outsource_pending(job):
            return 'other'
        if not self.project_engineering_staffed(job):
            return 'team'
        if self.drawing_blocker(job):
            return 'checks'
        if self.refit_movement_blocker(job, day=self.day):
            return 'crane_wait' if job['refit_movement']['site'] == 'slipway' else 'other'
        if self._project_specialist_blocker(job):
            return 'team'
        engineering = job['engineering']
        if job['status'] == 'ready':
            audit_state = job.get('quality_audit', {}).get('state')
            if engineering['rework_until'] >= self.day or audit_state == 'repair':
                return 'rework'
            return 'checks' if engineering['survey_due'] or audit_state in ('pending', 'defect') else 'other'
        state = job.get('intermediate_check', {}).get('state')
        if state in ('inspection', 'repair'):
            if self._attendance_block(job):
                return 'team'
            return 'checks' if state == 'inspection' else 'rework'
        action = self._crane_action(job)
        if action == 'launch' or self.mega_hull_check_pending(job):
            hull = job.get('hull_test', {})
            if hull.get('repair_due'):
                return 'rework'
            if hull.get('test_due'):
                return 'checks'
            return 'crane_wait' if action == 'launch' and self.hull_clearance(job) else 'other'
        if self.stage_needs(job):
            return 'materials'
        if self._attendance_block(job):
            return 'team'
        return 'crane_wait' if action else 'other'

    def _record_duration_day(
        self,
        observations,
        crane_hours,
        stopped,
        *,
        productive_hours,
        crane_candidates,
        automatic_projects,
        workshop_log=None,
    ):
        if not self.TRACK_WORK_DAYS:
            return
        queue = {entry['job_id']: entry for entry in crane_candidates}
        report = []
        for job, work_before, percent_before, fallback in observations:
            row = job.setdefault('duration_trace', dict(from_day=self.day, days=dict.fromkeys(PROJECT_DAY_REASONS, 0)))
            job_id = job['id']
            operation = queue.get(job_id)
            if job['quality_work'] > work_before:
                reason = 'production'
            elif job_id in crane_hours:
                reason = 'crane_work'
            elif stopped:
                reason = 'halt'
            else:
                reason = fallback
            row['days'][reason] += 1

            # The duration archive keeps one primary reason per date. The shift
            # report also preserves crane work when production then continued.
            outcome = 'wind' if reason == 'crane_wait' and operation and operation['wind_blocked'] else reason
            slot = None
            if job_id in crane_hours and operation:
                slot = dict(
                    action=operation['action'],
                    start=operation['start_hour'],
                    end=operation['end_hour'],
                    crane=operation['crane'],
                )
            report.append(
                dict(
                    id=job_id,
                    type=job['type'],
                    refit=bool(job.get('refit')),
                    reason=outcome,
                    progress=round(100 * (self.progress_fraction(job) - percent_before), 2),
                    work_hours=round(productive_hours.get(job_id, 0.0), 2),
                    crane=slot,
                )
            )
        self.shift_recap = dict(
            day=self.day,
            jobs=report,
            crew_changes=automatic_projects,
            crane_available=self.crane_available_hours(self.day),
        )
        if workshop_log is not None:
            self.shift_recap['workshops'] = workshop_log

    @staticmethod
    def _shift_notes_valid(notes, day, next_id):
        if not isinstance(notes, list) or len(notes) > 30:
            return False
        for note in notes:
            if not isinstance(note, dict):
                return False
            kind = note.get('kind')
            if kind in ('loan_paid', 'loan_overdue'):
                if (
                    set(note) != {'kind', 'amount'}
                    or type(note['amount']) not in (int, float)
                    or not 0 < note['amount'] <= 10**15
                ):
                    return False
                continue
            job = note.get('job')
            minimum_job = 0 if kind == 'transit_delay' else 1
            if type(job) is not int or not minimum_job <= job < next_id:
                return False
            if kind == 'test_result':
                if (
                    set(note) != {'kind', 'job', 'trial', 'passed'}
                    or type(note['trial']) is not bool
                    or type(note['passed']) is not bool
                ):
                    return False
            elif kind == 'test_delay':
                if set(note) != {'kind', 'job', 'trial', 'reason', 'previous_day', 'next_day'}:
                    return False
                prior, future = note['previous_day'], note['next_day']
                if (
                    type(note['trial']) is not bool
                    or note['reason']
                    not in (
                        'storm',
                        'wind',
                        'swell',
                        'visibility',
                        'tide',
                        'fire',
                        'strike',
                        'incident',
                        'operations',
                        'engineer',
                        'crew',
                    )
                    or type(prior) is not int
                    or not 1 <= prior <= 10**9
                    or (future is not None and (type(future) is not int or not prior < future <= 10**9))
                ):
                    return False
            elif kind == 'transit_delay':
                if (
                    set(note) != {'kind', 'job', 'resource', 'next_day'}
                    or note['resource'] not in RESOURCE_INFO
                    or type(note['next_day']) is not int
                    or not day < note['next_day'] <= 10**9
                ):
                    return False
            else:
                return False
        return True

    def _shift_recap_consistent(self):
        recap = self.shift_recap
        if recap is None:
            return True
        if not isinstance(recap, dict) or set(recap) - {'workshops'} != {
            'day',
            'jobs',
            'crew_changes',
            'crane_available',
        }:
            return False
        if 'workshops' in recap and not self._workshop_slots_consistent(recap['workshops']):
            return False
        if type(recap['day']) is not int or recap['day'] != self.day or self.day < 2:
            return False
        if not isinstance(recap['jobs'], list) or len(recap['jobs']) > 6 + int(self.dry_dock_ready):
            return False
        if type(recap['crew_changes']) is not int or not 0 <= recap['crew_changes'] <= len(recap['jobs']):
            return False
        if type(recap['crane_available']) is not int or not 0 <= recap['crane_available'] <= YARD_CRANES * max(
            CRANE_SHIFT_HOURS.values()
        ):
            return False
        ids = set()
        for job in recap['jobs']:
            if not isinstance(job, dict) or set(job) != {
                'id',
                'type',
                'refit',
                'reason',
                'progress',
                'work_hours',
                'crane',
            }:
                return False
            ident = job['id']
            if type(ident) is not int or not 0 < ident < self.next_id or ident in ids:
                return False
            ids.add(ident)
            if job['type'] not in BOAT_TYPES or type(job['refit']) is not bool:
                return False
            if job['reason'] not in (*PROJECT_DAY_REASONS, 'wind'):
                return False
            if type(job['progress']) not in (float, int) or not 0 <= job['progress'] <= 100:
                return False
            if type(job['work_hours']) not in (float, int) or not 0 <= job['work_hours'] <= 30 * max(
                CRANE_SHIFT_HOURS.values()
            ):
                return False
            slot = job['crane']
            if slot is not None and (
                not isinstance(slot, dict)
                or set(slot) not in ({'action', 'start', 'end'}, {'action', 'start', 'end', 'crane'})
                or type(slot.get('crane', 1)) is not int
                or not 1 <= slot.get('crane', 1) <= YARD_CRANES
                or slot['action'] not in ('launch', 'engine')
                or type(slot['start']) is not int
                or type(slot['end']) is not int
                or not CRANE_SHIFT_START
                <= slot['start']
                < slot['end']
                <= CRANE_SHIFT_START + max(CRANE_SHIFT_HOURS.values())
            ):
                return False
        return True

    @staticmethod
    def _duration_trace_consistent(job, last_day):
        trace = job.get('duration_trace')
        if not isinstance(trace, dict) or set(trace) != {'from_day', 'days'}:
            return False
        start, days = trace['from_day'], trace['days']
        return (
            type(start) is int
            and job['accepted_day'] < start <= last_day
            and isinstance(days, dict)
            and set(days) == set(PROJECT_DAY_REASONS)
            and all(type(count) is int and count >= 0 for count in days.values())
            and sum(days.values()) == last_day - start + 1
        )

    def job_duration_report(self, job):
        """Return a project's elapsed days, its traced days by reason and the duration estimated at signing."""
        last = job.get('delivered_day', self.day)
        trace = job.get('duration_trace')
        signed = job.get('signed_projection')
        return dict(
            total=last - job['accepted_day'],
            measured=sum(trace['days'].values()) if trace else 0,
            from_day=trace['from_day'] if trace else None,
            days=trace['days'].copy() if trace else {},
            estimated=signed['delivery_day'] - job['accepted_day'] if signed else None,
        )

    def _daily_ledger(self):
        if not self.safety_ledger or self.safety_ledger[-1]['day'] != self.day:
            self.safety_ledger.append(
                dict(day=self.day, risk=0.0, incident=False, lost_hours=0, incident_cost=0, cleanup_cost=0)
            )
            self.safety_ledger = self.safety_ledger[-120:]
        return self.safety_ledger[-1]
