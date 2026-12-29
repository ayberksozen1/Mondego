"""Explore the real interface at random and record everything that goes wrong.

A test player clicks enabled buttons of the actual interface, chosen at random with a preference
for buttons it has pressed less often, and advances a day every 25 clicks. After every click it
records:

  exception    an error raised by a click, a day advance or a screen refresh
  invariant    an impossible game value: cash that is not a number, negative stock or workers,
               progress outside 0-100 %, duplicate project ids or a day that goes back
  soft-lock?   a day advance that leaves the day unchanged three, ten or thirty times in a row
  refused      an enabled button whose action the game then refused
  layout       a layout fault on the current screen (see layout_audit.py), once per caption
  cut          a caption shortened to fit, with its full text, once per screen and caption
  game-over    a bankrupt or closed yard; the player then starts a new game

Exit, load and new-game buttons are never pressed. The interface clock advances 1/30 s per frame
instead of following the wall clock, so that the same build, seed, window size, options and fonts
give the same clicks and the same findings.

Each run writes OUT/issues.jsonl (one JSON record per finding), OUT/summary.json and a
screenshot for each new kind of layout fault other than a shortened or tiny caption.
summarize_exploration.py tabulates one or more runs.

Example, the four runs in experiments/README.md (about 7 minutes when run in parallel on four cores):
  python experiments/interface_exploration.py results/a --seed 31 --difficulty normal --size 1280x720
  python experiments/interface_exploration.py results/b --seed 32 --difficulty easy --size 1024x640
  python experiments/interface_exploration.py results/c --seed 33 --difficulty hard --size 1920x1080
  python experiments/interface_exploration.py results/d --seed 34 --difficulty normal --size 1366x768 --assistant off
"""

import argparse
import collections
import json
import math
import random
import time
import traceback
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from common import DEFAULT_GAME, game_version, load_game, write_json

# Buttons that would leave the session under test.
BLOCKED_CALLBACKS = {'userExit', 'confirm_exit', 'restart', 'load', 'ask_load', 'select_save', 'open_difficulty'}
BLOCKED_LABELS = ('exit', 'quit', 'new game', 'load game', 'main menu')


def stable_label(value):
    """Name a callback or its argument the same way in every run.

    A function's repr holds its memory address, which changes from run to run, so functions and
    methods are named by their qualified name instead.
    """
    while isinstance(value, partial):
        value = value.func
    function = getattr(value, '__func__', value)
    if callable(function) and hasattr(function, '__qualname__'):
        return function.__qualname__
    return str(value)


def parse_arguments():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('out', type=Path, help='directory for the results')
    parser.add_argument('--seed', type=int, default=1, help='campaign and click seed (default: %(default)s)')
    parser.add_argument('--difficulty', default='normal', choices=('easy', 'normal', 'hard', 'expert'))
    parser.add_argument('--size', default='1280x720', help='window size in pixels (default: %(default)s)')
    parser.add_argument('--steps', type=int, default=2000, help='clicks and day advances (default: %(default)s)')
    parser.add_argument('--day-every', type=int, default=25, help='advance a day after this many steps')
    parser.add_argument('--assistant', choices=('on', 'off'), default='on', help='yard assistant (default: on)')
    parser.add_argument('--shots', type=int, default=60, help='most screenshots to save (default: %(default)s)')
    parser.add_argument('--game', type=Path, default=DEFAULT_GAME, help='game launcher (default: the source tree)')
    parser.add_argument(
        '--real-time',
        action='store_true',
        help='run the interface clock in real time; runs then drift apart after a few hundred clicks',
    )
    return parser.parse_args()


