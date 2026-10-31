#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02：工程格式升到第 3 版 —— 每一份模型带身份，约束图逐模型各带一份。

六组读数（票面六格一条一组），期望值全部来自盘上的字节或产品自己的读数：
一、两模型工程里每一段模型都带一个身份，两份互不相同，而且身份不是它在 scene.models 里的位置：
   把两份的身份写成 7 与 9，打开再存回仍然写 7 与 9（不是 0/1、也不是按位置重新编号）。
   另一臂让产品自己分配：一份工程打开后追加一份模型再存盘，两段都有身份，第二份比第一份大。
二、同一份资产放两次、两份各装一份不同的约束图（图 B 是图 A 改了一个数）：打开再存回，两段逐字节相同，
   每一段里的图仍是自己那一份。按骨名加骨数撞号会把两张图都装到第一份上，第二份的图当场丢掉。
三、工程文件里没有那个单数的资产投影键，读数里也不报那一格（复数那一格保留，逐个点名两份 reference）。
四、第 2 版文件被拒：拒绝只说这个构建写第 3 版、没有升级路径，不再讲上一版约束图的来历；
   更新的那一版拒绝保持原样（点名它读到的版本与它认识的那个版本）。
五、一份三模型工程打开再存回，整份文件逐字节相同（身份、逐模型的图与动作都在这条里面）。
六、反证：把第二份的身份改成与第一份相同，装载按名拒绝并点名两个位置与那个号；缺了身份也按名拒绝。

判不了什么：
- 界面怎么显示身份（读成 #3 那种形式）与"当前模型没有"那一档是 03；本模块只判身份存在、存得下、
  往返得回来、不许重号。
- 身份的分配器（单调、删除不回收）也是 03：这里新加入的那一份只用到"场景里最高的那个 + 1"。
- 空场景（0 份模型）是 04：本模块每一份样机至少一份模型。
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

import hashing  # noqa: E402
from test_13_gui_shell import text_of  # noqa: E402
from test_248_a_multi_model_project_survives_the_round_trip import (  # noqa: E402
    model_segments, with_another_identity)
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


TMP = tmp_root.tmp_dir("t268-project-identity")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
ADDED = os.path.join(FIXTURES, "append-chain.pmx")
MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
SECOND_OFFSET = -0.85
THIRD_OFFSET = -1.7
FIRST_IDENTITY = 7
SECOND_IDENTITY = 9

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


def canonical_float(value):
    """产品写工程文件用的浮点文本形状（9 位有效数字）。"""
    narrowed = struct.unpack("<f", struct.pack("<f", value))[0]
    return "%.9g" % narrowed


def one_model_project(name, graph=None):
    path = work(name + ".project.json")
    argv = ["timeline_dump", "--output", work(name + ".dump.json"), "--model", MODEL, "--motion", MOTION,
            "--profile", "none", "--scrub", "0", "--project-save", path]
    if graph is not None:
        argv += ["--ik-graph", graph]
    proc = run_cli(*argv)
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("cannot build the one-model project this module's setup needs:\n%s" % text_of(proc))
    return path


def derived_graph(name):
    path = work(name + ".ikgraph")
    proc = run_cli("ik_graph_from_model", "--model", MODEL, "--bindings", path)
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("the product cannot derive %s's own PMX IK, so the two graphs this module needs have no"
                             " source:\n%s" % (os.path.basename(MODEL), text_of(proc)))
    return path


def another_graph(source, target):
    """图 B：图 A 改了一个数。两张图对同一份模型都成立（骨名与骨数一样），所以只有按哪一份模型才能分开它们。"""
    text = read_text(source)
    found = re.search(r"^(constraint\.0\.iterations=)(\d+)$", text, re.M)
    if found is None:
        raise AssertionError("the derived graph carries no constraint.0.iterations line: this setup cannot make a"
                             " second graph that still matches the same model")
    bumped = text[:found.start(2)] + str(int(found.group(2)) + 1) + text[found.end(2):]
    if bumped == text:
        raise AssertionError("the second graph is the first one: the two models would carry the same graph")
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(bumped)
    return target


def project_with_models(source, target, segments):
    """把产品写下的 scene.models 那一段换成给定的几段（同一份文件的其余字节照抄）。"""
    text = read_text(source)
    original = model_segments(source)
    if not original:
        raise AssertionError("the setup project %s holds no model object" % source)
    at, cursor = text.index(original[0]), 0
    for segment in original:
        cursor = text.index(segment, cursor) + len(segment)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:at] + ",\n      ".join(segments) + text[cursor:])
    return target


