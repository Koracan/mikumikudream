#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""候选姿态就地合成：不走求值门的那条路，答出的必须是求值门答出的姿态。

五份自造的样机由本文件写进 .tmp，再用 generate_fixtures 生成（仓库里的样机字节一个都不动）：

- composed-plain 与 composed-plain-door：同一份几何、同一段动作，后者只多一个 loop 为零的 IK 块，于是它每个候选
  都回求值门，而两者的姿态逐骨相同。两份答案逐条相同，就是"合成的世界矩阵等于重解的世界矩阵"。
- composed-append 与 composed-append-door：同一条付与链，被付与的骨不在付与源的子树里；只按父子闭包的推导漏掉它，
  答案会停在零转角的读数上。
- composed-chain：IK 的球心就在腕的静置位置上，于是转肘被解算转回来，读数回到这一帧自己的读数——分类若不是照骨表
  算出来而是照名字查出来，这里的肘会被就地转动，读数变成 2.755 厘米。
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

import operator_script_support  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t175-the-candidate-pose-is-composed-not-re-evaluated")
SPECS = os.path.join(TMP, "specs")
FIXTURES = os.path.join(TMP, "fixtures")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")

MODEL = "model.leg-through-skirt"
MODELS = ("composed-plain", "composed-plain-door", "composed-append", "composed-append-door", "composed-chain")
FRAMES = (0, 7, 15, 30)
REACH_CM = 4.0
K = 16

#: 骨名是 fixtures/dsl 符号表写出来的真名：bone.arm 是左腕、bone.elbow 是左ひじ、bone.append-parent 是付与親、
#: bone.rotation-append-child 是回転付与子。
ARM = "左腕"
ELBOW = "左ひじ"
APPEND_SOURCE = "付与親"
APPEND_CHILD = "回転付与子"

PLAIN_CANDIDATES = [[], [[ARM, 1, 0, 0, 0.2]], [[ELBOW, 1, 0, 0, 0.2]], [[ARM, 1, 0, 0, 0.05]]]
APPEND_CANDIDATES = [[], [[APPEND_SOURCE, 1, 0, 0, 0.2]], [[APPEND_CHILD, 1, 0, 0, 0.2]],
                     [[APPEND_SOURCE, 1, 0, 0, 0.05]]]
CHAIN_CANDIDATES = [[], [[ELBOW, 1, 0, 0, 0.2]], [[ARM, 1, 0, 0, 0.2]]]

HEAD = ('material name="material.skirt" name_en="skirt" diffuse=(0.2,0.4,0.9,1) ambient=(0.5,0.5,0.5)'
        ' edge_size=0.5 index_count=6\n'
        'material name="material.leg" name_en="leg" diffuse=(0.9,0.4,0.2,1) ambient=(0.5,0.5,0.5)'
        ' edge_size=0.5 index_count=6\n\n')
CENTER = ('bone name="bone.center" name_en="center" position=(0,8,0) parent_index=none tail_offset=(0,1,0)'
          ' flags=(rotatable, movable, visible, controllable)\n')
SKIRT_BONE = ('bone name="bone.skirt" name_en="skirt" position=(0,8,0) parent_index="bone.center"'
              ' tail_offset=(0,1,0) flags=(rotatable, movable, visible, controllable)\n')
ARM_BONE = ('bone name="bone.arm" name_en="arm" position=(0,8,0) parent_index="bone.center"'
            ' tail_offset=(0,-1,0) flags=(rotatable, movable, visible, controllable)\n')
ELBOW_BONE = ('bone name="bone.elbow" name_en="elbow" position=(0,6,0) parent_index="bone.arm"'
              ' tail_offset=(0,-1,0) flags=(rotatable, movable, visible, controllable)\n')
WRIST_BONE = ('bone name="bone.wrist" name_en="wrist" position=(0,4,0) parent_index="bone.elbow"'
              ' tail_offset=(0,-1,0) flags=(rotatable, movable, visible, controllable)\n')
