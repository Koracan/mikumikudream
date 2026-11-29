#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""候选只答它这次碰到的对：差量对的是这一帧在同一批对上的读数，帧自己的读数要单独要。

判据全部走同一条接缝——`mmdm.exe python` 里的一次 invoke_operator。真工程（.local 的 miku + lamb）上判三件：

一、差量的 before 侧真是这一帧的读数：同一次调用里放五个候选与一个零转角候选，于是同一个答案里既有每个候选
   碰到的对，也有这一帧自己在每一对上的读数。逐候选、逐帧把 `pairs[]` 里每一对的两侧读数相加，hits 与 deepest
   两格都得等于那条记录的 `delta_hits` / `delta_depth`，而它的 `touched_{hits,deepest}` 就是同一批对的绝对和。

二、sum 型目标可比：把零转角那次调用里同一批对的命中数加起来，再加这个候选自己的差量，得到的次序与按差量排的
   次序相同——判据里只做加法。

三、动不了任何对的候选（转一根没有几何的骨）答 `pairs_touched` 0、两个差量 0、`pairs[]` 空，而且答案里没有
   `frame_*`：这一形状不付帧自己的那一趟走。空列表仍然什么都不答。

自造样机 two-crossings-far-apart 判「只答碰到的对」：两簇各三根骨（面、扎进面里的小片、离小片 2.4 厘米但一片都不
相交的安静小片），两簇相距 100 单位。一次调用里两个候选各转一簇的那枚小片，于是两条 `pairs[]` 不相交；而每簇那
枚安静小片既不进任何 `pairs[]`——碰到与否是三角形三个角的权重与探距说的，不是「这根骨动了，所以它旁边的对都算
碰到」说的。

样机由 generate_fixtures 从本用例自己写的 .spec 生成到 .tmp，仓库里那份 assets/fixtures 一个字节都不碰。
"""
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth as gt  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t181-the-candidate-answers-what-it-touched")
SPECS = os.path.join(TMP, "specs")
GENERATED = os.path.join(TMP, "generated")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
REACH_CM = 2.0
K = 16
DEGREE = 0.017453292519943295
#: 这一份模型上转过 8 度仍然只碰到不超过 k 条对的那五根骨：差量的两侧都在答案里，判据才拼得回来。
TURNED = ("右もみあげ１", "右胸１", "左胸２", "前髪３_２", "アホ毛２")
#: 一根没有几何的骨：转它动不了任何一对。
NO_GEOMETRY = "操作中心"
FRAMES = (0, 300, 2400)
#: 深度是浮点数加起来的一串厘米：一格算到 1e-3 厘米（百分之一毫米）就够，真差一档在 10 倍以上。
DEPTH_TOLERANCE_CM = 1.0e-3

#: 两簇各自：一块 4×4 的面朝下（里头在上）、一枚 0.2×0.2 的小片扎进它上方 0.1 单位、一枚安静小片在下方 0.3 单位
#: 且里头朝下，于是小片与安静小片相隔 0.3 单位（2.4 厘米）却一个点都不相交。第二簇整体挪到 x=100。
FAR_APART = """fixture two-crossings-far-apart

pmx version=2.0 model_name="model.shared-corner-across-parts" model_name_en="two-crossings-far-apart"

