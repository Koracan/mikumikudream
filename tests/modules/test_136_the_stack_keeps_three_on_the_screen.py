#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: it starts the window program and judges how many of its sentences stand at once through the control port.
"""The stack keeps three sentences on the screen and the rest wait their turn: the fourth row is not drawn, the head
of the queue takes a place the moment one is freed (by a click or by an informational row's own clock), closing a
lower row moves the rows above it down, and a sentence the window already has is not added twice - the call is handed
the number of the row that is already there."""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                                            # noqa: E402
from control_port_support import Port, run_code, wait_for_a_reading        # noqa: E402

TMP = tmp_root.tmp_dir("t136-three-on-screen")
MARK = "[T136] "

#: 窗口一起来就有的那几句（这一跑的数据目录里没有 commands 模块）先双击点掉，后面的读数从空屏幕算起。
#: mmdm.window.pointer 递给窗口的是自己造的 QMouseEvent，走不到 Qt 只在平台事件上做的那次连击计数；真要双击，
#: 只能由判据自己经 Qt 的测试驱动把整个双击事件送进去，而不是再按一对 press/release。
CLEAR = r'''
import mmdm
from mmdm import window
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest

scene = [one for one in QGuiApplication.topLevelWindows() if isinstance(one, QQuickWindow)][0]

for _ in range(6):
    rows = window.toasts()
    if not rows:
        break
    row = rows[-1]
    QTest.mouseDClick(scene, Qt.LeftButton, Qt.NoModifier,
                      QPoint(int(row["x"] + row["width"] // 2), int(row["y"] + row["height"] // 2)))
result = window.toasts()
'''

#: 同一句话两个类别：类别是句子的一部分，所以它是第二条。
SAME_WORDS = r'''
from mmdm import window

words = "the same words in the two kinds"
info = window.toast(words, "info")
failure = window.toast(words, "failure")
result = {"info": info, "failure": failure, "rows": window.toasts()}
'''

#: 连起四条：前三条在屏上，第四条在排队；再起那两句已经有的，屏上与队列都不该增加。
FOUR = r'''
from mmdm import window

names = ["the first row",
         "the second row",
         "the third row",
         "the fourth row"]
ids = [window.toast(text, "failure") for text in names]
rows = window.toasts()
result = {
    "names": names,
    "ids": ids,
    "rows": rows,
    "keys": sorted(rows[0]) if rows else [],
    "again": window.toast(names[0], "failure"),
    "waiting_again": window.toast(names[3], "failure"),
    "after_the_duplicates": window.toasts(),
}
'''

#: 一个句子的时钟腾出格子，队首接手同一个位置。
CLOCKS = r'''
from mmdm import window

ids = [window.toast("a failure that stays", "failure"),
       window.toast("another failure that stays", "failure"),
       window.toast("a note that leaves on its own", "info"),
       window.toast("a note that waits its turn", "info")]
result = {"ids": ids, "rows": window.toasts()}
'''

READ = r'''
from mmdm import window
result = window.toasts()
'''

#: 点掉一条：按读数里的矩形中心双击，不读像素。
CLICK = r'''
import mmdm
from mmdm import window
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest

scene = [one for one in QGuiApplication.topLevelWindows() if isinstance(one, QQuickWindow)][0]
row = [one for one in window.toasts() if one["id"] == __ID__][0]
QTest.mouseDClick(scene, Qt.LeftButton, Qt.NoModifier,
                  QPoint(int(row["x"] + row["width"] // 2), int(row["y"] + row["height"] // 2)))
result = window.toasts()
'''

CLICK_THE_LOWEST = r'''
import mmdm
from mmdm import window
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest

scene = [one for one in QGuiApplication.topLevelWindows() if isinstance(one, QQuickWindow)][0]
row = window.toasts()[-1]
QTest.mouseDClick(scene, Qt.LeftButton, Qt.NoModifier,
                  QPoint(int(row["x"] + row["width"] // 2), int(row["y"] + row["height"] // 2)))
result = window.toasts()
'''

