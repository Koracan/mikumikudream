#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 07：候选姿态知道自己属于哪一个模型。

判的是候选姿态的模型维度：一份两模型工程里，第一个模型的一根骨上握着候选，第二个模型的同号骨一个
字节也不读它；候选数按当前模型回答，别的模型的候选不算；一个模型也没有时那几格报 0 不崩。

四组读数，期望值都来自资产与产品自己的读数：
一、两模型工程里，当前模型是 0：先读模型 1 的整份骨世界矩阵，再选中模型 0 的同一根骨把 px 拖成 1.5
   （属性面板那条手势，与拖动是同一个候选），读到模型 0 那根骨的世界 x 正好移动了 1.5；这时把当前
   模型切到 1（候选还握着）再读同一份骨世界矩阵，与握候选之前逐位相同。
二、候选数按模型回答：同一份工程里候选握在模型 0 上，当前模型切到 1 之后答案报 candidate_poses=0、
   gesture_bones=[]；切回模型 0 又是 1 与那根骨的名字。
三、一个模型也没有：new_project 之后（会话都没有）答案报 candidate_poses=0，不崩。
四、单模型那一臂与今天逐格相同：一根骨上握候选 -> 候选数 1、名字是它、世界 x 移动 1.5；换一帧丢掉
   候选之后整份骨世界矩阵与握之前逐字节相同。

反证：$MMDM_GESTURE_IGNORE_MODEL=1（把模型维度从产品里拿掉，回到修复之前那条路）之上跑同一条手臂，
   "模型 1 一个字节没变"这一条必须红；同一份读数在默认路径上必须绿。

判不了什么：
- 一个模型也没有、同时手里握着候选：这条路今天没有任何产品入口能走到（装载失败不留下会话，
  new_project 把会话整个丢掉），所以第三组判的是那几格读数在没有会话时的形状，不是"空场景里的候选"。
- 跨模型一次手势动多个模型的骨不在这一批（spec 的"不在这一批"点名了），所以候选只有一个模型那一格。
- 拖动那条指针路径本身由 test_249 那一族判（同一份候选、同一处写回缝）；本模块用属性面板那条手势
  造候选，因为它与拖动读写的是同一格。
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

from test_248_a_multi_model_project_survives_the_round_trip import (  # noqa: E402
    model_segments, with_another_identity)
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t256-the-candidate-knows-its-model")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
PAIR = "assets/fixtures/collision-pair.pmx"
PAIR_B = "assets/fixtures/collision-pair.b.pmx"
MOTION = "assets/fixtures/collision-pair.vmd"
FRAME = 10
BONE = 1
COMPONENT = "px"
VALUE = 1.5
SECOND_OFFSET = -0.85
EPSILON = 1.0e-4

#   $MMDM_GESTURE_IGNORE_MODEL 只出现在反证那一条手臂上；其余手臂跑的是普通路径。
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT",
              "MMDM_PICK_IGNORE_MARKER", "MMDM_PICK_NEAREST_BONE", "MMDM_GESTURE_IGNORE_MODEL")


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def save_one_model_project():
    path = work("one-model.project.json")
    proc = run_cli("timeline_dump", "--model", PAIR, "--motion", MOTION, "--profile", "none",
                   "--scrub", str(FRAME), "--output", work("one-model.json"), "--project-save", path)
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("cannot build the one-model project this module's setup needs:\n %s" % proc.stdout)
    return path


def canonical_float(value):
    narrowed = struct.unpack("<f", struct.pack("<f", value))[0]
    return "%.9g" % narrowed


def with_second_model(source, target):
    """产品自己存下的那一份工程里，把 scene.models 那一段复制一份、换一份资产与实例平移。"""
    with open(source, encoding="utf-8") as handle:
        text = handle.read()
    segments = model_segments(source)
    if len(segments) != 1:
        raise AssertionError("the setup project %s holds %d model object(s), not 1" % (source, len(segments)))
    segment = segments[0]
    second = segment.replace("collision-pair.pmx", "collision-pair.b.pmx", 1)
    second = second.replace('"translation": [0, 0, 0]',
                            '"translation": [%s, 0, 0]' % canonical_float(SECOND_OFFSET), 1)
    second = with_another_identity(second, 2)
    if second == segment:
        raise AssertionError("the copied model segment did not change: the setup cannot tell the two references apart")
    end = text.index(segment) + len(segment)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + ",\n      " + second + text[end:])
    return target


def assert_unchanged(testcase, before, after, what):
    """两次读数逐位相同：模型 1 的整份骨世界矩阵没有因为别人的候选变过一个字节。"""
    if before == after:
        return
    moved = []
    for index in sorted(set(before) | set(after)):
        one, other = before.get(index), after.get(index)
        if one == other:
            continue
        moved.append((index, (one or {}).get("bone"), (one or {}).get("m"), (other or {}).get("m")))
    testcase.fail("%s: %d bone(s) moved, starting with %r"
                  % (what, len(moved), moved[:3]))


