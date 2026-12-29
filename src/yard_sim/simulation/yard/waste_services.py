"""Waste services: the waste station and recycling, storage and overflow, tanker
removal and zone cleanup.
"""

import math

from yard_sim.catalogs.safety import YARD_CALENDAR_DAYS
from yard_sim.catalogs.trades import ZONE_NAMES
from yard_sim.catalogs.waste import (
    TANKER_EURO_PER_KG,
    TANKER_LEAD,
    TANKER_MOBILIZATION,
    TANKER_VOLUMES,
    WASTE_FINE_BASE,
    WASTE_FINE_INTERVAL,
    WASTE_FINE_SURCHARGE,
    WASTE_GRACE_DAYS,
    WASTE_RECYCLING_TIERS,
    WASTE_STATION_TIERS,
)
from yard_sim.presentation.labels import format_number
from yard_sim.resources import localized_text
from yard_sim.weather import SEVERE_WEATHER


class WasteServicesOperations:
    """`Game` mixin for waste storage, recycling and removal."""

    @staticmethod
    def _new_waste_station():
        return dict(
            level=1,
            recycling=0,
            station_ready_day=0,
            recycling_ready_day=0,
            storage=0.0,
            generated=0.0,
            recycled=0.0,
            collected=0.0,
            last_processed_day=0,
            overflow_since=0,
            next_fine_day=0,
            last_fine_day=0,
            fines=0,
            fine_cost=0,
        )

    @property
    def waste_station_level(self):
        """Level of the waste station, 0 when waste stations are disabled."""
        return self.waste_station['level'] if self.WASTE_STATION_ENABLED else 0

    @property
    def waste_recycling_level(self):
        """Level of the waste station's recycling line, 0 when waste stations are disabled."""
        return self.waste_station['recycling'] if self.WASTE_STATION_ENABLED else 0

    @property
    def waste_storage(self):
        """Waste held at the station, in kilograms."""
        return self.waste_station['storage'] if self.WASTE_STATION_ENABLED else 0.0

    def _waste_technology(self):
        if hasattr(self, 'waste_technology_effects'):
            return self.waste_technology_effects()
        return {'generation_reduction': 0.0, 'recycling_bonus': 0.0}

    def _waste_recovery_rate(self, level):
        if not level:
            return 0.0
        return WASTE_RECYCLING_TIERS[level]['rate'] + self._waste_technology()['recycling_bonus']

    def _waste_upgrade_offer(self, track):
        state = self.waste_station
        store = track == 'station'
        levels = WASTE_STATION_TIERS if store else WASTE_RECYCLING_TIERS
        level = state['level' if store else 'recycling'] + 1
        index = level - int(store)
        if index == len(levels):
            return None
        spec = levels[index]
        reason = ''
        if not self._check_open():
            reason = localized_text('waste.station_closed')
        elif state[f'{track}_ready_day']:
            reason = localized_text('waste.already_building').format(day=state[f'{track}_ready_day'])
        elif not store and level == 2 and state['level'] < 2:
            reason = localized_text('waste.recycling_prerequisite')
        elif deadline := self.investment_deadline_reason(self.day + spec['days']):
            reason = deadline
        elif self.cash < spec['cost']:
            reason = localized_text('waste.insufficient_cash')
        offer = dict(spec, level=level, enabled=not reason, reason=reason)
        if not store:
            offer['rate'] = self._waste_recovery_rate(level)
        return offer

    def waste_overflow_load(self):
        """Return the (water, air) pollution load from waste stored beyond the station's capacity."""
        if not self.WASTE_STATION_ENABLED:
            return 0.0, 0.0
        overflow = self.waste_storage - WASTE_STATION_TIERS[self.waste_station_level - 1]['capacity']
        if overflow <= 0:
            return 0.0, 0.0
        return min(5.0, 0.35 + overflow / 190.0), min(4.0, 0.25 + overflow / 260.0)

    def waste_station_view(self):
        """Return the waste station's state, capacity, overflow, recycling rate, pollution load and upgrade offers."""
        if not self.WASTE_STATION_ENABLED:
            return dict(
                self._new_waste_station(),
                enabled=False,
                level=0,
                capacity=0.0,
                overflow=0.0,
                daily_recycling=0.0,
                water_load=0.0,
                air_load=0.0,
                station_upgrade=None,
                recycling_upgrade=None,
            )
        state = self.waste_station
        capacity = WASTE_STATION_TIERS[state['level'] - 1]['capacity']
        water, air = self.waste_overflow_load()
        return dict(
            state,
            enabled=True,
            capacity=capacity,
            overflow=max(0.0, state['storage'] - capacity),
            daily_recycling=self._waste_recovery_rate(state['recycling']),
            water_load=water,
            air_load=air,
            station_upgrade=self._waste_upgrade_offer('station'),
            recycling_upgrade=self._waste_upgrade_offer('recycling'),
        )

    def _order_waste_upgrade(self, track):
        if not self.WASTE_STATION_ENABLED:
            return False, localized_text('waste.station_closed')
        offer = self._waste_upgrade_offer(track)
        if offer is None:
            return False, localized_text('waste.max_level')
        if not offer['enabled']:
            return False, offer['reason']
        self._money(-offer['cost'])
        ready = self.day + offer['days']
        self.waste_station = dict(self.waste_station, **{f'{track}_ready_day': ready})
        title = localized_text('waste.station') if track == 'station' else localized_text('waste.recycling')
        message = localized_text('waste.build_order').format(title=title, level=offer['level'], day=ready)
        self._log(message)
        return True, message

    def expand_waste_station(self):
        """Order the next waste station level."""
        return self._order_waste_upgrade('station')

    def upgrade_waste_recycling(self):
        """Order the next level of the waste recycling line."""
        return self._order_waste_upgrade('recycling')

    def _add_station_waste(self, amount):
        if not self.WASTE_STATION_ENABLED:
            return 0.0
        reduction = self._waste_technology()['generation_reduction']
        added = round(amount * (1.0 - reduction), 2)
        if added <= 0:
            return 0.0
        old = self.waste_station
        # Forecasts can use shallow copies, so replace the ledger on every change.
        self.waste_station = dict(
            old, storage=round(old['storage'] + added, 2), generated=round(old['generated'] + added, 2)
        )
        return added

    def remove_waste(self, amount):
        """Move actual collected mass out of storage, including any retained overflow."""
        if (
            not self.WASTE_STATION_ENABLED
            or type(amount) not in (int, float)
            or not math.isfinite(amount)
            or amount <= 0
        ):
            return 0.0
        old = self.waste_station
        removed = min(old['storage'], round(amount, 2))
        if not removed:
            return 0.0
        state = dict(old, storage=round(old['storage'] - removed, 2), collected=round(old['collected'] + removed, 2))
        self._clear_waste_overflow(state)
        self.waste_station = state
        return removed

    @staticmethod
    def _clear_waste_overflow(state):
        if state['storage'] <= WASTE_STATION_TIERS[state['level'] - 1]['capacity']:
            state['overflow_since'] = state['next_fine_day'] = 0

    def _finish_waste_site_work(self, state):
        for track, field, title in (
            ('station', 'level', localized_text('waste.station')),
            ('recycling', 'recycling', localized_text('waste.recycling')),
        ):
            ready_key = f'{track}_ready_day'
            if state[ready_key] and state[ready_key] <= self.day:
                state[ready_key] = 0
                state[field] += 1
                self._log(localized_text('waste.build_ready').format(title=title, level=state[field]))

    def _advance_waste_station(self):
        if not self.WASTE_STATION_ENABLED or self.waste_station['last_processed_day'] == self.day:
            return
        state = dict(self.waste_station, last_processed_day=self.day)
        self._finish_waste_site_work(state)
        recovered = round(min(state['storage'], self._waste_recovery_rate(state['recycling'])), 2)
        state['storage'] = round(state['storage'] - recovered, 2)
        state['recycled'] = round(state['recycled'] + recovered, 2)

        capacity = WASTE_STATION_TIERS[state['level'] - 1]['capacity']
        overflow = max(0.0, state['storage'] - capacity)
        if not overflow:
            self._clear_waste_overflow(state)
        elif not state['overflow_since']:
            state['overflow_since'] = self.day
            state['next_fine_day'] = self.day + WASTE_GRACE_DAYS
            message = localized_text('waste.overflow_warning').format(
                amount=format_number(overflow, 0), day=state['next_fine_day']
            )
            self._protection_event('warning', message, quantity=math.ceil(overflow))
        elif self.day >= state['next_fine_day']:
            fine = WASTE_FINE_BASE + min(WASTE_FINE_SURCHARGE, math.ceil(overflow * 2.5))
            self._money(-fine)
            state['fines'] += 1
            state['fine_cost'] += fine
            state['last_fine_day'] = self.day
            state['next_fine_day'] = self.day + WASTE_FINE_INTERVAL
            message = localized_text('waste.overflow_fine').format(
                amount=format_number(overflow, 0), cost=format_number(fine, 0), day=state['next_fine_day']
            )
            self._protection_event('fine', message, fine, quantity=math.ceil(overflow))
        self.waste_station = state

    def _waste_station_consistent(self):
        if not self.WASTE_STATION_ENABLED:
            return 'waste_station' not in self.__dict__
        state = self.waste_station
        if not isinstance(state, dict) or state.keys() != self._new_waste_station().keys():
            return False

        def integer(key, low, high):
            return type(state[key]) is int and low <= state[key] <= high

        if (
            not integer('level', 1, len(WASTE_STATION_TIERS))
            or not integer('recycling', 0, len(WASTE_RECYCLING_TIERS) - 1)
            or (state['recycling'] == 2 and state['level'] < 2)
        ):
            return False
        for key in ('storage', 'generated', 'recycled', 'collected'):
            value = state[key]
            if type(value) not in (int, float) or not math.isfinite(value) or not 0.0 <= value <= 10**12:
                return False
        if abs(state['generated'] - state['recycled'] - state['collected'] - state['storage']) > 0.011:
            return False
        for field, tiers, index in (
            ('station_ready_day', WASTE_STATION_TIERS, state['level']),
            ('recycling_ready_day', WASTE_RECYCLING_TIERS, state['recycling'] + 1),
        ):
            if not integer(field, 0, self.day + 7):
                return False
            if state[field] and (index >= len(tiers) or not self.day < state[field] <= self.day + tiers[index]['days']):
                return False
        if state['recycling_ready_day'] and state['recycling'] == 1 and state['level'] < 2:
            return False
        if (
            not integer('last_processed_day', 0, self.day)
            or not integer('overflow_since', 0, state['last_processed_day'])
            or not integer('last_fine_day', 0, state['last_processed_day'])
            or not integer('fines', 0, self.day)
            or not integer(
                'fine_cost', state['fines'] * WASTE_FINE_BASE, state['fines'] * (WASTE_FINE_BASE + WASTE_FINE_SURCHARGE)
            )
            or not integer('next_fine_day', 0, self.day + WASTE_FINE_INTERVAL)
        ):
            return False
        if bool(state['fines']) != bool(state['last_fine_day']):
            return False
        if not state['overflow_since']:
            return not state['next_fine_day']
        return (
            state['storage'] > WASTE_STATION_TIERS[state['level'] - 1]['capacity']
            and self.day < state['next_fine_day']
            and state['next_fine_day'] >= state['overflow_since'] + WASTE_GRACE_DAYS
        )

    def _tanker_forecast_day(self, earliest):
        """Find a navigable collection day. Actual arrival still uses the day's weather."""
        last = self.last_playable_day or earliest + YARD_CALENDAR_DAYS - 1
        return next(
            (day for day in range(earliest, last + 1) if self._forecast_weather_on(day)[0] not in SEVERE_WEATHER), None
        )

    def waste_tanker_quote(self, volume):
        """Return the cost, lead time, expected collection day and availability of a waste tanker for a volume."""
        valid = type(volume) is int and volume in TANKER_VOLUMES
        days = TANKER_LEAD[volume] if valid else 0
        cost = TANKER_MOBILIZATION + TANKER_EURO_PER_KG * volume if valid else 0
        arrival = self.day + days if valid else None
        forecast = self._tanker_forecast_day(arrival) if valid else None
        order = self.waste_tanker_order
        if not self.WASTE_TANKER_ENABLED or not self._check_open():
            reason = localized_text('tanker.closed')
        elif not valid:
            reason = localized_text('tanker.bad_volume')
        elif order and order['state'] != 'complete':
            reason = localized_text('tanker.active')
        elif self.last_playable_day is not None and forecast is None:
            reason = localized_text('tanker.after_deadline').format(day=self.last_playable_day)
        elif self.waste_storage <= 0:
            reason = localized_text('tanker.empty')
        elif self.cash < cost:
            reason = localized_text('tanker.insufficient')
        else:
            reason = ''
        return dict(
            volume=volume if valid else 0,
            days=days,
            cost=cost,
            arrival_day=arrival,
            forecast_day=forecast,
            enabled=not reason,
            reason=reason,
        )

    def waste_tanker_status(self):
        """Return a copy of the current waste tanker order, or None."""
        order = self.waste_tanker_order
        return order.copy() if order else None

    def order_waste_tanker(self, volume):
        """Order a waste tanker to collect a volume of stored waste, paying its quote."""
        quote = self.waste_tanker_quote(volume)
        if not quote['enabled']:
            return False, quote['reason']
        arrival = quote['arrival_day']
        self.waste_tanker_order = dict(
            volume=quote['volume'],
            cost=quote['cost'],
            ordered_day=self.day,
            original_day=arrival,
            arrival_day=arrival,
            completed_day=0,
            state='scheduled',
            collected=0.0,
        )
        self._money(-quote['cost'])
        expected = quote['forecast_day']
        message = (
            localized_text('tanker.ordered').format(day=expected, volume=volume)
            if expected is not None
            else localized_text('tanker.booked_waiting')
        )
        self._log(message)
        return True, message

    def _advance_waste_tanker(self):
        order = self.waste_tanker_order
        if (
            not self.WASTE_TANKER_ENABLED
            or not order
            or order['state'] == 'complete'
            or order['arrival_day'] > self.day
        ):
            return
        if self.weather in SEVERE_WEATHER:
            self.waste_tanker_order = dict(order, state='weather', arrival_day=self.day + 1)
            self._log(localized_text('tanker.weather'))
            return
        collected = self.remove_waste(order['volume'])
        self.waste_tanker_order = dict(order, state='complete', collected=collected, completed_day=self.day)
        message = localized_text('tanker.collected').format(volume=format_number(collected, 1))
        self._event('waste_tanker', resource='waste', quantity=collected, zone='channel', detail=message)
        self._log(message)

    def _waste_tanker_consistent(self):
        order = self.waste_tanker_order
        if order is None:
            return True
        fields = {'volume', 'cost', 'ordered_day', 'original_day', 'arrival_day', 'completed_day', 'state', 'collected'}
        if not self.WASTE_TANKER_ENABLED or not isinstance(order, dict) or set(order) != fields:
            return False
        size, start, initial, arrival, end = (
            order[key] for key in ('volume', 'ordered_day', 'original_day', 'arrival_day', 'completed_day')
        )
        collected, cost, state = order['collected'], order['cost'], order['state']
        if (
            any(type(val) is not int for val in (size, start, initial, arrival, end))
            or size not in TANKER_VOLUMES
            or not 1 <= start <= self.day
            or initial != start + TANKER_LEAD[size]
            or not initial <= arrival <= self.day + max(TANKER_LEAD.values())
            or type(cost) not in (int, float)
            or cost != TANKER_MOBILIZATION + TANKER_EURO_PER_KG * size
            or type(collected) not in (int, float)
            or not math.isfinite(collected)
            or not 0 <= collected <= size
        ):
            return False
        if state == 'complete':
            return arrival == end <= self.day
        if state not in ('weather', 'scheduled') or end or collected or arrival <= self.day:
            return False
        return (state == 'weather') == (arrival > initial)

    def _water_step(self, worksites=None):
        before = self.zones
        after = dict(before)
        sources = self._water_sources(worksites)
        for zone in sources:
            after[zone] += sources[zone]
        # The tide redistributes the existing pollutant load.
        route = ('workshop', 'berths', 'channel') if self.current == 'ebb' else ('channel', 'berths', 'workshop')
        baseline = dict(after)
        for origin, destination in zip(route, route[1:]):
            moved = min(baseline[origin] * 0.10, 100 - after[destination])
            after[origin] -= moved
            after[destination] += moved
        return {k: round(max(0, min(100, v)), 3) for k, v in after.items()}, sources

    def clean_zone(self, zone):
        """Clean a polluted yard zone for €700, removing up to 14 pollution points."""
        if not self._check_open() or zone not in ZONE_NAMES:
            return False, localized_text('game.clean_zone.1')
        if self.cash < 700:
            return False, localized_text('game.clean_zone.2')
        if not self.zones[zone]:
            return False, localized_text('game.clean_zone.3')
        protest_was_active = self.protest_active
        amount = min(self.zones[zone], 14)
        self._money(-700)
        self._daily_ledger()['cleanup_cost'] += 700
        self.zones[zone] = round(self.zones[zone] - amount, 3)
        if zone == 'berths':
            self.dock_pollution = [max(0, round(v - amount, 2)) for v in self.dock_pollution]
        self.pollution = round(sum(self.zones.values()) / len(self.zones), 2)
        self._event('cleanup', zone=zone, quantity=amount, detail=localized_text('game.clean_zone.event.detail.1'))
        message = f'Cleaned {ZONE_NAMES[zone]} for €700, reducing pollution by {format_number(amount, 1)} points.'
        self._log(message)
        self._update_protest(protest_was_active)
        return True, message
