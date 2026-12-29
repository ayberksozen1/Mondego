"""Player reference for Figueira da Foz weather and astronomical tides."""

from functools import partial

from yard_sim.catalogs.facilities import FLAGSHIP_BUILD_TYPE, NAVAL_FLAGSHIP_BUILD_TYPE
from yard_sim.catalogs.safety import BREAKWATER_LEVELS, WATERSPOUT_DAMAGE, WATERSPOUT_STORM_CHANCE
from yard_sim.catalogs.sustainability import GREEN_INSTALLATIONS
from yard_sim.coastal_climate import FOG_PROBABILITY, climate_counts, snow_probability
from yard_sim.tides import HALF_TIDE_HOURS, SEASONAL_TIDE, SPRING_NEAP_DAYS, UNDER_KEEL_MARGIN
from yard_sim.weather import (
    HARBOUR_WAVE_WEAR,
    SEA_TRIAL_MAX_WAVE_HEIGHT,
    SEASON_ENDS,
    STORM_FORECAST_MISS_PROBABILITY,
    WEATHER_AIR_DISPERSION,
    WEATHER_FACTORS,
    WEATHER_INCIDENT_FACTORS,
    WIND_GENERATION_INDEX,
)

_SEASONS = ('winter', 'spring', 'summer', 'autumn')
_MAIN_ROWS = (
    ('clear', 'Clear sky'),
    ('partly_cloudy', 'Partly cloudy'),
    ('overcast', 'Overcast'),
    ('light_rain', 'Rain · 1 to <20 mm'),
    ('heavy_rain', 'Heavy rain · 20+ mm'),
)
_OVERLAYS = (
    ('hot', 'Daily high · 30+ °C'),
    ('strong_winds', 'Gust · 50 to <75 km/h'),
    ('storm', 'Storm · gust 75+ km/h'),
    ('fog', 'Morning fog'),
    ('snow', 'Trace snow'),
    ('moderate_snow', 'Moderate snow'),
    ('very_heavy_snow', 'Very heavy snow'),
)


def _rate(value):
    percent = value * 100
    return f'{percent:.2f}%' if 0 < percent < 0.1 else f'{percent:.1f}%'


def _guide_nav(menu, tides):
    h = menu.h
    h.button(
        0, 0, 106, 32, '‹ Forecast', partial(h.open, 'calendar', menu.WEATHER_FORECAST_SECTION, returning_to_menu=True)
    )
    for x, label, section, selected in (
        (113, 'Weather odds', menu.CLIMATE_GUIDE_SECTION, not tides),
        (280, 'Tide reference', menu.TIDE_GUIDE_SECTION, tides),
    ):
        h.button(
            x,
            0,
            160,
            32,
            label,
            partial(h.open, 'calendar', section, returning_to_menu=tides),
            'selected' if selected else 'normal',
        )


def weather_guide(menu):
    h = menu.h
    _guide_nav(menu, False)
    h.fit_label(2, 44, 175, 'Daily odds from day 8', 14, menu.foreground_color, True)
    xs = (183, 246, 309, 372)
    for x, season in zip(xs, _SEASONS):
        h.fit_label(x, 44, 59, season.title(), 12.5, menu.muted_color, True)
    counts = climate_counts()
    for y, heading, rows in (
        (69, 'Main weather · one outcome per day', _MAIN_ROWS),
        (218, 'Other conditions · may occur together', _OVERLAYS),
    ):
        menu.heading_row(y, heading)
        for index, (key, title) in enumerate(rows):
            top = y + 23 + index * 24
            if not index % 2:
                h.rect(0, top, 440, 23, menu.background_color)
            h.button(
                1, top, 174, 23, title, partial(h.open, 'calendar', menu.WEATHER_EFFECTS_SECTION, weather_effect=key)
            )
            for x, season in zip(xs, _SEASONS):
                hits = counts[season]
                if key == 'fog':
                    rate = FOG_PROBABILITY[season]
                elif key in ('snow', 'moderate_snow', 'very_heavy_snow'):
                    rate = snow_probability(season, key)
                else:
                    rate = hits[key] / hits['days']
                h.fit_label(x, top + 3, 61, _rate(rate), 13, menu.foreground_color)
    menu.heading_row(417, 'On storm days')
    for x, key, title, chance in (
        (0, 'waterspout', 'Waterspout', WATERSPOUT_STORM_CHANCE),
        (200, 'miss', 'Missed storm forecast', STORM_FORECAST_MISS_PROBABILITY),
    ):
        h.button(
            x,
            440,
            194 if not x else 240,
            26,
            f'{title} · {chance:.0%}',
            partial(h.open, 'calendar', menu.WEATHER_EFFECTS_SECTION, weather_effect=key),
        )
    h.fit_label(2, 471, 435, 'Weather data · Copernicus CERRA, 1991–2020', 13, menu.muted_color)
    h.fit_label(2, 491, 435, 'Fog data · Barra do Mondego port station, 1954–1980', 13, menu.muted_color)


