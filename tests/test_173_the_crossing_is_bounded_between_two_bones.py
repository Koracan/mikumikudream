#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""穿插是两个骨子树之间、有界的表面相交：一次调用问一帧的一组候选转角，每个候选回一条记录。

判据全部走同一条接缝——`mmdm.exe python` 里的一次 invoke_operator。样机 leg-through-skirt 上腿面在帧 0 位于
裙面背后 0.25 单位（2 厘米）、帧 12 在背后 1.0 单位（8 厘米），两片四边形的法线与绕向都同向，于是「腿→裙命中、
裙→腿不命中」与「比探距更深的读作零」这两件事在同一份样机上读得到。另外判：--api-json 的声明与一次真调用的
键集合相同、读作这一帧自己那份读数的那一组就是同一帧的零点、五处具名拒绝（骨名、零长四元数、帧、三处上限）、
以及这一层不写会话
（编辑数据摘要不变、不是撤销的一步、世界不再走一步）。带的下限另判：同一帧上把下限抬到 2.5 厘米，那 2 厘米的
接触就不在读数里了，而下限 1 厘米时与下限 0 读到的是同一组数；不点名下限、下限为负、以及下限不低于探距，都被
具名拒绝。
每个候选还答这份姿态自己的代价：零转角的那一组是 0 度、没有骨，转 0.2 弧度的那一组是 11.4591559 度、命名的正是
被转的那一根。

这一帧自己的读数只由零转角的那一组答，所以上面每一格都问 `[[]]` 这一个候选：它答 frame_hits、frame_deepest_cm
与 frame_pairs，转过弯的候选只答自己碰到的对。第二份样机 sandwich 由同一支用例写下的 .spec 造到 .tmp：一块
4×4 的地板面朝下、一块 4×4 的天花面朝上、中间一枚 0.2×0.2 的小片，于是四格读数都是手算的——小片的四个顶点同时
落在地板与天花的面里（frame_hits 12 格而分对命中之和是 16：去重只在这一形状里）、地板与天花各自落进对方的面里
（一对骨的两个方向都出现在答案里）、深度从深到浅是 5.0 / 5.0 / 4.0 / 1.0 厘米。
每一行还答两格方向：push_cm 是这些点各自的「往外走」按点求的平均（面那一侧自己的法向乘深度），at_cm 是这些点
自己的平均位置，都在厘米里；上面两份样机的这两格同样是手算的。点名部位对另判：只读两组之间的对、按组对求和、
回显每组解析到的骨点数面数，而只有一组的、名字不认识的、同一根骨落在两组里的都被具名拒绝。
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

import product_exe  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t173-the-crossing-is-bounded-between-two-bones")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "leg-through-skirt.pmx")
MOTION = os.path.join(FIXTURES, "leg-through-skirt.vmd")
SPECS = os.path.join(TMP, "specs")
GENERATED = os.path.join(TMP, "generated")
MMDM = product_exe.cli()
#: 腿面与裙面各自的主权重骨名。
LEG = "左足"
SKIRT = "スカート"
#: 物理写回的那根布骨：转它答得出「写下去留不住」的那一行。
CLOTH = "布"
#: 帧 0 的腿面在裙面背后 0.25 个单位，一单位 8 厘米，所以最深读作 2.0。
NEAR_CM = 2.0
#: 帧 12 的腿被键到裙面背后 1.0 个单位，所以探距 4 厘米下读不到、探距 10 厘米下最深读作 8.0。
FAR_CM = 8.0