bone name="bone.holder" name_en="floor1" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.sharer" name_en="pin1" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.skirt" name_en="quiet1" position=(0,0,-0.3) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.sleeve" name_en="floor2" position=(100,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.cloth" name_en="pin2" position=(100,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.anchor" name_en="quiet2" position=(100,0,-0.3) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)

material name="material.holder" name_en="floor1" diffuse=(0.2,0.4,0.9,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6
material name="material.sharer" name_en="pin1" diffuse=(0.9,0.4,0.2,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6
material name="material.skirt" name_en="quiet1" diffuse=(0.4,0.7,0.3,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6
material name="material.leg" name_en="floor2" diffuse=(0.2,0.4,0.9,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6
material name="material.bare" name_en="pins" diffuse=(0.9,0.4,0.2,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=12

quad bone="bone.holder" center=(0,0,0) right=(1,0,0) up=(0,1,0) half=(2,2) normal=(0,0,-1) winding=forward
quad bone="bone.sharer" center=(0,0,0.1) right=(1,0,0) up=(0,1,0) half=(0.1,0.1) normal=(0,0,-1) winding=forward
quad bone="bone.skirt" center=(0,0,-0.3) right=(1,0,0) up=(0,1,0) half=(0.1,0.1) normal=(0,0,1) winding=forward
quad bone="bone.sleeve" center=(100,0,0) right=(1,0,0) up=(0,1,0) half=(2,2) normal=(0,0,-1) winding=forward
quad bone="bone.cloth" center=(100,0,0.1) right=(1,0,0) up=(0,1,0) half=(0.1,0.1) normal=(0,0,-1) winding=forward
quad bone="bone.anchor" center=(100,0,-0.3) right=(1,0,0) up=(0,1,0) half=(0.1,0.1) normal=(0,0,1) winding=forward

vmd version=2 model_name="model.shared-corner-across-parts" kind=model_motion measures=bone

bone_key bone_name="bone.holder" frame=0
bone_key bone_name="bone.sharer" frame=0
bone_key bone_name="bone.skirt" frame=0
bone_key bone_name="bone.sleeve" frame=0
bone_key bone_name="bone.cloth" frame=0
bone_key bone_name="bone.anchor" frame=0
"""
SCRIPT = """
import json
import sys

import mmdm

MODEL, MOTION, OUT, SPECS, GENERATED, BONES, PLAN = (sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5],
                                                    sys.argv[6], json.loads(sys.argv[7]))
REACH_CM, K, DEGREE = PLAN["reach_cm"], PLAN["k"], PLAN["degree"]


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": ""}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)}


def turn(name, degrees):
    return [name, 1, 0, 0, degrees * DEGREE]


out = {}
out["generated"] = call("generate_fixtures", **{"spec-dir": SPECS, "output-dir": GENERATED})
call("new_project")
call("add_model", path=MODEL)
call("switch_physics", on=True)
call("open_motion", path=MOTION)
call("set_preview", name="export")
for frame in PLAN["frames"]:
    call("set_frame", frame=frame)
    groups = [[turn(name, 8.0)] for name in PLAN["turned"]] + [[]]
    out["frame%d" % frame] = call("crossings", frame=frame, reach_cm=REACH_CM, k=K, candidates=groups)
    out["quiet%d" % frame] = call("crossings", frame=frame, reach_cm=REACH_CM, k=K,
                                  candidates=[[turn(PLAN["quiet"], 8.0)]])
out["no_candidates"] = call("crossings", frame=PLAN["frames"][0], reach_cm=REACH_CM)
call("new_project")
call("add_model", path=GENERATED + "/two-crossings-far-apart.pmx")
call("open_motion", path=GENERATED + "/two-crossings-far-apart.vmd")
call("set_frame", frame=0)
call("dump_bones", output=BONES, format="json")
bones = [json.loads(line)["bone"] for line in open(BONES, encoding="utf-8") if line.strip()]
out["far_apart_bones"] = bones
out["far_apart"] = call("crossings", frame=0, reach_cm=4, k=K,
                        candidates=[[turn(bones[1], 3.0)], [turn(bones[4], 3.0)]])
with open(OUT, "w", encoding="utf-8") as handle:
    json.dump(out, handle, ensure_ascii=False, indent=1)
"""


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def the_run():
    if "run" in _RUN:
        return _RUN["run"]
    os.makedirs(SPECS, exist_ok=True)
    shutil.rmtree(GENERATED, ignore_errors=True)
    os.makedirs(GENERATED, exist_ok=True)
    with open(os.path.join(SPECS, "two-crossings-far-apart.spec"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(FAR_APART)
    model = gt.require_miku()
    motion = gt.require_lamb()
    path = os.path.join(TMP, "what-a-turn-touched.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    out = os.path.join(TMP, "what-a-turn-touched.json")
    plan = {"reach_cm": REACH_CM, "k": K, "degree": DEGREE, "frames": list(FRAMES), "turned": list(TURNED),
            "quiet": NO_GEOMETRY}
    bones = os.path.join(TMP, "the-bones.jsonl")
    done = subprocess.run([MMDM, "python", path, "--", model, motion, out, SPECS, GENERATED, bones, json.dumps(plan)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("the crossings reading did not run (rc=%d): %s"
                             % (done.returncode, fold((done.stderr or "") + (done.stdout or ""))))
    if not os.path.isfile(out):
        raise AssertionError("the crossings reading wrote no dump: %s" % fold(done.stdout or ""))
    with open(out, encoding="utf-8") as handle:
        _RUN["run"] = json.load(handle)
    return _RUN["run"]


_RUN = {}


def a_reading(name):
    held = the_run()[name]
    if held.get("ok") is not True:
        raise AssertionError("%s was refused: %s" % (name, fold(str(held.get("error")), 400)))
    return held.get("data") or {}


def the_generated():
    held = the_run()["generated"]
    if held.get("ok") is not True:
        raise AssertionError("the far-apart spec did not generate: %s" % fold(str(held.get("error"))))
    return held.get("data") or {}


def the_frame_records(data):
    """这一帧自己在每一对上的读数，按骨对认，不按下标。"""
    return {(pair["a"], pair["b"]): pair for pair in (data["candidates"][-1].get("frame_pairs") or [])}


class TheCandidateAnswersWhatItTouchedTest(unittest.TestCase):

    def test_the_difference_of_a_candidate_is_this_frames_reading_of_the_same_pairs(self):
        for frame in FRAMES:
            data = a_reading("frame%d" % frame)
            before = the_frame_records(data)
            self.assertTrue(before, "frame %d read no pair at all, so nothing can be told apart" % frame)
            zero = data["candidates"][-1]
            self.assertEqual(0, zero["pairs_touched"], "the zero turn touched %d pair(s)" % zero["pairs_touched"])
            for record in data["candidates"][:-1]:
                listed = record["pairs"]
                self.assertEqual(record["pairs_touched"], len(listed),
                                 "frame %d candidate %d touched %d pair(s) and listed %d: the sums below would not "
                                 "add up" % (frame, record["index"], record["pairs_touched"], len(listed)))
                hits = sum(pair["hits"] for pair in listed)
                deepest = sum(pair["deepest_cm"] for pair in listed)
                was_hits = sum(before[(pair["a"], pair["b"])]["hits"] for pair in listed if (pair["a"], pair["b"]) in before)
                was_deepest = sum(before[(pair["a"], pair["b"])]["deepest_cm"] for pair in listed
                                  if (pair["a"], pair["b"]) in before)
                self.assertEqual(record["touched_hits"], hits,
                                 "frame %d candidate %d: touched_hits is not the sum of its own pairs"
                                 % (frame, record["index"]))
                self.assertLessEqual(abs(record["touched_deepest_cm"] - deepest), DEPTH_TOLERANCE_CM,
                                     "frame %d candidate %d: touched_deepest_cm is not the sum of its own pairs"
                                     % (frame, record["index"]))
                self.assertEqual(record["delta_hits"], hits - was_hits,
                                 "frame %d candidate %d: the difference is not this frame's reading of the same "
                                 "pairs" % (frame, record["index"]))
                self.assertLessEqual(abs(record["delta_depth"] - (deepest - was_deepest)), DEPTH_TOLERANCE_CM,
                                     "frame %d candidate %d: the two depths do not subtract" % (frame, record["index"]))

    def test_adding_this_frames_pair_sum_to_a_difference_keeps_the_order(self):
        frame = FRAMES[0]
        data = a_reading("frame%d" % frame)
        before = the_frame_records(data)
        #   零转角那次调用里这一帧自己的分对命中之和：每个候选加的都是同一个数。
        frame_sum = sum(pair["hits"] for pair in before.values())
        rows = [(record["delta_hits"], frame_sum + record["delta_hits"]) for record in data["candidates"][:-1]]
        self.assertGreaterEqual(len(rows), 5, "fewer than five candidates answered")
        self.assertGreater(len(set(row[0] for row in rows)), 1, "every candidate answered the same difference")
        totals = [total for _delta, total in sorted(rows)]
        self.assertEqual(sorted(totals), totals,
                         "adding this frame's pair sum to each difference reordered the candidates: %r" % (rows,))
        #   反证：把每个候选自己那批对的和加回去就会换个次序——所以可加性靠的是同一个基线，不是「同一批对」。
        own = [record["touched_hits"] for record in data["candidates"][:-1]]
        self.assertNotEqual(sorted(own), own,
                            "the candidates' own sums happen to be in the same order, so this criterion would pass for "
                            "the wrong reason: %r" % (own,))

    def test_a_candidate_that_moves_no_pair_answers_no_pair_and_asks_no_frame(self):
        for frame in FRAMES:
            data = a_reading("quiet%d" % frame)
            self.assertEqual(1, len(data["candidates"]))
            record = data["candidates"][0]
            self.assertEqual(0, record["pairs_touched"],
                             "a bone whose turn brings nothing within the reach touched %d pair(s)"
                             % record["pairs_touched"])
            self.assertEqual(0, record["touched_hits"])
            self.assertEqual(0.0, record["touched_deepest_cm"])
            self.assertEqual(0, record["delta_hits"])
            self.assertEqual(0.0, record["delta_depth"])
            self.assertEqual([], record["pairs"])
            for key in ("frame_hits", "frame_deepest_cm", "frame_pairs"):
                self.assertNotIn(key, record, "a call that asked for no frame reading answered %s" % key)

    def test_an_empty_list_of_candidates_answers_no_record(self):
        self.assertEqual([], a_reading("no_candidates")["candidates"])

    def test_two_candidates_far_apart_answer_two_disjoint_lists_of_pairs(self):
        self.assertTrue(the_generated())
        data = a_reading("far_apart")
        bones = the_run()["far_apart_bones"]
        self.assertEqual(6, len(bones))
        first, second = data["candidates"]
        first_pairs = {(pair["a"], pair["b"]) for pair in first["pairs"]}
        second_pairs = {(pair["a"], pair["b"]) for pair in second["pairs"]}
        self.assertEqual({(bones[1], bones[0])}, first_pairs,
                         "the first candidate answered %r, though its turn can only cross the face under it"
                         % (first_pairs,))
        self.assertEqual({(bones[4], bones[3])}, second_pairs,
                         "the second candidate answered %r, though its turn can only cross the face under it"
                         % (second_pairs,))
        self.assertEqual(set(), first_pairs & second_pairs,
                         "two candidates turning bones 100 units apart answered a pair in common: %r"
                         % (first_pairs & second_pairs,))
        self.assertEqual(first["pairs_touched"], len(first["pairs"]))
        self.assertEqual(second["pairs_touched"], len(second["pairs"]))
        for record, quiet in ((first, bones[2]), (second, bones[5])):
            named = {pair["a"] for pair in record["pairs"]} | {pair["b"] for pair in record["pairs"]}
            self.assertNotIn(quiet, named,
                             "the quiet surface 2.4 cm beside the turned patch was named though no point of it stands "
                             "inside anything: the pairs a candidate answers are the ones its geometry touched, not "
                             "the ones its bone moved near")


if __name__ == "__main__":
    unittest.main()
