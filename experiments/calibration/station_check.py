"""Compare the model's weather input, the CERRA reanalysis, with station records.

Reads the records that `station_data.py` prepares in `experiments/data/stations/` and writes these measures: for the
wind at Monte Real, the hourly bias and root-mean-square difference of the 10 m mean speed, the Spearman correlation
of the daily maximum hourly mean speed and the shares of days whose maximum reaches 10.8 m/s (Beaufort 6), with the
mean length of runs of such days; the share of days with a gust of 50 km/h or more (descriptive, a lower bound at the
station); for the rain at the two Coimbra stations, the shares of days with at least 1 mm and 20 mm and the Spearman
correlation of daily totals (also with a one-day shift); the same CERRA shares at the yard's cell; and the seasonal
share of mornings with fog at Monte Real against the model's fog days. Every share is by the model's seasons (spring
is March to May) and overall, on the same days in both sources. The wind measures are repeated for the coastal station
of Ovar, without the fog measure.

  python experiments/calibration/station_check.py OUT.json
"""

import csv
import gzip
import json
import statistics
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'data' / 'stations'
SEASONS = ('spring', 'summer', 'autumn', 'winter')
BEAUFORT_6 = 10.8  # m/s
GUST_LIMIT = 50 / 3.6  # the model's strong-wind limit, 50 km/h, in m/s
RAIN_DAY, HEAVY_RAIN = 1.0, 20.0  # mm, the model's light- and heavy-rain thresholds
MIN_HOURS = 18
FOG_HOURS = range(6, 11)  # 06:00 to 10:00 GMT
# The model's seasonal frequency of fog days (Barra do Mondego, 1954-1980; coastal_climate.FOG_PROBABILITY).
MODEL_FOG = {'winter': 0.107, 'spring': 0.074, 'summer': 0.137, 'autumn': 0.132}
AGREEMENT_FACTOR, MIN_SHARE, MIN_SPEARMAN = 1.5, 0.05, 0.7


