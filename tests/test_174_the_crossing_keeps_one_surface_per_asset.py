#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每一份资产只有一份曲面结构，答案不随调用次数、候选组数或探距的写法变化。

这一条判的是同一份资产只有一份曲面结构之后，答案与结构两件事还站得住：同一份 PMX 的两个模型实例共用派生存储
里的一格（字节只计一次、建一次），第二次调用同一帧与换一帧都不重建；一次调用里的多组候选与逐组调用逐条相同；探距减半
只去掉比新探距更深的那些点；同一根骨的两侧永不成对——用两份自造的样机判，几何相同，一份把三片面挂在三根骨上（读得到
穿插），一份把三片面挂在同一根骨上（一片都不成对），于是「不成对」不是几何没折，而是分组说的。

第三份自造样机 corner-not-under-the-foot 判深度取的是哪一个三角形：一片 2×2 的地板面朝下，一枚 0.1×0.1 的小片浮在
它的一角斜上方 0.5 单位处，于是小片的四个顶点在平面上都投影到地板之外（没有一片三角形接得住它们的垂足）。深度是
到最近那个三角形的最近一点的欧氏距离，也就是到地板那个角的距离：四格是 4.90 / 5.28 / 5.28 / 5.63 厘米。探距 6 厘米
下四个点都读作里面、最深 5.63；探距收到 5.5 厘米时最远的那一个掉出去而其余三个留着——它们到平面的垂直距离都是
4.0 厘米，两个探距都够，于是探距量的是到三角形的距离，不是到平面的距离。

样机由 generate_fixtures 从本用例自己写的 .spec 生成到 .tmp，仓库里那份 assets/fixtures 一个字节都不碰。

候选是一份姿态：一张骨名到「这根骨的键会带的那份绝对旋转」（x,y,z,w）的表。这一帧这几根骨自己读的都是单位旋转，
于是绕 +x 轴转 0.2 弧度写作 [sin(0.1),0,0,cos(0.1)]。下限不再有默认值，每次调用都点名它：这份用例一律点名 0，于是
读数仍只由探距那一条边截。骨对的每一行还带这一帧自己的那一行（三个差量，帧自己的行全零），两个探距比的是整行。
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

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t174-the-crossing-keeps-one-surface-per-asset")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "leg-through-skirt.pmx")
MOTION = os.path.join(FIXTURES, "leg-through-skirt.vmd")
SPECS = os.path.join(TMP, "specs")
GENERATED = os.path.join(TMP, "generated")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")

LEG = "左足"
SKIRT = "スカート"
#: 自造样机里的三根骨：一片当「面」，一片斜着扎进去，一片浅浅地立在中间。
HOLDER = "受け骨"
SHARER = "共有骨"
#: 第四份样机：地板与浮在它一角斜上方的小片。
PIN = "スカート"
#: 小片的四个点离地板的最近一点（地板的那个角）4.90 / 5.28 / 5.28 / 5.63 厘米，深度就是这四个距离。
PIN_DEEPEST_CM = 5.63
PIN_MEAN_CM = 5.27
PIN_KEPT_DEEPEST_CM = 5.28

#: 三片面挂在三根骨上：斜的那一片在它自己的两端分别深 3.6 与 0.4 厘米，浅的那一片离面 0.8 厘米。
THREE_PARTS = """fixture fold-of-three-parts

pmx version=2.0 model_name="model.shared-corner-across-parts" model_name_en="fold-of-three-parts"

bone name="bone.holder" name_en="hold" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.sharer" name_en="fold" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.skirt" name_en="near" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)

material name="material.holder" name_en="hold" diffuse=(0.2,0.4,0.9,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6
material name="material.sharer" name_en="fold" diffuse=(0.9,0.4,0.2,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6
material name="material.skirt" name_en="near" diffuse=(0.4,0.7,0.3,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6

quad bone="bone.holder" center=(0,0,0) right=(1,0,0) up=(0,1,0) half=(1,1) normal=(0,0,-1) winding=forward
quad bone="bone.sharer" center=(0,0,0.25) right=(1,0,0) up=(0,1,0.4) half=(1,0.5) normal=(0,0,-1) winding=forward
quad bone="bone.skirt" center=(0,0,0.1) right=(1,0,0) up=(0,1,0) half=(0.5,0.5) normal=(0,0,-1) winding=forward

vmd version=2 model_name="model.shared-corner-across-parts" kind=model_motion measures=bone

bone_key bone_name="bone.holder" frame=0
bone_key bone_name="bone.holder" frame=12
"""

