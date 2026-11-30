#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""整份模型一起转，读数还是同一份：转场景根骨，成对的深度不许跟着被转走。

一根骨转起来，它子树里几乎每一根骨都被同一个刚体运动带走，于是「这一对骨彼此怎么摆」几乎没变：转过弯的候选碰到的那批
对的命中之和只该差几个百分点，它答的每一条部位对的最深与均值也只该动几毫米（物理写回的骨与 IK 解出来的骨不跟着它走，
那一点差就是这几格）。

判据一：转场景根骨（这份 miku 父索引为负一的骨里子树最大的那一根）3 度与 8 度，转过弯的候选的 delta_hits 除以「它的
touched_hits 减它自己」不超过 5%——那个分母就是这一帧在同一批对上的命中之和；它答的每一条部位对都是这一帧自己也答的
那一条，最深与均值各差不超过 5 毫米。
判据二：转一根父骨就是场景根骨的骨（从这一帧自己的读数里挑子树内成对最多的那个孩子）3 度，判据同判据一。

旧版逐条判骨对：候选列出的每一条骨对都还在这一帧自己的读数里、深度差不超过 5 毫米（孩子那一条只判子树内部的）。骨对表
现在按变化截，候选列出的正是变化最大的那十几条，也就是物理与 IK 那几格：一次 3 度的整份模型转过去，几对贴着探距封顶的
单命中对会动几厘米。于是这两条的主语已经不在答案里——候选不再列「没动的那几条」——判据改落在不按 k 截断的部位对表上：
它覆盖每一个部位对，而不是最深的那十几条骨对，也不再按骨子树分。

两条都走在真工程上（.local 的 miku + lamb），因为样机上转的都是肢体骨，抓不到这一类：样机里没有一根骨是所有骨的祖先。
"""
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

import fixture_bytes  # noqa: E402
import ground_truth as gt  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t177-a-turn-of-the-root-leaves-the-reading")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FRAME = 0
REACH_CM = 4.0
K = 16
ROOT_DEGREES = (3.0, 8.0)
CHILD_DEGREES = 3.0
#: 下限取 0：产品以前默认就是 0，同一个带里才读得出同一批数。
MIN_DEPTH_CM = 0.0
#: 刚体地转过去，深度一格都不该动；物理写回的骨与 IK 解出来的骨不跟，所以留 5 毫米的余量。
DEPTH_TOLERANCE_CM = 0.5
#: 命中数只该差几个百分点。
HITS_TOLERANCE = 0.05
DEGREE = 0.017453292519943295

SCRIPT = """
import json
import math
import sys

import mmdm

MODEL, MOTION, OUT, PLAN = sys.argv[1], sys.argv[2], sys.argv[3], json.loads(sys.argv[4])
FRAME, REACH_CM, K, DEGREE = PLAN["frame"], PLAN["reach_cm"], PLAN["k"], PLAN["degree"]
MIN_DEPTH_CM = PLAN["min_depth_cm"]


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": answer["ok"], "data": answer.get("data"), "error": answer.get("error", "")}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)}


def turn(name, degrees):
    #   候选给的是键会带的那个绝对旋转：先读这一帧这根骨读到的旋转，再把转角乘上去；没有键读到的就是单位旋转。
    answer = call("motion_key", name=name, frame=FRAME)
    data = answer.get("data") or {}
    x, y, z, w = data["rotation"] if answer.get("ok") is True and data.get("found") is True else [0.0, 0.0, 0.0, 1.0]
    half = degrees * DEGREE / 2.0
    qx, qy, qz, qw = math.sin(half), 0.0, 0.0, math.cos(half)
    return {name: [qw * x + qx * w + qy * z - qz * y,
                   qw * y - qx * z + qy * w + qz * x,
                   qw * z + qx * y - qy * x + qz * w,
                   qw * w - qx * x - qy * y - qz * z]}


