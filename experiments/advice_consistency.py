"""Compare the staffing advice on each project card with what the next shift does.

With the yard assistant on, automatic crews staff the projects at the start of each shift. The
project card tells the player what a project is waiting for, and whether the crews will provide
it. Before every shift this scan records the card's message for each active project, then runs
the shift and looks for four contradictions:

  architect-added      the card said "Awaiting a naval architect", and the crews assigned one
  specialist-added     the card asked for a project specialist, and the crews added every one missing
  promise-broken       the card said "Automatic crews join next shift", and no architect came
  crew-added           the card said "Awaiting crew assignment", and the crews assigned workers

Each would mean that the card asked the player to act on something the crews then did, or
promised staff that did not come. The scan also counts each kind of message, and checks that
"Awaiting a naval architect" appears only while every architect is busy on another project.

The player signs the first contract that can start and is forecast on time while fewer than two
projects are open, and hands finished vessels over. Nothing else is decided by hand.

The study in experiments/README.md uses 20 games of 45 days on Normal:
  python experiments/advice_consistency.py --seeds 1-20 --days 45 --out results/advice.json
"""

import argparse
import collections
import json
from pathlib import Path

from common import DEFAULT_GAME, game_version, load_game, open_projects, seed_list, write_json

CONTRADICTIONS = ('architect-added', 'specialist-added', 'promise-broken', 'crew-added')


def card_state(game, job):
    """What the card says before the shift, with the staffing it describes."""
    blocker = game.project_blocker(job)
    # The card's own rule for missing specialists: none are needed while the hull waits for launch.
    return dict(
        kind=blocker['kind'],
        text=blocker['text'],
        architect=job['engineer'],
        missing_specialists=dict(game._missing_project_specialists(job)),
        free_architects=game.free_engineers(),
    )


def contradiction(game, job, before, promise):
    """The contradiction between the card before the shift and the project after it, if any."""
    kind = before['kind']
    if kind == 'engineer' and job['engineer']:
        return 'architect-added'
    if kind == 'project_specialist' and not game._missing_project_specialists(job) and job['engineer']:
        return 'specialist-added'
    if kind == 'active' and promise in before['text'] and not job['engineer']:
        return 'promise-broken'
    if kind == 'crew' and job['workers']:
        return 'crew-added'
    return None


def scan(Game, seed, days, difficulty, promise, examples):
    game = Game.new_free_game(difficulty, seed)
    game.start_yard_assistant()
    messages, found = collections.Counter(), collections.Counter()
    architect_waits = architect_waits_with_free_architect = 0
    for _ in range(days):
        if game.session_finished or game.bankrupt:
            break
        if open_projects(game) < 2:
            for offer in list(game.offers):
                readiness = game.offer_readiness(offer['id'])
                if (
                    readiness
                    and not readiness.get('blockers')
                    and (readiness.get('slack') or 0) >= 0
                    and game.accept_offer(offer['id'])[0]
                ):
                    break
        for job in list(game.jobs):
            if not game.handover_blocker(job):
                game.deliver_job(job['id'])
        before = {job['id']: card_state(game, job) for job in game.jobs if job['status'] == 'active'}
        day = game.day
        game.advance_day()
        for job in game.jobs:
            if job['id'] not in before:
                continue
            state = before[job['id']]
            messages[state['kind']] += 1
            if state['kind'] == 'engineer':
                architect_waits += 1
                architect_waits_with_free_architect += state['free_architects'] > 0
            if problem := contradiction(game, job, state, promise):
                found[problem] += 1
                if len(examples[problem]) < 4:
                    examples[problem].append(dict(seed=seed, day=day, project=job['name'], message=state['text']))
    return dict(
        seed=seed,
        final_day=game.day,
        messages=dict(messages),
        contradictions=dict(found),
        architect_waits=architect_waits,
        architect_waits_with_free_architect=architect_waits_with_free_architect,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--seeds', default='1-20', help="seeds, such as '1-20' (default: %(default)s)")
    parser.add_argument('--days', type=int, default=45, help='days per game (default: %(default)s)')
    parser.add_argument('--difficulty', default='normal', help='(default: %(default)s)')
    parser.add_argument('--out', type=Path, help='write the results to this JSON file')
    parser.add_argument('--game', type=Path, default=DEFAULT_GAME, help='game launcher (default: the source tree)')
    args = parser.parse_args()
    module = load_game(args.game)
    # The card's promise, in the build's own words.
    promise = module.localized_text('project.auto_staffing')
    examples = collections.defaultdict(list)
    games = [scan(module.Game, seed, args.days, args.difficulty, promise, examples) for seed in seed_list(args.seeds)]
    messages, found = collections.Counter(), collections.Counter()
    for game in games:
        messages.update(game['messages'])
        found.update(game['contradictions'])
    result = dict(
        version=game_version(module),
        seeds=args.seeds,
        days=args.days,
        difficulty=args.difficulty,
        games=len(games),
        cards_checked=sum(messages.values()),
        messages=dict(messages.most_common()),
        contradictions={kind: found[kind] for kind in CONTRADICTIONS},
        architect_waits=sum(game['architect_waits'] for game in games),
        architect_waits_with_free_architect=sum(game['architect_waits_with_free_architect'] for game in games),
        examples=dict(examples),
        per_game=games,
    )
    print(f'{result["games"]} games of {args.days} days on {args.difficulty}: {result["cards_checked"]} cards checked')
    for kind, count in result['messages'].items():
        print(f'  {count:6d}  {kind}')
    print('Contradictions: ' + ', '.join(f'{kind} {count}' for kind, count in result['contradictions'].items()))
    print(
        f'Architect waits: {result["architect_waits"]}, '
        f'of which with an architect free: {result["architect_waits_with_free_architect"]}'
    )
    for kind, rows in examples.items():
        print(f'-- {kind}')
        for row in rows:
            print('   ', json.dumps(row))
    if args.out:
        write_json(args.out, result)


if __name__ == '__main__':
    main()
