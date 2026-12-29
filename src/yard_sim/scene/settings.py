"""Settings rendering for the 3D harbor."""

from panda3d.core import ConfigPageManager, StringStream

from yard_sim import SHIPYARD_NAME

WINDOW_RESOLUTION = (1920, 1080)


def configure_window():
    """Apply the windowed fallback size and renderer settings."""
    page = ConfigPageManager.getGlobalPtr().makeExplicitPage('Shipyard window defaults')
    page.setSort(1)
    settings = f"""window-title {SHIPYARD_NAME}
win-size {WINDOW_RESOLUTION[0]} {WINDOW_RESOLUTION[1]}
sync-video true
framebuffer-multisample true
multisamples 4
audio-library-name p3openal_audio
"""
    page.readPrc(StringStream(settings.encode('ascii')))


configure_window()
