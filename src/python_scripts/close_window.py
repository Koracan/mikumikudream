import mmdm
import mmdm_dialogs
from PySide6.QtGui import QGuiApplication

QUIT_BUTTONS = (('save', 'dialog.quit.save'), ('discard', 'dialog.quit.discard'), ('cancel', 'dialog.quit.cancel'))


def _the_window():
    window = QGuiApplication.focusWindow()
    if window is not None:
        return window
    windows = QGuiApplication.topLevelWindows()
    return windows[0] if windows else None


def _close_the_window():
    window = _the_window()
    if window is None:
        print('the window was left open: this run has no window to close')
        return
    window.close()


def main():
    if not mmdm.invoke_operator('state')['data']['dirty']:
        _close_the_window()
        return
    answer = mmdm_dialogs.choice('dialog.quit.title', 'dialog.quit.question', QUIT_BUTTONS)
    if answer is None:
        print('the window was left open: nobody answered')
        return
    if answer == 'cancel':
        return
    if answer == 'save':
        import commands
        commands.the_commands.save_project()
        if mmdm.invoke_operator('state')['data']['dirty']:
            print('the window was left open: the project was not saved')
            return
    _close_the_window()


main()
