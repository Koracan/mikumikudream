#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 05：当前模型就是选择里那一格（ADR 0026），一切按模型回答的读数读它。

判的是「当前模型那一格由谁回答、谁在读它」：借会话与编辑写回不再钉 0，属性面板、姿态读数、
拾取跟着它走，越界按名拒绝而不是读成 0。

四组读数，期望值都来自资产或产品自己写下的字节：
一、两模型工程里把选择落到第二个模型（select_bone 的 --model）：state 报的 model_index /
   model_reference / model_name 是它，选中的骨是它那一根；落第一个模型（不给 --model）就是第一个。
   单模型那一臂与今天逐格相同（index 0，reference 是唯一那一条）。
二、落一个键写进第二个模型的 motion：存盘之后 scene.models[1] 变了，scene.models[0] 一个字节没变；
   反臂（选择在第一个模型上）正好相反——这条判据分得清两个模型。
三、撤销一次：两段都回到编辑之前，整份文档逐字节相同。
四、属性面板 / 姿态读数 / 拾取跟着当前模型：dump_bones 的骨世界坐标在第二臂上整份平移了工程里
   第二模型写下的那个实例平移；拾取在第一个模型的标记像素上命中，切到第二个模型之后同一个像素
   不再命中，而它的标记在别处（同一条水平线上扫到的命中点离得更远）。

判不了什么：
- 指针拖拽那一条链（gizmo_mouse）要窗口，本模块用的是无窗口宿主；拖动写成键的那一处写回缝
  与 edit_pose / keypose 是同一条，由第二条与既有的姿态判据看着；候选姿态的模型维度是票 07。
- 叠加层画出来的像素不是本模块的事（test_154 那一族判像素）；本模块判的是它的输入（当前模型的
  求值结果与选中骨），也就是第二条 / 第四条的读数。
- 工程往返本身（装得下、存得住）由 test_248 判；本模块只在它成立的前提下判「谁被写」。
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

from control_port_support import run_code  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t253-current-model")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
PAIR = "assets/fixtures/collision-pair.pmx"
PAIR_B = "assets/fixtures/collision-pair.b.pmx"
MOTION = "assets/fixtures/collision-pair.vmd"
FRAME = 10
EDIT_FRAME = 5
EDIT_BONE = 1
EDIT_COMPONENT = "px"
EDIT_VALUE = 1.5
SECOND_OFFSET = -0.85

