"""Labour shares and series savings of the design catalogue, against published shipyard data.

The model gives every design four production stages, each with its work content in labour-unit
shifts: hull, propulsion, outfitting, and testing and delivery. This script reads the catalogue,
without running a campaign, and reports how each design splits its work:

  designs.csv     per design: market group, length, the share of the work in the hull stage, in
                  propulsion and outfitting together, and in testing and delivery; the ratio of
                  propulsion and outfitting to hull; and the share of the total work saved on the
                  second and third ship of a series;
  summary.json    the same by market group and for the whole catalogue (minimum, median and maximum),
                  with the published values it is compared with and the game version.

The published values are those of Zuniga Roque (2019), who recorded the worked hours of thirty ships
built at one European shipyard by cost centre: hull 54 to 67 % of the labour and outfitting 22 to
38 %, so that outfitting took 0.37 to 0.55 times the hull hours, rising with the ship's complexity;
and series curves in which the n-th ship needs a share 1 - a ln(n) of the hours of the first, with
a = 0.073 and 0.157 for two of the yard's series and 0.1483 for the curve of OECD (2007) used in the
compensated-gross-tonnage coefficients. Those ships are chemical tankers and container ships, far
larger and simpler than the model's small craft, so the comparison bounds the model's split rather
than calibrates it.

  python experiments/labour_shares.py results/labour_shares
"""

import argparse
import csv
import math
import statistics
from importlib import import_module
from pathlib import Path

from common import DEFAULT_GAME, game_version, load_game, write_json

# Zuniga Roque (2019), A systematic approach to measure shipbuilding productivity, MSc thesis,
# Instituto Superior Técnico, Lisbon: Table 1.16 and Figures 1.22 to 1.24.
PUBLISHED = dict(
    source='Zuniga Roque (2019), thirty chemical tankers and container ships built at one European shipyard',
    hull_share=(0.54, 0.67),
    outfitting_share=(0.22, 0.38),
    outfitting_to_hull=(0.37, 0.55),
    series_slopes={'series A': 0.073, 'series D': 0.157, 'OECD (2007)': 0.1483},
)


def _series_saving(slope, ship):
    """The share of the first ship's hours saved on the given ship of a series, for 1 - a ln(n)."""
    return slope * math.log(ship)


def design_rows(module):
    """One row per design of the catalogue with its split of work and its series savings."""
    package = module.Game.__module__.split('.')[0]
    vessels = import_module(package + '.catalogs.vessels')
    reuse = import_module(package + '.catalogs.engineering')._SERIES_REUSE
    rows = []
    for key, boat in vessels.BOAT_TYPES.items():
        hull, propulsion, outfitting, testing = (stage['effort'] for stage in boat['stages'])
        total = hull + propulsion + outfitting + testing
        saved = [(hull * reuse[n][0] + outfitting * reuse[n][1]) / total for n in (1, 2)]
        rows.append(
            dict(
                key=key,
                group=vessels.vessel_role(key),
                length_m=boat['length'],
                total_effort=total,
                hull_share=round(hull / total, 4),
                outfitting_share=round((propulsion + outfitting) / total, 4),
                testing_share=round(testing / total, 4),
                outfitting_to_hull=round((propulsion + outfitting) / hull, 4),
                second_ship_saving=round(saved[0], 4),
                third_ship_saving=round(saved[1], 4),
            )
        )
    return rows


def _spread(values):
    return dict(min=round(min(values), 3), median=round(statistics.median(values), 3), max=round(max(values), 3))


def summarise(rows):
    """Minimum, median and maximum of each measure, by market group and for the catalogue."""
    measures = (
        'hull_share',
        'outfitting_share',
        'testing_share',
        'outfitting_to_hull',
        'second_ship_saving',
        'third_ship_saving',
    )
    groups = {'all': rows}
    for row in rows:
        groups.setdefault(row['group'], []).append(row)
    return {
        name: dict(designs=len(members), **{m: _spread([r[m] for r in members]) for m in measures})
        for name, members in groups.items()
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('out', type=Path, nargs='?', help='directory for the results (default: print only)')
    parser.add_argument('--game', type=Path, default=DEFAULT_GAME, help='game launcher (default: the source tree)')
    args = parser.parse_args(argv)
    module = load_game(args.game)
    rows = design_rows(module)
    summary = summarise(rows)
    published = dict(
        PUBLISHED,
        series_savings={
            name: dict(second=round(_series_saving(a, 2), 3), third=round(_series_saving(a, 3), 3))
            for name, a in PUBLISHED['series_slopes'].items()
        },
    )
    for name, values in summary.items():
        print(
            f'{name:8s} {values["designs"]:2d} designs: hull {values["hull_share"]["median"]:.2f}, '
            f'propulsion and outfitting {values["outfitting_share"]["median"]:.2f}, '
            f'ratio {values["outfitting_to_hull"]["min"]:.2f}-{values["outfitting_to_hull"]["max"]:.2f} '
            f'(median {values["outfitting_to_hull"]["median"]:.2f}); '
            f'series saving {values["second_ship_saving"]["median"]:.3f} and {values["third_ship_saving"]["median"]:.3f}'
        )
    low, high = published['outfitting_to_hull']
    print(f'published: outfitting to hull {low}-{high}; series savings {published["series_savings"]}')
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        with (args.out / 'designs.csv').open('w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        write_json(
            args.out / 'summary.json',
            dict(game_version=game_version(module), catalogue=summary, published=published),
        )


if __name__ == '__main__':
    main()
