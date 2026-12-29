"""Sea conditions: seasonal weather, marine conditions for trials, waterspouts,
forecasts and the breakwater.
"""

import math

from yard_sim.catalogs.safety import BREAKWATER_LEVELS, WATERSPOUT_DAMAGE, WATERSPOUT_STORM_CHANCE
from yard_sim.presentation.labels import display_weather, format_number
from yard_sim.presentation.weather import SEA_STATE_LABELS, SEA_TRIAL_WEATHER_TEXT, _season_and_date
from yard_sim.resources import localized_text
from yard_sim.weather import (
    OPENING_WEATHER,
    SEVERE_WEATHER,
    WEATHER_FACTORS,
    WEATHER_STARTER_DAYS,
    crane_weather_hold,
    daily_climate,
    daily_weather,
    forecast_from_weather,
    marine_wave_sample,
    sea_trial_hold,
    season_date,
    sheltered_sea,
    wave_wear,
)
from yard_sim.weather import (
    combined_sea as _combined_sea,
)
from yard_sim.weather import (
    sea_state as _sea_state,
)

_EARLIEST_BREAKWATER_DAY = 1 + BREAKWATER_LEVELS[1]['days']


class SeaConditionsOperations:
    """`Game` mixin for weather, sea conditions and the breakwater."""

    def seasonal_weather(self, day=None):
        """Return the season, its label, the year, the day of the year and when the season ends, today by default."""
        day = self.day if day is None else day
        key, label, year, date, until = _season_and_date(day)
        return dict(key=key, label=label, year=year, day_of_year=date, until=until)

    def crane_weather_hold(self, weather, *, launch):
        """The weather that holds a crane lift, or an empty string: a storm, and strong wind for a launch."""
        return crane_weather_hold(weather, launch=launch)

    def _weather_on(self, day):
        return daily_weather(self.seed, day, seasonal_weather=self.SEASONAL_WEATHER_ENABLED, storms=self.STORMS_ENABLED)

    def _forecast_weather_on(self, day):
        return forecast_from_weather(self.seed, day, *self._weather_on(day))

    def _set_shift_weather(self, *, predictive=False, weather_factor=None):
        """Apply the forecast or recorded weather and tidal current for this yard's day."""
        if weather_factor is None:
            weather_on = self._forecast_weather_on if predictive else self._weather_on
            self.weather, self.weather_factor = weather_on(self.day)
        else:
            self.weather = next(name for name, factor in WEATHER_FACTORS.items() if factor == weather_factor)
            self.weather_factor = weather_factor
        self.current = self._opening_tidal_current()

    def _opening_tidal_current(self):
        if self.TIDE_SCHEDULING_ENABLED:
            return 'flood' if self.tide_status()['rising'] else 'ebb'
        return 'ebb' if ((self.day - 1) // 3) % 2 == 0 else 'flood'

    def _marine_air_state(self, day, forecast):
        if forecast:
            return self._forecast_weather_on(day)[0]
        if day == self.day:
            return self.weather
        if day == 1:
            return OPENING_WEATHER
        return self._weather_on(day)[0]

    def climate_on(self, day=None, *, forecast=False):
        """Return the sky and concurrent conditions for the recorded or forecast shift."""
        day = self.day if day is None else day
        weather = self._marine_air_state(day, forecast)
        return daily_climate(
            self.seed,
            day,
            seasonal_weather=self.SEASONAL_WEATHER_ENABLED,
            storms=self.STORMS_ENABLED,
            observed_weather=weather,
        )

    def _wave_sample(self, day, weather):
        gust = None
        if self.SEASONAL_WEATHER_ENABLED and day > WEATHER_STARTER_DAYS:
            gust = daily_climate(
                self.seed, day, seasonal_weather=True, storms=self.STORMS_ENABLED, observed_weather=weather
            ).gust_kmh
        return marine_wave_sample(
            self.seed, day, weather, season_date(day)[0], self.SEASONAL_WEATHER_ENABLED, gust_kmh=gust
        )

    def _marine_protection(self, day):
        state = self.harbour_breakwater
        if not state or not self.BREAKWATERS_ENABLED:
            return 0.0
        # A record without a first commissioning date had its first level ready on the earliest possible day.
        if day < state.get('first_ready_day', _EARLIEST_BREAKWATER_DAY):
            return 0.0
        level = state['target'] - int(day < state['ready_day'])
        return BREAKWATER_LEVELS.get(level, {}).get('protection', 0.0)

    def _wave_wear(self, weather, swell_height, protection):
        return wave_wear(
            weather,
            swell_height,
            protection,
            breakwaters=self.BREAKWATERS_ENABLED,
            seasonal_weather=self.SEASONAL_WEATHER_ENABLED,
        )

    def _sea_trial_hold(self, weather, offshore_hs, job=None):  # noqa: ARG002 - experiments read the job
        """Why the weather holds a sea trial; the game's limits are the same for every vessel, so `job` is unused."""
        return sea_trial_hold(weather, offshore_hs, seasonal_weather=self.SEASONAL_WEATHER_ENABLED)

    def sea_trial_weather_block(self, day=None, *, forecast=False, job=None):
        """Return why the weather holds a sea trial ('storm', 'wind', 'visibility' or 'swell'), or an empty string.

        With `forecast`, the day's forecast weather is used instead of the recorded weather; `job` is the
        vessel on trial, for limits that depend on the vessel.
        """
        day = self.day if day is None else day
        weather = self._marine_air_state(day, forecast)
        if not self.SEASONAL_WEATHER_ENABLED or weather in SEVERE_WEATHER or weather == 'fog':
            return self._sea_trial_hold(weather, 0.0, job)
        _, _, wind_height, _, _, swell_height, _ = self._wave_sample(day, weather)
        return self._sea_trial_hold(weather, round(math.hypot(wind_height, swell_height), 2), job)

    def marine_conditions(self, day=None, *, forecast=False):
        "Report wind and significant wave heights offshore and in the protected harbor."
        day = self.day if day is None else day
        season, season_label, *_ = _season_and_date(day)
        weather = self._marine_air_state(day, forecast)
        (wind_speed, wind_from, wind_height, wind_period, swell_from, swell_height, swell_period) = self._wave_sample(
            day, weather
        )
        offshore, offshore_period = _combined_sea(wind_height, wind_period, swell_height, swell_period)
        protection = self._marine_protection(day)
        harbor, harbor_period = sheltered_sea(wind_height, wind_period, swell_height, swell_period, protection)
        offshore_hs, harbor_hs = round(offshore, 2), round(harbor, 2)
        sea_state, harbor_state = _sea_state(offshore_hs), _sea_state(harbor_hs)
        climate = self.climate_on(day, forecast=forecast)
        trial_reason = self._sea_trial_hold(weather, offshore_hs)
        trial_message = SEA_TRIAL_WEATHER_TEXT.get(trial_reason, '')
        return dict(
            day=day,
            season=season,
            season_label=season_label,
            weather=weather,
            weather_label=display_weather(weather),
            sky=climate.sky,
            sky_label=display_weather(climate.sky),
            gust_kmh=climate.gust_kmh,
            hot=climate.hot,
            temperature_c=climate.temperature_c,
            morning_fog=climate.fog,
            snow_kind=climate.snow_kind,
            sea_state=sea_state,
            sea_label=SEA_STATE_LABELS[sea_state],
            harbor_state=harbor_state,
            harbor_label=SEA_STATE_LABELS[harbor_state],
            offshore_hs=offshore_hs,
            harbor_hs=harbor_hs,
            offshore_period=round(offshore_period, 1),
            harbor_period=round(harbor_period, 1),
            wind_wave_hs=round(wind_height, 2),
            swell_hs=round(swell_height, 2),
            wind_wave_period=round(wind_period, 1),
            swell_period=round(swell_period, 1),
            wind_from=wind_from,
            swell_from=swell_from,
            wind_speed=round(wind_speed, 1),
            breaker_strength=round(max(0.0, min(1.0, (offshore - 0.55) / 3.45)), 3),
            wave_wear=self._wave_wear(weather, swell_height, protection),
            trial_blocked=bool(trial_reason),
            trial_reason=trial_reason,
            trial_message=trial_message,
        )

    @property
    def waterspout_count(self):
        """Number of waterspouts that have struck the yard."""
        return self.waterspout_state['count'] if self.waterspout_state else 0

    @property
    def waterspout_damage(self):
        """Copy of the open waterspout damage, by facility."""
        return self.waterspout_state['damage'].copy() if self.waterspout_state else {}

    def _advance_waterspout(self, forcing):
        if (
            not self.TRACK_FACILITY_MAINTENANCE
            or not getattr(self, 'STORMS_ENABLED', True)
            or getattr(self, 'PROJECTING_DELIVERY', False)
            or self.weather != 'storm'
        ):
            return
        previous = self.waterspout_state
        if previous and previous['last_day'] == self.day:
            return
        draw = self._event_draw(forcing, 'waterspout_draw')
        if draw >= WATERSPOUT_STORM_CHANCE:
            return
        severity = 1.0 - draw / WATERSPOUT_STORM_CHANCE
        damage = self.waterspout_damage
        new = {}
        for group, base in WATERSPOUT_DAMAGE.items():
            facility = self.facility_maintenance[group]
            loss = round(min(facility['condition'], base * (1.0 + severity / 3)), 2)
            facility['condition'] = round(max(0.0, facility['condition'] - loss), 2)
            if loss > 0:
                damage[group] = round(min(100.0, damage.get(group, 0.0) + loss), 2)
            new[group] = loss
        self.waterspout_state = dict(count=self.waterspout_count + 1, last_day=self.day, damage=damage)
        detail = localized_text('waterspout.event').format(
            site=format_number(new['site'], 1), workshop=format_number(new['workshop'], 1)
        )
        self._event('waterspout', resource='site', quantity=sum(new.values()), zone='channel', detail=detail)
        self._log(detail)

    def _restore_waterspout_damage(self, group, restored):
        state = self.waterspout_state
        if not state or group not in state['damage']:
            return
        damage = state['damage'].copy()
        remaining = round(damage[group] - restored, 2)
        if remaining > 0:
            damage[group] = remaining
        else:
            del damage[group]
        self.waterspout_state = dict(state, damage=damage)

    def _waterspout_consistent(self):
        state = self.waterspout_state
        if state is None:
            return 'waterspout_state' not in self.__dict__
        if (
            not self.TRACK_FACILITY_MAINTENANCE
            or not isinstance(state, dict)
            or set(state) != {'count', 'last_day', 'damage'}
        ):
            return False
        count, last_day, damage = state['count'], state['last_day'], state['damage']
        return (
            type(count) is int
            and type(last_day) is int
            and 1 <= count < last_day <= self.day
            and isinstance(damage, dict)
            and set(damage) <= WATERSPOUT_DAMAGE.keys()
            and all(
                type(points) in (int, float)
                and 0 < points <= 100.0 - self.facility_maintenance[key]['condition'] + 0.01
                for key, points in damage.items()
            )
        )

    def weather_forecast(self):
        """Return the forecast weather for tomorrow."""
        return self._forecast_weather_on(self.day + 1)[0]

    @property
    def breakwater_level(self):
        """Level of the finished breakwater, 0 without one."""
        state = self.harbour_breakwater
        if not state:
            return 0
        return state['target'] - int(self.day < state['ready_day'])

    def harbour_wave_exposure(self, weather=None):
        """Daily site-condition loss due to waves reaching the harbor infrastructure."""
        if not self.BREAKWATERS_ENABLED:
            return 0.0
        weather = self.weather if weather is None else weather
        _, _, _, _, _, swell_height, _ = self._wave_sample(self.day, weather)
        return self._wave_wear(weather, swell_height, self._marine_protection(self.day))

    def breakwater_status(self):
        """Return the breakwater's level, protection, pending works and whether the next level can be ordered."""
        state = self.harbour_breakwater
        level = self.breakwater_level
        pending = state['target'] if state and level < state['target'] else 0
        next_level = level + 1 if level < len(BREAKWATER_LEVELS) else 0
        option = BREAKWATER_LEVELS.get(next_level, {})
        cost = option.get('cost', 0)
        if not self.BREAKWATERS_ENABLED or not self._check_open():
            reason = localized_text('breakwater.unavailable')
        elif pending:
            reason = localized_text('breakwater.pending').format(level=pending, day=state['ready_day'])
        elif not next_level:
            reason = localized_text('breakwater.max_level')
        elif deadline := self.investment_deadline_reason(self.day + option['days']):
            reason = deadline
        elif self.cash < cost:
            reason = localized_text('breakwater.funds')
        else:
            reason = ''
        return dict(
            level=level,
            protection=BREAKWATER_LEVELS.get(level, {}).get('protection', 0.0),
            pending_level=pending,
            ready_day=state['ready_day'] if pending else 0,
            next_level=next_level,
            cost=cost,
            days=option.get('days', 0),
            can_order=not reason,
            reason=reason,
            wave_exposure=self.harbour_wave_exposure(),
        )

    def order_breakwater(self):
        """Order the next breakwater level, paying its cost."""
        status = self.breakwater_status()
        if not status['can_order']:
            return False, status['reason']
        level = status['next_level']
        ready = self.day + status['days']
        self._money(-status['cost'])
        order = dict(target=level, ordered_day=self.day, ready_day=ready)
        if level == 2:
            first_ready = self.harbour_breakwater['ready_day']
            if first_ready > _EARLIEST_BREAKWATER_DAY:
                order['first_ready_day'] = first_ready
        self.harbour_breakwater = order
        message = localized_text('breakwater.ordered').format(
            level=level, day=ready, cost=format_number(status['cost'], 0)
        )
        self._log(message)
        return True, message

    def _advance_breakwater(self):
        state = self.harbour_breakwater
        if state and state['ready_day'] == self.day:
            self._log(localized_text('breakwater.ready').format(level=state['target']))

    def _breakwater_consistent(self):
        state = self.harbour_breakwater
        if state is None:
            return True
        if (
            not self.BREAKWATERS_ENABLED
            or not isinstance(state, dict)
            or set(state) - {'first_ready_day'} != {'target', 'ordered_day', 'ready_day'}
            or any(type(value) is not int for value in state.values())
        ):
            return False
        target, ordered, ready = (state['target'], state['ordered_day'], state['ready_day'])
        option = BREAKWATER_LEVELS.get(target)
        if not option or ready != ordered + option['days']:
            return False
        if 'first_ready_day' in state and (
            target != 2 or not _EARLIEST_BREAKWATER_DAY <= state['first_ready_day'] <= ordered
        ):
            return False
        earliest = 1 + sum(BREAKWATER_LEVELS[level]['days'] for level in range(1, target))
        return earliest <= ordered <= self.day
