#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 09：时间轴那几格派生量跟着当前模型。

判的是「动作末尾 / 真实最大键帧 / 编辑之后的重算 / 摘要与工程证据」按当前模型回答，而不是按第一个。
一份两模型工程：两份动作各自的末尾不同（第二份在它自己的末尾之外又被本模块按同一份 VMD 的字节接长了
几帧，两份的期望值都由本模块从资产与这份输入文档自己算），切到第二个模型读数就换成它的，切回来又换
回去。

四组读数：
一、两模型工程（两份动作的末尾是 30 与 60）：state 的 end_frame 是会话的那一格——全部实例的键里
   最大的那一帧，装载之后就是 60；把选择落到第二个模型、再切回第一个，它一直是 60。把最长那一份末尾以外
   的键逐条删掉，它才跟着缩（50 / 40 / 30），最后落在另一份自己的末尾上。
二、在第一个模型末尾之外、第二个模型自己的动作之内落一个键：两格都不动（那个键落在第二个模型本来
   就有的跨度里），第一个模型那一段字节一个字节没变，它自己的最大键帧仍是原来的那个数。
三、编辑之后的重算：删掉第二个模型末尾的那一个键，end_frame 缩到它自己的下一档，第一个模型不动；
   撤销之后两格都回到原值（存盘两段与编辑前逐字节相同）。
四、摘要与工程证据里报的模型身份是当前模型：每一条答案自带的 state 那一块报 model_index /
   model_reference / model_name 与 instances 是当前那一个，存盘答案自己点名的 reference 也是它。
五、单个模型时与今天逐格相同：end_frame 等于那份动作的最大帧，删掉末尾那一个键跟着缩，撤销回原值。

判不了什么：
- 票里那句「在第二个模型末尾之外落一个键：动作末尾跟着长」不在本模块：写回缝在票 10 之后不再拿末尾
  当门槛，本模块的第二条把键落在第二个模型自己的跨度之内（第一个模型之外、第二个模型之内），判的是
  「两格都不动」那半边；「跟着长」那半边由票 10 判。ik_takeover 自己那条 [0, motion.max_frame] 前置判定
  不在写回缝上，也不在本模块的射程。
- 「哪一份模型自己的末尾」这一格不在本模块：这条缝上报的是会话那一格（并集），一份模型自己的末尾
  只用工程文件里它那一段的字节判。
- 相机轨是场景的一份（不是每个模型一份），本模块的两模型工程里没有相机键；镜头键把会话那一格推后这
  一条由镜头轨自己的判据判。
- 像素与装配（第二个模型画出来是什么样）不在本模块。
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

import fixture_bytes as fb  # noqa: E402
from test_248_a_multi_model_project_survives_the_round_trip import (  # noqa: E402
    model_segments, with_second_model)
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
from control_port_support import run_code  # noqa: E402

import tmp_root  # noqa: E402


def run_operator(port, name, params=None):
    named = "".join(", %s=%r" % (key, str(value)) for key, value in sorted((params or {}).items()))
    answer = run_code(port.port, "import mmdm\n"
                            "try:\n"
                            "    result['answer'] = mmdm.invoke_operator(%r%s)\n"
                            "except Exception as exc:\n"
                            "    code = getattr(exc, 'exit_code', 1)\n"
                            "    lines = list((getattr(exc, 'result', None) or {}).get('log') or [])\n"
                            "    result.update(ok=False, exit_code=code, refused=code == 2, log=lines, text=str(exc),\n"
                            "                  refusal=str(exc), exception=type(exc).__name__)\n" % (name, named))
    seen = answer.get("result") or {}
    if "answer" in seen:
        ran = dict(seen["answer"])
        ran["text"] = "\n".join(ran.get("log") or [])
        ran["exit_code"] = 0
        ran["refused"] = False
        return ran
    seen.setdefault("exit_code", 1)
    seen.setdefault("refused", False)
    if seen.get("log"):
        seen["text"] = "\n".join(seen["log"])
    seen.setdefault("text", answer.get("message") or "")
    return seen


TMP = tmp_root.tmp_dir("t259-range-follows-the-model")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PAIR = os.path.join(FIXTURES, "collision-pair.pmx")
PAIR_B = os.path.join(FIXTURES, "collision-pair.b.pmx")
MOTION = os.path.join(FIXTURES, "two-key-attribution.vmd")
BONE = "全ての親"
BONE_ROW = "bone:0"
#: 第二份动作在自己的 30 之外再长出来的那几帧：两格因此分得开（第一份 30、第二份 60）。
EXTRA_FRAMES = (40, 50, 60)
IN_BETWEEN = 45
FRAME = 0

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