def a_copy_of(segment, identity, offset):
    """复制出来的一份模型：换身份、把实例沿 x 挪开，其余逐字节照抄。"""
    copy = with_another_identity(segment, identity)
    copy = copy.replace('"translation": [0, 0, 0]',
                        '"translation": [%s, 0, 0]' % canonical_float(offset), 1)
    if copy == segment:
        raise AssertionError("the copied model segment did not change: the two models would be the same instance")
    return copy


def identity_of(segment):
    found = re.search(r'"identity": (\d+)', segment)
    if found is None:
        raise AssertionError('the model segment carries no "identity": %r' % (segment[:200],))
    return int(found.group(1))


def two_model_project(name, identities=(1, 2)):
    """产品存下的一份单模型工程 + 复制一份：两份身份与实例平移另给。"""
    one = one_model_project(name)
    segment = model_segments(one)[0]
    return project_with_models(one, work(name + ".two.project.json"),
                               [with_another_identity(segment, identities[0]),
                                a_copy_of(segment, identities[1], SECOND_OFFSET)])


class TheIdentityOfAModelTest(unittest.TestCase):
    """一、每段模型带一个身份，两份互不相同，而且身份不是位置。"""

    def test_every_model_carries_an_identity_that_is_not_its_position(self):
        source = two_model_project("identity", (FIRST_IDENTITY, SECOND_IDENTITY))
        segments = model_segments(source)
        self.assertEqual([identity_of(segment) for segment in segments], [FIRST_IDENTITY, SECOND_IDENTITY],
                         "the setup's two identities are not the ones this case judges")
        saved = work("identity-saved.project.json")
        proc, data, _ = timeline_dump("identity", "--project-load", source, "--scrub", "0", "--project-save", saved)
        self.assertEqual(proc.returncode, 0, "a project whose two models carry an identity each cannot be opened:\n%s"
                         % text_of(proc))
        self.assertIsNotNone(data, "the run did not land in the JSON: %s" % text_of(proc))
        self.assertEqual(data["instances"], 2, "the session reports %r model instance(s) for a two-model project"
                         % (data.get("instances"),))
        written = [identity_of(segment) for segment in model_segments(saved)]
        self.assertEqual(len(written), 2, "the file that was saved holds %d model object(s), not 2" % len(written))
        self.assertEqual(written, [FIRST_IDENTITY, SECOND_IDENTITY],
                         "opening and saving a project renumbered the models' identities: %r -> %r (an identity is"
                         " stored with the project, not derived from the position in scene.models)"
                         % ([FIRST_IDENTITY, SECOND_IDENTITY], written))

    def test_the_product_assigns_an_identity_to_the_model_it_appends(self):
        project = one_model_project("append")
        self.assertEqual(identity_of(model_segments(project)[0]), 1,
                         "the one model a fresh session holds does not carry the first identity")
        saved = work("append-saved.project.json")
        with PortOnAHostWithNoWindow("t268-append") as port:
            opened = run_operator(port, "open_project", {"path": project})
            self.assertTrue(opened["ok"], "the host with no window cannot open the project: %r" % (opened,))
            added = run_operator(port, "add_model", {"path": ADDED})
            self.assertTrue(added["ok"], "adding a model was refused: %r" % (added,))
            stored = run_operator(port, "save_project", {"path": saved})
            self.assertTrue(stored["ok"], "the session cannot be saved: %r" % (stored,))
        segments = model_segments(saved)
        self.assertEqual(len(segments), 2, "the saved file holds %d model object(s), and the scene holds 2"
                         % len(segments))
        first, second = identity_of(segments[0]), identity_of(segments[1])
        self.assertEqual(first, 1, "the model the session started from lost its identity: %r" % (first,))
        self.assertGreater(second, first,
                           "the appended model got the identity %r, and the one that was there holds %r: a new"
                           " identity has to be larger than every identity in the scene" % (second, first))