def season(day):
    """The model's season of a date: spring is March to May."""
    return SEASONS[((day.month - 3) % 12) // 3]


def ranks(values):
    """Average ranks, ties shared."""
    order = sorted(range(len(values)), key=values.__getitem__)
    result = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            result[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return result


def spearman(x, y):
    return statistics.correlation(ranks(x), ranks(y)) if len(x) > 2 else None


def _hourly(path):
    rows = {}
    with gzip.open(path, 'rt') as handle:
        for r in csv.DictReader(handle):
            rows[r['time_utc']] = r
    return rows


def _float(text):
    return float(text) if text not in ('', None) else None


def shares(days, flag):
    """Share of the days, by season and overall, on which flag(day) holds."""
    out = {}
    for name in (*SEASONS, 'all'):
        chosen = [d for d in days if name == 'all' or season(d) == name]
        out[name] = round(sum(map(flag, chosen)) / len(chosen), 4) if chosen else None
    return out


def mean_run(days, flag):
    """Mean length, in days, of runs of consecutive days on which flag holds."""
    runs, length = [], 0
    previous = None
    for d in sorted(days):
        if flag(d) and previous is not None and d - previous == timedelta(days=1) and length:
            length += 1
        elif flag(d):
            if length:
                runs.append(length)
            length = 1
        else:
            if length:
                runs.append(length)
            length = 0
        previous = d
    if length:
        runs.append(length)
    return round(statistics.mean(runs), 2) if runs else None


def agreement(station, cerra):
    """The criterion for one measure: CERRA within a factor 1.5 wherever the station's share is 5 % or more."""
    checked = {s: (cerra[s] / station[s] if station[s] else None) for s in SEASONS if station[s] >= MIN_SHARE}
    met = all(1 / AGREEMENT_FACTOR <= ratio <= AGREEMENT_FACTOR for ratio in checked.values())
    return {'ratio_by_season': {s: round(r, 3) for s, r in checked.items()}, 'met': met}


def wind(name='montereal', label='Monte Real (ISD 085400), 1999-2020', fog=True):
    """A station's wind against CERRA at its cell, CERRA at the yard's cell, and (if asked) the station's fog."""
    station = _hourly(DATA / f'{name}_isd_hourly.csv.gz')
    cerra = _hourly(DATA / f'cerra_{name}_hourly.csv.gz')
    yard_path = DATA / 'cerra_yard_hourly.csv.gz'
    yard = _hourly(yard_path) if yard_path.exists() else None
    by_day = defaultdict(list)
    for stamp, r in station.items():
        if r['wind_ms'] != '' and stamp in cerra:
            by_day[date.fromisoformat(stamp[:10])].append(stamp)
    days = sorted(d for d, hours in by_day.items() if len(hours) >= MIN_HOURS)
    pairs = [(float(station[h]['wind_ms']), float(cerra[h]['wind_ms'])) for d in days for h in by_day[d]]
    differences = [c - s for s, c in pairs]
    station_max = {d: max(float(station[h]['wind_ms']) for h in by_day[d]) for d in days}
    cerra_max = {d: max(float(cerra[h]['wind_ms']) for h in by_day[d]) for d in days}
    station_gust = {}
    for stamp, r in station.items():
        if r['gust_ms'] != '':
            d = date.fromisoformat(stamp[:10])
            station_gust[d] = max(station_gust.get(d, 0.0), float(r['gust_ms']))

    def day_max(record, d, key):
        values = [_float(record.get(f'{d.isoformat()}T{h:02d}:00', {}).get(key)) for h in range(24)]
        values = [v for v in values if v is not None]
        return max(values) if values else None

    result = {
        'station': label,
        'days': len(days),
        'hours': len(pairs),
        'hourly_bias_ms': round(statistics.mean(differences), 3),
        'hourly_rmsd_ms': round(statistics.mean(x * x for x in differences) ** 0.5, 3),
        'station_mean_ms': round(statistics.mean(s for s, _ in pairs), 3),
        'cerra_mean_ms': round(statistics.mean(c for _, c in pairs), 3),
        'spearman_daily_max': round(spearman([station_max[d] for d in days], [cerra_max[d] for d in days]), 3),
        'beaufort6_share_station': shares(days, lambda d: station_max[d] >= BEAUFORT_6),
        'beaufort6_share_cerra': shares(days, lambda d: cerra_max[d] >= BEAUFORT_6),
        'beaufort6_run_days_station': mean_run(days, lambda d: station_max[d] >= BEAUFORT_6),
        'beaufort6_run_days_cerra': mean_run(days, lambda d: cerra_max[d] >= BEAUFORT_6),
        'gust50_share_station_lower_bound': shares(days, lambda d: station_gust.get(d, 0.0) >= GUST_LIMIT),
        'gust50_share_cerra': shares(days, lambda d: (day_max(cerra, d, 'gust_ms') or 0.0) >= GUST_LIMIT),
    }
    result['beaufort6_agreement'] = agreement(result['beaufort6_share_station'], result['beaufort6_share_cerra'])
    result['spearman_met'] = result['spearman_daily_max'] >= MIN_SPEARMAN
    if yard is not None:
        result['yard_cell_beaufort6_share_cerra_24h'] = shares(
            days, lambda d: (day_max(yard, d, 'wind_ms') or 0.0) >= BEAUFORT_6
        )
        result['station_cell_beaufort6_share_cerra_24h'] = shares(
            days, lambda d: (day_max(cerra, d, 'wind_ms') or 0.0) >= BEAUFORT_6
        )
        result['yard_cell_gust50_share_cerra'] = shares(
            days, lambda d: (day_max(yard, d, 'gust_ms') or 0.0) >= GUST_LIMIT
        )
    if not fog:
        return result
    fog_days = defaultdict(lambda: [False, False])  # morning fog, fog at any hour
    reported = set()
    for stamp, r in station.items():
        d = date.fromisoformat(stamp[:10])
        if r['wind_ms'] != '':
            reported.add(d)
        if r['fog'] == '1':
            fog_days[d][1] = True
            fog_days[d][0] = fog_days[d][0] or int(stamp[11:13]) in FOG_HOURS
    result['fog_morning_share_station'] = shares(days, lambda d: fog_days[d][0])
    result['fog_any_hour_share_station'] = shares(days, lambda d: fog_days[d][1])
    result['fog_share_model'] = MODEL_FOG
    return result


def _daily(path, key):
    with open(path) as handle:
        return {date.fromisoformat(r['date']): float(r[key]) for r in csv.DictReader(handle) if r[key] != ''}


def rain(name, label):
    """A GHCN station's daily rain against CERRA at its cell and at the yard's cell."""
    station_path, cerra_path = DATA / f'ghcn_{name}_prcp.csv', DATA / f'cerra_{name}_daily_rain.csv'
    if not (station_path.exists() and cerra_path.exists()):
        return {'station': label, 'missing': True}
    station = _daily(station_path, 'prcp_mm')
    cerra = _daily(cerra_path, 'rain_mm')
    yard = _daily(DATA / 'cerra_yard_daily_rain.csv', 'rain_mm')
    days = sorted(d for d in station if d in cerra)
    result = {
        'station': label,
        'days': len(days),
        'first': days[0].isoformat(),
        'last': days[-1].isoformat(),
        'rain_day_share_station': shares(days, lambda d: station[d] >= RAIN_DAY),
        'rain_day_share_cerra': shares(days, lambda d: cerra[d] >= RAIN_DAY),
        'heavy_rain_share_station': shares(days, lambda d: station[d] >= HEAVY_RAIN),
        'heavy_rain_share_cerra': shares(days, lambda d: cerra[d] >= HEAVY_RAIN),
        'yard_cell_rain_day_share_cerra': shares(days, lambda d: yard.get(d, 0.0) >= RAIN_DAY),
        'yard_cell_heavy_rain_share_cerra': shares(days, lambda d: yard.get(d, 0.0) >= HEAVY_RAIN),
        'station_mean_mm': round(statistics.mean(station[d] for d in days), 3),
        'cerra_mean_mm': round(statistics.mean(cerra[d] for d in days), 3),
    }
    for shift in (-1, 0, 1):
        pairs = [(station[d], cerra[d + timedelta(days=shift)]) for d in days if d + timedelta(days=shift) in cerra]
        result[f'spearman_shift_{shift:+d}'] = round(spearman([a for a, _ in pairs], [b for _, b in pairs]), 3)
    result['rain_day_agreement'] = agreement(result['rain_day_share_station'], result['rain_day_share_cerra'])
    result['spearman_met'] = result['spearman_shift_+0'] >= MIN_SPEARMAN
    return result


def main():
    out = {
        'protocol': 'PROTOCOL.md, decisions 28 and 31',
        'wind': wind() if (DATA / 'cerra_montereal_hourly.csv.gz').exists() else {'missing': True},
        'rain': [rain('coimbra', 'Coimbra (GHCN 08549)'), rain('cernache', 'Coimbra/Cernache (GHCN 08548)')],
        'coastal_wind': (
            wind('ovar', 'Ovar (ISD 085581), 2004-2020', fog=False)
            if (DATA / 'cerra_ovar_hourly.csv.gz').exists()
            else {'missing': True}
        ),
    }
    Path(sys.argv[1]).write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
