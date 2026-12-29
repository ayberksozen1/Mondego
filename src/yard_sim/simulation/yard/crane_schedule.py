"""Crane and tide scheduling: launch and sea-trial tide windows, crane hours per
shift, the crane queue and shift priorities.
"""

import copy
import math

from yard_sim.catalogs.facilities import MEGA_YARD
from yard_sim.catalogs.materials import ENGINE_MODELS
from yard_sim.catalogs.safety import SHIFT_PREVIEW_DAYS
from yard_sim.catalogs.scheduling import CRANE_SHIFT_HOURS, CRANE_SHIFT_START, MARINE_PLAN_DAYS, YARD_CRANES
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.resources import localized_text
from yard_sim.tides import DESIGN_TIDE_ALLOWANCE, UNDER_KEEL_MARGIN, tide_height, tide_status


class CraneScheduleOperations:
    """`Game` mixin for the crane plan and tide windows."""

    def tide_status(self, day=None, hour=None):
        """Return the tide at an hour of a day, by default at the start of today's crane shift."""
        return tide_status(self.day if day is None else day, CRANE_SHIFT_START if hour is None else hour)

    def berth_bed_depth(self, job):
        """Depth of the water's bed below chart datum where a vessel moves and lies alongside, in metres."""
        channel_depth = (
            MEGA_YARD['channel_depth'] if self.mega_required(job['type']) else self.yard_capacity('dock')['draft']
        )
        return channel_depth - DESIGN_TIDE_ALLOWANCE

    def tide_level(self, day, hour):
        """The height of the tide above chart datum at a clock hour of a day: the model's tide."""
        return tide_height(day, hour)

    def tide_clearance(self, job, day=None, hour=CRANE_SHIFT_START, *, channel_depth=None):
        """Depth available after allowing for the vessel draft and under-keel margin."""
        chart_depth = self.berth_bed_depth(job) if channel_depth is None else channel_depth - DESIGN_TIDE_ALLOWANCE
        required = BOAT_TYPES[job['type']]['draft'] + UNDER_KEEL_MARGIN
        return chart_depth + self.tide_level(self.day if day is None else day, hour) - required

    def trial_tide_departure(self, job, day=None, earliest=CRANE_SHIFT_START):
        """First safe transit at an hourly dispatch tick before the end of the shift."""
        day = self.day if day is None else day
        start = max(CRANE_SHIFT_START, math.ceil(earliest))
        end = CRANE_SHIFT_START + self.crane_shift_hours(day)
        return next(
            (
                hour
                for hour in range(start, end)
                if not self.TIDE_SCHEDULING_ENABLED or self.tide_clearance(job, day, hour) >= 0.0
            ),
            None,
        )

    def launch_tide_windows(self, job, day, *, channel_depth=None):
        """Separate runs of safe release hours, including the final hour of the shift."""
        opening = CRANE_SHIFT_START
        closing = opening + self.crane_shift_hours(day)
        if not self.TIDE_SCHEDULING_ENABLED:
            return [(opening, closing)]
        windows = []
        for hour in range(opening, closing + 1):
            if self.tide_clearance(job, day, hour, channel_depth=channel_depth) < 0.0:
                continue
            if windows and windows[-1][1] == hour - 1:
                windows[-1] = windows[-1][0], hour
            else:
                windows.append((hour, hour))
        return windows

    def launch_tide_slot(self, job, day, earliest, hours, *, channel_depth=None):
        """Return the first crane slot of the given hours that releases within a tide window.

        Returns (start hour, window start, window end), or None if no window fits.
        """
        for low, high in self.launch_tide_windows(job, day, channel_depth=channel_depth):
            start = max(CRANE_SHIFT_START, earliest, low - hours)
            if start + hours <= high:
                return start, low, high
        return None

    def _marine_departure(self, job):
        """How a project leaves its building berth: 'launch', 'float_out' or None once afloat."""
        if job['location'] == 'slipway':
            return 'launch'
        if job['location'] == 'drydock' and not job.get('refit'):
            return 'float_out'
        return None

    def marine_plan_projects(self):
        """Open projects whose launch, float-out or sea trial still lies ahead, in signing order."""
        return [
            job
            for job in self.jobs
            if 'delivered_day' not in job and (self._marine_departure(job) or self.trial_required(job))
        ]

    def marine_window_plan(self, job_id=None, days=MARINE_PLAN_DAYS):
        """One project's launch (or float-out) and sea-trial windows over the next shifts, day by day.

        The plan starts with the next shift, the first one a decision can still reach: the shift of
        `self.day` has already been worked. Every row uses the forecast, which can change. Only the
        weather, the tide and the shift decide a window: crane bookings, free berths, crews and
        inspections are left out. A view: it changes nothing in the campaign.
        """
        projects = self.marine_plan_projects()
        job = next((row for row in projects if row['id'] == job_id), projects[0] if projects else None)
        departure = self._marine_departure(job) if job else None
        hours = depth = None
        if departure == 'launch':
            hours = self.crane_operation_hours(job, 'launch')
            depth = (
                MEGA_YARD['channel_depth'] if self.mega_required(job['type']) else self.yard_capacity('dock')['draft']
            )
        elif departure == 'float_out':
            hours, depth = MEGA_YARD['float_out_hours'], MEGA_YARD['channel_depth']
        trial = bool(job) and self.trial_required(job)
        rows = []
        for day in range(self.day + 1, self.day + days + 1):
            forecast = True
            weather = self._marine_air_state(day, forecast)
            row = dict(
                day=day,
                forecast=forecast,
                weather=weather,
                in_session=self.arrival_within_session(day),
                launch=None,
                trial=None,
            )
            if departure:
                row['launch'] = self._marine_launch_window(job, day, weather, hours, depth)
            if trial:
                hour, reason = self._trial_sailing_window(job, day, forecast=forecast)
                row['trial'] = dict(state='open', hour=hour) if hour is not None else dict(state=reason, hour=None)
            rows.append(row)
        return dict(
            job_id=job['id'] if job else None,
            name=job['name'] if job else '',
            projects=[dict(id=row['id'], name=row['name']) for row in projects],
            departure=departure,
            lift_hours=hours,
            depth=depth,
            draught=BOAT_TYPES[job['type']]['draft'] if job else None,
            trial=trial,
            rows=rows,
        )

    def _marine_launch_window(self, job, day, weather, hours, depth):
        """The first lift that fits the tide in this day's shift, or what closes the window."""
        if hold := self.crane_weather_hold(weather, launch=True):
            return dict(state=hold)
        if hours > self.crane_shift_hours(day):
            return dict(state='shift')
        slot = self.launch_tide_slot(job, day, CRANE_SHIFT_START, hours, channel_depth=depth)
        if slot is None:
            return dict(state='tide')
        return dict(state='open', start=slot[0], end=slot[0] + hours)

    def marine_record(self):
        """What the weather has done to marine work in the shifts worked so far.

        Weather days are recomputed from the campaign's seed, so they hold whatever was decided;
        held crane job-days come from the yard's running totals, one per project held for a day.
        """
        counts = dict(storm=0, strong_winds=0, fog=0, trial_blocked=0)
        # Day 1 is for decisions; the shifts worked so far are those of days 2 to `self.day`.
        days = range(2, self.day + 1)
        for day in days:
            weather = self._marine_air_state(day, False)
            counts['storm'] += weather == 'storm'
            counts['strong_winds'] += weather == 'strong_winds'
            counts['fog'] += bool(self.climate_on(day).fog)
            counts['trial_blocked'] += bool(self.sea_trial_weather_block(day))
        totals = self.planning_totals
        return dict(
            days=len(days),
            **counts,
            crane_wind_job_days=totals['crane_wind_wait_job_days'],
            crane_wait_job_days=totals['crane_wait_job_days'],
        )

    @staticmethod
    def _first_crane_gap(bookings, earliest, latest, hours):
        """Return the earliest open span that ends within the active release window."""
        for start, end in bookings:
            if earliest + hours <= start:
                break
            earliest = max(earliest, end)
        return earliest if earliest + hours <= latest else None

    def _crane_action(self, job):
        if job['status'] != 'active':
            return None
        if job['location'] == 'slipway':
            return 'launch' if self.awaiting_hull_release(job) else None
        if job['location'] == 'dock' and job['stage'] == 1 and not job['engine_installed']:
            return 'engine'
        return None

    def crane_shift_hours(self, day=None):
        """Return the crane hours in a day's shift, today by default."""
        return CRANE_SHIFT_HOURS[self._shift_on(day)]

    def crane_job_exceeds_shift(self, job, day=None):
        """Whether the project's next crane operation needs more hours than a day's shift gives, today by default."""
        action = self._crane_action(job)
        return bool(action) and self.crane_operation_hours(job, action) > self.crane_shift_hours(day)

    @property
    def crane_count(self):
        """Number of yard cranes."""
        return YARD_CRANES

    def crane_lane_hours(self, day, crane):
        """Return a crane's hours on a day after planned maintenance and forecast repairs."""
        if not 1 <= crane <= self.crane_count:
            return 0
        planned = self.crane_maintenance_hold(day) if crane == 1 else 0
        repair = self.crane_repair_forecast(day, crane)['hold_hours']
        return max(0, self.crane_shift_hours(day) - planned - repair)

    def crane_operation_hours(self, job, action):
        """Return the crane hours a project's launch or engine lift takes."""
        if action == 'launch':
            project = BOAT_TYPES[job['type']]
            if 'propulsion' in project:
                return project.get('launch_hours', 1)
            if project['yard_tier']:
                return 6 + project['yard_tier']
            return 5 if project['length'] < 11 else 6
        drive, count = self.propulsion_kit(job)
        return 1 + count * ENGINE_MODELS[drive]['lift_hours'] if drive else 0

    def _crane_deadline_reason(self, day):
        if self.arrival_within_session(day):
            return ''
        return localized_text('work.after_deadline').format(day=self.last_playable_day)

    def crane_queue(self, *, current_shift=False, unavailable_cranes=(), _manager_priority=0):
        "Predicted crane slots in local time and service order."
        day = self.day if current_shift else self.day + 1
        weather = self.weather if current_shift else self.weather_forecast()
        deadline = self._crane_deadline_reason(day)
        docks = self._crane_free_docks(day, weather)
        unallocated_docks = docks
        lanes = self._crane_shift_lanes(day, unavailable_cranes)
        end_of_window = (CRANE_SHIFT_START, lanes['end_of_shift'])
        queue = []
        for j in self._crane_service_order(day, _manager_priority):
            action = self._crane_action(j)
            if not action:
                continue
            reason, weather_hold = self._crane_hold_reason(j, action, day, weather, deadline, docks)
            ready = not reason
            windows = self.launch_tide_windows(j, day) if action == 'launch' else [end_of_window]
            tide = windows[0] if windows else None
            hours = self.crane_operation_hours(j, action)
            start = end = crane = None
            if ready:
                reason, start, end, crane, tide = self._book_crane_slot(
                    lanes, action, windows, tide, hours, unallocated_docks, end_of_window
                )
                if start is not None:
                    unallocated_docks -= int(action == 'launch')
            # A missing kit outranks weather and berths: without an order the repair never starts.
            repair_kit_needed = bool(
                (ready or weather_hold)
                and not lanes['clocks']
                and lanes['repair_outlook']
                and lanes['repair_outlook']['kits_needed']
            )
            if repair_kit_needed:
                reason = localized_text('repair.order_kit')
            queue.append(
                self._crane_queue_row(
                    j, action, ready, reason, weather_hold, hours, (start, end, crane), tide, end_of_window
                )
            )
            if repair_kit_needed:
                queue[-1]['repair_kit_needed'] = True
        if _manager_priority:
            self._mark_crane_manager_priority(queue, _manager_priority)
        elif first := self._crane_manager_pick(queue, lanes, day):
            return self.crane_queue(
                current_shift=current_shift,
                unavailable_cranes=unavailable_cranes,
                _manager_priority=first['job_id'],
            )
        return queue

    def _crane_free_docks(self, day, weather):
        """Return the free dock berths, keeping one back for a dry-dock float-out on the day."""
        docks = self.bays - len(self._occupied_positions('dock'))
        if (
            self.dry_dock_ready
            and self._mega_fitout_available()
            and any(
                self.mega_float_out_plan(job, day=day, weather=weather)['slot']
                for job in self.jobs
                if self.mega_float_out_pending(job)
            )
        ):
            docks -= 1
        return docks

    def _crane_shift_lanes(self, day, unavailable_cranes):
        """Return each crane's opening clock, bookings and repair holds for the day's shift."""
        maintenance_hours = self.crane_maintenance_hold(day)
        shift = self.crane_shift_hours(day)
        repair_holds = {
            crane: self.crane_repair_forecast(day, crane)['hold_hours'] for crane in range(1, self.crane_count + 1)
        }
        repair_outlook = self.crane_repair_outlook() if any(repair_holds.values()) else None
        clocks = {
            crane: CRANE_SHIFT_START + hold + (maintenance_hours if crane == 1 else 0)
            for crane, hold in repair_holds.items()
            if crane not in unavailable_cranes and hold < shift
        }
        return {
            'maintenance_hours': maintenance_hours,
            'repair_holds': repair_holds,
            'repair_outlook': repair_outlook,
            'clocks': clocks,
            'first_clocks': clocks.copy(),
            'bookings': {lane: [] for lane in clocks},
            'end_of_shift': CRANE_SHIFT_START + shift,
        }

    def _crane_service_order(self, day, manager_priority):
        """Return the jobs in crane service order, with the manager's, reserved and shift priorities first."""
        jobs = self._ordered_jobs()
        if manager_priority:
            jobs.sort(key=lambda job: job['id'] != manager_priority)
        if self.crane_reservation:
            jobs.sort(key=lambda job: job['id'] != self.crane_reservation['job_id'])
        priority = self.crane_shift_priority
        if priority and priority['day'] == day:
            jobs.sort(
                key=lambda job: not (job['id'] == priority['job_id'] and self._crane_action(job) == priority['action'])
            )
        return jobs

    def _crews_released_for_weather(self, job, action, weather):
        """Whether automatic crews left a launch without its architect only because the weather holds it."""
        return (
            action == 'launch'
            and self.crew_automation_active()
            and not job['engineer']
            and bool(self.crane_weather_hold(weather, launch=True))
        )

    def _crane_hold_reason(self, j, action, day, weather, deadline, docks):
        """Return why a crane job cannot be served on the day, and any weather hold behind it."""
        reason = ''
        if deadline:
            reason = deadline
        elif self.project_deferred_on(j['id'], day):
            reason = localized_text('game.crane_queue.reason.1')
        elif self.crane_operation_hours(j, action) > self.crane_shift_hours(day):
            # No crew is sent for an operation the shift cannot hold, so name the shift, not the architect.
            reason = localized_text('game.crane_queue.reason.8')
        elif not self.project_engineering_staffed(j) and not self._crews_released_for_weather(j, action, weather):
            reason = localized_text('game.crane_queue.reason.2')
        elif action == 'launch' and not self._hull_fits_existing_job(j):
            reason = self.capacity_reason(j['type'])
        elif action == 'launch' and not self.hull_clearance(j):
            reason = self.hull_blocker(j)
        elif action == 'launch' and not docks:
            reason = localized_text('game.crane_queue.reason.3')
        elif action == 'engine' and self.stage_needs(j):
            reason = localized_text('game.crane_queue.reason.4')
        elif action == 'engine':
            reason = self._attendance_block(j, day=day)
        weather_hold = '' if reason else self.crane_weather_hold(weather, launch=action == 'launch')
        if weather_hold:
            reason = (
                localized_text('storm.crane_wait')
                if weather_hold == 'storm'
                else localized_text('game.crane_queue.reason.5')
            )
        return reason, weather_hold

    def _book_crane_slot(self, lanes, action, windows, tide, hours, unallocated_docks, end_of_window):
        """Book a ready job on the first crane and tide window that fits, or return why none does."""
        clocks, end_of_shift = lanes['clocks'], lanes['end_of_shift']
        if action == 'launch' and not unallocated_docks:
            return localized_text('game.crane_queue.reason.6'), None, None, None, tide
        if not clocks:
            return self._crane_unavailable_reason(lanes), None, None, None, tide
        if tide is None:
            return localized_text('operations.tide_closed'), None, None, None, tide
        lane = min(clocks, key=clocks.__getitem__)
        earliest = clocks[lane]
        if self.TIDE_SCHEDULING_ENABLED:
            slots = self._crane_tide_slots(lanes, windows, hours)
            if slots:
                earliest, lane, tide = min(slots)
            else:
                earliest = max(earliest, end_of_shift)
        if earliest + hours <= end_of_shift:
            start, end = earliest, earliest + hours
            clocks[lane] = max(clocks[lane], end)
            lanes['bookings'][lane].append((start, end))
            lanes['bookings'][lane].sort()
            return '', start, end, lane, tide
        return self._crane_overrun_reason(lanes, lane, hours, tide, end_of_window), None, None, None, tide

    def _crane_unavailable_reason(self, lanes):
        """Return why no crane is free: a repair kit on its way, a repair queue or a crane out of service."""
        repair_outlook = lanes['repair_outlook']
        if repair_outlook and repair_outlook['repair_day'] is not None:
            return localized_text('repair.kit_due').format(day=repair_outlook['repair_day'])
        return (
            localized_text('repair.queue')
            if any(lanes['repair_holds'].values())
            else localized_text('crane.out_of_service')
        )

    def _crane_tide_slots(self, lanes, windows, hours):
        """Return each crane's first open start inside a tide window, with the crane and window."""
        slots = []
        for candidate, opening in lanes['first_clocks'].items():
            for low, high in windows:
                start_at = self._first_crane_gap(lanes['bookings'][candidate], max(opening, low - hours), high, hours)
                if start_at is not None:
                    slots.append((start_at, candidate, (low, high)))
                    break
        return slots

    @staticmethod
    def _crane_overrun_reason(lanes, lane, hours, tide, end_of_window):
        """Return why a ready job runs past the end of the shift on its crane."""
        clocks, repair_holds = lanes['clocks'], lanes['repair_holds']
        maintenance_hours, end_of_shift = lanes['maintenance_hours'], lanes['end_of_shift']
        if tide != end_of_window:
            return localized_text('operations.tide_busy')
        if repair_holds[lane] and clocks[lane] + hours - repair_holds[lane] <= end_of_shift:
            return localized_text('repair.queue_hours')
        if lane == 1 and maintenance_hours and clocks[lane] + hours - maintenance_hours <= end_of_shift:
            return localized_text('game.crane_queue.reason.7')
        return localized_text('game.crane_queue.reason.8')

    @staticmethod
    def _crane_queue_row(j, action, ready, reason, weather_hold, hours, slot, tide, end_of_window):
        """Return a crane queue entry, with its tide window when the tide sets it."""
        start, end, crane = slot
        row = {
            'job_id': j['id'],
            'action': action,
            'name': j['name'],
            'ready': ready,
            'reason': reason,
            'wind_blocked': bool(weather_hold),
            'hours': hours,
            'start_hour': start,
            'end_hour': end,
            'crane': crane,
        }
        if tide is not None and tide != end_of_window:
            row['tide_window'] = tide
        return row

    @staticmethod
    def _mark_crane_manager_priority(queue, manager_priority):
        """Flag the manager's chosen job when it got a crane slot."""
        for row in queue:
            if row['job_id'] == manager_priority and row['start_hour'] is not None:
                row['manager_priority'] = True
                break

    def _crane_manager_pick(self, queue, lanes, day):
        """Return the earliest-due ready job the crane manager would put first, when the plan leaves one out."""
        priority = self.crane_shift_priority
        if not (
            lanes['clocks']
            and self.management_crane_active()
            and not self.crane_reservation
            and not self.priority_id
            and not (priority and priority['day'] == day)
        ):
            return None
        max_lane_hours = max(0, lanes['end_of_shift'] - min(lanes['first_clocks'].values()))
        feasible = [row for row in queue if row['ready'] and row['hours'] <= max_lane_hours]
        if len(feasible) > 1 and any(row['start_hour'] is None for row in feasible):
            return min(feasible, key=lambda row: (self._job(row['job_id'])['due'], row['job_id']))
        return None

    def _crane_preview_state(self):
        """Set up tomorrow's dispatch without advancing the live campaign."""
        plan = copy.deepcopy(self)
        plan.day += 1
        plan._advance_facility_orders()
        plan.shift = self._shift_on(plan.day)
        plan._take_scheduled_shift()
        plan._attendance_day(predictive=True)
        plan._set_shift_weather(predictive=True)
        plan.cash = self._cash_after_scheduled_inflows(plan.day)
        plan._advance_shift_receipts(predictive=True)
        plan._advance_planned_maintenance()
        stop = plan.operation_stop_reason()
        if not stop:
            plan._repair_faulted_cranes()
            plan._dispatch_shift_crew(log=False)
            for job in plan._ordered_jobs():
                plan._dispatch(job)
        return plan, stop

    def crane_shift_plan(self):
        """Compare feasible first jobs for the next shift."""
        if deadline := self._crane_deadline_reason(self.day + 1):
            return dict(
                day=None,
                weather=self.weather,
                cranes=self.crane_count,
                manager_selected=None,
                available=0,
                maintenance=0,
                stopped=deadline,
                selected=None,
                conflict=False,
                automatic=[],
                choices={},
                queue=[],
            )
        plan, stop = self._crane_preview_state()
        pinned = plan.crane_shift_priority
        plan.crane_shift_priority = None
        automatic = plan.crane_queue(current_shift=True)
        chosen = pinned['job_id'] if pinned and pinned['day'] == plan.day else None
        choices = {}
        if stop:
            automatic = [
                dict(row, ready=False, reason=stop, wind_blocked=False, start_hour=None, end_hour=None, crane=None)
                for row in automatic
            ]
        else:
            available = max(plan.crane_lane_hours(plan.day, crane) for crane in range(1, plan.crane_count + 1))
            for row in automatic:
                if not row['ready'] or row['hours'] > available:
                    continue
                job_id = row['job_id']
                plan.crane_shift_priority = dict(day=plan.day, job_id=job_id, action=row['action'])
                ranked = plan.crane_queue(current_shift=True)
                if not plan.TIDE_SCHEDULING_ENABLED or any(
                    selected['job_id'] == job_id and selected['start_hour'] is not None for selected in ranked
                ):
                    choices[job_id] = ranked
        possible = len(choices)
        conflict = possible > 1 and any(row['job_id'] in choices and row['start_hour'] is None for row in automatic)
        manager = next((row['job_id'] for row in automatic if row.get('manager_priority')), None) if not stop else None
        return dict(
            day=plan.day,
            weather=plan.weather,
            cranes=plan.crane_count,
            manager_selected=manager,
            available=plan.crane_available_hours(plan.day),
            maintenance=plan.planned_maintenance_hours(plan.day),
            stopped=stop,
            selected=chosen,
            conflict=conflict,
            automatic=automatic,
            choices=choices,
            queue=choices.get(chosen, automatic),
        )

    def crane_shift_conflict(self):
        """Return whether projects compete for the next crane shift and no valid choice has been made."""
        if not self._check_open() or sum(bool(self._crane_action(job)) for job in self.jobs) < 2:
            return False
        plan = self.crane_shift_plan()
        return plan['conflict'] and plan['selected'] not in plan['choices'] and plan['manager_selected'] is None

    def set_crane_shift_priority(self, job_id):
        """Choose which project takes the crane in the next shift, or clear the choice with None."""
        if not self._check_open():
            return False, localized_text('game.set_crane_shift_priority.1')
        if job_id is None:
            self.crane_shift_priority = None
            return True, localized_text('game.set_crane_shift_priority.2')
        if type(job_id) is not int:
            return False, localized_text('game.set_crane_shift_priority.3')
        plan = self.crane_shift_plan()
        queue = plan['choices'].get(job_id)
        if queue is None:
            reason = plan['stopped'] if plan['day'] is None else localized_text('game.set_crane_shift_priority.4')
            return False, reason
        job = next(row for row in queue if row['job_id'] == job_id)
        self.crane_shift_priority = dict(day=plan['day'], job_id=job_id, action=job['action'])
        return True, localized_text('game.set_crane_shift_priority.format.1').format(
            id=job_id, name=job['name'], day=plan['day']
        )

    def _crane_priority_delivery(self, job_id, priority):
        plan = copy.copy(self)
        plan.crane_shift_priority = priority
        return plan._delivery_path_simulation(job_id, SHIFT_PREVIEW_DAYS, assume_rework=False)['delivery_day']

    def crane_shift_outcomes(self, plan, job_id):
        """Forecast two affected jobs under automatic order and the proposed priority."""
        candidate = plan['choices'].get(job_id)
        if candidate is None:
            return []
        before = {row['job_id']: row for row in plan['automatic']}
        after = {row['job_id']: row for row in candidate}

        def changed(ident):
            return (before[ident]['start_hour'], before[ident]['crane']) != (
                after[ident]['start_hour'],
                after[ident]['crane'],
            )

        affected = [row['job_id'] for row in plan['automatic'] if row['job_id'] != job_id and changed(row['job_id'])]
        # Show a job displaced to a later shift ahead of one whose slot only moves within this shift.
        affected.sort(key=lambda ident: after[ident]['start_hour'] is not None)
        if not changed(job_id) and not affected:
            return []
        pin = dict(day=plan['day'], job_id=job_id, action=after[job_id]['action'])
        results = []
        for ident in ([job_id] + affected)[:2]:
            job = self._job(ident)
            results.append(
                dict(
                    job_id=ident,
                    name=job['name'],
                    due=job['due'],
                    before=before[ident]['start_hour'],
                    after=after[ident]['start_hour'],
                    before_crane=before[ident]['crane'],
                    after_crane=after[ident]['crane'],
                    before_delivery=self._crane_priority_delivery(ident, None),
                    after_delivery=self._crane_priority_delivery(ident, pin),
                )
            )
        return results

    def reserve_crane(self, job_id, action):
        """Reserve the crane for a project's engine lift or launch under manual scheduling, or clear the reservation."""
        if not self._check_open():
            return False, localized_text('game.reserve_crane.1')
        if self.scheduling_policy != 'manual':
            return False, localized_text('game.reserve_crane.2')
        if not job_id:
            self.crane_reservation = None
            return True, localized_text('game.reserve_crane.3')
        job = self._job(job_id)
        if not job or action not in ('engine', 'launch') or self._crane_action(job) != action:
            return False, localized_text('game.reserve_crane.4')
        if deadline := self._crane_deadline_reason(self.day + 1):
            return False, deadline
        self.crane_reservation = {'job_id': job_id, 'action': action}
        return True, f'The crane is reserved for {job["name"]} in the first available shift.'

    def _run_crane(self, candidates=None):
        hours = {}
        if self.crane_weather_hold(self.weather, launch=False):
            return hours
        for item in self.crane_queue(current_shift=True) if candidates is None else candidates:
            if item['start_hour'] is None:
                continue
            j = self._job(item['job_id'])
            if j is None or self._crane_action(j) != item['action']:
                continue
            if item['action'] == 'launch':
                dock = self._free_position('dock')
                if (
                    dock is None
                    or self.crane_weather_hold(self.weather, launch=True)
                    or not self.hull_clearance(j)
                    or not self._hull_fits_existing_job(j)
                ):
                    continue
                if self.TIDE_SCHEDULING_ENABLED and self.tide_clearance(j, self.day, item['end_hour']) < 0.0:
                    continue
                previous = j['bay']
                j['bay'], j['location'] = dock, 'dock'
                if 'propulsion' in BOAT_TYPES[j['type']]:
                    j['engine_installed'] = True  # No powered machinery to lift before outfitting.
                self._event(
                    'launch',
                    j,
                    quantity=previous,
                    zone='berths',
                    from_bay=previous,
                    detail=localized_text('game.run_crane.event.detail.1'),
                )
            else:
                required = self.stage_materials(j, 1)
                if any(j['kit'].get(k, 0) < q for k, q in required.items()):
                    continue
                j['engine_installed'] = True
                drive, count = self.propulsion_kit(j)
                self._event('engine', j, drive, count, 'berths', localized_text('game.run_crane.event.1'))
            if self.crane_reservation and self.crane_reservation['job_id'] == j['id']:
                self.crane_reservation = None
            event = self.yard_events[-1]
            event.update(start_hour=item['start_hour'], end_hour=item['end_hour'], crane=item['crane'])
            self._log(f'{j["name"]} · {event["detail"]} ({event["start_hour"]:02d}.00–{event["end_hour"]:02d}.00).')
            hours[j['id']] = item['hours']
        return hours