class Explorer:
    def __init__(self, args):
        from direct.gui import DirectGuiGlobals
        from panda3d.core import PNMImage

        self.args, self.DGG, self.PNMImage = args, DirectGuiGlobals, PNMImage
        self.width, _height = map(int, args.size.split('x'))
        args.out.mkdir(parents=True, exist_ok=True)
        self.log = open(args.out / 'issues.jsonl', 'w', encoding='utf-8')
        self.rng = random.Random(args.seed * 7919 + self.width)
        self.module = load_game(args.game)
        self.app = self.module.ShipyardApp()
        self.hud = self.app.hud
        if not args.real_time:
            # The interface animates on the frame clock. A fixed frame rate makes every run of the
            # same configuration repeat the same states, not just the same clicks.
            from panda3d.core import ClockObject

            clock = ClockObject.getGlobalClock()
            clock.setMode(ClockObject.MNonRealTime)
            clock.setFrameRate(30)
        self.path = collections.deque(maxlen=14)  # the last clicks, recorded with each finding
        self.seen_layout, self.seen_cuts = set(), set()
        self.presses, self.stats = collections.Counter(), collections.Counter()
        self.shots = 0
        self._watch_interface()

    # Instrumentation of the interface under test.

    def _watch_interface(self):
        hud, draw, apply_action, fit_label = self.hud, self.hud.button, self.hud._apply_action, self.hud.fit_label

        def labelled_button(x, y, w, h, text, callback, *args, **kwargs):
            widget = draw(x, y, w, h, text, callback, *args, **kwargs)
            name = text
            if not name and isinstance(callback, partial):
                name = f'{getattr(callback.func, "__name__", "fn")}/{"/".join(map(stable_label, callback.args[:2]))}'
            elif not name:
                name = getattr(callback, '__name__', 'button')
            widget.setPythonTag('replay-label', str(name))
            widget.setPythonTag('explorer-callback', callback)
            return widget

        def watched_action(action, *args, **kwargs):
            result = apply_action(action, *args, **kwargs)
            try:
                ok, message = result
                if not ok:
                    name = stable_label(action)
                    arguments = ', '.join(map(stable_label, args))
                    self.record('refused', f'{name}({arguments:.120}) -> {message}', fn=name)
            except (TypeError, ValueError):
                pass
            return result

        from yard_sim.ui.captions import _singular_counts as singular_counts  # loaded with the game

        def watched_caption(x, y, width, text, size, color, bold=False, **kwargs):
            node = fit_label(x, y, width, text, size, color, bold, **kwargs)
            shown = node.node().getText()
            # A count of one written with its singular noun ("1 day") is the caption, not a cut.
            text = singular_counts(str(text))
            if shown != text and (hud.tab, text[:24]) not in self.seen_cuts:
                self.seen_cuts.add((hud.tab, str(text)[:24]))
                self.record('cut', {'full': str(text), 'shown': shown, 'width': width, 'size': size})
            return node

        hud.button, hud._apply_action, hud.fit_label = labelled_button, watched_action, watched_caption

    # Findings.

    def screen(self):
        hud = self.hud
        return f'{hud.tab or "harbor"}|{hud.yard_menu.section_positions.get(hud.tab)}|{hud.modal}'

    def record(self, kind, detail, **extra):
        row = {
            'kind': kind,
            'seed': self.args.seed,
            'difficulty': self.args.difficulty,
            'size': self.args.size,
            'day': getattr(self.app.game, 'day', None),
            'screen': self.screen(),
            'path': list(self.path),
            'detail': detail,
            **extra,
        }
        self.log.write(json.dumps(row, default=str) + '\n')
        self.log.flush()
        self.stats[kind] += 1

    def screenshot(self, name):
        if self.shots >= self.args.shots:
            return None
        try:
            for _ in range(2):
                self.app.taskMgr.step()
            image = self.PNMImage()
            self.app.graphicsEngine.renderFrame()
            if self.app.win.getScreenshot(image):
                path = self.args.out / f'{name}.png'
                image.write(str(path))
                self.shots += 1
                return str(path)
        except Exception:
            self.record('exception', traceback.format_exc(), where='screenshot')
        return None

    def check_layout(self):
        from layout_audit import audit

        try:
            issues = audit(self.hud)
        except Exception:
            self.record('exception', traceback.format_exc(), where='audit')
            return
        fresh = []
        for kind, a, b, box in issues:
            # A caption counts once wherever it appears; other faults once per screen.
            signature = (
                (kind, a) if kind in ('text-truncated', 'text-tiny') else (kind, self.screen(), a[:40], str(b)[:40])
            )
            if signature not in self.seen_layout:
                self.seen_layout.add(signature)
                fresh.append((kind, a, b, box))
        if fresh:
            shot = None
            if any(kind not in ('text-truncated', 'text-tiny') for kind, *_ in fresh):
                shot = self.screenshot(f'L{len(self.seen_layout):04d}_{(self.hud.tab or "harbor").replace("/", "-")}')
            for kind, a, b, box in fresh:
                self.record('layout', {'issue': kind, 'a': a, 'b': b, 'box': box}, shot=shot)

    def check_game(self, game, day_before):
        try:
            if not math.isfinite(game.cash):
                self.record('invariant', f'cash={game.cash!r}')
            for key, value in game.inventory.items():
                if isinstance(value, (int, float)) and (value < -1e-6 or not math.isfinite(value)):
                    self.record('invariant', f'stock {key}={value}')
            for job in game.jobs:
                progress = job.get('progress')
                # Progress counts the work units done in the current stage, up to that stage's work content.
                stages = game.project_stages(job)
                content = stages[job['stage']]['effort'] if job['stage'] < len(stages) else 0.0
                if isinstance(progress, (int, float)) and not (-1e-9 <= progress <= content + 1e-4):
                    self.record('invariant', f'job {job["id"]} progress={progress}')
                if job.get('workers', 0) < 0:
                    self.record('invariant', f'job {job["id"]} workers={job.get("workers")}')
            if game.free_workers() < 0:
                self.record('invariant', f'free workers {game.free_workers()}')
            ids = [job['id'] for job in game.jobs]
            if len(ids) != len(set(ids)):
                self.record('invariant', f'duplicate job ids {ids}')
            if game.day < day_before:
                self.record('invariant', f'day went back {day_before}->{game.day}')
        except Exception:
            self.record('exception', traceback.format_exc(), where='invariants')

    # Playing.

    def step_tasks(self, count=2):
        for _ in range(count):
            try:
                self.app.taskMgr.step()
            except Exception:
                self.record('exception', traceback.format_exc(), where='taskMgr')

    def new_game(self, seed):
        game = self.module.Game.new_free_game(self.args.difficulty, seed)
        if self.args.assistant == 'on':
            game.start_yard_assistant()
        self.app._install_session(game, (), '')
        self.hud.refresh()
        return game

    def blocked(self, widget):
        callback = widget.getPythonTag('explorer-callback')
        while isinstance(callback, partial):
            if callback.func == self.hud.action and callback.args:
                callback = callback.args[0]
                break
            callback = callback.func
        if getattr(callback, '__name__', str(callback)) in BLOCKED_CALLBACKS:
            return True
        return str(widget.getPythonTag('replay-label')).casefold().startswith(BLOCKED_LABELS)

    def advance_day(self, day_before, stuck):
        hud, app = self.hud, self.app
        try:
            if hud.modal:
                hud.dismiss()
            self.path.append(f'next_day from {self.screen()}')
            before = (app.game.day, app.game.session_finished)
            app.next_day()
            self.stats['days'] += 1
            if app.game is not None and (app.game.day, app.game.session_finished) == before and not hud.modal:
                stuck += 1
                if stuck in (3, 10, 30):
                    self.record(
                        'soft-lock?', f'day stayed at {app.game.day} after {stuck} advances', screen2=self.screen()
                    )
                hud.open('', None)
            else:
                stuck = 0
        except Exception:
            self.record('exception', traceback.format_exc(), where='next_day')
        self.step_tasks(3)
        self.check_game(app.game, day_before)
        self.check_layout()
        return stuck

    def click(self, day_before):
        hud, DGG = self.hud, self.DGG
        controls = [
            w
            for w in hud.widgets
            if not w.isEmpty() and w['state'] == DGG.NORMAL and not w.isHidden() and not self.blocked(w)
        ]
        if not controls:
            hud.open('', None)
            return
        weights = [1 / (1 + self.presses[(hud.tab, str(w.getPythonTag('replay-label'))[:30])]) ** 1.2 for w in controls]
        widget = self.rng.choices(controls, weights)[0]
        label = str(widget.getPythonTag('replay-label'))
        self.presses[(hud.tab, label[:30])] += 1
        self.path.append(f'{self.screen()} :: {label[:60]}')
        self.stats['clicks'] += 1
        from direct.showbase.MessengerGlobal import messenger

        try:
            messenger.send(DGG.B1CLICK + widget.guiId, [None])
        except Exception:
            self.record('exception', traceback.format_exc(), where='click', label=label)
            try:
                hud.dismiss()
                hud.open('', None)
            except Exception:
                pass
        self.step_tasks(1)
        if self.app.game is not None:
            self.check_game(self.app.game, day_before)
        self.check_layout()

    def run(self):
        args, app, hud = self.args, self.app, self.hud
        self.new_game(args.seed)
        games, stuck, start = 1, 0, time.time()
        for step in range(args.steps):
            game = app.game
            if game is None:
                self.new_game(args.seed + 100 * games)
                games += 1
                continue
            day_before = game.day
            if hud.modal and self.rng.random() < 0.25:
                self.path.append(f'dismiss modal {hud.modal}')
                try:
                    hud.dismiss()
                except Exception:
                    self.record('exception', traceback.format_exc(), where='dismiss')
            if step % args.day_every == args.day_every - 1:
                stuck = self.advance_day(day_before, stuck)
                if app.game is not None and (app.game.bankrupt or app.game.inspection['closed']):
                    self.record('game-over', f'bankrupt={app.game.bankrupt} closed={app.game.inspection["closed"]}')
                    self.new_game(args.seed + 100 * games)
                    games += 1
                continue
            self.click(day_before)
            if step % 200 == 0:
                print(
                    f'step {step} day {getattr(app.game, "day", None)} {dict(self.stats)} {time.time() - start:.0f}s',
                    flush=True,
                )
        summary = {
            'version': game_version(self.module),
            'seed': args.seed,
            'size': args.size,
            'difficulty': args.difficulty,
            'assistant': args.assistant,
            'steps': args.steps,
            'clicks': self.stats['clicks'],
            'days': self.stats['days'],
            'games': games,
            'findings': {kind: count for kind, count in sorted(self.stats.items()) if kind not in ('clicks', 'days')},
            'layout_signatures': len(self.seen_layout),
            'seconds': round(time.time() - start),
        }
        write_json(args.out / 'summary.json', summary)
        print('FINAL', json.dumps(summary), flush=True)
        self.log.close()
        return summary


def main():
    args = parse_arguments()
    width, height = map(int, args.size.split('x'))
    from panda3d.core import loadPrcFileData

    loadPrcFileData(
        'interface exploration',
        f'load-display p3headlessgl\nwindow-type offscreen\n'
        f'win-size {width} {height}\nnotify-level error\naudio-library-name null\nsync-video false',
    )
    # Saves and settings go to a temporary home directory, never the user's.
    with TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
        Explorer(args).run()


if __name__ == '__main__':
    main()
