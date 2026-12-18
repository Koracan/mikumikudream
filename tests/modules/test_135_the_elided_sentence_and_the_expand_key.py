#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A sentence that does not fit on one line is drawn elided with an expand key at its right end; opening it gives the
row the width and height its words need, the rows above it make way, and only one row is open at a time. An open
informational row does not run down - its clock starts again when it is put back to one line - one click on the body of
a row does nothing, and two of them close it, whether it is open or not."""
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
from window_face_support import prelude as face_prelude  # noqa: E402

TMP = tmp_root.tmp_dir("t135-elision-and-the-expand-key")
MARK = "[T135] "

SHORT = "one line is enough for this"

LONG_A = ("a row that cannot stand on one line keeps going and going until the reader has had enough of it and the"
          " window has to admit that a single line was never going to hold it")

LONG_B = ("another sentence of the same length that also needs more room than one line of the stack was ever meant to"
          " give it, so it too is drawn with an ellipsis until somebody asks for the rest of it")

#   mmdm.window.pointer 递给窗口的是自己造的 QMouseEvent，走不到 Qt 只在平台事件上做的那次连击计数；真要双击，
#   只能由判据自己经 Qt 的测试驱动把整个双击事件送进去，而不是再按一对 press/release。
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

STEP_ONE = face_prelude() + r'''
import mmdm
from mmdm import window

size = face.data("window")
short = window.toast(__SHORT__, "failure")
long_a = window.toast(__LONG_A__, "failure")
result = {"size": [size["width"], size["height"]], "short": short, "long_a": long_a,
          "rows": window.toasts()}
'''

STEP_TWO = r'''
from mmdm import window

long_b = window.toast(__LONG_B__, "failure")
result = {"long_b": long_b, "rows": window.toasts()}
'''

READ = r'''
from mmdm import window
result = window.toasts()
'''

CLICK_THE_KEY = r'''
import mmdm
from mmdm import window

row = [one for one in window.toasts() if one["id"] == __ID__][0]
key = row["expand"]
at = "%d,%d" % (key["x"] + key["width"] // 2, key["y"] + key["height"] // 2)
for phase in ("press", "release"):
    window.pointer(at=at, phase=phase, button="left")
result = window.toasts()
'''

#: 正文上的一次点击什么都不做，同一处再补一个完整双击才关（展开着的那条也一样）。
CLICK_THE_BODY = r'''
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
one_click = window.toasts()
QTest.mouseDClick(scene, Qt.LeftButton, Qt.NoModifier, QPoint(x, y))
result = {"one_click": one_click, "two": window.toasts()}
'''

_ARM = {}


def _must(answer, what):
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, json.dumps(answer)[-1600:]))
    return answer.get("result")


def _with(source, **words):
    for name, text in words.items():
        source = source.replace("__%s__" % name.upper(), json.dumps(text))
    return source


def row_of(rows, item_id):
    found = [one for one in rows if one["id"] == item_id]
    if not found:
        raise AssertionError("the window does not report row %r: %r" % (item_id, rows))
    return found[0]


def ids_of(rows):
    return [one["id"] for one in rows]


def the_arm():
    if _ARM:
        return _ARM
    with Port(label="t135-elision-and-the-expand-key") as port:
        def reading():
            return _must(run_code(port.port, READ), "a reading of the rows") or []

        def click(source, item_id):
            return _must(run_code(port.port, source.replace("__ID__", str(item_id))), "a click on row %r" % item_id)

        _must(run_code(port.port, CLEAR), "closing the rows the window started with")
        wait_for_a_reading(reading, lambda rows: not rows, attempts=400,
                           what="the rows the window started with leaving the screen")

        placed = _must(run_code(port.port, _with(STEP_ONE, short=SHORT, long_a=LONG_A)),
                       "a short sentence and a long one")
        short, long_a = placed["short"], placed["long_a"]
        before_short = row_of(placed["rows"], short)
        before_long = row_of(placed["rows"], long_a)

        two = _must(run_code(port.port, _with(STEP_TWO, long_b=LONG_B)), "a second long sentence")
        long_b = two["long_b"]
        click(CLICK_THE_KEY, long_a)
        wait_for_a_reading(reading, lambda rows: row_of(rows, long_a)["expanded"], attempts=400,
                           what="the first long row opening")
        click(CLICK_THE_KEY, long_b)
        second_open = wait_for_a_reading(reading, lambda rows: row_of(rows, long_b)["expanded"], attempts=400,
                                         what="the second long row opening")
        poke = click(CLICK_THE_BODY, long_b)
        body_poked = poke["one_click"]
        body_closed = wait_for_a_reading(reading, lambda rows: long_b not in ids_of(rows), attempts=400,
                                         what="the open row closing on a double click into its body")

        _ARM.update({"placed": placed, "before_short": before_short, "before_long": before_long,
                     "two": two, "second_open": second_open,
                     "body_poked": body_poked, "body_closed": body_closed,
                     "port_lines": list(port.lines)})
    return _ARM


class TheElidedSentenceAndItsExpandKeyTest(unittest.TestCase):

    def test_a_sentence_that_cannot_fit_is_elided_and_carries_an_expand_key(self):
        arm = the_arm()
        long_row = arm["before_long"]
        self.assertTrue(long_row["elided"], "the long sentence is not elided: %r" % (long_row,))
        self.assertFalse(long_row["expanded"], "the long sentence arrived open: %r" % (long_row,))
        key = long_row.get("expand")
        self.assertIsNotNone(key, "the elided row carries no expand key: %r" % (long_row,))
        for cell in ("x", "y", "width", "height"):
            self.assertGreater(key[cell], 0, "the expand key's %s is %r" % (cell, key[cell]))
        width, height = arm["placed"]["size"]
        self.assertLessEqual(key["x"] + key["width"], width,
                             "the expand key stands past the window: %r of %r" % (key, width))
        self.assertLess(key["y"] + key["height"], height,
                        "the expand key stands past the window: %r of %r" % (key, height))
        self.assertNotIn("expand", arm["before_short"],
                         "a sentence that fits carries an expand key: %r" % (arm["before_short"],))
        print("%s the long row is elided, its key at %r" % (MARK, key))

    def test_one_line_that_fits_has_no_expand_key(self):
        arm = the_arm()
        short_row = arm["before_short"]
        self.assertFalse(short_row["elided"], "a sentence that fits is elided: %r" % (short_row,))
        self.assertFalse(short_row["expanded"], "a sentence that fits is open: %r" % (short_row,))
        self.assertNotIn("expand", short_row, "a sentence that fits carries an expand key: %r" % (short_row,))
        print("%s the short row has no key: %r" % (MARK, sorted(short_row)))

    def test_opening_another_row_puts_the_first_one_back(self):
        arm = the_arm()
        first = row_of(arm["second_open"], arm["placed"]["long_a"])
        second = row_of(arm["second_open"], arm["two"]["long_b"])
        self.assertFalse(first["expanded"], "the first row stayed open: %r" % (first,))
        self.assertEqual(first["height"], arm["before_long"]["height"],
                         "the first row kept the open height %r" % (first["height"],))
        self.assertTrue(second["expanded"], "the second row did not open: %r" % (second,))
        self.assertGreater(second["height"], arm["before_long"]["height"],
                           "the second row is not taller than a line: %r" % (second["height"],))
        opened = [one["id"] for one in arm["second_open"] if one["expanded"]]
        self.assertEqual(opened, [arm["two"]["long_b"]], "the rows open at once are %r" % (opened,))
        print("%s only %r is open" % (MARK, opened))

    def test_one_click_into_the_body_leaves_the_open_row_and_a_double_click_closes_it(self):
        arm = the_arm()
        poked = row_of(arm["body_poked"], arm["two"]["long_b"])
        self.assertTrue(poked["expanded"], "one click into the body closed the open row: %r" % (arm["body_poked"],))
        self.assertNotIn(arm["two"]["long_b"], ids_of(arm["body_closed"]),
                         "a double click into the body of the open row did not close it: %r" % (arm["body_closed"],))
        self.assertEqual(len(arm["body_closed"]), 2,
                         "the rows left after the click are %r" % (arm["body_closed"],))
        print("%s the body click closed it: %r" % (MARK, ids_of(arm["body_closed"])))

def setUpModule():
    the_arm()


if __name__ == "__main__":
    unittest.main(verbosity=2)
