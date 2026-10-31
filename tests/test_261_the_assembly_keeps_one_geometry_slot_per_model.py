#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 11：装配按模型各留一份几何。

判的是资产几何缓存与骨骼叠加层的主语：几何按资产身份各留一份（切换当前模型不会把别人的那一份挤掉），
叠加层的骨出自当前模型。期望值来自资产的独立读数（viewport_dump 报的顶点数、dump_bones 报的骨数），
不来自被判的那一次装配。

五组读数：
一、一份两模型工程：两条实例都画得出来（各报自己的顶点数），两份几何是两份对象；
   第二拍两条都报"命中"、编号不变（第一份的几何没有在第二份装配时被丢掉）。
二、叠加层画的是当前模型的骨：切到第二份模型，叠加层报出的骨数换成它自己的（22 -> 6 再换回来）。
   数据路径那一条也点出画的是哪一份实例，越界按名拒绝而不是读成 0。
三、两模型交替成为当前模型若干轮：几何编号不变、每一拍都命中（几何创建的计数不随轮数增长），
   而且姿态没变时一拍不重蒙。
四、单个模型时与今天逐格相同：一条实例、同一份资产另一份动作仍是同一份几何。
五、一份模型也没有时：装配按名拒绝（不崩），宿主还能答下一条命令；叠加层没有可画的那一份。

判不了什么：
- 增量上传（只把动过的顶点送上去）不在这一批：本模块判"几何被复用"，不判顶点流少传了多少。
- 叠加层画出来的像素不是本模块的事（那一族另有判据）；本模块判叠加层自报的那几格与它出自哪一份模型。
- 一份"有会话、但场景里一个模型都没有"的会话造不出来（装载按名拒绝空的 scene.models），所以第五条判的是
  这条边界的两侧：没有会话时装配按名拒绝、宿主不崩；数据路径上没有那一份实例时按名拒绝。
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


TMP = tmp_root.tmp_dir("t261-one-geometry-slot-per-model")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIRST = "assets/fixtures/arms-without-ik.pmx"
SECOND = "assets/fixtures/single-leg-ik.pmx"
SECOND_OFFSET = -0.85
ROUNDS = 6

INJECTIONS = ("MMDM_TIMELINE_TIME_BASE", "MMDM_RHI_BACKEND")

#: appearance 那一条读数里每一条实例的两格：它是哪一份资产几何、这一拍有没有命中。
#: 实例号缺省时读成第 0 条（只有一条实例的批次不必点号）。
GEOMETRY = re.compile(r"(?:instance (?P<instance>\d+) )?asset_geometry_id=(?P<id>\d+)"
                      r" asset_geometry_reused=(?P<reused>yes|no)")
SKINS = re.compile(r"skin_count=(?P<skins>\d+)")
OVERLAY = re.compile(r"bone overlay: bones (?P<bones>\d+), drawn (?P<drawn>\d+).*?, overlay model (?P<model>\d+)")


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


def asset_vertices(asset):
    """这份资产有多少顶点：产品在它上面单独跑一次数据路径装配报出来的那一条数。"""
    report = work("vertices-" + os.path.basename(asset) + ".json")
    proc = run_cli("viewport_dump", "--model", asset, "--output", report, "--print-vertices", "0")
    if proc.returncode != 0 or not os.path.isfile(report):
        raise AssertionError("the product cannot assemble %s at all, so this module's expectation has no source:\n%s"
                             % (asset, proc.stdout))
    with open(report, encoding="utf-8") as handle:
        document = json.load(handle)
    instances = document.get("instances") or []
    if not instances:
        raise AssertionError("the data path of %s assembled no instance: %r" % (asset, document))
    return int(instances[0]["vertex_count"])


def asset_bones(asset):
    """这份资产有多少根骨：产品自己的骨出口报出来的行数。"""
    report = work("bones-" + os.path.basename(asset) + ".jsonl")
    proc = run_cli("dump_bones", "--model", asset, "--output", report, "--format", "json")
    if proc.returncode != 0 or not os.path.isfile(report):
        raise AssertionError("the product cannot walk %s's skeleton at all:\n%s" % (asset, proc.stdout))
    with open(report, encoding="utf-8") as handle:
        rows = [line for line in handle.read().splitlines() if line.strip()]
    if not rows:
        raise AssertionError("the bone exit of %s is empty" % asset)
    return len(rows)


def one_model_project(asset):
    project = work("one-" + os.path.basename(asset) + ".project.json")
    proc = run_cli("timeline_dump", "--model", asset, "--profile", "none", "--scrub", "0",
                   "--output", work("one-" + os.path.basename(asset) + ".timeline.json"),
                   "--project-save", project)
    if proc.returncode != 0 or not os.path.isfile(project):
        raise AssertionError("cannot build the one-model project this module's setup needs (%s):\n%s"
                             % (asset, proc.stdout))
    return project


