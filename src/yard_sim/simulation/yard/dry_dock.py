"""The mega dry dock: ordering it, hull checks, engine fitting and float-out."""

from yard_sim.catalogs.campaign import MAX_OPEN_OFFERS
from yard_sim.catalogs.facilities import FLAGSHIP_BUILD_TYPE, MEGA_YARD
from yard_sim.catalogs.scheduling import CRANE_SHIFT_START
from yard_sim.catalogs.vessels import BOAT_TYPES
from yard_sim.presentation.labels import format_number
from yard_sim.resources import localized_text
from yard_sim.weather import SEVERE_WEATHER


class DryDockOperations:
    """`Game` mixin for the mega dry dock."""

    def order_dry_dock(self):
        """Order the mega dry dock, paying its cost."""
        if not self.MEGA_YARD_ENABLED or not self._check_open():
            return False, localized_text('mega.unavailable')
        if self.mega_dry_dock:
            return False, localized_text('mega.ready') if self.dry_dock_ready else localized_text('mega.ordered')
        if self.mega_requirements():
            return False, localized_text('mega.locked')
        ready_day = self.day + MEGA_YARD['build_days']
        if reason := self.investment_deadline_reason(ready_day):
            return False, reason
        if self.cash < MEGA_YARD['cost']:
            return False, localized_text('mega.insufficient_cash')
        self._money(-MEGA_YARD['cost'])
        self.mega_dry_dock = dict(ordered_day=self.day, ready_day=ready_day)
        message = localized_text('mega.order_result').format(day=ready_day)
        self._log(message)
        return True, message

    def _dry_dock_design_fits(self, item_type):
        return all(BOAT_TYPES[item_type][key] <= MEGA_YARD[key] for key in ('length', 'beam', 'draft'))

    def _hull_fits_existing_job(self, job):
        # Existing contracts keep the berth promised before the mega yard update.
        if job.get('mega_build') or job.get('mega_refit'):
            return self.dry_dock_ready and self._dry_dock_design_fits(job['type'])
        return not self.capacity_shortfalls(job['type'], refit=job.get('refit', False))

    def _new_project_location(self, item_type, *, refit=False):
        if refit:
            return 'dock'
        return 'drydock' if self.mega_required(item_type) else 'slipway'

    def _offer_start_bay(self, item_type, *, refit=False):
        if self.mega_required(item_type):
            if self._mega_admission_hold(item_type, refit):
                return None
            if refit:
                return MEGA_YARD['fitout_berth'] if self._mega_fitout_available() else None
        return self._free_position(self._new_project_location(item_type, refit=refit))

    def _mega_admission_hold(self, item_type, refit):
        if refit:
            return (
                self._refit_offer_site(item_type) == 'drydock'
                and self._mega_fitout_available()
                and self._free_position('drydock') is None
            )
        return self._mega_refit_at_fitout() is not None

    def _mega_refit_at_fitout(self):
        berth = MEGA_YARD['fitout_berth']
        return next(
            (
                job
                for job in self.jobs
                if job['location'] == 'dock'
                and job['bay'] == berth
                and (move := job.get('refit_movement'))
                and move['site'] == 'drydock'
                and not move['hauled_day']
            ),
            None,
        )

    def _advance_mega_dry_dock(self, *, market_open, flagship_unlocked=False):
        if not self.dry_dock_ready:
            return
        opened = self.day == self.mega_dry_dock['ready_day']
        if opened:
            self._log(localized_text('mega.opened'))
        session = self.timed_session
        if session and session['objective'] == 'dual_flagship':
            if market_open:
                self._publish_timed_flagship_offers()
            return
        if not market_open or len(self.offers) >= MAX_OPEN_OFFERS:
            return
        if opened:
            candidates = (kind for kind in BOAT_TYPES if self.mega_required(kind) and self.hull_fits(kind))
            kind = max(candidates, key=lambda key: BOAT_TYPES[key]['length'], default=None)
        elif flagship_unlocked:
            kind = FLAGSHIP_BUILD_TYPE if self.hull_fits(FLAGSHIP_BUILD_TYPE) else None
        else:
            return
        if kind is not None and not any(offer['type'] == kind and not offer.get('refit') for offer in self.offers):
            self._new_offer(kind)

    def _publish_timed_flagship_offers(self):
        """Surface eligible goal contracts without bypassing the dry dock or naval approval."""
        needed = self.mode_flagship_models('dual_flagship')
        pending = {row['type'] for row in self.offers + self.contract_jobs() if not row.get('refit')}
        for kind in needed:
            if len(self.offers) >= MAX_OPEN_OFFERS:
                return
            if kind not in pending and self.hull_fits(kind) and not self.naval_gate(kind):
                self._new_offer(kind)

    @staticmethod
    def mega_float_out_pending(job):
        """Return whether a finished new build waits to float out of the dry dock."""
        return not job.get('refit') and job['location'] == 'drydock' and job['stage'] == 4 and job['status'] == 'ready'

    def mega_hull_check_pending(self, job):
        """Return whether a hull in the dry dock still awaits its hull clearance."""
        return job.get('location') == 'drydock' and self.awaiting_hull_release(job) and not self.hull_clearance(job)

    @staticmethod
    def mega_engine_pending(job):
        """Return whether a dry-dock build waits for its engine fitting."""
        return job['location'] == 'drydock' and job['stage'] == 1 and not job['engine_installed']

    def drydock_engine_hours(self, job):
        """Return the hours of fitting a project's engines in the dry dock."""
        _, count = self.propulsion_kit(job)
        return 1 + 2 * count

    def _drydock_engine_window(self, job, day, *, power_hold=0, workshop_hold=0):
        weather = self.weather if day == self.day else self._forecast_weather_on(day)[0]
        if self.crane_weather_hold(weather, launch=False):
            return None
        start = CRANE_SHIFT_START + self.workshop_hold_hours(day) + workshop_hold
        end = start + self.drydock_engine_hours(job)
        if end <= CRANE_SHIFT_START + self.crane_shift_hours() - power_hold:
            return start, end
        return None

    def _run_drydock_engine(self, *, power_hold=0, workshop_hold=0):
        if not self.dry_dock_ready:
            return {}
        job = next((job for job in self.jobs if self.mega_engine_pending(job)), None)
        if job is None or self._attendance_block(job) or self._intermediate_stops(job):
            return {}
        if any(job['kit'].get(key, 0) < amount for key, amount in self.stage_materials(job, 1).items()):
            return {}
        slot = self._drydock_engine_window(job, self.day, power_hold=power_hold, workshop_hold=workshop_hold)
        if slot is None:
            return {}
        start, end = slot
        job['engine_installed'] = True
        engine, count = self.propulsion_kit(job)
        detail = localized_text('dry.engine_event')
        self._event('drydock_engine', job, engine, count, 'workshop', detail)
        self.yard_events[-1].update(start_hour=start, end_hour=end)
        self._log(localized_text('dry.engine_log').format(name=job['name'], start=start, end=end))
        return {job['id']: end}

    def _next_mega_float_day(self, job, start):
        return next(
            (
                day
                for day in range(start, start + 14)
                if self._mega_float_slot(job, day, self._forecast_weather_on(day)[0])
            ),
            None,
        )

    def _mega_fitout_available(self):
        return MEGA_YARD['fitout_berth'] not in self._occupied_positions('dock')

    def _mega_float_slot(self, job, day, weather):
        if weather in SEVERE_WEATHER:
            return None
        hours = MEGA_YARD['float_out_hours']
        if hasattr(self, 'launch_tide_slot'):
            match = self.launch_tide_slot(job, day, CRANE_SHIFT_START, hours, channel_depth=MEGA_YARD['channel_depth'])
            if match is None:
                return None
            start = match[0]
        else:
            start = CRANE_SHIFT_START
        return start, start + hours

    def _mega_exchange_windows(self, building, refit, day):
        """Allow the outbound vessel to clear the gate before the refit enters it."""
        opening = CRANE_SHIFT_START
        hours = MEGA_YARD['float_out_hours']
        depth = MEGA_YARD['channel_depth']
        outbound = self.launch_tide_slot(building, day, opening, hours, channel_depth=depth)
        if outbound:
            out_start = outbound[0]
            inbound = self.launch_tide_slot(refit, day, out_start + hours, hours, channel_depth=depth)
            if inbound:
                in_start = inbound[0]
                return (out_start, out_start + hours), (in_start, in_start + hours)
        return None

    def mega_float_out_plan(self, job, *, day=None, weather=None):
        """Return the day, tide slot and blocking reason of a project's float-out, the next shift by default.

        When the fit-out berth holds a refit, the plan includes the refit's exchange slot.
        """
        day = self.day + 1 if day is None else day

        def wait(reason):
            return dict(day=day, slot=None, reason=reason)

        if not self.dry_dock_ready or not self.mega_float_out_pending(job):
            return wait(localized_text('mega.no_float_out'))
        if stopped := self.operation_stop_reason(day=day) or self._crane_deadline_reason(day):
            return wait(stopped)
        if self.project_deferred_on(job['id'], day):
            return wait(localized_text('crew_and_workshops.attendance_block.1'))
        if not self.project_engineering_staffed(job):
            return wait(localized_text('crew_and_workshops.attendance_block.2'))
        if not self.hull_clearance(job):
            return dict(day=day, slot=None, reason=self.hull_blocker(job))
        if weather is None:
            weather = self.weather if day == self.day else self._forecast_weather_on(day)[0]
        if weather in SEVERE_WEATHER:
            return wait(localized_text('storm.float_out') if weather == 'storm' else localized_text('mega.strong_wind'))
        if not self._mega_fitout_available():
            refit = self._mega_refit_at_fitout()
            if refit is None:
                return wait(localized_text('mega.fitout_busy'))
            if self.refit_survey_blocker(refit):
                return wait(localized_text('mega.exchange_survey'))
            if self.project_deferred_on(refit['id'], day):
                return wait(localized_text('crew_and_workshops.attendance_block.1'))
            if not self.project_engineering_staffed(refit) or not any(self._crew_profile(refit, day=day)[0].values()):
                return wait(localized_text('mega.exchange_staff'))
            fee = self._refit_transfer_fee(refit['type'], 'drydock')
            if self.cash < fee:
                return wait(localized_text('refit.transfer_funds').format(fee=format_number(fee)))
            if slots := self._mega_exchange_windows(job, refit, day):
                return dict(day=day, slot=slots[0], reason='', refit_id=refit['id'], refit_slot=slots[1])
            return wait(localized_text('mega.tide_wait'))
        slot = self._mega_float_slot(job, day, weather)
        if slot is None:
            return wait(localized_text('mega.tide_wait'))
        return dict(day=day, slot=slot, reason='')

    @staticmethod
    def mega_float_out_text(plan):
        """Return the float-out window of a plan as text, or its blocking reason."""
        if not plan['slot']:
            return plan['reason']
        start, end = plan['slot']
        if 'refit_slot' in plan:
            return localized_text('mega.exchange_window').format(
                day=plan['day'], start=start, end=plan['refit_slot'][1]
            )
        return localized_text('mega.float_out_window').format(day=plan['day'], start=start, end=end)

    def _run_dry_dock_float_out(self):
        if not self.dry_dock_ready:
            return
        job = next((job for job in self.jobs if self.mega_float_out_pending(job)), None)
        if job is None:
            return
        plan = self.mega_float_out_plan(job, day=self.day)
        if plan['slot'] is None:
            return
        from_bay = job['bay']
        job.update(bay=MEGA_YARD['fitout_berth'], location='dock', float_out_day=self.day)
        start, end = plan['slot']
        detail = localized_text('mega.float_out_event')
        self._event('float_out', job, zone='berths', detail=detail, from_bay=from_bay)
        self.yard_events[-1].update(start_hour=start, end_hour=end)
        self._log(localized_text('mega.float_out_log').format(name=job['name'], start=start, end=end))
        if 'refit_id' in plan:
            self._haul_refit(self._job(plan['refit_id']), from_bay, plan['refit_slot'])

    def _mega_state_consistent(self):
        state = self.mega_dry_dock
        if 'mega_dry_dock' not in self.__dict__:
            return state is None
        return (
            self.MEGA_YARD_ENABLED
            and isinstance(state, dict)
            and set(state) == {'ordered_day', 'ready_day'}
            and type(state['ordered_day']) is int
            and MEGA_YARD['day'] <= state['ordered_day'] <= self.day
            and type(state['ready_day']) is int
            and state['ready_day'] == state['ordered_day'] + MEGA_YARD['build_days']
            and self.bays > MEGA_YARD['fitout_berth']
            and self.yard_capacity_levels['dock'] >= MEGA_YARD['dock_level']
            and self.stats['delivered'] >= MEGA_YARD['deliveries']
        )

    def _mega_job_consistent(self, job):
        flags = {'mega_build', 'mega_refit'} & job.keys()
        if not flags:
            return job['location'] != 'drydock' and 'float_out_day' not in job
        if (
            len(flags) != 1
            or not self.mega_required(job['type'])
            or not self.dry_dock_ready
            or job['accepted_day'] < self.mega_dry_dock['ready_day']
        ):
            return False
        in_fitout = job['location'] == 'dock' and (job['bay'] == MEGA_YARD['fitout_berth'] or 'delivered_day' in job)
        if 'mega_refit' in flags:
            ashore = job['location'] == 'drydock' and job.get('refit_movement', {}).get('site') == 'drydock'
            return (
                job['mega_refit'] is True
                and job.get('refit') is True
                and (in_fitout or ashore)
                and job['stage'] >= 2
                and 'float_out_day' not in job
            )
        if job['mega_build'] is not True or job.get('refit'):
            return False
        if job['location'] == 'drydock':
            if job['bay'] != 0 or 'float_out_day' in job or 'delivered_day' in job or job['inspection'] != 'none':
                return False
            if job['stage'] >= 2 or job['engine_installed']:
                return self.hull_clearance(job)
            return True
        day = job.get('float_out_day')
        return (
            in_fitout
            and job['stage'] >= 1
            and type(day) is int
            and job['accepted_day'] < day <= job.get('delivered_day', self.day)
        )
