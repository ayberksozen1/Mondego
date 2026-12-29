"""External shift conditions, reproducible event draws and incident handling."""

import math
import random

from yard_sim.resources import localized_text
from yard_sim.weather import WEATHER_FACTORS, season_date

# A separate stream for each event keeps its draw stable if another event is disabled.
EVENT_STREAMS = {
    'theft_draw': (86028121, 971),
    'cyber_draw': (1500450271, 4283),
    'waterspout_draw': (92127343, 671),
    'fire_draw': (32452843, 901),
    'strike_draw': (49979687, 307),
    'breakdown_draw': (59339581, 419),
    'yard_disruption_draw': (68167673, 281),
}
EVENT_OVERRIDES = frozenset(EVENT_STREAMS)
SHIFT_OVERRIDES = EVENT_OVERRIDES | {'weather_factor', 'incident_draw', 'subsidy', 'market_closed'}


class ShiftEventOperations:
    """`Game` mixin for external shift conditions, event draws and incidents."""

    def _calendar_season(self, day):
        """Return the season of a yard day. A scheduling experiment that starts in another season shifts it."""
        return season_date(day)[0]

    def _snow_possible(self, day):
        """Snow falls only in winter at Figueira da Foz."""
        return self._calendar_season(day) == 'winter'

    def _checked_shift_forcing(self, forcing):
        """Validate experiment inputs before the day or any random stream advances."""
        forcing = {} if forcing is None else forcing
        if not isinstance(forcing, dict) or forcing.keys() - SHIFT_OVERRIDES:
            raise ValueError(localized_text('game.advance_day.3'))
        if 'weather_factor' in forcing and (
            type(forcing['weather_factor']) not in (int, float)
            or forcing['weather_factor'] not in WEATHER_FACTORS.values()
        ):
            raise ValueError(localized_text('game.advance_day.4'))
        if forcing.get('weather_factor') == WEATHER_FACTORS['snow'] and not self._snow_possible(self.day + 1):
            raise ValueError(localized_text('weather.snow_season'))
        if 'incident_draw' in forcing and (
            type(forcing['incident_draw']) not in (int, float) or not 0 <= forcing['incident_draw'] < 1
        ):
            raise ValueError(localized_text('game.advance_day.5'))
        for name in EVENT_OVERRIDES.intersection(forcing):
            if type(forcing[name]) not in (int, float) or not 0 <= forcing[name] < 1:
                raise ValueError(localized_text('game.advance_day.6'))
        if 'subsidy' in forcing and (
            type(forcing['subsidy']) not in (int, float)
            or not math.isfinite(forcing['subsidy'])
            or forcing['subsidy'] < 0
        ):
            raise ValueError(localized_text('game.advance_day.7'))
        if 'market_closed' in forcing and type(forcing['market_closed']) is not bool:
            raise ValueError(localized_text('game.advance_day.8'))
        return forcing

    def _event_draw(self, forcing, event):
        if event in forcing:
            return forcing[event]
        multiplier, salt = EVENT_STREAMS[event]
        return random.Random(self.seed + self.day * multiplier + salt).random()

    def _advance_industrial_events(self, forcing):
        self._advance_waterspout(forcing)
        fire_draw = self._event_draw(forcing, 'fire_draw')
        strike_draw = self._event_draw(forcing, 'strike_draw')
        return self._industrial_day(fire_draw, strike_draw)

    def _record_shift_injury(self, accident_exposure, incident_draw, risk, ledger, effects):
        workers = accident_exposure['accident_workers']
        ledger['lost_hours'] = round(sum(workers.values()), 2)
        ledger['incident_cost'] = self.lawyer_accident_cost()
        self._money(-ledger['incident_cost'])
        effects['incident'] = True
        effects['reputation'] = max(-self.reputation, effects['reputation'] - 2)
        self.morale = max(0.0, self.morale - 5)
        self.discontent = min(100.0, self.discontent + 8)
        self._event('incident', quantity=ledger['lost_hours'], detail=localized_text('game.advance_day.event.detail.1'))
        event_fraction = incident_draw * 100 / risk
        absence = self._schedule_medical_recovery(event_fraction, workers)
        if absence:
            self.yard_events[-1]['resource'] = absence['role']
            self._register_labor_injury(absence, event_fraction, accident_exposure['safety'])