#: 地板面朝下（它的里头是上方）、天花面朝上（里头是下方）、小片在两者之间：三根骨各带一片面。
SANDWICH = """fixture sandwich

pmx version=2.0 model_name="model.shared-corner-across-parts" model_name_en="sandwich"

bone name="bone.holder" name_en="floor" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.sharer" name_en="ceiling" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.skirt" name_en="pin" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)

material name="material.holder" name_en="floor" diffuse=(0.2,0.4,0.9,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6
material name="material.sharer" name_en="ceiling" diffuse=(0.9,0.4,0.2,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6
material name="material.skirt" name_en="pin" diffuse=(0.4,0.7,0.3,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6

quad bone="bone.holder" center=(0,0,0) right=(1,0,0) up=(0,1,0) half=(2,2) normal=(0,0,-1) winding=forward
quad bone="bone.sharer" center=(0,0,0.625) right=(1,0,0) up=(0,1,0) half=(2,2) normal=(0,0,1) winding=forward
quad bone="bone.skirt" center=(0,0,0.125) right=(1,0,0) up=(0,1,0) half=(0.1,0.1) normal=(0,0,-1) winding=forward

vmd version=2 model_name="model.shared-corner-across-parts" kind=model_motion measures=bone

bone_key bone_name="bone.holder" frame=0
bone_key bone_name="bone.skirt" frame=0
"""
#: sandwich 上地板、天花与小片三根骨的名字。
FLOOR = "受け骨"
CEILING = "共有骨"
PIN = "スカート"
#: 小片离地板 0.125 单位、离天花 0.5 单位，地板与天相隔 0.625 单位：三档都正好落在厘米的整数上。
PIN_TO_FLOOR_CM = 1.0
PIN_TO_CEILING_CM = 4.0
FLOOR_TO_CEILING_CM = 5.0

