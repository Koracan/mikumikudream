#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 01：多模型工程打开再存回，一个模型都不丢。

判的是「装得下、存得住」这一半：会话装载读 scene.models 里的每一份 reference，存盘把它们全部写回；
除当前模型以外的模型能求值、能进物理，编辑仍旧只落在当前模型上。

四组读数，期望值都来自资产或产品自己写下的字节：
一、一份两模型工程（用产品自己的存盘造出来，再把 scene.models 那一段复制一份、换一份资产）打开成功：
   timeline_dump 的 instances = 2，model_references 逐个点名两份 reference。
二、打开再存回：两份 scene.models 的字节与打开前逐字节相同（reference / motion_source / transform /
   整份 motion 都在这一段里）；不拿手工拼的那一份当基线，比的是产品两次输出的字节。
三、第二个模型进了同一个物理世界：装配读数 physics_bodies 等于两份资产各自的 rigid body 数之和
   （数字由 tests/fixture_bytes.py 自己解析 PMX 得到），单模型那一臂是其中一份。
四、编辑仍只落在当前模型：在没有窗口的宿主上 open_project，给第一个模型的骨写一个键再存回，
   第一段变了（编辑真的落下了），第二段一个字节没变。
五、两份模型各带一份动作时，装载后派生出来的 live 末尾是两份动作里较大的那个键帧（不是第一份的），
   而且住着的会话存盘、读回、再存是逐字节同一份（文件里 end / end_live 那两格是诊断记录，不覆盖 live 值）。

判不了什么：
- 「两个模型真的互相碰撞」不在本票：本模块只判第二个模型的刚体进了同一个世界（装配读数）。
- 「选中第二个模型」不在本票：当前模型仍是 0，那是 05 之后的事。
- 第二个模型的像素：装配与上传由 11 与既有渲染判据负责。

