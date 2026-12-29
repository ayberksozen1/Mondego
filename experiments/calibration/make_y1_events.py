"""Build experiments/data/yard_replay_Y1_events.csv from yard_replay_Y.csv.

One row per hull of the Y1 replay window and event. Dates already in yard_replay_Y.csv are copied with their
precision; events the records do not give (signing, trial-ready, first trial, acceptance) are left empty for
re-checking. Nothing in yard_replay_Y.csv is changed.

The committed events file also holds the re-checked dates, entered by hand (column recheck_note). Write a new build
elsewhere, or it replaces them:

usage: python experiments/calibration/make_y1_events.py experiments/data/yard_replay_Y.csv
       results/replay_Y1/hulls.csv results/replay_Y1/base_events.csv
"""

import calendar
import csv
import sys

src, hulls_csv, out = sys.argv[1:4]
records = {r['record_id']: r for r in csv.DictReader(open(src, encoding='utf-8'))}
hulls = list(csv.DictReader(open(hulls_csv, encoding='utf-8')))
# Dates the notes of yard_replay_Y.csv give only to the month (set to the 15th there), read record by record.
MONTH_ONLY = {
    ('Y1-005', 'delivery'),
    ('Y1-009', 'delivery'),
    ('Y1-014', 'delivery'),
    ('Y1-020', 'delivery'),
    ('Y1-021', 'delivery'),
    ('Y1-030', 'delivery'),
    ('Y1-030', 'launch'),
    ('Y1-030', 'construction_start'),
    ('Y1-026', 'construction_start'),
    ('Y1-026', 'launch'),
    ('Y1-016', 'contractual_delivery'),
    ('Y1-018', 'contractual_delivery'),
    ('Y1-019', 'contractual_delivery'),
    ('Y1-020', 'contractual_delivery'),
}
EVENTS = [
    ('signing', 'contract_date', None),
    ('announcement', 'contract_announced_on', None),
    ('construction_start', 'start_date', 'start_event'),
    ('launch', 'launch_date', None),
    ('trial_ready', None, None),
    ('first_trial', None, None),
    ('delivery', 'delivery_date', 'delivery_event'),
    ('acceptance', None, None),
    ('delivery_report', 'delivery_reported_on', None),
    ('contractual_delivery', 'contractual_delivery_date', None),
]
cols = [
    'record_id',
    'scored_in_decision_10',
    'event',
    'event_as_recorded',
    'date',
    'date_earliest',
    'date_latest',
    'precision',
    'basis',
    'source_url',
    'quote',
    'checked_by_author',
    'record_sources',
]
with open(out, 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerow(cols)
    for h in hulls:
        r = records[h['record_id']]
        for event, field, label in EVENTS:
            date = r.get(field, '') if field else ''
            lo = hi = date
            precision = 'day' if date else ''
            if date and (h['record_id'], event) in MONTH_ONLY:
                y, m = int(date[:4]), int(date[5:7])
                lo, hi = f'{y:04d}-{m:02d}-01', f'{y:04d}-{m:02d}-{calendar.monthrange(y, m)[1]:02d}'
                precision = 'month'
            basis = ''
            if date:
                basis = 'publication date of the report' if event in ('announcement', 'delivery_report') else 'stated'
            w.writerow(
                [
                    h['record_id'],
                    h['scored'],
                    event,
                    r.get(label, '') if label else '',
                    date,
                    lo,
                    hi,
                    precision,
                    basis,
                    '',
                    '',
                    'no',
                    r['announcement_urls'] if event in ('announcement', 'delivery_report') else r['source_urls'],
                ]
            )
print('wrote', out, len(hulls), 'hulls')