_WET_RISK = (
    'Wet ground increases the starting risk of a voltage dip and washwater leak by 35%, before caps or mitigation.'
)
_WIND_HOLD = (
    'Launches, dry-dock float-outs, refit transfers and sea trials wait. A due waste tanker moves back one day.'
)
_BREAKWATER = (
    f'Breakwaters reduce wave wear by {BREAKWATER_LEVELS[1]["protection"]:.0%} at level I '
    f'and {BREAKWATER_LEVELS[2]["protection"]:.0%} at level II.'
)
_WAVE_LIMIT = f'Sea trials wait whenever offshore significant wave height reaches {SEA_TRIAL_MAX_WAVE_HEIGHT:.2f} m.'
_RAIN_CHECKS = 'trial speed, turning rate and applicable civil check scores'
_OPERATIONS = {
    'clear': (_WAVE_LIMIT,),
    'partly_cloudy': (_WAVE_LIMIT,),
    'overcast': (_WAVE_LIMIT,),
    'light_rain': (f'On a cleared sea trial, {_RAIN_CHECKS} fall by 1.5%.', _WET_RISK),
    'heavy_rain': (f'On a cleared sea trial, {_RAIN_CHECKS} fall by 2.5%.', _WET_RISK),
    'strong_winds': (
        _WIND_HOLD,
        f'Engine lifts can continue. Wind adds {HARBOUR_WAVE_WEAR["strong_winds"]:g} site wear points. {_BREAKWATER}',
    ),
    'storm': (
        _WIND_HOLD,
        f'Engine lifts also wait. Wind adds {HARBOUR_WAVE_WEAR["storm"]:g} site wear points. {_BREAKWATER}',
    ),
    'snow': (_WET_RISK, _WAVE_LIMIT),
    'moderate_snow': (
        'Seasonal odds come from the regional snow profile. Sea trials use the usual wind, wave, visibility and depth limits.',
        _WET_RISK,
    ),
    'very_heavy_snow': (
        'Seasonal odds come from the regional snow profile. Low visibility holds sea trials for the shift.',
        _WET_RISK,
    ),
    'hot': (
        'The temperature badge and harbor lighting change at a daily high of 30 °C or above.',
        'The day keeps the work rate, lifting risk and operating limits of its other weather conditions.',
    ),
    'fog': (
        'From 08:00 to 10:00, reduced visibility holds sea-trial departures. The crew then checks waves and depth at the next departure hour.',
        'Morning fog leaves the day’s production and lifting factors in place.',
    ),
    'miss': (
        f'On {STORM_FORECAST_MISS_PROBABILITY:.0%} of actual storm days, the forecast shows rain. At shift opening, the storm rules apply.',
        'The crew finds the next safe sailing date and keeps the original trial fee.',
    ),
    'waterspout': (
        f'A waterspout forms on {WATERSPOUT_STORM_CHANCE:.0%} of storm days.',
        f'Site condition loses {WATERSPOUT_DAMAGE["site"]:g}–{WATERSPOUT_DAMAGE["site"] * 4 / 3:g} points. '
        f'Workshop condition loses {WATERSPOUT_DAMAGE["workshop"]:g}–{WATERSPOUT_DAMAGE["workshop"] * 4 / 3:g} points. '
        'Both stay at or above zero. Service the affected facilities to restore condition.',
    ),
}


def weather_effects(menu):
    h, key = menu.h, menu.weather_effect
    titles = dict(_MAIN_ROWS + _OVERLAYS, waterspout='Waterspout', miss='Missed storm forecast')
    h.button(
        0, 0, 182, 32, '‹ Weather odds', partial(h.open, 'calendar', menu.CLIMATE_GUIDE_SECTION, returning_to_menu=True)
    )
    h.fit_label(2, 50, 435, titles[key], 20, menu.foreground_color, True)
    y = 93
    if key in WEATHER_FACTORS and key != 'fog':
        index = WIND_GENERATION_INDEX.get(key)
        kwh = 0 if index is None else GREEN_INSTALLATIONS['wind']['generation'][index]
        for label, amount in (
            ('Build and refit work per hour', f'{100 * WEATHER_FACTORS[key]:g}% of clear'),
            ('Hazard from crane hours worked', f'×{WEATHER_INCIDENT_FACTORS[key]:g}'),
            ('Operating wind turbine', f'{kwh:g} kWh/day'),
            ('Air pollution dispersed', f'{100 * WEATHER_AIR_DISPERSION[key]:g}% of load/day'),
        ):
            h.rect(0, y, 440, 26, menu.background_color)
            h.fit_label(8, y + 5, 245, label, 14, menu.muted_color)
            h.fit_label(265, y + 5, 168, amount, 14, menu.foreground_color, True)
            y += 29
        h.label(
            2,
            y + 3,
            'Wind takes priority over snow and sky when work and lifting factors are applied.',
            13,
            menu.muted_color,
            wrap=427,
        )
        y += 57
    menu.heading_row(y, 'Operations')
    h.label(2, y + 29, '\n\n'.join(_OPERATIONS[key]), 15, menu.foreground_color, wrap=427)