class TheGraphsComeBackToTheirOwnModelTest(unittest.TestCase):
    """二、两份模型各装一份不同的约束图，打开再存回各回自己那一份。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.first_graph = derived_graph("graph-a")
        cls.second_graph = another_graph(cls.first_graph, work("graph-b.ikgraph"))
        cls.first_text = read_text(cls.first_graph)
        cls.second_text = read_text(cls.second_graph)
        if cls.first_text == cls.second_text:
            raise AssertionError("the two graphs are the same text: nothing here could be told apart")
        with_first = one_model_project("graph-a", cls.first_graph)
        with_second = one_model_project("graph-b", cls.second_graph)
        cls.source = project_with_models(with_first, work("graphs.project.json"),
                                         [model_segments(with_first)[0],
                                          a_copy_of(model_segments(with_second)[0], 2, SECOND_OFFSET)])

    def the_graph_texts_are(self, path, expected, what):
        found = []
        for index, segment in enumerate(model_segments(path)):
            blob = json.loads(segment).get("ik_graph") or {}
            if not blob.get("present"):
                raise AssertionError("%s: scene.models[%d] carries no constraint graph" % (what, index))
            text = blob.get("text")
            if text is None:
                raise AssertionError("%s: scene.models[%d] carries the graph as bytes, not as text" % (what, index))
            found.append(text)
        self.assertEqual(found, expected,
                         "%s: the graphs the two models carry are not the two that were put in them" % what)
        return found

    def test_each_model_comes_back_with_its_own_graph(self):
        self.the_graph_texts_are(self.source, [self.first_text, self.second_text], "the setup project")
        saved = work("graphs-saved.project.json")
        proc, data, _ = timeline_dump("graphs", "--project-load", self.source, "--scrub", "0",
                                      "--project-save", saved)
        self.assertEqual(proc.returncode, 0, "a project whose two models carry a constraint graph each cannot be"
                                            " opened:\n%s" % text_of(proc))
        self.assertIsNotNone(data, "the run did not land in the JSON: %s" % text_of(proc))
        self.the_graph_texts_are(saved, [self.first_text, self.second_text], "the project that was saved")
        before = model_segments(self.source)
        after = model_segments(saved)
        self.assertEqual(len(after), 2, "the file that was saved holds %d model object(s), not 2" % len(after))
        for index, (one, other) in enumerate(zip(before, after)):
            self.assertEqual(one, other,
                             "scene.models[%d] changed while opening and saving the project (the graph of one model"
                             " went to another one, or its identity was rewritten):\n before %r\n  after %r"
                             % (index, one[:400], other[:400]))
        self.assertEqual(read_bytes(saved), read_bytes(self.source),
                         "opening and saving a two-model project with one graph per model is not a fixed point:"
                         " %d -> %d bytes" % (len(read_bytes(self.source)), len(read_bytes(saved))))


class TheSingularProjectionTest(unittest.TestCase):
    """三、工程文件与读数里都没有那个单数的资产投影。"""

    def test_the_file_and_the_reading_carry_only_the_list_of_references(self):
        source = two_model_project("projection", (1, 2))
        references = [json.loads(segment)["reference"] for segment in model_segments(source)]
        self.assertEqual(len(references), 2, "the setup project does not hold two models")
        saved = work("projection-saved.project.json")
        proc, data, _ = timeline_dump("projection", "--project-load", source, "--scrub", "0",
                                      "--project-save", saved)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIsNotNone(data, "the run did not land in the JSON: %s" % text_of(proc))
        reading = data["project"]
        self.assertNotIn("model_reference", reading,
                         "the project reading still reports the singular model_reference cell: %r" % (reading,))
        self.assertEqual(reading.get("model_references"), references,
                         "the project reading does not name both references of the document: %r" % (reading,))
        for path in (source, saved):
            self.assertNotIn('"model_reference"', read_text(path),
                             "the project file %s carries a singular model_reference key" % os.path.basename(path))
        self.assertEqual([json.loads(segment)["reference"] for segment in model_segments(saved)], references,
                         "the two models in the file that was saved do not name the same references any more")


class AnOlderFormatIsRefusedInOneLineTest(unittest.TestCase):
    """四、第 2 版按名拒绝，只说这一版写第 3 版且没有升级路径；更新的版本拒绝保持原样。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.source = two_model_project("version", (1, 2))

    def patched(self, name, version):
        """把文件自己写下的那个版本号换成给定值：判的是拒绝文本，不是这个版本号。"""
        text = read_text(self.source)
        found = re.search(r'"format": "mmdm\.project/\d+"', text)
        if found is None:
            raise AssertionError("the project file names no format version: %r" % (text[:200],))
        target = work(name + ".project.json")
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text[:found.start()] + '"format": "mmdm.project/%d"' % version + text[found.end():])
        return target

    def test_a_version_two_file_is_refused_and_the_refusal_says_why_in_one_line(self):
        proc, data, _ = timeline_dump("v2", "--project-load", self.patched("v2", 2), "--scrub", "0")
        self.assertNotEqual(proc.returncode, 0, "a version 2 project file was read by this build:\n%s"
                            % text_of(proc))
        self.assertIsNone(data, "a refusal must not leave a report behind")
        blob = text_of(proc)
        self.assertIn("mmdm.project/3", blob,
                      "the refusal does not say which version this build writes: \n %s" % blob)
        self.assertIn("no upgrade path", blob,
                      "the refusal does not say there is no upgrade path from the older file: \n %s" % blob)
        self.assertNotIn("takeover account", blob,
                         "the refusal still tells the story of the older constraint graph: \n %s" % blob)
        self.assertNotIn("version 1 graph", blob,
                         "the refusal still tells the story of the older constraint graph: \n %s" % blob)

    def test_a_newer_version_is_refused_in_the_shape_it_always_had(self):
        proc, data, _ = timeline_dump("v4", "--project-load", self.patched("v4", 4), "--scrub", "0")
        self.assertNotEqual(proc.returncode, 0, "a version 4 project file was read by this build:\n%s"
                            % text_of(proc))
        self.assertIsNone(data, "a refusal must not leave a report behind")
        blob = text_of(proc)
        self.assertIn("mmdm.project/4", blob, "the refusal does not name the version it found: \n %s" % blob)
        self.assertIn("mmdm.project/3", blob, "the refusal does not name the version it knows: \n %s" % blob)
        self.assertIn("NEWER than what this program knows", blob,
                      "the newer-version refusal changed its shape: \n %s" % blob)