def canonical_float(value):
    narrowed = struct.unpack("<f", struct.pack("<f", value))[0]
    return "%.9g" % narrowed


def second_model_in(project, asset):
    """同一份工程里再放一份模型：换成另一份资产的 reference，并沿 x 挪开。"""
    with open(project, encoding="utf-8") as handle:
        text = handle.read()
    segments = model_segments(project)
    if len(segments) != 1:
        raise AssertionError("the setup project %s holds %d model object(s), not 1" % (project, len(segments)))
    segment = segments[0]
    reference = json.loads(segment)["reference"]
    swapped = reference[: reference.rfind("/") + 1] + os.path.basename(asset)
    if swapped == reference:
        raise AssertionError("the second reference did not change: the two models would be the same file")
    second = segment.replace(reference, swapped, 1)
    second = second.replace('"translation": [0, 0, 0]',
                            '"translation": [%s, 0, 0]' % canonical_float(SECOND_OFFSET), 1)
    second = with_another_identity(second, 2)
    if second == segment:
        raise AssertionError("the copied model segment did not change: the setup cannot tell the two models apart")
    end = text.index(segment) + len(segment)
    target = work("two-%s-%s.project.json" % (os.path.basename(FIRST)[:-4], os.path.basename(asset)[:-4]))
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


