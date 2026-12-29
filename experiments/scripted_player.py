"""Play whole campaigns with a scripted player that takes only the decisions the assistant leaves open.

Each day the player:
  - signs the first contract that can start, while fewer than --max-jobs projects are open
    (with --careful, only contracts whose forecast finishes on time);
  - hires a naval architect when a project has none and every architect is busy;
  - assigns or hires the project specialists a project is missing;
  - accepts refit survey findings;
  - hires the trial crew members a sea trial is waiting for;
  - hands finished vessels over.
With --assistant off it also assigns architects and workers and buys stage materials, which the
assistant's automatic crews and purchasing otherwise do.

For each game, OUT/games.jsonl (or standard output without OUT) gets the final day, cash, deliveries,
late deliveries and their average delay, late penalties, average contract value, reputation, the
environment, safety and maintenance scores, inspection fines, the decisions taken, the reasons the
projects waited most often, and why the game ended. OUT/summary.json adds totals per difficulty.

The commands of experiments/README.md, 200-day games on seeds 1 to 30 with the assistant on:
  python experiments/scripted_player.py results/player --difficulties easy,normal,hard,expert --seeds 1-30
  python experiments/scripted_player.py results/careful --difficulties easy,normal,hard,expert --seeds 1-30 --careful
On Hard and Expert the assistant is off by default; this player switches it on.
"""

import argparse
import collections
import json
import statistics
import traceback
from pathlib import Path

from common import DEFAULT_GAME, game_version, load_game, open_projects, seed_list, write_json


def succeeded(result):
    """Actions return (ok, message); a few return a bare value."""
    return bool(result) and (result[0] if isinstance(result, tuple) else True)


class ScriptedPlayer:
    def __init__(self, game, assistant, max_jobs, careful):
        self.game, self.assistant, self.max_jobs, self.careful = game, assistant, max_jobs, careful
        self.decisions, self.waits = collections.Counter(), collections.Counter()

    def sign_contract(self):
        game = self.game
        for offer in list(game.offers):
            readiness = game.offer_readiness(offer['id'])
            if self.careful and (not readiness or readiness.get('slack') is None or readiness['slack'] < 0):
                continue
            if readiness and not readiness.get('blockers') and succeeded(game.accept_offer(offer['id'])):
                self.decisions['accept'] += 1
                return

    def staff(self, job):
        game, job_id = self.game, job['id']
        if not job.get('engineer') and not game.free_engineers():
            if succeeded(game.hire_engineer(job_id)):
                self.decisions['hire_architect'] += 1
        elif not job.get('engineer') and not self.assistant and succeeded(game.assign_engineer(job_id)):
            self.decisions['assign_architect'] += 1
        if not self.assistant and game.free_workers():
            if succeeded(game.assign_workers(job_id, game.free_workers())):
                self.decisions['assign_workers'] += 1
        staffing = game.project_staffing(job) or {}
        for role, count in (staffing.get('missing') or {}).items():
            for _ in range(count):
                if not game.free_project_specialists(role):
                    if succeeded(game.hire_project_specialist(role, job_id)):
                        self.decisions['hire_specialist'] += 1
                elif succeeded(game.assign_project_specialist(job_id, role)):
                    self.decisions['assign_specialist'] += 1

    def play_day(self):
        game = self.game
        if open_projects(game) < self.max_jobs:
            self.sign_contract()
        for job in list(game.jobs):
            job_id = job['id']
            self.staff(job)
            if game.refit_scope_decision(job) and succeeded(game.respond_refit_survey(job_id, True)):
                self.decisions['refit_scope'] += 1
            blocker = game.project_blocker(job) or {}
            if blocker.get('kind') == 'trial_crew':
                for role in (game.trial_crew_status(job) or {}).get('missing') or ():
                    if succeeded(game.hire_trial_crew(role)):
                        self.decisions['hire_trial_crew'] += 1
            if not self.assistant and blocker.get('kind') == 'materials':
                if succeeded(game.buy_stage_materials(job_id)):
                    self.decisions['buy_materials'] += 1
            if job in game.jobs and not game.handover_blocker(job):
                if succeeded(game.deliver_job(job_id)):
                    self.decisions['deliver'] += 1
            elif job in game.jobs:
                self.waits[blocker.get('kind')] += 1
        return game.advance_day()


