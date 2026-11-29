#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""穿插是两个骨子树之间、有界的表面相交：一次调用问一帧的一组候选转角，每个候选回一条记录。

判据全部走同一条接缝——`mmdm.exe python` 里的一次 invoke_operator。样机 leg-through-skirt 上腿面在帧 0 位于
裙面背后 0.25 单位（2 厘米）、帧 12 在背后 1.0 单位（8 厘米），两片四边形的法线与绕向都同向，于是「腿→裙命中、
裙→腿不命中」与「比探距更深的读作零」这两件事在同一份样机上读得到。另外判：--api-json 的声明与一次真调用的
键集合相同、零转角的那一组就是同一帧的零点、五处具名拒绝（骨名、零长轴、帧、三处上限）、以及这一层不写会话
（编辑数据摘要不变、不是撤销的一步、世界不再走一步）。

第二份样机 structure-groups 上四根骨各带一片面：于是一个顶点可以同时落在两根骨的面里（候选的命中数小于分对命中数
之和）、一对骨的两个方向同时出现在答案里、转角之后按最深降序排与 k 只留最深那一条也都在那里读到。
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

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t173-the-crossing-is-bounded-between-two-bones")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "leg-through-skirt.pmx")
MOTION = os.path.join(FIXTURES, "leg-through-skirt.vmd")
#: 第二份样机：四根骨各带一片面，于是同一个顶点可以同时落在两根骨的面里，而一对骨的两个方向也都在同一份答案里。
SHARED = os.path.join(FIXTURES, "structure-groups.pmx")
SHARED_MOTION = os.path.join(FIXTURES, "structure-groups.vmd")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
#: 腿面与裙面各自的主权重骨名：样机用的是 MMD 标准骨架的名字，两片四边形各归一根骨。
LEG = "左足"
SKIRT = "スカート"
#: 帧 0 的腿面在裙面背后 0.25 个单位，一单位 8 厘米，所以最深读作 2.0。
NEAR_CM = 2.0
#: 帧 12 的腿被键到裙面背后 1.0 个单位，所以探距 4 厘米下读不到、探距 10 厘米下最深读作 8.0。
FAR_CM = 8.0