#: 同一份几何，三片面都挂在同一根骨上：没有第二根骨可以和它成对。
ONE_PART = THREE_PARTS.replace("fold-of-three-parts", "fold-of-one-part").replace(
    '''bone name="bone.sharer" name_en="fold" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.skirt" name_en="near" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
''', "").replace('bone="bone.sharer"', 'bone="bone.holder"').replace('bone="bone.skirt"', 'bone="bone.holder"')

#: 一片 2×2 的地板面朝下，一枚 0.1×0.1 的小片浮在它的一角斜上方：小片的垂足全在地板之外。
CORNER_NOT_UNDER_THE_FOOT = """fixture corner-not-under-the-foot

pmx version=2.0 model_name="model.shared-corner-across-parts" model_name_en="corner-not-under-the-foot"

bone name="bone.holder" name_en="floor" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)
bone name="bone.skirt" name_en="pin" position=(0,0,0) parent_index=none tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)

material name="material.holder" name_en="floor" diffuse=(0.2,0.4,0.9,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6
material name="material.skirt" name_en="pin" diffuse=(0.9,0.4,0.2,1) ambient=(0.5,0.5,0.5) edge_size=0.5 index_count=6

quad bone="bone.holder" center=(0,0,0) right=(1,0,0) up=(0,1,0) half=(1,1) normal=(0,0,-1) winding=forward
quad bone="bone.skirt" center=(1.3,1.3,0.5) right=(1,0,0) up=(0,1,0) half=(0.05,0.05) normal=(0,0,-1) winding=forward

vmd version=2 model_name="model.shared-corner-across-parts" kind=model_motion measures=bone

bone_key bone_name="bone.holder" frame=0
bone_key bone_name="bone.skirt" frame=0
"""

SCRIPT = """
import json
import math
import os
import sys

import mmdm

MODEL, MOTION, SPECS, OUT, DUMP = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": ""}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)}


def crossings(**params):
    return call("crossings", **params)


def a_turn(name, radians):
    #   候选给的是那根骨的键会带的那份旋转：绕 x 轴转这么多弧度，这一帧这根骨自己读的是单位旋转，答案就是那一半角。
    half = radians / 2.0
    return {name: [math.sin(half), 0.0, 0.0, math.cos(half)]}


out = {}
out["generated"] = call("generate_fixtures", **{"spec-dir": SPECS, "output-dir": OUT})
FOLD = os.path.join(OUT, "fold-of-three-parts.pmx")
FOLD_MOTION = os.path.join(OUT, "fold-of-three-parts.vmd")
ONE = os.path.join(OUT, "fold-of-one-part.pmx")
ONE_MOTION = os.path.join(OUT, "fold-of-one-part.vmd")
CORNER = os.path.join(OUT, "corner-not-under-the-foot.pmx")
CORNER_MOTION = os.path.join(OUT, "corner-not-under-the-foot.vmd")

# 一、同一份资产的两个模型实例、同一帧的两次调用、另一个实例、另一帧：一格、建一次。
call("new_project")
call("add_model", path=MODEL)
call("add_model", path=MODEL)
call("open_motion", path=MOTION)
call("set_frame", frame=0)
call("set_preview", name="export")
out["ledger_before"] = call("derived_store")
call("select_row", row="model:0")
out["first"] = crossings(frame=0, reach_cm=8, min_depth_cm=0, k=16, candidates=[{}])
out["ledger_first"] = call("derived_store")
out["again"] = crossings(frame=0, reach_cm=8, min_depth_cm=0, k=16, candidates=[{}])
out["ledger_again"] = call("derived_store")
call("select_row", row="model:1")
out["other_instance"] = crossings(frame=0, reach_cm=8, min_depth_cm=0, k=16, candidates=[{}])
out["ledger_other_instance"] = call("derived_store")
call("set_frame", frame=12)
out["elsewhere"] = crossings(frame=12, reach_cm=8, min_depth_cm=0, k=16, candidates=[{}])
out["ledger_other_frame"] = call("derived_store")

# 二、一次调用里的多组候选与逐组调用。
call("select_row", row="model:0")
call("set_frame", frame=0)
LEG_TURN = a_turn("__LEG__", 0.2)
SKIRT_TURN = a_turn("__SKIRT__", 0.2)
BOTH = dict(LEG_TURN)
BOTH.update(SKIRT_TURN)
GROUPS = [{}, LEG_TURN, SKIRT_TURN, BOTH]
out["together"] = crossings(frame=0, reach_cm=40, min_depth_cm=0, k=16, candidates=GROUPS)
for at, group in enumerate(GROUPS):
    out["alone_%d" % at] = crossings(frame=0, reach_cm=40, min_depth_cm=0, k=16, candidates=[group])

# 三、探距减半，以及同一根骨的两侧永不成对。
call("new_project")
call("add_model", path=FOLD)
call("select_row", row="model:0")
call("open_motion", path=FOLD_MOTION)
call("set_frame", frame=0)
out["wide"] = crossings(frame=0, reach_cm=4, min_depth_cm=0, k=16, candidates=[{}])
out["narrow"] = crossings(frame=0, reach_cm=2, min_depth_cm=0, k=16, candidates=[{}])
call("new_project")
call("add_model", path=ONE)
call("select_row", row="model:0")
call("open_motion", path=ONE_MOTION)
call("set_frame", frame=0)
out["one_part"] = crossings(frame=0, reach_cm=4, min_depth_cm=0, k=16, candidates=[{}])

# 四、最近的那个三角形答，而不是垂足落进去的那一个。
call("new_project")
call("add_model", path=CORNER)
call("select_row", row="model:0")
call("open_motion", path=CORNER_MOTION)
call("set_frame", frame=0)
out["corner_wide"] = crossings(frame=0, reach_cm=6, min_depth_cm=0, k=16, candidates=[{}])
out["corner_narrow"] = crossings(frame=0, reach_cm=5.5, min_depth_cm=0, k=16, candidates=[{}])

with open(DUMP, "w", encoding="utf-8") as handle:
    json.dump(out, handle, ensure_ascii=False, indent=1)
"""


