"""Play long headless games that call the player actions with plausible random arguments.

Each day a simple player keeps the projects moving: it signs a ready offer while fewer than two
projects are open, staffs projects when automatic crews are off, buys missing stage materials,
requests drawing reviews, reworks failed acceptance and delivers finished vessels. On top of that
it calls random player actions (public `Game` methods that can refuse with `False, message`).
Their arguments come from the live game (project, offer, case and shipment ids) and from the
string constants each action compares against. After every call it checks the bookkeeping, and
every day it checks that the main read-only views still work. Every 15 days the game is saved,
loaded and compared field by field.

Findings, written once per kind, action and message to OUT/issues.jsonl:
  exception            an action or view raised an error
  view-exception       a read-only view raised an error
  invariant            an impossible value: cash or stock not a number or negative stock, a
                       negative debt or worker count, a score outside 0-100, progress beyond
                       the work content of the stage, or duplicate ids
  refused-but-changed  an action refused but still changed the campaign (sampled in 2 % of calls)
  save-roundtrip       a saved and reloaded game differs from the original
  advance-refused      the day could not advance
  game-over            bankruptcy, closure or the end of a timed session

The run is deterministic for a given build and options. OUT/summary.json lists each game.

The random spending usually bankrupts the yard within 50 to 120 days, so the fuzz covers the first
months of a campaign; scripted_player.py plays whole campaigns. A game that ends early is reported
as game-over and the next one starts.

Example, the configuration in experiments/README.md (a few seconds):
  python experiments/action_fuzz.py results/fuzz --seeds 1,2 --difficulties normal,hard --days 220
"""

import argparse
import ast
import collections
import copy
import inspect
import json
import math
import random
import re
import tempfile
import textwrap
import traceback
from pathlib import Path

from common import DEFAULT_GAME, game_version, load_game, seed_list, write_json

# Actions that would end the experiment's control over the session.
SKIPPED_ACTIONS = {'advance_day', 'save', 'load', 'cancel_job', 'start_yard_assistant'}
# Spending is rare when cash runs low, and actions that undo progress are rare at all times.
SPENDING = (
    'buy_',
    'build_',
    'order_',
    'hire',
    'start_research',
    'plant_',
    'install_',
    'upgrade_',
    'expand_',
    'staff_training',
    'start_safety_training',
    'sign_',
    'open_term_deposit',
    'set_guards',
    'request_series',
    'service_',
    'plan_maintenance',
    'clean_zone',
    'start_paint_outsource',
    'paid_survey',
    'set_safety_expert',
    'assign_research_engineers',
    'set_salary',
    'reserve_',
)
HARMFUL = (
    'dismiss_',
    'release_',
    'postpone_job',
    'cancel_',
    'set_rush',
    'close_term_deposit',
    'set_auto_crew',
    'transfer_specialist',
    'set_assistant_task',
)
SCORES = ('reputation', 'environment_score', 'worker_satisfaction', 'safety_score', 'maintenance_score')
NUMBERS = {
    'delta': (1, 2, -1, 3),
    'count': (1, 2, 3),
    'days': (30, 60, 90, 180),
    'amount': (10000, 50000, 200000),
    'volume': (200, 500, 1000),
    'limit': (0, 500, 5000, 50000),
    'fee': (0, 1000, 5000),
    'extra_days': (1, 3, 7),
    'quantity': (10, 100, 1000),
    'first_quantity': (5, 50, 500),
    'lot_size': (100, 1000),
    'total': (1000, 10000),
}
VIEWS = (
    lambda g: g.today_actions(limit=20),
    lambda g: g.first_delivery_step(),
    lambda g: [g.offer_readiness(o['id']) for o in g.offers],
    lambda g: [g.project_blocker(j) for j in g.jobs],
    lambda g: [g.handover_blocker(j) for j in g.jobs],
    lambda g: [g.engineering_view(j) for j in g.jobs],
    lambda g: g.financial_condition(),
    lambda g: g.daily_cost(),
)


def string_constants(function):
    """Identifier-like string constants in a function's source: likely values for its arguments."""
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(function)))
    except (OSError, TypeError, SyntaxError):
        return []
    found = {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and 1 < len(node.value) < 40
        and re.fullmatch(r'[a-z][a-z0-9_\-]*', node.value)
    }
    return sorted(found)


# Actions that refuse by returning another action's result, so their own source holds no `return False,`.
DELEGATING_ACTIONS = frozenset(
    ('buy_crane_spare', 'expand_waste_station', 'inspect_hull', 'inspect_job', 'repair_hull', 'upgrade_waste_recycling')
)


