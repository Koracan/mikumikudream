#!/usr/bin/env python3
"""The console belongs to this window and interpreter; closing it leaves the editor alive for reopening."""
import json
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402
from control_port_support import window_environment  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402

TMP = tmp_root.tmp_dir("t190-the-console-runs-in-the-window")
MARK = "[T190] "
SCRIPT = """
import json
import sys
from mmdm import window
import mmdm
from PySide6.QtCore import Qt, QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

assert "qtconsole" not in sys.modules
app = QApplication.instance()
backend = window.window()
window.console("kept = 42")
backend.setPanel("console", True)
window.refresh_widgets()
for _ in range(5):
    app.processEvents()
editors = [one for one in app.topLevelWidgets() if hasattr(one, "reader")]
assert len(editors) == 1, editors
editor = editors[0]
container = window._scene().findChild(QObject, "mmdm_console_container")
mmdm.ops.set_frame(frame=20)
assert window.press_key(key="left")["landed"] == "step_frame"
assert mmdm.ops.state()["frame"] == 19
assert QGuiApplication.focusObject() is not editor._control
assert editor.windowHandle().isVisible()
assert editor.size().width() == round(container.width())
assert editor.size().height() == round(container.height())
def press(key):
    QTest.keyClick(editor._control, key)
    app.processEvents()
def typein(text):
    QTest.keyClicks(editor._control, text)
    press(Qt.Key_Return)
typein("kept")
typein("if True:")
typein("kept += 1")
press(Qt.Key_Return)
typein("kept")
typein("1 / 0")
typein("kept")
assert "ZeroDivisionError" in editor._control.toPlainText()
typein("import mmdm")
typein("mmdm.ops.set_start_frame(frame=23)")
assert mmdm.ops.state()["start_frame"] == 23
backend.setPanel("console", False)
window.refresh_widgets()
for _ in range(5):
    app.processEvents()
assert not editor.windowHandle().isVisible()
backend.setPanel("console", True)
window.refresh_widgets()
for _ in range(20):
    app.processEvents()
editors = [one for one in app.topLevelWidgets() if hasattr(one, "reader")]
assert editors == [editor]
assert editor.windowHandle().isVisible()
assert editor.size().width() == round(container.width())
assert editor.size().height() == round(container.height())
typein("kept")
print(%r + json.dumps({"widgets": len(editors), "text": editor._control.toPlainText()}))
""" % MARK


class TheConsoleRunsInTheWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.script = os.path.join(TMP, "console.py")
        with open(cls.script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(SCRIPT)

    def test_the_embedded_console_uses_the_same_interpreter_and_survives_reopening(self):
        environment = gui_environment()
        environ = window_environment()
        environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
        environ["MMDM_DATA_DIR"] = TMP
        proc = subprocess.run([environment.exe, "python", self.script], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", cwd=ROOT, env=environ)
        output = (proc.stdout or "") + (proc.stderr or "")
        self.assertEqual(proc.returncode, 0, output)
        reading = next((json.loads(line[len(MARK):]) for line in (proc.stdout or "").splitlines()
                        if line.startswith(MARK)), None)
        self.assertIsNotNone(reading, output)
        self.assertEqual(reading["widgets"], 1)
        self.assertIn("43", reading["text"].rsplit("kept", 1)[-1])
        print(MARK + "exit clean, one embedded editor reopened")


if __name__ == "__main__":
    unittest.main(verbosity=2)
