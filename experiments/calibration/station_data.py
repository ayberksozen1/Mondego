"""Fetch and prepare the station records against which `station_check.py` sets the weather input.

Downloads, into a cache folder, the NOAA Integrated Surface Database files of Monte Real (USAF 085400) for 1999-2020
and of Ovar (USAF 085581) for 2004-2020, the GHCN-Daily files of Coimbra (PO000008549) and Coimbra/Cernache
(POM00008548), all from the NOAA open-data buckets on Amazon S3, and the CERRA reanalysis at the same points from the
Open-Meteo archive service; then writes the compact records that `station_check.py` reads into
`experiments/data/stations/`:

- `<station>_isd_hourly.csv.gz`: UTC hour, mean wind speed (m/s; the reports within 10 minutes of the hour,
  averaged), the highest reported gust of the hour (m/s; METAR and SYNOP gust groups, empty when none was
  reported) and whether fog (present weather 41 to 49) was reported in the hour.
- `ghcn_<station>_prcp.csv`: date and daily precipitation (mm) where the value carries no quality flag.
- `cerra_<point>_hourly.csv.gz` and `cerra_<point>_daily_rain.csv`: the Open-Meteo CERRA series, unchanged but
  for the column names.

  python experiments/calibration/station_data.py CACHE_DIR [POINT ...]

With point names (montereal, yard, coimbra, cernache, ovar), only their records are prepared.

The NOAA data are in the public domain; the CERRA data are Copernicus Climate Change Service information under the
CC BY 4.0 licence, retrieved through Open-Meteo. Open-Meteo limits the requests a client may make per day; a
request it refuses is retried on the next run, and files already in the cache are not fetched again.
"""

import csv
import gzip
import io
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

USER_AGENT = 'Mozilla/5.0 (research-client)'
ISD = 'https://noaa-isd-pds.s3.amazonaws.com/data/{year}/{usaf}-99999-{year}.gz'
GHCN = 'https://noaa-ghcn-pds.s3.amazonaws.com/csv/by_station/{station}.csv'
OPEN_METEO = 'https://archive-api.open-meteo.com/v1/archive'
ISD_STATIONS = {'montereal': ('085400', range(1999, 2021)), 'ovar': ('085581', range(2004, 2021))}
GHCN_STATIONS = {'coimbra': 'PO000008549', 'cernache': 'POM00008548'}
POINTS = {
    'montereal': (39.831, -8.887),
    'yard': (40.15, -8.86),
    'coimbra': (40.20, -8.4167),
    'cernache': (40.15, -8.467),
    'ovar': (40.916, -8.646),
}
HOURLY_POINTS = ('montereal', 'yard', 'ovar')
DAILY_RAIN_POINTS = ('montereal', 'yard', 'coimbra', 'cernache')
HOURLY_CHUNKS = (
    ('1999-01-01', '2003-12-31'),
    ('2004-01-01', '2008-12-31'),
    ('2009-01-01', '2013-12-31'),
    ('2014-01-01', '2018-12-31'),
    ('2019-01-01', '2020-12-31'),
)
GOOD_QUALITY = set('014569')
OUT = Path(__file__).resolve().parents[1] / 'data' / 'stations'


def fetch(url, path):
    """Download a URL to a path once; return False if the server refused it."""
    if path.exists() and path.stat().st_size > 1000:
        return True
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                path.write_bytes(response.read())
            break
        except urllib.error.HTTPError as error:
            print(f'refused ({error.code}), attempt {attempt + 1}: {url}', flush=True)
            if error.code != 429 or attempt == 2:
                return False
            time.sleep(60)
        except (urllib.error.URLError, ConnectionError, TimeoutError) as error:
            print(f'connection failed ({error}), attempt {attempt + 1}: {url}', flush=True)
            if attempt == 2:
                return False
            time.sleep(60)
    # Open-Meteo weighs a long request as many calls and limits the calls per minute.
    time.sleep(65 if 'open-meteo' in url else 1)
    return True


def _isd_hour(line):
    """Parse one ISD record: its nearest UTC hour, minutes from it, mean speed, gust and fog."""
    stamp = datetime.strptime(line[15:27], '%Y%m%d%H%M')
    nearest = (stamp + timedelta(minutes=30)).replace(minute=0)
    offset = abs((stamp - nearest).total_seconds()) / 60
    speed = None
    if line[65:69] != '9999' and line[69] in GOOD_QUALITY:
        speed = 0.0 if line[64] == 'C' else int(line[65:69]) / 10
    extra = line[105:]
    gust = None
    position = extra.find('OC1')
    if position >= 0 and extra[position + 3 : position + 7].isdigit() and extra[position + 7] in GOOD_QUALITY:
        value = int(extra[position + 3 : position + 7])
        gust = None if value == 9999 else value / 10
    fog = False
    for code in ('MW1', 'MW2', 'MW3'):
        position = extra.find(code)
        if position >= 0 and extra[position + 3 : position + 5].isdigit():
            fog = fog or 41 <= int(extra[position + 3 : position + 5]) <= 49
    return nearest, offset, speed, gust, fog


