"""Build the standalone game and optional source archive."""

import ast
import re
import tempfile
from argparse import ArgumentParser
from base64 import b64encode
from dataclasses import dataclass
from filecmp import cmp
from hashlib import sha256
from io import BytesIO
from os.path import abspath
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT / 'src'
SOURCE = ROOT / 'mondego.py'
ASSETS = ROOT / 'assets'
PACKAGE = ROOT / 'yard_sim'

# Finder, Explorer and Python can create these alongside editable game files.
IGNORED_NAMES = {'.DS_Store', '.git', '__MACOSX', '__pycache__', 'Thumbs.db', 'desktop.ini'}
LOCAL_OUTPUTS = {'mondego.json', 'autosaves', 'dist', 'build'}
RELEASE_OUTPUT = re.compile(r'Mondego-[0-9]+\.[0-9]+\.[0-9]+(?:\.py|\.zip)?', re.IGNORECASE)


@dataclass
class GameInputs:
    release: str
    launcher: str
    files: dict[str, bytes]


# The player gets a Python script. Its private package is imported on demand
# from memory, so running an experiment never needs to import the renderer.
PACKAGE_BOOTSTRAP = """
def _install_yard_package(name, encoded):
    from base64 import b64decode
    from importlib.abc import InspectLoader
    from importlib.util import module_from_spec, spec_from_loader
    from io import BytesIO
    from os.path import abspath
    import sys
    from zipfile import Path as ZipPath, ZipFile

    if name in sys.modules:
        return
    location = abspath(__file__)
    search_path = location + '/' + name
    archive = ZipFile(BytesIO(b64decode(encoded)))
    archive.filename = location
    module_files = {}
    for path in archive.namelist():
        if path.startswith('yard_sim/') and path.endswith('.py'):
            parts = path[:-3].split('/')
            if parts[-1] == '__init__':
                parts.pop()
            module_files['.'.join([name, *parts[1:]])] = path

    class BundledModules(InspectLoader):
        assets = ZipPath(archive, 'assets/')

        def find_spec(self, fullname, target=None):
            if fullname not in module_files:
                return None
            spec = spec_from_loader(fullname, self)
            if self.is_package(fullname):
                spec.submodule_search_locations[:] = [search_path]
            return spec

        def is_package(self, fullname):
            return module_files[fullname].endswith('/__init__.py')

        def get_filename(self, fullname):
            return location + '/' + module_files[fullname]

        def get_source(self, fullname):
            return archive.read(module_files[fullname]).decode('utf-8')

        def get_code(self, fullname):
            return compile(self.get_source(fullname), self.get_filename(fullname), 'exec',
                           dont_inherit=True)

    loader = BundledModules()
    package = module_from_spec(loader.find_spec(name))
    sys.path_importer_cache[search_path] = loader
    sys.modules[name] = package
    try:
        loader.exec_module(package)
    except BaseException:
        del sys.modules[name]
        del sys.path_importer_cache[search_path]
        archive.close()
        raise

"""


def bundled_import(node, namespace):
    """Keep absolute imports private, preserving the names bound at each call site."""

    def private_name(name):
        root, dot, rest = name.partition('.')
        return namespace + dot + rest if root == PACKAGE.name else name

    if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
        renamed = private_name(node.module)
        if renamed != node.module:
            node.module = renamed
            return ast.unparse(node)
    elif isinstance(node, ast.Import):
        names = []
        for alias in node.names:
            renamed = private_name(alias.name)
            if renamed == alias.name:
                names.append(alias)
            elif alias.asname or alias.name == PACKAGE.name:
                names.append(ast.alias(name=renamed, asname=alias.asname or PACKAGE.name))
            else:
                # 'import yard_sim.weather' loads the child but binds the parent.
                names.extend((ast.alias(name=renamed), ast.alias(name=namespace, asname=PACKAGE.name)))
        if names != node.names:
            return ast.unparse(ast.Import(names=names))
    return None


