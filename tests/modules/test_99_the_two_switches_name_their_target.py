#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一整个模块只判一扇真窗口：两个开关的菜单行、P 键、时间视图的按钮。
"""play_pause 与 attach_view 说目标，不翻转；界面三处仍是一次调用，也不多出撤销项。

Each gesture is its own request on the one control port, because the window publishes when a request ends: a tick is
read in the request after the one that moved it, and a click made in the same request as the change it undoes would be
a person pressing a stale tick.
"""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402
from control_port_support import Port, run_code  # noqa: E402
from window_face_support import prelude as face_prelude  # noqa: E402
from gui_shell_support import gui_environment  # noqa: E402

TMP = tmp_root.tmp_dir("t99-two-switches")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
PLAY_ROW = "mmdm_action_play_pause"
ATTACH_ROW = "mmdm_action_view_attach"
PLAY_BUTTON = "mmdm_time_view_play"
MARK = "[T499] "

PRELUDE = face_prelude() + """
import json

import mmdm
from mmdm import ui
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine
from PySide6.QtQuick import QQuickWindow

MODEL = %(model)r
PLAY_ROW = %(play)r
ATTACH_ROW = %(attach)r
PLAY_BUTTON = %(button)r
MARK = %(mark)r

scene = [window for window in QGuiApplication.topLevelWindows() if isinstance(window, QQuickWindow)][0]
backend = QQmlEngine.contextForObject(scene).contextProperty("backend")


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": ""}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)[:300]}


def row(name):
    return scene.findChild(QObject, name)


def say(**cells):
    print(MARK + json.dumps(cells, sort_keys=True))


def playing():
    return (call("playback")["data"] or {}).get("playing")


def attached():
    return mmdm.invoke_operator("state")["data"]["view_attached"]


def depth():
    return mmdm.invoke_operator("state")["data"]["undo_depth"]


def the_tick(name):
    return row(name).property("checked")


def roster():
    return {item["name"]: item for item in face.data("widgets")["roster"]}


def press_the_button():
    button = roster().get(PLAY_BUTTON) or {}
    at = "%%d,%%d" %% (int(button.get("x", 0)) + int(button.get("width", 0)) // 2,
                       int(button.get("y", 0)) + int(button.get("height", 0)) // 2)
    move = ui.pointer(at=at, phase="move")
    press = ui.pointer(at=at, phase="press", button="left")
    release = ui.pointer(at=at, phase="release", button="left")
    return {"at": at, "geometry": button, "move": move, "press": press, "release": release}
""" % {"model": MODEL, "play": PLAY_ROW, "attach": ATTACH_ROW, "button": PLAY_BUTTON, "mark": MARK}

REQUESTS = (
    ("doors", """
call("new_project")
call("add_model", path=MODEL)
call("select_row", row="model:0")
say(doors={
    "play_without_a_target": call("play_pause"),
    "attach_without_a_target": call("attach_view"),
    "play_on": call("play_pause", playing=True),
    "play_on_again": call("play_pause", playing=True),
    "play_off": call("play_pause", playing=False),
    "attach_on": call("attach_view", attached=True),
    "attach_on_again": call("attach_view", attached=True),
    "attach_off": call("attach_view", attached=False),
})
"""),
    ("key", """
before = {"playing": playing(), "tick": the_tick(PLAY_ROW)}
answer = ui.press_key(key="p", ctrl=True)
say(key={"answer": answer, "before": before, "playing": playing()}, depth_before=depth())
"""),
    ("settle", """
say(settled={"playing": playing(), "tick": the_tick(PLAY_ROW)})
call("play_pause", playing=False)
"""),
    ("the play row twice", """
before = {"playing": playing(), "tick": the_tick(PLAY_ROW)}
row(PLAY_ROW).trigger(None)
first = {"playing": playing(), "tick": the_tick(PLAY_ROW)}
row(PLAY_ROW).trigger(None)
say(play_row={"before": before, "first": first,
              "playing_after_second": playing(), "tick_after_second": the_tick(PLAY_ROW)})
"""),
    ("the button", """
press = press_the_button()
say(button={"at": press["at"], "press": press["press"], "release": press["release"],
            "playing": playing(), "tick": the_tick(PLAY_ROW)})
"""),
    ("the button settled", """
say(button_settled={"playing": playing(), "tick": the_tick(PLAY_ROW)})
call("play_pause", playing=False)
"""),
    ("the attach row", """
out = {}
for step in ("first", "second", "third"):
    row(ATTACH_ROW).trigger(None)
    out[step] = {"attached": attached(), "tick": the_tick(ATTACH_ROW)}
say(attach=out)
"""),
    ("the attach row settled", """
say(attach_settled={"attached": attached(), "tick": the_tick(ATTACH_ROW), "depth_after": depth()})
"""),
)

_ARM = {}


