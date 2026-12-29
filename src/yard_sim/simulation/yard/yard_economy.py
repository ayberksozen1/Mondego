"""Yard economy: payroll inflation and the material market."""

import copy
import math

from yard_sim.catalogs.economy import (
    _MATERIAL_MARKET_BANDS,
    _MATERIAL_SLOT,
    _MAX_PAYROLL_LOG,
    ECONOMY_YEAR_DAYS,
    INFLATION_CYCLE_YEARS,
    MATERIAL_MARKET_DAYS,
    _inflation_cycle,
    _market_regime,
)
from yard_sim.catalogs.materials import RESOURCE_INFO
from yard_sim.presentation.labels import format_number
from yard_sim.resources import localized_text


class YardEconomyOperations:
    """`Game` mixin for inflation and the material market."""

    def _market_multiplier(self, key, day):
        if not self.ECONOMY_ENABLED or day <= self.economy_since:
            return 1.0
        group, amplitude = _MATERIAL_MARKET_BANDS.get(key, ('machinery', 0.16))
        period, elapsed = divmod(day - self.economy_since, MATERIAL_MARKET_DAYS)
        ratio = elapsed / MATERIAL_MARKET_DAYS
        weight = ratio * ratio * (3 - 2 * ratio)
        left = _market_regime(self.seed, group, period) if period else 0.0
        right = _market_regime(self.seed, group, period + 1)
        return 1.0 + amplitude * (left + (right - left) * weight)

    @staticmethod
    def _economic_year(day):
        return (day - 1) // ECONOMY_YEAR_DAYS

    @staticmethod
    def _inflation_log_through(year, prefixes):
        cycles, remainder = divmod(year, INFLATION_CYCLE_YEARS)
        return cycles * prefixes[-1] + prefixes[remainder]

    def _payroll_index_on(self, day):
        if not self.ECONOMY_ENABLED:
            return 1.0
        start = self._economic_year(self.economy_since)
        current = self._economic_year(day)
        if current <= start:
            return 1.0
        _, prefixes = _inflation_cycle(self.seed)
        growth = self._inflation_log_through(current, prefixes) - self._inflation_log_through(start, prefixes)
        return math.exp(min(_MAX_PAYROLL_LOG, growth))

    @property
    def payroll_inflation_index(self):
        """Payroll inflation index for today, 1.0 before the first yearly rise."""
        return self._payroll_index_on(self.day)

    def inflated_wage(self, base_wage, day=None):
        """Return a base wage scaled by the payroll inflation index of today or a given day."""
        index = self.payroll_inflation_index if day is None else self._payroll_index_on(day)
        return round(base_wage * index, 2)

    def payroll_inflation_view(self):
        """Return the payroll inflation index, campaign year and the last and next yearly rates."""
        year = self._economic_year(self.day)
        if not self.ECONOMY_ENABLED:
            return dict(index=1.0, year=year + 1, last_rate=None, next_rate=0.0, next_day=None)
        rates, _ = _inflation_cycle(self.seed)
        last = rates[(year - 1) % INFLATION_CYCLE_YEARS] if year > self._economic_year(self.economy_since) else None
        return dict(
            index=self.payroll_inflation_index,
            year=year + 1,
            last_rate=last,
            next_rate=rates[year % INFLATION_CYCLE_YEARS],
            next_day=(year + 1) * ECONOMY_YEAR_DAYS + 1,
        )

    def _log_wage_index(self):
        if self.ECONOMY_ENABLED and self.day % ECONOMY_YEAR_DAYS == 1:
            view = self.payroll_inflation_view()
            if view['last_rate'] is not None:
                self._log(
                    localized_text('economy.payroll_log').format(
                        rate=format_number(100 * view['last_rate'], 2), index=format_number(100 * view['index'], 2)
                    )
                )

    def _forecast_job_wages(self, job, days, *, first_day=None):
        first = self.day + 1 if first_day is None else first_day
        last = first + days - 1
        total = 0.0
        booked_day = self.day + 1
        booked_shift = self._shift_on(booked_day)
        if first <= booked_day <= last and booked_shift != self.shift:
            # Only this date departs from the regular payroll used for each year below.
            booked = copy.copy(self)
            booked.shift = booked_shift
            total = booked.job_wages(job, day=booked_day) - self.job_wages(job, day=booked_day)
        while first <= last:
            end = last
            if self.ECONOMY_ENABLED:
                end = min(last, (self._economic_year(first) + 1) * ECONOMY_YEAR_DAYS)
            total += (end - first + 1) * self.job_wages(job, day=first)
            first = end + 1
        return round(total, 2)

    def material_market_view(self, key, quantity):
        """Compare equal lots with today's suppliers, volumes and discounts."""
        today = self.supplier_quote(key, quantity)
        start = self.economy_since if self.ECONOMY_ENABLED else 1
        previous_day = max(start, self.day - 7)
        previous = self.supplier_quote(key, quantity, day=previous_day)
        forecast = self.supplier_quote(key, quantity, day=self.day + 7)
        change = (today['unit_price'] / previous['unit_price'] - 1) if previous['unit_price'] else 0.0
        return dict(today=today, previous=previous, forecast=forecast, change=change, previous_day=previous_day)

    def _base_material_price(self, key):
        return self._base_material_price_on(key, self.day)

    def _base_material_price_on(self, key, day):
        if key not in RESOURCE_INFO:
            raise ValueError(localized_text('game.base_material_price.1'))
        fluctuation = 1 + 0.06 * math.sin((day + _MATERIAL_SLOT[key] * 4) / 5)
        supplier = 1 - 0.05 * self.upgrades['procurement']
        storage = 1 - 0.04 * self.buildings['inventory']
        market = self._market_multiplier(key, day)
        return round(RESOURCE_INFO[key]['base_price'] * fluctuation * supplier * storage * market, 2)
