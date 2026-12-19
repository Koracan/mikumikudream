import code
from _pyrepl.console import InteractiveColoredConsole


class Shell(InteractiveColoredConsole):
    runsource = code.InteractiveConsole.runsource
    submit = InteractiveColoredConsole.runsource

    def _resize(self):
        from PySide6.QtCore import QObject
        from mmdm import window
        container = window._scene().findChild(QObject, "mmdm_console_container")
        self.widget.resize(round(container.width()), round(container.height()))

    def attach(self):
        from PySide6.QtCore import QObject
        from mmdm import window
        from qtpy_console import create_console

        if hasattr(self, "widget"):
            self._resize()
            return
        container = window._scene().findChild(QObject, "mmdm_console_container")
        widget = create_console(self, window.window().console_block)
        widget.winId()
        self.widget = widget
        if not container.setProperty("window", widget.windowHandle()):
            raise RuntimeError("Cannot embed Python console")
        container.widthChanged.connect(self._resize)
        container.heightChanged.connect(self._resize)

    def detach(self):
        if hasattr(self, "widget"):
            self.widget.windowHandle().hide()
            del self.widget
