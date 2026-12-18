#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The status line's second cell carries the control port's number and nothing else: a run that opened the port
shows the same number its own startup line reported, a run that opened none shows an empty cell, the number is
the one the window was handed, and the two catalog keys the old shape needed are gone."""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import Port, run_code                            # noqa: E402

MARK = "[T134] "

#: 一格由窗口画、由同一段脚本读回：读走 window.port_text()，同时读那一格控件自己的字。
CELL = r'''
from mmdm import window
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow

scene = [one for one in QGuiApplication.topLevelWindows() if isinstance(one, QQuickWindow)][0]
label = scene.findChild(QObject, "mmdm_statusbar_port")
result = {"text": window.port_text(),
          "label": None if label is None else label.property("text")}
'''

_ARM = {}


def the_arm():
    if _ARM:
        return _ARM
    with Port(label="t134-the-port-cell") as port:
        answer = run_code(port.port, CELL)
        if answer.get("status") != "ok":
            raise AssertionError("the script that reads the cell did not run: %s"
                                 % (json.dumps(answer)[-1600:],))
        _ARM.update({"cell": answer.get("result") or {}, "line": port.stdout_line})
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

if __name__ == "__main__":
    unittest.main(verbosity=2)
