"""Work schedules and the opening sequence shared by live and projected shifts."""

from yard_sim.catalogs.policies import SHIFTS


class ShiftOpeningOperations:
    """`Game` mixin for work schedules and the opening of a shift."""

    def _shift_on(self, day):
        if day == self.day + 1:
            return getattr(self, 'scheduled_shift', self.shift)
        return self.shift

    def _take_scheduled_shift(self, default=None):
        """Consume the one-day booking on this yard or forecast copy."""
        return self.__dict__.pop('scheduled_shift', default)

    def _set_regular_shift(self, key):
        self.shift = key
        return self._take_scheduled_shift()

    def _schedule_combined_shift(self, key):
        if key == self.shift:
            self._take_scheduled_shift()
        else:
            self.scheduled_shift = key

    def _begin_work_shift(self, *, predictive=False):
        regular_shift = self.shift
        self.shift = self._take_scheduled_shift(regular_shift)
        self.day += 1
        self._log_wage_index()
        self._advance_facility_orders(announce=not predictive)
        return regular_shift

    def _prepare_forecast_day(self, plan, day):
        """Set the known date, scheduled shift, facilities and weather on a forecast copy."""
        plan.day, plan.shift = day, self._shift_on(day)
        plan._advance_facility_orders()
        plan._set_shift_weather(predictive=True)

    def _advance_shift_receipts(self, *, shift_notes=None, predictive=False):
        if self.supply_agreements:
            self._advance_supply_agreements(predictive=predictive)
        self._advance_deliveries(shift_notes=shift_notes, predictive=predictive)
        self._advance_paint_orders(predictive=predictive)

    def _open_work_shift(self, forcing, *, shift_notes=None, predictive=False):
        """Apply opening activities in the same order before either crew dispatch."""
        self._attendance_day(predictive=predictive)
        self.air_day = self._new_air_day()
        self._settle_opening_cash()
        rng = self._rng()
        self._set_shift_weather(predictive=predictive, weather_factor=forcing.get('weather_factor'))
        self._advance_breakwater()
        self._advance_waste_tanker()
        self._advance_shift_receipts(shift_notes=shift_notes, predictive=predictive)
        theft_draw = self._event_draw(forcing, 'theft_draw')
        self._theft_day(theft_draw)
        self._cyber_incident_day(forcing)
        self._advance_planned_maintenance()
        return rng, self._advance_industrial_events(forcing)

    def _forecast_shift_opening(self, *, dispatch_crew=False):
        """Play the known opening on a copy with scheduled freight and no new disruptions."""
        plan = self._copy_shift_workload(collect_invoices=True)
        plan.PROJECTING_DELIVERY = True
        plan._begin_work_shift(predictive=True)
        forcing = dict.fromkeys(('fire_draw', 'strike_draw', 'theft_draw'), 0.999999)
        _, industrial_stop = plan._open_work_shift(forcing, predictive=True)
        if dispatch_crew and not industrial_stop:
            plan._dispatch_shift_crew(log=False)
        return plan, industrial_stop

    def _restore_regular_shift(self, regular_shift):
        if self.shift != regular_shift:
            completed_shift = SHIFTS[self.shift]['label']
            self.shift = regular_shift
            self._log(f'{completed_shift} shift completed. The regular schedule resumes.')
