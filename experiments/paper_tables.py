"""Every number of the paper's scheduling results, from the experiment folders, in one run.

The scheduling commands of experiments/README.md write results/<scenario>/<season>/experiment_*/.
This script reads them and writes paper_tables.json and a readable paper_tables.txt:

  season       mean lateness per order by rule, berths and starting season (Supplementary Figure S7), and the
               paired differences between starting seasons;
  rules        rule against rule, berth against berth: lateness, project margin, share of orders
               late, longest delay, makespan, and the slipway, berth and crane use;
  admission    where the time goes: days from an order's arrival to its admission to the slipway,
               and from admission to delivery, by rule;
  variants     the robustness variants against the study (Table 4) and their season effects;
  weather      the weather's two effects, held crane lifts and slower work, taken apart;
  wind_limits  the marine rules with strong wind from 40, 50 and 60 km/h;
  deep         a portfolio with deep hulls, on 8- and 6-hour shifts, with the marine rules off and on.

A replication is one seed. Its four starting seasons share the orders, the productivity draws
and one weather sequence through the year, so they are not independent: every interval below
takes the seed as the unit (the mean over the seasons where seasons are pooled; n = 30) and is
a 95 % t interval. Scenarios that are missing are skipped.

  python experiments/paper_tables.py results
"""

import argparse
import csv
import glob
import json
import statistics as st
from pathlib import Path

from intervals import t95

SEASONS = ('spring', 'summer', 'autumn', 'winter')
RULES = ('fifo', 'edd', 'slack')
BERTHS = ('2', '3', '4')
VARIANTS = (
    ('study', 'seasonal_scheduling'),
    ('marine', 'seasonal_metocean'),
    ('arrivals_x2', 'seasonal_arrivals_x2'),
    ('arrivals_x3', 'seasonal_arrivals_x3'),
    ('arrivals_x4', 'seasonal_arrivals_x4'),
    ('arrivals_x5', 'seasonal_arrivals_x5'),
    ('weather_years', 'seasonal_weather_years'),
    ('marine_weather_years', 'seasonal_metocean_weather_years'),
    ('marine_waves', 'seasonal_metocean_waves'),
    ('rotterdam', 'seasonal_rotterdam'),
    ('genoa', 'seasonal_genoa'),
    ('weather_loss_x2', 'seasonal_weather_loss_x2'),
    ('marine_trial_ittc', 'seasonal_metocean_trial_ittc'),
    ('slipways3', 'seasonal_slipways3'),
    ('one_station', 'seasonal_one_station'),
    ('durations_x133', 'seasonal_durations_x133'),
    ('mixed', 'seasonal_mixed'),
    ('mixed_marine', 'seasonal_mixed_metocean'),
    ('shift_gusts', 'seasonal_shift_gusts'),
    ('marine_shift_gusts', 'seasonal_metocean_shift_gusts'),
)


def _order_key(order):
    return order['seed'], order['rule'], order['berths'], order['id']


def ci(values):
    # A run that ran out of cash has no run length; its other measures count.
    values = [v for v in values if v is not None]
    mean = st.fmean(values)
    return [round(mean, 3), round(t95(len(values)) * st.stdev(values) / len(values) ** 0.5, 3)]


def load(root, scenario, name='runs.csv'):
    data = {}
    for season in SEASONS:
        files = sorted(glob.glob(str(root / scenario / season / 'experiment_*' / name)))
        if not files:
            return None
        if len(files) > 1:
            raise SystemExit(f'{root / scenario / season} holds {len(files)} runs; keep one experiment_* folder')
        rows = list(csv.DictReader(open(files[0], encoding='utf-8-sig')))
        data[season] = rows
    return data


def index(data):
    return {s: {(r['seed'], r['rule'], r['berths']): r for r in rows} for s, rows in data.items()}


def value(row, key):
    return float(row[key]) if row[key] not in ('', None) else None