def prepare_isd(cache, name):
    """Write the hourly record of an ISD station from its yearly files."""
    usaf, years = ISD_STATIONS[name]
    hours = {}
    for year in years:
        path = cache / f'isd_{usaf}_{year}.gz'
        if not fetch(ISD.format(usaf=usaf, year=year), path):
            continue
        for line in gzip.open(path, 'rt', encoding='latin-1'):
            hour, offset, speed, gust, fog = _isd_hour(line)
            row = hours.setdefault(hour, {'speeds': [], 'gust': None, 'fog': False})
            if speed is not None and offset <= 10:
                row['speeds'].append(speed)
            if gust is not None:
                row['gust'] = max(gust, row['gust'] or 0.0)
            row['fog'] = row['fog'] or fog
    with gzip.open(OUT / f'{name}_isd_hourly.csv.gz', 'wt', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['time_utc', 'wind_ms', 'gust_ms', 'fog'])
        for hour in sorted(hours):
            row = hours[hour]
            speed = round(sum(row['speeds']) / len(row['speeds']), 2) if row['speeds'] else ''
            writer.writerow([hour.strftime('%Y-%m-%dT%H:00'), speed, row['gust'] or '', int(row['fog'])])


def prepare_ghcn(cache):
    """Write the daily precipitation of each GHCN station, leaving out flagged values."""
    for name, station in GHCN_STATIONS.items():
        path = cache / f'ghcn_{station}.csv'
        if not fetch(GHCN.format(station=station), path):
            continue
        rows = [r for r in csv.DictReader(open(path, encoding='utf-8')) if r['ELEMENT'] == 'PRCP' and not r['Q_FLAG']]
        with open(OUT / f'ghcn_{name}_prcp.csv', 'w', newline='') as handle:
            writer = csv.writer(handle)
            writer.writerow(['date', 'prcp_mm'])
            for r in rows:
                day = r['DATE']
                if '1991' <= day[:4] <= '2020':
                    writer.writerow([f'{day[:4]}-{day[4:6]}-{day[6:]}', int(r['DATA_VALUE']) / 10])


def _open_meteo_csv(path):
    """The data rows of an Open-Meteo CSV, after its two-line location header."""
    text = path.read_text().split('\n\n', 1)[-1]
    return list(csv.reader(io.StringIO(text)))


def prepare_cerra(cache, names):
    """Fetch the CERRA hourly wind at the hourly points and the daily rain at the rain points, of those named."""
    for name in (n for n in HOURLY_POINTS if n in names):
        lat, lon = POINTS[name]
        rows = []
        first = ISD_STATIONS[name][1][0] if name in ISD_STATIONS else 1999
        for start, end in (chunk for chunk in HOURLY_CHUNKS if int(chunk[0][:4]) >= first):
            path = cache / f'cerra_{name}_hourly_{start[:4]}.csv'
            url = (
                f'{OPEN_METEO}?latitude={lat}&longitude={lon}&start_date={start}&end_date={end}'
                '&hourly=wind_speed_10m,wind_gusts_10m&wind_speed_unit=ms&models=cerra&timezone=GMT&format=csv'
            )
            if not fetch(url, path):
                rows = None
                break
            rows += _open_meteo_csv(path)[1:]
        if rows:
            with gzip.open(OUT / f'cerra_{name}_hourly.csv.gz', 'wt', newline='') as handle:
                writer = csv.writer(handle)
                writer.writerow(['time_utc', 'wind_ms', 'gust_ms'])
                writer.writerows(r for r in rows if r)
    for name in (n for n in DAILY_RAIN_POINTS if n in names):
        lat, lon = POINTS[name]
        path = cache / f'cerra_{name}_daily_rain.csv'
        url = (
            f'{OPEN_METEO}?latitude={lat}&longitude={lon}&start_date=1991-01-01&end_date=2020-12-31'
            '&daily=precipitation_sum&models=cerra&timezone=GMT&format=csv'
        )
        if not fetch(url, path):
            continue
        with open(OUT / f'cerra_{name}_daily_rain.csv', 'w', newline='') as handle:
            writer = csv.writer(handle)
            writer.writerow(['date', 'rain_mm'])
            writer.writerows(r for r in _open_meteo_csv(path)[1:] if r)


def main():
    cache = Path(sys.argv[1])
    names = set(sys.argv[2:]) or set(POINTS)
    cache.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    for name in (n for n in ISD_STATIONS if n in names):
        prepare_isd(cache, name)
    if names & set(GHCN_STATIONS):
        prepare_ghcn(cache)
    prepare_cerra(cache, names)


if __name__ == '__main__':
    main()