装载拒绝的两条（两份 reference 都对不上 / 只有一份对不上）由同一组用例判：按名拒绝，不静默降级。
"""
import json
import os
import re
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import fixture_bytes as fb  # noqa: E402
from test_13_gui_shell import text_of  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

from control_port_support import run_code  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t248-multi-model-project")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PAIR = os.path.join(FIXTURES, "collision-pair.pmx")
PAIR_B = os.path.join(FIXTURES, "collision-pair.b.pmx")
MOTION = os.path.join(FIXTURES, "collision-pair.vmd")
PAIR_TAIL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PAIR_TAIL_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
MISSING = "../../../assets/fixtures/missing-%s.pmx"
SECOND_OFFSET = -0.85
EDIT_FRAME = 5
EDIT_BONE = 0
EDIT_COMPONENT = "px"
EDIT_VALUE = 1.5

#   调用者环境里带着的注入会让被测的那条路变成另一条；本模块判的是普通路径。
INJECTIONS = ("MMDM_TIMELINE_TIME_BASE")


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_text(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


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


def timeline_dump(name, *argv):
    report = work(name + ".json")
    proc = run_cli("timeline_dump", "--output", report, *argv)
    data = None
    if os.path.isfile(report):
        with open(report, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data, report


def model_segments(path):
    """scene.models 数组里每一个模型对象的字节切片（按花括号深度切，字符串里的括号不算）。"""
    text = read_text(path)
    marker = '"models": ['
    at = text.find(marker)
    if at < 0:
        raise AssertionError("the project file %s has no scene.models array" % path)
    out = []
    depth = 0
    start = -1
    in_string = False
    escaped = False
    for pos in range(at + len(marker), len(text)):
        ch = text[pos]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            if depth == 0:
                start = pos
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                out.append(text[start:pos + 1])
        elif ch == "]" and depth == 0:
            break
    return out


IDENTITY = re.compile(r'"identity": (\d+)')


def with_another_identity(segment, identity):
    """把一段模型的身份换成给定的数：复制出来的那一份不许与原件共享身份（装载按名拒绝重号）。

    没有身份那一段照原样回来：本函数只负责"换一个号"，"这一段有没有号"由读它的判据点名。"""
    found = IDENTITY.search(segment)
    if found is None:
        return segment
    return segment[:found.start(1)] + str(identity) + segment[found.end(1):]


def canonical_float(value):
    """产品写工程文件用的浮点文本形状（9 位有效数字）：手工拼的那一段要和它同形，后面比的才是内容。"""
    narrowed = struct.unpack("<f", struct.pack("<f", value))[0]
    return "%.9g" % narrowed


def save_one_model_project(name, model=PAIR, motion=MOTION):
    path = work(name + ".project.json")
    proc, data, _ = timeline_dump(name, "--model", model, "--motion", motion, "--profile", "stable",
                                  "--scrub", "0", "--project-save", path)
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("cannot build the one-model project this module's setup needs: \n %s" % text_of(proc))
    return path


def with_second_model(source, target, second_reference="collision-pair.b.pmx"):
    """把产品写下的那一个模型对象复制成第二个：换 reference、换一个实例平移，其余逐字节照抄。"""
    text = read_text(source)
    segments = model_segments(source)
    if len(segments) != 1:
        raise AssertionError("the setup project %s holds %d model object(s), not 1" % (source, len(segments)))
    segment = segments[0]
    second = segment.replace("collision-pair.pmx", second_reference, 1)
    second = second.replace('"translation": [0, 0, 0]',
                            '"translation": [%s, 0, 0]' % canonical_float(SECOND_OFFSET), 1)
    second = with_another_identity(second, 2)
    if second == segment:
        raise AssertionError("the copied model segment did not change: the setup cannot tell the two references apart")
    end = text.index(segment) + len(segment)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + ",\n      " + second + text[end:])
    return target


def with_a_second_document(source, second, target):
    """把第二份产品存盘里的那一段模型接到第一份后面（换一个身份）：两段各有自己的动作与来源。

    不做"复制第一段再换路径"那一套：那样两份模型的键落在同一帧上，末尾那一格就分不出"第一份"与"最大的一份"。"""
    text = read_text(source)
    segments = model_segments(source)
    if len(segments) != 1:
        raise AssertionError("the setup project %s holds %d model object(s), not 1" % (source, len(segments)))
    second_segments = model_segments(second)
    if len(second_segments) != 1:
        raise AssertionError("the setup project %s holds %d model object(s), not 1" % (second, len(second_segments)))
    segment = with_another_identity(second_segments[0], 2)
    if segment == segments[0]:
        raise AssertionError("the second model segment did not change: the setup cannot tell the two models apart")
    end = text.index(segments[0]) + len(segments[0])
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + ",\n      " + segment + text[end:])
    return target


def last_key_frame(path):
    """这份 VMD 自己写下的最后一个键落在哪一帧（骨 / 形态 / 镜头 / IK）：期望值来自资产字节。"""
    parsed = fb.vmd(read_bytes(path))
    frames = [key["frame"] for key in parsed["bone_keys"]]
    frames += [key["frame"] for key in parsed["morph_keys"]]
    frames += list(parsed["camera_keys"])
    frames += [key["frame"] for key in parsed["ik_keys"]]
    return max(frames) if frames else 0


def rigid_body_count(path):
    return fb.pmx(read_bytes(path))["counts"]["rigid_bodies"]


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



class TwoModelProject(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.one_model = save_one_model_project("one-model")
        cls.two_model = with_second_model(cls.one_model, work("two-model.project.json"))
        cls.references = [json.loads(segment)["reference"] for segment in model_segments(cls.two_model)]
        cls.assets = (rigid_body_count(PAIR), rigid_body_count(PAIR_B))

    def open_two_models(self, name):
        proc, data, _ = timeline_dump(name, "--project-load", self.two_model, "--scrub", "0")
        self.assertEqual(proc.returncode, 0, "a project with two model references cannot be opened: \n %s"
                         % text_of(proc))
        self.assertIsNotNone(data, "the run did not land in the JSON: %s" % text_of(proc))
        return data

    def product_two_model_project(self, name):
        """让产品把两模型工程打开一次再写回：后面比的都是产品自己写下的字节。"""
        saved = work(name + ".project.json")
        proc, data, _ = timeline_dump(name, "--project-load", self.two_model, "--scrub", "0",
                                      "--project-save", saved)
        self.assertEqual(proc.returncode, 0, "a project with two model references cannot be opened: \n %s"
                         % text_of(proc))
        self.assertIsNotNone(data, "the run did not land in the JSON: %s" % text_of(proc))
        self.assertEqual(data["instances"], 2,
                         "the session reports %r model instance(s) for a project whose scene.models holds 2"
                         % (data.get("instances"),))
        return saved, data


class TheSceneHoldsEveryModelTest(TwoModelProject):
    def test_two_models_open_and_the_reading_names_both_references(self):
        data = self.open_two_models("two-open")
        self.assertEqual(data["instances"], 2,
                         "the session reports %r model instance(s) for a project whose scene.models holds 2"
                         % (data.get("instances"),))
        self.assertTrue(data["project"]["loaded"], "%r" % (data["project"],))
        references = data["project"]["model_references"]
        self.assertEqual(references, self.references,
                         "the reading does not name both references of the document: %r" % (data["project"],))
        self.assertEqual(len(set(references)), 2, "the two references are the same string: %r" % (references,))

    def test_one_model_still_reads_as_one(self):
        proc, data, _ = timeline_dump("one-open", "--project-load", self.one_model, "--scrub", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["instances"], 1, "%r" % (data,))
        self.assertEqual(data["project"]["model_references"], [json.loads(model_segments(self.one_model)[0])["reference"]],
                         "%r" % (data["project"],))


class TheRoundTripKeepsEveryModelTest(TwoModelProject):
    def test_save_load_save_keeps_both_model_segments_byte_for_byte(self):
        first, _ = self.product_two_model_project("round-trip-first")
        second = work("round-trip-second.project.json")
        proc, data, _ = timeline_dump("round-trip-second", "--project-load", first, "--scrub", "0",
                                      "--project-save", second)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIsNotNone(data, text_of(proc))
        before = model_segments(first)
        after = model_segments(second)
        self.assertEqual(len(before), 2,
                         "the project that was opened holds %d model object(s): opening it lost one" % len(before))
        self.assertEqual(len(after), 2,
                         "the project that was written back holds %d model object(s): saving it lost one"
                         % len(after))
        for index, (one, other) in enumerate(zip(before, after)):
            self.assertEqual(one, other,
                             "scene.models[%d] changed while opening and saving the project:\n before %r\n  after %r"
                             % (index, one[:400], other[:400]))
            parsed = json.loads(one)
            for member in ("reference", "motion_source", "transform", "motion"):
                self.assertIn(member, parsed, "scene.models[%d] lost its %r member" % (index, member))

    def test_each_segment_carries_its_own_model_source_and_motion_source(self):
        first, _ = self.product_two_model_project("sources-first")
        given = [json.loads(segment) for segment in model_segments(self.two_model)]
        saved = [json.loads(segment) for segment in model_segments(first)]
        self.assertEqual(len(saved), len(given), "saving lost a model segment")
        for index, (before, after) in enumerate(zip(given, saved)):
            self.assertEqual(after["reference"], before["reference"],
                             "scene.models[%d] came back with reference %r, and the document the run opened names %r"
                             % (index, after["reference"], before["reference"]))
            self.assertEqual(after["motion_source"], before["motion_source"],
                             "scene.models[%d] came back with motion_source %r, and the document the run opened names"
                             " %r: a model's motion source belongs to that model's own segment"
                             % (index, after["motion_source"], before["motion_source"]))

    def test_the_whole_document_is_a_fixed_point(self):
        first, _ = self.product_two_model_project("fixed-point-first")
        second = work("fixed-point-second.project.json")
        proc, _, _ = timeline_dump("fixed-point-second", "--project-load", first, "--scrub", "0",
                                   "--project-save", second)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(len(model_segments(first)), 2, "the first save already lost a model")
        self.assertEqual(len(model_segments(second)), 2, "the second save lost a model")
        self.assertEqual(read_bytes(first), read_bytes(second),
                         "opening and saving a two-model project is not a fixed point: %d -> %d bytes"
                         % (len(read_bytes(first)), len(read_bytes(second))))


class TheLiveEndIsTheLargestKeyTest(TwoModelProject):
    """两份模型各带一份动作：live 末尾是两份里较大的那个键帧，存盘/读回/再存是固定点。

    第一份动作的最后一个键在 30，第二份在 40：于是"只看第一份 / 当前那一份"的实现报 30，与真相 40 分得开。"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tail = save_one_model_project("one-model-tail", PAIR_TAIL, PAIR_TAIL_MOTION)
        cls.two_motions = with_a_second_document(cls.one_model, cls.tail, work("two-motions.project.json"))
        cls.head_last = last_key_frame(MOTION)
        cls.tail_last = last_key_frame(PAIR_TAIL_MOTION)
        cls.truth = max(cls.head_last, cls.tail_last)

    def test_the_premise_holds(self):
        self.assertEqual(self.head_last, 30, "the first motion's last key is not 30: the expectation below would drift")
        self.assertEqual(self.tail_last, 40, "the second motion's last key is not 40: the expectation below would drift")
        self.assertGreater(self.tail_last, self.head_last,
                           "the two motions end on the same frame: this criterion cannot tell 'the largest' from 'the first'")

    def test_the_live_last_frame_is_the_largest_key_among_the_models(self):
        proc, data, _ = timeline_dump("two-motions-open", "--project-load", self.two_motions, "--scrub", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIsNotNone(data, text_of(proc))
        self.assertEqual(data["instances"], 2, "%r" % (data,))
        self.assertEqual(data["live_end_frame"], self.truth,
                         "the live last frame came back %r, and the two motions the file embeds end at %d and %d"
                         % (data.get("live_end_frame"), self.head_last, self.tail_last))

    def test_save_open_save_is_a_fixed_point(self):
        first = work("two-motions-first.project.json")
        second = work("two-motions-second.project.json")
        proc, data, _ = timeline_dump("two-motions-first", "--project-load", self.two_motions, "--scrub", "0",
                                      "--project-save", first)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIsNotNone(data, text_of(proc))
        proc2, data2, _ = timeline_dump("two-motions-second", "--project-load", first, "--scrub", "0",
                                        "--project-save", second)
        self.assertEqual(proc2.returncode, 0, text_of(proc2))
        self.assertIsNotNone(data2, text_of(proc2))
        self.assertIn('"end_live": %d' % self.truth, read_text(first),
                      "the document that was written does not carry the live last frame %d: %r"
                      % (self.truth, read_bytes(first)[:0]))
        self.assertEqual(read_bytes(first), read_bytes(second),
                         "opening and saving the session is not a fixed point: %d -> %d bytes\n first %r\n second %r"
                         % (len(read_bytes(first)), len(read_bytes(second)),
                            model_segments(first), model_segments(second)))


class TheSecondModelJoinsTheWorldTest(TwoModelProject):
    def test_the_world_holds_the_bodies_of_both_models(self):
        data = self.open_two_models("physics-two")
        self.assertEqual(data["instances"], 2, "%r" % (data.get("instances"),))
        self.assertEqual(data["profile"], "stable", "the project under test has no physics (profile %r): the "
                         "criterion would be judging an empty world" % (data.get("profile"),))
        self.assertTrue(data["physics_advanced"], "%r" % (data,))
        self.assertEqual(data["physics_bodies"], self.assets[0] + self.assets[1],
                         "the world holds %r rigid bod(y/ies), and the two assets name %d + %d: the second model's "
                         "bodies are not in the same world: %r"
                         % (data.get("physics_bodies"), self.assets[0], self.assets[1], data.get("project")))
        self.assertGreater(self.assets[1], 0, "the second asset declares no rigid body: the two-model arm cannot "
                           "tell 'it joined the world' from 'it contributed nothing'")

    def test_one_model_world_holds_only_its_own_bodies(self):
        proc, data, _ = timeline_dump("physics-one", "--project-load", self.one_model, "--scrub", "0,1,2")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["physics_bodies"], self.assets[0],
                         "the one-model world holds %r rigid bod(y/ies), the asset declares %d: %r"
                         % (data.get("physics_bodies"), self.assets[0], data.get("project")))


