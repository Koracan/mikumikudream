#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""候选只答它这次碰到的对：差量对的是这一帧在同一批对上的读数，帧自己的读数要单独要。

判据全部走同一条接缝——`mmdm.exe python` 里的一次 invoke_operator。

一、差量的 before 侧真是这一帧的读数——判在样机 two-crossings-far-apart 上：这个样机一帧只读出两条骨对，两条都
   落在 k 之内，于是「这一帧在某一对上的读数」在答案里真的拿得到（不在帧那一串里的对，就是这一帧在它上面读作
   零，因为那一串没被 k 截过）。逐候选把 `pairs[]` 里每一对的两侧读数相加，hits 与 deepest 两格都得等于那条记录
   的 `delta_hits` / `delta_depth`，而它的 `touched_{hits,deepest}` 就是同一批对的绝对和。每一行自己带的差量让
   同一件事在真工程的候选上也断言得出来：不截断时，一条记录的 `delta_hits` 就是它自己那几行的和，不必先拿到这一
   帧的分对读数。

二、sum 型目标可比——同样判在这份样机上，因为这一条的内容就是 `分对和(候选) = 分对和(帧) + 差量`：帧
   那一串完整时，两侧都拼得回来；在真工程上它退成「给每个候选加同一个常数」，那是算术，不是读数。样机上四个候选
   的差量分别是 0 / 0 / 0（+4 与 −4 相互抵掉）/ +2，按差量排与按「帧的分对和加差量」排同一序。

三、动不了任何对的候选（转一根没有几何的骨）答 `pairs_touched` 0、两个差量 0、`pairs[]` 空，而且答案里没有
   `frame_*`：这一形状不付帧自己的那一趟走。空列表仍然什么都不答。

四、k 截断每一条骨对列表，帧那一份也不例外；而帧自己的两个标量是聚合、不是列表，一个都不动：真工程上同一帧
   k=16 与 k=0 各问一次，`frame_hits` 与 `frame_deepest_cm` 逐格相同，帧那一串的记录数分别是 16 与 0，候选的
   记录数是 `min(pairs_touched, k)`。

样机由 generate_fixtures 从本用例自己写下的 .spec 造到 .tmp，仓库里那份 assets/fixtures 一个字节都不碰。两簇各自
三根骨（面、扎进面里的小片、离小片 2.4 厘米但一片都不相交的安静小片），两簇相距 100 单位：两个候选各转一簇的那
枚小片，于是两条 `pairs[]` 不相交；而每簇那枚安静小片既不进任何 `pairs[]`——碰到与否是三角形三个角的权重与探距
说的，不是「这根骨动了，所以它旁边的对都算碰到」说的。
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
#: 这一份模型上转过 8 度仍然只碰到不超过 k 条对的那五根骨：k 没截到它们的名单，名单就是它们碰到的全部对。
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
import math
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


def quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return [aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz]


def the_rotation_at(name, frame):
    #   这一帧的键带的那份旋转：没有这一帧的键时，采样值就是单位旋转。
    held = (call("motion_key", name=name, frame=frame).get("data") or {})
    return held["rotation"] if held.get("found") else [0.0, 0.0, 0.0, 1.0]


def a_turn(name, degrees, frame):
    #   候选给的是那根骨的键会带的那份旋转：现在读到的那个数，乘上绕 x 轴转这么多度。
    half = degrees * DEGREE / 2.0
    return {name: quat_mul([math.sin(half), 0.0, 0.0, math.cos(half)], the_rotation_at(name, frame))}