def bundle_source(source, namespace, *, resources=False, bootstrap=''):
    tree = ast.parse(source)
    data = source.encode('utf-8')
    offsets = [0]
    for line in data.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    edits = []
    resource_root_found = False
    for node in ast.walk(tree):
        if (
            resources
            and isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == 'ASSET_DIRECTORY' for target in node.targets)
        ):
            # A ZIP Path supports the same read_text, read_bytes and / operations
            # as the checkout's pathlib.Path. All asset consumers keep their real helpers.
            node, replacement = node.value, '__loader__.assets'
            resource_root_found = True
        elif isinstance(node, (ast.ImportFrom, ast.Import)):
            replacement = bundled_import(node, namespace)
        else:
            continue
        if replacement is not None:
            start = offsets[node.lineno - 1] + node.col_offset
            end = offsets[node.end_lineno - 1] + node.end_col_offset
            edits.append((start, end, replacement.encode('utf-8')))
    if resources and not resource_root_found:
        raise ValueError('yard_sim/resources.py must define ASSET_DIRECTORY for loading game assets')
    if bootstrap:
        # Put the bootstrap before executable code, after any docstring and future imports.
        index = int(ast.get_docstring(tree) is not None)
        while (
            index < len(tree.body)
            and isinstance(tree.body[index], ast.ImportFrom)
            and tree.body[index].module == '__future__'
        ):
            index += 1
        pos = len(data)
        if index < len(tree.body):
            first = tree.body[index]
            line = min(item.lineno for item in [first, *getattr(first, 'decorator_list', [])])
            pos = offsets[line - 1]
        edits.append((pos, pos, bootstrap.encode('utf-8')))
    chunks = []
    cursor = 0
    for start, end, replacement in sorted(edits):
        chunks.extend((data[cursor:start], replacement))
        cursor = end
    chunks.append(data[cursor:])
    return b''.join(chunks)