def tide_guide(menu):
    h = menu.h
    _guide_nav(menu, True)
    h.fit_label(2, 48, 277, 'Seasonal levels above chart datum', 17, menu.foreground_color, True)
    h.button(287, 40, 153, 31, 'Hourly tide', menu.open_hourly_tide)
    for x, caption in ((8, 'Season'), (178, 'Low water'), (312, 'High water')):
        h.fit_label(x, 93, 120, caption, 14, menu.muted_color, True)
    levels = {season: (low, high) for (season, _), (_, low, high) in zip(SEASON_ENDS, SEASONAL_TIDE)}
    for index, season in enumerate(_SEASONS):
        top = 120 + 32 * index
        if not index % 2:
            h.rect(0, top, 440, 31, menu.background_color)
        low, high = levels[season]
        for x, caption in ((8, season.title()), (178, f'{low:.2f} m'), (312, f'{high:.2f} m')):
            h.fit_label(x, top + 6, 125, caption, 15, menu.foreground_color)
    menu.heading_row(258, 'Minimum tide for trial departure')
    tide = menu.g.tide_status()['height']
    for i, (title, kind) in enumerate(
        (('55 m flagship yacht', FLAGSHIP_BUILD_TYPE), ('50 m naval flagship', NAVAL_FLAGSHIP_BUILD_TYPE))
    ):
        minimum = tide - menu.g.tide_clearance({'type': kind})
        h.fit_label(8, 285 + 24 * i, 250, title, 14, menu.foreground_color)
        h.fit_label(312, 285 + 24 * i, 122, f'{minimum:.2f} m', 15, menu.foreground_color, True)
    h.label(
        2,
        335,
        f'Both use the mega-yard channel. The crew chooses an hour with at least '
        f'{UNDER_KEEL_MARGIN:.2f} m of water below the keel for launches and trial departures.',
        14,
        menu.foreground_color,
        wrap=433,
    )
    h.label(
        2,
        390,
        f'High water returns about every {int(2 * HALF_TIDE_HOURS)} h '
        f'{round((2 * HALF_TIDE_HOURS % 1) * 60)} min. The range changes over '
        f'{SPRING_NEAP_DAYS:.1f} days with the Moon.',
        13,
        menu.muted_color,
        wrap=433,
    )
    h.label(
        2,
        436,
        'Ebb carries up to 10% of each zone’s pollution toward the channel per shift. Flood carries it toward the workshop.',
        13,
        menu.muted_color,
        wrap=433,
    )
    h.label(
        2,
        479,
        'Source · Figueira da Foz port tables for 2026 and Instituto Hidrográfico.',
        13,
        menu.muted_color,
        wrap=433,
    )


def hourly_tide(menu):
    h, g = menu.h, menu.g
    h.button(0, 0, 155, 32, 'Marine forecast', menu.open_marine_forecast)
    h.button(283, 0, 157, 32, 'Seasonal levels', partial(h.open, 'calendar', menu.TIDE_GUIDE_SECTION))
    season = g.marine_conditions()['season_label']
    menu.heading_row(48, f'Day {g.day} · {season} · Hourly tide')
    h.fit_label(3, 78, 434, 'Predicted water height above chart datum', 14, menu.muted_color)
    for offset in (0, 223):
        for x, width, title in ((6, 55, 'Time'), (66, 75, 'Height'), (143, 73, 'Trend')):
            h.fit_label(offset + x, 111, width, title, 13, menu.muted_color, True)
    for row in range(12):
        y = 136 + row * 25
        if not row % 2:
            h.rect(0, y, 440, 24, menu.background_color)
        for offset, hour in ((0, row), (223, row + 12)):
            tide = g.tide_status(hour=hour)
            h.fit_label(offset + 6, y + 4, 55, f'{hour:02d}:00', 14, menu.foreground_color)
            h.fit_label(offset + 66, y + 4, 75, f'{tide["height"]:.2f} m', 14, menu.foreground_color, True)
            h.fit_label(offset + 143, y + 4, 72, 'Rising' if tide['rising'] else 'Falling', 13, menu.muted_color)
    h.label(
        2,
        451,
        'Heights follow the game clock between hours. The model uses seasonal levels from the '
        '2026 Figueira da Foz port tables and a spring–neap cycle.',
        13,
        menu.muted_color,
        wrap=432,
    )
