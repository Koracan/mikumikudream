#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""候选只重蒙它自己动到的那些点：整份模型的皮肤一次调用蒙一次，之后每个候选只补它的闭包搬得动的那一撮。

- 自造一份权重跨两根骨的样机（anchor 0.6 / poker 0.4，主权重落在静止那一侧的 anchor 上）：零转角时这一点躺在
  poker 的面后 0.25 个单位，读 2.0 厘米；把 poker 转 1 弧度，它按 0.6/0.4 混到面后 1.4484 厘米。同一份几何里把
  那条次要权重换成零（同一点改成只归 anchor），同一个转角读 1.0806 厘米。差的 0.37 厘米就是"次要权重也把它搬走了"。
  反方向也一样：转 anchor 时混出来的那一点同样读 1.4484，而只归 anchor 的那份读 1.0806。
- 一次调用给五组候选，与逐组单独调用逐条相同：帧那一份皮肤由同一次调用的所有候选共享，后一个候选不许读到前一个
  候选留下的点。
- 探距比这一点到面的距离还小的时候，整帧命中为零，而答案仍然是每候选一条记录、零命中、零骨对。

样机的字节由本文件自己写：仓库里那套样机语法只有 quad / tri 两种面，每个顶点一条 BDEF1 权重，"一条权重跨两根骨"
它写不出来，而这一条判的正是那种顶点。
"""
import json
import os
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t176-a-candidate-skins-only-the-points-it-moves")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
LEG_MODEL = os.path.join(FIXTURES, "leg-through-skirt.pmx")
LEG_MOTION = os.path.join(FIXTURES, "leg-through-skirt.vmd")

ANCHOR = "anchor"
POKER = "poker"
#: 自造的两份样机只差一个数：这一点的权重跨不跨两根骨。
MIXED_WEIGHT = 0.6
#: 零转角时这一点在 poker 的面后 0.25 个单位，一单位 8 厘米。
REST_CM = 2.0
#: 转 1 弧度之后那一点的位置：手算 0.1811 个单位、按 0.6/0.4 混出来的那一点（8 厘米一单位）。
MIXED_TURNED_CM = 1.4484
#: 同一次转角下只归一根骨的那一点：0.1351 个单位。
SINGLE_TURNED_CM = 1.0806
#: 手算与单精度蒙皮之间的余量，以及"确实被搬动了"至少要差多少。
TOLERANCE_CM = 0.01
TRAVELLED_CM = 0.3
#: 五组候选：零转角的那一组也在里面，一组转一根骨，一组两根骨一起转。
LEG = "左足"
SKIRT = "スカート"
GROUPS = [[], [[LEG, 1, 0, 0, 0.2]], [[LEG, 1, 0, 0, 3.0]], [[SKIRT, 1, 0, 0, 0.2]],
          [[LEG, 1, 0, 0, 0.05], [SKIRT, 0, 0, 1, 0.1]]]

PMX_BONE_FLAGS = 0x0002 | 0x0004 | 0x0008 | 0x0010


def text(value):
    blob = value.encode("utf-16-le")
    return struct.pack("<i", len(blob)) + blob


def index(value, width):
    return value.to_bytes(width, "little", signed=True)


def a_pmx(mixed_weight):
    """一份 5 顶点 2 骨的最小样机：poker 带一片四边形，anchor 只带那一个跨两根骨的点。

    mixed_weight 为 None 时那一点只归 anchor（同一条边、同一片面，差的只有权重）。
    """
    out = bytearray(b"PMX ")
    out += struct.pack("<f", 2.0)
    out += bytes([8, 0, 0, 2, 1, 1, 1, 1, 1])          # 设置数 / 编码 / 追加 UV / 六个索引宽度
    for name in ("crossing-weights", "", "", ""):
        out += text(name)
    out += struct.pack("<i", 5)
    quad = ((-1.0, -1.0, 0.0), (1.0, -1.0, 0.0), (1.0, 1.0, 0.0), (-1.0, 1.0, 0.0))
    for position in quad:
        out += struct.pack("<3f", *position) + struct.pack("<3f", 0.0, 0.0, 1.0) + struct.pack("<2f", 0.0, 0.0)
        out += bytes([0]) + index(1, 1) + struct.pack("<f", 1.0)
    out += struct.pack("<3f", 0.0, 0.0, -0.25) + struct.pack("<3f", 0.0, 0.0, 1.0) + struct.pack("<2f", 0.0, 0.0)
    if mixed_weight is None:
        out += bytes([0]) + index(0, 1) + struct.pack("<f", 1.0)
    else:
        out += bytes([1]) + index(0, 1) + index(1, 1) + struct.pack("<f", mixed_weight) + struct.pack("<f", 1.0)
    out += struct.pack("<i", 6)
    for corner in (0, 1, 2, 0, 2, 3):
        out += index(corner, 2)
    out += struct.pack("<i", 0)                        # 贴图
    out += struct.pack("<i", 1)                        # 材质
    out += text("material") + text("")
    out += struct.pack("<4f", 0.8, 0.5, 0.4, 1.0) + struct.pack("<3f", 0.0, 0.0, 0.0)
    out += struct.pack("<f", 0.0) + struct.pack("<3f", 0.0, 0.0, 0.0)
    out += bytes([0x01]) + struct.pack("<4f", 0.0, 0.0, 0.0, 1.0) + struct.pack("<f", 0.0)
    out += index(-1, 1) + index(-1, 1) + bytes([0, 1, 0]) + text("") + struct.pack("<i", 6)
    out += struct.pack("<i", 2)                        # 骨
    for name in (ANCHOR, POKER):
        out += text(name) + text("") + struct.pack("<3f", 0.0, 0.0, 0.0) + index(-1, 1)
        out += struct.pack("<i", 0) + struct.pack("<H", PMX_BONE_FLAGS) + struct.pack("<3f", 0.0, 1.0, 0.0)
    out += struct.pack("<i", 1)                        # 形态：一个权重永远为零的顶点形态
    out += text("push") + text("") + bytes([0, 1]) + struct.pack("<i", 1) + index(4, 2)
    out += struct.pack("<3f", 0.0, 0.5, 0.0)
    out += struct.pack("<i", 2)                        # 显示枠
    out += text("Root") + text("") + bytes([1]) + struct.pack("<i", 2) + bytes([0]) + index(0, 1)
    out += bytes([0]) + index(1, 1)
    out += text("Morphs") + text("") + bytes([1]) + struct.pack("<i", 1) + bytes([1]) + index(0, 1)
    out += struct.pack("<i", 0) + struct.pack("<i", 0)  # 刚体、关节
    return bytes(out)


SCRIPT = """
import json
import sys