SCRIPT = """
import json
import math
import os
import sys

import mmdm

MODEL, MOTION, BONES_OUT, OUT, SPECS, GENERATED = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6]


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": answer["ok"], "data": answer.get("data"), "error": answer.get("error", "")}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc), "exit_code": getattr(exc, "exit_code", None)}


def a_turn(name, radians):
    #   一个候选：那根骨的键会带的那份旋转，绕 x 轴转这么多个弧度。
    half = radians / 2.0
    return {name: [math.sin(half), 0.0, 0.0, math.cos(half)]}


def together(*turns):
    held = {}
    for one in turns:
        held.update(one)
    return held


out = {}
out["generated"] = call("generate_fixtures", **{"spec-dir": SPECS, "output-dir": GENERATED})
call("new_project")
call("add_model", path=MODEL)
call("select_row", row="model:0")
call("open_motion", path=MOTION)
call("set_frame", frame=0)
out["state"] = call("state")
out["bones"] = call("dump_bones", output=BONES_OUT, format="json")
out["digest_before"] = call("digest", scope="edit_data")
out["checkpoint_before"] = call("push_checkpoint", label="before")
out["zero_point"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, k=8, candidates=[{}])
out["world_after_first"] = call("world_diagnostics")
out["zero_angle"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, k=8,
                         candidates=[{"__LEG__": [0.0, 0.0, 0.0, 1.0]}])
out["same_frame_again"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, k=8, candidates=[{}])
out["world_after_second"] = call("world_diagnostics")
out["k_zero"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, k=0, candidates=[a_turn("__LEG__", 0.2)])
#   不点名下限的调用在这一版里被拒：带子就是读数，尺子由调用方给。
out["no_floor"] = call("crossings", frame=0, reach_cm=4, candidates=[{}])
out["no_candidates"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0)
out["default_reach"] = call("crossings", frame=0, min_depth_cm=0, k=8, candidates=[{}])
out["explicit_two"] = call("crossings", frame=0, reach_cm=2, min_depth_cm=0, k=8, candidates=[{}])
out["two_groups"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, k=8,
                         candidates=[{}, a_turn("__LEG__", 0.2)])
#   部位对：只读这两组之间的对，答案按组对求和，回显每组解析到几根骨、几个点、几片面。
out["by_groups"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, k=8,
                        groups=[["__LEG__"], ["__SKIRT__"]], candidates=[{}])
#   一个空的组列表与不点名它、和整份模型的自己对自己读，是同一个读数。
out["groups_empty"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, k=8, groups=[], candidates=[{}])
out["group_one"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, groups=[["__LEG__"]])
out["group_unknown"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0,
                            groups=[["__LEG__"], ["no.such.bone"]])
out["group_twice"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0,
                          groups=[["__LEG__", "__SKIRT__"], ["__SKIRT__"]])
out["too_many_groups"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, groups=[["x"]] * 9)
out["too_many_names"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, groups=[["x"] * 129, ["y"]])
# 转 0.2 弧度把腿面转出了 4 厘米的探距，所以「几条转角一起生效」这三格在 40 厘米上读。
out["leg_turned"] = call("crossings", frame=0, reach_cm=40, min_depth_cm=0, k=8, candidates=[a_turn("__LEG__", 0.2)])
out["skirt_turned"] = call("crossings", frame=0, reach_cm=40, min_depth_cm=0, k=8, candidates=[a_turn("__SKIRT__", 0.2)])
out["both_turned"] = call("crossings", frame=0, reach_cm=40, min_depth_cm=0, k=8,
                          candidates=[together(a_turn("__LEG__", 0.2), a_turn("__SKIRT__", 0.2))])
out["leg_turned_once"] = call("crossings", frame=0, reach_cm=40, min_depth_cm=0, k=8,
                              candidates=[a_turn("__LEG__", 0.1)])
out["physics_turned"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, k=8,
                             candidates=[a_turn("__CLOTH__", 0.2)])
out["frame12_narrow"] = call("crossings", frame=12, reach_cm=4, min_depth_cm=0, k=8, candidates=[{}])
out["frame12_wide"] = call("crossings", frame=12, reach_cm=10, min_depth_cm=0, k=8, candidates=[{}])
out["floor_under"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=1.0, k=8, candidates=[{}])
out["floor_over"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=2.5, k=8, candidates=[{}])
out["floor_zero"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, k=8, candidates=[{}])
out["world_after_frame12"] = call("world_diagnostics")
out["cursor_set"] = call("set_frame", frame=12)
out["cursor_frame"] = call("crossings", reach_cm=10, min_depth_cm=0, k=1, candidates=[{}])
out["digest_after"] = call("digest", scope="edit_data")
out["checkpoint_after"] = call("push_checkpoint", label="after")
out["frame_below"] = call("crossings", frame=-1, reach_cm=4, min_depth_cm=0)
out["frame_above"] = call("crossings", frame=25, reach_cm=4, min_depth_cm=0)
out["unknown_bone"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0,
                           candidates=[{"no.such.bone": [0.0, 0.0, 0.0, 1.0]}])
out["zero_quaternion"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0,
                              candidates=[{"__LEG__": [0.0, 0.0, 0.0, 0.0]}])
out["groups_over"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, candidates=[{}] * 33)
out["groups_at_most"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, k=1, candidates=[{}] * 32)
out["pairs_over"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0, k=17)
out["reach_zero"] = call("crossings", frame=0, reach_cm=0, min_depth_cm=0)
out["floor_negative"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=-0.5)
out["floor_at_reach"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=4)
out["floor_past_reach"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=9)
out["preview_set"] = call("set_preview", name="real-time")
out["real_time"] = call("crossings", frame=0, reach_cm=4, min_depth_cm=0)
call("set_preview", name="export")
call("new_project")
call("add_model", path=os.path.join(GENERATED, "sandwich.pmx"))
call("select_row", row="model:0")
call("open_motion", path=os.path.join(GENERATED, "sandwich.vmd"))
out["sandwich"] = call("crossings", frame=0, reach_cm=8, min_depth_cm=0, k=16, candidates=[{}])
out["sandwich_turned"] = call("crossings", frame=0, reach_cm=8, min_depth_cm=0, k=16,
                              candidates=[a_turn("__PIN__", 0.05)])
out["sandwich_turned_k1"] = call("crossings", frame=0, reach_cm=8, min_depth_cm=0, k=1,
                                 candidates=[a_turn("__PIN__", 0.05)])
with open(OUT, "w", encoding="utf-8") as handle:
    json.dump(out, handle, ensure_ascii=False, indent=1)
"""


