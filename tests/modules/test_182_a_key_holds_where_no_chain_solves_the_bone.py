#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写下去的键留不留得住看这一帧链的开关；姿态的代价里角度与位移各答一半。

判据一：同一份模型、同一根骨、同一个问题，链关着的帧（0 与 5）答不出「留不住」的骨，链开着的帧（20 与 25）答得出：
左足与左ひざ是这条链的 link，解算会把它们的键盖掉；左足首与左つま先不是 link，键留得住。链的开关读的是动作自己的
IK 轨（这里第 15 帧起开着），不是「这根骨挂不挂在某条链上」。

判据二：链关着时转左足 5.73 度把整条腿搬过去（左つま先走 0.596 厘米），链开着时同一问只搬动 0.026 厘米——解算把
这一转吸收掉了。同一组角度搬到的位置差两个数量级，所以角度与位移两样都得答。

判据三：同一条链上转同样 5.73 度，搬远的是根那一段（0.596 / 0.342 / 0.129 厘米），末端的左つま先一根骨的位置都没动
（0.0 厘米而角度仍是 5.73 度）：叶骨原地转，位移读作零代价，角度照旧。

判据全部走同一条接缝——`mmdm.exe python` 里的一次 invoke_operator，模型是仓库自带的 single-leg-ik 样机。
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

import product_exe  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t182-a-key-holds-where-no-chain-solves")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
MMDM = product_exe.cli()
#: 这条链的两个 link 与链外的那两根：解算盖掉的正好是前两根。
LINKS = ("左足", "左ひざ")
OUTSIDE = ("左足首", "左つま先")
BONES = LINKS + OUTSIDE
#: 链关着的两帧与开着的两帧（样机的开关键在第 15 帧）。
OFF_FRAMES = (0, 5)
ON_FRAMES = (20, 25)
#: 绕 +x 轴转 5.73 度：键会带的那份绝对旋转，x,y,z,w。
TURN = [0.05, 0.0, 0.0, 0.99875]
#: 角度是浮点数算出来的：一格判到千分之一度，位移判到千分之一厘米。
DEGREE_TOLERANCE = 1.0e-3
DEPTH_TOLERANCE_CM = 1.0e-3

SCRIPT = """
import json
import sys

import mmdm

MODEL, MOTION, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
BONES = ["左足", "左ひざ", "左足首", "左つま先"]
FRAMES = [0, 5, 20, 25]
TURN = [0.05, 0.0, 0.0, 0.99875]


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": answer["ok"], "data": answer.get("data"), "error": answer.get("error", "")}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)}


out = {}
call("new_project")
call("add_model", path=MODEL)
call("select_row", row="model:0")
call("open_motion", path=MOTION)
call("set_preview", name="export")
for frame in FRAMES:
    call("set_frame", frame=frame)
    out["chains%d" % frame] = call("ik_chains")
    #   四个候选各转一根骨，同一个转角：四条记录放在一次调用里，读的是同一帧、同一份带子。
    out["frame%d" % frame] = call("crossings", frame=frame, reach_cm=2, min_depth_cm=0, k=0,
                                  candidates=[{name: TURN} for name in BONES])
with open(OUT, "w", encoding="utf-8") as handle:
    json.dump(out, handle, ensure_ascii=False, indent=1)
"""


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


_RUN = {}