import mmdm

OUT, MODELS = sys.argv[1], sys.argv[2]
GROUPS = json.loads(sys.argv[3])
LEG, MOTION = sys.argv[4], sys.argv[5]


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": answer["ok"], "data": answer.get("data"), "error": answer.get("error", "")}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)}


def open_the_model(path, motion=None):
    call("new_project")
    call("add_model", path=path)
    if motion is not None:
        call("open_motion", path=motion)
    call("set_frame", frame=0)


out = {}
for name in ("mixed", "single"):
    open_the_model(MODELS + "/" + name + ".pmx")
    out[name + "_rest"] = call("crossings", frame=0, reach_cm=4, k=8, candidates=[[]])
    out[name + "_poker"] = call("crossings", frame=0, reach_cm=4, k=8, candidates=[[["__POKER__", 1, 0, 0, 1.0]]])
    out[name + "_anchor"] = call("crossings", frame=0, reach_cm=4, k=8, candidates=[[["__ANCHOR__", 1, 0, 0, 1.0]]])
open_the_model(LEG, MOTION)
out["all_groups"] = call("crossings", frame=0, reach_cm=4, k=8, candidates=GROUPS)
out["one_group_each"] = [call("crossings", frame=0, reach_cm=4, k=8, candidates=[group]) for group in GROUPS]
out["nothing_within"] = call("crossings", frame=0, reach_cm=0.5, k=8, candidates=GROUPS)
with open(OUT, "w", encoding="utf-8") as handle:
    json.dump(out, handle, ensure_ascii=False, indent=1)
