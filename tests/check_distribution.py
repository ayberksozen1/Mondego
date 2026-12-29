"""Check the shipped launcher and rebuild a disposable copy using only the standard library."""

import ast
import runpy
import shutil
import subprocess
import sys
import tempfile
from argparse import ArgumentParser
from base64 import b64decode
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def run(cwd, flags, script, *args, expect_failure=False):
    command = [sys.executable, '-X', 'utf8', flags, str(script), *map(str, args)]
    result = subprocess.run(command, cwd=cwd, capture_output=True, encoding='utf-8')
    if (result.returncode != 0) != expect_failure:
        raise SystemExit(f'{command!r} exited {result.returncode}\n{result.stdout}{result.stderr}')
    return result.stdout


def check_launcher(cwd, launcher, flags, expected_version):
    version = run(cwd, flags, launcher, '--version').strip()
    if version != expected_version:
        raise SystemExit(f'{launcher} reported {version!r}, expected {expected_version!r}')
    usage = run(cwd, flags, launcher, '--help')
    for option in ('--version', '--experiment', '--validate-field'):
        if option not in usage:
            raise SystemExit(f'{launcher} help is missing {option}')
    # These commands import simulation and resource modules before displaying help.
    for command, option in (('--experiment', '--runs'), ('--validate-field', '--observations')):
        if option not in run(cwd, flags, launcher, command, '--help'):
            raise SystemExit(f'{launcher} {command} help is missing {option}')


def split_launcher(data):
    tree = ast.parse(data)
    for statement in tree.body:
        if not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
            continue
        call = statement.value
        if isinstance(call.func, ast.Name) and call.func.id == '_install_yard_package':
            payload = call.args[1]
            archive = BytesIO(b64decode(payload.value))
            payload.value = b''
            return ast.dump(tree), archive
    raise SystemExit('Missing embedded game package')


def check_same_game(shipped, rebuilt):
    if shipped == rebuilt:
        return
    # Python and zlib versions may format imports or compress the package differently.
    shipped_code, shipped_data = split_launcher(shipped)
    rebuilt_code, rebuilt_data = split_launcher(rebuilt)
    if shipped_code != rebuilt_code:
        raise SystemExit('The shipped launcher and the editable build differ')
    with ZipFile(shipped_data) as actual, ZipFile(rebuilt_data) as expected:
        names = sorted(expected.namelist())
        if sorted(actual.namelist()) != names or len(set(names)) != len(names):
            raise SystemExit('The shipped package has different or duplicate game files')
        for name in names:
            left, right = actual.read(name), expected.read(name)
            if left == right:
                continue
            if (
                name.startswith('yard_sim/')
                and name.endswith('.py')
                and (ast.dump(ast.parse(left)) == ast.dump(ast.parse(right)))
            ):
                continue
            raise SystemExit(f'Shipped game file differs from the editable build: {name}')


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        '--game',
        type=Path,
        default=ROOT / 'mondego.py',
        help='Standalone to compare with this source tree (default: project mondego.py).',
    )
    shipped = parser.parse_args().game.resolve()
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary).resolve() / 'Estaleiro São José'
        cwd = project.parent / 'working directory'
        cwd.mkdir()
        source = project / 'src'
        builder = project / 'build.py'
        shutil.copytree(ROOT / 'src', source)
        shutil.copyfile(ROOT / 'build.py', builder)
        version = runpy.run_path(str(source / 'yard_sim' / '__init__.py'))['__version__']
        expected = f'Mondego {version}'

        # -I drops the script directory as well. The editable launcher needs its adjacent package.
        check_launcher(cwd, shipped, '-IBS', expected)
        check_launcher(cwd, source / 'mondego.py', '-EBsS', expected)
        print(f'PASS {expected} shipped and editable launchers')

        run(cwd, '-EBsS', builder)
        rebuilt = project / 'mondego.py'
        clean = rebuilt.read_bytes()
        check_same_game(shipped.read_bytes(), clean)
        (source / 'assets' / '.DS_Store').write_bytes(b'Finder metadata')
        (source / 'yard_sim' / '._cli.py').write_bytes(b'\x00AppleDouble metadata')
        for path in (source / 'yard_sim' / 'cli.py', source / 'assets' / 'settings' / 'strings.json'):
            path.write_bytes(path.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))

        output = Path('Downloads') / 'Mondego edição.py'
        run(cwd, '-EBsS', builder, '--output', output)
        standalone = cwd / output
        # Compare builds from this interpreter so Python and zlib versions match.
        if standalone.read_bytes() != clean:
            raise SystemExit('Finder metadata or CRLF line endings changed the standalone bytes')
        check_launcher(cwd, standalone, '-IBS', expected)
        print('PASS byte-identical rebuild and relocated standalone')

        for protected in (source / 'mondego.py', builder):
            original = protected.read_bytes()
            run(cwd, '-EBsS', builder, '--output', protected, expect_failure=True)
            if protected.read_bytes() != original:
                raise SystemExit(f'Build overwrote {protected}')

        (source / 'mondego.py').write_text('deliberately invalid!\n', encoding='utf-8')
        run(cwd, '-EBsS', builder, '--output', output, expect_failure=True)
        if standalone.read_bytes() != clean:
            raise SystemExit('Failed rebuild changed the previous standalone')
        print('PASS protected source files and previous build')


if __name__ == '__main__':
    main()
