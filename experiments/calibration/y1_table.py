"""One table of every replay specification of builder Y1 for the 15 scored hulls.

It reads the stored run folders written by replay_yard.py (results/replay_Y1_dates, replay_Y1_inprogress and
replay_Y1_d48) and gives, for each specification and at the first and last day of the date ranges where both were run:
the median ratio with its bootstrap interval, the share within a factor 1.5, the Spearman correlation with its
bootstrap interval, the mean absolute and root mean square errors, the leave-one-out sets that meet the agreement
criterion, and the agreement. It runs nothing.

  python experiments/calibration/y1_table.py OUT_DIR
"""

import csv
import json
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from y1_event_summary import subset_measures
from y1_robustness import robustness

REPOSITORY = Path(__file__).resolve().parents[2]
RESULTS = REPOSITORY / 'results'
HULLS = {f'Y1-{n:03d}' for n in (15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 26, 27, 28, 29, 30)}
D48 = 'replay_Y1_d48'

# (specification, decision, run folder(s) under results/: one, or the first and last day of the date ranges)
SPECIFICATIONS = (
    ('Simulation rules, decision 10 set-up: 18 workers, two positions', '10, 18', ('replay_Y1_dates/reference',)),
    (
        'Dates re-checked in open sources',
        '46',
        ('replay_Y1_dates/rechecked_earliest', 'replay_Y1_dates/rechecked_latest'),
    ),
    ('Hulls in the yard enter with their remaining work', '47', ('replay_Y1_inprogress/primary',)),
    (
        'The same, re-checked dates',
        '47',
        ('replay_Y1_inprogress/rechecked_earliest', 'replay_Y1_inprogress/rechecked_latest'),
    ),
    ("Builder's own order and delivery dates", '48', (f'{D48}/step1_earliest', f'{D48}/step1_latest')),
    ('Plus the crew transfer vessel', '48', (f'{D48}/step2_earliest', f'{D48}/step2_latest')),
    ('Plus four refits', '48', (f'{D48}/step3_earliest', f'{D48}/step3_latest')),
    ('Four building positions, 18 workers', '49', (f'{D48}/d49_pos4_earliest', f'{D48}/d49_pos4_latest')),
    ('Four positions, 30 workers', '49', (f'{D48}/d49_pos4_w30_earliest', f'{D48}/d49_pos4_w30_latest')),
    (
        'Workforce following the yearly hours',
        '50',
        (f'{D48}/d54_d50_hours_pos4_earliest', f'{D48}/d54_d50_hours_pos4_latest'),
    ),
    (
        'Workforce following the yearly employees',
        '50',
        (f'{D48}/d54_d50_employees_pos4_earliest', f'{D48}/d54_d50_employees_pos4_latest'),
    ),
    ('Yearly hours, two positions', '50', (f'{D48}/d54_d50_hours_pos2_earliest', f'{D48}/d54_d50_hours_pos2_latest')),
    ('Five-day week, 18 workers', '51', (f'{D48}/d51_a_week5_pos4_earliest', f'{D48}/d51_a_week5_pos4_latest')),
    (
        'Five-day week, yearly hours',
        '51',
        (f'{D48}/d54_d51_b_week5_hours_pos4_earliest', f'{D48}/d54_d51_b_week5_hours_pos4_latest'),
    ),
    (
        'Check: five-day week with the work unchanged',
        '51',
        (f'{D48}/d54_d51_c_week5_keep_hours_pos4_earliest', f'{D48}/d54_d51_c_week5_keep_hours_pos4_latest'),
    ),
    (
        'Yearly hours x national production share',
        '51',
        (f'{D48}/d54_d51_d_share_hours_pos4_earliest', f'{D48}/d54_d51_d_share_hours_pos4_latest'),
    ),
    (
        '2017-2018 at the 2019 workforce',
        '52',
        (f'{D48}/d54_d52_c1_hold2019_earliest', f'{D48}/d54_d52_c1_hold2019_latest'),
    ),
    (
        'Profile from the 2019-2025 records alone',
        '52',
        (f'{D48}/d54_d52_c2_from2019_earliest', f'{D48}/d54_d52_c2_from2019_latest'),
    ),
    (
        'Two-week closure from 21 March 2020',
        '52',
        (f'{D48}/d54_d52_d_closure0321_earliest', f'{D48}/d54_d52_d_closure0321_latest'),
    ),
    (
        'Two-week closure from 31 March 2020',
        '52',
        (f'{D48}/d54_d52_d_closure0331_earliest', f'{D48}/d54_d52_d_closure0331_latest'),
    ),
    (
        "Closure from 21 March, the year's work kept",
        '53',
        (f'{D48}/d54_d53_closure0321_keep_earliest', f'{D48}/d54_d53_closure0321_keep_latest'),
    ),
    (
        "Closure from 31 March, the year's work kept",
        '53',
        (f'{D48}/d54_d53_closure0331_keep_earliest', f'{D48}/d54_d53_closure0331_keep_latest'),
    ),
)


def measures(run):
    with open(RESULTS / run / 'hulls.csv', newline='', encoding='utf-8') as handle:
        rows = [h for h in csv.DictReader(handle) if h['scored'] == 'True']
    m = subset_measures(rows, HULLS, error_digits=None)
    r = robustness(RESULTS / run, HULLS)
    # The median ratio and the correlation keep the replay's two-decimal rounding of the raw values, as reported.
    return dict(m, spearman_ci95=r['spearman_ci95'], loo_met=r['leave_one_out']['sets_meeting_agreement'])


def whole(x):
    """Whole days, rounded once from the unrounded value, halves up."""
    return str(Decimal(repr(x)).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def two(x):
    """Two decimals, without a negative zero."""
    return f'{x:.2f}'.replace('-0.00', '0.00')


def joined(values):
    return ' / '.join(values)


def agreement_text(flags):
    if len(flags) == 1:
        return 'met' if flags[0] else 'not met'
    if all(flags):
        return 'met at both ends'
    if flags[0]:
        return 'first day only'
    if flags[1]:
        return 'last day only'
    return 'not met'


def table():
    out = []
    for label, decision, runs in SPECIFICATIONS:
        ms = [measures(run) for run in runs]
        out.append(
            dict(
                specification=label,
                decision=decision,
                median_ratio=joined(
                    f'{m["median_ratio"]:.2f} ({m["median_ratio_ci95"][0]:.2f}-{m["median_ratio_ci95"][1]:.2f})'
                    for m in ms
                ),
                within_1_5=joined(f'{round(100 * m["within_1_5"])} %' for m in ms),
                spearman=joined(
                    f'{two(m["spearman"])} ({two(m["spearman_ci95"][0])} to {two(m["spearman_ci95"][1])})' for m in ms
                ),
                mae_days=joined(whole(m['mean_absolute_error_days']) for m in ms),
                rmse_days=joined(whole(m['root_mean_square_error_days']) for m in ms),
                leave_one_out_met=joined(f'{m["loo_met"]} of {m["n"]}' for m in ms),
                agreement=agreement_text([m['agreement'] for m in ms]),
                runs=list(runs),
            )
        )
    return out


def main(out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = table()
    (out_dir / 'y1_replay_table.json').write_text(json.dumps(rows, indent=1) + '\n')
    fields = [k for k in rows[0] if k != 'runs']
    with open(out_dir / 'y1_replay_table.csv', 'w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)
    for r in rows:
        print(' | '.join(str(r[k]) for k in fields))


if __name__ == '__main__':
    main(*sys.argv[1:])