class TheEditLandsOnTheCurrentModelOnlyTest(TwoModelProject):
    def test_a_key_on_the_first_model_leaves_the_second_model_byte_for_byte(self):
        first, _ = self.product_two_model_project("edit-first")
        self.assertEqual(len(model_segments(first)), 2,
                         "the project the edit starts from already lost a model")
        edited = work("edit-second.project.json")
        with PortOnAHostWithNoWindow("t248-edit") as port:
            self.assertTrue(entry_answer(port, "open_project", {"path": first})["ok"],
                            "the host with no window cannot open the two-model project")
            before = entry_answer(port, "state")["data"]
            self.assertTrue(before["from_project"], "%r" % (before,))
            self.assertEqual(entry_answer(port, "set_frame", {"frame": str(EDIT_FRAME)})["ok"], True)
            self.assertTrue(entry_answer(port, "select_bone", {"index": str(EDIT_BONE)})["ok"],
                            "bone %d cannot be selected" % EDIT_BONE)
            edit = entry_answer(port, "edit_pose", {"component": EDIT_COMPONENT, "value": str(EDIT_VALUE)})
            self.assertTrue(edit["ok"], "the edit was refused: %r" % (edit,))
            after = entry_answer(port, "state")["data"]
            self.assertEqual(after["undo_depth"], before["undo_depth"] + 1,
                             "one edit has to land exactly one undo entry: %r -> %r" % (before, after))
            saved = entry_answer(port, "save_project", {"path": edited})
            self.assertTrue(saved["ok"], "the session cannot be saved: %r" % (saved,))
        source = model_segments(first)
        written = model_segments(edited)
        self.assertEqual(len(written), 2,
                         "the file that was saved holds %d model object(s): saving lost one" % len(written))
        self.assertNotEqual(source[0], written[0],
                            "the first model's segment did not change: the edit did not land at all")
        self.assertEqual(source[1], written[1],
                         "the second model's segment changed while a key was written on the first one:\n"
                         " before %r\n  after %r" % (source[1][:400], written[1][:400]))