SCRIPT = """
import json
import sys

import mmdm

MODEL, MOTION, BONES_OUT, OUT, SHARED, SHARED_MOTION = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6]


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": answer["ok"], "data": answer.get("data"), "error": answer.get("error", "")}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc), "exit_code": getattr(exc, "exit_code", None)}


out = {}
call("new_project")
call("add_model", path=MODEL)
call("select_row", row="model:0")
call("open_motion", path=MOTION)
call("set_frame", frame=0)
out["state"] = call("state")
out["bones"] = call("dump_bones", output=BONES_OUT, format="json")
out["digest_before"] = call("digest", scope="edit_data")
out["checkpoint_before"] = call("push_checkpoint", label="before")
out["zero_point"] = call("crossings", frame=0, reach_cm=4, k=8, candidates=[[]])
out["world_after_first"] = call("world_diagnostics")
out["zero_angle"] = call("crossings", frame=0, reach_cm=4, k=8, candidates=[[["__LEG__", 0, 1, 0, 0.0]]])
out["same_frame_again"] = call("crossings", frame=0, reach_cm=4, k=8, candidates=[[]])
out["world_after_second"] = call("world_diagnostics")
out["k_zero"] = call("crossings", frame=0, reach_cm=4, k=0, candidates=[[]])
out["no_candidates"] = call("crossings", frame=0, reach_cm=4)
out["two_groups"] = call("crossings", frame=0, reach_cm=4, k=8,
                         candidates=[[], [["__LEG__", 1, 0, 0, 0.2]]])
# 转 0.2 弧度把腿面转出了 4 厘米的探距，所以「几条转角一起生效」这三格在 40 厘米上读。
out["leg_turned"] = call("crossings", frame=0, reach_cm=40, k=8, candidates=[[["__LEG__", 1, 0, 0, 0.2]]])
out["skirt_turned"] = call("crossings", frame=0, reach_cm=40, k=8, candidates=[[["__SKIRT__", 1, 0, 0, 0.2]]])
out["both_turned"] = call("crossings", frame=0, reach_cm=40, k=8,
                          candidates=[[["__LEG__", 1, 0, 0, 0.2], ["__SKIRT__", 1, 0, 0, 0.2]]])
out["leg_turned_twice"] = call("crossings", frame=0, reach_cm=40, k=8,
                               candidates=[[["__LEG__", 1, 0, 0, 0.1], ["__LEG__", 1, 0, 0, 0.1]]])
out["leg_turned_once"] = call("crossings", frame=0, reach_cm=40, k=8, candidates=[[["__LEG__", 1, 0, 0, 0.1]]])
out["frame12_narrow"] = call("crossings", frame=12, reach_cm=4, k=8, candidates=[[]])
out["frame12_wide"] = call("crossings", frame=12, reach_cm=10, k=8, candidates=[[]])
out["world_after_frame12"] = call("world_diagnostics")
out["cursor_set"] = call("set_frame", frame=12)
out["cursor_frame"] = call("crossings", reach_cm=10, k=1, candidates=[[]])
out["digest_after"] = call("digest", scope="edit_data")
out["checkpoint_after"] = call("push_checkpoint", label="after")
out["frame_below"] = call("crossings", frame=-1, reach_cm=4)
out["frame_above"] = call("crossings", frame=25, reach_cm=4)
out["unknown_bone"] = call("crossings", frame=0, reach_cm=4, candidates=[[["no.such.bone", 0, 1, 0, 0.5]]])
out["zero_axis"] = call("crossings", frame=0, reach_cm=4, candidates=[[["__LEG__", 0, 0, 0, 0.5]]])
out["groups_over"] = call("crossings", frame=0, reach_cm=4, candidates=[[]] * 33)
out["groups_at_most"] = call("crossings", frame=0, reach_cm=4, k=1, candidates=[[]] * 32)
out["turns_over"] = call("crossings", frame=0, reach_cm=4, candidates=[[["__LEG__", 0, 1, 0, 0.1]] * 4] * 25)
out["turns_at_most"] = call("crossings", frame=0, reach_cm=4, k=1, candidates=[[["__LEG__", 0, 1, 0, 0.0]] * 96])
out["pairs_over"] = call("crossings", frame=0, reach_cm=4, k=17)
out["reach_zero"] = call("crossings", frame=0, reach_cm=0)
out["preview_set"] = call("set_preview", name="real-time")
out["real_time"] = call("crossings", frame=0, reach_cm=4)
call("set_preview", name="export")
call("new_project")
call("add_model", path=SHARED)
call("select_row", row="model:0")
call("open_motion", path=SHARED_MOTION)
out["many_pairs"] = call("crossings", frame=0, reach_cm=8, k=16, candidates=[[]])
out["many_pairs_k1"] = call("crossings", frame=0, reach_cm=8, k=1, candidates=[[]])
out["turned_pairs"] = call("crossings", frame=0, reach_cm=8, k=16, candidates=[[["上半身", 1, 0, 0, 0.05]]])
out["turned_pairs_k1"] = call("crossings", frame=0, reach_cm=8, k=1, candidates=[[["上半身", 1, 0, 0, 0.05]]])
with open(OUT, "w", encoding="utf-8") as handle:
    json.dump(out, handle, ensure_ascii=False, indent=1)
"""


