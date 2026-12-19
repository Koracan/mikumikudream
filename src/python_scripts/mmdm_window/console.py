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

        container = window._scene().findChild(QObject, "mmdm_console_container")
        if hasattr(self, "widget"):
            self._resize()
            self.widget.windowHandle().show()
            return
        widget = create_console(self, window.window().console_block)
        widget.winId()
        if not container.setProperty("window", widget.windowHandle()):
            raise RuntimeError("Cannot embed Python console")
        self.widget = widget
        widget.windowHandle().show()
        container.widthChanged.connect(self._resize)
        container.heightChanged.connect(self._resize)

    def detach(self):
        if hasattr(self, "widget"):
            self.widget.windowHandle().hide()
            del self.widget
