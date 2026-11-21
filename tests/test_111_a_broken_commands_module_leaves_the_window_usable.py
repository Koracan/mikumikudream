#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: it starts the window program on a data root whose commands module is broken, and judges that window.
"""A commands module that cannot be imported leaves a window that opens: every row that runs one of its commands off,
the reason on the status line, a C++ row still working and the window's own close button still closing it."""
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402
from control_port_support import window_environment  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402

TMP = tmp_root.tmp_dir("t111-broken-commands")
DATA = os.path.join(TMP, "data")
DRIVER = os.path.join(TMP, "the-broken-commands-driver.py")
MARK = "[T111] "
DATA_ROWS = ("mmdm_action_import_pmx", "mmdm_action_import_vmd", "mmdm_action_open_project",
             "mmdm_action_save_project", "mmdm_action_export_baked_vmd", "mmdm_action_edit_start_frame",
             "mmdm_action_quit")
BROKEN = "import a_module_this_build_does_not_carry\n"

SOURCE = r'''
import json
import sys

from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine
from PySide6.QtQuick import QQuickWindow

import mmdm

MARK = __MARK__
DATA_ROWS = __DATA_ROWS__

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
backend = QQmlEngine.contextForObject(scene).contextProperty("backend")
reading = {"windows": len(QGuiApplication.topLevelWindows()),
           "ready": backend.property("commandsReady"),
           "problem": backend.property("commandsProblem"),
           "status": backend.property("statusText"),
           "enabled": {},
           "visible_before": scene.isVisible()}
for name in DATA_ROWS + ("mmdm_action_new_project",):
    reading["enabled"][name] = scene.findChild(QObject, name).property("enabled")
mmdm.invoke_operator("set_start_frame", frame=5)
reading["dirty_before_the_new_row"] = mmdm.invoke_operator("state")["data"]["dirty"]
scene.findChild(QObject, "mmdm_action_new_project").trigger(None)
reading["dirty_after_the_new_row"] = mmdm.invoke_operator("state")["data"]["dirty"]
scene.close()
reading["visible_after_the_close_button"] = scene.isVisible()
print(MARK + json.dumps(reading, sort_keys=True, ensure_ascii=False))
'''

_ARM = []


def a_data_root_with_a_broken_commands_module():
    environment = gui_environment()
    scripts = os.path.join(os.path.dirname(os.path.abspath(environment.exe)), "python_scripts")
    here = os.path.join(DATA, "python_scripts")
    shutil.rmtree(DATA, ignore_errors=True)
    shutil.copytree(scripts, here)
    with open(os.path.join(here, "commands.py"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(BROKEN)
    with open(DRIVER, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SOURCE.replace("__MARK__", repr(MARK)).replace("__DATA_ROWS__", repr(DATA_ROWS)))
    return environment


def the_arm():
    if _ARM:
        return _ARM[0]
    environment = a_data_root_with_a_broken_commands_module()
    environ = window_environment()
    environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
    environ["MMDM_DATA_DIR"] = DATA
    proc = subprocess.run([environment.exe, "python", DRIVER], cwd=ROOT, env=environ, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    reading = None
    for line in (proc.stdout or "").splitlines():
        if line.startswith(MARK):
            reading = json.loads(line[len(MARK):])
    _ARM.append({"proc": proc, "reading": reading})
    return _ARM[0]


class ABrokenCommandsModuleTest(unittest.TestCase):

    def reading(self):
        arm = the_arm()
        self.assertEqual(arm["proc"].returncode, 0,
                         "the window did not end green on a broken commands module: %s"
                         % ((arm["proc"].stderr or arm["proc"].stdout or "")[-1400:],))
        self.assertIsNotNone(arm["reading"],
                             "the window printed no %s line: %s"
                             % (MARK.strip(), ((arm["proc"].stderr or "") + (arm["proc"].stdout or ""))[-1400:]))
        return arm["reading"], arm["proc"]

    def test_the_window_opens_and_says_why_the_commands_module_is_not_there(self):
        reading, proc = self.reading()
        self.assertEqual(reading["windows"], 1, "the window did not open: %r" % (reading["windows"],))
        self.assertIs(reading["ready"], False, "the broken commands module was published anyway")
        self.assertTrue(reading["problem"], "commandsProblem is empty although the module could not be imported")
        self.assertIn("commands.py", reading["problem"],
                      "the reason does not name the file that could not be imported: %r" % (reading["problem"],))
        self.assertIn(reading["problem"], reading["status"],
                      "the status line does not carry the reason (%r is not in %r)"
                      % (reading["problem"], reading["status"]))
        self.assertIn("failed:", reading["status"],
                      "the status line does not say the window failed at something: %r" % (reading["status"],))
        self.assertIn(reading["problem"], proc.stderr,
                      "the reason was not written to stderr: %r"
                      % ((proc.stderr or "")[-1400:],))
        print("%s broke: %r" % (MARK, reading["status"]))

    def test_the_data_rows_are_off_and_a_cpp_row_still_works(self):
        reading, _proc = self.reading()
        for name in DATA_ROWS:
            self.assertIs(reading["enabled"][name], False,
                          "the row %r is on although its command cannot run" % (name,))
        self.assertIs(reading["enabled"]["mmdm_action_new_project"], True,
                      "the C++ row was switched off with the data rows")
        self.assertIs(reading["dirty_before_the_new_row"], True,
                      "the session was not unsaved before the C++ row ran: %r" % (reading,))
        self.assertIs(reading["dirty_after_the_new_row"], False,
                      "the C++ row did not land on the session: %r" % (reading,))
        print("%s rows: %r" % (MARK, reading["enabled"]))

    def test_the_windows_own_close_button_still_closes_it(self):
        reading, _proc = self.reading()
        self.assertIs(reading["visible_before"], True, "the window was not up before its close button was pressed")
        self.assertIs(reading["visible_after_the_close_button"], False,
                      "the window's own close button did not close it")
        print("%s closed: %r -> %r" % (MARK, reading["visible_before"], reading["visible_after_the_close_button"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
