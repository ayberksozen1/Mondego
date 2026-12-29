"""Weather persistence: how long launch-holding wind lasts at the site, in the record and in the model.

The game holds a launch or a dry-dock float-out on a day of strong wind or storm, and every
crane lift in a storm (`crane_weather_hold`). A campaign draws each day's weather independently
from the reanalysis days of its season, which keeps how often such days occur but not how they
follow each other. This script measures the difference on the record itself, without running a
campaign:

  wind_persistence.csv  for the launch hold and the storm hold, by season and for the year: the
                        share of days held; the share of days held among those that follow a held
                        day; the mean and the longest spell of consecutive held days; the mean
                        wait for an open day from any day and from a held day; and the mean
                        spell and the two waits that independent draws of the same share give;
  spells.csv            the number of spells of each length, by hold and season;
  manifest.json         game version, record and settings.

A spell belongs to the season of its first day, and a wait to the season of the day it starts on.
A day missing from the record ends the run of days before it.

  python experiments/weather_persistence.py results/weather_persistence
"""

import argparse
import csv
from collections import Counter
from datetime import date, timedelta
from importlib import import_module
from pathlib import Path

from common import DEFAULT_GAME, game_version, load_game, write_json

SEASONS = ('spring', 'summer', 'autumn', 'winter')
HOLDS = (('launch', True), ('storm', False))


def _record(game_path, record=None):
    """The record's days in date order: (date, season, weather state), with the game's hold rule."""
    module = load_game(game_path)
    package = module.Game.__module__.split('.')[0]
    climate = import_module(package + '.coastal_climate')
    weather = import_module(package + '.weather')
    days = [
        (date.fromisoformat(day), climate.MONTH_SEASON[int(day[5:7]) - 1], sample.weather)
        for day, sample in climate._historical_records(record)
    ]
    return module, days, weather.crane_weather_hold


def _runs(days):
    """Split the record into runs of consecutive dates."""
    runs, run = [], []
    for row in days:
        if run and row[0] - run[-1][0] != timedelta(days=1):
            runs.append(run)
            run = []
        run.append(row)
    return runs + [run]


def persistence(days, hold, launch):
    """Counts by season for one hold: days, held days, pairs, spells and waits."""
    counts = {season: Counter() for season in SEASONS}
    spells = {season: [] for season in SEASONS}
    for run in _runs(days):
        held = [bool(hold(weather, launch=launch)) for _, _, weather in run]
        # Days from each day to the next open day (zero on an open day); unknown at the run's end.
        wait = [None] * len(run)
        ahead = None
        for i in range(len(run) - 1, -1, -1):
            ahead = 0 if not held[i] else None if ahead is None else ahead + 1
            wait[i] = ahead
        start = None
        for i, (_, season, _) in enumerate(run):
            row = counts[season]
            row['days'] += 1
            row['held'] += held[i]
            if i and held[i - 1]:
                row['after_held'] += 1
                row['held_after_held'] += held[i]
            if wait[i] is not None:
                row['wait_days'] += 1
                row['wait_sum'] += wait[i]
                if held[i]:
                    row['held_wait_days'] += 1
                    row['held_wait_sum'] += wait[i]
            if held[i] and start is None:
                start = i
            if start is not None and (not held[i] or i == len(run) - 1):
                end = i if not held[i] else i + 1
                spells[run[start][1]].append(end - start)
                start = None
    return counts, spells


def table(days, hold):
    rows, spell_rows = [], []
    for name, launch in HOLDS:
        counts, spells = persistence(days, hold, launch)
        year = Counter()
        for season in SEASONS:
            year.update(counts[season])
        for label, row, lengths in [(season, counts[season], spells[season]) for season in SEASONS] + [
            ('year', year, [n for season in SEASONS for n in spells[season]])
        ]:
            share = row['held'] / row['days']
            rows.append(
                {
                    'hold': name,
                    'season': label,
                    'days': row['days'],
                    'held_days': row['held'],
                    'held_pct': round(100 * share, 1),
                    'held_after_held_pct': round(100 * row['held_after_held'] / row['after_held'], 1)
                    if row['after_held']
                    else '',
                    'spells': len(lengths),
                    'mean_spell_days': round(sum(lengths) / len(lengths), 2) if lengths else '',
                    'longest_spell_days': max(lengths, default=''),
                    'spells_of_3_days_or_more': sum(n >= 3 for n in lengths),
                    'mean_wait_days': round(row['wait_sum'] / row['wait_days'], 2),
                    'mean_wait_from_held_day': round(row['held_wait_sum'] / row['held_wait_days'], 2)
                    if row['held_wait_days']
                    else '',
                    'independent_mean_spell_days': round(1 / (1 - share), 2),
                    'independent_mean_wait_days': round(share / (1 - share), 2),
                    'independent_mean_wait_from_held_day': round(1 / (1 - share), 2),
                }
            )
            for length, number in sorted(Counter(lengths).items()):
                spell_rows.append({'hold': name, 'season': label, 'spell_days': length, 'spells': number})
    return rows, spell_rows


def _write(path, rows):
    with open(path, 'w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('output', type=Path, help='folder for the results')
    parser.add_argument('--game', type=Path, default=DEFAULT_GAME, help='launcher or single-file build')
    parser.add_argument('--record', help="another site's daily record, in the format of settings/figueira_weather.csv")
    args = parser.parse_args()

    module, days, hold = _record(args.game, args.record)
    rows, spell_rows = table(days, hold)
    args.output.mkdir(parents=True, exist_ok=True)
    _write(args.output / 'wind_persistence.csv', rows)
    _write(args.output / 'spells.csv', spell_rows)
    write_json(
        args.output / 'manifest.json',
        {
            'version': game_version(module),
            'record': args.record or 'CERRA daily maximum gust at Figueira da Foz',
            'first_day': str(days[0][0]),
            'last_day': str(days[-1][0]),
            'days': len(days),
            'holds': {
                'launch': 'strong wind or storm (launches and dry-dock float-outs)',
                'storm': 'storm (every crane lift)',
            },
            'independent': 'geometric spells and waits for independent draws with the same share of held days',
        },
    )
    print(
        f'{"hold":7} {"season":7} {"held %":>7} {"after held %":>13} {"spell d":>8} {"indep.":>7} '
        f'{"longest":>8} {"wait from held":>15} {"indep.":>7}'
    )
    for row in rows:
        print(
            f'{row["hold"]:7} {row["season"]:7} {row["held_pct"]:7} {row["held_after_held_pct"]:>13} '
            f'{row["mean_spell_days"]:>8} {row["independent_mean_spell_days"]:7} '
            f'{row["longest_spell_days"]:>8} {row["mean_wait_from_held_day"]:>15} '
            f'{row["independent_mean_wait_from_held_day"]:7}'
        )


if __name__ == '__main__':
    main()
