#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: it starts the window program and judges the elided sentence and the expand key it draws through the control port.
"""A sentence that does not fit on one line is drawn elided with an expand key at its right end; opening it gives the
row the width and height its words need, the rows above it make way, and only one row is open at a time. An open
informational row does not run down - its clock starts again when it is put back to one line - one click on the body of
a row does nothing, and two of them close it, whether it is open or not."""
import json
import os
import sys
import time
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

LONG_NOTE = ("a note that is far too long for one line and must not run down while the reader is still looking at the"
             " rest of it, because a clock that keeps counting under an open row would take the words away mid-way")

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

STEP_NOTE = r'''
from mmdm import window

note = window.toast(__LONG_NOTE__, "info")
result = {"note": note, "rows": window.toasts()}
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

        click(CLICK_THE_KEY, long_a)
        opened = wait_for_a_reading(reading, lambda rows: row_of(rows, long_a)["expanded"], attempts=400,
                                    what="the long row opening")
        open_short = row_of(opened, short)
        open_long = row_of(opened, long_a)

        click(CLICK_THE_KEY, long_a)
        back = wait_for_a_reading(reading, lambda rows: not row_of(rows, long_a)["expanded"], attempts=400,
                                  what="the long row closing again")

        two = _must(run_code(port.port, _with(STEP_TWO, long_b=LONG_B)), "a second long sentence")
        long_b = two["long_b"]
        click(CLICK_THE_KEY, long_a)
        first_open = wait_for_a_reading(reading, lambda rows: row_of(rows, long_a)["expanded"], attempts=400,
                                        what="the first long row opening")
        click(CLICK_THE_KEY, long_b)
        second_open = wait_for_a_reading(reading, lambda rows: row_of(rows, long_b)["expanded"], attempts=400,
                                         what="the second long row opening")
        poke = click(CLICK_THE_BODY, long_b)
        body_poked = poke["one_click"]
        body_closed = wait_for_a_reading(reading, lambda rows: long_b not in ids_of(rows), attempts=400,
                                         what="the open row closing on a double click into its body")

        for left in (1, 0):
            _must(run_code(port.port, CLICK_THE_LOWEST), "closing the lowest row")
            wait_for_a_reading(reading, lambda rows, left=left: len(rows) == left, attempts=400,
                               what="the failures leaving the screen")

        noted = _must(run_code(port.port, _with(STEP_NOTE, long_note=LONG_NOTE)), "a long informational row")
        note = noted["note"]
        before_note = row_of(noted["rows"], note)
        click(CLICK_THE_KEY, note)
        opened_note = wait_for_a_reading(reading, lambda rows: row_of(rows, note)["expanded"], attempts=400,
                                         what="the informational row opening")
        open_note = row_of(opened_note, note)
        started = time.monotonic()
        held = 0
        while time.monotonic() - started < 5.0:
            rows = reading()
            if note not in ids_of(rows):
                raise AssertionError("the open informational row left on its own after %.1f seconds and %d readings"
                                     % (time.monotonic() - started, held))
            held += 1
        paused_for = time.monotonic() - started
        restarted = time.monotonic()
        collapsed = click(CLICK_THE_KEY, note)
        closed_note = row_of(collapsed, note)
        left = wait_for_a_reading(reading, lambda rows: note not in ids_of(rows), attempts=4000,
                                  what="the informational row leaving after its clock started again")
        ran_again_for = time.monotonic() - restarted

        _ARM.update({"placed": placed, "before_short": before_short, "before_long": before_long,
                     "open_short": open_short, "open_long": open_long, "back": back,
                     "two": two, "first_open": first_open, "second_open": second_open,
                     "body_poked": body_poked, "body_closed": body_closed,
                     "noted": noted, "before_note": before_note,
                     "open_note": open_note, "paused_for": paused_for, "held": held,
                     "closed_note": closed_note, "ran_again_for": ran_again_for,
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

    def test_the_open_row_is_tall_enough_for_its_words_and_the_others_make_way(self):
        arm = the_arm()
        before, opened = arm["before_long"], arm["open_long"]
        width, _height = arm["placed"]["size"]
        self.assertTrue(opened["expanded"], "the row was not open after a click on its key: %r" % (opened,))
        self.assertGreater(opened["height"], before["height"],
                           "the open row is %r high, not taller than %r" % (opened["height"], before["height"]))
        self.assertLessEqual(opened["width"], width / 2,
                             "the open row is %r wide of a %r wide window" % (opened["width"], width))
        self.assertGreaterEqual(opened["width"], before["width"],
                                "the open row is narrower than it was: %r -> %r"
                                % (before["width"], opened["width"]))
        self.assertFalse(opened["elided"], "the open row is still elided: %r" % (opened,))
        self.assertIn("expand", opened, "the open row lost its key: %r" % (opened,))
        self.assertLess(arm["open_short"]["y"], arm["before_short"]["y"],
                        "the row above did not make way: y went from %r to %r"
                        % (arm["before_short"]["y"], arm["open_short"]["y"]))
        print("%s open: %r x %r -> %r x %r, the row above %r -> %r"
              % (MARK, before["width"], before["height"], opened["width"], opened["height"],
                 arm["before_short"]["y"], arm["open_short"]["y"]))

    def test_clicking_the_key_again_takes_the_row_back(self):
        arm = the_arm()
        closed = row_of(arm["back"], arm["placed"]["long_a"])
        self.assertFalse(closed["expanded"], "the row stayed open: %r" % (closed,))
        self.assertEqual(closed["height"], arm["before_long"]["height"],
                         "the row did not go back to one line: %r" % (closed["height"],))
        self.assertEqual(closed["width"], arm["before_long"]["width"],
                         "the row did not go back to its old width: %r" % (closed["width"],))
        self.assertEqual(row_of(arm["back"], arm["placed"]["short"])["y"], arm["before_short"]["y"],
                         "the row above did not come back down: %r" % (arm["back"],))
        print("%s closed again: %r x %r" % (MARK, closed["width"], closed["height"]))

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

    def test_an_open_informational_row_does_not_run_down_and_its_clock_starts_again(self):
        arm = the_arm()
        note = arm["noted"]["note"]
        before, opened = arm["before_note"], arm["open_note"]
        self.assertTrue(opened["expanded"], "the informational row did not open: %r" % (opened,))
        self.assertGreater(opened["height"], before["height"],
                           "the open note is not taller than one line: %r" % (opened["height"],))
        self.assertGreater(arm["paused_for"], 4.0,
                           "the open note was only watched for %.1f seconds, less than its four" % (arm["paused_for"],))
        self.assertGreater(arm["held"], 10, "the open note was read only %r times" % (arm["held"],))
        closed = arm["closed_note"]
        self.assertFalse(closed["expanded"], "the note stayed open: %r" % (closed,))
        self.assertEqual(closed["height"], before["height"],
                         "the closed note kept the open height %r" % (closed["height"],))
        self.assertGreater(arm["ran_again_for"], 3.5,
                           "the note left %.1f seconds after it was closed, not a fresh four"
                           % (arm["ran_again_for"],))
        print("%s the open note stayed %.1f seconds over %d readings, and left %.1f seconds after it was closed"
              % (MARK, arm["paused_for"], arm["held"], arm["ran_again_for"]))


def setUpModule():
    the_arm()


if __name__ == "__main__":
    unittest.main(verbosity=2)
