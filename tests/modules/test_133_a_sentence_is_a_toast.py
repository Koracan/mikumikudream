#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: it starts the window program and judges the sentences it says through the control port.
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

import tmp_root                                                            # noqa: E402
from control_port_support import Port, run_cli, run_code, wait_for_a_reading  # noqa: E402
from window_face_support import prelude as face_prelude  # noqa: E402

TMP = tmp_root.tmp_dir("t133-a-toast-at-the-lower-left")
MARK = "[T133] "

#: 一句话由脚本写、由同一段脚本读回：写走 mmdm.window.toast，读走 mmdm.window.toasts()。
HELPERS = face_prelude() + r'''
import json

import mmdm
from mmdm import window
from PySide6.QtCore import QObject, QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest

scene = [one for one in QGuiApplication.topLevelWindows() if isinstance(one, QQuickWindow)][0]
layer = scene.findChild(QObject, "mmdm_toasts")
size = face.data("window")


#   mmdm.window.pointer 递给窗口的是自己造的 QMouseEvent，走不到 Qt 只在平台事件上做的那次连击计数；真要双击，
#   只能由判据自己经 Qt 的测试驱动把整个双击事件送进去，而不是再按一对 press/release。
def double_click(item_id):
    row = [one for one in window.toasts() if one["id"] == item_id][0]
    QTest.mouseDClick(scene, Qt.LeftButton, Qt.NoModifier,
                      QPoint(int(row["x"] + row["width"] // 2), int(row["y"] + row["height"] // 2)))


def row(item_id):
    return [one for one in window.toasts() if one["id"] == item_id][0]


def borders(node, out, depth=0):
    if depth > 3:
        return
    for child in node.childItems():
        if child.objectName().startswith("mmdm_toast_"):
            out[child.objectName()] = str(child.property("borderColour"))
        borders(child, out, depth + 1)


def kind_word(node, item_id, depth=0):
    if node.objectName() == "mmdm_toastkind_%d" % item_id:
        return node.property("text")
    if depth > 4:
        return None
    for child in node.childItems():
        found = kind_word(child, item_id, depth + 1)
        if found is not None:
            return found
    return None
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
report["failure_keys"] = sorted(report["failure"])
second = window.toast("the row that came after it", "failure")
report["second"] = row(second)
report["failure_after"] = row(failure)
note = window.toast("a passing note", "info")
report["note"] = row(note)
seen = {}
borders(layer, seen)
report["borders"] = seen

#   同一句话换一种语言：它自己那一行读数原样不动，画在行首的那个类别词换成目录里的另一种说法。换语言的那个
#   调用要到它那一层收尾才把行重读一遍，所以另一次请求才读到换过的那一版。
word_zh = kind_word(layer, note)
note_zh = row(note)
failure_word_zh = kind_word(layer, failure)
report["kind"] = {"zh": word_zh, "failure_zh": failure_word_zh, "note_zh": note_zh}
result = report
'''

SPEAK = face_prelude() + '''
import mmdm
face.data("set_language", language=__LANGUAGE__)
'''

#: 换过语言之后那一次发布落下的行首词：同一条句子，另一种说法。
KIND = HELPERS + r'''
NOTE = __NOTE__
FAILURE = __FAILURE__
result = {"en": kind_word(layer, NOTE), "failure_en": kind_word(layer, FAILURE), "note_en": row(NOTE)}
'''

#: 一段时间之后同一个把手读出什么：不读像素，也不为它新开算子。
READ = r'''
from mmdm import window
result = [[one["id"], one["kind"], one["x"], one["y"], one["width"], one["height"]]
          for one in window.toasts()]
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

NO_WINDOW = r'''
from mmdm import window

print("toast=%s" % (window.toast("a sentence with no window to stand in"),))
print("read=%s" % (window.toasts(),))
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
        failure = (said_here.get("failure") or {}).get("id")
        run_code(port.port, SPEAK.replace("__LANGUAGE__", repr("en")))
        spoken = run_code(port.port, KIND.replace("__NOTE__", str(note)).replace("__FAILURE__", str(failure)))
        said_here["kind"].update(spoken.get("result") or {})
        run_code(port.port, SPEAK.replace("__LANGUAGE__", repr("zh")))

        def reading():
            got = run_code(port.port, READ)
            return got.get("result") or []

        left = wait_for_a_reading(reading, lambda rows: note not in [one[0] for one in rows],
                                  attempts=200, what="the informational row leaving")
        closed = run_code(port.port, CLOSE.replace("__ID__", str(failure)))
        _ARM.update({"say": said_here, "left": left, "closed": closed.get("result") or {},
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
        self.assertNotIn(failure, arm["closed"]["two"],
                         "a double click did not take the row off the screen: %r" % (arm["closed"],))
        print("%s left %r, closed %r" % (MARK, left, arm["closed"]))

    def test_one_click_on_a_sentence_leaves_it_where_it_is(self):
        arm = the_arm()
        failure = arm["say"]["failure"]["id"]
        self.assertIn(failure, arm["closed"]["one_click"],
                      "one click took the row off the screen: %r" % (arm["closed"],))
        print("%s one click left %r" % (MARK, arm["closed"]["one_click"]))

    def test_the_kind_wears_the_catalog_word_for_it_and_the_language_moves_it_alone(self):
        reading = the_arm()["say"]
        kind = reading["kind"]
        self.assertEqual(kind["note_zh"], kind["note_en"],
                         "the same sentence reads differently in the two languages: %r -> %r"
                         % (kind["note_zh"], kind["note_en"]))
        for name in ("zh", "en"):
            self.assertTrue(kind[name], "the note wears no kind word in %s: %r" % (name, kind))
            self.assertTrue(kind["failure_" + name], "the failure wears no kind word in %s: %r" % (name, kind))
            self.assertNotEqual(kind[name], "toast.kind.info",
                                "the kind word in %s is the catalog's key, not the catalog's line" % name)
            self.assertNotEqual(kind["failure_" + name], kind[name],
                                "both kinds wear the same word in %s: %r" % (name, kind))
        self.assertNotEqual(kind["zh"], kind["en"],
                            "the kind word did not move with the language: %r" % (kind,))
        print("%s kind words %r / %r, the failure's %r / %r"
              % (MARK, kind["zh"], kind["en"], kind["failure_zh"], kind["failure_en"]))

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