SOURCE_BONE = ('bone name="bone.append-parent" name_en="append parent" position=(1.5,8,0)'
               ' parent_index="bone.center" tail_offset=(0,1,0)'
               ' flags=(rotatable, movable, visible, controllable)\n')
CHILD_BONE = ('bone name="bone.rotation-append-child" name_en="append child" position=(0,8,0)'
              ' parent_index="bone.center" tail_offset=(0,1,0)'
              ' flags=(rotatable, movable, visible, controllable, append_rotate)'
              ' append_parent_index="bone.append-parent" append_weight=1\n')
SKIRT_QUAD = ('quad bone="bone.skirt" center=(0,6,0) right=(1,0,0) up=(0,1,0) half=(1.5,1.5)'
              ' normal=(0,0,-1) winding=forward\n')
ELBOW_QUAD = ('quad bone="bone.elbow" center=(0,6,0.25) right=(1,0,0) up=(0,1,0) half=(1,0.5)'
              ' normal=(0,0,-1) winding=forward\n')
CHILD_QUAD = ('quad bone="bone.rotation-append-child" center=(0,6,0.25) right=(1,0,0) up=(0,1,0) half=(1,0.5)'
              ' normal=(0,0,-1) winding=forward\n')
#: 一个既不转也不动的 IK 块：loop 为零，两趟求值都不解它，姿态逐骨与没有它时相同；它只让分类把它点名的骨当成
#: 链上的骨，于是这份模型的每个候选都回求值门。
INERT_BLOCK_ARM = ('bone name="bone.leg-ik" name_en="leg ik" position=(0,4,0) parent_index="bone.center"'
                   ' tail_offset=(0,-1,0) flags=(rotatable, movable, visible, controllable, ik)'
                   ' ik_target_bone_index="bone.wrist" ik_loop=0 ik_angle_limit=0\n'
                   'ik_link bone_index="bone.arm" angle_limit=false\n')
INERT_BLOCK_CHILD = ('bone name="bone.leg-ik" name_en="leg ik" position=(0,6,0) parent_index="bone.center"'
                     ' tail_offset=(0,-1,0) flags=(rotatable, movable, visible, controllable, ik)'
                     ' ik_target_bone_index="bone.append-parent" ik_loop=0 ik_angle_limit=0\n'
                     'ik_link bone_index="bone.rotation-append-child" angle_limit=false\n')
MOTION = ('\nvmd version=2 model_name="' + MODEL + '" kind=model_motion measures=bone\n\n'
          'bone_key bone_name="bone.center" frame=0 rotation=(0,0,0,1)\n'
          'bone_key bone_name="bone.center" frame=30 rotation=(0,0,0,1)\n')


def a_spec(fixture, english, bones):
    return ("fixture " + fixture + "\n\npmx version=2.0 model_name=\"" + MODEL + "\" model_name_en=\"" + english +
            "\"\n\n" + HEAD + bones + "\n" + MOTION)


SPECS_WRITTEN = {
    "composed-plain.spec":
        a_spec("composed-plain", "composed plain",
               CENTER + SKIRT_BONE + ARM_BONE + ELBOW_BONE + WRIST_BONE + "\n" + SKIRT_QUAD + ELBOW_QUAD),
    "composed-plain-door.spec":
        a_spec("composed-plain-door", "composed plain door",
               CENTER + SKIRT_BONE + ARM_BONE + ELBOW_BONE + WRIST_BONE + INERT_BLOCK_ARM + "\n" + SKIRT_QUAD +
               ELBOW_QUAD),
    "composed-append.spec":
        a_spec("composed-append", "composed append",
               CENTER + SKIRT_BONE + SOURCE_BONE + CHILD_BONE + "\n" + SKIRT_QUAD + CHILD_QUAD),
    "composed-append-door.spec":
        a_spec("composed-append-door", "composed append door",
               CENTER + SKIRT_BONE + SOURCE_BONE + CHILD_BONE + INERT_BLOCK_CHILD + "\n" + SKIRT_QUAD + CHILD_QUAD),
    "composed-chain.spec":
        a_spec("composed-chain", "composed chain",
               CENTER + SKIRT_BONE + ARM_BONE + ELBOW_BONE + WRIST_BONE +
               'bone name="bone.arm-ik" name_en="arm root" position=(0,4,0) parent_index="bone.center"'
               ' tail_offset=(0,-1,0) flags=(rotatable, movable, visible, controllable, ik)'
               ' ik_target_bone_index="bone.wrist" ik_loop=40 ik_angle_limit=2\n'
               'ik_link bone_index="bone.elbow" angle_limit=false\n' + "\n" + SKIRT_QUAD + ELBOW_QUAD),
}

