#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 10：约束图跟着当前模型。

判的是"图、由它派生的控制器、以及图与动作的对账"这几件事的主语：装进会话的那张图按模型各留一份，
读数报的是当前模型那一份，撤销落在这一笔自己点名的那一份上。

五组读数，期望值都来自资产自己（ik_graph_from_model 在同一个 PMX 上独立跑一遍报出的
enabled_pmx_ik 条数）或产品另一条读数：
一、一份两模型工程里切到第二个模型：ik_graph 读数的 model / model_name / constraints 换成它的，
   约束条数与它自己的 IK 骨数一致；切回第一个模型又换回来。
二、在第一个模型上改图（build_controllers，一次可撤销的编辑），切到第二个再切回来：改动还在
   （sha256 逐字节相同、generated 条数相同），第二个模型手上那条约束既不是它的、也没被写进任何一条，
   它自己报的还是它自己的 IK 骨数。
三、两份骨名与骨数都相同的模型（同一个资产放两次）：切过去之后这张图按名字加骨数仍对得上
   （matches_model=yes，没有被拒绝），而两份模型各自的图仍是各自那一份。
四、撤销一次图改动：只回到当前模型那一步 —— 那一份改回去，另一份一个字节没动。
五、单个模型时与今天逐格相同：不问就没有图，build_ik_graph 报的条数就是那份 IK 的条数，
   build_controllers 在它上面加，一步撤销回到派生那一份。
六、图与动作的对账按当前模型：控制器在那个模型的动作里有一帧键时 driven_frames=1，切到另一个模型是 0。

判不了什么：
- "一份会话里同时存在两张可编辑的图"不在这一批（面只承认当前模型）；本模块判的是每一份模型手上
  那一份图各自对不对，不判同时显示两张。
- 工程文件怎么写图是格式的形状，不属于本票：票 02 之后每份模型各带一份（test_268 判那条往返），
  本模块只判会话里每一份模型手上那一份。
- 图与模型的绑定为什么按名字加骨数（而不是下标）是既有行为，本模块只判它仍然成立。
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


TMP = tmp_root.tmp_dir("t260-ik-graph-model")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIRST = "assets/fixtures/arms-without-ik.pmx"
SECOND = "assets/fixtures/single-leg-ik.pmx"
SECOND_OFFSET = -0.85
CONTROLLER_FRAME = 0

INJECTIONS = ("MMDM_TIMELINE_TIME_BASE",)

#: 读数里那几格一直都在的（今天就有），与这一票加进去的三格（主语、图文本的 sha、这张图是不是它的）。
READING = re.compile(
    r"constraints=(?P<constraints>\d+) derived=(?P<derived>\d+) generated=(?P<generated>\d+) "
    r"driven_frames=(?P<driven>\d+) source=(?P<source>\S+)")
SUBJECT = re.compile(r"model=(?P<model>-?\d+) model_name='(?P<name>[^']*)' model_reference='(?P<reference>[^']*)'")
SHA = re.compile(r" sha256=(?P<sha>[0-9a-f]+)")
MATCHES = re.compile(r" matches_model=(?P<matches>yes|no)")
IK_BONES = re.compile(r"enabled_pmx_ik=(?P<ik>\d+)")


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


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


def asset_ik_bones(asset):
    """这份资产自己有几条启用的 PMX IK：产品在同一份文件上单独跑一遍派生报出来的那一条数。"""
    graph = work("derived-" + os.path.basename(asset) + ".ikgraph")
    proc = run_cli("ik_graph_from_model", "--model", asset, "--bindings", graph)
    if proc.returncode != 0:
        raise AssertionError("the product cannot derive %s's own PMX IK at all, so this module's expectation has no"
                             " source:\n%s\n%s" % (asset, proc.stdout, proc.stderr))
    found = IK_BONES.search(proc.stdout)
    if found is None:
        raise AssertionError("the derivation of %s names no enabled_pmx_ik cell:\n%s" % (asset, proc.stdout))
    return int(found.group("ik"))


def one_model_project(asset):
    project = work("one-" + os.path.basename(asset) + ".project.json")
    proc = run_cli("timeline_dump", "--model", asset, "--profile", "none", "--scrub", "0",
                   "--output", work("one-" + os.path.basename(asset) + ".timeline.json"),
                   "--project-save", project)
    if proc.returncode != 0 or not os.path.isfile(project):
        raise AssertionError("cannot build the one-model project this module's setup needs (%s):\n%s\n%s"
                             % (asset, proc.stdout, proc.stderr))
    return project


