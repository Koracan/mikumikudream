#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""左键暂存候选；换轴键重释同一段拖动，两种先后顺序到同一像素给出同一份非零结果；撤消回到这一拖之前的候选，空闲再撤消才清掉。"""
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

TMP = tmp_root.tmp_dir("t140-the-axis-key-goes-back-to-the-drag-start")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MARK = "[T140] "
TOLERANCE = 1e-3

SCRIPT = operator_call_support.prelude() + """
import json

from mmdm import window

MODEL = __MODEL__


def pose():
    data = call("properties").get("data") or {}
    one = data.get("pose") or {}
    return {"translation": one.get("translation"), "rotation": one.get("rotation")}


def at(x, y, phase, button=None):
    params = {"at": "%d,%d" % (x, y), "phase": phase}
    if button:
        params["button"] = button
    return window.pointer(**params)


def fresh():
    call("new_project")
    call("_switch_physics", on=False)
    call("add_model", path=MODEL)
    call("select_row", row="bone:2")
    call("set_frame", frame=0)
    at(400, 300, "move")
    return pose()


def stage_translation():
    window.press_key(key="g")
    at(440, 300, "move", "left")
    at(440, 300, "press", "left")
    return pose()


def stage_rotation():
    window.press_key(key="r")
    at(440, 340, "move", "left")
    at(440, 340, "press", "left")
    return pose()


reading = {"key_pose": fresh()}
window.press_key(key="g")
at(440, 300, "move", "left")
reading["staged"] = pose()
at(440, 300, "press", "left")
reading["staged_after_left"] = pose()
window.press_key(key="g")
at(480, 300, "move", "left")
reading["moved"] = pose()
window.press_key(key="x")
reading["after_x"] = pose()

fresh()
stage_translation()
window.press_key(key="g")
window.press_key(key="x")
at(480, 300, "move", "left")
reading["x_before_move"] = pose()

fresh()
stage_translation()
reading["rotated"] = stage_rotation()
window.press_key(key="r")
at(480, 340, "move", "left")
reading["r_moved"] = pose()
window.press_key(key="y")
reading["after_y"] = pose()

fresh()
stage_translation()
stage_rotation()
window.press_key(key="r")
window.press_key(key="y")
at(480, 340, "move", "left")
reading["y_before_move"] = pose()

reading["key_pose_cancel"] = fresh()
window.press_key(key="g")
at(440, 300, "move", "left")
reading["staged_cancel"] = pose()
at(440, 300, "press", "left")
reading["staged_cancel_confirmed"] = pose()
window.press_key(key="g")
at(480, 300, "move", "left")
reading["active_moved_cancel"] = pose()
window.press_key(key="escape")
reading["active_cancelled"] = pose()
window.press_key(key="escape")
reading["idle_cancelled"] = pose()
print(__MARK__ + json.dumps(reading, ensure_ascii=False, sort_keys=True))
""".replace("__MODEL__", repr(MODEL)).replace("__MARK__", repr(MARK))


_ARM = {}


def the_window_arm():
    if "run" in _ARM:
        return _ARM["run"]
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    window = Port(label="t140-the-axis-key-goes-back-to-the-drag-start")
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s"
                             % " / ".join(window.lines[-20:]))
    try:
        answer = run_code(window.port, SCRIPT)
        if answer.get("status") != "ok":
            raise AssertionError("the window script did not run: %s" % json.dumps(answer)[-1500:])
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


def close(a, b):
    return all(abs(float(x) - float(y)) <= TOLERANCE for x, y in zip(a, b))


def same(one, other):
    return close(one["translation"], other["translation"]) and close(one["rotation"], other["rotation"])


class TheAxisKeyGoesBackToTheDragStart(unittest.TestCase):

    def test_the_left_press_stages_the_pose_it_was_at(self):
        arm = the_window_arm()
        self.assertTrue(same(arm["staged"], arm["staged_after_left"]),
                        "the left press moved the staged pose: %s" % json.dumps(arm))

    def test_x_reinterprets_the_same_motion_in_either_order(self):
        arm = the_window_arm()
        self.assertTrue(same(arm["after_x"], arm["x_before_move"]),
                        "move-then-x and x-then-move reached different poses: after_x=%s x_before_move=%s"
                        % (json.dumps(arm["after_x"]), json.dumps(arm["x_before_move"])))
        self.assertFalse(same(arm["after_x"], arm["staged_after_left"]),
                         "x went back to the drag start instead of moving: after_x=%s staged=%s"
                         % (json.dumps(arm["after_x"]), json.dumps(arm["staged_after_left"])))
        self.assertFalse(same(arm["x_before_move"], arm["key_pose"]),
                         "the x drag never left the key pose: %s" % json.dumps(arm["x_before_move"]))

    def test_y_reinterprets_the_same_motion_in_either_order(self):
        arm = the_window_arm()
        self.assertTrue(same(arm["after_y"], arm["y_before_move"]),
                        "move-then-y and y-then-move reached different poses: after_y=%s y_before_move=%s"
                        % (json.dumps(arm["after_y"]), json.dumps(arm["y_before_move"])))
        self.assertFalse(same(arm["after_y"], arm["rotated"]),
                         "y went back to the drag start instead of rotating: after_y=%s staged=%s"
                         % (json.dumps(arm["after_y"]), json.dumps(arm["rotated"])))
        self.assertFalse(same(arm["r_moved"], arm["rotated"]),
                         "the rotate drag moved nothing, so the reading cannot tell the two states apart")

    def test_escape_restores_the_staged_candidate_then_clears_it(self):
        arm = the_window_arm()
        self.assertTrue(same(arm["staged_cancel"], arm["staged_cancel_confirmed"]),
                        "the left press moved the staged candidate: %s" % json.dumps(arm))
        self.assertFalse(same(arm["active_moved_cancel"], arm["staged_cancel_confirmed"]),
                         "the active drag moved nothing, so cancel cannot tell the two states apart")
        self.assertTrue(same(arm["active_cancelled"], arm["staged_cancel_confirmed"]),
                        "the first escape did not restore the previously confirmed candidate: %s"
                        % json.dumps(arm))
        self.assertFalse(same(arm["active_cancelled"], arm["key_pose_cancel"]),
                         "the first escape dropped the confirmed candidate as well: %s" % json.dumps(arm))
        self.assertTrue(same(arm["idle_cancelled"], arm["key_pose_cancel"]),
                        "the idle escape left a candidate behind: %s" % json.dumps(arm))


if __name__ == "__main__":
    unittest.main()
