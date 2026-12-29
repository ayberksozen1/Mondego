"""Preventive maintenance: service bookings, their payments and the work hours
they take from a shift.
"""

import copy

from yard_sim.catalogs.safety import (
    EQUIPMENT_SERVICE_COST,
    EQUIPMENT_SERVICE_RESTORE,
    EQUIPMENT_WARNING_THRESHOLD,
    FACILITY_MAINTENANCE,
    MAINTENANCE_PLAN_DAYS,
    PLANNED_MAINTENANCE_HOURS,
    WORKSHOP_SERVICE_HOURS,
)
from yard_sim.catalogs.scheduling import CRANE_SHIFT_START
from yard_sim.catalogs.waste import WASTE_MAINTENANCE_KG
from yard_sim.presentation.labels import format_euros, format_number
from yard_sim.resources import localized_text


class MaintenanceServiceOperations:
    """`Game` mixin for preventive maintenance bookings."""

    @staticmethod
    def _new_facility_maintenance(condition=85.0):
        return {
            group: dict(condition=float(condition), service_day=0, planned_service_day=0, plan=None)
            for group in FACILITY_MAINTENANCE
        }

    def workshop_hold_hours(self, day):
        """Return the workshop hours lost to its planned service on a day."""
        state = self.facility_maintenance['workshop']
        if self.TRACK_FACILITY_MAINTENANCE and state['planned_service_day'] == day:
            return WORKSHOP_SERVICE_HOURS
        return 0

    def maintenance_group_view(self, group):
        """Return the condition, service plan, cost and availability of a maintenance group: the crane or a facility."""
        if group == 'crane':
            condition, service_day = self.maintenance, self.service_day
            plan, cost, threshold = self.maintenance_plan, EQUIPMENT_SERVICE_COST, EQUIPMENT_WARNING_THRESHOLD
        elif isinstance(group, str) and group in FACILITY_MAINTENANCE:
            state, spec = self.facility_maintenance[group], FACILITY_MAINTENANCE[group]
            condition, service_day, plan = state['condition'], state['service_day'], state['plan']
            cost, threshold = spec['cost'], spec['threshold']
        else:
            raise ValueError(localized_text('maintenance.invalid_group'))
        return dict(
            group=group,
            condition=condition,
            service_day=service_day,
            plan=plan.copy() if plan else None,
            cost=cost,
            threshold=threshold,
            day=self.day + 1,
            can_service=(self._check_open() and condition < 100 and service_day != self.day and self.cash >= cost),
        )

    def maintenance_group_candidates(self, *, margin=0):
        """Return the unplanned maintenance groups that are damaged or near their threshold, the most urgent first."""
        if not self._check_open():
            return []
        rows = (self.maintenance_group_view(group) for group in ('crane', *FACILITY_MAINTENANCE))
        damage = self.waterspout_damage
        return sorted(
            (
                row
                for row in rows
                if not row['plan'] and (row['group'] in damage or row['condition'] <= row['threshold'] + margin)
            ),
            key=lambda row: (row['group'] not in damage, row['condition']),
        )

    def plan_maintenance_group(self, group, day):
        """Plan the service of a maintenance group for a day."""
        if group == 'crane':
            return self.plan_maintenance(day)
        if not isinstance(group, str) or group not in FACILITY_MAINTENANCE:
            return False, localized_text('maintenance.invalid_group')
        if not self._check_open():
            return False, self.operation_stop_reason() or localized_text('maintenance.closed')
        if reason := self._maintenance_booking_reason(day):
            return False, reason
        state = self.facility_maintenance[group]
        if state['plan'] and state['plan']['day'] == day:
            return False, localized_text('game.plan_maintenance.3')
        state['plan'] = dict(day=day, reason='')
        message = localized_text('maintenance.planned').format(label=FACILITY_MAINTENANCE[group]['label'], day=day)
        self._log(message)
        return True, message

    def cancel_maintenance_group(self, group):
        """Cancel the planned service of a maintenance group."""
        if self.session_finished:
            return False, localized_text('mode.finished')
        if group == 'crane':
            return self.cancel_maintenance()
        if not isinstance(group, str) or group not in FACILITY_MAINTENANCE:
            return False, localized_text('maintenance.invalid_group')
        state = self.facility_maintenance[group]
        if not state['plan']:
            return False, localized_text('game.cancel_maintenance.2')
        state['plan'] = None
        message = localized_text('maintenance.canceled').format(label=FACILITY_MAINTENANCE[group]['label'])
        self._log(message)
        return True, message

    def service_maintenance_group(self, group):
        """Service a maintenance group today, paying its cost."""
        if group == 'crane':
            return self.service_equipment()
        if not isinstance(group, str) or group not in FACILITY_MAINTENANCE:
            return False, localized_text('maintenance.invalid_group')
        if not self._check_open():
            return False, self.operation_stop_reason() or localized_text('maintenance.closed')
        state, spec = self.facility_maintenance[group], FACILITY_MAINTENANCE[group]
        if state['service_day'] == self.day:
            return False, localized_text('game.service_equipment.3')
        if state['condition'] >= 100:
            return False, localized_text('game.service_equipment.4')
        if self.cash < spec['cost']:
            return False, localized_text('game.service_equipment.2')
        return True, self._perform_facility_service(group, planned=False)

    def _perform_facility_service(self, group, *, planned):
        state, spec = self.facility_maintenance[group], FACILITY_MAINTENANCE[group]
        self._money(-spec['cost'])
        self._add_station_waste(WASTE_MAINTENANCE_KG[group])
        before = state['condition']
        state.update(condition=min(100.0, before + spec['restore']), service_day=self.day, plan=None)
        self._restore_waterspout_damage(group, state['condition'] - before)
        if planned:
            state['planned_service_day'] = self.day
        detail = localized_text('maintenance.completed').format(
            label=spec['label'], cost=format_number(spec['cost']), condition=format_number(state['condition'])
        )
        self._event('maintenance', resource=group, detail=detail)
        self._log(detail)
        return detail

    def _facility_service_records(self):
        """Visit workshop and site in service priority order, independent of save key order."""
        for group, spec in FACILITY_MAINTENANCE.items():
            yield group, spec, self.facility_maintenance[group]

    def _advance_facility_maintenance(self, *, results=None):
        if not self.TRACK_FACILITY_MAINTENANCE:
            return
        for group, spec, state in self._facility_service_records():
            reserved = state['plan']
            if not reserved or reserved['day'] != self.day:
                continue
            reason = self._scheduled_service_blocker(state['condition'], state['service_day'], spec['cost'])
            if reason == 'unneeded':
                state['plan'] = None
                detail = localized_text('maintenance.unneeded').format(label=spec['label'])
            elif reason:
                state['plan'] = self._deferred_service_plan(reason)
                note = (
                    localized_text(f'maintenance.defer_{reason}')
                    if state['plan']
                    else localized_text(f'maintenance.expired_{reason}')
                )
                detail = note.format(label=spec['label'])
            else:
                self._perform_facility_service(group, planned=True)
                if results is not None:
                    results[group] = 'complete'
                continue
            if results is not None:
                results[group] = reason
            self._log(detail)

    def _facility_maintenance_consistent(self):
        if not isinstance(self.facility_maintenance, dict) or set(self.facility_maintenance) != set(
            FACILITY_MAINTENANCE
        ):
            return False
        for state in self.facility_maintenance.values():
            if not isinstance(state, dict) or set(state) != {'condition', 'service_day', 'planned_service_day', 'plan'}:
                return False
            condition, service, last_plan = state['condition'], state['service_day'], state['planned_service_day']
            if type(condition) not in (int, float) or not 0 <= condition <= 100:
                return False
            if type(service) is not int or type(last_plan) is not int or not 0 <= last_plan <= service <= self.day:
                return False
            plan = state['plan']
            if plan is not None and (
                not isinstance(plan, dict)
                or set(plan) != {'day', 'reason'}
                or type(plan['day']) is not int
                or not self.day < plan['day'] <= self.day + MAINTENANCE_PLAN_DAYS
                or plan['reason'] not in ('', 'funds', 'closure')
            ):
                return False
        return True

    def service_equipment(self):
        """Service the crane today, paying its cost and replacing any planned service."""
        if not self._check_open():
            return False, localized_text('game.service_equipment.1')
        if self.cash < EQUIPMENT_SERVICE_COST:
            return False, localized_text('game.service_equipment.2')
        if self.service_day == self.day:
            return False, localized_text('game.service_equipment.3')
        if self.maintenance >= 100:
            return False, localized_text('game.service_equipment.4')
        replaced = self.maintenance_plan is not None
        self.maintenance_plan = None
        detail = self._perform_maintenance(planned=False)
        if replaced:
            detail += localized_text('game.service_equipment.5')
        return True, detail

    def plan_maintenance(self, day):
        """Plan the crane's service for a day, paid on the service day."""
        if not self._check_open():
            return False, localized_text('game.plan_maintenance.1')
        if reason := self._maintenance_booking_reason(day):
            return False, reason
        if self.maintenance_plan and self.maintenance_plan['day'] == day:
            return False, localized_text('game.plan_maintenance.3')
        self.maintenance_plan = dict(day=day, reason='')
        message = f'Maintenance scheduled for day {day}. Payment is due on the service day.'
        self._log(message)
        return True, message

    def _maintenance_booking_reason(self, day):
        if type(day) is not int or not self.day < day <= self.day + MAINTENANCE_PLAN_DAYS:
            return localized_text('game.plan_maintenance.2')
        if not self.arrival_within_session(day):
            return localized_text('maintenance.after_deadline')
        return ''

    def cancel_maintenance(self):
        """Cancel the crane's planned service."""
        if self.session_finished:
            return False, localized_text('mode.finished')
        if not self.maintenance_plan:
            return False, localized_text('game.cancel_maintenance.2')
        self.maintenance_plan = None
        message = localized_text('game.cancel_maintenance.message.1')
        self._log(message)
        return True, message

    def planned_maintenance_hours(self, day):
        """Return the crane hours set aside for planned service on a day."""
        planned = self.maintenance_plan and self.maintenance_plan['day'] == day
        completed = day > 0 and day == self.planned_maintenance_day
        return PLANNED_MAINTENANCE_HOURS if planned or completed else 0

    def crane_maintenance_hold(self, day):
        """Return the crane hours lost to planned service on a day."""
        if day == self.day + 1:
            return self.next_shift_maintenance_hours()
        return self.planned_maintenance_hours(day)

    def _perform_maintenance(self, *, planned):
        self._money(-EQUIPMENT_SERVICE_COST)
        self._add_station_waste(22.0)
        self.maintenance = min(100.0, self.maintenance + EQUIPMENT_SERVICE_RESTORE)
        self.service_day = self.day
        self.maintenance_delay_days = 0
        quantity = PLANNED_MAINTENANCE_HOURS if planned else 0
        detail = (
            f'{"Scheduled maintenance" if planned else "Maintenance"} complete · '
            f'{format_euros(EQUIPMENT_SERVICE_COST)} · Equipment {format_number(self.maintenance, 0)}/100 · '
            f'Safety {format_number(self.safety_score, 0)}/100.'
        )
        self._event('maintenance', resource='planned' if planned else 'immediate', quantity=quantity, detail=detail)
        if planned:
            self.planned_maintenance_day = self.day
            self.yard_events[-1].update(start_hour=CRANE_SHIFT_START, end_hour=CRANE_SHIFT_START + quantity)
        self._log(detail)
        return detail

    def _scheduled_service_blocker(self, condition, service_day, cost):
        if condition >= 100.0 or service_day == self.day:
            return 'unneeded'
        if self.operation_stop_reason():
            return 'closure'
        if self.cash < cost:
            return 'funds'
        return ''

    def _planned_maintenance_blocker(self):
        return self._scheduled_service_blocker(self.maintenance, self.service_day, EQUIPMENT_SERVICE_COST)

    def _deferred_service_plan(self, reason):
        day = self.day + 1
        if self.arrival_within_session(day):
            return dict(day=day, reason=reason)
        return None

    def next_shift_maintenance_hours(self):
        """Return the crane hours the planned service takes in the next shift, or 0 if it cannot go ahead."""
        day = self.day + 1
        if not self.planned_maintenance_hours(day):
            return 0
        plan = copy.copy(self)
        plan.day = day
        plan.cash = self._cash_after_scheduled_inflows(day)
        return 0 if plan._planned_maintenance_blocker() else PLANNED_MAINTENANCE_HOURS

    def _advance_planned_maintenance(self, *, facility_results=None):
        crane_delay = self._advance_crane_maintenance()
        self._advance_facility_maintenance(results=facility_results)
        return crane_delay

    def _advance_crane_maintenance(self):
        plan = self.maintenance_plan
        if plan is None or plan['day'] != self.day:
            return ''
        reason = self._planned_maintenance_blocker()
        if reason == 'unneeded':
            self.maintenance_plan = None
            detail = localized_text('game.advance_planned_maintenance.detail.1')
            self._event('maintenance_deferred', resource='unneeded', detail=detail)
        elif reason:
            self.maintenance_plan = self._deferred_service_plan(reason)
            if self.maintenance_plan:
                day = self.maintenance_plan['day']
                detail = (
                    f'Insufficient cash. Scheduled maintenance was postponed to day {day}.'
                    if reason == 'funds'
                    else f'Operations stopped. Scheduled maintenance was postponed to day {day}.'
                )
            else:
                detail = localized_text(f'maintenance.expired_{reason}').format(
                    label=localized_text('maintenance.crane')
                )
            self._event('maintenance_deferred', resource=reason, detail=detail)
        else:
            self.maintenance_plan = None
            self._perform_maintenance(planned=True)
            return ''
        self._log(detail)
        return reason
