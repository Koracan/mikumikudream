#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一整个模块只判一件事：按下之后，那些移动跟不跟手（g 的拖拽与中键的转场）。
"""按下之后来的第二、第三下移动必须继续起作用：g 的拖拽靠没有按键的那些移动推进，中键那一路靠按住的那些。"""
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

TMP = tmp_root.tmp_dir("t102-a-drag-follows")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MARK = "[T102] "
ROD = "棒"

SCRIPT = """
import hashlib
import json
import os

import mmdm

MODEL = %r
DUMP = %r
SHOT = %r
ROD = %r


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": ""}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)[:300]}


def shot(tag):
    path = SHOT %% tag
    answer = call("render_frame", output=path, width=716, height=540)
    if not answer["ok"] or not os.path.exists(path):
        return answer["error"][:200]
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()[:16]


def bones(tag):
    path = DUMP %% tag
    call("dump_bones", output=path)
    out = {}
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            one = json.loads(line)
            out[one["bone"]] = one["m"]
    return out


call("new_project")
call("switch_physics", on=False)
call("add_model", path=MODEL)
rows = call("row_model")["data"]["rows"]
bone_rows = [row for row in rows if row.get("kind") == "bone"]
target = [row for row in bone_rows if row.get("name") == ROD]
reading = {"rows": len(bone_rows)}
if target:
    call("select_row", row=target[0]["identity"])
reading["selected"] = bool(target)
reading["before"] = bones("before")
reading["key"] = call("window_key", key="g")["data"]
for step in range(6):
    call("window_pointer", at="%%d,%%d" %% (380 + step * 25, 300 + step * 15), phase="move")
reading["during"] = bones("during")
reading["escape"] = call("viewport_key", key="escape")
reading["after"] = bones("after")
reading["undo_depth"] = call("state")["data"]["undo_depth"]
reading["keys"] = [row.get("key_frames") for row in call("row_model")["data"]["rows"]
                   if row.get("kind") == "bone" and row.get("name") == ROD]
reading["pan"] = {}
call("window_pointer", at="358,270", phase="press", button="middle")
call("window_pointer", at="380,280", phase="move", button="middle", held=True)
reading["pan"]["first"] = shot("pan-first")
call("window_pointer", at="420,300", phase="move", button="middle", held=True)
call("window_pointer", at="470,330", phase="move", button="middle", held=True)
reading["pan"]["third"] = shot("pan-third")
call("window_pointer", at="470,330", phase="release", button="middle")
print(%r + json.dumps(reading, ensure_ascii=False, sort_keys=True))
""" % (MODEL, os.path.join(TMP, "bones-%s.json"), os.path.join(TMP, "shot-%s.png"), ROD, MARK)


_ARM = {}


def the_window_arm():
    if "run" in _ARM:
        return _ARM["run"]
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    window = Port(label="t102-a-drag-follows")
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


class ADragThatFollowsThePointer(unittest.TestCase):

    def test_the_g_key_reaches_its_own_door(self):
        arm = the_window_arm()
        self.assertTrue(arm["selected"], "the fixture carries the bone this drag stands on: %s" % arm["rows"])
        self.assertEqual(arm["key"]["lands_on"], "viewport_key", arm["key"])
        self.assertEqual(arm["key"]["landed"], "viewport_key", arm["key"])

    def test_a_hover_move_alone_moves_the_dragged_chain(self):
        arm = the_window_arm()
        self.assertNotEqual(arm["before"][ROD], arm["during"][ROD],
                            "six hover moves left the chain exactly where it was")

    def test_a_middle_drag_keeps_turning_the_camera(self):
        pan = the_window_arm()["pan"]
        self.assertNotEqual(pan["first"], pan["third"],
                            "the second and the third move of a middle drag left the picture where the first one put it")

    def test_a_drag_writes_nothing_while_it_runs(self):
        arm = the_window_arm()
        self.assertTrue(arm["escape"]["data"]["cancelled"], arm["escape"])
        self.assertEqual(arm["undo_depth"], 0, "a drag that only moved the picture added an undo step")
        self.assertEqual(arm["keys"], [[]], "a drag that only moved the picture wrote a key: %s" % arm["keys"])


if __name__ == "__main__":
    unittest.main()