class TheUnreadableReferenceIsRefusedByNameTest(TwoModelProject):
    def _patched(self, name, first, second):
        text = read_text(self.two_model)
        text = text.replace(self.references[0], first, 1)
        text = text.replace(self.references[1], second, 1)
        target = work(name + ".project.json")
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        return target

    def test_both_references_that_cannot_be_read_are_refused_by_name(self):
        patched = self._patched("both-missing", MISSING % "a", MISSING % "b")
        proc, data, _ = timeline_dump("both-missing", "--project-load", patched, "--scrub", "0")
        self.assertNotEqual(proc.returncode, 0,
                            "a project whose two references cannot be read was opened anyway: %s" % text_of(proc))
        self.assertIsNone(data, "a refusal must not leave a report behind")
        for reference in ("missing-a.pmx", "missing-b.pmx"):
            self.assertIn(reference, text_of(proc), "the refusal does not name %r: \n %s" % (reference, text_of(proc)))

    def test_one_unreadable_reference_is_not_silently_skipped(self):
        patched = self._patched("second-missing", self.references[0], MISSING % "b")
        proc, data, _ = timeline_dump("second-missing", "--project-load", patched, "--scrub", "0")
        self.assertNotEqual(proc.returncode, 0,
                            "the scene was loaded with one of its two models silently gone: %s" % text_of(proc))
        self.assertIsNone(data, "a refusal must not leave a report behind")
        self.assertIn("missing-b.pmx", text_of(proc),
                      "the refusal does not name the reference it could not read: \n %s" % text_of(proc))

    def test_a_missing_first_reference_is_not_swapped_for_the_second(self):
        patched = self._patched("first-missing", MISSING % "a", self.references[1])
        proc, data, _ = timeline_dump("first-missing", "--project-load", patched, "--scrub", "0")
        self.assertNotEqual(proc.returncode, 0,
                            "the scene was loaded from the second reference alone: %s" % text_of(proc))
        self.assertIn("missing-a.pmx", text_of(proc),
                      "the refusal does not name the reference that failed: \n %s" % text_of(proc))


if __name__ == "__main__":
    unittest.main()