def player_actions(Game):
    """Public methods that can refuse, with their signatures and string constants."""
    actions = {}
    for name in dir(Game):
        if name.startswith('_') or name in SKIPPED_ACTIONS:
            continue
        function = getattr(Game, name)
        if not callable(function) or isinstance(
            inspect.getattr_static(Game, name), (staticmethod, classmethod, property)
        ):
            continue
        try:
            source = inspect.getsource(function)
        except (OSError, TypeError):
            continue
        if name in DELEGATING_ACTIONS or 'return False,' in source or 'return (False,' in source:
            actions[name] = (inspect.signature(function), string_constants(function))
    return actions


def state_keys(game):
    keys = set()
    for attribute in (
        'support_buildings',
        'upgrades',
        'green',
        'shop_levels',
        'inventory',
        'buildings',
        'admin_staff',
        'project_specialists',
        'trial_crew',
        'zones',
        'leadership_modes',
        'backup_roles',
        'stock_thresholds',
        'yard_capacity_levels',
    ):
        value = getattr(game, attribute, None)
        if isinstance(value, dict):
            keys.update(key for key in value if isinstance(key, str))
    return sorted(keys)


def argument(game, rng, parameter, constants, keys):
    """A plausible value for one parameter of a player action."""
    jobs = [job['id'] for job in game.jobs]
    if parameter in ('job_id', 'source_id', 'target_id'):
        return rng.choice(jobs) if jobs and rng.random() < 0.95 else 9999
    if parameter == 'offer_id':
        return rng.choice([offer['id'] for offer in game.offers]) if game.offers else 9999
    if parameter == 'case_id':
        cases = [case.get('id') for case in (game.labor_disputes or []) if isinstance(case, dict)]
        return rng.choice(cases) if cases else 1
    if parameter == 'shipment_id':
        ids = [shipment.get('id') for shipment in game.shipments if isinstance(shipment, dict)]
        return rng.choice(ids) if ids else 1
    if parameter == 'origin_id':
        done = [job.get('id') for job in (game.completed or []) if isinstance(job, dict)]
        return rng.choice(done) if done else 1
    if parameter in ('enabled', 'assigned', 'assign', 'crane', 'purchases', 'crew'):
        return rng.random() < 0.5
    if parameter in ('expected_quote', 'expected_order', 'expected_payment', 'forcing'):
        return None
    if parameter in ('skip_crew', 'skip_orders'):
        return ()
    if parameter in ('day', 'inspected_day'):
        return game.day + rng.choice((0, 1, 3, 7, 20))
    if parameter == 'contract_due':
        job = game._job(jobs[0]) if jobs else None
        return job['due'] if job else game.day + 10
    if parameter == 'proposed_due':
        job = game._job(jobs[0]) if jobs else None
        return (job['due'] if job else game.day + 10) + rng.choice((1, 5, 15))
    if parameter == 'revision':
        return rng.choice((0, 1, game.day))
    if parameter in (*NUMBERS, 'grade') and not constants:
        return rng.choice(NUMBERS.get(parameter, (1, 2, 5)))
    choices = constants + keys if rng.random() < 0.3 else (constants or keys)
    return rng.choice(choices) if choices else 'x'


