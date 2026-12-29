"""Compare the delivery forecast on each signed contract with the day the vessel was delivered.

Before a contract is signed, its card forecasts the delivery day by running the model forward
from a copy of the yard (`offer_readiness`), and colours the forecast: green when the vessel is
forecast to finish on time with nothing missing, amber when it is on time but something is
missing (a material on order, a specialist, a trial crew) or the margin is thin, and red when it
is forecast to finish after its due day. The forecast leaves out random events, such as supplier
delays, crane breakdowns and accidents, that the campaign itself then draws.

This script plays whole campaigns with the scripted player of `scripted_player.py`. For every
contract the player signs, it records the forecast and its colour on the signing day; once the
vessel is handed over, it adds the delivery day and the days the project spent waiting, by
reason (the project's own duration trace). After --days the player stops signing and plays on
until every signed vessel is delivered, so that no contract is cut off by the end of the game.

This checks the model against itself, not against a real yard.

The paper's forecast figure (120 games, as in experiments/README.md):
  python experiments/forecast_accuracy.py results/forecast --difficulties easy,normal,hard,expert --seeds 1-30
"""

import argparse
import csv
import json
import multiprocessing
import statistics
import sys
from pathlib import Path

from common import DEFAULT_GAME, game_version, load_game, open_projects, seed_list, write_json
from scripted_player import ScriptedPlayer, succeeded

COLOURS = {'ready': 'green', 'warning': 'amber', 'late': 'red', 'blocked': 'red'}
WAIT_REASONS = ('materials', 'crane_wait', 'team', 'halt')

_STATE = {}


class RecordingPlayer(ScriptedPlayer):
    """The scripted player, noting the forecast of every contract it signs."""

    def __init__(self, *args):
        super().__init__(*args)
        self.signed, self.signing = {}, True

    def sign_contract(self):
        if not self.signing:
            return
        game = self.game
        for offer in list(game.offers):
            readiness = game.offer_readiness(offer['id'])
            if self.careful and (not readiness or readiness.get('slack') is None or readiness['slack'] < 0):
                continue
            if readiness and not readiness.get('blockers') and succeeded(game.accept_offer(offer['id'])):
                self.decisions['accept'] += 1
                self.signed[offer['id']] = dict(
                    signed_day=game.day,
                    due=offer['due'],
                    forecast=readiness['delivery_day'],
                    colour=COLOURS[readiness['readiness_risk']],
                    refit=bool(offer.get('refit')),
                    type=offer['type'],
                    price=round(offer['price']),
                )
                return


def _game(task):
    game_path, difficulty, seed, days, extra_days, max_jobs = task
    if not _STATE:
        _STATE['module'] = load_game(game_path)
    game = _STATE['module'].Game.new_free_game(difficulty=difficulty, seed=seed)
    assert game.start_yard_assistant()[0], 'the yard assistant could not start'
    player = RecordingPlayer(game, True, max_jobs, False)
    end = 'all delivered'
    for day in range(days + extra_days):
        if day == days:
            player.signing = False
        if day >= days and not open_projects(game):
            break
        result = player.play_day()
        if not result[0]:
            end = f'stopped on day {game.day}: {result[1]}'
            break
    else:
        end = 'out of days'
    rows = []
    for job in game.completed:
        signed = player.signed.get(job['id'])
        if signed is None:
            continue
        stored = job.get('signed_projection') or {}
        assert stored.get('delivery_day', signed['forecast']) == signed['forecast'], (difficulty, seed, job['id'])
        waits = game.job_duration_report(job)['days']
        rows.append(
            dict(
                difficulty=difficulty,
                seed=seed,
                id=job['id'],
                **signed,
                delivered=job['delivered_day'],
                **{f'wait_{key}': waits.get(key, 0) for key in WAIT_REASONS},
            )
        )
    signed_open = [job['id'] for job in game.jobs] + [entry['job']['id'] for entry in getattr(game, 'design_queue', ())]
    open_jobs = [ident for ident in signed_open if ident in player.signed]
    return dict(
        difficulty=difficulty,
        seed=seed,
        end=end,
        last_day=game.day,
        signed=len(player.signed),
        delivered=len(rows),
        undelivered=len(open_jobs),
    ), rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('out', type=Path, help='directory for contracts.csv and summary.json')
    parser.add_argument('--seeds', default='1-20', help="seeds, such as '1,2' or '1-20' (default: %(default)s)")
    parser.add_argument(
        '--difficulties', default='easy,normal,hard,expert', help='comma-separated (default: %(default)s)'
    )
    parser.add_argument('--days', type=int, default=200, help='days on which the player signs (default: %(default)s)')
    parser.add_argument(
        '--extra-days', type=int, default=200, help='further days to deliver what was signed (default: %(default)s)'
    )
    parser.add_argument('--max-jobs', type=int, default=2, help='projects open at once (default: %(default)s)')
    parser.add_argument('--jobs', type=int, default=multiprocessing.cpu_count(), help='worker processes')
    parser.add_argument('--game', default=str(DEFAULT_GAME), help='game launcher or single-file release')
    args = parser.parse_args(argv)
    tasks = [
        (args.game, difficulty, seed, args.days, args.extra_days, args.max_jobs)
        for difficulty in args.difficulties.split(',')
        for seed in seed_list(args.seeds)
    ]
    with multiprocessing.Pool(args.jobs) as pool:
        results = pool.map(_game, tasks)
    games = [game for game, _ in results]
    rows = [row for _, chunk in results for row in chunk]
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / 'contracts.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with (args.out / 'games.jsonl').open('w', encoding='utf-8') as f:
        f.writelines(json.dumps(game) + '\n' for game in games)
    summary = {}
    for colour in ('green', 'amber', 'red'):
        group = [r for r in rows if r['colour'] == colour]
        errors = [r['delivered'] - r['forecast'] for r in group]
        summary[colour] = dict(
            contracts=len(group),
            late=sum(r['delivered'] > r['due'] for r in group),
            mean_error=round(statistics.fmean(errors), 2) if errors else None,
            mean_absolute_error=round(statistics.fmean(abs(e) for e in errors), 2) if errors else None,
        )
    errors = [r['delivered'] - r['forecast'] for r in rows]
    summary['all'] = dict(
        contracts=len(rows),
        late=sum(r['delivered'] > r['due'] for r in rows),
        mean_error=round(statistics.fmean(errors), 2),
        median_error=statistics.median(errors),
        mean_absolute_error=round(statistics.fmean(abs(e) for e in errors), 2),
        within_5_days=sum(abs(e) <= 5 for e in errors),
    )
    _STATE.setdefault('module', load_game(args.game))
    write_json(
        args.out / 'summary.json',
        dict(
            version=game_version(_STATE['module']),
            options={k: str(v) for k, v in vars(args).items()},
            games=len(games),
            undelivered=sum(g['undelivered'] for g in games),
            games_not_finished=[g for g in games if g['end'] != 'all delivered'],
            by_colour=summary,
        ),
    )
    for key, value in summary.items():
        print(f'{key:6s} {value}')
    print(
        f'undelivered {sum(g["undelivered"] for g in games)}; games not finished: '
        f'{sum(g["end"] != "all delivered" for g in games)} of {len(games)}'
    )
    return 0


if __name__ == '__main__':
    sys.exit(main())