class TheAssemblyKeepsOneGeometrySlotPerModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.vertices = {FIRST: asset_vertices(FIRST), SECOND: asset_vertices(SECOND)}
        cls.bones = {FIRST: asset_bones(FIRST), SECOND: asset_bones(SECOND)}
        cls.one = one_model_project(FIRST)
        cls.two = second_model_in(cls.one, SECOND)

    # ---- 产品面：一次无窗口会话，一条命令 -> 一次回答 ------------------------------------------

    def a_session(self, project):
        port = PortOnAHostWithNoWindow("t261-" + os.path.basename(project))
        port.__enter__()
        self.addCleanup(port.close)
        answer = self.ask(port, "open_project", path=project)
        self.assertTrue(answer["ok"], "the project %s cannot be opened: %r" % (project, answer.get("text")))
        return port

    def ask(self, port, operator, **params):
        return run_operator(port, operator, params)

    def the_appearance(self, port):
        answer = self.ask(port, "appearance")
        self.assertTrue(answer["ok"], "the appearance reading was refused: %r" % (answer.get("text"),))
        text = answer["text"]
        instances = {}
        for found in GEOMETRY.finditer(text):
            at = int(found.group("instance")) if found.group("instance") is not None else 0
            instances[at] = {"id": int(found.group("id")), "reused": found.group("reused") == "yes"}
        if not instances:
            raise AssertionError("the appearance reading names no asset geometry instance: %r" % (text,))
        skins = SKINS.search(text)
        return {"instances": instances, "skins": int(skins.group("skins")) if skins is not None else None,
                "text": text}

    def the_skins(self, reading):
        """这一拍蒙了几次：读数没有这一格时它答不出"姿态复用到底有没有发生"。"""
        if reading["skins"] is None:
            raise AssertionError("the appearance reading does not say how many instances it skinned, so 'the pose"
                                 " was reused' cannot be asked of it at all: %r" % (reading["text"],))
        return reading["skins"]

    def the_ids(self, reading):
        return dict((instance, cells["id"]) for instance, cells in reading["instances"].items())

    def select(self, port, model, index=0):
        answer = self.ask(port, "select_bone", index=index, model=identity_at(port, model))
        self.assertTrue(answer["ok"], "selecting bone %d of model %d was refused: %r"
                        % (index, model, answer.get("text")))
        return answer

    def the_overlay(self, port, name):
        picture = work(name + ".png")
        answer = self.ask(port, "render_frame", output=picture, device="cpu")
        self.assertTrue(answer["ok"], "render_frame was refused: %r" % (answer.get("text"),))
        for line in answer.get("log") or []:
            found = OVERLAY.search(line)
            if found is not None:
                return {"bones": int(found.group("bones")), "drawn": int(found.group("drawn")),
                        "model": int(found.group("model")), "text": line}
        raise AssertionError("the render reported no bone overlay reading line: %r" % (answer.get("log"),))

    # ---- 一、两条实例都画得出来，第一份的几何没被丢掉 ------------------------------------------

    def test_both_models_are_drawn_and_the_first_geometry_survives_the_second(self):
        port = self.a_session(self.two)
        first = self.the_appearance(port)
        self.assertEqual(sorted(first["instances"]), [0, 1],
                         "this project holds two models and the batch assembled %r instance(s): %r"
                         % (sorted(first["instances"]), first["text"]))
        self.assertNotEqual(self.vertices[FIRST], self.vertices[SECOND],
                            "both assets have %d vertices: this module could not tell the two instances apart"
                            % self.vertices[FIRST])
        #  这一拍是新的一份批次：两条实例各建自己那份资产几何。
        self.assertEqual([first["instances"][0]["reused"], first["instances"][1]["reused"]], [False, False],
                         "the first assembly of a fresh session already reports a hit: %r" % (first["text"],))
        self.assertNotEqual(first["instances"][0]["id"], first["instances"][1]["id"],
                            "the two models answer with the same asset geometry object (#%d): the second model is"
                            " drawn with the first one's index stream: %r"
                            % (first["instances"][0]["id"], first["text"]))
        second = self.the_appearance(port)
        self.assertEqual(self.the_ids(second), self.the_ids(first),
                         "the second assembly of the same two models reports another asset geometry (%r vs %r):"
                         " the first model's geometry was thrown away when the second was assembled"
                         % (self.the_ids(first), self.the_ids(second)))
        self.assertEqual([second["instances"][0]["reused"], second["instances"][1]["reused"]], [True, True],
                         "the second assembly of the same two models hit neither: %r" % (second["text"],))

    # ---- 二、叠加层画的是当前模型的骨 ----------------------------------------------------------

    def test_the_overlay_draws_the_current_models_bones(self):
        port = self.a_session(self.two)
        display = self.ask(port, "render_display", bones="on")
        self.assertTrue(display["ok"], "asking for the bone overlay was refused: %r" % (display.get("text"),))
        self.assertNotEqual(self.bones[FIRST], self.bones[SECOND],
                            "both assets have %d bones: the overlay reading could not tell the two models apart"
                            % self.bones[FIRST])
        self.select(port, 0)
        on_the_first = self.the_overlay(port, "overlay-0")
        self.assertEqual((on_the_first["model"], on_the_first["bones"]), (0, self.bones[FIRST]),
                         "with the selection on model 0 the overlay says %r, and that model has %d bones: %r"
                         % ((on_the_first["model"], on_the_first["bones"]), self.bones[FIRST], on_the_first["text"]))
        self.select(port, 1)
        on_the_second = self.the_overlay(port, "overlay-1")
        self.assertEqual((on_the_second["model"], on_the_second["bones"]), (1, self.bones[SECOND]),
                         "with the selection on model 1 the overlay says %r, and that model has %d bones: %r"
                         % ((on_the_second["model"], on_the_second["bones"]), self.bones[SECOND],
                            on_the_second["text"]))
        self.select(port, 0)
        back = self.the_overlay(port, "overlay-0-again")
        self.assertEqual((back["model"], back["bones"]), (0, self.bones[FIRST]),
                         "the overlay did not come back with the selection: %r" % (back["text"],))

    def test_the_data_path_says_which_instance_it_draws(self):
        report = work("data-bones.json")
        proc = run_cli("viewport_dump", "--model", FIRST, "--bones", "on", "--bones-model", "1",
                       "--output", report)
        self.assertEqual(proc.returncode, 0, "the data path refuses a legal --bones-model:\n%s\n%s"
                         % (proc.stdout, proc.stderr))
        overlay = [line for line in proc.stdout.splitlines() if "bone overlay:" in line]
        self.assertTrue(overlay, "the data path reported no bone overlay reading line:\n%s" % proc.stdout)
        self.assertIn("overlay model 1", overlay[0],
                      "the data path drew the bone overlay of another instance than the one it was asked for: %r"
                      % (overlay[0],))
        refused = run_cli("viewport_dump", "--model", FIRST, "--bones", "on", "--bones-model", "2",
                          "--output", work("data-bones-out-of-range.json"))
        self.assertNotEqual(refused.returncode, 0,
                            "an instance index this run does not assemble was accepted instead of refused by name")
        self.assertIn("model 2", refused.stdout,
                      "the refusal does not name the instance that was asked for:\n%s" % refused.stdout)

    # ---- 三、交替若干轮：几何编号不变、每一拍都命中 --------------------------------------------

    def test_alternating_the_current_model_creates_no_geometry_again(self):
        port = self.a_session(self.two)
        self.the_appearance(port)                    # 第一份批次：两条实例各建一次
        rounds = []
        for step in range(ROUNDS):
            self.select(port, step % 2)
            rounds.append(self.the_appearance(port))
        ids = [reading["instances"][0]["id"] for reading in rounds]
        self.assertEqual(len(set(ids)), 1,
                         "over %d rounds of switching the current model the first instance's asset geometry was"
                         " created %d time(s) (%r): the count grows with the number of switches"
                         % (ROUNDS, len(set(ids)), ids))
        for at, reading in enumerate(rounds):
            self.assertEqual([reading["instances"][0]["reused"], reading["instances"][1]["reused"]], [True, True],
                             "round %d of switching reports a miss (%r): an asset geometry was built again"
                             % (at, reading["instances"]))
        #  两份模型都拿到自己那一格之后，姿态没有变（帧与编辑数据都没动），最后几拍就不该再蒙一次。
        for at, reading in enumerate(rounds[-2:], start=len(rounds) - 2):
            self.assertEqual(self.the_skins(reading), 0,
                             "round %d skinned %d instance(s) while nothing about the pose changed (%r): the pose"
                             " reuse never holds" % (at, self.the_skins(reading), reading["text"]))

    # ---- 四、单个模型时与今天逐格相同 ----------------------------------------------------------

    def test_a_single_model_session_keeps_one_geometry_and_hits_it(self):
        port = self.a_session(self.one)
        first = self.the_appearance(port)
        self.assertEqual(sorted(first["instances"]), [0],
                         "the one-model project assembled %r instance(s)" % (sorted(first["instances"]),))
        self.assertFalse(first["instances"][0]["reused"], "the first assembly of a fresh session already hit")
        self.assertGreater(self.the_skins(first), 0, "the first assembly of a fresh session skinned nothing")
        second = self.the_appearance(port)
        self.assertEqual(self.the_ids(second), self.the_ids(first),
                         "the second assembly of one model reports another asset geometry (%r vs %r)"
                         % (self.the_ids(first), self.the_ids(second)))
        self.assertTrue(second["instances"][0]["reused"], "the second assembly of one model did not hit: %r"
                        % (second["text"],))
        self.assertEqual(self.the_skins(second), 0,
                         "the second assembly of one unchanged pose skinned %d instance(s): %r"
                         % (self.the_skins(second), second["text"]))

    # ---- 五、一份模型也没有 --------------------------------------------------------------------

    def test_a_session_without_a_model_answers_an_empty_assembly_instead_of_crashing(self):
        port = PortOnAHostWithNoWindow("t261-empty")
        port.__enter__()
        self.addCleanup(port.close)
        appearance = self.ask(port, "appearance")
        self.assertTrue(appearance["ok"], "an empty session answered no assembly at all: %r"
                        % (appearance.get("text"),))
        text = appearance["text"]
        self.assertIn("0 vertices", text, "the empty assembly claims vertices: %r" % (text,))
        self.assertIn("instances:0", text, "the empty assembly claims model instances: %r" % (text,))
        self.assertIn("skin_count=0", text, "the empty assembly skinned something: %r" % (text,))
        picture = self.ask(port, "render_frame", output=work("empty.png"), device="cpu")
        self.assertTrue(picture["ok"], "an empty scene drew no frame at all (a scene with no model still shows a"
                        " frame): %r" % (picture.get("text"),))
        state = self.ask(port, "state")
        self.assertTrue(state["ok"], "the host stopped answering (it crashed): %r" % (state.get("text"),))
        data = state["data"]
        self.assertTrue(data.get("has_session"), "the empty session is not a session at all: %r" % (data,))
        self.assertEqual(data.get("instances"), 0, "the empty session claims model instances: %r" % (data,))
        self.assertNotIn("model_index", data, "the empty session still names a current model: %r" % (data,))

    # ---- 反证：判据自己能把一个改坏的读数判红 --------------------------------------------------

    def test_a_doctored_reading_is_caught(self):
        port = self.a_session(self.two)
        first = self.the_appearance(port)
        second = self.the_appearance(port)
        same_object = dict(first)
        same_object["instances"] = {0: dict(first["instances"][0]), 1: dict(first["instances"][0])}
        with self.assertRaises(AssertionError):
            self.assertNotEqual(same_object["instances"][0]["id"], same_object["instances"][1]["id"],
                                "the two models answer with the same asset geometry object")
        missed = dict(second)
        missed["instances"] = {0: {"id": second["instances"][0]["id"], "reused": False},
                               1: {"id": second["instances"][1]["id"], "reused": False}}
        with self.assertRaises(AssertionError):
            self.assertEqual([missed["instances"][0]["reused"], missed["instances"][1]["reused"]], [True, True],
                             "the second assembly of the same two models hit neither")
        grew = [dict(second), dict(second)]
        grew[1]["instances"] = {0: {"id": second["instances"][0]["id"] + 1, "reused": True},
                                1: dict(second["instances"][1])}
        with self.assertRaises(AssertionError):
            self.assertEqual(len(set([grew[0]["instances"][0]["id"], grew[1]["instances"][0]["id"]])), 1,
                             "the count grows with the number of switches")


if __name__ == "__main__":
    unittest.main(verbosity=2)