INJECTIONS = ("MMDM_TIMELINE_TIME_BASE",)


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def gizmo_report(name, *argv, model=PAIR):
    report = work(name + ".gizmo.json")
    proc = run_cli("gizmo_dump", "--model", model, "--motion", MOTION, "--frame", str(FRAME),
                   "--profile", "none", "--output", report, *(argv or ("--op", "pick:640,400")))
    if proc.returncode != 0 or not os.path.isfile(report):
        raise AssertionError("the gizmo reading this module's setup needs cannot be produced:\n%s\n%s"
                             % (proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        return json.load(handle)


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


def identity_at(port, position):
    """点名用的是身份，不是位置：位置 -> 此刻读数报出的那个身份（越界由它自己说，这里不猜）。"""
    answer = entry_answer(port, "state")
    order = (answer.get("data") or {}).get("model_order") or []
    if position >= len(order):
        raise AssertionError("the scene's order cell holds %d identities %r, and this call names position %d"
                             % (len(order), order, position))
    return order[position]


def entry_answer(port, name, params=None, entry="invoke_operator", with_state=False):
    """One module entry named once by the script; the cells below are what that script saw."""
    code = ("try:\n"
            "    result['answer'] = mmdm.%s(%r, **%r)\n"
            "except Exception as exc:\n"
            "    result['error'] = type(exc).__name__\n"
            "    result['exit_code'] = getattr(exc, 'exit_code', 1)\n"
            "    result['text'] = str(exc)\n" % (entry, name, dict(params or {})))
    if with_state:
        code += "result['state'] = mmdm.invoke_operator('state')['data']\n"
    seen = (run_code(port.port, "import mmdm\n" + code) or {}).get("result") or {}
    if "answer" in seen:
        log = seen["answer"].get("log") or []
        return {"ok": True, "exit_code": 0, "refused": False, "log": log,
                "text": "\n".join(str(line) for line in log), "data": seen["answer"].get("data"),
                "state": seen.get("state") or {}}
    return {"ok": False, "exit_code": seen.get("exit_code"), "refused": seen.get("exit_code") == 2,
            "error": seen.get("error"), "log": [], "text": str(seen.get("text") or ""),
            "state": seen.get("state") or {}}



class TheCurrentModelIsACell(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.one_model = save_one_model_project()
        cls.two_model = with_second_model(cls.one_model, work("two-model.project.json"))
        cls.references = [json.loads(segment)["reference"] for segment in model_segments(cls.two_model)]
        if len(cls.references) != 2 or cls.references[0] == cls.references[1]:
            raise AssertionError("the setup project does not name two different references: %r" % (cls.references,))
        cls.names = [gizmo_report("name-a", model=PAIR)["model_name"],
                     gizmo_report("name-b", model=PAIR_B)["model_name"]]
        if cls.names[0] == cls.names[1]:
            raise AssertionError("the two assets carry the same model name (%r): the name cell cannot tell the two "
                                 "models apart" % (cls.names[0],))

    # ---- 产品面：一次无窗口会话，一条命令 -> 一次回答 ------------------------------------------

    def a_session(self, project):
        port = PortOnAHostWithNoWindow("t253-" + os.path.basename(project))
        port.__enter__()
        self.addCleanup(port.close)
        answer = self.ask(port, "open_project", path=project)
        self.assertTrue(answer["ok"], "the project %s cannot be opened: %r" % (project, answer.get("text")))
        return port

    def ask(self, port, operator, **params):
        return entry_answer(port, operator, dict((name, str(value)) for name, value in params.items()))

    def state(self, port):
        answer = self.ask(port, "state")
        self.assertTrue(answer["ok"], "the state reading was refused: %r" % (answer.get("text"),))
        return answer["data"]

    def the_reading_names_the_model(self, state, index, reference, name):
        self.assertEqual(state.get("model_index"), index,
                         "the state reading reports model_index=%r, and the selection is on model %d"
                         % (state.get("model_index"), index))
        self.assertEqual(state.get("model_reference"), reference,
                         "the state reading reports model_reference=%r, and model %d's reference is %r"
                         % (state.get("model_reference"), index, reference))
        self.assertEqual(state.get("model_name"), name,
                         "the state reading reports model_name=%r, and model %d is the asset named %r"
                         % (state.get("model_name"), index, name))

    # ---- 一、当前模型就是选择里那一格 ----------------------------------------------------------

    def test_the_reading_names_the_model_the_selection_landed_on(self):
        port = self.a_session(self.two_model)
        before = self.state(port)
        self.the_reading_names_the_model(before, 0, self.references[0], self.names[0])
        self.assertEqual(before.get("selected_bone", -1), -1, "a project opens with no bone selected: %r" % (before,))

        answer = self.ask(port, "select_bone", index=EDIT_BONE, model=identity_at(port, 1))
        self.assertTrue(answer["ok"], "selecting bone %d of model 1 was refused: %r" % (EDIT_BONE, answer.get("text")))
        self.assertIn("model 1", answer["text"],
                      "the select answer does not name the model it landed on: %r" % (answer["text"],))
        self.assertIn(self.references[1], answer["text"],
                      "the select answer does not name that model's reference (%r): %r"
                      % (self.references[1], answer["text"]))
        after = self.state(port)
        self.the_reading_names_the_model(after, 1, self.references[1], self.names[1])
        self.assertEqual(after.get("selected_bone"), EDIT_BONE,
                         "the selection is bone %d of model 1, the reading says %r"
                         % (EDIT_BONE, after.get("selected_bone")))

    def test_one_model_project_still_reads_the_only_model(self):
        port = self.a_session(self.one_model)
        answer = self.ask(port, "select_bone", index=EDIT_BONE)
        self.assertTrue(answer["ok"], "selecting bone %d without a model index was refused: %r"
                        % (EDIT_BONE, answer.get("text")))
        state = self.state(port)
        self.the_reading_names_the_model(state, 0, json.loads(model_segments(self.one_model)[0])["reference"],
                                         gizmo_report("name-one")["model_name"])
        self.assertEqual(state.get("selected_bone"), EDIT_BONE, "%r" % (state,))

    # ---- 二、落一个键只落在当前模型 ------------------------------------------------------------

    def the_saved_segments_after_an_edit(self, model):
        port = self.a_session(self.two_model)
        if model is None:
            answer = self.ask(port, "select_bone", index=EDIT_BONE)
        else:
            answer = self.ask(port, "select_bone", index=EDIT_BONE, model=identity_at(port, model))
        self.assertTrue(answer["ok"], "selecting bone %d of model %r was refused: %r"
                        % (EDIT_BONE, model, answer.get("text")))
        self.assertTrue(self.ask(port, "set_frame", frame=EDIT_FRAME)["ok"], "the session cannot stand on frame %d"
                        % EDIT_FRAME)
        edit = self.ask(port, "edit_pose", component=EDIT_COMPONENT, value=EDIT_VALUE)
        self.assertTrue(edit["ok"], "the edit was refused: %r" % (edit.get("text"),))
        saved = work("edited-%s.project.json" % (model,))
        answer = self.ask(port, "save_project", path=saved)
        self.assertTrue(answer["ok"], "the session cannot be saved: %r" % (answer.get("text"),))
        return saved

    def one_key_landed_on(self, before, after, model):
        self.assertEqual(len(after), 2, "the file that was saved holds %d model object(s)" % len(after))
        self.assertNotEqual(before[model], after[model],
                            "model %d's segment did not change: the edit did not land on the current model" % model)
        self.assertEqual(before[1 - model], after[1 - model],
                         "model %d's segment changed while the current model was model %d:\n before %r\n  after %r"
                         % (1 - model, model, before[1 - model][:300], after[1 - model][:300]))

    def test_a_key_written_on_the_second_model_leaves_the_first_byte_for_byte(self):
        saved = self.the_saved_segments_after_an_edit(1)
        self.one_key_landed_on(model_segments(self.two_model), model_segments(saved), 1)

    def test_a_key_written_on_the_first_model_leaves_the_second_byte_for_byte(self):
        saved = self.the_saved_segments_after_an_edit(None)
        self.one_key_landed_on(model_segments(self.two_model), model_segments(saved), 0)

    # ---- 三、撤销一次只回到当前模型那一步 ------------------------------------------------------

    def test_undo_returns_both_models_to_the_bytes_before_the_edit(self):
        port = self.a_session(self.two_model)
        self.assertTrue(self.ask(port, "select_bone", index=EDIT_BONE, model=identity_at(port, 1))["ok"], "the selection cannot land")
        before = self.state(port)
        self.assertTrue(self.ask(port, "set_frame", frame=EDIT_FRAME)["ok"], "the session cannot stand on frame 5")
        self.assertTrue(self.ask(port, "edit_pose", component=EDIT_COMPONENT, value=EDIT_VALUE)["ok"],
                        "the edit was refused")
        edited = self.state(port)
        self.assertEqual(edited["undo_depth"], before["undo_depth"] + 1,
                         "one edit has to land exactly one undo entry: %r -> %r" % (before, edited))
        undo = self.ask(port, "undo")
        self.assertTrue(undo["ok"], "the undo was refused: %r" % (undo.get("text"),))
        undone = self.state(port)
        self.assertEqual(undone["undo_cursor"], before["undo_cursor"],
                         "the undo did not return the cursor to where the edit started: %r -> %r"
                         % (before, undone))
        saved = work("undone.project.json")
        self.assertTrue(self.ask(port, "save_project", path=saved)["ok"], "the session cannot be saved")
        self.assertEqual(model_segments(saved), model_segments(self.two_model),
                         "after one edit and one undo the two models are not the two segments the file had:\n"
                         " before %r\n  after %r"
                         % ([segment[:200] for segment in model_segments(self.two_model)],
                            [segment[:200] for segment in model_segments(saved)]))

    # ---- 四、属性面板 / 姿态读数 / 拾取跟着当前模型 --------------------------------------------

    def bone_exit(self, port, name):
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

    def test_the_pose_reading_is_the_current_models_pose(self):
        port = self.a_session(self.two_model)
        first = self.bone_exit(port, "bones-model-0")
        self.assertTrue(self.ask(port, "select_bone", index=EDIT_BONE, model=identity_at(port, 1))["ok"], "the selection cannot land")
        second = self.bone_exit(port, "bones-model-1")
        self.assertEqual(set(first), set(second),
                         "the two readings do not describe the same skeleton: %r vs %r" % (sorted(first), sorted(second)))
        self.assertGreater(len(first), EDIT_BONE, "the asset has at least %d bones" % (EDIT_BONE + 1))
        name = first[EDIT_BONE]["bone"]
        self.assertEqual(second[EDIT_BONE]["bone"], name,
                         "both models carry the bone named %r at index %d, the reading says %r"
                         % (name, EDIT_BONE, second[EDIT_BONE]["bone"]))
        for axis, offset in enumerate((SECOND_OFFSET, 0.0, 0.0)):
            moved = second[EDIT_BONE]["m"][3 + 4 * axis] - first[EDIT_BONE]["m"][3 + 4 * axis]
            self.assertAlmostEqual(moved, offset, places=4,
                                   msg="the second model is the same asset placed at x=%s; its bone %d world %s moved by "
                                       "%r between the two readings, and the instance transform says %r"
                                       % (SECOND_OFFSET, EDIT_BONE, "xyz"[axis], moved, offset))

    def test_the_pick_reads_the_current_models_skeleton(self):
        pixel = self.the_marker_pixel_of_bone(EDIT_BONE)
        port = self.a_session(self.two_model)
        hit = self.ask(port, "pick", x=pixel[0], y=pixel[1])
        self.assertIn("selected bone #%d" % EDIT_BONE, hit["text"],
                      "the pixel %r that the product reports as this bone's marker does not pick it: %r"
                      % (pixel, hit["text"]))
        self.assertTrue(self.ask(port, "select_bone", index=EDIT_BONE, model=identity_at(port, 1))["ok"], "the selection cannot land")
        miss = self.ask(port, "pick", x=pixel[0], y=pixel[1])
        self.assertIn("no bone was hit", miss["text"],
                      "the same pixel still picks a bone while the current model is the one placed at x=%s - "
                      "the pick did not follow the current model: %r" % (SECOND_OFFSET, miss["text"]))
        found = None
        for delta in range(0, 41):
            for x in (pixel[0] - delta, pixel[0] + delta):
                answer = self.ask(port, "pick", x=x, y=pixel[1])
                if "selected bone #%d" % EDIT_BONE in answer["text"]:
                    found = x
                    break
            if found is not None:
                break
        self.assertIsNotNone(found, "the second model's bone %d marker cannot be picked anywhere on the row y=%d "
                                    "(the product reports the other model's marker at x=%d)" % (EDIT_BONE, pixel[1], pixel[0]))
        self.assertGreaterEqual(abs(found - pixel[0]), 10,
                                "the second model's marker is at x=%d, only %d px from the first model's (%d): the two "
                                "readings cannot tell which model the pick came from"
                                % (found, abs(found - pixel[0]), pixel[0]))

    def the_marker_pixel_of_bone(self, bone):
        report = gizmo_report("marker", "--op", "pick:640,400")
        for candidate in report["results"][0]["candidates"]:
            if candidate["bone"] == bone:
                return (int(round(candidate["marker"][0])), int(round(candidate["marker"][1])))
        raise AssertionError("the product reports no marker for bone %d on frame %d: %r"
                             % (bone, FRAME, report["results"][0]["candidates"]))

    # ---- 越界按名拒绝 ------------------------------------------------------------------------

    def test_a_model_index_the_scene_does_not_have_is_refused_by_name(self):
        port = self.a_session(self.two_model)
        self.assertTrue(self.ask(port, "select_bone", index=EDIT_BONE, model=identity_at(port, 1))["ok"], "the selection cannot land")
        before = self.state(port)
        answer = self.ask(port, "select_bone", index=EDIT_BONE, model="#9")
        self.assertFalse(answer["ok"], "a model identity the scene does not carry was accepted: %r"
                         % (answer.get("text"),))
        self.assertIn("#9", answer["text"], "the refusal does not name the identity asked for: %r"
                      % (answer["text"],))
        self.assertIn("2 model instance", answer["text"],
                      "the refusal does not name how many models the scene has: %r" % (answer["text"],))
        after = self.state(port)
        self.assertEqual(after, before,
                         "a refused selection changed the session's own reading (a name the scene does not carry must not be"
                         " read as a position): %r -> %r" % (before, after))

    # ---- 反证：判据自己能被改坏的答案判红 ----------------------------------------------------

    def test_a_doctored_answer_is_caught(self):
        port = self.a_session(self.two_model)
        self.assertTrue(self.ask(port, "select_bone", index=EDIT_BONE, model=identity_at(port, 1))["ok"], "the selection cannot land")
        state = self.state(port)
        self.the_reading_names_the_model(state, 1, self.references[1], self.names[1])
        wrong_index = dict(state)
        wrong_index["model_index"] = 0
        with self.assertRaises(AssertionError):
            self.the_reading_names_the_model(wrong_index, 1, self.references[1], self.names[1])
        wrong_reference = dict(state)
        wrong_reference["model_reference"] = self.references[0]
        with self.assertRaises(AssertionError):
            self.the_reading_names_the_model(wrong_reference, 1, self.references[1], self.names[1])
        wrong_name = dict(state)
        wrong_name["model_name"] = self.names[0]
        with self.assertRaises(AssertionError):
            self.the_reading_names_the_model(wrong_name, 1, self.references[1], self.names[1])

        before = model_segments(self.two_model)
        on_the_first = model_segments(self.the_saved_segments_after_an_edit(0))
        on_the_second = model_segments(self.the_saved_segments_after_an_edit(1))
        self.one_key_landed_on(before, on_the_first, 0)
        self.one_key_landed_on(before, on_the_second, 1)
        with self.assertRaises(AssertionError):
            self.one_key_landed_on(before, before, 0)
        with self.assertRaises(AssertionError):
            self.one_key_landed_on(before, [on_the_first[0], on_the_second[1]], 0)


if __name__ == "__main__":
    unittest.main()
