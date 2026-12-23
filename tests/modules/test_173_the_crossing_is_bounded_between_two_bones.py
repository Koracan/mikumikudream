#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""穿插是一条读数：一次调用问一帧的一组候选转角，每个候选回一条记录。

判据全走同一条接缝——`mmdm.exe python` 里的一次算子调用。判的是：每个候选答这份姿态自己的代价
（零转角是 0 度、0 根骨；0.2 弧度是 11.4591559 度，命名的正是被转的那一根）；零转角的那一组就是这一帧的
零点；不点名的探距读作默认的 2 厘米；一组候选有上限；预览只读导出；这一层不写会话——编辑数据的摘要不变、
不是撤销的一步、世界不再走一步。
"""
import json
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support  # noqa: E402
import product_exe  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t173-the-crossing-is-bounded-between-two-bones")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "leg-through-skirt.pmx")
MOTION = os.path.join(FIXTURES, "leg-through-skirt.vmd")
MMDM = product_exe.cli()
#: 腿面与裙面各自的主权重骨名。
LEG = "左足"

SCRIPT = operator_call_support.prelude() + """
import json
import math
import sys

MODEL, MOTION, OUT = sys.argv[1], sys.argv[2], sys.argv[3]


def a_turn(name, radians):
    #   一个候选：那根骨的键会带的那份旋转，绕 x 轴转这么多个弧度。
    half = radians / 2.0
    return {name: [math.sin(half), 0.0, 0.0, math.cos(half)]}


out = {}
call("new_project")
call("add_model", path=MODEL)
call("select_row", row="model:0")
call("open_motion", path=MOTION)
out["digest_before"] = call("digest", scope="edit_data")
out["history_before"] = call("history")
call("push_checkpoint", label="before")
out["history_pushed"] = call("history")
out["zero_point"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, k=8, candidates=[{}])
out["world_after_first"] = call("_world_diagnostics")
out["zero_angle"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, k=8,
                         candidates=[{"__LEG__": [0.0, 0.0, 0.0, 1.0]}])
out["same_frame_again"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, k=8, candidates=[{}])
out["world_after_second"] = call("_world_diagnostics")
out["default_reach"] = call("crossings", frame=0, min_depth_cm=0, k=8, candidates=[{}])
out["explicit_two"] = call("crossings", frame=0, reach_cm=2, min_depth_cm=0, k=8, candidates=[{}])
out["leg_turned"] = call("crossings", frame=0, reach_cm=40, min_depth_cm=0, k=8, candidates=[a_turn("__LEG__", 0.2)])
out["leg_turned_once"] = call("crossings", frame=0, reach_cm=40, min_depth_cm=0, k=8,
                              candidates=[a_turn("__LEG__", 0.1)])
out["world_after_frame12"] = call("_world_diagnostics")
out["digest_after"] = call("digest", scope="edit_data")
call("push_checkpoint", label="after")
out["history_after"] = call("history")
out["groups_at_most"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, k=1, candidates=[{}] * 32)
out["preview_set"] = call("set_preview", name="real-time")
out["real_time"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0)
call("set_preview", name="export")
with open(OUT, "w", encoding="utf-8") as handle:
    json.dump(out, handle, ensure_ascii=False, indent=1)
"""


def script_text():
    return SCRIPT.replace("__LEG__", LEG)


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def run_the_script():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-crossings-of-one-frame.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script_text())
    out = os.path.join(TMP, "the-crossings.json")
    done = subprocess.run([MMDM, "python", path, "--", MODEL, MOTION, out],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("the crossings reading did not run (rc=%d): %s"
                             % (done.returncode, fold((done.stderr or "") + (done.stdout or ""))))
    if not os.path.isfile(out):
        raise AssertionError("the crossings reading wrote no dump: %s" % fold(done.stdout or ""))
    with open(out, encoding="utf-8") as handle:
        return json.load(handle)


_RUN = {}


def the_run():
    if "run" not in _RUN:
        _RUN["run"] = run_the_script()
    return _RUN["run"]


def a_reading(name):
    held = the_run()[name]
    if held.get("ok") is not True:
        raise AssertionError("%s was refused: %s" % (name, fold(str(held.get("error") or held.get("text")), 400)))
    return held.get("data")


def a_refusal(name):
    held = the_run()[name]
    if held.get("ok") is not False:
        raise AssertionError("%s was not refused: %r" % (name, held.get("data")))
    return str(held.get("error") or held.get("text") or "")


def the_candidate(data, index=0):
    candidates = data or []
    if len(candidates) <= index:
        raise AssertionError("the answer carries %d candidate record(s), not %d: %r"
                             % (len(candidates), index + 1, data))
    return candidates[index]


class TheCrossingIsBoundedBetweenTwoBonesTest(unittest.TestCase):

    def test_a_candidate_answers_what_its_pose_cost(self):
        zero = the_candidate(a_reading("zero_point"))
        self.assertEqual(0.0, zero["pose_max_degrees"])
        self.assertEqual(0.0, zero["pose_mean_degrees"])
        self.assertEqual(0, zero["pose_bones_turned"])
        self.assertEqual("", zero["pose_worst_bone"])
        #   0.2 弧度就是 11.4591559 度，腿骨没有子骨，所以转过的正好是这一根。
        turned = the_candidate(a_reading("leg_turned"))
        self.assertAlmostEqual(11.4591559, turned["pose_max_degrees"], places=4)
        self.assertAlmostEqual(11.4591559, turned["pose_mean_degrees"], places=4)
        self.assertEqual(1, turned["pose_bones_turned"])
        self.assertEqual(LEG, turned["pose_worst_bone"])
        half = the_candidate(a_reading("leg_turned_once"))
        self.assertAlmostEqual(5.7295780, half["pose_max_degrees"], places=4)
        self.assertEqual(LEG, half["pose_worst_bone"])

    def test_a_group_of_no_turns_is_the_zero_point_of_that_frame(self):
        self.assertEqual(a_reading("zero_point"), a_reading("zero_angle"))
        self.assertEqual(a_reading("zero_point"), a_reading("same_frame_again"))

    def test_the_two_caps_are_refused_rather_than_cut_short(self):
        self.assertEqual(32, len(a_reading("groups_at_most")))

    def test_a_call_that_names_no_reach_reads_two_centimetres(self):
        default = a_reading("default_reach")
        self.assertEqual(a_reading("explicit_two"), default,
                         "a call that named no reach did not read the same crossing as an explicit 2 cm")

    def test_the_crossing_answers_the_export_preview_only(self):
        a_reading("preview_set")
        a_refusal("real_time")

    def test_the_call_writes_nothing_of_the_session(self):
        self.assertEqual(a_reading("digest_before"), a_reading("digest_after"))
        before = a_reading("history_before")
        pushed = a_reading("history_pushed")
        after = a_reading("history_after")
        self.assertEqual(pushed["depth"], before["depth"] + 1, "the first checkpoint made no step")
        self.assertEqual(after["depth"], pushed["depth"], "the crossing wrote a step of the history")
        self.assertEqual(after["cursor"], pushed["cursor"])
        first = a_reading("world_after_first")
        for name in ("world_after_second", "world_after_frame12"):
            later = a_reading(name)
            self.assertEqual(first["moves"], later["moves"], "%s stepped the world" % name)
            self.assertEqual(first["steps"], later["steps"], "%s stepped the world" % name)


if __name__ == "__main__":
    unittest.main()