def script_text():
    return (SCRIPT.replace("__LEG__", LEG).replace("__SKIRT__", SKIRT).replace("__PIN__", PIN)
            .replace("__CLOTH__", CLOTH))


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def write_the_specs():
    os.makedirs(SPECS, exist_ok=True)
    #   上一趟留下的样机字节与服务这一支 .spec 写出的不同，生成器会拒绝覆盖它们：样机重新造。
    shutil.rmtree(GENERATED, ignore_errors=True)
    os.makedirs(GENERATED, exist_ok=True)
    with open(os.path.join(SPECS, "sandwich.spec"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SANDWICH)


def run_the_script():
    write_the_specs()
    path = os.path.join(TMP, "the-crossings-of-one-frame.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script_text())
    out = os.path.join(TMP, "the-crossings.json")
    bones = os.path.join(TMP, "the-bones.jsonl")
    done = subprocess.run([MMDM, "python", path, "--", MODEL, MOTION, bones, out, SPECS, GENERATED],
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


def the_generated():
    held = the_run()["generated"]
    if held.get("ok") is not True:
        raise AssertionError("the sandwich spec did not generate: %s" % fold(str(held.get("error"))))
    return held.get("data") or {}


def the_candidate(data, index=0):
    candidates = data.get("candidates") or []
    if len(candidates) <= index:
        raise AssertionError("the answer carries %d candidate record(s), not %d: %r"
                             % (len(candidates), index + 1, data))
    return candidates[index]


def the_pairs(data, index=0):
    return the_candidate(data, index).get("pairs") or []


def the_frame_pairs(data):
    return the_candidate(data).get("frame_pairs") or []


def the_frame_pair(data, a, b):
    for pair in the_frame_pairs(data):
        if (pair["a"], pair["b"]) == (a, b):
            return pair
    return None


def the_pair(candidate, a, b):
    for pair in candidate.get("pairs") or []:
        if (pair["a"], pair["b"]) == (a, b):
            return pair
    return None

def a_frame_row(a, b, hits, deepest_cm, push_cm, at_cm):
    """这一帧自己的一条骨对记录：它的变化相对自己为零，于是三格差量都是 0，两格方向是点侧那几点的平均。"""
    return {"a": a, "b": b, "hits": hits, "deepest_cm": deepest_cm, "mean_cm": deepest_cm,
            "delta_hits": 0, "delta_deepest_cm": 0.0, "delta_mean_cm": 0.0,
            "push_cm": push_cm, "at_cm": at_cm}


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
        #   一个空列表自己不带键：它的键只在那些真的写了记录的答案里出现。一列数没有逐格可声明的路径——声明里
        #   只说它是一列，与 look_at、rotation 同一种形状——所以数的那一列停在列表这一格。
        if not value:
            return set()
        if not isinstance(value[0], (dict, list)):
            return {prefix}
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
        self.assertEqual("mmdm.api/54", api_json()["schema"])
        declaration = the_declaration()
        self.assertTrue(declaration["visible"])
        self.assertEqual([], declaration["writes"])
        wanted = {"frame": ("integer", False), "candidates": ("poses", False),
                  "reach_cm": ("number", False), "groups": ("groups", False),
                  "min_depth_cm": ("number", True), "k": ("integer", False)}
        got = {param["name"]: (param["type"], param["required"]) for param in declaration["params"]}
        self.assertEqual(wanted, got)

    def test_the_declaration_and_a_call_answer_the_same_keys(self):
        declared = declared_paths(the_declaration()["data"]["fields"])
        #   一条记录要么答自己碰到的对，要么答这一帧自己的读数，要么答写下去留不住的骨：几份记录拼起来才是答案的全部键。
        answered = set()
        answered.add("candidates")
        for name in ("zero_point", "leg_turned", "physics_turned", "by_groups"):
            data = dict(a_reading(name))
            data.pop("candidates", None)
            answered |= flattened(data)
            for record in a_reading(name)["candidates"]:
                answered |= flattened(record, "candidates[]")
        self.assertEqual(sorted(declared), sorted(answered))

    def test_the_leg_is_behind_the_skirt_at_the_rest_frame(self):
        data = a_reading("zero_point")
        self.assertEqual(0, data["frame"])
        self.assertEqual(a_reading("state")["model_identity"], data["model"])
        self.assertEqual("export", data["preview"])
        self.assertEqual(4.0, data["reach_cm"])
        candidate = the_candidate(data)
        self.assertEqual(0, candidate["index"])
        self.assertEqual(0, candidate["pairs_touched"])
        self.assertEqual(0, candidate["touched_hits"])
        self.assertEqual(0.0, candidate["touched_deepest_cm"])
        self.assertEqual(0, candidate["delta_hits"])
        self.assertEqual(0.0, candidate["delta_depth"])
        self.assertEqual([], candidate["pairs"])
        self.assertEqual(4, candidate["frame_hits"])
        self.assertEqual(NEAR_CM, candidate["frame_deepest_cm"])
        self.assertEqual([a_frame_row(LEG, SKIRT, 4, NEAR_CM, [0.0, 0.0, -NEAR_CM], [0.0, 64.0, 2.0])],
                         the_frame_pairs(data))

    def test_the_skirt_is_not_behind_the_leg(self):
        for name in ("zero_point", "frame12_wide"):
            self.assertEqual([LEG], [pair["a"] for pair in the_frame_pairs(a_reading(name))],
                             "%s answered a pair that starts at the skirt" % name)

    def test_a_crossing_deeper_than_the_reach_reads_as_nothing(self):
        narrow = a_reading("frame12_narrow")
        self.assertEqual(12, narrow["frame"])
        self.assertEqual(0, the_candidate(narrow)["frame_hits"])
        self.assertEqual(0.0, the_candidate(narrow)["frame_deepest_cm"])
        self.assertEqual([], the_frame_pairs(narrow))
        wide = a_reading("frame12_wide")
        self.assertEqual(4, the_candidate(wide)["frame_hits"])
        self.assertEqual(FAR_CM, the_candidate(wide)["frame_deepest_cm"])
        self.assertEqual([a_frame_row(LEG, SKIRT, 4, FAR_CM, [0.0, 0.0, -FAR_CM], [0.0, 64.0, 8.0])],
                         the_frame_pairs(wide))

    def test_a_crossing_shallower_than_the_floor_reads_as_nothing(self):
        #   腿面在裙面背后 2 厘米：下限 1 厘米时它还在带里，下限 2.5 厘米时它已经不在。
        self.assertEqual(0.0, a_reading("zero_point")["min_depth_cm"])
        self.assertEqual(a_reading("zero_point")["candidates"], a_reading("floor_zero")["candidates"],
                         "a floor of 0 read a different crossing than a call that named none")
        under = a_reading("floor_under")
        self.assertEqual(1.0, under["min_depth_cm"])
        self.assertEqual(a_reading("zero_point")["candidates"], under["candidates"],
                         "a floor under the crossing took the crossing away")
        over = a_reading("floor_over")
        self.assertEqual(2.5, over["min_depth_cm"])
        self.assertEqual(0, the_candidate(over)["frame_hits"])
        self.assertEqual(0.0, the_candidate(over)["frame_deepest_cm"])
        self.assertEqual([], the_frame_pairs(over))

    def test_a_call_that_names_no_floor_is_refused(self):
        text = a_refusal("no_floor")
        self.assertIn("min_depth_cm", text)
        self.assertIn("requires", text)

    def test_a_floor_that_leaves_no_band_is_refused(self):
        self.assertIn("min_depth_cm", a_refusal("floor_negative"))
        for name in ("floor_at_reach", "floor_past_reach"):
            text = a_refusal(name)
            self.assertIn("min_depth_cm", text)
            self.assertIn("reach_cm", text)
            self.assertIn("nothing was done", text)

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

    def test_a_call_that_names_no_frame_answers_the_one_the_session_stands_on(self):
        self.assertTrue(a_reading("cursor_set")["frame"] == 12)
        data = a_reading("cursor_frame")
        self.assertEqual(12, data["frame"])
        self.assertEqual(FAR_CM, the_candidate(data)["frame_deepest_cm"])

    def test_a_group_of_no_turns_is_the_zero_point_of_that_frame(self):
        zero = a_reading("zero_point")
        self.assertEqual(zero["candidates"], a_reading("zero_angle")["candidates"])
        self.assertEqual(zero["candidates"], a_reading("same_frame_again")["candidates"])

    def test_a_group_pair_reads_only_the_pairs_between_the_groups(self):
        plain = a_reading("zero_point")
        grouped = a_reading("by_groups")
        self.assertEqual({"bones": 1, "points": 4, "triangles": 2}, grouped["groups"][0])
        self.assertEqual({"bones": 1, "points": 4, "triangles": 2}, grouped["groups"][1])
        candidate = the_candidate(grouped)
        self.assertEqual([], candidate["parts"], "a call that named groups answered part rows as well")
        row = candidate["groups"][0]
        self.assertEqual((0, 1), (row["point"], row["surface"]))
        frame_row = the_frame_pair(plain, LEG, SKIRT)
        for key in ("hits", "deepest_cm", "mean_cm", "push_cm", "at_cm"):
            self.assertEqual(frame_row[key], row[key],
                             "the group pair read a different crossing than the same bone pair did")
        self.assertEqual(the_candidate(plain)["frame_hits"], candidate["frame_hits"])
        self.assertEqual(plain["candidates"], a_reading("groups_empty")["candidates"],
                         "an empty group list did not read the whole model against itself")

    def test_a_group_that_cannot_be_read_is_refused_by_name(self):
        self.assertIn("at least two", a_refusal("group_one"))
        self.assertIn("no.such.bone", a_refusal("group_unknown"))
        twice = a_refusal("group_twice")
        self.assertIn(SKIRT, twice)
        self.assertIn("one group or in none", twice)
        self.assertIn("at most 8 groups", a_refusal("too_many_groups"))
        self.assertIn("at most 128 names", a_refusal("too_many_names"))

    def test_a_candidate_that_crosses_nothing_still_answers_its_record(self):
        data = a_reading("two_groups")
        self.assertEqual([0, 1], [record["index"] for record in data["candidates"]])
        self.assertEqual(4, data["candidates"][0]["frame_hits"])
        turned = data["candidates"][1]
        self.assertEqual(0, turned["touched_hits"])
        self.assertEqual(0.0, turned["touched_deepest_cm"])
        self.assertEqual(-4, turned["delta_hits"],
                         "the turn left the skirt behind and the pair it stopped crossing is not in its difference")
        self.assertEqual([0], [pair["hits"] for pair in turned["pairs"]],
                         "the pair the turn stopped crossing answered no record of its own")
        self.assertEqual([SKIRT], [pair["b"] for pair in turned["pairs"]])

    def test_the_turns_of_one_candidate_all_apply_together(self):
        leg = the_pair(the_candidate(a_reading("leg_turned")), LEG, SKIRT)
        skirt = the_pair(the_candidate(a_reading("skirt_turned")), LEG, SKIRT)
        both = the_pair(the_candidate(a_reading("both_turned")), LEG, SKIRT)
        self.assertIsNotNone(leg, "the leg's own turn answered no record for the pair it rotates")
        self.assertIsNotNone(skirt, "the skirt's own turn answered no record for the pair it rotates")
        self.assertIsNotNone(both)
        self.assertNotEqual(leg["deepest_cm"], skirt["deepest_cm"])
        self.assertNotEqual(both["deepest_cm"], leg["deepest_cm"], "the second turn of the group did not reach the pose")
        self.assertNotEqual(both["deepest_cm"], skirt["deepest_cm"],
                            "the first turn of the group did not reach the pose")
        once = the_pair(the_candidate(a_reading("leg_turned_once")), LEG, SKIRT)["deepest_cm"]
        self.assertGreater(abs(leg["deepest_cm"] - once), 1.0,
                           "half the angle read as the whole one, not as half of it")

    def test_a_vertex_inside_two_bones_is_counted_once_in_the_frames_own_reading(self):
        the_generated()
        data = a_reading("sandwich")
        pairs = the_frame_pairs(data)
        self.assertEqual(4, len(pairs))
        self.assertEqual(12, the_candidate(data)["frame_hits"])
        self.assertEqual(16, sum(pair["hits"] for pair in pairs),
                         "the pin's four vertices stand in two surfaces and were counted once each")
        for pair in pairs:
            self.assertNotEqual(pair["a"], pair["b"])

    def test_a_pair_is_directional(self):
        pairs = {(pair["a"], pair["b"]): pair for pair in the_frame_pairs(a_reading("sandwich"))}
        self.assertIn((FLOOR, CEILING), pairs)
        self.assertIn((CEILING, FLOOR), pairs)
        forward = {key: pairs[(FLOOR, CEILING)][key] for key in ("hits", "deepest_cm", "mean_cm")}
        backward = {key: pairs[(CEILING, FLOOR)][key] for key in ("hits", "deepest_cm", "mean_cm")}
        self.assertEqual(forward, backward, "the two directions of one pair answered different readings")

    def test_the_frames_pairs_are_deepest_first(self):
        depths = [pair["deepest_cm"] for pair in the_frame_pairs(a_reading("sandwich"))]
        self.assertEqual([FLOOR_TO_CEILING_CM, FLOOR_TO_CEILING_CM, PIN_TO_CEILING_CM, PIN_TO_FLOOR_CM], depths)

    def test_a_row_answers_the_way_out_and_where_its_points_stand(self):
        pairs = {(pair["a"], pair["b"]): pair for pair in the_frame_pairs(a_reading("sandwich"))}
        #   地板在 z=0 面朝下、天花在 z=0.625 面朝上、小片在 z=0.125：法向乘深度是往哪走，点的平均位置是它自己的位置。
        for pair, push, at in (((FLOOR, CEILING), [0.0, 0.0, 5.0], [0.0, 0.0, 0.0]),
                               ((CEILING, FLOOR), [0.0, 0.0, -5.0], [0.0, 0.0, 5.0]),
                               ((PIN, CEILING), [0.0, 0.0, 4.0], [0.0, 0.0, 1.0]),
                               ((PIN, FLOOR), [0.0, 0.0, -1.0], [0.0, 0.0, 1.0])):
            self.assertEqual(push, pairs[pair]["push_cm"], "%r answered a different way out" % (pair,))
            self.assertEqual(at, pairs[pair]["at_cm"], "%r answered a different place" % (pair,))

    def test_k_names_the_head_of_one_candidates_pairs(self):
        whole = the_candidate(a_reading("sandwich_turned"))
        self.assertGreater(len(whole["pairs"]), 1, "the turned pin answered %d pair(s)" % len(whole["pairs"]))
        changes = [abs(pair["delta_deepest_cm"]) for pair in whole["pairs"]]
        self.assertEqual(sorted(changes, reverse=True), changes,
                         "the pairs are not in the order of what they changed")
        self.assertEqual(whole["pairs"][0], the_candidate(a_reading("sandwich_turned_k1"))["pairs"][0],
                         "k=1 did not name the pair that changed most of the same call")

    def test_k_zero_keeps_the_sums_and_names_no_pair(self):
        data = a_reading("k_zero")
        self.assertEqual(0, data["k"])
        turned = the_candidate(data)
        self.assertGreater(turned["pairs_touched"], 0, "the turned leg touched no pair at all")
        self.assertEqual([], turned["pairs"])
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

    def test_a_rotation_of_no_length_is_refused(self):
        text = a_refusal("zero_quaternion")
        self.assertIn(LEG, text)
        self.assertIn("rotation of no length", text)

    def test_the_two_caps_are_refused_rather_than_cut_short(self):
        self.assertIn("at most 32 candidates (got 33)", a_refusal("groups_over"))
        self.assertIn("at most 16 bone-pair records per list (got 17)", a_refusal("pairs_over"))
        self.assertEqual(32, len(a_reading("groups_at_most")["candidates"]))

    def test_a_reach_that_is_no_distance_is_refused(self):
        self.assertIn("reach_cm", a_refusal("reach_zero"))

    def test_a_call_that_names_no_reach_reads_two_centimetres(self):
        default = a_reading("default_reach")
        self.assertEqual(2.0, default["reach_cm"])
        self.assertEqual(a_reading("explicit_two")["candidates"], default["candidates"],
                         "a call that named no reach did not read the same crossing as an explicit 2 cm")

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
