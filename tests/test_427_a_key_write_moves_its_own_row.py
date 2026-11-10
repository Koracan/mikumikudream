#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 27：一次键的写只挪行模型里被写的那一行与它上面那几行。

What this judges
----------------
一，同一条脚本里那一笔写之后、读若干行，答案与"把行模型整份丢掉再拼一遍"逐行相同：被写的那一行带上了
   （或者少了）那一帧，它上面的组那一行与模型行跟着走，别的行一个字节不动。
二，这一串写期间 build_row_model 一次都没有跑：相位账里 row_model 的 calls 不长。
三，这一串写之后，那条读数自己的答案仍与整份重拼的那一份相同（这条是二的前提：格子不重拼，答案就得对）。

三项一起判，因为"省下来的是重拼"与"答的还是重拼会答的那一份"是同一件事的两面。

反证（只改产品这一侧的行模型那一格）：把下面那一处改坏，判据必须红并点名；改回来，绿。
见票面 27 的两段"改坏 → 红 → 改回"原文。

判不了什么
----------
- 不判代价：这一票的读数在 benchmarks/the_single_key_write_cost.py 与相位账里，判据只判答案与"没重拼"。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                     # noqa: E402
from control_port_support import run_code               # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

FRAMES = (0, 1, 2)
MOVED = "1.5,0,0"
CAMERA_VALUE = "30,10,0,45"

SCRIPT = '''
import mmdm

FRAME_A, FRAME_B = __FRAMES__[0], __FRAMES__[1]


def call(name, **params):
    return mmdm.invoke_operator(name, **params)


def rows():
    return call("row_model")["data"]["rows"]


def pick(rows_now, kinds, name=None, level=None):
    """The rows this criterion watches: the written one, its group, the model row and the camera row."""
    out = []
    for row in rows_now:
        if row["kind"] not in kinds:
            continue
        if name is not None and row["name"] != name:
            continue
        if level is not None and row["level"] != level:
            continue
        out.append({"identity": row["identity"], "name": row["name"], "kind": row["kind"],
                    "level": row["level"], "parent": row["parent"], "key_frames": row["key_frames"]})
    return out


def watched():
    now = rows()
    bone = [row for row in now if row["kind"] == "bone"][0]
    morph = [row for row in now if row["kind"] == "morph"]
    out = {"bone": pick(now, ("bone",), bone["name"]),
           "bone_group": pick(now, ("group",), level=1),
           "model": pick(now, ("model",)),
           "camera": pick(now, ("camera",)),
           "all_rows": len(now),
           "all_frames": sum(len(row["key_frames"]) for row in now)}
    if morph:
        out["morph"] = pick(now, ("morph",), morph[0]["name"])
    return out


def phases():
    return call("phases")["data"]["row_model"]


call("new_project")
call("add_model", path=__MODEL__)
bone = [row for row in rows() if row["kind"] == "bone"][0]["name"]
morph = [row for row in rows() if row["kind"] == "morph"]
before_the_writes = phases()
steps = []

#  一次写一行：同一条骨上写两帧、删一帧、再写回来。
for name, run in (
        ("bone set", lambda: call("motion_set_key", bone=bone, frame=FRAME_A, translation=__MOVED__)),
        ("bone set again", lambda: call("motion_set_key", bone=bone, frame=FRAME_B, translation=__MOVED__)),
        ("bone delete", lambda: call("motion_delete_key", bone=bone, frame=FRAME_A)),
        ("camera set", lambda: call("motion_set_camera_key", frame=FRAME_A, look_at="0,10,0",
                                    angle="0,0,0", distance=-30, fov=30)),
        ("camera delete", lambda: call("motion_delete_camera_key", frame=FRAME_A))):
    answer = run()
    steps.append({"step": name, "ok": bool(answer.get("ok")), "watched": watched()})

if morph:
    steps.append({"step": "morph set",
                  "ok": bool(call("motion_set_morph_key", morph=morph[0]["name"], frame=FRAME_A,
                                  weight=0.5).get("ok")),
                  "watched": watched()})
    #  一条形态键的删除只有 INVOKE-ONLY 那一条路（motion_restore_morph_record 的 payload 是一整条记录），
    #  所以这里判的是形态那一行的"写进去"这一半。

after_the_writes = phases()
patched = watched()
#  整份丢掉再拼一遍：预算压到行模型那一格非走不可，下一问就是重拼出来的那一份。
call("derived_store_budget", bytes=__SMALL_BUDGET__)
call("row_model")["data"]
rebuilt = watched()
result = {"bone": bone, "morph": morph[0]["name"] if morph else None, "steps": steps,
          "row_model_calls_before": before_the_writes["calls"],
          "row_model_calls_after": after_the_writes["calls"],
          "patched": patched, "rebuilt": rebuilt}
'''