def read_text(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def the_motions_key_frames(path):
    """这份 VMD 写下的每一帧（骨 / 形态 / IK / 相机）：期望值的来源是资产自己的字节。"""
    document = fb.vmd(read_bytes(path))
    frames = [key["frame"] for key in document["bone_keys"]]
    frames += [key["frame"] for key in document["morph_keys"]]
    frames += [key["frame"] for key in document["ik_keys"]]
    frames += list(document["camera_keys"])
    return frames


def the_largest_key_frame_of(segment):
    """工程文件里某一段 scene.models 自己的最大键帧（从字节算，不从被测实现读）。"""
    parsed = json.loads(segment)
    frames = []
    motion = parsed.get("motion") or {}
    for kind in ("bone_tracks", "morph_tracks", "ik_tracks", "controller_tracks"):
        for track in motion.get(kind) or []:
            frames += [key["frame"] for key in track.get("keys") or []]
    return max(frames) if frames else 0


def save_one_model_project():
    path = work("one-model.project.json")
    report = work("one-model.json")
    proc = run_cli("timeline_dump", "--model", PAIR, "--motion", MOTION, "--profile", "none",
                   "--scrub", str(FRAME), "--output", report, "--project-save", path)
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("cannot build the one-model project this module's setup needs:\n%s" % proc.stdout)
    return path, json.loads(read_text(report))


def with_a_longer_second_model(source, target, extra_frames):
    """两模型工程里第二份的动作在它自己末尾之外再长几帧：两份动作的末尾因此分得开。"""
    text = read_text(source)
    segments = model_segments(source)
    if len(segments) != 2:
        raise AssertionError("the setup project %s holds %d model object(s), not 2" % (source, len(segments)))
    second = json.loads(segments[1])
    tracks = second["motion"]["bone_tracks"]
    if len(tracks) != 1 or not tracks[0]["keys"]:
        raise AssertionError("the premise of this setup does not hold: the second model's motion has %d bone track(s)"
                             % len(tracks))
    last = tracks[0]["keys"][-1]
    for frame in extra_frames:
        extra = dict(last)
        extra["frame"] = frame
        tracks[0]["keys"].append(extra)
    replacement = json.dumps(second, ensure_ascii=False, separators=(",", ":"))
    at = text.index(segments[1])
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:at] + replacement + text[at + len(segments[1]):])
    return target


def gizmo_model_name(name, model):
    report = work(name + ".gizmo.json")
    proc = run_cli("gizmo_dump", "--model", model, "--frame", str(FRAME), "--profile", "none",
                   "--output", report, "--op", "pick:640,400")
    if proc.returncode != 0 or not os.path.isfile(report):
        raise AssertionError("the model-name reading this module's setup needs cannot be produced:\n%s\n%s"
                             % (proc.stdout, proc.stderr))
    return json.loads(read_text(report))["model_name"]


def identity_at(port, position):
    """点名用的是身份，不是位置：位置 -> 此刻读数报出的那个身份（越界由它自己说，这里不猜）。"""
    answer = run_operator(port, "state")
    order = (answer.get("data") or {}).get("model_order") or []
    if position >= len(order):
        raise AssertionError("the scene's order cell holds %d identities %r, and this call names position %d"
                             % (len(order), order, position))
    return order[position]


