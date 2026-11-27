from mmdm import i18n
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

_OFFSCREEN = 'offscreen'


def _nobody_can_answer(asked):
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
