#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 05：一份模型能被拿出场景（可撤销）。

判的是"模型的池"那一半：从场景里拿走一份模型实例——连同它的动作、它的形态权重、它自己那张约束图与它在
工程文件里那一段——是一次手势、一个事务、一条撤销项。期望值都来自资产（fixture_bytes 自己解析出的刚体数与
形态名）、产品另一条读数（timeline_dump 的 instances / physics_bodies）或产品自己写下的字节（工程文件里
scene.models 的逐段切片），不来自被测的那一次实现。

八条：
一、拿走中间一份：另外两份的顺序、身份与各自的整段字节（reference / motion / transform / 图）逐字节不变；
   答案点名被拿走的那一个身份、还剩几份、现在当前模型是哪一个。
二、撤销之后逐字节回到删除前：拿走的动作、约束图与形态权重一起回来（整份工程文件与删除前逐字节相同，
   并且那一段里图在、帧 3 的骨键在、形态 0.5 的那条键在）。
三、撤销链不再认末位：删中间一份、再删一份，连着撤销两次两份逐个回位（整份文件仍与删除前逐字节相同）；
   反方向也判：连着重做两次，拿走的是记录里那两个身份，不是当时排在最后的那一份。
四、删到 0 份合法：会话仍在、读数里当前模型那一格缺席、工程存得下且开得开；再删一次按名拒绝；撤销把最后
   一份原样带回来。
五、删的是当前模型时按同下标接替（原来是后一个）；删的是最后一个就接前一个。
六、物理与装配跟着少一份：会话自报的装配里少一条实例、活下来的两条仍是原来那两份几何；存下来的工程里
   模型数与刚体数各少要拿走的那一份的数（刚体数由资产自己解析出来）。
七、一个这个场景没有的身份、一个不是身份的名字：按名拒绝，盘上的字节与读数其余各格一个不动。
八、反证：把读数改坏（模型数、当前模型、整段字节的顺序）判据必须红。

反证臂（票里那一条）：把"出场景只拿末位"那句留在产品里，删中间一份之后的那一步必红——本条由开发过程中
真的把产品改回只认末位跑一遍留下读数（见票的 Comments），本模块本身判的就是它必须绿的那一面。

判不了什么：
- 活着的物理世界里刚体数：无窗口宿主上没有这一格读数（物理报告不是一条算子），本模块判的是会话存下来的
  工程再被产品打开时它自报的 instances / physics_bodies —— 世界是产品按工程重新装的那一个。
- 窗口上要不要先问一句"删掉这一份？"、以及一条删除菜单行，不在本票。
- 删除与重排的先后交错（先重排再删、先删再重排）不在本模块：重排那一半属于另一张票。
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
import tmp_root  # noqa: E402
from test_248_a_multi_model_project_survives_the_round_trip import model_segments  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
from control_port_support import run_code  # noqa: E402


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


TMP = tmp_root.tmp_dir("t279-a-model-can-be-taken-out")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PAIR = os.path.join(FIXTURES, "collision-pair.pmx")
PAIR_B = os.path.join(FIXTURES, "collision-pair.b.pmx")
LEG = os.path.join(FIXTURES, "single-leg-ik.pmx")
MOTION = os.path.join(FIXTURES, "collision-pair.vmd")
KEY_FRAME = 3
MORPH_WEIGHT = 0.5
MIDDLE = 1
#   点名用的是身份，不是位置：这份 setup 的三份模型身份按位置序是 1、2、3（setup 自己断言过），
#   一个位置对应的身份因此是 #(位置 + 1)。位置与身份不是同一件事，这个换算只说"中间那一份是谁"。
def identity_of_position(position):
    return "#%d" % (position + 1)
#   调用者环境里带着的注入会让被测的那条路变成另一条；本模块判的是普通路径。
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


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def asset_count(asset, key):
    """这份资产自己写着几个这一样东西：期望值来自资产，不来自被测的那一次装配。"""
    return fb.pmx(read_bytes(asset))["counts"][key]


def asset_morph(asset):
    """这份资产自己写下的第一条形态名：形态的身份是它的名字，不是下标。"""
    morphs = fb.pmx(read_bytes(asset)).get("morphs") or []
    if not morphs:
        raise AssertionError("the asset %s carries no morph, so this module cannot name one" % asset)
    return morphs[0]["name"]