def the_run():
    if "run" in _RUN:
        return _RUN["run"]
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-keys-the-chains-hold.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    out = os.path.join(TMP, "the-keys-the-chains-hold.json")
    done = subprocess.run([MMDM, "python", path, "--", MODEL, MOTION, out], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("the crossings reading did not run (rc=%d): %s"
                             % (done.returncode, fold((done.stderr or "") + (done.stdout or ""))))
    if not os.path.isfile(out):
        raise AssertionError("the crossings reading wrote no dump: %s" % fold(done.stdout or ""))
    with open(out, encoding="utf-8") as handle:
        _RUN["run"] = json.load(handle)
    return _RUN["run"]


def a_reading(name):
    held = the_run()[name]
    if held.get("ok") is not True:
        raise AssertionError("%s was refused: %s" % (name, fold(str(held.get("error")), 400)))
    return held.get("data") or {}


def the_candidate(frame, bone):
    data = a_reading("frame%d" % frame)
    for record in data.get("candidates") or []:
        if record["index"] == BONES.index(bone):
            return record
    raise AssertionError("frame %d answered no candidate for %r: %r" % (frame, bone, data.get("candidates")))


def the_chain(frame):
    data = a_reading("chains%d" % frame)
    for chain in data.get("chains") or []:
        if chain.get("switch_bone") == "左足ＩＫ":
            return chain
    raise AssertionError("frame %d named no chain switching on 左足ＩＫ: %r" % (frame, data.get("chains")))


class AKeyHoldsWhereNoChainSolvesTheBoneTest(unittest.TestCase):

    def test_the_chain_is_off_before_fifteen_and_on_after_it(self):
        for frame in OFF_FRAMES:
            self.assertFalse(the_chain(frame)["driven"], "frame %d reads the chain as driven" % frame)
        for frame in ON_FRAMES:
            self.assertTrue(the_chain(frame)["driven"], "frame %d reads the chain as switched off" % frame)

    def test_a_link_of_a_chain_that_is_off_answers_no_key_it_would_lose(self):
        for frame in OFF_FRAMES:
            for bone in BONES:
                self.assertEqual([], the_candidate(frame, bone)["overwritten"],
                                 "frame %d marked %r even though the chain is switched off there" % (frame, bone))

    def test_a_link_of_a_chain_that_is_on_is_marked_and_a_bone_outside_it_is_not(self):
        for frame in ON_FRAMES:
            for bone in LINKS:
                self.assertEqual([{"bone": bone, "why": "ik_link"}], the_candidate(frame, bone)["overwritten"],
                                 "frame %d did not mark %r, a link the solve overwrites" % (frame, bone))
            for bone in OUTSIDE:
                self.assertEqual([], the_candidate(frame, bone)["overwritten"],
                                 "frame %d marked %r, which no chain solves" % (frame, bone))

    def test_the_same_turn_carries_the_body_further_where_no_chain_absorbs_it(self):
        off = the_candidate(OFF_FRAMES[0], "左足")
        on = the_candidate(ON_FRAMES[-1], "左足")
        self.assertGreater(off["pose_farthest_cm"], 0.5,
                           "with the chain off the turn carried the leg only %r cm" % off["pose_farthest_cm"])
        self.assertLess(on["pose_farthest_cm"], 0.1,
                        "with the chain on the same turn still carried the leg %r cm" % on["pose_farthest_cm"])
        self.assertLess(on["pose_max_degrees"], 1.0,
                        "the solve left %r degrees of the turn standing" % on["pose_max_degrees"])

    def test_a_leaf_bone_turns_without_moving_any_position(self):
        off = OFF_FRAMES[0]
        angles = [the_candidate(off, bone)["pose_max_degrees"] for bone in BONES]
        for degrees in angles:
            self.assertAlmostEqual(angles[0], degrees, delta=DEGREE_TOLERANCE,
                                   msg="the four bones turned by %r" % (angles,))
        travels = [the_candidate(off, bone)["pose_farthest_cm"] for bone in BONES]
        self.assertGreater(travels[0], travels[1], "the root moved no further than the joint under it: %r" % (travels,))
        self.assertGreater(travels[1], travels[2], "the travel did not shrink down the chain: %r" % (travels,))
        self.assertAlmostEqual(0.0, travels[3], delta=DEPTH_TOLERANCE_CM,
                               msg="the tip bone carries no bone, so it travelled %r cm" % travels[3])
        self.assertEqual(0, the_candidate(off, "左つま先")["pose_travelled_bones"])
        self.assertEqual("", the_candidate(off, "左つま先")["pose_farthest_bone"])
        self.assertEqual("左つま先", the_candidate(off, "左足")["pose_farthest_bone"],
                         "the turn of the root moved no bone to its tip")


if __name__ == "__main__":
    unittest.main()