_ARM = {}


def _must(answer, what):
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, json.dumps(answer)[-1600:]))
    return answer.get("result")


def the_arm():
    if _ARM:
        return _ARM
    with Port(label="t136-three-on-screen") as port:
        def reading():
            return _must(run_code(port.port, READ), "a reading of the rows") or []

        _must(run_code(port.port, CLEAR), "closing the rows the window started with")
        wait_for_a_reading(reading, lambda rows: not rows, attempts=400,
                           what="the rows the window started with leaving the screen")

        same = _must(run_code(port.port, SAME_WORDS), "one sentence in the two kinds")
        for left in (1, 0):
            _must(run_code(port.port, CLICK_THE_LOWEST), "closing the lowest row")
            wait_for_a_reading(reading, lambda rows, left=left: len(rows) == left, attempts=400,
                               what="the two kinds of one sentence leaving the screen")

        four = _must(run_code(port.port, FOUR), "four sentences in a row")
        _must(run_code(port.port, CLICK.replace("__ID__", str(four["ids"][2]))),
              "closing the lowest row")
        waited = wait_for_a_reading(
            reading,
            lambda rows: [one["id"] for one in rows] == [four["ids"][0], four["ids"][1], four["ids"][3]],
            attempts=400, what="the waiting row taking the place that was freed")
        _must(run_code(port.port, CLICK.replace("__ID__", str(four["ids"][3]))),
              "closing the row that took the place")
        closed_up = wait_for_a_reading(reading, lambda rows: len(rows) == 2, attempts=400,
                                       what="the rows above closing up")
        for left in (1, 0):
            _must(run_code(port.port, CLICK_THE_LOWEST), "closing the last failures")
            wait_for_a_reading(reading, lambda rows, left=left: len(rows) == left, attempts=400,
                               what="the failures leaving the screen")

        clocks = _must(run_code(port.port, CLOCKS), "a clock's place")
        filled = wait_for_a_reading(
            reading,
            lambda rows: [one["id"] for one in rows] == [clocks["ids"][0], clocks["ids"][1], clocks["ids"][3]],
            attempts=2000, what="the informational row's clock freeing a place")
        _ARM.update({"same": same, "four": four, "waited": waited, "closed_up": closed_up,
                     "clocks": clocks, "filled": filled, "port_lines": list(port.lines)})
    return _ARM


def row_of(rows, item_id):
    found = [one for one in rows if one["id"] == item_id]
    if not found:
        raise AssertionError("the window does not report row %r: %r" % (item_id, rows))
    return found[0]