def play(Game, difficulty, seed, args):
    game = Game.new_free_game(difficulty=difficulty, seed=seed)
    assistant = args.assistant == 'on'
    if assistant:
        assert game.start_yard_assistant()[0], 'the yard assistant could not start'
    player = ScriptedPlayer(game, assistant, args.max_jobs, args.careful)
    end = 'ran out of days'
    for _ in range(args.days):
        try:
            result = player.play_day()
        except Exception:
            print(traceback.format_exc(), flush=True)
            end = 'exception'
            break
        if not result[0]:
            end = f'stopped on day {game.day}: {result[1]} / {game.operation_stop_reason()}'
            break
    delays = [job['delivered_day'] - job['due'] for job in game.completed if job['delivered_day'] > job['due']]
    return dict(
        difficulty=difficulty,
        seed=seed,
        day=game.day,
        cash=round(game.cash),
        delivered=len(game.completed),
        late=len(delays),
        mean_delay_of_late=round(statistics.fmean(delays), 2) if delays else 0,
        late_penalties=round(sum(job.get('penalty', 0) for job in game.completed)),
        mean_contract_value=round(statistics.fmean(job['price'] for job in game.completed)) if game.completed else 0,
        reputation=round(game.reputation, 1),
        environment=round(game.environment_score, 1),
        safety=round(game.safety_score, 1),
        maintenance=round(game.maintenance, 1),
        fines=game.inspection['fines'],
        end=end,
        decisions=dict(player.decisions),
        most_frequent_waits=player.waits.most_common(4),
    )


def totals(rows):
    """Totals per difficulty, as reported in the balance tables."""
    groups = collections.defaultdict(list)
    for row in rows:
        groups[row['difficulty']].append(row)
    summary = {}
    for difficulty, games in groups.items():
        delivered, late = sum(g['delivered'] for g in games), sum(g['late'] for g in games)
        delay_days = sum(g['mean_delay_of_late'] * g['late'] for g in games)
        summary[difficulty] = dict(
            games=len(games),
            delivered=delivered,
            late=late,
            mean_delay_of_late=round(delay_days / late, 2) if late else 0,
            late_penalties=sum(g['late_penalties'] for g in games),
            reputation_range=[min(g['reputation'] for g in games), max(g['reputation'] for g in games)],
            cash_range=[min(g['cash'] for g in games), max(g['cash'] for g in games)],
            fines=sum(g['fines'] for g in games),
            full_length=sum(g['end'] == 'ran out of days' for g in games),
        )
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('out', type=Path, nargs='?', help='directory for the results (default: print only)')
    parser.add_argument('--seeds', default='1-5', help="seeds, such as '1,2' or '1-5' (default: %(default)s)")
    parser.add_argument('--difficulties', default='normal', help='comma-separated (default: %(default)s)')
    parser.add_argument('--days', type=int, default=200, help='days per game (default: %(default)s)')
    parser.add_argument(
        '--assistant', choices=('on', 'off'), default='on', help='switch the yard assistant on (default: %(default)s)'
    )
    parser.add_argument('--max-jobs', type=int, default=2, help='projects open at once (default: %(default)s)')
    parser.add_argument('--careful', action='store_true', help='sign only contracts forecast to finish on time')
    parser.add_argument('--game', type=Path, default=DEFAULT_GAME, help='game launcher (default: the source tree)')
    args = parser.parse_args()
    module = load_game(args.game)
    rows = []
    games_log = None
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        games_log = open(args.out / 'games.jsonl', 'w', encoding='utf-8')
    for difficulty in args.difficulties.split(','):
        for seed in seed_list(args.seeds):
            row = play(module.Game, difficulty, seed, args)
            rows.append(row)
            print(json.dumps(row), flush=True)
            if games_log:
                games_log.write(json.dumps(row) + '\n')
    summary = totals(rows)
    print(f'\nTotals, assistant {args.assistant}' + (', careful player' if args.careful else ''))
    for difficulty, total in summary.items():
        print(
            f'{difficulty:7s} {total["games"]} games: delivered {total["delivered"]}, late {total["late"]} '
            f'(mean delay {total["mean_delay_of_late"]} days), penalties €{total["late_penalties"]:,}, '
            f'reputation {total["reputation_range"][0]}-{total["reputation_range"][1]}, '
            f'cash €{total["cash_range"][0]:,}-€{total["cash_range"][1]:,}, fines {total["fines"]}'
        )
    if games_log:
        games_log.close()
        write_json(
            args.out / 'summary.json',
            {'version': game_version(module), 'options': {k: str(v) for k, v in vars(args).items()}, 'totals': summary},
        )


if __name__ == '__main__':
    main()
