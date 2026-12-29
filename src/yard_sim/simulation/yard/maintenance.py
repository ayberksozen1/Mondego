"""Equipment condition: maintenance scores, their effect on workshops and the site,
crane breakdowns, spares and repairs.
"""

from yard_sim.catalogs.materials import CRANE_SPARE
from yard_sim.catalogs.safety import EQUIPMENT_WARNING_THRESHOLD, FACILITY_MAINTENANCE
from yard_sim.catalogs.scheduling import CRANE_REPAIR_HOURS
from yard_sim.catalogs.sustainability import WATER_BASE_M3
from yard_sim.resources import localized_text
from yard_sim.simulation.yard.maintenance_service import MaintenanceServiceOperations


class MaintenanceOperations(MaintenanceServiceOperations):
    """`Game` mixin for equipment condition and crane repairs."""

    def _work_shift_wear(self, count, crane_hours, *, industrial_stop=False, incident=False, workshop_log=None):
        effort = count / max(self.workers, 1)
        fatigue_change = (
            {'economy': -5.0, 'normal': -1.5, 'intensive': 7.0}[self.shift] if count and not industrial_stop else -6.0
        )
        if count and not industrial_stop and not incident:
            fatigue_change -= self.health_staff_effects()['fatigue_relief']
        self.fatigue = round(max(0, min(100, self.fatigue + fatigue_change * (effort if count else 1))), 2)
        if self.TRACK_FACILITY_MAINTENANCE:
            shop = self.facility_maintenance['workshop']
            if industrial_stop or incident:
                in_use = 0.0
            elif workshop_log is not None:
                in_use = (
                    sum(row['end_hour'] - row['start_hour'] for row in workshop_log if not row['reason'])
                    / self.crane_shift_hours()
                )
            else:
                in_use = sum(map(len, self.shop_usage.values()))
            wear_factor = 1.0 - self.research_effect('preventive_maintenance')
            shop_wear = in_use * (1.25 if self.shift == 'intensive' else 0.85) * wear_factor
            shop['condition'] = round(max(0.0, shop['condition'] - shop_wear - 4 * incident), 2)
            utilities = self.utility_day if self.utility_day['day'] == self.day else self.utility_projection()
            self._apply_site_shift_wear(utilities)
            wear = 0.14 * sum(crane_hours.values()) * wear_factor
        else:
            wear = 0 if industrial_stop else effort * (2.8 if self.shift == 'intensive' else 1.3)
            wear += 0.14 * sum(crane_hours.values()) + 4 * incident
        self.maintenance = round(max(0, self.maintenance - wear), 2)
        self.maintenance_delay_days = (
            self.maintenance_delay_days + 1 if self.maintenance < EQUIPMENT_WARNING_THRESHOLD else 0
        )

    def _apply_site_shift_wear(self, utilities):
        site = self.facility_maintenance['site']
        wear = 0.20 + 0.12 * utilities['demand_kwh'] / 120.0 + 0.06 * utilities['water_m3'] / WATER_BASE_M3
        wear = wear * (1.0 - self.research_effect('preventive_maintenance')) + self.harbour_wave_exposure()
        site['condition'] = round(max(0.0, site['condition'] - wear), 2)

    @property
    def maintenance_score(self):
        """Equipment maintenance level, or the worst facility condition when facilities are tracked."""
        if not self.TRACK_FACILITY_MAINTENANCE:
            return self.maintenance
        return min(self.maintenance, *(state['condition'] for state in self.facility_maintenance.values()))

    def workshop_condition_factor(self):
        """Return the production factor of the workshop's condition, 1.0 when in good repair."""
        if not self.TRACK_FACILITY_MAINTENANCE:
            return 1.0
        condition = self.facility_maintenance['workshop']['condition']
        return 1.0 - 0.004 * max(0.0, FACILITY_MAINTENANCE['workshop']['threshold'] - condition)

    def site_condition_factor(self):
        """Return the utility cost factor of the site's condition, 1.0 when in good repair."""
        if not self.TRACK_FACILITY_MAINTENANCE:
            return 1.0
        condition = self.facility_maintenance['site']['condition']
        return 1.0 + 0.0035 * max(0.0, FACILITY_MAINTENANCE['site']['threshold'] - condition)

    def crane_available_hours(self, day):
        """Return the crane hours available on a day across all cranes."""
        return sum(self.crane_lane_hours(day, lane) for lane in range(1, self.crane_count + 1))

    def buy_crane_spare(self, supplier='reliable'):
        """Use the normal warehouse, freight and warranty path for a replacement kit."""
        return self.buy_material(CRANE_SPARE, 1, supplier=supplier)

    def _pending_crane_faults(self):
        if not self.CRANE_REPAIRS_ENABLED:
            return []
        return sorted(
            (
                (int(lane), state)
                for lane, state in getattr(self, 'crane_repairs', {}).items()
                if not state['repaired_day'] and int(lane) <= self.crane_count
            ),
            key=lambda item: (item[1]['failed_day'], item[0]),
        )

    def _estimated_crane_repairs(self):
        """Allocate known stock and arrivals once in oldest-fault order."""
        pending = self._pending_crane_faults()
        if not pending or not self._check_open() or self.strike:
            return {}
        earliest = max(self.day + 1, self.fire['repair_until'])
        dates = [earliest] * min(len(pending), self.inventory[CRANE_SPARE])
        shipments = sorted(
            (item for item in self.shipments if item['key'] == CRANE_SPARE),
            key=lambda item: (item['arrival'], item['id']),
        )
        for item in shipments:
            dates.extend([max(earliest, item['arrival'])] * min(len(pending) - len(dates), item['quantity']))
            if len(dates) == len(pending):
                break
        return {lane: date for (lane, _), date in zip(pending, dates)}

    def crane_repair_outlook(self):
        """Report failed cranes and whether known kits cover them, so a stalled lift names its fix."""
        pending = self._pending_crane_faults()
        if not pending:
            return None
        kits = self.inventory[CRANE_SPARE] + sum(
            item['quantity'] for item in self.shipments if item['key'] == CRANE_SPARE
        )
        estimates = self._estimated_crane_repairs()
        return dict(
            cranes=[lane for lane, _ in pending],
            kits_needed=max(0, len(pending) - kits),
            repair_day=min(estimates.values()) if estimates else None,
        )

    def crane_repair_forecast(self, day, crane):
        """Show only known repair and supply information, including same-shift time lost."""
        state = getattr(self, 'crane_repairs', {}).get(str(crane)) if self.CRANE_REPAIRS_ENABLED else None
        if state is None or day < state['failed_day']:
            return dict(status='available', repair_day=None, hold_hours=0)
        fixed = state['repaired_day']
        if fixed:
            if day >= fixed:
                return dict(status='repaired', repair_day=fixed, hold_hours=CRANE_REPAIR_HOURS if day == fixed else 0)
            return dict(status='waiting', repair_day=fixed, hold_hours=self.crane_shift_hours(day))
        estimate = self._estimated_crane_repairs().get(crane)
        if estimate and day >= estimate:
            return dict(status='expected', repair_day=estimate, hold_hours=CRANE_REPAIR_HOURS if day == estimate else 0)
        return dict(status='waiting', repair_day=estimate, hold_hours=self.crane_shift_hours(day))

    def _repair_faulted_cranes(self):
        if not self.CRANE_REPAIRS_ENABLED or not self._check_open() or self.operation_stop_reason():
            return
        pending = self._pending_crane_faults()
        if not pending or not self.inventory[CRANE_SPARE]:
            return
        # A shallow forecast may share the initial mapping, so every update is copy-on-write.
        repairs = self.crane_repairs.copy()
        for crane, state in pending[: self.inventory[CRANE_SPARE]]:
            self._withdraw_stock(CRANE_SPARE, 1)
            repairs[str(crane)] = dict(state, repaired_day=self.day)
            detail = localized_text('repair.complete').format(crane=crane, hours=CRANE_REPAIR_HOURS)
            self._event('crane_repair', resource=CRANE_SPARE, quantity=CRANE_REPAIR_HOURS, zone='berths', detail=detail)
            self._log(detail)
        self.crane_repairs = repairs

    def _register_crane_faults(self, cranes):
        available = sum(self.crane_lane_hours(self.day, lane) for lane in cranes)
        repairs = getattr(self, 'crane_repairs', {}).copy()
        for crane in cranes:
            repairs[str(crane)] = dict(failed_day=self.day, repaired_day=0)
        self.crane_repairs = repairs
        self._repair_faulted_cranes()
        repaired = sum(bool(self.crane_repairs[str(crane)]['repaired_day']) for crane in cranes)
        detail = localized_text('repair.failure').format(
            cranes=', '.join(map(str, cranes)), repaired=repaired, waiting=len(cranes) - repaired
        )
        lost = available - sum(self.crane_lane_hours(self.day, lane) for lane in cranes)
        self._event('crane_breakdown', quantity=lost, zone='berths', detail=detail)
        self.yard_events[-1]['cranes'] = list(cranes)
        self._log(detail)

    def _crane_repairs_consistent(self):
        repairs = getattr(self, 'crane_repairs', {})
        if not isinstance(repairs, dict) or set(repairs) - {str(lane) for lane in range(1, self.crane_count + 1)}:
            return False
        for state in repairs.values():
            if not isinstance(state, dict) or set(state) != {'failed_day', 'repaired_day'}:
                return False
            failed, repaired = state['failed_day'], state['repaired_day']
            if not (
                type(failed) is type(repaired) is int
                and 2 <= failed <= self.day
                and (repaired == 0 or failed <= repaired <= self.day)
            ):
                return False
        return True

    def crane_breakdown_risk(self):
        """Return the crane breakdown risk of a shift as a percentage."""
        gap = EQUIPMENT_WARNING_THRESHOLD - self.maintenance
        if gap <= 0:
            return 0.0
        risk = min(48.0, 0.60 * gap + 2.0 * min(7, self.maintenance_delay_days))
        return round(risk * (1.0 - self.research_effect('condition_monitoring')), 2)

    def _crane_breakdown(self, candidates, forcing):
        risk = self.crane_breakdown_risk()
        if not risk or not any(item['start_hour'] is not None for item in candidates):
            return ()
        if self._event_draw(forcing, 'breakdown_draw') * 100 >= risk:
            return ()
        if self.CRANE_REPAIRS_ENABLED:
            repairs = getattr(self, 'crane_repairs', {})
            if repairs.get('1', {}).get('repaired_day') == self.day:
                return ()
            self._register_crane_faults((1,))
            return (1,)
        detail = localized_text('game.crane_breakdown.detail.1')
        self._event('crane_breakdown', quantity=self.crane_available_hours(self.day), zone='berths', detail=detail)
        self.yard_events[-1]['cranes'] = [1]
        self._log(detail)
        return (1,)