class ActionFuzzer:
    def __init__(self, args):
        self.args = args
        self.module = load_game(args.game)
        self.Game = self.module.Game
        self.actions = player_actions(self.Game)
        args.out.mkdir(parents=True, exist_ok=True)
        self.log = open(args.out / 'issues.jsonl', 'w', encoding='utf-8')
        self.counts, self.seen = collections.Counter(), set()

    def record(self, kind, context, detail):
        last_line = detail.strip().splitlines()[-1][:120] if detail else ''
        self.counts[kind] += 1
        signature = (kind, context.get('action'), last_line)
        if signature in self.seen:
            return
        self.seen.add(signature)
        self.log.write(json.dumps({'kind': kind, **context, 'detail': detail}, default=str) + '\n')
        self.log.flush()
        print(f'[{kind}] {context} {last_line[:200]}', flush=True)

    def call(self, context, function, *args, **kwargs):
        try:
            return function(*args, **kwargs)
        except Exception:
            self.record('exception', context, traceback.format_exc())
            return None

    def check_invariants(self, game, context):
        problems = []
        if not isinstance(game.cash, (int, float)) or not math.isfinite(game.cash):
            problems.append(f'cash {game.cash!r}')
        if getattr(game, 'debt', 0) < -0.01:
            problems.append(f'debt {game.debt}')
        for key, value in game.inventory.items():
            if isinstance(value, (int, float)) and (value < -1e-6 or not math.isfinite(value)):
                problems.append(f'stock {key}={value}')
        for name in SCORES:
            value = getattr(game, name, None)
            if isinstance(value, (int, float)) and not (-1e-6 <= value <= 100 + 1e-6):
                problems.append(f'{name}={value}')
        if game.workers < 0 or game.engineers < 0:
            problems.append(f'workers {game.workers} engineers {game.engineers}')
        try:
            if game.free_workers() < 0:
                problems.append(f'free workers {game.free_workers()}')
        except Exception:
            problems.append('free_workers raised: ' + traceback.format_exc().splitlines()[-1])
        for job in game.jobs:
            progress = job.get('progress')
            # Progress counts the work units done in the current stage, up to that stage's work content.
            stages = game.project_stages(job)
            content = stages[job['stage']]['effort'] if job['stage'] < len(stages) else 0.0
            if isinstance(progress, (int, float)) and not (-1e-9 <= progress <= content + 1e-4):
                problems.append(f'job {job["id"]} progress {progress}')
            if job.get('workers', 0) < 0:
                problems.append(f'job {job["id"]} workers {job["workers"]}')
        ids = [job['id'] for job in game.jobs] + [offer['id'] for offer in game.offers]
        if len(ids) != len(set(ids)):
            problems.append(f'duplicate ids {sorted(ids)}')
        for problem in problems:
            self.record('invariant', context, problem)

    def check_views(self, game, context):
        for index, view in enumerate(VIEWS):
            try:
                view(game)
            except Exception:
                self.record('view-exception', {**context, 'view': index}, traceback.format_exc())

    def keep_projects_moving(self, game, context, rng):
        call = self.call
        if len(game.jobs) < 2:
            for offer in list(game.offers):
                readiness = call({**context, 'action': 'offer_readiness'}, game.offer_readiness, offer['id'])
                if (
                    readiness
                    and not readiness.get('blockers')
                    and (readiness.get('slack') is None or readiness['slack'] >= 0 or rng.random() < 0.2)
                ):
                    result = call({**context, 'action': 'accept_offer'}, game.accept_offer, offer['id'])
                    if result and result[0]:
                        break
        for job in list(game.jobs):
            job_id, here = job['id'], {**context, 'job': job['type']}
            if not game.crew_automation_active():
                if not job.get('engineer'):
                    call({**here, 'action': 'assign_engineer'}, game.assign_engineer, job_id)
                free = call({**here, 'action': 'free_workers'}, game.free_workers)
                if free:
                    call({**here, 'action': 'assign_workers'}, game.assign_workers, job_id, free)
            blocker = call({**here, 'action': 'project_blocker'}, game.project_blocker, job) or {}
            if blocker.get('kind') == 'materials':
                call({**here, 'action': 'buy_stage_materials'}, game.buy_stage_materials, job_id)
            if call({**here, 'action': 'drawing_blocker'}, game.drawing_blocker, job):
                call({**here, 'action': 'request_drawing_review'}, game.request_drawing_review, job_id)
            if job['status'] == 'ready':
                view = call({**here, 'action': 'engineering_view'}, game.engineering_view, job) or {}
                if view.get('can_rework'):
                    call({**here, 'action': 'rework_job'}, game.rework_job, job_id)
            if job in game.jobs and not call({**here, 'action': 'handover_blocker'}, game.handover_blocker, job):
                call({**here, 'action': 'deliver_job'}, game.deliver_job, job_id)

    def play(self, seed, difficulty, assistant):
        args = self.args
        rng = random.Random(seed * 1000 + len(difficulty))
        game = self.Game.new_free_game(difficulty=difficulty, seed=seed)
        if assistant:
            game.start_yard_assistant()
        base = {'seed': seed, 'difficulty': difficulty, 'assistant': assistant}
        names = sorted(self.actions)
        used = collections.Counter()
        with tempfile.TemporaryDirectory() as temporary:
            save_path = Path(temporary) / 'save.json'
            for _ in range(args.days):
                context = {**base, 'day': game.day}
                self.keep_projects_moving(game, context, rng)
                keys = state_keys(game)
                weights = [
                    (
                        0.15
                        if name.startswith(HARMFUL)
                        else 0.05
                        if name.startswith(SPENDING) and game.cash < 250000
                        else 1.0
                    )
                    for name in names
                ]
                for _ in range(args.actions):
                    name = rng.choices(names, weights)[0]
                    signature, constants = self.actions[name]
                    kwargs = {}
                    for parameter_name, parameter in signature.parameters.items():
                        if parameter_name == 'self' or parameter.kind in (
                            parameter.VAR_POSITIONAL,
                            parameter.VAR_KEYWORD,
                        ):
                            continue
                        if parameter.default is not parameter.empty and rng.random() < 0.5:
                            continue
                        kwargs[parameter_name] = argument(game, rng, parameter_name, constants, keys)
                    here = {**context, 'action': name, 'args': repr(kwargs)[:200]}
                    before = copy.deepcopy(game.to_dict()) if rng.random() < 0.02 else None
                    result = self.call(here, getattr(game, name), **kwargs)
                    used[name] += 1
                    if isinstance(result, tuple) and len(result) == 2 and not result[0] and before is not None:
                        after = game.to_dict()
                        changed = [key for key in after if after.get(key) != before.get(key) and key != 'log']
                        if changed:
                            self.record(
                                'refused-but-changed', here, f'fields changed: {changed[:10]} msg={result[1]!r:.120}'
                            )
                    self.check_invariants(game, here)
                self.check_views(game, context)
                result = self.call({**context, 'action': 'advance_day'}, game.advance_day)
                if game.bankrupt or game.inspection['closed'] or game.session_finished:
                    self.record(
                        'game-over',
                        context,
                        f'bankrupt={game.bankrupt} closed={game.inspection["closed"]} finished={game.session_finished}',
                    )
                    break
                if result is not None and not result[0]:
                    self.record('advance-refused', context, str(result[1])[:300])
                    break
                self.check_invariants(game, {**context, 'action': 'after advance_day'})
                if args.roundtrip_every and game.day % args.roundtrip_every == 0:
                    try:
                        game.save(save_path)
                        original, reloaded = game.to_dict(), self.Game.load(save_path).to_dict()
                        if original != reloaded:
                            differ = sorted(
                                key for key in set(original) | set(reloaded) if original.get(key) != reloaded.get(key)
                            )
                            self.record('save-roundtrip', context, f'fields differ: {differ[:12]}')
                    except Exception:
                        self.record('exception', {**context, 'action': 'save/load'}, traceback.format_exc())
        summary = {
            **base,
            'final_day': game.day,
            'cash': round(game.cash),
            'jobs': len(game.jobs),
            'delivered': len(game.completed),
            'actions_used': len(used),
        }
        print('GAME', json.dumps(summary), flush=True)
        return summary

    def run(self):
        args = self.args
        print(f'{len(self.actions)} player actions', flush=True)
        games = []
        for difficulty in args.difficulties.split(','):
            for seed in seed_list(args.seeds):
                # 'mixed' alternates: the assistant is on for odd seeds.
                assistant = {'on': True, 'off': False}.get(args.assistant, seed % 2 == 1)
                try:
                    games.append(self.play(seed, difficulty, assistant))
                except Exception:
                    self.record('fatal', {'seed': seed, 'difficulty': difficulty}, traceback.format_exc())
        summary = {
            'version': game_version(self.module),
            'options': {k: str(v) for k, v in vars(args).items()},
            'player_actions': len(self.actions),
            'findings': dict(sorted(self.counts.items())),
            'games': games,
        }
        write_json(args.out / 'summary.json', summary)
        self.log.close()
        print('FINDINGS', json.dumps(summary['findings']), flush=True)
        return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('out', type=Path, help='directory for the results')
    parser.add_argument('--seeds', default='1,2', help="seeds, such as '1,2' or '1-8' (default: %(default)s)")
    parser.add_argument('--difficulties', default='normal', help='comma-separated (default: %(default)s)')
    parser.add_argument('--days', type=int, default=220, help='days per game (default: %(default)s)')
    parser.add_argument('--actions', type=int, default=6, help='random actions per day (default: %(default)s)')
    parser.add_argument(
        '--assistant',
        choices=('on', 'off', 'mixed'),
        default='mixed',
        help='yard assistant; mixed turns it on for odd seeds (default: %(default)s)',
    )
    parser.add_argument(
        '--roundtrip-every',
        type=int,
        default=15,
        help='save, load and compare every N days; 0 to skip (default: %(default)s)',
    )
    parser.add_argument('--game', type=Path, default=DEFAULT_GAME, help='game launcher (default: the source tree)')
    ActionFuzzer(parser.parse_args()).run()


if __name__ == '__main__':
    main()
