from functools import cache
import sys

from PySide6.QtCore import QCoreApplication, QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

import mmdm
from mmdm import i18n
from PySide6.QtQuick import QQuickWindow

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
    print("mmdm.window.%s: this run has no window, so there is nothing to say it on and nothing to read back" % entry,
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


def message(key, english, *values):
    template = i18n.tr(key)
    if _window() is None:
        print(english)
        return
    toast(english if template == key else template % values)


@cache
def _scene():
    #   Keep the scene wrapper alive so PySide does not invalidate wrappers returned by findChild.
    scene = next((one for one in QGuiApplication.topLevelWindows()
                  if isinstance(one, QQuickWindow) and one.objectName() == "mmdm_main_window"), None)
    if scene is None:
        raise RuntimeError("the application has no Qt Quick window")
    return scene


def _connect_action(action, function):
    run = mmdm.callback(function)
    action.triggered.connect(lambda *_: run())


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


_OFFSCREEN = 'offscreen'


def _nobody_can_answer(asked):
    if _window() is None:
        print('no answer for the %s dialog: this run has no window, so there is nothing to show it on and nothing to'
              ' read back' % asked, file=sys.stderr, flush=True)
        return True
    if QGuiApplication.platformName() != _OFFSCREEN:
        return False
    print('no answer for the %s dialog: this run draws on the offscreen platform, where a modal box is never shown and'
          ' would wait forever, so nobody could answer it; nothing was done' % asked)
    return True


def _parent():
    window = QApplication.activeWindow()
    if window is not None:
        return window
    widgets = QApplication.topLevelWidgets()
    return widgets[0] if widgets else None


def _stand_over_the_main_window(dialog):
    if dialog.parent() is not None:
        return
    main = QGuiApplication.focusWindow()
    if main is None:
        windows = QGuiApplication.topLevelWindows()
        main = windows[0] if windows else None
    if main is None:
        return
    dialog.winId()
    handle = dialog.windowHandle()
    if handle is not None:
        handle.setTransientParent(main)


def _filters(filters):
    named = ['%s (%s)' % (i18n.tr(key), globs) for key, globs in filters]
    return named + ['%s (*)' % i18n.tr('dialog.filter.all')]


def _path(caption_key, filters, accept_mode):
    if _nobody_can_answer('file'):
        return None
    dialog = QFileDialog(_parent(), i18n.tr(caption_key))
    dialog.setAcceptMode(accept_mode)
    dialog.setFileMode(QFileDialog.ExistingFile if accept_mode == QFileDialog.AcceptOpen else QFileDialog.AnyFile)
    dialog.setNameFilters(_filters(filters))
    _stand_over_the_main_window(dialog)
    if dialog.exec() != QFileDialog.Accepted:
        return None
    chosen = dialog.selectedFiles()
    return chosen[0] if chosen else None


def open_path(caption_key, filters):
    return _path(caption_key, filters, QFileDialog.AcceptOpen)


def save_path(caption_key, filters):
    return _path(caption_key, filters, QFileDialog.AcceptSave)


def integer(title_key, label_key, value, minimum, maximum):
    if _nobody_can_answer('number'):
        return None
    dialog = QInputDialog(_parent())
    dialog.setWindowTitle(i18n.tr(title_key))
    dialog.setLabelText(i18n.tr(label_key))
    dialog.setInputMode(QInputDialog.IntInput)
    dialog.setIntMinimum(minimum)
    dialog.setIntMaximum(maximum)
    dialog.setIntValue(value)
    dialog.setOkButtonText(i18n.tr('dialog.number_accept'))
    dialog.setCancelButtonText(i18n.tr('dialog.number_dismiss'))
    _stand_over_the_main_window(dialog)
    if dialog.exec() != QInputDialog.Accepted:
        return None
    return dialog.intValue()


def choice(title_key, question_key, buttons):
    if _nobody_can_answer('question'):
        return None
    box = QMessageBox(_parent())
    box.setWindowTitle(i18n.tr(title_key))
    box.setText(i18n.tr(question_key))
    offered = []
    clicked = []
    for answer, label_key in buttons:
        button = box.addButton(i18n.tr(label_key), QMessageBox.AcceptRole)
        button.clicked.connect(lambda _checked=False, button=button: clicked.append(button))
        offered.append((button, answer))
    if offered:
        box.setEscapeButton(offered[-1][0])
    _stand_over_the_main_window(box)
    box.exec()
    if not clicked:
        return None
    for button, answer in offered:
        if clicked[0] is button:
            return answer
    return None
