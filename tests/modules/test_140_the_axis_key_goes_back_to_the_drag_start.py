#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一整个模块只判一件事：x / y 换轴时，骨骼从上一次左键留下的状态起拖，而不是回到键里写的姿态。
"""左键只暂存候选；换轴键把这一拖带回它开始的那份状态，于是上一次左键留下的姿态还在。"""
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

TMP = tmp_root.tmp_dir("t140-the-axis-key-goes-back-to-the-drag-start")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MARK = "[T140] "
TOLERANCE = 1e-3

SCRIPT = """
import json

import mmdm

MODEL = %r


def call(_operator, **params):
    try:
        return {"ok": True, "data": mmdm.invoke_operator(_operator, **params).get("data"), "error": ""}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)[:300]}


def pose():
    data = call("properties").get("data") or {}
    one = data.get("pose") or {}
    return {"translation": one.get("translation"), "rotation": one.get("rotation")}


def at(x, y, phase, button=None):
    params = {"at": "%%d,%%d" %% (x, y), "phase": phase}
    if button:
        params["button"] = button
    call("window_pointer", **params)


call("new_project")
call("switch_physics", on=False)
call("add_model", path=MODEL)
call("select_row", row="bone:2")
call("set_frame", frame=0)
at(400, 300, "move")
reading = {"key_pose": pose()}

call("window_key", key="g")
at(440, 300, "move", "left")
reading["staged"] = pose()
at(440, 300, "press", "left")
reading["staged_after_left"] = pose()

call("window_key", key="g")
at(480, 300, "move", "left")
reading["moved"] = pose()
call("window_key", key="x")
reading["after_x"] = pose()

call("window_key", key="r")
at(480, 340, "move", "left")
reading["rotated"] = pose()
at(480, 340, "press", "left")
reading["rotated_staged"] = pose()

call("window_key", key="r")
at(520, 340, "move", "left")
reading["r_moved"] = pose()
call("window_key", key="y")
reading["after_y"] = pose()

call("window_key", key="escape")
reading["after_escape"] = pose()
print(%r + json.dumps(reading, ensure_ascii=False, sort_keys=True))
""" % (MODEL, MARK)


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

    def test_the_staged_translate_is_not_the_key(self):
        arm = the_window_arm()
        self.assertGreater(arm["staged_after_left"]["translation"][0], 0.5,
                           "the g drag staged no translate at all: %s" % json.dumps(arm["staged_after_left"]))

    def test_x_keeps_the_state_the_last_left_press_left(self):
        arm = the_window_arm()
        self.assertTrue(same(arm["after_x"], arm["staged_after_left"]),
                        "x went back to the key instead of the drag start: after_x=%s staged=%s"
                        % (json.dumps(arm["after_x"]), json.dumps(arm["staged_after_left"])))
        self.assertFalse(same(arm["after_x"], arm["key_pose"]),
                         "x left the pose on the key: %s" % json.dumps(arm["after_x"]))

    def test_y_keeps_the_state_the_last_left_press_left(self):
        arm = the_window_arm()
        self.assertTrue(same(arm["after_y"], arm["rotated_staged"]),
                        "y went back to the key instead of the drag start: after_y=%s staged=%s"
                        % (json.dumps(arm["after_y"]), json.dumps(arm["rotated_staged"])))
        self.assertFalse(same(arm["r_moved"], arm["rotated_staged"]),
                         "the rotate drag moved nothing, so the reading cannot tell the two states apart")

    def test_escape_still_drops_everything(self):
        arm = the_window_arm()
        self.assertTrue(same(arm["after_escape"], arm["key_pose"]),
                        "escape left a candidate behind: %s" % json.dumps(arm["after_escape"]))


if __name__ == "__main__":
    unittest.main()
