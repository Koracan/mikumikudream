#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The Edit and Help menus are the scene's own rows: found by object name, greyed by the history, and moved by a click,
a key and the pass that fills their words in either language."""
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

TMP = tmp_root.tmp_dir("t112-the-edit-and-help-rows")
MARK = "[T112] "
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")

PRELUDE = face_prelude() + operator_call_support.prelude() + r'''
import json
import os
import sys

_scripts = os.path.join(os.path.dirname(sys.executable), "python_scripts")
if _scripts not in sys.path:
    sys.path.insert(0, _scripts)
import mmdm
from mmdm import window
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine
from PySide6.QtQuick import QQuickWindow

MARK = __MARK__
MODEL = __MODEL__

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
backend = QQmlEngine.contextForObject(scene).contextProperty("backend")


def row(name):
    return scene.findChild(QObject, name)


def say(**cells):
    print(MARK + json.dumps(cells, sort_keys=True, ensure_ascii=False))


def history():
    hist = call("history")["data"]
    timeline = call("timeline")["data"]
    return {"depth": hist["depth"], "cursor": hist["cursor"], "start": timeline["start_frame"]}


def history_arm(label):
    say(arm="history", label=label, history=history(),
        undo=row("mmdm_action_undo").property("enabled"),
        redo=row("mmdm_action_redo").property("enabled"))


def select_a_bone():
    for one in call("row_model")["data"]:
        if one["kind"] == "bone":
            call("select_row", row=one["identity"])
            return one["identity"]
    return None


def keys_arm(label):
    keys = {}
    for one in call("row_model")["data"]:
        keys[one["identity"]] = one["key_frames"]
    say(arm="keys", label=label, frame=call("state")["data"]["frame"], keys=keys)

'''

STEPS = (
    ("setup", 'call("new_project")\nsay(arm="step")\n'),
    ("empty history", "history_arm('empty history')\n"),
    ("one edit", 'call("set_start_frame", frame=7)\nsay(arm="step")\n'),
    ("after one edit", "history_arm('after one edit')\n"),
    ("undo row", 'mmdm_action_undo = row("mmdm_action_undo")\nmmdm_action_undo.trigger(None)\nsay(arm="step")\n'),
    ("after the undo row", "history_arm('after the undo row')\n"),
    ("redo row", 'row("mmdm_action_redo").trigger(None)\nsay(arm="step")\n'),
    ("after the redo row", "history_arm('after the redo row')\n"),
    ("keys before", 'call("set_start_frame", frame=9)\nsay(arm="step")\n'),
    ("key ctrl+z", 'before = history()\n'
                   'answer = window.press_key(key="z", ctrl=True)\n'
                   'say(arm="key", which="ctrl+z", answer=answer, before=before, after=history())\n'),
    ("key the undo row", 'before = history()\n'
                         'row("mmdm_action_undo").trigger(None)\n'
                         'say(arm="key", which="the undo row", answer={"landed": "", "lands_on": "", "bound": False},\n'
                         '    before=before, after=history())\n'),
    ("key ctrl+y", 'before = history()\n'
                   'answer = window.press_key(key="y", ctrl=True)\n'
                   'say(arm="key", which="ctrl+y", answer=answer, before=before, after=history())\n'),
    ("keypose row", 'call("new_project")\n'
                    'call("add_model", path=MODEL)\n'
                    'say(arm="bone", bone=select_a_bone())\n'
                    'call("set_frame", frame=11)\n'
                    'keys_arm("before the keypose row")\n'
                    'row("mmdm_action_keypose").trigger(None)\n'
                    'keys_arm("after the keypose row")\n'),
    ("keypose call", 'call("new_project")\n'
                     'call("add_model", path=MODEL)\n'
                     'say(arm="bone", bone=select_a_bone())\n'
                     'call("set_frame", frame=11)\n'
                     'call("keypose", frame=11)\n'
                     'keys_arm("after the keypose call")\n'),
    ("the return key", 'call("new_project")\n'
                       'call("add_model", path=MODEL)\n'
                       'say(arm="bone", bone=select_a_bone())\n'
                       'call("set_frame", frame=11)\n'
                       'say(arm="key", which="return", answer=window.press_key(key="return"))\n'
                       'keys_arm("after the return key")\n'),
    ("help", 'page = {}\n'
             'for name in ("usage", "about"):\n'
             '    answer = face.data("help_" + name)\n'
             '    row("mmdm_action_help_" + name).trigger(None)\n'
             '    window.refresh_widgets()\n'
             '    page[name] = {"payload": answer["payload"], "shown": backend.property("helpText"),\n'
             '                  "panel": backend.property("helpVisible")}\n'
             'say(arm="help", page=page)\n'),
    ("start frame", 'asked = []\n'
                    '\n'
                    'def answered(*args, **kwargs):\n'
                    '    asked.append([json.loads(json.dumps(one)) for one in args])\n'
                    '    return 37\n'
                    '\n'
                    'window.integer = answered\n'
                    'before = call("timeline")["data"]["start_frame"]\n'
                    'row("mmdm_action_edit_start_frame").trigger(None)\n'
                    'say(arm="start_frame", asked=asked, before=before,\n'
                    '    after=call("timeline")["data"]["start_frame"], status=backend.property("statusText"))\n'),
    ("start frame dismissed", 'asked = []\n'
                              '\n'
                              'def dismissed(*args, **kwargs):\n'
                              '    asked.append([json.loads(json.dumps(one)) for one in args])\n'
                              '    return None\n'
                              '\n'
                              'window.integer = dismissed\n'
                              'before = call("timeline")["data"]["start_frame"]\n'
                              'row("mmdm_action_edit_start_frame").trigger(None)\n'
                              'say(arm="start_frame_dismissed", asked=asked, before=before,\n'
                              '    after=call("timeline")["data"]["start_frame"])\n'),
)

_READING = []


def the_reading():
    if _READING:
        return _READING[0]
    environment = gui_environment()
    exe_dir = os.path.dirname(os.path.abspath(environment.exe))
    prelude = (PRELUDE.replace("__MARK__", repr(MARK)).replace("__MODEL__", repr(MODEL)))
    seen = {}
    with Port(label="t112-the-edit-and-help-rows", env={"MMDM_DATA_DIR": exe_dir}) as port:
        if port.port is None:
            raise AssertionError("the window opened no control port at all: %s" % " / ".join(port.lines[-20:]))
        for label, code in STEPS:
            request = prelude + code
            answer = run_code(port.port, request)
            if answer.get("status") != "ok":
                raise AssertionError("%s did not run: %s" % (label, json.dumps(answer)[-1400:]))
            blocks = [json.loads(line[len(MARK):]) for line in (answer.get("stdout") or "").splitlines()
                      if line.startswith(MARK)]
            if not blocks:
                raise AssertionError("%s printed no reading: %s" % (label, (answer.get("stderr") or "")[-1400:]))
            for block in blocks:
                arm = block.pop("arm")
                if arm == "history":
                    seen[block["label"]] = block
                elif arm == "keys":
                    seen[block["label"]] = block
                elif arm == "key":
                    seen["key " + block["which"]] = block
                elif arm == "step" or arm == "bone":
                    continue
                else:
                    seen[arm] = block
    _READING.append(seen)
    return seen


class TheEditAndHelpRowsTest(unittest.TestCase):

    def test_undo_and_redo_are_greyed_by_the_history_and_the_rows_move_it(self):
        reading = the_reading()
        self.assertEqual((reading["empty history"]["undo"], reading["empty history"]["redo"]), (False, False),
                         "an empty history leaves both rows on: %r" % (reading["empty history"],))
        edited = reading["after one edit"]
        self.assertEqual((edited["undo"], edited["redo"]), (True, False),
                         "one edit leaves the rows at undo=%r redo=%r" % (edited["undo"], edited["redo"]))
        undone = reading["after the undo row"]
        self.assertEqual((undone["undo"], undone["redo"]), (False, True),
                         "the undo row left the rows at undo=%r redo=%r" % (undone["undo"], undone["redo"]))
        self.assertEqual(undone["history"]["cursor"], edited["history"]["cursor"] - 1,
                         "the undo row left the history at %r, it stood at %r"
                         % (undone["history"], edited["history"]))
        redone = reading["after the redo row"]
        self.assertEqual((redone["undo"], redone["redo"]), (True, False),
                         "the redo row left the rows at undo=%r redo=%r" % (redone["undo"], redone["redo"]))
        self.assertEqual(redone["history"]["cursor"], edited["history"]["cursor"],
                         "the redo row left the history at %r, it stood at %r"
                         % (redone["history"], edited["history"]))
        print("%s history %r" % (MARK, {label: reading[label]["history"] for label in
                                       ("empty history", "after one edit", "after the undo row", "after the redo row")}))

    def test_the_combination_reaches_the_very_row_a_click_reaches(self):
        reading = the_reading()
        for which, row_name in (("ctrl+z", "mmdm_action_undo"), ("ctrl+y", "mmdm_action_redo")):
            arm = reading["key " + which]
            self.assertEqual(arm["answer"]["lands_on"], row_name,
                             "%s lands on %r, not on the row %r" % (which, arm["answer"]["lands_on"], row_name))
            self.assertTrue(arm["answer"]["accepted"], "%s was not taken by this window" % (which,))
        for which in ("ctrl+z", "the undo row"):
            arm = reading["key " + which]
            self.assertEqual(arm["after"]["cursor"], arm["before"]["cursor"] - 1,
                             "%s left the history at %r, it stood at %r"
                             % (which, arm["after"], arm["before"]))
        ctrl_y = reading["key ctrl+y"]
        self.assertEqual(ctrl_y["after"]["cursor"], ctrl_y["before"]["cursor"] + 1,
                         "ctrl+y did not put one step back: %r -> %r" % (ctrl_y["before"], ctrl_y["after"]))
        print("%s keys %r" % (MARK, {which: reading["key " + which]["answer"]["landed"]
                                     for which in ("ctrl+z", "ctrl+y")}))

    def test_the_keypose_row_writes_the_keys_the_call_writes(self):
        reading = the_reading()
        self.assertEqual(reading["before the keypose row"]["keys"],
                         {identity: [] for identity in reading["before the keypose row"]["keys"]},
                         "keys stood on the session before the row ran: %r" % (reading["before the keypose row"],))
        row_keys = reading["after the keypose row"]["keys"]
        call_keys = reading["after the keypose call"]["keys"]
        self.assertTrue([one for one in row_keys.values() if one], "the keypose row wrote no key at all")
        self.assertEqual(row_keys, call_keys,
                         "the row wrote %r where the keypose call writes %r" % (row_keys, call_keys))
        self.assertEqual(reading["after the keypose row"]["frame"], 11,
                         "the row wrote on frame %r, not on the frame the cursor stood on"
                         % (reading["after the keypose row"]["frame"],))
        self.assertEqual(reading["key return"]["answer"]["lands_on"], "mmdm_action_keypose",
                         "the Return key lands on %r" % (reading["key return"]["answer"]["lands_on"],))
        self.assertEqual(reading["after the return key"]["keys"], row_keys,
                         "the Return key wrote %r where the row writes %r"
                         % (reading["after the return key"]["keys"], row_keys))
        print("%s keypose %r" % (MARK, row_keys))

    def test_both_help_rows_put_a_page_in_the_panel(self):
        reading = the_reading()
        for name, page in reading["help"]["page"].items():
            self.assertTrue(page["payload"], "the %s call answered no text at all" % (name,))
            self.assertTrue(page["panel"], "the %s row left the help panel closed" % (name,))
        print("%s help %r" % (MARK, {name: page["shown"][:40] for name, page in reading["help"]["page"].items()}))

    def test_the_start_frame_row_asks_the_integer_box_and_only_an_answer_writes(self):
        reading = the_reading()
        answered = reading["start_frame"]
        self.assertEqual(len(answered["asked"]), 1,
                         "the row asked for %d dialog(s), not one: %r" % (len(answered["asked"]), answered["asked"]))
        self.assertEqual(answered["after"], 37,
                         "the answered frame 37 left the session on %r" % (answered["after"],))
        dismissed = reading["start_frame_dismissed"]
        self.assertEqual(dismissed["after"], dismissed["before"],
                         "a dismissed box moved the start frame from %r to %r"
                         % (dismissed["before"], dismissed["after"]))
        print("%s start frame %r" % (MARK, {key: answered[key] for key in ("before", "after")}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
