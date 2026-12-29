"""Refit vessel movements: berth assignments, haul-out and relaunch."""

from yard_sim.catalogs.facilities import MEGA_YARD
from yard_sim.catalogs.scheduling import CRANE_SHIFT_START
from yard_sim.catalogs.vessels import BOAT_TYPES, REFIT_STRUCTURAL_TYPES
from yard_sim.presentation.labels import format_number
from yard_sim.resources import localized_text
from yard_sim.weather import SEVERE_WEATHER


class RefitMovementOperations:
    """`Game` mixin for refit vessel movements."""

    def _refit_land_site(self, kind):
        if self.mega_required(kind):
            return 'drydock' if self.dry_dock_ready and self._dry_dock_design_fits(kind) else 'dock'
        return 'slipway' if not self.capacity_shortfalls(kind) else 'dock'

    def _refit_offer_site(self, kind):
        return self._refit_land_site(kind) if kind in REFIT_STRUCTURAL_TYPES else 'dock'

    @staticmethod
    def _refit_transfer_fee(kind, site):
        length = BOAT_TYPES[kind]['length']
        if site == 'drydock':
            return round(length * 145)
        if site == 'slipway':
            return max(450, round(length * 75))
        return 0

    def _refit_event(self, kind, job, *, origin=None, hours=None):
        labels = {
            'refit_arrival': localized_text('refit.arrival'),
            'refit_haul': localized_text('refit.haul'),
            'refit_relaunch': localized_text('refit.relaunch'),
            'refit_departure': localized_text('refit.departure'),
        }
        message = labels[kind].format(name=job['name'])
        self._event(
            kind, job, resource=job['type'], zone='berths', detail=message, from_bay=origin[1] if origin else -1
        )
        if origin:
            self.yard_events[-1]['from_location'] = origin[0]
        if hours:
            self.yard_events[-1].update(start_hour=hours[0], end_hour=hours[1])
        self._log(message)

    def refit_movement_view(self, job):
        """Return a refit's haul-out state with its status label and transfer fee, or None if it is not moved."""
        state = job.get('refit_movement')
        if state is None:
            return None
        site = state['site']
        if site == 'dock':
            state_label = localized_text('refit.afloat_scope')
        elif state['relaunched_day']:
            state_label = localized_text('refit.afloat_again')
        elif state['hauled_day']:
            state_label = (
                localized_text('refit.await_relaunch')
                if job['status'] == 'ready'
                else localized_text('refit.work_ashore')
            )
        elif self.refit_survey_blocker(job):
            state_label = localized_text('refit.scope_ashore')
        else:
            state_label = localized_text('refit.await_haul')
        return dict(state, label=state_label, fee=self._refit_transfer_fee(job['type'], site))

    def refit_movement_blocker(self, job, *, day=None):
        """Return what a refit's haul-out or relaunch is waiting for, or an empty string."""
        state = job.get('refit_movement')
        if not state or state['site'] == 'dock' or state['relaunched_day'] or self.refit_survey_blocker(job):
            return ''
        if state['hauled_day'] and job['status'] != 'ready':
            return localized_text('refit.transfer_shift') if state['hauled_day'] == day else ''
        return self._refit_transfer_hold(job, day=day) or (
            localized_text('refit.await_relaunch') if state['hauled_day'] else localized_text('refit.await_haul')
        )

    def _refit_transfer_hold(self, job, *, day=None):
        state = job['refit_movement']
        transfer_day = self.day + 1 if day is None else day
        fee = self._refit_transfer_fee(job['type'], state['site'])
        if self.cash < fee:
            return localized_text('refit.transfer_funds').format(fee=format_number(fee))
        forecast = self.weather if transfer_day == self.day else self._forecast_weather_on(transfer_day)[0]
        if forecast in SEVERE_WEATHER:
            return localized_text('refit.transfer_weather')
        if state['hauled_day'] and self._refit_return_berth_occupied(job):
            return localized_text('mega.refit_return_wait')
        if not state['hauled_day'] and self._free_position(state['site']) is None:
            building = next((row for row in self.jobs if self.mega_float_out_pending(row)), None)
            if (
                state['site'] != 'drydock'
                or building is None
                or self._mega_refit_at_fitout() is not job
                or not self._mega_exchange_windows(building, job, transfer_day)
            ):
                return localized_text('refit.transfer_space')
        return ''

    def _refit_haul_pending(self, job):
        state = job.get('refit_movement')
        return (
            bool(state)
            and state['site'] != 'dock'
            and not state['hauled_day']
            and job['stage'] == 2
            and not job['started']
            and not self.refit_survey_blocker(job)
        )

    def _occupied_positions(self, location):
        occupied = {job['bay'] for job in self.jobs if job['location'] == location}
        if location == 'dock':
            occupied.update(job['refit_movement']['dock_bay'] for job in self.jobs if 'refit_movement' in job)
        return occupied

    def berth_assignments(self):
        """A ship afloat and a refit awaiting its return can share a booked slot."""
        afloat = {job['bay']: job for job in self.jobs if job['location'] == 'dock'}
        returning = {
            job['refit_movement']['dock_bay']: job
            for job in self.jobs
            if 'refit_movement' in job and job['location'] != 'dock'
        }
        return afloat, returning

    def _refit_return_berth_occupied(self, job):
        bay = job['refit_movement']['dock_bay']
        return any(other is not job and other['location'] == 'dock' and other['bay'] == bay for other in self.jobs)

    def _refit_transfer_due(self, job):
        state = job.get('refit_movement')
        if (
            not state
            or state['site'] == 'dock'
            or state['relaunched_day']
            or self.refit_survey_blocker(job)
            or not self.project_engineering_staffed(job)
            or self.project_deferred_on(job['id'], self.day)
        ):
            return False
        if state['hauled_day']:
            return job['status'] == 'ready'
        return self._refit_haul_pending(job) and not self._crew_attendance_block(job, require_preferred=False)

    def _refit_lift_candidate(self):
        if not self.REFIT_TRAFFIC_ENABLED or self.weather in SEVERE_WEATHER:
            return None
        available = self.crane_lane_hours(self.day, 1)
        last_hour = CRANE_SHIFT_START + self.crane_shift_hours()
        for job in self.jobs:
            state = job.get('refit_movement')
            if not state or state['site'] != 'slipway' or not self._refit_transfer_due(job):
                continue
            if not state['hauled_day'] and self._free_position('slipway') is None:
                continue
            duration = self.crane_operation_hours(job, 'launch')
            if duration > available or self.cash < self._refit_transfer_fee(job['type'], 'slipway'):
                continue
            slot = self.launch_tide_slot(job, self.day, last_hour - available, duration)
            if slot is not None:
                return dict(start_hour=slot[0])
        return None

    def _run_refit_transfers(self, queue, hours):
        if not self.REFIT_TRAFFIC_ENABLED or self.weather in SEVERE_WEATHER:
            return {}
        closing = CRANE_SHIFT_START + self.crane_shift_hours()
        after = max(
            (row['end_hour'] for row in queue if row['job_id'] in hours),
            default=closing - self.crane_lane_hours(self.day, 1),
        )
        used = {}
        for job in self._ordered_jobs():
            if not self._refit_transfer_due(job):
                continue
            state = job['refit_movement']
            hauling = not state['hauled_day']
            if not hauling and self._refit_return_berth_occupied(job):
                continue
            land = state['site']
            destination = self._free_position(land) if hauling else state['dock_bay']
            fee = self._refit_transfer_fee(job['type'], land)
            if destination is None or self.cash < fee:
                continue
            if land == 'drydock':
                slot = self._mega_float_slot(job, self.day, self.weather)
                if slot is None:
                    continue
            else:
                duration = self.crane_operation_hours(job, 'launch')
                berth = self.launch_tide_slot(job, self.day, after, duration)
                if berth is None or berth[0] + duration > closing:
                    continue
                slot = berth[0], berth[0] + duration
                after = slot[1]
                used[job['id']] = duration
            previous = job['location'], job['bay']
            if hauling:
                self._haul_refit(job, destination, slot)
            else:
                self._money(-fee)
                state.update(relaunched_day=self.day, return_cost=fee)
                job.update(location='dock', bay=destination)
                self._refit_event('refit_relaunch', job, origin=previous, hours=slot)
        return used

    def _haul_refit(self, job, destination, slot):
        state = job['refit_movement']
        origin = job['location'], job['bay']
        fee = self._refit_transfer_fee(job['type'], state['site'])
        self._money(-fee)
        state.update(hauled_day=self.day, haul_cost=fee)
        job.update(location=state['site'], bay=destination)
        self._refit_event('refit_haul', job, origin=origin, hours=slot)

    def _refit_movement_consistent(self, job):
        state = job.get('refit_movement')
        if state is None:
            return not job.get('refit') or job['location'] == 'dock'
        fields = {'site', 'dock_bay', 'hauled_day', 'relaunched_day', 'haul_cost', 'return_cost'}
        if (
            not self.REFIT_TRAFFIC_ENABLED
            or not job.get('refit')
            or not isinstance(state, dict)
            or set(state) != fields
            or state['site'] not in ('dock', 'slipway', 'drydock')
            or any(type(state[key]) is not int for key in fields - {'site'})
        ):
            return False
        site, dock, haul, launch = (state[key] for key in ('site', 'dock_bay', 'hauled_day', 'relaunched_day'))
        fee = self._refit_transfer_fee(job['type'], site)
        if not (
            0 <= dock < self.bays
            and 0 <= state['haul_cost'] == (fee if haul else 0)
            and 0 <= state['return_cost'] == (fee if launch else 0)
        ):
            return False
        if site == 'dock':
            return haul == launch == 0 and job['location'] == 'dock' and job['bay'] == dock
        if self._refit_land_site(job['type']) != site:
            return False
        if not haul:
            return (
                not launch
                and job['location'] == 'dock'
                and job['bay'] == dock
                and job['stage'] == 2
                and not job['started']
                and 'delivered_day' not in job
            )
        if not job['accepted_day'] < haul <= self.day:
            return False
        if not launch:
            return (
                job['location'] == site
                and 'delivered_day' not in job
                and job['inspection'] == 'none'
                and (site != 'drydock' or job['bay'] == 0)
            )
        return (
            haul < launch <= job.get('delivered_day', self.day)
            and job['location'] == 'dock'
            and job['bay'] == dock
            and job['status'] == 'ready'
        )

    def _refit_berths_consistent(self):
        reserved = [
            job['refit_movement']['dock_bay'] if 'refit_movement' in job else job['bay']
            for job in self.jobs
            if 'refit_movement' in job or job['location'] == 'dock'
        ]
        if len(reserved) == len(set(reserved)):
            return True
        berth = MEGA_YARD['fitout_berth']
        afloat = [job for job in self.jobs if job['location'] == 'dock' and job['bay'] == berth]
        ashore = [job for job in self.jobs if job['location'] == 'drydock']
        if len(afloat) != 1 or len(ashore) != 1 or not afloat[0].get('mega_build'):
            return False
        movement = ashore[0].get('refit_movement', {})
        if (
            movement.get('dock_bay') != berth
            or not movement.get('hauled_day')
            or movement['hauled_day'] != afloat[0].get('float_out_day')
        ):
            return False
        reserved.remove(berth)
        return len(reserved) == len(set(reserved))

    def _refit_calendar_slots(self, day, *, actual):
        slots = []
        for event in self.yard_events:
            if event['day'] != day or event['kind'] not in ('refit_haul', 'refit_relaunch'):
                continue
            land = event['location'] if event['kind'] == 'refit_haul' else event['from_location']
            job = self._job(event['job_id'])
            name = job['name'] if job else BOAT_TYPES[event['resource']]['name']
            slots.append(
                dict(
                    job_id=event['job_id'],
                    name=name,
                    action=event['kind'],
                    start_hour=event['start_hour'],
                    end_hour=event['end_hour'],
                    crane=1 if land == 'slipway' else None,
                    actual=actual,
                )
            )
        return slots
