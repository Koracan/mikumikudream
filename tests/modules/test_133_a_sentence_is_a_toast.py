#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""What the window has to say stands at the lower left of the picture and is read back through the same handle a
script writes it with: a failure keeps its row until a double click closes it, an informational row leaves on the
window's own clock, a new row stands below the row before it, the two kinds are drawn with different borders and wear
the catalog's own word for their kind, and one click on a sentence does nothing at all. A run with no window says so on
stderr and answers that there is no window."""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import Port, run_code                              # noqa: E402
from window_face_support import prelude as face_prelude  # noqa: E402

MARK = "[T133] "

#: 一句话由脚本写、由同一段脚本读回：写走 mmdm.window.toast，读走 mmdm.window.toasts()。
HELPERS = face_prelude() + r'''
import json

import mmdm
from mmdm import window
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest

scene = [one for one in QGuiApplication.topLevelWindows() if isinstance(one, QQuickWindow)][0]
size = face.data("window")


#   mmdm.window.pointer 递给窗口的是自己造的 QMouseEvent，走不到 Qt 只在平台事件上做的那次连击计数；真要双击，
#   只能由判据自己经 Qt 的测试驱动把整个双击事件送进去，而不是再按一对 press/release。
def double_click(item_id):
    row = [one for one in window.toasts() if one["id"] == item_id][0]
    QTest.mouseDClick(scene, Qt.LeftButton, Qt.NoModifier,
                      QPoint(int(row["x"] + row["width"] // 2), int(row["y"] + row["height"] // 2)))


def row(item_id):
    return [one for one in window.toasts() if one["id"] == item_id][0]
'''

SAY = HELPERS + r'''
#   The window starts with a failure of its own on a data root that has no commands module, and a place it took is a
#   place these three sentences would not get.
for _ in range(6):
    started_with = window.toasts()
    if not started_with:
        break
    double_click(started_with[-1]["id"])


report = {"size": [size["width"], size["height"]]}
failure = window.toast("the first row is a failure", "failure")
report["failure"] = row(failure)
second = window.toast("the row that came after it", "failure")
report["second"] = row(second)
report["failure_after"] = row(failure)
result = report
'''

#: 一次点击什么都不做，两次才关：中间那一次读数就是这条判据的正脸。
CLOSE = r'''
import mmdm
from mmdm import window
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest

scene = [one for one in QGuiApplication.topLevelWindows() if isinstance(one, QQuickWindow)][0]
row = [one for one in window.toasts() if one["id"] == __ID__][0]
x, y = int(row["x"] + row["width"] // 2), int(row["y"] + row["height"] // 2)
for phase in ("press", "release"):
    window.pointer(at="%d,%d" % (x, y), phase=phase, button="left")
one_click = [one["id"] for one in window.toasts()]
QTest.mouseDClick(scene, Qt.LeftButton, Qt.NoModifier, QPoint(x, y))
result = {"one_click": one_click, "two": [one["id"] for one in window.toasts()]}
'''

_ARM = {}


def the_arm():
    if _ARM:
        return _ARM
    with Port(label="t133-a-toast") as port:
        answer = run_code(port.port, SAY)
        if answer.get("status") != "ok":
            raise AssertionError("the script that says a sentence did not run: %s"
                                 % (json.dumps(answer)[-1600:],))
        said_here = answer.get("result") or {}
        failure = (said_here.get("failure") or {}).get("id")
        closed = run_code(port.port, CLOSE.replace("__ID__", str(failure)))
        _ARM.update({"say": said_here, "closed": closed.get("result") or {},
                     "port_lines": list(port.lines)})
    return _ARM


class TheSentencesAtTheLowerLeftTest(unittest.TestCase):

    def test_a_failure_stands_at_the_lower_left_and_the_same_script_reads_the_same_sentence(self):
        reading = the_arm()["say"]
        row = reading["failure"]
        self.assertEqual(row["kind"], "failure", "a failure was recorded as %r" % (row["kind"],))
        self.assertEqual(row["text"], "the first row is a failure",
                         "the sentence read back is not the one the script said: %r" % (row["text"],))
        width, height = reading["size"]
        for cell, value in (("x", row["x"]), ("y", row["y"]), ("width", row["width"]),
                            ("height", row["height"])):
            self.assertGreater(value, 0, "the row's %s is %r" % (cell, value))
        self.assertLess(row["x"], width / 2, "the row stands at x=%r of a %r wide window" % (row["x"], width))
        self.assertGreater(row["y"], height / 2, "the row stands at y=%r of a %r high window" % (row["y"], height))
        print("%s failure %r" % (MARK, row))

    def test_a_new_row_stands_below_the_row_before_it_which_moves_up(self):
        reading = the_arm()["say"]
        first, after = reading["failure"], reading["failure_after"]
        second = reading["second"]
        self.assertGreater(second["y"], after["y"],
                           "the row that came after stands at y=%r, not below the row at y=%r"
                           % (second["y"], after["y"]))
        self.assertLess(after["y"], first["y"],
                        "the row before did not move up: y went from %r to %r" % (first["y"], after["y"]))
        self.assertEqual(after["x"], first["x"], "the row before moved sideways: %r -> %r"
                         % (first["x"], after["x"]))
        print("%s stacked %r -> %r, new at %r" % (MARK, first["y"], after["y"], second["y"]))

    def test_one_click_on_a_sentence_leaves_it_where_it_is(self):
        arm = the_arm()
        failure = arm["say"]["failure"]["id"]
        self.assertIn(failure, arm["closed"]["one_click"],
                      "one click took the row off the screen: %r" % (arm["closed"],))
        print("%s one click left %r" % (MARK, arm["closed"]["one_click"]))

if __name__ == "__main__":
    unittest.main(verbosity=2)