def canonical_float(value):
    narrowed = struct.unpack("<f", struct.pack("<f", value))[0]
    return "%.9g" % narrowed


def project_with_two(asset):
    """同一个资产放两次（两份模型的骨名与骨数因此完全一样），第二份沿 x 挪开。"""
    source = one_model_project(asset)
    target = work("two-" + os.path.basename(asset) + ".project.json")
    text = read_text(source)
    segments = model_segments(source)
    if len(segments) != 1:
        raise AssertionError("the setup project %s holds %d model object(s), not 1" % (source, len(segments)))
    segment = segments[0]
    second = segment.replace('"translation": [0, 0, 0]',
                             '"translation": [%s, 0, 0]' % canonical_float(SECOND_OFFSET), 1)
    second = with_another_identity(second, 2)
    if second == segment:
        raise AssertionError("the copied model segment did not change: the two models would be the same instance")
    end = text.index(segment) + len(segment)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + ",\n      " + second + text[end:])
    return target


def project_with(asset, other):
    """两份不同的资产（骨名与骨数都不一样），第二份换成另一份文件的 reference。"""
    source = one_model_project(asset)
    target = work("pair-%s-%s.project.json" % (os.path.basename(asset)[:-4], os.path.basename(other)[:-4]))
    text = read_text(source)
    segments = model_segments(source)
    if len(segments) != 1:
        raise AssertionError("the setup project %s holds %d model object(s), not 1" % (source, len(segments)))
    segment = segments[0]
    reference = json.loads(segment)["reference"]
    swapped = reference[: reference.rfind("/") + 1] + os.path.basename(other)
    if swapped == reference:
        raise AssertionError("the second reference did not change: the two models would be the same file")
    second = segment.replace(reference, swapped, 1)
    second = second.replace('"translation": [0, 0, 0]',
                            '"translation": [%s, 0, 0]' % canonical_float(SECOND_OFFSET), 1)
    second = with_another_identity(second, 2)
    if second == segment:
        raise AssertionError("the copied model segment did not change: the setup cannot tell the two models apart")
    end = text.index(segment) + len(segment)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + ",\n      " + second + text[end:])
    return target


def identity_at(port, position):
    """点名用的是身份，不是位置：位置 -> 此刻读数报出的那个身份（越界由它自己说，这里不猜）。"""
    answer = run_operator(port, "state")
    order = (answer.get("data") or {}).get("model_order") or []
    if position >= len(order):
        raise AssertionError("the scene's order cell holds %d identities %r, and this call names position %d"
                             % (len(order), order, position))
    return order[position]


class TheConstraintGraphFollowsTheCurrentModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.first_ik = asset_ik_bones(FIRST)
        cls.second_ik = asset_ik_bones(SECOND)
        if cls.first_ik == cls.second_ik:
            raise AssertionError("both assets carry %d enabled PMX IK bone(s): the two readings cannot tell the two"
                                 " models apart, so nothing here could be judged" % cls.first_ik)
        cls.pair = project_with(FIRST, SECOND)
        cls.twice = project_with_two(FIRST)

    # ---- 产品面：一次无窗口会话，一条命令 -> 一次回答 ------------------------------------------

    def a_session(self, project):
        port = PortOnAHostWithNoWindow("t260-" + os.path.basename(project))
        port.__enter__()
        self.addCleanup(port.close)
        answer = self.ask(port, "open_project", path=project)
        self.assertTrue(answer["ok"], "the project %s cannot be opened: %r" % (project, answer.get("text")))
        return port

    def ask(self, port, operator, **params):
        return run_operator(port, operator, params)

    def the_graph(self, port):
        answer = self.ask(port, "ik_graph")
        self.assertTrue(answer["ok"], "the graph reading was refused: %r" % (answer.get("text"),))
        text = answer.get("text") or ""
        found = READING.search(text)
        if found is None:
            raise AssertionError("the graph reading answers none of the cells this module judges: %r" % (text,))
        cells = dict((name, value if name == "source" else int(value)) for name, value in found.groupdict().items())
        cells["text"] = text
        #   这一票加的三格没有命中时留 None：不是判据失败，而是"读数没有这一格"，由下面每条判据点名。
        subject = SUBJECT.search(text)
        cells["model"] = int(subject.group("model")) if subject is not None else None
        cells["name"] = subject.group("name") if subject is not None else None
        cells["reference"] = subject.group("reference") if subject is not None else None
        sha = SHA.search(text)
        cells["sha"] = sha.group("sha") if sha is not None else None
        matches = MATCHES.search(text)
        cells["matches"] = matches.group("matches") if matches is not None else None
        return cells

    def sha_of(self, cells):
        """这一份模型的图文本的 sha256：判"还是不是同一张图"要的只有它。"""
        if not cells["sha"]:
            raise AssertionError("the graph reading carries no sha256 of the graph text it answers with, so 'the same"
                                 " graph' cannot be asked of it at all: %r" % (cells["text"],))
        return cells["sha"]

    def select(self, port, model, index=0):
        answer = self.ask(port, "select_bone", index=index, model=identity_at(port, model))
        self.assertTrue(answer["ok"], "selecting bone %d of model %d was refused: %r"
                        % (index, model, answer.get("text")))
        return answer

    def build(self, port, operator, **params):
        answer = self.ask(port, operator, **params)
        return answer

    def the_model_cells_are(self, cells, model, constraints):
        self.assertEqual(cells["constraints"], constraints,
                         "the graph reading of model %d reports %r constraint(s), and that model's own PMX IK has %d:"
                         " %r" % (model, cells["constraints"], constraints, cells["text"]))
        self.assertEqual(cells["model"], model,
                         "the graph reading says it is about model %r while the selection stands on model %d: %r"
                         % (cells["model"], model, cells["text"]))
        self.assertEqual(cells["matches"], "yes",
                         "the graph the reading answers with does not match model %d by name and bone count: %r"
                         % (model, cells["text"]))

    # ---- 一、读数报的是当前模型那一份 ----------------------------------------------------------

    def test_the_reading_answers_with_the_current_models_own_graph(self):
        port = self.a_session(self.pair)
        #  一份工程打开时没有一张图被派生过（单个模型时今天就是这样）：不问不派生。
        opened = self.the_graph(port)
        self.assertEqual((opened["model"], opened["constraints"], opened["source"]), (0, 0, "none"),
                         "a project opens holding no constraint graph, and the reading says %r" % (opened,))
        self.select(port, 1)
        second = self.the_graph(port)
        self.the_model_cells_are(second, 1, self.second_ik)
        self.select(port, 0)
        self.the_model_cells_are(self.the_graph(port), 0, self.first_ik)

    # ---- 二、改一份模型上的图：切走再切回来改动还在，另一份没被写进任何一条 ----------------------

    def test_an_edit_on_one_model_survives_the_switch_and_leaves_the_other_alone(self):
        port = self.a_session(self.pair)
        before = self.the_graph(port)
        built = self.build(port, "build_controllers")
        self.assertTrue(built["ok"], "building the controllers of model 0 was refused: %r" % (built.get("text"),))
        edited = self.the_graph(port)
        self.assertGreater(edited["generated"], 0,
                           "build_controllers reported no generated constraint, so the edit this module judges never"
                           " happened: %r" % (built.get("text"),))
        self.assertGreater(edited["constraints"], before["constraints"],
                           "the graph of model 0 did not change at all (%r -> %r): the edit is not there to survive"
                           % (before, edited))
        self.the_model_cells_are(edited, 0, self.first_ik + edited["generated"])
        self.assertTrue(self.sha_of(edited))

        self.select(port, 1)
        other = self.the_graph(port)
        self.the_model_cells_are(other, 1, self.second_ik)
        self.assertEqual(other["generated"], 0,
                         "the graph of model 1 carries %r generated constraint(s): the controllers built for model 0"
                         " were written into the other model's graph" % (other["generated"],))
        self.assertNotEqual(self.sha_of(other), self.sha_of(edited), "both models answer with the same graph text")

        self.select(port, 0)
        back = self.the_graph(port)
        self.the_model_cells_are(back, 0, edited["constraints"])
        self.assertEqual(self.sha_of(back), self.sha_of(edited),
                         "after switching away and back the graph of model 0 is not the one the edit left (sha %r, and"
                         " the edit left %r)" % (back["sha"], edited["sha"]))
        self.assertEqual(back["generated"], edited["generated"],
                         "after switching away and back the generated constraints of model 0 changed: %r -> %r"
                         % (edited["generated"], back["generated"]))

    # ---- 三、两份骨名与骨数都相同的模型：按名字仍能对上 ------------------------------------------

    def test_two_models_with_the_same_bones_still_reconcile_by_name(self):
        port = self.a_session(self.twice)
        before = self.the_graph(port)
        self.assertEqual(before["constraints"], 0, "nothing was derived yet in this session: %r" % (before,))
        built = self.build(port, "build_controllers")
        self.assertTrue(built["ok"], "building the controllers of model 0 was refused: %r" % (built.get("text"),))
        edited = self.the_graph(port)
        self.assertGreater(edited["generated"], 0, "the edit did not change model 0's graph: %r" % (edited,))
        self.assertTrue(self.sha_of(edited))

        self.select(port, 1)
        other = self.the_graph(port)
        #  两份模型的骨名与骨数完全一样：按名字加骨数仍对得上，所以这里不能是"对不上"或"没有图"。
        self.the_model_cells_are(other, 1, self.first_ik)
        self.assertGreater(other["constraints"], 0,
                           "the second model answers with an empty graph although its own PMX IK has %d bone(s)"
                           % self.first_ik)
        self.assertNotEqual(self.sha_of(other), self.sha_of(edited),
                            "the second model answers with the graph the edit produced for the first one: the two"
                            " slots are read as one")

        self.select(port, 0)
        self.assertEqual(self.sha_of(self.the_graph(port)), self.sha_of(edited),
                         "the first model lost the graph the edit produced after a round trip")

    # ---- 四、撤销一次图改动：只回到当前模型那一步 ------------------------------------------------

    def test_one_undo_returns_only_the_current_models_graph(self):
        port = self.a_session(self.pair)
        original = self.the_graph(port)
        built = self.build(port, "build_controllers")
        self.assertTrue(built["ok"], "building the controllers of model 0 was refused: %r" % (built.get("text"),))
        edited = self.the_graph(port)
        self.assertGreater(edited["generated"], 0, "the edit did not change the graph: %r" % (edited,))
        self.assertTrue(self.sha_of(edited))
        self.select(port, 1)
        second_before = self.the_graph(port)
        self.the_model_cells_are(second_before, 1, self.second_ik)
        self.select(port, 0)
        self.assertEqual(self.sha_of(self.the_graph(port)), self.sha_of(edited),
                         "the edit is gone before the undo: the round trip already lost it")
        undo = self.ask(port, "undo")
        self.assertTrue(undo["ok"], "the undo was refused: %r" % (undo.get("text"),))
        undone = self.the_graph(port)
        self.assertEqual(undone["constraints"], original["constraints"],
                         "after one undo the graph of model 0 holds %r constraint(s), and it held %r before the edit"
                         " (%r vs %r)" % (undone["constraints"], original["constraints"], undone, original))
        self.assertEqual(undone["generated"], 0,
                         "after one undo model 0's graph still carries %r generated constraint(s): the step did not"
                         " go back" % (undone["generated"],))
        self.select(port, 1)
        second_after = self.the_graph(port)
        self.assertEqual(self.sha_of(second_after), self.sha_of(second_before),
                         "the undo of model 0's edit moved the graph of model 1 (%r -> %r)"
                         % (second_before["sha"], second_after["sha"]))
        self.assertEqual(second_after["constraints"], second_before["constraints"], "%r vs %r"
                         % (second_before, second_after))

    # ---- 五、单个模型时与今天逐格相同 ----------------------------------------------------------

    def test_a_single_model_session_reads_its_only_graph(self):
        port = self.a_session(one_model_project(FIRST))
        empty = self.the_graph(port)
        self.assertEqual(empty["model"], 0, "the only model of this session is model 0, the reading says %r"
                         % (empty["model"],))
        self.assertEqual(empty["constraints"], 0,
                         "no graph was derived yet in this session and the reading already reports %r constraint(s):"
                         " a single-model session must read exactly as it does today" % (empty["constraints"],))
        self.assertEqual(empty["source"], "none", "the reading names the source %r, and no graph was put in this"
                                                  " session" % (empty["source"],))
        derived = self.build(port, "build_ik_graph")
        self.assertTrue(derived["ok"], "build_ik_graph was refused: %r" % (derived.get("text"),))
        after = self.the_graph(port)
        self.the_model_cells_are(after, 0, self.first_ik)
        self.assertEqual((after["derived"], after["generated"]), (self.first_ik, 0), "%r" % (after,))
        self.assertEqual(after["source"], "model", "%r" % (after,))

    def test_a_single_model_session_still_builds_and_undoes_one_graph(self):
        port = self.a_session(one_model_project(FIRST))
        built = self.build(port, "build_controllers")
        self.assertTrue(built["ok"], "build_controllers was refused on a single model: %r" % (built.get("text"),))
        edited = self.the_graph(port)
        self.assertGreater(edited["generated"], 0, "%r" % (edited,))
        self.assertEqual(edited["constraints"], edited["derived"] + edited["generated"],
                         "the single graph does not add up: %r" % (edited,))
        self.assertEqual(edited["derived"], self.first_ik,
                         "the derived half of the single graph is %r, and that model's own PMX IK has %d"
                         % (edited["derived"], self.first_ik))
        undo = self.ask(port, "undo")
        self.assertTrue(undo["ok"], "the undo was refused: %r" % (undo.get("text"),))
        undone = self.the_graph(port)
        self.assertEqual((undone["constraints"], undone["source"]), (0, "none"),
                         "one undo of the only graph did not put back what this session held before the edit: %r"
                         % (undone,))

    # ---- 六、图与动作的对账按当前模型 ------------------------------------------------------------

    def test_the_driven_frames_are_counted_in_the_current_models_motion(self):
        port = self.a_session(self.pair)
        built = self.build(port, "build_controllers")
        self.assertTrue(built["ok"], "building the controllers of model 0 was refused: %r" % (built.get("text"),))
        named = re.search(r"; controllers (?P<names>[^;]+)", built["text"])
        if named is None:
            raise AssertionError("the build_controllers answer names no controller this module can key: %r"
                                 % (built["text"],))
        controller = named.group("names").split(",")[0].strip()
        self.assertTrue(controller, "the answer named an empty controller name: %r" % (built["text"],))
        keyed = self.ask(port, "set_controller_value", name=controller, frame=CONTROLLER_FRAME,
                         position="1,2,3")
        self.assertTrue(keyed["ok"], "keying the controller %r was refused: %r" % (controller, keyed.get("text")))
        on_the_first = self.the_graph(port)
        self.the_model_cells_are(on_the_first, 0, self.first_ik + on_the_first["generated"])
        self.assertEqual(on_the_first["driven"], 1,
                         "the graph of model 0 drives %r frame(s) of its own motion, and the controller %r carries"
                         " one key there" % (on_the_first["driven"], controller))
        self.select(port, 1)
        on_the_second = self.the_graph(port)
        self.assertEqual(on_the_second["driven"], 0,
                         "the graph of model 1 reports %r driven frame(s): the count is read from the other model's"
                         " motion" % (on_the_second["driven"],))
        self.select(port, 0)
        self.assertEqual(self.the_graph(port)["driven"], 1, "the count did not come back with the model")

    # ---- 反证：判据自己能把一个改坏的答案判红 --------------------------------------------------

    def test_a_doctored_reading_is_caught(self):
        port = self.a_session(self.pair)
        self.select(port, 1)
        cells = self.the_graph(port)
        self.the_model_cells_are(cells, 1, self.second_ik)
        wrong_model = dict(cells)
        wrong_model["model"] = 0
        with self.assertRaises(AssertionError):
            self.the_model_cells_are(wrong_model, 1, self.second_ik)
        wrong_count = dict(cells)
        wrong_count["constraints"] = self.first_ik
        with self.assertRaises(AssertionError):
            self.the_model_cells_are(wrong_count, 1, self.second_ik)
        wrong_match = dict(cells)
        wrong_match["matches"] = "no"
        with self.assertRaises(AssertionError):
            self.the_model_cells_are(wrong_match, 1, self.second_ik)


if __name__ == "__main__":
    unittest.main(verbosity=2)