def script_text():
    return SCRIPT.replace("__LEG__", LEG).replace("__SKIRT__", SKIRT)


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def run_the_script():
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the-crossings-of-one-frame.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script_text())
    out = os.path.join(TMP, "the-crossings.json")
    bones = os.path.join(TMP, "the-bones.jsonl")
    done = subprocess.run([MMDM, "python", path, "--", MODEL, MOTION, bones, out, SHARED, SHARED_MOTION],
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
    return held.get("data") or {}


def a_refusal(name):
    held = the_run()[name]
    if held.get("ok") is not False:
        raise AssertionError("%s was not refused: %r" % (name, held.get("data")))
    return str(held.get("error") or held.get("text") or "")


def the_candidate(data, index=0):
    candidates = data.get("candidates") or []
    if len(candidates) <= index:
        raise AssertionError("the answer carries %d candidate record(s), not %d: %r"
                             % (len(candidates), index + 1, data))
    return candidates[index]


def the_pairs(data, index=0):
    return the_candidate(data, index).get("pairs") or []


def flattened(value, prefix=""):
    """一次答案的键按路径摊平：一个列表只读它第一格，与 --api-json 的声明同一种路径拼法。"""
    if isinstance(value, dict):
        out = set()
        for key, held in value.items():
            path = key if not prefix else prefix + "." + key
            if isinstance(held, (dict, list)):
                out.add(path)
                out |= flattened(held, path)
            else:
                out.add(path)
        return out
    if isinstance(value, list):
        if not value:
            return {prefix + "[]"}
        return flattened(value[0], prefix + "[]")
    return {prefix}


def declared_paths(fields, prefix=""):
    out = set()
    for field in fields:
        path = field["name"] if not prefix else prefix + "." + field["name"]
        out.add(path)
        if field.get("fields"):
            out |= declared_paths(field["fields"], path + "[]")
    return out


def api_json():
    if "api" in _RUN:
        return _RUN["api"]
    done = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("--api-json did not run (rc=%d): %s" % (done.returncode, fold(done.stderr)))
    _RUN["api"] = json.loads(done.stdout)
    return _RUN["api"]


def the_declaration():
    for op in api_json()["operators"]:
        if op["name"] == "crossings":
            return op
    raise AssertionError("--api-json carries no operator named crossings")


def the_bone_names():
    path = the_run()["bones"]["data"]["path"]
    names = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                names.append(json.loads(line)["bone"])
    if not names:
        raise AssertionError("the bone dump named no bone at all: " + path)
    return names


class TheCrossingIsBoundedBetweenTwoBonesTest(unittest.TestCase):

    def test_api_json_carries_the_crossing_and_its_version(self):
        self.assertEqual("mmdm.api/49", api_json()["schema"])
        declaration = the_declaration()
        self.assertTrue(declaration["visible"])
        self.assertEqual([], declaration["writes"])
        wanted = {"frame": ("integer", False), "candidates": ("turn groups", False),
                  "reach_cm": ("number", True), "k": ("integer", False)}
        got = {param["name"]: (param["type"], param["required"]) for param in declaration["params"]}
        self.assertEqual(wanted, got)

    def test_the_declaration_and_a_call_answer_the_same_keys(self):
        declared = declared_paths(the_declaration()["data"]["fields"])
        answered = flattened(a_reading("zero_point"))
        self.assertEqual(sorted(declared), sorted(answered))

    def test_the_leg_is_behind_the_skirt_at_the_rest_frame(self):
        data = a_reading("zero_point")
        self.assertEqual(0, data["frame"])
        self.assertEqual(a_reading("state")["model_identity"], data["model"])
        self.assertEqual("export", data["preview"])
        self.assertEqual(4.0, data["reach_cm"])
        candidate = the_candidate(data)
        self.assertEqual(0, candidate["index"])
        self.assertEqual(4, candidate["hits"])
        self.assertEqual(NEAR_CM, candidate["deepest_cm"])
        self.assertEqual([{"a": LEG, "b": SKIRT, "hits": 4, "deepest_cm": NEAR_CM, "mean_cm": NEAR_CM}],
                         the_pairs(data))

    def test_the_skirt_is_not_behind_the_leg(self):
        for name in ("zero_point", "frame12_wide"):
            self.assertEqual([LEG], [pair["a"] for pair in the_pairs(a_reading(name))],
                             "%s answered a pair that starts at the skirt" % name)

    def test_a_crossing_deeper_than_the_reach_reads_as_nothing(self):
        narrow = a_reading("frame12_narrow")
        self.assertEqual(12, narrow["frame"])
        self.assertEqual(0, the_candidate(narrow)["hits"])
        self.assertEqual(0.0, the_candidate(narrow)["deepest_cm"])
        self.assertEqual([], the_pairs(narrow))
        wide = a_reading("frame12_wide")
        self.assertEqual(4, the_candidate(wide)["hits"])
        self.assertEqual(FAR_CM, the_candidate(wide)["deepest_cm"])
        self.assertEqual([{"a": LEG, "b": SKIRT, "hits": 4, "deepest_cm": FAR_CM, "mean_cm": FAR_CM}],
                         the_pairs(wide))

    def test_a_call_that_names_no_frame_answers_the_one_the_session_stands_on(self):
        self.assertTrue(a_reading("cursor_set")["frame"] == 12)
        data = a_reading("cursor_frame")
        self.assertEqual(12, data["frame"])
        self.assertEqual(FAR_CM, the_candidate(data)["deepest_cm"])

    def test_a_group_of_no_turns_is_the_zero_point_of_that_frame(self):
        zero = a_reading("zero_point")
        self.assertEqual(zero["candidates"], a_reading("zero_angle")["candidates"])
        self.assertEqual(zero["candidates"], a_reading("same_frame_again")["candidates"])

    def test_a_candidate_that_crosses_nothing_still_answers_its_record(self):
        data = a_reading("two_groups")
        self.assertEqual([0, 1], [record["index"] for record in data["candidates"]])
        self.assertEqual(4, data["candidates"][0]["hits"])
        self.assertEqual(0, data["candidates"][1]["hits"])
        self.assertEqual([], data["candidates"][1]["pairs"])

    def test_the_turns_of_one_candidate_all_apply_together(self):
        leg = the_candidate(a_reading("leg_turned"))["deepest_cm"]
        skirt = the_candidate(a_reading("skirt_turned"))["deepest_cm"]
        both = the_candidate(a_reading("both_turned"))["deepest_cm"]
        self.assertNotEqual(leg, skirt)
        self.assertNotEqual(both, leg, "the second turn of the group did not reach the pose")
        self.assertNotEqual(both, skirt, "the first turn of the group did not reach the pose")
        twice = the_candidate(a_reading("leg_turned_twice"))["deepest_cm"]
        once = the_candidate(a_reading("leg_turned_once"))["deepest_cm"]
        self.assertLess(abs(twice - leg), 1.0e-3,
                        "two turns of half the angle read %r, one turn of the angle reads %r" % (twice, leg))
        self.assertGreater(abs(twice - once), 1.0,
                           "two turns of half the angle read as one of them, not as the sum")

    def test_a_vertex_inside_two_bones_is_counted_once(self):
        data = a_reading("many_pairs")
        pairs = the_pairs(data)
        self.assertEqual(12, len(pairs))
        self.assertEqual(19, the_candidate(data)["hits"])
        self.assertEqual(39, sum(pair["hits"] for pair in pairs))

    def test_no_pair_starts_and_ends_on_one_bone(self):
        for pair in the_pairs(a_reading("many_pairs")):
            self.assertNotEqual(pair["a"], pair["b"])

    def test_a_pair_is_directional(self):
        named = {(pair["a"], pair["b"]) for pair in the_pairs(a_reading("many_pairs"))}
        self.assertTrue(any((b, a) in named for (a, b) in named),
                        "no two sides of the answer were the two directions of one pair: %r" % sorted(named))

    def test_the_pairs_are_deepest_first_and_k_names_the_head_of_that_order(self):
        whole = a_reading("turned_pairs")
        depths = [pair["deepest_cm"] for pair in the_pairs(whole)]
        self.assertGreater(len(depths), 1)
        self.assertEqual(sorted(depths, reverse=True), depths)
        self.assertGreater(depths[0], depths[1])
        cut = a_reading("turned_pairs_k1")
        self.assertEqual([the_pairs(whole)[0]], the_pairs(cut))
        unturned = a_reading("many_pairs_k1")
        self.assertEqual(19, the_candidate(unturned)["hits"])
        self.assertEqual(the_candidate(a_reading("many_pairs"))["deepest_cm"],
                         the_candidate(unturned)["deepest_cm"])
        self.assertEqual(1, len(the_pairs(unturned)))

    def test_k_zero_keeps_the_aggregates_and_names_no_pair(self):
        data = a_reading("k_zero")
        self.assertEqual(0, data["k"])
        self.assertEqual(4, the_candidate(data)["hits"])
        self.assertEqual(NEAR_CM, the_candidate(data)["deepest_cm"])
        self.assertEqual([], the_pairs(data))
        self.assertEqual([], a_reading("no_candidates")["candidates"])

    def test_a_frame_outside_the_table_is_refused_by_name(self):
        state = a_reading("state")
        cover = (state["start_frame"], state["max_key_frame"])
        for name, frame in (("frame_below", cover[0] - 1), ("frame_above", cover[1] + 1)):
            text = a_refusal(name)
            self.assertIn("the frame this call names (%d)" % frame, text)
            self.assertIn("(%d to %d)" % cover, text)
            self.assertIn("nothing was done", text)

    def test_a_bone_this_model_does_not_carry_is_refused_with_the_bones_it_does(self):
        text = a_refusal("unknown_bone")
        self.assertIn("no.such.bone", text)
        for name in the_bone_names():
            self.assertIn(name, text)

    def test_an_axis_of_no_length_is_refused(self):
        text = a_refusal("zero_axis")
        self.assertIn(LEG, text)
        self.assertIn("axis of no length", text)

    def test_the_three_caps_are_refused_rather_than_cut_short(self):
        self.assertIn("at most 32 groups (got 33)", a_refusal("groups_over"))
        self.assertIn("at most 96 turns over all its groups (got 100)", a_refusal("turns_over"))
        self.assertIn("at most 16 bone-pair records per candidate (got 17)", a_refusal("pairs_over"))
        self.assertEqual(32, len(a_reading("groups_at_most")["candidates"]))
        self.assertEqual(4, the_candidate(a_reading("turns_at_most"))["hits"])

    def test_a_reach_that_is_no_distance_is_refused(self):
        self.assertIn("reach_cm", a_refusal("reach_zero"))

    def test_the_crossing_answers_the_export_preview_only(self):
        a_reading("preview_set")
        text = a_refusal("real_time")
        self.assertIn("'real-time'", text)
        self.assertIn("set_preview('export')", text)

    def test_the_call_writes_nothing_of_the_session(self):
        self.assertEqual(a_reading("digest_before"), a_reading("digest_after"))
        self.assertTrue(a_reading("checkpoint_before")["checkpoint"])
        after = a_reading("checkpoint_after")
        self.assertTrue(after["no_op"])
        self.assertEqual(a_reading("checkpoint_before")["undo_depth"], after["undo_depth"])
        first = a_reading("world_after_first")
        for name in ("world_after_second", "world_after_frame12"):
            later = a_reading(name)
            self.assertEqual(first["moves"], later["moves"], "%s stepped the world" % name)
            self.assertEqual(first["steps"], later["steps"], "%s stepped the world" % name)


if __name__ == "__main__":
    unittest.main()
