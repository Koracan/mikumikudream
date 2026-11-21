#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一整个模块只判一扇真窗口里的两个开关：菜单行、P 键、时间视图的按钮。
"""play_pause 与 attach_view 说目标，不翻转；界面三处仍是一次调用，也不多出撤销项。"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402
from control_port_support import Port, run_code  # noqa: E402

TMP = tmp_root.tmp_dir("t99-two-switches")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
PLAY_ROW = "mmdm_action_play_pause"
ATTACH_ROW = "mmdm_action_view_attach"
PLAY_BUTTON = "mmdm_time_view_play"
MARK = "[T499] "

SCRIPT = """
import json
import mmdm

MODEL = %r
PLAY_ROW = %r
ATTACH_ROW = %r
PLAY_BUTTON = %r


def call(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
        return {"ok": True, "data": answer.get("data"), "error": ""}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)[:300]}


def playing():
    return (call("playback")["data"] or {}).get("playing")


def attached():
    return mmdm.invoke_operator("state")["data"]["view_attached"]


def depth():
    return mmdm.invoke_operator("state")["data"]["undo_depth"]


def roster():
    return {item["name"]: item for item in (call("widgets")["data"] or {}).get("roster", [])}


out = {}
call("new_project")
call("add_model", path=MODEL)
call("select_row", row="model:0")
call("refresh_widgets")
out["depth_before"] = depth()

out["play_without_a_target"] = call("play_pause")
out["attach_without_a_target"] = call("attach_view")
out["play_on"] = call("play_pause", playing=True)
out["play_on_again"] = call("play_pause", playing=True)
out["play_off"] = call("play_pause", playing=False)
out["attach_on"] = call("attach_view", attached=True)
out["attach_on_again"] = call("attach_view", attached=True)
out["attach_off"] = call("attach_view", attached=False)

call("play_pause", playing=False)
out["roads"] = {}
out["roads"]["key"] = {"answer": call("window_key", key="p", ctrl=True), "playing": playing()}
call("play_pause", playing=False)
button = roster().get(PLAY_BUTTON) or {}
at = "%%d,%%d" %% (int(button.get("x", 0)) + int(button.get("width", 0)) // 2,
                   int(button.get("y", 0)) + int(button.get("height", 0)) // 2)
out["roads"]["button"] = {"at": at, "geometry": button,
                          "move": call("window_pointer", at=at, phase="move"),
                          "press": call("window_pointer", at=at, phase="press", button="left"),
                          "release": call("window_pointer", at=at, phase="release", button="left")}
call("refresh_widgets")
out["roads"]["button"]["playing"] = playing()
call("play_pause", playing=False)
out["roads"]["row"] = {"answer": call("trigger_action", action=PLAY_ROW), "playing": playing()}
out["roads"]["row"]["answer_again"] = call("trigger_action", action=PLAY_ROW)
out["roads"]["row"]["playing_after_second"] = playing()

out["attach_row"] = {"first": call("trigger_action", action=ATTACH_ROW), "attached": attached()}
out["attach_row"]["second"] = call("trigger_action", action=ATTACH_ROW)
out["attach_row"]["attached_after_second"] = attached()
out["attach_row"]["third"] = call("trigger_action", action=ATTACH_ROW)
out["attach_row"]["attached_after_third"] = attached()
out["depth_after"] = depth()
print(%r + json.dumps(out, sort_keys=True))
""" % (MODEL, PLAY_ROW, ATTACH_ROW, PLAY_BUTTON, MARK)

_ARM = {}


def the_window_arm():
    if "run" in _ARM:
        return _ARM["run"]
    window = Port(label="t499-window")
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s"
                             % " / ".join(window.lines[-20:]))
    try:
        answer = run_code(window.port, SCRIPT)
        if answer.get("status") != "ok":
            raise AssertionError("the window script did not run: %s"
                                 % json.dumps(answer)[-1500:])
        block = None
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(MARK):
                block = json.loads(line[len(MARK):])
        if block is None:
            raise AssertionError("the window script printed no reading line: %s"
                                 % json.dumps(answer)[-1500:])
    finally:
        window.close()
    _ARM["run"] = block
    return block


class TheTwoSwitchesNameTheirTarget(unittest.TestCase):

    def test_both_doors_refuse_a_call_that_names_no_target(self):
        arm = the_window_arm()
        for label, param in (("play_without_a_target", "playing"), ("attach_without_a_target", "attached")):
            self.assertFalse(arm[label]["ok"], "%s answered a call that named no target" % label)
            self.assertIn(param, arm[label]["error"])

    def test_play_pause_writes_the_state_it_is_given(self):
        arm = the_window_arm()
        self.assertTrue(arm["play_on"]["ok"], arm["play_on"]["error"])
        self.assertTrue(arm["play_on"]["data"]["playing"])
        self.assertTrue(arm["play_on"]["data"].get("written"), arm["play_on"]["data"])
        self.assertTrue(arm["play_on_again"]["data"].get("no_op"), arm["play_on_again"]["data"])
        self.assertFalse(arm["play_off"]["ok"] and arm["play_off"]["data"]["playing"])
        self.assertTrue(arm["play_off"]["data"].get("written"))

    def test_attach_view_writes_the_state_it_is_given(self):
        arm = the_window_arm()
        self.assertTrue(arm["attach_on"]["data"]["attached"])
        self.assertTrue(arm["attach_on"]["data"].get("written"))
        self.assertTrue(arm["attach_on_again"]["data"].get("no_op"), arm["attach_on_again"]["data"])
        self.assertFalse(arm["attach_off"]["data"]["attached"])
        self.assertTrue(arm["attach_off"]["data"].get("written"))

    def test_the_key_the_button_and_the_row_are_the_same_one_call(self):
        roads = the_window_arm()["roads"]
        key = roads["key"]
        self.assertTrue(key["answer"]["ok"], key["answer"]["error"])
        self.assertEqual(key["answer"]["data"]["lands_on"], PLAY_ROW)
        self.assertEqual(key["answer"]["data"]["landed"], "play_pause")
        self.assertTrue(key["playing"], "ctrl+P did not start the playback")
        button = roads["button"]
        self.assertEqual(button["press"]["data"]["item"], PLAY_BUTTON, "the click did not land on the play button")
        self.assertTrue(button["playing"], "the play button did not start the playback")
        row = roads["row"]
        self.assertEqual(row["answer"]["data"]["command"], "play_pause")
        self.assertTrue(row["playing"], "the View menu's play row did not start the playback")
        self.assertFalse(row["playing_after_second"], "the View menu's play row did not turn it off again")

    def test_the_attachment_row_turns_the_cell_and_the_tick_follows_it(self):
        arm = the_window_arm()["attach_row"]
        self.assertEqual(arm["first"]["data"]["command"], "attach_view")
        self.assertTrue(arm["attached"], "the row did not attach the view")
        self.assertFalse(arm["attached_after_second"], "the same row did not let it go again")
        self.assertTrue(arm["attached_after_third"])

    def test_no_row_of_this_adds_an_undo_entry(self):
        arm = the_window_arm()
        self.assertEqual(arm["depth_after"], arm["depth_before"],
                         "a row that writes the view added an undo entry")


if __name__ == "__main__":
    unittest.main()
