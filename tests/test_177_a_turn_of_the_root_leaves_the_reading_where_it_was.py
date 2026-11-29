#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""整份模型一起转，读数还是同一份：转场景根骨，成对的深度不许跟着被转走。

一根骨转起来，它子树里的每一根骨都被同一个刚体运动带走，于是「这一对骨彼此怎么摆」一点没变：一根骨的顶点相对另一根骨
的曲面还是原来那个位置，深度读出来就该是原来那个数。所以整份模型绕根骨转几度，这一帧自己的读数里每一条骨对记录、每一
格深度都该留在原处，转过弯的候选碰到的那批对的命中之和也只该差几个百分点（物理写回的骨与外挂的骨不跟着它走，那一点
差就是这几格）。

判据一：转场景根骨（这份 miku 父索引为负一的骨里子树最大的那一根）3 度与 8 度，转过弯的候选自己列出的每一条记录都还在
这一帧自己的读数里、深度差不超过 5 毫米；它的 `delta_hits` 除以「它的 `touched_hits` 减它自己」不超过 5%——那个分母
就是这一帧在同一批对上的命中之和。
判据二：转一根父骨就是场景根骨的骨（从这一帧自己的读数里挑子树内成对最多的那个孩子）3 度，它子树内部自己列出的那几条
记录深度差不超过 5 毫米——子树之外的对本来就会跟着变，这一条只判子树里的。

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
#: 刚体地转过去，深度一格都不该动；物理写回与外挂的骨不跟，所以留 5 毫米的余量。
DEPTH_TOLERANCE_CM = 0.5
#: 命中数只该差几个百分点。
HITS_TOLERANCE = 0.05
DEGREE = 0.017453292519943295

SCRIPT = """
import json
import sys

import mmdm

MODEL, MOTION, OUT, PLAN = sys.argv[1], sys.argv[2], sys.argv[3], json.loads(sys.argv[4])
FRAME, REACH_CM, K, DEGREE = PLAN["frame"], PLAN["reach_cm"], PLAN["k"], PLAN["degree"]


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": answer["ok"], "data": answer.get("data"), "error": answer.get("error", "")}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)}


def turn(name, degrees):
    return [name, 1, 0, 0, degrees * DEGREE]


out = {"cases": {}}
call("new_project")
call("add_model", path=MODEL)
call("switch_physics", on=True)
call("open_motion", path=MOTION)
call("set_frame", frame=FRAME)
call("set_preview", name="export")
out["zero"] = call("crossings", frame=FRAME, reach_cm=REACH_CM, k=K, candidates=[[]])
for case in PLAN["root_cases"]:
    out["cases"][case["name"]] = call("crossings", frame=FRAME, reach_cm=REACH_CM, k=K,
                                      candidates=[[], [turn(case["bone"], case["degrees"])]])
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
    out["cases"]["child"] = call("crossings", frame=FRAME, reach_cm=REACH_CM, k=K,
                                 candidates=[[], [turn(name, PLAN["child_degrees"])]])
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
    payload = {"frame": FRAME, "reach_cm": REACH_CM, "k": K, "degree": DEGREE, "child_degrees": CHILD_DEGREES,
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


def the_frame_of():
    """零转角那一组答的是这一帧自己的读数：命中、最深与它自己那一串骨对都在同一条记录里。"""
    return the_zero()["frame_pairs"] or []


def the_turned(name):
    held = the_run()["cases"].get(name)
    if held is None:
        raise AssertionError("the call for %s never ran: %r" % (name, the_run()["chosen_child"]))
    return a_reading(held, name)["candidates"][1]


def by_pair(candidate):
    return {(pair["a"], pair["b"]): pair for pair in (candidate.get("pairs") or [])}


def frame_by_pair():
    return {(pair["a"], pair["b"]): pair for pair in the_frame_of()}


def shown(held, limit=8):
    rows = sorted("%s>%s %.2f" % (a, b, pair["deepest_cm"]) for (a, b), pair in held.items())
    return " / ".join(rows[:limit])


class ATurnOfTheRootLeavesTheReadingWhereItWasTest(unittest.TestCase):

    def test_a_turn_of_the_scene_root_leaves_the_records_and_the_hit_count_where_they_were(self):
        before = frame_by_pair()
        self.assertGreater(len(before), 0, "the frame's own reading named no pair at all")
        centre = the_run()["plan"]["centre_name"]
        for name in ("root%d" % round(degrees) for degrees in ROOT_DEGREES):
            turned = the_turned(name)
            baseline = turned["touched_hits"] - turned["delta_hits"]
            self.assertGreater(baseline, 0, "turning %s under %s touched nothing that reads" % (centre, name))
            share = abs(turned["delta_hits"]) / float(baseline)
            self.assertLessEqual(share, HITS_TOLERANCE,
                                 "turning %s under %s moved the hit count of the pairs it touched by %.1f%% (%d "
                                 "against %d): a rigid turn of the whole model moves nothing"
                                 % (centre, name, share * 100.0, turned["touched_hits"], baseline))
            after = by_pair(turned)
            self.assertTrue(after, "turning %s under %s answered no pair at all" % (centre, name))
            for key in sorted(after):
                self.assertIn(key, before, "turning %s under %s named %s>%s, a pair the whole model's turn cannot "
                                           "have brought about" % (centre, name, key[0], key[1]))
                delta = abs(after[key]["deepest_cm"] - before[key]["deepest_cm"])
                self.assertLessEqual(delta, DEPTH_TOLERANCE_CM,
                                     "turning %s under %s moved %s>%s from %.4f to %.4f cm: the pair's own "
                                     "geometry did not move" % (centre, name, key[0], key[1],
                                                                before[key]["deepest_cm"], after[key]["deepest_cm"]))

    def test_a_turn_of_a_child_of_the_scene_root_leaves_the_records_inside_its_subtree_where_they_were(self):
        held = the_run()
        child = held["chosen_child"].get("name")
        self.assertIsNotNone(child, "no child of the scene root carries a visible pair inside its subtree: %r"
                             % (held["chosen_child"],))
        inside = set()
        for row in held["plan"]["children"]:
            if row["name"] == child:
                inside = set(row["inside"])
        before = frame_by_pair()
        after = by_pair(the_turned("child"))
        own = {key: pair for key, pair in after.items() if key[0] in inside and key[1] in inside}
        self.assertGreaterEqual(len(own), 2,
                                "turning the child %r answered %d pair(s) inside its own subtree: %s"
                                % (child, len(own), shown(after)))
        for key in sorted(own):
            self.assertIn(key, before, "turning the child %r named %s>%s, a pair the frame itself never read"
                          % (child, key[0], key[1]))
            delta = abs(own[key]["deepest_cm"] - before[key]["deepest_cm"])
            self.assertLessEqual(delta, DEPTH_TOLERANCE_CM,
                                 "turning the child %r moved %s>%s from %.4f to %.4f cm"
                                 % (child, key[0], key[1], before[key]["deepest_cm"], own[key]["deepest_cm"]))


if __name__ == "__main__":
    unittest.main()