def identity_at(port, position):
    """点名用的是身份，不是位置：位置 -> 此刻读数报出的那个身份（越界由它自己说，这里不猜）。"""
    answer = port.ask_json({"op": "run_operator", "operator": "state", "context": "invoke", "params": {}})
    order = (answer.get("data") or {}).get("model_order") or []
    if position >= len(order):
        raise AssertionError("the scene's order cell holds %d identities %r, and this call names position %d"
                             % (len(order), order, position))
    return order[position]


class TheCandidateKnowsItsModel(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.one_model = save_one_model_project()
        cls.two_model = with_second_model(cls.one_model, work("two-model.project.json"))
        references = [json.loads(segment)["reference"] for segment in model_segments(cls.two_model)]
        if len(references) != 2 or references[0] == references[1]:
            raise AssertionError("the setup project does not name two different references: %r" % (references,))

    def a_session(self, project, env=None):
        port = PortOnAHostWithNoWindow("t256-" + os.path.basename(project) + ("-" + "-".join(sorted(env or ()))),
                                       env=env)
        port.__enter__()
        self.addCleanup(port.close)
        answer = self.ask(port, "open_project", path=project)
        self.assertTrue(answer["ok"], "the project %s cannot be opened: %r" % (project, answer.get("text")))
        return port

    def ask(self, port, operator, **params):
        return port.ask_json({"op": "run_operator", "operator": operator, "context": "invoke",
                              "params": dict((name, str(value)) for name, value in params.items())})

    def state(self, port):
        answer = self.ask(port, "state")
        self.assertTrue(answer["ok"], "the state reading was refused: %r" % (answer.get("text"),))
        return answer["data"]

    def bones(self, port, name):
        path = work(name + ".bones.jsonl")
        answer = self.ask(port, "dump_bones", output=path)
        self.assertTrue(answer["ok"], "the bone exit was refused: %r" % (answer.get("text"),))
        rows = {}
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    row = json.loads(line)
                    rows[row["idx"]] = row
        return rows

    def hold_the_candidate(self, port, model, value=VALUE):
        self.assertTrue(self.ask(port, "select_bone", index=BONE, model=identity_at(port, model))["ok"],
                        "the selection cannot land on model %d's bone #%d" % (model, BONE))
        before = self.state(port)
        answer = self.ask(port, "edit_pose", component=COMPONENT, value=value, phase="preview")
        self.assertTrue(answer["ok"], "the candidate was refused: %r" % (answer.get("text"),))
        after = self.state(port)
        self.assertEqual(after["undo_depth"], before["undo_depth"],
                         "holding a candidate is not an edit: the undo stack moved %r -> %r"
                         % (before["undo_depth"], after["undo_depth"]))
        return after

    # ---- 一、别人的候选动不了这个模型的骨 ------------------------------------------------------

    def test_the_second_models_same_bone_does_not_take_the_first_models_candidate(self):
        port = self.a_session(self.two_model)
        self.assertEqual(self.state(port)["model_index"], 0, "a project opens on model 0")
        #   模型 1 的读数要在当前模型是它的时候取：骨世界矩阵里带着实例平移，两份读数必须读同一个模型。
        self.assertTrue(self.ask(port, "select_bone", index=BONE, model=identity_at(port, 1))["ok"], "the selection cannot land on model 1")
        other_before = self.bones(port, "model-1-before")
        self.assertTrue(self.ask(port, "select_bone", index=BONE, model=identity_at(port, 0))["ok"],
                        "the selection cannot go back to model 0")
        first_before = self.bones(port, "model-0-before")
        held = self.hold_the_candidate(port, 0)
        first_after = self.bones(port, "model-0-held")
        if BONE not in first_before or BONE not in first_after:
            raise AssertionError("the bone exit does not describe bone #%d: %r" % (BONE, sorted(first_before)))
        moved = first_after[BONE]["m"][3] - first_before[BONE]["m"][3]
        self.assertAlmostEqual(moved, VALUE, places=3,
                               msg="the candidate says px=%s on model 0's bone #%d, and its world x moved by %r"
                                   % (VALUE, BONE, moved))

        self.assertTrue(self.ask(port, "select_bone", index=BONE, model=identity_at(port, 1))["ok"],
                        "the selection cannot land on model 1")
        other_after = self.bones(port, "model-1-held")
        assert_unchanged(self, other_before, other_after,
                         "model 0 holds the candidate and model 1 is the current model (the candidate belongs to"
                         " model 0, whose bone #%d moved by %r)" % (BONE, held.get("candidate_poses")))

    # ---- 二、候选数按当前模型回答 --------------------------------------------------------------

    def test_the_candidate_count_is_the_current_models(self):
        port = self.a_session(self.two_model)
        name = self.bones(port, "count-model-0").get(BONE, {}).get("bone")
        self.assertTrue(name, "the bone exit does not name bone #%d" % BONE)
        held = self.hold_the_candidate(port, 0)
        self.assertEqual(held.get("candidate_poses"), 1,
                         "the current model holds one candidate pose, the answer says %r"
                         % (held.get("candidate_poses"),))
        self.assertEqual(list(held.get("gesture_bones") or ()), [name],
                         "the candidate pose is on model 0's %r, the answer says %r"
                         % (name, held.get("gesture_bones")))
        self.assertTrue(self.ask(port, "select_bone", index=BONE, model=identity_at(port, 1))["ok"],
                        "the selection cannot land on model 1")
        elsewhere = self.state(port)
        self.assertEqual(elsewhere["model_index"], 1, "the current model did not move to model 1")
        self.assertEqual(elsewhere.get("candidate_poses"), 0,
                         "the candidate belongs to model 0, and the answer says the current model (1) holds %r"
                         % (elsewhere.get("candidate_poses"),))
        self.assertEqual(list(elsewhere.get("gesture_bones") or ()), [],
                         "the candidate belongs to model 0, the answer gives model 1 %r"
                         % (elsewhere.get("gesture_bones"),))
        self.assertTrue(self.ask(port, "select_bone", index=BONE, model=identity_at(port, 0))["ok"],
                        "the selection cannot go back to model 0")
        back = self.state(port)
        self.assertEqual(back.get("candidate_poses"), 1,
                         "back on model 0 the candidate is still held, the answer says %r"
                         % (back.get("candidate_poses"),))

    # ---- 三、一个模型也没有 --------------------------------------------------------------------

    def test_no_model_at_all_reports_no_candidate(self):
        port = PortOnAHostWithNoWindow("t256-empty")
        port.__enter__()
        self.addCleanup(port.close)
        self.assertTrue(self.ask(port, "new_project")["ok"], "new project was refused")
        state = self.state(port)
        #   票 04：新工程不是"没有会话"，而是一份空工程：有会话、0 份模型、当前模型那一格缺席。
        self.assertTrue(state.get("has_session"), "new project left no session: %r" % (state,))
        self.assertEqual(state.get("instances"), 0, "new project holds a model: %r" % (state,))
        self.assertFalse(state.get("has_model"), "a fresh session reports a model: %r" % (state,))
        self.assertNotIn("model_index", state, "an empty scene answers a current-model cell: %r" % (state,))
        self.assertEqual(state.get("candidate_poses"), 0,
                         "with no model the answer still reports %r candidate pose(s)"
                         % (state.get("candidate_poses"),))

    # ---- 四、单模型那一臂与今天逐格相同 --------------------------------------------------------

    def test_one_model_holds_the_candidate_the_way_it_always_did(self):
        port = self.a_session(self.one_model)
        before = self.bones(port, "one-model-before")
        held = self.hold_the_candidate(port, 0)
        name = before.get(BONE, {}).get("bone")
        self.assertTrue(name, "the bone exit does not name bone #%d" % BONE)
        self.assertEqual(held.get("candidate_poses"), 1,
                         "the one-model session holds one candidate pose, the answer says %r"
                         % (held.get("candidate_poses"),))
        self.assertEqual(list(held.get("gesture_bones") or ()), [name],
                         "the candidate pose is on %r, the answer says %r" % (name, held.get("gesture_bones")))
        after = self.bones(port, "one-model-held")
        moved = after[BONE]["m"][3] - before[BONE]["m"][3]
        self.assertAlmostEqual(moved, VALUE, places=3,
                               msg="the candidate says px=%s and the world x of bone #%d moved by %r"
                                   % (VALUE, BONE, moved))
        #   丢掉候选而不换帧、不落笔：撤销那一条门先清候选，再因为栈是空的而报"没有可撤销的"。
        dropped = self.ask(port, "undo")
        self.assertEqual(self.state(port).get("candidate_poses"), 0,
                         "dropping the candidate left %r candidate pose(s) held"
                         % (self.state(port).get("candidate_poses"),))
        self.assertIn("nothing to undo", str(dropped.get("text")),
                      "the setup needs an empty undo stack, and this session says %r" % (dropped.get("text"),))
        back = self.bones(port, "one-model-back")
        assert_unchanged(self, before, back, "after the candidate was dropped the pose is the one the keys put there")

    # ---- 反证：把模型维度拿掉，同一条判据必须红 -------------------------------------------------

    def test_with_the_model_dimension_taken_out_the_same_reading_goes_red(self):
        port = self.a_session(self.two_model, env={"MMDM_GESTURE_IGNORE_MODEL": "1"})
        self.assertTrue(self.ask(port, "select_bone", index=BONE, model=identity_at(port, 1))["ok"], "the selection cannot land on model 1")
        other_before = self.bones(port, "injected-model-1-before")
        self.hold_the_candidate(port, 0)
        self.assertTrue(self.ask(port, "select_bone", index=BONE, model=identity_at(port, 1))["ok"],
                        "the selection cannot land on model 1")
        other_after = self.bones(port, "injected-model-1-held")
        with self.assertRaises(AssertionError):
            assert_unchanged(self, other_before, other_after,
                             "the model dimension is taken out of the product ($MMDM_GESTURE_IGNORE_MODEL=1): model 1"
                             " must be seen taking model 0's candidate, so this reading has to go red")


if __name__ == "__main__":
    unittest.main()