class TheDerivedQuantitiesFollowTheCurrentModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.one_model, cls.one_reading = save_one_model_project()
        cls.two_model = with_a_longer_second_model(
            with_second_model(cls.one_model, work("two-model.project.json")),
            work("two-model-split.project.json"), EXTRA_FRAMES)
        cls.frames = the_motions_key_frames(MOTION)
        cls.first_end = max(cls.frames)
        cls.second_end = max(list(cls.frames) + list(EXTRA_FRAMES))
        #: 删掉第二个模型末尾那一个键（它在第二份动作的 60）之后它自己的最大帧。
        cls.second_end_after_the_delete = max(list(cls.frames) + [frame for frame in EXTRA_FRAMES
                                                                 if frame < cls.second_end])
        #: 把最长那一份末尾以外的键逐条删掉之后，会话那一格依次读到的值（从资产字节算，不从被测实现读）。
        cls.ends_after_each_delete = [max(list(cls.frames) + [frame for frame in EXTRA_FRAMES if frame < deleted])
                                      for deleted in sorted(EXTRA_FRAMES, reverse=True)]
        if not (0 < cls.first_end < cls.second_end):
            raise AssertionError("the two actions' ends are %d and %d: this setup cannot tell the two models apart"
                                 % (cls.first_end, cls.second_end))
        if cls.second_end_after_the_delete >= cls.second_end:
            raise AssertionError("deleting the last key would not shrink the end: %d -> %d"
                                 % (cls.second_end, cls.second_end_after_the_delete))
        if cls.ends_after_each_delete[-1] != cls.first_end:
            raise AssertionError("deleting every key past the first model's end leaves %d, and that model's own end"
                                 " is %d: this setup cannot reach the other model's end"
                                 % (cls.ends_after_each_delete[-1], cls.first_end))
        if not (cls.first_end < IN_BETWEEN < cls.second_end):
            raise AssertionError("the frame %d is not between the two ends (%d, %d)"
                                 % (IN_BETWEEN, cls.first_end, cls.second_end))
        if cls.one_reading.get("live_max_frame") != cls.first_end:
            raise AssertionError("the one-model premise does not hold: the product reads live_max_frame=%r and the "
                                 "asset's largest key frame is %d"
                                 % (cls.one_reading.get("live_max_frame"), cls.first_end))
        cls.references = [json.loads(segment)["reference"] for segment in model_segments(cls.two_model)]
        cls.names = [gizmo_model_name("name-a", PAIR), gizmo_model_name("name-b", PAIR_B)]
        if cls.names[0] == cls.names[1]:
            raise AssertionError("the two assets carry the same model name (%r): the identity cells cannot tell the "
                                 "two models apart" % (cls.names[0],))

    # ---- 产品面：一次无窗口会话，一条命令 -> 一次回答 ------------------------------------------

    def a_session(self, project):
        port = PortOnAHostWithNoWindow("t259-" + os.path.basename(project))
        port.__enter__()
        self.addCleanup(port.close)
        answer = self.ask(port, "open_project", path=project)
        self.assertTrue(answer["ok"], "the project %s cannot be opened: %r" % (project, answer.get("text")))
        return port

    def ask(self, port, operator, **params):
        return run_operator(port, operator, params)

    def state(self, port):
        answer = self.ask(port, "state")
        self.assertTrue(answer["ok"], "the state reading was refused: %r" % (answer.get("text"),))
        return answer["data"]

    def switch_to(self, port, model):
        answer = self.ask(port, "select_bone", index=0, model=identity_at(port, model))
        self.assertTrue(answer["ok"], "the selection cannot land on model %d: %r" % (model, answer.get("text")))
        return answer

    def a_key_at(self, port, frame):
        answer = self.ask(port, "set_controller_value", name=BONE, frame=frame, position="0,0,0")
        self.assertTrue(answer["ok"], "a key at frame %d could not be written: %r" % (frame, answer.get("text")))
        return answer

    def delete_the_key_at(self, port, frame):
        """删掉当前模型这一份动作在那一帧上的键：写回缝那条算子（motion_delete_key），它读当前模型。"""
        answer = self.ask(port, "motion_delete_key", bone=BONE, frame=frame)
        self.assertTrue(answer["ok"], "the key of %s at frame %d could not be deleted: %r"
                        % (BONE, frame, answer.get("text")))
        return answer

    def save(self, port, name):
        path = work(name + ".project.json")
        answer = self.ask(port, "save_project", path=path)
        self.assertTrue(answer["ok"], "the session cannot be saved: %r" % (answer.get("text"),))
        return path, answer

    def the_end_is(self, state, end, why):
        self.assertEqual(state.get("end_frame"), end,
                         "the state reading reports end_frame=%r, and %s is %d: %r"
                         % (state.get("end_frame"), why, end, state))

    # ---- 一、会话那一格：全部实例的键里最大的那一帧，换当前模型不动它 --------------------------

    def test_the_motion_end_is_the_sessions_frame_not_the_current_models(self):
        port = self.a_session(self.two_model)
        self.the_end_is(self.state(port), self.second_end,
                        "the session's live end (the farthest key any instance carries)")
        self.switch_to(port, 1)
        self.the_end_is(self.state(port), self.second_end,
                        "the session's live end, which the current model does not move")
        self.switch_to(port, 0)
        self.the_end_is(self.state(port), self.second_end,
                        "the session's live end after the selection went back to the first model")
        self.switch_to(port, 1)
        for deleted, expected in zip(sorted(EXTRA_FRAMES, reverse=True), self.ends_after_each_delete):
            self.delete_the_key_at(port, deleted)
            self.the_end_is(self.state(port), expected,
                            "the session's live end after the longest model lost the key at frame %d" % deleted)
        self.assertEqual(self.state(port).get("model_index"), 1,
                         "the selection left model 1 while its keys were deleted: %r" % (self.state(port),))
        self.the_end_is(self.state(port), self.first_end,
                        "the first model's own end, which the session reads while standing on the second model")

    # ---- 二、末尾之外（第一个模型之外、第二个模型之内）落一个键：两格都不动 --------------------

    def test_a_key_past_the_first_models_end_moves_neither_end(self):
        port = self.a_session(self.two_model)
        self.switch_to(port, 1)
        self.the_end_is(self.state(port), self.second_end, "the second model's own largest key frame")
        answer = self.a_key_at(port, IN_BETWEEN)
        self.assertIn("live range %d -> %d" % (self.second_end, self.second_end), answer["text"],
                      "the answer to the key does not say the live range stayed where it was: %r"
                      % (answer["text"],))
        self.the_end_is(self.state(port), self.second_end, "the second model's own largest key frame")
        saved, _ = self.save(port, "past-the-first-end")
        before = model_segments(self.two_model)
        after = model_segments(saved)
        self.assertEqual(after[0], before[0],
                         "the first model's segment changed while a key was written on the second one:\n"
                         " before %r\n  after %r" % (before[0][:300], after[0][:300]))
        self.assertEqual(the_largest_key_frame_of(before[0]), self.first_end,
                         "the premise of this case does not hold: the first model's own largest key frame is not %d"
                         % self.first_end)
        self.assertEqual(the_largest_key_frame_of(after[0]), self.first_end,
                         "the first model's own largest key frame moved to %d while the key was written on the second"
                         " one: %d" % (the_largest_key_frame_of(after[0]), self.first_end))
        self.assertNotEqual(after[1], before[1],
                            "the key written on the second model did not reach the document")
        self.switch_to(port, 0)
        self.the_end_is(self.state(port), self.second_end,
                        "the session's live end, which the current model does not move")

    # ---- 三、编辑之后的重算（删掉第二个模型末尾那一个键），撤销之后两格都回原值 ----------------

    def test_deleting_the_second_models_last_key_recomputes_that_end_only(self):
        port = self.a_session(self.two_model)
        self.switch_to(port, 1)
        before = self.state(port)
        self.the_end_is(before, self.second_end, "the second model's own largest key frame")
        #   比的是产品自己的两次输出（这一次的输入是本模块手写的工程文本，排版不是产品的排版）。
        original, _ = self.save(port, "before-the-delete")
        self.delete_the_key_at(port, self.second_end)
        shrunk = self.state(port)
        self.the_end_is(shrunk, self.second_end_after_the_delete,
                        "the second model's next largest key frame after the last one was deleted")
        saved, _ = self.save(port, "shrunk")
        self.assertEqual(model_segments(saved)[0], model_segments(original)[0],
                         "the first model's segment changed while a key was deleted from the second one")
        self.assertEqual(the_largest_key_frame_of(model_segments(saved)[1]),
                         self.second_end_after_the_delete,
                         "the second model's own largest key frame in the document is %d after the delete"
                         % the_largest_key_frame_of(model_segments(saved)[1]))
        undo = self.ask(port, "undo")
        self.assertTrue(undo["ok"], "the undo of the delete was refused: %r" % (undo.get("text"),))
        undone = self.state(port)
        self.the_end_is(undone, self.second_end, "the second model's own largest key frame")
        self.assertEqual(undone.get("undo_cursor"), before.get("undo_cursor"),
                         "the undo did not walk the cursor back: %r -> %r" % (before, undone))
        back, _ = self.save(port, "undone")
        self.assertEqual(read_bytes(back), read_bytes(original),
                         "after one delete and one undo the document is not the one before the delete:\n"
                         " before %r\n  after %r" % (read_bytes(original)[:400], read_bytes(back)[:400]))

    # ---- 四、摘要与工程证据里报的模型身份是当前模型 --------------------------------------------

    def test_the_saved_evidence_names_the_current_model(self):
        port = self.a_session(self.two_model)
        self.switch_to(port, 1)
        self.a_key_at(port, IN_BETWEEN)
        saved, saving = self.save(port, "evidence")
        self.assertIn(self.references[1], saving["text"],
                      "the save answer does not name the current model's reference (%r): %r"
                      % (self.references[1], saving["text"]))
        self.assertNotIn(self.references[0], saving["text"],
                         "the save answer names the first model's reference instead of the current one: %r"
                         % (saving["text"],))
        self.assertEqual(len(model_segments(saved)), 2,
                         "the saved document holds %d model object(s)" % len(model_segments(saved)))

    # ---- 五、单个模型时与今天逐格相同 ----------------------------------------------------------

    def test_one_model_reads_and_recomputes_the_same_cells_as_before(self):
        port = self.a_session(self.one_model)
        before = self.state(port)
        self.the_end_is(before, self.first_end, "the only model's own largest key frame")
        self.assertEqual(before.get("model_index"), 0, "%r" % (before,))
        self.assertEqual(before.get("instances"), 1, "%r" % (before,))
        self.delete_the_key_at(port, self.first_end)
        shrunk = self.state(port)
        next_key = max(frame for frame in self.frames if frame < self.first_end)
        self.the_end_is(shrunk, next_key,
                        "the only model's next largest key frame after the last one was deleted")
        self.assertTrue(self.ask(port, "undo")["ok"], "the undo of the delete was refused")
        self.the_end_is(self.state(port), self.first_end, "the only model's own largest key frame")

    # ---- 反证：判据自己能被改坏的读数判红 ------------------------------------------------------

    def test_a_doctored_reading_is_caught(self):
        port = self.a_session(self.two_model)
        self.switch_to(port, 1)
        state = self.state(port)
        self.the_end_is(state, self.second_end,
                        "the session's live end, which is the second model's own end here")
        wrong = dict(state)
        wrong["end_frame"] = self.first_end
        with self.assertRaises(AssertionError):
            self.the_end_is(wrong, self.second_end, "the session's live end")
        saved, _ = self.save(port, "doctored")
        before = model_segments(self.two_model)
        after = model_segments(saved)
        self.assertEqual([json.loads(segment) for segment in after],
                         [json.loads(segment) for segment in before],
                         "the premise of this case does not hold: saving without an edit changed the two models")
        with self.assertRaises(AssertionError):
            self.assertEqual(after[0], "a segment that is not there")
        self.assertEqual(the_largest_key_frame_of(before[0]), self.first_end)
        with self.assertRaises(AssertionError):
            self.assertEqual(the_largest_key_frame_of(before[1]), self.first_end)


