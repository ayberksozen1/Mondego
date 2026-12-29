"""Load game text and media from the source distribution."""

import json
from pathlib import Path


# Asset loaders for the source distribution.
def _asset_directory():
    """The asset folder: beside the package in the source tree, inside it once installed with pip."""
    package = Path(__file__).resolve().parent
    source_tree = package.parent / 'assets'
    return source_tree if source_tree.is_dir() else package / 'assets'


ASSET_DIRECTORY = _asset_directory()


def _read_catalog(filename):
    return json.loads((ASSET_DIRECTORY / 'settings' / filename).read_text(encoding='utf-8'))


def _read_media(filename, *, binary=False):
    data = (ASSET_DIRECTORY / filename).read_bytes()
    return data if binary else data.decode('ascii')


# End asset loaders.
TEXT = _read_catalog('strings.json')


def localized_text(text_key):
    """The interface text for a key of strings.json."""
    return TEXT[text_key]