def write_member(archive, filename, data):
    # Pin metadata so a checkout rebuilt on another day produces identical bytes.
    info = ZipInfo(filename, date_time=(1980, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)


def require_local(path):
    if path.is_symlink() or path.resolve() != path:
        raise ValueError(f'Symbolic links cannot be shipped in a portable release: {path}')
    if '\\' in path.relative_to(PROJECT).as_posix():
        raise ValueError(f'A release input name contains a backslash: {path}')


def input_bytes(path, *, text=False, portable=True):
    if portable:
        require_local(path)
        if not path.is_file():
            raise ValueError(f'Required release input is missing or is not a regular file: {path}')
    data = path.read_bytes()
    return data.replace(b'\r\n', b'\n') if text else data


def release_paths(directory, suffix=None):
    # Prune local outputs and reject linked directories before descending into them.
    require_local(directory)
    for path in directory.iterdir():
        name = path.name
        if (
            name.startswith('.')
            or name.endswith(('~', '.pyc', '.pyo', '.tmp', '.swp', '.bak'))
            or name in IGNORED_NAMES
            or name in LOCAL_OUTPUTS
            or RELEASE_OUTPUT.fullmatch(name)
        ):
            continue
        if path.is_dir():
            yield from release_paths(path, suffix)
        elif suffix is None or path.suffix == suffix:
            yield path


def release_name(init_source):
    # Read the editable package's version without importing checkout code or writing bytecode.
    for statement in ast.parse(init_source).body:
        if isinstance(statement, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == '__version__' for target in statement.targets
        ):
            version = ast.literal_eval(statement.value)
            if isinstance(version, str) and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', version):
                return f'Mondego-{version}'
            break
    raise ValueError('yard_sim/__init__.py must define __version__ as a quoted version such as "1.0.0".')


def bundle_files(*, portable=False):
    files = {}
    if portable:
        candidates = (*release_paths(PACKAGE, '.py'), *release_paths(ASSETS))
    else:
        # Preserve the single-file builder's support for local asset files and file symlinks.
        candidates = (
            path
            for path in (*PACKAGE.rglob('*.py'), *ASSETS.rglob('*'))
            if not any(part in IGNORED_NAMES or part.startswith('._') for part in path.relative_to(ROOT).parts)
            and path.is_file()
        )
    for path in sorted(candidates, key=Path.as_posix):
        # Git may check out text with CRLF. Preserve each media file byte for byte.
        settings_json = path.is_relative_to(ASSETS / 'settings') and path.suffix == '.json'
        files[path.relative_to(ROOT).as_posix()] = input_bytes(
            path, text=path.is_relative_to(PACKAGE) or settings_json, portable=portable
        )
    return files


def read_game_inputs(*, portable=False):
    files = bundle_files(portable=portable)
    if 'yard_sim/__init__.py' not in files or 'yard_sim/resources.py' not in files:
        raise ValueError('The yard_sim source package and its resources module are required.')
    release = release_name(files['yard_sim/__init__.py'])
    # Match the editable launcher's universal-newline read on every platform.
    launcher = input_bytes(SOURCE, text=True, portable=portable).replace(b'\r', b'\n')
    return GameInputs(release, launcher.decode('utf-8'), files)


def build_standalone(game=None):
    if game is None:
        game = read_game_inputs()
    # A second build can coexist with an imported checkout, even after editing only an asset.
    digest = sha256(game.launcher.encode('utf-8'))
    for path, data in game.files.items():
        digest.update(path.encode('utf-8') + b'\0' + sha256(data).digest())
    namespace = '_' + re.sub(r'[^a-z0-9]', '_', game.release.lower()) + '_' + digest.hexdigest()[:16]
    buffer = BytesIO()
    with ZipFile(buffer, 'w') as archive:
        for path, data in game.files.items():
            if path.startswith('yard_sim/'):
                data = bundle_source(data.decode('utf-8'), namespace, resources=path == 'yard_sim/resources.py')
                compile(data, path, 'exec')
            write_member(archive, path, data)
    payload = b64encode(buffer.getvalue()).decode('ascii')
    lines = '\n'.join(payload[start : start + 120] for start in range(0, len(payload), 120))
    bootstrap = PACKAGE_BOOTSTRAP + f"_install_yard_package({namespace!r}, b'''\n{lines}\n''')\n\n"
    standalone = bundle_source(game.launcher, namespace, bootstrap=bootstrap)
    compile(standalone, game.release + '.py', 'exec')
    return standalone


def write_standalone(output):
    entry = output.parent.resolve() / output.name
    output = output.resolve()
    source = ROOT.resolve()
    if output == Path(__file__).resolve() or entry.is_relative_to(source) or output.is_relative_to(source):
        raise ValueError(f'Build output would overwrite or enter the editable source: {output}')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        staged = Path(temporary) / output.name
        staged.write_bytes(build_standalone())
        staged.replace(output)


# Files bundled with the game in the source archive.
PROJECT_FILES = (
    '.editorconfig',
    '.gitattributes',
    '.gitignore',
    '.github/workflows/checks.yml',
    'build.py',
    '.pre-commit-config.yaml',
    'CITATION.cff',
    'CONTRIBUTING.md',
    'LICENSE',
    'README.md',
    'pyproject.toml',
    'requirements.txt',
    'requirements-dev.txt',
    'tests/README.md',
    'tests/run_all.py',
    'tests/signing.py',
    'tests/verify.py',
    'tools/research_art.py',
)
PROJECT_FOLDERS = (
    ('docs', ('*.md',)),
    ('experiments', ('*.md', '*.py')),
    ('experiments/scenarios', ('*.json',)),
    ('experiments/data', ('*.csv', '*.csv.gz', '*.json', '*.md')),
    ('experiments/data/open_engineering', ('*.csv',)),
    ('experiments/data/stations', ('*.csv', '*.csv.gz')),
    ('experiments/data/nearshore_api', ('*.json.gz',)),
    ('experiments/data/figueira_gauge_896-296', ('*.json.gz', '*.md')),
    ('experiments/calibration', ('*.md', '*.py', '*.json')),
    ('experiments/reference', ('*.json',)),
    ('tests', ('check_*.py',)),
    ('tests/expected', ('*.json',)),
)


def source_archive_files():
    # Keep the exported project rebuildable and testable without Git, even after extracting a release.
    paths = [PROJECT / name for name in PROJECT_FILES]
    for folder, patterns in PROJECT_FOLDERS:
        directory = PROJECT / folder
        require_local(directory)
        if not directory.is_dir():
            raise ValueError(f'Required release directory is missing: {directory}')
        for pattern in patterns:
            paths.extend(path for path in directory.glob(pattern) if not path.name.startswith('.'))
    fixtures = PROJECT / 'tests' / 'saves'
    paths.extend(
        fixtures / name for name in ('drydock.json', 'handover.json', 'refit_relaunch.json', 'storm_engine.json')
    )
    # Compressed records are binary: keep their bytes as they are.
    return {
        path.relative_to(PROJECT).as_posix(): input_bytes(path, text=path.suffix not in ('.pdf', '.gz'))
        for path in paths
    }


def check_existing_pair(destination, staged):
    if not destination.is_symlink() and destination.is_dir():
        files = list(destination.iterdir())
        if {path.name for path in files} == {path.name for path in staged.iterdir()} and all(
            not path.is_symlink() and path.is_file() and cmp(path, staged / path.name, shallow=False) for path in files
        ):
            return
    raise FileExistsError(f'Existing release differs from this build: {destination}')


def write_release(parent):
    requested = Path(abspath(parent))
    parent = parent.resolve()
    if any(
        requested.is_relative_to(directory) or parent.is_relative_to(directory)
        for directory in (ROOT, *(PROJECT / folder for folder in ('docs', 'experiments', 'tests')))
    ):
        raise ValueError(f'Release output would enter the source tree: {parent}')

    game = read_game_inputs(portable=True)
    members = source_archive_files()
    members['src/mondego.py'] = game.launcher.encode('utf-8')
    members.update(('src/' + path, data) for path, data in game.files.items())
    members['mondego.py'] = build_standalone(game)

    parent.mkdir(parents=True, exist_ok=True)
    destination = parent / game.release
    with tempfile.TemporaryDirectory(dir=parent, prefix=f'.{game.release}-') as temporary:
        staged = Path(temporary) / game.release
        staged.mkdir()
        (staged / (game.release + '.py')).write_bytes(members['mondego.py'])
        with ZipFile(staged / (game.release + '.zip'), 'w') as archive:
            for path in sorted(members):
                write_member(archive, game.release + '/' + path, members[path])

        # Both artifacts become visible together. Another builder may publish while this one runs.
        if not destination.exists() and not destination.is_symlink():
            try:
                staged.rename(destination)
                return destination
            except OSError:
                if not destination.exists() and not destination.is_symlink():
                    raise
        check_existing_pair(destination, staged)
    return destination


def main():
    parser = ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        '--output',
        type=Path,
        default=PROJECT / 'mondego.py',
        help='Destination for the standalone game (default: project mondego.py).',
    )
    mode.add_argument(
        '--release-dir',
        type=Path,
        metavar='PARENT',
        help='Write the standalone game and source ZIP in a versioned folder under PARENT.',
    )
    args = parser.parse_args()
    try:
        if args.release_dir is None:
            write_standalone(args.output)
        else:
            print(write_release(args.release_dir))
    except (OSError, ValueError, SyntaxError) as error:
        parser.exit(1, f'{parser.prog}: {error}\n')


if __name__ == '__main__':
    main()