class AScriptEditLandsOneUndoEntry(unittest.TestCase):
    """模块入口的一次编辑就是一条撤销：脚本写一个键，撤销那一格跟着动一格。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.one_model, _ = save_one_model_project()
        cls.end = the_largest_key_frame_of(model_segments(cls.one_model)[0])

    def a_session(self):
        port = PortOnAHostWithNoWindow("t259-script-undo")
        port.__enter__()
        self.addCleanup(port.close)
        answer = run_operator(port, "open_project", {"path": self.one_model})
        self.assertTrue(answer["ok"], "the one-model project cannot be opened: %r" % (answer.get("text"),))
        return port

    def state(self, port):
        answer = run_operator(port, "state")
        self.assertTrue(answer["ok"], "the state reading was refused: %r" % (answer.get("text"),))
        return answer["data"]

    def test_one_key_written_in_a_script_is_one_undo_entry(self):
        port = self.a_session()
        before = self.state(port)
        self.assertEqual((before.get("undo_depth"), before.get("undo_cursor")), (0, 0),
                         "opening this project left undo_depth=%r / cursor=%r: this arm needs an empty stack"
                         % (before.get("undo_depth"), before.get("undo_cursor")))
        self.assertEqual(before.get("end_frame"), self.end,
                         "the one-model project reports end_frame=%r and its motion ends at %d"
                         % (before.get("end_frame"), self.end))
        code = ("import mmdm\n"
                "result['answer'] = mmdm.invoke_operator('motion_set_key', bone=%r, frame=%d, translation='0,0,0')\n"
                % (BONE, IN_BETWEEN))
        seen = run_code(port.port, code)
        self.assertEqual(seen.get("status"), "ok",
                         "the key this arm writes did not land: %r" % (seen.get("message"),))
        after = self.state(port)
        self.assertEqual((after.get("undo_depth"), after.get("undo_cursor")), (1, 1),
                         "one key written through the module entry left undo_depth=%r / cursor=%r: one edit is one"
                         " entry" % (after.get("undo_depth"), after.get("undo_cursor")))
        self.assertEqual(after.get("end_frame"), IN_BETWEEN,
                         "the key at frame %d left the session's end at %r" % (IN_BETWEEN, after.get("end_frame")))
        undone = run_operator(port, "undo")
        self.assertTrue(undone["ok"], "the entry this script edit landed cannot be undone: %r"
                        % (undone.get("text"),))
        back = self.state(port)
        self.assertEqual(back.get("undo_cursor"), 0,
                         "the undo left the cursor at %r, and this arm wrote exactly one entry"
                         % (back.get("undo_cursor"),))
        self.assertEqual(back.get("end_frame"), self.end,
                         "after the undo the session's end is %r and the motion ends at %d"
                         % (back.get("end_frame"), self.end))


if __name__ == "__main__":
    unittest.main()