out = {"cases": {}}
call("new_project")
call("add_model", path=MODEL)
call("switch_physics", on=True)
call("open_motion", path=MOTION)
call("set_frame", frame=FRAME)
call("set_preview", name="export")
out["zero"] = call("crossings", frame=FRAME, reach_cm=REACH_CM, min_depth_cm=MIN_DEPTH_CM, k=K, candidates=[{}])
for case in PLAN["root_cases"]:
    out["cases"][case["name"]] = call("crossings", frame=FRAME, reach_cm=REACH_CM, min_depth_cm=MIN_DEPTH_CM,
                                      k=K, candidates=[{}, turn(case["bone"], case["degrees"])])
#   孩子那一条：看得见的记录里子树内成对最多的那个孩子，由答案自己说。
scored = []
if out["zero"].get("ok") is True:
    visible = [(pair["a"], pair["b"]) for pair in out["zero"]["data"]["candidates"][0]["frame_pairs"]]
    for child in PLAN["children"]:
        inside = set(child["inside"])
        scored.append((sum(1 for a, b in visible if a in inside and b in inside), str(-child["index"]),
                       child["name"]))
scored.sort(reverse=True)
out["chosen_child"] = {"scored": [list(row) for row in scored[:4]]}
if scored and scored[0][0] > 0:
    name = scored[0][2]
    out["chosen_child"]["name"] = name
    out["cases"]["child"] = call("crossings", frame=FRAME, reach_cm=REACH_CM, min_depth_cm=MIN_DEPTH_CM, k=K,
                                 candidates=[{}, turn(name, PLAN["child_degrees"])])
with open(OUT, "w", encoding="utf-8") as handle:
    json.dump(out, handle, ensure_ascii=False, indent=1)