class TheThreeModelProjectIsAFixedPointTest(unittest.TestCase):
    """五、三模型工程打开再存回，逐字节相同。"""

    def test_opening_and_saving_a_three_model_project_writes_the_same_bytes(self):
        graph = derived_graph("three-graph")
        one = one_model_project("three", graph)
        segment = model_segments(one)[0]
        source = project_with_models(one, work("three-models.project.json"),
                                     [segment,
                                      a_copy_of(segment, 2, SECOND_OFFSET),
                                      a_copy_of(segment, 3, THIRD_OFFSET)])
        self.assertEqual([identity_of(one) for one in model_segments(source)], [1, 2, 3],
                         "the setup project does not hold the three models this case judges")
        saved = work("three-saved.project.json")
        proc, data, _ = timeline_dump("three", "--project-load", source, "--scrub", "0", "--project-save", saved)
        self.assertEqual(proc.returncode, 0, "a three-model project cannot be opened:\n%s" % text_of(proc))
        self.assertIsNotNone(data, "the run did not land in the JSON: %s" % text_of(proc))
        self.assertEqual(data["instances"], 3, "the session reports %r model instance(s) for a three-model project"
                         % (data.get("instances"),))
        self.assertEqual(model_segments(saved), model_segments(source),
                         "the three model segments are not the ones that were read")
        self.assertEqual(read_bytes(saved), read_bytes(source),
                         "opening and saving a three-model project is not a fixed point: %d -> %d bytes\n"
                         " first %r\n second %r"
                         % (len(read_bytes(source)), len(read_bytes(saved)),
                            read_bytes(source)[:400], read_bytes(saved)[:400]))


class TwoModelsMayNotShareAnIdentityTest(unittest.TestCase):
    """六、反证：重号与缺身份都在装载期按名拒绝。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.source = two_model_project("shared", (1, 2))

    def refused(self, path, label):
        proc, data, _ = timeline_dump(label, "--project-load", path, "--scrub", "0")
        self.assertNotEqual(proc.returncode, 0, "the project %s was opened anyway:\n%s"
                            % (os.path.basename(path), text_of(proc)))
        self.assertIsNone(data, "a refusal must not leave a report behind")
        return text_of(proc)

    def test_two_models_that_share_an_identity_are_refused_by_name(self):
        segments = model_segments(self.source)
        shared = with_another_identity(segments[1], identity_of(segments[0]))
        self.assertEqual(identity_of(shared), identity_of(segments[0]),
                         "the setup did not manage to give the second model the identity of the first")
        patched = project_with_models(self.source, work("shared-id.project.json"), [segments[0], shared])
        blob = self.refused(patched, "shared-id")
        self.assertIn("scene.models[0]", blob, "the refusal does not name the first position: \n %s" % blob)
        self.assertIn("scene.models[1]", blob, "the refusal does not name the second position: \n %s" % blob)
        self.assertIn("identity=%d" % identity_of(segments[0]), blob,
                      "the refusal does not name the number the two models share: \n %s" % blob)

    def test_a_model_without_an_identity_is_refused_by_name(self):
        segments = model_segments(self.source)
        without = re.sub(r'\n\s*"identity": \d+,', "", segments[1], count=1)
        if without == segments[1]:
            raise AssertionError("the setup could not take the identity out of the second model")
        json.loads(without)
        patched = project_with_models(self.source, work("missing-id.project.json"), [segments[0], without])
        blob = self.refused(patched, "missing-id")
        self.assertIn("identity", blob, "the refusal does not name the missing identity: \n %s" % blob)
        self.assertIn("scene.models[1]", blob, "the refusal does not name which model has no identity: \n %s" % blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