def the_window_arm():
    if "run" in _ARM:
        return _ARM["run"]
    environment = gui_environment()
    exe_dir = os.path.dirname(os.path.abspath(environment.exe))
    seen = {}
    window = Port(label="t499-window", env={"MMDM_DATA_DIR": exe_dir})
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s" % " / ".join(window.lines[-20:]))
    try:
        for label, code in REQUESTS:
            answer = run_code(window.port, PRELUDE + code)
            if answer.get("status") != "ok":
                raise AssertionError("%s did not run: %s" % (label, json.dumps(answer)[-1500:]))
            blocks = [json.loads(line[len(MARK):]) for line in (answer.get("stdout") or "").splitlines()
                      if line.startswith(MARK)]
            if not blocks:
                raise AssertionError("%s printed no reading line: %s" % (label, json.dumps(answer)[-1500:]))
            for block in blocks:
                seen.update(block)
    finally:
        window.close()
    _ARM["run"] = seen
    return seen


class TheTwoSwitchesNameTheirTarget(unittest.TestCase):

    def test_both_doors_refuse_a_call_that_names_no_target(self):
        doors = the_window_arm()["doors"]
        for label, param in (("play_without_a_target", "playing"), ("attach_without_a_target", "attached")):
            self.assertFalse(doors[label]["ok"], "%s answered a call that named no target" % label)
            self.assertIn(param, doors[label]["error"])

    def test_play_pause_writes_the_state_it_is_given(self):
        doors = the_window_arm()["doors"]
        self.assertTrue(doors["play_on"]["ok"], doors["play_on"]["error"])
        self.assertTrue(doors["play_on"]["data"]["playing"])
        self.assertTrue(doors["play_on"]["data"].get("written"), doors["play_on"]["data"])
        self.assertTrue(doors["play_on_again"]["data"].get("no_op"), doors["play_on_again"]["data"])
        self.assertFalse(doors["play_off"]["ok"] and doors["play_off"]["data"]["playing"])
        self.assertTrue(doors["play_off"]["data"].get("written"))

    def test_attach_view_writes_the_state_it_is_given(self):
        doors = the_window_arm()["doors"]
        self.assertTrue(doors["attach_on"]["data"]["attached"])
        self.assertTrue(doors["attach_on"]["data"].get("written"))
        self.assertTrue(doors["attach_on_again"]["data"].get("no_op"), doors["attach_on_again"]["data"])
        self.assertFalse(doors["attach_off"]["data"]["attached"])
        self.assertTrue(doors["attach_off"]["data"].get("written"))

    def test_the_key_the_button_and_the_row_are_the_same_one_call(self):
        arm = the_window_arm()
        key = arm["key"]
        self.assertNotIn("error", key["answer"], key["answer"].get("error"))
        self.assertEqual(key["answer"]["lands_on"], PLAY_ROW)
        self.assertFalse(key["before"]["playing"], "the playback was already running before ctrl+P")
        self.assertFalse(key["before"]["tick"], "the play row was ticked while the playback stood still")
        self.assertTrue(key["playing"], "ctrl+P did not start the playback")
        settled = arm["settled"]
        self.assertEqual(settled["tick"], settled["playing"],
                         "the play row shows %r while the playback is %r after the key"
                         % (settled["tick"], settled["playing"]))
        row_arm = arm["play_row"]
        self.assertFalse(row_arm["before"]["playing"], "the playback was already running before the row was clicked")
        self.assertTrue(row_arm["first"]["playing"], "the View menu's play row did not start the playback")
        self.assertEqual(row_arm["first"]["tick"], row_arm["first"]["playing"],
                         "the play row shows %r while the playback is %r"
                         % (row_arm["first"]["tick"], row_arm["first"]["playing"]))
        self.assertFalse(row_arm["playing_after_second"], "the View menu's play row did not turn it off again")
        self.assertEqual(row_arm["tick_after_second"], row_arm["playing_after_second"],
                         "the play row shows %r while the playback is %r after the second click"
                         % (row_arm["tick_after_second"], row_arm["playing_after_second"]))
        button = arm["button"]
        self.assertEqual(button["press"]["item"], PLAY_BUTTON, "the click did not land on the play button")
        self.assertTrue(button["playing"], "the play button did not start the playback")
        self.assertEqual(button["tick"], button["playing"],
                         "the play row shows %r while the playback is %r after the button"
                         % (button["tick"], button["playing"]))
        after_the_button = arm["button_settled"]
        self.assertEqual(after_the_button["tick"], after_the_button["playing"],
                         "the play row shows %r while the playback is %r once the button's click settled"
                         % (after_the_button["tick"], after_the_button["playing"]))
        print("%s key %r button %r row %r" % (MARK, key["answer"], button["press"],
                                              row_arm["first"]))

    def test_the_attachment_row_turns_the_cell_and_the_tick_follows_it(self):
        arm = the_window_arm()
        attach = arm["attach"]
        self.assertTrue(attach["first"]["attached"], "the row did not attach the view")
        self.assertFalse(attach["second"]["attached"], "the same row did not let it go again")
        self.assertTrue(attach["third"]["attached"])
        settled = arm["attach_settled"]
        self.assertEqual(settled["tick"], settled["attached"],
                         "the attach row shows %r while the session is %r"
                         % (settled["tick"], settled["attached"]))
        print("%s attach %r" % (MARK, {step: attach[step]["attached"] for step in attach}))

    def test_no_row_of_this_adds_an_undo_entry(self):
        arm = the_window_arm()
        self.assertEqual(arm["attach_settled"]["depth_after"], arm["depth_before"],
                         "a row that writes the view added an undo entry")


if __name__ == "__main__":
    unittest.main()