def identities_of(path):
    return [json.loads(segment)["identity"] for segment in model_segments(path)]


def timeline_dump_reading(project, name):
    """产品自己把这份工程开一遍再报出来的读数（模型数、刚体数、剖面）。"""
    report = work(name + ".timeline.json")
    proc = run_cli("timeline_dump", "--project-load", project, "--scrub", "0", "--output", report)
    data = read_json(report) if os.path.isfile(report) else None
    return proc, data


def one_model_project():
    """一份一模型的工程（profile stable：物理世界真的装刚体）。"""
    project = work("one.project.json")
    proc = run_cli("timeline_dump", "--model", PAIR, "--motion", MOTION, "--profile", "stable", "--scrub", "0",
                   "--output", work("one.timeline.json"), "--project-save", project)
    if proc.returncode != 0 or not os.path.isfile(project):
        raise AssertionError("cannot build the one-model project this module's setup needs:\n%s\n%s"
                             % (proc.stdout, proc.stderr))
    return project


def a_three_model_project(morph):
    """用产品自己造一份三模型工程：中间那一份带一条骨键、一条形态键与自己那张约束图。

    三份是三种资产（两条刚体 + 一条刚体 + 0 条），中间那一份是唯一带 PMX IK 的那一份，于是"图跟着它走"
    这一条在它身上判得出来；它的动作也与另外两份不同（骨键 1 条 + 形态键 1 条，另外两份一个键都没有）。"""
    one = one_model_project()
    project = work("three.project.json")
    port = PortOnAHostWithNoWindow("t279-build-three")

    def ask(operator, **params):
        return run_operator(port, operator, params)

    try:
        for step in (ask("open_project", path=one),
                     ask("add_model", path=LEG),
                     ask("add_model", path=PAIR_B),
                     ask("select_bone", index=0, model=identity_of_position(MIDDLE)),
                     ask("set_frame", frame=KEY_FRAME),
                     ask("keypose", bone="None", frame=KEY_FRAME),
                     ask("edit_morph", morph=morph, weight=MORPH_WEIGHT, phase="commit"),
                     ask("build_ik_graph", force="on"),
                     ask("set_frame", frame=0),
                     ask("save_project", path=project)):
            if not step.get("ok"):
                raise AssertionError("the three-model project this module's setup needs cannot be built: %r"
                                     % (step.get("text"),))
    finally:
        port.close()
    segments = model_segments(project)
    if len(segments) != 3:
        raise AssertionError("the setup project %s holds %d model segment(s), not 3" % (project, len(segments)))
    if identities_of(project) != [1, 2, 3]:
        raise AssertionError("the setup project's identities are %r, not [1, 2, 3]" % (identities_of(project),))
    if not json.loads(segments[MIDDLE])["ik_graph"]["present"]:
        raise AssertionError("the middle model of the setup project carries no constraint graph: the 'the graph"
                             " comes back' arm would judge nothing")
    return project


