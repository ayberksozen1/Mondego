"""Mist blue surfaces, navy lettering and status signals for the shipyard."""

FRAME = '#A6B8C6'
BASE = '#B6C7D3'
PANEL = '#D5E0E7'
SURFACE = '#C6D4DF'
RAISED = '#B5C7D4'
BORDER = '#8395A3'
PAPER = '#F1F5F7'
ART_PAPER = '#FFFFFF'
VESSEL_PAPER = ART_PAPER
SHADOW = '#1C2936'
TEXT = '#101E2B'
MUTED = '#233442'
ACCENT = '#2B4C70'
SELECTED = '#B7CBDC'
SUCCESS = '#2C503F'
WARNING = '#583316'
DANGER = '#69282D'
INFO = '#314C67'
DISABLED_BG = '#C4D0D9'
DISABLED_FG = '#415361'
TAB_LINE_HEIGHT = 4

# Frame order is normal, pressed, rollover, then disabled (set by the HUD).
BUTTON_STYLES = {
    'normal': (RAISED, '#AABDCB', '#C9D8E2', TEXT),
    'nav': (SURFACE, '#B1C4D2', '#D6E2EA', MUTED),
    'catalogue-filter': (VESSEL_PAPER, '#DBDEE0', '#EFF0F1', TEXT),
    'metric': (SURFACE, '#B1C4D2', '#D6E2EA', TEXT),
    'cash': ('#BDDDD8', '#A7C9C4', '#D1E9E5', '#234E4B'),
    # Score cards keep their category hue when pressed or hovered.
    'score-environment': ('#D2E4CD', '#B5CFB1', '#E1EFDD', '#33583B'),
    'score-morale': ('#F2E2B9', '#DBC996', '#F8EBD0', '#6A501F'),
    'score-safety': ('#D8D8D8', '#BFBFBF', '#E9E9E9', '#414141'),
    'score-maintenance': ('#E9D1C0', '#D4B6A1', '#F3E2D6', '#6B4A38'),
    'score-technology': ('#DDD5ED', '#C6B9DB', '#EAE2F5', '#584269'),
    'selected': ('#96B5CF', '#86A7C3', '#A8C3DA', '#0E1D2A'),
    'primary': ('#41596E', '#354B60', '#4D6B80', '#FAFBFD'),
    'gold': ('#3A5775', '#2F4660', '#496C8B', '#FCFBF8'),
    'danger': ('#824849', '#733C3D', '#915354', '#FFF2EF'),
    'difficulty-card': ('#00000000', '#263A4F24', '#FFFFFF25', TEXT),
}
