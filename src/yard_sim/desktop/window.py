"""Fit the game window inside the visible screen area, using AppKit on macOS."""

import math
import os


def _mac_visible_screen():
    """Return the main screen's usable bounds as top-left relative AppKit points."""
    import ctypes as c

    class ScreenRect(c.Structure):
        _fields_ = [(name, c.c_double) for name in ('x', 'y', 'width', 'height')]

    try:
        # Loading AppKit registers NSScreen with the Objective-C runtime.
        c.CDLL('/System/Library/Frameworks/AppKit.framework/AppKit')
        objc = c.CDLL('/usr/lib/libobjc.A.dylib')
        pointer = c.c_void_p
        get_class = c.CFUNCTYPE(pointer, c.c_char_p)(('objc_getClass', objc))
        selector = c.CFUNCTYPE(pointer, c.c_char_p)(('sel_registerName', objc))
        send_object = c.CFUNCTYPE(pointer, pointer, pointer)(('objc_msgSend', objc))
        screen_class = get_class(b'NSScreen')
        screen = send_object(screen_class, selector(b'mainScreen')) if screen_class else None
        if screen:
            # Intel uses a dedicated entry point for a four-double structure return.
            if os.uname().machine == 'x86_64':
                send_rect = c.CFUNCTYPE(None, c.POINTER(ScreenRect), pointer, pointer)(('objc_msgSend_stret', objc))

                def screen_rect(method):
                    rect = ScreenRect()
                    send_rect(c.byref(rect), screen, selector(method))
                    return rect
            else:
                send_rect = c.CFUNCTYPE(ScreenRect, pointer, pointer)(('objc_msgSend', objc))

                def screen_rect(method):
                    return send_rect(screen, selector(method))

            frame, visible = screen_rect(b'frame'), screen_rect(b'visibleFrame')
            if visible.width > 0 and visible.height > 0:
                return (
                    math.ceil(visible.x - frame.x),
                    math.ceil(frame.y + frame.height - visible.y - visible.height),
                    math.floor(visible.width),
                    math.floor(visible.height),
                )
    except (OSError, AttributeError, ValueError):
        pass

    # Core Graphics display bounds are in the window coordinate space too.
    # Reserve menu and Dock space if AppKit's usable rectangle is unavailable.
    try:
        quartz = c.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
        main_display = c.CFUNCTYPE(c.c_uint32)(('CGMainDisplayID', quartz))
        display_bounds = c.CFUNCTYPE(ScreenRect, c.c_uint32)(('CGDisplayBounds', quartz))
        frame = display_bounds(main_display())
        if frame.width > 0 and frame.height > 90:
            return (0, 38, math.floor(frame.width), math.floor(frame.height) - 90)
    except (OSError, AttributeError, ValueError):
        pass
    return None


def _window_within_screen(size, area, *, decorated=True):
    """Fit and center the content rectangle within a desktop work area."""
    left, top, screen_width, screen_height = area
    gutter = 10
    titlebar = 34 if decorated else 0
    width = min(size[0], max(1, screen_width - 2 * gutter))
    height = min(size[1], max(1, screen_height - titlebar - 2 * gutter))
    x = left + (screen_width - width) // 2
    y = top + titlebar + (screen_height - titlebar - height) // 2
    return width, height, x, y