"""


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def the_bones():
    path = gt.require_miku()
    parsed = fixture_bytes.pmx(fixture_bytes.read_bytes(path))
    bones = parsed["bones"]
    if not bones:
        raise AssertionError("%s parsed no bone at all" % os.path.basename(path))
    return path, bones


def the_plan(bones):
    index_of = {bone["index"]: bone for bone in bones}
    kids = {bone["index"]: [] for bone in bones}
    for bone in bones:
        if bone["parent"] in kids:
            kids[bone["parent"]].append(bone["index"])
    inside = {}

    def subtree(root):
        if root not in inside:
            held = {root}
            for kid in kids.get(root, []):
                held |= subtree(kid)
            inside[root] = held
        return inside[root]

    roots = [bone["index"] for bone in bones if bone["parent"] not in index_of]
    if not roots:
        raise AssertionError("this model carries no bone whose parent index is outside it: there is no scene root")
    centre = max(roots, key=lambda index: (len(subtree(index)), -index))
    children = [{"index": index, "name": index_of[index]["name"],
                 "inside": [index_of[kid]["name"] for kid in sorted(subtree(index))]}
                for index in kids.get(centre, [])]
    if not children:
        raise AssertionError("the scene root %r carries no child bone at all" % index_of[centre]["name"])
    return {"centre": centre, "centre_name": index_of[centre]["name"], "children": children,
            "index_of": index_of, "subtree": subtree}


def the_readings():
    model, bones = the_bones()
    motion = gt.require_lamb()
    plan = the_plan(bones)
    payload = {"frame": FRAME, "reach_cm": REACH_CM, "min_depth_cm": MIN_DEPTH_CM, "k": K, "degree": DEGREE,
               "child_degrees": CHILD_DEGREES,
               "root_cases": [{"name": "root%d" % round(degrees), "bone": plan["centre_name"], "degrees": degrees}
                              for degrees in ROOT_DEGREES],
               "children": plan["children"]}
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-turns.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    out = os.path.join(TMP, "the-turns.json")
    done = subprocess.run([MMDM, "python", path, "--", model, motion, out, json.dumps(payload)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("the crossings reading did not run (rc=%d): %s"
                             % (done.returncode, fold((done.stderr or "") + (done.stdout or ""))))
    if not os.path.isfile(out):
        raise AssertionError("the crossings reading wrote no dump: %s" % fold(done.stdout or ""))
    with open(out, encoding="utf-8") as handle:
        readings = json.load(handle)
    readings["plan"] = plan
    return readings


_RUN = {}


def the_run():
    if "run" not in _RUN:
        _RUN["run"] = the_readings()
    return _RUN["run"]


def a_reading(held, name):
    if held is None or held.get("ok") is not True:
        raise AssertionError("%s was refused: %s" % (name, fold(str((held or {}).get("error")), 400)))
    return held.get("data") or {}


def the_zero():
    return a_reading(the_run()["zero"], "zero")["candidates"][0]


def the_frame_parts():
    """零转角那一组答的是这一帧自己的读数：部位对一行不少，也不按 k 截断。"""
    return the_zero()["parts"] or []


def the_turned(name):
    held = the_run()["cases"].get(name)
    if held is None:
        raise AssertionError("the call for %s never ran: %r" % (name, the_run()["chosen_child"]))
    return a_reading(held, name)["candidates"][1]


def by_part(candidate):
    return {(row["point"], row["surface"]): row for row in (candidate.get("parts") or [])}


def frame_by_part():
    return {(row["point"], row["surface"]): row for row in the_frame_parts()}


class ATurnOfTheRootLeavesTheReadingWhereItWasTest(unittest.TestCase):

    def the_turn_stays_where_the_frame_reads_it(self, name, subject, before):
        """转过弯的那一组：命中之和只该差几个百分点，它答的每一条部位对的最深与均值都该留在原处。"""
        turned = the_turned(name)
        self.assertGreater(turned["pairs_touched"], 0, "turning %s under %s touched no pair at all" % (subject, name))
        baseline = turned["touched_hits"] - turned["delta_hits"]
        self.assertGreater(baseline, 0, "turning %s under %s touched nothing that reads" % (subject, name))
        share = abs(turned["delta_hits"]) / float(baseline)
        self.assertLessEqual(share, HITS_TOLERANCE,
                             "turning %s under %s moved the hit count of the pairs it touched by %.1f%% (%d "
                             "against %d): a rigid turn of the whole model moves nothing"
                             % (subject, name, share * 100.0, turned["touched_hits"], baseline))
        after = by_part(turned)
        self.assertTrue(after, "turning %s under %s answered no part pair at all" % (subject, name))
        for key in sorted(after):
            self.assertIn(key, before, "turning %s under %s named the part pair %s>%s, one the whole model's turn "
                                       "cannot have brought about" % (subject, name, key[0], key[1]))
            self.assertLessEqual(abs(after[key]["delta_deepest_cm"]), DEPTH_TOLERANCE_CM,
                                 "turning %s under %s moved the deepest of %s>%s by %.4f cm: the part pair's own "
                                 "geometry did not move" % (subject, name, key[0], key[1],
                                                            after[key]["delta_deepest_cm"]))
            self.assertLessEqual(abs(after[key]["delta_mean_cm"]), DEPTH_TOLERANCE_CM,
                                 "turning %s under %s moved the mean of %s>%s by %.4f cm: the part pair's own "
                                 "geometry did not move" % (subject, name, key[0], key[1],
                                                            after[key]["delta_mean_cm"]))
        return after

    def test_a_turn_of_the_scene_root_leaves_the_records_and_the_hit_count_where_they_were(self):
        before = frame_by_part()
        self.assertGreater(len(before), 0, "the frame's own reading named no part pair at all")
        centre = the_run()["plan"]["centre_name"]
        for name in ("root%d" % round(degrees) for degrees in ROOT_DEGREES):
            self.the_turn_stays_where_the_frame_reads_it(name, centre, before)

    def test_a_turn_of_a_child_of_the_scene_root_leaves_the_reading_where_it_was(self):
        held = the_run()
        child = held["chosen_child"].get("name")
        self.assertIsNotNone(child, "no child of the scene root carries a visible pair inside its subtree: %r"
                             % (held["chosen_child"],))
        self.the_turn_stays_where_the_frame_reads_it("child", child, frame_by_part())


if __name__ == "__main__":
    unittest.main()