"""


def folded(text_value, limit=900):
    joined = " / ".join(line.strip() for line in (text_value or "").splitlines() if line.strip())
    return joined[:limit]


def the_samples():
    os.makedirs(TMP, exist_ok=True)
    for name, weight in (("mixed", MIXED_WEIGHT), ("single", None)):
        with open(os.path.join(TMP, name + ".pmx"), "wb") as handle:
            handle.write(a_pmx(weight))


_RUN = {}


def the_readings():
    if "readings" in _RUN:
        return _RUN["readings"]
    the_samples()
    script = os.path.join(TMP, "the-points-a-candidate-moves.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT.replace("__POKER__", POKER).replace("__ANCHOR__", ANCHOR))
    out = os.path.join(TMP, "the-points-a-candidate-moves.json")
    done = subprocess.run([MMDM, "python", script, "--", out, TMP, json.dumps(GROUPS, ensure_ascii=False),
                           LEG_MODEL, LEG_MOTION],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("the crossings reading did not run (rc=%d): %s"
                             % (done.returncode, folded((done.stderr or "") + (done.stdout or ""))))
    if not os.path.isfile(out):
        raise AssertionError("the crossings reading wrote no dump: %s" % folded(done.stdout or ""))
    with open(out, encoding="utf-8") as handle:
        _RUN["readings"] = json.load(handle)
    return _RUN["readings"]


def a_reading(name):
    held = the_readings()[name]
    if held.get("ok") is not True:
        raise AssertionError("%s was refused: %s" % (name, folded(str(held.get("error") or ""), 400)))
    return held.get("data") or {}


def the_candidate(data, index=0):
    candidates = data.get("candidates") or []
    if len(candidates) <= index:
        raise AssertionError("the answer carries %d candidate record(s), not %d: %r"
                             % (len(candidates), index + 1, data))
    return candidates[index]


def the_pairs(data, index=0):
    return the_candidate(data, index).get("pairs") or []


class ACandidateSkinsOnlyThePointsItMovesTest(unittest.TestCase):

    def test_a_vertex_weighted_to_two_bones_travels_on_the_smaller_weight(self):
        rest = a_reading("mixed_rest")
        self.assertEqual(1, the_candidate(rest)["hits"])
        self.assertAlmostEqual(REST_CM, the_candidate(rest)["deepest_cm"], delta=TOLERANCE_CM)
        self.assertEqual([(ANCHOR, POKER)], [(pair["a"], pair["b"]) for pair in the_pairs(rest)])
        turned = the_candidate(a_reading("mixed_poker"))["deepest_cm"]
        self.assertAlmostEqual(MIXED_TURNED_CM, turned, delta=TOLERANCE_CM)
        single = the_candidate(a_reading("single_poker"))["deepest_cm"]
        self.assertAlmostEqual(SINGLE_TURNED_CM, single, delta=TOLERANCE_CM)
        self.assertGreater(abs(turned - single), TRAVELLED_CM,
                           "turning %s moved the point by %r cm against a plain %r cm: the 0.%d weight did not"
                           " carry it" % (POKER, turned, single, 4))

    def test_the_point_travels_whichever_side_carries_the_dominant_weight(self):
        turned = the_candidate(a_reading("mixed_anchor"))["deepest_cm"]
        self.assertAlmostEqual(MIXED_TURNED_CM, turned, delta=TOLERANCE_CM)
        single = the_candidate(a_reading("single_anchor"))["deepest_cm"]
        self.assertAlmostEqual(SINGLE_TURNED_CM, single, delta=TOLERANCE_CM)
        self.assertGreater(abs(turned - single), TRAVELLED_CM,
                           "turning %s moved the point by %r cm against a plain %r cm" % (ANCHOR, turned, single))

    def test_the_rest_frame_reads_the_same_whichever_weights_the_points_carry(self):
        self.assertEqual(a_reading("mixed_rest")["candidates"], a_reading("single_rest")["candidates"],
                         "the frame's own pose read differently on two models that differ only in weights")

    def test_several_candidates_in_one_call_answer_like_separate_calls(self):
        together = a_reading("all_groups")
        alone = []
        for index, one in enumerate(the_readings()["one_group_each"]):
            if one.get("ok") is not True:
                raise AssertionError("the call about group %d alone was refused: %s"
                                     % (index, folded(str(one.get("error") or ""), 400)))
            alone.append(one["data"]["candidates"][0])
        self.assertEqual(len(GROUPS), len(together["candidates"]))
        for index, record in enumerate(together["candidates"]):
            self.assertEqual(index, record["index"])
            mine = dict(record)
            mine.pop("index")
            theirs = dict(alone[index])
            theirs.pop("index")
            self.assertEqual(theirs, mine,
                             "candidate %d read differently in one call than alone" % index)

    def test_a_frame_with_nothing_within_still_answers_one_record_per_candidate(self):
        data = a_reading("nothing_within")
        self.assertEqual(len(GROUPS), len(data["candidates"]))
        for record in data["candidates"]:
            self.assertEqual(0, record["hits"], "candidate %d crossed something within half a centimetre" %
                             record["index"])
            self.assertEqual(0.0, record["deepest_cm"])
            self.assertEqual([], record.get("pairs"))


if __name__ == "__main__":
    unittest.main()