def script_text():
    return SCRIPT.replace("__LEG__", LEG).replace("__SKIRT__", SKIRT)


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def write_the_specs():
    os.makedirs(SPECS, exist_ok=True)
    #   上一趟留下的样机字节与服务这一支 .spec 写出的不同，生成器会拒绝覆盖它们：样机重新造。
    shutil.rmtree(GENERATED, ignore_errors=True)
    for name, text in (("fold-of-three-parts", THREE_PARTS), ("fold-of-one-part", ONE_PART),
                       ("corner-not-under-the-foot", CORNER_NOT_UNDER_THE_FOOT)):
        with open(os.path.join(SPECS, name + ".spec"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)


def run_the_script():
    write_the_specs()
    os.makedirs(GENERATED, exist_ok=True)
    path = os.path.join(TMP, "the-surface-of-one-asset.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script_text())
    out = os.path.join(TMP, "the-surface.json")
    done = subprocess.run([MMDM, "python", path, "--", MODEL, MOTION, SPECS, GENERATED, out],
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
        raise AssertionError("%s was refused: %s" % (name, fold(str(held.get("error")), 400)))
    return held.get("data") or {}


def the_candidate(data, index=0):
    candidates = data.get("candidates") or []
    if len(candidates) <= index:
        raise AssertionError("the answer carries %d candidate record(s), not %d: %r"
                             % (len(candidates), index + 1, data))
    return candidates[index]


def the_pairs(data, index=0):
    return the_candidate(data, index).get("frame_pairs") or []


def the_pairs_by_bone(data, index=0):
    return {(pair["a"], pair["b"]): pair for pair in the_pairs(data, index)}


class TheCrossingKeepsOneSurfacePerAssetTest(unittest.TestCase):

    def test_two_models_of_one_asset_share_one_surface(self):
        before = a_reading("ledger_before")
        self.assertEqual(0, before["held"]["crossings_geometry"], "the surface was built before anything asked for it")
        first = a_reading("ledger_first")
        self.assertGreater(first["held"]["crossings_geometry"], 0, "the surface the call built is not in the account")
        self.assertEqual(1, first["crossings_geometry_builds"])
        for name in ("ledger_again", "ledger_other_instance", "ledger_other_frame"):
            later = a_reading(name)
            self.assertEqual(first["held"]["crossings_geometry"], later["held"]["crossings_geometry"],
                             "%s counted the surface a second time" % name)
            self.assertEqual(1, later["crossings_geometry_builds"],
                             "%s built the surface of one asset again" % name)
            self.assertEqual(0, later["dropped"]["crossings_geometry"], "%s dropped the surface" % name)

    def test_the_surface_is_built_once_and_stays_across_calls_and_frames(self):
        first = the_candidate(a_reading("first"))
        self.assertEqual(first, the_candidate(a_reading("again")), "the same frame answered two different records")
        self.assertEqual(first, the_candidate(a_reading("other_instance")),
                         "the second model of one asset answered another record")
        self.assertEqual(1, a_reading("ledger_other_frame")["crossings_geometry_builds"],
                         "a call on another frame built the surface again")
        self.assertNotEqual(first, the_candidate(a_reading("elsewhere")),
                            "two frames of one motion answered the same record")

    def test_one_call_with_several_candidates_answers_what_separate_calls_answer(self):
        together = a_reading("together")["candidates"]
        self.assertEqual(4, len(together))
        for at in range(len(together)):
            alone = a_reading("alone_%d" % at)["candidates"]
            self.assertEqual(1, len(alone))
            record = dict(together[at])
            record.pop("index")
            single = dict(alone[0])
            single.pop("index")
            self.assertEqual(record, single, "candidate %d answered another record than it does alone" % at)

    def test_a_narrower_reach_only_drops_the_points_deeper_than_it(self):
        wide = a_reading("wide")
        narrow = a_reading("narrow")
        wide_pairs = the_pairs_by_bone(wide)
        narrow_pairs = the_pairs_by_bone(narrow)
        self.assertTrue(narrow_pairs, "halving the reach left nothing to judge")
        self.assertLessEqual(set(narrow_pairs), set(wide_pairs), "a pair no wider reach knew appeared")
        deeper = []
        for bones, record in narrow_pairs.items():
            self.assertLessEqual(record["hits"], wide_pairs[bones]["hits"], "a pair of %r gained points" % (bones,))
            self.assertLessEqual(record["deepest_cm"], 2.0, "%r held a point deeper than the new reach" % (bones,))
            if wide_pairs[bones]["deepest_cm"] <= 2.0:
                self.assertEqual(wide_pairs[bones], record, "%r changed though no point of it was past the new reach"
                                 % (bones,))
            else:
                deeper.append(bones)
        self.assertTrue(deeper, "halving the reach dropped nothing at all")
        for bones in deeper:
            self.assertLess(narrow_pairs[bones]["hits"], wide_pairs[bones]["hits"],
                            "%r kept a point the new reach does not reach" % (bones,))
        self.assertLessEqual(the_candidate(narrow)["frame_hits"], the_candidate(wide)["frame_hits"])

    def test_the_surface_of_one_bone_pairs_with_nothing(self):
        held = the_run()["generated"]
        if held.get("ok") is not True:
            raise AssertionError("the two specs did not generate: %s" % fold(str(held.get("error"))))
        one = a_reading("one_part")
        self.assertEqual(0, the_candidate(one)["frame_hits"], "one bone's surface crossed itself")
        self.assertEqual([], the_pairs(one))
        three = a_reading("wide")
        self.assertTrue(the_pairs(three), "the same geometry on three bones crossed nothing")
        for data in (one, three):
            for pair in the_pairs(data):
                self.assertNotEqual(pair["a"], pair["b"])
        self.assertIn((SHARER, HOLDER), the_pairs_by_bone(three))

    def test_the_nearest_triangle_answers_and_not_the_one_under_the_foot(self):
        held = the_run()["generated"]
        if held.get("ok") is not True:
            raise AssertionError("the three specs did not generate: %s" % fold(str(held.get("error"))))
        wide = a_reading("corner_wide")
        pairs = the_pairs(wide)
        self.assertEqual(1, len(pairs))
        self.assertEqual((PIN, HOLDER, 4), (pairs[0]["a"], pairs[0]["b"], pairs[0]["hits"]),
                         "the pin's four feet land beside the floor and the floor still holds all four points")
        self.assertEqual(PIN_DEEPEST_CM, round(pairs[0]["deepest_cm"], 2))
        self.assertEqual(PIN_MEAN_CM, round(pairs[0]["mean_cm"], 2))
        narrow = a_reading("corner_narrow")
        self.assertEqual(3, the_candidate(narrow)["frame_hits"],
                         "the point 5.63 cm from the nearest triangle was kept at a 5.5 cm reach, though the plane "
                         "it stands 4.0 cm from is nearer than that")
        self.assertEqual(PIN_KEPT_DEEPEST_CM, round(the_candidate(narrow)["frame_deepest_cm"], 2))


if __name__ == "__main__":
    unittest.main()
