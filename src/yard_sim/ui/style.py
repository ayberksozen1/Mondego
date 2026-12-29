"""Interface colours, fonts, text measurement and shared layout constants."""

import os
from functools import lru_cache
from pathlib import Path

from panda3d.core import Filename, TextNode, Texture

from yard_sim.resources import _read_media, localized_text
from yard_sim.ui import palette

# These names are also exposed to existing callers through yard_sim.api.
DARK_NAVY = palette.SHADOW
PANEL_SHADE = palette.PANEL
BORDER_COLOR = palette.BORDER
MAIN_TEXT_COLOR = palette.TEXT
SECONDARY_TEXT = palette.MUTED
AQUA_ACCENT = palette.ACCENT
ALERT_ORANGE = palette.WARNING


@lru_cache(maxsize=256)
def hud_color(color_value):
    if not isinstance(color_value, str):
        return color_value
    entry_code = color_value.lstrip('#')
    values = [int(entry_code[i : i + 2], 16) / 255 for i in range(0, len(entry_code), 2)]
    return tuple(values if len(values) == 4 else values + [1.0])


@lru_cache(maxsize=512)
def _button_text_width(font, text):
    """The width of `text` in ems, at least 0.1.

    Panda3D 1.10 does not measure an empty text: TextNode.getWidth() then returns a stale or
    uninitialised value, which made an empty caption shrink or show "…" at random. An empty
    text is therefore given the minimum without being measured.
    """
    if not text:
        return 0.1
    measure = TextNode('text measurement')
    measure.setFont(font)
    measure.setText(text)
    return max(0.1, measure.getWidth())


def load_ui_fonts(app):
    windows_folder = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    option_group = [
        (windows_folder / 'segoeui.ttf', windows_folder / 'segoeuib.ttf'),
        (windows_folder / localized_text('ui_fonts.options.1'), windows_folder / localized_text('ui_fonts.options.2')),
        ('/System/Library/Fonts/Supplemental/Arial.ttf', '/System/Library/Fonts/Supplemental/Arial Bold.ttf'),
        ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'),
        ('/usr/share/fonts/TTF/DejaVuSans.ttf', '/usr/share/fonts/TTF/DejaVuSans-Bold.ttf'),
        ('/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf', '/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf'),
    ]
    for par in option_group:
        if all(Path(f).is_file() for f in par):
            source_items = [app.loader.loadFont(Filename.fromOsSpecific(str(f)).getFullpath()) for f in par]
            for data_source in source_items:
                if data_source.getPixelsPerUnit() != 64:
                    data_source.setPixelsPerUnit(64)
                data_source.setMinfilter(Texture.FTLinearMipmapLinear)
            return source_items
    return (TextNode.getDefaultFont(),) * 2


CAMERA_RETURN_KEY = 'c'


_DIFFICULTY_IMAGE_RECTS = {
    'easy': (0, 0, 400, 304),
    'normal': (400, 0, 400, 304),
    'hard': (0, 304, 400, 304),
    'expert': (400, 304, 400, 304),
}


_DIFFICULTY_ATLAS = _read_media('atlas/difficulty.b85')


INTERFACE_TEXT_SCALES = (100,)
