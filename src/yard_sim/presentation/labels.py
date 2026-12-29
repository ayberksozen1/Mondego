"""Format numbers, euro amounts, countdowns, units and weather names for display."""

from yard_sim.resources import localized_text

WEATHER_LABELS = {
    'clear': 'Clear skies',
    'partly_cloudy': 'Partly cloudy',
    'light_rain': 'Rain',
    'heavy_rain': 'Heavy rain',
    'strong_winds': 'Strong winds',
    'storm': localized_text('storm.name'),
    'overcast': localized_text('weather.overcast'),
    'fog': localized_text('weather.fog'),
    'snow': localized_text('weather.snow'),
    'moderate_snow': 'Moderate snow',
    'very_heavy_snow': 'Very heavy snow',
}


def format_number(number_value, decimal_places=0):
    """Write a number with thousands separators and the given decimal places."""
    return f'{number_value:,.{decimal_places}f}'


def format_euros(amount, decimal_places=0, signed=False):
    """Write amounts the English way, sign first: €1,250, −€1,250 and, when signed, +€1,250."""
    digits = format_number(abs(amount), decimal_places)
    if not digits.strip('0.,'):
        sign = ''
    elif amount < 0:
        sign = '−'
    else:
        sign = '+' if signed else ''
    return f'{sign}€{digits}'


def format_balance(amount):
    """Keep ledger cents visible while leaving whole-euro balances compact."""
    return format_euros(round(amount, 2) or 0, 2).removesuffix('.00')


def format_cash(amount):
    """Show whole euros at a glance; a small balance keeps its cents so it never reads as €0."""
    return format_euros(amount) if abs(amount) >= 1000 else format_balance(amount)


def countdown_text(days):
    """Days to a due date: "12 days left", "1 day left", "Due today" or "3 days late"."""
    if days == 0:
        return localized_text('project.due_today')
    late, count = days < 0, abs(days)
    if count == 1:
        return localized_text('countdown.day_late' if late else 'countdown.day_left')
    return localized_text('project.late' if late else 'project.time_left').format(days=count)


SINGULAR_UNITS = {'units': 'unit', 'sets': 'set'}


def unit_label(unit, quantity):
    """A resource unit for a quantity: "1 unit" and "1 set", but "2 units" and "1 kg"."""
    return SINGULAR_UNITS.get(unit, unit) if quantity == 1 else unit


def display_weather(weather_state):
    """The display label of a weather state."""
    return WEATHER_LABELS.get(weather_state, weather_state)


def lowercase(input_text):
    """The text in lower case."""
    return input_text.lower()
