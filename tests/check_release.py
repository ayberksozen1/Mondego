"""Publish a disposable release and rebuild its standalone from the source ZIP."""

import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


class ReleaseCheck(unittest.TestCase):
    def build(self, project, cwd, *args, expect_failure=False):
        result = subprocess.run(
            [sys.executable, '-IBS', str(project / 'build.py'), *map(str, args)],
            cwd=cwd,
            env={**os.environ, 'PATH': ''},
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode == 0, not expect_failure, result.stdout + result.stderr)

    def test_publish_pair(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            checkout = root / 'Estaleiro São José'
            checkout.mkdir()
            for name in ('src', 'docs', 'experiments', 'tests'):
                shutil.copytree(ROOT / name, checkout / name)
            project_files = runpy.run_path(str(ROOT / 'build.py'))['PROJECT_FILES']
            for name in project_files:
                if not (checkout / name).exists():
                    (checkout / name).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT / name, checkout / name)

            stale = b'# Previous release\n'
            (checkout / 'mondego.py').write_bytes(stale)
            debris = (
                'Mondego-0.9.0.py',
                'docs/release.log',
                'src/assets/.DS_Store',
                'tests/__pycache__/check_release.pyc',
            )
            for relative in debris:
                path = checkout / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'local file')

            cwd = root / 'working directory'
            cwd.mkdir()
            version = runpy.run_path(str(checkout / 'src/yard_sim/__init__.py'))['__version__']
            name = f'Mondego-{version}'
            parent = cwd / 'downloads'
            release = parent / name
            standalone = release / f'{name}.py'
            archive = release / f'{name}.zip'

            def published_pair():
                self.assertEqual(set(parent.iterdir()), {release})
                self.assertEqual(set(release.iterdir()), {standalone, archive})
                return [sha256(path.read_bytes()).digest() for path in (standalone, archive)]

            self.build(checkout, cwd, '--release-dir', parent.name)
            original = published_pair()
            self.assertEqual((checkout / 'mondego.py').read_bytes(), stale)
            self.assertNotEqual(original[0], sha256(stale).digest())

            with ZipFile(archive) as source_zip:
                members = source_zip.namelist()
                self.assertEqual(len(set(members)), len(members), 'duplicate ZIP members')
                for member in members:
                    self.assertTrue(member.startswith(name + '/'), member)
                    self.assertNotIn('..', PurePosixPath(member).parts)
                    self.assertNotIn('\\', member)
                paths = {member.removeprefix(name + '/') for member in members}
                required = {
                    *project_files,
                    'mondego.py',
                    'src/mondego.py',
                    'tests/check_release.py',
                    'tests/expected/quote.json',
                    'tests/saves/handover.json',
                    'docs/ARCHITECTURE.md',
                    'docs/USER_GUIDE.md',
                    'experiments/README.md',
                    'experiments/scenarios/seasonal_scheduling.json',
                    'experiments/scripted_player.py',
                }
                self.assertFalse(required - paths, f'missing from ZIP: {required - paths}')
                self.assertFalse(set(debris) & paths, f'local files in ZIP: {set(debris) & paths}')
                self.assertEqual(sha256(source_zip.read(f'{name}/mondego.py')).digest(), original[0])
                source_zip.extractall(root / 'extracted')

            extracted = root / 'extracted' / name
            rebuilt = extracted / 'mondego.py'
            rebuilt.unlink()
            self.build(extracted, cwd)
            self.assertEqual(sha256(rebuilt.read_bytes()).digest(), original[0])
            self.build(extracted, cwd, '--release-dir', parent)
            self.assertEqual(published_pair(), original)

            with (checkout / 'src/mondego.py').open('a', encoding='utf-8') as launcher:
                launcher.write('\n# Edited without a version bump\n')
            self.build(checkout, cwd, '--release-dir', parent, expect_failure=True)
            self.assertEqual(published_pair(), original)

            # The game still builds, but a required source ZIP input is missing.
            (checkout / 'README.md').unlink()
            empty = cwd / 'another destination'
            empty.mkdir()
            self.build(checkout, cwd, '--release-dir', empty, expect_failure=True)
            self.assertEqual(list(empty.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
