"""Build the saved campaign that the face-validity reviewers play, and describe it.

The campaign is a Normal Free Play game with the yard assistant on, as a new Normal campaign starts in
the game. A scripted player takes the decisions the assistant leaves open, as in scripted_player.py,
except that it signs the most valuable offer whose forecast finishes on time, while fewer than
--max-jobs projects are open. The campaign is saved at the start of --day, before any decision of that
day, then loaded again and compared with the original. The script prints what the reviewer will find:
the projects and what each is waiting for, the offers and what stops them being signed, the staff and
the cash.

The reviewers' save is seed 7, day 189, early autumn:
  python experiments/review_save.py results/review/mondego.json
To open it in the game, copy it to ~/Mondego/mondego.json, start the game and choose Load game.
That replaces any manual save already there.
"""

import argparse
import importlib
import json
from pathlib import Path

from common import DEFAULT_GAME, game_version, load_game, write_json
from scripted_player import ScriptedPlayer, succeeded


class ValuePlayer(ScriptedPlayer):
    """The scripted player, signing the most valuable offer that is forecast to finish on time."""

    def sign_contract(self):
        game, best = self.game, None
        for offer in game.offers:
            readiness = game.offer_readiness(offer['id'])
            if not readiness or readiness.get('blockers') or readiness.get('slack') is None or readiness['slack'] < 0:
                continue
            if best is None or offer['price'] > best['price']:
                best = offer
        if best and succeeded(game.accept_offer(best['id'])):
            self.decisions['accept'] += 1


def describe(game, season_date):
    """What a reviewer sees on opening the save. It reads the campaign's attributes, as the interface does,
    and changes nothing."""
    season = season_date(game.day)[0]
    projects = []
    for job in game.jobs:
        blocker = game.project_blocker(job) or {}
        projects.append(
            dict(
                name=job['name'],
                refit=bool(job.get('refit')),
                stage=job['stage'],
                price=job['price'],
                due=job['due'],
                waiting_for=blocker.get('text'),
            )
        )
    offers = []
    for offer in game.offers:
        readiness = game.offer_readiness(offer['id']) or {}
        offers.append(
            dict(
                name=offer['name'],
                price=offer['price'],
                due=offer['due'],
                expires=offer['expires'],
                days_to_spare=readiness.get('slack'),
                cannot_sign_because=readiness.get('blockers') or [],
            )
        )
    late = [job for job in game.completed if job['delivered_day'] > job['due']]
    return dict(
        day=game.day,
        season=season,
        weather=game.weather,
        cash=round(game.cash),
        workers=game.workers,
        naval_architects=game.engineers,
        project_specialists=dict(game.project_specialists or {}),
        delivered=len(game.completed),
        delivered_late=len(late),
        projects=projects,
        offers=offers,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('out', type=Path, nargs='?', help='where to write the save (default: describe it only)')
    parser.add_argument('--seed', type=int, default=7, help='campaign seed (default: %(default)s)')
    parser.add_argument(
        '--day', type=int, default=189, help='day at whose start the game is saved (default: %(default)s)'
    )
    parser.add_argument('--difficulty', default='normal', help='difficulty (default: %(default)s)')
    parser.add_argument('--max-jobs', type=int, default=3, help='projects open at once (default: %(default)s)')
    parser.add_argument('--game', type=Path, default=DEFAULT_GAME, help='game launcher (default: the source tree)')
    args = parser.parse_args()
    module = load_game(args.game)
    season_date = importlib.import_module(module.Game.__module__.partition('.')[0] + '.weather').season_date
    game = module.Game.new_free_game(difficulty=args.difficulty, seed=args.seed)
    assert game.start_yard_assistant()[0], 'the yard assistant could not start'
    player = ValuePlayer(game, True, args.max_jobs, True)
    while game.day < args.day:
        result = player.play_day()
        assert result[0], f'the campaign stopped on day {game.day}: {result[1]}'
    summary = dict(
        version=game_version(module),
        seed=args.seed,
        difficulty=args.difficulty,
        decisions=dict(player.decisions),
        **describe(game, season_date),
    )
    if args.out:
        game.save(args.out)
        reloaded = module.Game.load(args.out)
        canonical = dict(sort_keys=True, ensure_ascii=False, separators=(',', ':'))
        assert json.dumps(reloaded.to_dict(), **canonical) == json.dumps(game.to_dict(), **canonical), (
            'the save does not load back to the same campaign'
        )
        write_json(args.out.with_suffix('.summary.json'), summary)
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
