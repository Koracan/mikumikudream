#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: it starts the window program and judges the sentences it says through the control port.
"""What the window has to say stands at the lower left of the picture and is read back through the same handle a
script writes it with: a failure keeps its row until it is closed, an informational row leaves on the window's own
clock, a new row stands below the row before it, and the two kinds are drawn with different borders. A run with no
window says so on stderr and answers that there is no window."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                                            # noqa: E402
from control_port_support import Port, run_cli, run_code, wait_for_a_reading  # noqa: E402

TMP = tmp_root.tmp_dir("t133-a-toast-at-the-lower-left")
MARK = "[T133] "

#: 一句话由脚本写、由同一段脚本读回：写走 mmdm_ui.toast，读走 mmdm_ui.toasts()。
SAY = r'''
import json

import mmdm
import mmdm_ui
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow

scene = [one for one in QGuiApplication.topLevelWindows() if isinstance(one, QQuickWindow)][0]
layer = scene.findChild(QObject, "mmdm_toasts")
size = mmdm.invoke_operator("window")["data"]


def click(item_id):
    row = [one for one in mmdm_ui.toasts() if one["id"] == item_id][0]
    at = "%d,%d" % (row["x"] + row["width"] // 2, row["y"] + row["height"] // 2)
    for phase in ("press", "release"):
        mmdm.invoke_operator("window_pointer", at=at, phase=phase, button="left")


#   The window starts with a failure of its own on a data root that has no commands module, and a place it took is a
#   place these three sentences would not get.
for _ in range(6):
    started_with = mmdm_ui.toasts()
    if not started_with:
        break
    click(started_with[-1]["id"])


def row(item_id):
    return [one for one in mmdm_ui.toasts() if one["id"] == item_id][0]


def borders(node, out, depth=0):
    if depth > 3:
        return
    for child in node.childItems():
        if child.objectName().startswith("mmdm_toast_"):
            out[child.objectName()] = str(child.property("borderColour"))
        borders(child, out, depth + 1)


report = {"size": [size["width"], size["height"]]}
failure = mmdm_ui.toast("the first row is a failure", "failure")
report["failure"] = row(failure)
report["failure_keys"] = sorted(report["failure"])
second = mmdm_ui.toast("the row that came after it", "failure")
report["second"] = row(second)
report["failure_after"] = row(failure)
note = mmdm_ui.toast("a passing note", "info")
report["note"] = row(note)
seen = {}
borders(layer, seen)
report["borders"] = seen
result = report
'''

#: 一段时间之后同一个把手读出什么：不读像素，也不为它新开算子。
READ = r'''
import mmdm_ui
result = [[one["id"], one["kind"], one["x"], one["y"], one["width"], one["height"]]
          for one in mmdm_ui.toasts()]
'''

CLOSE = r'''
import mmdm
import mmdm_ui

rows = mmdm_ui.toasts()
row = [one for one in rows if one["id"] == __ID__][0]
at = "%d,%d" % (row["x"] + row["width"] // 2, row["y"] + row["height"] // 2)
for phase in ("press", "release"):
    mmdm.invoke_operator("window_pointer", at=at, phase=phase, button="left")
result = [one["id"] for one in mmdm_ui.toasts()]
'''

NO_WINDOW = r'''
import mmdm_ui

print("toast=%s" % (mmdm_ui.toast("a sentence with no window to stand in"),))
print("read=%s" % (mmdm_ui.toasts(),))
'''

_ARM = {}


def the_arm():
    if _ARM:
        return _ARM
    driver = os.path.join(TMP, "no-window-driver.py")
    os.makedirs(TMP, exist_ok=True)
    with open(driver, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(NO_WINDOW)
    said = run_cli("python", driver, env=dict(os.environ))
    with Port(label="t133-a-toast") as port:
        answer = run_code(port.port, SAY)
        if answer.get("status") != "ok":
            raise AssertionError("the script that says a sentence did not run: %s"
                                 % (json.dumps(answer)[-1600:],))
        said_here = answer.get("result") or {}
        note = (said_here.get("note") or {}).get("id")

        def reading():
            got = run_code(port.port, READ)
            return got.get("result") or []

        left = wait_for_a_reading(reading, lambda rows: note not in [one[0] for one in rows],
                                  attempts=200, what="the informational row leaving")
        failure = (said_here.get("failure") or {}).get("id")
        closed = run_code(port.port, CLOSE.replace("__ID__", str(failure)))
        _ARM.update({"say": said_here, "left": left, "closed": closed.get("result") or [],
                     "no_window": said, "port_lines": list(port.lines)})
    return _ARM


class TheSentencesAtTheLowerLeftTest(unittest.TestCase):

    def test_a_failure_stands_at_the_lower_left_and_the_same_script_reads_the_same_sentence(self):
        reading = the_arm()["say"]
        row = reading["failure"]
        self.assertEqual(row["kind"], "failure", "a failure was recorded as %r" % (row["kind"],))
        self.assertEqual(row["text"], "the first row is a failure",
                         "the sentence read back is not the one the script said: %r" % (row["text"],))
        self.assertEqual(reading["failure_keys"],
                         ["elided", "expanded", "height", "id", "kind", "text", "width", "x", "y"],
                         "a row carries %r" % (reading["failure_keys"],))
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

    def test_an_informational_row_leaves_on_its_own_and_a_failure_row_only_when_it_is_closed(self):
        arm = the_arm()
        note = arm["say"]["note"]["id"]
        failure = arm["say"]["failure"]["id"]
        left = [one[0] for one in arm["left"]]
        self.assertNotIn(note, left, "the window still reports the informational row %r" % (note,))
        self.assertIn(failure, left, "the failure row %r left without being closed: %r" % (failure, left))
        self.assertNotIn(failure, arm["closed"],
                         "closing the row did not take it off the screen: %r" % (arm["closed"],))
        print("%s left %r, closed %r" % (MARK, left, arm["closed"]))

    def test_the_two_kinds_are_drawn_with_different_borders(self):
        reading = the_arm()["say"]
        borders = reading["borders"]
        failure = borders.get("mmdm_toast_%d" % reading["failure"]["id"])
        note = borders.get("mmdm_toast_%d" % reading["note"]["id"])
        self.assertIsNotNone(failure, "the failure row is not drawn at all: %r" % (borders,))
        self.assertIsNotNone(note, "the informational row is not drawn at all: %r" % (borders,))
        self.assertNotEqual(failure, note,
                            "both kinds are drawn with the same border %r" % (failure,))
        print("%s borders %r / %r" % (MARK, failure, note))


class ARunWithNoWindowTest(unittest.TestCase):

    def test_the_module_says_there_is_no_window_and_answers_so_without_raising(self):
        arm = the_arm()
        proc = arm["no_window"]
        self.assertEqual(proc.returncode, 0,
                         "the run without a window ended on %r: %s"
                         % (proc.returncode, (proc.stderr or proc.stdout or "")[-1400:]))
        self.assertIn("toast=no window", proc.stdout or "",
                      "the module did not answer that there is no window: %r" % ((proc.stdout or "")[-800:],))
        self.assertIn("read=no window", proc.stdout or "",
                      "the reading did not answer that there is no window: %r" % ((proc.stdout or "")[-800:],))
        said = (proc.stderr or "").lower()
        self.assertIn("no window", said, "stderr says nothing about a missing window: %r"
                      % ((proc.stderr or "")[-800:],))
        self.assertNotIn("Traceback", proc.stderr or "", "the run without a window raised: %r"
                         % ((proc.stderr or "")[-800:],))
        print("%s no window %r" % (MARK, (proc.stderr or "").strip().splitlines()[-1:]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
