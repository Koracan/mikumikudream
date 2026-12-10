#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: one window is what the question stands on: the rows the time view shows are that scene's own
# filter, the keys are that session's, and the key that selects them is the keymap's own door.
"""Ctrl+A selects every key on every frame of the rows the time view shows: the three filters decide which rows
those are, and the keys they hold are what the selection ends with, whether or not they were selected before."""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support  # noqa: E402
import tmp_root  # noqa: E402
from control_port_support import Port, run_code  # noqa: E402
from window_face_support import prelude as face_prelude  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402

TMP = tmp_root.tmp_dir("t172-select-all-keys")
MARK = "[T172] "
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
FIRST_KEYS = (0, 10)
SECOND_KEY = 5
SELECT_ALL_ROW = "mmdm_action_select_all_keys"

PRELUDE = face_prelude() + operator_call_support.prelude() + '''
import json

from mmdm import window
from PySide6.QtCore import QMetaObject, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow

MODEL = __MODEL__
MARK = __MARK__
SELECT_ALL_ROW = __SELECT_ALL_ROW__
FILTERS = {"selected": "mmdm_time_view_filter", "with_keys": "mmdm_time_view_filter_with_keys",
           "all": "mmdm_time_view_filter_all"}

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]


def data_of(_operator, **params):
    answer = call(_operator, **params)
    if not answer["ok"]:
        raise RuntimeError("%s: %r" % (_operator, answer["error"]))
    return answer["data"]


def say(**cells):
    print(MARK + json.dumps(cells, sort_keys=True, ensure_ascii=False))


def a_named_item(name):
    #   The filter cells are delegates of a repeater, so the scene's object search does not walk to them: the item
    #   tree they are drawn in does.
    stack = [scene.contentItem()]
    while stack:
        item = stack.pop()
        if item is not None:
            if item.objectName() == name:
                return item
            stack.extend(item.childItems())
    raise RuntimeError("this scene draws no item named %s" % name)


def choose_filter(name):
    QMetaObject.invokeMethod(a_named_item(FILTERS[name]), "click", Qt.DirectConnection)


def a_key(row, frame):
    data_of("motion_set_key", name=row["name"], frame=frame, translation=[0.0, 0.0, 0.0])


def selected():
    return sorted([one["row"], one["frame"]] for one in face.data("time_view")["selected_keys"])


def press_select_all():
    answer = window.press_key(key="a", ctrl=True)
    if answer.get("lands_on") != SELECT_ALL_ROW or not answer.get("bound"):
        raise RuntimeError("ctrl+a answered %r" % (answer,))
    return answer


binding = [one for one in face.data("keymap")["rows"] if one["lands_on"] == SELECT_ALL_ROW]
binding = binding[0] if binding else {}

data_of("new_project")
data_of("add_model", path=MODEL)
bones = [one for one in data_of("row_model")["rows"] if one["kind"] == "bone"]
first, second = bones[0], bones[1]
for frame in __FIRST_KEYS__:
    a_key(first, frame)
a_key(second, __SECOND_KEY__)
data_of("select_row", row=first["identity"])

cells = {}
choose_filter("selected")
window.refresh_widgets()
data_of("_select_key", row=second["identity"], frame=__SECOND_KEY__, mode="replace")
cells["selected_drawn"] = face.data("time_view")["drawn"]
press_select_all()
cells["selected"] = selected()

choose_filter("with_keys")
window.refresh_widgets()
data_of("_select_key", row=first["identity"], frame=__FIRST_KEYS__[0], mode="replace")
cells["with_keys_drawn"] = face.data("time_view")["drawn"]
press_select_all()
cells["with_keys"] = selected()

choose_filter("all")
window.refresh_widgets()
cells["all_drawn"] = face.data("time_view")["drawn"]
press_select_all()
cells["all"] = selected()

say(arm="select all", binding=binding, first=first["identity"], second=second["identity"], cells=cells)
'''

_READING = []


def the_reading():
    if _READING:
        return _READING[0]
    environment = gui_environment()
    exe_dir = os.path.dirname(os.path.abspath(environment.exe))
    prelude = (PRELUDE.replace("__MARK__", repr(MARK)).replace("__MODEL__", repr(MODEL))
               .replace("__FIRST_KEYS__", repr(list(FIRST_KEYS))).replace("__SECOND_KEY__", str(SECOND_KEY))
               .replace("__SELECT_ALL_ROW__", repr(SELECT_ALL_ROW)))
    with Port(label="t172-select-all-keys", env={"MMDM_DATA_DIR": exe_dir}) as port:
        if port.port is None:
            raise AssertionError("the window opened no control port at all: %s" % " / ".join(port.lines[-20:]))
        answer = run_code(port.port, prelude)
        if answer.get("status") != "ok":
            raise AssertionError("the scene did not answer: %s" % json.dumps(answer)[-1400:])
        blocks = [json.loads(line[len(MARK):]) for line in (answer.get("stdout") or "").splitlines()
                  if line.startswith(MARK)]
        if not blocks:
            raise AssertionError("the scene printed no reading: %s" % (answer.get("stderr") or "")[-1400:])
        _READING.append(blocks[0])
    return _READING[0]


class TheSelectAllKeyTest(unittest.TestCase):

    def test_the_shortcut_is_the_keymaps_own_row(self):
        binding = the_reading()["binding"]
        self.assertEqual(binding.get("combination"), "Ctrl+A", "ctrl+a is not the combination the keymap carries")
        self.assertEqual(binding.get("landing"), "menu_row", "the shortcut does not land on a menu row: %r" % (binding,))
        self.assertEqual(binding.get("lands_on"), SELECT_ALL_ROW, "the shortcut lands on %r" % (binding,))

    def test_the_marked_rows_are_the_only_ones_it_reads(self):
        reading = the_reading()
        cells = reading["cells"]
        first, second = reading["first"], reading["second"]
        self.assertIn(first, cells["selected_drawn"],
                      "the marked row is not on the time view: %r" % (cells["selected_drawn"],))
        self.assertNotIn(second, cells["selected_drawn"],
                         "a row the selection does not name is drawn under the selected rows: %r"
                         % (cells["selected_drawn"],))
        expected = sorted([[first, frame] for frame in FIRST_KEYS])
        self.assertEqual(cells["selected"], expected,
                         "ctrl+a read %r where the marked row holds %r" % (cells["selected"], expected))

    def test_every_row_that_holds_a_key_is_read_under_the_wider_filters(self):
        reading = the_reading()
        cells = reading["cells"]
        first, second = reading["first"], reading["second"]
        expected = sorted([[first, frame] for frame in FIRST_KEYS] + [[second, SECOND_KEY]])
        self.assertEqual(cells["with_keys"], expected,
                         "the rows with keys gave %r where they hold %r" % (cells["with_keys"], expected))
        self.assertEqual(cells["all"], expected,
                         "all rows gave %r where they hold %r" % (cells["all"], expected))
        self.assertGreater(len(cells["all_drawn"]), len(cells["with_keys_drawn"]),
                           "the all-rows filter drew no more rows than the rows-with-keys filter: %r / %r"
                           % (cells["all_drawn"], cells["with_keys_drawn"]))
        print("%s selected %r / with keys %r / all rows %r"
              % (MARK, cells["selected"], cells["with_keys"], cells["all"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