def by_seed(idx, rule, berths, key='mean_late_days', seasons=SEASONS):
    """One value per seed: the mean over the given seasons."""
    seeds = sorted({k[0] for k in idx[SEASONS[0]]}, key=int)
    values = [[value(idx[s][(sd, rule, berths)], key) for s in seasons] for sd in seeds]
    return [None if None in v else st.fmean(v) for v in values]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('results', type=Path)
    args = parser.parse_args(argv)
    root, out, lines = args.results, {}, []

    def say(text):
        lines.append(text)
        print(text)

    runs = {key: load(root, scenario) for key, scenario in VARIANTS}
    runs.update(
        {
            key: load(root, scenario)
            for key, scenario in (
                ('weather_holds', 'seasonal_weather_holds'),
                ('weather_pace', 'seasonal_weather_pace'),
                ('weather_none', 'seasonal_weather_none'),
                ('marine_wind40', 'seasonal_metocean_wind40'),
                ('marine_wind60', 'seasonal_metocean_wind60'),
                ('deep', 'seasonal_deep'),
                ('deep_marine', 'seasonal_deep_metocean'),
                ('deep_short', 'seasonal_deep_short'),
                ('deep_short_marine', 'seasonal_deep_short_metocean'),
            )
        }
    )
    runs = {k: v for k, v in runs.items() if v}
    idx = {k: index(v) for k, v in runs.items()}
    out['incomplete'] = {
        k: sum(r['outcome'] != 'complete' for rows in v.values() for r in rows) for k, v in runs.items()
    }
    say(f'Runs that did not deliver every order: {out["incomplete"]}')
    study = idx['study']

    # Supplementary Figure S7: lateness by season, rule and berths, and season contrasts.
    fig5 = {s: {f'{r}_{b}': ci(by_seed(study, r, b, seasons=(s,))) for r in RULES for b in BERTHS} for s in SEASONS}
    out['figure5'] = fig5
    say('\nMean lateness per order (days), seed as unit:')
    for r in RULES:
        for b in BERTHS:
            say(
                f'  {r:5s} {b}  '
                + '  '.join(f'{s} {fig5[s][f"{r}_{b}"][0]:6.1f} ± {fig5[s][f"{r}_{b}"][1]:.1f}' for s in SEASONS)
            )
    contrasts = {}
    for first, second in (
        ('winter', 'summer'),
        ('spring', 'summer'),
        ('autumn', 'summer'),
        ('winter', 'spring'),
        ('winter', 'autumn'),
        ('autumn', 'spring'),
    ):
        contrasts[f'{first}-{second}'] = {
            r: ci(
                [
                    st.fmean(
                        a - b
                        for a, b in zip(
                            [value(study[first][(sd, r, bb)], 'mean_late_days') for bb in BERTHS],
                            [value(study[second][(sd, r, bb)], 'mean_late_days') for bb in BERTHS],
                        )
                    )
                    for sd in sorted({k[0] for k in study['spring']}, key=int)
                ]
            )
            for r in RULES
        }
    out['season_contrasts'] = contrasts
    say(
        'Season contrasts, mean over berths: '
        + '; '.join(
            f'{k}: ' + ', '.join(f'{r} {v[0]:+.2f} ± {v[1]:.2f}' for r, v in d.items()) for k, d in contrasts.items()
        )
    )

    # Rules and berths.
    rules = {}
    for key in ('mean_late_days', 'project_margin_eur'):
        rules[key] = {}
        for b in BERTHS:
            for r in RULES:
                rules[key][f'{r}_{b}'] = ci(by_seed(study, r, b, key))
                if r != 'fifo':
                    rules[key][f'{r}_{b}_minus_fifo_2'] = ci(
                        [x - y for x, y in zip(by_seed(study, r, b, key), by_seed(study, 'fifo', '2', key))]
                    )
            rules[key][f'slack_minus_edd_{b}'] = ci(
                [x - y for x, y in zip(by_seed(study, 'slack', b, key), by_seed(study, 'edd', b, key))]
            )
        for r in RULES:
            rules[key][f'{r}_third_berth'] = ci(
                [y - x for x, y in zip(by_seed(study, r, '2', key), by_seed(study, r, '3', key))]
            )
            rules[key][f'{r}_fourth_berth'] = ci(
                [y - x for x, y in zip(by_seed(study, r, '3', key), by_seed(study, r, '4', key))]
            )
    for key in ('slipway_utilization_pct', 'berth_utilization_pct', 'crane_utilization_pct', 'total_duration_days'):
        rules[key] = {f'{r}_{b}': ci(by_seed(study, r, b, key)) for r in RULES for b in BERTHS}
    by_season_slack_edd = {
        s: [
            min(fig5[s][f'slack_{b}'][0] - fig5[s][f'edd_{b}'][0] for b in BERTHS),
            max(fig5[s][f'slack_{b}'][0] - fig5[s][f'edd_{b}'][0] for b in BERTHS),
        ]
        for s in SEASONS
    }
    rules['slack_minus_edd_range_by_season'] = by_season_slack_edd
    out['rules'] = rules
    say('\nRules and berths (seed as unit):')
    for key in ('mean_late_days', 'project_margin_eur'):
        say(
            f'  {key}: '
            + '; '.join(f'{k} {v[0]:+.1f} ± {v[1]:.1f}' for k, v in rules[key].items() if 'minus' in k or 'berth' in k)
        )
    say('  slack minus EDD by season (min, max over berths): ' + str(by_season_slack_edd))
    for key in ('slipway_utilization_pct', 'berth_utilization_pct', 'crane_utilization_pct', 'total_duration_days'):
        say(f'  {key}: ' + ', '.join(f'{k} {v[0]:.1f}' for k, v in rules[key].items()))

    # Orders: admission wait, time in the yard, share late, longest delay.
    orders = load(root, 'seasonal_scheduling', 'orders.csv')
    if orders:
        adm = {}
        for r in RULES:
            for b in BERTHS:
                # Orders a run that ran out of cash never delivered have no admission or delivery day.
                rows = [
                    o for s in SEASONS for o in orders[s] if o['rule'] == r and o['berths'] == b and o['delivery_day']
                ]
                wait = [int(o['accepted_day']) - int(o['arrival_day']) for o in rows]
                inside = [int(o['delivery_day']) - int(o['accepted_day']) for o in rows]
                late = [int(o['late_days']) for o in rows]
                # The longest delay of each run: one run per starting season and seed.
                per_case = {}
                for s in SEASONS:
                    for o in orders[s]:
                        if o['rule'] == r and o['berths'] == b and o['delivery_day']:
                            per_case.setdefault((s, o['seed']), []).append(int(o['late_days']))
                adm[f'{r}_{b}'] = dict(
                    wait=round(st.fmean(wait), 2),
                    in_yard=round(st.fmean(inside), 2),
                    late_pct=round(100 * sum(x > 0 for x in late) / len(late), 1),
                    max_late_mean=round(st.fmean(max(v) for v in per_case.values()), 1),
                )
        out['admission'] = adm
        say('\nAdmission wait and time in the yard (days per order):')
        for k, v in adm.items():
            say(f'  {k}: {v}')

    # Robustness variants (Table 4) and season effects under each.
    table5 = {}
    for key, _ in VARIANTS:
        if key not in idx:
            continue
        v = idx[key]
        row = dict(
            slipway_pct=round(
                st.fmean(
                    by_seed(v, r, b, 'slipway_utilization_pct')[i] for r in RULES for b in BERTHS for i in range(30)
                ),
                1,
            )
        )
        for r in RULES:
            row[f'{r}_3'] = ci(by_seed(v, r, '3'))
        row['edd_third_berth'] = ci([y - x for x, y in zip(by_seed(v, 'edd', '2'), by_seed(v, 'edd', '3'))])
        row['edd_fourth_berth'] = ci([y - x for x, y in zip(by_seed(v, 'edd', '3'), by_seed(v, 'edd', '4'))])
        best = order = 0
        for s in SEASONS:
            for sd in sorted({k[0] for k in v[s]}, key=int):
                for b in BERTHS:
                    late = {r: value(v[s][(sd, r, b)], 'mean_late_days') for r in RULES}
                    best += late['edd'] <= min(late.values())
                    order += late['edd'] < late['fifo'] < late['slack']
        row.update(edd_least_late=best, full_order=order, cases=len(v['spring']) // 9 * 4 * 3)
        row['winter_minus_summer_edd'] = ci(
            [
                st.fmean(
                    a - b
                    for a, b in zip(
                        [value(v['winter'][(sd, 'edd', bb)], 'mean_late_days') for bb in BERTHS],
                        [value(v['summer'][(sd, 'edd', bb)], 'mean_late_days') for bb in BERTHS],
                    )
                )
                for sd in sorted({k[0] for k in v['spring']}, key=int)
            ]
        )
        row['slack_minus_edd_3'] = ci([x - y for x, y in zip(by_seed(v, 'slack', '3'), by_seed(v, 'edd', '3'))])
        row['fifo_minus_edd_3'] = ci([x - y for x, y in zip(by_seed(v, 'fifo', '3'), by_seed(v, 'edd', '3'))])
        if key != 'study':
            row['minus_study'] = {
                f'{r}_{b}': ci([y - x for x, y in zip(by_seed(study, r, b), by_seed(v, r, b))])
                for r in RULES
                for b in BERTHS
            }
        for metric in (
            'sea_trials',
            'trial_weather_wait_days',
            'trial_weather_hold_days',
            'trial_tide_hold_days',
            'launch_tide_closed_job_days',
            'launch_tide_busy_job_days',
            'crane_wind_wait_job_days',
        ):
            row[metric] = round(st.fmean(value(r_, metric) for rows in runs[key].values() for r_ in rows), 3)
        row['trial_wait_by_season'] = {
            s: round(st.fmean(value(r_, 'trial_weather_wait_days') for r_ in runs[key][s]), 2) for s in SEASONS
        }
        table5[key] = row
    out['variants'] = table5
    say('\nVariants (seed as unit):')
    for key, row in table5.items():
        say(
            f'  {key:21s} slipway {row["slipway_pct"]}% | 3 berths F/E/S {row["fifo_3"][0]:.1f} / {row["edd_3"][0]:.1f} / '
            f'{row["slack_3"][0]:.1f} | EDD least late {row["edd_least_late"]} of {row["cases"]}, order {row["full_order"]} | '
            f'EDD 3rd {row["edd_third_berth"][0]:+.1f} ± {row["edd_third_berth"][1]:.1f}, 4th {row["edd_fourth_berth"][0]:+.1f} ± '
            f'{row["edd_fourth_berth"][1]:.1f} | winter-summer EDD {row["winter_minus_summer_edd"][0]:+.2f} ± '
            f'{row["winter_minus_summer_edd"][1]:.2f} | slack-EDD {row["slack_minus_edd_3"][0]:.1f}, FIFO-EDD {row["fifo_minus_edd_3"][0]:.1f}'
            f' | wind-held job-days {row["crane_wind_wait_job_days"]:.2f} | trials {row["sea_trials"]:.1f}, wait {row["trial_weather_wait_days"]:.2f}'
            f', tide holds {row["trial_tide_hold_days"]}, launch tide closed {row["launch_tide_closed_job_days"]}, busy {row["launch_tide_busy_job_days"]}'
        )
        if 'minus_study' in row:
            say(
                '      minus study: '
                + ', '.join(f'{k} {v[0]:+.2f} ± {v[1]:.2f}' for k, v in row['minus_study'].items())
            )
    if 'marine_weather_years' in idx and 'marine' in idx:
        out['marine_weather_years_minus_marine'] = {
            f'{r}_{b}': ci(
                [y - x for x, y in zip(by_seed(idx['marine'], r, b), by_seed(idx['marine_weather_years'], r, b))]
            )
            for r in RULES
            for b in BERTHS
        }
        say(
            '  marine weather years minus marine: '
            + ', '.join(f'{k} {v[0]:+.2f} ± {v[1]:.2f}' for k, v in out['marine_weather_years_minus_marine'].items())
        )

    # Variants compared with a reference: the wave hindcast with the marine rules, and two other
    # ports' weather with the study.
    for key, reference in (('marine_waves', 'marine'), ('rotterdam', 'study'), ('genoa', 'study')):
        if key in idx and reference in idx:
            out[f'{key}_minus_{reference}'] = {
                f'{r}_{b}': ci([y - x for x, y in zip(by_seed(idx[reference], r, b), by_seed(idx[key], r, b))])
                for r in RULES
                for b in BERTHS
            }
            say(
                f'  {key} minus {reference}: '
                + ', '.join(f'{k} {v[0]:+.2f} ± {v[1]:.2f}' for k, v in out[f'{key}_minus_{reference}'].items())
            )

    # The weather's two effects.
    if all(k in idx for k in ('weather_holds', 'weather_pace', 'weather_none')):
        weather = {}
        for key in ('study', 'weather_holds', 'weather_pace'):
            weather[f'{key}_minus_none'] = {
                r: ci(
                    [
                        st.fmean(
                            y - x
                            for x, y in zip(
                                [by_seed(idx['weather_none'], r, b)[i] for b in BERTHS],
                                [by_seed(idx[key], r, b)[i] for b in BERTHS],
                            )
                        )
                        for i in range(30)
                    ]
                )
                for r in RULES
            }
        for key in ('study', 'weather_holds', 'weather_pace', 'weather_none'):
            weather[f'{key}_winter_minus_summer'] = {
                r: ci(
                    [
                        st.fmean(
                            value(idx[key]['winter'][(sd, r, b)], 'mean_late_days')
                            - value(idx[key]['summer'][(sd, r, b)], 'mean_late_days')
                            for b in BERTHS
                        )
                        for sd in sorted({k[0] for k in idx[key]['spring']}, key=int)
                    ]
                )
                for r in RULES
            }
        out['weather'] = weather
        say(
            '\nWeather effects, mean over berths and seasons: '
            + '; '.join(
                f'{k}: ' + ', '.join(f'{r} {v[0]:+.2f} ± {v[1]:.2f}' for r, v in d.items()) for k, d in weather.items()
            )
        )

    # Wind limits under the marine rules.
    if all(k in idx for k in ('marine_wind40', 'marine', 'marine_wind60')):
        wind = {}
        for key, limit in (('marine_wind40', 40), ('marine', 50), ('marine_wind60', 60)):
            v = idx[key]
            wind[str(limit)] = dict(
                edd_3=ci(by_seed(v, 'edd', '3')),
                fifo_3=ci(by_seed(v, 'fifo', '3')),
                minus_marine50={
                    r: ci(
                        [
                            st.fmean(
                                y - x
                                for x, y in zip(
                                    [by_seed(idx['marine'], r, b)[i] for b in BERTHS],
                                    [by_seed(v, r, b)[i] for b in BERTHS],
                                )
                            )
                            for i in range(30)
                        ]
                    )
                    for r in RULES
                },
                wind_held_job_days=round(
                    st.fmean(value(r_, 'crane_wind_wait_job_days') for rows in runs[key].values() for r_ in rows), 2
                ),
                trial_wait=round(
                    st.fmean(value(r_, 'trial_weather_wait_days') for rows in runs[key].values() for r_ in rows), 2
                ),
                winter_minus_summer_edd=ci(
                    [
                        st.fmean(
                            value(v['winter'][(sd, 'edd', b)], 'mean_late_days')
                            - value(v['summer'][(sd, 'edd', b)], 'mean_late_days')
                            for b in BERTHS
                        )
                        for sd in sorted({k[0] for k in v['spring']}, key=int)
                    ]
                ),
            )
            best = sum(
                min(RULES, key=lambda r: (value(v[s][(sd, r, b)], 'mean_late_days'), r != 'edd')) == 'edd'
                for s in SEASONS
                for sd in sorted({k[0] for k in v[s]}, key=int)
                for b in BERTHS
            )
            wind[str(limit)]['edd_least_late'] = best
        out['wind_limits'] = wind
        say('\nWind limits (marine rules): ' + json.dumps(wind))

    # Deep hulls.
    if all(k in idx for k in ('deep', 'deep_marine', 'deep_short', 'deep_short_marine')):
        deep = {}
        for off, on, label in (('deep', 'deep_marine', '8h'), ('deep_short', 'deep_short_marine', '6h')):
            deep[label] = dict(
                off_3={r: ci(by_seed(idx[off], r, '3')) for r in RULES},
                on_minus_off={
                    f'{r}_{b}': ci([y - x for x, y in zip(by_seed(idx[off], r, b), by_seed(idx[on], r, b))])
                    for r in RULES
                    for b in BERTHS
                },
                **{
                    m: round(st.fmean(value(r_, m) for rows in runs[on].values() for r_ in rows), 3)
                    for m in (
                        'launch_tide_closed_job_days',
                        'launch_tide_busy_job_days',
                        'trial_tide_hold_days',
                        'sea_trials',
                        'trial_weather_wait_days',
                    )
                },
                edd_least_late=sum(
                    min(RULES, key=lambda r: (value(idx[on][s][(sd, r, b)], 'mean_late_days'), r != 'edd')) == 'edd'
                    for s in SEASONS
                    for sd in sorted({k[0] for k in idx[on][s]}, key=int)
                    for b in BERTHS
                ),
            )
        if orders:
            deep_orders = load(root, 'seasonal_deep_short_metocean', 'orders.csv')
            deep_off_orders = load(root, 'seasonal_deep_short', 'orders.csv')
            if deep_orders and deep_off_orders:
                # An order is paired with the same order of the run without the marine rules in the same season.
                off = {(s, *_order_key(o)): o for s in SEASONS for o in deep_off_orders[s]}
                by_type = {}
                for s in SEASONS:
                    for o in deep_orders[s]:
                        if not (o['late_days'] and off[(s, *_order_key(o))]['late_days']):
                            continue
                        d = int(o['late_days']) - int(off[(s, *_order_key(o))]['late_days'])
                        by_type.setdefault(o['vessel_type'], []).append(d)
                deep['6h_on_minus_off_by_vessel'] = {k: round(st.fmean(v), 2) for k, v in sorted(by_type.items())}
        out['deep'] = deep
        say('\nDeep hulls: ' + json.dumps(deep))

    (root / 'paper_tables.json').write_text(json.dumps(out, indent=1) + '\n', encoding='utf-8')
    (root / 'paper_tables.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
