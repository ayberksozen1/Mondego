"""Keep the package metadata in step with the source tree.

`pyproject.toml` lists the packages that pip installs, because the assets in src/assets are
installed inside the package as `yard_sim.assets`. A new subpackage that is missing from the
list would be left out of an installed copy, so this check compares the list with the source
tree. It also checks the asset mapping, the version, the `mondego` command, the pinned
Panda3D version, and that the licence, the launcher's copy of it and the citation metadata
agree with the source.
"""

import ast
import json
import re
import tomllib
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
SOURCE = PROJECT / 'src'


def check(game=None):
    """Called by verify.py with the game under test; this check reads the checkout's metadata."""
    metadata = tomllib.loads((PROJECT / 'pyproject.toml').read_text(encoding='utf-8'))
    setuptools = metadata['tool']['setuptools']

    packages = {'.'.join(path.parent.relative_to(SOURCE).parts) for path in (SOURCE / 'yard_sim').rglob('__init__.py')}
    listed = set(setuptools['packages'])
    assert listed == packages | {'yard_sim.assets'}, (
        f'pyproject.toml packages: missing {sorted(packages - listed)}, '
        f'extra {sorted(listed - packages - {"yard_sim.assets"})}'
    )

    assert setuptools['package-dir'] == {'': 'src', 'yard_sim.assets': 'src/assets'}, setuptools['package-dir']
    assert setuptools['package-data'] == {'yard_sim.assets': ['**/*']}, setuptools['package-data']
    assert (SOURCE / 'assets' / 'settings' / 'strings.json').is_file(), 'src/assets is missing'

    assert setuptools['dynamic']['version'] == {'attr': 'yard_sim.__version__'}
    init = (SOURCE / 'yard_sim' / '__init__.py').read_text(encoding='utf-8')
    version = re.search(r"^__version__ = '(\d+\.\d+\.\d+)'$", init, re.MULTILINE)
    assert version, 'yard_sim/__init__.py must set __version__'

    module, _, function = metadata['project']['scripts']['mondego'].partition(':')
    cli = (SOURCE / Path(*module.split('.'))).with_suffix('.py').read_text(encoding='utf-8')
    assert f'def {function}(' in cli, f'{module} has no {function}()'

    pinned = (PROJECT / 'requirements.txt').read_text(encoding='utf-8').split()
    assert 'panda3d==1.10.16' in pinned, pinned
    assert 'panda3d>=1.10.16,<1.11' in metadata['project']['dependencies'], metadata['project']['dependencies']

    assert metadata['project']['license'] == 'MIT', metadata['project'].get('license')
    assert metadata['project']['license-files'] == ['LICENSE'], metadata['project']['license-files']
    licence = (PROJECT / 'LICENSE').read_text(encoding='utf-8')
    assert licence.startswith('MIT License\n') and 'Permission is hereby granted, free of charge' in licence
    # The single-file release begins with the launcher's docstring, so the licence travels with it.
    launcher = ast.get_docstring(ast.parse((SOURCE / 'mondego.py').read_text(encoding='utf-8')))
    assert licence.strip() in launcher, 'src/mondego.py must carry the text of LICENSE'
    citation = (PROJECT / 'CITATION.cff').read_text(encoding='utf-8')
    assert re.search(rf'^version: "{version[1]}"$', citation, re.MULTILINE), 'CITATION.cff names another release'
    assert re.search(r'^license: MIT$', citation, re.MULTILINE), 'CITATION.cff must name the licence'

    check_text_keys()


def check_text_keys():
    """Every text the code asks for by name is in strings.json, also the names built at run time.

    A missing name raises KeyError on the screen that shows it. Names written in full are read
    from the source; the names that the code builds from parts are listed here.
    """
    texts = json.loads((SOURCE / 'assets' / 'settings' / 'strings.json').read_text(encoding='utf-8'))
    asked = set()
    for path in (SOURCE / 'yard_sim').rglob('*.py'):
        asked.update(re.findall(r"""localized_text\(\s*['"]([^'"]+)['"]\s*\)""", path.read_text(encoding='utf-8')))
    assert len(asked) > 1000, 'the scan for text names found too few calls'
    missing = sorted(asked - set(texts))
    assert not missing, f'strings.json lacks {missing[:10]}'
    # The offer card's finish estimate adds "_one" when the offer finishes one day early or late.
    built = [f'offer.finish_{side}{suffix}' for side in ('spare', 'late') for suffix in ('', '_one')]
    missing = [name for name in built if name not in texts]
    assert not missing, f'strings.json lacks {missing}'


if __name__ == '__main__':
    check()
    print('PASS check_packaging_logic')