_ARM = []


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def the_arm():
    if _ARM:
        return _ARM[0]
    model = ground_truth.require_miku()
    code = (SCRIPT.replace("__MODEL__", repr(model))
            .replace("__FRAMES__", repr(tuple(FRAMES)))
            .replace("__MOVED__", repr(MOVED))
            .replace("__CAMERA__", repr(CAMERA_VALUE))
            .replace("__SMALL_BUDGET__", str(1024)))
    port = PortOnAHostWithNoWindow(label="t427-a-key-write-moves-its-own-row")
    try:
        answer = run_code(port.port, "import mmdm\n" + code)
        if answer.get("status") != "ok":
            raise AssertionError("the one script did not run: %s" % fold(json.dumps(answer)))
        arm = answer["result"]
    finally:
        port.close()
    _ARM.append(arm)
    return arm


def frames_of(watched_block, key):
    out = {}
    for row in watched_block.get(key) or []:
        out[row["identity"]] = row["key_frames"]
    return out


def problems(arm):
    out = []
    for step in arm["steps"]:
        if not step["ok"]:
            out.append("the step %r did not run: %r" % (step["step"], step["ok"]))
    if out:
        return out
    if arm["bone"] is None:
        out.append("this document carries no bone row: nothing to watch")
        return out
    first = arm["steps"][0]["watched"]
    if any(first["bone"][0]["key_frames"]):
        out.append("the bone %r already carries keys before this script writes one (%r): this criterion would judge"
                   " a row that has nothing to do with the write"
                   % (arm["bone"], first["bone"][0]["key_frames"]))
        return out
    written = arm["steps"][0]["watched"]
    if FRAMES[0] not in written["bone"][0]["key_frames"]:
        out.append("after the write the bone row of %r carries %r: it does not name frame %d"
                   % (arm["bone"], written["bone"][0]["key_frames"], FRAMES[0]))
    if FRAMES[0] not in written["model"][0]["key_frames"]:
        out.append("after the write the model row carries %r: it does not name frame %d"
                   % (written["model"][0]["key_frames"], FRAMES[0]))
    deleted = arm["steps"][2]["watched"]
    if FRAMES[0] in deleted["bone"][0]["key_frames"]:
        out.append("after the delete the bone row of %r still carries %r: it names frame %d"
                   % (arm["bone"], deleted["bone"][0]["key_frames"], FRAMES[0]))
    if arm["row_model_calls_after"] != arm["row_model_calls_before"]:
        out.append("the row model was put together again during these writes: %d build(s) before, %d after"
                   % (arm["row_model_calls_before"], arm["row_model_calls_after"]))
    if arm["patched"] != arm["rebuilt"]:
        out.append("the rows these writes moved are not the rows a whole rebuild answers: patched %s vs"
                   " rebuilt %s" % (fold(json.dumps(arm["patched"], sort_keys=True)),
                                    fold(json.dumps(arm["rebuilt"], sort_keys=True))))
    return out


class AKeyWriteMovesItsOwnRowTest(unittest.TestCase):
    """一、二、三：那几行跟着写走，答案与整份重拼的相同，而重拼一次都没有跑。"""

    @classmethod
    def setUpClass(cls):
        cls.arm = the_arm()

    def test_the_rows_follow_the_write_without_a_rebuild(self):
        self.assertEqual(problems(self.arm), [], "\n".join(problems(self.arm)))
        print("[T427] A: bone=%r steps=%d row_model builds %d -> %d frames across the rows %d"
              % (self.arm["bone"], len(self.arm["steps"]), self.arm["row_model_calls_before"],
                 self.arm["row_model_calls_after"], self.arm["patched"]["all_frames"]))


class TheDoctoredArmGoesRedTest(unittest.TestCase):
    """反证：只改判据这一侧的读数，判据必须红并点名。"""

    def setUp(self):
        self.assertEqual(problems(the_arm()), [], "the control arm is not green: %s" % problems(the_arm()))

    def test_a_rebuild_that_dropped_a_moved_frame_is_red(self):
        arm = dict(the_arm())
        arm["rebuilt"] = dict(arm["rebuilt"])
        model_rows = [dict(row) for row in arm["rebuilt"]["model"]]
        model_rows[0]["key_frames"] = model_rows[0]["key_frames"][:-1]
        arm["rebuilt"]["model"] = model_rows
        red = problems(arm)
        self.assertTrue(red, "a rebuild that answers the patched rows is judged as the rows after the writes")
        self.assertIn("a whole rebuild answers", " | ".join(red))
        print("[T427] B: %s" % red[0][:240])

    def test_a_rebuild_during_the_writes_is_red(self):
        arm = dict(the_arm())
        arm["row_model_calls_after"] = arm["row_model_calls_before"] + 1
        red = problems(arm)
        self.assertTrue(red, "a row model that was put together again during the writes is judged as one that was not")
        self.assertIn("put together again", " | ".join(red))
        print("[T427] C: %s" % red[0][:240])


if __name__ == "__main__":
    unittest.main()
