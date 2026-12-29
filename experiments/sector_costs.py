"""The scheduling study's wages and cash against the structural business statistics of ship and boat building.

The model's prices and costs were not calibrated design by design. This script checks them at the
level of the whole yard against Eurostat's structural business statistics (dataset sbs_ovw_act,
https://doi.org/10.2908/SBS_OVW_ACT) for building of ships and floating structures (NACE C30.11) and
of pleasure and sporting boats (C30.12), in Portugal and the EU, 2021-2023, stored in
experiments/data/eurostat_shipbuilding.csv. It compares:

  - the wage of a production worker on a normal shift, per hour, with the employee benefits expense
    per hour worked by employees (wages and salaries plus the employer's social charges);
  - the study's wages as a share of the contract value of its 22 orders, with the employee benefits
    expense as a share of the sector's value of output;
  - the cash the yard kept, as a share of the contract value, with the sector's gross operating rate
    (gross operating surplus over turnover), both before and after the berth investment;
  - the study's workforce with the persons employed per enterprise.

The yard's figures are means over the runs of one rule and berth count in every starting season of
the scheduling study (Section 7.2), read from the experiment folders. The comparison checks orders of
magnitude, not a calibration: the sector's output includes repair yards' and subcontractors' work, its
operating surplus is before depreciation, and the study's runs end with the last delivery.

  summary.json    the yard's figures, the sector's range for each country and activity, and the version

  python experiments/sector_costs.py results/sector_costs --results results --rule edd --berths 3
"""

import argparse
import csv
import statistics
from importlib import import_module
from pathlib import Path

from common import DEFAULT_GAME, game_version, load_game, write_json

DATA = Path(__file__).resolve().parent / 'data' / 'eurostat_shipbuilding.csv'
ACTIVITIES = {'C3011': 'building of ships and floating structures', 'C3012': 'building of pleasure and sporting boats'}


def sector_ranges(path=DATA):
    """For each country and activity, the lowest and highest value of each indicator over the years."""
    values = {}
    with open(path, newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            values.setdefault((row['geo'], row['nace_r2'], row['indicator']), {})[row['year']] = float(row['value'])
    out = {}
    for (geo, nace, indicator), by_year in values.items():
        entry = out.setdefault(geo, {}).setdefault(nace, {})
        entry[indicator] = dict(min=min(by_year.values()), max=max(by_year.values()), years=sorted(by_year))
    for geo, activities in out.items():
        for nace, entry in activities.items():
            # The labour share of output, from the expense and the value of output of the same year.
            pairs = [
                values[(geo, nace, 'EXPN_SAL_BEN_MEUR')][year] / values[(geo, nace, 'VAL_OUT_MEUR')][year]
                for year in values.get((geo, nace, 'EXPN_SAL_BEN_MEUR'), {})
                if year in values.get((geo, nace, 'VAL_OUT_MEUR'), {})
            ]
            if pairs:
                entry['labour_share_of_output_pct'] = dict(
                    min=round(100 * min(pairs), 1), max=round(100 * max(pairs), 1)
                )
    return out


def yard_figures(results, game_path, rule, berths):
    """Mean wages, contract value, cash flow and berth investment of the study's runs of one case."""
    module = load_game(game_path)
    package = module.Game.__module__.split('.')[0]
    shifts = import_module(package + '.catalogs.policies').SHIFTS
    hours = import_module(package + '.catalogs.scheduling').CRANE_SHIFT_HOURS
    runs, portfolios = [], []
    paths = sorted(Path(results).glob('seasonal_scheduling/*/*/runs.csv'))
    seasons = [path.parents[1].name for path in paths]
    if len(seasons) != len(set(seasons)):
        raise SystemExit(f'{results}/seasonal_scheduling holds two runs of one season; keep one experiment_* folder')
    for path in paths:
        with open(path, newline='', encoding='utf-8-sig') as f:
            runs += [r for r in csv.DictReader(f) if r['rule'] == rule and r['berths'] == str(berths)]
        values = {}
        with open(path.with_name('portfolio.csv'), newline='', encoding='utf-8-sig') as f:
            for row in csv.DictReader(f):
                values[row['seed']] = values.get(row['seed'], 0.0) + float(row['price_eur'])
        portfolios.append(values)
    # The starting seasons share each replication's orders, so every season's portfolio is the same.
    if any(p != portfolios[0] for p in portfolios):
        raise SystemExit('the starting seasons do not share their portfolios')
    values = portfolios[0] if portfolios else {}
    if not runs:
        raise SystemExit(f'no runs of {rule} with {berths} berths under {results}/seasonal_scheduling')
    mean = lambda key: statistics.fmean(float(r[key]) for r in runs)  # noqa: E731
    contract = statistics.fmean(values[r['seed']] for r in runs)
    wages, cash, berth = mean('wages_eur'), mean('cash_flow_without_subsidies_eur'), mean('berth_investment_eur')
    return dict(
        runs=len(runs),
        rule=rule,
        berths=berths,
        wage_per_worker_day_eur=shifts['normal']['wage'],
        shift_hours=hours['normal'],
        wage_per_hour_eur=round(shifts['normal']['wage'] / hours['normal'], 2),
        workers=round(mean('wages_eur') / (shifts['normal']['wage'] * mean('observation_days'))),
        contract_value_eur=round(contract),
        wages_eur=round(wages),
        wages_share_of_contract_value_pct=round(100 * wages / contract, 1),
        cash_kept_share_pct=round(100 * cash / contract, 1),
        cash_kept_before_berth_investment_share_pct=round(100 * (cash + berth) / contract, 1),
    ), module


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('out', type=Path)
    parser.add_argument('--results', type=Path, default=Path('results'), help='folder of the experiment runs')
    parser.add_argument('--rule', default='edd', choices=('fifo', 'edd', 'slack'))
    parser.add_argument('--berths', type=int, default=3, choices=(2, 3, 4))
    parser.add_argument('--game', default=str(DEFAULT_GAME))
    args = parser.parse_args(argv)
    yard, module = yard_figures(args.results, args.game, args.rule, args.berths)
    sector = sector_ranges()
    summary = dict(
        version=game_version(module),
        source='Eurostat, sbs_ovw_act, https://doi.org/10.2908/SBS_OVW_ACT',
        yard=yard,
        sector=sector,
        activities=ACTIVITIES,
    )
    args.out.mkdir(parents=True, exist_ok=True)
    write_json(args.out / 'summary.json', summary)

    def span(entry, digits=1):
        return f'{entry["min"]:.{digits}f} to {entry["max"]:.{digits}f}' if entry else 'n/a'

    print(
        f'yard ({yard["rule"]}, {yard["berths"]} berths, {yard["runs"]} runs): wage {yard["wage_per_hour_eur"]} € an hour '
        f'({yard["wage_per_worker_day_eur"]} € a {yard["shift_hours"]}-hour shift), {yard["workers"]} workers, '
        f'wages {yard["wages_share_of_contract_value_pct"]} % of the contract value, cash kept '
        f'{yard["cash_kept_share_pct"]} % ({yard["cash_kept_before_berth_investment_share_pct"]} % before the berth investment)'
    )
    for geo in sorted(sector):
        for nace in sorted(sector[geo]):
            e = sector[geo][nace]
            print(
                f'{geo:10s} {nace}: labour cost {span(e.get("EXPN_SAL_BEN_HW_EUR"), 2)} € an hour, '
                f'labour {span(e.get("labour_share_of_output_pct"))} % of output, '
                f'gross operating rate {span(e.get("GOR_PC"))} %, '
                f'{span(e.get("EMP_ENT_NR"), 0)} persons per enterprise'
            )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