SCRIPT = """
import json
import os
import sys

import mmdm

OUT, FIXTURES = sys.argv[1], sys.argv[2]
FRAMES = [int(text) for text in sys.argv[3].split(",")]
REACH, K = float(sys.argv[4]), int(sys.argv[5])

MODELS = [
    ("composed-plain", __PLAIN__),
    ("composed-plain-door", __PLAIN__),
    ("composed-append", __APPEND__),
    ("composed-append-door", __APPEND__),
    ("composed-chain", __CHAIN__),
]

readings = {}
for model, groups in MODELS:
    mmdm.invoke_operator("new_project")
    mmdm.invoke_operator("add_model", path=os.path.join(FIXTURES, model + ".pmx"))
    mmdm.invoke_operator("open_motion", path=os.path.join(FIXTURES, model + ".vmd"))
    mmdm.invoke_operator("set_frame", frame=FRAMES[0])
    mmdm.invoke_operator("set_preview", name="export")
    per_frame = {}
    for frame in FRAMES:
        mmdm.invoke_operator("set_frame", frame=frame)
        answer = mmdm.invoke_operator("crossings", frame=frame, candidates=groups, reach_cm=REACH, k=K)
        per_frame[str(frame)] = answer["data"]
    readings[model] = per_frame

with open(OUT, "w", encoding="utf-8") as handle:
    json.dump(readings, handle, ensure_ascii=False, indent=1, sort_keys=True)
print(json.dumps({"models": sorted(readings)}))
"""