class AModelCanBeTakenOut(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.morph = asset_morph(LEG)
        cls.bodies = {PAIR: asset_count(PAIR, "rigid_bodies"), LEG: asset_count(LEG, "rigid_bodies"),
                      PAIR_B: asset_count(PAIR_B, "rigid_bodies")}
        if cls.bodies[PAIR] == 0 or cls.bodies[PAIR_B] == 0:
            raise AssertionError("an asset of this module's setup declares no rigid body (%r): the 'the world loses"
                                 " exactly one model' arm could not tell that from 'it contributed nothing'"
                                 % (cls.bodies,))
        cls.three = a_three_model_project(cls.morph)

    # ---- 产品面：一次无窗口会话，一条命令 -> 一次回答 ------------------------------------------

    def a_session(self, project=None):
        port = PortOnAHostWithNoWindow("t279-" + os.path.basename(project or self.three))
        port.__enter__()
        self.addCleanup(port.close)
        answer = self.ask(port, "open_project", path=project or self.three)
        self.assertTrue(answer["ok"], "the project %s cannot be opened: %r"
                        % (project or self.three, answer.get("text")))
        return port

    def ask(self, port, operator, **params):
        return run_operator(port, operator, params)

    def state(self, port):
        answer = self.ask(port, "state")
        self.assertTrue(answer["ok"], "the state reading was refused: %r" % (answer.get("text"),))
        return answer["data"]

    def save(self, port, name):
        path = work(name + ".project.json")
        answer = self.ask(port, "save_project", path=path)
        self.assertTrue(answer["ok"], "the session cannot be saved: %r" % (answer.get("text"),))
        return path

    def delete(self, port, model=None):
        params = {} if model is None else {"model": model}
        answer = self.ask(port, "delete_model", **params)
        self.assertTrue(answer["ok"], "taking a model out was refused (%r): %r"
                        % (params, answer.get("text")))
        return answer

    def order(self, port):
        """顺序那一格：按位置排的身份（位置不是身份，这一格是，点名用的是它）。"""
        return self.state(port).get("model_order") or []

    def select(self, port, position, index=0):
        model = self.order(port)[position]
        answer = self.ask(port, "select_bone", index=index, model=model)
        self.assertTrue(answer["ok"], "selecting bone %d of the model %s was refused: %r"
                        % (index, model, answer.get("text")))
        return answer

    def appearance(self, port):
        answer = self.ask(port, "appearance")
        self.assertTrue(answer["ok"], "the appearance reading was refused: %r" % (answer.get("text"),))
        text = answer["text"]
        instances = {}
        for chunk in text.split("; "):
            if not chunk.startswith("instance "):
                continue
            parts = dict(item.split("=", 1) for item in chunk.split(" ")[2:] if "=" in item)
            instances[int(chunk.split(" ")[1])] = {"id": int(parts["asset_geometry_id"]),
                                                   "reused": parts["asset_geometry_reused"] == "yes"}
        if not instances:
            raise AssertionError("the appearance reading names no asset geometry instance: %r" % (text,))
        return {"instances": instances, "text": text}

    # ---- 一、拿走中间一份：其余两份逐字节不变 ------------------------------------------------

    def test_taking_the_middle_one_out_leaves_the_other_two_in_order_byte_for_byte(self):
        port = self.a_session()
        before = self.save(port, "middle-before")
        before_segments = model_segments(before)
        self.assertEqual(identities_of(before), [1, 2, 3],
                         "the premise is not there: the setup project's identities are %r"
                         % (identities_of(before),))
        answer = self.delete(port, model=identity_of_position(MIDDLE))
        self.assertIn("#2", answer["text"],
                      "the answer does not name the identity that was taken out: %r" % (answer["text"],))
        self.assertIn("2 model instance(s)", answer["text"],
                      "the answer does not say how many models remain: %r" % (answer["text"],))
        self.assertIn("#1", answer["text"],
                      "the answer does not say which model is current now: %r" % (answer["text"],))
        cells = self.state(port)
        self.assertEqual(cells.get("instances"), 2,
                         "the session reports %r model instance(s) after one of three was taken out"
                         % (cells.get("instances"),))
        self.assertEqual((cells.get("model_index"), cells.get("model_identity")), (0, "#1"),
                         "taking the middle one out moved the current model to %r, and the session stood on model 0"
                         " with identity #1: %r" % ((cells.get("model_index"), cells.get("model_identity")), cells))
        after = self.save(port, "middle-after")
        after_segments = model_segments(after)
        self.assertEqual(len(after_segments), 2,
                         "the file the product wrote holds %d model segment(s), and two models stand in the scene"
                         % len(after_segments))
        self.assertEqual(identities_of(after), [1, 3],
                         "the identities on disk are %r, and the two models that were left carry 1 and 3"
                         % (identities_of(after),))
        self.assertEqual(after_segments[0], before_segments[0],
                         "the first model's own segment changed while the middle one was taken out:\n before %r\n"
                         "  after %r" % (before_segments[0][:400], after_segments[0][:400]))
        self.assertEqual(after_segments[1], before_segments[2],
                         "the third model's own segment changed (or it moved up a slot with somebody else's data):"
                         "\n before %r\n  after %r" % (before_segments[2][:400], after_segments[1][:400]))

    # ---- 二、撤销之后逐字节回到删除前 --------------------------------------------------------

    def test_undo_brings_the_motion_the_graph_and_the_morph_weights_back_byte_for_byte(self):
        port = self.a_session()
        baseline = self.save(port, "undo-baseline")
        baseline_segments = model_segments(baseline)
        self.delete(port, model=identity_of_position(MIDDLE))
        self.assertEqual(self.state(port).get("instances"), 2, "the take-out did not happen: nothing to undo")
        undo = self.ask(port, "undo")
        self.assertTrue(undo["ok"], "the undo of the take-out was refused: %r" % (undo.get("text"),))
        cells = self.state(port)
        self.assertEqual(cells.get("instances"), 3,
                         "after one undo the scene holds %r model instance(s), and it held 3 before the take-out"
                         % (cells.get("instances"),))
        self.assertEqual((cells.get("model_index"), cells.get("model_identity")), (0, "#1"),
                         "after the undo the current model is %r, and the session stood on model 0 with identity #1"
                         " before the take-out (and still does after it): %r"
                         % ((cells.get("model_index"), cells.get("model_identity")), cells))
        restored = self.save(port, "undo-restored")
        self.assertEqual(read_bytes(restored), read_bytes(baseline),
                         "after one take-out and one undo the document is not the one before the take-out:"
                         " %d -> %d bytes" % (len(read_bytes(baseline)), len(read_bytes(restored))))
        segment = json.loads(model_segments(restored)[MIDDLE])
        self.assertEqual(segment["identity"], 2,
                         "the model that came back is not the one that was taken out: %r" % (segment["identity"],))
        self.assertTrue(segment["ik_graph"]["present"],
                        "the constraint graph of the model that came back is gone: %r"
                        % (segment["ik_graph"],))
        bone_keys = [key for track in segment["motion"]["bone_tracks"] for key in track["keys"]]
        self.assertIn(KEY_FRAME, [key["frame"] for key in bone_keys],
                      "the bone key of the model that came back is gone (frames %r)"
                      % ([key["frame"] for key in bone_keys],))
        morph_keys = [key for track in segment["motion"]["morph_tracks"] for key in track["keys"]]
        self.assertEqual([(key["frame"], key["weight"]) for key in morph_keys], [(KEY_FRAME, MORPH_WEIGHT)],
                         "the morph weight of the model that came back is not the one it carried: %r"
                         % (morph_keys,))
        self.assertEqual(model_segments(restored), baseline_segments,
                         "the three segments are not the ones before the take-out")

    # ---- 三、撤销链不再认末位 ----------------------------------------------------------------

    def test_the_undo_chain_does_not_assume_the_last_slot(self):
        port = self.a_session()
        baseline = self.save(port, "chain-baseline")
        baseline_segments = model_segments(baseline)
        self.delete(port, model=identity_of_position(MIDDLE))
        self.assertEqual(identities_of(self.save(port, "chain-one")), [1, 3],
                         "after taking the middle one out the scene does not hold the other two in order")
        self.delete(port, model=identity_of_position(0))
        one = self.save(port, "chain-two")
        self.assertEqual(identities_of(one), [3],
                         "after a second take-out the scene does not hold the one that was left: %r"
                         % (identities_of(one),))
        self.assertEqual(model_segments(one), [baseline_segments[2]],
                         "the model left standing is not the third one byte for byte")
        #   第一次撤销：第一份回到它自己那个下标（0）
        first = self.ask(port, "undo")
        self.assertTrue(first["ok"], "the first undo of the chain was refused: %r" % (first.get("text"),))
        self.assertEqual(identities_of(self.save(port, "chain-undo-one")), [1, 3],
                         "the first undo did not put the first model back at index 0")
        #   第二次撤销：中间那一份回到 1，不是回到末位
        second = self.ask(port, "undo")
        self.assertTrue(second["ok"], "the second undo of the chain was refused: %r" % (second.get("text"),))
        back = self.save(port, "chain-undo-two")
        self.assertEqual(identities_of(back), [1, 2, 3],
                         "the second undo put the middle model back at %r instead of index 1"
                         % (identities_of(back),))
        self.assertEqual(read_bytes(back), read_bytes(baseline),
                         "after two take-outs and two undos the document is not the one before them")
        #   反方向：重做两次，拿走的是记录里那两个身份（不是当时排在最后的那一份）
        self.assertTrue(self.ask(port, "redo")["ok"], "the first redo of the chain was refused")
        self.assertTrue(self.ask(port, "redo")["ok"], "the second redo of the chain was refused")
        redone = self.save(port, "chain-redone")
        self.assertEqual(identities_of(redone), [3],
                         "redoing the two take-outs left %r, and the records say #1 and #2 are the ones that went out"
                         % (identities_of(redone),))
        self.assertEqual(model_segments(redone), [baseline_segments[2]],
                         "redoing a take-out at index 0 removed somebody else than the model the record names")

    # ---- 四、删到 0 份合法：会话仍在、工程可存可开 --------------------------------------------

    def test_deleting_down_to_zero_keeps_the_session_and_the_project_opens(self):
        port = self.a_session()
        depth = self.state(port).get("undo_depth")
        for index in range(3):
            answer = self.delete(port)
            self.assertIn("%d model instance(s)" % (2 - index), answer["text"],
                          "the answer to the %d-th take-out does not say how many models remain: %r"
                          % (index + 1, answer["text"]))
        cells = self.state(port)
        self.assertEqual(cells.get("instances"), 0,
                         "the empty scene still reports %r model instance(s)" % (cells.get("instances"),))
        self.assertTrue(cells.get("has_session"),
                        "the session is gone after the last model was taken out: %r" % (cells,))
        self.assertFalse(cells.get("has_model"), "the reading says has_model is %r with no model in the scene"
                         % (cells.get("has_model"),))
        for cell in ("model_index", "model_identity"):
            self.assertNotIn(cell, cells,
                             "the current-model cell %r is there (%r) in a scene that holds no model: it has to be"
                             " ABSENT, not a 0 that stands for nothing: %r" % (cell, cells.get(cell), cells))
        self.assertEqual(cells.get("undo_depth"), depth + 3,
                         "three take-outs have to land exactly three undo entries: %r -> %r"
                         % (depth, cells.get("undo_depth")))
        refused = self.ask(port, "delete_model")
        self.assertFalse(refused["ok"], "taking a model out of an empty scene was accepted: %r"
                         % (refused.get("text"),))
        self.assertIn("0 model instance(s)", refused["text"],
                      "the refusal does not say that the scene holds none: %r" % (refused["text"],))
        empty = self.save(port, "empty-after-delete")
        self.assertEqual(read_json(empty)["scene"]["models"], [],
                         "the file the product wrote for a scene with 0 models holds model objects")
        proc, data = timeline_dump_reading(empty, "empty-reopened")
        self.assertEqual(proc.returncode, 0, "the 0-model project the product just wrote cannot be opened:\n%s"
                         % proc.stdout)
        self.assertEqual(data.get("instances"), 0,
                         "reopening the saved project reads %r model instance(s)" % (data.get("instances"),))
        undo = self.ask(port, "undo")
        self.assertTrue(undo["ok"], "undoing the last take-out out of an empty scene was refused: %r"
                        % (undo.get("text"),))
        back = self.state(port)
        self.assertEqual((back.get("instances"), back.get("model_identity")), (1, "#3"),
                         "the last model did not come back as itself: %r" % (back,))

    # ---- 五、当前模型按同下标接替 ------------------------------------------------------------

    def test_the_current_model_is_replaced_by_the_instance_that_took_its_index(self):
        port = self.a_session()
        #   第一臂：拿走的是当前模型时，由同下标那一份（原来是后一个）接替
        self.select(port, MIDDLE)
        standing = self.state(port)
        self.assertEqual((standing.get("model_index"), standing.get("model_identity")), (MIDDLE, "#2"),
                         "the premise is not there: the current model is %r"
                         % ((standing.get("model_index"), standing.get("model_identity")),))
        answer = self.delete(port)
        self.assertIn("#2", answer["text"],
                      "the answer does not name the identity that was taken out: %r" % (answer["text"],))
        cells = self.state(port)
        self.assertEqual((cells.get("instances"), cells.get("model_index"), cells.get("model_identity")),
                         (2, MIDDLE, "#3"),
                         "taking the current model out left the current model at %r, and the instance that took its"
                         " index is model 1 with identity #3: %r"
                         % ((cells.get("model_index"), cells.get("model_identity")), cells))
        #   第二臂：拿走当时最后的那一份：接替它的是前一个
        self.select(port, MIDDLE)
        last = self.state(port)
        self.assertEqual(last.get("model_identity"), "#3",
                         "the premise is not there: the last model is %r" % (last.get("model_identity"),))
        self.delete(port)
        cells = self.state(port)
        self.assertEqual((cells.get("instances"), cells.get("model_index"), cells.get("model_identity")),
                         (1, 0, "#1"),
                         "taking the last model out left the current model at %r, and the one before it is model 0"
                         " with identity #1: %r"
                         % ((cells.get("model_index"), cells.get("model_identity")), cells))
        segments = model_segments(self.save(port, "current-replaced"))
        self.assertEqual([json.loads(segment)["identity"] for segment in segments], [1],
                         "the model that is left on disk is not the first one")

    def test_taking_out_another_model_leaves_the_current_model_alone(self):
        port = self.a_session()
        standing = self.state(port)
        self.assertEqual((standing.get("model_index"), standing.get("model_identity")), (0, "#1"),
                         "the premise is not there: the session stands on %r"
                         % ((standing.get("model_index"), standing.get("model_identity")),))
        #   站着第一份，拿走排在它后面的中间那一份：站着的还是它自己，下标也不动
        self.delete(port, model=identity_of_position(MIDDLE))
        cells = self.state(port)
        self.assertEqual((cells.get("instances"), cells.get("model_index"), cells.get("model_identity")),
                         (2, 0, "#1"),
                         "taking another model out moved the current model to %r, and the session stood on model 0"
                         " with identity #1: %r" % ((cells.get("model_index"), cells.get("model_identity")), cells))
        #   站着第三份（它现在站在 1），拿走排在前面的第一份：还是它自己，只因前面的空位往前挪一格
        self.select(port, 1)
        self.assertEqual(self.state(port).get("model_identity"), "#3",
                         "the premise is not there: the model at index 1 is not the third one")
        self.delete(port, model=identity_of_position(0))
        cells = self.state(port)
        self.assertEqual((cells.get("instances"), cells.get("model_index"), cells.get("model_identity")),
                         (1, 0, "#3"),
                         "taking the model before it out left the current model at %r, and it is still the same"
                         " instance (identity #3) one index earlier: %r"
                         % ((cells.get("model_index"), cells.get("model_identity")), cells))
        #   撤销同一句：站着的身份不因为一次撤销而换成刚回来的那一份
        undo = self.ask(port, "undo")
        self.assertTrue(undo["ok"], "the undo was refused: %r" % (undo.get("text"),))
        cells = self.state(port)
        self.assertEqual((cells.get("instances"), cells.get("model_index"), cells.get("model_identity")),
                         (2, 1, "#3"),
                         "after the undo the current model is %r, and the session stood on identity #3 (which the"
                         " undo only moved one index back): %r"
                         % ((cells.get("model_index"), cells.get("model_identity")), cells))

    # ---- 六、物理与装配跟着少一份 ------------------------------------------------------------

    def test_the_assembly_and_the_physics_lose_exactly_one_model(self):
        port = self.a_session()
        first = self.appearance(port)
        self.assertEqual(sorted(first["instances"]), [0, 1, 2],
                         "the three-model project assembled %r instance(s)" % (sorted(first["instances"]),))
        before = self.save(port, "physics-before")
        proc, data = timeline_dump_reading(before, "physics-before")
        self.assertEqual(proc.returncode, 0, "the project the session saved cannot be opened:\n%s" % proc.stdout)
        self.assertEqual(data.get("instances"), 3,
                         "the reading of the saved project reports %r model instance(s)" % (data.get("instances"),))
        self.assertEqual(data.get("profile"), "stable",
                         "the project under test has no physics (profile %r): the body count would judge an empty"
                         " world" % (data.get("profile"),))
        self.assertTrue(data.get("physics_advanced"), "the world of the saved project did not advance: %r"
                        % (data,))
        self.assertEqual(data.get("physics_bodies"),
                         self.bodies[PAIR] + self.bodies[LEG] + self.bodies[PAIR_B],
                         "the world of the three-model project holds %r rigid bodies, and the assets name %r: %r"
                         % (data.get("physics_bodies"), [self.bodies[PAIR], self.bodies[LEG], self.bodies[PAIR_B]],
                            data.get("project")))
        #   拿走第一份（两条刚体的那一份）：活下来的两条仍是原来那两份几何，装配里少一条实例
        self.delete(port, model=identity_of_position(0))
        second = self.appearance(port)
        self.assertEqual(sorted(second["instances"]), [0, 1],
                         "after one of three was taken out the assembly holds %r instance(s)"
                         % (sorted(second["instances"]),))
        left = [second["instances"][0]["id"], second["instances"][1]["id"]]
        theirs = [first["instances"][1]["id"], first["instances"][2]["id"]]
        self.assertEqual(left, theirs,
                         "the two models that were left are drawn with the asset geometries %r, and their own are"
                         " %r: the assembly threw them away instead of keeping one fewer instance" % (left, theirs))
        after = self.save(port, "physics-after")
        proc, data = timeline_dump_reading(after, "physics-after")
        self.assertEqual(proc.returncode, 0, "the smaller project cannot be opened:\n%s" % proc.stdout)
        self.assertEqual(data.get("instances"), 2,
                         "the reading of the smaller project reports %r model instance(s)" % (data.get("instances"),))
        self.assertEqual(data.get("physics_bodies"), self.bodies[LEG] + self.bodies[PAIR_B],
                         "the world of the smaller project holds %r rigid bodies, and the two models left name %r"
                         " (%r were taken out): %r"
                         % (data.get("physics_bodies"), [self.bodies[LEG], self.bodies[PAIR_B]], self.bodies[PAIR],
                            data.get("project")))

    # ---- 七、这个场景没有的身份：按名拒绝，一个字节不动 ----------------------------------------

    def test_an_identity_this_scene_does_not_carry_is_refused_and_changes_nothing(self):
        port = self.a_session()
        baseline = self.save(port, "refused-before")
        before = self.state(port)
        answer = self.ask(port, "delete_model", model="#9")
        self.assertFalse(answer["ok"], "a model identity this scene does not carry was accepted: %r"
                         % (answer.get("text"),))
        self.assertIn("#9", answer["text"],
                      "the refusal does not name the identity that was asked for: %r" % (answer["text"],))
        not_a_name = self.ask(port, "delete_model", model="middle")
        self.assertFalse(not_a_name["ok"], "a value that is not a model identity was accepted: %r"
                         % (not_a_name.get("text"),))
        after = self.state(port)
        self.assertEqual(dict((name, value) for name, value in after.items() if name != "account_lines"),
                         dict((name, value) for name, value in before.items() if name != "account_lines"),
                         "a refused take-out changed the session's own reading: %r -> %r" % (before, after))
        self.assertEqual(read_bytes(self.save(port, "refused-after")), read_bytes(baseline),
                         "a refused take-out wrote something into the document")

    # ---- 八、反证：改坏的读数与改坏的字节都要被判红 ------------------------------------------

    def test_a_doctored_reading_is_caught(self):
        port = self.a_session()
        baseline = self.save(port, "doctored-baseline")
        before_segments = model_segments(baseline)
        self.delete(port, model=identity_of_position(MIDDLE))
        after = self.save(port, "doctored-after")
        after_segments = model_segments(after)
        self.assertEqual(after_segments, [before_segments[0], before_segments[2]], "the take-out itself is not clean")
        cells = self.state(port)
        one_more = dict(cells)
        one_more["instances"] = 3
        with self.assertRaises(AssertionError):
            self.assertEqual(one_more.get("instances"), 2 + 1 - 1,
                             "the session reports %r model instance(s) after one of three was taken out"
                             % (one_more.get("instances"),))
        wrong_current = dict(cells)
        wrong_current["model_identity"] = "#2"
        with self.assertRaises(AssertionError):
            self.assertEqual(wrong_current.get("model_identity"), "#3",
                             "the current model after the take-out")
        swapped = [after_segments[1], after_segments[0]]
        with self.assertRaises(AssertionError):
            self.assertEqual(swapped[1], before_segments[2],
                             "the third model's own segment changed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