out = {}
out["generated"] = call("generate_fixtures", **{"spec-dir": SPECS, "output-dir": GENERATED})
call("new_project")
call("add_model", path=MODEL)
call("switch_physics", on=True)
call("open_motion", path=MOTION)
call("set_preview", name="export")
for frame in PLAN["frames"]:
    call("set_frame", frame=frame)
    groups = [a_turn(name, 8.0, frame) for name in PLAN["turned"]] + [{}]
    out["frame%d" % frame] = call("crossings", frame=frame, reach_cm=REACH_CM, min_depth_cm=0, k=K, candidates=groups)
    out["quiet%d" % frame] = call("crossings", frame=frame, reach_cm=REACH_CM, min_depth_cm=0, k=K,
                                  candidates=[a_turn(PLAN["quiet"], 8.0, frame)])
    out["cut16_%d" % frame] = call("crossings", frame=frame, reach_cm=REACH_CM, min_depth_cm=0, k=K, candidates=[{}])
    out["cut0_%d" % frame] = call("crossings", frame=frame, reach_cm=REACH_CM, min_depth_cm=0, k=0, candidates=[{}])
out["no_candidates"] = call("crossings", frame=PLAN["frames"][0], reach_cm=REACH_CM, min_depth_cm=0)
call("new_project")
call("add_model", path=GENERATED + "/two-crossings-far-apart.pmx")
call("open_motion", path=GENERATED + "/two-crossings-far-apart.vmd")
call("set_frame", frame=0)
call("dump_bones", output=BONES, format="json")
bones = [json.loads(line)["bone"] for line in open(BONES, encoding="utf-8") if line.strip()]
out["far_apart_bones"] = bones
#   一个样机一帧只读得出两条对，于是 k=16 那一串就是这一帧的全部：某对不在里面就是这一帧在它上面读作零。
out["far_apart"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, k=K,
                        candidates=[a_turn(bones[1], 3.0, 0), a_turn(bones[4], 3.0, 0),
                                    a_turn(bones[1], 180.0, 0), a_turn(bones[2], 90.0, 0), {}])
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

    def test_the_difference_of_a_candidate_is_this_frames_reading_of_the_same_pairs_on_a_fixture(self):
        data = a_reading("far_apart")
        records = data["candidates"]
        zero = records[-1]
        before = {(pair["a"], pair["b"]): pair for pair in zero["frame_pairs"]}
        self.assertLess(len(before), K, "the frame read %d pair(s): the cut may have taken some, so a pair missing "
                                        "from its list may still read something" % len(before))
        for record in records[:-1]:
            listed = record["pairs"]
            self.assertEqual(record["pairs_touched"], len(listed),
                             "candidate %d touched %d pair(s) and listed %d" % (record["index"],
                                                                                 record["pairs_touched"], len(listed)))
            hits = sum(pair["hits"] for pair in listed)
            deepest = sum(pair["deepest_cm"] for pair in listed)
            was_hits = sum(before[(pair["a"], pair["b"])]["hits"] for pair in listed
                           if (pair["a"], pair["b"]) in before)
            was_deepest = sum(before[(pair["a"], pair["b"])]["deepest_cm"] for pair in listed
                              if (pair["a"], pair["b"]) in before)
            self.assertEqual(record["touched_hits"], hits,
                             "candidate %d: touched_hits is not the sum of its own pairs" % record["index"])
            self.assertLessEqual(abs(record["touched_deepest_cm"] - deepest), DEPTH_TOLERANCE_CM,
                                 "candidate %d: touched_deepest_cm is not the sum of its own pairs" % record["index"])
            self.assertEqual(record["delta_hits"], hits - was_hits,
                             "candidate %d: the difference is not this frame's reading of the same pairs"
                             % record["index"])
            self.assertLessEqual(abs(record["delta_depth"] - (deepest - was_deepest)), DEPTH_TOLERANCE_CM,
                                 "candidate %d: the two depths do not subtract" % record["index"])

    def test_a_candidates_difference_is_the_sum_of_its_own_rows(self):
        #   真工程上帧那一串被 k 截过，于是「这一帧在同一对上的读数」拿不到；每一行自己带的差量让同一件事在候选自己那几
        #   行上成立，不必先要一份基线。
        for frame in FRAMES:
            for record in a_reading("frame%d" % frame)["candidates"][:-1]:
                if len(record["pairs"]) != record["pairs_touched"]:
                    continue
                self.assertEqual(record["delta_hits"], sum(pair["delta_hits"] for pair in record["pairs"]),
                                 "frame %d candidate %d: the difference is not the sum of its own rows"
                                 % (frame, record["index"]))
                self.assertLessEqual(
                    abs(record["delta_depth"] - sum(pair["delta_deepest_cm"] for pair in record["pairs"])),
                    DEPTH_TOLERANCE_CM,
                    "frame %d candidate %d: the depth difference is not the sum of its own rows"
                    % (frame, record["index"]))

    def test_adding_this_frames_pair_sum_to_a_difference_reproduces_the_total_on_a_fixture(self):
        data = a_reading("far_apart")
        records = data["candidates"]
        zero = records[-1]
        frame = {(pair["a"], pair["b"]): pair for pair in zero["frame_pairs"]}
        self.assertLess(len(frame), K, "the frame's own list was cut, so its pair sum is not the frame's")
        frame_sum = sum(pair["hits"] for pair in frame.values())
        totals = []
        for record in records[:-1]:
            listed = {(pair["a"], pair["b"]): pair for pair in record["pairs"]}
            #   一只候选在每一对上的绝对读数：它答了的按它答的，它没碰到的按这一帧自己的读数，两边都没有的就是零。
            whole = sum((listed.get(key) or frame.get(key) or {"hits": 0})["hits"]
                        for key in set(listed) | set(frame))
            together = frame_sum + record["delta_hits"]
            self.assertEqual(whole, together,
                             "candidate %d: this frame's %d hit(s) plus its difference %d is not the %d hit(s) it "
                             "reads over the whole frame" % (record["index"], frame_sum, record["delta_hits"], whole))
            totals.append((record["delta_hits"], together))
        self.assertGreaterEqual(len(set(row[0] for row in totals)), 2,
                                "every candidate answered the same difference, so the order below says nothing: %r"
                                % (totals,))
        ordered = [total for _delta, total in sorted(totals)]
        self.assertEqual(sorted(ordered), ordered,
                         "adding this frame's pair sum to each difference reordered the candidates: %r" % (totals,))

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

    def test_k_cuts_every_pair_list_and_leaves_the_frames_two_sums_alone(self):
        for frame in FRAMES:
            wide = a_reading("cut16_%d" % frame)["candidates"][0]
            nothing = a_reading("cut0_%d" % frame)["candidates"][0]
            self.assertEqual(K, len(wide["frame_pairs"]),
                             "k=16 named %d pair(s) at frame %d, though the frame reads far more than 16"
                             % (len(wide["frame_pairs"]), frame))
            self.assertEqual([], nothing["frame_pairs"], "k=0 named a pair at frame %d" % frame)
            self.assertEqual(wide["frame_hits"], nothing["frame_hits"],
                             "k moved the frame's hit count at frame %d" % frame)
            self.assertLessEqual(abs(wide["frame_deepest_cm"] - nothing["frame_deepest_cm"]), DEPTH_TOLERANCE_CM,
                                 "k moved the frame's deepest reading at frame %d" % frame)
        for frame in FRAMES:
            for record in a_reading("frame%d" % frame)["candidates"][:-1]:
                self.assertEqual(min(record["pairs_touched"], K), len(record["pairs"]),
                                 "frame %d candidate %d: the list is %d record(s) for %d touched pair(s) at k=%d"
                                 % (frame, record["index"], len(record["pairs"]), record["pairs_touched"], K))

    def test_two_candidates_far_apart_answer_two_disjoint_lists_of_pairs(self):
        self.assertTrue(the_generated())
        data = a_reading("far_apart")
        bones = the_run()["far_apart_bones"]
        self.assertEqual(6, len(bones))
        first, second = data["candidates"][0], data["candidates"][1]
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
        for record, quiet in ((first, bones[2]), (second, bones[5])):
            named = {pair["a"] for pair in record["pairs"]} | {pair["b"] for pair in record["pairs"]}
            self.assertNotIn(quiet, named,
                             "the quiet surface 2.4 cm beside the turned patch was named though no point of it stands "
                             "inside anything: the pairs a candidate answers are the ones its geometry touched, not "
                             "the ones its bone moved near")


if __name__ == "__main__":
    unittest.main()