def folded(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def the_script_text():
    return (SCRIPT.replace("__PLAIN__", json.dumps(PLAIN_CANDIDATES, ensure_ascii=False))
            .replace("__APPEND__", json.dumps(APPEND_CANDIDATES, ensure_ascii=False))
            .replace("__CHAIN__", json.dumps(CHAIN_CANDIDATES, ensure_ascii=False)))


def the_samples_are_written():
    for path in (SPECS, FIXTURES):
        if os.path.isdir(path):
            shutil.rmtree(path)
        os.makedirs(path)
    for name, text in SPECS_WRITTEN.items():
        with open(os.path.join(SPECS, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    done = operator_script_support.run(MMDM, "generate_fixtures",
                                       {"spec-dir": SPECS, "output-dir": FIXTURES})
    if done.returncode != 0:
        raise AssertionError("the samples were not written (rc=%d): %s"
                             % (done.returncode, folded((done.stdout or "") + (done.stderr or ""))))
    for model in MODELS:
        for suffix in (".pmx", ".vmd"):
            if not os.path.isfile(os.path.join(FIXTURES, model + suffix)):
                raise AssertionError("the sample writer left no %s in %s" % (model + suffix, FIXTURES))


HELD = {}


def the_readings():
    if "readings" in HELD:
        return HELD["readings"]
    the_samples_are_written()
    script = os.path.join(TMP, "the-composed-candidates.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(the_script_text())
    out = os.path.join(TMP, "the-composed-candidates.json")
    done = subprocess.run([MMDM, "python", script, "--", out, FIXTURES, ",".join(str(frame) for frame in FRAMES),
                           str(REACH_CM), str(K)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("the crossings reading did not run (rc=%d): %s"
                             % (done.returncode, folded((done.stderr or "") + (done.stdout or ""))))
    with open(out, encoding="utf-8") as handle:
        HELD["readings"] = json.load(handle)
    return HELD["readings"]


def the_candidate(answer, index):
    candidates = answer.get("candidates") or []
    if len(candidates) <= index:
        raise AssertionError("the answer carries %d candidate record(s), not %d: %r"
                             % (len(candidates), index + 1, answer))
    return candidates[index]


def the_pairs_by_name(candidate):
    return {(pair["a"], pair["b"]): pair for pair in candidate.get("pairs") or []}


def the_two_answers_are_one(here, there, where):
    if len(here.get("candidates") or []) != len(there.get("candidates") or []):
        raise AssertionError("%s: %d candidate record(s) against %d"
                             % (where, len(here.get("candidates") or []), len(there.get("candidates") or [])))
    for left, right in zip(here["candidates"], there["candidates"]):
        if left["hits"] != right["hits"]:
            raise AssertionError("%s, candidate %d: hits %d against %d"
                                 % (where, left["index"], left["hits"], right["hits"]))
        if left["deepest_cm"] != right["deepest_cm"]:
            raise AssertionError("%s, candidate %d: deepest %r against %r"
                                 % (where, left["index"], left["deepest_cm"], right["deepest_cm"]))
        one, other = the_pairs_by_name(left), the_pairs_by_name(right)
        if one != other:
            raise AssertionError("%s, candidate %d: the bone pairs differ (%r against %r)"
                                 % (where, left["index"], sorted(one), sorted(other)))


def the_two_readings_are_one(here, there, where, tolerance):
    if here["hits"] != there["hits"]:
        raise AssertionError("%s: hits %d against %d" % (where, here["hits"], there["hits"]))
    if abs(here["deepest_cm"] - there["deepest_cm"]) > tolerance:
        raise AssertionError("%s: deepest %r against %r" % (where, here["deepest_cm"], there["deepest_cm"]))
    one, other = the_pairs_by_name(here), the_pairs_by_name(there)
    if set(one) != set(other):
        raise AssertionError("%s: the bone pairs differ (%r against %r)" % (where, sorted(one), sorted(other)))
    for name in one:
        for field in ("hits", "deepest_cm", "mean_cm"):
            if abs(one[name][field] - other[name][field]) > tolerance:
                raise AssertionError("%s: pair %r reads %r against %r"
                                     % (where, name, one[name][field], other[name][field]))


class TheComposedCandidatePose(unittest.TestCase):
    def test_the_composed_pose_answers_what_the_door_answers(self):
        readings = the_readings()
        moved = False
        for frame in FRAMES:
            composed = readings["composed-plain"][str(frame)]
            door = readings["composed-plain-door"][str(frame)]
            the_two_answers_are_one(composed, door, "composed-plain against its door twin, frame %d" % frame)
            moved = moved or the_candidate(composed, 2)["deepest_cm"] != the_candidate(composed, 0)["deepest_cm"]
        self.assertTrue(moved, "no turn moved a surface on this sample: the comparison has no teeth")

    def test_the_append_source_is_closed_over(self):
        readings = the_readings()
        moved = False
        for frame in FRAMES:
            composed = readings["composed-append"][str(frame)]
            door = readings["composed-append-door"][str(frame)]
            the_two_answers_are_one(composed, door, "composed-append against its door twin, frame %d" % frame)
            moved = moved or the_candidate(composed, 3)["deepest_cm"] != the_candidate(composed, 0)["deepest_cm"]
        self.assertTrue(moved, "turning the append source moved nothing: the comparison has no teeth")

    def test_a_bone_an_ik_block_turns_is_answered_by_the_solve(self):
        readings = the_readings()
        for frame in FRAMES:
            answer = readings["composed-chain"][str(frame)]
            the_two_readings_are_one(
                the_candidate(answer, 1), the_candidate(answer, 0),
                "composed-chain, the elbow's turn against the frame's own reading, frame %d" % frame, 1.0e-3)


if __name__ == "__main__":
    unittest.main()
