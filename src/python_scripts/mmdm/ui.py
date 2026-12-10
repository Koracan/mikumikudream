import sys

from PySide6.QtCore import QCoreApplication, QObject
from PySide6.QtGui import QGuiApplication

#   The key the window hangs itself on when it starts, and the one answer a run without one gives back.
WINDOW_KEY = 'mmdm_backend'
NO_WINDOW = 'no window'

_KEYS = ('info', 'failure')

#   The item the picture is drawn on: a canvas is what that widget is, so whoever needs one asks it instead of working a
#   pair out from this window's geometry.
VIEWPORT_ITEM = 'mmdm_viewport'


def _window():
    application = QCoreApplication.instance()
    return None if application is None else application.property(WINDOW_KEY)


def _no_window(entry):
    #   A run with no window is a normal run: a script that says something to a window the run does not have is told so
    #   on stderr and goes on, because the sentence is not what the script was for.
    print("mmdm.ui.%s: this run has no window, so there is nothing to say it on and nothing to read back" % entry,
          file=sys.stderr, flush=True)
    return NO_WINDOW


def window():
    found = _window()
    if found is None:
        return _no_window('window')
    return found


def toast(text, kind='info'):
    if kind not in _KEYS:
        raise ValueError("toast: kind must be one of %s" % ', '.join(_KEYS))
    window = _window()
    if window is None:
        return _no_window('toast')
    return int(window.raise_toast(str(text), kind))


def viewport_canvas():
    for window in QGuiApplication.topLevelWindows():
        item = window.findChild(QObject, VIEWPORT_ITEM)
        if item is not None:
            return int(item.property('width')), int(item.property('height'))
    return _no_window('viewport_canvas')


def port_text():
    window = _window()
    if window is None:
        return _no_window('port_text')
    return window.property('portText') or ''


def toasts():
    window = _window()
    if window is None:
        return _no_window('toasts')
    return [dict(one) for one in window.toasts_read()]


def export_popup():
    window = _window()
    if window is None:
        return _no_window('export_popup')
    return dict(window.export_popup())


def refresh_widgets():
    window = _window()
    if window is None:
        return _no_window('refresh_widgets')
    return dict(window.refresh_widgets())


def press_key(key, ctrl=False, shift=False, alt=False):
    window = _window()
    if window is None:
        return _no_window('press_key')
    return dict(window.press_key(str(key), bool(ctrl), bool(shift), bool(alt)))


def pointer(at, phase, notches=1, button='left', held=False, ctrl=False, shift=False, alt=False):
    window = _window()
    if window is None:
        return _no_window('pointer')
    return dict(window.pointer(str(at), str(phase), int(notches), str(button), bool(held), bool(ctrl),
                              bool(shift), bool(alt)))


def console(code):
    window = _window()
    if window is None:
        return _no_window('console')
    return dict(window.console_line(str(code)))
