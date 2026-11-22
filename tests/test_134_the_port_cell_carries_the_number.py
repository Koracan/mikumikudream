#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: it starts the window program and reads the port cell it drew, through the same handle a script uses.
"""The status line's second cell carries the control port's number and nothing else: a run that opened the port
shows the same number its own startup line reported, a run that opened none shows an empty cell, the number is
the one the window was handed, and the two catalog keys the old shape needed are gone."""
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

import tmp_root                                                            # noqa: E402
from control_port_support import Port, run_cli, run_code, window_environment  # noqa: E402
from gui_shell_support import gui_environment                              # noqa: E402

TMP = tmp_root.tmp_dir("t134-the-port-cell")
MARK = "[T134] "

#: 一格由窗口画、由同一段脚本读回：读走 mmdm_ui.port_text()，同时读那一格控件自己的字。
CELL = r'''
import mmdm_ui
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow

scene = [one for one in QGuiApplication.topLevelWindows() if isinstance(one, QQuickWindow)][0]
label = scene.findChild(QObject, "mmdm_statusbar_port")
result = {"text": mmdm_ui.port_text(),
          "label": None if label is None else label.property("text")}
'''

#: 端口关着的那一跑没有控制端口可进，所以要一段在窗口进程里跑的脚本：它把同一格印到 stdout。
CLOSED = r'''
import json

import mmdm_ui
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow

scene = [one for one in QGuiApplication.topLevelWindows() if isinstance(one, QQuickWindow)][0]
label = scene.findChild(QObject, "mmdm_statusbar_port")
print(__MARK__ + json.dumps({"text": mmdm_ui.port_text(),
                             "label": None if label is None else label.property("text")},
                            ensure_ascii=False))
'''

NO_WINDOW = r'''
import mmdm_ui

print("port_text=%s" % (mmdm_ui.port_text(),))
'''

CATALOG = os.path.join(ROOT, "i18n", "catalog.tsv")
GONE_KEYS = ("status.control_port", "status.control_port_off")

_ARM = {}


def _reading_of(stdout, mark):
    for line in (stdout or "").splitlines():
        if line.startswith(mark):
            return json.loads(line[len(mark):])
    return None


def the_closed_arm():
    """一跑端口关着的窗口：数据目录里写着 off，脚本在窗口进程里跑。"""
    environment = gui_environment()
    root = os.path.join(TMP, "closed")
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(os.path.join(os.path.dirname(os.path.abspath(environment.exe)), "python_scripts"),
                    os.path.join(root, "python_scripts"))
    os.makedirs(os.path.join(root, "config"))
    with open(os.path.join(root, "config", "control-port"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("off\n")
    driver = os.path.join(TMP, "closed-driver.py")
    with open(driver, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(CLOSED.replace("__MARK__", repr(MARK)))
    environ = window_environment()
    environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
    environ["MMDM_DATA_DIR"] = root
    proc = subprocess.run([environment.exe, "python", driver], cwd=ROOT, env=environ, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    return {"proc": proc, "reading": _reading_of(proc.stdout, MARK)}


def the_arm():
    if _ARM:
        return _ARM
    driver = os.path.join(TMP, "no-window-driver.py")
    os.makedirs(TMP, exist_ok=True)
    with open(driver, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(NO_WINDOW)
    no_window = run_cli("python", driver, env=dict(os.environ))
    with Port(label="t134-the-port-cell") as port:
        answer = run_code(port.port, CELL)
        if answer.get("status") != "ok":
            raise AssertionError("the script that reads the cell did not run: %s"
                                 % (json.dumps(answer)[-1600:],))
        _ARM.update({"cell": answer.get("result") or {}, "line": port.stdout_line,
                     "no_window": no_window, "closed": the_closed_arm()})
    return _ARM


class ThePortCellTest(unittest.TestCase):

    def test_a_window_that_opened_the_port_shows_that_number_and_nothing_else(self):
        arm = the_arm()
        cell = arm["cell"]
        reported = (arm["line"] or {}).get("port")
        self.assertIsNotNone(reported, "the startup line reported no port: %r" % (arm["line"],))
        self.assertEqual(cell.get("text"), reported,
                         "the cell reads %r where the startup line reported port=%r"
                         % (cell.get("text"), reported))
        self.assertEqual(cell.get("label"), reported,
                         "the cell the scene drew reads %r where the startup line reported port=%r"
                         % (cell.get("label"), reported))
        self.assertTrue(str(cell.get("text") or "").isdigit(),
                        "the cell carries more than the number: %r" % (cell.get("text"),))
        print("%s cell %r, startup line port=%r" % (MARK, cell.get("text"), reported))

    def test_a_window_that_opened_no_port_leaves_the_cell_empty(self):
        arm = the_arm()["closed"]
        proc = arm["proc"]
        self.assertEqual(proc.returncode, 0,
                         "the run with the port closed ended on %r: %s"
                         % (proc.returncode, ((proc.stderr or "") + (proc.stdout or ""))[-1400:]))
        reading = arm["reading"]
        self.assertIsNotNone(reading,
                             "the window printed no %s line: %s"
                             % (MARK.strip(), ((proc.stderr or "") + (proc.stdout or ""))[-1400:]))
        self.assertEqual(reading.get("text"), "", "the cell of a run with no port reads %r"
                         % (reading.get("text"),))
        self.assertEqual(reading.get("label"), "", "the cell the scene drew reads %r with no port"
                         % (reading.get("label"),))
        print("%s no port -> cell %r / label %r" % (MARK, reading.get("text"), reading.get("label")))

    def test_the_two_port_keys_the_old_shape_needed_are_gone_from_the_catalog(self):
        with open(CATALOG, encoding="utf-8") as handle:
            keys = set(line.split("\t")[0] for line in handle if line.strip() and not line.startswith("#"))
        left = sorted(key for key in GONE_KEYS if key in keys)
        self.assertEqual(left, [], "the catalog still carries %r" % (left,))
        print("%s keys gone from the catalog" % (MARK,))


class ARunWithNoWindowTest(unittest.TestCase):

    def test_the_module_says_there_is_no_window_and_answers_so_without_raising(self):
        proc = the_arm()["no_window"]
        self.assertEqual(proc.returncode, 0,
                         "the run without a window ended on %r: %s"
                         % (proc.returncode, (proc.stderr or proc.stdout or "")[-1400:]))
        self.assertIn("port_text=no window", proc.stdout or "",
                      "the reading did not answer that there is no window: %r" % ((proc.stdout or "")[-800:],))
        self.assertIn("no window", (proc.stderr or "").lower(),
                      "stderr says nothing about a missing window: %r" % ((proc.stderr or "")[-800:],))
        self.assertNotIn("Traceback", proc.stderr or "", "the run without a window raised: %r"
                         % ((proc.stderr or "")[-800:],))
        print("%s no window %r" % (MARK, (proc.stderr or "").strip().splitlines()[-1:]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
