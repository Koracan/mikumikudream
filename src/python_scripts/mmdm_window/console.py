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

    def _focus_changed(self, target):
        if not getattr(self, "_opening", False) or target is not self._control:
            return
        self._opening = False
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtGui import QGuiApplication
        from mmdm import window
        if QGuiApplication.mouseButtons() & Qt.MouseButton.LeftButton:
            return
        scene = window._scene()
        scene.requestActivate()
        if self._previous is not None:
            QTimer.singleShot(0, self._previous.forceActiveFocus)

    def attach(self):
        from PySide6.QtCore import QObject
        from PySide6.QtGui import QGuiApplication
        from mmdm import window
        from qtpy_console import create_console

        scene = window._scene()
        self._opening = True
        self._previous = scene.activeFocusItem()
        container = scene.findChild(QObject, "mmdm_console_container")
        if hasattr(self, "widget"):
            self._resize()
            return
        widget = create_console(self, window.window().console_block)
        widget.winId()
        self.widget = widget
        self._control = widget._control
        QGuiApplication.instance().focusObjectChanged.connect(self._focus_changed)
        if not container.setProperty("window", widget.windowHandle()):
            raise RuntimeError("Cannot embed Python console")
        container.widthChanged.connect(self._resize)
        container.heightChanged.connect(self._resize)

    def detach(self):
        if hasattr(self, "widget"):
            self.widget.windowHandle().hide()
            del self.widget