class TheStackKeepsThreeOnTheScreenTest(unittest.TestCase):

    def test_four_in_a_row_and_only_three_stand_on_the_screen(self):
        four = the_arm()["four"]
        rows = four["rows"]
        self.assertEqual(len(rows), 3, "the screen holds %r rows: %r" % (len(rows), rows))
        self.assertEqual([one["id"] for one in rows], four["ids"][:3],
                         "the rows on the screen are not the first three: %r" % (rows,))
        self.assertNotIn(four["ids"][3], [one["id"] for one in rows],
                         "the fourth sentence is on the screen: %r" % (rows,))
        self.assertNotIn(four["names"][3], [one["text"] for one in rows],
                         "the fourth sentence is drawn: %r" % (rows,))
        self.assertEqual(four["keys"],
                         ["elided", "expanded", "height", "id", "kind", "text", "width", "x", "y"],
                         "a row carries %r" % (four["keys"],))
        print("%s three on the screen %r, waiting %r"
              % (MARK, [one["text"] for one in rows], four["names"][3]))

    def test_the_queue_head_takes_the_place_that_was_freed(self):
        arm = the_arm()
        four = arm["four"]
        waited = arm["waited"]
        self.assertEqual([one["id"] for one in waited], [four["ids"][0], four["ids"][1], four["ids"][3]],
                         "closing the lowest row left %r" % (waited,))
        promoted = row_of(waited, four["ids"][3])
        self.assertEqual(promoted["text"], four["names"][3],
                         "the row that took the place is %r" % (promoted["text"],))
        was_at = row_of(four["rows"], four["ids"][2])
        self.assertEqual(promoted["y"], was_at["y"],
                         "the waiting row stands at y=%r, not in the place at y=%r"
                         % (promoted["y"], was_at["y"]))
        print("%s the waiting row took y=%r" % (MARK, promoted["y"]))

    def test_one_sentence_said_twice_is_not_added_twice(self):
        four = the_arm()["four"]
        self.assertEqual(four["again"], four["ids"][0],
                         "the sentence on the screen came back as %r instead of %r"
                         % (four["again"], four["ids"][0]))
        self.assertEqual(four["waiting_again"], four["ids"][3],
                         "the sentence still waiting came back as %r instead of %r"
                         % (four["waiting_again"], four["ids"][3]))
        self.assertEqual([one["id"] for one in four["after_the_duplicates"]],
                         [one["id"] for one in four["rows"]],
                         "saying a sentence the window already has changed the screen: %r"
                         % (four["after_the_duplicates"],))
        print("%s said again: %r / %r, the screen still %r"
              % (MARK, four["again"], four["waiting_again"],
                 [one["id"] for one in four["after_the_duplicates"]]))

    def test_the_same_words_in_the_other_kind_are_another_sentence(self):
        same = the_arm()["same"]
        self.assertNotEqual(same["info"], same["failure"],
                            "the two kinds of one sentence share the number %r" % (same["info"],))
        self.assertEqual(len(same["rows"]), 2,
                         "the two kinds of one sentence are %r" % (same["rows"],))
        print("%s two kinds %r / %r" % (MARK, same["info"], same["failure"]))

    def test_closing_a_lower_row_moves_the_rows_above_it_down(self):
        arm = the_arm()
        four = arm["four"]
        waited = arm["waited"]
        closed_up = arm["closed_up"]
        self.assertEqual([one["id"] for one in closed_up], [four["ids"][0], four["ids"][1]],
                         "closing the lowest row left %r" % (closed_up,))
        for item_id in (four["ids"][0], four["ids"][1]):
            was = row_of(waited, item_id)
            now = row_of(closed_up, item_id)
            self.assertGreater(now["y"], was["y"],
                               "row %r did not move down: y went from %r to %r"
                               % (item_id, was["y"], now["y"]))
            self.assertEqual(now["x"], was["x"],
                             "row %r moved sideways: x went from %r to %r"
                             % (item_id, was["x"], now["x"]))
        print("%s rows above moved %r -> %r"
              % (MARK, [row_of(waited, one)["y"] for one in (four["ids"][0], four["ids"][1])],
                 [row_of(closed_up, one)["y"] for one in (four["ids"][0], four["ids"][1])]))

    def test_a_clock_frees_a_place_the_same_way_a_click_does(self):
        arm = the_arm()
        clocks = arm["clocks"]
        filled = arm["filled"]
        self.assertEqual([one["id"] for one in clocks["rows"]], clocks["ids"][:3],
                         "the screen before the clock ran out holds %r" % (clocks["rows"],))
        self.assertEqual([one["id"] for one in filled],
                         [clocks["ids"][0], clocks["ids"][1], clocks["ids"][3]],
                         "the clock freeing a place left %r" % (filled,))
        promoted = row_of(filled, clocks["ids"][3])
        self.assertEqual(promoted["text"], "a note that waits its turn",
                         "the row that took the place is %r" % (promoted["text"],))
        was_at = row_of(clocks["rows"], clocks["ids"][2])
        self.assertEqual(promoted["y"], was_at["y"],
                         "the waiting row stands at y=%r, not in the place at y=%r"
                         % (promoted["y"], was_at["y"]))
        print("%s the clock's place %r -> %r" % (MARK, clocks["ids"][2], clocks["ids"][3]))


def setUpModule():
    the_arm()


if __name__ == "__main__":
    unittest.main(verbosity=2)
