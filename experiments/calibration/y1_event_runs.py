"""Order-book files that replay builder Y1 with other event dates.

The replay reads a contract date (or, failing it, the date the order was announced) and a delivery date (or, failing
it, the date the delivery was reported) from yard_replay_Y.csv. This script writes copies of that file in which the Y1
hulls carry other dates, and changes nothing else:

  earliest, latest      the replay's own dates, each at the earliest or the latest day its record allows (a date
                        known only to the month spans the month); read from BASE_EVENTS, the events file as
                        make_y1_events.py builds it from yard_replay_Y.csv;
  rechecked_earliest,   the re-checked dates of CHECKED_EVENTS (experiments/data/yard_replay_Y1_events.csv): a
  rechecked_latest      signing where one is recorded, else the announcement; an acceptance or a physical delivery
                        where one is recorded, else the delivery report; each at the earliest or the latest day its
                        record allows.

Each copy is then replayed with replay_yard.py:

  python experiments/calibration/y1_event_runs.py experiments/data/yard_replay_Y.csv BASE_EVENTS.csv \
      experiments/data/yard_replay_Y1_events.csv OUT_DIR [SKIP]

SKIP, a comma-separated list of record ids, leaves those hulls' dates as yard_replay_Y.csv has them (Y1-025 has none
there).
"""

import csv
import sys
from pathlib import Path


def events_by_hull(path):
    """{record_id: {event: row}}; an event with no date is left out."""
    hulls = {}
    with open(path, newline='', encoding='utf-8') as handle:
        for row in csv.DictReader(handle):
            if row['date'] or row['date_earliest']:
                hulls.setdefault(row['record_id'], {})[row['event']] = row
    return hulls


def bound(row, end):
    """The earliest or the latest day an event's record allows."""
    return (row['date_latest'] if end == 'latest' else row['date_earliest']) or row['date']


def dates_for(events, rechecked, end):
    """The date columns of yard_replay_Y.csv that the run sets for one hull; the replay reads a stated contract or
    delivery date before an announcement or a report, so the column it does not use is left as it is."""
    start = 'signing' if 'signing' in events else 'announcement'
    order = ('acceptance', 'delivery', 'delivery_report') if rechecked else ('delivery', 'delivery_report')
    finish = next((e for e in order if e in events), None)
    columns = {}
    if start in events:
        columns['contract_date' if start == 'signing' else 'contract_announced_on'] = bound(events[start], end)
    if finish:
        columns['delivery_reported_on' if finish == 'delivery_report' else 'delivery_date'] = bound(events[finish], end)
    return columns


def main(records_path, base_events, checked_events, out_dir, skip=''):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(records_path, newline='', encoding='utf-8') as handle:
        reader = csv.DictReader(handle)
        fields, rows = reader.fieldnames, list(reader)
    runs = (
        ('earliest', base_events, False, 'earliest'),
        ('latest', base_events, False, 'latest'),
        ('rechecked_earliest', checked_events, True, 'earliest'),
        ('rechecked_latest', checked_events, True, 'latest'),
    )
    skipped = {k for k in skip.split(',') if k}
    for name, path, rechecked, end in runs:
        events = {k: v for k, v in events_by_hull(path).items() if k not in skipped}
        changed = 0
        with open(out_dir / f'yard_replay_Y_{name}.csv', 'w', newline='', encoding='utf-8') as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for row in rows:
                row = dict(row)
                if row['record_id'] in events:
                    new = dates_for(events[row['record_id']], rechecked, end)
                    changed += any(row[k] != v for k, v in new.items())
                    row.update(new)
                writer.writerow(row)
        print(f'{name}: {changed} hulls with dates other than in {Path(records_path).name}')


if __name__ == '__main__':
    main(*sys.argv[1:6])
