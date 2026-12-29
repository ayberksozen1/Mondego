"""Manage the active autosave branch and the manual slot's retained checkpoints."""

import json
import os
import re
import tempfile
from contextlib import contextmanager, suppress
from pathlib import Path
from stat import S_ISREG
from uuid import uuid4

from yard_sim.game import Game


class SaveHistory:
    """Keep three visible autosaves and up to three parents named by the manual save."""

    LIMIT = 3
    _CHECKPOINT_NAME = re.compile(r'[0-9a-f]{32}\.json')

    def __init__(self, directory):
        self.directory = Path(directory)
        self.index = self.directory / 'index.json'
        self._manual_stamp = None
        self._pinned = ()

    def _named_paths(self, names):
        if (
            not isinstance(names, list)
            or len(names) > self.LIMIT
            or any(not isinstance(name, str) or not self._CHECKPOINT_NAME.fullmatch(name) for name in names)
        ):
            return None
        return tuple(self.directory / name for name in dict.fromkeys(names))

    def _read_index(self):
        with self.index.open('rb') as handle:
            data = handle.read(1025)
        if len(data) <= 1024:
            paths = self._named_paths(json.loads(data.decode('utf-8')))
            if paths is not None:
                return paths
        raise ValueError('Invalid autosave index')

    def read(self):
        """The checkpoints in the index, newest first, or none when the index cannot be read."""
        try:
            return self._read_index()
        except (OSError, ValueError, RecursionError):
            return ()

    @staticmethod
    def matching_checkpoint(game, paths):
        """Find the checkpoint whose state is identical to the game's, or None."""
        state = game.to_dict()
        for path in paths:
            try:
                candidate = Game.load(path)
            except (OSError, ValueError):
                continue
            if candidate.day == game.day and candidate.to_dict() == state:
                return path
        return None

    def manual_ancestors(self, game, paths, saved_names):
        """The checkpoints a manual save descends from, of the same campaign and settings."""
        ancestors = []
        if saved_names is None:
            paths = self._existing(paths)
            origin = self.matching_checkpoint(game, paths)
            if origin is None:
                return ()
            ancestors.append(origin)
            candidates = paths[paths.index(origin) + 1 :]
        else:
            # The saved UUIDs may already have rotated out of the visible index.
            candidates = self._named_paths(saved_names) or ()

        def campaign_settings(state):
            timed = state.timed_session or {}
            return (
                state.seed,
                state.difficulty,
                state.developer_mode,
                timed.get('objective'),
                timed.get('deadline'),
                timed.get('target'),
            )

        settings = campaign_settings(game)
        child = game
        for path in candidates:
            try:
                if path.parent != self.directory or path.is_symlink() or not path.is_file():
                    continue
                checkpoint = Game.load(path)
            except (OSError, ValueError):
                continue
            if (
                checkpoint.day <= child.day
                and campaign_settings(checkpoint) == settings
                and (not checkpoint.session_finished or child.session_finished)
            ):
                ancestors.append(path)
                child = checkpoint
        return tuple(ancestors)

    @contextmanager
    def _locked(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        with (self.directory / 'index.lock').open('a+b') as lock:
            if os.name == 'nt':
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            else:
                from fcntl import LOCK_EX, flock

                flock(lock.fileno(), LOCK_EX)
            yield

    def _write_index(self, paths):
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                'w', encoding='utf-8', dir=self.directory, prefix='index.', suffix='.tmp', delete=False
            ) as handle:
                temporary = Path(handle.name)
                json.dump([path.name for path in paths], handle)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.index)
        finally:
            if temporary is not None:
                self._discard(temporary)

    @staticmethod
    def _discard(path):
        with suppress(OSError):
            path.unlink(missing_ok=True)

    def _existing(self, ancestors):
        valid = (
            path
            for path in dict.fromkeys(ancestors)
            if path.parent == self.directory
            and self._CHECKPOINT_NAME.fullmatch(path.name)
            and not path.is_symlink()
            and path.is_file()
        )
        return tuple(valid)[: self.LIMIT]

    @staticmethod
    def _stamp(path):
        stat = path.stat()
        if not S_ISREG(stat.st_mode):
            return None
        return (path, stat.st_dev, stat.st_ino, stat.st_ctime_ns, stat.st_mtime_ns, stat.st_size)

    def _manual_roots(self, path):
        # Only the three names matter for retention. Avoid reconstructing a late-game
        # yard every shift. All game windows replace the manual slot atomically.
        try:
            stamp = self._stamp(path)
            if stamp is None:
                self._manual_stamp = None
                return ()
            if stamp == self._manual_stamp:
                return self._pinned
            self._manual_stamp = None
            size = stamp[-1]
            pinned = ()
            if size <= Game.MAX_SAVE_BYTES:
                with path.open('rb') as handle:
                    data = handle.read(size + 1)
                if len(data) != size or self._stamp(path) != stamp:
                    return None  # An external writer changed the slot. Retry cleanup next shift.
                try:
                    state = json.loads(data)
                except (ValueError, RecursionError):
                    state = None
                if isinstance(state, dict):
                    pinned = self._named_paths(state.get('manual_save_checkpoints')) or ()
            self._manual_stamp, self._pinned = stamp, pinned
            return pinned
        except (FileNotFoundError, IsADirectoryError):
            self._manual_stamp = None
            return ()
        except OSError:
            self._manual_stamp = None
            return None  # Unreadable manual. Its references may still be recoverable.

    def _prune(self, keep):
        # Only game-generated UUID names belong to this set. A later successful
        # publication also recovers leftovers from an interrupted write or cleanup.
        try:
            for path in self.directory.iterdir():
                if path not in keep and self._CHECKPOINT_NAME.fullmatch(path.name):
                    self._discard(path)
        except OSError:
            pass

    def save_manual(self, game, ancestors, *, manual_path=None, harbor_minute=None):
        """Write the manual save with references to the checkpoints it descends from."""
        manual = Path(manual_path) if manual_path is not None else self.directory.parent / 'mondego.json'
        with self._locked():
            parents = self._existing(ancestors)
            game.save(manual, manual_checkpoints=[path.name for path in parents], harbor_minute=harbor_minute)
            self._manual_stamp = None
            with suppress(OSError):
                self._manual_stamp, self._pinned = self._stamp(manual), parents
            try:
                active = self._read_index()
            except FileNotFoundError:
                active = ()
            except (OSError, ValueError, RecursionError):
                return  # The save succeeded. Defer cleanup until both roots can be read.
            self._prune((*active, *parents, manual))

    def record(self, game, ancestors, *, manual_path=None, harbor_minute=None):
        """Save a new daily checkpoint, put it at the head of the index and prune the oldest; return the index."""
        manual = Path(manual_path) if manual_path is not None else self.directory.parent / 'mondego.json'
        with self._locked():
            parents = self._existing(ancestors)
            pinned = self._manual_roots(manual)
            checkpoint = self.directory / f'{uuid4().hex}.json'
            recent = (checkpoint, *parents[: self.LIMIT - 1])
            game.save(checkpoint, harbor_minute=harbor_minute)
            try:
                self._write_index(recent)
            except (OSError, ValueError):
                try:
                    published = self._read_index()
                except FileNotFoundError:
                    published = ()
                except (OSError, ValueError, RecursionError):
                    published = None
                if published is not None and checkpoint not in published:
                    self._discard(checkpoint)
                raise
            if pinned is not None:
                self._prune((*recent, *pinned, manual))
            return recent
